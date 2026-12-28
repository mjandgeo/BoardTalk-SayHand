# -*- coding: utf-8 -*-
"""Experiment 2: add a one-day study-plan FAQ (BOTH boards)."""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def save_all(faq):
    with open(os.path.join(ROOT, "content", "faq.json"), "w", encoding="utf-8") as f:
        json.dump(faq, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "web", "data", "qa.json"), "w", encoding="utf-8") as f:
        json.dump(faq, f, ensure_ascii=False, separators=(",", ":"))
    boards = load("web/data/boards.json")
    lessons = load("web/data/lessons.json")
    with open(os.path.join(ROOT, "web", "data.js"), "w", encoding="utf-8") as f:
        f.write("window.__BOARD_DATA__ = ")
        json.dump(boards, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.__LESSONS_DATA__ = ")
        json.dump(lessons, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.__QA_DATA__ = ")
        json.dump(faq, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")


def main():
    faq = load("content/faq.json")
    entries = faq["entries"]
    ids = {e["id"] for e in entries}
    if "both-f8" in ids:
        print("already present")
        return
    entries.append({
        "id": "both-f8", "board": "BOTH",
        "question": "一天怎么学完 M1 和 M2？",
        "answer": "给零基础的你一份一天计划：上午先学 M1 第 1–6 步（全局→电源→5V/3.3V→MCU→轴控→驱动），每步先看打比方再读讲解，做完小测；下午学 M2 第 1–8 步，重点记它如何用双路供电、P-MOS、SMBJ15A、热过孔和电平转换修复 M1 的坑；傍晚用“对比模式”过 4 个对比步骤，再做讲义第八节 10 道自测题；最后打开问答框随便考自己 5 个器件（如 U401、L201、Q201、U501、Y101）。记住三条链：电源链、控制链、回流与布局链。",
        "refs": ["U101", "U201", "U401", "U501"],
        "nets": ["GND", "5V", "3V3"],
        "keywords": ["一天", "计划", "学完", "学习路线", "怎么学", "一天学完", "上午", "下午", "时间安排", "复习", "怎么计划"],
        "category": "学习", "source": "curated"
    })
    save_all(faq)
    print("added both-f8")


if __name__ == "__main__":
    main()
