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
        (folder / "unsaved").mkdir(exist_ok=True)
        (folder / "references").mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(folder / "history.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, created INTEGER, status TEXT, settings TEXT, positive TEXT, negative TEXT,
            images TEXT DEFAULT '[]', seconds REAL, error TEXT)""")
        names = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
        if "kept" not in names:   # before v1.01.00 every picture was kept
            self.db.execute("ALTER TABLE jobs ADD COLUMN kept INTEGER DEFAULT 1")
            self.db.execute("ALTER TABLE jobs ADD COLUMN origin TEXT DEFAULT ''")
        if "listed" not in names:   # shown in the row under the picture on the page 生成; the gallery does not care
            self.db.execute("ALTER TABLE jobs ADD COLUMN listed INTEGER DEFAULT 1")
        self.db.execute("CREATE INDEX IF NOT EXISTS by_time ON jobs(created DESC)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS refs(
            id TEXT PRIMARY KEY, created INTEGER, name TEXT, prompt TEXT, own INTEGER, file TEXT, width INTEGER, height INTEGER)""")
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
            self.db.execute("INSERT INTO jobs(id,created,status,settings,positive,negative,kept,origin) VALUES(?,?,?,?,?,?,?,?)",
                            (job["id"], job["created"], job["status"], json.dumps(job["settings"], ensure_ascii=False),
                             job["positive"], job["negative"], int(job["kept"]), job.get("origin", "")))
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

    @staticmethod
    def _like(search: str) -> str:
        return "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

    def history(self, before: int, limit: int, search: str, kept: bool | None = None) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM jobs WHERE status='done' AND created<? AND (? IS NULL OR kept=?) AND positive LIKE ? ESCAPE '\\' ORDER BY created DESC LIMIT ?",
                (before, kept, kept, self._like(search), limit)).fetchall()
        return [self._row(r) for r in rows]

    def recent(self, limit: int) -> list[dict[str, Any]]:
        """The row under the picture: made here and not cleared away."""
        with self.lock:
            rows = self.db.execute("SELECT * FROM jobs WHERE status='done' AND listed=1 AND origin='' ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [self._row(r) for r in rows]

    def clearable(self) -> tuple[list[str], list[str]]:
        """What clearing the row would delete (not in the gallery), and what it would only take out of the row."""
        with self.lock:
            rows = self.db.execute("SELECT id,kept FROM jobs WHERE status='done' AND (kept=0 OR (listed=1 AND origin=''))").fetchall()
        return [r["id"] for r in rows if not r["kept"]], [r["id"] for r in rows if r["kept"]]

    def unlist(self, job_id: str) -> None:
        with self.lock:
            self.db.execute("UPDATE jobs SET listed=0 WHERE id=?", (job_id,))
            self.db.commit()

    def remove(self, job_id: str) -> None:
        for folder in ("thumbs", "unsaved"):      # the row last: when a file is in use, the user can try again
            for path in (self.folder / folder).glob(f"{job_id}_*"):
                path.unlink(missing_ok=True)
        with self.lock:
            self.db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
            self.db.commit()

    def old_unsaved(self, limit: int) -> list[str]:
        with self.lock:
            rows = self.db.execute("SELECT id FROM jobs WHERE status='done' AND kept=0 ORDER BY created DESC LIMIT -1 OFFSET ?", (limit,)).fetchall()
        return [r[0] for r in rows]

    def copy_of(self, job_id: str, index: int) -> Path | None:
        """Our own copy of a picture that is not in the gallery; ComfyUI empties its temp folder at every start."""
        return next(iter((self.folder / "unsaved").glob(f"{job_id}_{index}.*")), None)

    # ---- pictures of the page 參考: other people's, kept apart from the gallery
    def ref(self, ref_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM refs WHERE id=?", (ref_id,)).fetchone()
        return dict(row) if row else None

    def add_ref(self, ref: dict[str, Any]) -> None:
        with self.lock:
            self.db.execute("INSERT INTO refs(id,created,name,prompt,own,file,width,height) VALUES(:id,:created,:name,:prompt,:own,:file,:width,:height)", ref)
            self.db.commit()

    def touch_ref(self, ref_id: str, now: int) -> None:
        with self.lock:
            self.db.execute("UPDATE refs SET created=? WHERE id=?", (now, ref_id))
            self.db.commit()

    def describe_ref(self, ref_id: str, prompt: str) -> bool:
        """Only for a picture without words of its own (own=0): those of the file are never lost."""
        with self.lock:
            done = self.db.execute("UPDATE refs SET prompt=? WHERE id=? AND own=0", (prompt, ref_id)).rowcount
            self.db.commit()
        return bool(done)

    def refs(self, before: int, limit: int, search: str) -> list[dict[str, Any]]:
        words = self._like(search)
        with self.lock:
            rows = self.db.execute("SELECT * FROM refs WHERE created<? AND (prompt LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\') ORDER BY created DESC LIMIT ?",
                                   (before, words, words, limit)).fetchall()
        return [dict(r) for r in rows]

    def remove_ref(self, ref_id: str) -> None:
        ref = self.ref(ref_id)
        if not ref:
            return
        for name in (ref["file"], f"{ref_id}_small.webp"):      # the row last: when a file is in use, the user can try again
            (self.folder / "references" / name).unlink(missing_ok=True)
        with self.lock:
            self.db.execute("DELETE FROM refs WHERE id=?", (ref_id,))
            self.db.commit()
