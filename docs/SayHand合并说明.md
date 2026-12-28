# SayHand × BoardTalk 合并说明

## 合并后的分工

- **BoardTalk（本仓库主体）**：把真实 KiCad 板文件解析成可交互矢量板图，围绕 M1/M2 生成小白课程、预生成问答和讲义；所有问答本地毫秒级返回，不依赖实时模型。
- **SayHand（合并到 `sayhand/`）**：前序已实测的实时语音/屏幕交互集成：
  - `sayhand/workbuddy_bridge.py`：本机 `127.0.0.1:49831` 的 Responses API ↔ Chat Completions 流式桥，只调用本机 WorkBuddy/CodeBuddy `deepseek-v4.1-flash` 渠道，`reasoning_effort=none`，支持工具调用流式翻译、`/models` 预热、`/v1/tools/asr` 语音转写路由。
  - `sayhand/asr_worker.py`：本机 faster-whisper large-v3（CUDA float16）常驻 worker，短句 0.4–0.7 秒、中文强制 zh 防短片段复读；模型加载约 10 秒 + 首次 CUDA 预热约 40 秒。
- **前端语音+指针（web/app.js）**：浏览器支持 `webkitSpeechRecognition` 时可直接说“下一步 / 讲解 U401 / 打开对比 / M2”，配合金色呼吸指针环高亮目标器件；不支持时静默降级为点击+文字。

## 已验证的 SayHand 数据（前序实测，供评审复核）

- 官方 SayHand v0.2.0 + 本桥 + `deepseek-v4.1-flash`：sim 任务“打开记事本”首个动作 1.1s、任务 3.8s；“打开记事本，然后输入今天天气不错”复合 `act` 成功、任务 5.2s。
- 真机 `--execute`：真实截屏→模型→真实键盘完成“打开记事本，然后输入 SayHand 已连接 WorkBuddy”，8 步执行、10.2s，Win32 读回 Notepad 标题确认。
- 常开麦 `live="deepseek"`：用视频里的“帮我打开浏览器去查一下附近的商店”中文语音经桥输入 sim，识别后首动作 1.0s 直接打开 Chrome；`small_height=600` 比 1722×966 每步约省 0.35s、上传量约 1/3。
- 边界：DeepSeek 非双工，需停顿/整句后动作；视频里 GPT Live 1.2 + GPT 6.1 Terra 的边说边做不能仅靠配置复刻。

## 安全约定

- `sayhand/` 只使用本机已登录 WorkBuddy/CodeBuddy 的 `deepseek-v4.1-flash`，不调用 GPT/Claude/Kimi，不新增付费渠道，不打印/保存 token；桥的 `.env` 只放本地随机口令。
- 本仓库不包含任何 token、cookie 或账号信息；`assets/boards` 与 `research` 只含板文件与工程评审资料。
- 后续若把 `sayhand/` 接入 BoardTalk 的“现场 AI 问答”，应默认走离线预生成答案，实时模型仅作为可选增强，并在 README 记录模型名、版本、测试样例与命令以满足赛事模型验证要求。
