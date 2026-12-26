"""Suggestions while typing: Danbooru tags by their English name, by another English name, or by a Chinese name."""
from __future__ import annotations

import csv
import heapq
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ARTIST, META = 1, 5
CHINESE = re.compile(r"[\u3400-\u9fff]")
NEVER = re.compile(r"(^|[_(])(loli|lolicon|shota|shotacon|toddlercon)([_)]|$)")
LIMIT = 12


def plain(text: str) -> str:
    return re.sub(r"[\s的]", "", text).lower()


def written(name: str, category: int) -> str:
    """The way Anima wants it: spaces, brackets that are not a weight, @ in front of artists."""
    if name.startswith("score_") or not re.search(r"[a-z0-9]{2}", name):      # faces like >_< stay as they are
        text = name
    else:
        text = name.replace("_", " ")
    text = text.replace("(", r"\(").replace(")", r"\)")
    return "@" + text if category == ARTIST else text


def read(path: Path) -> list[list[str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            return [row for row in csv.reader(file) if len(row) > 2 and row[1].strip().isdigit() and row[2].strip().isdigit()]
    except (OSError, UnicodeDecodeError, csv.Error):
        return []


class Tags:
    """`own` holds the Chinese names (tag, kind, count, names); `more` is the long list (tag, kind, count, other names)."""

    def __init__(self, own: Path, more: Path) -> None:
        chinese = {r[0]: r for r in read(own)}
        rows = {r[0]: (r[0], int(r[1]), int(r[2]), tuple(filter(None, (r[3] if len(r) > 3 else "").lower().split(",")))) for r in read(more)}
        for name, row in chinese.items():
            rows.setdefault(name, (name, int(row[1]), int(row[2]), ()))
        self.total = len(rows)
        self.names = {name: tuple(row[3].split()) for name, row in chinese.items() if len(row) > 3}
        self.rows = sorted((r for r in rows.values() if (r[1] != META or r[0] in self.names) and not NEVER.search(r[0])), key=lambda r: -r[2])
        self.translated = [(r, tuple(map(plain, self.names[r[0]]))) for r in self.rows if r[0] in self.names]
        self.words: dict[str, tuple] = {}
        for row, names in self.translated:
            for name in names:
                self.words.setdefault(name, row)
        self.find = lru_cache(maxsize=2000)(self._find)

    def _english(self, q: str, sentence: int = 0) -> list[tuple]:
        """`sentence`: the last 1 or 2 words of a sentence, where only good matches help."""
        artist = q.startswith("@")
        q = q.lstrip("@").replace("\\", "").lower()
        q = re.sub(r"\s+", "_", q.strip())
        if len(q) < (3 if sentence else 2):
            return []
        found: list[tuple[float, tuple]] = []
        best: list[float] = []          # the scores that count so far, the lowest first
        inner = ("_" + q, "(" + q)
        for row in self.rows:
            name, kind, count, other = row
            if len(best) == LIMIT and count < best[0]:
                break           # sorted by count: nothing better can follow
            if artist and kind != ARTIST:
                continue
            if name == q:
                score = 1e12
            elif name.startswith(q):
                score = count
            elif sentence == 2:
                continue
            elif q in name:
                if sentence and inner[0] not in name:
                    continue
                score = count * (.5 if inner[0] in name or inner[1] in name else .02)
            elif other and any(o.startswith(q) for o in other):
                score = count * (.9 if q in other else .4)
            else:
                continue
            found.append((score, row))
            if len(best) < LIMIT:
                heapq.heappush(best, score)
            else:
                heapq.heappushpop(best, score)
        exact = next((r for r in self.rows if r[0] == q and (not artist or r[1] == ARTIST)), None) if not any(f[0] == 1e12 for f in found) else None
        exact = exact or (self.words.get(q) if not artist else None)       # a Chinese name written in letters, such as VTuber
        if exact and all(r is not exact for _, r in found):
            found.append((1e12, exact))
        return [r for _, r in sorted(found, key=lambda f: -f[0])[:LIMIT]]

    def _chinese(self, q: str, loose: bool = True) -> list[tuple]:
        q = re.sub(r"([黑白紅藍綠黃紫橘棕灰金銀])色?([長短直捲])頭?髮", r"\1髮\2髮", plain(q))       # colour and length are two tags
        found = []
        for row, names in self.translated:
            best = max(3 if n == q else 1 if n.startswith(q) else .5 if q in n else 0 for n in names)
            if best:
                found.append((best * row[2] + (1e12 if best == 3 else 0), row))
        rows = [r for _, r in sorted(found, key=lambda f: -f[0])[:LIMIT]]
        if not loose or len(rows) > 3:
            return rows
        # A description: cut into the words that are known, longest first.
        pieces, at = [], 0
        while at < len(q):
            size = next((n for n in range(min(12, len(q) - at), 0, -1) if q[at:at + n] in self.words), 0)
            if size:
                pieces.append(self.words[q[at:at + size]])
            at += size or 1
        pieces = [r for r in dict.fromkeys(pieces) if r not in rows]
        if len(pieces) > 1 and not rows:
            rows.append(tuple(pieces))         # all of them at once
        return rows + pieces[:LIMIT]

    def _row(self, row: tuple) -> dict[str, Any]:
        if isinstance(row[0], tuple):
            return {"text": ", ".join(written(r[0], r[1]) for r in row), "zh": "", "kind": -1, "count": 0}
        return {"text": written(row[0], row[1]), "zh": "、".join(self.names.get(row[0], ())[:2]), "kind": row[1], "count": row[2]}

    def _find(self, text: str) -> dict[str, Any]:
        """Suggestions for what stands before the cursor. In a sentence only its last words are looked up; `used` says how much."""
        text = text.lstrip()[-200:]
        tries: list[tuple[int, Any]] = []
        if CHINESE.search(text):
            end = re.search(r"[\u3400-\u9fff\s]*$", text)
            last = end.start() + len(end.group()) - len(end.group().lstrip())
            tries = [(0, lambda t: self._chinese(t, last == 0)), (last, self._chinese)]
        else:
            words = [m.start() for m in re.finditer(r"\S+", text)]
            tries = [(0, self._english)] + [(w, lambda t, two=n == 2: self._english(t, 2 if two else 1)) for n, w in ((2, words[-2] if len(words) > 2 else 0), (1, words[-1] if len(words) > 1 else 0)) if w]
        for start, search in tries:
            part = text[start:]
            rows = search(part) if part.strip() else []
            if rows:
                return {"used": len(part), "whole": start == 0 or bool(CHINESE.search(part)), "rows": [self._row(r) for r in rows]}
        return {"used": 0, "whole": True, "rows": []}
