"""Turns the page's settings into exactly what ComfyUI itself sends for this workflow.

`template_api.json` is what ComfyUI sent with every switch on. A switch that is off removes nodes, the same way
the workflow's own status switches do; tests/test_graph.py compares all 64 combinations with recorded ones.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

HERE = Path(__file__).parents[1] / "workflow"     # the author's work, GPL-3.0; see the README there
TEMPLATE = json.loads((HERE / "template_api.json").read_text(encoding="utf-8"))
WORKFLOW = json.loads((HERE / "DaSiWa DarkArts C-TI2I-33.json").read_text(encoding="utf-8"))
SUB = "290:"
SLOTS = 10
MAX_SEED = 2**64 - 1
CHECKPOINT = "CheckpointLoaderSimple"

# The author's own values.
DEFAULTS: dict[str, Any] = {
    "prompt": "", "negative": "",
    "model": "anima\\DaSiWa-ANIMA-ObsidianArchives-v2_int8_row-wise_convrot_runtime.safetensors",
    "clip": "anima\\qwen_3_06b_base.safetensors", "clip_type": "qwen_image", "vae": "qwen_image_vae.safetensors",
    "attention": True,
    "steps": 40, "cfg": 3.5, "sampler": "er_sde", "scheduler": "simple",
    "resolution": "0.83 MP - HD", "aspect": "3:4 - Photo", "swap": False, "from_image": False,
    "pass1": True, "pass2": True, "pass3": False, "refine": 0.3, "refine_scale": 1.3,
    "upmodel": False, "upmodel_name": "2x-AnimeSharpV4_RCAN.safetensors",
    "rtx": True, "rtx_denoise": False, "rtx_deblur": False, "rtx_scale": 2.0,
    "i2i": False, "i2i_strength": 0.4, "image": "", "image_size": None,
    "loras": [], "lora_type": "Basic", "lora_cache": False,
    "seed_mode": "random", "seed": "0",
    "builder": {"style": "Booru", "budget": 200, "state": {}, "seed": 0, "reroll": 0, "fresh": True},
    "format": "webp", "compression": 15, "prefix": "image/%date:yyyy-MM-dd%/%date:hhmmss%", "keep_steps": False, "autosave": False,
}

# What the page itself starts with (the owner's choice for anime style); everything else is as above.
START: dict[str, Any] = {
    "model": "anima\\anime\\Screen-chanTV_merge_Anima-v2.0.safetensors", "steps": 30, "cfg": 5.0,
    "prompt": "newest, very awa, masterpiece, high quality, high resolution, amazing quality, best quality, good lighting, detailed eyes, "
              "anime coloring, anime screencap, ",
    "negative": "worst quality, bad quality, low quality, lowres, scan artifacts, jpeg artifacts, sketch, artifacts, signature, username, text, logo, "
                "bad anatomy, artist name, artist logo, extra limbs, extra digit, extra legs, extra arms, 3D, realistic",
    "loras": [{"lora": "Anima\\anime\\BAS5.safetensors", "name": "BAS5", "on": True, "weight": 0.6, "trigger": "", "use_trigger": True,
               "passes": [True, True, True]}],
    "upmodel": True, "rtx": False,      # the picture model keeps thin lines cleaner than RTX
}

OFF = {
    "pass1": ["237", "238", "241", "279"],
    "pass2": ["269", "247", "246", "278", "829", "249", "250", "827", "262"],
    "pass3": ["267", "251", "255", "256", "253", "252", "281", "834", "830"],
    "upmodel": ["272", "265"], "rtx": ["257"], "attention": ["878"],
}
# Output node -> what the picture is.
OUTPUTS = {"363": "pass1", "364": "pass2", "365": "pass3", "361": "final"}


def lora_stacks(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """One list per pass. A LoRA has one strength, or its own strength in each pass."""
    stacks = []
    for index in range(3):
        stack = []
        for row in rows:
            if row["on"] and row["passes"][index]:
                each = row.get("each")
                stack.append({"on": True, "lora": row["lora"], "str": each[index] if each else row["weight"],
                              "vs": row.get("vs", 1), "as": row.get("as", 1)})
        while len(stack) < SLOTS:
            stack.append({"on": True, "lora": "None", "str": 1, "vs": 1, "as": 1})
        stacks.append(stack)
    return stacks


def build(s: dict[str, Any], seed: int, image: str, checkpoint: bool = False) -> dict[str, Any]:
    """checkpoint: the model is in ComfyUI's checkpoints folder. "Load Checkpoint" gives the same model from the same file."""
    p = copy.deepcopy(TEMPLATE)

    def put(node: str, **values: Any) -> None:
        p[node]["inputs"].update(values)

    b = s["builder"]
    put("144", value=s["prompt"])
    put("145", value=s["negative"])
    put("230", image=image)
    put("854", style=b["style"], seed=b["seed"], token_budget=b["budget"], reroll=b["reroll"], auto_reroll=False,
        selection_state=json.dumps(b["state"], ensure_ascii=False, separators=(",", ":")))
    for node, stack in zip(("872", "873", "874"), lora_stacks(s["loras"])):
        put(node, stack_data=json.dumps(stack, ensure_ascii=False, separators=(",", ":")),
            model_type=s["lora_type"], use_cache=s["lora_cache"])
    put("884", seed_value=seed, seed_control_state=json.dumps(
        {"mode": "fixed", "last_seed": str(seed), "recent": [str(seed)]}, separators=(",", ":")))
    for node, role in OUTPUTS.items():
        put(node, filename_prefix=s["prefix"], file_format=s["format"], compression=s["compression"],
            save_output=s["autosave"] and (role == "final" or s["keep_steps"]))

    put(SUB + "239", value=s["cfg"])
    put(SUB + "263", value=s["steps"])
    put(SUB + "271", value=s["refine"])
    put(SUB + "733", value=s["refine_scale"])
    put(SUB + "248", sampler_name=s["sampler"])
    for node in ("241", "249", "255"):
        put(SUB + node, scheduler=s["scheduler"])
    put(SUB + "807", resolution_preset=s["resolution"], scale_from_image=s["from_image"],
        aspect_preset_when_not_image=s["aspect"], swap_aspect_when_not_image=s["swap"])
    put(SUB + "257", denoise=s["rtx_denoise"], deblur=s["rtx_deblur"], scale=s["rtx_scale"])
    put(SUB + "265", model_name=s["upmodel_name"])
    if checkpoint:
        p[SUB + "488"] = {"inputs": {"ckpt_name": s["model"]}, "class_type": CHECKPOINT, "_meta": {"title": "Load Checkpoint"}}
    else:
        put(SUB + "488", unet_name=s["model"])
    put(SUB + "264", clip_name=s["clip"], type=s["clip_type"])
    put(SUB + "285", vae_name=s["vae"])
    put(SUB + "299", value=s["i2i"])
    put(SUB + "298", value=s["i2i_strength"])

    def drop(node: str, *names: str) -> None:
        for name in names:
            p[node]["inputs"].pop(name, None)

    for switch, nodes in OFF.items():
        if not s[switch]:
            for node in nodes:
                del p[SUB + node]
    if not s["pass1"]:
        drop("363", "images")
        put(SUB + "892", switch=False)
        put(SUB + "891", switch=False)
        put(SUB + "889", switch=False)
        drop(SUB + "889", "on_true")
        put(SUB + "360", node_latent=[SUB + "289", 0])
        drop(SUB + "360", "node_sigmas")
    if not s["pass2"]:
        drop("364", "images")
        put(SUB + "900", switch=False)
        drop(SUB + "900", "on_true")
    if not s["pass3"]:
        drop("365", "images")
        put(SUB + "901", switch=False)
        drop(SUB + "901", "on_true")
    if not s["upmodel"]:
        put(SUB + "902", switch=False, on_true=[SUB + "901", 0])
    if not s["rtx"]:
        put("361", images=[SUB + "902", 0])
    if not s["attention"]:
        put(SUB + "883", model=[SUB + "488", 0])
    return p


def workflow(s: dict[str, Any], prompt: dict[str, Any]) -> dict[str, Any]:
    """The canvas version with the same values. It is saved inside the picture, so the picture can be dragged into ComfyUI."""
    w = copy.deepcopy(WORKFLOW)
    nodes = {str(n["id"]): n for n in w["nodes"]}

    def fill(node: str, values: dict[str, Any]) -> None:
        n = nodes[node]
        named = n.get("widgets_values_named") or {}
        order = list(named)
        for name, value in values.items():
            if name in named:
                named[name] = value
                n["widgets_values"][order.index(name)] = value

    for node in ("144", "145", "230", "854", "872", "873", "874", "884", "361", "363", "364", "365"):
        fill(node, {k: v for k, v in prompt[node]["inputs"].items() if not isinstance(v, list)})
    fill("361", {"save_output": True})   # on the canvas the workflow saves its result, as the author made it
    fill("854", {"control_after_generate": "fixed"})
    fill("290", {
        "scheduler": s["scheduler"], "sampler_name": s["sampler"], "value": s["cfg"], "value_1": s["steps"],
        "value_2": s["refine"], "value_3": s["refine_scale"], "resolution_preset": s["resolution"],
        "scale_from_image": s["from_image"], "aspect_preset_when_not_image": s["aspect"],
        "swap_aspect_when_not_image": s["swap"], "enabled_5": s["pass1"], "enabled_1": s["pass2"],
        "enabled_2": s["pass3"], "enabled_3": s["upmodel"], "enabled_4": s["rtx"], "denoise": s["rtx_denoise"],
        "deblur": s["rtx_deblur"], "scale": s["rtx_scale"], "model_name": s["upmodel_name"], "unet_name": s["model"],
        "clip_name": s["clip"], "vae_name": s["vae"], "value_4": s["i2i"], "value_5": s["i2i_strength"],
        "type": s["clip_type"], "enabled": s["attention"],
    })
    if prompt[SUB + "488"]["class_type"] == CHECKPOINT:       # its first output is the model, too; the box outside keeps its name
        n = next(n for g in w["definitions"]["subgraphs"] for n in g["nodes"] if n["id"] == 488)
        name = {"localized_name": "ckpt_name", "name": "ckpt_name", "widget": {"name": "ckpt_name"}}
        n.update(type=CHECKPOINT, inputs=[{**n["inputs"][0], **name}], widgets_values=[s["model"]], widgets_values_named={"ckpt_name": s["model"]},
                 outputs=n["outputs"] + [{"localized_name": x, "name": x, "type": x, "links": None} for x in ("CLIP", "VAE")])
        n["properties"]["Node name for S&R"] = CHECKPOINT
    return w


def stages(s: dict[str, Any]) -> list[dict[str, Any]]:
    """The steps a run goes through, with a rough share of the time, for the progress bar."""
    refine = max(1, math.floor(s["steps"] * s["refine"] + 0.5)) * s["refine_scale"] ** 2
    out = []
    if s["pass1"]:
        out.append({"node": SUB + "237", "label": "畫圖", "weight": s["steps"]})
    if s["pass2"]:
        out.append({"node": SUB + "250", "label": "精修", "weight": refine})
    if s["pass3"]:
        out.append({"node": SUB + "256", "label": "再次精修", "weight": refine})
    if s["upmodel"]:
        out.append({"node": SUB + "272", "label": "模型放大", "weight": 4})
    if s["rtx"]:
        out.append({"node": SUB + "257", "label": "RTX 放大", "weight": 3})
    return out
