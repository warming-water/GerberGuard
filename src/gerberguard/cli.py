"""Command-line entry point."""

import argparse
import csv
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from shapely.errors import ShapelyError

from gerberguard.audit import audit
from gerberguard.audit_report import render_audit, show_diagram
from gerberguard.audit_svg import evidence_svg
from gerberguard.benchmark import benchmark
from gerberguard.component_preview import render_components
from gerberguard.comparison import compare
from gerberguard.connectivity import reconstruct
from gerberguard.experiment_report import render_summary
from gerberguard.experiments import run_experiments
from gerberguard.fixture import FixtureError, verify_fixture
from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.preview import render_preview
from gerberguard.report import render_report


def write_outputs(output_dir: Path, filename: str, data: dict, preview: str, *,
                  view_name: str = "preview.svg", pretty: bool = False, diagram: str | None = None) -> None:
    options = {"indent": 2, "ensure_ascii": False} if pretty else {"separators": (",", ":")}
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".gerberguard-", dir=output_dir) as scratch:
        staging = Path(scratch)
        (staging / filename).write_text(
            json.dumps(data, allow_nan=False, **options) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        (staging / view_name).write_text(preview, encoding="utf-8", newline="\n")
        files = [filename, view_name]
        if diagram is not None:
            (staging / "evidence.svg").write_text(diagram, encoding="utf-8", newline="\n")
            files.append("evidence.svg")
        for name in files:
            (staging / name).replace(output_dir / name)


def write_geometry(input_path: Path, output_dir: Path) -> dict:
    geometry = parse_manufacturing(input_path)
    write_outputs(output_dir, "geometry.json", geometry, render_preview(geometry))
    return geometry


def write_components(input_path: Path, output_dir: Path) -> dict:
    if input_path.parent.resolve() == output_dir.resolve():
        raise ValueError("use a separate output directory to preserve the geometry preview")
    source = input_path.read_bytes()
    report = reconstruct(json.loads(source))
    report["geometry_sha256"] = sha256(source).hexdigest()
    write_outputs(output_dir, "components.json", report, render_components(report))
    return report["summary"]


def write_report(reference: Path, components: Path, output_dir: Path) -> dict:
    sources = {reference.resolve(), components.resolve()}
    if any((output_dir / name).resolve() in sources for name in ("report.json", "report.md")):
        raise ValueError("report would overwrite an input file")
    cad, copper = reference.read_bytes(), components.read_bytes()
    physical = json.loads(copper)
    report = compare(json.loads(cad), physical)
    report["inputs_sha256"] = {
        "pcb_reference": sha256(cad).hexdigest(), "components": sha256(copper).hexdigest(),
        "geometry_from_components": physical.get("geometry_sha256"),
    }
    write_outputs(output_dir, "report.json", report, render_report(report), view_name="report.md", pretty=True)
    return report


def write_audit(args):
    files = {key: getattr(args, key) for key in
             ("reference", "components", "cpl", "slot_case", "drill", "missing_test") if getattr(args, key)}
    inputs = {path.resolve() for path in files.values()}
    if any((args.output / name).resolve() in inputs for name in ("report.md", "report.json", "evidence.svg")):
        raise ValueError("audit would overwrite an input file")
    result = audit(**{key: path.read_bytes() for key, path in files.items()}, rotate_test=args.rotate_test)
    write_outputs(args.output, "report.json", result, render_audit(result), view_name="report.md",
                  pretty=True, diagram=evidence_svg(result) if show_diagram(result) else None)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gerberguard", description="Inspect PCB manufacturing packages and GerberGuard fixtures."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('gerberguard')}")
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-fixture", help="Check fixture files, sizes and SHA-256 hashes.")
    verify.add_argument("directory", type=Path, help="Directory containing manifest.json.")
    parse = commands.add_parser("parse", help="Read copper, board outline and drill geometry from a ZIP.")
    parse.add_argument("--input", required=True, type=Path, help="Gerber and Excellon ZIP archive.")
    parse.add_argument("--output", required=True, type=Path, help="Directory for geometry.json and preview.svg.")
    rebuild = commands.add_parser("reconstruct", help="Rebuild physical copper connectivity from geometry.json.")
    rebuild.add_argument("--input", required=True, type=Path, help="Geometry JSON produced by parse.")
    rebuild.add_argument("--output", required=True, type=Path, help="Separate directory for components.json and preview.svg.")
    check = commands.add_parser("compare", help="Compare PCB pad nets with physical copper components.")
    check.add_argument("--reference", required=True, type=Path, help="Original PCB reference JSON.")
    check.add_argument("--components", required=True, type=Path, help="Output JSON from reconstruct.")
    check.add_argument("--output", required=True, type=Path, help="Directory for report.json and report.md.")
    full = commands.add_parser("audit", help="Check networks, CPL and optional independent slot geometry.")
    full.add_argument("--reference", required=True, type=Path, help="PCB reference JSON.")
    full.add_argument("--components", required=True, type=Path, help="Reconstructed components JSON.")
    full.add_argument("--cpl", required=True, type=Path, help="JLCEDA Pro UTF-16 placement TSV.")
    full.add_argument("--slot-case", type=Path, help="Independent electrode and expected slot JSON.")
    full.add_argument("--drill", type=Path, help="Independent sample NPTH Excellon file.")
    full.add_argument("--rotate-test", metavar="REF", help="Also verify a +90 degree in-memory CPL copy.")
    full.add_argument("--missing-test", type=Path, help="Also verify a control Excellon file missing the slot.")
    full.add_argument("--output", required=True, type=Path, help="Directory for the complete audit.")
    experiment = commands.add_parser("experiment", help="Replay frozen E0-E3 acceptance cases.")
    experiment.add_argument("case", choices=["E0", "E1", "E2", "E3", "all"])
    experiment.add_argument("--repeat", type=int, default=1, help="Number of complete rounds (default 1).")
    experiment.add_argument("--examples", type=Path, default=Path("examples"), help="Root of frozen examples.")
    experiment.add_argument("--output", type=Path, help="Default: output/experiments/<case>.")
    bench = commands.add_parser("benchmark", help="Run local PCB checks with stage timings.")
    bench.add_argument("--input", type=Path, nargs="+", required=True,
                       help="Board directories containing reference.json, cpl.tsv and gerber.zip.")
    bench.add_argument("--output", type=Path, default=Path("output/benchmark"))
    args = parser.parse_args(argv)

    if args.command == "benchmark":
        try:
            rows = benchmark(args.input, args.output)
        except (OSError, ValueError) as error:
            parser.exit(1, f"Cannot write benchmark: {error}\n")
        print(args.output / "summary.md")
        return 0 if all(row["passed"] for row in rows) else 2

    if args.command == "experiment":
        output = args.output or Path("output/experiments") / args.case
        try:
            summary = run_experiments(args.examples, output, args.case, args.repeat)
            (output / "summary.md").write_text(render_summary(summary), encoding="utf-8", newline="\n")
        except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, ShapelyError, csv.Error) as error:
            parser.exit(1, f"Experiment failed: {error}\n")
        for name, case in summary["cases"].items():
            s = case["statistics"]
            print(f"{name}: {s['passed']}/{s['runs']} matched, TP={s['tp']} FN={s['fn']} "
                  f"FP={s['fp']} TN={s['tn']}, mean={s['timing_ms']['mean']:.3f} ms")
        print(output / "summary.md")
        return 0 if summary["passed"] else 2

    if args.command == "audit":
        start = perf_counter()
        try:
            result = write_audit(args)
        except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, ShapelyError, csv.Error) as error:
            parser.exit(1, f"Audit failed: {error}\n")
        assembly = result["assembly"]
        print(f"{result['verdict']}: {assembly['matched']}/{assembly['parts']} CPL rows matched, "
              f"{assembly['pin1_checked']} pin-1 checks, {len(assembly['different'])} affected parts, "
              f"{perf_counter()-start:.3f} s.")
        print(f"{args.output / 'report.md'}\n{args.output / 'report.json'}")
        return {"equivalent": 0, "different": 2, "incomplete": 3}[result["verdict"]]

    if args.command == "compare":
        try:
            report = write_report(args.reference, args.components, args.output)
        except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, ShapelyError) as error:
            parser.exit(1, f"Network comparison failed: {error}\n")
        s = report["summary"]
        print(
            f"{report['verdict']}: {s['mapped']}/{s['pads']} pads mapped, "
            f"{s['shorts']} shorts, {s['opens']} opens, "
            f"{s['unmatched']} unmatched, {s['ambiguous']} ambiguous."
        )
        print(f"{args.output / 'report.json'}\n{args.output / 'report.md'}")
        return {"equivalent": 0, "different": 2, "incomplete": 3}[report["verdict"]]

    if args.command == "reconstruct":
        try:
            summary = write_components(args.input, args.output)
        except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, ShapelyError) as error:
            parser.exit(1, f"Connectivity reconstruction failed: {error}\n")
        print(
            f"Reconstructed {summary['components']} physical components "
            f"({summary['cross_layer_components']} cross-layer, {summary['bridging_drills']} bridging drills)."
        )
        print(f"{args.output / 'components.json'}\n{args.output / 'preview.svg'}")
        return 0

    if args.command == "parse":
        try:
            geometry = write_geometry(args.input, args.output)
        except (ManufacturingError, OSError) as error:
            parser.exit(1, f"Manufacturing parse failed: {error}\n")
        print(
            f"Parsed {len(geometry['layers'])} Gerber layers and "
            f"{geometry['drill']['unique_features']} unique drill features."
        )
        print(f"{args.output / 'geometry.json'}\n{args.output / 'preview.svg'}")
        return 0

    try:
        fixture_id, file_count = verify_fixture(args.directory)
    except FixtureError as error:
        parser.exit(1, f"Fixture verification failed: {error}\n")

    print(f"{fixture_id}: verified {file_count} files against manifest.json.")
    return 0
