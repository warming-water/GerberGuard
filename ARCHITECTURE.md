# GerberGuard 数据流

```mermaid
flowchart LR
    EDA[USB 拓展坞原工程]
    EDA --> CAD[原理图网表与 PCB 设计基准]
    EDA --> Fab[Gerber 钻孔 BOM CPL]
    CAD --> Snapshot[E0 快照与文件哈希]
    Fab --> Snapshot
    Fab -. 后续解析与反建 .-> Physical[制造文件物理连通分量]
    Physical -. 后续比对 .-> Report[核验报告]
    CAD -. 后续比对 .-> Report
```

`scripts/capture_e0.py` 在独立的 EDA 会话中运行 `scripts/read_usb_hub.js`。原理图网表和 PCB 基准来自编辑器内部设计模型。Gerber、钻孔、BOM 和 CPL 来自制造导出接口。

PCB 基准保留器件位号、封装名与标识、面、位置和旋转角，以及所属焊盘编号、位置、图层和网络。它还记录板框、铜层栈、坐标单位和原点偏移。制造文件保持导出字节。SHA-256 用于复核冻结样例，重新导出时文件内生成时间及工程元数据可能变化。

后续的几何解析从制造文件独立建模。比对阶段再用原工程焊盘锚点与物理连通分量建立映射。
