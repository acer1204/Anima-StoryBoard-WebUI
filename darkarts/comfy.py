"""Talks to ComfyUI: plain requests plus one websocket for progress."""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Awaitable, Callable

import aiohttp


class ComfyError(Exception):
    pass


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
    return "ComfyUI 不接受這次的設定：" + "；".join(dict.fromkeys(l for l in lines if l))[:600]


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

    async def get(self, path: str, seconds: float = 30) -> Any:
        try:
            async with self.session.get(self.url + path, timeout=aiohttp.ClientTimeout(total=seconds, connect=4)) as r:
                if r.status != 200:
                    raise ComfyError(f"ComfyUI 回應 {r.status}")
                return await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error

    async def post(self, path: str, body: Any) -> Any:
        try:
            async with self.session.post(self.url + path, json=body) as r:
                text = await r.text()
                try:
                    data = json.loads(text) if text else {}
                except ValueError:
                    data = {}
                if r.status != 200:
                    raise ComfyError(explain(data) if path == "/prompt" else f"ComfyUI 回應 {r.status}")
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error

    async def upload(self, data: bytes, name: str, kind: str, subfolder: str = "darkarts", place: str = "input") -> dict[str, str]:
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
        try:
            async with self.session.get(self.url + path, params=params) as r:
                if r.status != 200:
                    raise ComfyError("找不到這個檔案，可能已被移走或刪除。")
                return await r.read(), r.content_type
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise ComfyError("連不到 ComfyUI，請先啟動它。") from error

    async def listen(self) -> None:
        """Keeps the websocket open for as long as the program runs."""
        while True:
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
