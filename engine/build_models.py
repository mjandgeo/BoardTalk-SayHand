# -*- coding: utf-8 -*-
"""Build web/data/boards.json for BoardTalk from the two KiCad board files."""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import kicad_model as km

BOARDS = {
    "M1": {
        "dir": "assets/boards/Gemini_M1",
        "pcb": "MotorLab_V01_M1.kicad_pcb",
        "name": "MotorLab-V01 M1（A 版等网重画）",
        "subtitle": "三轴电机控制板 A 版：143 个功能器件 + 4 个安装孔 · 78 个功能网络 + 6 NC · 124.46 × 97.54 mm 双层板",
        "status": "REVIEW ONLY · 仅供学习与工程评审，严禁直接投板、上电或连接电机负载",
        "coarse": 44,
    },
    "M2": {
        "dir": "assets/boards/Gemini_M2",
        "pcb": "MotorLab_V02_RevB.kicad_pcb",
        "name": "MotorLab-V02 RevB（M2 重设计版）",
        "subtitle": "三轴电机控制板 B 版：207 个器件位（含 4 个安装孔 / 9 个 DNP）· 119 个网络（113 功能 + 6 NC）· 110 × 80 mm 紧凑双层板",
        "status": "REVIEW ONLY · 仅供学习与工程评审，严禁直接投板、上电或连接 Z 轴垂直负载",
        "coarse": 44,
    },
}

# Curated explanations for major parts.  Keys are board id -> ref.
CURATED = {
    "M1": {
        "U101": ("主控 MCU", "mcu", "STM32F103C8T6（LQFP-48）：整块板的大脑。它输出 X/Y/Z 三轴的 STEP/DIR/EN 脉冲，读取限位与故障信号，通过串口屏和 RS-485 与外界通信。42 个引脚接入网络，6 个引脚未用。"),
        "U201": ("12V→5V 降压", "power", "XL1509-5.0 开关降压芯片：把保护后的 12V（VIN_PROT）降到 5V。它内部有开关管，需要外接续流二极管 D203 和功率电感 L201 才能工作。SOP-8 封装散热能力有限，2A 连续输出会严重发热。"),
        "U202": ("5V→3.3V 稳压", "power", "AMS1117-3.3 线性稳压器（SOT-223）：把 5V 降到 3.3V，给 STM32、逻辑上拉、RS-485 和串口屏逻辑供电。线性稳压靠“压差 × 电流”发热，所以旁边要放输入/输出电容。"),
        "U401": ("电机驱动", "motor", "DRV8425PWPR 双 H 桥电机驱动（HTSSOP-28 带底部散热焊盘）：把 MCU 的 STEP/DIR/EN 小信号放大成能驱动电机绕组的电流。AOUT1/2 驱动 A 相，BOUT1/2 驱动 B 相；VREF 设定限流，VCP/CPH/CPL 是电荷泵。"),
        "U501": ("RS-485 收发器", "comm", "MAX3485ECSA+T RS-485 收发器：把 MCU 的 3.3V 串口 TX/RX 转成差分 A/B 信号，适合远距离抗干扰通信。RO 接 RX，DI 接 TX，DE/RE 控制收发方向；总线上还有 SM712 保护。"),
        "Y101": ("8MHz 晶振", "clock", "8MHz 无源晶振（标称 CL=12pF）：给 STM32 提供高精度主时钟 HSE。配两个 18pF 负载电容 C108/C109，走线越短越好，下面要完整地平面。"),
        "D201": ("防反接肖特基", "protection", "SS54（40V/5A）肖特基二极管，串在 12V 输入回路里做防反接。正常导通有约 0.4–0.5V 压降，1A 以上会明显发热，所以效率不高——M2 改用了 P-MOS 方案。"),
        "D202": ("输入 TVS 钳位", "protection", "SMBJ26A 瞬态抑制二极管（TVS）：想把输入浪涌钳在安全范围。但在 12V 系统里它的钳位电压高达 42.1V，超过 DRV8425 的 35V 绝对耐压和 32V 保险丝额定——这是 M1 遗留的 P0 风险，必须由 M2 修正。"),
        "D203": ("Buck 续流二极管", "power", "SS54（40V/5A）肖特基续流二极管：XL1509 内部开关关断时，电感电流通过它继续流动，形成完整回路。它和 U201、L201 围成的开关回路面积要尽量小。"),
        "L201": ("功率电感", "power", "68µH、2.1A 饱和电流的功率电感，是 12V→5V 降压的储能元件。M1 存在料号与封装字符串不一致的问题（SRR1260-680M 对 SRR1280-150M），2A 负载下峰值电流可能超过 2.1A 导致饱和。"),
        "F201": ("输入保险丝", "protection", "2.5A/32V 保险丝：过流时熔断保护后级。32V 额定相对 12V 输入和 TVS 钳位电压余量不足，M2 改为 3.0A/30V PTC 自恢复保险丝并拆分逻辑/电机两路。"),
        "J201": ("12V 电源入口", "connector", "DC-005 5.5×2.1 直流电源插座：整板 12V 从这里进入。M1 中逻辑电源和电机演示电源混在同一个插座上，M2 改成两个 5.08mm 锁紧端子分别供电。"),
        "J202": ("VM 隔离跳线", "connector", "2P 跳线，连接 VIN_PROT 与 VM：拔掉后电机驱动功率母线 VM 与逻辑电源隔离，方便先单独调试逻辑。M2 改为 3P J202 可选连接 VIN_PROT/VM_EXT。"),
        "J401": ("电机 A 端子", "connector", "3.81mm 2P 螺钉端子，接 DRV8425 的 AOUT1/AOUT2（A 相绕组）。大电流走线要短而粗。"),
        "J402": ("电机 B 端子", "connector", "3.81mm 2P 螺钉端子，接 DRV8425 的 BOUT1/BOUT2（B 相绕组）。位置靠板边，方便接电机线。"),
        "J501": ("串口屏接口", "connector", "4P 排针：3V3/GND + SCREEN_TX/RX，用于连接串口屏。信号经 R501/R502 100Ω 串联电阻限流；M2 增加电平转换和防倒灌。"),
        "J502": ("120Ω 终端选择", "connector", "2P 跳线：短接后把 120Ω 终端电阻 R505 接入 RS-485 B 线（另一端接 TERM_120），用于长线末端匹配。"),
        "J503": ("RS-485 端子", "connector", "3.81mm 3P 端子：RS-485 A、B 和 GND。SM712 就在旁边做总线浪涌保护。"),
        "J101": ("BOOT0 选择", "connector", "2P 排针：通过跳线帽选择 BOOT0 为 3V3 还是经 R103 下拉到 GND，决定 STM32 从 Flash 启动还是进入系统 Bootloader。"),
        "J102": ("SWD 调试口", "connector", "4P 排针：SWCLK、SWDIO、3V3、GND，连接 ST-Link/调试器下载和在线调试程序。"),
        "SW101": ("复位按键", "system", "RESET 轻触开关：按下把 NRST 拉到 GND，松开后由 R102 上拉回 3V3 并配合 C107 实现上电复位。"),
        "C106": ("VDDA 去耦", "mcu", "100nF 陶瓷电容，接在 VDDA 与 GND 之间，给 MCU 模拟电源去耦。M1 保留 100nF；ST 手册 Fig.14 建议 VDDA 另配 10nF（与 C105 1µF 搭配），列为后续 ECO 复核项。"),
        "C104": ("3V3 储能电容", "power", "4.7µF 电容，接 3V3 与 GND，给 3.3V 电源做本地储能和低频滤波。"),
        "R201": ("电源指示灯限流", "led", "1kΩ 电阻：从 3V3 经 $2N2 限流到 LED201，点亮 3.3V 电源指示灯。"),
        "LED201": ("3.3V 指示灯", "led", "红色 LED：3.3V 电源正常时点亮，方便上电一眼判断 3.3V 是否建立。"),
        "LED101": ("状态指示灯", "led", "红色 LED：接在 MCU 的 LED_STAT 网络（配 R105 1k 上拉到 3V3），可由程序控制闪烁状态。"),
        "R405": ("DRV 信号隔离 DNP", "motor", "0Ω 电阻（标 DNP 不贴）：串在 DRV_STEP 与 DRV_STEP_DRV 之间，需要时断开 MCU 与驱动芯片的控制信号。M2 把这类隔离改成了 2×4 跳线 J403，更灵活。"),
        "R407": ("DRV 信号隔离 DNP", "motor", "0Ω 电阻（DNP）：串在 DRV_DIR 与 DRV_DIR_DRV 之间，作用同 R405。"),
        "R409": ("DRV 信号隔离 DNP", "motor", "0Ω 电阻（DNP）：串在 DRV_EN 与 DRV_EN_DRV 之间。"),
        "R411": ("DRV 信号隔离 DNP", "motor", "0Ω 电阻（DNP）：串在 DRV_NSLEEP 与 DRV_NSLEEP_DRV 之间。"),
        "D501": ("RS-485 TVS", "protection", "SM712 是专门为 RS-485 设计的双路瞬态抑制阵列：接在 RS485_A、RS485_B 与 GND 之间，吸收总线上的静电和浪涌。"),
        "R505": ("120Ω 终端电阻", "comm", "120Ω 电阻：经 J502 跳线可选接入 RS-485 总线末端，匹配差分线特征阻抗，减少反射。"),
        "R506": ("485 偏置 DNP", "comm", "680Ω 电阻（DNP）：A 线上拉到 3V3 的偏置电阻之一，和 R507 一起决定空闲态电平。M2 因采用真失效安全收发器而不再依赖它。"),
        "R507": ("485 偏置 DNP", "comm", "680Ω 电阻（DNP）：B 线下拉到 GND 的偏置电阻。"),
    },
    "M2": {
        "U101": ("主控 MCU", "mcu", "STM32F103C8T6（LQFP-48）：RevB 的大脑，仍在板中央。轴控命令经缓冲器/电平转换输出，限位迁到 PA4/PA5，新增 PA3 作为 ESTOP_IN，避免 PB3/PB4 复位默认 JTAG 引脚的风险。"),
        "U201": ("12V→5V 降压", "power", "XL1509-5.0 开关降压芯片：把 VIN_PROT 降到 5V。RevB 修正了电感和续流回路，并明确给出热预算：板载 5V 轨连续输出建议不超过 1.2A（45°C 环境），超了必须外供 5V。"),
        "U202": ("5V→3.3V 稳压", "power", "AMS1117-3.3 线性稳压器：把 5V 降到 3.3V。RevB 仍保留 SOT-223 封装，旁边紧贴输入/输出电容，并把功率区集中到板左下。"),
        "U301": ("X 轴电平缓冲", "io", "SN74AHCT125D（四路三态缓冲器）：把 MCU 的 3.3V X_STEP/DRV/EN 信号缓冲成 5V 域、并增强驱动能力，隔离 MCU 引脚与外部驱动器。第 4 路未用（标 unconnected）。"),
        "U302": ("Y 轴电平缓冲", "io", "SN74AHCT125D：Y 轴 STEP/DIR/EN 的 3.3V→5V 缓冲与隔离，配合 J311 可断开 OE 使输出高阻。"),
        "U303": ("Z 轴电平缓冲", "io", "SN74AHCT125D：Z 轴 STEP/DIR/EN 的缓冲与隔离，配合 J312；Z 轴外驱本身必须独立评估，不能拿板载演示驱动当 Z 驱动。"),
        "U401": ("电机驱动（演示）", "motor", "DRV8425PWPR（DEMO）：RevB 修回标准 PowerPAD 5.3×3.0mm 并打 3×5 热过孔阵列、分段钢网，结温预算从 136°C 降到约 94°C（1.11A 演示）。它只通过 J403 跳线接入 MCU，是独立演示通道，不等同 Z 轴外驱。"),
        "U501": ("RS-485 收发器", "comm", "THVD1410DR：RevB 替换 MAX3485，是真正带失效安全（fail-safe）的 3.3V RS-485 收发器，总线空闲或开路时输出确定电平；配 10Ω 浪涌电阻和 SM712。"),
        "U502": ("屏幕 TX 电平转换", "comm", "SN74LVC1T45 单路双电源总线收发器（TX 方向）：在 3.3V MCU 与 SCR_VIO（3.3V 或 5V）串口屏之间做电平转换，Ioff 特性防止掉电倒灌。"),
        "U503": ("屏幕 RX 电平转换", "comm", "SN74LVC1T45（RX 方向）：把串口屏发回的 RX 信号安全转换到 3.3V 域，防止 5V 屏反灌 MCU。"),
        "Q201": ("P-MOS 防反接", "protection", "AO4407A（-30V P 沟道 MOSFET）：串在 12V 输入高端做防反接。正接时导通电阻很小、损耗约 0.033W，比 M1 的 SS54 二极管（约 0.59W）低约 18 倍。D204 12V 稳压管保护其栅源电压。"),
        "D202": ("逻辑电源 TVS", "protection", "SMBJ15A TVS：Vrwm=15V、最大钳位约 24.4V，保护 12V 逻辑输入支路；后级器件耐压余量 ≥10V，修复了 M1 SMBJ26A 钳位 42.1V 的过压风险。"),
        "D205": ("电机 VM TVS", "protection", "SMBJ15A TVS：独立保护 VM 电机演示电源支路，与 D202 分开布置，对应 J203 逻辑输入 / J204 电机输入的双路架构。"),
        "D204": ("PMOS 栅极稳压", "protection", "BZT52C12 12V 稳压二极管：接在 PMOS 栅极与源极之间，限制 Vgs 防止 Q201 栅极过压损坏。"),
        "D203": ("Buck 续流二极管", "power", "SS54 肖特基续流二极管：与 U201、L201 组成 12V→5V 开关回路，RevB 把电感和二极管靠近芯片布置以减小高 dv/dt 环路面积。"),
        "D501": ("RS-485 TVS", "protection", "SM712 RS-485 专用 TVS 阵列：放在 U501 与端子 J503 之间，吸收 A/B 线上的静电与浪涌。"),
        "D502": ("屏幕电源防倒灌", "protection", "B5819W 肖特基二极管：串在串口屏供电 SCR_PWR 支路，防止屏幕侧电压反灌回板内 5V/3.3V。"),
        "L201": ("功率电感", "power", "47µH、饱和电流 3.2A 的功率电感（Bourns SRR1280-470M 系列），焊盘修正为精确尺寸；2A 峰值下仍有约 29% 饱和裕量，修复了 M1 的 68µH 电感饱和与封装错配问题。"),
        "F201": ("12V 逻辑 PTC", "protection", "3.0A/30V 1812 PTC 自恢复保险丝：串在 12V_LOGIC_IN（J203）J203→F201→VIN_F 支路，过流后自动限流，冷却后恢复。"),
        "F202": ("VM 电机 PTC", "protection", "3.0A/30V 1812 PTC：保护独立 VM_EXT 电机演示输入支路 J204→F202→VM_EXT_RAW。"),
        "F301": ("限位电源 PTC", "protection", "0.5A/30V 1206 PTC：给限位接口的 3V3_LIM 支路限流保护，防止外部限位线短路拖垮 3.3V 总线。"),
        "F501": ("屏幕电源 PTC", "protection", "0.5A/30V 1206 PTC：保护串口屏供电支路 SCR_PWR_PRE→SCR_PWR_F，配合 D502 防倒灌。"),
        "FB101": ("VDDA 磁珠", "mcu", "600Ω@100MHz 磁珠：把数字 3V3 与 MCU 的 VDDA 模拟电源隔开，抑制高频数字噪声进入 ADC/模拟域，配合去耦电容使用。"),
        "Y101": ("8MHz 晶振", "clock", "8MHz 晶振（4 焊盘 3225 封装，CL=12pF）：给 STM32 提供主时钟，两个外壳焊盘接地以改善屏蔽和稳定性。"),
        "J203": ("12V 逻辑电源输入", "connector", "5.08mm 2P 锁紧端子：RevB 的逻辑电源入口，接 12V 后经 F201、Q201 防反接和 D202 TVS，再去 5V/3.3V 转换。"),
        "J204": ("VM 电机电源输入", "connector", "5.08mm 2P 锁紧端子：RevB 的独立电机演示电源入口，经 F202 PTC 和 D205 TVS，再经 J202 选择是否接入板内 VM。"),
        "J201": ("DC005 预留", "connector", "DC-005 圆孔插座（标 DNP 预留）：RevB 实际默认用 J203/J204 端子供电，J201 只作为可选/调试焊盘，避免 M1 单插座混供所有电流的瓶颈。"),
        "J202": ("VM 选择跳线", "connector", "3P 跳线（默认 OPEN）：可在 VIN_PROT、VM_EXT、VM 之间选择，实现“逻辑供电”和“电机演示供电”物理断离，方便安全调试。"),
        "J301": ("X 轴命令接口", "connector", "JST-XH 5P 防呆座：VCC_AX、X_DIR、X_EN、X_STEP、GND，接 X 轴外部驱动器命令口。防呆比排针更不容易插反。"),
        "J401": ("演示电机 A 端子", "connector", "3.81mm 2P 端子：DRV8425 演示通道 A 相输出 AOUT1/AOUT2，明确只用于小电流演示。"),
        "J403": ("DRV 隔离跳线", "connector", "2×4 排针（默认 OPEN）：可把 MCU 的 DRV_STEP/DIR/EN/NSLEEP 与 U401 完全物理断开，比 M1 的四颗 DNP 0Ω 更直观、可重连。"),
        "J501": ("串口屏接口", "connector", "JST-XH 4P 防呆座：SCREEN_RX_IO/TX_IO + SCR_PWR + GND，电源和信号都经电平转换、PTC、防倒灌保护。"),
        "J504": ("屏幕电源选择", "connector", "3P 跳线：为串口屏选择 3V3 或 5V 供电（SCR_PWR_PRE），上电前必须按屏幕规格插对。"),
        "J505": ("屏幕逻辑电平选择", "connector", "3P 跳线：为 SN74LVC1T45 的 SCR_VIO 侧选择 3V3 或 5V，必须与屏幕实际电平一致。"),
        "SW101": ("复位按键", "system", "RESET 轻触开关：与 NRST 网络、上拉电阻和电容构成复位电路，按下拉低复位。"),
        "LED201": ("3.3V 指示灯", "led", "红色 LED + 限流电阻：3.3V 轨建立后点亮。"),
        "LED202": ("5V 指示灯", "led", "绿色 LED：5V 降压输出正常后点亮，比 M1 只指示 3.3V 更易于排查。"),
    },
}


def short_net(name):
    n = name
    if n.startswith("/"):
        parts = n.split("/")
        n = parts[-1] if len(parts) > 2 else parts[-1]
    return n


def classify_net(name):
    raw = name.upper()
    s = short_net(name).upper()
    if raw.startswith("UNCONNECTED"):
        return "nc", "未连接引脚（NC），在 PCB 上单独占一个未用网络，不参与任何电路。"
    if s in ("GND", "AGND", "PGND", "DGND") or s.endswith("GND"):
        return "ground", "地网络：整板电源和信号的公共回流参考点，PCB 上用大面积铺铜降低阻抗。"
    if any(k in s for k in ("AOUT", "BOUT")) or s.startswith("DRV_A") or s.startswith("DRV_B"):
        return "motor", "DRV8425 H 桥输出网络：直接连到电机端子，承载电机相电流，要求走线短粗、回路面积小。"
    if s in ("3V3", "5V", "VM", "VIN", "VIN_F", "VIN_PROT", "VIN_12V", "VM_EXT", "VM_EXT_RAW", "VCC_AX", "VDDA", "DVDD", "VCP", "VREF", "DRV_VREF", "DRV_DVDD", "SCR_PWR", "SCR_PWR_F", "SCR_PWR_PRE", "SCR_PWR_PRE", "SCR_VIO", "VCC", "SAFE_5V") or any(k in s for k in ("VCC", "VDD", "PWR", "VIN", "VM", "3V3", "5V", "12V")):
        return "power", "电源网络：给芯片或接口供电。电流越大走线越宽、越短，并就近配去耦/储能电容。"
    if any(k in s for k in ("BUCK_SW",)):
        return "power", "Buck 开关节点：电压高速跳变（高 dv/dt），连接芯片开关脚、电感和续流二极管，回路面积必须最小。"
    if any(k in s for k in ("RS485", "485", "SCREEN", "SCR_", "TERM_120")):
        return "comm", "通信网络：MCU 与 RS-485/串口屏之间的信号，注意电平域、保护器件与走线长度。"
    if any(k in s for k in ("OSC",)):
        return "clock", "晶振时钟网络：高频且敏感，走线要短、对称、远离功率噪声，下方保持完整地平面。"
    if any(k in s for k in ("NRST", "BOOT", "SWD", "SWCLK", "SWDIO")):
        return "system", "MCU 系统网络：复位、启动选择或 SWD 调试接口。"
    if any(k in s for k in ("LIMIT", "FAULT", "ESTOP", "VREF", "CPH", "CPL", "NFAULT", "NSLEEP", "STEP", "DIR", "_EN")):
        return "io", "控制/状态信号：连接 MCU、缓冲器、驱动芯片与外部接口的低电流信号。"
    return "signal", "普通信号网络：连接芯片引脚与无源器件，按短、直、少过孔原则布线。"


NET_DESC = {
    "GND": "公共地平面，所有电源与信号的回流路径；M1/M2 均在 B.Cu 铺大面积地铜并通过过孔缝合。",
    "3V3": "3.3V 逻辑电源，由 AMS1117-3.3 从 5V 降压得到，供 MCU、上拉、RS-485、电平转换等使用。",
    "5V": "5V 电源轨，由 XL1509-5.0 开关降压从 VIN_PROT 得到，供 3.3V LDO、串口屏/轴控缓冲等使用。",
    "VM": "电机驱动功率母线，直接给 DRV8425 的 VM 引脚与电机桥供电；M1 经 J202 从 VIN_PROT 引入，M2 由独立 VM_EXT 经 J202 可选接入。",
    "VIN": "12V 输入插座后的原始输入（经过 J201/端子进入、尚未经过保险丝）。",
    "VIN_F": "经过保险丝 F201 之后、防反接/防浪涌之前的 12V 节点。",
    "VIN_PROT": "经过防反接与 TVS 保护后的 12V 主母线，给 12V→5V 降压及电机演示支路供电。",
    "12V_LOGIC_IN": "M2 逻辑电源输入端子的网络，经 PTC F201 进入 VIN_F。",
    "VIN_12V": "M2 12V 逻辑输入网络（J203、J201 预留、F201 前端）。",
    "VM_EXT_RAW": "M2 独立电机演示电源经 PTC F202 后的网络，再流向 VM_EXT。",
    "VM_EXT": "M2 电机演示电源经 F202、D205 保护后的节点，经 J202 选择是否连到 VM。",
    "BUCK_SW": "XL1509 内部开关脚节点，连接续流二极管 D203 与功率电感 L201；高 dv/dt，走线要短且回路面积小。",
    "VDDA": "MCU 模拟电源，经磁珠/0Ω与 3V3 隔离，并配 C105/C106 去耦。",
    "NRST": "MCU 复位网络：SW101 按键、R102 上拉、C107 滤波电容与调试口共用。",
    "OSC_IN": "8MHz 晶振输入网络，连接 MCU OSC_IN、Y101 与负载电容 C108。",
    "OSC_OUT": "8MHz 晶振输出网络，连接 MCU OSC_OUT、Y101 与负载电容 C109。",
    "OSC_OUT_MCU": "M2 中 MCU 侧 OSC_OUT 网络，经串联/匹配后与 4 焊盘晶振 Y101 相连。",
    "BOOT0": "STM32 启动模式选择网络，由 J101 跳线选择上拉或下拉。",
    "BOOT1": "STM32 启动模式辅助网络（PB2），通过 R104 下拉到地。",
    "DRV_AOUT1": "DRV8425 A 相 H 桥输出 1，接电机 A 端子 J401。",
    "DRV_AOUT2": "DRV8425 A 相 H 桥输出 2，接电机 A 端子 J401。",
    "DRV_BOUT1": "DRV8425 B 相 H 桥输出 1，接电机 B 端子 J402。",
    "DRV_BOUT2": "DRV8425 B 相 H 桥输出 2，接电机 B 端子 J402。",
    "DRV_VREF": "DRV8425 电流基准网络：由分压电阻设定，决定 H 桥限流阈值。",
    "DRV_DVDD": "DRV8425 内部低压差稳压输出（约 5V 域内部电源），外接去耦电容。",
    "VCP": "DRV8425 电荷泵输出，为高边 MOS 栅极提供高于 VM 的驱动电压。",
    "DRV_CPH": "DRV8425 电荷泵飞跨电容一端，与 CPL 之间接 22nF 飞跨电容 C408。",
    "DRV_CPL": "DRV8425 电荷泵飞跨电容另一端，与 CPH 之间接 22nF 飞跨电容 C408。",
    "RS485_A": "RS-485 差分总线 A 线（非反相），从收发器经 SM712 保护到端子 J503。",
    "RS485_B": "RS-485 差分总线 B 线（反相），从收发器经 SM712 保护到端子 J503。",
    "RS485_DE": "RS-485 收发方向控制：高电平发送，低电平接收（对应 /RE 与 DE 并联使用）。",
    "RS485_TX": "MCU 串口 TX 到 RS-485 收发器 DI 的发送数据线。",
    "RS485_RX": "RS-485 收发器 RO 到 MCU 串口 RX 的接收数据线。",
    "SCREEN_TX": "MCU 发往串口屏的 TX 信号（M2 经 U502 电平转换）。",
    "SCREEN_RX": "串口屏发回 MCU 的 RX 信号（M2 经 U503 电平转换）。",
    "SCREEN_TX_IO": "串口屏接口 J501 的 TX 引脚网络，经串联电阻/电平转换后到 MCU 或屏幕。",
    "SCREEN_RX_IO": "串口屏接口 J501 的 RX 引脚网络。",
    "TERM_120": "120Ω 终端电阻 R505 的受控端，经 J502 跳线可选择接入总线末端。",
    "X_STEP": "X 轴步进脉冲信号，去往 X 轴驱动器命令口 J301。",
    "Y_STEP": "Y 轴步进脉冲信号，去往 Y 轴驱动器命令口 J302。",
    "Z_STEP": "Z 轴步进脉冲信号，去往 Z 轴驱动器命令口 J303。",
    "X_DIR": "X 轴方向控制信号。",
    "Y_DIR": "Y 轴方向控制信号。",
    "Z_DIR": "Z 轴方向控制信号。",
    "X_EN": "X 轴使能信号。",
    "Y_EN": "Y 轴使能信号。",
    "Z_EN": "Z 轴使能信号。",
}


def enrich_component(board_id, c):
    ref = c["ref"]
    cur = CURATED.get(board_id, {}).get(ref)
    val = c["value"] or ""
    fp = c["footprint"] or ""
    nets = [n for n in c["nets"] if n]
    if cur:
        role, cat, summary = cur
    else:
        m = re.match(r"([A-Za-z]+)(\d+)", ref)
        pre = (m.group(1) if m else "").upper()
        is_dnp = ("DNP" in val.upper()) or ("DNP" in fp.upper())
        if pre == "R":
            role = "电阻"
            cat = "passive"
            if is_dnp:
                summary = "标 DNP 的预留电阻（%s）：默认不贴，用于可选配置/隔离，具体作用见所在电路。" % val
            elif "0R" in val.upper() or val.strip() in ("0", "0Ω"):
                summary = "0Ω 跳线电阻：作为受控连接/隔离点，方便调试和改动配置。"
            elif "10k" in val:
                summary = "10kΩ 电阻：典型上拉/下拉电阻，给控制信号一个确定的默认电平，避免悬空误触发。"
            elif "1k" in val:
                summary = "1kΩ 电阻：常用于 LED 限流或接口串联保护。"
            elif "100" in val:
                summary = "100Ω 电阻：常用作数字信号串联阻尼/限流，减小振铃和保护引脚。"
            elif "680" in val:
                summary = "680Ω 电阻：常用于 RS-485 偏置或信号限流。"
            elif "120" in val:
                summary = "120Ω 电阻：常见于 RS-485 差分总线终端匹配。"
            elif "24k" in val:
                summary = "24kΩ 高精度电阻：常用于分压设定参考电压（如 DRV8425 VREF）。"
            else:
                summary = "%s 电阻：限流、分压、上拉/下拉或阻尼，按电路位置决定具体作用。" % val
        elif pre == "C":
            role = "电容"
            cat = "passive"
            if is_dnp:
                summary = "标 DNP 的预留电容（%s）：默认不贴。" % val
            elif any(k in val.lower() for k in ("10u", "22u", "100u", "220u", "470u", "4.7u")) or ("uf" in val.lower()):
                summary = "%s 储能/滤波电容：在电源轨上存储电荷、平滑电压波动，通常放在电源入口或芯片电源引脚附近。" % val
            elif "nf" in val.lower() and ("10nf" in val.lower() or "22nf" in val.lower() or "470nf" in val.lower() or "220nf" in val.lower()):
                summary = "%s 薄膜/陶瓷电容：用于电荷泵、补偿或特定滤波节点，需紧贴对应芯片引脚。" % val
            elif "pf" in val.lower():
                summary = "%s 小电容：晶振负载电容或高频去耦，必须紧靠晶振/芯片引脚，走线短。" % val
            else:
                summary = "%s 陶瓷电容：靠近芯片电源引脚放置的本地去耦电容，为高频开关电流提供低阻抗回路。" % val
        elif pre == "D":
            role = "二极管/TVS"
            cat = "protection"
            summary = "二极管/TVS（%s）：用于整流、续流、防反接、钳位或防倒灌；注意其正向压降、耐压与钳位电压。" % val
        elif pre == "LED":
            role = "指示灯"
            cat = "led"
            summary = "LED 指示灯（%s）：上电或状态指示，配限流电阻使用。" % val
        elif pre == "L":
            role = "电感"
            cat = "power"
            summary = "功率电感（%s）：与 Buck 芯片和续流二极管构成开关电源储能回路。" % val
        elif pre == "F":
            role = "保险丝"
            cat = "protection"
            summary = "保险丝/PTC（%s）：过流保护器件，串在电源支路入口。" % val
        elif pre == "FB":
            role = "磁珠"
            cat = "power"
            summary = "铁氧体磁珠（%s）：抑制高频噪声，常用于电源域隔离（如数字 3V3 与模拟 VDDA）。" % val
        elif pre == "Q":
            role = "MOSFET"
            cat = "protection"
            summary = "MOSFET（%s）：用作电源开关/防反接，注意导通电阻、栅极驱动与耐压。" % val
        elif pre == "Y":
            role = "晶振"
            cat = "clock"
            summary = "晶振（%s）：为 MCU 提供稳定时钟，配负载电容使用。" % val
        elif pre == "SW":
            role = "按键"
            cat = "system"
            summary = "轻触按键（%s）：用于复位或用户输入。" % val
        elif pre == "J":
            role = "接插件"
            cat = "connector"
            summary = "接插件/端子（%s）：负责电源或信号的对外连接，靠板边布置便于插拔线束。" % val
        elif pre == "TP":
            role = "测试点"
            cat = "test"
            summary = "测试点（%s）：方便万用表/示波器探头测量关键电源或信号，不占正式连接位置。" % val
        elif pre == "H":
            role = "安装孔"
            cat = "mechanical"
            summary = "M3 机械安装孔：固定 PCB，不参与电路；四角布置并保持与铜皮的安全距离。"
        elif pre == "U":
            role = "芯片"
            cat = "mcu"
            summary = "集成电路 %s（%s）：按所在页功能参与板级工作。" % (val, ref)
        else:
            role = "元件"
            cat = "other"
            summary = "%s（%s）。" % (val, ref)
    if nets:
        net_txt = "，连接 " + "、".join(short_net(n) for n in nets[:6])
        if len(nets) > 6:
            net_txt += " 等 %d 个网络" % len(nets)
    else:
        net_txt = "，无电气连接（机械/测试用）" if ref.startswith("H") else ""
    out = {k: c[k] for k in ("ref", "value", "footprint", "lib_footprint", "x", "y", "rot", "layer", "pads", "nets", "attrs")}
    out["role"] = role
    out["category"] = cat
    out["summary"] = summary.rstrip("。") + net_txt + "。"
    out["short_footprint"] = fp.split(":")[-1]
    return out


def compute_regions(board_id, comps, bounds):
    byref = {c["ref"]: c for c in comps}

    def match_board(patterns):
        out = []
        for pat in patterns:
            rx = re.compile(pat)
            out += [c["ref"] for c in comps if rx.match(c["ref"]) and c["ref"] not in out]
        return out

    def box_for(refs, pad=1.5, min_w=10, min_h=8, trim=30.0):
        pts = [(byref[r]["x"], byref[r]["y"]) for r in refs if r in byref]
        if not pts:
            return None
        # trim far-out outliers (e.g. an edge debug header belonging to the MCU net group)
        if len(pts) >= 4:
            xs = sorted(p[0] for p in pts)
            ys = sorted(p[1] for p in pts)
            mx = xs[len(xs) // 2]
            my = ys[len(ys) // 2]
            near = [p for p in pts if abs(p[0] - mx) <= trim and abs(p[1] - my) <= trim]
            if len(near) >= 2:
                pts = near
        x1 = min(p[0] for p in pts) - pad
        y1 = min(p[1] for p in pts) - pad
        x2 = max(p[0] for p in pts) + pad
        y2 = max(p[1] for p in pts) + pad
        if x2 - x1 < min_w:
            cx = (x1 + x2) / 2
            x1, x2 = cx - min_w / 2, cx + min_w / 2
        if y2 - y1 < min_h:
            cy = (y1 + y2) / 2
            y1, y2 = cy - min_h / 2, cy + min_h / 2
        return [round(max(bounds[0], x1), 1), round(max(bounds[1], y1), 1), round(min(bounds[2], x2), 1), round(min(bounds[3], y2), 1)]

    if board_id == "M1":
        defs = [
            ("io", "轴控接口与限流/滤波区（上边）", "三轴 STEP/DIR/EN 命令、限位、故障接口一字排开在板子上边，旁边紧贴 100Ω/10kΩ 电阻与 100nF 电容做隔离、上下拉和滤波。接口靠边，线束好插拔，也不穿过 MCU 核心区。", [r"J30[\d]", r"R3\d\d", r"C30[2-7]"]),
            ("power", "电源输入与保护/转换区（左下）", "12V 从 J201 进入，依次经过保险丝 F201、防反接 D201、TVS D202，再到 XL1509 降压（U201 + D203 + L201）与 AMS1117 稳压（U202）。输入、保护、开关回路和滤波电容都在这一片，功率电流不绕远路。", [r"J20[12]", r"F201", r"D20[123]", r"C20\d", r"C21\d", r"U20[12]", r"L201", r"R201", r"LED201", r"TP20\d"]),
            ("mcu", "MCU 与时钟/复位区（中上）", "U101 在板中央偏上，8MHz 晶振 Y101 与负载电容紧靠 OSC 引脚，复位按键、BOOT0 跳线、SWD 调试口和去耦电容围着它摆放；这样时钟和复位短、模拟电源 VDDA 干净。", [r"U101", r"Y101", r"C10[\d]", r"R10[\d]", r"SW101", r"J10[12]", r"LED101", r"TP10\d"]),
            ("motor", "DRV8425 电机驱动区（中下）", "U401 靠近板下边的电机端子 J401/J402，VM 去耦电容 C404/C405 和电荷泵/基准电容紧贴芯片，AOUT/BOUT 走线短而粗；控制信号用 0Ω 隔离电阻 R405/R407/R409/R411 方便断开调试。", [r"U401", r"C40\d", r"R4\d\d", r"J40[12]", r"TP40\d"]),
            ("comm", "通信区（右侧）", "MAX3485 收发器 U501、SM712 保护 D501、120Ω 终端选择 J502 与 485 端子 J503 放在右侧；串口屏接口 J501 和串联电阻在其上方，数字通信线远离功率区和晶振。", [r"U501", r"D501", r"C50\d", r"R50\d", r"J50[123]", r"TP50\d"]),
            ("mech", "安装孔（四角）", "四个 M3 安装孔 H1–H4 位于板子四角，距边约 5mm，统一留出机械固定位置。", [r"H\d"]),
        ]
    else:
        defs = [
            ("io", "轴控 I/O、缓冲与限位保护区（上边）", "J301–J314 防呆接口沿上边排开；U301–U303 三路 SN74AHCT125 缓冲器紧挨命令口，BAT54S 阵列 D301–D307 在限位/故障输入旁做钳位保护，F301 给限位供电加 PTC。信号从左到右按 X/Y/Z 顺序排列，整齐好查。", [r"J3\d\d", r"U30[123]", r"D30\d", r"F301", r"R3\d\d", r"C3\d\d", r"TP30\d"]),
            ("power", "电源输入/保护与降压区（左侧+左下）", "12V 逻辑从 J203、电机演示从 J204 两路独立进入，分别经 F201/F202 PTC、TVS D202/D205；Q201 + D204 组成 P-MOS 防反接，D203/L201/U201 组成 12V→5V 开关回路，U202 把 5V 降到 3.3V。功率器件沿左边集中，电流路径短且与 MCU/晶振分开。", [r"J20[1234]", r"F20[12]", r"D20[2345]", r"Q201", r"U20[12]", r"L201", r"C2\d\d", r"R20\d", r"LED20\d", r"TP20\d"]),
            ("mcu", "MCU 最小系统区（中上）", "U101 位于中央偏上，4 焊盘晶振 Y101 紧贴其左侧的 OSC 引脚，复位 SW101、BOOT0 J101、SWD J102 在右侧，去耦电容与 FB101 磁珠围在电源脚附近；数字核心与下方功率/驱动区保持距离。", [r"U101", r"Y101", r"C10\d", r"R10\d", r"SW101", r"J10[12]", r"LED101", r"FB101", r"TP10\d"]),
            ("motor", "DRV8425 演示驱动区（下中）", "U401 放在板下边中央，PowerPAD 下打满热过孔，VM 去耦、电荷泵、基准电容紧贴芯片，AOUT/BOUT 到 J401/J402 端子短而直；J403 2×4 跳线可把控制信号整体断开，体现“演示通道与 Z 轴外驱隔离”的设计原则。", [r"U401", r"C40\d", r"R40\d", r"J40[123]", r"TP40\d"]),
            ("comm", "通信与屏接口区（右下）", "THVD1410 收发器 U501、SM712 D501、终端选择 J502 与 RS-485 端子 J503 集中在右下；串口屏接口 J501、电平转换 U502/U503、电源选择 J504/J505、PTC F501 与防倒灌 D502 在右上，模拟/数字电平转换器件靠近接口。", [r"U50[123]", r"D50[12]", r"F501", r"C50\d", r"R50\d", r"J50[12345]", r"TP50\d"]),
            ("mech", "安装孔（四角）", "四个 M3 安装孔 H1–H4 位于 110×80mm 板四角，距边 4.5mm，给紧凑机箱留出固定点。", [r"H\d"]),
        ]
    regions = []
    for rid, name, summary, pats in defs:
        refs = match_board(pats)
        box = box_for(refs)
        if box:
            regions.append({"id": rid, "name": name, "x": box[0], "y": box[1], "w": round(box[2] - box[0], 1), "h": round(box[3] - box[1], 1), "summary": summary, "refs": sorted(refs)})
    return regions


PRINCIPLES_COMMON = [
    {"id": "power-path", "title": "大电流走线：短、粗、少绕路", "body": "电源入口→保险丝→防反接→TVS→Buck→负载的路径要尽量短粗；大电流回路绕远路会带来压降、发热和天线效应。M1/M2 都把这套链路放在板边一侧，就是为了让电流“进门就干活”。"},
    {"id": "switching-loop", "title": "开关回路面积最小", "body": "Buck 的输入电容、芯片开关脚、续流二极管、电感构成高 dv/dt 环路（BUCK_SW）。这个环路面积越小，寄生电感越低，尖峰和 EMI 越小；所以 D203、L201 必须紧挨 U201。"},
    {"id": "ground-plane", "title": "完整地平面 + 过孔缝合", "body": "双层板通常把 B.Cu 大面积铺地，顶层信号尽量少跨分割；地过孔把两层地连成一体，既降低回流阻抗又帮助散热。M1 B.Cu 地铜覆盖率约 88.5%。"},
    {"id": "decoupling", "title": "去耦电容贴近电源引脚", "body": "每个芯片电源脚旁边放 100nF 等去耦电容，回路（电容→引脚→地）越小越好；大电容负责低频储能，小电容负责高频噪声，二者配合。"},
    {"id": "crystal", "title": "晶振：短、近、下方完整地", "body": "8MHz 晶振 Y101 与负载电容紧靠 MCU 的 OSC 引脚，走线短且对称，下面不走其他信号；这样时钟稳定、不起振风险小，也不把噪声辐射出去。"},
    {"id": "thermal", "title": "散热焊盘与热过孔", "body": "DRV8425 底部 PowerPAD 要焊到铜皮并通过热过孔阵列把热传到另一层铜；RevB 把热焊盘恢复到 5.3×3.0mm 并加 15 个热过孔，结温预算明显下降。"},
    {"id": "connectors", "title": "连接器靠边、防呆、按功能分组", "body": "电源/电机/通信/屏幕端子都靠板边并按功能排布，线束不会跨过核心电路；RevB 的 JST-XH 防呆座减少插错风险，M1 的排针则更便宜但易插反。"},
    {"id": "isolation", "title": "调试隔离与安全边界", "body": "用跳线/0Ω/DNP 把 MCU 与电机驱动、逻辑电源与电机电源、3.3V 与 5V 屏接口隔开，先调逻辑再上电机；这是“可调试、可返工”的布局原则。"},
]


def build():
    out = {"boards": {}, "comparison": {}, "generatedBy": "engine/build_models.py", "source": "Gemini_M1.zip / Gemini_M2.zip (KiCad 9 projects, REVIEW ONLY)"}
    for bid, meta in BOARDS.items():
        pcb_path = os.path.join(ROOT, meta["dir"], meta["pcb"])
        raw = km.read_pcb(pcb_path)
        comps = [enrich_component(bid, c) for c in raw["components"]]
        comps.sort(key=lambda c: (re.match(r"[A-Za-z]+", c["ref"]).group(0) if re.match(r"[A-Za-z]+", c["ref"]) else "Z", int(re.search(r"\d+", c["ref"]).group(0)) if re.search(r"\d+", c["ref"]) else 0))
        nets = []
        for n in raw["nets"]:
            cat, desc = classify_net(n["name"])
            s = short_net(n["name"])
            if s in NET_DESC:
                desc = NET_DESC[s]
            elif n["name"] in NET_DESC:
                desc = NET_DESC[n["name"]]
            elif raw["title_block"].get("title", "").find(bid) >= 0 and cat == "signal":
                pass
            nets.append({
                "name": n["name"], "short": s, "category": cat, "description": desc,
                "pins": n["pins"], "pin_count": len(n["pins"]),
                "tracks_count": n["tracks_count"], "length_mm": n["length_mm"],
                "layers": n["layers"], "vias": n["vias"],
            })
        # functional nets exclude unconnected-() and empty nets
        active = [n for n in nets if n["name"] and not n["name"].startswith("unconnected") and (n["pin_count"] > 0 or n["tracks_count"] > 0)]
        nc = [n for n in nets if n["name"].startswith("unconnected")]
        regions = compute_regions(bid, comps, raw["bounds"])
        stats = dict(raw["stats"])
        stats["footprints_total"] = raw["stats"]["footprints"]
        stats["components"] = len([c for c in comps if not c["ref"].startswith("H")])
        stats["mounting_holes"] = len([c for c in comps if c["ref"].startswith("H")])
        stats["functional_nets"] = len(active)
        stats["nets_total"] = len([n for n in nets if n["name"]])
        stats["nc_pins"] = len(nc)
        stats["dnp_components"] = len([c for c in comps if "DNP" in (c["value"] or "").upper() or "DNP" in (c["footprint"] or "").upper()])
        title_block = raw["title_block"]
        board = {
            "id": bid, "name": meta["name"], "subtitle": meta["subtitle"], "status": meta["status"],
            "title_block": title_block, "size_mm": raw["size_mm"], "bounds": raw["bounds"],
            "stats": stats, "outline": raw["outline"], "outline_segments": raw["outline_segments"],
            "components": comps, "nets": active, "nc_nets": [n["name"] for n in nc],
            "tracks": raw["tracks"], "vias": raw["vias"],
            "zones": [{"net": z["net"], "layers": z["layers"], "bbox": z["bbox"]} for z in raw["zones"]],
            "regions": regions,
            "principles": PRINCIPLES_COMMON,
        }
        out["boards"][bid] = board
        print(bid, "components", stats["components"], "footprints_total", stats["footprints_total"], "nets", stats["functional_nets"], "nc", stats["nc_pins"], "tracks", stats["tracks"], "vias", stats["vias"], "regions", [(r["name"], len(r["refs"])) for r in regions])

    m1 = out["boards"]["M1"]
    m2 = out["boards"]["M2"]
    out["comparison"] = {
        "title": "M1（A 版等网重画） vs M2（RevB 重设计）",
        "metrics": [
            {"label": "板框尺寸", "M1": "%.2f × %.2f mm" % (m1["size_mm"]["w"], m1["size_mm"]["h"]), "M2": "%.2f × %.2f mm" % (m2["size_mm"]["w"], m2["size_mm"]["h"]), "note": "RevB 面积缩小约 27.5%，更紧凑"},
            {"label": "器件数量", "M1": "%d 功能器件 + 4 安装孔" % m1["stats"]["components"], "M2": "%d 器件位（含 4 安装孔，9 DNP）" % m2["stats"]["footprints_total"], "note": "RevB 增加电平转换、缓冲器、双路保护等"},
            {"label": "网络", "M1": "%d 功能网络（另有 %d 个 NC）" % (m1["stats"]["functional_nets"], m1["stats"]["nc_pins"]), "M2": "%d 功能网络（含 %d 个 NC 共 %d）" % (m2["stats"]["functional_nets"], m2["stats"]["nc_pins"], m2["stats"]["nets_total"]), "note": "网络更多来自新增保护/电平转换"},
            {"label": "走线总长 / 过孔", "M1": "%.0f mm / %d" % (m1["stats"]["track_length_mm"], m1["stats"]["vias"]), "M2": "%.0f mm / %d" % (m2["stats"]["track_length_mm"], m2["stats"]["vias"]), "note": "RevB 器件多、双面走线和散热过孔更多"},
            {"label": "板面积", "M1": "%.0f mm²" % m1["stats"]["board_area_mm2"], "M2": "%.0f mm²" % m2["stats"]["board_area_mm2"], "note": ""},
        ],
        "keyFixes": [
            {"issue": "12V 输入过压风险", "M1": "D202 SMBJ26A 钳位 42.1V，高于后级 35V 耐压；F201 额定 32V；单 DC-005 混供逻辑与电机", "M2": "双 5.08mm 端子 J203/J204 独立供电，双 SMBJ15A 钳位约 24.4V，双 3A PTC"},
            {"issue": "防反接损耗", "M1": "D201 SS54 串联二极管，1.365A 损耗约 0.586W、结温约 86°C", "M2": "Q201 AO4407A P-MOS 防反接 + D204 12V 稳压保护，损耗约 0.0327W（降约 18 倍）"},
            {"issue": "Buck 电感与热", "M1": "L201 68µH 2.1A 料号/封装错配，2A 下峰值 2.18A 饱和；XL1509 2A 连续时结温预算 197°C", "M2": "L201 47µH 3.2A（SRR1280-470M）修正焊盘，饱和裕量 +29%；明确 5V 轨 ≤1.2A@45°C 安全包络"},
            {"issue": "DRV8425 散热", "M1": "热焊盘缩水且 0 热过孔，1.11A 演示结温预算 136°C", "M2": "标准 5.3×3.0mm PowerPAD + 3×5 热过孔 + 分段钢网，结温预算约 94°C（降约 42°C）"},
            {"issue": "轴控电平与隔离", "M1": "3.3V MCU 直接接排针，无缓冲；PA0/1/2 等非 5V 耐压脚直推外部", "M2": "3× SN74AHCT125D 缓冲 + J310–J312 OE 隔离 + JST-XH 防呆 + VCC_AX 可选 3V3/5V"},
            {"issue": "RS-485 可靠性", "M1": "MAX3485 非真失效安全；680Ω 偏置在双 120Ω 终端下仅 139mV < 200mV 门限", "M2": "THVD1410DR 真失效安全 + 10Ω 浪涌电阻 + SM712，J502 可选终端"},
            {"issue": "串口屏电平与倒灌", "M1": "串口屏接口只有 3V3 供电与串联电阻，5V 屏有误接/倒灌风险", "M2": "U502/U503 SN74LVC1T45 电平转换 + F501 PTC + D502 防倒灌 + J504/J505 3V3/5V 互斥选择"},
            {"issue": "限位与安全", "M1": "PB3/PB4 复位默认 JTAG 功能，不可当安全限位；无硬件急停输入", "M2": "限位迁至 PA4/PA5，新增 PA3 ESTOP_IN、J314 抱闸反馈"},
            {"issue": "调试隔离", "M1": "R405/R407/R409/R411 四颗 0Ω DNP 隔离 DRV 信号", "M2": "J403 2×4 跳线整体隔离 DRV 控制；J202 选择 VM 来源"},
        ],
        "caveats": [
            "M1 与 M2 均为 REVIEW ONLY 工程评审版本，不是可直接投板/送电的定版。",
            "12V 外部电源真实规格、XY 驱动器型号/接口电平、Z 轴防坠条件、串口屏型号与机箱尺寸仍未冻结。",
            "板载 DRV8425 仅作 ≤1.11A 独立演示通道，不能等同 Z 轴 3.0A 垂直丝杆驱动，防坠安全未证实。",
        ],
    }
    outdir = os.path.join(ROOT, "web", "data")
    os.makedirs(outdir, exist_ok=True)
    dest = os.path.join(outdir, "boards.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", dest, os.path.getsize(dest), "bytes")
    return out


if __name__ == "__main__":
    build()
