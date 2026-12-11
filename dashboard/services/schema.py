"""VESTIGE evidence schema 1.0 (JSON Lines, one event per line).

Every record MUST contain every field listed in FIELDS (key present).
"Required" fields must be non-null; "optional" fields may be null.
See documentation/EVIDENCE_SCHEMA.md for the normative description.
"""
from __future__ import annotations

import re

SCHEMA_VERSION = "1.0"
CANONICAL_TAG = "VESTIGE-EVT/1"
GENESIS_TAG = "VESTIGE-GENESIS/1"

SCREEN_W = 240
SCREEN_H = 320
COORD_MAX = 1023  # accepted coordinate range 0..1023 (calibrated pixels)

STR_RE = re.compile(r"^[A-Za-z0-9_.:\-/]{1,96}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
INT_MIN = -(2 ** 53) + 1
INT_MAX = 2 ** 53 - 1

EVENT_TYPES = (
    "SESSION_START", "SESSION_END", "RESTART_DETECTED", "CLOCK_SYNC",
    "STORAGE_ERROR", "LOCK", "UNLOCK", "TOUCH", "APP_OPEN", "APP_CLOSE",
    "SCREEN_CHANGE", "OBJECT_VIEW", "OBJECT_DELETE", "OBJECT_CREATE",
    "TEXT_ENTRY", "SETTING_CHANGE",
)
APPS = ("system", "messages", "gallery", "contacts", "calls", "files",
        "notes", "settings", "calculator", "browser", "evidence")
GESTURES = ("TAP", "DOUBLE_TAP", "LONG_PRESS", "SWIPE_UP", "SWIPE_DOWN",
            "SWIPE_LEFT", "SWIPE_RIGHT", "DRAG")
TS_SOURCES = ("ntp", "host_sync", "none")
CLOCK_STATES = ("synced", "unsynced")
OUTCOMES = ("ok", "denied", "error", "cancelled", "partial")

# name, kind, nullable, unit, description, enum
FIELDS = [
    ("schema_version", "str", False, None, "Schema version, always '1.0'", ("1.0",)),
    ("device_id", "str", False, None, "Stable device identifier", None),
    ("firmware_version", "str", False, None, "Firmware build identifier", None),
    ("session_id", "str", False, None, "Logging session identifier (one file per session)", None),
    ("boot_id", "int", False, "count", "Boot counter persisted in device preferences", None),
    ("event_id", "str", False, None, "Unique event id: <session_id>-<seq zero-padded to 6>", None),
    ("seq", "int", False, "count", "Sequence number, starts at 1 per session, +1 per event", None),
    ("utc_ms", "int", True, "ms since Unix epoch (UTC)", "Wall-clock time; null when clock unsynchronised", None),
    ("uptime_ms", "int", False, "ms since boot", "Monotonic uptime at event completion", None),
    ("ts_source", "str", False, None, "Source of utc_ms", TS_SOURCES),
    ("clock_sync", "str", False, None, "Clock synchronisation state at event time", CLOCK_STATES),
    ("event_type", "str", False, None, "Event category", EVENT_TYPES),
    ("app", "str", False, None, "Simulated application context", APPS),
    ("prev_screen", "str", True, None, "Screen before the event", None),
    ("screen", "str", True, None, "Screen after the event", None),
    ("action", "str", True, None, "Recorded UI action (snake_case)", None),
    ("touch_x0", "int", True, "px", "Touch-down x (origin top-left, x to the right)", None),
    ("touch_y0", "int", True, "px", "Touch-down y (y downwards)", None),
    ("touch_x1", "int", True, "px", "Touch-up x", None),
    ("touch_y1", "int", True, "px", "Touch-up y", None),
    ("gesture", "str", True, None, "Classified gesture", GESTURES),
    ("duration_ms", "int", True, "ms", "Touch-down to touch-up duration", None),
    ("distance_px", "int", True, "px", "Rounded Euclidean start-end distance", None),
    ("direction_deg", "int", True, "degrees 0-359", "0=right, 90=down, 180=left, 270=up (screen clockwise)", None),
    ("speed_pxps", "int", True, "px/s", "floor(distance_px*1000/max(duration_ms,1))", None),
    ("object_id", "str", True, None, "Synthetic object identifier (message, image, file...)", None),
    ("outcome", "str", True, None, "Action outcome", OUTCOMES),
    ("detail", "str", True, None, "Compact key:value detail (no free text)", None),
    ("prev_hash", "hex64", False, None, "Hash of previous record (genesis hash for seq 1)", None),
    ("hash", "hex64", False, None, "SHA-256 of canonical bytes of this record", None),
]
FIELD_NAMES = [f[0] for f in FIELDS]
FIELD_INDEX = {f[0]: f for f in FIELDS}
HASHED_FIELDS = [n for n in FIELD_NAMES if n != "hash"]
TOUCH_FIELDS = ("touch_x0", "touch_y0", "touch_x1", "touch_y1", "duration_ms", "distance_px", "speed_pxps")


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate_record(rec) -> list[str]:
    """Return a list of human-readable schema violations (empty list = valid)."""
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    errors: list[str] = []
    for name in FIELD_NAMES:
        if name not in rec:
            errors.append(f"missing field '{name}'")
    for key in rec:
        if key not in FIELD_INDEX:
            errors.append(f"unexpected field '{str(key)[:40]}'")
    if errors:
        return errors
    for name, kind, nullable, _unit, _desc, enum in FIELDS:
        v = rec[name]
        if v is None:
            if not nullable:
                errors.append(f"'{name}' must not be null")
            continue
        if kind == "int":
            if not _is_int(v) or not (INT_MIN <= v <= INT_MAX):
                errors.append(f"'{name}' must be an integer")
                continue
        elif kind == "str":
            if not isinstance(v, str) or not STR_RE.match(v):
                errors.append(f"'{name}' has invalid characters or length")
                continue
        elif kind == "hex64":
            if not isinstance(v, str) or not HEX64_RE.match(v):
                errors.append(f"'{name}' must be 64 lowercase hex characters")
                continue
        if enum and v not in enum:
            errors.append(f"'{name}' value '{v}' is not permitted")
    if errors:
        return errors
    # semantic rules
    if rec["seq"] < 1:
        errors.append("'seq' must be >= 1")
    if rec["uptime_ms"] < 0 or rec["boot_id"] < 0:
        errors.append("'uptime_ms' and 'boot_id' must be >= 0")
    if rec["clock_sync"] == "unsynced" and rec["utc_ms"] is not None:
        errors.append("utc_ms must be null when clock_sync is 'unsynced'")
    if rec["clock_sync"] == "synced" and rec["utc_ms"] is None:
        errors.append("utc_ms required when clock_sync is 'synced'")
    if (rec["ts_source"] == "none") != (rec["clock_sync"] == "unsynced"):
        errors.append("ts_source 'none' must coincide with clock_sync 'unsynced'")
    if rec["gesture"] is not None:
        for f in TOUCH_FIELDS:
            if rec[f] is None:
                errors.append(f"'{f}' required when gesture is present")
        for f in ("touch_x0", "touch_y0", "touch_x1", "touch_y1"):
            if rec[f] is not None and not (0 <= rec[f] <= COORD_MAX):
                errors.append(f"'{f}' outside 0..{COORD_MAX}")
        for f in ("duration_ms", "distance_px", "speed_pxps"):
            if rec[f] is not None and rec[f] < 0:
                errors.append(f"'{f}' must be >= 0")
    if rec["direction_deg"] is not None and not (0 <= rec["direction_deg"] <= 359):
        errors.append("'direction_deg' outside 0..359")
    return errors


def schema_description() -> list[dict]:
    return [
        {"name": n, "type": k, "nullable": nl, "unit": u, "description": d,
         "values": list(e) if e else None}
        for n, k, nl, u, d, e in FIELDS
    ]
