# -*- coding: utf-8 -*-
"""Auto-research loop for BoardTalk (Karpathy/autoresearch style, offline).

read current program -> propose/apply change -> run fixed eval -> keep & git commit if score improves,
else revert -> log -> next round.

Usage:
  python autoresearch/run_loop.py [--root .] [--max-iterations 20] [--interval-sec 0]
                                   [--time-budget-min 0] [--no-git] [--stop-at 100]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(HERE)


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log_line(root, msg):
    line = "[%s] %s" % (now(), msg)
    print(line, flush=True)
    try:
        os.makedirs(os.path.join(root, "autoresearch"), exist_ok=True)
        with open(os.path.join(root, "autoresearch", "run.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def run_eval(root, out_path):
    eval_py = os.path.join(root, "autoresearch", "eval.py")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, "-X", "utf8", eval_py, "--root", root, "--out", out_path],
                       cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)
    try:
        rep = json.load(open(out_path, encoding="utf-8"))
        return rep, r.stdout, r.returncode
    except Exception:
        return {"total_score": 0.0, "failures": ["eval did not produce report: " + (r.stdout + r.stderr)[:300]], "subscores": {}}, r.stdout, r.returncode


def backup_files(root, files, tmp):
    saved = {}
    for rel in files:
        src = os.path.join(root, rel)
        if os.path.exists(src):
            dst = os.path.join(tmp, rel.replace("/", "__").replace("\\", "__"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            saved[rel] = True
        else:
            saved[rel] = False
    return saved


def restore_files(root, files, saved, tmp):
    for rel in files:
        src = os.path.join(tmp, rel.replace("/", "__").replace("\\", "__"))
        dst = os.path.join(root, rel)
        if saved.get(rel):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        elif os.path.exists(dst):
            try:
                os.remove(dst)
            except Exception:
                pass


def git_commit(root, message):
    try:
        inside = subprocess.run(["git", "-C", root, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
        if inside.returncode != 0:
            return "no-git-repo"
        subprocess.run(["git", "-C", root, "add", "-A"], capture_output=True, text=True, timeout=60)
        r = subprocess.run(["git", "-C", root, "commit", "-m", message], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if r.returncode == 0:
            return "committed"
        out = (r.stdout + r.stderr).strip()
        if "nothing to commit" in out.lower():
            return "nothing-to-commit"
        return "commit-failed: " + out[:160]
    except Exception as e:
        return "commit-error: %s" % e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--experiments", default=None)
    ap.add_argument("--max-iterations", type=int, default=20)
    ap.add_argument("--interval-sec", type=float, default=0.0)
    ap.add_argument("--time-budget-min", type=float, default=0.0)
    ap.add_argument("--stop-at", type=float, default=100.0)
    ap.add_argument("--no-git", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    exp_path = args.experiments or os.path.join(root, "autoresearch", "experiments.json")
    exp_doc = json.load(open(exp_path, encoding="utf-8"))
    experiments = exp_doc.get("experiments", [])
    reports_dir = os.path.join(root, "autoresearch", "reports")
    os.makedirs(reports_dir, exist_ok=True)
    results_path = os.path.join(root, "autoresearch", "results.jsonl")
    t_start = time.time()
    budget_s = args.time_budget_min * 60 if args.time_budget_min > 0 else 1e12

    # baseline
    baseline_path = os.path.join(reports_dir, "eval-baseline.json")
    log_line(root, "baseline eval ...")
    rep, stdout, rc = run_eval(root, baseline_path)
    best_score = rep.get("total_score", 0.0)
    log_line(root, "baseline SCORE %.2f | %s" % (best_score, "; ".join(rep.get("failures", []))[:200]))
    with open(results_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"round": 0, "time": now(), "experiment": "baseline", "status": "baseline", "score_before": best_score, "score_after": best_score, "delta": 0.0, "failures": rep.get("failures", [])}, ensure_ascii=False) + "\n")

    done_once = set()
    kept = []
    reverted = []
    failed = []
    round_no = 0
    rounds_run = 0
    idx = 0
    while rounds_run < args.max_iterations and (time.time() - t_start) < budget_s:
        if args.stop_at and best_score >= args.stop_at:
            log_line(root, "reached stop-at score %.2f; stop." % best_score)
            break
        # next experiment not yet applied (kept or permanently reverted); allow cycling only if none left
        exp = None
        while idx < len(experiments):
            cand = experiments[idx]
            idx += 1
            if cand["name"] not in done_once:
                exp = cand
                break
        if exp is None:
            log_line(root, "all experiments exhausted; stop.")
            break
        round_no += 1
        rounds_run += 1
        t0 = time.time()
        name = exp["name"]
        files = exp.get("files", [])
        tmp = tempfile.mkdtemp(prefix="boardtalk_ar_")
        saved = backup_files(root, files, tmp)
        log_line(root, "round %d: applying experiment %s (%s)" % (round_no, name, exp.get("description", "")[:100]))
        cmd = exp.get("apply", [])
        if cmd and cmd[0] in ("python", "python3"):
            cmd = [sys.executable, "-X", "utf8"] + cmd[1:]
        try:
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
            apply_ok = (p.returncode == 0)
            apply_out = (p.stdout + p.stderr).strip()[:300]
        except Exception as e:
            apply_ok = False
            apply_out = "apply exception: %s" % e
        if not apply_ok:
            restore_files(root, files, saved, tmp)
            shutil.rmtree(tmp, ignore_errors=True)
            failed.append(name)
            done_once.add(name)
            rec = {"round": round_no, "time": now(), "experiment": name, "status": "failed", "score_before": best_score, "score_after": best_score, "delta": 0.0, "apply_output": apply_out}
            with open(results_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            log_line(root, "round %d: apply FAILED (%s); files restored" % (round_no, apply_out[:160]))
            continue
        out_path = os.path.join(reports_dir, "eval-round-%d.json" % round_no)
        rep, stdout, rc = run_eval(root, out_path)
        new_score = rep.get("total_score", 0.0)
        delta = round(new_score - best_score, 2)
        dur = round(time.time() - t0, 1)
        if new_score > best_score + 1e-9:
            best_score = new_score
            kept.append({"name": name, "score": new_score, "delta": delta, "round": round_no, "description": exp.get("description", "")})
            status = "kept"
            commit_msg = "autoresearch: %s score=%.2f (+%.2f)" % (name, new_score, delta)
            git_res = "skipped" if args.no_git else git_commit(root, commit_msg)
            log_line(root, "round %d: KEPT %s score %.2f -> %.2f (%+.2f) git=%s" % (round_no, name, new_score - delta, new_score, delta, git_res))
            rec = {"round": round_no, "time": now(), "experiment": name, "status": status, "score_before": round(best_score - delta, 2), "score_after": new_score, "delta": delta, "duration_s": dur, "git": git_res, "failures": rep.get("failures", [])}
        else:
            restore_files(root, files, saved, tmp)
            reverted.append({"name": name, "score": new_score, "delta": delta, "round": round_no})
            log_line(root, "round %d: REVERTED %s score %.2f -> %.2f (%+.2f); files restored" % (round_no, name, best_score, new_score, delta))
            rec = {"round": round_no, "time": now(), "experiment": name, "status": "reverted", "score_before": best_score, "score_after": new_score, "delta": delta, "duration_s": dur, "failures": rep.get("failures", [])}
        with open(results_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        done_once.add(name)
        shutil.rmtree(tmp, ignore_errors=True)
        if args.interval_sec > 0 and (time.time() - t_start) < budget_s:
            time.sleep(args.interval_sec)

    # BEST.md
    best_md = os.path.join(root, "autoresearch", "BEST.md")
    lines = ["# BoardTalk Auto-Research Best Record", "", "- 最后更新：%s" % now(), "- 最优分数：**%.2f / 100**" % best_score, "- 运行轮数：%d（实际实验 %d）" % (round_no, round_no), ""]
    lines.append("## 保留的实验（分数提高，已 git commit）")
    if kept:
        for k in kept:
            lines.append("- round %d · `%s`：%.2f（+%.2f）— %s" % (k["round"], k["name"], k["score"], k["delta"], k["description"]))
    else:
        lines.append("- （无）")
    lines.append("")
    lines.append("## 回滚的实验（分数没有提高，已自动还原）")
    if reverted:
        for k in reverted:
            lines.append("- round %d · `%s`：%.2f（%+.2f）" % (k["round"], k["name"], k["score"], k["delta"]))
    else:
        lines.append("- （无）")
    lines.append("")
    lines.append("## 如何复跑 / 继续过夜")
    lines.append("```powershell")
    lines.append("cd C:/Users/mj/orca/projects/sayhand/boardtalk")
    lines.append("python -X utf8 autoresearch/eval.py                # 单次固定评测")
    lines.append("python -X utf8 autoresearch/run_loop.py --max-iterations 20 --interval-sec 0")
    lines.append("# 新增实验：在 autoresearch/experiments/ 写脚本，把条目加到 experiments.json（files 必须列出会被改的文件，便于自动回滚）")
    lines.append("```")
    lines.append("")
    lines.append("## 记录文件")
    lines.append("- 每轮追加记录：`autoresearch/results.jsonl`")
    lines.append("- 运行日志：`autoresearch/run.log`")
    lines.append("- 各轮评测报告：`autoresearch/reports/eval-baseline.json`、`eval-round-*.json`")
    lines.append("- 固定测试集：`autoresearch/testset.json`")
    with open(best_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    log_line(root, "done: best=%.2f kept=%d reverted=%d failed=%d rounds=%d" % (best_score, len(kept), len(reverted), len(failed), round_no))
    return 0


if __name__ == "__main__":
    sys.exit(main())
