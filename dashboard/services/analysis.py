"""Session reconstruction, deleted-activity reconstruction and rule-based anomaly indicators."""
from __future__ import annotations

from collections import Counter, OrderedDict

DEFAULT_THRESHOLDS = {
    "rapid_interval_ms": 150,      # touch completion-to-completion interval
    "rapid_min_run": 3,            # minimum consecutive rapid touches
    "deletion_burst_count": 3,     # deletions ...
    "deletion_burst_window_s": 30,  # ... within this window
    "app_switch_count": 5,         # application openings ...
    "app_switch_window_s": 60,     # ... within this window
}
THRESHOLD_LIMITS = {
    "rapid_interval_ms": (20, 2000), "rapid_min_run": (2, 50),
    "deletion_burst_count": (2, 50), "deletion_burst_window_s": (1, 3600),
    "app_switch_count": (2, 50), "app_switch_window_s": (5, 3600),
}

OBJECT_TYPES = {"MSG": "Message", "IMG": "Image", "FILE": "File", "THR": "Message thread",
                "CON": "Contact", "CALL": "Call record", "NOTE": "Note"}


def object_type(oid: str | None) -> str:
    if not oid:
        return "-"
    return OBJECT_TYPES.get(oid.split("-")[0], "Object")


def session_meta(session_id, records, verification, filename) -> dict:
    if not records:
        return {"session_id": session_id, "filename": filename, "event_count": 0,
                "state": verification["state"], "label": verification["label"]}
    utcs = [r["utc_ms"] for r in records if r["utc_ms"] is not None]
    apps = list(OrderedDict.fromkeys(r["app"] for r in records if r["event_type"] == "APP_OPEN"))
    restart = next((r for r in records if r["event_type"] == "RESTART_DETECTED"), None)
    return {
        "session_id": session_id, "filename": filename,
        "device_id": records[0]["device_id"], "firmware_version": records[0]["firmware_version"],
        "boot_ids": sorted({r["boot_id"] for r in records}),
        "event_count": len(records),
        "first_seq": records[0]["seq"], "last_seq": records[-1]["seq"],
        "uptime_start": records[0]["uptime_ms"], "uptime_end": records[-1]["uptime_ms"],
        "utc_first": utcs[0] if utcs else None, "utc_last": utcs[-1] if utcs else None,
        "synced_events": sum(1 for r in records if r["clock_sync"] == "synced"),
        "unsynced_events": sum(1 for r in records if r["clock_sync"] == "unsynced"),
        "clock_events": [{"seq": r["seq"], "event_id": r["event_id"], "action": r["action"],
                          "detail": r["detail"], "ts_source": r["ts_source"]}
                         for r in records if r["event_type"] == "CLOCK_SYNC"],
        "ended_cleanly": records[-1]["event_type"] == "SESSION_END",
        "restart_detected": restart["detail"] if restart else None,
        "apps": apps,
        "deletions": sum(1 for r in records if r["event_type"] == "OBJECT_DELETE"),
        "touches": sum(1 for r in records if r["gesture"]),
        "synthetic": records[0]["device_id"].startswith("VSTG-SIM") or records[0]["firmware_version"].startswith("sim-"),
        "state": verification["state"], "label": verification["label"],
    }


def deleted_activity(events: list[dict]) -> list[dict]:
    """Objects accessed or deleted according to retained interaction records."""
    objs: "OrderedDict[tuple, dict]" = OrderedDict()
    for e in events:
        oid = e.get("object_id")
        if not oid or object_type(oid) not in ("Message", "Image", "File", "Note"):
            continue
        k = (e["session_id"], oid)
        o = objs.setdefault(k, {"object_id": oid, "object_type": object_type(oid), "app": e["app"],
                                "session_id": e["session_id"], "events": [], "deleted": None,
                                "cancelled": [], "viewed": 0, "created": None})
        o["events"].append({"key": e["key"], "seq": e["seq"], "event_id": e["event_id"],
                            "event_type": e["event_type"], "action": e["action"],
                            "outcome": e["outcome"], "utc_ms": e["utc_ms"], "uptime_ms": e["uptime_ms"]})
        if e["app"] != "system":
            o["app"] = e["app"]
        if e["event_type"] == "OBJECT_DELETE":
            o["deleted"] = o["events"][-1]
        elif e["event_type"] == "OBJECT_VIEW":
            o["viewed"] += 1
        elif e["event_type"] == "OBJECT_CREATE":
            o["created"] = o["events"][-1]
        if e["outcome"] == "cancelled":
            o["cancelled"].append(o["events"][-1])
    out = []
    for o in objs.values():
        if o["deleted"]:
            status = "Deletion recorded"
            if o["deleted"]["outcome"] != "ok":
                status = f"Deletion record with outcome '{o['deleted']['outcome']}'"
            recon = (f"{o['object_type']} {o['object_id']} was deleted in {o['app']} "
                     f"(seq {o['deleted']['seq']})" + (" after an earlier cancelled attempt"
                                                       if o["cancelled"] else ""))
        elif o["cancelled"]:
            status = "Deletion started, cancelled"
            recon = f"Deletion of {o['object_id']} was initiated and cancelled"
        elif o["created"]:
            status = "Created"
            recon = f"{o['object_type']} {o['object_id']} was created"
        else:
            status = "Accessed"
            recon = f"{o['object_type']} {o['object_id']} was opened {o['viewed']} time(s)"
        o["status"] = status
        o["reconstruction"] = recon
        o["limitations"] = ("Reconstructed from retained interaction records only. Object content was "
                            "not recorded and is not recovered; absence of a record does not prove "
                            "absence of activity.")
        out.append(o)
    order = {"Deletion recorded": 0, "Deletion started, cancelled": 1, "Created": 2, "Accessed": 3}
    out.sort(key=lambda o: (order.get(o["status"], 0 if o["status"].startswith("Deletion") else 9),
                            o["session_id"], o["events"][0]["seq"]))
    return out


def deletion_counts(deleted_items: list[dict]) -> dict:
    """Single source of truth for deletion statistics across UI and PDF reports."""
    confirmed = sum(1 for d in deleted_items if d.get("deleted") is not None)
    cancelled_only = sum(1 for d in deleted_items if d.get("deleted") is None and bool(d.get("cancelled")))
    attempted_cancelled_events = sum(len(d.get("cancelled") or []) for d in deleted_items)
    return {
        "confirmed": confirmed,
        "cancelled_only": cancelled_only,
        "objects_with_deletion_activity": confirmed + cancelled_only,
        "cancelled_attempts": attempted_cancelled_events,
        "total_tracked_objects": len(deleted_items),
    }


def clamp_thresholds(raw: dict | None) -> dict:
    t = dict(DEFAULT_THRESHOLDS)
    for k, (lo, hi) in THRESHOLD_LIMITS.items():
        if raw and k in raw:
            try:
                t[k] = max(lo, min(hi, int(raw[k])))
            except (TypeError, ValueError):
                pass
    return t


def anomalies(sessions: list[dict], thresholds: dict | None = None) -> dict:
    """sessions: [{session_id, events:[...with key...], verification}]"""
    t = clamp_thresholds(thresholds)
    out = []

    def add(rule, title, severity, sid, evs, explanation, measured=None):
        out.append({"id": f"A{len(out) + 1:03d}", "rule": rule, "title": title, "severity": severity,
                    "session_id": sid, "keys": [e["key"] for e in evs],
                    "seq_range": [evs[0]["seq"], evs[-1]["seq"]] if evs else None,
                    "event_ids": [evs[0]["event_id"], evs[-1]["event_id"]] if evs else None,
                    "explanation": explanation, "measured": measured})

    for s in sessions:
        sid, evs, ver = s["session_id"], s["events"], s["verification"]
        # 1 rapid interactions
        touches = [e for e in evs if e["gesture"]]
        run = [touches[0]] if touches else []
        runs = []
        for a, b in zip(touches, touches[1:]):
            if 0 <= b["uptime_ms"] - a["uptime_ms"] < t["rapid_interval_ms"]:
                run.append(b)
            else:
                if len(run) >= t["rapid_min_run"]:
                    runs.append(run)
                run = [b]
        if len(run) >= t["rapid_min_run"]:
            runs.append(run)
        for r in runs:
            gaps = [y["uptime_ms"] - x["uptime_ms"] for x, y in zip(r, r[1:])]
            add("rapid_interaction", "Unusually rapid interactions", "warning", sid, r,
                f"{len(r)} consecutive touches with completion intervals below "
                f"{t['rapid_interval_ms']} ms (minimum {min(gaps)} ms, mean {sum(gaps) // len(gaps)} ms). "
                "May indicate automated input, accidental repeated contact or very fast manual input.",
                {"count": len(r), "min_interval_ms": min(gaps)})
        # 2 deletion bursts
        dels = [e for e in evs if e["event_type"] == "OBJECT_DELETE"]
        win = t["deletion_burst_window_s"] * 1000
        i = 0
        while i < len(dels):
            j = i
            while j + 1 < len(dels) and dels[j + 1]["uptime_ms"] - dels[i]["uptime_ms"] <= win:
                j += 1
            if j - i + 1 >= t["deletion_burst_count"]:
                grp = dels[i:j + 1]
                span = (grp[-1]["uptime_ms"] - grp[0]["uptime_ms"]) / 1000
                add("deletion_burst", "Burst of deletion events", "warning", sid, grp,
                    f"{len(grp)} deletions within {span:.1f} s (threshold: {t['deletion_burst_count']} "
                    f"within {t['deletion_burst_window_s']} s). Objects: "
                    + ", ".join(e["object_id"] or "-" for e in grp) + ".",
                    {"count": len(grp), "span_s": span})
                i = j + 1
            else:
                i += 1
        # 3 sequence gaps / ordering (from verification)
        by_line = {e["line_no"]: e for e in evs}
        for f in ver["findings"]:
            e = by_line.get(f["line_no"])
            if f["code"] == "SEQ_GAP" and e:
                add("sequence_gap", "Unexpected sequence gap", "failure", sid, [e], f["message"])
            elif f["code"] == "UTC_REVERSAL" and e:
                add("timestamp_reversal", "Timestamp reversal",
                    "info" if f["severity"] == "info" else "warning", sid, [e], f["message"])
        # 4 unexpected termination
        codes = {f["code"] for f in ver["findings"]}
        if evs and ("NO_SESSION_END" in codes or "INCOMPLETE_FINAL_RECORD" in codes):
            add("unexpected_termination", "Unexpected session termination", "warning", sid, [evs[-1]],
                "Session has no SESSION_END record" +
                ("; the final line is incomplete, consistent with interrupted writing (e.g. power loss)."
                 if "INCOMPLETE_FINAL_RECORD" in codes else "."))
        for e in evs:
            if e["event_type"] == "RESTART_DETECTED":
                add("unexpected_termination", "Restart after unclean shutdown", "warning", sid, [e],
                    f"Device reported an unclean shutdown on boot ({e['detail']}).")
        # 5 application switching
        opens = [e for e in evs if e["event_type"] == "APP_OPEN"]
        win = t["app_switch_window_s"] * 1000
        i = 0
        while i < len(opens):
            j = i
            while j + 1 < len(opens) and opens[j + 1]["uptime_ms"] - opens[i]["uptime_ms"] <= win:
                j += 1
            if j - i + 1 >= t["app_switch_count"]:
                grp = opens[i:j + 1]
                add("app_switching", "Unusual application switching", "info", sid, grp,
                    f"{len(grp)} application openings within {t['app_switch_window_s']} s: "
                    + " > ".join(e["app"] for e in grp) + ".", {"count": len(grp)})
                i = j + 1
            else:
                i += 1
    counts = Counter(a["rule"] for a in out)
    return {"thresholds": t, "indicators": out, "counts": dict(counts),
            "disclaimer": "Indicators are rule-based observations about recorded interactions. They do "
                          "not establish identity, intent or guilt and require examiner interpretation."}


def touch_summary(events: list[dict]) -> dict:
    touches = [e for e in events if e["gesture"]]
    g = Counter(e["gesture"] for e in touches)
    durs = sorted(e["duration_ms"] for e in touches)
    return {"count": len(touches), "gestures": dict(g),
            "median_duration_ms": durs[len(durs) // 2] if durs else None,
            "apps": dict(Counter(e["app"] for e in touches))}
