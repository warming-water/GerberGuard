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

PCB 基准采用 EDA 数据原点，坐标单位为 mil。器件角度保留 EDA API 返回值。后续比对需要验证坐标转换及顶底面角度约定。Gerber 记录为绝对坐标、毫米、4 位整数与 5 位小数。钻孔包含金属化孔、非金属化孔和单列的金属化过孔文件。同一过孔会出现在两个金属化钻孔文件中。

## 验证冻结样例

```powershell
gerberguard verify-fixture examples/E0_usb_hub
```

预期验证 6 个文件。E0 端到端连通性结果将在等价性比对阶段生成。

## 重采集

在嘉立创 EDA 专业版中登录并打开有权读取的工程，保证 CLI 可用。评委可先导入此目录的 `design/usb-hub.epro2`，再使用导入后工程的 UUID 运行以下命令。采集脚本会打开独立会话并在完成后关闭，将文件写入新的目录。

```powershell
python scripts/capture_e0.py --project-uuid '替换为工程UUID' --output output/E0_recaptured
gerberguard verify-fixture output/E0_recaptured
```

重新采集会生成新的清单。Gerber 内的导出时间和 EDA 工程封装元数据可能变化，因此复跑以各次快照自己的清单为准。
