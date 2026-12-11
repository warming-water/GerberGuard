# <code>USB拓展坞PCB</code> · 制造与装配核验

**综合结果　通过**

| 核验范围 | 实测结果 | 判定 |
|---|---|---|
| 原板网络 | 106/106 个焊盘，20/20 个有名网络，0 处短路，0 个开路网络 | 通过 |
| 原始 CPL | 匹配 25/25 个位号，核验 25 个一脚，旋转异常 0 个 | 通过 |
| 独立槽孔样例 | 表面路径 12.312224 mm | 通过 |
| 旋转异常检出测试 | 人为变更的副本 | 检出符合预期 |
| 缺槽检出测试 | 人为变更的副本 | 检出符合预期 |

原板检查、独立几何样例和人为注入的故障分别计数。所有判定由确定性算法生成。

![一脚投影与独立槽孔表面路径](evidence.svg)

## 旋转对照 · <code>U1</code>

仅在 CPL 内存副本上给目标位号的 Rotation 增加 90°。异常位号为 <code>U1</code>。

- CPL 第 19 行，设计 90°，副本 180°，相对设计偏差 +90°。
- <code>U1.1</code> 的设计坐标为 (13.54074, -57.15000) mm。副本原样保留的 Pad X/Y 为 (13.54000, -57.15000) mm。
- 按副本角度绕参考点旋转后，一脚预测坐标为 (15.11300, -49.83226) mm，方向偏差 +90°，距设计位置 7.484739 mm。
- 副本 SHA-256 为 <code>aa2edcd8a53e2c31f049013dc8a83e88ac473058f2991784061e5482ab97f576</code>。

## 隔离槽与表面爬电距离 · 独立样例

板框为 (0.00000, 0.00000) 至 (20.00000, 16.00000) mm。期望非金属化贯通槽 <code>S1</code> 的中心线从 (10.00000, 4.00000) 到 (10.00000, 12.00000) mm，宽 2 mm。

电极 <code>A</code> 中心 (5.00000, 8.00000) mm，半径 1 mm。电极 <code>B</code> 中心 (15.00000, 8.00000) mm，半径 1 mm。

| 输入 | 实际槽 | 最短表面路径 | 相对阈值余量 | 判定 |
|---|---|---:|---:|---|
| 原样例 | (10.00000, 4.00000) → (10.00000, 12.00000)，宽 2 mm | 12.312224 mm | +2.312224 mm | 通过 |
| 缺槽对照 | 无 | 8.000000 mm | -2.000000 mm | 隔离槽缺失、距离低于阈值 |

- 原样例路径两端为 (5.67373, 7.26102) 和 (14.32627, 7.26102) mm，沿槽边界行进 1.663113 mm。
- 缺槽对照路径两端为 (6.00000, 8.00000) 和 (14.00000, 8.00000) mm，沿槽边界行进 0.000000 mm。
- 两次测得的路径长度相差 4.312224 mm。

本例阈值 10 mm 由样例指定。只计算同一平面两圆形铜电极边缘之间绕过贯通槽的最短路径，允许沿槽边界行进。未计槽壁、背面、涂层、材料和污染等级。该结果不构成安规认证，也不代表 USB 拓展坞的绝缘性能。

## 真实 CPL 逐项核验

已匹配顶层 17 项、底层 8 项。缺失 0 个，多出 0 个，一脚无法核验 0 个。

顶视坐标以逆时针为正，角差折算到 [−180°, 180°)。参考点和一脚坐标容差 0.005 mm，旋转角和一脚方向容差 0.1°。一脚记录方向取 Ref 指向 Pad 的向量，预测方向由设计一脚向量加旋转角差得到。本项核对导出数据，不推断实物极性、料带方向或实装状态。

| 位号 | 面 | 设计角 | CPL 角 | 角差 | 一脚记录方向差 | 一脚记录位置误差 | 判定 |
|---|---|---:|---:|---:|---:|---:|---|
| <code>C1</code> | T | 180° | 180° | +0° | -0.04555° | 0.000995 mm | 通过 |
| <code>C2</code> | T | 180° | 180° | +0° | -0.00583° | 0.000892 mm | 通过 |
| <code>C3</code> | T | 0° | 0° | +0° | -0.00582° | 0.001505 mm | 通过 |
| <code>C4</code> | T | 0° | 0° | +0° | -0.00582° | 0.001505 mm | 通过 |
| <code>C5</code> | T | 270° | 270° | +0° | -0.04687° | 0.000844 mm | 通过 |
| <code>C6</code> | B | 90° | 90° | +0° | -0.03129° | 0.000563 mm | 通过 |
| <code>C7</code> | B | 90° | 90° | +0° | -0.05246° | 0.001544 mm | 通过 |
| <code>C8</code> | B | 90° | 90° | +0° | +0.05246° | 0.000851 mm | 通过 |
| <code>C9</code> | B | 90° | 90° | +0° | +0.03129° | 0.001094 mm | 通过 |
| <code>C10</code> | B | 90° | 90° | +0° | +0.04361° | 0.001523 mm | 通过 |
| <code>C11</code> | B | 90° | 90° | +0° | +0.01819° | 0.000824 mm | 通过 |
| <code>C12</code> | B | 90° | 90° | +0° | -0.06183° | 0.001087 mm | 通过 |
| <code>C13</code> | B | 90° | 90° | +0° | -0.06183° | 0.001087 mm | 通过 |
| <code>LED1</code> | T | 90° | 90° | +0° | -0.04212° | 0.001019 mm | 通过 |
| <code>R1</code> | T | 0° | 0° | +0° | +0.00000° | 0.000760 mm | 通过 |
| <code>R2</code> | T | 0° | 0° | +0° | +0.00000° | 0.000760 mm | 通过 |
| <code>R3</code> | T | 0° | 0° | +0° | -0.06688° | 0.001334 mm | 通过 |
| <code>U1</code> | T | 90° | 90° | +0° | -0.00673° | 0.000740 mm | 通过 |
| <code>U2</code> | T | 270° | 270° | +0° | -0.03597° | 0.000809 mm | 通过 |
| <code>USB1</code> | T | 180° | 180° | +0° | +0.00090° | 0.000618 mm | 通过 |
| <code>USB2</code> | T | 90° | 90° | +0° | -0.01689° | 0.001434 mm | 通过 |
| <code>USB3</code> | T | 90° | 90° | +0° | -0.01447° | 0.001345 mm | 通过 |
| <code>USB4</code> | T | 90° | 90° | +0° | -0.01206° | 0.001281 mm | 通过 |
| <code>USB5</code> | T | 90° | 90° | +0° | -0.00965° | 0.001246 mm | 通过 |
| <code>X1</code> | T | 270° | 270° | +0° | +0.00000° | 0.000220 mm | 通过 |


## 输入追溯

[读取完整 JSON 报告](report.json)

| 输入 | SHA-256 |
|---|---|
| <code>pcb_reference</code> | <code>08263d7c1fc9d2abc6d94cd798fdabb3f8b5538fc6e672610a442c668df179b2</code> |
| <code>components</code> | <code>1c7eb810b71765bdb267a525ef7542f6c74edd6401877b7c4f1d98f448bf4a79</code> |
| <code>cpl</code> | <code>2e2e1bdf2eeeeecddf96870d4444bd37a3d9960d25e9568b2bd1f712fa95cdd5</code> |
| <code>slot_case</code> | <code>e476c1f02573173cfd0c0b99f386ffb44cfc1dacbe27a4e297e4b3fb453127ea</code> |
| <code>drill</code> | <code>466a29420ffa8b3f346a06453428812a20893a197fcc1927b0dedf6226949159</code> |
| <code>missing_test</code> | <code>a427d3fb99c8792ae6460d7461cefe1c934a140eb0ca2531f575cc6131b95dd5</code> |

## 附录 · PCB 焊盘与网络核验

**焊盘网络等价**　已唯一映射 106/106 个焊盘（100.00%），检出 0 处短路、0 个开路网络。

| 核验项 | 结果 |
|---|---|
| 焊盘分布 | 顶层 86，底层 16，多层 4 |
| 有名网络的焊盘 | 已映射 104/104 |
| 有名网络 | 通过 20/20 |
| 物理分量 | 有焊盘定位 22/22 |
| 无法唯一映射 | 未匹配 0，歧义 0 |
| 未分配网络名 | 2 个焊盘，单独检查是否与其他焊盘相连 |

### 差异与待复核项

短路按含多个有名网络的分量计数，开路按跨多个分量的有名网络计数。仅使用唯一映射的焊盘判定。

| 项目 | 定位证据 |
|---|---|
| 短路 | 未发现 |
| 开路 | 未发现 |
| 未匹配焊盘 | 无 |
| 歧义焊盘 | 无 |
| 未定位到焊盘的分量 | 无 |
| 无名焊盘与其他焊盘相连 | 未发现 |
| 无名焊盘 <code>USB1.A8</code> | <code>C022</code>，该分量仅有此焊盘 |
| 无名焊盘 <code>USB1.B8</code> | <code>C021</code>，该分量仅有此焊盘 |

### 有名网络与物理分量

| 设计网络 | 焊盘数 | 物理分量 | 结果 |
|---|---:|---|---|
| <code>$1N2448</code> | 2 | <code>C018</code> | 通过 |
| <code>$1N802</code> | 2 | <code>C019</code> | 通过 |
| <code>$1N825</code> | 2 | <code>C020</code> | 通过 |
| <code>$1N903</code> | 2 | <code>C011</code> | 通过 |
| <code>$1N907</code> | 2 | <code>C010</code> | 通过 |
| <code>+5V</code> | 16 | <code>C002</code> | 通过 |
| <code>CC1</code> | 2 | <code>C017</code> | 通过 |
| <code>CC2</code> | 2 | <code>C016</code> | 通过 |
| <code>DM</code> | 3 | <code>C004</code> | 通过 |
| <code>DM1</code> | 2 | <code>C006</code> | 通过 |
| <code>DM2</code> | 2 | <code>C012</code> | 通过 |
| <code>DM3</code> | 2 | <code>C015</code> | 通过 |
| <code>DM4</code> | 2 | <code>C009</code> | 通过 |
| <code>DP</code> | 3 | <code>C005</code> | 通过 |
| <code>DP1</code> | 2 | <code>C007</code> | 通过 |
| <code>DP2</code> | 2 | <code>C013</code> | 通过 |
| <code>DP3</code> | 2 | <code>C014</code> | 通过 |
| <code>DP4</code> | 2 | <code>C008</code> | 通过 |
| <code>GND</code> | 45 | <code>C001</code> | 通过 |
| <code>VCC5V</code> | 7 | <code>C003</code> | 通过 |

### 映射方法与适用范围

- PCB 数据坐标乘以 0.0254 转为毫米，沿用原点和轴向。两份板框外接矩形的最大边界偏差为 0.000001600 mm，允许值为 0.005 mm。
- 表贴焊盘按指定层的中心点与剩余铜区相交定位。底层按相同顶视坐标处理。
- 多层焊盘按孔心或槽中心定位，中心距离上限为 0.005 mm。要求唯一金属化孔槽及跨层孔壁接触。
- 结论限于 PCB 基准中器件焊盘的网络分组。未覆盖焊盘完整形状、加工公差、装配方向或实板电测。

### 焊盘映射明细

坐标单位为 mm。孔槽序号沿用制造几何中的顺序，从 1 开始。

| 焊盘 | 网络 | 层 | X | Y | 铜区 | 孔槽序号 | 分量或原因 |
|---|---|---|---:|---:|---|---|---|
| <code>C1.1</code> | <code>$1N825</code> | 顶层 | 4.396740 | -54.676040 | <code>T020</code> | 无 | <code>C020</code> |
| <code>C1.2</code> | <code>GND</code> | 顶层 | 2.397760 | -54.676040 | <code>T001</code> | 无 | <code>C001</code> |
| <code>C2.1</code> | <code>$1N802</code> | 顶层 | 4.455160 | -52.184300 | <code>T019</code> | 无 | <code>C019</code> |
| <code>C2.2</code> | <code>GND</code> | 顶层 | 2.456180 | -52.184300 | <code>T001</code> | 无 | <code>C001</code> |
| <code>C3.1</code> | <code>GND</code> | 顶层 | 10.421620 | -12.039600 | <code>T002</code> | 无 | <code>C001</code> |
| <code>C3.2</code> | <code>VCC5V</code> | 顶层 | 12.423140 | -12.039600 | <code>T004</code> | 无 | <code>C003</code> |
| <code>C4.1</code> | <code>GND</code> | 顶层 | 10.421620 | -15.214600 | <code>T002</code> | 无 | <code>C001</code> |
| <code>C4.2</code> | <code>VCC5V</code> | 顶层 | 12.423140 | -15.214600 | <code>T004</code> | 无 | <code>C003</code> |
| <code>C5.1</code> | <code>GND</code> | 顶层 | 2.423160 | -47.884080 | <code>T001</code> | 无 | <code>C001</code> |
| <code>C5.2</code> | <code>+5V</code> | 顶层 | 2.423160 | -49.883060 | <code>T003</code> | 无 | <code>C002</code> |
| <code>C6.1</code> | <code>GND</code> | 底层 | 25.910540 | -25.389840 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C6.2</code> | <code>+5V</code> | 底层 | 25.910540 | -23.390860 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C7.1</code> | <code>GND</code> | 底层 | 23.362920 | -25.384760 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C7.2</code> | <code>+5V</code> | 底层 | 23.362920 | -23.385780 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C8.1</code> | <code>GND</code> | 底层 | 26.230580 | -47.800260 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C8.2</code> | <code>+5V</code> | 底层 | 26.230580 | -45.801280 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C9.1</code> | <code>GND</code> | 底层 | 23.301960 | -47.805340 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C9.2</code> | <code>+5V</code> | 底层 | 23.301960 | -45.806360 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C10.1</code> | <code>GND</code> | 底层 | 26.075640 | -70.261480 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C10.2</code> | <code>+5V</code> | 底层 | 26.075640 | -68.259960 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C11.1</code> | <code>GND</code> | 底层 | 23.195280 | -70.256400 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C11.2</code> | <code>+5V</code> | 底层 | 23.195280 | -68.257420 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C12.1</code> | <code>GND</code> | 底层 | 26.167080 | -92.527120 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C12.2</code> | <code>+5V</code> | 底层 | 26.167080 | -90.525600 | <code>B002</code> | 无 | <code>C002</code> |
| <code>C13.1</code> | <code>GND</code> | 底层 | 23.373080 | -92.527120 | <code>B001</code> | 无 | <code>C001</code> |
| <code>C13.2</code> | <code>+5V</code> | 底层 | 23.373080 | -90.525600 | <code>B002</code> | 无 | <code>C002</code> |
| <code>LED1.1</code> | <code>GND</code> | 顶层 | 14.444980 | -30.144720 | <code>T001</code> | 无 | <code>C001</code> |
| <code>LED1.2</code> | <code>$1N2448</code> | 顶层 | 14.444980 | -27.945080 | <code>T018</code> | 无 | <code>C018</code> |
| <code>R1.1</code> | <code>CC1</code> | 顶层 | 23.002240 | -5.207000 | <code>T017</code> | 无 | <code>C017</code> |
| <code>R1.2</code> | <code>GND</code> | 顶层 | 25.003760 | -5.207000 | <code>T001</code> | 无 | <code>C001</code> |
| <code>R2.1</code> | <code>CC2</code> | 顶层 | 23.002240 | -7.747000 | <code>T025</code> | 无 | <code>C016</code> |
| <code>R2.2</code> | <code>GND</code> | 顶层 | 25.003760 | -7.747000 | <code>T001</code> | 无 | <code>C001</code> |
| <code>R3.1</code> | <code>+5V</code> | 顶层 | 12.423140 | -24.290020 | <code>T003</code> | 无 | <code>C002</code> |
| <code>R3.2</code> | <code>$1N2448</code> | 顶层 | 14.424660 | -24.290020 | <code>T018</code> | 无 | <code>C018</code> |
| <code>U1.1</code> | <code>DM4</code> | 顶层 | 13.540740 | -57.150000 | <code>T010</code> | 无 | <code>C009</code> |
| <code>U1.2</code> | <code>DP4</code> | 顶层 | 13.540740 | -55.880000 | <code>T009</code> | 无 | <code>C008</code> |
| <code>U1.3</code> | <code>DM3</code> | 顶层 | 13.540740 | -54.610000 | <code>T016</code> | 无 | <code>C015</code> |
| <code>U1.4</code> | <code>DP3</code> | 顶层 | 13.540740 | -53.340000 | <code>T015</code> | 无 | <code>C014</code> |
| <code>U1.5</code> | <code>DM2</code> | 顶层 | 13.540740 | -52.070000 | <code>T013</code> | 无 | <code>C012</code> |
| <code>U1.6</code> | <code>DP2</code> | 顶层 | 13.540740 | -50.800000 | <code>T014</code> | 无 | <code>C013</code> |
| <code>U1.7</code> | <code>DM1</code> | 顶层 | 13.540740 | -49.530000 | <code>T007</code> | 无 | <code>C006</code> |
| <code>U1.8</code> | <code>DP1</code> | 顶层 | 13.540740 | -48.260000 | <code>T008</code> | 无 | <code>C007</code> |
| <code>U1.9</code> | <code>DM</code> | 顶层 | 7.795260 | -48.260000 | <code>T005</code> | 无 | <code>C004</code> |
| <code>U1.10</code> | <code>DP</code> | 顶层 | 7.795260 | -49.530000 | <code>T006</code> | 无 | <code>C005</code> |
| <code>U1.11</code> | <code>+5V</code> | 顶层 | 7.795260 | -50.800000 | <code>T003</code> | 无 | <code>C002</code> |
| <code>U1.12</code> | <code>GND</code> | 顶层 | 7.795260 | -52.070000 | <code>T001</code> | 无 | <code>C001</code> |
| <code>U1.13</code> | <code>$1N802</code> | 顶层 | 7.795260 | -53.340000 | <code>T019</code> | 无 | <code>C019</code> |
| <code>U1.14</code> | <code>$1N825</code> | 顶层 | 7.795260 | -54.610000 | <code>T020</code> | 无 | <code>C020</code> |
| <code>U1.15</code> | <code>$1N903</code> | 顶层 | 7.795260 | -55.880000 | <code>T012</code> | 无 | <code>C011</code> |
| <code>U1.16</code> | <code>$1N907</code> | 顶层 | 7.795260 | -57.150000 | <code>T011</code> | 无 | <code>C010</code> |
| <code>U2.1</code> | <code>VCC5V</code> | 顶层 | 12.438380 | -18.257520 | <code>T004</code> | 无 | <code>C003</code> |
| <code>U2.2</code> | <code>+5V</code> | 顶层 | 12.438380 | -21.148040 | <code>T003</code> | 无 | <code>C002</code> |
| <code>USB1.1</code> | <code>GND</code> | 多层 | 19.306540 | -6.083300 | <code>B001</code>、<code>T001</code> | <code>80</code> | <code>C001</code> |
| <code>USB1.2</code> | <code>GND</code> | 多层 | 10.665460 | -6.083300 | <code>B001</code>、<code>T002</code> | <code>79</code> | <code>C001</code> |
| <code>USB1.3</code> | <code>GND</code> | 多层 | 19.306540 | -1.902460 | <code>B001</code>、<code>T001</code> | <code>77</code> | <code>C001</code> |
| <code>USB1.4</code> | <code>GND</code> | 多层 | 10.665460 | -1.902460 | <code>B001</code>、<code>T001</code> | <code>78</code> | <code>C001</code> |
| <code>USB1.A1</code> | <code>GND</code> | 顶层 | 18.336260 | -6.733540 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB1.A4</code> | <code>VCC5V</code> | 顶层 | 17.536160 | -6.733540 | <code>T004</code> | 无 | <code>C003</code> |
| <code>USB1.A5</code> | <code>CC1</code> | 顶层 | 16.235680 | -6.733540 | <code>T017</code> | 无 | <code>C017</code> |
| <code>USB1.A6</code> | <code>DP</code> | 顶层 | 15.234920 | -6.733540 | <code>T006</code> | 无 | <code>C005</code> |
| <code>USB1.A7</code> | <code>DM</code> | 顶层 | 14.737080 | -6.733540 | <code>T005</code> | 无 | <code>C004</code> |
| <code>USB1.A8</code> | 未命名 | 顶层 | 13.736320 | -6.733540 | <code>T028</code> | 无 | <code>C022</code> |
| <code>USB1.A9</code> | <code>VCC5V</code> | 顶层 | 12.435840 | -6.733540 | <code>T004</code> | 无 | <code>C003</code> |
| <code>USB1.A12</code> | <code>GND</code> | 顶层 | 11.635740 | -6.733540 | <code>T002</code> | 无 | <code>C001</code> |
| <code>USB1.B1</code> | <code>GND</code> | 顶层 | 11.935460 | -6.733540 | <code>T002</code> | 无 | <code>C001</code> |
| <code>USB1.B4</code> | <code>VCC5V</code> | 顶层 | 12.735560 | -6.733540 | <code>T004</code> | 无 | <code>C003</code> |
| <code>USB1.B5</code> | <code>CC2</code> | 顶层 | 13.235940 | -6.733540 | <code>T026</code> | 无 | <code>C016</code> |
| <code>USB1.B6</code> | <code>DM</code> | 顶层 | 14.236700 | -6.733540 | <code>T005</code> | 无 | <code>C004</code> |
| <code>USB1.B7</code> | <code>DP</code> | 顶层 | 15.735300 | -6.733540 | <code>T006</code> | 无 | <code>C005</code> |
| <code>USB1.B8</code> | 未命名 | 顶层 | 16.736060 | -6.733540 | <code>T027</code> | 无 | <code>C021</code> |
| <code>USB1.B9</code> | <code>VCC5V</code> | 顶层 | 17.236440 | -6.733540 | <code>T004</code> | 无 | <code>C003</code> |
| <code>USB1.B12</code> | <code>GND</code> | 顶层 | 18.036540 | -6.733540 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB2.1</code> | <code>+5V</code> | 顶层 | 20.335240 | -22.397720 | <code>T024</code> | 无 | <code>C002</code> |
| <code>USB2.2</code> | <code>DM1</code> | 顶层 | 20.335240 | -19.895820 | <code>T007</code> | 无 | <code>C006</code> |
| <code>USB2.3</code> | <code>DP1</code> | 顶层 | 20.335240 | -17.896840 | <code>T008</code> | 无 | <code>C007</code> |
| <code>USB2.4</code> | <code>GND</code> | 顶层 | 20.335240 | -15.397480 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB2.5</code> | <code>GND</code> | 顶层 | 22.334220 | -26.522680 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB2.6</code> | <code>GND</code> | 顶层 | 28.435300 | -26.522680 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB2.7</code> | <code>GND</code> | 顶层 | 28.435300 | -11.272520 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB2.8</code> | <code>GND</code> | 顶层 | 22.334220 | -11.272520 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB3.1</code> | <code>+5V</code> | 顶层 | 20.335240 | -44.673520 | <code>T023</code> | 无 | <code>C002</code> |
| <code>USB3.2</code> | <code>DM2</code> | 顶层 | 20.335240 | -42.174160 | <code>T013</code> | 无 | <code>C012</code> |
| <code>USB3.3</code> | <code>DP2</code> | 顶层 | 20.335240 | -40.172640 | <code>T014</code> | 无 | <code>C013</code> |
| <code>USB3.4</code> | <code>GND</code> | 顶层 | 20.335240 | -37.673280 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB3.5</code> | <code>GND</code> | 顶层 | 22.334220 | -48.798480 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB3.6</code> | <code>GND</code> | 顶层 | 28.435300 | -48.798480 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB3.7</code> | <code>GND</code> | 顶层 | 28.435300 | -33.548320 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB3.8</code> | <code>GND</code> | 顶层 | 22.334220 | -33.548320 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB4.1</code> | <code>+5V</code> | 顶层 | 20.335240 | -66.949320 | <code>T022</code> | 无 | <code>C002</code> |
| <code>USB4.2</code> | <code>DM3</code> | 顶层 | 20.335240 | -64.449960 | <code>T016</code> | 无 | <code>C015</code> |
| <code>USB4.3</code> | <code>DP3</code> | 顶层 | 20.335240 | -62.448440 | <code>T015</code> | 无 | <code>C014</code> |
| <code>USB4.4</code> | <code>GND</code> | 顶层 | 20.335240 | -59.949080 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB4.5</code> | <code>GND</code> | 顶层 | 22.334220 | -71.074280 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB4.6</code> | <code>GND</code> | 顶层 | 28.435300 | -71.074280 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB4.7</code> | <code>GND</code> | 顶层 | 28.435300 | -55.824120 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB4.8</code> | <code>GND</code> | 顶层 | 22.334220 | -55.824120 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB5.1</code> | <code>+5V</code> | 顶层 | 20.335240 | -89.225120 | <code>T021</code> | 无 | <code>C002</code> |
| <code>USB5.2</code> | <code>DM4</code> | 顶层 | 20.335240 | -86.725760 | <code>T010</code> | 无 | <code>C009</code> |
| <code>USB5.3</code> | <code>DP4</code> | 顶层 | 20.335240 | -84.724240 | <code>T009</code> | 无 | <code>C008</code> |
| <code>USB5.4</code> | <code>GND</code> | 顶层 | 20.335240 | -82.224880 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB5.5</code> | <code>GND</code> | 顶层 | 22.334220 | -93.350080 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB5.6</code> | <code>GND</code> | 顶层 | 28.435300 | -93.350080 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB5.7</code> | <code>GND</code> | 顶层 | 28.435300 | -78.099920 | <code>T001</code> | 无 | <code>C001</code> |
| <code>USB5.8</code> | <code>GND</code> | 顶层 | 22.334220 | -78.099920 | <code>T001</code> | 无 | <code>C001</code> |
| <code>X1.1</code> | <code>$1N903</code> | 顶层 | 3.556000 | -59.545220 | <code>T012</code> | 无 | <code>C011</code> |
| <code>X1.2</code> | <code>$1N907</code> | 顶层 | 3.556000 | -63.644780 | <code>T011</code> | 无 | <code>C010</code> |

### 输入追溯

[读取完整 JSON 报告](report.json)

| 输入 | SHA-256 |
|---|---|
| PCB 设计基准 | <code>08263d7c1fc9d2abc6d94cd798fdabb3f8b5538fc6e672610a442c668df179b2</code> |
| 物理分量 | <code>1c7eb810b71765bdb267a525ef7542f6c74edd6401877b7c4f1d98f448bf4a79</code> |
| 制造几何（由分量文件记录） | <code>47e469eaf8e6113877752a2f6e69a6ce03e859fe12783c9ad92bdfa31cbe63da</code> |
