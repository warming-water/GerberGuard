"""Command-line entry point."""

import argparse
from importlib.metadata import version
from pathlib import Path

from gerberguard.fixture import FixtureError, verify_fixture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gerberguard", description="Prepare and verify GerberGuard test fixtures."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('gerberguard')}")
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-fixture", help="Check fixture files, sizes and SHA-256 hashes.")
    verify.add_argument("directory", type=Path, help="Directory containing manifest.json.")
    args = parser.parse_args(argv)

    try:
        fixture_id, file_count = verify_fixture(args.directory)
    except FixtureError as error:
        parser.exit(1, f"Fixture verification failed: {error}\n")

    print(f"{fixture_id}: verified {file_count} files against manifest.json.")
    return 0
