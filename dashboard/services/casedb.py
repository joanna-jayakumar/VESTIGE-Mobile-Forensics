"""SQLite case management and simulated chain-of-custody log (educational workflow).

All SQL uses parameter binding.  The custody log is append-only by application
convention only; it is NOT an independently certified or tamper-proof custody system.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

CASE_ID_RE = re.compile(r"^VST-\d{4}-\d{3}$")
EVIDENCE_ID_RE = re.compile(r"^EV-\d{3}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, investigator TEXT NOT NULL,
  description TEXT, created_utc TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open');
CREATE TABLE IF NOT EXISTS evidence (
  id TEXT NOT NULL, case_id TEXT NOT NULL REFERENCES cases(id), label TEXT NOT NULL,
  source_type TEXT NOT NULL, synthetic INTEGER NOT NULL, scenario_id TEXT,
  acquired_utc TEXT NOT NULL, operator TEXT NOT NULL, method TEXT NOT NULL,
  source_description TEXT, original_dir TEXT NOT NULL, working_dir TEXT NOT NULL,
  reference_json TEXT, reference_sha256 TEXT, reference_source TEXT,
  PRIMARY KEY (case_id, id));
CREATE TABLE IF NOT EXISTS evidence_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
  filename TEXT NOT NULL, original_name TEXT NOT NULL, size_bytes INTEGER NOT NULL,
  sha256_original TEXT NOT NULL, sha256_working TEXT NOT NULL,
  original_path TEXT NOT NULL, working_path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS custody (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, evidence_id TEXT,
  ts_utc TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, details TEXT, sha256 TEXT);
CREATE TABLE IF NOT EXISTS bookmarks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
  event_key TEXT NOT NULL, event_id TEXT NOT NULL, label TEXT, created_utc TEXT NOT NULL,
  UNIQUE(case_id, evidence_id, event_key));
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, evidence_id TEXT,
  event_key TEXT, event_id TEXT, author TEXT NOT NULL, body TEXT NOT NULL, created_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
  filename TEXT NOT NULL, sha256 TEXT NOT NULL, author TEXT NOT NULL, created_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CaseDB:
    def __init__(self, path: Path | str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    def _all(self, sql, args=()):
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def _one(self, sql, args=()):
        with self._conn() as c:
            r = c.execute(sql, args).fetchone()
            return dict(r) if r else None

    def _exec(self, sql, args=()):
        with self._conn() as c:
            cur = c.execute(sql, args)
            return cur.lastrowid

    # settings
    def get_setting(self, key, default=None):
        r = self._one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set_setting(self, key, value):
        self._exec("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, value))

    # cases
    def create_case(self, name: str, investigator: str, description: str = "") -> str:
        year = datetime.now(timezone.utc).year
        n = self._one("SELECT COUNT(*) AS n FROM cases WHERE id LIKE ?", (f"VST-{year}-%",))["n"] + 1
        cid = f"VST-{year}-{n:03d}"
        while self.get_case(cid):
            n += 1
            cid = f"VST-{year}-{n:03d}"
        self._exec("INSERT INTO cases(id,name,investigator,description,created_utc) VALUES(?,?,?,?,?)",
                   (cid, name, investigator, description, now_utc()))
        self.log(cid, None, investigator, "CASE_CREATED", f"Case '{name}' opened")
        return cid

    def get_case(self, cid):
        return self._one("SELECT * FROM cases WHERE id=?", (cid,))

    def list_cases(self):
        return self._all("SELECT * FROM cases ORDER BY created_utc DESC, id DESC")

    # evidence
    def next_evidence_id(self, case_id) -> str:
        n = self._one("SELECT COUNT(*) AS n FROM evidence WHERE case_id=?", (case_id,))["n"] + 1
        return f"EV-{n:03d}"

    def add_evidence(self, **f):
        self._exec("""INSERT INTO evidence(id,case_id,label,source_type,synthetic,scenario_id,acquired_utc,
                   operator,method,source_description,original_dir,working_dir,reference_json,
                   reference_sha256,reference_source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (f["id"], f["case_id"], f["label"], f["source_type"], int(f["synthetic"]),
                    f.get("scenario_id"), f["acquired_utc"], f["operator"], f["method"],
                    f.get("source_description"), f["original_dir"], f["working_dir"],
                    f.get("reference_json"), f.get("reference_sha256"), f.get("reference_source")))

    def get_evidence(self, case_id, eid):
        return self._one("SELECT * FROM evidence WHERE case_id=? AND id=?", (case_id, eid))

    def list_evidence(self, case_id):
        return self._all("SELECT * FROM evidence WHERE case_id=? ORDER BY id", (case_id,))

    def add_file(self, **f):
        self._exec("""INSERT INTO evidence_files(case_id,evidence_id,filename,original_name,size_bytes,
                   sha256_original,sha256_working,original_path,working_path) VALUES(?,?,?,?,?,?,?,?,?)""",
                   (f["case_id"], f["evidence_id"], f["filename"], f["original_name"], f["size_bytes"],
                    f["sha256_original"], f["sha256_working"], f["original_path"], f["working_path"]))

    def list_files(self, case_id, eid):
        return self._all("SELECT * FROM evidence_files WHERE case_id=? AND evidence_id=? ORDER BY filename",
                         (case_id, eid))

    # custody
    def log(self, case_id, evidence_id, actor, action, details="", sha256=None):
        self._exec("INSERT INTO custody(case_id,evidence_id,ts_utc,actor,action,details,sha256) VALUES(?,?,?,?,?,?,?)",
                   (case_id, evidence_id, now_utc(), actor, action, details, sha256))

    def custody(self, case_id):
        return self._all("SELECT * FROM custody WHERE case_id=? ORDER BY id", (case_id,))

    # bookmarks
    def get_bookmark(self, case_id, eid, key):
        return self._one("SELECT * FROM bookmarks WHERE case_id=? AND evidence_id=? AND event_key=?",
                         (case_id, eid, key))

    def add_bookmark(self, case_id, eid, key, event_id, label=""):
        self._exec("""INSERT OR IGNORE INTO bookmarks(case_id,evidence_id,event_key,event_id,label,created_utc)
                   VALUES(?,?,?,?,?,?)""", (case_id, eid, key, event_id, label, now_utc()))

    def remove_bookmark(self, case_id, eid, key):
        self._exec("DELETE FROM bookmarks WHERE case_id=? AND evidence_id=? AND event_key=?", (case_id, eid, key))

    def bookmarks(self, case_id, eid=None):
        if eid:
            return self._all("SELECT * FROM bookmarks WHERE case_id=? AND evidence_id=? ORDER BY id", (case_id, eid))
        return self._all("SELECT * FROM bookmarks WHERE case_id=? ORDER BY id", (case_id,))

    # notes
    def get_note(self, case_id, note_id):
        return self._one("SELECT * FROM notes WHERE case_id=? AND id=?", (case_id, note_id))

    def add_note(self, case_id, author, body, eid=None, key=None, event_id=None):
        return self._exec("""INSERT INTO notes(case_id,evidence_id,event_key,event_id,author,body,created_utc)
                          VALUES(?,?,?,?,?,?,?)""", (case_id, eid, key, event_id, author, body, now_utc()))

    def notes(self, case_id, eid=None):
        if eid:
            return self._all("SELECT * FROM notes WHERE case_id=? AND (evidence_id=? OR evidence_id IS NULL) ORDER BY id",
                             (case_id, eid))
        return self._all("SELECT * FROM notes WHERE case_id=? ORDER BY id", (case_id,))

    def update_note(self, case_id, note_id, body):
        self._exec("UPDATE notes SET body=? WHERE case_id=? AND id=?", (body, case_id, note_id))

    def delete_note(self, case_id, note_id):
        self._exec("DELETE FROM notes WHERE case_id=? AND id=?", (case_id, note_id))

    # reports
    def add_report(self, case_id, eid, filename, sha256, author):
        self._exec("INSERT INTO reports(case_id,evidence_id,filename,sha256,author,created_utc) VALUES(?,?,?,?,?,?)",
                   (case_id, eid, filename, sha256, author, now_utc()))

    def reports(self, case_id):
        return self._all("SELECT * FROM reports WHERE case_id=? ORDER BY id DESC", (case_id,))
