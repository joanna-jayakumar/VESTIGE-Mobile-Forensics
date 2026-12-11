"""Isolated Educational Explore Mode backend service.

Uses the real VESTIGE Schema v1.0, canonical VESTIGE-EVT/1 SHA-256 hash chaining,
verify_session(), and deleted_activity() engines without touching real SQLite
cases, evidence directories, or physical device acquisitions.

All records generated here are clearly labelled as simulated virtual handset
evidence (device_id="VSTG-EXPLORE-VIRTUAL", firmware_version="virtual-1.0.0").
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from pathlib import Path

from . import analysis, apps as A
from .evidence_io import parse_jsonl, serialize_record
from .integrity import event_hash, genesis_hash, seal_chain, sha256_hex, verify_session
from .schema import FIELD_NAMES, SCHEMA_VERSION

VIRTUAL_DEVICE_ID = "VSTG-EXPLORE-VIRTUAL"
VIRTUAL_FIRMWARE = "virtual-1.0.0"
SWIPE_GESTURES = ("SWIPE_UP", "SWIPE_DOWN", "SWIPE_LEFT", "SWIPE_RIGHT")


def _isqrt_round(n: int) -> int:
    r = math.isqrt(max(0, n))
    return r + 1 if n - r * r > r else r


def _in_rect(x: int, y: int, rect: tuple[int, int, int, int]) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def explain_event(rec: dict) -> dict:
    """Return plain-English forensic guidance grounded strictly in the recorded fields."""
    et = rec.get("event_type", "")
    app = rec.get("app", "system")
    act = rec.get("action") or ""
    oid = rec.get("object_id")
    scr = rec.get("screen") or "-"
    g = rec.get("gesture")

    if et == "SESSION_START":
        what = "Started a new simulated forensic logging session."
        why = "Establishes the session genesis hash and boot baseline so later events can be ordered and verified."
        limit = "Does not prove who powered on the device or where the device was physically located."
    elif et == "UNLOCK":
        what = "Unlocked the virtual handset from the Lock screen to the Home screen."
        why = "Marks the beginning of an active user interaction period."
        limit = "An unlock event alone does not establish which individual unlocked the handset."
    elif et == "APP_OPEN":
        what = f"Opened the simulated {app.title()} application."
        why = "Demonstrates application usage order and helps investigators narrow down which app was active at a given time."
        limit = "Opening an application does not prove that specific content inside it was read or understood."
    elif et == "APP_CLOSE":
        what = f"Returned to the Home screen, closing {app.title()}."
        why = "Bounds the duration of interaction within that application."
        limit = "Does not indicate why the user left the application."
    elif et == "OBJECT_VIEW":
        what = f"Opened simulated item {oid or 'object'} inside {app.title()}."
        why = "Creates a timestamped trace showing that a specific conversation, image, contact, or note was accessed."
        limit = "Viewing an item does not prove how carefully it was read or establish user intent."
    elif et == "OBJECT_DELETE":
        what = f"Confirmed deletion of simulated item {oid or 'object'} in {app.title()}."
        why = "Even though the item vanished from the phone screen, this historical deletion record remains in the interaction log and cannot be silently erased without breaking the hash chain."
        limit = "Reconstructing a deletion event is NOT the same as recovering deleted file contents from unallocated storage, and does not prove intent or authorship."
    elif et == "OBJECT_CREATE":
        what = f"Created a new simulated item ({oid or 'note'}) in {app.title()}."
        why = "Records creation time and sequence relative to surrounding activity."
        limit = "Interaction logs record metadata and touch events rather than capturing arbitrary user prose."
    elif et == "TEXT_ENTRY":
        what = f"Logged simulated text input on {oid or app}."
        why = "Shows typing activity occurred in sequence with screen transitions."
        limit = "The simulator logs entry metadata rather than sensitive real-world message contents."
    elif et == "TOUCH" and rec.get("outcome") == "cancelled":
        what = f"Started to delete {oid or 'an item'} in {app.title()}, then tapped Cancel."
        why = "Distinguishing cancelled actions from confirmed deletions prevents investigators from misinterpreting aborted taps as completed deletions."
        limit = "Cannot explain why the user decided to cancel the action."
    elif et == "TOUCH":
        g_desc = (g or "touch").replace("_", " ").lower()
        what = f"Performed a {g_desc} ({act.replace('_', ' ') or 'interaction'}) on screen '{scr}'."
        why = "Raw touch coordinates, duration, and gesture classification support screen replay and spatial heatmap analysis."
        limit = "Touch coordinates and gesture kinematics cannot identify a specific individual or establish intent."
    else:
        what = f"Recorded {et} ({act or 'event'}) in {app}."
        why = "Contributes to the complete chronological record of device state transitions."
        limit = "Must be interpreted alongside surrounding events and system limitations."

    recorded = [
        f"Event {rec.get('event_id')} (seq #{rec.get('seq')})",
        f"Type: {et} in {app}",
        f"Screen: {scr}",
    ]
    if oid:
        recorded.append(f"Object ID: {oid}")
    if g:
        recorded.append(f"Gesture: {g} at ({rec.get('touch_x0')}, {rec.get('touch_y0')}) px, {rec.get('duration_ms')} ms")
    recorded.append(f"SHA-256 chain link: {str(rec.get('hash', ''))[:12]}...")

    return {
        "what_happened": what,
        "what_recorded": " · ".join(recorded),
        "why_it_matters": why,
        "cannot_infer": limit,
    }


def _load_demo_session(sample_dir: Path) -> tuple[list[dict], bytes, dict]:
    """Load real synthetic s02_deleted_items as immutable demonstration baseline."""
    sdir = Path(sample_dir) / "s02_deleted_items"
    raw = (sdir / "evidence" / "S0001.jsonl").read_bytes()
    parsed = parse_jsonl(raw)
    recs = [dict(ln.record) for ln in parsed["lines"] if ln.ok]
    import json
    man = json.loads((sdir / "reference" / "reference_manifest.json").read_text("utf-8"))
    ref = man["sessions"][0]
    return recs, raw, ref


def _build_tamper_demo_subset(sample_dir: Path) -> tuple[list[dict], bytes, dict]:
    """Build a crisp 12-event sealed demo session for Experience D (focused & readable)."""
    recs, _, _ = _load_demo_session(sample_dir)
    # Pick a clean slice up through the first confirmed deletion (MSG-0403) so Experience D is crystal clear
    del_idx = next((i for i, r in enumerate(recs) if r.get("event_type") == "OBJECT_DELETE"), 11)
    subset = [dict(r) for r in recs[: min(len(recs), max(del_idx + 2, 12))]]
    for i, r in enumerate(subset, start=1):
        r["session_id"] = "S9001"
        r["seq"] = i
        r["event_id"] = f"S9001-{i:06d}"
    # Add clean SESSION_END so initial state is fully verified with zero warnings
    end = dict(subset[-1])
    for k in ("touch_x0", "touch_y0", "touch_x1", "touch_y1", "gesture", "duration_ms",
              "distance_px", "direction_deg", "speed_pxps", "object_id"):
        end[k] = None
    end.update(
        seq=len(subset) + 1, event_id=f"S9001-{len(subset) + 1:06d}",
        uptime_ms=subset[-1]["uptime_ms"] + 500,
        utc_ms=(subset[-1]["utc_ms"] + 500) if subset[-1].get("utc_ms") is not None else None,
        event_type="SESSION_END", app="evidence", prev_screen=subset[-1]["screen"],
        screen="evidence.status", action="logging_stopped", outcome="ok", detail="controlled",
    )
    subset.append(end)
    seal_chain(subset)
    raw = "".join(serialize_record(r) for r in subset).encode("ascii")
    ref = {
        "session_id": "S9001", "filename": "S9001.jsonl",
        "sha256": sha256_hex(raw), "size_bytes": len(raw),
        "event_count": len(subset), "first_seq": 1, "last_seq": len(subset),
        "genesis_hash": genesis_hash(subset[0]["device_id"], "S9001"),
        "final_hash": subset[-1]["hash"],
    }
    return subset, raw, ref


class ExploreSession:
    """Isolated per-user Explore Mode sandbox (never writes to Investigator SQLite DB)."""

    def __init__(self, sample_dir: Path):
        self.sample_dir = Path(sample_dir)
        self.progress = {"A": False, "B": False, "C": False, "D": False, "E": False}
        self._init_virtual_handset()
        self._init_tamper_demo()

    def _init_virtual_handset(self):
        self.session_id = "E0001"
        self.boot_id = 1
        self.t0_mono = time.monotonic()
        self.screen = "lock"
        self.app = "system"
        self.sel_thread = "THR-04"
        self.sel_msg = None
        self.sel_img = "IMG-01"
        self.sel_contact = "CON-01"
        self.sel_note = "NOTE-01"
        self.note_counter = len(A.CONTENT["notes"])
        self.deleted: set[str] = set()
        self.seq = 0
        self.last_hash = genesis_hash(VIRTUAL_DEVICE_ID, self.session_id)
        self.events: list[dict] = []
        self._emit("SESSION_START", app="system", prev_screen=None, screen="lock",
                   action="logging_started", detail="mode:explore_virtual")

    def _init_tamper_demo(self):
        recs, raw, ref = _build_tamper_demo_subset(self.sample_dir)
        self.tamper_orig_recs = recs
        self.tamper_orig_bytes = raw
        self.tamper_ref = ref
        self.tamper_lab_recs = [dict(r) for r in recs]
        self.tamper_last_action = "Unmodified copy — matches preserved original and trusted reference."

    def reset_virtual(self):
        self._init_virtual_handset()

    def reset_tamper(self):
        self.tamper_lab_recs = [dict(r) for r in self.tamper_orig_recs]
        self.tamper_last_action = "Disposable copy reset to match the preserved original."

    def reset_all(self):
        self.progress = {"A": False, "B": False, "C": False, "D": False, "E": False}
        self._init_virtual_handset()
        self._init_tamper_demo()

    def _uptime_ms(self) -> int:
        val = int((time.monotonic() - self.t0_mono) * 1000) + 1000
        if self.events and val <= self.events[-1]["uptime_ms"]:
            val = self.events[-1]["uptime_ms"] + 15
        return val

    def _emit(self, event_type: str, *, app: str | None = None, prev_screen: str | None = None,
              screen: str | None = None, action: str | None = None, object_id: str | None = None,
              outcome: str = "ok", detail: str | None = None, touch: dict | None = None) -> dict:
        self.seq += 1
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        if self.events and self.events[-1].get("utc_ms") is not None and now_ms < self.events[-1]["utc_ms"]:
            now_ms = self.events[-1]["utc_ms"]
        r = dict.fromkeys(FIELD_NAMES)
        r.update(
            schema_version=SCHEMA_VERSION,
            device_id=VIRTUAL_DEVICE_ID,
            firmware_version=VIRTUAL_FIRMWARE,
            session_id=self.session_id,
            boot_id=self.boot_id,
            event_id=f"{self.session_id}-{self.seq:06d}",
            seq=self.seq,
            utc_ms=now_ms,
            uptime_ms=self._uptime_ms(),
            ts_source="host_sync",
            clock_sync="synced",
            event_type=event_type,
            app=app or self.app,
            prev_screen=prev_screen,
            screen=screen if screen is not None else self.screen,
            action=action,
            object_id=object_id,
            outcome=outcome,
            detail=detail,
            prev_hash=self.last_hash,
        )
        if touch:
            r.update(touch)
        r["hash"] = event_hash(r)
        self.last_hash = r["hash"]
        self.events.append(r)
        return r

    def _touch_metrics(self, gesture: str, x0: int, y0: int, x1: int, y1: int, dur_ms: int) -> dict:
        x0 = max(0, min(A.W - 1, int(x0)))
        y0 = max(0, min(A.H - 1, int(y0)))
        x1 = max(0, min(A.W - 1, int(x1)))
        y1 = max(0, min(A.H - 1, int(y1)))
        dur_ms = max(25, min(5000, int(dur_ms)))
        dx, dy = x1 - x0, y1 - y0
        dist = _isqrt_round(dx * dx + dy * dy)
        direction = (int(round(math.degrees(math.atan2(dy, dx)))) % 360) if gesture in SWIPE_GESTURES + ("DRAG",) else None
        return {
            "touch_x0": x0, "touch_y0": y0, "touch_x1": x1, "touch_y1": y1,
            "gesture": gesture, "duration_ms": dur_ms, "distance_px": dist,
            "direction_deg": direction, "speed_pxps": dist * 1000 // max(dur_ms, 1),
        }

    def interact(self, gesture: str, x0: int, y0: int, x1: int, y1: int, dur_ms: int) -> list[dict]:
        """Process a real virtual handset gesture and return newly emitted events."""
        if gesture not in ("TAP", "LONG_PRESS", "SWIPE_UP", "SWIPE_DOWN", "SWIPE_LEFT", "SWIPE_RIGHT", "DOUBLE_TAP", "DRAG"):
            gesture = "TAP"
        t = self._touch_metrics(gesture, x0, y0, x1, y1, dur_ms)
        sx, sy = t["touch_x0"], t["touch_y0"]
        prev = self.screen
        emitted: list[dict] = []

        def emit(*a, **kw):
            ev = self._emit(*a, **kw)
            emitted.append(ev)
            return ev

        # Home gesture from nav bar on any app screen
        if self.screen not in ("lock", "home") and (
            (gesture == "SWIPE_UP" and sy >= 275) or (gesture == "TAP" and _in_rect(sx, sy, A.NAV_BAR))
        ):
            old_app = self.app
            self.screen, self.app = "home", "system"
            emit("TOUCH", app=old_app, prev_screen=prev, screen="home", action="go_home", touch=t)
            if old_app != "system":
                emit("APP_CLOSE", app=old_app, prev_screen=prev, screen="home", action="app_backgrounded")
            return emitted

        # Lock screen
        if self.screen == "lock":
            if gesture == "SWIPE_UP" or (gesture == "TAP" and sy >= 230):
                self.screen, self.app = "home", "system"
                emit("TOUCH", app="system", prev_screen="lock", screen="home", action="unlock", touch=t)
                emit("UNLOCK", app="system", prev_screen="lock", screen="home", action="unlocked")
            else:
                emit("TOUCH", app="system", prev_screen="lock", screen="lock", action="lock_touch", touch=t)
            return emitted

        # Home screen (supports Messages, Gallery, Contacts, Notes + other tiles)
        if self.screen == "home":
            if gesture == "TAP":
                for idx, app_key in enumerate(A.HOME_APPS):
                    if _in_rect(sx, sy, A.home_cell(idx)):
                        target = A.MAIN_SCREEN.get(app_key, "home")
                        if app_key in ("messages", "gallery", "contacts", "notes"):
                            self.screen, self.app = target, app_key
                            emit("TOUCH", app="system", prev_screen="home", screen=target,
                                 action="open_app", detail=f"app:{app_key}", touch=t)
                            emit("APP_OPEN", app=app_key, prev_screen="home", screen=target, action="app_foreground")
                            self.progress["A"] = True
                            return emitted
            emit("TOUCH", app="system", prev_screen="home", screen="home", action="home_touch", touch=t)
            return emitted

        # Messages
        if self.screen == "messages.list":
            if gesture == "TAP":
                for i, th in enumerate(A.CONTENT["threads"]):
                    if _in_rect(sx, sy, A.row_rect(i)):
                        self.sel_thread = th["id"]
                        self.screen = "messages.thread"
                        emit("TOUCH", app="messages", prev_screen=prev, screen="messages.thread",
                             action="open_thread", object_id=th["id"], touch=t)
                        emit("OBJECT_VIEW", app="messages", prev_screen=prev, screen="messages.thread",
                             action="view_thread", object_id=th["id"])
                        return emitted
        elif self.screen == "messages.thread":
            if gesture == "TAP" and _in_rect(sx, sy, A.BACK_BTN):
                self.screen = "messages.list"
                emit("TOUCH", app="messages", prev_screen=prev, screen="messages.list", action="back", touch=t)
                return emitted
            th = next(x for x in A.CONTENT["threads"] if x["id"] == self.sel_thread)
            vis = [m for m in th["messages"] if m["id"] not in self.deleted]
            for k, m in enumerate(vis):
                if _in_rect(sx, sy, A.bubble_rect(k, m["out"])) and gesture in ("LONG_PRESS", "TAP"):
                    self.sel_msg = m["id"]
                    self.screen = "messages.sheet"
                    emit("TOUCH", app="messages", prev_screen=prev, screen="messages.sheet",
                         action="message_options", object_id=m["id"], touch=t)
                    return emitted
        elif self.screen == "messages.sheet":
            mid = self.sel_msg
            if gesture == "TAP" and _in_rect(sx, sy, A.SHEET_DELETE):
                self.deleted.add(mid)
                self.screen = "messages.thread"
                emit("TOUCH", app="messages", prev_screen=prev, screen="messages.thread",
                     action="delete_message", object_id=mid, touch=t)
                emit("OBJECT_DELETE", app="messages", prev_screen=prev, screen="messages.thread",
                     action="message_deleted", object_id=mid)
                self.progress["B"] = True
                return emitted
            if gesture == "TAP" and _in_rect(sx, sy, A.SHEET_CANCEL):
                self.screen = "messages.thread"
                emit("TOUCH", app="messages", prev_screen=prev, screen="messages.thread",
                     action="cancel_delete", object_id=mid, outcome="cancelled", touch=t)
                return emitted

        # Gallery
        if self.screen == "gallery.grid":
            vis_imgs = [im for im in A.CONTENT["images"] if im["id"] not in self.deleted]
            if gesture == "TAP":
                for i, im in enumerate(vis_imgs[:9]):
                    if _in_rect(sx, sy, A.thumb_rect(i)):
                        self.sel_img = im["id"]
                        self.screen = "gallery.view"
                        emit("TOUCH", app="gallery", prev_screen=prev, screen="gallery.view",
                             action="open_image", object_id=im["id"], touch=t)
                        emit("OBJECT_VIEW", app="gallery", prev_screen=prev, screen="gallery.view",
                             action="view_image", object_id=im["id"])
                        return emitted
        elif self.screen == "gallery.view":
            if gesture == "TAP" and _in_rect(sx, sy, A.BACK_BTN):
                self.screen = "gallery.grid"
                emit("TOUCH", app="gallery", prev_screen=prev, screen="gallery.grid", action="back", touch=t)
                return emitted
            if gesture in ("SWIPE_LEFT", "SWIPE_RIGHT"):
                vis_ids = [im["id"] for im in A.CONTENT["images"] if im["id"] not in self.deleted]
                if self.sel_img in vis_ids:
                    idx = vis_ids.index(self.sel_img) + (1 if gesture == "SWIPE_LEFT" else -1)
                    if 0 <= idx < len(vis_ids):
                        self.sel_img = vis_ids[idx]
                        emit("TOUCH", app="gallery", prev_screen=prev, screen=prev,
                             action="next_image" if gesture == "SWIPE_LEFT" else "previous_image",
                             object_id=self.sel_img, touch=t)
                        emit("OBJECT_VIEW", app="gallery", prev_screen=prev, screen=prev,
                             action="view_image", object_id=self.sel_img)
                        return emitted
            if gesture in ("LONG_PRESS", "TAP") and _in_rect(sx, sy, (14, 56, 212, 216)):
                self.screen = "gallery.sheet"
                emit("TOUCH", app="gallery", prev_screen=prev, screen="gallery.sheet",
                     action="image_options", object_id=self.sel_img, touch=t)
                return emitted
        elif self.screen == "gallery.sheet":
            iid = self.sel_img
            if gesture == "TAP" and _in_rect(sx, sy, A.SHEET_DELETE):
                self.deleted.add(iid)
                self.screen = "gallery.grid"
                emit("TOUCH", app="gallery", prev_screen=prev, screen="gallery.grid",
                     action="delete_image", object_id=iid, touch=t)
                emit("OBJECT_DELETE", app="gallery", prev_screen=prev, screen="gallery.grid",
                     action="image_deleted", object_id=iid)
                self.progress["B"] = True
                return emitted
            if gesture == "TAP" and _in_rect(sx, sy, A.SHEET_CANCEL):
                self.screen = "gallery.view"
                emit("TOUCH", app="gallery", prev_screen=prev, screen="gallery.view",
                     action="cancel_delete", object_id=iid, outcome="cancelled", touch=t)
                return emitted

        # Contacts
        if self.screen == "contacts.list":
            if gesture == "TAP":
                for i, c in enumerate(A.CONTENT["contacts"]):
                    if _in_rect(sx, sy, A.row_rect(i)):
                        self.sel_contact = c["id"]
                        self.screen = "contacts.detail"
                        emit("TOUCH", app="contacts", prev_screen=prev, screen="contacts.detail",
                             action="open_contact", object_id=c["id"], touch=t)
                        emit("OBJECT_VIEW", app="contacts", prev_screen=prev, screen="contacts.detail",
                             action="view_contact", object_id=c["id"])
                        return emitted
        elif self.screen == "contacts.detail":
            if gesture == "TAP" and _in_rect(sx, sy, A.BACK_BTN):
                self.screen = "contacts.list"
                emit("TOUCH", app="contacts", prev_screen=prev, screen="contacts.list", action="back", touch=t)
                return emitted

        # Notes
        if self.screen == "notes.list":
            if gesture == "TAP" and _in_rect(sx, sy, A.HEADER_ACTION):
                self.note_counter += 1
                self.sel_note = f"NOTE-{self.note_counter:02d}"
                self.screen = "notes.edit"
                emit("TOUCH", app="notes", prev_screen=prev, screen="notes.edit",
                     action="new_note", object_id=self.sel_note, touch=t)
                emit("OBJECT_CREATE", app="notes", prev_screen=prev, screen="notes.edit",
                     action="note_created", object_id=self.sel_note)
                return emitted
            if gesture == "TAP":
                for i, n in enumerate(A.CONTENT["notes"]):
                    if _in_rect(sx, sy, A.row_rect(i)):
                        self.sel_note = n["id"]
                        self.screen = "notes.edit"
                        emit("TOUCH", app="notes", prev_screen=prev, screen="notes.edit",
                             action="open_note", object_id=n["id"], touch=t)
                        emit("OBJECT_VIEW", app="notes", prev_screen=prev, screen="notes.edit",
                             action="view_note", object_id=n["id"])
                        return emitted
        elif self.screen == "notes.edit":
            if gesture == "TAP" and _in_rect(sx, sy, A.BACK_BTN):
                self.screen = "notes.list"
                emit("TOUCH", app="notes", prev_screen=prev, screen="notes.list",
                     action="back", object_id=self.sel_note, touch=t)
                return emitted
            if gesture == "TAP" and sy >= 198:
                emit("TOUCH", app="notes", prev_screen=prev, screen=prev,
                     action="key_press", object_id=self.sel_note, touch=t)
                emit("TEXT_ENTRY", app="notes", prev_screen=prev, screen=prev,
                     action="text_committed", object_id=self.sel_note, detail="len:1")
                return emitted

        emit("TOUCH", app=self.app, prev_screen=prev, screen=self.screen,
             action=f"{self.app}_touch", touch=t)
        return emitted

    def tamper_op(self, op: str) -> dict:
        """Apply educational tampering on Experience D disposable working copy only."""
        recs = self.tamper_lab_recs
        if op == "reset":
            self.reset_tamper()
        elif op == "modify":
            # Modify the deletion event's outcome without recomputing hashes
            idx = next((i for i, r in enumerate(recs) if r.get("event_type") == "OBJECT_DELETE"), min(3, len(recs) - 1))
            old = recs[idx].get("outcome")
            recs[idx] = dict(recs[idx], outcome="cancelled" if old != "cancelled" else "denied")
            self.tamper_last_action = (
                f"Modified record #{recs[idx]['seq']} ({recs[idx]['event_id']}): changed outcome from "
                f"'{old}' to '{recs[idx]['outcome']}' without updating its SHA-256 hash."
            )
            self.progress["D"] = True
        elif op == "delete":
            if len(recs) > 3:
                idx = next((i for i, r in enumerate(recs) if r.get("event_type") == "OBJECT_DELETE"), len(recs) // 2)
                rem = recs.pop(idx)
                self.tamper_last_action = (
                    f"Removed record #{rem['seq']} ({rem['event_id']}, {rem['event_type']}) from the disposable copy."
                )
                self.progress["D"] = True
        elif op == "reorder":
            if len(recs) > 4:
                i = 2
                recs[i], recs[i + 1] = recs[i + 1], recs[i]
                self.tamper_last_action = (
                    f"Swapped positions of records #{recs[i + 1]['seq']} and #{recs[i]['seq']} in the disposable copy."
                )
                self.progress["D"] = True
        elif op == "recompute":
            seal_chain(recs)
            self.tamper_last_action = (
                "Recomputed the entire SHA-256 hash chain over the modified disposable copy. "
                "The chain is now internally consistent — but fails comparison against the separately preserved trusted reference."
            )
            self.progress["D"] = True
        return self.tamper_state()

    def tamper_state(self) -> dict:
        orig_ver = verify_session(parse_jsonl(self.tamper_orig_bytes)["lines"],
                                  sha256_hex(self.tamper_orig_bytes), self.tamper_ref)
        lab_bytes = "".join(serialize_record(r) for r in self.tamper_lab_recs).encode("ascii")
        lab_ver = verify_session(parse_jsonl(lab_bytes)["lines"], sha256_hex(lab_bytes), self.tamper_ref)
        return {
            "synthetic": True,
            "last_action": self.tamper_last_action,
            "changed": lab_bytes != self.tamper_orig_bytes,
            "trusted_reference": self.tamper_ref,
            "original": {
                "state": orig_ver["state"], "label": orig_ver["label"],
                "sha256": sha256_hex(self.tamper_orig_bytes),
                "count": len(self.tamper_orig_recs),
                "records": [{"seq": r["seq"], "event_id": r["event_id"], "event_type": r["event_type"],
                             "action": r["action"], "object_id": r["object_id"], "outcome": r["outcome"],
                             "hash": r["hash"]} for r in self.tamper_orig_recs],
            },
            "disposable": {
                "state": lab_ver["state"], "label": lab_ver["label"],
                "internal_consistent": lab_ver["internal"]["consistent"],
                "reference_match": (
                    lab_ver["reference"]["file_hash_match"]
                    and lab_ver["reference"]["count_match"]
                    and lab_ver["reference"]["final_hash_match"]
                ),
                "sha256": sha256_hex(lab_bytes),
                "count": len(self.tamper_lab_recs),
                "findings": lab_ver["findings"],
                "records": [{"seq": r["seq"], "event_id": r["event_id"], "event_type": r["event_type"],
                             "action": r["action"], "object_id": r["object_id"], "outcome": r["outcome"],
                             "hash": r["hash"],
                             "codes": lab_ver["line_codes"].get(i + 1, [])}
                            for i, r in enumerate(self.tamper_lab_recs)],
            },
        }

    def demo_replay_bundle(self) -> dict:
        recs, raw, ref = _load_demo_session(self.sample_dir)
        ver = verify_session(parse_jsonl(raw)["lines"], sha256_hex(raw), ref)
        out_events = []
        for i, r in enumerate(recs):
            ev = dict(r, idx=i, key=f"{r['session_id']}:{i + 1}", line_no=i + 1,
                      explanation=explain_event(r))
            out_events.append(ev)
        return {
            "synthetic": True,
            "label": "SYNTHETIC DEMONSTRATION SESSION (s02_deleted_items)",
            "verification_state": ver["state"],
            "verification_label": ver["label"],
            "events": out_events,
        }

    def state(self) -> dict:
        raw = "".join(serialize_record(r) for r in self.events).encode("ascii")
        ver = verify_session(parse_jsonl(raw)["lines"], sha256_hex(raw), None)
        evs_for_analysis = [dict(r, key=f"{self.session_id}:{i + 1}", line_no=i + 1)
                            for i, r in enumerate(self.events)]
        del_items = analysis.deleted_activity(evs_for_analysis)
        del_stats = analysis.deletion_counts(del_items)
        # Current synthetic screen preview record
        preview = dict(self.events[-1]) if self.events else {}
        preview["screen"] = self.screen
        preview["app"] = self.app
        if self.screen.startswith("messages.") and self.screen != "messages.list":
            preview["object_id"] = self.sel_msg if self.screen == "messages.sheet" else self.sel_thread
        elif self.screen.startswith("gallery.") and self.screen != "gallery.grid":
            preview["object_id"] = self.sel_img
        elif self.screen == "contacts.detail":
            preview["object_id"] = self.sel_contact
        elif self.screen == "notes.edit":
            preview["object_id"] = self.sel_note

        return {
            "isolated": True,
            "synthetic": True,
            "device_id": VIRTUAL_DEVICE_ID,
            "firmware_version": VIRTUAL_FIRMWARE,
            "session_id": self.session_id,
            "screen": self.screen,
            "app": self.app,
            "deleted_ids": sorted(self.deleted),
            "preview_record": preview,
            "events": [dict(r, idx=i, key=f"{self.session_id}:{i + 1}",
                            explanation=explain_event(r))
                       for i, r in enumerate(self.events)],
            "deleted_activity": del_items,
            "deletion_stats": del_stats,
            "integrity": {
                "state": ver["state"],
                "label": ver["label"],
                "consistent": ver["internal"]["consistent"],
                "sha256": sha256_hex(raw),
                "genesis_hash": ver["internal"]["genesis_hash"],
                "records_checked": ver["internal"]["records_checked"],
            },
            "progress": dict(self.progress),
            "tamper": self.tamper_state(),
        }


class ExploreManager:
    """Manages isolated per-session ExploreSession objects in memory."""

    def __init__(self, sample_dir: Path):
        self.sample_dir = Path(sample_dir)
        self._sessions: dict[str, ExploreSession] = {}

    def get(self, sid: str) -> ExploreSession:
        if sid not in self._sessions:
            # Cap stored in-memory sessions to avoid unbounded growth
            if len(self._sessions) >= 32:
                oldest = next(iter(self._sessions))
                del self._sessions[oldest]
            self._sessions[sid] = ExploreSession(self.sample_dir)
        return self._sessions[sid]
