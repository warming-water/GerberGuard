"""Replay a frozen case against the actual parsers and evaluate only after measurement."""

from collections import Counter
from importlib.metadata import version
import json
from math import ceil
import platform
from statistics import mean, median
from time import perf_counter_ns

from gerberguard.audit import audit
from gerberguard.bridge import bridge_svg, locate_bridges
from gerberguard.connectivity import reconstruct
from gerberguard.creepage import check_slot
from gerberguard.experiment_inputs import REQUIRED, digest, prepare, read_manifest
from gerberguard.manufacturing import parse_manufacturing


def board_events(network, assembly):
    events = ["short:" + "+".join(sorted(s["nets"])) for s in network["shorts"]]
    events.extend("open:" + s["net"] for s in network["opens"])
    for field in ("unmatched_pads", "ambiguous_pads", "unanchored_components"):
        events.extend(f"{field}:{v}" for v in network[field])
    events.extend("unnamed_contact:" + item["component"] for item in network["unnamed_contacts"])
    for field in ("missing", "extra"):
        events.extend(f"{field}:{v}" for v in assembly[field])
    for part in assembly["checks"]:
        events.extend(f'{issue}:{part["ref"]}' for issue in part["issues"])
    return sorted(events)


def measure_board(name, inputs):
    geometry = parse_manufacturing(inputs["archive_path"])
    physical = reconstruct(geometry)
    data = json.dumps(physical, separators=(",", ":"), allow_nan=False).encode()
    report = audit(inputs["reference"], data, inputs["cpl"])
    network, assembly = report["network"], report["assembly"]
    stats = network["summary"]
    observation = {
        "events": board_events(network, assembly), "mapped": stats["mapped"],
        "verified_nets": stats["verified_nets"], "components": stats["physical_components"],
        "pin1_checked": assembly["pin1_checked"],
    }
    evidence = {
        "verdict": report["verdict"], "connectivity": physical["summary"],
        "network": stats, "shorts": network["shorts"], "opens": network["opens"],
        "unmatched": network["unmatched_pads"], "ambiguous": network["ambiguous_pads"],
        "placement": {k: v for k, v in assembly.items() if k != "checks"},
        "affected_parts": [p for p in assembly["checks"] if p["issues"]],
    }
    if name == "E1":
        rotations = [p for p in evidence["affected_parts"] if "rotation" in p["issues"]]
        if len(rotations) == 1 and rotations[0]["pin1"]:
            target = rotations[0]
            observation.update(pin=target["pin1"]["pad"], delta_deg=target["pin1"]["projected_delta_deg"],
                               from_deg=target["expected_deg"], to_deg=target["cpl"]["rotation_deg"])
    if name == "E3":
        bridges = locate_bridges(json.loads(inputs["baseline"]), physical, network)
        evidence["last_top_object"] = geometry["layers"]["top_copper"]["objects"][-1]
        evidence["bridges"] = bridges
        observation["bridges_mm"] = [b["center_mm"] for b in bridges]
        observation["pads"] = sorted(pad for s in network["shorts"] for pads in s["nets"].values() for pad in pads)
    arm = {"E0": "original", "E1": "rotated", "E3": "bridged"}[name]
    return {arm: observation}, evidence, (physical, network)


def measure_slots(inputs):
    case = json.loads(inputs["case"])
    results = {key: check_slot(case, inputs[key]) for key in ("present", "missing")}
    observations = {
        key: {"events": [f'{issue}:{case["expected_slot"]["id"]}' for issue in result["issues"]],
              "distance_mm": round(result["distance_mm"], 6), "minimum_mm": case["minimum_path_mm"]}
        for key, result in results.items()
    }
    return observations, results, None


def score(expected, observed):
    """One binary decision per input arm. A partial or wrong alarm misses the target."""
    if expected.keys() != observed.keys():
        raise ValueError("unexpected experiment arms")
    counts = Counter(tp=0, fn=0, tn=0, fp=0, extra_events=0)
    for arm, target in expected.items():
        wanted, found = Counter(target["events"]), Counter(observed[arm]["events"])
        if wanted:
            counts["fn" if wanted - found else "tp"] += 1
            counts["extra_events"] += sum((found - wanted).values())
        else:
            counts["fp" if found else "tn"] += 1
    return {"passed": expected == observed, **counts}


def statistics(runs):
    counts = {k: sum(run["score"][k] for run in runs) for k in ("tp", "fn", "tn", "fp", "extra_events")}
    positives, negatives = counts["tp"] + counts["fn"], counts["tn"] + counts["fp"]
    times = sorted(run["elapsed_ms"] for run in runs)
    return {
        **counts, "runs": len(runs), "passed": sum(run["score"]["passed"] for run in runs),
        "detection_percent": round(100 * counts["tp"] / positives, 4) if positives else None,
        "false_positive_percent": round(100 * counts["fp"] / negatives, 4) if negatives else None,
        "timing_ms": {"min": times[0], "mean": round(mean(times), 6), "median": round(median(times), 6),
                      "p95": times[ceil(0.95 * len(times)) - 1], "max": times[-1], "total": round(sum(times), 6)},
    }


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def run_experiments(root, output, selection, repeat):
    if repeat < 1:
        raise ValueError("--repeat must be positive")
    if output.resolve().is_relative_to(root.resolve()) or any(
            (output / name).resolve().is_relative_to(root.resolve()) for name in REQUIRED):
        raise ValueError("choose an output folder outside the frozen examples")
    manifest, fingerprint = read_manifest(root)
    names = list(REQUIRED) if selection == "all" else [selection]
    cases = {}
    prepared = {}
    for name in names:
        prepared[name], hashes = prepare(root, manifest, name, output / name)
        cases[name] = {**manifest["cases"][name], "inputs_sha256": hashes, "runs": []}

    for trial in range(1, repeat + 1):
        for name in names:
            case, inputs = cases[name], prepared[name]
            start = perf_counter_ns()
            observed, evidence, context = measure_slots(inputs) if name == "E2" else measure_board(name, inputs)
            elapsed = (perf_counter_ns() - start) / 1_000_000
            result = score(case["expected"], observed)
            case["runs"].append({"trial": trial, "elapsed_ms": elapsed, "observed": observed, "score": result})
            if trial == 1 or not result["passed"]:
                filename = "evidence.json" if trial == 1 else f"failure-{trial}.json"
                save_json(output / name / filename, evidence)
                if trial == 1 and name == "E3" and evidence["bridges"]:
                    diagram = bridge_svg(json.loads(inputs["baseline"]), *context, evidence["bridges"][0])
                    (output / name / "bridge.svg").write_text(diagram, encoding="utf-8", newline="\n")
                    case["diagram"] = "E3/bridge.svg"

    for case in cases.values():
        case["statistics"] = statistics(case["runs"])
    totals = statistics([run for case in cases.values() for run in case["runs"]])
    summary = {
        "suite": manifest["suite"], "manifest_sha256": fingerprint, "repeat": repeat,
        "environment": {"gerberguard": version("gerberguard"), "python": platform.python_version(),
                        "platform": platform.system(), "machine": platform.machine(),
                        "shapely": version("shapely"), "gerbonara": version("gerbonara")},
        "passed": totals["passed"] == totals["runs"], "statistics": totals, "cases": cases,
    }
    save_json(output / "summary.json", summary)
    return summary
