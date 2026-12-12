"""Map CAD pad anchors to copper without using the expected net names."""

from collections import Counter
from math import dist, isfinite

from shapely import MultiPolygon, Point, STRtree, box

from gerberguard.copper import drill_area
from gerberguard.outline import reference_bounds

MIL_MM = 0.0254
OUTLINE_TOL_MM = 0.005
DRILL_TOL_MM = 0.005
MULTILAYER = 12  # JLCEDA Pro multilayer pad


def area(polygons):
    shape = MultiPolygon([(rings[0], rings[1:]) for rings in polygons])
    if shape.is_empty or not shape.is_valid:
        raise ValueError("empty or invalid physical polygon")
    return shape


def canvas_translation(reference):
    """The EDA API uses data coordinates. Gerber and CPL use the canvas origin."""
    system = reference["coordinate_system"]
    offset = system["canvas_origin_offset"]
    values = [offset["offsetX"], offset["offsetY"]]
    if (system["unit"] != "mil" or system["origin"] != "pcb_data_origin"
            or any(type(v) not in (int, float) or not isfinite(v) for v in values)):
        raise ValueError("invalid PCB units or canvas origin")
    return [round(-v * MIL_MM, 9) or 0 for v in values]


def match_round_cutouts(circles, drills, translation):
    """Verify design circles against distinct non-plated Excellon hits."""
    matched = []
    for _, x, y, radius in circles:
        center = [x * MIL_MM + translation[0], y * MIL_MM + translation[1]]
        diameter = 2 * radius * MIL_MM
        candidates = [d["drill_index"] for d in drills
                      if d["kind"] == "hole" and d["plated"] is False
                      and dist(center, d["at"]) <= DRILL_TOL_MM
                      and abs(diameter - d["diameter"]) <= DRILL_TOL_MM]
        if len(candidates) != 1 or candidates[0] in matched:
            raise ValueError("round cutout requires one distinct matching NPTH drill")
        matched.append(candidates[0])
    return matched


def alignment(reference, physical):
    """Validate the declared origin against independent manufacturing geometry."""
    if reference["schema_version"] != 1 or physical["schema_version"] != 1:
        raise ValueError("expected schema version 1 for both inputs")
    if (physical["unit"] != "mm"
            or physical["axes"] != "manufacturing X right, Y up; original origin retained"):
        raise ValueError("unsupported manufacturing units or axes")
    translation = canvas_translation(reference)

    def canvas_bounds(outline):
        bounds = reference_bounds(outline, MIL_MM)
        return [value + shift for value, shift in zip(bounds, translation * 2, strict=True)]

    expected = canvas_bounds(reference["outline"])
    profile = area(physical["board_polygons_mm"])
    actual = profile.bounds
    if not all(map(isfinite, expected)):
        raise ValueError("nonfinite PCB outline")
    error = max(abs(a - b) for a, b in zip(expected, actual))
    if error > OUTLINE_TOL_MM:
        raise ValueError(f"board extent mismatch ({error:.6f} mm)")
    details = {}
    slots = physical.get("edge_slots_mm", [])
    cutouts = reference["outline"].get("cutouts", [])
    circles = [path for path in cutouts if path[0] == "CIRCLE"]
    if circles:
        details["round_cutout_drills"] = match_round_cutouts(
            circles, physical["drill_contacts"], translation)
        cutouts = [path for path in cutouts if path[0] != "CIRCLE"]
    if slots or cutouts:
        paths = reference["outline"]["polylines"]
        if (len(slots) != 1 or len(cutouts) != 1 or len(paths) != 1 or paths[0][0] != "R"
                or len(cutouts[0]) != 7 or cutouts[0][0] != "R" or cutouts[0][5:] != [0, 0]):
            raise ValueError("expected matching rectangular edge slot and board")
        slot = canvas_bounds({"lines": [], "arcs": [], "polylines": cutouts})
        diff = max(abs(a-b) for a, b in zip(slot, slots[0], strict=True))
        if not all(map(isfinite, slot)) or diff > OUTLINE_TOL_MM:
            raise ValueError("edge slot mismatch")
        radius = paths[0][6] * MIL_MM
        left, bottom, right, top = expected
        if not 0 <= 2 * radius < min(right-left, top-bottom):
            raise ValueError("invalid board corner radius")
        spec = box(left+radius, bottom+radius, right-radius, top-radius)
        if radius:
            spec = spec.buffer(radius, quad_segs=128)
        spec = spec.difference(box(*slot))
        deviation = spec.boundary.hausdorff_distance(profile.boundary)
        if not isfinite(deviation) or deviation > OUTLINE_TOL_MM:
            raise ValueError("edge slot profile mismatch")
        details.update(edge_slot_mm=slots[0], slot_error_mm=round(diff, 9),
                       profile_error_mm=round(deviation, 9))
    return {
        **details,
        "mm_per_mil": MIL_MM, "translation_mm": translation, "mirror_y": False,
        "reference_bounds_mm": [round(x, 9) for x in expected],
        "physical_bounds_mm": list(actual), "max_bounds_error_mm": round(error, 9),
        "bounds_tolerance_mm": OUTLINE_TOL_MM, "drill_center_tolerance_mm": DRILL_TOL_MM,
    }


def drill_center(drill):
    if drill["kind"] == "hole":
        return drill["at"]
    if drill["kind"] == "slot":
        return [(a + b) / 2 for a, b in zip(drill["start"], drill["end"], strict=True)]
    raise ValueError("unexpected drill kind")


class CopperIndex:
    def __init__(self, physical):
        self.islands = physical["islands"]
        self.tree = STRtree([area(i["polygons_mm"]) for i in self.islands])
        self.owners = {i["id"]: i["component"] for i in self.islands}
        self.layers = {i["id"]: i["layer"] for i in self.islands}
        components = [c["id"] for c in physical["components"]]
        declared = [(key, c["id"]) for c in physical["components"] for key in c["islands"]]
        if (len(self.owners) != len(self.islands) or len(set(components)) != len(components)
                or sorted(declared) != sorted(self.owners.items())
                or set(components) != set(self.owners.values())
                or not set(self.layers.values()) <= set(physical["summary"]["islands"])):
            raise ValueError("inconsistent island/component membership")
        self.drills = physical["drill_contacts"]
        for drill in self.drills:
            if type(drill["plated"]) is not bool or type(drill["bridges_layers"]) is not bool:
                raise ValueError("missing drill plating or contact data")
        self.centers = STRtree([Point(drill_center(d)) for d in self.drills])
        self.holes = None
        self.positions = {island["id"]: i for i, island in enumerate(self.islands)}

    def via_at_anchor(self, point, layer):
        """Only a unique plated via with a full rim on the requested side qualifies."""
        if self.holes is None:
            self.holes = STRtree([drill_area(d) for d in self.drills])
        indices = self.holes.query(point, predicate="within")
        if len(indices) != 1:
            return None
        i = indices[0]
        drill = self.drills[i]
        if not (drill["kind"] == "hole" and drill.get("via") is True and drill["plated"]
                and drill["bridges_layers"]):
            return None
        hits = [key for key in drill["touching_islands"] if self.layers[key] == layer]
        if len(hits) != 1:
            return None
        island = self.tree.geometries[self.positions[hits[0]]]
        if not island.covers(self.holes.geometries[i].boundary):
            return None
        return drill, hits

    def match(self, point, layer):
        drills, hits = [], []
        reason = None
        if layer == "multilayer":
            near = sorted(self.centers.query(point, predicate="dwithin", distance=DRILL_TOL_MM))
            drills = [self.drills[j] for j in near]
            hits = sorted({key for d in drills if d["plated"] for key in d["touching_islands"]})
            if not drills:
                reason = "no_centered_drill"
            elif len(drills) > 1:
                reason = "multiple_drills"
            elif not drills[0]["plated"]:
                reason = "nonplated_drill"
            elif not drills[0]["bridges_layers"] or not {"top_copper", "bottom_copper"} <= {
                    self.layers[key] for key in hits}:
                reason = "no_cross_layer_contact"
        elif layer in ("top_copper", "bottom_copper"):
            # Search only actual copper under the pad center, never a nearest net.
            hits = sorted(self.islands[j]["id"] for j in self.tree.query(point, predicate="intersects")
                          if self.islands[j]["layer"] == layer)
            if not hits:
                via = self.via_at_anchor(point, layer)
                if via is None:
                    reason = "no_copper_at_center"
                else:
                    drill, hits = via
                    drills = [drill]
        else:
            reason = "unsupported_layer"
        candidates = sorted({self.owners[key] for key in hits})
        if len(candidates) > 1:
            reason = "multiple_components"
        status = ("matched" if reason is None else
                  "ambiguous" if reason in ("multiple_drills", "multiple_components") else "unmatched")
        return {
            "status": status, "reason": reason,
            **({"method": "via_rim"} if layer != "multilayer" and drills else {}),
            "component": candidates[0] if status == "matched" else None,
            "candidate_components": candidates, "islands": hits,
            "drill_indices": [d["drill_index"] for d in drills],
            "drill_center_error_mm": [round(dist(point.coords[0], drill_center(d)), 9) for d in drills],
        }


def map_pads(reference, physical):
    transform = alignment(reference, physical)
    stack = reference["copper_layers"]
    layers = {layer["type"]: layer["id"] for layer in stack}
    expected = {"top_copper", "bottom_copper", *(f"inner_{i}" for i in range(1, len(stack)-1))}
    if (sorted(layer["type"] for layer in stack) != sorted(["TOP", "BOTTOM"] + ["SIGNAL"] * (len(stack)-2))
            or len({MULTILAYER, *(layer["id"] for layer in stack)}) != len(stack)+1
            or set(physical["summary"]["islands"]) != expected):
        raise ValueError("PCB copper stack does not match manufacturing layers")
    roles = {layers["TOP"]: "top_copper", layers["BOTTOM"]: "bottom_copper", MULTILAYER: "multilayer"}
    index = CopperIndex(physical)
    items = [(c["ref"], p) for c in reference["components"] for p in c["pads"]]
    if not items:
        raise ValueError("PCB reference has no pads")
    counts = Counter((ref, p["number"]) for ref, p in items)
    seen = Counter()
    mappings = []
    for ref, pad in items:
        number = pad["number"]
        seen[ref, number] += 1
        suffix = f"#{seen[ref, number]}" if counts[ref, number] > 1 else ""
        layer = roles.get(pad["layer"], "unknown")
        coords = [round(pad[k] * MIL_MM + shift, 9)
                  for k, shift in zip("xy", transform["translation_mm"], strict=True)]
        if not all(map(isfinite, coords)):
            raise ValueError("nonfinite pad anchor")
        match = index.match(Point(coords), layer)
        net = pad["net"]
        if net is not None and (not isinstance(net, str) or not net.strip()):
            raise ValueError("expected a nonempty PCB net name or null")
        mappings.append({
            "pad": f"{ref}.{number}{suffix}", "ref": ref, "number": number,
            "layer": layer, "layer_id": pad["layer"], "xy_mm": coords, "net": net, **match,
        })
    if len({p["pad"] for p in mappings}) != len(mappings):
        raise ValueError("duplicate pad identifiers")
    return transform, mappings
