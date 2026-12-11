"""Construct the finished two-dimensional copper from stage-two drawing commands."""

from itertools import groupby
from math import acos, atan2, ceil, cos, dist, isfinite, pi, sin, tau

from shapely import (
    LineString, MultiLineString, Point, Polygon, STRtree, box, build_area, make_valid,
    polygonize_full, set_precision, union_all,
)

GRID = 0.000001  # mm
SAGITTA = 0.0005  # mm, target chord error for each circular interpolation


def positive(value):
    if not isfinite(value) or value <= 0:
        raise ValueError("expected a positive dimension")
    return value


def step_angle(radius):
    return min(pi / 8, 2 * acos(max(0, 1 - SAGITTA / positive(radius))))


def segment_points(segment):
    a, b = tuple(segment["start"]), tuple(segment["end"])
    if segment["kind"] == "line":
        return [a, b]
    if segment["kind"] != "arc" or type(segment["clockwise"]) is not bool:
        raise ValueError("expected a line or directed arc")
    center = segment["center"]
    radius = (dist(a, center) + dist(b, center)) / 2
    start, end = (atan2(y - center[1], x - center[0]) for x, y in (a, b))
    sign = -1 if segment["clockwise"] else 1
    sweep = sign * (tau if a == b else ((end - start) * sign) % tau)
    steps = max(1, ceil(abs(sweep) / step_angle(radius)))
    points = [a]
    for i in range(1, steps):
        angle = start + sweep * i / steps
        points.append((center[0] + radius * cos(angle), center[1] + radius * sin(angle)))
    return [*points, b]


def board_area(objects, *, edge_slots=None):
    if not objects or any(obj["polarity"] != "dark" for obj in objects):
        raise ValueError("expected dark outline segments")
    lines = [set_precision(LineString(segment_points(obj)), GRID) for obj in objects]
    faces, cuts, dangles, invalid = polygonize_full(lines)
    if faces.is_empty or any(not part.is_empty for part in (cuts, dangles, invalid)):
        raise ValueError("board outline must form closed contours")
    # A milling rectangle may straddle an edge. Union would add its off-board
    # portion. Interpret only a single unambiguous crossing in benchmark mode.
    if len(faces.geoms) > 1 and STRtree(faces.geoms).query(list(faces.geoms), predicate="overlaps").size:
        outer, *others = sorted(faces.geoms, key=lambda p: p.area, reverse=True)
        if edge_slots is None or len(others) != 1 or outer.area == others[0].area:
            raise ValueError("ambiguous overlapping outline contours")
        slot = others[0]
        crossings = outer.boundary.intersection(slot.boundary)
        if (not slot.equals(slot.envelope) or not outer.overlaps(slot)
                or crossings.geom_type != "MultiPoint" or len(crossings.geoms) != 2):
            raise ValueError("unsupported crossing outline contours")
        edge_slots.append(list(slot.bounds))
        return outer.difference(slot)
    return set_precision(build_area(MultiLineString(lines)), GRID)


def polygons(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in geometry.geoms:
            yield from polygons(part)


def region(segments):
    points = []
    for segment in segments:
        path = segment_points(segment)
        if points and path[0] != points[-1]:
            raise ValueError("discontinuous region contour")
        points.extend(path if not points else path[1:])
    if not points or points[-1] != points[0]:
        raise ValueError("open region contour")
    contour = Polygon(points)
    # Retraced cut-ins can leave lines after repair. They carry no copper.
    return contour if contour.is_valid else union_all(list(polygons(make_valid(contour))))


def sweep(points, diameter):
    radius = positive(diameter) / 2
    axis = Point(points[0]) if len(set(map(tuple, points))) == 1 else LineString(points)
    return axis.buffer(radius, quad_segs=ceil(pi / 2 / step_angle(radius)))


def flash(obj):
    ap = obj["aperture"]
    x, y = obj["at"]
    if ap["shape"] == "circle":
        pad = sweep([(x, y)], ap["diameter"])
    elif ap["shape"] in ("obround", "rectangle"):
        w, h = positive(ap["width"]) / 2, positive(ap["height"]) / 2
        if ap["shape"] == "rectangle":
            pad = box(x - w, y - h, x + w, y + h)
        else:
            r = min(w, h)
            pad = sweep([(x - w + r, y - h + r), (x + w - r, y + h - r)], 2 * r)
    else:
        raise ValueError("unsupported flash shape")
    if "hole_diameter" in ap:
        pad = pad.difference(sweep([(x, y)], ap["hole_diameter"]))
    return pad


def draw(obj):
    if obj["kind"] == "region":
        return region(obj["segments"])
    if obj["kind"] == "flash":
        return flash(obj)
    ap = obj["aperture"]
    if ap["shape"] != "circle" or "hole_diameter" in ap:
        raise ValueError("only solid circular strokes are supported")
    return sweep(segment_points(obj), ap["diameter"])


def drill_area(obj):
    if type(obj["plated"]) is not bool or obj["kind"] not in ("hole", "slot"):
        raise ValueError("expected a hole or slot with explicit plating")
    points = [obj["at"]] if obj["kind"] == "hole" else [obj["start"], obj["end"]]
    return set_precision(sweep(points, obj["diameter"]), GRID)


def finished_copper(objects, board, removed):
    copper = set_precision(Polygon(), GRID)
    # Batch consecutive operations only. Later dark artwork can refill a clear.
    for polarity, group in groupby(objects, key=lambda obj: obj["polarity"]):
        shapes = union_all([set_precision(draw(obj), GRID) for obj in group])
        if polarity == "dark":
            copper = copper.union(shapes)
        elif polarity == "clear":
            copper = copper.difference(shapes)
        else:
            raise ValueError("unknown copper polarity")
    return copper.intersection(board).difference(removed)
