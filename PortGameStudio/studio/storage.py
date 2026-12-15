import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


def default_root():
    import sys
    candidate = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()
    for parent in candidate.parents:
        if (parent / "Game").is_dir() and (parent / ".github/workflows").is_dir():
            return str(parent)
    return "C:/Port_Game"


def data_home():
    return Path(os.environ.get("PGS_DATA_HOME") or
                Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PortGameStudio")


class Store:
    def __init__(self, home=None):
        self.home = Path(home) if home else data_home()
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "logs").mkdir(exist_ok=True)
        self.db = self.home / "studio.db"
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS projects
                (id TEXT PRIMARY KEY, name TEXT, folder TEXT, title_id TEXT, created REAL);
                CREATE TABLE IF NOT EXISTS jobs
                (id TEXT PRIMARY KEY, kind TEXT, project TEXT, state TEXT, created REAL,
                 updated REAL, message TEXT, payload TEXT, log TEXT);
            """)
            db.execute("UPDATE jobs SET state='interrupted', message='งานในเครื่องถูกขัดจังหวะ; ตรวจไฟล์ก่อนเริ่มใหม่' WHERE state='running'")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, key, default=None):
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))

    @property
    def root(self):
        return Path(self.get("root", default_root())).resolve()

    def projects(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY created")]

    def add_project(self, name, folder, title_id=""):
        folder = str(Path(folder).resolve())
        existing = next((p for p in self.projects() if p["folder"].casefold() == folder.casefold()), None)
        if existing:
            return existing["id"]
        ident = uuid.uuid4().hex[:12]
        with self.connect() as db:
            db.execute("INSERT INTO projects VALUES (?,?,?,?,?)", (ident, name, folder, title_id.upper(), time.time()))
        return ident

    def set_title(self, project, title):
        with self.connect() as db:
            db.execute("UPDATE projects SET title_id=? WHERE id=?", (title.upper(), project))

    def new_job(self, kind, project, payload=None):
        ident = uuid.uuid4().hex[:12]
        stamp = time.time()
        log = str(self.home / "logs" / (ident + ".log"))
        with self.connect() as db:
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                       (ident, kind, project, "running", stamp, stamp, "เริ่มงาน", json.dumps(payload or {}), log))
        return ident

    def update_job(self, ident, **fields):
        if not fields.keys() <= {"state", "message", "payload"}:
            raise ValueError("Unknown job field")
        if "payload" in fields:
            fields["payload"] = json.dumps(fields["payload"], ensure_ascii=False)
        fields["updated"] = time.time()
        with self.connect() as db:
            db.execute("UPDATE jobs SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?",
                       (*fields.values(), ident))

    def jobs(self):
        with self.connect() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY created DESC")]
        for row in rows:
            row["payload"] = json.loads(row["payload"])
        return rows

    def job(self, ident):
        return next(j for j in self.jobs() if j["id"] == ident)
