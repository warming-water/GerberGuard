"""Command-line entry point."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely.errors import ShapelyError

from gerberguard.component_preview import render_components
from gerberguard.comparison import compare
from gerberguard.connectivity import reconstruct
from gerberguard.fixture import FixtureError, verify_fixture
from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.preview import render_preview
from gerberguard.report import render_report


def write_outputs(output_dir: Path, filename: str, data: dict, preview: str, *,
                  view_name: str = "preview.svg", pretty: bool = False) -> None:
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
        for name in (filename, view_name):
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
    args = parser.parse_args(argv)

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
