"""The web server: page, settings, queue and pictures."""
from __future__ import annotations

import asyncio
import collections
import hashlib
import io
import json
import os
import re
import secrets
import time
import uuid
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web
from PIL import Image, ImageOps

from . import ROOT, VERSION, builder, graph, picker, reader, settings, sorter
from .catalog import NEEDED, Catalog
from .comfy import NO_ADDRESS, Comfy, ComfyError, address
from .settings import Bad
from .store import Store

HERE = Path(__file__).parent
LOCAL = {"127.0.0.1", "localhost", "::1"}
PROXIED = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "Forwarded", "Via")
MAX_UPLOAD = 100 << 20
SMALL = (1536, 512)
TOO_BIG = "顯示卡記憶體不夠。把解析度調小，或關掉「再次精修」和「模型放大」再試。"
STUCK = "顯示卡記憶體被占滿了，不是這張圖太大。請關掉 ComfyUI 的黑色視窗再重新打開；還是一樣的話，關掉其他用顯示卡的程式。"
UNSAVED = 100   # so many pictures that were not saved stay available


class Client:
    """One open page. It has its own line of messages, so a slow phone never holds up the others."""

    def __init__(self, ws: web.WebSocketResponse):
        self.ws = ws
        self.lines: collections.deque[str] = collections.deque()
        self.preview: bytes | None = None
        self.wake = asyncio.Event()

    def put(self, message: str | bytes) -> None:
        if isinstance(message, bytes):
            self.preview = message   # only the newest preview is worth sending
        else:
            self.lines.append(message)
        self.wake.set()

    async def run(self) -> None:
        try:
            while not self.ws.closed:
                await self.wake.wait()
                self.wake.clear()
                while self.lines or self.preview:
                    if self.lines:
                        await asyncio.wait_for(self.ws.send_str(self.lines.popleft()), 30)
                    else:
                        data, self.preview = self.preview, None
                        await asyncio.wait_for(self.ws.send_bytes(data), 30)
        except asyncio.CancelledError:
            raise
        except Exception:
            with suppress(Exception):   # closed, so the page notices and connects again
                await asyncio.wait_for(self.ws.close(), 3)


class App:
    def __init__(self, config: dict[str, Any], data: Path, file: Path | None = None):
        self.config = config
        self.file = file        # config.json, where a new ComfyUI address is written
        self.store = Store(data)
        self.tags, shelves = picker.load(HERE, ROOT / "tagdata")
        self.shelves = json.dumps(shelves, ensure_ascii=False)
        self.sorter = sorter.Sorter(shelves, self.tags, (HERE / "hidden.txt").read_text(encoding="utf-8").split())
        self.comfy = Comfy(config["comfy_url"] or "", self.on_event)
        logins = self.store.read("login", {})
        self.comfy.logins = logins if isinstance(logins, dict) else {}
        self.catalog = Catalog(self.comfy)
        self.clients: set[Client] = set()
        self.cancels = 0
        self.sending = 0        # pictures that are on their way to ComfyUI right now
        self.keeping = asyncio.Lock()
        self.moving = asyncio.Lock()
        self.live: dict[str, dict[str, Any]] = {}   # job id -> progress shown on the page
        self.current = ""
        self.blank: dict[str, str] = {}     # ComfyUI address -> name of the empty picture there
        self.tasks: list[asyncio.Task] = []
        self.told = self.catalog.shown()       # what the open pages have
        self.finishing: set[str] = set()

    # ---------------------------------------------------------------- start and stop
    async def start(self, _: web.Application) -> None:
        await self.comfy.start()
        for job in self.store.open_jobs():
            self.live[job["id"]] = self.fresh(job)
        self.tasks = [asyncio.create_task(self.comfy.listen()), asyncio.create_task(self.watch()), asyncio.create_task(self.catch_up())]

    async def stop(self, _: web.Application) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        for client in list(self.clients):
            with suppress(Exception):
                await asyncio.wait_for(client.ws.close(), 2)
        await self.comfy.close()

    # ---------------------------------------------------------------- live state
    @staticmethod
    def fresh(job: dict[str, Any]) -> dict[str, Any]:
        return {"id": job["id"], "created": job["created"], "status": job["status"], "progress": 0, "stage": "排隊中",
                "images": [], "started": 0, "stages": graph.stages(job["settings"]), "seen": time.time()}

    def public(self, live: dict[str, Any]) -> dict[str, Any]:
        return {k: live[k] for k in ("id", "created", "status", "progress", "stage", "images")}

    async def tell(self, kind: str, **values: Any) -> None:
        await self.send(json.dumps({"type": kind, **values}, ensure_ascii=False))

    async def reload(self) -> None:
        """The pages get the lists again."""
        self.told = self.catalog.shown()
        await self.tell("reload")

    async def send(self, message: str | bytes) -> None:
        for client in self.clients:
            client.put(message)

    async def on_event(self, kind: str, data: Any) -> None:
        if kind == "online":
            await self.tell("online", online=data)
            if data:
                with suppress(Exception):
                    await self.catalog.load(force=True)
                    await self.reload()
            return
        if kind == "preview":
            if self.current in self.live:
                await self.send(data)
            return
        job_id = data.get("prompt_id") if isinstance(data, dict) else None
        live = self.live.get(job_id)
        if not live:
            return
        live["seen"] = time.time()
        if kind == "execution_start":
            self.current = job_id
            live.update(status="running", stage="準備中", started=time.time())
            self.store.update(job_id, status="running")
        elif kind == "executing" and data.get("node"):
            self.current = job_id
            self.advance(live, data["node"], 0)
        elif kind == "progress":
            self.advance(live, data.get("node"), data.get("value", 0) / max(1, data.get("max", 1)))
        elif kind == "executed":
            role = graph.OUTPUTS.get(str(data.get("node")))
            images = (data.get("output") or {}).get("images") or []
            if role and images:
                live["images"] = [i for i in live["images"] if i["role"] != role] + [{**self.picture(i), "role": role} for i in images]
        elif kind in ("execution_success", "execution_error", "execution_interrupted"):
            await self.finish(job_id)
            return
        else:
            return
        await self.tell("job", job=self.public(live))

    @staticmethod
    def picture(image: dict[str, Any]) -> dict[str, Any]:
        return {k: image.get(k, "") for k in ("filename", "subfolder", "type")}

    @staticmethod
    def advance(live: dict[str, Any], node: Any, share: float) -> None:
        total = sum(s["weight"] for s in live["stages"]) or 1
        done = 0.0
        for stage in live["stages"]:
            if stage["node"] == str(node):
                live["stage"] = stage["label"]
                live["progress"] = max(live["progress"], round((done + stage["weight"] * share) / total * 97))
                return
            done += stage["weight"]
        if live["progress"] == 0:
            live["stage"] = "載入模型"

    async def finish(self, job_id: str) -> bool:
        """Reads the result from ComfyUI's own record. False: ComfyUI does not know this job (yet)."""
        if job_id in self.finishing:
            return True
        self.finishing.add(job_id)
        try:
            record = None
            row = self.store.get(job_id)
            for _ in range(12):   # the record is written shortly after the message
                record = (await self.comfy.get(f"/history/{job_id}")).get(job_id)
                if record:
                    break
                await asyncio.sleep(0.25)
            if not record:
                return False
            live = self.live.get(job_id, {})
            images = []
            for node, role in graph.OUTPUTS.items():
                for image in (record.get("outputs", {}).get(node) or {}).get("images", []):
                    images.append({**self.picture(image), "role": role})
            status = record.get("status") or {}
            events = {m[0]: m[1] for m in status.get("messages", []) if len(m) == 2}
            begin, end = events.get("execution_start", {}).get("timestamp"), (events.get("execution_success") or {}).get("timestamp")
            if "execution_success" in events or (status.get("status_str") == "success" and images):
                images = await self.measure(job_id, images, copy=not (row and row["kept"]))
                self.store.update(job_id, status="done", images=images, seconds=round((end - begin) / 1000, 1) if begin and end else None)
            elif "execution_interrupted" in events:
                self.store.update(job_id, status="cancelled")
            else:
                error = events.get("execution_error", {})
                text = self.reason(error)
                if text == TOO_BIG and await self.stuck():
                    text = STUCK
                self.store.update(job_id, status="error", error=text)
            self.live.pop(job_id, None)
            for old in self.store.old_unsaved(UNSAVED):
                with suppress(PermissionError):      # being read just now: next time
                    self.store.remove(old)
                    await self.tell("gone", id=old)
            await self.tell("finished", job=self.job(self.store.get(job_id)), stage=live.get("stage", ""))
            return True
        except ComfyError:
            return False
        finally:
            self.finishing.discard(job_id)

    @staticmethod
    def reason(error: dict[str, Any]) -> str:
        text = str(error.get("exception_message", "")).strip()
        where = error.get("node_type", "")
        if "out of memory" in text.lower() or "OutOfMemory" in str(error.get("exception_type", "")):
            return TOO_BIG
        if "shape" in text.lower() or "size mismatch" in text.lower() or "mat1" in text.lower():
            return f"模型、文字編碼器或 LoRA 彼此不相容（{where}：{text[:200]}）"
        return f"{where}：{text[:400]}" if text else "ComfyUI 沒有說明原因。"

    async def stuck(self) -> bool:
        """After "out of memory": is the card still full although ComfyUI has put its models away? Then smaller pictures do not help."""
        try:
            queue = await self.comfy.get("/queue")
            if queue.get("queue_running") or queue.get("queue_pending"):
                return False
            await self.comfy.post("/free", {"unload_models": True, "free_memory": True})
            await asyncio.sleep(3)
            card = (await self.comfy.get("/system_stats"))["devices"][0]
            return card["vram_free"] < card["vram_total"] * 0.25
        except (ComfyError, KeyError, IndexError, TypeError):
            return False

    async def measure(self, job_id: str, images: list[dict[str, Any]], copy: bool = False) -> list[dict[str, Any]]:
        """Adds the size and makes a small picture for the gallery."""
        kept = []
        for image in images:
            with suppress(Exception):
                data, _ = await self.comfy.fetch("/view", self.picture(image))
                index = len(kept)
                if copy:
                    path = self.store.folder / "unsaved" / f"{job_id}_{index}{Path(image['filename']).suffix}"
                    await asyncio.to_thread(path.write_bytes, data)
                image["width"], image["height"] = await asyncio.to_thread(self.shrink, data, job_id, index)
            kept.append(image)
        return kept

    def shrink(self, data: bytes, job_id: str, index: int) -> tuple[int, int]:
        return self.small(data, self.store.folder / "thumbs" / f"{job_id}_{index}.webp")

    @staticmethod
    def small(data: bytes, path: Path) -> tuple[int, int]:
        """All small pictures are equally high: that is how the gallery shows them."""
        with Image.open(io.BytesIO(data)) as im:
            with suppress(Exception):       # damaged notes about the camera are no reason to refuse a picture
                im = ImageOps.exif_transpose(im)
            size = im.size
            im = im.convert("RGB")
            im.thumbnail(SMALL)
            temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
            im.save(temp, "WEBP", quality=82)
            temp.replace(path)
        return size

    async def catch_up(self) -> None:
        """ComfyUI or its LoRA manager was still starting when the lists were read: reads them again as soon as they answer."""
        pause = 5.0
        while True:
            await asyncio.sleep(pause)
            pause = min(pause * 1.5, 30) if self.comfy.online and self.catalog.due else 5.0
            with suppress(Exception):
                if self.comfy.online:
                    await self.catalog.catch_up()
                if self.catalog.shown() != self.told:       # also when a page has asked in the meantime
                    await self.reload()

    async def watch(self) -> None:
        """Finds jobs whose end was missed, for example because one of the programs was restarted."""
        while True:
            await asyncio.sleep(5)
            old = [i for i, live in self.live.items() if time.time() - live["seen"] > 12]
            if not old or not self.comfy.online:
                continue
            try:
                queue = await self.comfy.get("/queue")
            except ComfyError:
                continue
            waiting = {row[1] for key in ("queue_running", "queue_pending") for row in queue.get(key, [])}
            for job_id in old:
                if job_id in waiting or job_id not in self.live:
                    continue
                if not await self.finish(job_id) and self.comfy.online:
                    self.store.update(job_id, status="error", error="ComfyUI 已經沒有這張圖的紀錄（可能重新啟動過）。")
                    self.live.pop(job_id, None)
                    await self.tell("finished", job=self.job(self.store.get(job_id)), stage="")

    # ---------------------------------------------------------------- jobs
    @staticmethod
    def job(row: dict[str, Any]) -> dict[str, Any]:
        return {**{k: row[k] for k in ("id", "created", "status", "settings", "positive", "negative", "images", "seconds", "error", "origin")},
                "kept": bool(row["kept"])}

    def triggers(self, s: dict[str, Any]) -> str:
        words = []
        for row in s["loras"]:
            word = row["trigger"].strip().strip(",").strip()
            if row["on"] and any(row["passes"]) and row["use_trigger"] and word and word not in words:
                words.append(word)
        return ", ".join(words)

    def compose(self, s: dict[str, Any]) -> dict[str, Any]:
        out = builder.compose(self.catalog.library, s["builder"])
        out["triggers"] = self.triggers(s)
        out["final_positive"] = builder.join(out["triggers"], s["prompt"], out["positive_pinned"], out["positive"])
        out["final_negative"] = builder.join(s["negative"], out["negative_pinned"], out["negative"])
        return out

    async def generate(self, request: web.Request) -> web.Response:
        body = await request.json()
        self.sending += 1       # until they are listed, the address must not change
        try:
            return await self.order(body)
        finally:
            self.sending -= 1

    async def order(self, body: dict[str, Any]) -> web.Response:
        await self.catalog.load()
        if self.catalog.missing:
            raise Bad(f"ComfyUI 缺少節點包：{'、'.join(self.catalog.missing)}")
        s = settings.clean(body.get("settings"), self.catalog.options)
        count = int(settings.number(body.get("count", 1), 1, 20, "張數"))
        image = s["image"]
        if not (s["i2i"] or s["from_image"] or not s["pass1"]):
            image = await self.empty()
        jobs = []
        cancels = self.cancels
        for index in range(count):
            if self.cancels != cancels:   # "stop all" was pressed while this batch was being sent
                break
            one = json.loads(json.dumps(s))
            if s["seed_mode"] == "random":
                one["seed"] = str(secrets.randbits(53))   # ComfyUI's own page rounds larger numbers
            else:
                one["seed"] = str((int(s["seed"]) + index) % 2**64)
            if one["builder"]["fresh"] and any(i["enabled"] for i in one["builder"]["state"].values()):
                one["builder"]["seed"] = secrets.randbits(32)
            words = self.compose(one)
            sent = {**one, "prompt": builder.join(words["triggers"], one["prompt"], words["positive_pinned"]),
                    "negative": builder.join(one["negative"], words["negative_pinned"]),
                    "builder": {**one["builder"], "state": {k: {"enabled": i["enabled"], "weight": i["weight"]} for k, i in one["builder"]["state"].items()
                                                            if k not in words["pinned_keys"]}}}
            prompt = graph.build(sent, int(one["seed"]), image, sent["model"] in self.catalog.checkpoints)
            job = {"id": str(uuid.uuid4()), "created": int(time.time() * 1000), "settings": one, "status": "queued", "kept": one["autosave"],
                   "positive": words["final_positive"], "negative": words["final_negative"]}
            self.live[job["id"]] = self.fresh(job)
            self.store.add(job)
            try:
                await self.comfy.post("/prompt", {
                    "prompt": prompt, "prompt_id": job["id"], "client_id": self.comfy.client_id,
                    "extra_data": {"preview_method": "auto", "extra_pnginfo": {
                        "workflow": graph.workflow(sent, prompt),
                        "darkarts": {"version": VERSION, "id": job["id"], "settings": one, "positive": job["positive"], "negative": job["negative"]}}}})
            except ComfyError:
                self.live.pop(job["id"], None)
                self.store.remove(job["id"])
                if jobs:
                    break
                raise
            jobs.append(job)
            row = self.store.get(job["id"])
            if job["id"] not in self.live and row and row["status"] == "cancelled":   # stopped while it was on its way
                await self.stop_in_comfy([job["id"]])
            if job["id"] in self.live:
                await self.tell("job", job=self.public(self.live[job["id"]]))
        if self.cancels != cancels:   # one of them may have arrived in ComfyUI while everything was being stopped
            await self.stop_in_comfy([j["id"] for j in jobs])
        return web.json_response({"jobs": [j["id"] for j in jobs], "stopped": self.cancels != cancels})

    async def empty(self) -> str:
        """The workflow always loads some picture, even when none is used."""
        url = self.comfy.url
        if url not in self.blank:
            data = io.BytesIO()
            Image.new("RGB", (64, 64)).save(data, "PNG")
            self.blank[url] = self.input_name(await self.comfy.upload(data.getvalue(), "blank.png", "image/png"))
        return self.blank[url]

    async def cancel(self, request: web.Request) -> web.Response:
        body = await request.json()
        if body.get("all"):
            self.cancels += 1
        ids = list(self.live) if body.get("all") else [str(body.get("id"))]
        ids = [i for i in ids if i in self.live]   # only this page's own jobs, never somebody else's
        running = await self.stop_in_comfy(ids)
        for job_id in ids:
            if job_id not in running and self.live.pop(job_id, None):
                self.store.update(job_id, status="cancelled")
                await self.tell("finished", job=self.job(self.store.get(job_id)), stage="")
        return web.json_response({"ok": True})

    async def stop_in_comfy(self, ids: list[str]) -> set[str]:
        """Takes jobs out of the queue and interrupts the one that is running; returns the running ones."""
        if ids:
            await self.comfy.post("/queue", {"delete": ids})
        queue = await self.comfy.get("/queue")
        late = [row[1] for row in queue.get("queue_pending", []) if row[1] in ids]   # arrived just after the first delete
        if late:
            await self.comfy.post("/queue", {"delete": late})
            queue = await self.comfy.get("/queue")
        running = {row[1] for row in queue.get("queue_running", [])} & set(ids)
        for job_id in running:
            await self.comfy.post("/interrupt", {"prompt_id": job_id})
        return running

    # ---------------------------------------------------------------- data for the page
    async def init(self, request: web.Request) -> web.Response:
        problem = ""
        try:
            await self.catalog.load()
        except ComfyError as error:
            problem = str(error)
        except Exception:       # whatever answers there: the page must open, or the address could not be corrected
            problem = "讀不懂 ComfyUI 的回應。請到「設定」頁檢查「ComfyUI 連線」。"
        if self.catalog.missing:
            problem = f"ComfyUI 缺少節點包：{'、'.join(self.catalog.missing)}"
        author, start = settings.defaults(self.catalog.options)
        return web.json_response({
            "version": VERSION, "connection": self.connection(self.own(request)), "defaults": author, "start": start, "options": self.catalog.options, "problem": problem, "online": self.comfy.online,
            "models": self.catalog.models, "loras": self.catalog.loras, **self.manager(self.own(request)),
            "menu": self.store.read("menu", {"groups": [], "items": []}), "sets": self.store.read("sets", []), "presets": self.store.read("presets", []),
            "notes": self.store.read("models", {}), "jobs": [self.public(j) for j in self.live.values()],
            "recent": [self.job(r) for r in self.store.recent(30)]})

    async def refresh(self, _: web.Request) -> web.Response:
        before = {m["name"] for m in self.catalog.models + self.catalog.loras}
        await self.catalog.rescan()
        await self.catalog.load(force=True, wait=120)
        await self.reload()
        return web.json_response({"new": [m["title"] for m in self.catalog.models + self.catalog.loras if m["name"] not in before],
                                  "models": len(self.catalog.models), "loras": len(self.catalog.loras)})

    async def library(self, _: web.Request) -> web.Response:
        await self.catalog.load()
        return web.json_response(self.catalog.library)

    async def words(self, request: web.Request) -> web.Response:
        raw = await request.json()
        await self.catalog.load()
        rows = []
        for row in raw.get("loras") or []:
            with suppress(Bad):
                rows.append(settings.lora_row(row))
        return web.json_response(self.compose({"prompt": settings.text(raw.get("prompt")), "negative": settings.text(raw.get("negative")),
                                               "loras": rows, "builder": settings.builder(raw.get("builder"))}))

    async def save_menu(self, request: web.Request) -> web.Response:
        change = await request.json()
        menu = settings.change_menu(self.store.read("menu", {"groups": [], "items": []}), change, secrets.token_hex(6))
        self.store.write("menu", menu)
        await self.tell("lists", menu=menu)
        return web.json_response(menu)

    async def save_sets(self, request: web.Request) -> web.Response:
        sets = settings.change_sets(self.store.read("sets", []), await request.json(), secrets.token_hex(6))
        self.store.write("sets", sets)
        await self.tell("lists", sets=sets)
        return web.json_response(sets)

    async def save_presets(self, request: web.Request) -> web.Response:
        change = await request.json()
        presets = settings.change_presets(self.store.read("presets", []), change)
        self.store.write("presets", presets)
        await self.tell("lists", presets=presets)
        return web.json_response(presets)

    async def save_notes(self, request: web.Request) -> web.Response:
        raw = await request.json()
        notes = self.store.read("models", {})
        keep = {k: raw["values"][k] for k in ("steps", "cfg", "sampler", "scheduler", "clip", "clip_type", "vae") if k in raw.get("values") or {}} \
            if raw.get("values") else None
        if keep:
            notes[str(raw["model"])] = keep
        else:
            notes.pop(str(raw["model"]), None)
        self.store.write("models", notes)
        return web.json_response(notes)

    # ---------------------------------------------------------------- pictures
    async def take(self, data: bytes) -> web.Response:
        def convert() -> tuple[bytes, tuple[int, int]]:
            with Image.open(io.BytesIO(data)) as im:
                im = ImageOps.exif_transpose(im)
                im = im.convert("RGB")
                out = io.BytesIO()
                im.save(out, "PNG", compress_level=3)
                return out.getvalue(), im.size
        try:
            png, size = await asyncio.to_thread(convert)
        except Exception:
            raise Bad("這個檔案不是可以讀的圖片。") from None
        name = self.input_name(await self.comfy.upload(png, hashlib.sha256(png).hexdigest()[:20] + ".png", "image/png"))
        return web.json_response({"name": name, "width": size[0], "height": size[1]})

    @staticmethod
    def input_name(answer: dict[str, str]) -> str:
        return "/".join(x for x in (answer["subfolder"], answer["filename"]) if x)

    async def upload(self, request: web.Request) -> web.Response:
        return await self.take(await request.read())

    def find(self, request: web.Request) -> tuple[str, int, dict[str, Any]]:
        job_id, index = request.match_info["job"], int(request.match_info["index"])
        images = (self.store.get(job_id) or {}).get("images") or (self.live.get(job_id) or {}).get("images") or []
        if index >= len(images):
            raise web.HTTPNotFound()
        return job_id, index, images[index]

    async def bytes_of(self, job_id: str, index: int, image: dict[str, Any]) -> tuple[bytes, str]:
        path = self.store.copy_of(job_id, index)
        if path:
            kind = {".png": "image/png", ".jpg": "image/jpeg"}.get(path.suffix, "image/webp")
            return await asyncio.to_thread(path.read_bytes), kind
        return await self.comfy.fetch("/view", self.picture(image))

    async def keep(self, request: web.Request) -> web.Response:
        """Puts a picture into the gallery: the untouched file, with all its settings inside, goes to ComfyUI's output folder."""
        job_id = str((await request.json()).get("id"))
        async with self.keeping:
            row = self.store.get(job_id)
            if not row or row["status"] != "done":
                raise Bad("找不到這張圖。")
            if not row["kept"]:
                images = row["images"]
                for index, image in enumerate(images):
                    if image["type"] != "output" and (image["role"] == "final" or row["settings"].get("keep_steps")):
                        data, kind = await self.bytes_of(job_id, index, image)
                        image.update(await self.comfy.upload(data, image["filename"], kind, image["subfolder"].replace("\\", "/"), "output"))
                self.store.update(job_id, kept=1, images=images)
                for index, image in enumerate(images):
                    path = self.store.copy_of(job_id, index)
                    if path and image["type"] == "output":
                        path.unlink(missing_ok=True)
        job = self.job(self.store.get(job_id))
        await self.tell("changed", job=job)
        return web.json_response(job)

    async def bring(self, request: web.Request) -> web.Response:
        """Imports a picture file with the settings stored inside it."""
        data = await request.read()
        try:
            info = await asyncio.to_thread(reader.read, data)
        except Exception:
            raise Bad("這個檔案不是可以讀的 PNG、WebP 或 JPG 圖片。") from None
        job_id = info["id"]
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:   # not made here: the same file always gets the same number, so it is not imported twice
            job_id = str(uuid.uuid5(uuid.NAMESPACE_OID, hashlib.sha256(data).hexdigest()))
        old = self.store.get(job_id)
        if old and old["status"] == "done":
            if not old["kept"]:
                raise Bad("這張已經在「未保存」裡了，打開它按「存到圖庫」就可以。")
            return web.json_response({"job": self.job(old), "found": info["found"], "known": True})
        if old:
            raise Bad("這張圖還在生成中。")
        wanted = re.sub(r"[^\w.() -]", "_", Path(request.query.get("name", "")).stem)[:80].strip(" .") or "image"
        place = await self.comfy.upload(data, f"{wanted}.{info['ending']}", info["kind"], "image/imported", "output")
        async with self.keeping:
            if not self.store.get(job_id):
                width, height = await asyncio.to_thread(self.shrink, data, job_id, 0)       # first: a row without pictures could not be repaired
                self.store.add({"id": job_id, "created": int(time.time() * 1000), "status": "done", "settings": info["settings"],
                                "positive": info["positive"], "negative": info["negative"], "kept": True, "origin": info["found"]})
                self.store.update(job_id, images=[{**place, "role": "final", "width": width, "height": height}])
        job = self.job(self.store.get(job_id))
        await self.tell("changed", job=job)
        return web.json_response({"job": job, "found": info["found"], "known": False})

    async def reuse(self, request: web.Request) -> web.Response:
        data, _ = await self.bytes_of(*self.find(request))
        return await self.take(data)

    async def image(self, request: web.Request) -> web.Response:
        job_id, index, image = self.find(request)
        data, kind = await self.bytes_of(job_id, index, image)
        headers = {"Cache-Control": "private, max-age=86400"}
        if request.query.get("download"):
            headers["Content-Disposition"] = f'attachment; filename="{Path(image["filename"]).name}"'
        return web.Response(body=data, content_type=kind, headers=headers)

    async def thumb(self, request: web.Request) -> web.StreamResponse:
        job_id, index, image = self.find(request)
        path = self.store.folder / "thumbs" / f"{job_id}_{index}.webp"
        if path.is_file():
            if image.get("width", 0) > image.get("height", 0) > 0:
                with suppress(Exception):       # made before v1.09.00: a wide picture was only 512 wide and would look blurred
                    with Image.open(path) as im:
                        old = im.width == 512 < image["width"] and im.height < min(512, image["height"])
                    data = (await self.bytes_of(job_id, index, image))[0] if old else b""
                    if old:         # another ComfyUI may have another picture under the same name
                        with Image.open(io.BytesIO(data)) as im:
                            old = sorted(im.size) == sorted((image["width"], image["height"]))
                    if old:
                        width, height = await asyncio.to_thread(self.small, data, path)
                        if (width, height) != (image["width"], image["height"]):       # a photo that was stored lying on its side
                            images = self.store.get(job_id)["images"]
                            images[index].update(width=width, height=height)
                            self.store.update(job_id, images=images)
            return web.FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})
        return await self.image(request)

    async def input_image(self, request: web.Request) -> web.Response:
        name = request.query.get("name", "")
        folder, _, file = name.rpartition("/")
        if folder != "darkarts" or not file or "\\" in file or ".." in file:
            raise web.HTTPNotFound()
        data, kind = await self.comfy.fetch("/view", {"filename": file, "subfolder": folder, "type": "input"})
        return web.Response(body=data, content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    async def preview(self, request: web.Request) -> web.Response:
        """A model's or LoRA's picture from the LoRA manager. Only names from the list are looked up."""
        url = self.catalog.previews.get(request.query.get("kind", "l") + request.query.get("name", ""))
        if not url:
            raise web.HTTPNotFound()
        try:
            data, kind = await self.comfy.fetch(url)
        except ComfyError as error:
            if error.status == 401 and not self.catalog.locked:       # it has got a password meanwhile, or the login has ended
                self.catalog.locked = True
                with suppress(ComfyError):
                    await self.catalog.ask_manager(forget=True)
                    if self.catalog.locked:
                        await self.reload()
            raise
        return web.Response(body=data, content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    async def history(self, request: web.Request) -> web.Response:
        before = int(request.query.get("before") or 2**62)
        kept = request.query.get("unsaved") != "1"
        return web.json_response([self.job(r) for r in self.store.history(before, 40, request.query.get("q", ""), kept)])

    async def forget(self, request: web.Request) -> web.Response:
        job_id = str((await request.json()).get("id"))
        if job_id in self.live:
            raise Bad("這張圖還在生成中。")
        if not await self.drop(job_id):
            raise Bad("這張圖正在被讀取，請稍後再刪一次。")
        await self.tell("gone", id=job_id)
        return web.json_response({"ok": True})

    async def drop(self, job_id: str) -> bool:
        for _ in range(5):
            try:
                self.store.remove(job_id)
                return True
            except PermissionError:     # Windows, while the file is being sent
                await asyncio.sleep(0.2)
        return False

    async def clearable(self, _: web.Request) -> web.Response:
        unsaved, kept = self.store.clearable()
        return web.json_response({"unsaved": unsaved, "kept": kept})

    async def clear(self, request: web.Request) -> web.Response:
        """Clears the row under the picture: deletes what is not in the gallery. Only the named pictures, so one that was finished meanwhile stays."""
        named = {str(i) for i in (await request.json())["ids"]}
        removed, hidden, left = [], [], 0
        async with self.keeping:      # one that is being put into the gallery right now is not deleted
            unsaved, kept = self.store.clearable()
            for job_id in kept:
                if job_id in named:
                    self.store.unlist(job_id)
                    hidden.append(job_id)
            for job_id in unsaved:
                if job_id in named:
                    if await self.drop(job_id):
                        removed.append(job_id)
                    else:
                        left += 1
        await self.tell("cleared", removed=removed, hidden=hidden)
        return web.json_response({"removed": len(removed), "hidden": len(hidden), "left": left})

    # ---------------------------------------------------------------- which ComfyUI
    @staticmethod
    def own(request: web.Request) -> bool:
        """Does somebody sit at this computer? Through a proxy or from another device it could be anybody:
        they must not make this program call other addresses, or send the prompts somewhere else."""
        def here(host: str | None) -> bool:
            return (host or "").lower().removeprefix("::ffff:") in LOCAL
        origin = request.headers.get("Origin")
        return here(request.remote) and here(urlsplit("//" + request.host).hostname) and (not origin or here(urlsplit(origin).hostname)) \
            and not any(name in request.headers for name in PROXIED)

    def connection(self, own: bool) -> dict[str, Any]:
        return {"set": bool(self.comfy.url), "own": own, "url": self.comfy.url if own else ""}

    async def look(self, url: str) -> dict[str, Any]:
        """What answers at this address, in one sentence."""
        try:
            data = await self.comfy.probe(url)
            nodes = await asyncio.gather(*(self.comfy.get(f"/object_info/{n}", 10, url) for n in NEEDED))
        except ComfyError as error:
            return {"ok": False, "text": str(error)}
        missing = sorted({pack for (node, pack), answer in zip(NEEDED.items(), nodes) if node not in (answer or {})})
        cards = data.get("devices") or [{}]
        card = re.sub(r"^\w+:\d+ | : \w+$", "", str(cards[0].get("name", "")))
        found = "，".join(t for t in (f"ComfyUI {data['system'].get('comfyui_version', '')}".strip(), card) if t)
        if missing:
            return {"ok": True, "missing": True, "text": f"連得到：{found}。但缺少節點包，還不能生成：{'、'.join(missing)}"}
        return {"ok": True, "text": f"連得到：{found}。需要的節點包都有。"}

    async def test_connection(self, request: web.Request) -> web.Response:
        url = self.comfy.url
        if self.own(request):
            url = self.typed((await request.json()).get("url"))
        elif not url:
            raise Bad(NO_ADDRESS)
        return web.json_response(await self.look(url))

    @staticmethod
    def typed(text: Any) -> str:
        try:
            return address(text)
        except ValueError:
            raise Bad("這個位址看不懂。請照這個樣子填：http://127.0.0.1:8188") from None

    async def save_connection(self, request: web.Request) -> web.Response:
        if not self.own(request):
            raise Bad("ComfyUI 的位址只能在執行 Anima StoryBoard 的那台電腦上改。")
        body = await request.json()
        url = self.typed(body.get("url"))
        async with self.moving:
            answer = await self.look(url)
            if not answer["ok"] and not body.get("anyway"):
                return web.json_response({**answer, "saved": False})
            if url != self.comfy.url:
                if self.sending or (self.live and self.comfy.online):
                    raise Bad("還有圖在生成。等它畫完，或按「停止」之後再換。")
                self.write_address(url)     # nothing else runs between the check, this and the change
                await self.move(url)
        return web.json_response({**answer, "saved": True, "connection": self.connection(True)})

    def manager(self, own: bool) -> dict[str, Any]:
        """The LoRA manager's state for the page. signed: its password was given here and is still right."""
        c = self.catalog
        return {"manager": c.manager, "locked": c.locked, "signed": own and c.protected and not c.locked and self.comfy.url in self.comfy.logins}

    async def manager_login(self, request: web.Request) -> web.Response:
        """Signs in to LoRA Manager Plus, or with an empty password out of it."""
        if not self.own(request):
            raise Bad("「LoRA 管理」只能在執行 Anima StoryBoard 的那台電腦上登入。")
        password = (await request.json())["password"]
        if not isinstance(password, str):
            raise TypeError
        async with self.moving:       # the address stays the same meanwhile
            await (self.comfy.sign_in(password) if password else self.comfy.sign_out())
            self.store.write("login", self.comfy.logins)
            (self.store.folder / "login.bak").unlink(missing_ok=True)
        with suppress(ComfyError):       # ComfyUI was closed just now: the lists are read when it is back
            await self.catalog.ask_manager(forget=not password)
        await self.reload()
        return web.json_response(self.manager(True))

    def write_address(self, url: str) -> None:
        """Only this one value of config.json is changed."""
        try:
            config = json.loads(self.file.read_text(encoding="utf-8-sig")) if self.file.exists() else {}
            if not isinstance(config, dict):
                raise ValueError
        except ValueError:
            raise Bad("沒有保存：config.json 的格式壞了，請先修好或刪掉它。") from None
        temp = self.file.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps({**config, "comfy_url": url}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(temp, self.file)
        except OSError:
            raise Bad("沒有保存：config.json 不能寫入，可能被別的程式開著。") from None

    async def move(self, url: str) -> None:
        """Open pictures stay: it may be the same ComfyUI under another address. watch() ends those it does not know."""
        self.comfy.url = url
        self.catalog = Catalog(self.comfy)      # nothing of the other ComfyUI's lists stays
        self.tasks[0].cancel()
        await asyncio.gather(self.tasks[0], return_exceptions=True)
        self.comfy.online = False
        await self.tell("online", online=False)
        await self.reload()
        self.tasks[0] = asyncio.create_task(self.comfy.listen())

    # ---------------------------------------------------------------- web plumbing
    async def socket(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        client = Client(ws)
        client.put(json.dumps({"type": "hello", "online": self.comfy.online, "jobs": [self.public(j) for j in self.live.values()],
                               "recent": [self.job(r) for r in self.store.recent(30)]}, ensure_ascii=False))
        self.clients.add(client)
        sender = asyncio.create_task(client.run())
        try:
            async for message in ws:
                if message.type == WSMsgType.ERROR:
                    break
        finally:
            self.clients.discard(client)
            sender.cancel()
        return ws

    async def suggest(self, request: web.Request) -> web.Response:
        return web.json_response(self.tags.find(request.query.get("q", "")[-200:]))

    async def sort(self, request: web.Request) -> web.Response:
        """Shelf and Chinese name for the words of a prompt."""
        words = (await request.json())["words"]
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError
        return web.json_response({"rows": self.sorter.sort(w[:2000] for w in words[:1000]), "order": self.sorter.order})

    # ---------------------------------------------------------------- the page 參考
    async def references(self, request: web.Request) -> web.Response:
        return web.json_response(self.store.refs(int(request.query.get("before") or 2**62), 40, request.query.get("q", "")))

    async def add_reference(self, request: web.Request) -> web.Response:
        """Keeps somebody else's picture together with the words inside its file. The same file is kept once, with the words the user gave it."""
        data = await request.read()
        try:
            info = await asyncio.to_thread(reader.read, data)
        except Exception:
            raise Bad("這個檔案不是可以讀的 PNG、WebP 或 JPG 圖片。") from None
        ref_id = hashlib.sha256(data).hexdigest()[:32]
        folder = self.store.folder / "references"
        async with self.keeping:
            old = self.store.ref(ref_id)
            if old:
                self.store.touch_ref(ref_id, int(time.time() * 1000))       # to the front, where the user looks for it
            else:
                file = f"{ref_id}.{info['ending']}"
                size = await asyncio.to_thread(self.small, data, folder / f"{ref_id}_small.webp")
                await asyncio.to_thread((folder / file).write_bytes, data)
                self.store.add_ref({"id": ref_id, "created": int(time.time() * 1000), "name": Path(request.query.get("name", "")).name[:200],
                                    "prompt": info["positive"], "own": int(bool(info["positive"].strip())), "file": file, "width": size[0], "height": size[1]})
        return web.json_response({**self.store.ref(ref_id), "known": bool(old)})

    async def change_reference(self, request: web.Request) -> web.Response:
        body = await request.json()
        if not self.store.describe_ref(str(body["id"]), settings.text(body["prompt"])):
            raise Bad("沒有存到：這張參考圖已經刪掉了。")
        return web.json_response({"ok": True})

    async def remove_reference(self, request: web.Request) -> web.Response:
        async with self.keeping:
            try:
                self.store.remove_ref(str((await request.json())["id"]))
            except PermissionError:     # Windows, while another program reads the file
                raise Bad("這張圖正在被讀取，請稍後再刪一次。") from None
        return web.json_response({"ok": True})

    async def reference_image(self, request: web.Request) -> web.StreamResponse:
        ref = self.store.ref(request.match_info["id"])
        path = self.store.folder / "references" / (f"{ref['id']}_small.webp" if "small" in request.query else ref["file"]) if ref else None
        if not path or not path.is_file():
            raise web.HTTPNotFound()
        kind = {".png": "image/png", ".jpg": "image/jpeg"}.get(path.suffix, "image/webp")
        # Read at once: a file that is still being sent cannot be deleted on Windows.
        return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    async def picker(self, _: web.Request) -> web.Response:
        response = web.json_response(text=self.shelves)
        response.enable_compression()        # a few megabytes
        return response

    async def index(self, _: web.Request) -> web.Response:
        page = (ROOT / "static" / "index.html").read_text(encoding="utf-8").replace("{{v}}", VERSION)
        return web.Response(text=page, content_type="text/html")

    def web(self) -> web.Application:
        named = {(urlsplit("//" + h.split("://")[-1]).hostname or "").lower() for h in self.config.get("allowed_hosts", [])} - {""}
        allowed = LOCAL | named

        @web.middleware
        async def guard(request: web.Request, handler: Any) -> web.StreamResponse:
            # Another web page must not be able to use this one (DNS rebinding, cross-site requests).
            host = (urlsplit("//" + request.host).hostname or "").lower()
            if host not in allowed:
                return web.Response(status=403, text="This address is not allowed. Add it to allowed_hosts in config.json.")
            origin = request.headers.get("Origin")
            source = urlsplit(origin or "")
            if origin and (request.method != "GET" or request.path == "/ws") and source.netloc.lower() != request.host.lower() \
                    and (source.hostname or "").lower() not in named:   # a proxy may show another Host than the browser does
                return web.Response(status=403, text="Cross-site request refused.")
            try:
                response = await handler(request)
            except Bad as error:
                return web.json_response({"error": str(error)}, status=400)
            except ComfyError as error:
                return web.json_response({"error": str(error)}, status=502)
            except (json.JSONDecodeError, KeyError, TypeError, AttributeError, ValueError):
                return web.json_response({"error": "送出的資料格式不對，請重新整理頁面再試。"}, status=400)
            if request.path == "/" or request.path.startswith("/static/"):
                response.headers["Cache-Control"] = "no-cache"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
            return response

        app = web.Application(middlewares=[guard], client_max_size=MAX_UPLOAD)
        app.on_startup.append(self.start)
        app.on_shutdown.append(self.stop)
        app.add_routes([
            web.get("/", self.index), web.get("/ws", self.socket), web.static("/static", ROOT / "static"),
            web.get("/api/init", self.init), web.post("/api/refresh", self.refresh), web.get("/api/library", self.library), web.get("/api/tags", self.suggest), web.get("/api/picker", self.picker),
            web.post("/api/sort", self.sort), web.post("/api/connection", self.save_connection), web.post("/api/connection/test", self.test_connection), web.post("/api/manager", self.manager_login),
            web.get("/api/references", self.references), web.post("/api/references", self.add_reference), web.put("/api/references", self.change_reference),
            web.post("/api/references/remove", self.remove_reference), web.get(r"/api/reference/{id:[0-9a-f]{32}}", self.reference_image),
            web.post("/api/words", self.words), web.post("/api/generate", self.generate), web.post("/api/cancel", self.cancel),
            web.post("/api/menu", self.save_menu), web.post("/api/sets", self.save_sets), web.post("/api/presets", self.save_presets), web.put("/api/model-notes", self.save_notes),
            web.post("/api/upload", self.upload), web.get("/api/input", self.input_image), web.get("/api/preview", self.preview),
            web.get("/api/history", self.history), web.post("/api/history/remove", self.forget), web.get("/api/history/clear", self.clearable), web.post("/api/history/clear", self.clear), web.post("/api/keep", self.keep), web.post("/api/import", self.bring),
            web.get(r"/api/image/{job}/{index:\d+}", self.image), web.get(r"/api/thumb/{job}/{index:\d+}", self.thumb),
            web.post(r"/api/reuse/{job}/{index:\d+}", self.reuse),
        ])
        return app
