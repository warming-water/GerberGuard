from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from gerberguard.cli import main
from gerberguard.placement import rotated_copy


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
E0 = EXAMPLES / "E0_usb_hub"
CPL = E0 / "manufacturing" / "cpl.tsv"
SLOT = EXAMPLES / "isolation_slot"
PRESENT, MISSING = SLOT / "present_NPTH.drl", SLOT / "missing_NPTH.drl"


def run(out, *extra, cpl=CPL):
    return main(["audit", "--reference", str(E0 / "design" / "pcb-reference.json"),
                 "--components", str(E0 / "connectivity" / "components.json"),
                 "--cpl", str(cpl), "--output", str(out), *map(str, extra)])


def test_full_report_controls_and_replay(tmp_path):
    args = ["--slot-case", SLOT / "case.json", "--drill", PRESENT,
            "--rotate-test", "U1", "--missing-test", MISSING]
    original = CPL.read_bytes()
    assert run(tmp_path, *args) == 0
    report = json.loads((tmp_path / "report.json").read_bytes())
    assert report["verdict"] == "equivalent"
    assert report["network"]["summary"]["mapped"] == 106
    assert report["assembly"]["pin1_checked"] == 25 and not report["assembly"]["different"]
    assert report["controls"]["rotation"]["detected_refs"] == ["U1"]
    assert report["controls"]["missing"]["reduction_mm"] == pytest.approx(4.312223896)
    assert all(c["verified"] for c in report["controls"].values())
    assert report["inputs_sha256"]["cpl"] == sha256(original).hexdigest()
    assert report["controls"]["rotation"]["sha256"] == sha256(rotated_copy(original, "U1")).hexdigest()
    assert CPL.read_bytes() == original
    ElementTree.parse(tmp_path / "evidence.svg")
    for name in ("report.md", "report.json", "evidence.svg"):
        assert (tmp_path / name).read_bytes() == (EXAMPLES / "stage5" / name).read_bytes()


def test_standalone_modified_cpl_exits_with_real_difference(tmp_path):
    variant = tmp_path / "rotated.tsv"
    variant.write_bytes(rotated_copy(CPL.read_bytes(), "U1"))
    assert run(tmp_path, cpl=variant) == 2
    report = json.loads((tmp_path / "report.json").read_bytes())
    assert report["assembly"]["different"] == ["U1"] and report["slot"] is None
    assert not report["controls"]
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "U1.1" in markdown and "+90°" in markdown and "evidence.svg" not in markdown


def test_missing_slot_as_primary_input_and_invalid_control(tmp_path):
    args = ["--slot-case", SLOT / "case.json", "--drill"]
    assert run(tmp_path, *args, MISSING) == 2
    result = json.loads((tmp_path / "report.json").read_bytes())
    assert result["slot"]["issues"] == ["missing_slot", "below_minimum"]
    assert result["assembly"]["verdict"] == "equivalent"
    assert run(tmp_path, *args, PRESENT, "--missing-test", PRESENT) == 2
    result = json.loads((tmp_path / "report.json").read_bytes())
    assert not result["controls"]["missing"]["verified"]


def test_invalid_audit_inputs_fail_without_outputs(tmp_path):
    for args in [["--drill", PRESENT], ["--missing-test", MISSING], ["--rotate-test", "UNKNOWN"]]:
        with pytest.raises(SystemExit) as error:
            run(tmp_path / "out", *args)
        assert error.value.code == 1 and not (tmp_path / "out").exists()
