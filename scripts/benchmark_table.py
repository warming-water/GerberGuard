"""Aggregate completed benchmark runs without exporting design identifiers."""

from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path
from statistics import median


def collect(directories):
    if not directories or len({p.resolve() for p in directories}) != len(directories):
        raise ValueError("specify distinct benchmark directories")
    runs = []
    for directory in directories:
        paths = sorted(directory.glob("board-*.json"))
        if not paths or not (directory / "summary.md").is_file():
            raise ValueError(f"incomplete run: {directory}")
        data = [json.loads(p.read_bytes()) for p in paths]
        if any(d["errors"] or not d.get("network") or not d.get("placement") for d in data):
            raise ValueError(f"missing checks in {directory}")
        runs.append(data)
    for group in zip(*runs, strict=True):
        first = group[0]
        for other in group[1:]:
            if {k: v for k, v in other.items() if k != "ms"} != {
                    k: v for k, v in first.items() if k != "ms"}:
                raise ValueError(f"inputs, order or results changed for {first['file']}")
        yield group


def table(directories):
    groups = list(collect(directories))
    lines = [
        "# 多工程性能边界实测", "",
        f"共 {len(groups)} 块 PCB，每板 {len(directories)} 轮。"
        "按输入顺序编号，已逐板核对输入哈希和除计时外的全部结果。", "",
        "## 规模与覆盖", "",
        "| 编号 | 铜层 | 器件 | 孔槽 | 分量 | 映射焊盘 / 总数 | 孔壁补充映射 | 已核验网络 / 有名网络 | 一脚精度容差内 / 无法判定 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    timing = [
        "", "## 单板耗时（秒）", "",
        "各阶段取中位数。总耗时包含读取与计算，不含 EDA 导出及报告写盘。分项中位数之和可能与总耗时中位数不同。", "",
        "| 编号 | 设计基准 | CPL | 解析 | 反建 | 比对 | 总计最短 | 总计中位 | 总计最长 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for i, group in enumerate(groups, 1):
        board = group[0]
        network, placement = board["network"], board["placement"]
        counts = network["summary"]
        rim = sum(p.get("method") == "via_rim" for p in network["pad_mappings"])
        lines.append(f"| {i:02} | {board['layers']} | {board['parts']} | {board['features']} | "
                     f"{board['physical']['components']} | {counts['mapped']} / {counts['pads']} | "
                     f"{rim} | {counts['verified_nets']} / {counts['named_nets']} | "
                     f"{len(placement['small_direction_offsets'])} / {len(placement['unresolved'])} |")
        stages = ["reference", "placement", "parse", "reconstruct", "compare", "total"]
        times = {k: [row["ms"][k] / 1000 for row in group] for k in stages}
        if not all(isfinite(t) and t >= 0 for samples in times.values() for t in samples):
            raise ValueError("invalid timings")
        values = [median(times[k]) for k in stages[:-1]]
        values.extend(fn(times["total"]) for fn in (min, median, max))
        timing.append(f"| {i:02} | " + " | ".join(f"{v:.4f}" for v in values) + " |")
    return "\n".join([*lines, *timing, "",
                      "本表只反映这组样例的实测规模和耗时。网络核验数、焊盘覆盖率及整板通过状态须分开解读。", ""])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        content = table(args.directories)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8", newline="\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
