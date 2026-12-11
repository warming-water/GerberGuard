# GerberGuard

面向嘉立创 EDA 的 PCB 制造包一致性核验工具。通过独立读取原始设计和待生产文件，定位贴片坐标、旋转角和铜层连通关系中的差异。

`#嘉立创EDA AI生态热身赛`

## 当前进度

当前版本为 0.4.0。GerberGuard 从 Gerber 和 Excellon 反建双层铜的物理连接，再按坐标和图层映射原 PCB 的器件焊盘，核验网络分组。

**USB 拓展坞 E0 的 106 个焊盘全部唯一映射，20 个有名网络全部通过。** 未发现短路、开路、未匹配或歧义焊盘。另有两个未分配网络名的焊盘，各自落在独立铜区，合计 22 个物理分量。

[查看 E0 网络等价性核验报告](examples/E0_usb_hub/verification/report.md) · [读取逐焊盘 JSON](examples/E0_usb_hub/verification/report.json)

[查看 E0 分量着色预览](examples/E0_usb_hub/connectivity/preview.svg) · [读取连通分量 JSON](examples/E0_usb_hub/connectivity/components.json)

## 快速开始

使用 Python 3.12 或更新版本。在仓库根目录执行以下 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\gerberguard.exe --help
.\.venv\Scripts\gerberguard.exe --version
.\.venv\Scripts\gerberguard.exe verify-fixture examples/E0_usb_hub
.\.venv\Scripts\gerberguard.exe parse --input examples/E0_usb_hub/manufacturing/gerber.zip --output output/E0_parsed
.\.venv\Scripts\gerberguard.exe reconstruct --input output/E0_parsed/geometry.json --output output/E0_connectivity
.\.venv\Scripts\gerberguard.exe compare --reference examples/E0_usb_hub/design/pcb-reference.json --components output/E0_connectivity/components.json --output output/E0_verification
.\.venv\Scripts\python.exe -m pytest
```

安装后也可以在已激活的虚拟环境中使用 `python -m gerberguard`。样例完整性检查无需安装 EDA，成功时显示 `E0_USB_HUB: verified 6 files against manifest.json.` 并返回 0。缺文件、大小变化或哈希变化时返回 1。

解析命令直接读取 ZIP，不需要 EDA 客户端。它输出 `geometry.json` 和 `preview.svg`。E0 的板框中心线为 30 × 100 mm，钻孔文件中 142 条记录合并为 80 个唯一几何特征。查看 [已生成的 E0 预览](examples/E0_usb_hub/parsed/preview.svg) 和 [几何数据](examples/E0_usb_hub/parsed/geometry.json)。

反建命令只读取上一步的 `geometry.json`。请为两步指定不同的输出目录，保留各自的 `preview.svg`。在浏览器中单独打开反建预览，悬停图例或铜区可高亮整个分量。`components.json` 保留铜区多边形、分量归属、孔壁接触和输入哈希。算法假设和精度见 [数据流](ARCHITECTURE.md)。

## 读取核验报告

运行 `compare` 后打开 `output/E0_verification/report.md`。先看覆盖率和差异表，再按网络名、分量编号或位号查找焊盘明细。`report.json` 还保留候选分量、未匹配原因、孔槽中心偏差及输入文件哈希。也可直接将 `--components` 指向仓库内的 `examples/E0_usb_hub/connectivity/components.json`。

| 退出码 | 含义 |
|---|---|
| 0 | 焊盘网络等价 |
| 1 | 输入、坐标系或文件读写异常，本次未成功生成报告 |
| 2 | 存在短路或开路，其他未决项仍会列入报告 |
| 3 | 暂无已证实的短路或开路，但映射或核验证据不完整 |

当前核验范围为 E0 所用的双层板和相同数据原点的矩形或圆角矩形板框。结论针对器件焊盘之间的连接关系，不涵盖焊盘完整形状和实板电测。

## 目标验收

| 核验目标 | 样例 | 验收证据 | 当前状态 |
|---|---|---|---|
| 基线可重复读取 | E0 | 安装 CLI 后校验六个源文件与制造文件，全部哈希一致 | 第一阶段完成 |
| 制造文件可解析 | E0 | 输出毫米坐标的双层铜、板框和钻孔几何及预览。核对绘图计数、孔槽坐标、镀孔类型和重复过孔 | 第二阶段完成 |
| 从制造几何反建物理连接 | 小样例、E0 | 验证同层接触、钻孔切断和孔壁跨层连接，输出分量 JSON 和着色预览 | 第三阶段完成 |
| 正常板焊盘网络等价 | E0 | 106/106 个焊盘唯一映射，20/20 个有名网络通过，短路、开路和未匹配均为 0 | 第四阶段完成 |
| 旋转角修改可定位 | E1 | 只修改 CPL 副本中 U1 的角度，报告位号和角度差 | 计划 |
| 隔离槽缺失可定位 | E2 | 使用独立槽孔几何样例，核验槽孔缺失及指定条件下的表面路径变化 | 计划 |
| 铜层短接可定位 | E3 | 只修改 Gerber 副本，定位原设计中两个独立网络及异常位置 | 计划 |

样例数据的来源、坐标约定与导出方法见 [E0 说明](examples/E0_usb_hub/README.md)。开发顺序见 [路线图](ROADMAP.md)，当前验收记录见 [任务清单](TASKS.md)。
