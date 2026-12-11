"""Interactive tampering laboratory operating on DISPOSABLE copies only.

The original evidence file is read (never written).  Each lab copy lives in
evidence/<case>/<evidence>/lab/<session>.LAB.jsonl and can be reset or exported.
"""
from __future__ import annotations

import difflib
import json
import re

from .evidence_io import parse_jsonl, serialize_record
from .integrity import event_hash, seal_chain, sha256_hex, verify_session
from .schema import FIELD_INDEX, STR_RE
from .workspace import AcquisitionError, Workspace

MODIFIABLE = ("event_type", "app", "action", "object_id", "outcome", "detail", "screen",
              "utc_ms", "uptime_ms", "gesture", "touch_x0", "touch_y0")
SID_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")
MAX_LAB_LINES = 20000


class LabError(ValueError):
    pass


class TamperLab:
    def __init__(self, ws: Workspace):
        self.ws = ws

    def _session_file(self, case_id, eid, session_id):
        b = self.ws.bundle(case_id, eid)
        for s in b["sessions"]:
            if s["session_id"] == session_id:
                return s["filename"]
        raise LabError("session not found")

    def _path(self, case_id, eid, session_id):
        if not SID_RE.match(session_id or ""):
            raise LabError("invalid session id")
        return self.ws.evidence_root(case_id, eid) / "lab" / f"{session_id}.LAB.jsonl"

    def _original_lines(self, case_id, eid, session_id) -> list[str]:
        data = self.ws.original_bytes(case_id, eid, self._session_file(case_id, eid, session_id))
        return data.decode("utf-8", "replace").splitlines(keepends=True)

    def lines(self, case_id, eid, session_id) -> list[str]:
        p = self._path(case_id, eid, session_id)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("".join(self._original_lines(case_id, eid, session_id)), "utf-8", newline="")
            self.ws.db.log(case_id, eid, "lab", "LAB_COPY_CREATED",
                           f"Disposable tampering-laboratory copy of {session_id} created from original")
        return p.read_text("utf-8").splitlines(keepends=True)

    def _save(self, case_id, eid, session_id, lines):
        if len(lines) > MAX_LAB_LINES:
            raise LabError("lab copy too large")
        self._path(case_id, eid, session_id).write_text("".join(lines), "utf-8", newline="")

    def reset(self, case_id, eid, session_id):
        p = self._path(case_id, eid, session_id)
        if p.exists():
            p.unlink()
        self.ws.db.log(case_id, eid, "lab", "LAB_COPY_RESET", f"Lab copy of {session_id} discarded")

    @staticmethod
    def _rec(lines, i):
        if not 0 <= i < len(lines):
            raise LabError("line index out of range")
        try:
            return json.loads(lines[i])
        except ValueError:
            raise LabError("selected line is not a parseable record") from None

    def apply(self, case_id, eid, session_id, op: str, p: dict) -> str:
        lines = self.lines(case_id, eid, session_id)
        idx = int(p.get("index", -1)) if str(p.get("index", "")).lstrip("-").isdigit() else -1
        msg = ""
        if op == "modify":
            field, value = p.get("field"), p.get("value")
            if field not in MODIFIABLE:
                raise LabError("field cannot be modified in the laboratory")
            r = self._rec(lines, idx)
            kind = FIELD_INDEX[field][1]
            if value in (None, "", "null"):
                value = None
            elif kind == "int":
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    raise LabError("value must be an integer") from None
            elif not STR_RE.match(str(value)):
                raise LabError("value contains characters not permitted by the schema")
            old = r.get(field)
            r[field] = value
            lines[idx] = serialize_record(r)
            msg = f"Line {idx + 1}: {field} changed from {old!r} to {value!r} (hash not recomputed)"
        elif op == "delete":
            self._rec(lines, idx)
            del lines[idx]
            msg = f"Line {idx + 1} deleted"
        elif op == "duplicate":
            self._rec(lines, idx)
            lines.insert(idx + 1, lines[idx])
            msg = f"Line {idx + 1} duplicated"
        elif op == "insert":
            base = self._rec(lines, idx)
            fab = dict(base)
            for k in ("touch_x0", "touch_y0", "touch_x1", "touch_y1", "gesture", "duration_ms",
                      "distance_px", "direction_deg", "speed_pxps", "detail", "prev_screen"):
                fab[k] = None
            fab.update(event_type="OBJECT_VIEW", action="fabricated_view", object_id="FILE-99", outcome="ok",
                       seq=base["seq"] + 1, event_id=f"{base['session_id']}-{base['seq'] + 1:06d}",
                       uptime_ms=base["uptime_ms"] + 10,
                       utc_ms=base["utc_ms"] + 10 if base.get("utc_ms") is not None else None,
                       prev_hash=base["hash"])
            fab["hash"] = event_hash(fab)
            lines.insert(idx + 1, serialize_record(fab))
            msg = f"Fabricated record inserted after line {idx + 1} (its own hash is valid and links to line {idx + 1})"
        elif op == "reorder":
            j = int(p.get("index2", idx + 1))
            self._rec(lines, idx), self._rec(lines, j)
            lines[idx], lines[j] = lines[j], lines[idx]
            msg = f"Lines {idx + 1} and {j + 1} swapped"
        elif op == "timestamp":
            r = self._rec(lines, idx)
            delta = int(p.get("delta_ms", 0))
            if r.get("utc_ms") is not None:
                r["utc_ms"] += delta
                msg = f"Line {idx + 1}: utc_ms shifted by {delta} ms"
            else:
                r["uptime_ms"] = max(0, r["uptime_ms"] + delta)
                msg = f"Line {idx + 1}: no wall-clock time recorded; uptime_ms shifted by {delta} ms"
            lines[idx] = serialize_record(r)
        elif op == "truncate":
            keep = int(p.get("keep", len(lines)))
            if not 0 <= keep <= len(lines):
                raise LabError("invalid truncation length")
            lines = lines[:keep]
            msg = f"Evidence truncated to {keep} line(s)"
        elif op == "recompute":
            parsed = parse_jsonl("".join(lines).encode("utf-8"))
            recs = [ln.record for ln in parsed["lines"] if ln.record is not None and isinstance(ln.record, dict)]
            try:
                seal_chain(recs)
                lines = [serialize_record(r) for r in recs]
            except (KeyError, TypeError):
                raise LabError("chain cannot be recomputed over records with missing fields") from None
            dropped = len(parsed["lines"]) - len(recs)
            msg = "Hash chain recomputed over the modified copy in its current order" + \
                  (f"; {dropped} unparseable line(s) dropped" if dropped else "")
        else:
            raise LabError("unknown operation")
        self._save(case_id, eid, session_id, lines)
        self.ws.db.log(case_id, eid, "lab", "LAB_MODIFICATION", f"{session_id}: {msg}")
        return msg

    def compare(self, case_id, eid, session_id) -> dict:
        orig = self._original_lines(case_id, eid, session_id)
        lab = self.lines(case_id, eid, session_id)
        ref = self.ws.reference_entry(case_id, eid, session_id)

        def verify(lines):
            data = "".join(lines).encode("utf-8")
            v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), ref)
            return v

        vo, vl = verify(orig), verify(lab)

        def row(lines, i, v):
            if i is None:
                return None
            try:
                r = json.loads(lines[i])
                summ = {"seq": r.get("seq"), "event_id": r.get("event_id"), "event_type": r.get("event_type"),
                        "action": r.get("action"), "object_id": r.get("object_id"), "outcome": r.get("outcome"),
                        "utc_ms": r.get("utc_ms"), "hash": str(r.get("hash", ""))[:12]}
            except ValueError:
                summ = {"malformed": True, "raw": lines[i][:80]}
            summ["index"] = i
            summ["codes"] = v["line_codes"].get(i + 1, [])
            return summ

        rows = []
        sm = difflib.SequenceMatcher(None, orig, lab, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            n = max(i2 - i1, j2 - j1)
            for k in range(n):
                oi = i1 + k if i1 + k < i2 else None
                mi = j1 + k if j1 + k < j2 else None
                kind = tag if tag != "replace" else ("replace" if oi is not None and mi is not None
                                                     else ("delete" if mi is None else "insert"))
                if tag == "equal":
                    kind = "equal"
                rows.append({"kind": kind, "o": row(orig, oi, vo), "m": row(lab, mi, vl)})
        strip = lambda v: {k: v[k] for k in ("state", "label", "internal", "reference", "findings", "file_sha256")}
        return {"session_id": session_id, "rows": rows, "original": strip(vo), "modified": strip(vl),
                "reference_present": ref is not None, "changed": orig != lab,
                "original_lines": len(orig), "modified_lines": len(lab)}

    def export(self, case_id, eid, session_id) -> tuple[str, bytes]:
        data = "".join(self.lines(case_id, eid, session_id)).encode("utf-8")
        self.ws.db.log(case_id, eid, "lab", "LAB_EXPORT", f"Modified lab copy of {session_id} exported",
                       sha256_hex(data))
        return f"LAB_MODIFIED_{eid}_{session_id}.jsonl", data
