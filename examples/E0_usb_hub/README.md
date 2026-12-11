# E0 · USB 拓展坞

这套双层板样例由嘉立创 EDA 专业版 4.1.126 导出。原设计包含 25 个 PCB 器件、106 个器件焊盘、20 个出现在器件焊盘上的有名 PCB 网络和 62 个过孔。导出时 EDA 原工程 DRC 违规为 0，飞线为 0。

| 文件 | 来源及用途 |
|---|---|
| `design/usb-hub.epro2` | 嘉立创 EDA 专业版原工程。已去除文档头的账号资料，保留原理图和 PCB 记录 |
| `design/pcb-reference.json` | 从原 PCB 读取的位号、封装、装配面、坐标、旋转角、焊盘、网络、板框和铜层 |
| `design/schematic-netlist.json` | 原理图导出的嘉立创 JSON 网表。项目标识字段已去除 |
| `manufacturing/gerber.zip` | 顶底层铜、板框、钻孔等真实制造文件 |
| `manufacturing/bom.tsv` | 物料清单，原始 UTF-16 制表符文件 |
| `manufacturing/cpl.tsv` | 贴片坐标，原始 UTF-16 制表符文件，坐标单位为 mm |
| `manifest.json` | 来源、版本、工程规模和六个文件的 SHA-256 |

PCB 基准采用 EDA 数据原点，坐标单位为 mil。器件角度保留 EDA API 返回值。Gerber 记录为绝对坐标、毫米、4 位整数与 5 位小数。钻孔包含金属化孔、非金属化孔和单列的金属化过孔文件。同一过孔会出现在两个金属化钻孔文件中。

## 验证冻结样例

```powershell
gerberguard verify-fixture examples/E0_usb_hub
```

预期验证 6 个文件。几何、连通分量和核验报告为派生结果，复跑方法见下文。

## 重跑制造几何解析

```powershell
gerberguard parse --input examples/E0_usb_hub/manufacturing/gerber.zip --output output/E0_parsed
```

软件在指定目录生成 [geometry.json](parsed/geometry.json) 和 [preview.svg](parsed/preview.svg)。下表计数来自随仓库公开的同一份制造包。

| 输入 | 解析结果 |
|---|---|
| 顶层铜 | 680 条直线、348 段圆弧、152 个闪光图形、8 个填充轮廓 |
| 底层铜 | 200 条直线、131 段圆弧、82 个闪光图形、1 个填充轮廓 |
| 板框 | 4 条直线和 4 段圆弧，中心线外廓 30 × 100 mm |
| 钻孔 | 62 个金属化圆孔、14 个非金属化圆孔和 4 个金属化槽孔 |

62 个过孔在总金属化钻孔和单独过孔文件中各出现一次。结果合并同位置、孔径及镀孔类型完全相同的记录，并保留两份文件及其记录序号。预览以同一个顶视坐标展示正反面，放大 SVG 可查看焊盘、铜区和槽孔。

## 重跑物理连通分量反建

先运行上面的解析命令，或直接使用仓库中已冻结的几何。

```powershell
gerberguard reconstruct --input examples/E0_usb_hub/parsed/geometry.json --output output/E0_connectivity
```

查看 [分量数据](connectivity/components.json) 和 [双层着色图](connectivity/preview.svg)。顶层 28 个铜区、底层 3 个铜区经孔壁连接后得到 22 个分量。其中 19 个仅在顶层，另外 3 个跨层。62 个金属化圆孔和 4 个金属化槽孔均接触两层铜，14 个非金属化孔只扣除铜面积，不参与连接。

| 跨层分量 | 顶层铜区 | 底层铜区 | 金属化孔槽数 |
|---|---|---|---|
| C001 | T001、T002 | B001 | 59 |
| C002 | T003、T021、T022、T023、T024 | B002 | 5 |
| C016 | T025、T026 | B003 | 2 |

同一对铜区可以通过多个孔连接。分量计数包含所有剩余铜区，需在下一步引入焊盘网络判断开路或短路。

## 重跑网络等价性核验

```powershell
gerberguard compare --reference examples/E0_usb_hub/design/pcb-reference.json --components examples/E0_usb_hub/connectivity/components.json --output output/E0_verification
```

[核验报告](verification/report.md) · [机器可读结果](verification/report.json)

106 个焊盘全部唯一匹配。104 个有名焊盘分属 20 个网络，各网络与物理分量一一对应。USB1.A8 和 USB1.B8 未分配网络名，分别独占 C022 和 C021。四个多层焊盘 USB1.1 至 USB1.4 分别通过 80、79、77、78 号金属化槽接入 C001。未发现短路、开路、未匹配或歧义焊盘。

回归测试直接枚举原 PCB 中 104 个有名焊盘的全部 5,356 对组合。1,152 对同网焊盘在制造几何中连通，4,204 对异网焊盘位于不同分量。测试还在独立的内存副本中连接 U1.1 与 U1.2、切断 C1.1 与 U1.14 的走线、擦除 USB1.A8，分别检出 DM4 与 DP4 短路、`$1N825` 开路和 USB1.A8 未匹配。上述故障只用于测试，公开报告基于原始 E0。

## 复核真实 CPL

[完整核验报告](../stage5/report.md) 包含全部 25 行贴片记录和原板的网络明细。原始表中顶层 17 项、底层 8 项，含标记为非 SMD 的 USB1。两层沿用板级顶视坐标。以封装参考点 Ref 对齐 PCB 原点，以 Pad 字段核对编号为 1 的焊盘。LED1 的 Mid 与 Ref 约相差 0.05 mm，不能将两列混用。

U1 的真实角度为 90°。对照仅把第 19 行的 Rotation 改成 180°，原始一脚坐标仍在 CPL 中。按角差投影的 U1.1 位置偏移 7.484739 mm。该位置是角度变化的几何推算，未进行实际贴装测量。

## 重采集

在嘉立创 EDA 专业版中登录并打开有权读取的工程，保证 CLI 可用。评委可先导入此目录的 `design/usb-hub.epro2`，再使用导入后工程的 UUID 运行以下命令。采集脚本会打开独立会话并在完成后关闭，将文件写入新的目录。

```powershell
python scripts/capture_e0.py --project-uuid '替换为工程UUID' --output output/E0_recaptured
gerberguard verify-fixture output/E0_recaptured
```

重新采集会生成新的清单。Gerber 内的导出时间和 EDA 工程封装元数据可能变化，因此复跑以各次快照自己的清单为准。
