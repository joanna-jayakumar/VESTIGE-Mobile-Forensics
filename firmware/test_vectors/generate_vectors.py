"""Generate authoritative cross-language cryptographic test vectors from Python.

Outputs:
  - firmware/test_vectors/crypto_test_vectors.json
  - firmware/vestige_sim/vestige_test_vectors.h

Run:
  .venv\\Scripts\\python.exe firmware/test_vectors/generate_vectors.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dashboard.services.integrity import canonical_bytes, event_hash, genesis_hash, seal_chain, sha256_hex
from dashboard.services.schema import FIELD_NAMES, SCHEMA_VERSION, validate_record


def _base_event(**overrides) -> dict:
    r = dict.fromkeys(FIELD_NAMES)
    r.update(
        schema_version=SCHEMA_VERSION,
        device_id="VSTG-FW-0001",
        firmware_version="fw-0.1.0-mock",
        session_id="S0001",
        boot_id=1,
        event_id="S0001-000001",
        seq=1,
        utc_ms=None,
        uptime_ms=1000,
        ts_source="none",
        clock_sync="unsynced",
        event_type="SESSION_START",
        app="system",
        prev_screen=None,
        screen="lock",
        action="logging_started",
        outcome="ok",
        detail="boot:1",
    )
    r.update(overrides)
    return r


def build_vectors() -> dict:
    gen = genesis_hash("VSTG-FW-0001", "S0001")

    # Vector 1: Unsynchronized SESSION_START with all optional touch/object fields null
    e1 = _base_event()

    # Vector 2: Touch event (SWIPE_UP unlock) with all touch kinematics populated, unsynced
    e2 = _base_event(
        event_id="S0001-000002", seq=2, uptime_ms=3450,
        event_type="TOUCH", app="system", prev_screen="lock", screen="home",
        action="unlock", outcome="ok", detail=None,
        touch_x0=120, touch_y0=285, touch_x1=118, touch_y1=130,
        gesture="SWIPE_UP", duration_ms=210, distance_px=155,
        direction_deg=269, speed_pxps=738,
    )

    # Vector 3: Clock sync event with synchronized UTC timestamp and permitted special chars
    e3 = _base_event(
        event_id="S0001-000003", seq=3, uptime_ms=4100,
        utc_ms=1765094400123, ts_source="host_sync", clock_sync="synced",
        event_type="CLOCK_SYNC", app="system", prev_screen="home", screen="home",
        action="clock_set", outcome="ok", detail="source:host_sync/step:0",
    )

    # Vector 4: Confirmed deletion with maximum-length (96-char) detail field
    max_detail = "k:" + ("aB09_.:-/" * 10) + "1234"
    assert len(max_detail) == 96
    e4 = _base_event(
        event_id="S0001-000004", seq=4, uptime_ms=9876,
        utc_ms=1765094405899, ts_source="host_sync", clock_sync="synced",
        event_type="OBJECT_DELETE", app="messages", prev_screen="messages.sheet",
        screen="messages.thread", action="message_deleted", object_id="MSG-0403",
        outcome="ok", detail=max_detail,
    )

    # Vector 5: Cancelled deletion in browser app
    e5 = _base_event(
        event_id="S0001-000005", seq=5, uptime_ms=12500,
        utc_ms=1765094408523, ts_source="host_sync", clock_sync="synced",
        event_type="TOUCH", app="browser", prev_screen="browser.sheet",
        screen="browser.history", action="cancel_clear_history", object_id="HIST-01",
        outcome="cancelled", detail="page:local/history",
        touch_x0=115, touch_y0=278, touch_x1=116, touch_y1=279,
        gesture="TAP", duration_ms=85, distance_px=1, direction_deg=None, speed_pxps=11,
    )

    chain = seal_chain([e1, e2, e3, e4, e5])
    for rec in chain:
        errs = validate_record(rec)
        assert not errs, f"Vector invalid: {errs}"

    vectors = []
    for idx, rec in enumerate(chain, start=1):
        cb = canonical_bytes(rec)
        assert event_hash(rec) == rec["hash"]
        vectors.append({
            "name": f"vec_{idx}_{rec['event_type'].lower()}",
            "record": rec,
            "canonical_ascii": cb.decode("ascii"),
            "canonical_sha256": sha256_hex(cb),
            "expected_prev_hash": rec["prev_hash"],
            "expected_hash": rec["hash"],
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "canonical_tag": "VESTIGE-EVT/1",
        "genesis_tag": "VESTIGE-GENESIS/1",
        "device_id": "VSTG-FW-0001",
        "session_id": "S0001",
        "expected_genesis_hash": gen,
        "expected_final_chain_hash": chain[-1]["hash"],
        "notes": [
            "Schema v1.0 restricts string values to ASCII [A-Za-z0-9_.:-/]{1,96}; "
            "non-ASCII Unicode and JSON-escaped characters are rejected by schema validation.",
            "Null values are encoded as '~' in canonical VESTIGE-EVT/1 bytes.",
            "Integers are encoded in base-10 ASCII with no leading zeros.",
        ],
        "vectors": vectors,
    }


def _c_str(s: str | None) -> str:
    if s is None:
        return "nullptr"
    escaped = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def write_header(data: dict, out_h: Path) -> None:
    lines = [
        "#pragma once",
        "// AUTO-GENERATED by firmware/test_vectors/generate_vectors.py -- DO NOT EDIT BY HAND.",
        "// Authoritative Python-generated cross-language cryptographic test vectors.",
        "#include <stdint.h>",
        "",
        "namespace vestige {",
        "",
        f'static constexpr const char* TV_DEVICE_ID = "{data["device_id"]}";',
        f'static constexpr const char* TV_SESSION_ID = "{data["session_id"]}";',
        f'static constexpr const char* TV_GENESIS_HASH = "{data["expected_genesis_hash"]}";',
        f'static constexpr const char* TV_FINAL_CHAIN_HASH = "{data["expected_final_chain_hash"]}";',
        f'static constexpr int TV_COUNT = {len(data["vectors"])};',
        "",
        "struct CryptoTestVector {",
        "  const char* name;",
        "  const char* device_id;",
        "  const char* firmware_version;",
        "  const char* session_id;",
        "  int32_t boot_id;",
        "  const char* event_id;",
        "  int32_t seq;",
        "  bool has_utc_ms;",
        "  int64_t utc_ms;",
        "  int64_t uptime_ms;",
        "  const char* ts_source;",
        "  const char* clock_sync;",
        "  const char* event_type;",
        "  const char* app;",
        "  const char* prev_screen;",
        "  const char* screen;",
        "  const char* action;",
        "  bool has_touch;",
        "  int32_t touch_x0;",
        "  int32_t touch_y0;",
        "  int32_t touch_x1;",
        "  int32_t touch_y1;",
        "  const char* gesture;",
        "  int32_t duration_ms;",
        "  int32_t distance_px;",
        "  bool has_direction_deg;",
        "  int32_t direction_deg;",
        "  int32_t speed_pxps;",
        "  const char* object_id;",
        "  const char* outcome;",
        "  const char* detail;",
        "  const char* expected_prev_hash;",
        "  const char* expected_hash;",
        "  const char* expected_canonical;",
        "};",
        "",
        "static const CryptoTestVector CRYPTO_TEST_VECTORS[TV_COUNT] = {",
    ]
    for v in data["vectors"]:
        r = v["record"]
        has_touch = r["gesture"] is not None
        has_dir = r["direction_deg"] is not None
        lines.append("  {")
        lines.append(f'    {_c_str(v["name"])}, {_c_str(r["device_id"])}, {_c_str(r["firmware_version"])},')
        lines.append(f'    {_c_str(r["session_id"])}, {r["boot_id"]}, {_c_str(r["event_id"])}, {r["seq"]},')
        lines.append(f'    {"true" if r["utc_ms"] is not None else "false"}, {r["utc_ms"] or 0}LL, {r["uptime_ms"]}LL,')
        lines.append(f'    {_c_str(r["ts_source"])}, {_c_str(r["clock_sync"])}, {_c_str(r["event_type"])}, {_c_str(r["app"])},')
        lines.append(f'    {_c_str(r["prev_screen"])}, {_c_str(r["screen"])}, {_c_str(r["action"])},')
        lines.append(f'    {"true" if has_touch else "false"}, {r["touch_x0"] or 0}, {r["touch_y0"] or 0}, {r["touch_x1"] or 0}, {r["touch_y1"] or 0},')
        lines.append(f'    {_c_str(r["gesture"])}, {r["duration_ms"] or 0}, {r["distance_px"] or 0},')
        lines.append(f'    {"true" if has_dir else "false"}, {r["direction_deg"] or 0}, {r["speed_pxps"] or 0},')
        lines.append(f'    {_c_str(r["object_id"])}, {_c_str(r["outcome"])}, {_c_str(r["detail"])},')
        lines.append(f'    {_c_str(v["expected_prev_hash"])}, {_c_str(v["expected_hash"])},')
        lines.append(f'    {_c_str(v["canonical_ascii"])}')
        lines.append("  },")
    lines += ["};", "", "}  // namespace vestige", ""]
    out_h.parent.mkdir(parents=True, exist_ok=True)
    out_h.write_text("\n".join(lines), encoding="ascii")


def main():
    data = build_vectors()
    json_path = ROOT / "firmware" / "test_vectors" / "crypto_test_vectors.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(data, indent=2) + "\n", encoding="ascii")
    h_path = ROOT / "firmware" / "vestige_sim" / "vestige_test_vectors.h"
    write_header(data, h_path)
    print(f"Wrote {len(data['vectors'])} vectors -> {json_path.name} and {h_path.name}")


if __name__ == "__main__":
    main()
