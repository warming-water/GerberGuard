"""Standalone SVG using the same finished polygon rings and IDs as the JSON."""

from gerberguard.connectivity import LAYERS
from gerberguard.preview import label, number, stroke, xy


def path(polygons):
    return "".join("M" + " ".join(map(xy, ring[:-1])) + "Z" for polygon in polygons for ring in polygon)


def drill_mark(drill):
    color = "#f5f9ff" if drill["plated"] else "#9ca9bc"
    if drill["kind"] == "hole":
        x, y = drill["at"]
        return f'<circle cx="{x}" cy="{y}" r="{drill["diameter"] / 2}" fill="{color}"/>'
    return stroke(f'M{xy(drill["start"])} L{xy(drill["end"])}', color, drill["diameter"])


def render_components(report: dict) -> str:
    stats = report["summary"]
    board = report["board_polygons_mm"]
    xs, ys = zip(*(point for polygon in board for point in polygon[0]))
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    scale = min(252 / (max(xs) - min(xs)), 658 / (max(ys) - min(ys)))
    components = report["components"]
    height = max(852, 218 + 28 * len(components))
    ink, muted = "#102c43", "#526c80"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1032" height="{height}" viewBox="0 0 1032 {height}" '
        'font-family="Segoe UI,Microsoft YaHei,sans-serif">',
        '<title>GerberGuard · 双层铜物理连通分量</title>',
        '<style>.part:hover path{fill:#fff}.part:hover .row{fill:#d3e9f6}</style>',
        '<rect width="100%" height="100%" fill="#eef3f7"/>',
        label(28, 42, "GerberGuard  /  物理连通分量", size=25, weight=700, color=ink),
        label(29, 73, "顶视坐标 · 同一分量在两层使用相同颜色 · 悬停图例或铜区可高亮", size=14, color=muted),
        label(643, 42, f'{stats["components"]} 个分量　{stats["cross_layer_components"]} 个跨层', size=21,
              weight=700, color=ink),
        label(644, 73, f'{stats["bridging_drills"]} 个孔槽跨层导通　{stats["nonplated_drills"]} 个非金属化孔槽',
              size=14, color=muted),
    ]
    transforms = {}
    for i, role in enumerate(LAYERS):
        x = 24 + 302 * i
        title = ("顶层铜   TOP", "底层铜   BOTTOM")[i]
        transform = f"translate({x + 144} 485) scale({scale} {-scale}) translate({-cx} {-cy})"
        transforms[role] = transform
        parts.extend([
            f'<rect x="{x}" y="98" width="288" height="734" rx="12" fill="#fff"/>',
            label(x + 20, 132, title, size=16, weight=700, color=ink),
            label(x + 202, 132, f'{stats["islands"][role]} 铜区', size=14, color=muted),
            f'<path transform="{transform}" d="{path(board)}" fill-rule="evenodd" fill="#091929"/>',
        ])
    parts.extend([
        f'<rect x="628" y="98" width="380" height="{height - 118}" rx="12" fill="#fff"/>',
        label(649, 132, "分量", size=14, weight=600),
        label(740, 132, "铜区数", size=14, weight=600),
        label(822, 132, "镀孔槽", size=14, weight=600),
        label(901, 132, "面积 mm²", size=14, weight=600),
    ])
    islands = {s["id"]: s for s in report["islands"]}
    for i, component in enumerate(components):
        y = 165 + 28 * i
        key, fill = component["id"], component["color"]
        counts = [sum(islands[k]["layer"] == role for k in component["islands"]) for role in LAYERS]
        distribution = " + ".join(f"{n}{role}" for role, n in zip("TB", counts) if n)
        parts.extend([
            f'<g class="part" id="{key}">',
            f'<title>{key} · {", ".join(component["islands"])}</title>',
            f'<rect class="row" x="640" y="{y-19}" width="356" height="27" rx="4" '
            f'fill="{("#f2f6f9" if i % 2 == 0 else "#ffffff")}"/>',
            f'<rect x="650" y="{y-11}" width="12" height="12" rx="3" fill="{fill}"/>',
            label(672, y, key, size=14, weight=600, color=ink),
            label(740, y, distribution, size=13, color=muted),
            label(832, y, str(len(component["plated_drills"])), size=14, color=ink),
            label(902, y, f'{component["area_mm2"]:.3f}', size=14, color=ink),
        ])
        for island_id in component["islands"]:
            island = islands[island_id]
            parts.append(
                f'<path id="{island_id}" transform="{transforms[island["layer"]]}" '
                f'd="{path(island["polygons_mm"])}" fill="{fill}" fill-rule="evenodd">'
                f'<title>{key} · {island_id}</title></path>'
            )
        parts.append("</g>")
    marks = "\n".join(map(drill_mark, report["drill_contacts"]))
    for transform in transforms.values():
        parts.append(f'<g transform="{transform}" pointer-events="none">{marks}</g>')
    parts.append(label(649, height - 40, "T 顶层　B 底层　面积按各层剩余铜面积求和", size=13, color=muted))
    return "\n".join([*parts, "</svg>", ""])
