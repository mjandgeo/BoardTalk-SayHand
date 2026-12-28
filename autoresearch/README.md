# BoardTalk Auto-Research Harness

Karpathy/autoresearch 风格：给一个可修改的程序（BoardTalk 网页与数据）、一套固定的测试环境（`eval.py` + `testset.json`）和一个明确的评价指标（0–100 分），然后自动“提议→修改→实验→打分→保留/回滚→下一轮”。

## 文件

- `eval.py`：固定评分器。分项：数据完整性 25 / 课程质量 25 / FAQ 质量 15 / 本地检索 15 / 前端静态与 JS 检查 15 / 性能 5。输出 `reports/eval-latest.json` 与一行 `SCORE ...`。
- `testset.json`：19 条中文口语检索测试（含位号、原理、布局、对比、学习路线）。
- `experiments.json`：实验队列，每个实验声明 `name`、`description`、`files`（需要备份/回滚的文件）与 `apply`（运行脚本）。
- `experiments/*.py`：具体实验脚本（幂等，可重复运行）。
- `run_loop.py`：自动循环：备份 → 执行 apply → 评分 → 提高则保留并 `git commit`，不提高则恢复备份；写入 `results.jsonl`、`run.log`、`BEST.md`。
- `results.jsonl` / `BEST.md` / `run.log` / `reports/`：真实运行记录。

## 运行

```powershell
cd boardtalk
python -X utf8 autoresearch/eval.py
python -X utf8 autoresearch/run_loop.py --max-iterations 20 --interval-sec 0 --time-budget-min 0
```

继续过夜跑：

```powershell
python -X utf8 autoresearch/run_loop.py --max-iterations 100 --interval-sec 60 --time-budget-min 480
```

（当前实验队列用完后会正常退出；要持续迭代，就在 `experiments/` 写新的实验并在 `experiments.json` 登记。）

## 如何新增一个实验

1. 在 `autoresearch/experiments/exp_xxx.py` 写幂等修改脚本（例如补充一条 FAQ / 增加课程步骤 / 改进检索）。
2. 在 `experiments.json` 加条目：
```json
{"name":"exp_xxx","description":"...","files":["content/faq.json","web/data/qa.json","web/data.js"],"apply":["python","autoresearch/experiments/exp_xxx.py"]}
```
3. 运行 `run_loop.py`。只有评分严格提高才会保留并提交，否则自动还原文件。

## 本轮真实结果

- baseline 98.42（19 条检索中 2 条口语问法漏召回）
- `faq_power_path` → 99.21 保留并 commit
- `faq_study_plan` → 100.00 保留并 commit
- `curriculum_note_rollback_test` → 分数未提高，自动回滚
