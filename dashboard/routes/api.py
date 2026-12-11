"""REST API endpoints for VESTIGE."""
from __future__ import annotations

import io
import re
import secrets
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify, request, send_file, session

from .. import __version__
from ..services import apps as phone_apps
from ..services.casedb import CASE_ID_RE, EVIDENCE_ID_RE
from ..services.device import DeviceError, list_ports
from ..services.evidence_io import EvidenceTooLarge, records_to_csv
from ..services.reporting import generate_pdf_report
from ..services.schema import schema_description
from ..services.tamper import LabError, MODIFIABLE
from ..services.workspace import AcquisitionError, sanitize_filename

api_bp = Blueprint("api", __name__, url_prefix="/api")

SAFE_REPORT_RE = re.compile(r"^VESTIGE_[A-Za-z0-9_.\-]+\.pdf$")


def _ws():
    return current_app.extensions["vestige_ws"]


def _lab():
    return current_app.extensions["vestige_lab"]


def _dev():
    return current_app.extensions["vestige_dev"]


def _explore():
    sid = session.get("explore_sid")
    if not sid:
        sid = secrets.token_hex(12)
        session["explore_sid"] = sid
    return current_app.extensions["vestige_explore"].get(sid)


def _csrf_token() -> str:
    tok = session.get("csrf_token")
    if not tok:
        tok = secrets.token_hex(24)
        session["csrf_token"] = tok
    return tok


@api_bp.before_request
def _check_csrf():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        expected = session.get("csrf_token")
        got = request.headers.get("X-VESTIGE-Token") or request.form.get("csrf_token")
        if not expected or not got or not secrets.compare_digest(expected, got):
            return jsonify({"error": "Invalid or missing session token. Reload the workspace."}), 403


@api_bp.errorhandler(AcquisitionError)
@api_bp.errorhandler(LabError)
@api_bp.errorhandler(DeviceError)
@api_bp.errorhandler(EvidenceTooLarge)
def _domain_err(exc):
    return jsonify({"error": str(exc)}), 400


@api_bp.get("/bootstrap")
def bootstrap():
    ws = _ws()
    cases = ws.db.list_cases()
    for c in cases:
        c["evidence"] = ws.db.list_evidence(c["id"])
    return jsonify({
        "version": __version__,
        "csrf_token": _csrf_token(),
        "cases": cases,
        "scenarios": ws.scenarios(),
        "schema": schema_description(),
        "phone": phone_apps.definitions(),
        "modifiable_fields": list(MODIFIABLE),
        "device": _dev().status(),
        "ports": list_ports(),
        "utc_now": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })


# ----------------------------------------------------------------- cases
@api_bp.get("/cases")
def list_cases():
    ws = _ws()
    cases = ws.db.list_cases()
    for c in cases:
        c["evidence"] = ws.db.list_evidence(c["id"])
    return jsonify({"cases": cases})


@api_bp.post("/cases")
def create_case():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:120]
    investigator = str(data.get("investigator", "")).strip()[:80]
    description = str(data.get("description", "")).strip()[:1000]
    if not name or not investigator:
        return jsonify({"error": "Case name and investigator are required."}), 400
    ws = _ws()
    cid = ws.db.create_case(name, investigator, description)
    case = ws.db.get_case(cid)
    case["evidence"] = []
    return jsonify({"case": case}), 201


@api_bp.get("/cases/<cid>")
def get_case(cid):
    if not CASE_ID_RE.match(cid):
        return jsonify({"error": "Invalid case identifier."}), 400
    ws = _ws()
    case = ws.db.get_case(cid)
    if not case:
        return jsonify({"error": "Case not found."}), 404
    return jsonify({
        "case": case,
        "evidence": ws.db.list_evidence(cid),
        "bookmarks": ws.db.bookmarks(cid),
        "notes": ws.db.notes(cid),
        "custody": ws.db.custody(cid),
        "reports": ws.db.reports(cid),
    })


# ------------------------------------------------------------- acquisition
@api_bp.post("/cases/<cid>/evidence/import")
def import_evidence(cid):
    ws = _ws()
    uploaded = request.files.getlist("files")
    if not uploaded:
        return jsonify({"error": "Select at least one .jsonl evidence file."}), 400
    files = [(f.filename or "evidence.jsonl", f.read()) for f in uploaded]
    ref_file = request.files.get("reference")
    ref_bytes = ref_file.read() if ref_file and ref_file.filename else None
    operator = (request.form.get("operator") or "").strip()[:80]
    source = (request.form.get("source") or "Manual local JSONL file import").strip()[:200]
    method = (request.form.get("method") or "Manual file import (logical copy)").strip()[:120]
    label = (request.form.get("label") or "").strip()[:120] or None
    synthetic = request.form.get("synthetic", "false").lower() == "true"
    eid = ws.acquire(cid, files, ref_bytes, operator=operator, source=source, method=method,
                     source_type="microsd_import", synthetic=synthetic, label=label)
    return jsonify({"evidence_id": eid, "evidence": ws.db.get_evidence(cid, eid)}), 201


@api_bp.post("/cases/<cid>/evidence/sample")
def import_sample(cid):
    data = request.get_json(silent=True) or {}
    scenario_id = str(data.get("scenario_id", "")).strip()
    operator = str(data.get("operator", "")).strip()[:80]
    ws = _ws()
    eid = ws.import_sample(cid, scenario_id, operator)
    return jsonify({"evidence_id": eid, "evidence": ws.db.get_evidence(cid, eid)}), 201


@api_bp.post("/cases/<cid>/evidence/device")
def acquire_from_device(cid):
    data = request.get_json(silent=True) or {}
    names = data.get("files") or []
    if not isinstance(names, list) or not names:
        return jsonify({"error": "Select at least one file on the device."}), 400
    operator = str(data.get("operator", "")).strip()[:80]
    dev = _dev()
    fetched = dev.fetch(names)
    files = [(n, b) for n, b, _h in fetched]
    sim = (dev.mode == "simulated") or bool((dev.info or {}).get("simulated", False))
    dev_id = (dev.info or {}).get("device_id", "UNKNOWN")
    method = (
        "Simulated USB serial logical acquisition (VSP/1)" if sim
        else f"USB serial logical file acquisition from LittleFS (VSP/1 on {dev.port})"
    )
    source = (
        f"Simulated handset ({dev_id})" if sim
        else f"Physical ESP32-S3 LittleFS ({dev_id} on {dev.port})"
    )
    label = str(data.get("label", "")).strip()[:120] or (
        f"Simulated device acquisition ({dev_id})" if sim
        else f"ESP32-S3 logical acquisition ({dev_id}, {dev.port})"
    )
    ws = _ws()
    eid = ws.acquire(cid, files, None, operator=operator, source=source, method=method,
                     source_type="serial_simulated" if sim else "esp32_littlefs_serial",
                     synthetic=sim, label=label)
    return jsonify({"evidence_id": eid, "evidence": ws.db.get_evidence(cid, eid)}), 201


# ------------------------------------------------------------ examination
@api_bp.get("/cases/<cid>/evidence/<eid>/bundle")
def get_bundle(cid, eid):
    ws = _ws()
    b = ws.bundle(cid, eid)
    anoms = ws.anomalies(cid, eid)
    scen = None
    if b["evidence"].get("scenario_id"):
        for s in ws.scenarios():
            if s["id"] == b["evidence"]["scenario_id"]:
                scen = s
                break
    out = {k: v for k, v in b.items() if not k.startswith("_")}
    out["anomalies"] = anoms
    out["scenario"] = scen
    out["bookmarks"] = ws.db.bookmarks(cid, eid)
    out["notes"] = ws.db.notes(cid, eid)
    out["custody"] = ws.db.custody(cid)
    out["reports"] = ws.db.reports(cid)
    return jsonify(out)


@api_bp.get("/cases/<cid>/evidence/<eid>/anomalies")
def get_anomalies(cid, eid):
    ws = _ws()
    return jsonify(ws.anomalies(cid, eid, dict(request.args)))


@api_bp.get("/cases/<cid>/evidence/<eid>/ground-truth")
def get_ground_truth(cid, eid):
    ws = _ws()
    ev = ws.db.get_evidence(cid, eid)
    if not ev or not ev.get("scenario_id"):
        return jsonify({"error": "No synthetic ground truth exists for this evidence item."}), 404
    gt = ws.ground_truth(ev["scenario_id"])
    if not gt:
        return jsonify({"error": "Ground truth manifest not found."}), 404
    return jsonify({"ground_truth": gt})


@api_bp.get("/cases/<cid>/evidence/<eid>/export.csv")
def export_csv(cid, eid):
    ws = _ws()
    b = ws.bundle(cid, eid)
    sid = request.args.get("session_id")
    evs = [e for e in b["events"] if not sid or e["session_id"] == sid]
    csv_text = records_to_csv(evs)
    ws.db.log(cid, eid, "examiner", "CSV_EXPORTED", f"Exported {len(evs)} event(s) to CSV")
    fn = sanitize_filename(f"VESTIGE_{cid}_{eid}.csv", "evidence.csv")
    return Response(csv_text, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fn}"'})


# -------------------------------------------------------- bookmarks & notes
@api_bp.post("/cases/<cid>/evidence/<eid>/bookmarks")
def add_bookmark(cid, eid):
    data = request.get_json(silent=True) or {}
    key = str(data.get("event_key", "")).strip()[:80]
    event_id = str(data.get("event_id", "")).strip()[:80]
    label = str(data.get("label", "")).strip()[:200]
    if not key or not event_id:
        return jsonify({"error": "event_key and event_id are required."}), 400
    ws = _ws()
    existed = ws.db.get_bookmark(cid, eid, key) is not None
    ws.db.add_bookmark(cid, eid, key, event_id, label)
    if not existed:
        ws.db.log(cid, eid, "examiner", "BOOKMARK_ADDED", f"Bookmarked {event_id}: {label}")
    return jsonify({"bookmarks": ws.db.bookmarks(cid, eid), "custody": ws.db.custody(cid)}), 201


@api_bp.delete("/cases/<cid>/evidence/<eid>/bookmarks")
def delete_bookmark(cid, eid):
    data = request.get_json(silent=True) or {}
    key = str(data.get("event_key", "")).strip()[:80]
    ws = _ws()
    existing = ws.db.get_bookmark(cid, eid, key)
    ws.db.remove_bookmark(cid, eid, key)
    if existing:
        ws.db.log(cid, eid, "examiner", "BOOKMARK_REMOVED",
                  f"Removed bookmark on {existing['event_id']} ({existing.get('label') or '-'})")
    return jsonify({"bookmarks": ws.db.bookmarks(cid, eid), "custody": ws.db.custody(cid)})


@api_bp.post("/cases/<cid>/notes")
def add_note(cid):
    if not CASE_ID_RE.match(cid):
        return jsonify({"error": "Invalid case identifier."}), 400
    data = request.get_json(silent=True) or {}
    body = str(data.get("body", "")).strip()[:4000]
    author = str(data.get("author", "")).strip()[:80] or "Examiner"
    eid = data.get("evidence_id") or None
    key = data.get("event_key") or None
    event_id = data.get("event_id") or None
    if not body:
        return jsonify({"error": "Note text cannot be empty."}), 400
    ws = _ws()
    if not ws.db.get_case(cid):
        return jsonify({"error": "Case not found."}), 404
    nid = ws.db.add_note(cid, author, body, eid, key, event_id)
    ws.db.log(cid, eid, author, "NOTE_ADDED", f"Note #{nid} recorded" + (f" on {event_id}" if event_id else ""))
    return jsonify({"id": nid, "notes": ws.db.notes(cid, eid), "custody": ws.db.custody(cid)}), 201


@api_bp.put("/cases/<cid>/notes/<int:nid>")
def update_note(cid, nid):
    if not CASE_ID_RE.match(cid):
        return jsonify({"error": "Invalid case identifier."}), 400
    data = request.get_json(silent=True) or {}
    body = str(data.get("body", "")).strip()[:4000]
    author = str(data.get("author", "")).strip()[:80] or "Examiner"
    if not body:
        return jsonify({"error": "Note text cannot be empty."}), 400
    ws = _ws()
    existing = ws.db.get_note(cid, nid)
    if not existing:
        return jsonify({"error": "Note not found."}), 404
    ws.db.update_note(cid, nid, body)
    ws.db.log(cid, existing.get("evidence_id"), author, "NOTE_MODIFIED",
              f"Note #{nid} modified" + (f" (event {existing['event_id']})" if existing.get("event_id") else ""))
    return jsonify({"notes": ws.db.notes(cid, existing.get("evidence_id")), "custody": ws.db.custody(cid)})


@api_bp.delete("/cases/<cid>/notes/<int:nid>")
def delete_note(cid, nid):
    if not CASE_ID_RE.match(cid):
        return jsonify({"error": "Invalid case identifier."}), 400
    ws = _ws()
    existing = ws.db.get_note(cid, nid)
    eid = request.args.get("evidence_id") or (existing.get("evidence_id") if existing else None)
    ws.db.delete_note(cid, nid)
    if existing:
        ws.db.log(cid, existing.get("evidence_id"), "examiner", "NOTE_DELETED",
                  f"Deleted note #{nid} by {existing['author']}"
                  + (f" (event {existing['event_id']})" if existing.get("event_id") else ""))
    return jsonify({"notes": ws.db.notes(cid, eid), "custody": ws.db.custody(cid)})


# ----------------------------------------------------------- tampering lab
@api_bp.get("/cases/<cid>/evidence/<eid>/lab/<sid>")
def lab_compare(cid, eid, sid):
    return jsonify(_lab().compare(cid, eid, sid))


@api_bp.post("/cases/<cid>/evidence/<eid>/lab/<sid>/apply")
def lab_apply(cid, eid, sid):
    data = request.get_json(silent=True) or {}
    op = str(data.get("op", "")).strip()
    msg = _lab().apply(cid, eid, sid, op, data)
    comp = _lab().compare(cid, eid, sid)
    comp["message"] = msg
    return jsonify(comp)


@api_bp.post("/cases/<cid>/evidence/<eid>/lab/<sid>/reset")
def lab_reset(cid, eid, sid):
    _lab().reset(cid, eid, sid)
    comp = _lab().compare(cid, eid, sid)
    comp["message"] = "Disposable working copy reset to match the preserved original."
    return jsonify(comp)


@api_bp.get("/cases/<cid>/evidence/<eid>/lab/<sid>/export")
def lab_export(cid, eid, sid):
    fn, data = _lab().export(cid, eid, sid)
    return Response(data, mimetype="application/x-ndjson",
                    headers={"Content-Disposition": f'attachment; filename="{sanitize_filename(fn)}"'})


# ----------------------------------------------------------------- reports
@api_bp.post("/cases/<cid>/evidence/<eid>/reports")
def create_report(cid, eid):
    data = request.get_json(silent=True) or {}
    ws = _ws()
    case = ws.db.get_case(cid)
    if not case:
        return jsonify({"error": "Case not found."}), 404
    author = str(data.get("author", "")).strip()[:80] or case["investigator"]
    objectives = str(data.get("objectives", "")).strip()[:2000]
    b = ws.bundle(cid, eid)
    anoms = ws.anomalies(cid, eid)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fn = f"VESTIGE_{cid}_{eid}_{stamp}.pdf"
    out_path = ws.reports_dir / cid / fn
    info = generate_pdf_report(
        out_path, case, b, anoms,
        ws.db.bookmarks(cid, eid), ws.db.notes(cid, eid), ws.db.custody(cid),
        author=author, objectives=objectives,
    )
    ws.db.add_report(cid, eid, info["filename"], info["sha256"], author)
    ws.db.log(cid, eid, author, "REPORT_GENERATED", f"PDF report {info['filename']} created", info["sha256"])
    return jsonify({"report": {"filename": info["filename"], "sha256": info["sha256"],
                               "download_url": f"/api/cases/{cid}/reports/{info['filename']}"},
                    "reports": ws.db.reports(cid)}), 201


@api_bp.get("/cases/<cid>/reports/<filename>")
def download_report(cid, filename):
    if not CASE_ID_RE.match(cid) or not SAFE_REPORT_RE.match(filename):
        return jsonify({"error": "Invalid report path."}), 400
    ws = _ws()
    p = (ws.reports_dir / cid / filename).resolve()
    if ws.reports_dir.resolve() not in p.parents or not p.is_file():
        return jsonify({"error": "Report not found."}), 404
    return send_file(p, mimetype="application/pdf", as_attachment=True, download_name=filename)


# ------------------------------------------------------------------ device
@api_bp.get("/device/status")
def device_status():
    return jsonify({"device": _dev().status(), "ports": list_ports()})


@api_bp.post("/device/connect")
def device_connect():
    data = request.get_json(silent=True) or {}
    sim = bool(data.get("simulated", False))
    port = str(data.get("port", "")).strip()[:64] or None
    if not sim and not port:
        return jsonify({"error": "Select a serial port or enable simulation mode."}), 400
    _dev().connect(port, simulated=sim)
    return jsonify({"device": _dev().status()})


@api_bp.post("/device/disconnect")
def device_disconnect():
    _dev().disconnect()
    return jsonify({"device": _dev().status()})


@api_bp.post("/device/sync-time")
def device_sync_time():
    ack = _dev().sync_time()
    return jsonify({"ack": ack, "device": _dev().status()})


@api_bp.post("/device/refresh")
def device_refresh():
    return jsonify({"device": _dev().refresh()})


@api_bp.post("/device/selftest")
def device_selftest():
    res = _dev().run_selftest()
    return jsonify({"selftest": res, "device": _dev().status()})


@api_bp.post("/device/stream")
def device_stream():
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", False))
    ack = _dev().set_streaming(enabled)
    return jsonify({"ack": ack, "device": _dev().status()})


@api_bp.post("/device/end-session")
def device_end_session():
    res = _dev().end_session()
    return jsonify({"result": res, "device": _dev().status()})


@api_bp.post("/device/new-session")
def device_new_session():
    res = _dev().new_session()
    return jsonify({"result": res, "device": _dev().status()})


@api_bp.post("/device/reconcile")
def device_reconcile():
    data = request.get_json(silent=True) or {}
    filename = str(data.get("filename", "")).strip()
    if not filename:
        return jsonify({"error": "Specify a session filename to reconcile."}), 400
    res = _dev().reconcile(filename)
    return jsonify({"reconciliation": res, "device": _dev().status()})


# -------------------------------------------------- isolated explore mode
@api_bp.get("/explore/state")
def explore_state():
    ex = _explore()
    return jsonify({
        "csrf_token": _csrf_token(),
        "phone": phone_apps.definitions(),
        "state": ex.state(),
    })


@api_bp.post("/explore/interact")
def explore_interact():
    data = request.get_json(silent=True) or {}
    gesture = str(data.get("gesture", "TAP")).upper()
    try:
        x0 = int(data.get("x0", 120))
        y0 = int(data.get("y0", 160))
        x1 = int(data.get("x1", x0))
        y1 = int(data.get("y1", y0))
        dur = int(data.get("duration_ms", 90))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid touch coordinates or duration."}), 400
    ex = _explore()
    emitted = ex.interact(gesture, x0, y0, x1, y1, dur)
    return jsonify({"emitted": len(emitted), "state": ex.state()})


@api_bp.post("/explore/progress")
def explore_progress():
    data = request.get_json(silent=True) or {}
    step = str(data.get("experience", "")).upper()
    ex = _explore()
    if step in ex.progress:
        ex.progress[step] = True
    return jsonify({"progress": dict(ex.progress)})


@api_bp.post("/explore/tamper")
def explore_tamper():
    data = request.get_json(silent=True) or {}
    op = str(data.get("op", "")).strip().lower()
    if op not in ("modify", "delete", "reorder", "recompute", "reset"):
        return jsonify({"error": "Unsupported tampering demonstration action."}), 400
    ex = _explore()
    tamper = ex.tamper_op(op)
    return jsonify({"tamper": tamper, "progress": dict(ex.progress)})


@api_bp.post("/explore/reset")
def explore_reset():
    data = request.get_json(silent=True) or {}
    scope = str(data.get("scope", "virtual")).strip().lower()
    ex = _explore()
    if scope == "all":
        ex.reset_all()
    elif scope == "tamper":
        ex.reset_tamper()
    else:
        ex.reset_virtual()
    return jsonify({"state": ex.state()})


@api_bp.get("/explore/demo-replay")
def explore_demo_replay():
    ex = _explore()
    return jsonify(ex.demo_replay_bundle())
