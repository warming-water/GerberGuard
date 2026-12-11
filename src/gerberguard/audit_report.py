"""Human-readable assembly evidence, slot geometry and fault-control results."""

from collections import Counter

from gerberguard.report import code, identifiers, render_report

STATUS = {"equivalent": "通过", "different": "发现差异", "incomplete": "需复核"}
PROBLEM = {
    "side": "装配面", "footprint": "封装", "reference_position": "参考点", "rotation": "旋转角",
    "pin1_unresolved": "一脚无法核验", "pin1_position": "一脚坐标", "pin1_direction": "一脚方向",
    "missing_slot": "隔离槽缺失", "slot_geometry": "槽位置或尺寸不符", "below_minimum": "距离低于阈值",
}


def findings(items):
    return "、".join(PROBLEM[i] for i in items) or "通过"


def point(p):
    return f"({p[0]:.5f}, {p[1]:.5f})"


def show_diagram(report):
    return (set(report["controls"]) == {"rotation", "missing"}
            and report["controls"]["rotation"]["target"]["pin1"] is not None)


def render_audit(report):
    assembly, controls, slot = report["assembly"], report["controls"], report["slot"]
    network = report["network"]
    s = network["summary"]
    sides = Counter(c["cpl"]["side"] for c in assembly["checks"])
    lines = [
        f'# {code(report["pcb"])} · 制造与装配核验', "",
        f'**综合结果　{STATUS[report["verdict"]]}**', "",
        "| 核验范围 | 实测结果 | 判定 |", "|---|---|---|",
        f'| 原板网络 | {s["mapped"]}/{s["pads"]} 个焊盘，{s["verified_nets"]}/{s["named_nets"]} 个有名网络，'
        f'{s["shorts"]} 处短路，{s["opens"]} 个开路网络 | {STATUS[network["verdict"]]} |',
        f'| 原始 CPL | 匹配 {assembly["matched"]}/{assembly["parts"]} 个位号，'
        f'核验 {assembly["pin1_checked"]} 个一脚，旋转异常 {len(assembly["rotation_errors"])} 个 | '
        f'{STATUS[assembly["verdict"]]} |',
    ]
    if slot:
        lines.append(f'| 独立槽孔样例 | 表面路径 {slot["distance_mm"]:.6f} mm | {findings(slot["issues"])} |')
    for key, title in [("rotation", "旋转异常检出测试"), ("missing", "缺槽检出测试")]:
        if key in controls:
            lines.append(f'| {title} | 人为变更的副本 | {"检出符合预期" if controls[key]["verified"] else "未达到预期"} |')
    lines.extend(["", "原板检查、独立几何样例和人为注入的故障分别计数。所有判定由确定性算法生成。", ""])
    if show_diagram(report):
        lines.extend(["![一脚投影与独立槽孔表面路径](evidence.svg)", ""])

    if "rotation" in controls:
        test = controls["rotation"]
        part = test["target"]
        pin = part["pin1"]
        lines.extend([
            f'## 旋转对照 · {code(part["ref"])}', "",
            f'仅在 CPL 内存副本上给目标位号的 Rotation 增加 90°。异常位号为 {identifiers(test["detected_refs"])}。', "",
            f'- CPL 第 {part["cpl"]["line"]} 行，设计 {part["expected_deg"]:g}°，副本 {part["cpl"]["rotation_deg"]:g}°，'
            f'相对设计偏差 {part["rotation_delta_deg"]:+g}°。',
        ])
        if pin:
            lines.extend([
                f'- {code(pin["pad"])} 的设计坐标为 {point(pin["expected_mm"])} mm。'
                f'副本原样保留的 Pad X/Y 为 {point(pin["recorded_mm"])} mm。',
                f'- 按副本角度绕参考点旋转后，一脚预测坐标为 {point(pin["projected_mm"])} mm，'
                f'方向偏差 {pin["projected_delta_deg"]:+g}°，距设计位置 {pin["projected_error_mm"]:.6f} mm。',
            ])
        lines.extend([f'- 副本 SHA-256 为 {code(test["sha256"])}。', ""])

    if slot:
        case = slot["case"]
        expected = case["expected_slot"]
        lines.extend([
            "## 隔离槽与表面爬电距离 · 独立样例", "",
            f'板框为 {point(case["board_mm"][:2])} 至 {point(case["board_mm"][2:])} mm。'
            f'期望非金属化贯通槽 {code(expected["id"])} 的中心线从 {point(expected["start"])} '
            f'到 {point(expected["end"])} mm，宽 {expected["diameter"]:g} mm。', "",
            "。".join(f'电极 {code(e["id"])} 中心 {point(e["center"])} mm，半径 {e["radius"]:g} mm'
                     for e in case["electrodes"]) + "。", "",
            "| 输入 | 实际槽 | 最短表面路径 | 相对阈值余量 | 判定 |", "|---|---|---:|---:|---|",
        ])
        runs = [("原样例", slot)]
        if "missing" in controls:
            runs.append(("缺槽对照", controls["missing"]["result"]))
        for name, run in runs:
            d = run["actual_slot"]
            description = f'{point(d["start"])} → {point(d["end"])}，宽 {d["diameter"]:g} mm' if d else "无"
            lines.append(f'| {name} | {description} | {run["distance_mm"]:.6f} mm | '
                         f'{run["margin_mm"]:+.6f} mm | {findings(run["issues"])} |')
        lines.append("")
        for name, run in runs:
            path = run["path_preview_mm"]
            lines.append(f'- {name}路径两端为 {point(path[0])} 和 {point(path[-1])} mm，'
                         f'沿槽边界行进 {run["boundary_length_mm"]:.6f} mm。')
        if "missing" in controls:
            lines.append(f'- 两次测得的路径长度相差 {controls["missing"]["reduction_mm"]:.6f} mm。')
        lines.extend(["", f'本例阈值 {case["minimum_path_mm"]:g} mm 由样例指定。只计算同一平面两圆形铜电极边缘之间'
                      '绕过贯通槽的最短路径，允许沿槽边界行进。未计槽壁、背面、涂层、材料和污染等级。'
                      '该结果不构成安规认证，也不代表 USB 拓展坞的绝缘性能。', ""])

    lines.extend([
        "## 真实 CPL 逐项核验", "",
        f'已匹配顶层 {sides["T"]} 项、底层 {sides["B"]} 项。缺失 {len(assembly["missing"])} 个，'
        f'多出 {len(assembly["extra"])} 个，一脚无法核验 {len(assembly["unresolved"])} 个。', "",
        f'顶视坐标以逆时针为正，角差折算到 [−180°, 180°)。参考点和一脚坐标容差 {assembly["xy_tolerance_mm"]} mm，'
        f'旋转角和一脚方向容差 {assembly["angle_tolerance_deg"]}°。'
        '一脚记录方向取 Ref 指向 Pad 的向量，预测方向由设计一脚向量加旋转角差得到。'
        '本项核对导出数据，不推断实物极性、料带方向或实装状态。', "",
        "| 位号 | 面 | 设计角 | CPL 角 | 角差 | 一脚记录方向差 | 一脚记录位置误差 | 判定 |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ])
    for p in assembly["checks"]:
        pin = p["pin1"]
        evidence = f'{pin["recorded_delta_deg"]:+.5f}° | {pin["recorded_error_mm"]:.6f} mm' if pin else "— | —"
        lines.append(f'| {code(p["ref"])} | {p["cpl"]["side"]} | {p["expected_deg"]:g}° | '
                     f'{p["cpl"]["rotation_deg"]:g}° | {p["rotation_delta_deg"]:+g}° | {evidence} | {findings(p["issues"])} |')
    lines.append("")
    adjusted = [p for p in assembly["checks"] if (p["pin1"] or {}).get("within_resolution")]
    if adjusted:
        lines.append("短于 1 mm 的一脚向量在其他字段均通过时，允许最大 0.5° 的方向差，"
                     "同时要求向量残差不超过 0.0025 mm。旋转角仍独立核验。")
        for p in adjusted:
            error = p["pin1"]["within_resolution"]["vector_error_mm"]
            lines.append(f'- {code(p["ref"])} 一脚方向在精度容差内，向量残差 {error:.6f} mm。')
        lines.append("")
    for key, title in [("missing", "缺失位号"), ("extra", "多余位号"), ("unresolved", "一脚无法核验")]:
        if assembly[key]:
            lines.append(f'- {title}为 {identifiers(assembly[key])}。')
    for p in assembly["checks"]:
        pin = p["pin1"]
        if p["issues"] and pin:
            lines.append(f'- 第 {p["cpl"]["line"]} 行 {code(pin["pad"])} 的设计坐标为 {point(pin["expected_mm"])} mm，'
                         f'记录坐标为 {point(pin["recorded_mm"])} mm，按角度预测为 {point(pin["projected_mm"])} mm，'
                         f'预测方向偏差 {pin["projected_delta_deg"]:+g}°。')
    lines.extend(["", "## 输入追溯", "", "[读取完整 JSON 报告](report.json)", "",
                  "| 输入 | SHA-256 |", "|---|---|"])
    for name, digest in report["inputs_sha256"].items():
        lines.append(f"| {code(name)} | {code(digest)} |")
    lines.extend(["", "## 附录 · PCB 焊盘与网络核验", ""])
    digest = report["inputs_sha256"]
    network_md = render_report(dict(network, inputs_sha256={
        "pcb_reference": digest["pcb_reference"], "components": digest["components"],
        "geometry_from_components": report["geometry_sha256"],
    }))
    for line in network_md.splitlines()[2:]:
        lines.append("#" + line if line.startswith("## ") else line)
    return "\n".join([*lines, ""])
