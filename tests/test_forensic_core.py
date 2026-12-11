"""Scientific validation tests for VESTIGE forensic core modules."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard.services.analysis import anomalies, deleted_activity
from dashboard.services.evidence_io import EvidenceTooLarge, MAX_FILE_BYTES, parse_jsonl, records_to_csv, serialize_record
from dashboard.services.integrity import (
    canonical_bytes, event_hash, genesis_hash, seal_chain, sha256_hex, verify_session,
)
from dashboard.services.schema import FIELD_NAMES, SCHEMA_VERSION, validate_record


def _make_session(n: int = 6, synced: bool = True) -> list[dict]:
    recs = []
    base_utc = 1764000000000
    for i in range(1, n + 1):
        r = dict.fromkeys(FIELD_NAMES)
        r.update(
            schema_version=SCHEMA_VERSION,
            device_id="VSTG-TEST-0001",
            firmware_version="test-1.0.0",
            session_id="S0001",
            boot_id=1,
            event_id=f"S0001-{i:06d}",
            seq=i,
            utc_ms=(base_utc + i * 1000) if synced else None,
            uptime_ms=1000 + i * 1000,
            ts_source="ntp" if synced else "none",
            clock_sync="synced" if synced else "unsynced",
            event_type="SESSION_START" if i == 1 else ("SESSION_END" if i == n else "TOUCH"),
            app="system" if i in (1, n) else "messages",
            prev_screen="lock" if i > 1 else None,
            screen="home" if i > 1 else "lock",
            action="logging_started" if i == 1 else ("logging_stopped" if i == n else "tap"),
            outcome="ok",
        )
        if r["event_type"] == "TOUCH":
            r.update(touch_x0=100, touch_y0=120, touch_x1=101, touch_y1=120,
                     gesture="TAP", duration_ms=90, distance_px=1, direction_deg=None, speed_pxps=11)
        recs.append(r)
    return seal_chain(recs)


def _to_bytes(recs: list[dict]) -> bytes:
    return "".join(serialize_record(r) for r in recs).encode("ascii")


def test_schema_validation_accepts_valid_and_rejects_violations():
    recs = _make_session(3)
    for r in recs:
        assert validate_record(r) == []

    # Missing field
    bad = dict(recs[0])
    del bad["seq"]
    assert any("missing field 'seq'" in e for e in validate_record(bad))

    # Unexpected field
    extra = dict(recs[0], rogue="x")
    assert any("unexpected field" in e for e in validate_record(extra))

    # Unsynced clock with non-null utc_ms is forbidden
    unsync_bad = dict(recs[0], clock_sync="unsynced", ts_source="none", utc_ms=123456)
    assert any("utc_ms must be null" in e for e in validate_record(unsync_bad))

    # Touch coordinate out of range
    touch_bad = dict(recs[1], touch_x0=5000)
    assert any("outside" in e for e in validate_record(touch_bad))


def test_canonical_serialization_and_sha256_determinism():
    recs = _make_session(2)
    b1 = canonical_bytes(recs[0])
    b2 = canonical_bytes(dict(reversed(list(recs[0].items()))))
    assert b1 == b2
    assert b1.startswith(b"VESTIGE-EVT/1\nschema_version=1.0\n")
    assert b"hash=" not in b1.split(b"prev_hash=")[1]
    assert event_hash(recs[0]) == sha256_hex(b1)
    assert recs[0]["prev_hash"] == genesis_hash("VSTG-TEST-0001", "S0001")
    assert recs[1]["prev_hash"] == recs[0]["hash"]


def test_valid_chain_and_trusted_reference_verification():
    recs = _make_session(6)
    data = _to_bytes(recs)
    parsed = parse_jsonl(data)
    ref = {"session_id": "S0001", "sha256": sha256_hex(data),
           "event_count": len(recs), "final_hash": recs[-1]["hash"]}

    # With reference -> verified
    v_ref = verify_session(parsed["lines"], sha256_hex(data), ref)
    assert v_ref["state"] == "verified"
    assert v_ref["internal"]["consistent"] is True
    assert v_ref["reference"]["file_hash_match"] is True

    # Without reference -> consistent (not verified)
    v_noref = verify_session(parsed["lines"], sha256_hex(data), None)
    assert v_noref["state"] == "consistent"
    assert v_noref["reference"]["present"] is False


def test_modified_record_detection():
    recs = _make_session(6)
    recs[2]["action"] = "altered_action"
    data = _to_bytes(recs)
    v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), None)
    assert v["state"] == "failed"
    codes = {f["code"] for f in v["findings"]}
    assert "HASH_MISMATCH" in codes
    assert v["internal"]["first_inconsistent"]["line_no"] == 3


def test_missing_record_detection():
    recs = _make_session(6)
    del recs[2]
    data = _to_bytes(recs)
    v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), None)
    assert v["state"] == "failed"
    codes = {f["code"] for f in v["findings"]}
    assert "SEQ_GAP" in codes
    assert "CHAIN_BREAK" in codes


def test_duplicate_record_detection():
    recs = _make_session(6)
    recs.insert(3, dict(recs[2]))
    data = _to_bytes(recs)
    v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), None)
    assert v["state"] == "failed"
    codes = {f["code"] for f in v["findings"]}
    assert "DUPLICATE" in codes
    assert "CHAIN_BREAK" in codes


def test_reordered_record_detection():
    recs = _make_session(6)
    recs[2], recs[3] = recs[3], recs[2]
    data = _to_bytes(recs)
    v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), None)
    assert v["state"] == "failed"
    codes = {f["code"] for f in v["findings"]}
    assert "SEQ_REVERSAL" in codes
    assert "CHAIN_BREAK" in codes
    assert "UPTIME_REVERSAL" in codes


def test_timestamp_reversal_detection():
    recs = _make_session(6)
    recs[3]["utc_ms"] = recs[2]["utc_ms"] - 60000
    seal_chain(recs)
    data = _to_bytes(recs)
    v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), None)
    assert v["internal"]["consistent"] is True
    assert v["state"] == "warning"
    assert any(f["code"] == "UTC_REVERSAL" and f["severity"] == "warning" for f in v["findings"])


def test_truncation_and_recomputed_chain_detected_by_trusted_reference():
    recs = _make_session(6)
    orig_data = _to_bytes(recs)
    ref = {"session_id": "S0001", "sha256": sha256_hex(orig_data),
           "event_count": len(recs), "final_hash": recs[-1]["hash"]}

    # Truncate last 2 records & re-seal so chain is internally consistent
    trunc = seal_chain([dict(r) for r in recs[:4]])
    trunc[-1]["event_type"] = "SESSION_END"
    seal_chain(trunc)
    tdata = _to_bytes(trunc)
    v = verify_session(parse_jsonl(tdata)["lines"], sha256_hex(tdata), ref)
    assert v["internal"]["consistent"] is True
    assert v["state"] == "ref_failed"
    codes = {f["code"] for f in v["findings"]}
    assert "RECORD_COUNT_SHORTFALL" in codes
    assert "REFERENCE_MISMATCH" in codes


def test_malformed_evidence_handling():
    recs = _make_session(4)
    good_part = _to_bytes(recs[:3])
    partial = serialize_record(recs[3]).encode("ascii")[:30]
    p = parse_jsonl(good_part + partial)
    assert p["malformed_final"] is True
    v = verify_session(p["lines"], sha256_hex(good_part + partial), None)
    assert any(f["code"] == "INCOMPLETE_FINAL_RECORD" for f in v["findings"])

    # Invalid JSON mid-file
    bad_mid = b'{"bad": json}\n' + good_part
    v2 = verify_session(parse_jsonl(bad_mid)["lines"], sha256_hex(bad_mid), None)
    assert v2["state"] == "failed"
    assert any(f["code"] == "MALFORMED_RECORD" for f in v2["findings"])

    # Oversized rejection
    with pytest.raises(EvidenceTooLarge):
        parse_jsonl(b"x" * (MAX_FILE_BYTES + 1))


def test_csv_export_neutralizes_formula_injection():
    recs = _make_session(2)
    recs[0]["detail"] = "=CMD|'/C calc'!A0"
    csv_out = records_to_csv(recs)
    assert "'=CMD|'/C calc'!A0" in csv_out


def test_all_eight_synthetic_scenarios_match_ground_truth():
    sample_root = Path(__file__).resolve().parents[1] / "sample_data"
    dirs = sorted(d for d in sample_root.iterdir() if d.is_dir())
    assert len(dirs) == 8
    for sdir in dirs:
        man = json.loads((sdir / "reference" / "reference_manifest.json").read_text("utf-8"))
        gt = json.loads((sdir / "ground_truth" / "ground_truth.json").read_text("utf-8"))
        refs = {s["session_id"]: s for s in man["sessions"]}
        for f in sorted((sdir / "evidence").glob("*.jsonl")):
            data = f.read_bytes()
            v = verify_session(parse_jsonl(data)["lines"], sha256_hex(data), refs.get(f.stem))
            exp = next(s["expected_state"] for s in gt["sessions"] if s["session_id"] == f.stem)
            assert v["state"] == exp, f"{sdir.name}/{f.name}: got {v['state']}, expected {exp}"


def test_deleted_activity_and_anomaly_detection_on_synthetic_data():
    sample_root = Path(__file__).resolve().parents[1] / "sample_data"
    # s02 has deleted items + cancelled deletion + deletion burst
    data = (sample_root / "s02_deleted_items" / "evidence" / "S0001.jsonl").read_bytes()
    p = parse_jsonl(data)
    evs = [dict(ln.record, key=f"S0001:{ln.line_no}", line_no=ln.line_no) for ln in p["lines"] if ln.ok]
    v = verify_session(p["lines"], sha256_hex(data), None)
    del_items = deleted_activity(evs)
    deleted_ids = {d["object_id"] for d in del_items if d["deleted"]}
    assert {"MSG-0403", "MSG-0401", "IMG-04", "IMG-05", "FILE-06", "FILE-01", "FILE-03"}.issubset(deleted_ids)
    assert any(d["object_id"] == "MSG-0403" and d["cancelled"] for d in del_items)

    an = anomalies([{"session_id": "S0001", "events": evs, "verification": v}])
    assert any(i["rule"] == "deletion_burst" for i in an["indicators"])
