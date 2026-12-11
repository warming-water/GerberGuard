"""Verify the published reconstruction using manufacturing geometry alone."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest
from shapely.geometry import MultiPolygon

from gerberguard.cli import main


E0 = Path(__file__).resolve().parents[1] / "examples" / "E0_usb_hub"
GEOMETRY = E0 / "parsed" / "geometry.json"
PUBLISHED = E0 / "connectivity"


def test_e0_components_and_preview(tmp_path, capsys):
    source = GEOMETRY.read_bytes()
    command = ["reconstruct", "--input", str(GEOMETRY), "--output", str(tmp_path)]
    assert main(command) == 0
    assert "22 physical components" in capsys.readouterr().out
    report = json.loads((tmp_path / "components.json").read_bytes())
    svg = ElementTree.parse(tmp_path / "preview.svg")
    assert report["geometry_sha256"] == sha256(source).hexdigest()
    assert report["summary"] == {
        "islands": {"top_copper": 28, "bottom_copper": 3},
        "components": 22, "cross_layer_components": 3,
        "bridging_drills": 66, "plated_drills": 66, "nonplated_drills": 14,
    }
    islands = {s["id"]: s for s in report["islands"]}
    owners = {k: s["component"] for k, s in islands.items()}
    components = report["components"]
    assert len(islands) == 31
    assert len({c["color"] for c in components}) == 22
    assert sorted(k for c in components for k in c["islands"]) == sorted(islands)
    assert sorted(len(c["plated_drills"]) for c in components if c["plated_drills"]) == [2, 5, 59]
    for c in components:
        group = svg.find(f".//*[@id='{c['id']}']")
        assert group is not None
        for key in c["islands"]:
            assert owners[key] == c["id"]
            path = group.find(f"./*[@id='{key}']")
            assert path is not None and path.get("fill") == c["color"]
            region = MultiPolygon([(p[0], p[1:]) for p in islands[key]["polygons_mm"]])
            assert region.is_valid
            assert region.area == pytest.approx(islands[key]["area_mm2"], abs=1e-7)

    drills = json.loads(source)["drill"]["objects"]
    contacts = report["drill_contacts"]
    assert Counter((d["kind"], d["bridges_layers"]) for d in contacts) == {
        ("hole", True): 62, ("slot", True): 4, ("hole", False): 14
    }
    for i, (d, contact) in enumerate(zip(drills, contacts, strict=True), 1):
        assert contact["drill_index"] == i
        assert contact["bridges_layers"] == d["plated"]
        if d["plated"]:
            hits = contact["touching_islands"]
            assert {islands[k]["layer"] for k in hits} == {"top_copper", "bottom_copper"}
            assert len({owners[k] for k in hits}) == 1
            assert [c["id"] for c in components if i in c["plated_drills"]] == [owners[hits[0]]]
    assert GEOMETRY.read_bytes() == source
    # Allow platform-specific vertex ordering while checking the published topology.
    published = json.loads((PUBLISHED / "components.json").read_bytes())
    for key in ("geometry_sha256", "summary", "drill_contacts", "components"):
        assert report[key] == published[key]
    published_svg = ElementTree.parse(PUBLISHED / "preview.svg")
    for island in islands:
        selector = f".//*[@id='{island}']"
        assert published_svg.find(selector).get("fill") == svg.find(selector).get("fill")
    first = {name: (tmp_path / name).read_bytes() for name in ("components.json", "preview.svg")}
    assert main(command) == 0
    for name, data in first.items():
        assert (tmp_path / name).read_bytes() == data


@pytest.mark.parametrize("content", [b"{", b"{}", b'{"schema_version":1,"unit":"inch"}'])
def test_bad_geometry_does_not_write_partial_output(tmp_path, capsys, content):
    path = tmp_path / "geometry.json"
    path.write_bytes(content)
    with pytest.raises(SystemExit) as error:
        main(["reconstruct", "--input", str(path), "--output", str(tmp_path / "out")])
    assert error.value.code == 1 and "reconstruction failed" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_preserve_parse_preview(tmp_path):
    path = tmp_path / "geometry.json"
    path.write_bytes(GEOMETRY.read_bytes())
    preview = tmp_path / "preview.svg"
    preview.write_text("original", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["reconstruct", "--input", str(path), "--output", str(tmp_path)])
    assert error.value.code == 1
    assert preview.read_text(encoding="utf-8") == "original"
