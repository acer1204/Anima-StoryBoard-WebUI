"""Anima StoryBoard: a small web page that drives the ComfyUI workflow "DaSiWa DarkArts C-TI2I"."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
