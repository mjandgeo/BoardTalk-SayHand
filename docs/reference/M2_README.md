# M2 工作组总交付说明：三轴控制板 M（从零硬件审计与 Rev B 紧凑重构版）

> **⚠️ 仅供工程评审（REVIEW ONLY）**：本目录全部原理图、PCB、Gerber/钻孔包、3D/STEP 模型、热预算与装配矩阵均**仅供工程评审与台架前置审查**，**严禁直接下单投板、上电或连接 Z 轴垂直电机负载**。  
> **红线声明**：① 整板供电定案为 **12 V**（24 V 草案作废），外部电源持续/峰值/浪涌未知，不得将 2 A 当保证；② Z 轴 `57HS56-3004A-123`（3.0 A 垂直丝杆）**防坠安全未证实，绝不得宣称安全**；板载 `DRV8425PWPR` 仅作为 **≤1.11 A 独立芯片演示通道**（经 `J202` 与 `J403` 物理断离），绝不等同于 Z 轴外驱。

---

## 第一页核心摘要：最重要的三个发现 & 仍缺什么

### 一、最重要的三个发现（Top 3 Findings）

1. **发现 1（P0 过压毁板风险）：Rev A `D202 (SMBJ26A)` 在 12 V 整板下钳位高达 `42.1 V`，直接击穿后级关键器件（`AUD-001`）**
   - 核查原厂手册证实：`SMBJ26A` 最大钳位电压 $V_C = 42.1\text{ V}$，超过 TI `DRV8425` 绝对最大耐压 **`35 V`**（TI `SLOSE59C` §6.1）、`F201` 保险丝额定 **`32 V`**、电解电容 `C204/C404` **`35 V`** 及 `SS54` **`40 V`**；且单只 `DC-005` 插座（仅 2~3 A）将逻辑与电机电源混灌，`SS54` 肖特基反接损耗在 1.365 A 下达 `0.586 W`（结温 `86.0°C`）。
   - **Rev B 落地**：全面改用双独立 `5.08 mm` 锁紧端子 `J203`（12 V 逻辑）+ `J204`（独立 `VM` 演示，经 `J202` 可物理断离）、双路 **`SMBJ15A`**（$V_{RWM}=15\text{ V}, V_C=24.4\text{ V}$，所有后级器件耐压裕量 ≥10 V）、**`AO4407A` P-MOS 防反接**（1.365 A 损耗降至 `0.0327 W`，降损 **18×**）及双路 1812 PTC 自恢复保险丝。

2. **发现 2（P0 封装错配与热墙）：`L201` BOM/焊盘错配且 2 A 下磁芯饱和，且 SOP-8 `XL1509` 无法承载 2 A 连续输出（`AUD-002` & M2-2）**
   - 核查 Rev A `epcb2` 焊盘与 Bourns 手册证实：BOM 写 `SRR1260-680M`（高 6.0 mm，$I_{sat}=2.10\text{ A}$），PCB 却绑定了外跨 `15.5 mm` 的 `SRR1280-150M` 封装（Bourns 标准仅 `12.6 mm`）；在 12 V→5 V 2 A（-20% 电感公差）下峰值电流 $I_{pk}=2.18\text{ A} > 2.10\text{ A}$（饱和 `-3.7%`）。热预算进一步揭示：`XL1509` SOP-8 在 $45^\circ\text{C}$ 环境输出 2 A 连续电流时结温达 **`197.1°C`**（即使 Rev B 强化铺铜仍达 `153.0°C > 125°C` 结温上限）。
   - **Rev B 落地**：修正为精确 Bourns 焊盘（`2.9×5.4 mm`，内距 `6.8 mm`）并换用 **`SRR1280-470M`**（47 µH，$I_{sat}=3.20\text{ A}$，2 A 峰值仍有 **`+29.2%`** 饱和裕量），并在 `02_power_thermal_budget/` 明确划定板载 5 V 轨连续安全工作包络（SOE）：**$I_{5V} \le 1.2\text{ A}$ @ $T_A \le 45^\circ\text{C}$**（超此负载必须改由外部独立 5 V DC-DC 供电）。

3. **发现 3（P0/P1 系统级接口与散热短板全清零）：非 5 V 耐压 MCU 直推外驱、DRV8425 0 热过孔、MAX3485 假失效安全与串口屏倒灌（`AUD-004`~`AUD-009`）**
   - 核查 ST `DS5319` Table 5、TI `SLOSE59C` 与 Maxim `MAX3485` 证实：① `PA0/1/2`、`PA6/7/PB0/1` **均非 5 V 耐压（FT）引脚**，直推 5 V 外驱光耦既欠驱动又易反灌毁 MCU；② `U401` 散热焊盘缩水 `27%` 且 **0 热过孔**，1.11 A 演示即达 **`136.1°C`**；③ `MAX3485` 非真失效安全，680 Ω 偏置在双 120 Ω 终端下仅产生 `139.4 mV < 200 mV` 门限；④ `PB3/PB4` 复位默认 JTAG 不可当安全限位；⑤ `J501` 串口屏存在 3.3 V/5 V 误接与掉电回灌。
   - **Rev B 落地**：新增 3× `SN74AHCT125D` + `J310~J312` 轴断开 + 防呆 `JST-XH-5P`；`U401` 恢复标准 **`5.3×3.0 mm` PowerPAD + 3×5（15 颗）热过孔 + 分段钢网**（结温直降至 **`94.3°C`**，降 **`41.8°C`**）；`U501` 原位升级 TI **`THVD1410DR`** 真失效安全 + 10 Ω 浪涌电阻；串口屏增加 2× TI **`SN74LVC1T45`**（$I_{off}$ 防回灌）+ `J504/J505`；限位迁至 `PA4/PA5` 并新增 `PA3` 硬件 `ESTOP_IN`；在 **`110.0 × 80.0 mm`（比 Rev A 缩减 `-27.5%` 面积）** 双层 PCB 上经真实 KiCad 9.0.9 CLI 实测达到 **ERC `0 错 / 0 警`** 与 **严格 JLCPCB 2L 1oz DRC `0 错 / 0 未连 / 0 原理图一致性差`**。

---

### 二、仍缺什么（投板/上电前必须由项目方补齐的 5 项外部硬缺口）

| 序号 | 缺失的外部硬件/系统信息 | 当前阻塞边界 | Rev B 已预留的缓解措施 |
| :---: | :--- | :--- | :--- |
| **1** | **外部 12 V 电源真实规格**（持续电流、峰值/冷启浪涌、负载抛载电压上限） | 严禁假设外部 12 V 电源保证 ≥2 A 或无 >18 V 浪涌 | `02_power_thermal_budget/` 给出明确安全工作包络；逻辑/电机双端子分离，双 `SMBJ15A` 防浪涌 |
| **2** | **Z 轴 `57HS56-3004A-123`（3.0 A 垂直丝杆）失电防坠机构与外驱参数** | **防坠安全未证实，严禁宣称安全或挂载垂直重物** | 板载 `DRV8425` 物理断离且明确限演示 ≤1.11 A；`03_interface_variant_matrix/` 列出 6 项机电抱闸/自锁必验门禁 |
| **3** | **XY “张大头”驱动器确切型号、命令物理层（3.3 V/5 V/差分/RS-485）与反馈极性** | 需锁定最终装配方阵（BOM Variant）后方可贴片 | `03_interface_variant_matrix/` 完整定义 15 套互斥装配方阵 + 9 颗 DNP 预留焊盘 |
| **4** | **串口屏型号、供电轨（5 V vs 3.3 V）、实测功耗与 Z 轴交互协议** | 需锁定 `J504/J505` 跳线帽位置与供电余量 | 2× `SN74LVC1T45`（$I_{off}$ 防回灌）+ `F501/D502` 保护，支持 3.3 V/5 V 安全互斥切换 |
| **5** | **最终机箱外形尺寸与安装孔位** | 需机械结构定案后确认外框与孔位 | 附 `scripts/resize_board_outline.py` 参数化改框脚本（实测 `120×86 mm` 一键重生成且 DRC `0 错 / 0 未连`） |

---

## 三、交付产物全索引（全部相对路径，位于 `out/M2/` 下）

| 任务 | 目录 / 核心交付物 | 实测验收摘要 |
| :---: | :--- | :--- |
| **M2-1** | `01_design_audit/p1_p5_audit_report.md`<br>`01_design_audit/p1_p5_audit_issues.csv` | 独立审计 P1～P5 共捕获 **22 项**实锤硬件缺陷（7 P0 / 7 P1 / 7 P2 / 1 P3），每项含原厂手册条款、失效后果、可执行证伪实验与 B 版改案 |
| **M2-2** | `02_power_thermal_budget/power_thermal_budget.py`<br>`02_power_thermal_budget/budget_scenarios.json`<br>`02_power_thermal_budget/budget_report.md`<br>`02_power_thermal_budget/budget_table.csv`<br>`02_power_thermal_budget/power_thermal_summary.svg` & `.png` | 7 档工况（S1～S7）可重算热/电流模型 + 安全工作包络表 + 对比可视化图，Python 实跑退出码 0 |
| **M2-3** | `03_interface_variant_matrix/variant_assembly_matrix.md`<br>`03_interface_variant_matrix/variant_assembly_matrix.csv` | 15 套互斥装配变体（XY 物理层 / Z 轴独立外驱与演示断离 / 串口屏 3.3V-5V / 限位 E-STOP）+ 上电毛刺/掉电时序分析 + Z 轴防坠未证实声明 |
| **M2-4** | `kicad_project/MotorLab_V02_RevB.kicad_pro`<br>`kicad_project/MotorLab_V02_RevB.kicad_sch` + `P1_MCU_B`~`P5_Comm_B.kicad_sch`<br>`kicad_project/libs/MotorLab_RevB.kicad_sym` & `MotorLab_RevB.pretty/`（36 封装）<br>`04_revB_schematics/MotorLab_V02_RevB_Schematics.pdf` & `svg/*.svg`<br>`04_revB_schematics/MotorLab_V02_RevB_erc.json`、`MotorLab_V02_RevB.net`<br>`04_revB_schematics/revB_bom.csv`、`migration_A_to_B.csv` & `.md` | 207 器件（198 POP / 9 DNP）、119 网；KiCad 9.0.9 `sch erc --severity-all` 实测 **`0 错误 / 0 警告`** |
| **M2-5** | `kicad_project/MotorLab_V02_RevB.kicad_pcb`（110×80 mm 双层实布）<br>`05_revB_pcb/MotorLab_V02_RevB_drc.json`、`revB_pcb_metrics.json`<br>`05_revB_pcb/gerbers/*` + `MotorLab_V02_RevB_Gerber_REVIEW_ONLY.zip`<br>`05_revB_pcb/MotorLab_V02_RevB_Top_Cu.svg`/`.png` & `Bottom_Cu.svg`/`.png`<br>`05_revB_pcb/MotorLab_V02_RevB_Assembly_Top.pdf`<br>`05_revB_pcb/RevB_3D_Top.png`、`RevB_3D_Bottom.png`、`RevB_3D_Iso.png`<br>`05_revB_pcb/MotorLab_V02_RevB.step`（7.1 MB 机械 STEP）<br>`05_revB_pcb/parametric_outline_guide.md` + `MotorLab_V02_RevB_120x86_parametric_demo.kicad_pcb` & `.drc.json` | 严守 JLCPCB 2L 1oz 规则（未放宽），KiCad 9.0.9 `pcb drc --severity-all --schematic-parity` 实测 **`0 错误 / 0 未连 / 0 一致性差`**（仅 2 条良性 GND 短桩告警）；`120×86 mm` 参数化改框实测 **`0 错误 / 0 未连`** |
| **M2-6** | `06_comparison_review/revA_vs_revB_review.md`<br>`06_comparison_review/revA_vs_revB_metrics.csv`<br>`06_comparison_review/revA_vs_revB_annotated_diff.svg` & `.png` | 26 项全维度量化对比（含 Rev A 原始、M1 等网参考与 Rev B）+ 1:1 物理比例并排标注差异图（红标 A1~A6 / 绿标 ①~⑩） |
| **可重现脚本** | `scripts/revb_design_data.py`、`scripts/revb_footprints.py`<br>`scripts/build_revb_schematics.py`、`scripts/build_revb_pcb.py`<br>`scripts/resize_board_outline.py`、`scripts/generate_m2_6_comparison.py` | 全链路单一真相源（SSOT），可一键从零重建并复验全部图表、原理图、PCB 与评审包 |

---

## 四、一键重建与复验命令（Windows PowerShell）

```powershell
$PY = "C:\Users\admin\.gemini\antigravity\scratch\.ultra_venv\Scripts\python.exe"
$KCLI = "C:\Users\admin\AppData\Local\Programs\KiCad\9.0\bin\kicad-cli.exe"
$M2 = "C:\Users\admin\.gemini\antigravity\scratch\Ultra-Projects-1225\out\M2"

# 1. 重算 M2-2 12V 电流与热预算模型
& $PY "$M2\02_power_thermal_budget\power_thermal_budget.py"

# 2. 重建 M2-4 本地封装库 + 五页原理图 + ERC/PDF/SVG/网表/BOM/迁移表
& $PY "$M2\scripts\revb_footprints.py"
& $PY "$M2\scripts\build_revb_schematics.py"
& $KCLI sch erc --severity-all --format json -o "$M2\04_revB_schematics\MotorLab_V02_RevB_erc.json" "$M2\kicad_project\MotorLab_V02_RevB.kicad_sch"

# 3. 重建 M2-5 双层实布 PCB + 原生铺铜 + 严格 JLCPCB DRC + Gerber/3D/STEP 导出
& $PY "$M2\scripts\build_revb_pcb.py"
& $KCLI pcb drc --severity-all --schematic-parity --format json -o "$M2\05_revB_pcb\MotorLab_V02_RevB_drc.json" "$M2\kicad_project\MotorLab_V02_RevB.kicad_pcb"

# 4. 复验未知机箱参数化改框脚本（例：120 x 86 mm）
& $PY "$M2\scripts\resize_board_outline.py" --width 120 --height 86 --corner-radius 2.5 --hole-inset-x 5.0 --hole-inset-y 5.0 --hole-drill 3.2 --output "$M2\05_revB_pcb\MotorLab_V02_RevB_120x86_parametric_demo.kicad_pcb" --verify

# 5. 重建 M2-6 Rev A vs Rev B 量化对比表与 1:1 并排标注差异图
& $PY "$M2\scripts\generate_m2_6_comparison.py"
```
