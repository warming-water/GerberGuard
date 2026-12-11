"""Reconstruct physical components without any CAD or netlist input."""

from collections import Counter, defaultdict
from colorsys import hls_to_rgb

from shapely import STRtree, union_all

from gerberguard import copper

LAYERS = ("top_copper", "bottom_copper")


def connected_groups(nodes, links):
    """Each link is a list of nodes joined by a contact or a plated barrel."""
    neighbors = defaultdict(set)
    for link in links:
        for node in link[1:]:
            neighbors[link[0]].add(node)
            neighbors[node].add(link[0])
    seen = set()
    for first in nodes:
        if first in seen:
            continue
        group, stack = set(), [first]
        while stack:
            node = stack.pop()
            if node not in group:
                group.add(node)
                stack.extend(neighbors[node] - group)
        seen.update(group)
        yield sorted(group)


def layer_islands(geometry):
    parts = list(copper.polygons(geometry))
    tree = STRtree(parts)
    # Boolean union may keep point-touching polygons as separate parts.
    touching = ([i, int(j)] for i, p in enumerate(parts)
                for j in tree.query(p, predicate="intersects") if j > i)
    islands = [union_all([parts[i] for i in group]).normalize()
               for group in connected_groups(range(len(parts)), touching)]
    return sorted(islands, key=lambda g: (-g.area, g.bounds, g.wkb))


def color(index):
    if index == 0:
        return "#38637a"
    hue = (0.04 + (index - 1) * 0.381966) % 1
    rgb = hls_to_rgb(hue, (0.62, 0.52, 0.70)[index % 3], 0.90)
    return "#" + "".join(f"{round(255 * channel):02x}" for channel in rgb)


def coordinates(geometry):
    """MultiPolygon layout: polygons -> exterior then holes -> closed XY rings."""
    return [[[[round(x, 6), round(y, 6)] for x, y in ring.coords]
             for ring in (p.exterior, *p.interiors)] for p in copper.polygons(geometry)]


def reconstruct(geometry: dict) -> dict:
    if geometry["schema_version"] != 1 or geometry["unit"] != "mm":
        raise ValueError("expected geometry schema 1 in mm")
    layers = geometry["layers"]
    board = copper.board_area(layers["board_outline"]["objects"])
    drills = geometry["drill"]["objects"]
    holes = [copper.drill_area(obj) for obj in drills]
    removed = union_all(holes)
    shapes, roles = {}, {}
    for role in LAYERS:
        finished = copper.finished_copper(layers[role]["objects"], board, removed)
        for i, island in enumerate(layer_islands(finished), 1):
            key = f"{role[0].upper()}{i:03}"
            shapes[key], roles[key] = island, role

    keys = list(shapes)
    tree = STRtree(list(shapes.values()))
    contacts = []
    for i, (obj, hole) in enumerate(zip(drills, holes, strict=True), 1):
        # A tangent point alone is not a length of metal on the plated wall.
        wall = hole.boundary
        hits = sorted(keys[j] for j in tree.query(wall) if shapes[keys[j]].intersection(wall).length > 0)
        location = {"at": obj["at"]} if obj["kind"] == "hole" else {"start": obj["start"], "end": obj["end"]}
        contacts.append({
            "drill_index": i, "kind": obj["kind"], "plated": obj["plated"],
            "diameter": obj["diameter"], **location,
            "touching_islands": hits,
            "bridges_layers": obj["plated"] and len({roles[key] for key in hits}) == 2,
        })

    links = (entry["touching_islands"] for entry in contacts if entry["plated"])
    groups = sorted(connected_groups(keys, links), key=lambda g: (-sum(shapes[k].area for k in g), g))
    components, owners = [], {}
    drills_by_island = defaultdict(list)
    for contact in contacts:
        if contact["plated"] and contact["touching_islands"]:
            # All hits on this barrel belong to the same connected group.
            drills_by_island[contact["touching_islands"][0]].append(contact["drill_index"])
    for i, group in enumerate(groups):
        name = f"C{i + 1:03}"
        owners.update(dict.fromkeys(group, name))
        components.append({
            "id": name, "color": color(i), "islands": group,
            "layers": [role for role in LAYERS if any(roles[k] == role for k in group)],
            "area_mm2": round(sum(shapes[k].area for k in group), 8),
            "plated_drills": sorted(index for key in group for index in drills_by_island[key]),
        })

    counts = Counter(roles.values())
    return {
        "schema_version": 1, "unit": "mm",
        "axes": geometry.get("axes", "X right, Y up"),
        "grid_mm": copper.GRID, "chord_target_mm": copper.SAGITTA,
        "board_polygons_mm": coordinates(board),
        "summary": {
            "islands": {role: counts[role] for role in LAYERS},
            "components": len(groups),
            "cross_layer_components": sum(len(c["layers"]) == 2 for c in components),
            "bridging_drills": sum(d["bridges_layers"] for d in contacts),
            "plated_drills": sum(d["plated"] for d in contacts),
            "nonplated_drills": sum(not d["plated"] for d in contacts),
        },
        "components": components,
        "drill_contacts": contacts,
        "islands": [{
            "id": key, "layer": roles[key], "component": owners[key],
            "area_mm2": round(shape.area, 8), "bounds_mm": [round(x, 6) for x in shape.bounds],
            "polygons_mm": coordinates(shape),
        } for key, shape in shapes.items()],
    }
