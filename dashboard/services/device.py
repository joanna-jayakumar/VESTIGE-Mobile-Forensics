"""Device communication: VESTIGE Serial Protocol (VSP/1) over USB serial, hybrid laptop-side
live evidence persistence, reconciliation, and an in-process simulated VSP/1 transport.

VSP/1 (115200 baud, line-oriented ASCII):
    HELLO                  -> {"type":"hello","protocol":"VSP/1",...}
    STATUS                 -> {"type":"status",...}
    LIST                   -> {"type":"list","files":[{"name","size","sha256","active"}]}
    GET <name>             -> {"type":"file","name","size","sha256"}\n <raw bytes> {"type":"end","name"}\n
    TIME <utc_ms>          -> {"type":"time_ack","utc_ms":...}
    SELFTEST               -> {"type":"selftest","passed":...}
    STREAM ON | STREAM OFF -> {"type":"stream_ack","enabled":bool}
    END_SESSION            -> {"type":"session_ended",...}
    NEW_SESSION            -> {"type":"session_started",...}
    (async when STREAM ON) <- {"type":"live_event","persisted":bool,"record":{...}}
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .evidence_io import parse_jsonl, serialize_record
from .integrity import event_hash, sha256_hex, verify_session
from .schema import validate_record

PROTOCOL = "VSP/1"
BAUD = 115200
NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}\.jsonl$")
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_.-]")
MAX_TRANSFER = 64 * 1024 * 1024


class DeviceError(RuntimeError):
    pass


def _safe_segment(val: str, default: str = "UNKNOWN") -> str:
    cleaned = SAFE_ID_RE.sub("_", (val or "").strip()).lstrip(".")[:64]
    return cleaned or default


class SimulatedTransport:
    """In-process stand-in for the handset speaking full Phase C VSP/1. Evidence is synthetic."""

    def __init__(self):
        from .synthetic import generate_live_session
        self.files = dict(generate_live_session(n, 9000 + n) for n in (1, 2))
        self.out = bytearray()
        self.boot_ms = time.monotonic()
        self.utc_offset = None
        self.streaming = False
        self.active_session = "S0002"
        self.active = True
        self.live_queue: deque[dict] = deque()

    def _send(self, obj):
        self.out += (json.dumps(obj, separators=(",", ":")) + "\n").encode("ascii")

    def enqueue_simulated_live(self, rec: dict, persisted: bool = True):
        """Inject a live_event frame for automated testing of hybrid streaming."""
        self.live_queue.append({"type": "live_event", "persisted": persisted, "record": rec})

    def write(self, data: bytes):
        for line in data.decode("ascii", "replace").splitlines():
            parts = line.strip().split(" ", 1)
            cmd = parts[0].upper()
            arg = parts[1].strip() if len(parts) > 1 else ""
            if cmd == "HELLO":
                self._send({
                    "type": "hello", "protocol": PROTOCOL, "device_id": "VSTG-SIM-0001",
                    "firmware_version": "sim-1.0.0", "simulated": True,
                    "uptime_ms": int((time.monotonic() - self.boot_ms) * 1000),
                    "clock_sync": "synced" if self.utc_offset is not None else "unsynced",
                    "storage": "simulated", "storage_mounted": True,
                    "storage_total": 1441792, "storage_used": sum(len(b) for b in self.files.values()),
                    "storage_free": max(0, 1441792 - sum(len(b) for b in self.files.values())),
                    "selftest_passed": True, "screen": [240, 320],
                })
            elif cmd == "STATUS":
                used = sum(len(b) for b in self.files.values())
                self._send({
                    "type": "status", "session_id": self.active_session, "active": self.active,
                    "seq": len(self.files.get(f"{self.active_session}.jsonl", b"").splitlines()),
                    "boot_id": 42, "clock_sync": "synced" if self.utc_offset is not None else "unsynced",
                    "storage": "simulated", "storage_mounted": True, "storage_health": "ok",
                    "storage_total": 1441792, "storage_used": used, "storage_free": max(0, 1441792 - used),
                    "queued": 0, "dropped": 0, "write_errors": 0, "last_error": "",
                    "streaming": self.streaming, "selftest_passed": True,
                })
            elif cmd == "LIST":
                self._send({"type": "list", "files": [
                    {"name": n, "size": len(b), "sha256": sha256_hex(b),
                     "active": self.active and n == f"{self.active_session}.jsonl"}
                    for n, b in sorted(self.files.items())
                ]})
            elif cmd == "GET" and arg in self.files:
                b = self.files[arg]
                self._send({"type": "file", "name": arg, "size": len(b), "sha256": sha256_hex(b)})
                self.out += b
                self._send({"type": "end", "name": arg})
            elif cmd == "TIME" and arg.isdigit():
                self.utc_offset = int(arg)
                self._send({"type": "time_ack", "utc_ms": int(arg)})
            elif cmd == "SELFTEST":
                self._send({"type": "selftest", "passed": True, "genesis_ok": True,
                            "vectors_passed": 5, "vectors_total": 5, "final_chain_ok": True})
            elif cmd == "STREAM" and arg.upper() in ("ON", "OFF"):
                self.streaming = (arg.upper() == "ON")
                self._send({"type": "stream_ack", "enabled": self.streaming})
            elif cmd == "END_SESSION":
                if not self.active:
                    self._send({"type": "error", "message": "no_active_session"})
                else:
                    self.active = False
                    self._send({"type": "session_ended", "session_id": self.active_session,
                                "seq": len(self.files.get(f"{self.active_session}.jsonl", b"").splitlines()),
                                "final_hash": sha256_hex(self.files.get(f"{self.active_session}.jsonl", b""))})
            elif cmd == "NEW_SESSION":
                if self.active:
                    self._send({"type": "error", "message": "session_already_active"})
                else:
                    self.active = True
                    self._send({"type": "session_started", "session_id": self.active_session})
            else:
                self._send({"type": "error", "message": "unknown_command"})

    def readline(self) -> bytes:
        i = self.out.find(b"\n")
        if i >= 0:
            line, self.out = bytes(self.out[:i + 1]), self.out[i + 1:]
            return line
        if self.streaming and self.live_queue:
            obj = self.live_queue.popleft()
            return (json.dumps(obj, separators=(",", ":")) + "\n").encode("ascii")
        return b""

    def read(self, n: int) -> bytes:
        b, self.out = bytes(self.out[:n]), self.out[n:]
        return b

    def has_waiting(self) -> bool:
        return len(self.out) > 0 or (self.streaming and len(self.live_queue) > 0)

    def close(self):
        self.streaming = False


class SerialTransport:
    def __init__(self, port: str, timeout: float = 2.0):
        try:
            import serial  # pyserial
        except ImportError as exc:
            raise DeviceError("PySerial is not installed") from exc
        try:
            self.s = serial.Serial(port, BAUD, timeout=timeout)
        except Exception as exc:
            msg = str(exc)
            if "PermissionError" in msg or "Access is denied" in msg or "in use" in msg.lower():
                raise DeviceError(
                    f"{port} is currently busy (Access denied). Close Arduino Serial Monitor "
                    f"or any other application using {port} and try again."
                ) from None
            raise DeviceError(f"Cannot open {port}: {msg}") from None
        # Brief settle after CH343 open; clear any boot noise
        time.sleep(0.25)
        self.s.reset_input_buffer()

    def write(self, data: bytes):
        self.s.write(data)
        self.s.flush()

    def readline(self) -> bytes:
        return self.s.readline()

    def read(self, n: int) -> bytes:
        buf = bytearray()
        deadline = time.monotonic() + max(5.0, n / 4000.0)
        while len(buf) < n and time.monotonic() < deadline:
            chunk = self.s.read(n - len(buf))
            if chunk:
                buf += chunk
        return bytes(buf)

    def has_waiting(self) -> bool:
        try:
            return bool(self.s.in_waiting)
        except Exception:
            return False

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass


def list_ports() -> dict:
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        return {"ports": [], "error": "PySerial is not installed"}
    try:
        return {"ports": [{"device": p.device, "description": p.description, "hwid": p.hwid}
                          for p in lp.comports()], "error": None}
    except Exception as exc:
        return {"ports": [], "error": str(exc)}


class LiveStreamStore:
    """Persists live-streamed hardware records separately from formal acquired originals."""

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[tuple[str, str], dict] = {}
        self.events: deque[dict] = deque(maxlen=250)

    def reset_view(self):
        self.events.clear()
        self.sessions.clear()

    def stream_path(self, device_id: str, session_id: str) -> Path:
        dev_dir = self.base_dir / _safe_segment(device_id, "DEVICE")
        dev_dir.mkdir(parents=True, exist_ok=True)
        return dev_dir / f"{_safe_segment(session_id, 'S0000')}.LIVE.jsonl"

    def ingest(self, record: dict, device_persisted: bool) -> dict:
        errs = validate_record(record)
        schema_ok = len(errs) == 0
        dev_id = str(record.get("device_id") or "UNKNOWN")
        sid = str(record.get("session_id") or "S0000")
        seq = record.get("seq")
        st = self.sessions.setdefault((dev_id, sid), {
            "seen_seqs": set(), "last_seq": 0, "last_hash": None,
            "missing_seqs": [], "duplicate_seqs": [], "persisted_count": 0,
            "path": str(self.stream_path(dev_id, sid)),
        })

        hash_ok = False
        chain_ok = True
        if schema_ok:
            hash_ok = (event_hash(record) == record["hash"])
            if st["last_hash"] is not None and record["prev_hash"] != st["last_hash"]:
                chain_ok = False

        duplicate = False
        missing_before: list[int] = []
        if isinstance(seq, int):
            if seq in st["seen_seqs"]:
                duplicate = True
                st["duplicate_seqs"].append(seq)
            else:
                if st["last_seq"] > 0 and seq > st["last_seq"] + 1:
                    missing_before = list(range(st["last_seq"] + 1, seq))
                    st["missing_seqs"].extend(missing_before)
                st["seen_seqs"].add(seq)
                if seq > st["last_seq"]:
                    st["last_seq"] = seq

        laptop_persisted = False
        persist_error = None
        if schema_ok and not duplicate:
            try:
                p = self.stream_path(dev_id, sid)
                line = serialize_record(record).encode("ascii")
                with open(p, "ab") as fh:
                    fh.write(line)
                    fh.flush()
                    os.fsync(fh.fileno())
                laptop_persisted = True
                st["persisted_count"] += 1
                st["last_hash"] = record["hash"]
            except OSError as exc:
                persist_error = str(exc)

        entry = {
            "received_utc": datetime.now(timezone.utc).strftime("%H:%M:%S"),
            "device_persisted": bool(device_persisted),
            "laptop_persisted": laptop_persisted,
            "persist_error": persist_error,
            "schema_ok": schema_ok,
            "schema_errors": errs,
            "hash_ok": hash_ok,
            "chain_ok": chain_ok,
            "duplicate": duplicate,
            "missing_before": missing_before,
            "record": record,
        }
        self.events.append(entry)
        return entry


class DeviceManager:
    """Single coordinated owner of the USB serial connection (live monitoring + acquisition)."""

    def __init__(self, live_dir: Path | None = None):
        self.lock = threading.Lock()
        self.transport = None
        self.mode = "disconnected"
        self.port = None
        self.info = None
        self.dev_status = None
        self.selftest = None
        self.files = []
        self.streaming = False
        self.log = deque(maxlen=300)
        self.last_error = None
        self.last_reconciliation = None
        self._stop_evt = threading.Event()
        self._reader_thread: threading.Thread | None = None
        default_dir = live_dir or (Path(__file__).resolve().parents[2] / "evidence" / "live_streams")
        self.live_store = LiveStreamStore(default_dir)

    def _log(self, direction, text):
        self.log.append({"ts": datetime.now(timezone.utc).strftime("%H:%M:%S"), "dir": direction,
                         "text": text[:300]})

    def status(self) -> dict:
        sessions_summary = []
        for (did, sid), st in self.live_store.sessions.items():
            sessions_summary.append({
                "device_id": did, "session_id": sid, "persisted_count": st["persisted_count"],
                "last_seq": st["last_seq"], "missing_seqs": st["missing_seqs"][:50],
                "duplicate_seqs": st["duplicate_seqs"][:50], "path": st["path"],
            })
        return {
            "mode": self.mode, "port": self.port, "info": self.info,
            "dev_status": self.dev_status, "selftest": self.selftest,
            "files": self.files, "streaming": self.streaming,
            "live_events": list(self.live_store.events)[-100:],
            "live_sessions": sessions_summary,
            "last_reconciliation": self.last_reconciliation,
            "last_error": self.last_error, "log": list(self.log),
            "simulated": self.mode == "simulated",
        }

    def _ingest_live_frame(self, msg: dict):
        rec = msg.get("record")
        if not isinstance(rec, dict):
            return
        entry = self.live_store.ingest(rec, bool(msg.get("persisted", False)))
        eid = rec.get("event_id", "?")
        status_txt = "OK" if (entry["hash_ok"] and entry["laptop_persisted"]) else (
            "DUP" if entry["duplicate"] else "WARN"
        )
        self._log("L", f"{eid} {rec.get('event_type')} [{rec.get('app')}] ({status_txt})")

    def _reader_loop(self):
        while not self._stop_evt.is_set():
            got_line = False
            with self.lock:
                if not self.transport or not self.streaming:
                    break
                try:
                    if self.transport.has_waiting():
                        raw = self.transport.readline()
                        if raw:
                            got_line = True
                            try:
                                msg = json.loads(raw.decode("ascii", "replace"))
                                if msg.get("type") == "live_event":
                                    self._ingest_live_frame(msg)
                            except ValueError:
                                pass
                except Exception as exc:
                    self.last_error = f"Serial connection interrupted: {exc}"
                    self._log("!", self.last_error)
                    self.streaming = False
                    break
            if not got_line:
                time.sleep(0.05)

    def _start_reader_nolock(self):
        self._stop_evt.clear()
        if self._reader_thread and self._reader_thread.is_alive():
            return
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

    def _stop_reader(self):
        self._stop_evt.set()
        t = self._reader_thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=0.5)
        self._reader_thread = None

    def _cmd_nolock(self, line: str, expected_types: tuple[str, ...] | None = None) -> dict:
        self._log(">", line)
        try:
            self.transport.write((line + "\n").encode("ascii"))
        except Exception as exc:
            raise DeviceError(f"Serial write failed (device disconnected?): {exc}") from None

        # Drain any in-flight live_event frames cleanly until the actual command reply arrives
        for _ in range(32):
            try:
                raw = self.transport.readline()
            except Exception as exc:
                raise DeviceError(f"Serial read failed: {exc}") from None
            if not raw:
                raise DeviceError("No response from device (timeout). Check COM port and baud rate (115200).")
            text = raw.decode("ascii", "replace").strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except ValueError:
                raise DeviceError(f"Device sent malformed response: {text[:80]}") from None
            mtype = msg.get("type")
            if mtype == "live_event":
                self._ingest_live_frame(msg)
                continue
            self._log("<", text[:220])
            if mtype == "error":
                raise DeviceError(f"Device error: {msg.get('message')}")
            if expected_types and mtype not in expected_types:
                continue
            return msg
        raise DeviceError("Did not receive command response while draining live stream.")

    def connect(self, port: str | None, simulated: bool = False):
        self._stop_reader()
        with self.lock:
            self.disconnect_nolock()
            try:
                self.transport = SimulatedTransport() if simulated else SerialTransport(port)
                self.mode, self.port = ("simulated", "SIMULATED") if simulated else ("serial", port)
                hello = self._cmd_nolock("HELLO", ("hello",))
                if hello.get("protocol") != PROTOCOL:
                    raise DeviceError("Device does not speak VSP/1 (VESTIGE firmware not detected).")
                self.info = hello
                try:
                    self.dev_status = self._cmd_nolock("STATUS", ("status",))
                except DeviceError:
                    self.dev_status = None
                self.files = self._cmd_nolock("LIST", ("list",)).get("files", [])
                self.last_error = None
            except DeviceError as exc:
                self.last_error = str(exc)
                self._log("!", str(exc))
                self.disconnect_nolock(keep_error=True)
                raise

    def disconnect_nolock(self, keep_error=False):
        self.streaming = False
        if self.transport:
            self.transport.close()
        self.transport, self.mode, self.port = None, "disconnected", None
        self.info, self.dev_status, self.selftest, self.files = None, None, None, []
        if not keep_error:
            self.last_error = None

    def disconnect(self):
        self._stop_reader()
        with self.lock:
            self.disconnect_nolock()

    def refresh(self) -> dict:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            self.info = self._cmd_nolock("HELLO", ("hello",))
            try:
                self.dev_status = self._cmd_nolock("STATUS", ("status",))
            except DeviceError:
                pass
            self.files = self._cmd_nolock("LIST", ("list",)).get("files", [])
        return self.status()

    def run_selftest(self) -> dict:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            self.selftest = self._cmd_nolock("SELFTEST", ("selftest",))
            return self.selftest

    def sync_time(self) -> dict:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            now = int(datetime.now(timezone.utc).timestamp() * 1000)
            ack = self._cmd_nolock(f"TIME {now}", ("time_ack",))
            try:
                self.dev_status = self._cmd_nolock("STATUS", ("status",))
                self.info = self._cmd_nolock("HELLO", ("hello",))
            except DeviceError:
                pass
            return ack

    def set_streaming(self, enabled: bool) -> dict:
        if not enabled:
            self._stop_reader()
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            ack = self._cmd_nolock("STREAM ON" if enabled else "STREAM OFF", ("stream_ack",))
            self.streaming = bool(ack.get("enabled", enabled))
            if self.streaming:
                self._start_reader_nolock()
            return ack

    def end_session(self) -> dict:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            res = self._cmd_nolock("END_SESSION", ("session_ended",))
            self.dev_status = self._cmd_nolock("STATUS", ("status",))
            self.files = self._cmd_nolock("LIST", ("list",)).get("files", [])
            return res

    def new_session(self) -> dict:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            res = self._cmd_nolock("NEW_SESSION", ("session_started",))
            self.dev_status = self._cmd_nolock("STATUS", ("status",))
            self.files = self._cmd_nolock("LIST", ("list",)).get("files", [])
            return res

    def fetch(self, names: list[str]) -> list[tuple[str, bytes, str]]:
        with self.lock:
            if not self.transport:
                raise DeviceError("No device connected.")
            out = []
            for name in names:
                if not NAME_RE.match(name or ""):
                    raise DeviceError("Invalid file name requested.")
                head = self._cmd_nolock(f"GET {name}", ("file",))
                size = head.get("size")
                if head.get("type") != "file" or not isinstance(size, int) or not 0 <= size <= MAX_TRANSFER:
                    raise DeviceError("Unexpected transfer header.")
                data = self.transport.read(size)
                tail = self.transport.readline()
                got = sha256_hex(data)
                if len(data) != size:
                    raise DeviceError(f"{name}: transfer incomplete ({len(data)} of {size} bytes)")
                if got != head.get("sha256"):
                    raise DeviceError(f"{name}: transfer hash mismatch (device {head.get('sha256')}, received {got})")
                self._log("<", f"{name}: {size} bytes received, SHA-256 verified")
                if tail:
                    self._log("<", tail.decode("ascii", "replace").strip()[:120])
                out.append((name, data, got))
            return out

    def reconcile(self, filename: str) -> dict:
        """Compare device-side LittleFS session file against laptop-side live-streamed copy."""
        fetched = self.fetch([filename])
        _name, dev_bytes, dev_sha = fetched[0]
        dev_parsed = parse_jsonl(dev_bytes)
        dev_ver = verify_session(dev_parsed["lines"], dev_sha, None)
        dev_recs = [ln.record for ln in dev_parsed["lines"] if ln.ok]
        dev_seqs = [r["seq"] for r in dev_recs]
        dev_id = (dev_recs[0]["device_id"] if dev_recs else (self.info or {}).get("device_id", "UNKNOWN"))
        sid = (dev_recs[0]["session_id"] if dev_recs else filename.rsplit(".", 1)[0])

        laptop_path = self.live_store.stream_path(dev_id, sid)
        res = {
            "filename": filename, "device_id": dev_id, "session_id": sid,
            "reconciled_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "device": {
                "sha256": dev_sha, "size_bytes": len(dev_bytes),
                "event_count": len(dev_recs), "chain_state": dev_ver["state"],
                "chain_consistent": dev_ver["internal"]["consistent"],
            },
            "laptop": {"present": False, "path": str(laptop_path)},
            "exact_hash_match": False,
            "missing_on_laptop": [],
            "extra_on_laptop": [],
            "duplicates_on_laptop": [],
            "status": "NO_LAPTOP_LIVE_COPY",
            "note": (
                "No laptop live-stream copy exists for this session; acquire directly from device storage. "
                "A matching SHA-256 confirms byte identity, not user identity or authorship."
            ),
        }

        if laptop_path.is_file():
            lap_bytes = laptop_path.read_bytes()
            lap_sha = sha256_hex(lap_bytes)
            lap_parsed = parse_jsonl(lap_bytes)
            lap_ver = verify_session(lap_parsed["lines"], lap_sha, None)
            lap_recs = [ln.record for ln in lap_parsed["lines"] if ln.ok]
            lap_seqs = [r["seq"] for r in lap_recs]
            seen = set()
            dups = []
            for s in lap_seqs:
                if s in seen:
                    dups.append(s)
                seen.add(s)
            missing = sorted(set(dev_seqs) - set(lap_seqs))
            extra = sorted(set(lap_seqs) - set(dev_seqs))
            exact = (dev_sha == lap_sha)

            res["laptop"] = {
                "present": True, "path": str(laptop_path),
                "sha256": lap_sha, "size_bytes": len(lap_bytes),
                "event_count": len(lap_recs), "chain_state": lap_ver["state"],
                "chain_consistent": lap_ver["internal"]["consistent"],
            }
            res["exact_hash_match"] = exact
            res["missing_on_laptop"] = missing
            res["extra_on_laptop"] = extra
            res["duplicates_on_laptop"] = dups

            if exact and dev_ver["internal"]["consistent"]:
                res["status"] = "COMPLETE_MATCH"
                res["note"] = (
                    "Laptop live-stream copy matches device storage byte-for-byte (SHA-256 identical) "
                    "and hash chain is internally consistent. Matching hashes establish matching bytes, "
                    "not user identity or authorship."
                )
            elif missing and not extra:
                res["status"] = "MISSING_RECORDS_RECOVERABLE"
                res["note"] = (
                    f"Laptop live copy missed {len(missing)} record(s) (seqs: {missing[:10]}). "
                    "Formal logical acquisition from the ESP32 LittleFS file recovers the complete session."
                )
            else:
                res["status"] = "MISMATCH_OR_INCOMPLETE"
                res["note"] = (
                    "Laptop live copy differs from device storage. Acquire the authoritative session file "
                    "from device storage and verify cryptographic integrity."
                )

        self.last_reconciliation = res
        return res
