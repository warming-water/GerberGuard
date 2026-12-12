// Read-only fallback for a JLCEDA Pro PCB when canvas polylines are incomplete.
// Invoke after waitForDocumentReady with --args containing the expected pcb UUID.
const current = await eda.dmt_Pcb.getCurrentPcbInfo();
if (!__CLI__.args.pcb || current?.uuid !== __CLI__.args.pcb) throw Error("Unexpected PCB");
const source = await eda.sys_FileManager.getDocumentSource();
if (!source) throw Error("PCB source unavailable");
const outline = {layer: 11, polylines: [], lines: [], arcs: [], cutouts: []};
for (const line of source.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const split = line.indexOf("||");
    if (split < 0) throw Error("Unexpected document record");
    const header = JSON.parse(line.slice(0, split));
    if (!["POLY", "LINE", "ARC", "FILL"].includes(header.type)) continue;
    const item = JSON.parse(line.slice(split + 2).replace(/\|$/, ""));
    if (item.layerId === 11) {
        if (header.type !== "POLY" || !["NORMAL", "BOARD_OUTLINE"].includes(item.polyType)) {
            throw Error("Unsupported outline primitive");
        }
        outline.polylines.push(item.path);
    } else if (header.type === "FILL" && item.layerId === 12) {
        if (item.fillStyle !== "SOLID" || item.path.length !== 1) throw Error("Unsupported cutout");
        outline.cutouts.push(item.path[0]);
    }
}
if (!outline.polylines.length) throw Error("No source board outline");
return outline;
