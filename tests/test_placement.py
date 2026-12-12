import csv
from io import StringIO
import json
from pathlib import Path

import pytest

from gerberguard.placement import check_placement, delta, parse_cpl, rotated_copy

E0 = Path(__file__).resolve().parents[1] / "examples" / "E0_usb_hub"
CPL = (E0 / "manufacturing" / "cpl.tsv").read_bytes()
PCB = (E0 / "design" / "pcb-reference.json").read_bytes()


def check(rows):
    return check_placement(json.loads(PCB), rows)


def test_real_cpl_matches_pin_one_on_both_sides():
    rows = parse_cpl(CPL)
    report = check(rows)
    assert report["verdict"] == "equivalent"
    assert report["parts"] == report["matched"] == report["pin1_checked"] == 25
    assert sum(row["side"] == "B" for row in rows.values()) == 8
    assert rows["LED1"]["mid_mm"] != rows["LED1"]["ref_mm"]
    assert all(p["rotation_delta_deg"] == 0 and p["pin1"]["recorded_error_mm"] < 0.002
               for p in report["checks"])
    assert max(abs(p["pin1"]["recorded_delta_deg"]) for p in report["checks"]) < 0.067


def test_canvas_translation_applies_to_both_sides_and_preserves_rotation_control():
    ref = json.loads(PCB)
    ref["coordinate_system"]["canvas_origin_offset"].update(offsetX=120.5, offsetY=-80.25)
    for part in ref["components"]:
        for anchor in [part, *part["pads"]]:
            anchor["x"] += 120.5
            anchor["y"] -= 80.25
    rows = parse_cpl(CPL)
    assert check_placement(ref, rows) == check(rows)
    changed = parse_cpl(rotated_copy(CPL, "U1"))
    assert check_placement(ref, changed)["rotation_errors"] == ["U1"]


def test_u1_change_is_one_cell_and_locates_pin_one():
    changed = rotated_copy(CPL, "U1")
    def cells(data):
        return list(csv.reader(StringIO(data.decode("utf-16")), delimiter="\t"))
    before, after = cells(CPL), cells(changed)
    assert [(a[0], before[0][i], old, new) for a, b in zip(before, after, strict=True)
            for i, (old, new) in enumerate(zip(a, b, strict=True)) if old != new] == [
        ("U1", "Rotation", "90", "180")
    ]
    report = check(parse_cpl(changed))
    assert report["verdict"] == "different" and report["rotation_errors"] == report["different"] == ["U1"]
    target = next(p for p in report["checks"] if p["ref"] == "U1")
    assert target["issues"] == ["rotation"]
    assert target["rotation_delta_deg"] == target["pin1"]["projected_delta_deg"] == 90
    assert target["pin1"]["pad"] == "U1.1"
    assert target["pin1"]["recorded_mm"] == [13.54, -57.15]
    assert target["pin1"]["projected_mm"] == [15.113, -49.83226]
    assert target["pin1"]["projected_error_mm"] == pytest.approx(7.484739155)


def test_pin_field_only_and_rotation_wrap_are_independent():
    rows = parse_cpl(CPL)
    rows["C6"]["rotation_deg"] = -270
    rows["C5"]["rotation_deg"] = -90
    rows["U1"]["pad_mm"] = [15.113, -49.83226]
    report = check(rows)
    assert report["different"] == ["U1"] and not report["rotation_errors"]
    target = next(p for p in report["checks"] if p["ref"] == "U1")
    assert target["issues"] == ["pin1_position", "pin1_direction"]
    assert target["pin1"]["recorded_delta_deg"] == pytest.approx(90)
    assert delta(359.99) == -0.01 and delta(-359.99) == 0.01


def test_missing_extra_side_and_reference_position():
    rows = parse_cpl(CPL)
    rows["NEW"] = rows.pop("C1")
    rows["C6"]["side"] = "T"
    rows["LED1"]["ref_mm"] = rows["LED1"]["mid_mm"]
    report = check(rows)
    assert report["missing"] == ["C1"] and report["extra"] == ["NEW"]
    assert report["different"] == ["C6", "LED1"]
    assert "reference_position" in next(p["issues"] for p in report["checks"] if p["ref"] == "LED1")


def test_no_unique_pin_is_incomplete():
    ref = json.loads(PCB)
    ref["components"][0]["pads"][0]["number"] = "A"
    result = check_placement(ref, parse_cpl(CPL))
    assert result["unresolved"] == ["C1"] and result["verdict"] == "incomplete"


@pytest.mark.parametrize("change", ["duplicate", "nan", "unit", "header"])
def test_invalid_cpl_is_rejected(change):
    raw = CPL.decode("utf-16")
    if change == "duplicate":
        raw += "\n" + raw.splitlines()[1] + "\n"
    elif change == "nan":
        raw = raw.replace('"180"', '"NaN"', 1)
    elif change == "unit":
        raw = raw.replace("3.397mm", "3.397mil", 1)
    else:
        raw = raw.replace("Rotation", "Layer", 1)
    with pytest.raises(ValueError):
        parse_cpl(raw.encode("utf-16"))
