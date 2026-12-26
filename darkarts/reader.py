"""Reads the settings back out of a picture file: made here, on ComfyUI's canvas, or by another program."""
from __future__ import annotations

import io
import json
import re
from typing import Any

from PIL import Image

from . import graph, settings

FORMATS = {"PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp"), "JPEG": ("jpg", "image/jpeg")}
MAX_PIXELS = 120_000_000


def tags(im: Image.Image) -> dict[str, str]:
    """All texts in the file by name; WebP keeps them as "name:{json}" in EXIF, PNG as text fields."""
    out = {k: v for k, v in im.info.items() if isinstance(v, str)}
    exif = im.getexif()
    values = [*exif.items(), *exif.get_ifd(0x8769).items()]
    for tag, value in values:
        if isinstance(value, bytes):
            value = value[8:].decode("utf-16" if value[:7] == b"UNICODE" and b"\0" in value[8:40] else "utf-8", "replace")
        if not isinstance(value, str):
            continue
        match = re.match(r"(\w{1,40}):\s*(?=[{\[])", value)
        if match:
            out.setdefault(match.group(1), value[match.end():])
        elif tag in (0x9286, 0x010E):
            out.setdefault("parameters", value)
    return out


def loads(text: str | None) -> Any:
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def loose(raw: dict[str, Any]) -> dict[str, Any]:
    """Keeps every value that makes sense and the author's value for the rest. A file can hold anything."""
    s = json.loads(json.dumps(graph.DEFAULTS))
    for key, default in graph.DEFAULTS.items():
        value = raw.get(key)
        if value is None:
            continue
        if key in settings.NUMBERS:
            try:
                value = settings.number(value, *settings.NUMBERS[key], key)
            except settings.Bad:
                continue
            s[key] = int(value) if key in settings.WHOLE else value
        elif isinstance(default, bool):
            s[key] = value is True
        elif isinstance(default, str) and isinstance(value, (str, int)):
            s[key] = settings.text(value)
    size = raw.get("image_size")
    if isinstance(size, list) and len(size) == 2 and all(isinstance(x, int) and 0 < x < 100000 for x in size):
        s["image_size"] = size
    for row in raw.get("loras") or [] if isinstance(raw.get("loras"), list) else []:
        try:
            s["loras"].append(settings.lora_row(row))
        except (settings.Bad, TypeError, ValueError):
            continue
    try:
        s["builder"] = settings.builder(raw.get("builder"))
    except (settings.Bad, TypeError, ValueError, AttributeError):
        pass
    s["seed"] = s["seed"] if s["seed"].isdigit() and int(s["seed"]) <= graph.MAX_SEED else "0"
    s["seed_mode"] = "fixed" if s["seed_mode"] == "fixed" else "random"
    return s


def from_prompt(p: dict[str, Any]) -> dict[str, Any] | None:
    """The opposite of graph.build(). None when the picture comes from another workflow."""
    def get(node: str, name: str, default: Any = None) -> Any:
        value = ((p.get(node) or {}).get("inputs") or {}).get(name, default)
        return default if isinstance(value, list) else value

    sub = graph.SUB
    same = [sub + "488", sub + "264", sub + "285", sub + "807", "144", "884", "872"]
    if any(not isinstance(p.get(n), dict) or p[n].get("class_type") != graph.TEMPLATE[n]["class_type"] for n in same):
        return None
    raw: dict[str, Any] = {
        "prompt": get("144", "value"), "negative": get("145", "value"), "seed": get("884", "seed_value"),
        "model": get(sub + "488", "unet_name"), "clip": get(sub + "264", "clip_name"), "clip_type": get(sub + "264", "type"),
        "vae": get(sub + "285", "vae_name"), "steps": get(sub + "263", "value"), "cfg": get(sub + "239", "value"),
        "sampler": get(sub + "248", "sampler_name"), "refine": get(sub + "271", "value"), "refine_scale": get(sub + "733", "value"),
        "resolution": get(sub + "807", "resolution_preset"), "from_image": get(sub + "807", "scale_from_image"),
        "aspect": get(sub + "807", "aspect_preset_when_not_image"), "swap": get(sub + "807", "swap_aspect_when_not_image"),
        "rtx_denoise": get(sub + "257", "denoise"), "rtx_deblur": get(sub + "257", "deblur"), "rtx_scale": get(sub + "257", "scale"),
        "upmodel_name": get(sub + "265", "model_name"), "i2i": get(sub + "299", "value"), "i2i_strength": get(sub + "298", "value"),
        "scheduler": next((get(sub + n, "scheduler") for n in ("241", "249", "255") if sub + n in p), None),
        "lora_type": get("872", "model_type"), "lora_cache": get("872", "use_cache"),
        "format": get("361", "file_format"), "compression": get("361", "compression"), "prefix": get("361", "filename_prefix"),
    }
    for switch, nodes in graph.OFF.items():
        raw[switch] = sub + nodes[0] in p
    if raw["i2i"] or raw["from_image"] or not raw["pass1"]:
        raw["image"] = get("230", "image")
    rows: dict[str, dict[str, Any]] = {}
    for index, node in enumerate(("872", "873", "874")):
        stack = loads(get(node, "stack_data"))
        for row in stack if isinstance(stack, list) else []:
            name = row.get("lora") if isinstance(row, dict) else None
            if not name or name == "None" or not row.get("on"):
                continue
            entry = rows.setdefault(name, {"lora": name, "on": True, "passes": [False] * 3, "each": [1, 1, 1], "vs": row.get("vs", 1), "as": row.get("as", 1)})
            entry["passes"][index], entry["each"][index] = True, row.get("str", 1)
    for entry in rows.values():
        used = [w for w, on in zip(entry["each"], entry["passes"]) if on]
        entry["weight"] = used[0]
        if len(set(used)) == 1:
            del entry["each"]
    raw["loras"] = list(rows.values())
    state = loads(get("854", "selection_state"))
    raw["builder"] = {"style": get("854", "style"), "seed": get("854", "seed", 0), "reroll": get("854", "reroll", 0),
                      "budget": get("854", "token_budget", 200), "state": state if isinstance(state, dict) else {}, "fresh": False}
    return raw


def from_parameters(text: str) -> dict[str, Any]:
    """The common text format: prompt, "Negative prompt:", then "Steps: 20, Sampler: …"."""
    head, mark, tail = text.partition("\nSteps:")
    if not mark and text.startswith("Steps:"):
        head, tail = "", text[6:]
    positive, _, negative = head.partition("Negative prompt:")
    facts = dict(re.findall(r"([A-Za-z][A-Za-z ]*): ([^,\n]+)", "Steps:" + tail)) if tail else {}
    return {"prompt": positive.strip(), "negative": negative.strip(), "steps": facts.get("Steps"),
            "cfg": facts.get("CFG scale"), "seed": (facts.get("Seed") or "").strip() or None}


def read(data: bytes) -> dict[str, Any]:
    """found: "all" (every setting), "text" (another program: only words and a few numbers) or "none"."""
    with Image.open(io.BytesIO(data)) as im:
        if im.format not in FORMATS or im.width * im.height > MAX_PIXELS:
            raise ValueError("format")
        found = tags(im)
        ending, kind = FORMATS[im.format]
        size = im.size
        im.load()
    out: dict[str, Any] = {"ending": ending, "kind": kind, "width": size[0], "height": size[1], "id": "", "found": "none",
                           "positive": "", "negative": ""}
    text = found.get("parameters", "")
    if text:
        plain = from_parameters(text)
        out.update(positive=plain["prompt"], negative=plain["negative"])
    own = loads(found.get("darkarts"))
    prompt = loads(found.get("prompt"))
    raw = own["settings"] if isinstance(own, dict) and isinstance(own.get("settings"), dict) else None
    if raw is not None:
        out["id"] = re.sub(r"[^0-9a-f-]", "", str(own.get("id", "")))[:36]
        out["positive"] = settings.text(own.get("positive")) or out["positive"]
        out["negative"] = settings.text(own.get("negative")) or out["negative"]
    elif isinstance(prompt, dict):
        raw = from_prompt(prompt)
    if raw is not None:
        out["found"] = "all"
    elif text:
        raw, out["found"] = plain, "text"
    out["settings"] = loose(raw or {})
    out["positive"] = out["positive"] or out["settings"]["prompt"]
    out["negative"] = out["negative"] or out["settings"]["negative"]
    return out
