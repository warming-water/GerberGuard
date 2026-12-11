"""E0 end-to-end regression and fault witnesses from a private in-memory copy."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

import pytest

from gerberguard.cli import main
from gerberguard.comparison import compare
from gerberguard.connectivity import reconstruct

E0 = Path(__file__).resolve().parents[1] / "examples" / "E0_usb_hub"
REFERENCE = E0 / "design" / "pcb-reference.json"
COMPONENTS = E0 / "connectivity" / "components.json"
GEOMETRY = E0 / "parsed" / "geometry.json"


def run(output, reference=REFERENCE, components=COMPONENTS):
    return main(["compare", "--reference", str(reference), "--components", str(components),
                 "--output", str(output)])


def test_e0_reproduces_published_reports_and_input_hashes(tmp_path):
    inputs = [REFERENCE, COMPONENTS, GEOMETRY]
    before = [sha256(path.read_bytes()).hexdigest() for path in inputs]
    assert run(tmp_path) == 0
    for name in ("report.json", "report.md"):
        assert (tmp_path / name).read_bytes() == (E0 / "verification" / name).read_bytes()
    result = json.loads((tmp_path / "report.json").read_bytes())
    assert result["verdict"] == "equivalent"
    assert result["inputs_sha256"] == dict(zip(("pcb_reference", "components", "geometry_from_components"), before))
    assert result["summary"] == {
        "pads": 106, "mapped": 106, "coverage_percent": 100, "named_pads": 104, "mapped_named_pads": 104,
        "named_nets": 20, "verified_nets": 20, "physical_components": 22, "anchored_components": 22,
        "shorts": 0, "opens": 0, "unmatched": 0, "ambiguous": 0, "unnamed": 2,
    }
    assert result["alignment"]["max_bounds_error_mm"] < 0.000002
    assert not any(result[k] for k in ("shorts", "opens", "unmatched_pads", "ambiguous_pads",
                                       "unnamed_contacts", "unanchored_components"))
    pads = {p["pad"]: p for p in result["pad_mappings"]}
    assert Counter(p["layer_id"] for p in pads.values()) == {1: 86, 2: 16, 12: 4}
    assert {k: v["component"] for k, v in pads.items() if v["net"] is None} == {
        "USB1.A8": "C022", "USB1.B8": "C021"
    }
    for number, drill in enumerate([80, 79, 77, 78], 1):
        p = pads[f"USB1.{number}"]
        assert p["drill_indices"] == [drill] and p["component"] == "C001"
        assert p["drill_center_error_mm"][0] < 0.001

    # Independent pairwise check against raw PCB net names, without the comparison grouping code.
    design = json.loads(REFERENCE.read_bytes())
    expected = {f"{c['ref']}.{p['number']}": p["net"] for c in design["components"] for p in c["pads"]}
    assert set(expected) == set(pads)
    pairs = Counter()
    for a, b in combinations((key for key in expected if expected[key] is not None), 2):
        connected = expected[a] == expected[b]
        assert connected == (pads[a]["component"] == pads[b]["component"]), (a, b)
        pairs[connected] += 1
    assert pairs == {True: 1152, False: 4204}
    assert [sha256(path.read_bytes()).hexdigest() for path in inputs] == before


def test_geometry_copy_detects_bridge_gap_and_removed_pad(tmp_path):
    # Touch adjacent U1 pins, cut a trace to C1 and erase the isolated USB1.A8 flash.
    source = GEOMETRY.read_bytes()
    geometry = json.loads(source)
    geometry["layers"]["top_copper"]["objects"].extend([
        dict(kind="line", start=[13.54, -57.15], end=[13.54, -55.88], polarity="dark",
             aperture=dict(shape="circle", diameter=0.15)),
        dict(kind="flash", at=[6, -54.64], polarity="clear",
             aperture=dict(shape="rectangle", width=0.1, height=0.75)),
        dict(kind="flash", at=[13.73632, -6.73354], polarity="clear",
             aperture=dict(shape="rectangle", width=0.31, height=1.32)),
    ])
    changed = tmp_path / "components.json"
    changed.write_text(json.dumps(reconstruct(geometry)), encoding="utf-8")
    assert run(tmp_path, components=changed) == 2
    result = json.loads((tmp_path / "report.json").read_bytes())
    assert result["verdict"] == "different"
    assert len(result["shorts"]) == len(result["opens"]) == 1
    assert result["shorts"][0]["nets"] == {"DM4": ["U1.1", "USB5.2"], "DP4": ["U1.2", "USB5.3"]}
    assert result["opens"][0]["net"] == "$1N825"
    assert sorted(result["opens"][0]["components"].values()) == [["C1.1"], ["U1.14"]]
    assert result["unmatched_pads"] == ["USB1.A8"]
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert all(name in markdown for name in ("DM4", "DP4", "$1N825", "USB1.A8", "指定层的中心点无铜"))
    assert GEOMETRY.read_bytes() == source


def test_pad_mapping_does_not_depend_on_expected_net_names():
    reference, physical = json.loads(REFERENCE.read_bytes()), json.loads(COMPONENTS.read_bytes())
    before = compare(reference, physical)
    for component in reference["components"]:
        for pad in component["pads"]:
            pad["net"] = "ONE_NET"
    after = compare(reference, physical)
    assert after["verdict"] == "different" and len(after["opens"]) == 1
    for a, b in zip(before["pad_mappings"], after["pad_mappings"], strict=True):
        assert dict(a, net=None) == dict(b, net=None)


def test_cli_distinguishes_incomplete_and_invalid_inputs(tmp_path, capsys):
    reference = json.loads(REFERENCE.read_bytes())
    reference["components"][0]["pads"][0]["x"] = -100
    path = tmp_path / "copy.json"
    path.write_text(json.dumps(reference), encoding="utf-8")
    assert run(tmp_path, reference=path) == 3
    report = json.loads((tmp_path / "report.json").read_bytes())
    assert report["unmatched_pads"] == ["C1.1"] and report["verdict"] == "incomplete"
    assert not report["opens"]
    path.write_text("{}", encoding="utf-8")
    output = tmp_path / "invalid"
    with pytest.raises(SystemExit) as error:
        run(output, reference=path)
    assert error.value.code == 1 and "comparison failed" in capsys.readouterr().err
    assert not output.exists()
