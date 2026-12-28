# -*- coding: utf-8 -*-
"""Offline instant Q&A retrieval for BoardTalk.

All answers for M1/M2 were pre-generated ahead of time (the "prepare one night
before" idea): ask a question and the answer is retrieved locally in
milliseconds without waiting for a model.
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QA_CANDIDATES = [os.path.join(ROOT, "web", "data", "qa.json"), os.path.join(ROOT, "content", "faq.json")]


def _norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[\s\u3000，。、；：？！,.;:?!\"'“”‘’（）()【】\[\]{}<>《》/\\|_\-]+", "", s)
    return s


def _bigrams(s: str):
    s = _norm(s)
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


class QABot:
    def __init__(self, path: str | None = None):
        if path is None:
            path = next((p for p in QA_CANDIDATES if os.path.exists(p)), None)
            if not path:
                raise FileNotFoundError("qa.json / faq.json not found; run engine/build_content.py first")
        self.path = path
        data = json.load(open(path, encoding="utf-8"))
        self.entries = data.get("entries", [])
        self._prep = []
        for e in self.entries:
            self._prep.append({
                "e": e,
                "refs": [str(r).lower() for r in e.get("refs", [])],
                "kws": [(_norm(k), len(_norm(k))) for k in e.get("keywords", []) if _norm(k)],
                "qbag": _bigrams(e.get("question", "")),
                "qn": _norm(e.get("question", "")),
                "curated": e.get("source") == "curated",
            })

    def search(self, query: str, board: str | None = None, top: int = 5):
        qn = _norm(query)
        qbag = _bigrams(query)
        ref_tokens = {t.upper() for t in re.findall(r"[A-Za-z]+\d+|[A-Za-z]{2,}", query or "")}
        # also match refs mentioned without word boundary (e.g. "C201是什么" handled by regex)
        results = []
        for item in self._prep:
            e = item["e"]
            if board and e.get("board") not in (board, "BOTH"):
                continue
            score = 0.0
            # 1. reference designator exact match (dominant)
            for r in item["refs"]:
                ru = r.upper()
                if ru in ref_tokens or (ru and re.search(r"(?<![A-Za-z0-9])" + re.escape(ru) + r"(?![0-9])", query or "", re.I)):
                    score += 120.0
            # 2. keyword match
            for kn, kl in item["kws"]:
                if not kn:
                    continue
                if kn in qn or (len(qn) >= 2 and qn in kn and len(qn) >= 2):
                    score += 14.0 + 3.0 * min(kl, 8)
                elif len(kn) >= 2 and kn in query.lower():
                    score += 8.0
            # 3. question similarity via bigram overlap
            if qbag and item["qbag"]:
                inter = len(qbag & item["qbag"])
                if inter:
                    score += 26.0 * inter / max(1, len(qbag))
                    if qn and qn == item["qn"]:
                        score += 80.0
                    elif qn and (qn in item["qn"] or item["qn"] in qn):
                        score += 18.0
            # 4. small curated tie-breaker
            if item["curated"]:
                score += 4.0
            if score > 0:
                results.append((score, e))
        results.sort(key=lambda x: -x[0])
        return [dict(e, score=round(s, 2)) for s, e in results[:top]]

    def answer(self, query: str, board: str | None = None, top: int = 5):
        res = self.search(query, board=board, top=top)
        return res[0] if res else None


def main():
    bot = QABot()
    if len(sys.argv) > 1:
        board = None
        args = sys.argv[1:]
        for i, a in enumerate(args):
            if a == "--board" and i + 1 < len(args):
                board = args[i + 1]
        query = " ".join(a for a in args if not a.startswith("--") and a not in ("M1", "M2"))
        hits = bot.search(query, board=board, top=3)
        for h in hits:
            print("[%.1f] %s: %s" % (h["score"], h["question"], h["answer"][:160]))
    else:
        print("usage: python engine/qa.py 'C201是什么' [--board M1]")


if __name__ == "__main__":
    main()
