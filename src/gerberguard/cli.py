"""Command-line entry point."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely.errors import ShapelyError

from gerberguard.component_preview import render_components
from gerberguard.connectivity import reconstruct
from gerberguard.fixture import FixtureError, verify_fixture
from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.preview import render_preview


def write_outputs(output_dir: Path, filename: str, data: dict, svg: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".gerberguard-", dir=output_dir) as scratch:
        staging = Path(scratch)
        (staging / filename).write_text(
            json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        (staging / "preview.svg").write_text(svg, encoding="utf-8", newline="\n")
        for name in (filename, "preview.svg"):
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
    args = parser.parse_args(argv)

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
