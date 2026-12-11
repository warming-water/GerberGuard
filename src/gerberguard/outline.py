"""JLCEDA single-segment board outlines and conservative endpoint pairing."""

from collections import Counter
from math import dist, isfinite, radians, tan

from gerberguard.manufacturing import centerline_bounds

GAP_MM = 0.003


def close_gaps(segments):
    """Move only pairs of unambiguous dangling outline endpoints to their midpoint."""
    counts = Counter(tuple(s[k]) for s in segments for k in ("start", "end"))
    ends = [p for p, n in counts.items() if n == 1]
    paired = {}
    changes = []
    for p in ends:
        matches = [q for q in ends if p != q and dist(p, q) <= GAP_MM]
        if len(matches) != 1:
            raise ValueError("open or ambiguous board outline endpoints")
        q = matches[0]
        if p not in paired:
            paired[p] = paired[q] = tuple((a+b)/2 for a, b in zip(p, q, strict=True))
            changes.append({"endpoints_mm": [p, q], "gap_mm": round(dist(p, q), 9)})
    for s in segments:
        a, b = tuple(s["start"]), tuple(s["end"])
        if a != b and paired.get(a, a) == paired.get(b, b):
            raise ValueError("outline pairing would collapse a segment")
        s.update(start=paired.get(a, a), end=paired.get(b, b))
    return changes


def reference_bounds(outline, scale):
    paths = outline["polylines"]
    if outline["arcs"] or outline["lines"] or not paths:
        raise ValueError("unsupported PCB outline primitives")
    if len(paths) == 1 and paths[0][0] == "R":
        _, left, top, width, height, angle, *_ = paths[0]
        if angle != 0 or width <= 0 or height <= 0:
            raise ValueError("unsupported PCB outline or rotation")
        return [v * scale for v in (left, top - height, left + width, top)]
    segments = []
    for path in paths:
        if len(path) == 5 and path[2] == "L":
            angle = None
        elif len(path) == 6 and path[2] in ("ARC", "CARC") and 0 < abs(path[3]) < 360:
            angle = path[3]
        else:
            raise ValueError("unsupported PCB polyline")
        x, y, u, v = (path[i] * scale for i in (0, 1, -2, -1))
        if not all(map(isfinite, (x, y, u, v))) or (x, y) == (u, v):
            raise ValueError("invalid PCB outline segment")
        segment = {"kind": "line", "start": (x, y), "end": (u, v)}
        if angle is not None:
            k = 0.5 / tan(radians(angle) / 2)
            center = ((x+u)/2 - (v-y)*k, (y+v)/2 + (u-x)*k)
            segment.update(kind="arc", clockwise=angle < 0, center=center)
        segments.append(segment)
    bounds = centerline_bounds(segments)
    close_gaps(segments)
    return [v for point in bounds for v in point]
