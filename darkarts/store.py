"""Everything the page remembers: small JSON files and one SQLite file for the pictures."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from pathlib import Path
from typing import Any


class Store:
    def __init__(self, folder: Path):
        self.folder = folder
        (folder / "thumbs").mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(folder / "history.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, created INTEGER, status TEXT, settings TEXT, positive TEXT, negative TEXT,
            images TEXT DEFAULT '[]', seconds REAL, error TEXT)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS by_time ON jobs(created DESC)")
        self.db.commit()

    # ---- small files
    def read(self, name: str, default: Any) -> Any:
        path = self.folder / f"{name}.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except ValueError:
            path.replace(path.with_suffix(".broken.json"))  # keep it, so nothing the user wrote is lost
            return default

    def write(self, name: str, value: Any) -> None:
        path = self.folder / f"{name}.json"
        with self.lock:
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
            if path.exists():
                shutil.copy2(path, path.with_suffix(".bak"))
            os.replace(temp, path)

    # ---- pictures
    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        out = dict(row)
        out["settings"] = json.loads(out["settings"])
        out["images"] = json.loads(out["images"])
        return out

    def add(self, job: dict[str, Any]) -> None:
        with self.lock:
            self.db.execute("INSERT INTO jobs(id,created,status,settings,positive,negative) VALUES(?,?,?,?,?,?)",
                            (job["id"], job["created"], "queued", json.dumps(job["settings"], ensure_ascii=False),
                             job["positive"], job["negative"]))
            self.db.commit()

    def update(self, job_id: str, **values: Any) -> None:
        if "images" in values:
            values["images"] = json.dumps(values["images"])
        names = ",".join(f"{k}=?" for k in values)
        with self.lock:
            self.db.execute(f"UPDATE jobs SET {names} WHERE id=?", (*values.values(), job_id))
            self.db.commit()

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._row(row) if row else None

    def open_jobs(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.db.execute("SELECT * FROM jobs WHERE status IN ('queued','running') ORDER BY created").fetchall()
        return [self._row(r) for r in rows]

    def history(self, before: int, limit: int, search: str) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM jobs WHERE status='done' AND created<? AND positive LIKE ? ESCAPE '\\' ORDER BY created DESC LIMIT ?",
                (before, "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%", limit)).fetchall()
        return [self._row(r) for r in rows]

    def remove(self, job_id: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
            self.db.commit()
        for path in (self.folder / "thumbs").glob(f"{job_id}_*.webp"):
            path.unlink(missing_ok=True)
