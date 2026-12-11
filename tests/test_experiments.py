"""Frozen experiment acceptance checks independent of timing and machine speed."""

from io import BytesIO
import json
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from gerberguard.cli import main
from gerberguard.experiment_inputs import FILES, TOP, digest, inject_bridge, read_manifest
from gerberguard.experiment_report import render_summary
from gerberguard.experiments import score, statistics
from gerberguard.manufacturing import parse_manufacturing

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def run(out, selection, repeat=1, root=EXAMPLES):
    return main(["experiment", selection, "--examples", str(root),
                 "--output", str(out), "--repeat", str(repeat)])


def test_only_one_gerber_member_and_one_draw_changed(tmp_path):
    source = (EXAMPLES / FILES["gerber"]).read_bytes()
    commands = (EXAMPLES / FILES["bridge"]).read_bytes()
    modified = inject_bridge(source, commands)
    manifest, _ = read_manifest(EXAMPLES)
    assert digest(modified) == manifest["sha256"]["bridged_zip"]
    assert modified == inject_bridge(source, commands)
    with ZipFile(BytesIO(source)) as original, ZipFile(BytesIO(modified)) as changed:
        assert original.namelist() == changed.namelist() and len(changed.namelist()) == 16
        assert [n for n in original.namelist() if original.read(n) != changed.read(n)] == [TOP]
        assert changed.read(TOP).replace(commands, b"", 1) == original.read(TOP)
        assert changed.read(TOP).endswith(commands + b"M02*\n\n")
    path = tmp_path / "copy.zip"
    path.write_bytes(modified)
    before = parse_manufacturing(EXAMPLES / FILES["gerber"])
    after = parse_manufacturing(path)
    assert before["drill"] == after["drill"]
    for role in ("board_outline", "bottom_copper"):
        assert before["layers"][role] == after["layers"][role]
    objects = after["layers"]["top_copper"]["objects"]
    assert objects[:-1] == before["layers"]["top_copper"]["objects"]
    assert objects[-1] == dict(kind="line", polarity="dark", start=(13.54049, -57.15),
                               end=(13.54049, -55.88), aperture=dict(shape="circle", diameter=0.2032))


def test_batch_checks_real_witnesses_and_preserves_e0(tmp_path):
    before = {k: digest((EXAMPLES / path).read_bytes()) for k, path in FILES.items()}
    assert run(tmp_path, "all") == 0
    result = json.loads((tmp_path / "summary.json").read_bytes())
    assert result["passed"] and list(result["cases"]) == ["E0", "E1", "E2", "E3"]
    stats = result["statistics"]
    assert (stats["runs"], stats["tp"], stats["tn"], stats["fp"], stats["fn"]) == (4, 3, 2, 0, 0)
    assert stats["detection_percent"] == 100 and stats["false_positive_percent"] == 0
    assert result["cases"]["E0"]["statistics"]["detection_percent"] is None
    assert result["cases"]["E3"]["statistics"]["false_positive_percent"] is None
    assert all(c["runs"][0]["elapsed_ms"] > 0 for c in result["cases"].values())
    assert (tmp_path / "E1/E1_TEST_ONLY.tsv").exists() and (tmp_path / "E3/E3_DO_NOT_FABRICATE.zip").exists()
    assert "DM4+DP4" in (tmp_path / "summary.md").read_text(encoding="utf-8")
    evidence = json.loads((tmp_path / "E3/evidence.json").read_bytes())
    assert len(evidence["bridges"]) == 1 and not evidence["opens"]
    bridge = evidence["bridges"][0]
    assert bridge["nets"] == ["DM4", "DP4"] and bridge["original_components"] == ["C008", "C009"]
    assert bridge["center_mm"] == [13.54049, -56.515]
    assert bridge["area_mm2"] == pytest.approx(0.2032 * (1.27 - 0.55999))
    ElementTree.parse(tmp_path / "E3/bridge.svg")
    assert before == {k: digest((EXAMPLES / path).read_bytes()) for k, path in FILES.items()}


def slot_only(root):
    for name in ["experiments/manifest.json", FILES["case"], FILES["present"], FILES["missing"]]:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(EXAMPLES / name, target)


def test_standalone_slot_needs_no_board_and_repeats(tmp_path):
    root, out = tmp_path / "examples", tmp_path / "result"
    slot_only(root)
    assert run(out, "E2", 3, root) == 0
    report = json.loads((out / "summary.json").read_bytes())
    assert list(report["cases"]) == ["E2"]
    assert report["statistics"]["tp"] == report["statistics"]["tn"] == 3
    assert len(report["cases"]["E2"]["runs"]) == 3


def test_corrupt_inputs_abort_and_wrong_expectation_cannot_drive_result(tmp_path):
    root, out = tmp_path / "examples", tmp_path / "result"
    slot_only(root)
    path = root / "experiments/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["cases"]["E2"]["expected"]["missing"]["distance_mm"] = 123
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert run(out, "E2", 2, root) == 2
    report = json.loads((out / "summary.json").read_bytes())
    assert not report["passed"] and report["statistics"]["passed"] == 0
    assert report["cases"]["E2"]["runs"][0]["observed"]["missing"]["distance_mm"] == 8
    assert (out / "E2/failure-2.json").exists()
    (root / FILES["missing"]).write_bytes(b"broken")
    with pytest.raises(SystemExit) as error:
        run(tmp_path / "bad", "E2", root=root)
    assert error.value.code == 1 and not (tmp_path / "bad/summary.json").exists()


def test_rates_include_misses_false_alarms_and_extra_events():
    target = {"positive": {"events": ["missing", "below"]}, "negative": {"events": []}}
    def trial(positive, negative, elapsed):
        observed = {"positive": {"events": positive}, "negative": {"events": negative}}
        return {"score": score(target, observed), "elapsed_ms": elapsed}
    runs = [trial(["missing", "below"], [], 1), trial(["missing"], ["bad"], 2),
            trial(["missing", "below", "extra"], [], 3), trial([], [], 8)]
    stats = statistics(runs)
    assert stats["tp"] == stats["fn"] == 2 and stats["fp"] == 1 and stats["tn"] == 3
    assert stats["detection_percent"] == 50 and stats["false_positive_percent"] == 25
    assert stats["extra_events"] == 1 and stats["passed"] == 1
    assert stats["timing_ms"] == {"min": 1, "mean": 3.5, "median": 2.5, "p95": 8, "max": 8, "total": 14}


def test_protect_inputs_and_reject_nonpositive_repeat(tmp_path):
    for path, repeat in [(EXAMPLES / "experiments", 1), (tmp_path, 0), (tmp_path, -1)]:
        with pytest.raises(SystemExit) as error:
            run(path, "E0", repeat)
        assert error.value.code == 1


def test_published_statistics_are_derived_from_all_ten_rounds():
    result = EXAMPLES / "experiments/results"
    summary = json.loads((result / "summary.json").read_bytes())
    manifest, fingerprint = read_manifest(EXAMPLES)
    assert summary["manifest_sha256"] == fingerprint
    assert summary["repeat"] == 10 and summary["passed"]
    assert set(summary["cases"]) == set(manifest["cases"])
    all_runs = []
    for name, case in summary["cases"].items():
        assert case["expected"] == manifest["cases"][name]["expected"]
        assert all(manifest["sha256"][k] == v for k, v in case["inputs_sha256"].items())
        assert [r["trial"] for r in case["runs"]] == list(range(1, 11))
        for run_record in case["runs"]:
            assert run_record["elapsed_ms"] > 0
            assert score(case["expected"], run_record["observed"]) == run_record["score"]
            assert run_record["score"]["passed"]
        assert case["statistics"] == statistics(case["runs"])
        assert (result / name / "evidence.json").is_file()
        all_runs.extend(case["runs"])
    totals = statistics(all_runs)
    assert summary["statistics"] == totals
    assert (totals["passed"], totals["tp"], totals["tn"], totals["fn"], totals["fp"]) == (40, 30, 20, 0, 0)
    assert render_summary(summary) == (result / "summary.md").read_text(encoding="utf-8")
