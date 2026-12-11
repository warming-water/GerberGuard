"""Command-line entry point."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gerberguard.fixture import FixtureError, verify_fixture
from gerberguard.manufacturing import ManufacturingError, parse_manufacturing
from gerberguard.preview import render_preview


def write_geometry(input_path: Path, output_dir: Path) -> dict:
    geometry = parse_manufacturing(input_path)
    svg = render_preview(geometry)
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".parse-", dir=output_dir) as scratch:
        staging = Path(scratch)
        (staging / "geometry.json").write_text(
            json.dumps(geometry, separators=(",", ":"), allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        (staging / "preview.svg").write_text(svg, encoding="utf-8", newline="\n")
        for name in ("geometry.json", "preview.svg"):
            (staging / name).replace(output_dir / name)
    return geometry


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
    args = parser.parse_args(argv)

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
