"""What is installed: models, LoRAs and the allowed values, asked from ComfyUI and its LoRA manager."""
from __future__ import annotations

import asyncio
import re
import time
from contextlib import suppress
from typing import Any

from .comfy import MANAGER, ComfyError

LISTS = {
    "clip": ("CLIPLoader", "clip_name"), "clip_type": ("CLIPLoader", "type"), "vae": ("VAELoader", "vae_name"),
    "model": ("UNETLoader", "unet_name"), "sampler": ("KSamplerSelect", "sampler_name"),
    "scheduler": ("BasicScheduler", "scheduler"), "upmodel_name": ("UpscaleModelLoader", "model_name"),
    "resolution": ("DaSiWa_ResolutionScaleCalculator", "resolution_preset"),
    "aspect": ("DaSiWa_ResolutionScaleCalculator", "aspect_preset_when_not_image"),
    "lora_type": ("DaSiWa_LTX2LoraLoader", "model_type"), "format": ("DaSiWa_MetadataImageSaver", "file_format"),
    "lora": ("LoraLoader", "lora_name"), "checkpoint": ("CheckpointLoaderSimple", "ckpt_name"),
}
NEEDED = {"DaSiWa_WildcardPresetPromptBuilder": "ComfyUI-DaSiWa-Nodes", "DaSiWa_RTX_UpscalerRefiner": "ComfyUI-DaSiWa-Nodes",
          "ModelPatchTorchSettings": "ComfyUI-KJNodes"}
OLDER = "/api/lm/"         # ComfyUI-Lora-Manager, asked when LoRA Manager Plus is not there or has a password
OLD_KIND = {"loras": "loras", "diffusion_models": "checkpoints", "checkpoints": "checkpoints"}       # its checkpoints are those of both folders
STATES = ("ok", "old", "busy", "none", "login")
PARTS = ("lists", "library", "manager")
ADULT = 4                  # CivitAI's level of a picture from which it is blurred


def is_anima(name: str, base: str = "") -> bool:
    """This page is for Anima only. The LoRA manager's base model decides; without one, the folder or file name does."""
    return "anima" in re.sub(r"anima(t|gine)\w*", "", (base or name).lower())       # Animagine is for SDXL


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
        self.checkpoints: set[str] = set()         # those of the models that are in the checkpoints folder: another node loads them
        self.loras: list[dict[str, Any]] = []
        self.library: dict[str, Any] = {}
        self.previews: dict[str, str] = {}
        self.missing: list[str] = []
        # Where pictures and trigger words come from: "ok" (LoRA Manager Plus), "old" (ComfyUI-Lora-Manager), "busy" (one of them
        # still reads the files, or did not answer in time), "login" (from nowhere: Plus wants a password), "none" (no manager)
        # or "" (not asked yet)
        self.manager = ""
        self.locked = False        # Plus wants a password
        self.protected = False     # it has one, whether signed in or not
        self.due: set[str] = set()                                      # of PARTS: could not be read yet
        self.info: dict[str, Any] = {}                                  # ComfyUI's own lists
        self.known: dict[str, tuple[str, dict[str, dict[str, Any]]]] = {}       # what a manager said last ("plus" or "old"), shown while it is busy
        self.lock = asyncio.Lock()

    async def load(self, force: bool = False, wait: float = 15) -> None:
        """`wait`: seconds for a LoRA manager to finish reading the model folders."""
        if self.options and not force:      # also while the lists are being read again
            return
        async with self.lock:
            if self.options and not force:
                return
            self.due = set(PARTS)
            await self._read(wait)

    async def ask_manager(self, forget: bool = False) -> None:
        """Only pictures and trigger words again. forget: nothing of what is known stays, even if there is no answer."""
        async with self.lock:
            if forget:
                self.known.clear()
                self._show()
            self.due |= {"manager"} if self.options else set(PARTS)
            await self._read(15)

    async def catch_up(self) -> None:
        """Reads what could not be read before."""
        async with self.lock:
            if self.due:
                await self._read(5)

    def shown(self) -> tuple:
        """What the pages have of it, to see if there is something new for them."""
        return self.manager, self.locked, self.protected, self.missing, self.options, self.models, self.loras, self.previews, self.library

    async def _read(self, wait: float) -> None:
        """The parts that are due. ComfyError: not even ComfyUI's own lists; everything stays as it was."""
        if "lists" in self.due:
            nodes = sorted({n for n, _ in LISTS.values()} | set(NEEDED))
            info: dict[str, Any] = {}
            for answer in await asyncio.gather(*(self.comfy.get(f"/object_info/{n}") for n in nodes)):
                if not isinstance(answer or {}, dict):
                    raise ComfyError("設定的位址有回應，但不是 ComfyUI。請到「設定」頁檢查「ComfyUI 連線」。")
                info.update(answer or {})
            self.info = info
            self.due.discard("lists")
        await asyncio.gather(self._read_library(), self._read_manager(wait))
        self._show()

    def _show(self) -> None:
        """Puts the lists for the page together from what has been read."""
        if not self.info:
            return
        options = {key: choices(self.info, *where) for key, where in LISTS.items()}
        self.missing = sorted({pack for node, pack in NEEDED.items() if node not in self.info})
        previews: dict[str, str] = {}
        # Where a model is depends on what CivitAI calls it. The same name in both folders: the one in diffusion_models counts.
        self.checkpoints = set(options.pop("checkpoint")) - set(options["model"])
        places = {"model": [(name, "diffusion_models") for name in options["model"]] + [(name, "checkpoints") for name in sorted(self.checkpoints)],
                  "lora": [(name, "loras") for name in options["lora"]]}
        for kind, key in (("m", "model"), ("l", "lora")):
            found = []
            for name, category in places[key]:
                entry, picture = self._entry(name, self.known.get(category, ("", {}))[1])
                if is_anima(name, entry["base"]):
                    found.append(entry)
                    if picture:
                        previews[kind + name] = picture
            options[key] = [e["name"] for e in found]
            setattr(self, key + "s", found)
        options["clip"] = only(options["clip"], r"qwen_?3_0?\.?6b")
        options["vae"] = only(options["vae"], r"qwen_image_vae|wan_?2\.1_vae")
        self.previews, self.options = previews, options

    async def _read_manager(self, wait: float) -> None:
        if "manager" not in self.due:
            return
        plus, protected = await self._plus()
        self.manager = max(await asyncio.gather(*(self._details(kind, wait, plus) for kind in OLD_KIND)), key=STATES.index)
        if plus != "busy":
            self.locked, self.protected = plus == "login", protected
        if plus != "busy" and self.manager != "busy":
            self.due.discard("manager")

    async def rescan(self) -> None:
        """Lets the LoRA manager look for new files first. LoRA Manager Plus answers at once; _manager() waits until it has."""
        plus, _ = await self._plus()

        async def one(kind: str) -> None:
            with suppress(ComfyError):       # both are optional; the file lists are read from ComfyUI itself
                if plus == "ok":
                    await self.comfy.post(f"{MANAGER}scan", {"category": kind}, {"X-LMP": "1"})
                elif plus != "busy" and await self._old_state(kind) == "complete":       # its first scan writes files: that is for its own page to start
                    await self.comfy.get(f"{OLDER}{kind}/scan", 120)
        await asyncio.gather(*map(one, OLD_KIND if plus == "ok" else dict.fromkeys(OLD_KIND.values())))

    async def _plus(self) -> tuple[str, bool]:
        """Is LoRA Manager Plus there ("ok", "login", "none" or "busy": no answer), and has it a password?"""
        try:
            answer = await self.comfy.get(f"{MANAGER}config", 10)
            locked = answer["access"] == "login"
            return "login" if locked else "ok", locked or bool(answer.get("has_password"))
        except ComfyError as error:
            return "busy" if error.later else "none", False
        except (KeyError, TypeError, AttributeError):       # another program answers there
            return "none", False

    async def _old_state(self, kind: str) -> str:
        """"complete", "initializing", "awaiting_first_scan" or "silent". Versions that cannot tell count as complete."""
        try:
            return (await self.comfy.get(f"{OLDER}init-status?page={kind}", 10))["status"]
        except ComfyError as error:
            return "silent" if error.later else "complete"
        except (KeyError, TypeError):
            return "complete"

    async def _read_library(self) -> None:
        if "library" not in self.due:
            return
        try:
            self.library = (await self.comfy.get("/dasiwa/wildcard-preset-prompt-builder/library")).get("categories") or {}
        except Exception as error:
            if isinstance(error, ComfyError) and error.later:
                return
            self.library = {}
        self.due.discard("library")

    async def _details(self, kind: str, wait: float, plus: str) -> str:
        """Puts what a LoRA manager knows into `known` and returns the state. A manager is optional: without one the page has no
        preview pictures and no trigger words."""
        before, known = self.known.get(kind, ("", {}))
        state, found = await self._manager(kind, wait) if plus == "ok" else (plus, {})
        source = "old" if state in ("none", "login") else before if plus == "busy" else "plus"
        if source != "plus":
            older = await self._older(OLD_KIND[kind], 0 if plus == "busy" else wait)       # ComfyUI is silent: catch_up() asks again
            if older:
                source, (state, found) = "old", older
        if state == "busy" and (source == "plus" or before != "plus"):       # what a locked Plus has said before is not shown any more
            found = {**known, **found}
        self.known[kind] = source, found
        return state

    async def _manager(self, kind: str, wait: float) -> tuple[str, dict[str, dict[str, Any]]]:
        """What LoRA Manager Plus knows, by file name with folder."""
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
                    if name in found and item["root_index"] >= found[name]["root"]:       # ComfyUI takes the first folder, too
                        continue
                    preview = item.get("preview") or {}
                    picture = preview.get("full_url" if preview.get("type") == "video" else "url")       # a small still picture, but a video plays on the page
                    found[name] = {"root": item["root_index"], "title": "" if item.get("title") == item["name"] else item.get("title"), "base": item.get("base_model"),
                                   "words": item.get("trigger_words"), "adult": item.get("nsfw_level"), "picture": MANAGER + picture if picture else ""}
                page += 1
        except ComfyError as error:
            return "login" if error.status == 401 else "busy" if error.later else "none", {}
        except (KeyError, TypeError, ValueError, AttributeError):      # another program answers there
            return "none", {}
        return state, found

    async def _older(self, kind: str, wait: float) -> tuple[str, dict[str, dict[str, Any]]] | None:
        """The same from ComfyUI-Lora-Manager. None: it is not there."""
        found: dict[str, dict[str, Any]] = {}
        page = pages = 1
        until = time.monotonic() + wait
        try:
            while (state := await self._old_state(kind)) in ("initializing", "silent") and time.monotonic() < until:
                await asyncio.sleep(.25)
            if state == "silent":
                return "busy", {}
            while page <= pages:
                answer = await self.comfy.get(f"{OLDER}{kind}/list?page={page}&page_size=100")
                pages = answer["total_pages"]
                for item in answer["items"]:
                    picture = item.get("preview_url") or ""
                    file = re.split(r"[\\/]", item["file_path"])[-1]
                    found.setdefault(norm(f"{item.get('folder') or ''}/{file}".lstrip("/")), {
                        "title": item.get("model_name"), "base": "" if item.get("base_model") == "Unknown" else item.get("base_model"),
                        "words": (item.get("civitai") or {}).get("trainedWords"), "adult": item.get("preview_nsfw_level"),
                        "picture": picture if picture.startswith(OLDER + "previews") else ""})
                page += 1
        except ComfyError as error:
            return ("busy", found) if error.later else None
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return "busy" if state in ("initializing", "awaiting_first_scan") else "old", found

    @staticmethod
    def _entry(name: str, details: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], str]:
        """What the page is told about a file, and where its picture is."""
        item = details.get(norm(name))
        if item is None:       # a file that two paths lead to is listed under one of them only
            same = [v for k, v in details.items() if k.rsplit("/", 1)[-1] == norm(name).rsplit("/", 1)[-1]]
            item = same[0] if len(same) == 1 else {}
        picture = item.get("picture") or ""
        folder = re.split(r"[\\/]", name)[:-1]
        return {"name": name, "label": label(name), "title": item.get("title") or label(name), "folder": "/".join(folder), "base": item.get("base") or "",
                "words": [w.strip().strip(",") for w in item.get("words") or [] if w and w.strip()],
                "preview": bool(picture), "adult": (item.get("adult") or 0) >= ADULT}, picture
