# -*- coding: utf-8 -*-
"""Experiment 3 (expected to be reverted): append a note to curriculum.md, which the fixed evaluator does not score."""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
p = os.path.join(ROOT, "content", "curriculum.md")
s = open(p, "r", encoding="utf-8").read()
marker = "<!-- autoresearch-note -->"
if marker not in s:
    s += "\n\n" + marker + "\n补充：学习时可以先记住三条链，再在互动板上逐个点开器件对照。\n"
    open(p, "w", encoding="utf-8").write(s)
    print("appended note to curriculum.md")
else:
    print("already present")
