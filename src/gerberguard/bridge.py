"""Localize the E3 short from copper differences, without reading the injection recipe."""

from html import escape

from shapely import box, union_all

from gerberguard.component_preview import path
from gerberguard.connectivity import coordinates
from gerberguard.copper import polygons
from gerberguard.mapping import area
from gerberguard.preview import label


def top_copper(physical):
    return {island["id"]: (island["component"], area(island["polygons_mm"]))
            for island in physical["islands"] if island["layer"] == "top_copper"}


def locate_bridges(baseline, physical, network):
    old, new = top_copper(baseline), top_copper(physical)
    original = union_all([shape for _, shape in old.values()])
    result = []
    for short in network["shorts"]:
        copper = union_all([s for owner, s in new.values() if owner == short["component"]])
        for added in polygons(copper.difference(original)):
            # Suppress overlay slivers by topology, not an arbitrary minimum area.
            owners = sorted({owner for owner, s in old.values() if added.intersection(s).length > 0})
            if len(owners) < 2:
                continue
            result.append({
                "layer": "top_copper", "component": short["component"], "original_components": owners,
                "nets": sorted(short["nets"]), "center_mm": [round(v, 6) for v in added.centroid.coords[0]],
                "bounds_mm": [round(v, 6) for v in added.bounds], "area_mm2": round(added.area, 9),
                "polygons_mm": coordinates(added),
            })
    return result


def bridge_svg(baseline, physical, network, bridge):
    """Draw a crop of measured copper, at identical scale in both panels."""
    x, y = bridge["center_mm"]
    frame = box(x - 1.75, y - 1.17, x + 1.75, y + 1.17)
    ink, muted = "#143149", "#526b80"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="490" viewBox="0 0 1000 490" '
        'font-family="Segoe UI,Microsoft YaHei,sans-serif">',
        '<title>E3 · 顶层铜桥与原板对照</title>',
        '<rect width="1000" height="490" fill="#eff4f7"/>',
        label(26, 40, "GerberGuard   /   E3 顶层铜桥定位", size=23, weight=700, color=ink),
        label(696, 39, "测试副本 · 禁止投产", size=17, color="#aa3819", weight=600),
    ]
    for idx, board in enumerate([baseline, physical]):
        left = 24 + idx * 486
        parts.extend([
            f'<rect x="{left}" y="64" width="466" height="363" rx="12" fill="white"/>',
            label(left + 20, 98, ["原始顶层   /   两个独立分量", "注入后   /   同一物理分量"][idx],
                  size=17, color=ink, weight=600),
            f'<g transform="translate({left + 233} 260) scale(120 -120) translate({-x} {-y})">',
            f'<rect x="{x-1.75}" y="{y-1.17}" width="3.5" height="2.34" fill="#10283b"/>',
        ])
        colors = dict(zip(bridge["original_components"], ("#22759b", "#007c71")))
        for owner, shape in top_copper(board).values():
            clipped = shape.intersection(frame)
            if clipped.area:
                fill = "#286088" if idx and owner == bridge["component"] else (
                    "#476173" if idx else colors.get(owner, "#476173"))
                parts.append(f'<path d="{path(coordinates(clipped))}" fill="{fill}" fill-rule="evenodd"/>')
        if idx:
            parts.append(f'<path d="{path(bridge["polygons_mm"])}" fill="#ff983e" fill-rule="evenodd"/>')
        parts.append("</g>")
        for pad in network["pad_mappings"]:
            px, py = pad["xy_mm"]
            if pad["layer"] == "top_copper" and abs(px - x) < 1 and abs(py - y) < 1.1:
                parts.append(label(left + 180 + (px - x) * 120, 266 - (py - y) * 120,
                                   escape(f'{pad["pad"]}   {pad["net"]}'), size=16, color="#ffffff", weight=600))
    parts.extend(['<rect x="29" y="452" width="15" height="15" rx="3" fill="#ff983e"/>',
                  label(55, 466, f'新增铜区中心 ({x:.5f}, {y:.5f}) mm', size=16, color=ink),
                  label(513, 466, f'新增铜面积 {bridge["area_mm2"]:.6f} mm²   ·   顶视坐标', size=16, color=muted),
                  "</svg>"])
    return "\n".join([*parts, ""])
