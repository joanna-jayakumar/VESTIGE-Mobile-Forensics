"""Evidence file parsing (untrusted input) and CSV export."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field

from .schema import FIELD_NAMES, validate_record

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_LINE_BYTES = 16 * 1024


class EvidenceTooLarge(ValueError):
    pass


@dataclass
class Line:
    line_no: int
    raw: str
    record: dict | None
    errors: list[str] = field(default_factory=list)
    final: bool = False
    terminated: bool = True

    @property
    def ok(self) -> bool:
        return self.record is not None and not self.errors


def _reject_constant(name):
    raise ValueError(f"non-standard JSON constant {name}")


def _no_duplicate_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key '{str(k)[:40]}'")
        out[k] = v
    return out


def parse_jsonl(data: bytes) -> dict:
    """Parse JSON Lines bytes. Never raises for malformed content; reports it."""
    if len(data) > MAX_FILE_BYTES:
        raise EvidenceTooLarge(f"file exceeds {MAX_FILE_BYTES} bytes")
    ends_nl = data.endswith(b"\n")
    chunks = data.split(b"\n")
    if ends_nl:
        chunks = chunks[:-1]
    lines: list[Line] = []
    last_index = len(chunks) - 1
    for i, chunk in enumerate(chunks):
        line_no = i + 1
        is_final = i == last_index
        terminated = (not is_final) or ends_nl
        if chunk.endswith(b"\r"):
            chunk = chunk[:-1]
        if not chunk.strip():
            if not is_final:
                lines.append(Line(line_no, "", None, ["empty line"], is_final, terminated))
            continue
        if len(chunk) > MAX_LINE_BYTES:
            lines.append(Line(line_no, chunk[:200].decode("utf-8", "replace"), None,
                              ["line exceeds maximum record length"], is_final, terminated))
            continue
        try:
            text = chunk.decode("utf-8")
        except UnicodeDecodeError:
            lines.append(Line(line_no, chunk[:200].decode("utf-8", "replace"), None,
                              ["invalid UTF-8"], is_final, terminated))
            continue
        try:
            obj = json.loads(text, parse_constant=_reject_constant,
                             object_pairs_hook=_no_duplicate_keys)
        except (ValueError, RecursionError) as exc:
            lines.append(Line(line_no, text, None, [f"JSON parse error: {str(exc)[:120]}"],
                              is_final, terminated))
            continue
        errs = validate_record(obj)
        lines.append(Line(line_no, text, obj if isinstance(obj, dict) else None, errs,
                          is_final, terminated))
    malformed_final = bool(lines) and lines[-1].final and not lines[-1].ok and not ends_nl
    return {"lines": lines, "size": len(data), "ends_with_newline": ends_nl,
            "malformed_final": malformed_final}


def serialize_record(rec: dict) -> str:
    """Serialise a record as one JSONL line (schema field order, ASCII)."""
    ordered = {k: rec.get(k) for k in FIELD_NAMES}
    return json.dumps(ordered, separators=(",", ":"), ensure_ascii=True) + "\n"


def records_to_csv(records: list[dict], extra: tuple[str, ...] = ()) -> str:
    buf = io.StringIO()
    cols = list(extra) + FIELD_NAMES
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in records:
        row = []
        for c in cols:
            v = r.get(c)
            s = "" if v is None else str(v)
            if s[:1] in ("=", "+", "-", "@") and not s.lstrip("-").isdigit():
                s = "'" + s  # neutralise spreadsheet formula injection
            row.append(s)
        w.writerow(row)
    return buf.getvalue()
