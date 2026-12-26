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


def options(pattern: str) -> list[str]:
    """The candidates of a pattern. Every pattern in the library has at most one group of them."""
    match = GROUP.search(pattern)
    return match.group(1).split("|") if match else []


def wanted(subject: dict[str, Any], source: str, index: int, pin: str) -> str | None:
    """The candidate the user fixed. When the style was changed since, the same place in the other list."""
    here, there = ([str(e) for e in subject.get(f"{s}_wildcards", [])] for s in (source, "nl" if source == "booru" else "booru"))
    now = options(here[index]) if index < len(here) else []
    if pin in now:
        return pin
    other = options(there[index]) if index < len(there) else []
    return now[other.index(pin)] if pin in other and len(other) == len(now) else None


def pick(pattern: str, seed: int, key: str, reroll: int, fixed: str | None = None) -> str:
    if fixed is not None:
        return GROUP.sub(lambda _: fixed, pattern, count=1)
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
    return ", ".join(q for p in parts if (q := (p or "").strip().rstrip(", \n")))     # a comma the user left at the end is not doubled


def compose(library: dict[str, list[dict[str, Any]]], b: dict[str, Any]) -> dict[str, Any]:
    source = "nl" if b["style"] == "Natural Language" else "booru"
    picks: dict[str, str] = {}
    out: dict[str, Any] = {"picks": picks, "dropped": [], "pinned_keys": []}
    chosen: dict[str, list[tuple[str, float, str]]] = {"positive": [], "negative": []}
    pinned: dict[str, list[str]] = {"positive": [], "negative": []}
    for category, subjects in library.items():
        side = "negative" if "negative prompt" in category.casefold() else "positive"
        for subject in subjects:
            for kind in KINDS:
                key = f"{category}/{subject.get('subject', '')}/{kind}"
                item = b["state"].get(key)
                pins = item.get("pins") or {} if item and kind == "wildcards" else {}
                fixed = {i: w for i, p in pins.items() if (w := wanted(subject, source, int(i), p)) is not None}
                words = [pick(str(e), b["seed"], key, b["reroll"], fixed.get(str(i)))
                         for i, e in enumerate(subject.get(f"{source}_{kind}", [])) if str(e).strip()]
                text = ", ".join(w for w in words if w)
                if not text:
                    continue
                picks[key] = text
                if item and item.get("enabled"):
                    weight = round(float(item.get("weight", 1)), 2)
                    if fixed:   # ComfyUI's node can only draw, so these words are sent as part of the prompt
                        pinned[side].append(weighted(text, weight))
                        out["pinned_keys"].append(key)
                        continue
                    chosen[side].append((weighted(text, weight), weight, key))
    for side, items in chosen.items():
        while items and tokens(", ".join(i[0] for i in items)) > b["budget"]:
            lowest = min(i[1] for i in items)
            last = max(n for n, i in enumerate(items) if i[1] == lowest)
            out["dropped"].append(items.pop(last)[2])
        out[side] = ", ".join(i[0] for i in items)
        out[side + "_tokens"] = tokens(out[side])
        out[side + "_pinned"] = ", ".join(pinned[side])
    return out
