"""Map CAD pad anchors to copper without using the expected net names."""

from collections import Counter
from math import dist, isfinite

from shapely import MultiPolygon, Point, STRtree

MIL_MM = 0.0254
OUTLINE_TOL_MM = 0.005
DRILL_TOL_MM = 0.005
MULTILAYER = 12  # JLCEDA Pro multilayer pad


def area(polygons):
    shape = MultiPolygon([(rings[0], rings[1:]) for rings in polygons])
    if shape.is_empty or not shape.is_valid:
        raise ValueError("empty or invalid physical polygon")
    return shape


def alignment(reference, physical):
    """Check the shared data origin against both independent board extents."""
    if reference["schema_version"] != 1 or physical["schema_version"] != 1:
        raise ValueError("expected schema version 1 for both inputs")
    system = reference["coordinate_system"]
    offset = system["canvas_origin_offset"]
    if (system["unit"] != "mil" or system["origin"] != "pcb_data_origin"
            or offset["offsetX"] != 0 or offset["offsetY"] != 0 or physical["unit"] != "mm"
            or physical["axes"] != "manufacturing X right, Y up; original origin retained"):
        raise ValueError("unsupported units, axes or origin offset")
    outline = reference["outline"]
    if len(outline["polylines"]) != 1 or outline["arcs"] or outline["lines"]:
        raise ValueError("expected a single rectangular PCB outline")
    kind, left, top, width, height, angle, *_ = outline["polylines"][0]
    if kind != "R" or angle != 0 or width <= 0 or height <= 0:
        raise ValueError("unsupported PCB outline or rotation")
    expected = [v * MIL_MM for v in (left, top - height, left + width, top)]
    actual = area(physical["board_polygons_mm"]).bounds
    if not all(map(isfinite, expected)):
        raise ValueError("nonfinite PCB outline")
    error = max(abs(a - b) for a, b in zip(expected, actual))
    if error > OUTLINE_TOL_MM:
        raise ValueError(f"board extent mismatch ({error:.6f} mm)")
    return {
        "mm_per_mil": MIL_MM, "translation_mm": [0, 0], "mirror_y": False,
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
                or not set(self.layers.values()) <= {"top_copper", "bottom_copper"}):
            raise ValueError("inconsistent island/component membership")
        self.drills = physical["drill_contacts"]
        for drill in self.drills:
            if type(drill["plated"]) is not bool or type(drill["bridges_layers"]) is not bool:
                raise ValueError("missing drill plating or contact data")
        self.centers = STRtree([Point(drill_center(d)) for d in self.drills])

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
            elif not drills[0]["bridges_layers"] or len({self.layers[key] for key in hits}) != 2:
                reason = "no_cross_layer_contact"
        elif layer in ("top_copper", "bottom_copper"):
            # Search only actual copper under the pad center, never a nearest net.
            hits = sorted(self.islands[j]["id"] for j in self.tree.query(point, predicate="intersects")
                          if self.islands[j]["layer"] == layer)
            if not hits:
                reason = "no_copper_at_center"
        else:
            reason = "unsupported_layer"
        candidates = sorted({self.owners[key] for key in hits})
        if len(candidates) > 1:
            reason = "multiple_components"
        status = ("matched" if reason is None else
                  "ambiguous" if reason in ("multiple_drills", "multiple_components") else "unmatched")
        return {
            "status": status, "reason": reason,
            "component": candidates[0] if status == "matched" else None,
            "candidate_components": candidates, "islands": hits,
            "drill_indices": [d["drill_index"] for d in drills],
            "drill_center_error_mm": [round(dist(point.coords[0], drill_center(d)), 9) for d in drills],
        }


def map_pads(reference, physical):
    transform = alignment(reference, physical)
    layers = {layer["type"]: layer["id"] for layer in reference["copper_layers"]}
    if (len(reference["copper_layers"]) != 2 or set(layers) != {"TOP", "BOTTOM"}
            or len({*layers.values(), MULTILAYER}) != 3):
        raise ValueError("expected two distinct copper layers")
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
        coords = [round(pad[k] * MIL_MM, 9) for k in ("x", "y")]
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
