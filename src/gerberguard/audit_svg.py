"""Draw projected pin position and measured planar paths, directly from audit data."""

from html import escape
from math import dist

from gerberguard.preview import label


def evidence_svg(report):
    part = report["controls"]["rotation"]["target"]
    pin, center = part["pin1"], part["origin_mm"]
    base, absent = report["slot"], report["controls"]["missing"]["result"]
    ink, muted, green, red = "#142f46", "#536980", "#00776b", "#be3f21"
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="448" viewBox="0 0 1080 448" '
        'font-family="Segoe UI,Microsoft YaHei,sans-serif">',
        '<title>GerberGuard · 一脚方向与隔离槽对照</title>',
        '<rect width="1080" height="448" fill="#edf3f7"/>',
        label(25, 38, "GerberGuard   /   一脚方向与隔离槽对照", size=22, weight=700, color=ink),
        label(799, 36, "顶视坐标 · 尺寸单位 mm", size=15, color=muted),
    ]
    for x, title in [(20, f'{escape(pin["pad"])}   旋转对照'), (370, "独立样例   /   原始槽孔"),
                     (720, "独立样例   /   缺槽对照")]:
        out.extend([f'<rect x="{x}" y="60" width="340" height="368" rx="12" fill="white"/>',
                    label(x + 18, 96, title, size=18, weight=700, color=ink)])

    scale = 102 / max(dist(center, pin["expected_mm"]), dist(center, pin["projected_mm"]))
    out.append('<path d="M60 233H320 M190 118V348" stroke="#c9d8e1" stroke-dasharray="5 4"/>')
    for p, color in [(pin["expected_mm"], green), (pin["projected_mm"], red)]:
        x, y = 190 + (p[0] - center[0]) * scale, 233 - (p[1] - center[1]) * scale
        out.extend([f'<path d="M190 233L{x} {y}" stroke="{color}" stroke-width="3"/>',
                    f'<circle cx="{x}" cy="{y}" r="7" fill="{color}"/>'])
    out.extend(['<circle cx="190" cy="233" r="5" fill="#142f46"/>',
                label(40, 374, f'设计角 {part["expected_deg"]:g}°   ·   一脚原位置', size=16, weight=600, color=green),
                label(40, 403, f'副本角 {part["cpl"]["rotation_deg"]:g}°   ·   预测偏移 {pin["projected_error_mm"]:.3f} mm',
                      size=16, weight=600, color=red)])

    for left, run in [(370, base), (720, absent)]:
        case = run["case"]
        x0, y0, x1, y1 = case["board_mm"]
        scale = min(292 / (x1 - x0), 222 / (y1 - y0))
        ox = left + 170 - (x0 + x1) * scale / 2
        oy = 233 + (y0 + y1) * scale / 2
        out.append(f'<g transform="translate({ox} {oy}) scale({scale} {-scale})">')
        out.append(f'<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" fill="#e0edf1"/>')
        slot = run["actual_slot"]
        if slot:
            a, b = slot["start"], slot["end"]
            out.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="white" stroke-width="{slot["diameter"]}" '
                       'stroke-linecap="round"/>')
        for item in case["electrodes"]:
            x, y = item["center"]
            out.append(f'<circle cx="{x}" cy="{y}" r="{item["radius"]}" fill="#98632b"/>')
        color = red if run["issues"] else green
        path = " ".join(f"{x},{y}" for x, y in run["path_preview_mm"])
        out.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="{3 / scale}"/></g>')
        for item in case["electrodes"]:
            x, y = item["center"]
            out.append(label(ox + x * scale - 5, oy - y * scale + 5, escape(item["id"]), size=14, color="white"))
        out.extend([label(left + 20, 374, f'表面路径   {run["distance_mm"]:.3f} mm', size=17, weight=700, color=color),
                    label(left + 20, 403, f'示例阈值 {case["minimum_path_mm"]:g} mm   ·   余量 {run["margin_mm"]:+.3f} mm',
                          size=15, color=muted)])
    return "\n".join([*out, "</svg>", ""])
