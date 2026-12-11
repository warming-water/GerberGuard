"""Capture an E0 snapshot from JLCEDA Pro in a separate headless editor."""

import argparse
import base64
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from gerberguard.fixture import ARTIFACTS, write_manifest

FORMATS = {
    "epro2_project": "JLCEDA Pro EPRO2 archive",
    "pcb_reference": "GerberGuard PCB reference JSON, coordinates in mil",
    "schematic_netlist": "JLCEDA JSON",
    "gerber_zip": "ZIP containing Gerber layers and Excellon drill files",
    "bill_of_materials": "UTF-16 TSV",
    "placement": "UTF-16 TSV, coordinates in mm",
}


def run_cli(executable: str, *args: str, timeout: int = 45) -> dict:
    result = subprocess.run(
        [executable, *args], capture_output=True, encoding="utf-8", timeout=timeout
    )
    try:
        envelope = json.loads(result.stdout)
    except ValueError as error:
        raise RuntimeError(f"{args[0]} returned no valid JSON: {result.stderr.strip()}") from error
    if result.returncode or not envelope.get("ok"):
        raise RuntimeError(f"{args[0]} failed: {envelope.get('error', result.stderr)}")
    return envelope["value"]


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def public_project(project_export: bytes) -> bytes:
    """Remove the optional user metadata from EDA document headers."""
    result = BytesIO()
    decoder = json.JSONDecoder()
    with ZipFile(BytesIO(project_export)) as original, ZipFile(result, "w") as public:
        design_files = [member.filename for member in original.infolist() if member.filename.endswith(".epru")]
        if not design_files:
            raise ValueError("EDA project archive contains no .epru record stream")
        for member in original.infolist():
            data = original.read(member)
            if member.filename in design_files:
                lines = data.decode("utf-8").splitlines(keepends=True)
                for index, line in enumerate(lines):
                    header, separator, content = line.partition("||")
                    if not separator or '"DOCHEAD"' not in header or json.loads(header).get("type") != "DOCHEAD":
                        continue
                    document, length = decoder.raw_decode(content)
                    if "user" in document:
                        del document["user"]
                        lines[index] = (
                            header + separator + json.dumps(document, ensure_ascii=False, separators=(",", ":"))
                            + content[length:]
                        )
                data = "".join(lines).encode("utf-8")
            public.writestr(member, data)
    return result.getvalue()


def save_capture(directory: Path, capture: dict) -> None:
    (directory / "design").mkdir()
    (directory / "manufacturing").mkdir()
    for role, encoded in capture["files"].items():
        data = base64.b64decode(encoded, validate=True)
        if role == "epro2_project":
            data = public_project(data)
        (directory / ARTIFACTS[role]).write_bytes(data)

    reference = capture["reference"]
    write_json(directory / ARTIFACTS["pcb_reference"], reference)
    write_json(directory / ARTIFACTS["schematic_netlist"], capture["schematic"])
    pads = [pad for part in reference["components"] for pad in part["pads"]]
    source = {
        **capture["source"],
        "artifact_formats": FORMATS,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    inventory = {
        "copper_layers": len(reference["copper_layers"]),
        "components": len(reference["components"]),
        "component_pads": len(pads),
        "named_pcb_nets_on_component_pads": len({pad["net"] for pad in pads if pad["net"]}),
        **reference["inventory"],
        **reference["eda_checks"],
    }
    write_manifest(directory, "E0_USB_HUB", source, inventory)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-uuid", required=True)
    parser.add_argument("--board", default="USB拓展坞PCB")
    parser.add_argument("--eda", default="lceda-pro")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error(f"output already exists: {output}")

    js_path = Path(__file__).with_name("read_usb_hub.js").resolve()
    session = run_cli(args.eda, "open", "--headless", "true")["sessionId"]
    try:
        capture = run_cli(
            args.eda,
            "invoke", "--session", session,
            "--code-file", str(js_path),
            "--args", json.dumps({"projectUuid": args.project_uuid, "boardName": args.board}),
            "--timeout", "110000",
            timeout=120,
        )
    finally:
        run_cli(args.eda, "session", "close", "--session", session, "--destroy", "true")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".capture-", dir=output.parent) as staging:
        snapshot = Path(staging) / "snapshot"
        snapshot.mkdir()
        save_capture(snapshot, capture)
        snapshot.rename(output)
    print(output)


if __name__ == "__main__":
    main()
