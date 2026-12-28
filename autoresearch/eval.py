# -*- coding: utf-8 -*-
"""BoardTalk fixed evaluation harness (auto-research style).

Deterministic, offline, standard library only.  Grades the product 0-100 across:
  data completeness (25), lesson quality (25), FAQ quality (15),
  local retrieval accuracy (15), front-end static/JS checks (15), performance (5).

Usage:
  python autoresearch/eval.py [--root <boardtalk>] [--out report.json] [--no-node]
Prints one line: SCORE <total> | sub=<...> | failures=<n>
Also writes autoresearch/reports/eval-latest.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(HERE)


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def find_node():
    for cmd in ("node", r"D:/node.exe", r"C:/Program Files/nodejs/node.exe"):
        try:
            r = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                return cmd
        except Exception:
            pass
    return None


def evaluate(root: str, use_node=True):
    root = os.path.abspath(root)
    failures = []
    suggestions = []
    subs = {}

    # ---------------------------------------------------------------- data (25)
    boards_doc = load_json(os.path.join(root, "web", "data", "boards.json"))
    d_score = 0.0
    if boards_doc and isinstance(boards_doc.get("boards"), dict):
        d_score += 4
        boards = boards_doc["boards"]
        for bid in ("M1", "M2"):
            b = boards.get(bid)
            if not b:
                failures.append("boards missing " + bid)
                continue
            st = b.get("stats", {})
            if all(k in st for k in ("components", "functional_nets", "tracks", "vias", "track_length_mm")):
                d_score += 1
            if bid == "M1" and st.get("components", 0) >= 143 and st.get("functional_nets", 0) >= 78 and st.get("tracks", 0) >= 1700 and st.get("vias", 0) >= 370:
                d_score += 2
            elif bid == "M2" and st.get("components", 0) >= 203 and st.get("functional_nets", 0) >= 113 and st.get("tracks", 0) >= 2800 and st.get("vias", 0) >= 600:
                d_score += 2
            else:
                failures.append("%s stats below expected real-board values" % bid)
            comps = b.get("components", [])
            if comps and all(c.get("ref") and c.get("value") is not None and isinstance(c.get("x"), (int, float)) and isinstance(c.get("y"), (int, float)) and isinstance(c.get("nets"), list) and c.get("role") and len(c.get("summary", "")) >= 20 and isinstance(c.get("pads"), list) for c in comps):
                d_score += 2
            else:
                failures.append("%s component fields incomplete" % bid)
            nets = b.get("nets", [])
            if nets and all(n.get("name") and n.get("description") and n.get("category") and isinstance(n.get("pins"), list) for n in nets):
                d_score += 1.5
            else:
                failures.append("%s net fields incomplete" % bid)
            tracks = b.get("tracks", [])
            vias = b.get("vias", [])
            outline = b.get("outline", [])
            if len(tracks) >= 1000 and len(vias) >= 300 and len(outline) >= 4:
                d_score += 2
            else:
                failures.append("%s geometry missing/short" % bid)
            regs = b.get("regions", [])
            refset = {c.get("ref") for c in comps}
            if len(regs) >= 5 and all(all(r in refset for r in reg.get("refs", [])) for reg in regs):
                d_score += 1
            else:
                failures.append("%s regions invalid" % bid)
            if b.get("status") and "REVIEW ONLY" in b.get("status", "").upper():
                d_score += 0.5
        cmp = boards_doc.get("comparison", {})
        if len(cmp.get("metrics", [])) >= 5 and len(cmp.get("keyFixes", [])) >= 7:
            d_score += 1
        else:
            failures.append("comparison table incomplete")
    else:
        failures.append("web/data/boards.json missing or invalid")
    subs["data"] = round(min(25.0, d_score), 2)

    # -------------------------------------------------------------- lessons (25)
    lessons = load_json(os.path.join(root, "web", "data", "lessons.json")) or load_json(os.path.join(root, "content", "lessons.json"))
    l_score = 0.0
    content_lessons = load_json(os.path.join(root, "content", "lessons.json"))
    if lessons and content_lessons and lessons == content_lessons:
        l_score += 1
    elif lessons and not content_lessons:
        failures.append("content/lessons.json missing")
    elif lessons and content_lessons:
        failures.append("content/lessons.json differs from web/data/lessons.json")
    boards = (boards_doc or {}).get("boards", {})
    if lessons and isinstance(lessons.get("boards"), dict):
        all_text = []
        for bid in ("M1", "M2"):
            lb = lessons["boards"].get(bid)
            if not lb:
                failures.append("lessons missing " + bid)
                continue
            steps = lb.get("steps", [])
            if len(steps) >= 10:
                l_score += 2
            else:
                failures.append("%s lessons steps < 10" % bid)
            refset = {c["ref"] for c in boards.get(bid, {}).get("components", [])}
            netnames = {n["name"] for n in boards.get(bid, {}).get("nets", [])} | {n["short"] for n in boards.get(bid, {}).get("nets", [])}
            ok_steps = 0; ok_lens = 0; quiz_ok = 0; quizzes = 0
            for st in steps:
                f = st.get("focus", {})
                refs = f.get("refs", [])
                nets = f.get("nets", [])
                if st.get("title") and st.get("narration") and st.get("analogy") and refs and all(r in refset for r in refs) and all(n in netnames for n in nets):
                    ok_steps += 1
                if 80 <= len(st.get("narration", "")) <= 460:
                    ok_lens += 1
                if st.get("quiz"):
                    quizzes += 1
                    q = st["quiz"]
                    if q.get("question") and isinstance(q.get("options"), list) and len(q["options"]) >= 3 and isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(q["options"]) and q.get("explain"):
                        quiz_ok += 1
                all_text.append(st.get("title", "") + st.get("narration", "") + (st.get("analogy") or "") + "".join(st.get("concepts", [])))
            if steps and ok_steps == len(steps):
                l_score += 3
            else:
                failures.append("%s has invalid focus steps %d/%d" % (bid, len(steps) - ok_steps, len(steps)))
            if steps and ok_lens >= max(1, int(len(steps) * 0.9)):
                l_score += 1.5
            else:
                failures.append("%s narration length out of range for many steps" % bid)
            if quizzes >= 5 and quiz_ok == quizzes:
                l_score += 2
            else:
                failures.append("%s quizzes insufficient/invalid (%d/%d)" % (bid, quiz_ok, quizzes))
        cs = lessons.get("compareSteps", [])
        if len(cs) >= 3 and all(c.get("narration") and c.get("refs") for c in cs):
            l_score += 2
        else:
            failures.append("compareSteps incomplete")
        all_text_s = "".join(all_text)
        themes = {"电源与保护": ["电源", "保险", "TVS", "防反接"], "MCU 最小系统": ["MCU", "晶振", "复位", "去耦"], "DRV8425 驱动": ["DRV8425", "H 桥", "散热"], "通信": ["RS-485", "串口屏", "485"], "布局与回流": ["布局", "回流", "地平面", "热过孔"], "隔离与安全": ["隔离", "REVIEW", "急停", "防坠"]}
        for name, kws in themes.items():
            if any(k in all_text_s for k in kws):
                l_score += 1.0
            else:
                failures.append("lesson theme missing: " + name)
    else:
        failures.append("lessons data missing")
    subs["lessons"] = round(min(25.0, l_score), 2)

    # ------------------------------------------------------------------ faq (15)
    qa = load_json(os.path.join(root, "web", "data", "qa.json")) or load_json(os.path.join(root, "content", "faq.json"))
    content_faq = load_json(os.path.join(root, "content", "faq.json"))
    q_score = 0.0
    if qa and content_faq and qa.get("entries") == content_faq.get("entries"):
        q_score += 1
    elif qa and content_faq:
        failures.append("content/faq.json differs from web/data/qa.json")
    if qa and isinstance(qa.get("entries"), list):
        ents = qa["entries"]
        by_board = {b: [e for e in ents if e.get("board") == b] for b in ("M1", "M2", "BOTH")}
        if len(ents) >= 40 and len(by_board["M1"]) >= 20 and len(by_board["M2"]) >= 20:
            q_score += 4
        else:
            failures.append("FAQ total/per-board counts below target (%d, M1=%d, M2=%d)" % (len(ents), len(by_board["M1"]), len(by_board["M2"])))
        bad = 0
        for e in ents:
            refs = e.get("refs", [])
            if not (e.get("question") and e.get("answer") and len(e.get("answer", "")) >= 50 and isinstance(refs, list) and refs and isinstance(e.get("keywords"), list) and len(e.get("keywords", [])) >= 2):
                bad += 1
        if bad == 0:
            q_score += 5
        else:
            failures.append("FAQ entries with missing fields/short answer/bad keywords: %d" % bad)
            q_score += max(0, 5 - bad * 0.2)
        bad_refs = 0
        for e in ents:
            bid = e.get("board")
            refs = e.get("refs", [])
            for r in refs:
                if bid == "BOTH":
                    if r not in {c["ref"] for c in boards.get("M1", {}).get("components", [])} | {c["ref"] for c in boards.get("M2", {}).get("components", [])}:
                        bad_refs += 1
                else:
                    if r not in {c["ref"] for c in boards.get(bid, {}).get("components", [])}:
                        bad_refs += 1
        if bad_refs == 0:
            q_score += 3
        else:
            failures.append("FAQ invalid refs: %d" % bad_refs)
        curated = {b: len([e for e in by_board[b] if e.get("source") == "curated"]) for b in ("M1", "M2", "BOTH")}
        if curated["M1"] >= 15 and curated["M2"] >= 15 and curated["BOTH"] >= 5:
            q_score += 2
        else:
            failures.append("curated FAQ counts low: %s" % curated)
    else:
        failures.append("qa data missing")
    subs["faq"] = round(min(15.0, q_score), 2)

    # ---------------------------------------------------------- retrieval (15)
    r_score = 0.0
    testset_path = os.path.join(root, "autoresearch", "testset.json")
    testset = load_json(testset_path)
    if not testset and qa:
        testset = {"queries": [{"q": "C201是什么", "expect_refs": ["C201"]}, {"q": "U401为什么会热", "expect_refs": ["U401"]}]}
    ret_details = []
    if qa and testset:
        bot = None
        try:
            sys.path.insert(0, os.path.join(root, "engine"))
            from qa import QABot  # type: ignore
            bot = QABot(os.path.join(root, "web", "data", "qa.json") if os.path.exists(os.path.join(root, "web", "data", "qa.json")) else os.path.join(root, "content", "faq.json"))
        except Exception as e:
            failures.append("qa.py import failed: %s" % e)
        if bot:
            passed = 0
            times = []
            queries = testset.get("queries", [])
            for item in queries:
                q = item["q"]
                b = item.get("board")
                t0 = time.perf_counter()
                hits = bot.search(q, board=b, top=3)
                times.append((time.perf_counter() - t0) * 1000)
                if not hits and b:
                    hits = bot.search(q, board=None, top=3)
                top = hits[0] if hits else None
                ok = False
                if top:
                    blob = (top.get("question", "") + " " + top.get("answer", "") + " " + " ".join(top.get("keywords", []))).lower()
                    refs = {r.upper() for r in top.get("refs", [])}
                    exp_refs = [r.upper() for r in item.get("expect_refs", [])]
                    exp_words = item.get("expect_words", [])
                    ref_ok = bool(exp_refs) and any(r in refs for r in exp_refs)
                    word_ok = any(w.lower() in blob for w in exp_words)
                    any_ok = any(w.lower() in blob for w in item.get("expect_any", []))
                    if exp_refs and exp_words:
                        ok = ref_ok and word_ok
                    elif exp_refs:
                        ok = ref_ok
                    elif exp_words or any_ok:
                        ok = word_ok or any_ok
                    else:
                        ok = bool(hits)
                if ok:
                    passed += 1
                ret_details.append({"q": q, "board": b, "ok": ok, "top": (top or {}).get("question"), "top_board": (top or {}).get("board"), "refs": (top or {}).get("refs"), "ms": round(times[-1], 2)})
            n = max(1, len(queries))
            r_score = 15.0 * passed / n
            if passed < n:
                miss = [d["q"] for d in ret_details if not d["ok"]]
                failures.append("retrieval misses (%d/%d): %s" % (n - passed, n, ", ".join(miss)))
    subs["retrieval"] = round(min(15.0, r_score), 2)

    # ----------------------------------------------------------------- ui (15)
    ui_score = 0.0
    html = ""; js = ""; css = ""
    for name in ("index.html", "app.js", "style.css"):
        p = os.path.join(root, "web", name)
        if os.path.exists(p):
            ui_score += 1.0
    try:
        html = open(os.path.join(root, "web", "index.html"), encoding="utf-8").read()
        js = open(os.path.join(root, "web", "app.js"), encoding="utf-8").read()
        css = open(os.path.join(root, "web", "style.css"), encoding="utf-8").read()
    except Exception:
        pass
    checks = [
        ("data.js + data loaded", os.path.exists(os.path.join(root, "web", "data.js")) and ("data.js" in html)),
        ("SVG board rendering", "createElementNS" in js and "tracks-f" in js),
        ("click to inspect component", "selectComponent" in js and "pointerenter" in js),
        ("zoom & pan", "wheel" in js and "pointermove" in js),
        ("lesson walkthrough with quiz", "loadLessonStep" in js and "quiz-option" in js),
        ("compare mode", "enterCompare" in js and "keyFixes" in js),
        ("local QA in JS", "searchQA" in js and "qa-send" in html),
        ("voice command", "webkitSpeechRecognition" in js and "handleVoiceCommand" in js),
        ("pointer ring", "pointer-layer" in js and "ring1" in js),
        ("no external CDN", not re.search(r'(?:src|href)\s*=\s*["\']https?://', html, re.I) and "@import" not in css),
    ]
    for name, ok in checks:
        if ok:
            ui_score += 1.0
        else:
            failures.append("UI check failed: " + name)
    if use_node:
        node = find_node()
        if node:
            r = subprocess.run([node, "--check", os.path.join(root, "web", "app.js")], capture_output=True, text=True)
            if r.returncode == 0:
                ui_score += 2.0
            else:
                failures.append("node --check app.js failed: " + (r.stderr or "")[:160])
    else:
        ui_score += 1.0
    subs["ui"] = round(min(15.0, ui_score), 2)

    # -------------------------------------------------------------- perf (5)
    p_score = 0.0
    if ret_details:
        med = sorted(d["ms"] for d in ret_details)[len(ret_details) // 2]
        if med < 50:
            p_score += 2.5
        elif med < 200:
            p_score += 1.5
        else:
            failures.append("local QA median %.1f ms too slow" % med)
    else:
        p_score += 1.0
    sizes = []
    for rel in ("web/data/boards.json", "web/data.js", "web/data/qa.json"):
        pth = os.path.join(root, rel)
        if os.path.exists(pth):
            sizes.append(os.path.getsize(pth))
    if sizes and max(sizes) < 4_000_000:
        p_score += 2.5
    else:
        failures.append("data size too large or missing")
    subs["perf"] = round(min(5.0, p_score), 2)

    total = round(sum(subs.values()), 2)
    report = {
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "root": root,
        "total_score": total,
        "subscores": subs,
        "failures": failures,
        "suggestions": suggestions,
        "retrieval": ret_details,
    }
    for f in failures:
        suggestions.append("fix: " + f)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--out", default=os.path.join(DEFAULT_ROOT, "autoresearch", "reports", "eval-latest.json"))
    ap.add_argument("--no-node", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rep = evaluate(args.root, use_node=not args.no_node)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print("SCORE %.2f | data=%s lessons=%s faq=%s retrieval=%s ui=%s perf=%s | failures=%d" % (
            rep["total_score"], rep["subscores"]["data"], rep["subscores"]["lessons"], rep["subscores"]["faq"],
            rep["subscores"]["retrieval"], rep["subscores"]["ui"], rep["subscores"]["perf"], len(rep["failures"])))
        for x in rep["failures"]:
            print("  FAIL:", x)


if __name__ == "__main__":
    main()
