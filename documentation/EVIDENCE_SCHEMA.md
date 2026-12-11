# VESTIGE Evidence Schema v1.0 & Cryptographic Specification

## 1. File Format
Append-oriented JSON Lines (`.jsonl`), UTF-8/ASCII, one event object per `\n`-terminated line. One file per logging session (`S0001.jsonl`, etc.).

## 2. Record Fields (30 fields, all keys required)
- **Identity & Ordering**: `schema_version` (`"1.0"`), `device_id`, `firmware_version`, `session_id`, `boot_id` (int), `event_id` (`<session_id>-<seq:06d>`), `seq` (int ≥ 1).
- **Time**: `utc_ms` (int ms since Unix epoch, **nullable** — MUST be `null` when `clock_sync == "unsynced"`), `uptime_ms` (int ms since boot, monotonic), `ts_source` (`ntp` | `host_sync` | `none`), `clock_sync` (`synced` | `unsynced`).
- **Interaction**: `event_type`, `app`, `prev_screen` (nullable), `screen` (nullable), `action` (nullable), `object_id` (nullable), `outcome` (nullable), `detail` (nullable).
- **Touch Kinematics** (nullable unless `gesture` is set; origin top-left `(0,0)`, x right, y down, integer units): `touch_x0`, `touch_y0`, `touch_x1`, `touch_y1` (px), `gesture` (`TAP`, `DOUBLE_TAP`, `LONG_PRESS`, `SWIPE_UP`, `SWIPE_DOWN`, `SWIPE_LEFT`, `SWIPE_RIGHT`, `DRAG`), `duration_ms` (ms), `distance_px` (px), `direction_deg` (0–359°, 0=right, 90=down), `speed_pxps` (px/s).
- **Integrity**: `prev_hash` (64 lowercase hex), `hash` (64 lowercase hex).

## 3. Deterministic Cross-Language Hashing (`VESTIGE-EVT/1`)
To guarantee byte-identical SHA-256 hashes in Python (`hashlib`) and Arduino C++ (`mbedTLS`), hashing is performed on a canonical ASCII byte stream rather than serialized JSON:

```text
VESTIGE-EVT/1\n
schema_version=1.0\n
device_id=...\n
... (all 29 fields in schema order, excluding "hash") ...
prev_hash=<64 lowercase hex>\n
```

Value encoding: `null` -> `~`, integers -> base-10 ASCII without leading zeros, strings -> literal ASCII (restricted by schema regex `^[A-Za-z0-9_.:\-/]{1,96}$`).

**Session Genesis Hash (`prev_hash` for `seq == 1`)**:
```text
SHA-256("VESTIGE-GENESIS/1\n" + device_id + "\n" + session_id + "\n")
```

## 4. Verification States & Security Properties
- `verified`: Internally consistent chain AND matches independently preserved trusted reference (file SHA-256, event count, final hash).
- `consistent`: Internally consistent chain, but no trusted reference was provided.
- `warning`: Internally consistent chain with non-fatal warnings (e.g., incomplete final line from power loss, missing `SESSION_END`, unexplained UTC reversal).
- `ref_failed`: Internally consistent chain, but differs from trusted reference (e.g., attacker edited records and recomputed the entire chain).
- `failed`: Broken hash, broken link, sequence gap/reversal, duplicate, or malformed mid-file record.

**Important**: An unkeyed hash chain alone does not prevent full-log rewriting and does not prove user identity or authorship.
