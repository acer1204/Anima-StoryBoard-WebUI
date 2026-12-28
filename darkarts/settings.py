"""Checks what the page sends, so that a wrong value gives a clear sentence and not a failed run."""
from __future__ import annotations

import copy
import math
import re
from typing import Any

from .graph import DEFAULTS, MAX_SEED, START

NAMES = {"model": "模型", "clip": "文字編碼器", "clip_type": "編碼器類型", "vae": "VAE", "sampler": "取樣器",
         "scheduler": "排程", "upmodel_name": "放大模型", "resolution": "解析度", "aspect": "比例",
         "lora_type": "LoRA 類型", "format": "存檔格式"}
NUMBERS = {"steps": (1, 200), "cfg": (0, 30), "refine": (0.01, 1), "refine_scale": (1, 4), "rtx_scale": (1, 4),
           "i2i_strength": (0.01, 1), "compression": (0, 100)}
WHOLE = {"steps", "compression"}
FILES = ("model", "clip", "vae", "upmodel_name")


class Bad(Exception):
    pass


def number(value: Any, low: float, high: float, name: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise Bad(f"「{name}」要填數字。") from None
    if not math.isfinite(out) or not low <= out <= high:
        raise Bad(f"「{name}」要在 {low:g} 到 {high:g} 之間。")
    return out


def text(value: Any, limit: int = 20000) -> str:
    return str(value or "")[:limit]


def installed(name: str, offered: list[str] | None) -> str | None:
    """The same file may be in another folder. None: nothing is known while ComfyUI is away, so the name is kept then."""
    if offered is None or name in offered:
        return name
    tail = re.split(r"[\\/]", name)[-1].lower()
    return next((o for o in offered if re.split(r"[\\/]", o)[-1].lower() == tail), None)


def defaults(options: dict[str, list[str]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The author's values, and what the page starts with."""
    author = copy.deepcopy(DEFAULTS)
    for key in FILES:
        author[key] = installed(author[key], options.get(key)) or author[key]
    start = {**copy.deepcopy(author), **copy.deepcopy(START)}
    start["model"] = installed(START["model"], options.get("model"))
    if not start["model"]:      # its steps and words belong to that model
        return author, copy.deepcopy(author)
    if not installed(start["upmodel_name"], options.get("upmodel_name")):
        start.update(upmodel=author["upmodel"], rtx=author["rtx"])
    start["loras"] = [{**r, "lora": name} for r in start["loras"] if (name := installed(r["lora"], options.get("lora")))]
    return author, start


def lora_row(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict) or not row.get("lora"):
        raise Bad("有一個 LoRA 沒有選檔案。")
    passes = [bool(x) for x in (row.get("passes") or [True] * 3)][:3]
    passes += [True] * (3 - len(passes))
    name = re.split(r"[\\/]", str(row["lora"]))[-1]
    out = {"lora": str(row["lora"]), "name": text(row.get("name"), 80), "on": bool(row.get("on", True)), "passes": passes,
           "weight": number(row.get("weight", 1), -5, 5, f"{name} 的強度"),
           "trigger": text(row.get("trigger"), 4000), "use_trigger": bool(row.get("use_trigger", True)),
           "vs": number(row.get("vs", 1), 0, 2, f"{name} 的 V×"), "as": number(row.get("as", 1), 0, 2, f"{name} 的 A×")}
    if row.get("each"):
        out["each"] = [number(x, -5, 5, f"{name} 的強度") for x in list(row["each"])[:3]]
        if len(out["each"]) != 3:
            del out["each"]
    return out


def clean(raw: Any, options: dict[str, list[str]]) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    s: dict[str, Any] = {}
    for key, default in DEFAULTS.items():
        value = raw.get(key, default)
        if key in NUMBERS:
            value = number(value, *NUMBERS[key], {"steps": "步數", "cfg": "CFG", "refine": "精修強度", "refine_scale": "精修放大倍率",
                           "rtx_scale": "RTX 倍率", "i2i_strength": "改動程度", "compression": "壓縮"}[key])
            value = int(value) if key in WHOLE else value
        elif isinstance(default, bool):
            value = bool(value)
        elif isinstance(default, str):
            value = text(value)
        s[key] = value
    for key in FILES:
        s[key] = installed(s[key], options.get(key)) or s[key]
    for key, name in NAMES.items():
        if key == "upmodel_name" and not s["upmodel"]:      # not used, so it may be missing
            continue
        if s[key] not in options.get(key, []):
            raise Bad(f"找不到{name}「{s[key] or '（空白）'}」。請到「設定」重新選一個。")
    size = s["image_size"]
    s["image_size"] = [int(number(x, 1, 100000, "參考圖大小")) for x in size] if isinstance(size, list) and len(size) == 2 else None
    s["loras"] = [lora_row(r) for r in (raw.get("loras") or [])]
    offered = options.get("lora", [])
    for row in s["loras"]:
        row["lora"] = installed(row["lora"], offered) or row["lora"]
        if row["on"] and row["lora"] not in offered:
            raise Bad(f"找不到 LoRA「{row['lora']}」，請先移除或換一個。")
    try:
        seed = int(str(s["seed"]).strip() or 0)
    except ValueError:
        raise Bad("種子要填數字。") from None
    if not 0 <= seed <= MAX_SEED:
        raise Bad("種子太大了。")
    s["seed"] = str(seed)
    s["seed_mode"] = "fixed" if s["seed_mode"] == "fixed" else "random"
    s["builder"] = builder(raw.get("builder"))
    prefix = s["prefix"].strip().replace("\\", "/")
    if not prefix or prefix.startswith("/") or ".." in prefix or re.search(r'[<>"|?*]|^[A-Za-z]:', prefix):
        raise Bad("「檔名格式」只能是 output 裡面的位置，不能有 .. 或特殊符號。")
    s["prefix"] = prefix
    if (s["i2i"] or s["from_image"] or not s["pass1"]) and not s["image"]:
        raise Bad("你開了要用參考圖的功能，但還沒放圖片。")
    return s


def builder(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    state = {}
    for key, item in (raw.get("state") or {}).items():
        if isinstance(item, dict) and (item.get("enabled") or item.get("weight", 1) != 1 or item.get("pins")):
            key = str(key)[:200]
            state[key] = {"enabled": bool(item.get("enabled")), "weight": number(item.get("weight", 1), -10, 10, "選詞權重")}
            pins = item.get("pins")
            if isinstance(pins, dict) and key.endswith("/wildcards"):
                pins = {str(int(i)): text(v)[:300] for i, v in list(pins.items())[:40] if str(i).isdecimal() and isinstance(v, str) and v}
                if pins:
                    state[key]["pins"] = pins
    return {"style": "Natural Language" if raw.get("style") == "Natural Language" else "Booru",
            "budget": int(number(raw.get("budget", 200), 1, 10000, "字數上限")), "state": state,
            "seed": int(number(raw.get("seed", 0), 0, 2**32 - 1, "選詞種子")),
            "reroll": int(number(raw.get("reroll", 0), 0, 2**31 - 1, "重抽次數")), "fresh": bool(raw.get("fresh", True))}


def menu_item(item: Any) -> dict[str, Any]:
    row = lora_row(item)
    return {"id": re.sub(r"\W", "", text(item.get("id"), 40)), "name": row["name"].strip() or row["lora"], "group": text(item.get("group"), 40).strip(),
            "note": text(item.get("note"), 1000), "lora": row["lora"], "weight": row["weight"], "trigger": row["trigger"], "passes": row["passes"]}


def change_menu(menu: dict[str, Any], change: dict[str, Any], new_id: str) -> dict[str, Any]:
    """One change to the categories and remembered values of single LoRAs. Single changes, so two open pages do not overwrite each other."""
    groups, items = list(menu["groups"]), list(menu["items"])
    kind = change.get("do")
    name, old = text(change.get("name"), 40).strip(), text(change.get("old"), 40)
    if kind == "save":
        item = menu_item(change["item"])
        known = [i["id"] for i in items]
        if item["id"] in known:
            items[known.index(item["id"])] = item
        else:
            items.append({**item, "id": new_id})
        name = item["group"]
    elif kind == "remove":
        items = [i for i in items if i["id"] != change.get("id")]
    elif kind == "rename group" and name:
        groups = [name if g == old else g for g in groups]
        items = [{**i, "group": name} if i["group"] == old else i for i in items]
    elif kind == "remove group":
        groups = [g for g in groups if g != old]
        items = [{**i, "group": ""} if i["group"] == old else i for i in items]
        name = ""
    elif kind != "add group":
        raise Bad("不認得這個動作。")
    if name:
        groups.append(name)
    return {"groups": list(dict.fromkeys(groups)), "items": items}


def change_sets(sets: list[dict[str, Any]], change: dict[str, Any], new_id: str) -> list[dict[str, Any]]:
    """The user's menus: several LoRAs with their weights and a prompt, used together."""
    if change.get("do") == "remove":
        return [s for s in sets if s["id"] != change.get("id")]
    if change.get("do") != "save":
        raise Bad("不認得這個動作。")
    raw = change["item"]
    name = text(raw.get("name"), 60).strip()
    if not name:
        raise Bad("請填選單的名稱。")
    rows = [lora_row(r) for r in (raw.get("loras") or [])[:50]]
    item = {"name": name, "prompt": text(raw.get("prompt"), 8000).strip(),
            "loras": [{k: r[k] for k in ("lora", "name", "weight", "trigger", "passes")} for r in rows]}
    if not rows and not item["prompt"]:
        raise Bad("請至少勾一個 LoRA，或寫提示詞。")
    if any(s["id"] == raw.get("id") for s in sets):
        return [{"id": s["id"], **item} if s["id"] == raw["id"] else s for s in sets]
    return [*sets, {"id": new_id, **item}]


def change_presets(presets: list[dict[str, Any]], change: dict[str, Any]) -> list[dict[str, Any]]:
    """Saved settings; the name decides which one is replaced."""
    name = text(change.get("name"), 60).strip()
    if not name:
        raise Bad("請填名稱。")
    if change.get("do") == "remove":
        return [p for p in presets if p["name"] != name]
    if not isinstance(change.get("settings"), dict):
        raise Bad("沒有收到設定。")
    new = {"name": name, "settings": change["settings"]}
    return [new if p["name"] == name else p for p in presets] if any(p["name"] == name for p in presets) else [*presets, new]
