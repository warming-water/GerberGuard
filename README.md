# GerberGuard

面向嘉立创 EDA 的 PCB 制造包一致性核验工具。通过独立读取原始设计和待生产文件，定位贴片坐标、旋转角和铜层连通关系中的差异。

`#嘉立创EDA AI生态热身赛`

## 当前进度

当前版本为 0.3.0。CLI 已支持样例文件校验、Gerber 和 Excellon 几何解析，以及双层板物理连通分量反建。USB 拓展坞 E0 的顶层有 28 个铜区，底层有 3 个。通过金属化孔槽合并后得到 **22 个物理连通分量，其中 3 个跨层**。原工程网络映射和等价性比对留到下一阶段。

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
.\.venv\Scripts\python.exe -m pytest
```

安装后也可以在已激活的虚拟环境中使用 `python -m gerberguard`。样例完整性检查无需安装 EDA，成功时显示 `E0_USB_HUB: verified 6 files against manifest.json.` 并返回 0。缺文件、大小变化或哈希变化时返回 1。

解析命令直接读取 ZIP，不需要 EDA 客户端。它输出 `geometry.json` 和 `preview.svg`。E0 的板框中心线为 30 × 100 mm，钻孔文件中 142 条记录合并为 80 个唯一几何特征。查看 [已生成的 E0 预览](examples/E0_usb_hub/parsed/preview.svg) 和 [几何数据](examples/E0_usb_hub/parsed/geometry.json)。

反建命令只读取上一步的 `geometry.json`。请为两步指定不同的输出目录，保留各自的 `preview.svg`。在浏览器中单独打开反建预览，悬停图例或铜区可高亮整个分量。`components.json` 保留铜区多边形、分量归属、孔壁接触和输入哈希。算法假设和精度见 [数据流](ARCHITECTURE.md)。

## 目标验收

| 核验目标 | 样例 | 验收证据 | 当前状态 |
|---|---|---|---|
| 基线可重复读取 | E0 | 安装 CLI 后校验六个源文件与制造文件，全部哈希一致 | 第一阶段完成 |
| 制造文件可解析 | E0 | 输出毫米坐标的双层铜、板框和钻孔几何及预览。核对绘图计数、孔槽坐标、镀孔类型和重复过孔 | 第二阶段完成 |
| 从制造几何反建物理连接 | 小样例、E0 | 验证同层接触、钻孔切断和孔壁跨层连接，输出分量 JSON 和着色预览 | 第三阶段完成 |
| 正常板铜层连通性一致 | E0 | 将 Gerber 和钻孔重建的连通关系与原 PCB 比对，报告差异和覆盖范围 | 计划 |
| 旋转角修改可定位 | E1 | 只修改 CPL 副本中 U1 的角度，报告位号和角度差 | 计划 |
| 隔离槽缺失可定位 | E2 | 使用独立槽孔几何样例，核验槽孔缺失及指定条件下的表面路径变化 | 计划 |
| 铜层短接可定位 | E3 | 只修改 Gerber 副本，定位原设计中两个独立网络及异常位置 | 计划 |

样例数据的来源、坐标约定与导出方法见 [E0 说明](examples/E0_usb_hub/README.md)。开发顺序见 [路线图](ROADMAP.md)，当前验收记录见 [任务清单](TASKS.md)。
