# GerberGuard

面向嘉立创 EDA 的 PCB 制造包一致性核验工具。通过独立读取原始设计和待生产文件，定位贴片坐标、旋转角和铜层连通关系中的差异。

`#嘉立创EDA AI生态热身赛`

## 当前进度

当前版本为 0.6.0。GerberGuard 面向下单前复核制造包的硬件工程师。从 Gerber 和 Excellon 反建双层铜的物理连接，核验焊盘网络，再用真实 CPL 检查装配面、旋转角和一脚方向。嘉立创 EDA 专业版 CLI 负责采集原工程基准，公开样例可离线核验。

**[四个可运行案例](#四个可运行案例) · [10 轮实测报告](examples/experiments/results/summary.md) · [逐次记录](examples/experiments/results/summary.json) · [目标验收表](#目标验收表)**

![E3 对照图。橙色铜桥将 U1 的 DM4 和 DP4 焊盘短接](examples/experiments/results/E3/bridge.svg)

[查看第五阶段完整核验报告](examples/stage5/report.md) · [读取 JSON 证据](examples/stage5/report.json)

![U1 一脚预测位置与独立隔离槽的路径对照](examples/stage5/evidence.svg)

E0 的 25 个位号均通过旋转角与一脚检查。在 CPL 副本上把 U1 从 90° 改成 180° 后，工具只报出 U1。独立槽孔样例中，移除隔离槽使最短表面路径从 12.312 mm 降至 8.000 mm，低于样例指定的 10 mm 阈值。

**USB 拓展坞 E0 的 106 个焊盘全部唯一映射，20 个有名网络全部通过。** 未发现短路、开路、未匹配或歧义焊盘。另有两个未分配网络名的焊盘，各自落在独立铜区，合计 22 个物理分量。

[查看 E0 网络等价性核验报告](examples/E0_usb_hub/verification/report.md) · [读取逐焊盘 JSON](examples/E0_usb_hub/verification/report.json)

[查看 E0 分量着色预览](examples/E0_usb_hub/connectivity/preview.svg) · [读取连通分量 JSON](examples/E0_usb_hub/connectivity/components.json)

## 快速开始

使用 Python 3.12 或更新版本。首次下载并安装时在 PowerShell 中执行以下命令。已下载仓库可从创建虚拟环境开始。

```powershell
git clone https://github.com/warming-water/GerberGuard.git
Set-Location GerberGuard
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\gerberguard.exe --help
.\.venv\Scripts\gerberguard.exe --version
.\.venv\Scripts\gerberguard.exe verify-fixture examples/E0_usb_hub
.\.venv\Scripts\gerberguard.exe experiment all
```

打开 [公开实测报告](examples/experiments/results/summary.md) 或本机的 `output/experiments/all/summary.md` 查看结果。四个案例各跑一次时应全部符合预期，命令退出码为 0。复跑不需要登录 EDA 或调用大模型。

## 四个可运行案例

在仓库根目录执行以下任一行即可单独复现。每条命令自行准备输入，无需依次运行。安装后也可以在虚拟环境中用 `python -m gerberguard` 替代可执行文件。

```powershell
.\.venv\Scripts\gerberguard.exe experiment E0
.\.venv\Scripts\gerberguard.exe experiment E1
.\.venv\Scripts\gerberguard.exe experiment E2
.\.venv\Scripts\gerberguard.exe experiment E3
```

| 案例 | 输入和变更 | 判定预期 | 运行证据 |
|---|---|---|---|
| E0 正常基线 | 原始 USB 拓展坞 Gerber ZIP、PCB 基准和 CPL | 106 个焊盘映射，20 个网络通过，25 个一脚可核验，无告警 | [E0 明细](examples/experiments/results/E0/evidence.json) |
| E1 旋转角偏置 | 仅把 CPL 副本中的 U1 从 90° 改为 180° | 只报 U1，定位 U1.1，预测方向偏差 +90° | [E1 明细](examples/experiments/results/E1/evidence.json) |
| E2 隔离槽缺失 | 独立平面样例，对照完整及删除 G85 指令的 NPTH 文件 | 有槽 12.312224 mm，缺槽 8.000000 mm。检出 S1 缺失及低于 10 mm 演示阈值 | [E2 明细](examples/experiments/results/E2/evidence.json) |
| E3 铜皮短接 | 真实 ZIP 副本的 GTL 增加一条 0.2032 mm 宽的铜线 | 只报 DM4 与 DP4 短接，铜桥中心 (13.54049, −56.51500) mm，物理分量由 22 个变为 21 个 | [E3 明细](examples/experiments/results/E3/evidence.json) |

每次执行默认写入 `output/experiments/<案例编号或 all>/`。查看 `summary.md` 汇总、`summary.json` 逐轮结果和各案例目录内的 `evidence.json` 首轮证据。可用 `--output` 指定其他目录。E1 与 E3 会在本机生成标记为测试用途的故障副本，**禁止将这些副本用于生产**。

### 一键批量复跑与统计

```powershell
.\.venv\Scripts\gerberguard.exe experiment all --repeat 10 --output output/stage6-results
```

`experiment` 对照[冻结清单](examples/experiments/manifest.json)验收。检出预期故障属于成功，退出码 0。输入损坏或运行失败返回 1，实际结果偏离预期返回 2。直接用 `audit` 检查故障件时，检出故障会返回 2。详见[冻结方法和统计定义](examples/experiments/README.md)。

| 实测项目 | E0 | E1 | E2 | E3 |
|---|---:|---:|---:|---:|
| 符合预期 | 10/10 | 10/10 | 10/10 | 10/10 |
| 平均耗时 ms | 1892.808 | 1861.994 | 2.539 | 1926.657 |
| P95 耗时 ms | 2115.273 | 1967.750 | 4.963 | 2013.648 |

实测检出率 **100%（30/30）**，误报率 **0%（0/20）**，漏报 **0 次**。每轮有 3 组异常输入、2 组正常输入，E2 包含有槽与缺槽两个条件。10 轮复用了相同输入，仅说明本组样例的可重复性，不能据此估计其他板型的检出率。E2 只计两份槽样例的解析和计算，其他案例均重新解析整板。

## 分步复核与自动化测试

```powershell
.\.venv\Scripts\gerberguard.exe parse --input examples/E0_usb_hub/manufacturing/gerber.zip --output output/E0_parsed
.\.venv\Scripts\gerberguard.exe reconstruct --input output/E0_parsed/geometry.json --output output/E0_connectivity
.\.venv\Scripts\gerberguard.exe compare --reference examples/E0_usb_hub/design/pcb-reference.json --components output/E0_connectivity/components.json --output output/E0_verification
.\.venv\Scripts\python.exe -m pytest
```

样例完整性检查成功时显示 `E0_USB_HUB: verified 6 files against manifest.json.` 并返回 0。缺文件、大小变化或哈希变化时返回 1。

解析命令直接读取 ZIP，不需要 EDA 客户端。它输出 `geometry.json` 和 `preview.svg`。E0 的板框中心线为 30 × 100 mm，钻孔文件中 142 条记录合并为 80 个唯一几何特征。查看 [已生成的 E0 预览](examples/E0_usb_hub/parsed/preview.svg) 和 [几何数据](examples/E0_usb_hub/parsed/geometry.json)。

反建命令只读取上一步的 `geometry.json`。请为两步指定不同的输出目录，保留各自的 `preview.svg`。在浏览器中单独打开反建预览，悬停图例或铜区可高亮整个分量。`components.json` 保留铜区多边形、分量归属、孔壁接触和输入哈希。算法假设和精度见 [数据流](ARCHITECTURE.md)。

## 复跑完整核验

下列命令直接使用已公开的物理分量。若已运行上面的反建步骤，可将 `--components` 换成 `output/E0_connectivity/components.json`。

```powershell
.\.venv\Scripts\gerberguard.exe audit `
  --reference examples/E0_usb_hub/design/pcb-reference.json `
  --components examples/E0_usb_hub/connectivity/components.json `
  --cpl examples/E0_usb_hub/manufacturing/cpl.tsv `
  --slot-case examples/isolation_slot/case.json `
  --drill examples/isolation_slot/present_NPTH.drl `
  --rotate-test U1 `
  --missing-test examples/isolation_slot/missing_NPTH.drl `
  --output output/stage5
```

打开 `output/stage5/report.md` 查看原板网络、逐位号角度与一脚、独立槽孔路径及两组异常对照。`report.json` 保留逐项证据和文件哈希。`evidence.svg` 展示一脚投影和槽孔路径。运行耗时显示在终端，报告不写入机器相关的计时值，便于逐字节复跑。

- 仅核验原板网络和真实 CPL 时，保留 `--reference`、`--components`、`--cpl`、`--output` 即可。
- `--rotate-test U1` 只修改内存副本的一个角度单元格。`--missing-test` 读取去掉槽孔指令的对照文件。对照组按是否正确检出判定，原始文件不变。
- 将故障文件直接作为 `--cpl` 或 `--drill` 主输入时，异常会触发退出码 2。槽样例与 USB 拓展坞相互独立，[几何假设和手算方法](examples/isolation_slot/README.md) 限定了测试范围。

## 读取网络专项报告

运行 `compare` 后打开 `output/E0_verification/report.md`。先看覆盖率和差异表，再按网络名、分量编号或位号查找焊盘明细。`report.json` 还保留候选分量、未匹配原因、孔槽中心偏差及输入文件哈希。也可直接将 `--components` 指向仓库内的 `examples/E0_usb_hub/connectivity/components.json`。

| 退出码 | 含义 |
|---|---|
| 0 | 所选核验通过，启用的故障对照均按预期检出 |
| 1 | 输入、坐标系或文件读写异常，本次未成功生成报告 |
| 2 | 存在网络、装配、槽孔或距离差异，或故障对照未达到预期 |
| 3 | 尚无已证实的差异，但映射或核验证据不完整 |

分步命令和 E0–E3 以双层板为基准。含内层铜的嘉立创制造包请用下方的多板测试命令，避免只用外层铜得出结论。网络核验针对器件焊盘之间的连接关系，不涵盖焊盘完整形状和实板电测。

## 多工程本地测试

每块 PCB 单独建一个文件夹，放入同次导出的 `gerber.zip`、`cpl.tsv` 和 `reference.json`。后者与 [E0 PCB 基准](examples/E0_usb_hub/design/pcb-reference.json) 使用相同字段，须从原工程独立读取器件、焊盘、板框及铜层。已有制造包无法替代原工程基准。

以下命令用公开 E0 验证入口。将其他板的文件夹追加在 `--input` 后即可批量运行。

```powershell
New-Item -ItemType Directory -Force output/boards/E0 | Out-Null
Copy-Item examples/E0_usb_hub/design/pcb-reference.json output/boards/E0/reference.json
Copy-Item examples/E0_usb_hub/manufacturing/gerber.zip output/boards/E0/
Copy-Item examples/E0_usb_hub/manufacturing/cpl.tsv output/boards/E0/
.\.venv\Scripts\gerberguard.exe benchmark --input output/boards/E0 --output output/benchmark
```

打开 `output/benchmark/summary.md` 查看按板汇总。每个 `board-XX.json` 包含输入哈希、分阶段毫秒数、物理分量统计、网络和贴片明细。单板输入不完整时继续运行其他板。全部通过返回 0，有差异、证据不足或部分阶段失败返回 2，报告无法写入返回 1。重复测试请指定不同输出目录。非公开设计和明细建议保存在已忽略的 `output/` 内。

### 支持范围和实测边界

- 多层测试限嘉立创正片铜层，顶底层为 GTL、GBL，信号内层从 G1 连续编号，钻孔文件须标明 Through。暂不处理盲埋孔、负片平面及减法光圈宏。表贴焊盘只按外层映射，贯穿焊盘要求镀孔接触两面铜。
- 按设计基准的 `canvas_origin_offset` 将 PCB 数据坐标换算到制造文件与 CPL 使用的画布坐标。支持轴对齐矩形、圆角矩形及由单段 L、ARC、CARC 组成的板框。批量模式仅对制造板框中间距不超过 0.003 mm 且互为唯一候选的悬空端点取中点，记录原始端点。板框无法核对时保留物理分量统计和独立 CPL 结果。
- 画布接口漏读板框时，可在 PCB 就绪后用 [只读板框脚本](scripts/read_board_outline.js) 采集设计基准。传入当前 PCB 的 `pcb` UUID，检查返回值后用完整结果作为 `reference.json` 的 `outline`。脚本读取第 11 层板框和第 12 层实心挖空，按嘉立创专业版 4.1.126 验证。圆形开孔须与非金属化钻孔逐一匹配。批量模式还支持单个跨边矩形槽。
- 表贴中心落在钻孔内时，只有唯一、明确标为过孔且跨层连通、同层铜完整包围孔壁的候选才可补充映射。结果标记为 `via_rim`。
- 旋转字段仍按 0.1° 判定。一脚方向角差超过 0.1° 时，仅对短于 1 mm、角差不超过 0.5°、向量残差不超过 0.0025 mm 且其他字段均通过的记录应用精度容差，位号列在 `small_direction_offsets`。原始角差保留，微小真实偏移也可能落入此范围。

### 最终性能边界

[逐板规模和各阶段耗时表](examples/benchmarks/performance.md)覆盖 E0 与另外 3 个本地工程，共 9 块 PCB。每板独立跑 3 轮。01 为公开 E0，其余数据仅列匿名统计。实测环境为 Windows、嘉立创 EDA 专业版 4.1.126。计时受本机并行任务影响，样例规模不代表性能上限。

| 铜层 | 板数 | 器件数 | 实测结果 |
|---|---:|---:|---|
| 2 | 5 | 5–33 | 3 块通过，2 块仍有一脚方向无法判定 |
| 4 | 3 | 43–87 | 1 块通过，1 块有 1 个开路候选网络，另 1 块有 4 个焊盘待复核 |
| 10 | 1 | 947 | 映射 3,787/3,787 个焊盘，667 个有名网络均通过。1 个分量未定位、14 个位号缺少一脚证据，整板仍需复核 |

更换 03–08 的工程版本后，六块板均未检出短接候选。03 的开路候选与原工程飞线涉及的网络一致。04 的 4 个未匹配焊盘中心落在非金属化孔内。两块板各自重新导出一次，归一化的铜层、板框和钻孔均与首次一致。没有独立故障标注的实板不纳入 E0–E3 的检出率或误报率。

将同一顺序的多次 `benchmark` 输出目录传给以下命令，即可生成匿名表。脚本核对每轮输入哈希和非计时结果，不一致时拒绝汇总。

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_table.py output/run1 output/run2 output/run3 --output output/performance.md
```

## 目标验收表

| 核验目标 | 样例 | 验收证据 | 当前状态 |
|---|---|---|---|
| B1 旋转与一脚方向 | E1 | 仅 U1 告警，定位到 U1.1，预测偏移 7.484739 mm | 通过 |
| B2 隔离槽与表面路径 | E2 | 指定几何下检出 S1 缺失，路径减少 4.312224 mm | 限定样例通过 |
| B3 铜皮短路 | E3 | 真实 GTL 单处注入，检出 DM4、DP4 和铜桥坐标 | 通过 |
| B4 正常基线 | E0 | 6 项原件哈希匹配，106/106 个焊盘、20/20 个网络、25/25 个位号通过，无告警 | 通过 |
| B5 精度与耗时 | E0–E3 | [每轮原始数据](examples/experiments/results/summary.json)含检出、误报、漏报及耗时 | 本组完成 10 轮 |
| B6 规模与支持边界 | E0 及 3 个本地工程 | [性能边界表](examples/benchmarks/performance.md)记录 9 块板的覆盖和分阶段耗时 | 本地实测，公开复现仍用 E0 |
| B7 独立与批量复现 | E0–E3 | 单条命令独立复跑，`experiment all` 批量执行，结果自动比对 | 通过 |

样例数据的来源、坐标约定与导出方法见 [E0 说明](examples/E0_usb_hub/README.md)。开发顺序见 [路线图](ROADMAP.md)，当前验收记录见 [任务清单](TASKS.md)。
