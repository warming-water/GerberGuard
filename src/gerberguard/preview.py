"""Render an SVG preview from the normalized manufacturing geometry."""

from math import atan2, dist, pi, tau


def number(value: float) -> str:
    printed = f"{value:.8f}".rstrip("0").rstrip(".")
    return "0" if printed == "-0" else printed


def xy(point) -> str:
    return " ".join(map(number, point))


def arc_to(segment: dict) -> str:
    start, end, center = segment["start"], segment["end"], segment["center"]
    clockwise = segment["clockwise"]
    radius = number((dist(center, start) + dist(center, end)) / 2)
    sweep = int(not clockwise)
    if start == end:
        opposite = (2 * center[0] - start[0], 2 * center[1] - start[1])
        return f"A{radius} {radius} 0 0 {sweep} {xy(opposite)} A{radius} {radius} 0 0 {sweep} {xy(end)}"
    start_angle = atan2(start[1] - center[1], start[0] - center[0])
    end_angle = atan2(end[1] - center[1], end[0] - center[0])
    delta = start_angle - end_angle if clockwise else end_angle - start_angle
    large = int(delta % tau > pi)
    return f"A{radius} {radius} 0 {large} {sweep} {xy(end)}"


def path_data(segments: list[dict]) -> str:
    commands = [f"M{xy(segments[0]['start'])}"]
    for segment in segments:
        commands.append(arc_to(segment) if segment["kind"] == "arc" else f"L{xy(segment['end'])}")
    return " ".join(commands)


def circle_path(x: float, y: float, radius: float) -> str:
    a, b, r = number(x - radius), number(x + radius), number(radius)
    return f"M{a} {number(y)} A{r} {r} 0 0 1 {b} {number(y)} A{r} {r} 0 0 1 {a} {number(y)} Z"


def flash_path(obj: dict) -> str:
    x, y = obj["at"]
    aperture = obj["aperture"]
    shape = aperture["shape"]
    if shape == "circle":
        path = circle_path(x, y, aperture["diameter"] / 2)
    else:
        half_w, half_h = aperture["width"] / 2, aperture["height"] / 2
        left, bottom, right, top = x - half_w, y - half_h, x + half_w, y + half_h
        if shape == "rectangle":
            path = f"M{xy((left, bottom))} H{number(right)} V{number(top)} H{number(left)} Z"
        else:
            radius = min(half_w, half_h)
            r = number(radius)
            if half_w >= half_h:
                a, b = left + radius, right - radius
                path = (
                    f"M{xy((a, bottom))} H{number(b)} A{r} {r} 0 0 1 {xy((b, top))} "
                    f"H{number(a)} A{r} {r} 0 0 1 {xy((a, bottom))} Z"
                )
            else:
                a, b = bottom + radius, top - radius
                path = (
                    f"M{xy((right, a))} V{number(b)} A{r} {r} 0 0 1 {xy((left, b))} "
                    f"V{number(a)} A{r} {r} 0 0 1 {xy((right, a))} Z"
                )
    if "hole_diameter" in aperture:
        path += " " + circle_path(x, y, aperture["hole_diameter"] / 2)
    return path


def stroke(d: str, color: str, width: float) -> str:
    return (
        f'<path d="{d}" fill="none" stroke="{color}" '
        f'stroke-width="{number(width)}" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def copper_mask(role: str, layer: dict, rect: str) -> str:
    shapes = [f'<rect {rect} fill="black"/>']
    for obj in layer["objects"]:
        color = "white" if obj["polarity"] == "dark" else "black"
        if obj["kind"] == "flash":
            shapes.append(f'<path d="{flash_path(obj)}" fill="{color}" fill-rule="evenodd"/>')
        elif obj["kind"] == "region":
            shapes.append(f'<path d="{path_data(obj["segments"])} Z" fill="{color}" fill-rule="nonzero"/>')
        else:
            shapes.append(stroke(path_data([obj]), color, obj["aperture"]["diameter"]))
    return (
        f'<mask id="{role}" maskUnits="userSpaceOnUse" maskContentUnits="userSpaceOnUse" '
        f'{rect} style="mask-type:luminance">\n' + "\n".join(shapes) + "\n</mask>"
    )


def drill_shape(obj: dict) -> str:
    color = "#0a7669" if obj["via"] else "#a44883" if obj["plated"] else "#36588f"
    if obj["kind"] == "hole":
        x, y = map(number, obj["at"])
        return f'<circle cx="{x}" cy="{y}" r="{number(obj["diameter"] / 2)}" fill="{color}"/>'
    return stroke(path_data([{"kind": "line", "start": obj["start"], "end": obj["end"]}]), color, obj["diameter"])


def label(x: int, y: int, content: str, *, size: int, color: str = "#21302a", weight: int = 400) -> str:
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}">{content}</text>'


def render_preview(geometry: dict) -> str:
    layers = geometry["layers"]
    drill = geometry["drill"]
    outline = layers["board_outline"]
    (x0, y0), (x1, y1) = outline["centerline_bounds_mm"]
    bounds = [layer["bounds_mm"] for layer in layers.values()]
    for obj in drill["objects"]:
        radius = obj["diameter"] / 2
        points = (obj["at"],) if obj["kind"] == "hole" else (obj["start"], obj["end"])
        bounds.extend(((x - radius, y - radius), (x + radius, y + radius)) for x, y in points)
    low_x = min(low[0] for low, _ in bounds) - 1
    high_x = max(high[0] for _, high in bounds) + 1
    low_y = min(low[1] for low, _ in bounds) - 1
    high_y = max(high[1] for _, high in bounds) + 1
    width, height = high_x - low_x, high_y - low_y
    rect = f'x="{number(low_x)}" y="{number(low_y)}" width="{number(width)}" height="{number(height)}"'
    scale = min(300 / width, 515 / height)
    cx, cy = (low_x + high_x) / 2, (low_y + high_y) / 2
    profile = "\n".join(stroke(path_data([obj]), "#192f29", 0.17) for obj in outline["objects"])

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1176" height="760" viewBox="0 0 1176 760"'
        ' font-family="system-ui, Segoe UI, sans-serif" role="img" aria-labelledby="title description">',
        '<title id="title">GerberGuard manufacturing geometry</title>',
        '<desc id="description">Top copper, bottom copper viewed from the same side, and the board outline'
        ' with plated and non-plated holes and slots.</desc>',
        '<rect width="1176" height="760" fill="#eef2ed"/>',
        label(26, 49, "GerberGuard", size=32, weight=700),
        label(27, 78, f"Manufacturing geometry  /  Outline: {x1-x0:.2f} × {y1-y0:.2f} mm", size=16),
        "<defs>",
        *(copper_mask(role, layers[role], rect) for role in ("top_copper", "bottom_copper")),
        "</defs>",
    ]
    panels = [
        ("top_copper", "Top copper", "Top view", "#b65b29"),
        ("bottom_copper", "Bottom copper", "Top view, aligned", "#256e73"),
        ("board_outline", "Board outline and drill", f"{drill['unique_features']} unique drill features", None),
    ]
    for index, (role, title, subtitle, color) in enumerate(panels):
        x = 24 + index * 382
        parts.extend([
            f'<rect x="{x}" y="103" width="364" height="638" rx="15" fill="#fffefa" stroke="#d2dcd2"/>',
            label(x + 19, 139, title, size=22, weight=650),
            label(x + 19, 162, subtitle, size=14, color="#455a52"),
            f'<g transform="translate({x + 182} 434) scale({number(scale)} {number(-scale)}) '
            f'translate({number(-cx)} {number(-cy)})">',
        ])
        if color:
            parts.append(f'<rect {rect} fill="{color}" mask="url(#{role})"/>')
        else:
            parts.extend(drill_shape(obj) for obj in drill["objects"])
        parts.extend([profile, "</g>"])
        if color:
            parts.append(label(x + 19, 714, f"{len(layers[role]['objects'])} drawn objects", size=13))
        else:
            for offset, color, name in [
                (22, "#0a7669", "Via"), (86, "#a44883", "Plated"), (175, "#36588f", "Non-plated")
            ]:
                parts.append(f'<circle cx="{x + offset}" cy="710" r="4" fill="{color}"/>')
                parts.append(label(x + offset + 9, 714, name, size=13))
    return "\n".join([*parts, "</svg>", ""])
