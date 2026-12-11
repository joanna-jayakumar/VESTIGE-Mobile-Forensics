"""Phase C automated tests: hybrid storage, live streaming, duplicate/missing detection,
reconnection, reconciliation, VSP/1 session control, provenance, and calibration defaults.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from dashboard.app import create_app
from dashboard.services.device import DeviceManager, LiveStreamStore, SimulatedTransport
from dashboard.services.evidence_io import parse_jsonl
from dashboard.services.integrity import sha256_hex

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "VESTIGE_ROOT": ROOT,
        "VESTIGE_EVIDENCE_DIR": tmp_path / "evidence",
        "VESTIGE_REPORTS_DIR": tmp_path / "reports",
        "VESTIGE_SAMPLE_DIR": ROOT / "sample_data",
        "VESTIGE_DB_PATH": tmp_path / "evidence" / "phase_c.sqlite3",
    })
    with app.test_client() as c:
        c.csrf = c.get("/api/bootstrap").get_json()["csrf_token"]
        c.app_ref = app
        yield c


def _hdr(client):
    return {"X-VESTIGE-Token": client.csrf}


def test_live_stream_store_validates_persists_and_detects_duplicates_and_missing(tmp_path):
    store = LiveStreamStore(tmp_path / "live")
    raw = (ROOT / "sample_data" / "s01_normal_usage" / "evidence" / "S0001.jsonl").read_bytes()
    recs = [ln.record for ln in parse_jsonl(raw)["lines"] if ln.ok]

    # Ingest seq 1, seq 2, duplicate seq 2, then jump to seq 5 (missing 3, 4)
    e1 = store.ingest(recs[0], True)
    assert e1["schema_ok"] and e1["hash_ok"] and e1["chain_ok"] and e1["laptop_persisted"] and not e1["duplicate"]

    e2 = store.ingest(recs[1], True)
    assert e2["hash_ok"] and e2["chain_ok"] and e2["laptop_persisted"]

    e2_dup = store.ingest(recs[1], True)
    assert e2_dup["duplicate"] is True
    assert e2_dup["laptop_persisted"] is False  # duplicate not written twice

    e5 = store.ingest(recs[4], True)
    assert e5["missing_before"] == [3, 4]
    assert e5["chain_ok"] is False  # chain gap because 3 & 4 were missed

    # Tampered live record fails hash verification
    bad = dict(recs[5], action="tampered_live")
    ebad = store.ingest(bad, True)
    assert ebad["hash_ok"] is False


def test_hybrid_streaming_reconciliation_and_vsp1_session_control(client):
    cid = client.post("/api/cases", json={"name": "Phase C Hybrid", "investigator": "Examiner"}, headers=_hdr(client)).get_json()["case"]["id"]

    # Connect simulated VSP/1 handset
    assert client.post("/api/device/connect", json={"simulated": True}, headers=_hdr(client)).status_code == 200
    assert client.post("/api/device/selftest", json={}, headers=_hdr(client)).get_json()["selftest"]["passed"] is True
    assert client.post("/api/device/sync-time", json={}, headers=_hdr(client)).status_code == 200

    # Enable live streaming & inject all records of S0001 except seq 2 to test MISSING_RECORDS_RECOVERABLE
    dev: DeviceManager = client.app_ref.extensions["vestige_dev"]
    assert client.post("/api/device/stream", json={"enabled": True}, headers=_hdr(client)).get_json()["ack"]["enabled"] is True

    s1_bytes = dev.transport.files["S0001.jsonl"]
    s1_recs = [ln.record for ln in parse_jsonl(s1_bytes)["lines"] if ln.ok]
    for idx, r in enumerate(s1_recs):
        if idx == 1:
            continue  # simulate dropped live frame during serial hiccup
        dev.transport.enqueue_simulated_live(r, persisted=True)

    # Allow background coordinated reader to ingest live frames
    deadline = time.monotonic() + 2.0
    while len(dev.live_store.events) < len(s1_recs) - 1 and time.monotonic() < deadline:
        time.sleep(0.05)

    # Reconcile S0001: detects missing seq 2 on laptop while device has full file
    rec_miss = client.post("/api/device/reconcile", json={"filename": "S0001.jsonl"}, headers=_hdr(client)).get_json()["reconciliation"]
    assert rec_miss["status"] == "MISSING_RECORDS_RECOVERABLE"
    assert rec_miss["missing_on_laptop"] == [2]
    assert rec_miss["exact_hash_match"] is False

    # Now ingest full S0002 cleanly via live stream and verify COMPLETE_MATCH
    s2_bytes = dev.transport.files["S0002.jsonl"]
    s2_recs = [ln.record for ln in parse_jsonl(s2_bytes)["lines"] if ln.ok]
    for r in s2_recs:
        dev.transport.enqueue_simulated_live(r, persisted=True)

    deadline = time.monotonic() + 2.0
    while len(dev.live_store.events) < (len(s1_recs) - 1 + len(s2_recs)) and time.monotonic() < deadline:
        time.sleep(0.05)

    # Run END_SESSION & reconcile while streaming was active (verifies zero frame corruption!)
    r_end = client.post("/api/device/end-session", json={}, headers=_hdr(client))
    assert r_end.status_code == 200 and r_end.get_json()["result"]["type"] == "session_ended"

    rec_ok = client.post("/api/device/reconcile", json={"filename": "S0002.jsonl"}, headers=_hdr(client)).get_json()["reconciliation"]
    assert rec_ok["status"] == "COMPLETE_MATCH"
    assert rec_ok["exact_hash_match"] is True
    assert rec_ok["device"]["sha256"] == sha256_hex(s2_bytes)

    # Formal logical acquisition into case & verify full examination + PDF report
    r_acq = client.post(f"/api/cases/{cid}/evidence/device", json={"files": ["S0001.jsonl", "S0002.jsonl"]}, headers=_hdr(client))
    assert r_acq.status_code == 201
    eid = r_acq.get_json()["evidence_id"]
    b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
    assert b["verification"]["overall_state"] == "consistent"
    assert len(b["sessions"]) == 2

    # Stop stream, disconnect, reconnect cleanly
    assert client.post("/api/device/stream", json={"enabled": False}, headers=_hdr(client)).status_code == 200
    assert client.post("/api/device/disconnect", json={}, headers=_hdr(client)).status_code == 200
    assert client.post("/api/device/connect", json={"simulated": True}, headers=_hdr(client)).status_code == 200
    assert client.post("/api/device/disconnect", json={}, headers=_hdr(client)).status_code == 200


def test_physical_firmware_calibration_and_spi_initialization_guards():
    ino = (ROOT / "firmware" / "vestige_sim" / "vestige_sim.ino").read_text("utf-8")
    assert "digitalWrite(g_pins.tft_cs, HIGH);" in ino
    assert "digitalWrite(g_pins.touch_cs, HIGH);" in ino
    assert "SPI.begin(g_pins.spi_sck, g_pins.spi_miso, g_pins.spi_mosi, g_pins.tft_cs);" in ino
    assert "LittleFsStorageAdapter" in ino
    assert "AdafruitIli9341DisplayAdapter" in ino

    cfg = (ROOT / "firmware" / "vestige_sim" / "vestige_config.h").read_text("utf-8")
    assert "CAL_DEFAULT_X_MIN     = 522;" in cfg
    assert "CAL_DEFAULT_X_MAX     = 3543;" in cfg
    assert "CAL_DEFAULT_Y_MIN     = 587;" in cfg
    assert "CAL_DEFAULT_Y_MAX     = 3734;" in cfg
    assert "CAL_DEFAULT_INVERT_X  = true;" in cfg
    assert "CAL_DEFAULT_INVERT_Y  = true;" in cfg
    assert "tft_spi_hz   = 10000000;" in cfg
