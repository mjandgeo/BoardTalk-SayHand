# -*- coding: utf-8 -*-
"""Experiment 1: add a dedicated curated FAQ for the power-input path on M1 and M2."""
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
    new = [
        {
            "id": "m1-f16", "board": "M1",
            "question": "电源是怎么从入口一路走到 3V3 的？",
            "answer": "沿着板子左下角读：12V 从 J201 进来是 VIN，经过保险丝 F201 变成 VIN_F；再经过 D201（SS54 防反接）到 VIN_PROT，D202（TVS）在 VIN_PROT 和地之间挡浪涌；VIN_PROT 送到 U201（XL1509-5.0），配合续流二极管 D203 和电感 L201 降到 5V（C204/C205/C206 滤波）；5V 再进 U202（AMS1117-3.3）降到 3V3，配 C208/C209 去耦。整条链就是：入口→保险→防反接→TVS→Buck→LDO。",
            "refs": ["J201", "F201", "D201", "D202", "U201", "L201", "D203", "U202"],
            "nets": ["VIN_PROT", "5V", "3V3"],
            "keywords": ["电源", "怎么进来", "进来", "输入", "路径", "供电", "12V", "电源链", "怎么走", "从哪进"],
            "category": "电源", "source": "curated"
        },
        {
            "id": "m2-f16", "board": "M2",
            "question": "RevB 的电源是怎么从入口走到 3V3 的？",
            "answer": "RevB 分两路：逻辑 12V 从 J203 进入经 PTC F201 到 VIN_F，再过 Q201（AO4407A P-MOS 防反接，D204 稳压管保护栅极）到 VIN_PROT，由 D202（SMBJ15A）挡浪涌；VIN_PROT 进 U201（XL1509-5.0），配合 D203 和 L201（47µH/3.2A）降到 5V，再经 U202（AMS1117-3.3）降到 3V3。另一路电机演示电源从 J204 经 F202、D205 到 VM_EXT，由 J202 选择是否接入 VM；两路完全独立。",
            "refs": ["J203", "F201", "Q201", "D204", "D202", "U201", "L201", "U202", "J204"],
            "nets": ["/P2_Power_B/VIN_12V", "/P2_Power_B/VIN_PROT", "5V", "3V3"],
            "keywords": ["电源", "怎么进来", "进来", "输入", "路径", "供电", "12V", "电源链", "怎么走", "从哪进"],
            "category": "电源", "source": "curated"
        }
    ]
    added = 0
    for e in new:
        if e["id"] not in ids:
            entries.append(e)
            added += 1
    if added:
        save_all(faq)
        print("added", added, "FAQ entries")
    else:
        print("already present")


if __name__ == "__main__":
    main()
