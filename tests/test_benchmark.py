import json
from math import sqrt
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

import pytest
from shapely import Point

from gerberguard.benchmark import measure, small_direction_offsets
from gerberguard.cli import main
from gerberguard.connectivity import reconstruct
from gerberguard.copper import draw
from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.outline import close_gaps, reference_bounds

E0 = Path(__file__).resolve().parents[1] / "examples" / "E0_usb_hub"


def copy_baseline(directory):
    directory.mkdir()
    copyfile(E0 / "design/pcb-reference.json", directory / "reference.json")
    for name in ["gerber.zip", "cpl.tsv"]:
        copyfile(E0 / "manufacturing" / name, directory / name)


def test_batch_isolates_failed_inputs_and_preserves_public_baseline(tmp_path):
    board, output = tmp_path / "sample", tmp_path / "results"
    copy_baseline(board)
    assert main(["benchmark", "--input", str(tmp_path / "missing"), str(board),
                 "--output", str(output)]) == 2
    assert "未完成" in (output / "summary.md").read_text(encoding="utf8")
    failed, result = [json.loads((output / f"board-0{i}.json").read_bytes()) for i in (1, 2)]
    assert failed["errors"].keys() == {"reference", "parse"}
    assert result["passed"] and result["network"]["summary"]["mapped"] == 106
    assert result["placement"]["matched"] == 25 and len(result["sha256"]) == 3
    assert all(v >= 0 for v in result["ms"].values())


def test_multilayer_placement_still_runs_when_copper_is_missing(tmp_path):
    board = tmp_path / "sample"
    copy_baseline(board)
    path = board / "reference.json"
    data = json.loads(path.read_bytes())
    data["copper_layers"].insert(1, {"type": "SIGNAL", "id": 15})
    path.write_text(json.dumps(data), encoding="utf8")
    result = measure(board)
    assert not result["passed"] and "stack" in result["errors"]["compare"]
    assert result["placement"]["verdict"] == "equivalent"


def test_sub_tolerance_vector_errors_are_annotated_without_hiding_differences():
    row = {"issues": ["pin1_direction"], "origin_mm": [0, 0], "ref": "C1",
           "pin1": {"expected_mm": [0.25, 0]}, "cpl": {"ref_mm": [0, 0], "pad_mm": [0.25, 0.001]}}
    assert small_direction_offsets({"checks": [row]}) == ["C1"]
    assert row["issues"] == ["pin1_direction"]
    row["cpl"]["pad_mm"] = [0, 0.25]
    assert small_direction_offsets({"checks": [row]}) == []


def test_arc_outline_and_unique_gap_pairing():
    paths = [[1, 2, "ARC", 180, -1, 2], [-1, 2, "L", -1, 0],
             [-1, 0, "CARC", 180, 1, 0], [1, 0, "L", 1, 2]]
    assert reference_bounds(dict(polylines=paths, lines=[], arcs=[]), 1) == pytest.approx([-1, -1, 1, 3])
    segments = [dict(start=(0, 0), end=(1, 0)), dict(start=(1, 0), end=(1, 1)),
                dict(start=(1, 1), end=(0, 0.002))]
    assert close_gaps(segments)[0]["gap_mm"] == 0.002
    assert segments[0]["start"] == segments[-1]["end"] == (0, 0.001)
    segments[0]["start"] = (0, 0.1)
    with pytest.raises(ValueError, match="open or ambiguous"):
        close_gaps(segments)
    with pytest.raises(ValueError, match="open or ambiguous"):
        close_gaps([dict(start=(0, 0), end=(1, 0)), dict(start=(0, 0.001), end=(0, 0.002))])


def test_through_barrels_bridge_only_touching_inner_copper():
    corners = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    outline = [dict(kind="line", start=a, end=b, polarity="dark") for a, b in zip(corners, corners[1:])]

    def rect(x, w):
        return dict(kind="flash", at=(x, 5), polarity="dark",
                    aperture=dict(shape="rectangle", width=w, height=2))

    layers = {"board_outline": dict(objects=outline), "top_copper": dict(objects=[rect(2, 2)]),
              "bottom_copper": dict(objects=[rect(8, 2)]), "inner_1": dict(objects=[rect(5, 8)]),
              "inner_2": dict(objects=[rect(5, 1)])}
    holes = [dict(kind="hole", at=(x, 5), diameter=0.5, plated=True) for x in (2, 8)]
    geometry = dict(schema_version=1, unit="mm", layers=layers, drill=dict(objects=holes))
    with pytest.raises(ValueError, match="inner copper"):
        reconstruct(geometry)
    result = reconstruct(geometry, through_stack=True)
    assert result["summary"]["components"] == 2
    assert result["components"][0]["layers"] == ["top_copper", "inner_1", "bottom_copper"]
    assert result["summary"]["bridging_drills"] == 2
    holes[0]["plated"] = False
    assert reconstruct(geometry, through_stack=True)["summary"]["components"] == 3


def test_inner_copper_and_rotated_macro(tmp_path):
    path = tmp_path / "board.zip"
    header = "%FSLAX24Y24*%\n%MOMM*%\n"
    rect = header + "%AMRect*21,1,$1,$2,0,0,$3*%\n%ADD10Rect,4X2X45*%\nD10*X0Y0D03*M02*"
    outline = header + "%ADD10C,0.1*%\nG01*D10*X0Y0D02*X100000D01*Y100000D01*X0D01*Y0D01*M02*"
    drill = ";TYPE=PLATED\nM48\nMETRIC,LZ,0000.00000\nT01C0.3\n%\nG05\nG90\nT01\nX1.0Y2.0\nM30\n"
    with ZipFile(path, "w") as archive:
        for suffix in ("GTL", "GBL", "G1", "G2"):
            archive.writestr("layer." + suffix, rect)
        archive.writestr("board.GKO", outline)
        archive.writestr("Drill_PTH_Through.DRL", drill)
    with pytest.raises(ManufacturingError, match="inner copper"):
        parse_manufacturing(path)
    result = parse_manufacturing(path, through_stack=True)
    polygon = draw(result["layers"]["inner_2"]["objects"][0])
    assert polygon.area == pytest.approx(8)
    assert polygon.bounds[2] == pytest.approx(3 / sqrt(2))
    assert polygon.contains(Point(1, 1))
    with ZipFile(path, "a") as archive:
        archive.writestr("Drill_PTH_Blind.DRL", drill)
    with pytest.raises(ManufacturingError, match="Through"):
        parse_manufacturing(path, through_stack=True)
