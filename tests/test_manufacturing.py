from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.preview import arc_to, render_preview


ROOT = Path(__file__).resolve().parents[1]
E0_ZIP = ROOT / "examples" / "E0_usb_hub" / "manufacturing" / "gerber.zip"
SVG = {"svg": "http://www.w3.org/2000/svg"}
BOARD = (
    "%FSLAX24Y24*%\n%MOMM*%\n%ADD10C,0.1*%\n"
    "G01*D10*X0Y0D02*X100000D01*Y100000D01*X0D01*Y0D01*M02*"
)
DRILL = (
    ";TYPE=PLATED\nM48\nMETRIC,LZ,0000.00000\nT01C0.305\n%\nG05\nG90\nT01\n"
    "X1.0Y2.0\nX3.0Y4.0G85X3.0Y5.0\nM30\n"
)


@pytest.fixture(scope="module")
def e0():
    return parse_manufacturing(E0_ZIP)


def make_package(path: Path, *, top=BOARD, drill=DRILL, extra=None):
    with ZipFile(path, "w") as package:
        package.writestr("board.gtl", top)
        package.writestr("board.gbl", BOARD)
        package.writestr("board.gko", BOARD)
        package.writestr("Drill_PTH.drl", drill)
        if extra is not None:
            package.writestr(*extra)
    return path


def gerber_command_counts(text: str) -> dict:
    """Count coordinate commands directly in the known JLCEDA fixture."""
    counts = Counter()
    region = False
    for cmd in re.split(r"\*\s*", text):
        cmd = cmd.strip()
        if cmd == "G36":
            region = True
            counts["regions"] += 1
        elif cmd == "G37":
            region = False
        elif re.fullmatch(r"G0[123]X-?\d+Y-?\d+(?:I-?\d+J-?\d+)?D01", cmd):
            counts["boundary" if region else ("line" if cmd.startswith("G01") else "arc")] += 1
        elif re.fullmatch(r"G01X-?\d+Y-?\d+D03", cmd):
            counts["flash"] += 1
    return counts


def test_e0_gerber_geometry_accounts_for_source_commands(e0):
    expected = {
        "top_copper": {"line": 680, "arc": 348, "flash": 152, "region": 8},
        "bottom_copper": {"line": 200, "arc": 131, "flash": 82, "region": 1},
        "board_outline": {"line": 4, "arc": 4},
    }
    assert e0["unit"] == "mm"
    with ZipFile(E0_ZIP) as package:
        for role, layer in e0["layers"].items():
            assert layer["counts"] == expected[role]
            assert layer["format"]["coordinate_digits"] == (4, 5)
            commands = gerber_command_counts(package.read(layer["source"]).decode())
            for kind in ("line", "arc", "flash"):
                assert layer["counts"].get(kind, 0) == commands[kind]
            regions = [obj["segments"] for obj in layer["objects"] if obj["kind"] == "region"]
            assert len(regions) == commands["regions"]
            assert sum(map(len, regions)) == commands["boundary"]
            assert all(parts[0]["start"] == parts[-1]["end"] for parts in regions)
    outline = e0["layers"]["board_outline"]
    assert outline["centerline_bounds_mm"] == ((0, -99.9999), (30, 0.0001))
    curve = next(obj for obj in outline["objects"] if obj["kind"] == "arc")
    assert (curve["start"], curve["end"], curve["center"]) == (
        (0, -2.9999), (3, 0.0001), (3, -2.9999)
    )
    assert curve["clockwise"]


def test_e0_excellon_drill_and_deduplication(e0):
    drill = e0["drill"]
    assert drill["counts"] == {"non_plated_holes": 14, "plated_holes": 62, "plated_slots": 4}
    assert drill["unique_features"] == 80
    assert drill["via_holes"] == drill["merged_records"] == 62
    assert [file["records"] for file in drill["files"]] == [14, 66, 62]
    via = next(obj for obj in drill["objects"] if obj.get("at") == (13.23594, -4.826))
    assert via["via"] and via["plated"] and via["diameter"] == 0.305
    assert via["sources"] == [
        {"file": "Drill_PTH_Through.DRL", "record": 1},
        {"file": "Drill_PTH_Through_Via.DRL", "record": 1},
    ]
    slot = next(obj for obj in drill["objects"] if obj.get("start") == (19.30601, -2.30287))
    assert slot["end"] == (19.30601, -1.50287)
    assert slot["plated"] and slot["diameter"] == 0.6 and not slot["via"]


def test_preview_has_two_registered_copper_masks_and_profile_drills(e0):
    doc = ElementTree.fromstring(render_preview(e0))
    masks = doc.findall("svg:defs/svg:mask", SVG)
    assert {mask.attrib["id"] for mask in masks} == {"top_copper", "bottom_copper"}
    groups = doc.findall("svg:g", SVG)
    assert len(groups) == 3
    assert len({group.attrib["transform"].split(" ", 2)[2] for group in groups}) == 1
    assert len(groups[2].findall("svg:circle", SVG)) == 76
    assert len(groups[2].findall("svg:path", SVG)) == 12


def test_gerber_inch_apertures_ordered_polarity_and_aperture_hole(tmp_path):
    top = (
        "%FSLAX24Y24*%%MOIN*%%ADD10C,0.05X0.02*%%ADD11R,0.02X0.03*%%ADD12O,0.02X0.04*%"
        "G01*D10*X10000Y-20000D03*%LPC*%D11*X5000D03*%LPD*%D12*D03*M02*"
    )
    path = make_package(tmp_path / "inch.zip", top=top)
    geometry = parse_manufacturing(path)
    objects = geometry["layers"]["top_copper"]["objects"]
    assert [obj["polarity"] for obj in objects] == ["dark", "clear", "dark"]
    assert [obj["at"] for obj in objects] == [(25.4, -50.8), (12.7, -50.8), (12.7, -50.8)]
    assert objects[0]["aperture"] == {"shape": "circle", "diameter": 1.27, "hole_diameter": 0.508}
    assert objects[1]["aperture"] == {"shape": "rectangle", "width": 0.508, "height": 0.762}
    assert objects[2]["aperture"] == {"shape": "obround", "width": 0.508, "height": 1.016}
    doc = ElementTree.fromstring(render_preview(geometry))
    mask = doc.find("svg:defs/svg:mask[@id='top_copper']", SVG)
    assert [path.attrib["fill"] for path in mask.findall("svg:path", SVG)] == ["white", "black", "white"]
    assert mask.find("svg:path", SVG).get("d").count(" Z") == 2


def test_region_arc_and_multiple_contours(tmp_path):
    top = (
        "%FSLAX24Y24*%%MOMM*%G75*G36*G01*X10000Y0D02*"
        "G03X10000Y0I-10000J0D01*G01*X40000Y0D02*X50000D01*Y10000D01*X40000D01*Y0D01*G37*M02*"
    )
    layer = parse_manufacturing(make_package(tmp_path / "region.zip", top=top))["layers"]["top_copper"]
    assert len(layer["objects"]) == 2
    full_circle = layer["objects"][0]["segments"][0]
    assert full_circle == {
        "kind": "arc", "start": (1, 0), "end": (1, 0), "center": (0, 0), "clockwise": False
    }
    assert arc_to(full_circle) == "A1 1 0 0 1 -1 0 A1 1 0 0 1 1 0"
    assert len(layer["objects"][1]["segments"]) == 4


def test_drill_geometry_normalizes_units_without_merging_different_plating(tmp_path):
    inch_drill = ";TYPE=NON_PLATED\nM48\nINCH,LZ,00.0000\nT01C0.1\n%\nT01\nX1.0Y2.0\nM30\n"
    metric_drill = (
        ";TYPE=PLATED\nM48\nMETRIC,LZ,0000.00000\nT01C2.54\n%\nT01\nX25.4Y50.8\nM30\n"
    )
    package = make_package(tmp_path / "drill.zip", drill=metric_drill, extra=("Drill_NPTH.drl", inch_drill))
    actual = parse_manufacturing(package)["drill"]
    assert actual["merged_records"] == 0
    assert [(obj["at"], obj["diameter"], obj["plated"]) for obj in actual["objects"]] == [
        ((25.4, 50.8), 2.54, False), ((25.4, 50.8), 2.54, True)
    ]


@pytest.mark.parametrize(
    ("edits", "message"),
    [
        ({"top": BOARD.replace("M02*", "G99*M02*")}, "Unknown statement"),
        ({"top": BOARD.replace("M02*", "")}, "mandatory M02"),
        ({"top": BOARD.replace("M02*", "G36*X0Y0D02*X10000D01*M02*")}, "unfinished Gerber region"),
        ({"top": BOARD + "X0Y0D03*"}, "command after Gerber M02"),
        ({"top": BOARD.replace("%MOMM*%", "%MOMM*%%TF.FilePolarity,Negative*%")}, "negative Gerber"),
        ({"drill": DRILL.replace("M30", "")}, "missing drill M30"),
        ({"drill": DRILL.replace(";TYPE=PLATED", ";TYPE=NON_PLATED")}, "conflicting drill plating"),
        ({"extra": ("copy.gtl", BOARD)}, "multiple files match top_copper"),
    ],
)
def test_incomplete_or_unsupported_input_has_diagnostic(tmp_path, edits, message):
    with pytest.raises(ManufacturingError, match=message):
        parse_manufacturing(make_package(tmp_path / "bad.zip", **edits))


def test_cli_emits_deterministic_outputs_and_leaves_input_intact(tmp_path):
    output = tmp_path / "out"
    source = E0_ZIP.read_bytes()
    command = [
        sys.executable, "-m", "gerberguard", "parse", "--input", str(E0_ZIP), "--output", str(output)
    ]
    run = subprocess.run(command, cwd=ROOT, capture_output=True, check=True, text=True)
    assert "80 unique drill features" in run.stdout
    geometry_path, preview_path = output / "geometry.json", output / "preview.svg"
    first = geometry_path.read_bytes(), preview_path.read_bytes()
    published = E0_ZIP.parent.parent / "parsed"
    assert first == (
        (published / "geometry.json").read_bytes(), (published / "preview.svg").read_bytes()
    )
    assert json.loads(first[0])["drill"]["merged_records"] == 62
    ElementTree.fromstring(first[1])
    subprocess.run(command, cwd=ROOT, capture_output=True, check=True)
    assert first == (geometry_path.read_bytes(), preview_path.read_bytes())
    assert E0_ZIP.read_bytes() == source


def test_cli_rejects_missing_layers_without_writing_outputs(tmp_path):
    archive = tmp_path / "incomplete.zip"
    with ZipFile(archive, "w") as package:
        package.writestr("board.gtl", BOARD)
    output = tmp_path / "out"
    result = subprocess.run(
        [sys.executable, "-m", "gerberguard", "parse", "--input", str(archive), "--output", str(output)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 1 and "missing required layers" in result.stderr
    assert not output.exists()
