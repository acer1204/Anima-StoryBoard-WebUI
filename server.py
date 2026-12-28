"""Start: python server.py [--port 9991] [--host 127.0.0.1] [--open]"""
import argparse
import json
import socket
import sys
import threading
import webbrowser
from pathlib import Path

from aiohttp import web

from darkarts import ROOT, VERSION
from darkarts.app import App

CONFIG = {"comfy_url": "", "host": "127.0.0.1", "port": 9991, "allowed_hosts": [], "data": "data"}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    first = argparse.ArgumentParser(add_help=False)
    first.add_argument("--config", type=Path, default=ROOT / "config.json")
    path = first.parse_known_args()[0].config
    config = {**CONFIG, **(json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {})}
    args = argparse.ArgumentParser(parents=[first])
    args.add_argument("--port", type=int, default=config["port"])
    args.add_argument("--host", default=config["host"])
    args.add_argument("--data", default=config["data"])
    args.add_argument("--open", action="store_true")
    options = args.parse_args()
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", options.port)) == 0:
            print(f"連接埠 {options.port} 已經有程式在用。Anima StoryBoard 可能已經開著：http://127.0.0.1:{options.port}\nPort {options.port} is in use. Anima StoryBoard may be running already at this address.")
            if options.open:
                webbrowser.open(f"http://127.0.0.1:{options.port}")
            return 1
    data = Path(options.data)
    app = App(config, data if data.is_absolute() else ROOT / data, path)
    address = f"http://127.0.0.1:{options.port}"
    print(f"Anima StoryBoard {VERSION}\n網址 Address: {address}\nComfyUI: {config['comfy_url'] or '還沒設定，請在網頁的「設定」填上位址 (not set yet, enter it on the Settings page)'}\n關閉這個視窗就會停止。 Close this window to stop.", flush=True)
    if options.open:
        threading.Timer(1.2, webbrowser.open, (address,)).start()
    web.run_app(app.web(), host=options.host, port=options.port, print=None, access_log=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
