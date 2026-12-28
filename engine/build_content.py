# -*- coding: utf-8 -*-
"""Generate lessons.json, faq.json, qa.json, data.js and curriculum.md from curated content + board data."""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import content_data as cd

BOARDS_JSON = os.path.join(ROOT, "web", "data", "boards.json")


def bbox_of_refs(board, refs, pad=6.0, max_pad=10.0):
    by = {c["ref"]: c for c in board["components"]}
    pts = [(by[r]["x"], by[r]["y"]) for r in refs if r in by]
    if not pts:
        return None
    x1 = min(p[0] for p in pts) - pad
    y1 = min(p[1] for p in pts) - pad
    x2 = max(p[0] for p in pts) + pad
    y2 = max(p[1] for p in pts) + pad
    min_w, min_h = 28.0, 20.0
    if x2 - x1 < min_w:
        cx = (x1 + x2) / 2
        x1, x2 = cx - min_w / 2, cx + min_w / 2
    if y2 - y1 < min_h:
        cy = (y1 + y2) / 2
        y1, y2 = cy - min_h / 2, cy + min_h / 2
    b = board["bounds"]
    return [round(max(b[0], x1), 1), round(max(b[1], y1), 1), round(min(b[2], x2), 1), round(min(b[3], y2), 1)]


def expand_focus(board, focus):
    refs = focus.get("refs", [])
    nets = focus.get("nets", [])
    valid_refs = [r for r in refs if r in {c["ref"] for c in board["components"]}]
    netnames = {n["name"] for n in board["nets"]} | {n["short"] for n in board["nets"]}
    valid_nets = []
    short_to_full = {n["short"]: n["name"] for n in board["nets"]}
    for n in nets:
        if n in netnames:
            full = n if n in {x["name"] for x in board["nets"]} else short_to_full.get(n)
            if full and full not in valid_nets:
                valid_nets.append(full)
    out = {"refs": valid_refs, "nets": valid_nets}
    rid = focus.get("region_id")
    if rid == "__whole__":
        b = board["bounds"]
        out["region"] = [b[0], b[1], round(b[2] - b[0], 1), round(b[3] - b[1], 1)]
    elif rid:
        reg = next((r for r in board["regions"] if r["id"] == rid), None)
        if reg:
            out["region"] = [reg["x"], reg["y"], reg["w"], reg["h"]]
    elif focus.get("region"):
        out["region"] = focus["region"]
    elif valid_refs:
        out["region"] = bbox_of_refs(board, valid_refs)
    return out


def build_lessons(root):
    boards = root["boards"]
    errors = []
    out_boards = {}
    for bid in ("M1", "M2"):
        src = cd.LESSONS[bid]
        board = boards[bid]
        steps = []
        for i, st in enumerate(src["steps"], 1):
            raw_focus = st.get("focus", {})
            focus = expand_focus(board, raw_focus)
            missing_refs = [r for r in raw_focus.get("refs", []) if r not in focus["refs"]]
            missing_nets = [n for n in raw_focus.get("nets", []) if n not in focus["nets"] and n not in {x["short"] for x in board["nets"]}]
            if missing_refs:
                errors.append("%s %s missing refs: %s" % (bid, st["id"], missing_refs))
            if missing_nets:
                errors.append("%s %s missing nets: %s" % (bid, st["id"], missing_nets))
            if not focus["refs"]:
                errors.append("%s %s has no valid focus refs" % (bid, st["id"]))
            # auto camera from focus region/refs
            cam = st.get("camera")
            if not cam and focus.get("region"):
                rx, ry, rw, rh = focus["region"]
                b = board["bounds"]
                # add 12% breathing room
                padx, pady = rw * 0.12, rh * 0.12
                cam = {"x": round(max(b[0], rx - padx), 1), "y": round(max(b[1], ry - pady), 1), "w": round(rw + 2 * padx, 1), "h": round(rh + 2 * pady, 1)}
            step = {
                "id": st["id"], "index": i, "title": st["title"],
                "narration": st["narration"], "analogy": st["analogy"],
                "focus": focus, "concepts": st.get("concepts", []),
            }
            if cam:
                step["camera"] = cam
            if st.get("quiz"):
                q = st["quiz"]
                if not (0 <= q.get("answer", -1) < len(q.get("options", []))):
                    errors.append("%s %s bad quiz answer" % (bid, st["id"]))
                step["quiz"] = q
            steps.append(step)
        out_boards[bid] = {"title": src["title"], "intro": src["intro"], "steps": steps, "totalSteps": len(steps),
                           "quizCount": sum(1 for s in steps if s.get("quiz"))}
    compare = []
    for i, c in enumerate(cd.COMPARE_STEPS, 1):
        # refs valid on either board; keep union check
        all_refs = {c2["ref"] for c2 in boards["M1"]["components"]} | {c2["ref"] for c2 in boards["M2"]["components"]}
        valid = [r for r in c["refs"] if r in all_refs]
        compare.append({"id": c["id"], "index": i, "title": c["title"], "narration": c["narration"], "refs": valid,
                        "M1Refs": [r for r in valid if any(x["ref"] == r for x in boards["M1"]["components"])],
                        "M2Refs": [r for r in valid if any(x["ref"] == r for x in boards["M2"]["components"])]})
    return {"boards": out_boards, "compareSteps": compare, "generatedBy": "engine/build_content.py"}, errors


def build_faq(boards):
    entries = []
    errors = []
    refsets = {bid: {c["ref"] for c in boards[bid]["components"]} for bid in boards}
    netsets = {bid: {n["name"] for n in boards[bid]["nets"]} | {n["short"] for n in boards[bid]["nets"]} for bid in boards}
    for bid in ("M1", "M2", "BOTH"):
        for (eid, q, a, refs, nets, kws, cat) in cd.FAQ_SEED.get(bid, []):
            check_refs = []
            for r in refs:
                if bid == "BOTH":
                    if r in refsets["M1"] or r in refsets["M2"]:
                        check_refs.append(r)
                elif r in refsets[bid]:
                    check_refs.append(r)
                else:
                    errors.append("FAQ %s invalid ref %s" % (eid, r))
            check_nets = []
            for n in nets:
                if bid == "BOTH":
                    if n in netsets["M1"] or n in netsets["M2"]:
                        check_nets.append(n)
                elif n in netsets[bid]:
                    check_nets.append(n)
                else:
                    errors.append("FAQ %s invalid net %s" % (eid, n))
            kws2 = list(dict.fromkeys([str(k) for k in kws if str(k).strip()]))
            if len(kws2) < 2:
                kws2 += [str(k) for k in check_refs[:2] if str(k) not in kws2]
            entries.append({"id": eid, "board": bid, "question": q, "answer": a, "refs": check_refs, "nets": check_nets,
                            "keywords": kws2, "category": cat, "source": "curated"})
    # Auto component FAQs for coverage (every major curated/functional component)
    for bid in ("M1", "M2"):
        board = boards[bid]
        # skip refs heavily represented already? generate for curated categories only (non passive/test) plus selected passive
        focus_refs = set()
        for st in cd.LESSONS[bid]["steps"]:
            focus_refs.update(st["focus"].get("refs", []))
        comps = sorted(board["components"], key=lambda c: (0 if c["category"] in ("mcu", "power", "motor", "comm", "clock", "io", "protection", "connector", "system") else 1, c["ref"]))
        for c in comps:
            if c["ref"].startswith("H"):
                continue
            if len(c["summary"]) < 55:
                continue
            q = "板上的 %s（%s）是什么？它起什么作用？" % (c["ref"], c["value"])
            ans = "%s：%s 位置在 (%.1f, %.1f)mm，位于%s。" % (c["role"], c["summary"], c["x"], c["y"], "顶面 F.Cu" if c["layer"] == "F.Cu" else "底面")
            if len(ans) < 70:
                ans += "它连接的网络上都有明确的上下游器件，结合课程对应步骤一起看更容易理解。"
            kws = list(dict.fromkeys([c["ref"], c["value"], c["role"], c["category"], c["ref"][:1] + c["ref"][1:] if len(c["ref"]) > 1 else c["ref"]]))
            kws = [k for k in kws if len(k) >= 1][:8]
            entries.append({"id": "auto-%s-%s" % (bid.lower(), c["ref"].lower()), "board": bid, "question": q, "answer": ans,
                            "refs": [c["ref"]], "nets": [n for n in c["nets"] if n in netsets[bid]][:4],
                            "keywords": kws, "category": {"power": "电源", "mcu": "主控", "motor": "驱动", "comm": "通信", "clock": "主控", "io": "主控", "protection": "电源", "connector": "布局", "system": "主控", "led": "电源", "passive": "布局"}.get(c["category"], "学习"),
                            "source": "component-auto"})
    return {"entries": entries, "generatedBy": "engine/build_content.py"}, errors


def build_curriculum(boards, lessons, faq):
    L = []
    L.append("# BoardTalk · M1 / M2 电机驱动板小白学习讲义\n")
    L.append("> **REVIEW ONLY 警示**：M1（A 版等网重画）和 M2（RevB 重设计）都是工程评审/学习用快照，**不能直接投板、打样、上电或连接电机负载**。Z 轴 57HS56-3004A-123 垂直丝杆防坠安全未证实；板载 DRV8425 仅作 ≤1.11A 独立演示通道，不等同 Z 轴 3.0A 驱动。\n")
    L.append("## 一、怎么用这份讲义\n")
    L.append("1. 先打开 `web/index.html`（或运行 `python engine/serve.py` 后浏览）配合交互式板图；每节课会自动缩放到对应器件并亮起指针环。\n2. 按下面顺序读 M1，再读 M2，最后看“M1 vs M2 对照”。\n3. 每节先看“打比方”，再看讲解，最后尝试回答小测；不会的随时在网页问答框输入问题（本地预生成，毫秒级返回）。\n4. 记住三条链：**电源链**（入口→保护→12V→5V→3.3V→去耦）、**控制链**（MCU→缓冲/电平→驱动/轴控/通信）、**回流与布局链**（地平面、关键回路、晶振、热过孔、接口靠边）。\n")
    L.append("## 二、M1 / M2 快速对照\n")
    L.append("| 项目 | M1（A 版等网重画） | M2（RevB 重设计） |\n|---|---|---|\n")
    bj = boards
    comp = bj.get("comparison", {})
    for m in comp.get("metrics", []):
        L.append("| %s | %s | %s | %s |\n" % (m["label"], m["M1"], m["M2"], m.get("note", "")))
    L.append("\n### 关键改动（为什么 RevB 要改）\n")
    for f in comp.get("keyFixes", []):
        L.append("- **%s**\n  - M1：%s\n  - M2：%s\n" % (f["issue"], f["M1"], f["M2"]))
    L.append("\n## 三、M1 逐节学习\n")
    L.append("**%s**\n\n%s\n\n" % (lessons["boards"]["M1"]["title"], lessons["boards"]["M1"]["intro"]))
    for st in lessons["boards"]["M1"]["steps"]:
        L.append("### %d. %s\n" % (st["index"], st["title"]))
        L.append("- 打比方：%s\n" % st["analogy"])
        L.append("- 讲解：%s\n" % st["narration"])
        L.append("- 对应器件：%s%s\n" % ("、".join(st["focus"]["refs"]), ("；网络：" + "、".join(st["focus"]["nets"])) if st["focus"]["nets"] else ""))
        if st.get("quiz"):
            q = st["quiz"]
            L.append("- 小测：%s\n" % q["question"])
            for i, opt in enumerate(q["options"]):
                L.append("  - %s. %s%s\n" % (chr(65 + i), opt, " ✅" if i == q["answer"] else ""))
            L.append("  - 解析：%s\n" % q["explain"])
        L.append("\n")
    L.append("## 四、M2（RevB）逐节学习\n")
    L.append("**%s**\n\n%s\n\n" % (lessons["boards"]["M2"]["title"], lessons["boards"]["M2"]["intro"]))
    for st in lessons["boards"]["M2"]["steps"]:
        L.append("### %d. %s\n" % (st["index"], st["title"]))
        L.append("- 打比方：%s\n" % st["analogy"])
        L.append("- 讲解：%s\n" % st["narration"])
        L.append("- 对应器件：%s%s\n" % ("、".join(st["focus"]["refs"]), ("；网络：" + "、".join(st["focus"]["nets"])) if st["focus"]["nets"] else ""))
        if st.get("quiz"):
            q = st["quiz"]
            L.append("- 小测：%s\n" % q["question"])
            for i, opt in enumerate(q["options"]):
                L.append("  - %s. %s%s\n" % (chr(65 + i), opt, " ✅" if i == q["answer"] else ""))
            L.append("  - 解析：%s\n" % q["explain"])
        L.append("\n")
    L.append("## 五、M1 vs M2 对比讲解\n")
    for st in lessons["compareSteps"]:
        L.append("### %s\n%s\n\n涉及器件：%s\n\n" % (st["title"], st["narration"], "、".join(st["refs"])))
    L.append("## 六、PCB 布局八原则（必背）\n")
    for p in boards["boards"]["M1"]["principles"]:
        L.append("- **%s**：%s\n" % (p["title"], p["body"]))
    L.append("\n## 七、术语表（说人话版）\n")
    for k, v in cd.GLOSSARY:
        L.append("- **%s**：%s\n" % (k, v))
    L.append("\n## 八、明天早上自测 10 题（答案附后）\n")
    for qid, qtext, a in cd.REVIEW_QUESTIONS:
        L.append("- **%s** %s\n" % (qid, qtext))
    L.append("\n<details><summary>参考答案（先自己想再展开）</summary>\n\n")
    for qid, qtext, a in cd.REVIEW_QUESTIONS:
        L.append("- **%s**：%s\n" % (qid, a))
    L.append("\n</details>\n")
    L.append("\n## 九、常见问题速查\n")
    L.append("共预生成 %d 条问答，覆盖 M1、M2 关键器件与布局原则；完整问答见 `web/data/qa.json` 与网页问答框。示例：\n\n" % len(faq["entries"]))
    for e in faq["entries"][:8]:
        L.append("- **%s** %s\n" % (e["question"], e["answer"]))
    return "".join(L)


def main():
    raw = json.load(open(BOARDS_JSON, encoding="utf-8"))
    boards = raw["boards"]
    lessons, e1 = build_lessons(raw)  # pass root for comparison
    faq, e2 = build_faq(boards)
    errors = e1 + e2
    if errors:
        print("VALIDATION ERRORS (%d):" % len(errors))
        for e in errors[:40]:
            print("  -", e)
    os.makedirs(os.path.join(ROOT, "content"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "web", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "content", "lessons.json"), "w", encoding="utf-8") as f:
        json.dump(lessons, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "content", "faq.json"), "w", encoding="utf-8") as f:
        json.dump(faq, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "web", "data", "lessons.json"), "w", encoding="utf-8") as f:
        json.dump(lessons, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(ROOT, "web", "data", "qa.json"), "w", encoding="utf-8") as f:
        json.dump(faq, f, ensure_ascii=False, separators=(",", ":"))
    # data.js works from file:// without fetch/CORS
    with open(os.path.join(ROOT, "web", "data.js"), "w", encoding="utf-8") as f:
        f.write("window.__BOARD_DATA__ = ")
        json.dump(raw, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.__LESSONS_DATA__ = ")
        json.dump(lessons, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.__QA_DATA__ = ")
        json.dump(faq, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    md = build_curriculum(raw, lessons, faq)
    with open(os.path.join(ROOT, "content", "curriculum.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("lessons:", {k: (v["totalSteps"], v["quizCount"]) for k, v in lessons["boards"].items()}, "compare:", len(lessons["compareSteps"]))
    print("faq entries:", len(faq["entries"]), {b: len([e for e in faq["entries"] if e["board"] == b]) for b in ("M1", "M2", "BOTH")})
    print("curriculum chars:", len(md), "errors:", len(errors))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
