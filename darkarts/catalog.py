"""What is installed: models, LoRAs and the allowed values, asked from ComfyUI and its LoRA Manager Plus."""
from __future__ import annotations

import asyncio
import re
import time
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
MANAGER = "/api/lmp/"      # LoRA Manager Plus, the node pack ComfyUI-CivitAI-Manager-Plus
ADULT = 4                  # CivitAI's level of a picture from which it is blurred


def is_anima(name: str, base: str = "") -> bool:
    """This page is for Anima only. LoRA Manager Plus' base model decides; without one, the folder or file name does."""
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
        self.manager = ""      # LoRA Manager Plus: "ok", "none" (not installed), "login" (it wants a password), "busy" (it still reads the files) or "" (not asked yet)
        self.lock = asyncio.Lock()

    async def load(self, force: bool = False, wait: float = 15) -> None:
        """`wait`: seconds for LoRA Manager Plus to finish reading the model folders."""
        if self.options and not force:      # also while the lists are being read again
            return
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
                self._library(), self._manager("loras", wait), self._manager("diffusion_models", wait))
            self.manager = max(details[0], checkpoints[0], key=("ok", "busy", "none", "login").index)
            previews: dict[str, str] = {}
            for kind, key, known in (("m", "model", checkpoints[1]), ("l", "lora", details[1])):
                found = [e for e in (self._entry(kind, n, known, previews) for n in options[key]) if is_anima(e["name"], e["base"])]
                options[key] = [e["name"] for e in found]
                setattr(self, key + "s", found)
            options["clip"] = only(options["clip"], r"qwen_?3_0?\.?6b")
            options["vae"] = only(options["vae"], r"qwen_image_vae|wan_?2\.1_vae")
            self.previews, self.library, self.options = previews, library, options

    async def rescan(self) -> None:
        """Lets LoRA Manager Plus look for new files first; _manager() waits until it has."""
        async def one(kind: str) -> None:
            try:
                await self.comfy.post(f"{MANAGER}scan", {"category": kind}, {"X-LMP": "1"})
            except ComfyError:
                pass     # it is optional; the file lists are read from ComfyUI itself
        await asyncio.gather(one("loras"), one("diffusion_models"))

    async def _library(self) -> dict[str, Any]:
        try:
            return (await self.comfy.get("/dasiwa/wildcard-preset-prompt-builder/library")).get("categories") or {}
        except Exception:
            return {}

    async def _manager(self, kind: str, wait: float) -> tuple[str, dict[str, dict[str, Any]]]:
        """LoRA Manager Plus is optional: without it the page has no preview pictures and no trigger words."""
        found: dict[str, dict[str, Any]] = {}
        page = pages = 1
        state = "ok"
        until = time.monotonic() + wait
        try:
            while page <= pages:
                answer = await self.comfy.get(f"{MANAGER}models?category={kind}&sort=name&order=asc&page_size=200&page={page}")
                if answer["scanning"] and time.monotonic() < until:
                    page = 1
                    await asyncio.sleep(.25)
                    continue
                if answer["scanning"]:
                    state = "busy"
                pages = answer["pages"]
                for item in answer["items"]:
                    name = norm(f"{item['folder']}/{item['file_name']}".lstrip("/"))
                    if name not in found or item["root_index"] < found[name]["root_index"]:       # ComfyUI takes the first folder, too
                        found[name] = item
                page += 1
        except ComfyError as error:
            return "login" if error.status == 401 else "none", {}
        except (KeyError, TypeError, ValueError):      # another program answers there
            return "none", {}
        return state, found

    @staticmethod
    def _entry(kind: str, name: str, details: dict[str, dict[str, Any]], previews: dict[str, str]) -> dict[str, Any]:
        item = details.get(norm(name))
        if item is None:       # a file that two paths lead to is listed under one of them only
            same = [v for k, v in details.items() if k.rsplit("/", 1)[-1] == norm(name).rsplit("/", 1)[-1]]
            item = same[0] if len(same) == 1 else {}
        preview = item.get("preview") or {}
        picture = preview.get("full_url" if preview.get("type") == "video" else "url")       # a small still picture, but a video plays on the page
        if picture:
            previews[kind + name] = MANAGER + picture
        folder = re.split(r"[\\/]", name)[:-1]
        title = item.get("title")
        return {"name": name, "label": label(name), "title": title if title and title != item["name"] else label(name), "folder": "/".join(folder),
                "base": item.get("base_model") or "",
                "words": [w.strip().strip(",") for w in item.get("trigger_words") or [] if w and w.strip()],
                "preview": bool(picture), "adult": (item.get("nsfw_level") or 0) >= ADULT}
