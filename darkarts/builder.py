"""Prompt picker. Gives the same words as the node "DaSiWa Wildcard & Preset Prompt Builder" for the same seed.

ComfyUI's node still builds the text of a run; this copy of the rules is for the preview and the history.
The word library is read from the running ComfyUI, never stored here.
"""
from __future__ import annotations

import re
from typing import Any

GROUP = re.compile(r"\{([^{}]*)\}")
TOKEN = re.compile(r"\w+(?:['’-]\w+)?|[^\s\w]", re.UNICODE)
KINDS = ("wildcards", "presets")


def fnv(*parts: object) -> int:
    value = 2166136261
    for byte in "\x1f".join(map(str, parts)).encode("utf-8"):
        value = ((value ^ byte) * 16777619) % 2**32
    return value


def pick(pattern: str, seed: int, key: str, reroll: int) -> str:
    count = -1

    def one(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        words = match.group(1).split("|")
        return words[fnv(seed, key, reroll, count) % len(words)]

    return GROUP.sub(one, pattern)


def tokens(text: str) -> int:
    return len(TOKEN.findall(text))


def weighted(text: str, weight: float) -> str:
    return text if weight == 1 else f"({text}:{weight:g})"


def join(*parts: str) -> str:
    return ", ".join(p.strip() for p in parts if p and p.strip())


def compose(library: dict[str, list[dict[str, Any]]], b: dict[str, Any]) -> dict[str, Any]:
    source = "nl" if b["style"] == "Natural Language" else "booru"
    picks: dict[str, str] = {}
    chosen: dict[str, list[tuple[str, float, str]]] = {"positive": [], "negative": []}
    for category, subjects in library.items():
        side = "negative" if "negative prompt" in category.casefold() else "positive"
        for subject in subjects:
            for kind in KINDS:
                key = f"{category}/{subject.get('subject', '')}/{kind}"
                words = [pick(str(e), b["seed"], key, b["reroll"]) for e in subject.get(f"{source}_{kind}", []) if str(e).strip()]
                text = ", ".join(w for w in words if w)
                if not text:
                    continue
                picks[key] = text
                item = b["state"].get(key)
                if item and item.get("enabled"):
                    weight = round(float(item.get("weight", 1)), 2)
                    chosen[side].append((weighted(text, weight), weight, key))
    out: dict[str, Any] = {"picks": picks, "dropped": []}
    for side, items in chosen.items():
        while items and tokens(", ".join(i[0] for i in items)) > b["budget"]:
            lowest = min(i[1] for i in items)
            last = max(n for n, i in enumerate(items) if i[1] == lowest)
            out["dropped"].append(items.pop(last)[2])
        out[side] = ", ".join(i[0] for i in items)
        out[side + "_tokens"] = tokens(out[side])
    return out
