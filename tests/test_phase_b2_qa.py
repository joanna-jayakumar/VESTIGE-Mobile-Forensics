"""Phase B.2 QA & regression tests: forensic count parity, audit logging, PDF stress, and UI asset checks."""
from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.app import create_app
from dashboard.services.analysis import deletion_counts
from dashboard.services.reporting import _build_limitations, _classify_evidence_origin, generate_pdf_report

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "VESTIGE_ROOT": ROOT,
        "VESTIGE_EVIDENCE_DIR": tmp_path / "evidence",
        "VESTIGE_REPORTS_DIR": tmp_path / "reports",
        "VESTIGE_SAMPLE_DIR": ROOT / "sample_data",
        "VESTIGE_DB_PATH": tmp_path / "evidence" / "qa_cases.sqlite3",
    })
    with app.test_client() as c:
        c.csrf = c.get("/api/bootstrap").get_json()["csrf_token"]
        c.app_ref = app
        yield c


def _hdr(client):
    return {"X-VESTIGE-Token": client.csrf}


def test_deletion_count_parity_distinguishes_confirmed_cancelled_and_accessed(client):
    cid = client.post("/api/cases", json={"name": "Deletion Parity", "investigator": "QA"}, headers=_hdr(client)).get_json()["case"]["id"]
    eid = client.post(f"/api/cases/{cid}/evidence/sample", json={"scenario_id": "s02_deleted_items"}, headers=_hdr(client)).get_json()["evidence_id"]

    b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
    ds = b["deletion_stats"]
    assert ds == deletion_counts(b["deleted"])
    # s02 has 7 confirmed deletions (MSG-0403, MSG-0401, IMG-05, IMG-04, FILE-06, FILE-01, FILE-03)
    # and 1 cancelled deletion attempt (MSG-0403 was cancelled once before being deleted)
    assert ds["confirmed"] == 7
    assert ds["cancelled_attempts"] == 1
    assert ds["objects_with_deletion_activity"] == 7
    assert ds["total_tracked_objects"] >= ds["confirmed"]


def test_bookmark_and_note_audit_logging_on_create_modify_and_delete(client):
    cid = client.post("/api/cases", json={"name": "Audit Log QA", "investigator": "QA"}, headers=_hdr(client)).get_json()["case"]["id"]
    eid = client.post(f"/api/cases/{cid}/evidence/sample", json={"scenario_id": "s01_normal_usage"}, headers=_hdr(client)).get_json()["evidence_id"]
    b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
    ev = b["events"][0]

    # Add bookmark twice (second should be idempotent, no duplicate count or duplicate custody log)
    r1 = client.post(f"/api/cases/{cid}/evidence/{eid}/bookmarks",
                     json={"event_key": ev["key"], "event_id": ev["event_id"], "label": "Start"},
                     headers=_hdr(client))
    assert r1.status_code == 201 and len(r1.get_json()["bookmarks"]) == 1
    r2 = client.post(f"/api/cases/{cid}/evidence/{eid}/bookmarks",
                     json={"event_key": ev["key"], "event_id": ev["event_id"], "label": "Start"},
                     headers=_hdr(client))
    assert r2.status_code == 201 and len(r2.get_json()["bookmarks"]) == 1

    # Delete bookmark -> must log BOOKMARK_REMOVED
    r3 = client.delete(f"/api/cases/{cid}/evidence/{eid}/bookmarks",
                       json={"event_key": ev["key"]}, headers=_hdr(client))
    assert r3.status_code == 200 and len(r3.get_json()["bookmarks"]) == 0
    actions = [c["action"] for c in r3.get_json()["custody"]]
    assert actions.count("BOOKMARK_ADDED") == 1
    assert actions.count("BOOKMARK_REMOVED") == 1

    # Add, modify, and delete investigator note -> must log NOTE_ADDED, NOTE_MODIFIED, NOTE_DELETED
    rn1 = client.post(f"/api/cases/{cid}/notes",
                      json={"body": "Initial observation", "author": "QA", "evidence_id": eid,
                            "event_key": ev["key"], "event_id": ev["event_id"]},
                      headers=_hdr(client))
    assert rn1.status_code == 201
    nid = rn1.get_json()["id"]

    rn2 = client.put(f"/api/cases/{cid}/notes/{nid}",
                     json={"body": "Revised observation with extra context", "author": "QA"},
                     headers=_hdr(client))
    assert rn2.status_code == 200

    rn3 = client.delete(f"/api/cases/{cid}/notes/{nid}?evidence_id={eid}", headers=_hdr(client))
    assert rn3.status_code == 200
    assert len(rn3.get_json()["notes"]) == 0
    note_actions = [c["action"] for c in rn3.get_json()["custody"]]
    assert "NOTE_ADDED" in note_actions
    assert "NOTE_MODIFIED" in note_actions
    assert "NOTE_DELETED" in note_actions


def test_pdf_report_handles_long_hashes_lengthy_notes_and_all_scenario_types(client):
    cid = client.post("/api/cases", json={"name": "PDF Stress QA", "investigator": "Dr. QA Examiner"}, headers=_hdr(client)).get_json()["case"]["id"]

    long_note = (
        "Detailed forensic observation: " + ("SHA256_VERIFICATION_LONG_TOKEN_" * 15) +
        " This lengthy note tests multi-line paragraph wrapping across page boundaries without overflowing margins."
    )
    for scen in ("s02_deleted_items", "s04_modified_records", "s05_missing_reordered", "s08_unsynced_clock"):
        eid = client.post(f"/api/cases/{cid}/evidence/sample", json={"scenario_id": scen}, headers=_hdr(client)).get_json()["evidence_id"]
        b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
        # Bookmark 2 events and add lengthy note
        for ev in b["events"][:2]:
            client.post(f"/api/cases/{cid}/evidence/{eid}/bookmarks",
                        json={"event_key": ev["key"], "event_id": ev["event_id"], "label": f"Key event {ev['event_type']}"},
                        headers=_hdr(client))
        client.post(f"/api/cases/{cid}/notes",
                    json={"body": long_note, "author": "Dr. QA Examiner", "evidence_id": eid},
                    headers=_hdr(client))

        r_rep = client.post(f"/api/cases/{cid}/evidence/{eid}/reports",
                            json={"author": "Dr. QA Examiner", "objectives": f"Stress test report for {scen}."},
                            headers=_hdr(client))
        assert r_rep.status_code == 201
        dl = client.get(r_rep.get_json()["report"]["download_url"])
        assert dl.status_code == 200
        assert dl.data.startswith(b"%PDF-")
        assert len(dl.data) > 6000


def test_all_eight_synthetic_scenarios_through_workstation_api(client):
    cid = client.post("/api/cases", json={"name": "All 8 Scenarios", "investigator": "QA"}, headers=_hdr(client)).get_json()["case"]["id"]
    expected = {
        "s01_normal_usage": "verified",
        "s02_deleted_items": "verified",
        "s03_disputed_timeline": "verified",
        "s04_modified_records": "failed",
        "s05_missing_reordered": "failed",
        "s06_power_interruption": "warning",
        "s07_multiple_sessions": "verified",
        "s08_unsynced_clock": "verified",
    }
    for scen_id, exp_state in expected.items():
        eid = client.post(f"/api/cases/{cid}/evidence/sample", json={"scenario_id": scen_id}, headers=_hdr(client)).get_json()["evidence_id"]
        b = client.get(f"/api/cases/{cid}/evidence/{eid}/bundle").get_json()
        assert b["evidence"]["synthetic"] == 1
        assert b["verification"]["overall_state"] == exp_state, f"{scen_id}: {b['verification']['overall_state']}"
        if scen_id == "s08_unsynced_clock":
            assert any(e["utc_ms"] is None and e["clock_sync"] == "unsynced" for e in b["events"])


def test_frontend_visualization_and_full_hash_contracts():
    charts_js = (ROOT / "dashboard" / "static" / "js" / "charts.js").read_text("utf-8")
    assert "range: [0, 240]" in charts_js
    assert "range: [320, 0]" in charts_js
    assert "constrain: 'domain'" in charts_js
    assert "Status Bar" in charts_js  # screen layout overlay
    assert "(px/s)" in charts_js and "(ms)" in charts_js and "(px)" in charts_js

    app_js = (ROOT / "dashboard" / "static" / "js" / "app.js").read_text("utf-8")
    assert "b.deletion_stats" in app_js
    assert "touchApp" in app_js and "touchOverlay" in app_js
    assert "function hashBlock(" in app_js
    assert "width:216px;height:288px;" in app_js
    assert "width:288px;height:384px;" in app_js
    assert "pending physical ESP32-S3 integration" not in app_js


def test_pdf_report_provenance_distinguishes_physical_and_synthetic_evidence(tmp_path):
    # 1. Physical ESP32-S3 LittleFS serial acquisition without trusted reference
    phys_ev = {
        "id": "EV-001", "case_id": "VST-2026-999", "label": "ESP32-S3 logical acquisition",
        "source_type": "esp32_littlefs_serial", "synthetic": 0, "scenario_id": None,
        "acquired_utc": "2026-12-10T14:39:46Z", "operator": "QA Examiner",
        "method": "USB serial logical file acquisition from LittleFS (VSP/1 on COM5)",
        "source_description": "Physical ESP32-S3 LittleFS (VSTG-ESP32S3-01 on COM5)",
        "reference_sha256": None, "reference_source": None,
    }
    phys_sessions = [{"device_id": "VSTG-ESP32S3-01", "firmware_version": "fw-1.0.0-esp32s3"}]
    phys_origin = _classify_evidence_origin(phys_ev, phys_sessions)
    assert phys_origin["kind"] == "physical_esp32"
    assert phys_origin["is_physical"] is True and phys_origin["is_synthetic"] is False

    phys_lims = " ".join(_build_limitations(phys_origin, {"present": False}))
    assert "pending" not in phys_lims.lower()
    assert "ESP32-S3" in phys_lims and "ILI9341" in phys_lims and "XPT2046" in phys_lims
    assert "LittleFS" in phys_lims and "microSD" in phys_lims and "deferred" in phys_lims
    assert "secondary laptop live streaming" in phys_lims
    assert "No independently preserved trusted reference manifest was supplied" in phys_lims

    # 2. Synthetic dataset must NOT claim physical acquisition
    syn_ev = {
        "id": "EV-002", "case_id": "VST-2026-999", "label": "Synthetic - Normal mobile usage",
        "source_type": "synthetic", "synthetic": 1, "scenario_id": "s01_normal_usage",
        "acquired_utc": "2026-12-07T06:49:43Z", "operator": "QA Examiner",
        "method": "Synthetic dataset import (no hardware)",
        "source_description": "sample_data/s01_normal_usage (synthetic generator, seed 101)",
        "reference_sha256": "a" * 64, "reference_source": "synthetic_sealed",
    }
    syn_origin = _classify_evidence_origin(syn_ev, [{"device_id": "VSTG-SIM-0001", "firmware_version": "sim-1.0.0"}])
    assert syn_origin["kind"] == "synthetic"
    assert syn_origin["is_synthetic"] is True and syn_origin["is_physical"] is False

    syn_lims = " ".join(_build_limitations(syn_origin, {"present": True, "source": "synthetic_sealed"}))
    assert "pending" not in syn_lims.lower()
    assert "synthetic demonstration dataset" in syn_lims.lower()
    assert "must not be presented as a physical hardware acquisition" in syn_lims
    assert "those hardware components were not used to generate this synthetic dataset" in syn_lims

    # 3. Simulated serial transport is still synthetic, never physical
    sim_ev = dict(phys_ev, source_type="serial_simulated", synthetic=1)
    sim_origin = _classify_evidence_origin(sim_ev, [{"device_id": "VSTG-SIM-0001", "firmware_version": "sim-1.0.0"}])
    assert sim_origin["kind"] == "synthetic_simulated"
    assert sim_origin["is_synthetic"] is True and sim_origin["is_physical"] is False

    # 4. Physical PDF compiles cleanly with dynamic counts
    sample_jsonl = (ROOT / "sample_data" / "s01_normal_usage" / "evidence" / "S0001.jsonl").read_bytes()
    from dashboard.services.evidence_io import parse_jsonl
    from dashboard.services.integrity import sha256_hex, verify_session
    from dashboard.services import analysis
    parsed = parse_jsonl(sample_jsonl)
    dig = sha256_hex(sample_jsonl)
    ver = verify_session(parsed["lines"], dig, None)
    ver["filename"] = "S0001.jsonl"
    evs = [dict(ln.record, key=f"S0001:{ln.line_no}", line_no=ln.line_no, file="S0001.jsonl") for ln in parsed["lines"] if ln.ok]
    meta = analysis.session_meta("S0001", evs, ver, "S0001.jsonl")
    del_items = analysis.deleted_activity(evs)
    bundle = {
        "evidence": phys_ev,
        "files": [{"filename": "S0001.jsonl", "session_id": "S0001", "size_bytes": len(sample_jsonl),
                   "sha256_original": dig, "working_matches_original": True}],
        "reference": {"present": False, "source": None, "sha256": None},
        "verification": {"overall_state": ver["state"], "overall_label": ver["label"], "sessions": [ver]},
        "sessions": [meta],
        "events": evs,
        "deleted": del_items,
        "deletion_stats": analysis.deletion_counts(del_items),
    }
    anoms = analysis.anomalies([{"session_id": "S0001", "events": evs, "verification": ver}])
    out_pdf = tmp_path / "physical_report.pdf"
    res = generate_pdf_report(
        out_pdf,
        {"id": "VST-2026-999", "name": "Physical PDF Test", "investigator": "QA Examiner", "description": ""},
        bundle, anoms, [], [], [], author="QA Examiner",
    )
    assert out_pdf.is_file() and out_pdf.read_bytes().startswith(b"%PDF-") and len(res["sha256"]) == 64
