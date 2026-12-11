"""Combine the PCB comparison and assembly check with an independent slot experiment."""

from hashlib import sha256
import json

from gerberguard.comparison import compare
from gerberguard.creepage import check_slot
from gerberguard.placement import check_placement, parse_cpl, rotated_copy


def audit(reference, components, cpl, *, slot_case=None, drill=None, rotate_test=None, missing_test=None):
    if (slot_case is None) != (drill is None) or (missing_test is not None and drill is None):
        raise ValueError("supply --slot-case and --drill together before using --missing-test")
    cad, physical = json.loads(reference), json.loads(components)
    network = compare(cad, physical)
    assembly = check_placement(cad, parse_cpl(cpl))
    inputs = {"pcb_reference": reference, "components": components, "cpl": cpl}
    checks = [network["verdict"], assembly["verdict"]]
    slot, controls = None, {}
    if slot_case is not None:
        case = json.loads(slot_case)
        slot = check_slot(case, drill)
        inputs.update(slot_case=slot_case, drill=drill)
        checks.append(slot["verdict"])
    if rotate_test is not None:
        variant = rotated_copy(cpl, rotate_test)
        observed = check_placement(cad, parse_cpl(variant))
        target = next((p for p in observed["checks"] if p["ref"] == rotate_test), None)
        if target is None:
            raise ValueError("rotation control target missing from PCB")
        controls["rotation"] = {
            "verified": (assembly["verdict"] == "equivalent" and observed["different"] == [rotate_test]
                         and target["issues"] == ["rotation"] and target["pin1"] is not None
                         and abs(target["rotation_delta_deg"] - 90) <= assembly["angle_tolerance_deg"]),
            "changed_column": "Rotation", "injected_deg": 90, "sha256": sha256(variant).hexdigest(),
            "detected_refs": observed["different"], "target": target,
        }
    if missing_test is not None:
        inputs["missing_test"] = missing_test
        absent = check_slot(case, missing_test)
        controls["missing"] = {
            "verified": (slot["verdict"] == "equivalent" and "missing_slot" in absent["issues"]
                         and "below_minimum" in absent["issues"]),
            "reduction_mm": round(slot["distance_mm"] - absent["distance_mm"], 9),
            "result": absent,
        }
    if any(not control["verified"] for control in controls.values()):
        checks.append("different")
    return {
        "schema_version": 1, "pcb": cad["pcb"],
        "verdict": "different" if "different" in checks else "incomplete" if "incomplete" in checks else "equivalent",
        "network": network, "assembly": assembly, "slot": slot, "controls": controls,
        "inputs_sha256": {key: sha256(value).hexdigest() for key, value in inputs.items()},
        "geometry_sha256": physical.get("geometry_sha256"),
    }
