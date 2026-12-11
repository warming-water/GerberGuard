"""Record and verify the files supplied by a fixture."""

import hashlib
import json
from pathlib import Path

SCHEMA_VERSION = 1
ARTIFACTS = {
    "epro2_project": "design/usb-hub.epro2",
    "pcb_reference": "design/pcb-reference.json",
    "schematic_netlist": "design/schematic-netlist.json",
    "gerber_zip": "manufacturing/gerber.zip",
    "bill_of_materials": "manufacturing/bom.tsv",
    "placement": "manufacturing/cpl.tsv",
}


class FixtureError(ValueError):
    """The fixture cannot be verified."""


def artifact_record(path: Path) -> dict:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def write_manifest(directory: Path, fixture_id: str, source: dict, inventory: dict) -> None:
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "fixture_id": fixture_id,
        "source": source,
        "inventory": inventory,
        "checksums": {
            name: {"path": path, **artifact_record(directory / path)}
            for name, path in ARTIFACTS.items()
        },
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def verify_fixture(directory: Path) -> tuple[str, int]:
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise FixtureError(f"cannot read manifest.json: {error}") from error

    if not isinstance(manifest, dict) or manifest.get("schema_version") != SCHEMA_VERSION:
        raise FixtureError("unsupported manifest schema_version")

    fixture_id = manifest.get("fixture_id")
    if not isinstance(fixture_id, str) or not fixture_id.strip():
        raise FixtureError("missing fixture_id")

    checksums = manifest.get("checksums")
    if not isinstance(checksums, dict) or checksums.keys() != ARTIFACTS.keys():
        raise FixtureError("manifest must list all required artifact roles")

    for name, relative_path in ARTIFACTS.items():
        expected = checksums[name]
        if not isinstance(expected, dict) or expected.get("path") != relative_path:
            raise FixtureError(f"unexpected path for {name}: expected {relative_path}")
        try:
            actual = {"path": relative_path, **artifact_record(directory / relative_path)}
        except OSError as error:
            raise FixtureError(f"{relative_path}: {error.strerror}") from error
        if actual != expected or actual["bytes"] == 0:
            raise FixtureError(f"size or SHA-256 mismatch for {relative_path}")

    return fixture_id, len(checksums)
