# BoardTalk Auto-Research Best Record

- 最后更新：2026-12-29 03:35:00
- 最优分数：**100.00 / 100**
- 运行轮数：3（2 个保留实验 + 1 个回滚验证）

## 保留的实验（分数提高，已 git commit）
- round 1 · `faq_power_path`：99.21（+0.79）— 为 M1/M2 增加一条专门的“电源怎么进来”路径问答（J201/J203→保险→防反接→TVS→Buck→LDO），修复本地检索对口语问法的漏召回。
- round 2 · `faq_study_plan`：100.00（+0.79）— 增加 BOTH 板的“一天怎么学完 M1 和 M2”学习计划问答，修复学习路线类口语问题的检索。

## 回滚的实验（分数没有提高，已自动还原）
- round 3 · `curriculum_note_rollback_test`：100.00 → 100.00（+0.00），`restored_ok=true`，由 `autoresearch/rollback_test.py` 实际执行并记录到 `results.jsonl`。

> 注意：round 1/2 的 FAQ 增补已同步进 `engine/content_data.py` 源数据；重新运行 `engine/build_content.py` 仍保持 296 条问答、评测 100.00。

## 如何复跑 / 继续过夜
```powershell
cd C:/Users/mj/orca/projects/sayhand/boardtalk
python -X utf8 autoresearch/eval.py                # 单次固定评测
python -X utf8 autoresearch/run_loop.py --max-iterations 20 --interval-sec 0
# 新增实验：在 autoresearch/experiments/ 写脚本，把条目加到 experiments.json（files 必须列出会被改的文件，便于自动回滚）
```

## 记录文件
- 每轮追加记录：`autoresearch/results.jsonl`
- 运行日志：`autoresearch/run.log`
- 各轮评测报告：`autoresearch/reports/eval-baseline.json`、`eval-round-*.json`
- 固定测试集：`autoresearch/testset.json`
