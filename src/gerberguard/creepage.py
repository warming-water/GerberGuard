"""Exact planar path between two circular electrodes around one round-ended through slot."""

from math import acos, atan2, ceil, cos, dist, isfinite, pi, sin, tau

from shapely import LineString, Point, box

from gerberguard.manufacturing import ExcellonFile, drill_object, input_format, parse_file

SLOT_TOL = 0.005


def read_slot(data):
    text = data.decode("utf-8-sig")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if (not lines or lines[-1] != "M30" or lines.count("M30") != 1 or "M48" not in lines
            or ";TYPE=NON_PLATED" not in lines or ";TYPE=PLATED" in lines):
        raise ValueError("expected a complete explicitly non-plated Excellon program")
    file, _ = parse_file(ExcellonFile, text, "isolation_NPTH.drl", plated=False)
    input_format(file)
    features = [drill_object(obj) for obj in file.objects]
    if len(features) > 1 or any(d["plated"] or d["kind"] != "slot" for d in features):
        raise ValueError("sample supports at most one non-plated straight slot")
    return features[0] if features else None


def along(start, end, distance):
    length = dist(start, end)
    return [a + (b - a) * distance / length for a, b in zip(start, end, strict=True)]


def positive(value):
    if not isfinite(value) or value <= 0:
        raise ValueError("expected a positive finite dimension")
    return value


def coords(point):
    if len(point) != 2 or not all(map(isfinite, point)):
        raise ValueError("expected finite XY coordinates")
    return point


class Capsule:
    """Arc length s begins at the right side of the start cap, walking CCW."""

    def __init__(self, slot):
        self.a, self.b = coords(slot["start"]), coords(slot["end"])
        self.r = positive(slot["diameter"]) / 2
        self.length = positive(dist(self.a, self.b))
        self.axis = LineString([self.a, self.b])
        self.angle = atan2(self.b[1] - self.a[1], self.b[0] - self.a[0])
        self.perimeter = 2 * self.length + tau * self.r

    def tangents(self, point):
        for center, start_angle, offset in [
            (self.b, self.angle - pi / 2, self.length),
            (self.a, self.angle + pi / 2, 2 * self.length + pi * self.r),
        ]:
            bearing = atan2(point[1] - center[1], point[0] - center[0])
            alpha = acos(self.r / dist(point, center))
            for angle in (bearing - alpha, bearing + alpha):
                arc = (angle - start_angle) % tau
                if arc > tau - 1e-12:
                    arc = 0
                # Keep only the exposed half of each end circle.
                if arc <= pi + 1e-12:
                    yield offset + self.r * min(arc, pi)

    def at(self, s):
        s %= self.perimeter
        length, half = self.length, pi * self.r
        if s <= length:
            center, angle = along(self.a, self.b, s), self.angle - pi / 2
        elif s <= length + half:
            center, angle = self.b, self.angle - pi / 2 + (s - length) / self.r
        elif s <= 2 * length + half:
            center, angle = along(self.b, self.a, s - length - half), self.angle + pi / 2
        else:
            center, angle = self.a, self.angle + pi / 2 + (s - 2 * length - half) / self.r
        return [center[0] + self.r * cos(angle), center[1] + self.r * sin(angle)]

    def detour(self, a, b):
        routes = []
        for start in self.tangents(a):
            for end in self.tangents(b):
                forward = (end - start) % self.perimeter
                step = forward if forward <= self.perimeter / 2 else forward - self.perimeter
                length = dist(a, self.at(start)) + abs(step) + dist(b, self.at(end))
                routes.append((length, start, step))
        length, start, step = min(routes)
        # Sampling is for illustration only. Length above uses exact arc lengths.
        count = max(1, ceil(180 * abs(step) / self.perimeter))
        points = [self.at(start + step * i / count) for i in range(count + 1)]
        return length, points, abs(step)


def check_slot(case, data):
    if case["schema_version"] != 1 or case["unit"] != "mm":
        raise ValueError("expected slot schema 1 in mm")
    bounds = case["board_mm"]
    if (len(bounds) != 4 or not all(map(isfinite, bounds))
            or bounds[0] >= bounds[2] or bounds[1] >= bounds[3]):
        raise ValueError("invalid rectangular board")
    board = box(*bounds)
    first, second = case["electrodes"]
    a, b = coords(first["center"]), coords(second["center"])
    ra, rb = positive(first["radius"]), positive(second["radius"])
    if first["id"] == second["id"] or dist(a, b) <= ra + rb:
        raise ValueError("expected two distinct, separated circular electrodes")
    for center, radius in [(a, ra), (b, rb)]:
        if not board.contains(Point(center)) or board.boundary.distance(Point(center)) <= radius:
            raise ValueError("electrode must lie inside the board")

    expected, actual = case["expected_slot"], read_slot(data)
    issues = []
    if actual is None:
        issues.append("missing_slot")
    else:
        error = min(max(dist(start, expected["start"]), dist(end, expected["end"]))
                    for start, end in [(actual["start"], actual["end"]), (actual["end"], actual["start"])])
        if error > SLOT_TOL or abs(actual["diameter"] - expected["diameter"]) > SLOT_TOL:
            issues.append("slot_geometry")

    length, boundary, arc_length = dist(a, b), [], 0
    for feature in (expected, actual):
        if feature is None:
            continue
        slot = Capsule(feature)
        if not board.contains(slot.axis) or board.boundary.distance(slot.axis) <= slot.r:
            raise ValueError("slot must lie inside the board")
        if any(slot.axis.distance(Point(p)) <= r + slot.r for p, r in [(a, ra), (b, rb)]):
            raise ValueError("slot overlaps an electrode")
        if feature is actual and slot.axis.distance(LineString([a, b])) < slot.r:
            length, boundary, arc_length = slot.detour(a, b)

    # Truncate the shortest center path at the circular copper edges.
    path = [along(a, boundary[0] if boundary else b, ra), *boundary,
            along(b, boundary[-1] if boundary else a, rb)]
    minimum = positive(case["minimum_path_mm"])
    distance = length - ra - rb
    if distance < minimum - 1e-10:
        issues.append("below_minimum")
    return {
        "verdict": "different" if issues else "equivalent", "issues": issues,
        "case": case, "actual_slot": actual, "slot_tolerance_mm": SLOT_TOL,
        "distance_mm": round(distance, 9), "margin_mm": round(distance - minimum, 9),
        "boundary_length_mm": round(arc_length, 9),
        "path_preview_mm": [[round(x, 8), round(y, 8)] for x, y in path],
    }
