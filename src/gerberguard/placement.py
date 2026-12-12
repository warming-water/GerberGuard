"""JLCEDA Pro CPL checks in board coordinates. Keep measured and inferred pin 1 separate."""

import csv
from io import StringIO
from math import atan2, cos, degrees, dist, isfinite, radians, sin

from gerberguard.mapping import MIL_MM, canvas_translation

XY_TOL = 0.005  # mm, CAD and TSV quantization
ANGLE_TOL = 0.1  # degrees
# Bounded allowance for short Ref-to-Pad vectors in rounded JLCEDA exports.
SHORT_VECTOR_MM = 1.0
VECTOR_TOL_MM = 0.0025
DIRECTION_CAP_DEG = 0.5
REQUIRED = {"Designator", "Rotation", "Layer", "Footprint", "Ref X", "Ref Y", "Pad X", "Pad Y", "Mid X", "Mid Y"}


def number(value):
    value = float(value)
    if not isfinite(value):
        raise ValueError("non-finite CPL or CAD value")
    return value


def xy(row, prefix):
    values = [row[f"{prefix} {axis}"] for axis in "XY"]
    if not all(v.endswith("mm") for v in values):
        raise ValueError(f"expected millimeters for {prefix}")
    return [number(v[:-2]) for v in values]


def parse_cpl(data):
    reader = csv.DictReader(StringIO(data.decode("utf-16"), newline=""), delimiter="\t", strict=True)
    fields = reader.fieldnames or []
    if not REQUIRED.issubset(fields) or len(fields) != len(set(fields)):
        raise ValueError("missing or duplicated CPL headers")
    entries = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"invalid column count at CPL line {reader.line_num}")
        ref = row["Designator"].strip()
        if not ref or ref in entries or row["Layer"] not in ("T", "B"):
            raise ValueError(f"invalid layer or duplicate/empty CPL designator at line {reader.line_num}")
        entries[ref] = {
            "line": reader.line_num, "side": row["Layer"], "rotation_deg": number(row["Rotation"]),
            "footprint": row["Footprint"], "ref_mm": xy(row, "Ref"), "mid_mm": xy(row, "Mid"),
            "pad_mm": xy(row, "Pad"),
        }
    if not entries:
        raise ValueError("empty CPL")
    return entries


def delta(angle):
    return round((angle + 180) % 360 - 180, 9) or 0.0


def anchor(obj, translation):
    return [round(number(obj[k]) * MIL_MM + shift, 9) for k, shift in zip("xy", translation, strict=True)]


def bearing(origin, target):
    return degrees(atan2(target[1] - origin[1], target[0] - origin[0]))


def check_part(part, row, side, translation=(0, 0)):
    ref = part["ref"]
    origin = anchor(part, translation)
    rotation = round(number(part["rotation_deg"]), 9) % 360
    offset = delta(row["rotation_deg"] - rotation)
    issues = []
    result = {
        "ref": ref, "side": side, "expected_deg": rotation, "cpl": row,
        "rotation_delta_deg": offset, "origin_mm": origin, "issues": issues, "pin1": None,
    }
    for problem, condition in [
        ("side", side != row["side"]), ("footprint", part["footprint"] != row["footprint"]),
        ("reference_position", dist(origin, row["ref_mm"]) > XY_TOL),
        ("rotation", abs(offset) > ANGLE_TOL),
    ]:
        if condition:
            issues.append(problem)
    pins = [p for p in part["pads"] if p["number"] == "1"]
    if len(pins) != 1 or dist(origin, anchor(pins[0], translation)) <= XY_TOL:
        issues.append("pin1_unresolved")
        return result

    pin = anchor(pins[0], translation)
    # Pad X/Y is an independent field. Changing only Rotation must not move this evidence.
    recorded = row["pad_mm"]
    error = dist(pin, recorded)
    if error > XY_TOL:
        issues.append("pin1_position")
    if dist(recorded, row["ref_mm"]) <= XY_TOL:
        issues.append("pin1_unresolved")
        return result
    recorded_delta = delta(bearing(row["ref_mm"], recorded) - bearing(origin, pin))
    dx, dy = (pin[i] - origin[i] for i in (0, 1))
    observed = [recorded[i] - row["ref_mm"][i] for i in (0, 1)]
    residual = dist((dx, dy), observed)
    within_resolution = (not issues and dist(origin, pin) < SHORT_VECTOR_MM
                         and residual <= VECTOR_TOL_MM
                         and ANGLE_TOL < abs(recorded_delta) <= DIRECTION_CAP_DEG)
    if abs(recorded_delta) > ANGLE_TOL and not within_resolution:
        issues.append("pin1_direction")
    a = radians(offset)
    projected = [round(row["ref_mm"][0] + dx * cos(a) - dy * sin(a), 9),
                 round(row["ref_mm"][1] + dx * sin(a) + dy * cos(a), 9)]
    result["pin1"] = {
        "pad": f"{ref}.1", "expected_mm": pin, "recorded_mm": recorded,
        "recorded_error_mm": round(error, 9), "recorded_delta_deg": recorded_delta,
        "expected_direction_deg": round(bearing(origin, pin), 9),
        "projected_mm": projected, "projected_delta_deg": offset,
        "projected_error_mm": round(dist(pin, projected), 9),
    }
    if within_resolution:
        result["pin1"]["within_resolution"] = {
            "vector_error_mm": round(residual, 9), "vector_tolerance_mm": VECTOR_TOL_MM,
            "direction_cap_deg": DIRECTION_CAP_DEG,
        }
    return result


def check_placement(reference, rows):
    faces = {"TOP": "T", "BOTTOM": "B"}
    sides = {layer["id"]: faces[layer["type"]] for layer in reference["copper_layers"]
             if layer["type"] in faces}
    if len(sides) != 2 or set(sides.values()) != {"T", "B"}:
        raise ValueError("expected distinct top and bottom assembly layers")
    parts = {part["ref"]: part for part in reference["components"]}
    if not parts or len(parts) != len(reference["components"]):
        raise ValueError("empty PCB or duplicate designators")
    translation = canvas_translation(reference)
    checks = [check_part(part, rows[ref], sides[part["layer"]], translation)
              for ref, part in parts.items() if ref in rows]
    missing, extra = sorted(parts.keys() - rows.keys()), sorted(rows.keys() - parts.keys())
    differences = [p["ref"] for p in checks if any(i != "pin1_unresolved" for i in p["issues"])]
    unresolved = [p["ref"] for p in checks if "pin1_unresolved" in p["issues"]]
    return {
        "verdict": "different" if differences or missing or extra else "incomplete" if unresolved else "equivalent",
        "xy_tolerance_mm": XY_TOL, "angle_tolerance_deg": ANGLE_TOL, "parts": len(parts),
        "rows": len(rows), "matched": len(checks), "pin1_checked": len(checks) - len(unresolved),
        "rotation_errors": [p["ref"] for p in checks if "rotation" in p["issues"]],
        "different": differences, "unresolved": unresolved, "missing": missing, "extra": extra, "checks": checks,
    }


def rotated_copy(data, ref):
    """Change one Rotation cell of the UTF-16 JLCEDA export, preserving all other bytes."""
    rows = parse_cpl(data)
    if ref not in rows or not data.startswith(b"\xff\xfe"):
        raise ValueError("rotation control requires an existing designator and UTF-16LE BOM")
    lines = data[2:].decode("utf-16-le").splitlines(keepends=True)
    column = lines[0].rstrip("\r\n").split("\t").index("Rotation")
    index = rows[ref]["line"] - 1
    cells = lines[index].split("\t")
    angle = (rows[ref]["rotation_deg"] + 90) % 360
    cells[column] = f'"{angle:.12g}"'
    lines[index] = "\t".join(cells)
    changed = data[:2] + "".join(lines).encode("utf-16-le")
    rows[ref]["rotation_deg"] = angle
    if parse_cpl(changed) != rows:
        raise ValueError("control would alter other CPL fields")
    return changed
