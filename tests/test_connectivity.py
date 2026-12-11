"""Small manufacturing-only examples with hand-checkable connectivity."""

import pytest

from gerberguard.connectivity import reconstruct


def line(a, b, diameter=0.4):
    return dict(kind="line", polarity="dark", start=a, end=b,
                aperture=dict(shape="circle", diameter=diameter))


def rect(x, y, w=2, h=2, polarity="dark"):
    return dict(kind="flash", at=[x, y], polarity=polarity,
                aperture=dict(shape="rectangle", width=w, height=h))


def hole(x=5, y=5, plated=True, diameter=1):
    return dict(kind="hole", at=[x, y], diameter=diameter, plated=plated)


def sample(top, bottom=(), drills=()):
    corners = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    outline = [line(a, b) for a, b in zip(corners, corners[1:])]
    return dict(schema_version=1, unit="mm", drill=dict(objects=drills), layers={
        "board_outline": dict(objects=outline),
        "top_copper": dict(objects=top), "bottom_copper": dict(objects=bottom),
    })


def test_touch_chain_with_point_contact_gap_and_opposite_layer_overlap():
    result = reconstruct(sample([rect(1, 1), rect(3, 1), rect(5, 3), rect(7.001, 3)], [rect(1, 1)]))
    assert result["summary"]["islands"] == {"top_copper": 2, "bottom_copper": 1}
    assert result["summary"]["components"] == 3
    assert result["components"][0]["area_mm2"] == 12


def test_clear_splits_trace_and_later_dark_reconnects():
    top = [line((1, 5), (9, 5)), rect(5, 5, 1, 2, "clear")]
    assert reconstruct(sample(top))["summary"]["components"] == 2
    assert reconstruct(sample(top + [rect(5, 5)]))["summary"]["components"] == 1


@pytest.mark.parametrize("plated", [True, False])
@pytest.mark.parametrize("slot", [True, False])
def test_wall_contact_after_drilling(plated, slot):
    drill = (dict(kind="slot", start=[4, 5], end=[6, 5], plated=plated, diameter=1)
             if slot else hole(plated=plated))
    result = reconstruct(sample([line((1, 5), (9, 5))], [rect(5, 5, 5, 3)], [drill]))
    assert result["summary"]["islands"] == {"top_copper": 2, "bottom_copper": 1}
    assert result["summary"]["components"] == (1 if plated else 3)
    assert result["summary"]["bridging_drills"] == int(plated)
    assert result["drill_contacts"][0]["touching_islands"] == ["B001", "T001", "T002"]


def test_drilled_away_pad_and_point_tangent_do_not_bridge():
    result = reconstruct(sample([rect(5, 5, 0.2, 0.2), rect(6.5, 5)], [rect(5, 5)], [hole()]))
    assert result["drill_contacts"][0]["touching_islands"] == ["B001"]
    assert result["summary"]["components"] == 2
    assert result["summary"]["cross_layer_components"] == 0


def test_plated_hole_without_any_copper():
    result = reconstruct(sample([], [], [hole()]))
    assert result["drill_contacts"][0]["touching_islands"] == []
    assert not result["components"]


def test_board_cutout_and_outside_copper_are_removed():
    geometry = sample([rect(5, 5, 20, 20), rect(17, 4)])
    corners = [(4, 4), (6, 4), (6, 6), (4, 6), (4, 4)]
    geometry["layers"]["board_outline"]["objects"].extend(line(a, b) for a, b in zip(corners, corners[1:]))
    result = reconstruct(geometry)
    assert result["components"][0]["area_mm2"] == 96
    assert len(result["islands"][0]["polygons_mm"][0]) == 2


def test_cut_in_region_and_aperture_hole_leave_isolated_pad():
    path = [(1, 1), (9, 1), (9, 9), (1, 9), (1, 1),
            (3, 3), (3, 7), (7, 7), (7, 3), (3, 3), (1, 1)]
    plane = dict(kind="region", polarity="dark", segments=[line(a, b) for a, b in zip(path, path[1:])])
    ring = rect(5, 5, 3, 2)
    ring["aperture"].update(shape="obround", hole_diameter=1)
    result = reconstruct(sample([plane, ring, rect(5, 5, 0.2, 0.2)]))
    assert result["summary"]["components"] == 3
    assert result["islands"][0]["area_mm2"] == 48


@pytest.mark.parametrize("clockwise, count", [(True, 1), (False, 2)])
def test_arc_direction(clockwise, count):
    arc = dict(line((7, 5), (5, 7)), kind="arc", center=(5, 5), clockwise=clockwise)
    assert reconstruct(sample([arc, rect(3, 5, 0.4, 0.4)]))["summary"]["components"] == count


def test_bad_outline_and_unmarked_plating_fail():
    geometry = sample([], [], [hole(plated=None)])
    with pytest.raises(ValueError, match="plating"):
        reconstruct(geometry)
    geometry["layers"]["board_outline"]["objects"].pop()
    with pytest.raises(ValueError, match="closed"):
        reconstruct(geometry)


def test_full_circle_clearance_and_offset_wall_contact():
    ring = dict(line((6, 5), (6, 5), 0.5), kind="arc", center=(5, 5), clockwise=True)
    result = reconstruct(sample([ring], [rect(5, 5)], [hole()]))
    assert result["summary"]["components"] == 2
    assert result["drill_contacts"][0]["touching_islands"] == ["B001"]
    result = reconstruct(sample([rect(5.35, 5.35, 0.03, 0.03)], [rect(5, 5)], [hole()]))
    assert result["summary"]["bridging_drills"] == 1


def test_transitive_connectivity_through_two_barrels():
    top = [rect(2, 5), rect(8, 5)]
    bottom = [line((2, 5), (8, 5), 1.5)]
    result = reconstruct(sample(top, bottom, [hole(2), hole(8)]))
    assert result["summary"]["components"] == 1
    assert result["components"][0]["islands"] == ["B001", "T001", "T002"]
    assert result["components"][0]["plated_drills"] == [1, 2]
