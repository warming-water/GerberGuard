# GerberGuard 数据流

```mermaid
flowchart LR
    EDA[USB 拓展坞原工程]
    EDA --> CAD[原理图网表与 PCB 设计基准]
    EDA --> Fab[Gerber 钻孔 BOM CPL]
    CAD --> Snapshot[E0 快照与文件哈希]
    Fab --> Snapshot
    Fab --> Geometry[制造几何 JSON 与 SVG 预览]
    Geometry -. 后续反建 .-> Physical[制造文件物理连通分量]
    Physical -. 后续比对 .-> Report[核验报告]
    CAD -. 后续比对 .-> Report
```

`scripts/capture_e0.py` 在独立的 EDA 会话中运行 `scripts/read_usb_hub.js`。原理图网表和 PCB 基准来自编辑器内部设计模型。Gerber、钻孔、BOM 和 CPL 来自制造导出接口。

PCB 基准保留器件位号、封装名与标识、面、位置和旋转角，以及所属焊盘编号、位置、图层和网络。它还记录板框、铜层栈、坐标单位和原点偏移。制造文件保持导出字节。SHA-256 用于复核冻结样例，重新导出时文件内生成时间及工程元数据可能变化。

## 制造几何

`gerberguard parse` 以 [Gerbonara 1.6.3](https://gerbolyze.gitlab.io/gerbonara/object-api.html) 读取嘉立创 EDA ZIP。铜层角色按 `.GTL` 和 `.GBL` 后缀识别，板框按 `.GKO` 识别，钻孔按 `.DRL` 读取。镀孔状态来自明确的钻孔文件标记、工具信息或文件名中的 PTH / NPTH。

`geometry.json` 的图层对象保留绘制顺序、暗清极性、光圈尺寸与轮廓。圆弧带有起终点、圆心、旋向，钻孔带有位置或槽孔中心线、孔径、镀孔状态与来源记录。统一用毫米，保留制造文件原点及 X 向右、Y 向上的坐标系。SVG 用同一份模型绘制，采用统一视角便于对照图层。圆弧和区域的解析参考 [Ucamco Gerber 规范](https://www.ucamco.com/en/file-formats)。

当前输入范围覆盖 E0 所用的绝对坐标、圆形或矩形及长圆形闪光、圆形光圈扫掠、暗清区域、圆孔与直线槽孔。负片、增量坐标、非圆光圈扫掠、宏光圈、圆弧铣槽和缺失镀孔声明会报错。E0 的三份钻孔文件在文件头之后使用 `G90` 指定绝对坐标，此提示会保存在几何输出的源文件记录中。

比对阶段再用原工程焊盘锚点与物理连通分量建立映射。
