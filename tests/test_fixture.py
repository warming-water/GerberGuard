import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest

from gerberguard.fixture import FixtureError, verify_fixture


ROOT = Path(__file__).resolve().parents[1]
E0 = ROOT / "examples" / "E0_usb_hub"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_published_fixture_matches_manifest():
    assert verify_fixture(E0) == ("E0_USB_HUB", 6)


@pytest.mark.parametrize("change", ["flip_byte", "remove", "replace_path", "invalid_json"])
def test_incomplete_or_changed_fixture_fails(tmp_path, change):
    fixture = tmp_path / "fixture"
    shutil.copytree(E0, fixture)
    manifest_path = fixture / "manifest.json"
    placement = fixture / "manufacturing" / "cpl.tsv"

    if change == "flip_byte":
        data = bytearray(placement.read_bytes())
        data[-1] ^= 1
        placement.write_bytes(data)
    elif change == "remove":
        placement.unlink()
    elif change == "replace_path":
        manifest = read_json(manifest_path)
        manifest["checksums"]["placement"]["path"] = "../cpl.tsv"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    else:
        manifest_path.write_text("{", encoding="utf-8")

    with pytest.raises(FixtureError):
        verify_fixture(fixture)


def test_original_project_and_gerber_are_valid_archives():
    with ZipFile(E0 / "design" / "usb-hub.epro2") as project:
        assert project.testzip() is None
        assert "project2.json" in project.namelist()
        design = next(name for name in project.namelist() if name.endswith(".epru"))
        records = project.read(design).decode("utf-8").splitlines()
        headers = [
            json.JSONDecoder().raw_decode(line.split("||", 1)[1])[0]
            for line in records
            if line.startswith('{"type":"DOCHEAD"')
        ]
        assert {"PCB", "SCH_PAGE"}.issubset({header["docType"] for header in headers})
        assert all("user" not in header for header in headers)
    with ZipFile(E0 / "manufacturing" / "gerber.zip") as gerbers:
        assert gerbers.testzip() is None
        assert {
            "Gerber_TopLayer.GTL",
            "Gerber_BottomLayer.GBL",
            "Gerber_BoardOutlineLayer.GKO",
            "Drill_PTH_Through.DRL",
            "Drill_NPTH_Through.DRL",
            "Drill_PTH_Through_Via.DRL",
        }.issubset(gerbers.namelist())


def test_pcb_reference_and_schematic_inventory():
    manifest = read_json(E0 / "manifest.json")
    reference = read_json(E0 / "design" / "pcb-reference.json")
    schematic = read_json(E0 / "design" / "schematic-netlist.json")
    components = reference["components"]
    pcb_refs = {component["ref"] for component in components}
    schematic_refs = {component["props"]["Designator"] for component in schematic["components"].values()}

    assert len(pcb_refs) == len(components) == manifest["inventory"]["components"] == 25
    assert pcb_refs == schematic_refs
    assert reference["coordinate_system"]["unit"] == "mil"
    assert len(reference["copper_layers"]) == 2
    assert reference["outline"]["polylines"]
    assert sum(len(component["pads"]) for component in components) == 106
    assert all(component["footprint"] for component in components)
    u1 = next(component for component in components if component["ref"] == "U1")
    assert u1["rotation_deg"] == 90
    assert any(pad["number"] == "1" and pad["net"] for pad in u1["pads"])


def test_manufacturing_tables_are_utf16_tab_separated():
    with (E0 / "manufacturing" / "cpl.tsv").open(encoding="utf-16", newline="") as stream:
        placement = list(csv.DictReader(stream, delimiter="\t"))
    with (E0 / "manufacturing" / "bom.tsv").open(encoding="utf-16", newline="") as stream:
        bom = list(csv.DictReader(stream, delimiter="\t"))
    assert len({row["Designator"] for row in placement}) == len(placement) == 25
    assert all(row["Mid X"].endswith("mm") and row["Mid Y"].endswith("mm") for row in placement)
    assert sum(int(row["Quantity"]) for row in bom) == 25


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--help"], "verify-fixture"),
        (["--version"], "gerberguard 0.4.0"),
        (["verify-fixture", str(E0)], "E0_USB_HUB: verified 6 files"),
    ],
)
def test_cli_entry_point(args, expected):
    result = subprocess.run(
        [sys.executable, "-m", "gerberguard", *args],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert expected in result.stdout
