# sayhand/ — 合并自 SayHand × WorkBuddy 集成的语音/转写组件

本目录从 `sayhand` 项目复制而来（原路径 `C:/Users/mj/orca/projects/sayhand/skydive-local/`），用于保留已实测的实时语音与流式模型桥能力：

- `workbuddy_bridge.py`：本机回环 Responses API 桥（端口 49831）；把 SayHand 的 `/responses` 流式/非流式请求转成 WorkBuddy 网关 `copilot.tencent.com/v2/chat/completions` 的 Chat Completions 请求（模型固定 `deepseek-v4.1-flash`），再把 `tool_calls` 流翻译回 Responses SSE 事件；含 `/models` 预热与 `/v1/tools/asr` 路由。认证从本机已登录的 CodeBuddy/WorkBuddy 认证文件读取，不保存/不打印。
- `asr_worker.py`：本机 faster-whisper large-v3 CUDA 常驻 worker，由桥按需拉起；默认 `zh` 贪心单次解码，启动预热 CUDA。

运行依赖：本机已安装的 WorkBuddy/CodeBuddy 登录状态、`asr-env` 与 `models/faster-whisper-large-v3`（路径由 `SAYHAND_ASR_BASE` 可覆盖）。完整启动脚本与成品在 `C:/Users/mj/Downloads/SayHand-0.2.0/sayhand-0.2.0-windows-x64/`。

在 BoardTalk 中的使用定位：当前 `web/app.js` 使用浏览器内置 `webkitSpeechRecognition` 实现中文语音命令；后续可在这里加一层“音频 → `asr_worker.py` → 本地 QA/指向”的本机语音管线，不需要新增付费服务。
