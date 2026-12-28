"""What is installed: models, LoRAs and the allowed values, asked from ComfyUI and its LoRA Manager."""
from __future__ import annotations

import asyncio
import re
from typing import Any

from .comfy import ComfyError

LISTS = {
    "clip": ("CLIPLoader", "clip_name"), "clip_type": ("CLIPLoader", "type"), "vae": ("VAELoader", "vae_name"),
    "model": ("UNETLoader", "unet_name"), "sampler": ("KSamplerSelect", "sampler_name"),
    "scheduler": ("BasicScheduler", "scheduler"), "upmodel_name": ("UpscaleModelLoader", "model_name"),
    "resolution": ("DaSiWa_ResolutionScaleCalculator", "resolution_preset"),
    "aspect": ("DaSiWa_ResolutionScaleCalculator", "aspect_preset_when_not_image"),
    "lora_type": ("DaSiWa_LTX2LoraLoader", "model_type"), "format": ("DaSiWa_MetadataImageSaver", "file_format"),
    "lora": ("LoraLoader", "lora_name"),
}
NEEDED = {"DaSiWa_WildcardPresetPromptBuilder": "ComfyUI-DaSiWa-Nodes", "DaSiWa_RTX_UpscalerRefiner": "ComfyUI-DaSiWa-Nodes",
          "ModelPatchTorchSettings": "ComfyUI-KJNodes"}


def is_anima(name: str, base: str = "") -> bool:
    """This page is for Anima only. LoRA Manager's base model decides; without one, the folder or file name does."""
    return "anima" in re.sub(r"animat\w*", "", (base or name).lower())


def only(files: list[str], pattern: str) -> list[str]:
    """The files that work with Anima. All of them if none is recognised, so that nothing gets stuck."""
    return [f for f in files if re.search(pattern, f, re.I)] or files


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
                if not isinstance(answer or {}, dict):
                    raise ComfyError("設定的位址有回應，但不是 ComfyUI。請到「設定」頁檢查「ComfyUI 連線」。")
                info.update(answer or {})
            options = {key: choices(info, *where) for key, where in LISTS.items()}
            self.missing = sorted({pack for node, pack in NEEDED.items() if node not in info})
            library, details, checkpoints = await asyncio.gather(
                self._library(), self._manager("loras"), self._manager("checkpoints"))
            previews: dict[str, str] = {}
            for kind, key, known in (("m", "model", checkpoints), ("l", "lora", details)):
                found = [e for e in (self._entry(kind, n, known, previews) for n in options[key]) if is_anima(e["name"], e["base"])]
                options[key] = [e["name"] for e in found]
                setattr(self, key + "s", found)
            options["clip"] = only(options["clip"], r"qwen_?3_0?\.?6b")
            options["vae"] = only(options["vae"], r"qwen_image_vae|wan_?2\.1_vae")
            self.previews, self.library, self.options = previews, library, options

    async def rescan(self) -> None:
        """Lets LoRA Manager look for new files first, so that they come with name, picture and trigger words."""
        async def one(kind: str) -> None:
            try:
                await self.comfy.get(f"/api/lm/{kind}/scan", 120)
            except Exception:
                pass     # it is optional; the file lists are read from ComfyUI itself
        await asyncio.gather(one("loras"), one("checkpoints"))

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
        base = "" if item.get("base_model") == "Unknown" else item.get("base_model") or ""
        folder = re.split(r"[\\/]", name)[:-1]
        return {"name": name, "label": label(name), "title": item.get("model_name") or label(name), "folder": "/".join(folder),
                "base": base,
                "words": [w.strip().strip(",") for w in civitai.get("trainedWords") or [] if w and w.strip()],
                "preview": bool(item.get("preview_url")), "adult": (item.get("preview_nsfw_level") or 0) >= 4}
