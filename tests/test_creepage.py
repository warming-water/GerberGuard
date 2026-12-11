import json
from math import asin, atan2, dist, sqrt
from pathlib import Path

import pytest

from gerberguard.creepage import check_slot

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "isolation_slot"
PRESENT = (SAMPLE / "present_NPTH.drl").read_bytes()
MISSING = (SAMPLE / "missing_NPTH.drl").read_bytes()


@pytest.fixture
def case():
    return json.loads((SAMPLE / "case.json").read_bytes())


def test_closed_form_distance_and_one_command_deletion(case):
    assert [line for line in PRESENT.splitlines() if b"G85" not in line] == MISSING.splitlines()
    result = check_slot(case, PRESENT)
    # Symmetry gives two equal tangents plus the arc subtending twice the half angle.
    theta = atan2(4, 5) + asin(1 / sqrt(41))
    assert result["distance_mm"] == pytest.approx(2 * (sqrt(40) + theta - 1), abs=1e-8)
    assert result["boundary_length_mm"] == pytest.approx(2 * theta, abs=1e-8)
    assert result["verdict"] == "equivalent"
    path = result["path_preview_mm"]
    assert dist(path[0], [5, 8]) == pytest.approx(1)
    assert dist(path[-1], [15, 8]) == pytest.approx(1)
    absent = check_slot(case, MISSING)
    assert absent["issues"] == ["missing_slot", "below_minimum"]
    assert absent["distance_mm"] == 8 and absent["margin_mm"] == -2
    assert absent["path_preview_mm"] == [[6, 8], [14, 8]]


def test_slot_shape_and_minimum_are_independent(case):
    case["minimum_path_mm"] = 8
    assert check_slot(case, MISSING)["issues"] == ["missing_slot"]
    moved = PRESENT.replace(b"X10.0", b"X11.0")
    result = check_slot(case, moved)
    assert result["issues"] == ["slot_geometry"] and 12 < result["distance_mm"] < 12.5
    narrower = PRESENT.replace(b"T01C2.0", b"T01C1.5")
    assert check_slot(case, narrower)["issues"] == ["slot_geometry"]
    case["minimum_path_mm"] = 13
    assert check_slot(case, PRESENT)["issues"] == ["below_minimum"]


def test_reversed_and_rotated_geometry_give_same_length(case):
    reversed_slot = PRESENT.replace(b"Y4.0G85X10.0Y12.0", b"Y12.0G85X10.0Y4.0")
    original = check_slot(case, PRESENT)
    reverse = check_slot(case, reversed_slot)
    assert not reverse["issues"] and reverse["distance_mm"] == original["distance_mm"]
    case["board_mm"] = [0, 0, 16, 20]
    for electrode in case["electrodes"]:
        electrode["center"].reverse()
    case["expected_slot"].update(start=[4, 10], end=[12, 10])
    turned = PRESENT.replace(b"X10.0Y4.0G85X10.0Y12.0", b"X4.0Y10.0G85X12.0Y10.0")
    assert check_slot(case, turned)["distance_mm"] == original["distance_mm"]


def test_nonblocking_slot_preserves_direct_path(case):
    for electrode in case["electrodes"]:
        electrode["center"][1] = 2
    result = check_slot(case, PRESENT)
    assert result["distance_mm"] == 8 and result["boundary_length_mm"] == 0
    assert result["issues"] == ["below_minimum"]


@pytest.mark.parametrize("mutation", ["plated", "open", "multiple", "overlap", "outside"])
def test_invalid_geometry_is_not_a_missing_slot(case, mutation):
    data = PRESENT
    if mutation == "plated":
        data = data.replace(b"NON_PLATED", b"PLATED")
    elif mutation == "open":
        data = data.replace(b"M30", b"")
    elif mutation == "multiple":
        data = data.replace(b"M30", b"X3.0Y4.0G85X3.0Y12.0\nM30")
    elif mutation == "overlap":
        case["electrodes"][0]["center"] = [9, 8]
    else:
        case["board_mm"] = [0, 0, 18, 12]
    with pytest.raises(ValueError):
        check_slot(case, data)
