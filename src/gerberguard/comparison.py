"""Compare the partitions of pad anchors by design net and manufactured copper."""

from collections import defaultdict

from gerberguard.mapping import map_pads


def groups(pads, field):
    result = defaultdict(list)
    for pad in pads:
        if pad[field] is not None:
            result[pad[field]].append(pad)
    return result


def compare(reference: dict, physical: dict) -> dict:
    transform, pads = map_pads(reference, physical)
    by_component = groups(pads, "component")
    by_net = groups(pads, "net")
    shorts, opens, networks, unnamed_contacts = [], [], [], []
    shorted_nets, review_nets = set(), set()
    for component, anchors in sorted(by_component.items()):
        named = groups(anchors, "net")
        if len(named) > 1:
            shorted_nets.update(named)
            shorts.append({"component": component, "nets": {
                net: [p["pad"] for p in members] for net, members in sorted(named.items())
            }})
        if len(anchors) > 1 and any(p["net"] is None for p in anchors):
            review_nets.update(named)
            unnamed_contacts.append({"component": component, "pads": [p["pad"] for p in anchors]})

    for net, anchors in sorted(by_net.items()):
        partitions = {key: [p["pad"] for p in members]
                      for key, members in sorted(groups(anchors, "component").items())}
        unresolved = [p["pad"] for p in anchors if p["component"] is None]
        issues = []
        if net in shorted_nets:
            issues.append("short")
        if len(partitions) > 1:
            opens.append({"net": net, "components": partitions})
            issues.append("open")
        if unresolved:
            issues.append("incomplete")
        if net in review_nets:
            issues.append("unnamed_contact")
        networks.append({"net": net, "pad_count": len(anchors), "components": partitions,
                         "unresolved_pads": unresolved, "issues": issues})

    unmatched = [p["pad"] for p in pads if p["status"] == "unmatched"]
    ambiguous = [p["pad"] for p in pads if p["status"] == "ambiguous"]
    unnamed = [p["pad"] for p in pads if p["net"] is None]
    unanchored = sorted({c["id"] for c in physical["components"]} - by_component.keys())
    mapped = sum(p["status"] == "matched" for p in pads)
    named_mapped = sum(p["net"] is not None and p["status"] == "matched" for p in pads)
    if shorts or opens:
        verdict = "different"
    elif unmatched or ambiguous or unnamed_contacts or unanchored or not networks:
        verdict = "incomplete"
    else:
        verdict = "equivalent"

    return {
        "schema_version": 1, "pcb": reference["pcb"], "verdict": verdict, "alignment": transform,
        "summary": {
            "pads": len(pads), "mapped": mapped, "coverage_percent": round(100 * mapped / len(pads), 4),
            "named_pads": len(pads) - len(unnamed), "mapped_named_pads": named_mapped,
            "named_nets": len(networks), "verified_nets": sum(not n["issues"] for n in networks),
            "physical_components": len(physical["components"]), "anchored_components": len(by_component),
            "shorts": len(shorts), "opens": len(opens), "unmatched": len(unmatched),
            "ambiguous": len(ambiguous), "unnamed": len(unnamed),
        },
        "shorts": shorts, "opens": opens, "unmatched_pads": unmatched, "ambiguous_pads": ambiguous,
        "unnamed_pads": unnamed, "unnamed_contacts": unnamed_contacts,
        "unanchored_components": unanchored, "networks": networks, "pad_mappings": pads,
    }
