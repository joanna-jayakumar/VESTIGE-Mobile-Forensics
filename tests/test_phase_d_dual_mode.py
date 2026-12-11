"""Phase D automated tests: dual-mode navigation, isolated Explore Mode, virtual handset
interaction logging, deletion reconstruction, real tamper verification, reset, and security.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.app import create_app
from dashboard.services.integrity import event_hash
from dashboard.services.schema import validate_record

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "VESTIGE_ROOT": ROOT,
        "VESTIGE_EVIDENCE_DIR": tmp_path / "evidence",
        "VESTIGE_REPORTS_DIR": tmp_path / "reports",
        "VESTIGE_SAMPLE_DIR": ROOT / "sample_data",
        "VESTIGE_DB_PATH": tmp_path / "evidence" / "phase_d.sqlite3",
    })
    with app.test_client() as c:
        st = c.get("/api/explore/state").get_json()
        c.csrf = st["csrf_token"]
        c.app_ref = app
        yield c


def _hdr(client):
    return {"X-VESTIGE-Token": client.csrf}


def test_landing_explore_investigator_and_about_routes_and_headers(client):
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert b"Every interaction leaves a trace." in r_home.data
    assert b"/explore" in r_home.data and b"/investigator" in r_home.data
    assert b"Content-Security-Policy" in str(r_home.headers).encode()

    r_exp = client.get("/explore")
    assert r_exp.status_code == 200
    assert b"SIMULATED EDUCATIONAL SANDBOX" in r_exp.data
    assert b"explore.js" in r_exp.data

    r_inv = client.get("/investigator")
    assert r_inv.status_code == 200
    assert b"Case Explorer" in r_inv.data
    assert b"/explore" in r_inv.data

    r_about = client.get("/about")
    assert r_about.status_code == 200
    assert b"LittleFS" in r_about.data and b"microSD" in r_about.data


def test_explore_virtual_handset_logging_deletion_and_strict_case_isolation(client):
    ws = client.app_ref.extensions["vestige_ws"]
    assert len(ws.db.list_cases()) == 0

    # 1. Unlock (SWIPE_UP on lock screen)
    r = client.post("/api/explore/interact",
                    json={"gesture": "SWIPE_UP", "x0": 120, "y0": 285, "x1": 120, "y1": 120, "duration_ms": 180},
                    headers=_hdr(client))
    assert r.status_code == 200
    assert r.get_json()["state"]["screen"] == "home"

    # 2. Tap Messages tile (cell 0: x=40, y=120)
    r = client.post("/api/explore/interact",
                    json={"gesture": "TAP", "x0": 40, "y0": 120, "x1": 40, "y1": 120, "duration_ms": 80},
                    headers=_hdr(client))
    assert r.get_json()["state"]["screen"] == "messages.list"
    assert r.get_json()["state"]["progress"]["A"] is True

    # 3. Tap thread row 0 (y=60)
    r = client.post("/api/explore/interact",
                    json={"gesture": "TAP", "x0": 100, "y0": 60, "x1": 100, "y1": 60, "duration_ms": 80},
                    headers=_hdr(client))
    assert r.get_json()["state"]["screen"] == "messages.thread"

    # 4. Long-press first message bubble (x=40, y=70) -> sheet
    r = client.post("/api/explore/interact",
                    json={"gesture": "LONG_PRESS", "x0": 40, "y0": 70, "x1": 40, "y1": 70, "duration_ms": 600},
                    headers=_hdr(client))
    assert r.get_json()["state"]["screen"] == "messages.sheet"

    # 5. Tap Delete button (x=120, y=245) -> confirmed deletion recorded
    r = client.post("/api/explore/interact",
                    json={"gesture": "TAP", "x0": 120, "y0": 245, "x1": 120, "y1": 245, "duration_ms": 85},
                    headers=_hdr(client))
    st = r.get_json()["state"]
    assert st["screen"] == "messages.thread"
    assert st["progress"]["B"] is True
    assert st["deletion_stats"]["confirmed"] == 1
    assert len(st["deleted_ids"]) == 1
    assert st["integrity"]["consistent"] is True

    # Verify every virtual event conforms to Schema v1.0 and passes genuine SHA-256 hash check
    for ev in st["events"]:
        clean = {k: v for k, v in ev.items() if k not in ("idx", "key", "explanation")}
        assert validate_record(clean) == []
        assert event_hash(clean) == clean["hash"]
        assert ev["device_id"] == "VSTG-EXPLORE-VIRTUAL"

    # Strict isolation: ZERO investigator cases or evidence touched
    assert len(ws.db.list_cases()) == 0

    # Reset virtual handset
    r_rst = client.post("/api/explore/reset", json={"scope": "virtual"}, headers=_hdr(client))
    assert r_rst.status_code == 200
    assert len(r_rst.get_json()["state"]["events"]) == 1
    assert r_rst.get_json()["state"]["screen"] == "lock"


def test_explore_tamper_verification_uses_real_engine_and_preserves_original(client):
    st0 = client.get("/api/explore/state").get_json()["state"]["tamper"]
    orig_sha = st0["original"]["sha256"]
    assert st0["original"]["state"] == "verified"
    assert st0["disposable"]["state"] == "verified"

    # Modify -> real HASH_MISMATCH
    t_mod = client.post("/api/explore/tamper", json={"op": "modify"}, headers=_hdr(client)).get_json()["tamper"]
    assert t_mod["disposable"]["state"] == "failed"
    assert any(f["code"] == "HASH_MISMATCH" for f in t_mod["disposable"]["findings"])
    assert t_mod["original"]["sha256"] == orig_sha

    # Recompute -> internally consistent, yet caught as ref_failed by trusted reference
    t_rec = client.post("/api/explore/tamper", json={"op": "recompute"}, headers=_hdr(client)).get_json()["tamper"]
    assert t_rec["disposable"]["internal_consistent"] is True
    assert t_rec["disposable"]["reference_match"] is False
    assert t_rec["disposable"]["state"] == "ref_failed"
    assert t_rec["original"]["sha256"] == orig_sha

    # Delete & reorder detection
    client.post("/api/explore/tamper", json={"op": "reset"}, headers=_hdr(client))
    t_del = client.post("/api/explore/tamper", json={"op": "delete"}, headers=_hdr(client)).get_json()["tamper"]
    assert t_del["disposable"]["state"] == "failed"
    assert any(f["code"] == "SEQ_GAP" for f in t_del["disposable"]["findings"])

    client.post("/api/explore/tamper", json={"op": "reset"}, headers=_hdr(client))
    t_ord = client.post("/api/explore/tamper", json={"op": "reorder"}, headers=_hdr(client)).get_json()["tamper"]
    assert t_ord["disposable"]["state"] == "failed"
    assert any(f["code"] == "SEQ_REVERSAL" for f in t_ord["disposable"]["findings"])

    # Reset restores verified state
    t_rst = client.post("/api/explore/tamper", json={"op": "reset"}, headers=_hdr(client)).get_json()["tamper"]
    assert t_rst["disposable"]["state"] == "verified"
    assert t_rst["changed"] is False


def test_explore_csrf_protection_and_disconnected_hardware_honesty(client):
    # State-changing explore endpoints must enforce CSRF token
    assert client.post("/api/explore/interact", json={"gesture": "TAP"}).status_code == 403
    assert client.post("/api/explore/tamper", json={"op": "modify"}).status_code == 403
    assert client.post("/api/explore/reset", json={"scope": "all"}).status_code == 403

    # Demo replay endpoint returns real synthetic data
    demo = client.get("/api/explore/demo-replay").get_json()
    assert demo["synthetic"] is True
    assert len(demo["events"]) > 50

    # Disconnected hardware state is reported accurately
    dev = client.get("/api/device/status").get_json()["device"]
    assert dev["mode"] == "disconnected"
    assert dev["streaming"] is False
