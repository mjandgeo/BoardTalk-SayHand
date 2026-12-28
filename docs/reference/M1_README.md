# 三轴控制板 M1（A 版等网重画与完整双层 PCB）总交付报告

> **⚠️ 工程状态声明：仅供工程评审（REVIEW ONLY），不得直接下单投板、SMT 贴片或通电测试！**  
> 本交付严格遵守 A 版等网基准原则（完整保留原网表 143 个位号、78 个网络、370 个焊盘端点、0 拓扑改动），全部设计改进项与未冻结机械/选型约束均显式记录并移交 M2（B 版重设计）。

---

## 一、最重要的三个发现（Executive Findings）

1. **原生基准零差异溯源，同时锁定 4 项高危封装/器件隐患（必须由 M2 裁定，严禁直接投板）**  
   直接解析原生嘉立创 EDA 专业版 JSONL 工程（5 页 `.esch2` + `.epcb2`）并逐网核对锁定网表 `input/MOTOR/sch/P1_MCU.net`（SHA256 `c9e3f912...530a5`），证实 143 个器件、78 个网络、370 个端点及 U101 42 入网 + 6 NC 引脚 **0 差异**（未命名网 `$2N2` 实为 P2 页 `LED201-1/R201-2` 连线；原 PCB 共 364 项 DRC 错误且 0 根实布走线）。同时通过焊盘物理坐标逆向核实了全部极性器件真实引脚定义（`D201/D202/D203` 1=K/2=A；`LED101/LED201` 1=A/2=K；`C201/C204/C404` 1=+/2=-），并暴露出原仓 4 项必须由 M2 处置的硬件风险：① `L201` MPN 为 `SRR1260-680M`（高 6.0 mm）而封装名误挂 `SRR1280-150M`；② `Y101` 3225 晶振原封装仅有 2 焊盘（缺外壳接地焊盘 2/4）；③ `C106`（VDDA 旁路）仍为 `100 nF`（相对 ST DS5319 Fig.14 `10 nF`）；④ 原原理图存在 23 颗 `ATTRMATCHCODE` 告警、3 处 P4 离格告警（`J402`/`DRV_BOUT1`/`DRV_BOUT2`）及 6 颗标注 `/DNP` 的电阻。

2. **独立自包含 KiCad 9.0.9 工程全量重绘与严格规则 100% 双层实布，实跑零错误、零警告、零未布线、零差异**  
   在不依赖外部全局库的前提下，由原生 `.epcb2` 精确还原 25 个真实焊盘封装 + 1 个临时 M3 安装孔 + 25 个 `build123d` 机械 3D STEP 实体模型，重绘规范 2.54 mm 网格层次化 5 页原理图（根图 + P1~P5）与完整双层 PCB（`124.46 × 97.536 mm`，FR4 1.6 mm / 1 oz）。在 **严格锁定 `pcb_current_rules_config.json` JLCPCB 2 层 1 oz 工艺规则（最小线宽 0.15 mm、最小间距 0.152 mm、Power 间距加严至 0.20 mm、过孔 ≥ 0.50/0.30 mm、铜皮距板边 ≥ 0.30 mm，零放宽）** 的前提下，经真实 **KiCad 9.0.9 CLI** 与原仓校验脚本实测：
   - **原理图 ERC**：`0 errors`，`0 warnings`
   - **网表等价核对（`input/MOTOR/netcheck.py`）**：`exit 0`，`"same": true`，`143 parts`，`78 nets`，`net_delta = {}`，`part_delta = {}`
   - **PCB DRC（`--severity-all --schematic-parity --all-track-errors`）**：**`0 errors`，`0 warnings`，`0 unconnected_items`（78/78 网络 100% 连通），`0 schematic_parity`**；共布线 `1774` 段（`3002.4 mm`）、`376` 个过孔（含 `U401` EP `3×3` 阵列热过孔与 42 颗预布去耦电容近端 GND 过孔）、`B.Cu` 地平面覆盖率 **88.5%**、`F.Cu` 覆铜 **75.0%**、丝印压焊盘/重叠 `0/0`。

3. **Layout B 物理对比以 10/12 项量化指标胜出，且 Gerber / Excellon / 3D STEP 全套评审产物通过毫米级闭环对位审计**  
   双布局方案（方案 A 左边功率 vs 方案 B 下边功率/电机/RS485、上边全轴控 I/O、中上方 MCU+HSE）均通过零碰撞验证，方案 B 在总 HPWL（`2799.62` vs `2812.64 mm`）、Buck 开关回路（`35.01` vs `41.69 mm`）、VM 母线（`22.55` vs `68.92 mm`）、晶振距功率源隔离度（`49.86 / 49.16 mm` vs `42.22 / 42.92 mm`）及轴控总线长度（`208.38` vs `283.08 mm`）全面领先。实布后关键回路 `BUCK_SW = 19.71 mm`（顶层 0 过孔）、`DRV_AOUT1/2 = 16.37/15.23 mm`（0 过孔）、`OSC_IN/OUT` 全程顶层 0 过孔；导出的 RS-274X Gerber + 分离式 PTH/NPTH Excellon 钻孔经程序逐孔审计确认：`Edge.Cuts` 闭合尺寸 `124.460 × 97.536 mm`（误差 `< 0.001 mm`）、`PTH 446/446`（含 `J201` DC-005 3 处 `G85` 铣槽，最大偏差 `0.00032 mm`）、`NPTH M3 4/4`（偏差 `0.00000 mm`）、铜皮距板边 `0.40 mm ≥ 0.30 mm`，同步交付 `3.59 MB` 真实机械 3D STEP 装配体与正反/等轴 3D 光追渲染图。

---

## 二、仍缺什么（移交 M2 与后续环节的显式缺口）

1. **M2 电路与器件选型审定（禁止投板硬阻塞项）**：
   - `C106`（VDDA 退耦）由 A 版等网值 `100 nF` 复核并按 ST DS5319 Fig.14 评估改回 `10 nF`；
   - `L201` 核定真实料号（`SRR1260-680M` vs `SRR1280` 高度与饱和电流）及 XL1509 12V→5V 热/纹波余量；
   - `Y101` 核实 3225 封装 2 焊盘 vs 4 焊盘（外壳接地）及 8 MHz 负载电容 `CL = 12 pF` / 起振裕度；
   - `PB3/PB4`（`Y_LIMIT`/`Z_LIMIT`）复位默认 JTAG 状态安全评估与软件重映射约束；
   - 6 颗值含 `/DNP` 电阻（`R405/R407/R409/R411/R506/R507`）及 23 颗 `ATTRMATCHCODE` 物料正式冻结装贴/采购状态；
   - Z 轴 3 A 驱动需求评估（当前 `U401` DRV8425 仅 2.5 A 峰值 / 1.75 A RMS）及张大头电机/RS-485 协议终端匹配复核。
2. **机械与结构输入缺失**：
   - 机箱与外部线束出线方向尚未冻结，当前四角 M3 NPTH 安装孔（`H1~H4` 距边 5.0 mm）与板边接插件位置为**临时基准**。
3. **硬件实物验证缺失**：
   - 尚未开展实物打样、上电电源轨纹波/温升测试、HSE 晶振起振波形实测、DRV8425 满载温升及 RS-485 抗浪涌/通信误码测试。

---

## 三、核心量化验证总表（100% 真实工具实测）

| 验证项 | 执行工具 / 脚本 | 实测结果 | 证据文件 |
| :--- | :--- | :--- | :--- |
| 基准锁库与逐网比对 | `m1_01_baseline_audit.py` | 143 器件 / 78 网 / 370 端点 0 差异；SHA256 锁定 | [`01_baseline_audit/baseline_diff_report.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/01_baseline_audit/baseline_diff_report.md) |
| 原理图 ERC | `kicad-cli sch erc --severity-all` (KiCad 9.0.9) | **0 errors, 0 warnings** | [`05_verification/erc_summary.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/05_verification/erc_summary.md) |
| 原理图网表逐网等价 | `kicad-cli sch export netlist` + `input/MOTOR/netcheck.py` | **exit 0, `same: true`, 143 parts, 78 nets, 0 delta** | [`05_verification/netcheck_report.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/05_verification/netcheck_report.md) |
| 双布局物理对比 | `m1_03_layout_comparison.py` | Layout A & B 均 0 碰撞；**Layout B 以 10/12 指标胜出** | [`03_layout_comparison/layout_comparison.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/03_layout_comparison/layout_comparison.md) |
| 双层 PCB 严格规则 DRC | `kicad-cli pcb drc --severity-all --schematic-parity --all-track-errors` | **0 errors, 0 warnings, 0 unconnected, 0 parity** | [`05_verification/drc_summary.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/05_verification/drc_summary.md) |
| 3D 渲染与机械 STEP | `kicad-cli pcb render` / `export step` | 正反/等轴 3D PNG + `3593.5 KB` ISO-10303-21 STEP | [`05_verification/render_top.png`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/05_verification/render_top.png) / [`06_deliverables/MotorLab_V01_M1_REVIEW.step`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/06_deliverables/MotorLab_V01_M1_REVIEW.step) |
| Gerber/Excellon 对位审计 | `kicad-cli pcb export gerbers/drill` + `m1_06_deliverables.py` | **框 `124.460×97.536 mm` 闭合；PTH `446/446` (<0.0004mm)；NPTH `4/4`** | [`06_deliverables/gerber_audit.md`](file:///C:/Users/admin/.gemini/antigravity/scratch/Ultra-Projects-1225/out/M1/06_deliverables/gerber_audit.md) |

---

## 四、一键复验与完整重建命令（Windows PowerShell）

### 1. 快速复验当前已生成工程（~35 秒，零修改源文件）
```powershell
$py = "C:\Users\admin\.gemini\antigravity\scratch\.ultra_venv\Scripts\python.exe"
$m1 = "C:\Users\admin\.gemini\antigravity\scratch\Ultra-Projects-1225\out\M1\scripts"
& $py -u "$m1\m1_05_verify_and_render.py"
& $py -u "$m1\m1_06_deliverables.py"
```

### 2. 从原生 `input/MOTOR/` 零起点确定性全量重建 M1-1 ~ M1-6（~4.5 分钟）
```powershell
$py = "C:\Users\admin\.gemini\antigravity\scratch\.ultra_venv\Scripts\python.exe"
$m1 = "C:\Users\admin\.gemini\antigravity\scratch\Ultra-Projects-1225\out\M1\scripts"
& $py -u "$m1\m1_01_baseline_audit.py"
& $py -u "$m1\m1_02a_build_libraries.py"
& $py -u "$m1\m1_02b_build_schematics.py"
& $py -u "$m1\m1_02c_verify_sch_and_export.py"
& $py -u "$m1\m1_02d_export_sch_visuals.py"
& $py -u "$m1\m1_03_layout_comparison.py"
& $py -u "$m1\m1_04_route_and_build_pcb.py"
& $py -u "$m1\m1_05_verify_and_render.py"
& $py -u "$m1\m1_06_deliverables.py"
```

---

## 五、交付目录与核心文件索引（`out/M1/`）

- **总览与状态**：`README.md`、`STATUS.md`
- **完整可打开 KiCad 9.0.9 工程**（`kicad_project/`）：
  - `MotorLab_V01_M1.kicad_pro`、`MotorLab_V01_M1.kicad_sch`、`P1_MCU.kicad_sch` ~ `P5_Comm.kicad_sch`、`MotorLab_V01_M1.kicad_pcb`
  - `sym-lib-table`、`fp-lib-table`、`libs/MotorLab_Local.kicad_sym`、`libs/MotorLab_Local.pretty/`（26 封装）、`libs/3dmodels/`（25 STEP）
- **M1-1 基准锁库与差异审计**（`01_baseline_audit/`）：`eda_snapshot_locked/`、`sha256_manifest.json`、`baseline_diff_report.md`、`baseline_diff_table.csv`、`extracted_baseline_data.json`
- **M1-2 原理图导出与 100% 局部放大审查**（`02_schematics/`）：`MotorLab_V01_M1_A3_REVIEW.pdf`、`svg/`（6 张）、`png/`（6 张 A3）、`zoom_100pct/`（8 张 280 DPI 局部图）、`schematic_review_checklist.md`
- **M1-3 双布局对比选型**（`03_layout_comparison/`）：`layout_A.json`、`layout_B.json`、`winning_layout.json`、`layout_A_topview.{png,svg}`、`layout_B_topview.{png,svg}`、`layout_comparison.md`
- **M1-4 双层布线与关键回路测量**（`04_routing/`）：`key_loops_measurement.csv`、`routing_report.md`
- **M1-5 全套真实 CLI 验证与 3D 渲染**（`05_verification/`）：`erc.json`、`erc_summary.md`、`MotorLab_V01_M1_kicad.net`、`MotorLab_V01_M1_exported_protel.net`、`netcheck_report.md`、`drc.json`、`drc_summary.md`、`top_copper.{svg,pdf,png}`、`bottom_copper.{svg,pdf,png}`、`composite_all_layers.{svg,pdf,png}`、`zoom_pcb_crops/`（4 张 900 DPI 显微放大图）、`render_top.png`、`render_bottom.png`、`render_iso.png`
- **M1-6 独立库与评审级制造/机械交付包**（`06_deliverables/`）：`libs_standalone/`、`assembly_top_REVIEW.{pdf,svg,png}`、`assembly_bottom_REVIEW.{pdf,svg,png}`、`CPL_pos_REVIEW_ONLY.csv`、`BOM_M1_review.csv`、`BOM_M1_grouped_REVIEW_ONLY.csv`、`MotorLab_V01_M1_REVIEW.step`、`gerbers_REVIEW_ONLY/`（14 文件）、`gerber_drill_check.png`、`gerber_audit.md`
- **可复现自动化工程脚本**（`scripts/`）：`m1_01_baseline_audit.py` ~ `m1_06_deliverables.py`
