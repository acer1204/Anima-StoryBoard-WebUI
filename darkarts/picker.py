"""The words of the page 選詞, sorted into shelves: which word lies where is in `picker.csv`, the Chinese names are in `tags_zh.csv`."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from .tags import Tags, read, written

# A tag such as `white_shirt` is not a word of its own on the shelf, but a look that `shirt` can have.
LOOKS = {
    "black": "黑", "white": "白", "grey": "灰", "red": "紅", "pink": "粉紅", "orange": "橘", "yellow": "黃", "green": "綠", "aqua": "水藍", "blue": "藍", "purple": "紫", "brown": "棕",
    "silver": "銀", "gold": "金", "light_blue": "淺藍", "dark_blue": "深藍", "light_green": "淺綠", "dark_green": "深綠", "light_purple": "淺紫", "light_brown": "淺棕",
    "multicolored": "多色", "two-tone": "雙色", "rainbow": "彩虹", "transparent": "透明", "striped": "條紋", "plaid": "格紋", "checkered": "棋盤格", "polka_dot": "圓點",
    "floral_print": "花朵圖案", "print": "印花", "camouflage": "迷彩", "argyle": "菱格", "frilled": "荷葉邊", "lace-trimmed": "蕾絲邊",
}
ADULT = "成人"             # this category is closed on the page until it is opened
ALONE = {"white_day"}        # begins with a colour, but is a thing of its own
LONGEST = sorted(LOOKS, key=len, reverse=True)



def adult(places: Path) -> set[str]:
    with places.open(encoding="utf-8", newline="") as file:
        return {name for big, _, names in csv.reader(file) if big == ADULT for name in names.split()}


def look(name: str, names: dict[str, Any]) -> tuple[str, str]:
    """`white_shirt` gives `shirt` and `white`, when both are known tags."""
    for word in LONGEST if name not in ALONE else ():
        if name.startswith(word + "_") and name[len(word) + 1:] in names:
            return name[len(word) + 1:], word
    return name, ""


def load(here: Path, lists: Path) -> tuple[Tags, list[dict[str, Any]]]:
    """All words the page knows. `more.csv` is the large part of the two sites' lists: tag, kind, count, Chinese name, shelf, group."""
    places = here / "picker.csv"
    tags = Tags(here / "tags_zh.csv", lists / "danbooru_2025-09-01_pt20-ia-dd.csv", lists / "gelbooru-09-09-2025.csv", adult(places), here / "pairs.csv", here / "more.csv")
    return tags, shelves(places, here / "tags_zh.csv", tags.renamed, here / "more.csv", here / "phrases.txt")


def phrases(path: Path) -> dict[tuple[str, str], list[list[str]]]:
    """Descriptions that are no tags; Anima also reads plain words. The last part of a line is the Chinese name."""
    out: dict[tuple[str, str], list[list[str]]] = {}
    here: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        big, mark, small = line.partition("／")
        if mark:
            here = out.setdefault((big, small), [])
        elif line.strip():
            here.append(line.rsplit(" ", 1))
    return out


def shelves(places: Path, chinese: Path, renamed: dict[str, str], more: Path | None = None, loose: Path | None = None) -> list[dict[str, Any]]:
    tags = {r[0]: r for r in read(chinese) if len(r) > 3}
    rows = [(big, small, names.split()) for big, small, names in csv.reader(places.read_text(encoding="utf-8").splitlines())]
    at = {(big, small): names for big, small, names in rows}
    shelved = {name for names in at.values() for name in names}
    for r in read(more) if more else []:
        if r[0] in shelved:
            continue
        tags.setdefault(r[0], r)
        if not r[4]:        # a colour or pattern of a word that is there
            continue
        shelved.add(r[0])
        if (r[4], r[5]) not in at:
            last = [i for i, row in enumerate(rows) if row[0] == r[4]]
            place = last[-1] + 1 if last else next((i for i, row in enumerate(rows) if row[0] == ADULT), len(rows))
            rows.insert(place, (r[4], r[5], at.setdefault((r[4], r[5]), [])))
        at[r[4], r[5]].append(r[0])
    text = lambda name: written(renamed.get(name, name), 0)
    looks: dict[str, list[list[str]]] = {}
    worn = set()
    for name in tags:
        base, word = look(name, tags)
        if word and base in shelved:
            looks.setdefault(base, []).append([LOOKS[word], text(name), word])
            worn.add(name)
    order = list(LOOKS)
    extra = phrases(loose) if loose else {}
    known = {text(name) for name in tags}
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for big, small, names in rows:
        if not out or out[-1]["name"] != big:
            out.append({"name": big, "groups": [], **({"adult": True} if big == ADULT else {})})
        items = []
        for name in names:
            if name in worn or text(name) in seen:
                continue
            seen.add(text(name))
            item = {"text": text(name), "zh": tags[name][3].split()[0], "also": " ".join(tags[name][3].split()[1:])}
            if name in looks:
                item["looks"] = sorted(looks[name], key=lambda x: order.index(x[2]))
            items.append(item)
        items += [{"text": words, "zh": zh, "also": "", "loose": True} for words, zh in extra.get((big, small), []) if words not in known]
        out[-1]["groups"].append({"name": small, "items": items})
    return out
