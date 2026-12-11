"""Chinese experiment summary with links to replay evidence."""


def rate(value):
    return "—" if value is None else f"{value:g}%"


def observations(name, runs):
    first = runs[0]["observed"]
    if name == "E2":
        on, off = first["present"], first["missing"]
        alerts = "、".join(off["events"]) or "无告警"
        return (f'有槽 {on["distance_mm"]:.6f} mm，缺槽 {off["distance_mm"]:.6f} mm，'
                f'样例阈值 {off["minimum_mm"]:g} mm。{alerts}')
    data = next(iter(first.values()))
    if name == "E0":
        return f'{data["mapped"]} 个焊盘，{data["verified_nets"]} 个网络通过，核验 {data["pin1_checked"]} 个一脚'
    if name == "E1" and "pin" in data:
        return f'{data["pin"]}，{data["from_deg"]:g}° → {data["to_deg"]:g}°，方向差 {data["delta_deg"]:+g}°'
    if name == "E3" and data["bridges_mm"]:
        x, y = data["bridges_mm"][0]
        nets = "、".join(s.removeprefix("short:") for s in data["events"] if s.startswith("short:"))
        return f'{nets} 短接，中心 ({x:.5f}, {y:.5f}) mm，涉及 {"、".join(data["pads"])}'
    return "未取得预期定位证据"


def render_summary(summary):
    totals, env = summary["statistics"], summary["environment"]
    cases = summary["cases"]
    positives = sum(bool(target["events"]) for case in cases.values() for target in case["expected"].values())
    negatives = sum(len(case["expected"]) for case in cases.values()) - positives
    result = "全部符合预期" if summary["passed"] else "存在不符合预期的结果"
    lines = [
        "# GerberGuard · 冻结实验复跑报告", "",
        f'**{result}**　{len(cases)} 个案例各运行 {summary["repeat"]} 轮，'
        f'{totals["passed"]}/{totals["runs"]} 次案例运行符合冻结预期。', "",
        f'每轮含 {positives} 组异常输入和 {negatives} 组正常输入。各轮重复相同数据，仅反映本组样例的检出和运行稳定性。', "",
        "| 指标 | 结果 | 计数 |", "|---|---:|---|",
        f'| 检出率 | {rate(totals["detection_percent"])} | 检出 {totals["tp"]}，漏报 {totals["fn"]} |',
        f'| 误报率 | {rate(totals["false_positive_percent"])} | 误报 {totals["fp"]}，正常通过 {totals["tn"]} |',
        f'| 异常输入中的额外告警 | {totals["extra_events"]} | 单列，不进入正常对照的误报率 |',
        "", "## 实测结果", "",
        "| 案例与首轮证据 | 首轮实测 | 符合预期 | 检出 | 漏报 | 误报 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, case in cases.items():
        s = case["statistics"]
        lines.append(f'| [{name} {case["title"]}]({name}/evidence.json) | {observations(name, case["runs"])} | '
                     f'{s["passed"]}/{s["runs"]} | {s["tp"]} | {s["fn"]} | {s["fp"]} |')
    if "E3" in cases and cases["E3"].get("diagram"):
        lines.extend(["", "![原板与故障副本的实测铜区](E3/bridge.svg)", "",
                      "橙色区域来自两份顶层铜几何的差集。E3 仅供测试，禁止用于生产。"])
    lines.extend(["", "## 耗时分布", "",
                  "| 案例 | 最小 ms | 平均 ms | 中位 ms | P95 ms | 最大 ms |",
                  "|---|---:|---:|---:|---:|---:|"])
    for name, case in cases.items():
        t = case["statistics"]["timing_ms"]
        lines.append(f'| {name} | {t["min"]:.3f} | {t["mean"]:.3f} | {t["median"]:.3f} | '
                     f'{t["p95"]:.3f} | {t["max"]:.3f} |')
    lines.extend([
        "", f'各次计时合计 {totals["timing_ms"]["total"]/1000:.3f} 秒。P95 取升序第 ⌈0.95 × N⌉ 项。',
        "", "## 统计口径", "",
        "- 检出率为检出次数除以异常输入次数。每组异常输入必须报出所有预期事件才算检出。"
        "误报率为产生告警的正常输入次数除以正常输入次数。分母为零时显示 —。",
        "- E0 为原板对照。E2 同时测有槽和缺槽两份输入，缺槽与距离越限合计为一次异常。"
        "额外告警、角度或坐标不符等都会导致该次案例验收失败。",
        "- E0、E1、E3 每轮重新解析 ZIP、反建物理分量并核验网络与 CPL。E3 另计新增铜区定位。"
        "E2 单独计两份 Excellon 的解析和最短路径计算。计时不含安装、准备副本、哈希预检和报告写盘。",
        "- 槽样例仅计算给定板面和电极的平面路径，不用于安规合规判定。",
        "", f'运行环境为 GerberGuard {env["gerberguard"]}，Python {env["python"]}，'
        f'{env["platform"]} {env["machine"]}，Gerbonara {env["gerbonara"]}，Shapely {env["shapely"]}。',
        "", f'冻结版本为 `{summary["suite"]}`。清单 SHA-256 为 `{summary["manifest_sha256"]}`。',
        "", "[查看各轮耗时、输入哈希、判定与预期值](summary.json)", "",
    ])
    return "\n".join(lines)
