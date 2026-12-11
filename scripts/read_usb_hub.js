// JLCEDA Pro CLI invoke body. Read the original CAD model and manufacturing
// exports from the same project loaded into a dedicated editor session.
const { projectUuid, boardName } = __CLI__.args;
if (!projectUuid || !boardName) throw new Error("Missing project UUID or PCB name.");
// A newly spawned renderer can list metadata before the cloud editor is
// ready to open a document. Retry only while opening the same project.
let opened = false;
for (let attempt = 0; attempt < 16; attempt++) {
    try {
        const teams = await eda.dmt_Team.getAllTeamsInfo();
        const projectInfo = await eda.dmt_Project.getProjectInfo(projectUuid);
        if (teams?.length && projectInfo?.uuid === projectUuid) {
            opened = await eda.dmt_Project.openProject(projectUuid);
            if (opened) break;
        }
    } catch (error) {
        if (attempt === 15) throw new Error("Could not initialize EDA workspace: " + error);
    }
    await new Promise((resolve, reject) => {
        if (!eda.sys_Timer.setTimeoutTimer("gerberguard-workspace-ready", 750, resolve)) {
            reject(new Error("Cannot wait for the EDA workspace."));
        }
    });
}
if (!opened) {
    throw new Error("EDA could not open the requested cloud project.");
}
if (!(await eda.dmt_Project.waitForReady(projectUuid, 25000))) {
    throw new Error("The opened project did not become ready.");
}

const project = await eda.dmt_Project.getCurrentProjectInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo(projectUuid);
const pcb = pcbs.find(item => item.name === boardName);
if (project?.uuid !== projectUuid || !pcb || pcbs.length !== 1) {
    throw new Error("Expected the selected project and its single PCB.");
}

const schematics = await eda.dmt_Schematic.getAllSchematicsInfo(projectUuid);
const pages = schematics.filter(item => item.parentBoardName === pcb.parentBoardName)
    .flatMap(item => item.page);
if (pages.length !== 1) {
    throw new Error("Expected a single schematic page for the PCB.");
}

async function openDocument(uuid) {
    const tabId = await eda.dmt_EditorControl.openDocument(uuid);
    if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId, 15000))) {
        throw new Error("EDA document did not become ready.");
    }
}

async function encodeFile(filePromise) {
    const file = await filePromise;
    if (!file?.size) throw new Error("EDA returned an empty export.");
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error("Cannot read EDA export."));
        reader.onload = () => resolve(String(reader.result).split(",")[1]);
        reader.readAsDataURL(file);
    });
}

let stage = "opening schematic";
try {
    await openDocument(pages[0].uuid);
    const consistent = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 12000});
    if (!consistent?.ok) throw new Error("Schematic data did not become consistent.");
    const schematic = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA"));
    if (!schematic.components || !Object.keys(schematic.components).length) {
        throw new Error("Schematic netlist has no components.");
    }
    delete schematic.projectId;

    stage = "opening PCB";
    await openDocument(pcb.uuid);
    if ((await eda.dmt_Pcb.getCurrentPcbInfo())?.uuid !== pcb.uuid) {
        throw new Error("Unexpected active PCB.");
    }

    stage = "reading PCB reference";
    const stackup = await eda.pcb_Layer.getStackup();
    const copperLayers = stackup.layers.filter(layer => layer.kind === "copper")
        .map(layer => ({id: layer.layerId, name: layer.layerName, type: layer.layerType}));
    const components = [];
    for (const component of await eda.pcb_PrimitiveComponent.getAll()) {
        const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(
            component.getState_PrimitiveId()
        );
        const footprint = component.getState_Footprint();
        components.push({
            ref: component.getState_Designator(),
            name: component.getState_Name(),
            footprint: footprint?.name ?? null,
            footprint_id: footprint?.uuid ?? null,
            layer: component.getState_Layer(),
            x: component.getState_X(),
            y: component.getState_Y(),
            rotation_deg: component.getState_Rotation(),
            pads: pads.map(pad => ({
                number: String(pad.getState_PadNumber() ?? ""),
                layer: pad.getState_Layer(),
                x: pad.getState_X(),
                y: pad.getState_Y(),
                net: pad.getState_Net() || null,
            })).sort((a, b) => a.number.localeCompare(b.number, "en", {numeric: true}) ||
                a.layer - b.layer || a.x - b.x || a.y - b.y),
        });
    }
    components.sort((a, b) => a.ref.localeCompare(b.ref, "en", {numeric: true}));
    const outlineLayer = 11; // EPCB_LayerId.BOARD_OUTLINE
    const outlinePolylines = await eda.pcb_PrimitivePolyline.getAll(undefined, outlineLayer);
    const outlineLines = await eda.pcb_PrimitiveLine.getAll(undefined, outlineLayer);
    const outlineArcs = await eda.pcb_PrimitiveArc.getAll(undefined, outlineLayer);
    const endpointPair = line => [
        [line.getState_StartX(), line.getState_StartY()],
        [line.getState_EndX(), line.getState_EndY()],
    ];
    const outline = {
        layer: outlineLayer,
        polylines: outlinePolylines.map(line => line.getState_Polygon().getSource()),
        lines: outlineLines.map(endpointPair),
        arcs: outlineArcs.map(arc => ({endpoints: endpointPair(arc), angle_deg: arc.getState_ArcAngle()})),
    };
    if (!components.length || !(outline.polylines.length || outline.lines.length || outline.arcs.length)) {
        throw new Error("PCB components or board outline unavailable.");
    }
    const viaCount = (await eda.pcb_PrimitiveVia.getAll()).length;
    const pourCount = (await eda.pcb_PrimitivePour.getAll()).length;
    const ratlineStatus = await eda.pcb_Document.getCalculatingRatlineStatus();
    const ratlines = await eda.pcb_Document.getRatlines({limit: 1});
    stage = "checking PCB DRC";
    const drc = await eda.pcb_Drc.checkDetailed({includeGroups: false});
    const reference = {
        schema_version: 1,
        pcb: pcb.name,
        coordinate_system: {
            unit: "mil",
            origin: "pcb_data_origin",
            canvas_origin_offset: await eda.pcb_Document.getCanvasOrigin(),
        },
        copper_layers: copperLayers,
        outline,
        components,
        eda_checks: {
            drc_state: drc.state,
            drc_violations: drc.totalCount,
            drc_failed_rules: drc.failedItems,
            ratline_calculation: ratlineStatus,
            ratlines: ratlines.total,
        },
        inventory: {vias: viaCount, pours: pourCount},
    };

    stage = "exporting files";
    return {
        source: {
            project: project.friendlyName,
            board: pcb.name,
            editor: "JLCEDA Pro",
            editor_version: eda.sys_Environment.getEditorCurrentVersion(),
            schematic_netlist_format: "JLCEDA JSON",
        },
        reference,
        schematic,
        files: {
            epro2_project: await encodeFile(eda.sys_FileManager.getProjectFile("usb-hub", undefined, "epro2")),
            gerber_zip: await encodeFile(eda.pcb_ManufactureData.getGerberFile()),
            bill_of_materials: await encodeFile(eda.pcb_ManufactureData.getBomFile("bom", "csv")),
            placement: await encodeFile(eda.pcb_ManufactureData.getPickAndPlaceFile("cpl", "csv", "mm")),
        },
    };
} catch (error) {
    throw new Error(stage + ": " + error);
}
