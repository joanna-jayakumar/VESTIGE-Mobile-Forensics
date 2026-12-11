"""Phase B firmware compatibility, cross-language vector, and regression tests."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from dashboard.app import create_app
from dashboard.services.analysis import deleted_activity
from dashboard.services.evidence_io import parse_jsonl, serialize_record
from dashboard.services.integrity import canonical_bytes, event_hash, genesis_hash, seal_chain, sha256_hex, verify_session
from dashboard.services.schema import APPS, FIELD_NAMES, SCHEMA_VERSION, validate_record

ROOT = Path(__file__).resolve().parents[1]
FW_DIR = ROOT / "firmware" / "vestige_sim"
VEC_JSON = ROOT / "firmware" / "test_vectors" / "crypto_test_vectors.json"
VEC_H = FW_DIR / "vestige_test_vectors.h"


def test_firmware_modular_structure_and_safety_guards():
    expected_files = [
        "vestige_sim.ino",
        "vestige_config.h",
        "vestige_types.h",
        "vestige_crypto.h", "vestige_crypto.cpp",
        "vestige_selftest.h", "vestige_selftest.cpp",
        "vestige_test_vectors.h",
        "vestige_clock.h", "vestige_clock.cpp",
        "vestige_storage.h", "vestige_storage.cpp",
        "vestige_session.h", "vestige_session.cpp",
        "vestige_touch.h", "vestige_touch.cpp",
        "vestige_display.h", "vestige_display.cpp",
        "vestige_apps.h", "vestige_apps.cpp",
        "vestige_serial.h", "vestige_serial.cpp",
    ]
    for name in expected_files:
        assert (FW_DIR / name).is_file(), f"Missing firmware module: {name}"

    cfg = (FW_DIR / "vestige_config.h").read_text("utf-8")
    # Phase C physical build verified; compile-time safety guard MUST remain enforced
    assert "#error" in cfg and "VESTIGE_HARDWARE_VERIFIED" in cfg
    # Verified Phase C GPIO assignments (YD-ESP32-S3 + KMRTM28028-SPI + XPT2046)
    assert "spi_sck   = 12;" in cfg
    assert "spi_mosi  = 11;" in cfg
    assert "spi_miso  = 13;" in cfg
    assert "tft_cs    = 10;" in cfg
    assert "tft_dc    = 9;" in cfg
    assert "tft_rst   = 14;" in cfg
    assert "touch_cs  = 15;" in cfg
    assert "sd_cs     = PIN_UNASSIGNED;" in cfg
    # No hardcoded Wi-Fi credentials
    assert "WiFi.begin(" not in cfg

    # Critical forensic LittleFS requirement: NEVER auto-format on mount failure
    st_cpp = (FW_DIR / "vestige_storage.cpp").read_text("utf-8")
    assert "LittleFS.begin(false)" in st_cpp
    assert "LittleFS.begin(true)" not in st_cpp


def test_cross_language_crypto_vectors_match_python_integrity_engine():
    assert VEC_JSON.is_file() and VEC_H.is_file()
    data = json.loads(VEC_JSON.read_text("ascii"))
    assert data["canonical_tag"] == "VESTIGE-EVT/1"
    assert data["genesis_tag"] == "VESTIGE-GENESIS/1"
    assert data["expected_genesis_hash"] == genesis_hash(data["device_id"], data["session_id"])

    prev = data["expected_genesis_hash"]
    for vec in data["vectors"]:
        rec = vec["record"]
        assert validate_record(rec) == []
        cb = canonical_bytes(rec).decode("ascii")
        assert cb == vec["canonical_ascii"]
        assert rec["prev_hash"] == prev
        assert event_hash(rec) == vec["expected_hash"]
        assert sha256_hex(cb.encode("ascii")) == vec["canonical_sha256"]
        prev = rec["hash"]

    assert prev == data["expected_final_chain_hash"]

    # Confirm the C++ header embeds the exact same genesis & final hashes
    h_text = VEC_H.read_text("ascii")
    assert data["expected_genesis_hash"] in h_text
    assert data["expected_final_chain_hash"] in h_text


def test_browser_backward_compatible_extension_in_workstation(tmp_path):
    assert "browser" in APPS
    # Build a firmware-style JSONL session including browser + confirmed/cancelled deletions
    base = dict.fromkeys(FIELD_NAMES)
    base.update(
        schema_version=SCHEMA_VERSION, device_id="VSTG-FW-MOCK-01",
        firmware_version="fw-0.1.0-mock", session_id="S0001", boot_id=1,
        utc_ms=None, ts_source="none", clock_sync="unsynced", outcome="ok",
    )
    recs = [
        dict(base, event_id="S0001-000001", seq=1, uptime_ms=1000, event_type="SESSION_START",
             app="system", screen="lock", action="logging_started", detail="boot:1"),
        dict(base, event_id="S0001-000002", seq=2, uptime_ms=2000, event_type="APP_OPEN",
             app="browser", prev_screen="home", screen="browser.main", action="app_foreground"),
        dict(base, event_id="S0001-000003", seq=3, uptime_ms=3000, event_type="OBJECT_VIEW",
             app="browser", prev_screen="browser.main", screen="browser.page",
             action="view_page", object_id="PAGE-01"),
        dict(base, event_id="S0001-000004", seq=4, uptime_ms=4000, event_type="OBJECT_DELETE",
             app="browser", prev_screen="browser.sheet", screen="browser.history",
             action="history_cleared", object_id="HIST-01"),
        dict(base, event_id="S0001-000005", seq=5, uptime_ms=5000, event_type="SESSION_END",
             app="evidence", prev_screen="evidence.status", screen="evidence.status",
             action="logging_stopped", detail="controlled"),
    ]
    seal_chain(recs)
    raw = "".join(serialize_record(r) for r in recs).encode("ascii")
    parsed = parse_jsonl(raw)
    v = verify_session(parsed["lines"], sha256_hex(raw), None)
    assert v["state"] == "consistent"
    assert v["internal"]["consistent"] is True

    # Import into Flask workstation and inspect bundle
    app = create_app({
        "TESTING": True,
        "VESTIGE_ROOT": ROOT,
        "VESTIGE_EVIDENCE_DIR": tmp_path / "evidence",
        "VESTIGE_REPORTS_DIR": tmp_path / "reports",
        "VESTIGE_SAMPLE_DIR": ROOT / "sample_data",
        "VESTIGE_DB_PATH": tmp_path / "evidence" / "test.sqlite3",
    })
    with app.test_client() as c:
        tok = c.get("/api/bootstrap").get_json()["csrf_token"]
        hdr = {"X-VESTIGE-Token": tok}
        cid = c.post("/api/cases", json={"name": "FW Compat", "investigator": "Test"}, headers=hdr).get_json()["case"]["id"]
        import io
        r_up = c.post(f"/api/cases/{cid}/evidence/import", data={
            "files": (io.BytesIO(raw), "S0001.jsonl"),
            "synthetic": "true",
            "label": "Firmware Mock Session",
        }, content_type="multipart/form-data", headers=hdr)
        assert r_up.status_code == 201
        eid = r_up.get_json()["evidence_id"]
        bundle = c.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
        assert bundle["verification"]["overall_state"] == "consistent"
        assert "browser" in bundle["sessions"][0]["apps"]


def test_cpp_host_harness_if_compiler_available(tmp_path):
    compiler = shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        pytest.skip("No host C++ compiler (g++/clang++) in PATH; compile/verify in Arduino IDE 2.3.11 or MinGW.")

    exe = tmp_path / "vestige_host_test.exe"
    out_jsonl = tmp_path / "S0001.jsonl"
    srcs = [
        str(ROOT / "firmware" / "host_test" / "vestige_host_test.cpp"),
        *[str(FW_DIR / f) for f in (
            "vestige_crypto.cpp", "vestige_selftest.cpp", "vestige_clock.cpp",
            "vestige_storage.cpp", "vestige_session.cpp", "vestige_touch.cpp",
            "vestige_display.cpp", "vestige_apps.cpp", "vestige_serial.cpp",
        )],
    ]
    cmd = [compiler, "-std=c++17", "-DVESTIGE_HOST_TEST", "-DVESTIGE_MOCK_HARDWARE=1",
           f"-I{FW_DIR}", *srcs, "-o", str(exe)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"C++ compile failed:\n{res.stderr}"

    run = subprocess.run([str(exe), str(out_jsonl)], capture_output=True, text=True, check=False)
    assert run.returncode == 0, f"C++ host test failed:\n{run.stdout}\n{run.stderr}"
    assert out_jsonl.is_file()

    # Verify the C++-generated JSONL evidence using the Python workstation engine
    raw = out_jsonl.read_bytes()
    parsed = parse_jsonl(raw)
    v = verify_session(parsed["lines"], sha256_hex(raw), None)
    assert v["state"] == "consistent"
    assert v["internal"]["consistent"] is True
    evs = [dict(ln.record, key=f"S0001:{ln.line_no}", line_no=ln.line_no) for ln in parsed["lines"] if ln.ok]
    del_items = deleted_activity(evs)
    assert any(d["object_id"] == "MSG-0101" and d["deleted"] and d["cancelled"] for d in del_items)
