"""Suggestions while typing: tags by their English name, by another English name, or by a Chinese name.

Danbooru gives the list. Where Gelbooru writes a tag differently its name is used, as the makers of Anima advise.
"""
from __future__ import annotations

import csv
import heapq
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Collection

ARTIST, META, DEAD = 1, 5, 6
CHINESE = re.compile(r"[\u3400-\u9fff]")
NEVER = re.compile(r"(^|[_(])(loli|lolicon|shota|shotacon|toddlercon)([_)]|$)")
LIMIT = 12
CLEAR = {"裸體", "全裸"}        # adult words that mean nothing else, wherever they stand in a sentence
FEWEST = 20        # pictures a tag needs to be listed; Danbooru's list has the same limit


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


def table(path: Path) -> dict[str, tuple[int, int, tuple[str, ...]]]:
    """Name: kind, number of pictures, other names."""
    return {r[0]: (int(r[1]), int(r[2]), tuple(filter(None, (r[3] if len(r) > 3 else "").lower().split(",")))) for r in read(path)}


def differences(danbooru: dict[str, tuple], gelbooru: dict[str, tuple]) -> dict[str, str]:
    """Danbooru name: Gelbooru name, only where both clearly mean the same thing: about as many pictures, and the Danbooru name hardly used there."""
    leads = {a: name for name, row in gelbooru.items() for a in row[2]}
    out = {}
    for name, (kind, count, other) in danbooru.items():
        here = gelbooru.get(name, (0, 0))[1]
        to = leads.get(name)
        if to and to != "bad_tag" and to not in danbooru and gelbooru[to][0] != DEAD and here < gelbooru[to][1] * .5 and .5 <= gelbooru[to][1] / max(count, 1) <= 3:
            out[name] = to
        elif here < count * .1:
            most, to = max(((gelbooru[a][1], a) for a in other if a in gelbooru and a not in danbooru and gelbooru[a][0] == kind), default=(0, ""))
            if most >= count * .5 and most > here * 10:
                out[name] = to
    return out


class Tags:
    """`pairs` corrects what the lists call the same (Danbooru name, Gelbooru name): the second is used in place of the first, or, with a + before it, is a word of its own.
    `own` holds the Chinese names (tag, kind, count, names), `more` those of rarer tags; the other two are the lists of the two sites (tag, kind, count, other names)."""

    def __init__(self, own: Path, danbooru: Path, gelbooru: Path, adult: Collection[str] = (), pairs: Path | None = None, more: Path | None = None) -> None:
        chinese = {r[0]: r for r in read(own)}
        first, second = table(danbooru), table(gelbooru)
        self.renamed = differences(first, second)
        apart = set()
        for name, to in csv.reader(pairs.read_text(encoding="utf-8").splitlines()) if pairs else ():
            if to.startswith("+"):
                apart.add(to[1:])
            elif to in second:
                self.renamed[name] = to
        for name, row in chinese.items():
            if name not in apart:
                first.setdefault(name, (int(row[1]), int(row[2]), ()))
        known = {a for row in first.values() for a in row[2]}
        rows: dict[str, tuple] = {}         # name, kind, rank, other names, number of pictures, only on Gelbooru
        for name, (kind, count, other) in first.items():
            to = self.renamed.get(name, name)
            if to not in rows and not NEVER.search(name):
                rows[to] = (to, kind, count, other if to == name else (name, *(o for o in other if o != to)), count, False)
        for name, (kind, count, other) in second.items():       # these come after everything Danbooru has
            if count >= FEWEST and kind in (0, ARTIST, 3, 4) and name not in first and name not in rows and (name in apart or name not in known and not any(o in first for o in other)):
                rows[name] = (name, kind, count / 1e7, other[:8], count, True)
        self.total = len(rows)
        self.names: dict[str, tuple[str, ...]] = {}
        for row in [*chinese.values(), *(read(more) if more else [])]:
            if len(row) > 3:
                self.names.setdefault(self.renamed.get(row[0], row[0]), tuple(row[3].split()))
        chosen = {self.renamed.get(name, name) for name in chinese}         # the names from `more` are not cut out of sentences: too many of them are parts of other words
        self.rows = sorted((r for r in rows.values() if (r[1] != META or r[0] in self.names) and not NEVER.search(r[0])), key=lambda r: -r[2])
        self.translated = [(r, tuple(map(plain, self.names[r[0]]))) for r in self.rows if r[0] in self.names]
        adult = {self.renamed.get(name, name) for name in adult}
        self.words: dict[str, tuple] = {}
        self.parts: dict[str, tuple] = {}       # the names that may be cut out of a sentence: an adult one would turn up in "three people walk" or "light falls on her face"
        for row, names in self.translated:
            for name in names:
                self.words.setdefault(name, row)
                if row[0] in chosen and (row[0] not in adult or name in CLEAR):
                    self.parts.setdefault(name, row)
        self.other: dict[str, str] = {}         # another spelling: the name used here
        for row in self.rows:
            for name in row[3]:
                self.other.setdefault(name, row[0])
        self.find = lru_cache(maxsize=2000)(self._find)

    def alias(self, name: str) -> str:
        return self.other.get(name, "")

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
            name, kind, count, other = row[:4]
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
            size = next((n for n in range(min(12, len(q) - at), 0, -1) if q[at:at + n] in self.parts), 0)
            if size:
                pieces.append(self.parts[q[at:at + size]])
            at += size or 1
        pieces = [r for r in dict.fromkeys(pieces) if r not in rows]
        if len(pieces) > 1 and not rows:
            rows.append(tuple(pieces))         # all of them at once
        return rows + pieces[:LIMIT]

    def _row(self, row: tuple) -> dict[str, Any]:
        if isinstance(row[0], tuple):
            return {"text": ", ".join(written(r[0], r[1]) for r in row), "zh": "", "kind": -1, "count": 0}
        return {"text": written(row[0], row[1]), "zh": "、".join(self.names.get(row[0], ())[:2]), "kind": row[1], "count": row[4], **({"only": True} if row[5] else {})}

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
