# GerberGuard

面向嘉立创 EDA 的 PCB 制造包一致性核验工具。通过独立读取原始设计和待生产文件，定位贴片坐标、旋转角和铜层连通关系中的差异。

`#嘉立创EDA AI生态热身赛`

## 当前进度

第一阶段已建立可安装的 Python CLI 和 USB 拓展坞 E0 基线。仓库包含可编辑原工程、独立提取的 PCB 基准和原理图网表，以及嘉立创 EDA 导出的 Gerber、钻孔、BOM 和 CPL。当前命令检查样例文件及其 SHA-256，后续阶段实现 Gerber/Excellon 几何解析和制造包一致性核验。

## 快速开始

使用 Python 3.12 或更新版本。在仓库根目录执行以下 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\gerberguard.exe --help
.\.venv\Scripts\gerberguard.exe --version
.\.venv\Scripts\gerberguard.exe verify-fixture examples/E0_usb_hub
.\.venv\Scripts\python.exe -m pytest
```

安装后也可以在已激活的虚拟环境中使用 `python -m gerberguard`。样例完整性检查无需安装 EDA，成功时显示 `E0_USB_HUB: verified 6 files against manifest.json.` 并返回 0。缺文件、大小变化或哈希变化时返回 1。

## 目标验收

| 核验目标 | 样例 | 验收证据 | 当前状态 |
|---|---|---|---|
| 基线可重复读取 | E0 | 安装 CLI 后校验六个源文件与制造文件，全部哈希一致 | 第一阶段完成 |
| 正常板铜层连通性一致 | E0 | 将 Gerber 和钻孔重建的连通关系与原 PCB 比对，报告差异和覆盖范围 | 计划 |
| 旋转角修改可定位 | E1 | 只修改 CPL 副本中 U1 的角度，报告位号和角度差 | 计划 |
| 隔离槽缺失可定位 | E2 | 使用独立槽孔几何样例，核验槽孔缺失及指定条件下的表面路径变化 | 计划 |
| 铜层短接可定位 | E3 | 只修改 Gerber 副本，定位原设计中两个独立网络及异常位置 | 计划 |

样例数据的来源、坐标约定与导出方法见 [E0 说明](examples/E0_usb_hub/README.md)。开发顺序见 [路线图](ROADMAP.md)，当前验收记录见 [任务清单](TASKS.md)。
