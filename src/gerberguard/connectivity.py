"""Reconstruct physical components without any CAD or netlist input."""

from collections import Counter, defaultdict
from colorsys import hls_to_rgb

from shapely import LineString, STRtree, set_precision, union_all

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


def wall_contacts(shapes, holes):
    # Copper has already been drilled. Only its boundary can touch a hole wall.
    # Index short runs to avoid intersecting a whole plane for every via.
    boundaries, owners = [], []
    for key, shape in shapes.items():
        for polygon in copper.polygons(shape):
            for ring in (polygon.exterior, *polygon.interiors):
                coords = ring.coords
                for start in range(0, len(coords)-1, 64):
                    line = LineString(coords[start:start+65])
                    boundaries.append(set_precision(line, copper.GRID, mode="pointwise"))
                    owners.append(key)
    tree = STRtree(boundaries)
    for hole in holes:
        wall = hole.boundary
        hits = set()
        for j in tree.query(wall):
            if owners[j] not in hits and boundaries[j].intersection(wall).length > 0:
                hits.add(owners[j])
        yield sorted(hits)


def reconstruct(geometry: dict, *, through_stack=False) -> dict:
    if geometry["schema_version"] != 1 or geometry["unit"] != "mm":
        raise ValueError("expected geometry schema 1 in mm")
    layers = geometry["layers"]
    if len(layers) > 3 and not through_stack:
        raise ValueError("inner copper requires the benchmark command")
    edge_slots = []
    board = copper.board_area(layers["board_outline"]["objects"],
                              edge_slots=edge_slots if through_stack else None)
    drills = geometry["drill"]["objects"]
    holes = [copper.drill_area(obj) for obj in drills]
    removed = union_all(holes)
    shapes, roles = {}, {}
    inner = [f"inner_{i+1}" for i in range(len(layers) - 3)]
    stack = [LAYERS[0], *inner, LAYERS[1]]
    if set(layers) != {*stack, "board_outline"}:
        raise ValueError("inconsistent copper stack")
    for role in stack:
        finished = copper.finished_copper(layers[role]["objects"], board, removed)
        for i, island in enumerate(layer_islands(finished), 1):
            prefix = f"I{role[6:]}-" if role in inner else role[0].upper()
            key = f"{prefix}{i:03}"
            shapes[key], roles[key] = island, role

    keys = list(shapes)
    contacts = []
    for i, (obj, hits) in enumerate(zip(drills, wall_contacts(shapes, holes), strict=True), 1):
        location = {"at": obj["at"]} if obj["kind"] == "hole" else {"start": obj["start"], "end": obj["end"]}
        contacts.append({
            "drill_index": i, "kind": obj["kind"], "plated": obj["plated"],
            "diameter": obj["diameter"], **location,
            **({"via": True} if through_stack and obj.get("via") is True else {}),
            "touching_islands": hits,
            "bridges_layers": obj["plated"] and len({roles[key] for key in hits}) >= 2,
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
            "layers": [role for role in stack if any(roles[k] == role for k in group)],
            "area_mm2": round(sum(shapes[k].area for k in group), 8),
            "plated_drills": sorted(index for key in group for index in drills_by_island[key]),
        })

    counts = Counter(roles.values())
    return {
        "schema_version": 1, "unit": "mm",
        "axes": geometry.get("axes", "X right, Y up"),
        "grid_mm": copper.GRID, "chord_target_mm": copper.SAGITTA,
        "board_polygons_mm": coordinates(board),
        **({"edge_slots_mm": edge_slots} if edge_slots else {}),
        "summary": {
            "islands": {role: counts[role] for role in stack},
            "components": len(groups),
            "cross_layer_components": sum(len(c["layers"]) >= 2 for c in components),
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
