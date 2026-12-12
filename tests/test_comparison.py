"""Synthetic two-layer boards with known electrical partitions."""

import pytest

from gerberguard.comparison import compare
from gerberguard.connectivity import reconstruct
from gerberguard.mapping import MIL_MM


def block(x, width=1, layer_y=4):
    return dict(kind="flash", at=[x, layer_y], polarity="dark",
                aperture=dict(shape="rectangle", width=width, height=2))


def pad(number, x, net="A", layer=1, y=4):
    return dict(number=str(number), layer=layer, net=net, x=x / MIL_MM, y=y / MIL_MM)


def sample(pads, top, bottom=(), drills=()):
    reference = {
        "schema_version": 1, "pcb": "test",
        "coordinate_system": {"unit": "mil", "origin": "pcb_data_origin",
                              "canvas_origin_offset": {"offsetX": 0, "offsetY": 0}},
        "copper_layers": [{"type": "TOP", "id": 1}, {"type": "BOTTOM", "id": 2}],
        "outline": {"polylines": [["R", 0, 10 / MIL_MM, 10 / MIL_MM, 10 / MIL_MM, 0, 0]],
                    "lines": [], "arcs": []},
        "components": [{"ref": "U1", "pads": pads}],
    }
    corners = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    outline = [dict(kind="line", start=a, end=b, polarity="dark") for a, b in zip(corners, corners[1:])]
    physical = reconstruct({
        "schema_version": 1, "unit": "mm", "axes": "manufacturing X right, Y up; original origin retained",
        "drill": {"objects": drills}, "layers": {
            "board_outline": {"objects": outline}, "top_copper": {"objects": top},
            "bottom_copper": {"objects": bottom},
        },
    })
    return reference, physical


def test_canvas_offset_moves_outline_pads_and_round_cutouts_together():
    drill = dict(kind="hole", at=[6, 7], diameter=0.8, plated=False)
    ref, physical = sample([pad(1, 2)], [block(2)], drills=[drill])
    offset = ref["coordinate_system"]["canvas_origin_offset"]
    offset.update(offsetX=100, offsetY=-50)
    rect = ref["outline"]["polylines"][0]
    rect[1] += 100
    rect[2] -= 50
    anchor = ref["components"][0]["pads"][0]
    anchor["x"] += 100
    anchor["y"] -= 50
    circle = ["CIRCLE", 6/MIL_MM + 100, 7/MIL_MM - 50, 0.4/MIL_MM]
    ref["outline"]["cutouts"] = [circle]
    result = compare(ref, physical)
    assert result["verdict"] == "equivalent"
    assert result["alignment"]["translation_mm"] == [-2.54, 1.27]
    assert result["alignment"]["round_cutout_drills"] == [1]
    assert result["pad_mappings"][0]["xy_mm"] == [2, 4]
    offset["offsetX"] += 1
    with pytest.raises(ValueError, match="extent mismatch"):
        compare(ref, physical)


@pytest.mark.parametrize("plated,diameter,repeat", [(True, 0.8, 1), (False, 0.6, 1), (False, 0.8, 2)])
def test_round_cutouts_require_distinct_matching_nonplated_holes(plated, diameter, repeat):
    drill = dict(kind="hole", at=[6, 7], diameter=diameter, plated=plated)
    ref, physical = sample([pad(1, 2)], [block(2)], drills=[drill])
    ref["outline"]["cutouts"] = [["CIRCLE", 6/MIL_MM, 7/MIL_MM, 0.4/MIL_MM]] * repeat
    with pytest.raises(ValueError, match="NPTH"):
        compare(ref, physical)


def test_layer_aware_matching_duplicate_pad_numbers_and_isolated_unnamed():
    result = compare(*sample([pad(1, 2), pad(1, 2, "B", 2), pad(2, 5, None)],
                             [block(2), block(5)], [block(2)]))
    assert result["verdict"] == "equivalent"
    assert result["summary"]["coverage_percent"] == 100
    assert result["unnamed_pads"] == ["U1.2"]
    a, b, _ = result["pad_mappings"]
    assert a["pad"] == "U1.1#1" and b["pad"] == "U1.1#2"
    assert a["component"] != b["component"]


def test_short_and_open_can_coexist_with_exact_witnesses():
    result = compare(*sample([pad(1, 2), pad(2, 4, "B"), pad(3, 7)], [block(3, 4), block(7)]))
    assert result["verdict"] == "different"
    assert result["shorts"] == [{"component": "C001", "nets": {"A": ["U1.1"], "B": ["U1.2"]}}]
    assert result["opens"] == [{"net": "A", "components": {"C001": ["U1.1"], "C002": ["U1.3"]}}]
    assert result["summary"]["verified_nets"] == 0


def test_missing_pad_does_not_fabricate_an_open_or_snap_to_nearby_copper():
    result = compare(*sample([pad(1, 2), pad(2, 2.501), pad(3, 2, layer=2)], [block(2)]))
    assert result["verdict"] == "incomplete"
    assert result["unmatched_pads"] == ["U1.2", "U1.3"]
    assert result["summary"]["coverage_percent"] == 33.3333
    assert not result["opens"] and not result["shorts"]


@pytest.mark.parametrize("plated,offset,reason", [
    (True, 0.001, None), (True, 0.006, "no_centered_drill"), (False, 0, "nonplated_drill"),
])
def test_multilayer_slot_requires_a_centered_plated_barrel(plated, offset, reason):
    slot = dict(kind="slot", start=[3.7, 4], end=[4.3, 4], diameter=0.4, plated=plated)
    result = compare(*sample([pad(1, 4 + offset, layer=12)], [block(4, 2)], [block(4, 2)], [slot]))
    match = result["pad_mappings"][0]
    assert match["reason"] == reason
    if reason is None:
        assert result["verdict"] == "equivalent"
        assert match["drill_indices"] == [1] and match["islands"] == ["B001", "T001"]
    else:
        assert result["verdict"] == "incomplete" and match["component"] is None


def test_multiple_drill_candidates_are_ambiguous_even_on_one_net():
    hole = dict(kind="hole", at=[4, 4], diameter=0.4, plated=True)
    result = compare(*sample([pad(1, 4, layer=12)], [block(4)], [block(4)], [hole, hole]))
    assert result["verdict"] == "incomplete" and result["ambiguous_pads"] == ["U1.1"]
    assert result["pad_mappings"][0]["drill_indices"] == [1, 2]


def test_unassigned_pad_contact_and_unanchored_copper_require_review():
    result = compare(*sample([pad(1, 3), pad(2, 4, None)], [block(3.5, 3), block(8)]))
    assert result["verdict"] == "incomplete" and not result["shorts"]
    assert result["unnamed_contacts"] == [{"component": "C001", "pads": ["U1.1", "U1.2"]}]
    assert result["unanchored_components"] == ["C002"]


def test_reject_bad_alignment_and_inconsistent_membership():
    ref, physical = sample([pad(1, 2)], [block(2)])
    ref["outline"]["polylines"][0][1] += 1
    with pytest.raises(ValueError, match="extent mismatch"):
        compare(ref, physical)
    ref["outline"]["polylines"][0][1] = 0
    physical["islands"][0]["component"] = "C999"
    with pytest.raises(ValueError, match="membership"):
        compare(ref, physical)


def test_one_sided_drill_and_unknown_layer_are_not_guessed():
    hole = dict(kind="hole", at=[4, 4], diameter=0.4, plated=True)
    result = compare(*sample([pad(1, 4, layer=12), pad(2, 4, layer=59)], [block(4)], [], [hole]))
    assert result["verdict"] == "incomplete"
    assert [p["reason"] for p in result["pad_mappings"]] == ["no_cross_layer_contact", "unsupported_layer"]


def test_ambiguous_surface_candidates_are_excluded_from_net_comparison():
    ref, physical = sample([pad(1, 2), pad(2, 6)], [block(2), block(6)])
    physical["islands"][1]["polygons_mm"] = physical["islands"][0]["polygons_mm"]
    result = compare(ref, physical)
    assert result["ambiguous_pads"] == ["U1.1"]
    assert result["pad_mappings"][0]["candidate_components"] == ["C001", "C002"]
    assert result["summary"]["mapped"] == 0 and not result["opens"]


def test_no_named_nets_cannot_prove_equivalence():
    result = compare(*sample([pad(1, 2, None), pad(2, 6, None)], [block(2), block(6)]))
    assert result["verdict"] == "incomplete" and not result["opens"]
    assert result["summary"]["mapped"] == 2 and result["summary"]["named_nets"] == 0


@pytest.mark.parametrize("via,plated,top_x,bottom,ok", [
    (True, True, 4, True, True),
    (False, True, 4, True, False),
    (True, False, 4, True, False),
    (True, True, 4, False, False),
    (True, True, 4.45, True, False),  # partial rim
    (True, True, 6, True, False),     # no copper on requested side
])
def test_surface_anchor_inside_drilling_needs_a_full_via_rim(via, plated, top_x, bottom, ok):
    hole = dict(kind="hole", at=[4, 4], diameter=0.4, plated=plated)
    ref, physical = sample([pad(1, 4.08)], [block(top_x)], [block(4)] if bottom else [], [hole])
    physical["drill_contacts"][0]["via"] = via
    match = compare(ref, physical)["pad_mappings"][0]
    assert (match["status"] == "matched") == ok
    if ok:
        assert match["method"] == "via_rim" and match["drill_indices"] == [1]
        assert match["islands"] == ["T001"]
    else:
        assert match["component"] is None


def test_duplicate_holes_do_not_resolve_via_in_pad():
    hole = dict(kind="hole", at=[4, 4], diameter=0.4, plated=True)
    ref, physical = sample([pad(1, 4)], [block(4)], [block(4)], [hole, hole])
    for drill in physical["drill_contacts"]:
        drill["via"] = True
    assert compare(ref, physical)["summary"]["mapped"] == 0
