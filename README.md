# BoardTalk · 板书 —— 嘉立创 EDA 实时交互式 AI 电路导师（SayHand × BoardTalk 合并版）

> **参赛话题：#嘉立创EDA AI生态热身赛**
>
> 本项目参加「AI 驱动硬件开发工具生态热身赛」AI Agent 赛道：把 **BoardTalk（嘉立创 EDA 电路导师）** 与 **SayHand（实时语音 + 屏幕指针交互）** 合并为一个可离线、可复现、可自动迭代的开源作品。
>
> 公开仓库：<https://github.com/mjandgeo/BoardTalk-SayHand>

## 一、我们要解决什么问题

小白拿到一块真实的电机控制板（原理图 + PCB），最痛的不是“没有资料”，而是：

- 不知道从哪看起，器件密密麻麻；
- 点到一个器件，不知道它在电路里干嘛、为什么摆在这里；
- 看完局部还是不理解全局：电源怎么走、信号怎么走、地怎么回流、为什么这样布局；
- 问 AI 要等模型回复，慢且贵，问法稍微一变就答不上来。

**BoardTalk 的做法**：把真实 PCB 解析成可交互的矢量板图，把“点到哪、讲到哪”的课程与问答**提前一晚预生成好**，第二天打开就能以毫秒级速度学习；再用 auto-research 闭环持续提升内容与检索质量。

## 二、今晚交付了什么（M1 / M2 两套真实板子）

| 内容 | 数量/说明 |
|---|---|
| 真实板数据 | **M1** MotorLab-V01 A 版：143 功能器件 + 4 安装孔、374 焊盘、78 功能网络（+6 NC）、1774 段走线、376 过孔、124.46×97.54 mm |
| | **M2** MotorLab_V02 RevB：207 个位号（含 4 安装孔、9 DNP）、582 焊盘、113 功能网络（+6 NC，共 119）、2814 段走线、605 过孔、110×80 mm |
| 互动课程 | M1 **12 步**、M2 **12 步**，每步含打比方、讲解、概念标签、真实位号定位、小测与解析；另 4 步 M1/M2 对比讲解 |
| 预生成问答 | **296 条**（M1 117 / M2 171 / 通用 8），含 40 条人工精写 + 器件级自动扩展；全部本地毫秒级检索，无需等模型 |
| 交互板图 | 零依赖 SVG 渲染：板框、F.Cu/B.Cu 走线、过孔、焊盘、位号；缩放/平移/图层切换；点击器件高亮所在网络；课程自动镜头 + 金色指针环“点到” |
| 学习讲义 | `content/curriculum.md`（约 2.2 万字）：学习路线、M1/M2 对照、布局八原则、术语表、10 道自测题与答案 |
| 语音交互 | 浏览器支持 `webkitSpeechRecognition` 时可用中文语音命令：“下一步 / 上一步 / 讲解 U401 / 打开对比 / M2 / 暂停”；不支持则静默降级为点击+文字 |
| 自动迭代（auto-research） | 固定测试集 + 0–100 评分器 + 可回滚实验循环 + 每轮记录与 git commit；本轮从 **98.42 → 100.00**，保留 2 个实验、自动回滚 1 个无效实验 |
| SayHand 合并 | `sayhand/` 内置已验证的 WorkBuddy Responses↔Chat 流式桥 `workbuddy_bridge.py` 与本机 faster-whisper `asr_worker.py`（仅用本机 WorkBuddy/CodeBuddy `deepseek-v4.1-flash` 渠道，不调用其他模型） |

> **REVIEW ONLY 声明**：M1/M2 两块板及其评审报告是工程评审/学习快照，**严禁直接下单投板、上电或连接电机负载**。Z 轴 57HS56-3004A-123 垂直丝杆防坠安全未证实；板载 DRV8425 仅作 ≤1.11A 独立演示通道，不等同 Z 轴 3.0A 驱动。

## 三、快速开始

### 方式 A：直接打开（零安装、零服务）

双击 `web/index.html`（`web/data.js` 负责在 `file://` 下加载全部数据，无需联网、无需浏览器插件）。
建议使用 Chrome / Edge 打开以启用可选语音识别。

### 方式 B：本地静态服务

```powershell
cd boardtalk
python -X utf8 engine/serve.py 8765
# 浏览器打开 http://127.0.0.1:8765/index.html
```

### 重建数据（从源板重新解析）

```powershell
python -X utf8 engine/build_models.py    # 解析 KiCad 板文件 -> web/data/boards.json
python -X utf8 engine/build_content.py   # 生成 lessons / faq / qa / data.js / curriculum.md
```

### 命令行问答（离线毫秒级）

```powershell
python -X utf8 engine/qa.py "C201是什么" --board M1
python -X utf8 engine/qa.py "DRV8425散热怎么做" --board M2
```

## 四、至少 3 个可运行测试案例（赛事要求）

一键运行：

```powershell
cd boardtalk
python -X utf8 tests/run_tests.py
```

预期输出 3 个 PASS：

| 案例 | 命令 | 输入 | 预期结果 |
|---|---|---|---|
| 案例 1：真实板数据解析 | `python -X utf8 tests/run_tests.py`（Case 1） | `assets/boards/Gemini_M1` / `Gemini_M2` 原始 KiCad 9 工程 | 解析出 M1 143 功能器件/78 功能网络/1774 走线/376 过孔，M2 203 器件/207 位号/113 功能网络/2814 走线/605 过孔；每步课程 focus 位号与网络全部在板数据中存在；REVIEW ONLY 状态存在 |
| 案例 2：离线预生成问答 | 同上（Case 2） | 固定 10 条中文问题（C201、U401 发热、电源路径、M2 改动、布局原则…） | 每条 top1 命中预期位号/关键词，中位检索 < 50 ms，296 条问答 answer 均 ≥50 字 |
| 案例 3：固定评测 + 静态检查 | 同上（Case 3） | `autoresearch/eval.py` | 总分 **100.00 / 100**，0 个 failure；`node --check web/app.js` 通过；无外部 CDN |
| 附加：浏览器冒烟 | `D:/node.exe tests/ui_smoke.cjs`（需本机 playwright-core + Edge） | 打开 `web/index.html` | 渲染 147/207 个器件、点击器件出详情、切换 M2、进入对比模式无 JS 报错（本机实测通过） |

## 五、Auto-Research 自我迭代

采用 Karpathy `autoresearch` 方法论：**固定评测环境 + 明确评分指标 + 改代码/内容 → 实验 → 分数提高保留并 commit，否则回滚 → 下一轮**。

```powershell
python -X utf8 autoresearch/eval.py                 # 单次评分（0–100）
python -X utf8 autoresearch/run_loop.py             # 运行 experiments.json 全部实验
python -X utf8 autoresearch/run_loop.py --max-iterations 20 --interval-sec 0 --time-budget-min 0
```

- 固定测试集：`autoresearch/testset.json`（19 条真实口语问法）
- 评分器：`autoresearch/eval.py`（数据 25 / 课程 25 / FAQ 15 / 检索 15 / 前端 15 / 性能 5）
- 本轮记录：`autoresearch/results.jsonl`、`autoresearch/BEST.md`、`autoresearch/run.log`、`autoresearch/reports/eval-*.json`
- **本轮实测轨迹**：
  - baseline **98.42**（2 条口语问法漏召回：`电源怎么进来`、`一天怎么学完这两块板`）
  - round 1 `faq_power_path`：新增 M1/M2 电源链专门问答 → **99.21（+0.79）保留 + git commit**
  - round 2 `faq_study_plan`：新增“一天怎么学完 M1 和 M2”学习计划问答 → **100.00（+0.79）保留 + git commit**
  - round 3 `curriculum_note_rollback_test`：评分未提高（100.00 → 100.00）→ **自动回滚**（验证回滚机制，`autoresearch/rollback_test.py`，`restored_ok=true`）
- 继续过夜迭代：在 `autoresearch/experiments/` 新增实验脚本并在 `experiments.json` 登记（`files` 必须列出所有会改动的文件以便自动备份/回滚），然后运行 `run_loop.py --time-budget-min 480 --interval-sec 60`。也可以接入本机 WorkBuddy 桥做模型评稿，但必须遵守只用本机已授权渠道、不打印密钥。

## 六、目录结构

```
boardtalk/
├─ web/                       # 可离线打开的单页学习应用
│  ├─ index.html / app.js / style.css / data.js
│  └─ data/boards.json, lessons.json, qa.json
├─ engine/                    # 数据与离线问答
│  ├─ kicad_model.py          # KiCad 7–9 .kicad_pcb 解析（板框/封装/焊盘/走线/过孔/网络统计）
│  ├─ build_models.py         # 器件角色/连接说明、功能分区、M1 vs M2 对比
│  ├─ content_data.py         # 课程与人工精写 FAQ 源数据
│  ├─ build_content.py        # 校验引用、生成 lessons/faq/qa/data.js/curriculum.md
│  ├─ qa.py                   # 本地检索（位号 > 关键词 > 问句相似度）
│  └─ serve.py                # 零依赖本地静态服务
├─ content/                   # 生成产物：lessons.json / faq.json / curriculum.md
├─ assets/boards/             # Gemini_M1 / Gemini_M2 原始 KiCad 9 板文件（.kicad_pcb/.kicad_sch/.kicad_pro）
├─ docs/reference/            # 精选评审资料摘录：M1/M2 README、当前状态、DRV8425 手册文本
├─ sayhand/                   # 合并进来的 SayHand 语音桥与 ASR worker（WorkBuddy deepseek-v4.1-flash）
├─ autoresearch/              # 固定评测、实验与自动回滚循环、测试集、结果记录
├─ tests/                     # 3 个可运行测试案例 + 浏览器冒烟脚本
├─ docs/                      # 赛事合规清单、SayHand 合并说明、参考摘录、界面截图
└─ README.md                  # 含参赛话题 #嘉立创EDA AI生态热身赛
```

## 七、SayHand × BoardTalk 如何合并

- **BoardTalk 负责“看与讲”**：解析真实板文件→矢量板图→课程镜头/指针环→预生成问答；所有内容离线本地化，回答不依赖实时模型。
- **SayHand 负责“语音与快交互”**：SayHand 的屏幕指针/语音交互经验被保留在 `web/app.js` 的语音命令 + 指针环；同时把已验证的 `workbuddy_bridge.py`（Responses↔Chat 流式桥）与 `asr_worker.py`（本机 faster-whisper large-v3 CUDA）放进 `sayhand/`，后续可用“按 F8/直接说话 → 本机转写 → 本地问答/指向器件”的统一管线。
- 合并原则：**同一个仓库、同一套数据、同一个入口**；只使用本机 WorkBuddy/CodeBuddy 已授权的 `deepseek-v4.1-flash` 渠道，不调用 GPT/Claude/Kimi，不新增付费 API，不打印密钥。详细说明见 `docs/SayHand合并说明.md`。

## 八、赛事合规与当前状态（诚实声明）

- 已满足/已具备：公开 GitHub 仓库 <https://github.com/mjandgeo/BoardTalk-SayHand>、中文 README、参赛话题 `#嘉立创EDA AI生态热身赛`、至少 3 个可运行测试案例、连续真实 commit 记录（已导入 5 个提交，auto-research 保留实验逐轮 commit）、真实板文件证据链、演示截图。
- 尚未完成（不虚构）：**报名立项**需本人嘉立创账号操作；**项目演示视频**尚未录制；**模型兼容性**目前仅实测 WorkBuddy/CodeBuddy 渠道的 DeepSeek V4.1 Flash（离线问答本身不依赖模型，后续可加多模型接入验证以争取兼容性加分）；M1/M2 是 REVIEW ONLY 学习样本，不可投板送电；真人对麦克风语音交互待实测。
- 下一步路线：
  1. 用本人账号完成赛事报名立项并把本仓库设为 GitHub 公开；
  2. 录制 2–3 分钟演示视频（打开网页 → 播放课程 → 点器件 → 问 3 个问题 → 看 auto-research 记录）；
  3. 增加更多真实板工程（自选 .eprj3/.kicad_pcb），验证解析器通用性；
  4. 接入更多模型厂商做“同测试集”验证（工具赛道/Agent 赛道兼容性加分）；
  5. 把 `sayhand/` 桥做成 BoardTalk 的“现场问答增强”，但仍以预生成毫秒响应为主。

## 九、来源与致谢

- 原始 SayHand：<https://github.com/Lenfaa/SayHand>（MIT）；其 `live="deepseek"` 常开麦思路与 `workbuddy_bridge.py`/`asr_worker.py` 由本仓库前序集成工作延续。
- 原 BoardTalk 实验与 M1/M2 工程评审资料：本机 `BoardTalk-Lab` 与 `D:/GPT 电机驱动/Review1226`（M1/M2 报告、DRV8425 手册摘录）；本仓库保留了原始资料副本供复核。
- 比赛页面与 FAQ：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem>、<https://oshwhub.com/article/article_lmhssouw>。

## 十、许可证

本项目新增代码与内容以 MIT License 开源（见 `LICENSE`）；引用的 SayHand、评审报告与原始板工程归各自作者所有，仅供学习与赛事评审使用。
