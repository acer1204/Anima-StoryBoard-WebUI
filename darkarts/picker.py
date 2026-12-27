"""The words of the page 選詞, sorted into shelves: which word lies where is in `picker.csv`, the Chinese names are in `tags_zh.csv`."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from .tags import read, written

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


def shelves(places: Path, chinese: Path, renamed: dict[str, str]) -> list[dict[str, Any]]:
    tags = {r[0]: r for r in read(chinese) if len(r) > 3}
    text = lambda name: written(renamed.get(name, name), 0)
    looks: dict[str, list[list[str]]] = {}
    for name in tags:
        base, word = look(name, tags)
        if word:
            looks.setdefault(base, []).append([LOOKS[word], text(name), word])
    order = list(LOOKS)
    out: list[dict[str, Any]] = []
    with places.open(encoding="utf-8", newline="") as file:
        for big, small, names in csv.reader(file):
            if not out or out[-1]["name"] != big:
                out.append({"name": big, "groups": [], **({"adult": True} if big == ADULT else {})})
            items = []
            for name in names.split():
                item = {"text": text(name), "zh": tags[name][3].split()[0], "also": " ".join(tags[name][3].split()[1:])}
                if name in looks:
                    item["looks"] = sorted(looks[name], key=lambda x: order.index(x[2]))
                items.append(item)
            out[-1]["groups"].append({"name": small, "items": items})
    return out
