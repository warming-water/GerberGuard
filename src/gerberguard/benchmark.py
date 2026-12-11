"""Offline board-by-board diagnostics. Never mix observational results with E0–E3."""

from collections import Counter
import csv
from hashlib import sha256
import json
from math import dist
from pathlib import Path
from time import perf_counter

from shapely.errors import ShapelyError

from gerberguard.comparison import compare
from gerberguard.connectivity import reconstruct
from gerberguard.manufacturing import parse_manufacturing
from gerberguard.outline import close_gaps
from gerberguard.placement import check_placement, parse_cpl, XY_TOL
from gerberguard.report import code

INPUT_ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, csv.Error, ShapelyError)


def small_direction_offsets(report):
    """Keep the strict verdict, but identify residuals within the positional tolerance."""
    refs = []
    for check in report["checks"]:
        if check["issues"] != ["pin1_direction"]:
            continue
        pin, row = check["pin1"], check["cpl"]
        expected = [pin["expected_mm"][i] - check["origin_mm"][i] for i in (0, 1)]
        observed = [row["pad_mm"][i] - row["ref_mm"][i] for i in (0, 1)]
        if dist(expected, observed) <= XY_TOL:
            refs.append(check["ref"])
    return refs


def measure(directory: Path):
    start = perf_counter()
    result = {"id": directory.name, "errors": {}, "ms": {}, "sha256": {}}

    def stage(name, action):
        before = perf_counter()
        try:
            return action()
        except INPUT_ERRORS as exc:
            result["errors"][name] = str(exc)
            return None
        finally:
            result["ms"][name] = round((perf_counter() - before) * 1000, 3)

    def read(name):
        data = (directory / name).read_bytes()
        result["sha256"][name] = sha256(data).hexdigest()
        return data

    def reference():
        data = json.loads(read("reference.json"))
        result["pcb"] = data["pcb"]
        result["layers"] = len(data["copper_layers"])
        result["parts"] = len(data["components"])
        result["pads"] = sum(len(p["pads"]) for p in data["components"])
        result["no_pads"] = [p["ref"] for p in data["components"] if not p["pads"]]
        return data

    def placement():
        report = check_placement(ref, parse_cpl(read("cpl.tsv")))
        report["issues"] = dict(Counter(i for c in report["checks"] for i in c["issues"]))
        report["small_direction_offsets"] = small_direction_offsets(report)
        return report

    def parse():
        read("gerber.zip")
        g = parse_manufacturing(directory / "gerber.zip", through_stack=True)
        result["features"] = g["drill"]["unique_features"]
        result["objects"] = {k: len(v["objects"]) for k, v in g["layers"].items()}
        return g

    def rebuild():
        result["outline_pairs"] = close_gaps(geometry["layers"]["board_outline"]["objects"])
        physical = reconstruct(geometry, through_stack=True)
        result["physical"] = physical["summary"]
        return physical

    ref = stage("reference", reference)
    if ref is not None:
        result["placement"] = stage("placement", placement)
    geometry = stage("parse", parse)
    if geometry is not None:
        board = stage("reconstruct", rebuild)
        if board is not None and ref is not None:
            result["network"] = stage("compare", lambda: compare(ref, board))
    result["ms"]["total"] = round((perf_counter() - start) * 1000, 3)
    result["passed"] = (not result["errors"] and not result["no_pads"]
                        and result["network"]["verdict"] == result["placement"]["verdict"] == "equivalent")
    return result


def markdown(rows):
    lines = [
        "# 多板实测记录", "",
        "每行独立读取一套原始输入。短接按分量计，开路按网络计，均为待复核候选。"
        "横线表示未取得结果。计时包含读取与计算，不含 EDA 导出和报告写盘。", "",
        "| 输入 | 层 | 器件 | 物理分量 | 映射/焊盘 | 短接/开路 | CPL 匹配 | 旋转差异 | 一脚方向差异/无法判定 | 总秒数 | 详情 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    notes = []
    for row in rows:
        label = code(row.get("pcb") or row["id"])
        net = row.get("network") or {}
        s = net.get("summary", {})
        cp = row.get("placement") or {}
        issues = cp.get("issues", {})
        mapped = f"{s.get('mapped', '—')}/{row.get('pads', '—')}"
        defects = f"{s['shorts']}/{s['opens']}" if s else "—"
        rotation = len(cp["rotation_errors"]) if cp else "—"
        pin = f"{issues.get('pin1_direction', 0)}/{len(cp['unresolved'])}" if cp else "—"
        status = "通过" if row["passed"] else "未完成" if row["errors"] else "需复核"
        lines.append(f"| {label} | {row.get('layers','—')} | {row.get('parts','—')} | "
                     f"{row.get('physical',{}).get('components','—')} | {mapped} | {defects} | "
                     f"{cp.get('matched','—')} | {rotation} | {pin} | {row['ms']['total']/1000:.3f} | "
                     f"[{status}]({row['file']}) |")
        notes.extend(f"- {label} {name} 阶段未完成，{code(error)}" for name, error in row["errors"].items())
        if row.get("outline_pairs"):
            notes.append(f"- {label} 板框配对 {len(row['outline_pairs'])} 处，详见记录中的 outline_pairs。")
        if cp.get("small_direction_offsets"):
            notes.append(f"- {label} 有 {len(cp['small_direction_offsets'])} 处一脚角差超限，"
                         "但相对位置向量偏差在 0.005 mm 内，保留差异供复核。")
        if row.get("no_pads"):
            notes.append(f"- {label} 未读到焊盘的器件为 {code(', '.join(row['no_pads']))}。")
    return "\n".join([*lines, "", *notes, ""])


def benchmark(inputs, output):
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, directory in enumerate(inputs, 1):
        row = measure(directory)
        row["file"] = f"board-{i:02d}.json"
        (output / row["file"]).write_text(json.dumps(row, ensure_ascii=False, allow_nan=False, indent=2),
                                          encoding="utf-8")
        rows.append(row)
    (output / "summary.md").write_text(markdown(rows), encoding="utf-8")
    return rows
