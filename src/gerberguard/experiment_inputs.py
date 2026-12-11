"""Load only the frozen inputs required by one experiment. Never modify an original."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from gerberguard.placement import rotated_copy

TOP = "Gerber_TopLayer.GTL"
FILES = {
    "reference": "E0_usb_hub/design/pcb-reference.json",
    "cpl": "E0_usb_hub/manufacturing/cpl.tsv",
    "gerber": "E0_usb_hub/manufacturing/gerber.zip",
    "baseline": "E0_usb_hub/connectivity/components.json",
    "bridge": "experiments/bridge.gbrpart",
    "case": "isolation_slot/case.json",
    "present": "isolation_slot/present_NPTH.drl",
    "missing": "isolation_slot/missing_NPTH.drl",
}
BOARD_INPUTS = ("reference", "cpl", "gerber")
REQUIRED = {
    "E0": BOARD_INPUTS, "E1": BOARD_INPUTS, "E2": ("case", "present", "missing"),
    "E3": (*BOARD_INPUTS, "baseline", "bridge"),
}


def digest(data):
    return sha256(data).hexdigest()


def inject_bridge(archive, commands):
    """Insert a final dark stroke in the E0 4.5-format top layer, before end-of-file."""
    result = BytesIO()
    with ZipFile(BytesIO(archive)) as source, ZipFile(result, "w") as target:
        if len(set(source.namelist())) != len(source.namelist()):
            raise ValueError("duplicate ZIP members")
        original = source.read(TOP)
        if (original.count(b"M02*") != 1 or not original.rstrip().endswith(b"M02*")
                or any(marker not in original for marker in (b"%FSLAX45Y45*%", b"%MOMM*%", b"%ADD10C,0.2032*%"))):
            raise ValueError("unexpected E0 top copper format")
        modified = original.replace(b"M02*", commands + b"M02*")
        # Stored entries with fixed metadata keep the copy independent of zlib and wall time.
        for name in source.namelist():
            member = ZipInfo(name)
            member.create_system = 0
            member.external_attr = 0x20
            target.writestr(member, modified if name == TOP else source.read(name))
    return result.getvalue()


def read_manifest(root):
    raw = (root / "experiments/manifest.json").read_bytes()
    manifest = json.loads(raw)
    if manifest["schema_version"] != 1 or set(manifest["cases"]) != set(REQUIRED):
        raise ValueError("invalid experiment manifest")
    return manifest, digest(raw)


def prepare(root: Path, manifest: dict, name: str, folder: Path):
    sources = {}
    hashes = {}
    for key in REQUIRED[name]:
        raw = (root / FILES[key]).read_bytes()
        hashes[key] = digest(raw)
        if hashes[key] != manifest["sha256"][key]:
            raise ValueError(f"{name}: changed frozen input {FILES[key]}")
        sources[key] = raw
    if name == "E1":
        sources["cpl"] = rotated_copy(sources["cpl"], "U1")
        hashes["rotated_cpl"] = digest(sources["cpl"])
    elif name == "E2":
        without_slot = [s for s in sources["present"].splitlines() if b"G85" not in s]
        if without_slot != sources["missing"].splitlines() or sources["present"].count(b"G85") != 1:
            raise ValueError("E2 must remove exactly one slot command")
    elif name == "E3":
        sources["gerber"] = inject_bridge(sources["gerber"], sources["bridge"])
        with ZipFile(BytesIO(sources["gerber"])) as variant:
            hashes["bridged_gtl"] = digest(variant.read(TOP))
        hashes["bridged_zip"] = digest(sources["gerber"])
    for key in hashes.keys() - set(REQUIRED[name]):
        if hashes[key] != manifest["sha256"][key]:
            raise ValueError(f"{name}: unexpected generated input {key}")
    folder.mkdir(parents=True, exist_ok=True)
    if name == "E1":
        (folder / "E1_TEST_ONLY.tsv").write_bytes(sources["cpl"])
    if name != "E2":
        path = folder / "E3_DO_NOT_FABRICATE.zip" if name == "E3" else root / FILES["gerber"]
        if name == "E3":
            path.write_bytes(sources["gerber"])
        sources["archive_path"] = path
    return sources, hashes
