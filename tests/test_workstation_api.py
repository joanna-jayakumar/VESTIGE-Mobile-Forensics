"""Integration tests for VESTIGE SQLite case DB, original preservation, tampering lab, PDF reports, and Flask API."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from dashboard.app import create_app
from dashboard.services.integrity import sha256_file


@pytest.fixture()
def client(tmp_path):
    root = Path(__file__).resolve().parents[1]
    app = create_app({
        "TESTING": True,
        "VESTIGE_ROOT": root,
        "VESTIGE_EVIDENCE_DIR": tmp_path / "evidence",
        "VESTIGE_REPORTS_DIR": tmp_path / "reports",
        "VESTIGE_SAMPLE_DIR": root / "sample_data",
        "VESTIGE_DB_PATH": tmp_path / "evidence" / "test_cases.sqlite3",
    })
    with app.test_client() as c:
        boot = c.get("/api/bootstrap").get_json()
        c.csrf = boot["csrf_token"]
        c.app_ref = app
        yield c


def _hdr(client):
    return {"X-VESTIGE-Token": client.csrf}


def test_index_and_csrf_protection(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"VESTIGE" in r.data

    # Missing CSRF token must be rejected
    r_bad = client.post("/api/cases", json={"name": "No Token", "investigator": "Test"})
    assert r_bad.status_code == 403


def test_case_import_preservation_tampering_lab_and_pdf_report(client):
    # 1. Create case
    r = client.post("/api/cases", json={"name": "Validation Case", "investigator": "Dr. Forensic"}, headers=_hdr(client))
    assert r.status_code == 201
    cid = r.get_json()["case"]["id"]

    # 2. Import synthetic scenario s02
    r = client.post(f"/api/cases/{cid}/evidence/sample", json={"scenario_id": "s02_deleted_items"}, headers=_hdr(client))
    assert r.status_code == 201
    eid = r.get_json()["evidence_id"]

    # 3. Verify original file exists and record its hash
    ws = client.app_ref.extensions["vestige_ws"]
    orig_file = ws.evidence_root(cid, eid) / "original" / "S0001.jsonl"
    assert orig_file.is_file()
    orig_hash_before = sha256_file(orig_file)

    # 4. Fetch examination bundle
    b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
    assert b["verification"]["overall_state"] == "verified"
    assert b["evidence"]["synthetic"] == 1
    assert len(b["events"]) > 50
    assert len(b["deleted"]) > 0

    # 5. Bookmark & investigator note
    first_ev = b["events"][0]
    r_bm = client.post(f"/api/cases/{cid}/evidence/{eid}/bookmarks",
                       json={"event_key": first_ev["key"], "event_id": first_ev["event_id"], "label": "Start"},
                       headers=_hdr(client))
    assert r_bm.status_code == 201
    assert len(r_bm.get_json()["bookmarks"]) == 1

    r_note = client.post(f"/api/cases/{cid}/notes",
                         json={"body": "Verified deletion sequence.", "author": "Dr. Forensic",
                               "evidence_id": eid, "event_key": first_ev["key"], "event_id": first_ev["event_id"]},
                         headers=_hdr(client))
    assert r_note.status_code == 201

    # 6. Tampering laboratory operations must NEVER alter the original evidence file
    r_mod = client.post(f"/api/cases/{cid}/evidence/{eid}/lab/S0001/apply",
                        json={"op": "modify", "index": 5, "field": "action", "value": "tampered"},
                        headers=_hdr(client))
    assert r_mod.status_code == 200
    assert r_mod.get_json()["modified"]["state"] == "failed"
    assert r_mod.get_json()["original"]["state"] == "verified"

    # Recompute chain: internally consistent, still fails against trusted reference
    r_rec = client.post(f"/api/cases/{cid}/evidence/{eid}/lab/S0001/apply",
                        json={"op": "recompute"}, headers=_hdr(client))
    assert r_rec.status_code == 200
    assert r_rec.get_json()["modified"]["internal"]["consistent"] is True
    assert r_rec.get_json()["modified"]["state"] == "ref_failed"

    # Confirm original file hash is byte-for-byte unchanged
    assert sha256_file(orig_file) == orig_hash_before

    # Reset lab copy
    r_rst = client.post(f"/api/cases/{cid}/evidence/{eid}/lab/S0001/reset", json={}, headers=_hdr(client))
    assert r_rst.status_code == 200
    assert r_rst.get_json()["changed"] is False

    # 7. CSV export
    r_csv = client.get(f"/api/cases/{cid}/evidence/{eid}/export.csv")
    assert r_csv.status_code == 200
    assert b"schema_version,device_id" in r_csv.data

    # 8. PDF report generation and download
    r_rep = client.post(f"/api/cases/{cid}/evidence/{eid}/reports",
                        json={"author": "Dr. Forensic", "objectives": "Automated validation report."},
                        headers=_hdr(client))
    assert r_rep.status_code == 201
    rep_info = r_rep.get_json()["report"]
    r_dl = client.get(rep_info["download_url"])
    assert r_dl.status_code == 200
    assert r_dl.data.startswith(b"%PDF-")
    assert len(r_dl.data) > 5000

    # 9. Path traversal rejection on report download
    assert client.get(f"/api/cases/{cid}/reports/..%2F..%2Fsecret.pdf").status_code in (400, 404)


def test_manual_file_import_and_simulated_device_acquisition(client):
    r = client.post("/api/cases", json={"name": "Acquisition Case", "investigator": "Examiner"}, headers=_hdr(client))
    cid = r.get_json()["case"]["id"]

    # Manual upload of a real synthetic JSONL file
    sample_file = Path(__file__).resolve().parents[1] / "sample_data" / "s01_normal_usage" / "evidence" / "S0001.jsonl"
    data = {
        "files": (io.BytesIO(sample_file.read_bytes()), "S0001.jsonl"),
        "operator": "Examiner",
        "source": "MicroSD logical copy",
        "label": "Manual Upload Test",
    }
    r_up = client.post(f"/api/cases/{cid}/evidence/import", data=data,
                       content_type="multipart/form-data", headers=_hdr(client))
    assert r_up.status_code == 201

    # Simulated device connect, time sync, and logical acquisition
    assert client.post("/api/device/connect", json={"simulated": True}, headers=_hdr(client)).status_code == 200
    assert client.post("/api/device/sync-time", json={}, headers=_hdr(client)).status_code == 200
    st = client.get("/api/device/status").get_json()["device"]
    assert st["simulated"] is True
    assert len(st["files"]) >= 1

    r_dev = client.post(f"/api/cases/{cid}/evidence/device",
                        json={"files": [st["files"][0]["name"]]}, headers=_hdr(client))
    assert r_dev.status_code == 201
    assert client.post("/api/device/disconnect", json={}, headers=_hdr(client)).status_code == 200
