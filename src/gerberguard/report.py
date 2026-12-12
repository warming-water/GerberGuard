"""Render the portable, human-readable companion to the JSON comparison."""

from collections import Counter
from html import escape

VERDICTS = {"equivalent": "焊盘网络等价", "different": "发现连接差异", "incomplete": "证据不足，需复核"}
LAYERS = {"top_copper": "顶层", "bottom_copper": "底层", "multilayer": "多层", "unknown": "未知层"}
ISSUES = {"short": "短路", "open": "开路", "incomplete": "未完全映射", "unnamed_contact": "接触无名焊盘"}
REASONS = {
    "no_copper_at_center": "指定层的中心点无铜", "unsupported_layer": "图层不支持",
    "no_centered_drill": "未找到中心对齐的孔槽", "multiple_drills": "多个候选孔槽",
    "nonplated_drill": "孔槽未金属化", "no_cross_layer_contact": "镀孔未形成跨层接触",
    "multiple_components": "存在多个候选分量",
}


def code(value):
    text = escape(str(value)).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
    return f"<code>{text}</code>"


def identifiers(values):
    return "、".join(map(code, values)) or "无"


def evidence(partitions):
    return "。".join(f"{code(key)}（{identifiers(members)}）" for key, members in partitions.items())


def render_report(report):
    s, transform = report["summary"], report["alignment"]
    dx, dy = transform["translation_mm"]
    origin = f"按画布原点平移 ({dx}, {dy}) mm。" if dx or dy else "沿用原点和轴向。"
    pads = report["pad_mappings"]
    layers = Counter(p["layer"] for p in pads)
    by_id = {p["pad"]: p for p in pads}
    lines = [
        f'# {escape(report["pcb"])} · 网络等价性核验', "",
        f'**{VERDICTS[report["verdict"]]}**　已唯一映射 {s["mapped"]}/{s["pads"]} 个焊盘'
        f'（{s["coverage_percent"]:.2f}%），检出 {s["shorts"]} 处短路、{s["opens"]} 个开路网络。', "",
        "| 核验项 | 结果 |", "|---|---|",
        f'| 焊盘分布 | 顶层 {layers["top_copper"]}，底层 {layers["bottom_copper"]}，多层 {layers["multilayer"]} |',
        f'| 有名网络的焊盘 | 已映射 {s["mapped_named_pads"]}/{s["named_pads"]} |',
        f'| 有名网络 | 通过 {s["verified_nets"]}/{s["named_nets"]} |',
        f'| 物理分量 | 有焊盘定位 {s["anchored_components"]}/{s["physical_components"]} |',
        f'| 无法唯一映射 | 未匹配 {s["unmatched"]}，歧义 {s["ambiguous"]} |',
        f'| 未分配网络名 | {s["unnamed"]} 个焊盘，单独检查是否与其他焊盘相连 |',
        "", "## 差异与待复核项", "",
        "短路按含多个有名网络的分量计数，开路按跨多个分量的有名网络计数。仅使用唯一映射的焊盘判定。", "",
        "| 项目 | 定位证据 |", "|---|---|",
    ]
    for title, events, key, field in [
        ("短路", report["shorts"], "component", "nets"), ("开路", report["opens"], "net", "components")
    ]:
        if not events:
            lines.append(f"| {title} | 未发现 |")
        for event in events:
            lines.append(f"| {title} {code(event[key])} | {evidence(event[field])} |")
    for title, field in [("未匹配焊盘", "unmatched_pads"), ("歧义焊盘", "ambiguous_pads")]:
        if not report[field]:
            lines.append(f"| {title} | 无 |")
        for key in report[field]:
            pad = by_id[key]
            lines.append(f'| {title} {code(key)} | {REASONS[pad["reason"]]}，'
                         f'候选分量 {identifiers(pad["candidate_components"])}，孔槽 {identifiers(pad["drill_indices"])} |')
    lines.append(f'| 未定位到焊盘的分量 | {identifiers(report["unanchored_components"])} |')
    shared = {e["component"]: e["pads"] for e in report["unnamed_contacts"]}
    lines.append(f'| 无名焊盘与其他焊盘相连 | {evidence(shared) or "未发现"} |')
    for key in report["unnamed_pads"]:
        owner = by_id[key]["component"]
        note = "待复核" if not owner or owner in shared else "该分量仅有此焊盘"
        lines.append(f'| 无名焊盘 {code(key)} | {code(owner or "未定位")}，{note} |')

    lines.extend(["", "## 有名网络与物理分量", "",
                  "| 设计网络 | 焊盘数 | 物理分量 | 结果 |", "|---|---:|---|---|"])
    for net in report["networks"]:
        status = "、".join(ISSUES[i] for i in net["issues"]) or "通过"
        lines.append(f'| {code(net["net"])} | {net["pad_count"]} | {identifiers(net["components"])} | {status} |')

    lines.extend([
        "", "## 映射方法与适用范围", "",
        f'- PCB 数据坐标乘以 {transform["mm_per_mil"]} 转为毫米，{origin}'
        f'两份板框外接矩形的最大边界偏差为 {transform["max_bounds_error_mm"]:.9f} mm，'
        f'允许值为 {transform["bounds_tolerance_mm"]} mm。',
        '- 表贴焊盘按指定层的中心点与剩余铜区相交定位。底层按相同顶视坐标处理。',
        f'- 多层焊盘按孔心或槽中心定位，中心距离上限为 {transform["drill_center_tolerance_mm"]} mm。'
        '要求唯一金属化孔槽及跨层孔壁接触。',
        '- 结论限于 PCB 基准中器件焊盘的网络分组。未覆盖焊盘完整形状、加工公差、装配方向或实板电测。',
        "", "## 焊盘映射明细", "",
        "坐标单位为 mm。孔槽序号沿用制造几何中的顺序，从 1 开始。", "",
        "| 焊盘 | 网络 | 层 | X | Y | 铜区 | 孔槽序号 | 分量或原因 |",
        "|---|---|---|---:|---:|---|---|---|",
    ])
    for p in pads:
        x, y = p["xy_mm"]
        result = code(p["component"]) if p["component"] else REASONS[p["reason"]]
        lines.append(f'| {code(p["pad"])} | {code(p["net"]) if p["net"] else "未命名"} | {LAYERS[p["layer"]]} '
                     f'| {x:.6f} | {y:.6f} | {identifiers(p["islands"])} | {identifiers(p["drill_indices"])} | {result} |')

    lines.extend(["", "## 输入追溯", "", "[读取完整 JSON 报告](report.json)", "",
                  "| 输入 | SHA-256 |", "|---|---|"])
    for key, title in [("pcb_reference", "PCB 设计基准"), ("components", "物理分量"),
                       ("geometry_from_components", "制造几何（由分量文件记录）")]:
        lines.append(f'| {title} | {code(report["inputs_sha256"][key] or "未记录")} |')
    return "\n".join([*lines, ""])
