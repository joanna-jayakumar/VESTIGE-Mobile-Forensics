"""Cryptographic integrity: canonical serialisation, SHA-256 hash chain and verification.

Canonical byte representation (identical in Python and Arduino C++):

    "VESTIGE-EVT/1\n"
    for each field in HASHED_FIELDS (schema order, every field except "hash"):
        <field name> "=" <value> "\n"

    value encoding:  null -> "~"   integer -> base-10 ASCII, '-' for negatives, no leading zeros
                     string -> the string itself (schema restricts to [A-Za-z0-9_.:-/])
    All bytes are ASCII.  hash = lowercase hex SHA-256(canonical bytes).

Genesis hash for seq 1 of a session:
    SHA-256("VESTIGE-GENESIS/1\n" + device_id + "\n" + session_id + "\n")
"""
from __future__ import annotations

import hashlib
from typing import Iterable

from .schema import CANONICAL_TAG, GENESIS_TAG, HASHED_FIELDS

FAIL_CODES = {
    "SCHEMA_INVALID": "Record does not satisfy the evidence schema",
    "MALFORMED_RECORD": "Line is not a parseable evidence record",
    "HASH_MISMATCH": "Stored hash does not match recomputed hash (record content altered)",
    "CHAIN_BREAK": "prev_hash does not match the hash of the preceding record",
    "GENESIS_MISMATCH": "First record does not link to the session genesis hash",
    "SEQ_START": "First record does not have seq 1",
    "SEQ_GAP": "Sequence gap: one or more records missing",
    "SEQ_REVERSAL": "Sequence number decreases (records out of order)",
    "DUPLICATE": "Duplicate sequence number or event id",
    "UPTIME_REVERSAL": "Monotonic uptime decreases within a session",
    "SESSION_MISMATCH": "Record belongs to a different device or session",
}
WARN_CODES = {
    "INCOMPLETE_FINAL_RECORD": "Final line is incomplete (consistent with interrupted write)",
    "NO_SESSION_END": "Session has no SESSION_END record (unexpected termination)",
    "UTC_REVERSAL": "Wall-clock timestamp decreases while uptime increases",
}


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def encode_value(v) -> str:
    if v is None:
        return "~"
    if isinstance(v, bool):
        raise TypeError("booleans are not permitted in evidence records")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return v
    raise TypeError(f"unsupported value type {type(v).__name__}")


def canonical_bytes(rec: dict) -> bytes:
    parts = [CANONICAL_TAG, "\n"]
    for name in HASHED_FIELDS:
        parts.append(name)
        parts.append("=")
        parts.append(encode_value(rec.get(name)))
        parts.append("\n")
    return "".join(parts).encode("ascii")


def event_hash(rec: dict) -> str:
    return sha256_hex(canonical_bytes(rec))


def genesis_hash(device_id: str, session_id: str) -> str:
    return sha256_hex(f"{GENESIS_TAG}\n{device_id}\n{session_id}\n".encode("ascii"))


def seal_chain(records: list[dict]) -> list[dict]:
    """(Re)compute prev_hash/hash for records in their current order. Mutates and returns."""
    if not records:
        return records
    prev = genesis_hash(records[0]["device_id"], records[0]["session_id"])
    for r in records:
        r["prev_hash"] = prev
        r["hash"] = event_hash(r)
        prev = r["hash"]
    return records


STATE_LABELS = {
    "verified": "Verified against trusted reference",
    "consistent": "Internally consistent - no trusted reference",
    "warning": "Internally consistent - with warnings",
    "failed": "Integrity failure",
    "ref_failed": "Internally consistent but does not match trusted reference",
}


def _finding(code, line=None, rec=None, message=None, severity=None):
    sev = severity or ("failure" if code in FAIL_CODES else "warning")
    return {
        "code": code, "severity": sev,
        "line_no": getattr(line, "line_no", None),
        "seq": rec.get("seq") if rec else None,
        "event_id": rec.get("event_id") if rec else None,
        "message": message or FAIL_CODES.get(code) or WARN_CODES.get(code, code),
    }


def verify_session(lines: list, file_sha256: str | None = None, reference: dict | None = None) -> dict:
    """Verify one session file.

    lines: list of evidence_io.Line in file order.
    reference: trusted reference entry {sha256, event_count, final_hash, ...} or None.
    """
    findings: list[dict] = []
    malformed = []
    good = []
    for ln in lines:
        if ln.ok:
            good.append(ln)
            continue
        if ln.final and not ln.terminated and ln.record is None:
            malformed.append({"line_no": ln.line_no, "error": "; ".join(ln.errors), "final": True})
            findings.append(_finding("INCOMPLETE_FINAL_RECORD", ln))
        else:
            code = "SCHEMA_INVALID" if ln.record is not None else "MALFORMED_RECORD"
            malformed.append({"line_no": ln.line_no, "error": "; ".join(ln.errors), "final": ln.final})
            findings.append(_finding(code, ln, ln.record if isinstance(ln.record, dict) else None,
                                     f"{FAIL_CODES[code]}: {'; '.join(ln.errors)[:160]}"))

    chain = []
    per_line_codes: dict[int, list[str]] = {}
    recs = [ln.record for ln in good]
    stored = [r["hash"] for r in recs]
    hash_index = {}
    for i, h in enumerate(stored):
        hash_index.setdefault(h, i)
    all_seqs = {r["seq"] for r in recs}
    seen_seq: dict[int, int] = {}
    seen_eid: dict[str, int] = {}
    device_id = recs[0]["device_id"] if recs else None
    session_id = recs[0]["session_id"] if recs else None
    genesis = genesis_hash(device_id, session_id) if recs else None

    for i, ln in enumerate(good):
        r = ln.record
        codes: list[str] = []
        notes: list[str] = []
        hash_ok = event_hash(r) == r["hash"]
        if not hash_ok:
            codes.append("HASH_MISMATCH")
        if r["device_id"] != device_id or r["session_id"] != session_id:
            codes.append("SESSION_MISMATCH")
        if i == 0:
            link_ok = r["prev_hash"] == genesis
            if not link_ok:
                codes.append("GENESIS_MISMATCH")
                notes.append("first retained record does not link to the session genesis; "
                             "earlier records may be missing")
            if r["seq"] != 1:
                codes.append("SEQ_START")
        else:
            p = good[i - 1].record
            link_ok = r["prev_hash"] == p["hash"]
            ds = r["seq"] - p["seq"]
            if not link_ok:
                codes.append("CHAIN_BREAK")
                j = hash_index.get(r["prev_hash"])
                if (j is not None and j > i) or ds < 0:
                    notes.append("record order differs from chain order; consistent with reordering")
                elif i >= 2 and r["prev_hash"] == good[i - 2].record["hash"]:
                    if good[i - 1].record["seq"] < good[i - 2].record["seq"]:
                        notes.append("record order differs from chain order; consistent with reordering")
                    else:
                        notes.append(f"links to line {good[i - 2].line_no}; line {good[i - 1].line_no} "
                                     "appears to have been inserted or duplicated")
                elif j is None and ds > 1:
                    notes.append(f"links to a record not present; consistent with "
                                 f"{ds - 1} missing record(s)")
            if r["seq"] in seen_seq or r["event_id"] in seen_eid:
                codes.append("DUPLICATE")
                j = seen_seq.get(r["seq"], seen_eid.get(r["event_id"]))
                if j is not None and stored[j] == r["hash"]:
                    notes.append(f"exact duplicate of line {good[j].line_no}")
            elif ds > 1:
                missing = range(p["seq"] + 1, r["seq"])
                if all(s in all_seqs for s in missing):
                    codes.append("SEQ_REVERSAL")
                    notes.append("intervening sequence numbers appear elsewhere in the file (reordered)")
                else:
                    codes.append("SEQ_GAP")
                    notes.append(f"{sum(1 for s in missing if s not in all_seqs)} sequence number(s) "
                                 "missing before this record")
            elif ds < 1:
                codes.append("SEQ_REVERSAL")
            if r["uptime_ms"] < p["uptime_ms"]:
                codes.append("UPTIME_REVERSAL")
            if r["utc_ms"] is not None and p["utc_ms"] is not None and r["utc_ms"] < p["utc_ms"] \
                    and r["uptime_ms"] >= p["uptime_ms"]:
                explained = r["event_type"] == "CLOCK_SYNC"
                findings.append(_finding(
                    "UTC_REVERSAL", ln, r,
                    "Wall-clock time decreases by {:.1f} s{}".format(
                        (p["utc_ms"] - r["utc_ms"]) / 1000,
                        " at a recorded CLOCK_SYNC event (clock adjustment)" if explained
                        else " without a recorded clock adjustment"),
                    severity="info" if explained else "warning"))
        seen_seq.setdefault(r["seq"], i)
        seen_eid.setdefault(r["event_id"], i)
        for c in codes:
            msg = FAIL_CODES[c] + (f" - {'; '.join(notes)}" if notes and c in (
                "CHAIN_BREAK", "SEQ_GAP", "SEQ_REVERSAL", "DUPLICATE", "GENESIS_MISMATCH") else "")
            findings.append(_finding(c, ln, r, msg))
        per_line_codes[ln.line_no] = codes
        chain.append({"line_no": ln.line_no, "seq": r["seq"], "event_id": r["event_id"],
                      "event_type": r["event_type"], "hash": r["hash"], "prev_hash": r["prev_hash"],
                      "hash_ok": hash_ok, "link_ok": link_ok, "codes": codes, "notes": notes})

    if recs and recs[-1]["event_type"] != "SESSION_END":
        findings.append(_finding("NO_SESSION_END", good[-1], recs[-1]))

    failures = [f for f in findings if f["severity"] == "failure"]
    internal_ok = not failures and bool(recs)
    first_bad = next((f for f in sorted(failures, key=lambda f: f["line_no"] or 0)), None)

    ref = {"present": reference is not None}
    ref_match = None
    if reference is not None:
        actual_final = recs[-1]["hash"] if recs else None
        ref.update({
            "sha256_expected": reference.get("sha256"),
            "sha256_actual": file_sha256,
            "file_hash_match": reference.get("sha256") == file_sha256,
            "count_expected": reference.get("event_count"),
            "count_actual": len(recs),
            "count_match": reference.get("event_count") == len(recs),
            "final_hash_expected": reference.get("final_hash"),
            "final_hash_actual": actual_final,
            "final_hash_match": reference.get("final_hash") == actual_final,
        })
        ref_match = ref["file_hash_match"] and ref["count_match"] and ref["final_hash_match"]
        if not ref["count_match"] and isinstance(reference.get("event_count"), int) \
                and len(recs) < reference["event_count"]:
            findings.append(_finding("RECORD_COUNT_SHORTFALL", None, None,
                                     f"{reference['event_count'] - len(recs)} fewer records than the "
                                     "trusted reference expects (missing or truncated records)",
                                     severity="failure"))
        if not ref_match:
            findings.append(_finding("REFERENCE_MISMATCH", None, None,
                                     "Evidence does not match the independently preserved trusted reference "
                                     f"(file hash {'match' if ref['file_hash_match'] else 'MISMATCH'}, "
                                     f"count {'match' if ref['count_match'] else 'MISMATCH'}, "
                                     f"final chain hash {'match' if ref['final_hash_match'] else 'MISMATCH'})",
                                     severity="failure"))

    warnings = [f for f in findings if f["severity"] == "warning"]
    if not internal_ok:
        state = "failed"
    elif reference is not None and not ref_match:
        state = "ref_failed"
    elif warnings:
        state = "warning"
    elif reference is not None and ref_match:
        state = "verified"
    else:
        state = "consistent"
    # A verified reference with warnings is still verified but warnings remain listed.
    if internal_ok and reference is not None and ref_match:
        state = "verified"

    return {
        "session_id": session_id, "device_id": device_id, "file_sha256": file_sha256,
        "state": state, "label": STATE_LABELS[state],
        "internal": {"consistent": internal_ok, "records_checked": len(recs),
                     "hash_ok": sum(1 for c in chain if c["hash_ok"]),
                     "links_ok": sum(1 for c in chain if c["link_ok"]),
                     "genesis_hash": genesis,
                     "first_inconsistent": first_bad},
        "reference": ref, "findings": findings, "chain": chain, "malformed": malformed,
        "line_codes": per_line_codes,
    }


def overall_state(states: Iterable[str]) -> str:
    states = list(states)
    if not states:
        return "none"
    for s in ("failed", "ref_failed", "warning", "consistent"):
        if s in states:
            return s
    return "verified"
