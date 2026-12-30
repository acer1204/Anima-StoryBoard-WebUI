"""Talks to ComfyUI: plain requests plus one websocket for progress."""
from __future__ import annotations

import asyncio
import json
import re
import unicodedata
import uuid
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

import aiohttp


NO_ADDRESS = "還沒設定 ComfyUI 的位址。請到「設定」頁最上面的「ComfyUI 連線」填上。"


class ComfyError(Exception):
    def __init__(self, text: str, status: int = 0):
        super().__init__(text)
        self.status = status       # of the answer, 0 without one


def address(text: Any) -> str:
    """What the user typed or copied from the browser as http://host:port. ValueError: not an address."""
    text = unicodedata.normalize("NFKC", str(text or "")).strip()
    if "://" not in text:
        text = "http://" + text
    parts = urlsplit(text)
    host, port = parts.hostname or "", parts.port      # port: ValueError if it is no number up to 65535
    if parts.scheme not in ("http", "https") or not re.fullmatch(r"[\w.:-]+", host, re.A) or "@" in parts.netloc or re.search(r"[\s\\\"<>]", text):
        raise ValueError(text)
    if host == "0.0.0.0":       # ComfyUI shows this for "all addresses"; one cannot connect to it
        host = "127.0.0.1"
    return f"{parts.scheme}://{f'[{host}]' if ':' in host else host}{f':{port}' if port else ''}{parts.path.rstrip('/')}"


def explain(body: Any) -> str:
    """ComfyUI's refusal in one readable line per problem."""
    if not isinstance(body, dict):
        return "ComfyUI 不接受這次的設定。"
    lines = []
    for node in (body.get("node_errors") or {}).values():
        for error in node.get("errors", []):
            lines.append(f"{node.get('class_type', '')}：{error.get('message', '')} {error.get('details', '')}".strip())
    if not lines:
        lines.append((body.get("error") or {}).get("message", "") if isinstance(body.get("error"), dict) else str(body.get("error", "")))
    reasons = "；".join(dict.fromkeys(l for l in lines if l))
    return f"ComfyUI 不接受這次的設定：{reasons[:600]}"


class Comfy:
    def __init__(self, url: str, on_event: Callable[[str, Any], Awaitable[None]]):
        self.url = url.rstrip("/")
        self.client_id = "darkarts-" + uuid.uuid4().hex
        self.on_event = on_event
        self.online = False
        self.session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30, connect=4))

    async def close(self) -> None:
        if self.session:
            await self.session.close()

    async def probe(self, url: str) -> dict[str, Any]:
        """Asks a ComfyUI at any address who it is."""
        try:
            async with self.session.get(url + "/system_stats", timeout=aiohttp.ClientTimeout(total=8, connect=4), allow_redirects=False) as r:
                data = await r.json(content_type=None) if r.status == 200 else None
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到這個位址。請確認 ComfyUI 已經啟動，位址和連接埠沒有打錯。") from error
        except ValueError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("system"), dict):
            raise ComfyError("這個位址有回應，但不是 ComfyUI。請檢查連接埠。")
        return data

    async def get(self, path: str, seconds: float = 30, url: str = "") -> Any:
        self.need(url)
        try:
            async with self.session.get((url or self.url) + path, timeout=aiohttp.ClientTimeout(total=seconds, connect=4)) as r:
                if r.status != 200:
                    raise ComfyError(f"ComfyUI 回應 {r.status}", r.status)
                return await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error
        except ValueError as error:       # some other web page
            raise ComfyError("設定的位址有回應，但不是 ComfyUI。請到「設定」頁檢查「ComfyUI 連線」。") from error

    def need(self, url: str = "") -> None:
        if not (url or self.url):
            raise ComfyError(NO_ADDRESS)

    async def post(self, path: str, body: Any, headers: dict[str, str] | None = None) -> Any:
        self.need()
        try:
            async with self.session.post(self.url + path, json=body, headers=headers) as r:
                text = await r.text()
                try:
                    data = json.loads(text) if text else {}
                except ValueError:
                    data = {}
                if r.status != 200:
                    raise ComfyError(explain(data) if path == "/prompt" else f"ComfyUI 回應 {r.status}", r.status)
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error

    async def upload(self, data: bytes, name: str, kind: str, subfolder: str = "darkarts", place: str = "input") -> dict[str, str]:
        self.need()
        form = aiohttp.FormData(quote_fields=False)
        form.add_field("image", data, filename=name, content_type=kind)
        form.add_field("subfolder", subfolder)
        form.add_field("type", place)
        if place == "input":   # there the name is made from the content; elsewhere ComfyUI picks a free name
            form.add_field("overwrite", "true")
        try:
            async with self.session.post(self.url + "/upload/image", data=form) as r:
                if r.status != 200:
                    raise ComfyError(f"圖片傳不進 ComfyUI（{r.status}）")
                answer = await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error
        return {"filename": answer["name"], "subfolder": answer.get("subfolder", ""), "type": answer.get("type", place)}

    async def fetch(self, path: str, params: dict[str, str] | None = None) -> tuple[bytes, str]:
        self.need()
        try:
            async with self.session.get(self.url + path, params=params) as r:
                if r.status != 200:
                    raise ComfyError("找不到這個檔案，可能已被移走或刪除。")
                return await r.read(), r.content_type
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error

    async def listen(self) -> None:
        """Keeps the websocket open until the program ends or gets another address."""
        while self.url:
            try:
                async with self.session.ws_connect(f"{self.url}/ws?clientId={self.client_id}", heartbeat=30,
                                                   max_msg_size=64 << 20) as ws:
                    self.online = True
                    await self.on_event("online", True)
                    async for message in ws:
                        if message.type == aiohttp.WSMsgType.TEXT:
                            data = json.loads(message.data)
                            await self.on_event(data.get("type", ""), data.get("data") or {})
                        elif message.type == aiohttp.WSMsgType.BINARY and int.from_bytes(message.data[:4], "big") == 1:
                            await self.on_event("preview", message.data[8:])
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            if self.online:
                self.online = False
                await self.on_event("online", False)
            await asyncio.sleep(3)
