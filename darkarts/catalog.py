"""What is installed: models, LoRAs and the allowed values, asked from ComfyUI and its LoRA Manager."""
from __future__ import annotations

import asyncio
import re
from typing import Any

LISTS = {
    "clip": ("CLIPLoader", "clip_name"), "clip_type": ("CLIPLoader", "type"), "vae": ("VAELoader", "vae_name"),
    "model": ("UNETLoader", "unet_name"), "sampler": ("KSamplerSelect", "sampler_name"),
    "scheduler": ("BasicScheduler", "scheduler"), "upmodel_name": ("UpscaleModelLoader", "model_name"),
    "resolution": ("DaSiWa_ResolutionScaleCalculator", "resolution_preset"),
    "aspect": ("DaSiWa_ResolutionScaleCalculator", "aspect_preset_when_not_image"),
    "lora_type": ("DaSiWa_LTX2LoraLoader", "model_type"), "format": ("DaSiWa_MetadataImageSaver", "file_format"),
    "lora": ("LoraLoader", "lora_name"),
}
NEEDED = {"DaSiWa_WildcardPresetPromptBuilder": "ComfyUI-DaSiWa-Nodes", "DaSiWa_RTX_UpscalerRefiner": "ComfyUI-DaSiWa-Nodes"}


def family(name: str, base: str = "") -> str:
    text = f"{base} {name}".lower()
    if re.search(r"krea[ _-]?2|kera2", text):
        return "krea2"
    if "anima" in re.sub(r"animat\w*", "", text):
        return "anima"
    return "other"


def norm(path: str) -> str:
    return path.replace("\\", "/").lower()


def label(name: str) -> str:
    """The file name without folder, ending and technical suffix."""
    plain = re.split(r"[\\/]", name)[-1].rsplit(".", 1)[0]
    return re.sub(r"(__clean)?[_-](int8|fp8|fp16|bf16)(?![a-z])[\w-]*$", "", plain, flags=re.I) or plain


def choices(info: dict[str, Any], node: str, name: str) -> list[str]:
    spec = info.get(node, {}).get("input", {})
    value = (spec.get("required", {}).get(name) or spec.get("optional", {}).get(name) or [[]])
    if isinstance(value[0], list):
        return value[0]
    return (value[1] or {}).get("options", []) if len(value) > 1 else []


class Catalog:
    def __init__(self, comfy: Any):
        self.comfy = comfy
        self.options: dict[str, list[str]] = {}
        self.models: list[dict[str, Any]] = []
        self.loras: list[dict[str, Any]] = []
        self.library: dict[str, Any] = {}
        self.previews: dict[str, str] = {}
        self.missing: list[str] = []
        self.lock = asyncio.Lock()

    async def load(self, force: bool = False) -> None:
        async with self.lock:
            if self.options and not force:
                return
            nodes = sorted({n for n, _ in LISTS.values()} | set(NEEDED))
            answers = await asyncio.gather(*(self.comfy.get(f"/object_info/{n}") for n in nodes))
            info: dict[str, Any] = {}
            for answer in answers:
                info.update(answer or {})
            options = {key: choices(info, *where) for key, where in LISTS.items()}
            self.missing = sorted({pack for node, pack in NEEDED.items() if node not in info})
            library, details, checkpoints = await asyncio.gather(
                self._library(), self._manager("loras"), self._manager("checkpoints"))
            previews: dict[str, str] = {}
            self.models = [self._entry("m", n, checkpoints, previews) for n in options["model"]]
            self.loras = [self._entry("l", n, details, previews) for n in options["lora"]]
            self.previews, self.library, self.options = previews, library, options

    async def _library(self) -> dict[str, Any]:
        try:
            return (await self.comfy.get("/dasiwa/wildcard-preset-prompt-builder/library")).get("categories") or {}
        except Exception:
            return {}

    async def _manager(self, kind: str) -> dict[str, dict[str, Any]]:
        """LoRA Manager is optional: without it the page has no preview pictures and no trigger words."""
        found: dict[str, dict[str, Any]] = {}
        try:
            page = pages = 1
            while page <= pages:
                answer = await self.comfy.get(f"/api/lm/{kind}/list?page={page}&page_size=100")
                pages = answer.get("total_pages") or 1
                for item in answer.get("items", []):
                    found[norm(item.get("file_path", ""))] = item
                page += 1
        except Exception:
            pass
        return found

    @staticmethod
    def _entry(kind: str, name: str, details: dict[str, dict[str, Any]], previews: dict[str, str]) -> dict[str, Any]:
        tail = "/" + norm(name)
        item = next((v for k, v in details.items() if k.endswith(tail)), None)
        if item is None:   # LoRA Manager lists a file that exists twice only once
            file = "/" + tail.rsplit("/", 1)[-1]
            item = next((v for k, v in details.items() if k.endswith(file)), {})
        civitai = item.get("civitai") or {}
        if item.get("preview_url"):
            previews[kind + name] = item["preview_url"]
        base = item.get("base_model") or ""
        folder = re.split(r"[\\/]", name)[:-1]
        return {"name": name, "label": label(name), "title": item.get("model_name") or label(name), "folder": "/".join(folder),
                "base": "" if base == "Unknown" else base, "family": family(name, base),
                "turbo": "turbo" in f"{name} {base}".lower(),
                "words": [w.strip().strip(",") for w in civitai.get("trainedWords") or [] if w and w.strip()],
                "preview": bool(item.get("preview_url")), "adult": (item.get("preview_nsfw_level") or 0) >= 4}
