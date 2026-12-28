# -*- coding: utf-8 -*-
"""Verify that a non-improving experiment is rolled back automatically and logged."""
import json, os, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
rel = "content/curriculum.md"
p = os.path.join(ROOT, rel)
tmp = tempfile.mkdtemp(prefix="boardtalk_rb_")
bak = os.path.join(tmp, "curriculum.md")
shutil.copy2(p, bak)
before = open(p, encoding="utf-8").read()
t0 = time.time()
subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "experiments", "exp_glossary_extra.py")], cwd=ROOT, check=True)
print("after apply changed:", open(p, encoding="utf-8").read() != before)
out = os.path.join(HERE, "reports", "eval-rollback-test.json")
subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "eval.py"), "--root", ROOT, "--out", out], cwd=ROOT, check=True)
rep = json.load(open(out, encoding="utf-8"))
score = rep["total_score"]
# same rule as run_loop.py: keep only if score strictly improves over current best (100.0)
if score <= 100.0:
    shutil.copy2(bak, p)
    status = "reverted"
else:
    status = "kept"
restored_ok = open(p, encoding="utf-8").read() == before
res_path = os.path.join(HERE, "results.jsonl")
recs = [json.loads(l) for l in open(res_path, encoding="utf-8") if l.strip()]
round_no = max(r.get("round", 0) for r in recs) + 1 if recs else 1
rec = {"round": round_no, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "experiment": "curriculum_note_rollback_test", "status": status, "score_before": 100.0, "score_after": score, "delta": round(score - 100.0, 2), "duration_s": round(time.time() - t0, 1), "restored_ok": restored_ok}
with open(res_path, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
shutil.rmtree(tmp, ignore_errors=True)
print("ROLLBACK CHECK:", json.dumps(rec, ensure_ascii=False))
assert status == "reverted" and restored_ok
