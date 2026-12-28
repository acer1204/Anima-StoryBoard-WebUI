"""Puts the words of any prompt on the shelves of 自己選, for the page 參考 and for the Chinese names on the word chips."""
from __future__ import annotations

import re
from typing import Any, Iterable

from .tags import ARTIST, META, NEVER, Tags, written

QUALITY, NAMES, ARTISTS, OTHER, HIDDEN = "畫質", "角色與作品", "畫師", "其他", ""
GOOD = re.compile(r"score_\d(_up)?|year_\d{4}|(safe|sensitive|questionable|explicit|nsfw|sfw|newest|recent|mid|early|old|oldest|absurdres|highres|lowres|sharp|masterwork|intricate|ornate)"
                  r"|((very|highly|extremely|ultra|super|amazingly)_)?(masterpiece|aesthetic|detailed|high_resolution)"
                  r"|(best|amazing|high|good|great|normal|low|worst|bad|top)_(quality|score|detail|details)|(official_art|8k|4k|uhd|hdr)|masterwork_masterpiece|(finely|intricately)_detailed")
# The last word says what a free phrase is about, when the phrase itself is no tag.
ENDS = {"hair": "頭髮", "bangs": "頭髮", "braids": "頭髮", "eyes": "眼睛", "eye": "眼睛", "eyelashes": "眼睛", "pupils": "眼睛", "gaze": "眼睛", "expression": "表情", "face": "表情", "smile": "表情", "mouth": "表情", "skin": "身體",
        "lighting": "光線與特效", "light": "光線與特效", "shadows": "光線與特效", "shadow": "光線與特效", "reflections": "光線與特效", "sunlight": "光線與特效", "moonlight": "光線與特效", "glow": "光線與特效", "bokeh": "鏡頭",
        "background": "場景", "sky": "場景", "clouds": "場景", "field": "場景", "hills": "場景", "mountains": "場景", "street": "場景", "city": "場景", "skyline": "場景", "village": "場景", "forest": "場景", "room": "場景", "buildings": "場景", "scenery": "場景", "interior": "場景", "sunset": "場景",
        "composition": "鏡頭", "angle": "鏡頭", "focus": "鏡頭", "shot": "鏡頭", "perspective": "鏡頭", "view": "鏡頭", "foreground": "鏡頭", "foreshortening": "鏡頭", "colors": "畫面風格", "palette": "畫面風格", "style": "畫面風格", "atmosphere": "畫面風格", "mood": "畫面風格"}
BARE = {"naked", "nsfw_nude", "nudity", "nipple", "genitals", "vagina", "penises", "erotic", "hentai", "porn", "orgasm", "cumming", "fucking", "fucked", "blowjob", "handjob", "topless", "bottomless", "masturbating"}


def key(word: str) -> str:
    """`Black\\_Shirt.` and `black shirt` are the same word."""
    word = re.sub(r"\\(?=[()])", "", word).strip().lower()
    word = re.sub(r"\(\s+", "(", re.sub(r"\s+\)|(?<=\w\w)\.$", lambda m: ")" if ")" in m[0] else "", word))
    return re.sub(r"[\s_]+", "_", word).strip("_") if re.search(r"[a-z0-9]{2}", word) else word


class Sorter:
    def __init__(self, shelves: list[dict[str, Any]], tags: Tags, hidden: Iterable[str] = ()) -> None:
        """`hidden`: more words the page 參考 only counts."""
        self.tags = tags
        self.hidden = {key(tags.renamed.get(name, name)) for name in hidden} | {key(name) for name in hidden}
        self.order = [s["name"] for s in shelves if not s.get("adult")] + [QUALITY, NAMES, ARTISTS, OTHER]
        self.place: dict[str, tuple[str, str, str]] = {}       # key: text, Chinese name, shelf
        adult: set[str] = set()
        for shelf in shelves:
            for group in shelf["groups"]:
                for item in group["items"]:
                    for text, zh in [(item["text"], item["zh"]), *((look[1], look[0] + item["zh"]) for look in item.get("looks", []))]:
                        if shelf.get("adult"):
                            adult.add(key(text))
                        self.place.setdefault(key(text), (text, zh, HIDDEN if shelf.get("adult") else shelf["name"]))
        self.rows: dict[str, tuple] = {}
        for row in tags.rows:
            self.rows.setdefault(key(row[0]), row)
        self.adult = re.compile(r"(?:^|_)(?:" + "|".join(sorted(map(re.escape, adult | BARE), key=len, reverse=True)) + r")(?=_|$|,|\.)")

    def one(self, word: str) -> dict[str, str]:
        name = key(word.lstrip("@"))
        plain = re.sub(r"\s+", " ", word).strip()
        plain = re.sub(r"(?<=\w\w)\.$", "", plain) if len(plain.split()) < 6 else plain
        row = self.rows.get(name) or self.rows.get(self.tags.alias(name))
        name = key(row[0]) if row else name
        text = written(row[0], row[1]) if row else plain
        zh = next(iter(self.tags.names.get(row[0], ())), "") if row else ""
        at = self.place.get(name)
        if at:
            text, zh, shelf = at
        elif word.startswith("@") or (row and row[1] == ARTIST):
            shelf = ARTISTS
        elif row and row[1] in (3, 4):
            shelf = NAMES
        elif (row and row[1] == META) or GOOD.fullmatch(name):
            shelf = QUALITY
        else:
            shelf = self.guess(name)
        if NEVER.search(name) or name in self.hidden or (not at and self.adult.search(name)):
            shelf = HIDDEN
        return {"text": text, "zh": zh, "shelf": shelf}

    def guess(self, name: str) -> str:
        """`black fur-trimmed vest` lies with `vest`. A whole sentence is about many things and stays under 其他."""
        words = name.split("_")
        if 2 <= len(words) <= 4:
            for start in range(1, len(words)):
                end = "_".join(words[start:])
                for form in (end, end.removesuffix("s"), end.removesuffix("es")):
                    if form in self.place:
                        return self.place[form][2] or OTHER
        return ENDS.get(words[-1], OTHER) if len(words) <= 5 else OTHER

    def sort(self, words: Iterable[str]) -> list[dict[str, str]]:
        return [self.one(w) for w in words]
