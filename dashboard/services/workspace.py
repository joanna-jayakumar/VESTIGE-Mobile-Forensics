"""Evidence acquisition, preservation and examination bundle assembly."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
from pathlib import Path

from . import analysis
from .casedb import CASE_ID_RE, EVIDENCE_ID_RE, CaseDB, now_utc
from .evidence_io import MAX_FILE_BYTES, parse_jsonl
from .integrity import STATE_LABELS, overall_state, sha256_file, sha256_hex, verify_session

MAX_REFERENCE_BYTES = 1024 * 1024
MAX_FILES_PER_ACQUISITION = 32
SAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")

CODE_LABELS = {
    "HASH_MISMATCH": "Hash mismatch", "CHAIN_BREAK": "Chain break", "SEQ_GAP": "Sequence gap",
    "SEQ_REVERSAL": "Out of order", "DUPLICATE": "Duplicate", "GENESIS_MISMATCH": "Genesis mismatch",
    "UPTIME_REVERSAL": "Uptime reversal", "SEQ_START": "Bad first seq", "SESSION_MISMATCH": "Foreign session",
}


class AcquisitionError(ValueError):
    pass


def sanitize_filename(name: str, default: str = "evidence.jsonl") -> str:
    base = (name or "").replace("\\", "/").split("/")[-1]
    base = SAFE_CHARS.sub("_", base).lstrip(".")[:96]
    return base or default


def _validate_reference(data: bytes) -> dict:
    if len(data) > MAX_REFERENCE_BYTES:
        raise AcquisitionError("reference manifest too large")
    try:
        man = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AcquisitionError(f"reference manifest is not valid JSON: {exc}") from None
    if not isinstance(man, dict) or man.get("manifest_type") != "vestige.trusted_reference" \
            or not isinstance(man.get("sessions"), list):
        raise AcquisitionError("reference manifest has an unsupported structure")
    for s in man["sessions"]:
        if not isinstance(s, dict) or not all(k in s for k in ("session_id", "sha256", "event_count", "final_hash")):
            raise AcquisitionError("reference manifest session entry is incomplete")
        if not re.fullmatch(r"[0-9a-f]{64}", str(s["sha256"])) or not isinstance(s["event_count"], int):
            raise AcquisitionError("reference manifest contains invalid hash or count")
    return man


def _make_readonly(p: Path):
    os.chmod(p, stat.S_IREAD)


class Workspace:
    def __init__(self, root: Path, evidence_dir: Path, reports_dir: Path, sample_dir: Path, db_path: Path):
        self.root = Path(root)
        self.evidence_dir = Path(evidence_dir)
        self.reports_dir = Path(reports_dir)
        self.sample_dir = Path(sample_dir)
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.db = CaseDB(db_path)
        self._cache: dict = {}

    # ---------------------------------------------------------------- paths
    def evidence_root(self, case_id, eid) -> Path:
        if not CASE_ID_RE.match(case_id or "") or not EVIDENCE_ID_RE.match(eid or ""):
            raise AcquisitionError("invalid case or evidence identifier")
        p = (self.evidence_dir / case_id / eid).resolve()
        if self.evidence_dir.resolve() not in p.parents:
            raise AcquisitionError("path outside evidence store")
        return p

    def resolve_stored(self, rel: str) -> Path:
        p = (self.evidence_dir / rel).resolve()
        if self.evidence_dir.resolve() not in p.parents:
            raise AcquisitionError("stored path escapes evidence store")
        return p

    # ---------------------------------------------------------- acquisition
    def acquire(self, case_id: str, files: list[tuple[str, bytes]], reference: bytes | None = None, *,
                operator: str, source: str, method: str, source_type: str = "import",
                synthetic: bool = False, scenario_id: str | None = None, label: str | None = None,
                reference_source: str = "imported") -> str:
        case = self.db.get_case(case_id)
        if not case:
            raise AcquisitionError("case not found")
        if not files:
            raise AcquisitionError("no evidence files supplied")
        if len(files) > MAX_FILES_PER_ACQUISITION:
            raise AcquisitionError("too many files in one acquisition")
        names = set()
        clean = []
        for name, data in files:
            fn = sanitize_filename(name)
            if not fn.lower().endswith(".jsonl"):
                raise AcquisitionError(f"'{fn}' is not a .jsonl evidence file")
            if len(data) > MAX_FILE_BYTES:
                raise AcquisitionError(f"'{fn}' exceeds the maximum evidence size")
            if fn in names:
                raise AcquisitionError(f"duplicate file name '{fn}'")
            names.add(fn)
            clean.append((name, fn, data))
        man = _validate_reference(reference) if reference else None

        eid = self.db.next_evidence_id(case_id)
        root = self.evidence_root(case_id, eid)
        orig_dir, work_dir = root / "original", root / "working"
        orig_dir.mkdir(parents=True, exist_ok=False)
        work_dir.mkdir(parents=True)
        (root / "lab").mkdir()
        operator = operator or case["investigator"]
        rel = lambda p: str(p.relative_to(self.evidence_dir.resolve())).replace("\\", "/")
        records = []
        for orig_name, fn, data in clean:
            digest = sha256_hex(data)
            op = orig_dir / fn
            with open(op, "xb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            _make_readonly(op)
            if sha256_file(op) != digest:
                raise AcquisitionError(f"post-write hash verification failed for {fn}")
            wp = work_dir / fn
            shutil.copyfile(op, wp)
            os.chmod(wp, stat.S_IREAD | stat.S_IWRITE)
            wdigest = sha256_file(wp)
            if wdigest != digest:
                raise AcquisitionError(f"working copy hash differs for {fn}")
            records.append(dict(case_id=case_id, evidence_id=eid, filename=fn, original_name=orig_name[:200],
                                size_bytes=len(data), sha256_original=digest, sha256_working=wdigest,
                                original_path=rel(op), working_path=rel(wp)))
        ref_sha = None
        if reference:
            (root / "reference").mkdir()
            rp = root / "reference" / "reference_manifest.json"
            rp.write_bytes(reference)
            _make_readonly(rp)
            ref_sha = sha256_hex(reference)
        self.db.add_evidence(id=eid, case_id=case_id, label=label or f"Evidence {eid}", source_type=source_type,
                             synthetic=synthetic, scenario_id=scenario_id, acquired_utc=now_utc(),
                             operator=operator, method=method, source_description=source,
                             original_dir=rel(orig_dir), working_dir=rel(work_dir),
                             reference_json=json.dumps(man) if man else None, reference_sha256=ref_sha,
                             reference_source=reference_source if man else None)
        for r in records:
            self.db.add_file(**r)
            self.db.log(case_id, eid, operator, "EVIDENCE_ACQUIRED",
                        f"{method}: {r['filename']} ({r['size_bytes']} bytes) from {source}; original preserved read-only",
                        r["sha256_original"])
            self.db.log(case_id, eid, operator, "WORKING_COPY_CREATED",
                        f"Working copy of {r['filename']} created and hash-verified", r["sha256_working"])
        if reference:
            self.db.log(case_id, eid, operator, "REFERENCE_PRESERVED",
                        f"Trusted reference manifest stored separately ({reference_source})", ref_sha)
        return eid

    def import_sample(self, case_id: str, scenario_id: str, operator: str) -> str:
        if not re.fullmatch(r"s\d{2}_[a-z_]+", scenario_id or ""):
            raise AcquisitionError("invalid scenario identifier")
        base = (self.sample_dir / scenario_id).resolve()
        if self.sample_dir.resolve() not in base.parents or not base.is_dir():
            raise AcquisitionError("scenario not found")
        scen = json.loads((base / "scenario.json").read_text("utf-8"))
        files = [(p.name, p.read_bytes()) for p in sorted((base / "evidence").glob("*.jsonl"))]
        ref_path = base / "reference" / "reference_manifest.json"
        ref = ref_path.read_bytes() if ref_path.exists() else None
        return self.acquire(case_id, files, ref, operator=operator,
                            source=f"sample_data/{scenario_id} (synthetic generator, seed {scen.get('seed')})",
                            method="Synthetic dataset import (no hardware)", source_type="synthetic",
                            synthetic=True, scenario_id=scenario_id,
                            label=f"Synthetic - {scen['title']}", reference_source="synthetic_sealed")

    def scenarios(self) -> list[dict]:
        out = []
        if self.sample_dir.is_dir():
            for d in sorted(self.sample_dir.iterdir()):
                f = d / "scenario.json"
                if f.is_file():
                    out.append(json.loads(f.read_text("utf-8")))
        return out

    def ground_truth(self, scenario_id: str) -> dict | None:
        if not re.fullmatch(r"s\d{2}_[a-z_]+", scenario_id or ""):
            return None
        p = self.sample_dir / scenario_id / "ground_truth" / "ground_truth.json"
        return json.loads(p.read_text("utf-8")) if p.is_file() else None

    # ------------------------------------------------------------- analysis
    def bundle(self, case_id: str, eid: str) -> dict:
        ev = self.db.get_evidence(case_id, eid)
        if not ev:
            raise AcquisitionError("evidence not found")
        files = self.db.list_files(case_id, eid)
        stamp = tuple((f["working_path"], self.resolve_stored(f["working_path"]).stat().st_mtime_ns)
                      for f in files)
        ck = (case_id, eid)
        if ck in self._cache and self._cache[ck][0] == stamp:
            return self._cache[ck][1]
        ref = json.loads(ev["reference_json"]) if ev["reference_json"] else None
        ref_by_sid = {s["session_id"]: s for s in ref["sessions"]} if ref else {}
        ref_by_file = {s.get("filename"): s for s in ref["sessions"]} if ref else {}
        sessions, events, file_info = [], [], []
        for f in files:
            wp = self.resolve_stored(f["working_path"])
            data = wp.read_bytes()
            digest = sha256_hex(data)
            parsed = parse_jsonl(data)
            good = [ln for ln in parsed["lines"] if ln.ok]
            sid = good[0].record["session_id"] if good else f.get("filename").rsplit(".", 1)[0]
            refe = ref_by_sid.get(sid) or ref_by_file.get(f["filename"])
            ver = verify_session(parsed["lines"], digest, refe)
            ver["filename"] = f["filename"]
            if digest != f["sha256_original"]:
                ver["findings"].insert(0, {"code": "WORKING_COPY_ALTERED", "severity": "failure",
                                           "line_no": None, "seq": None, "event_id": None,
                                           "message": "Working copy hash differs from the acquisition hash of the original"})
                ver["state"], ver["label"] = "failed", STATE_LABELS["failed"]
            file_info.append({"filename": f["filename"], "size_bytes": f["size_bytes"],
                              "sha256_original": f["sha256_original"], "sha256_working_now": digest,
                              "working_matches_original": digest == f["sha256_original"],
                              "session_id": sid, "reference_present": refe is not None})
            sess_events = []
            for ln in good:
                r = dict(ln.record)
                codes = ver["line_codes"].get(ln.line_no, [])
                if codes:
                    st, lab = "failed", CODE_LABELS.get(codes[0], codes[0]) + (f" +{len(codes) - 1}" if len(codes) > 1 else "")
                elif ver["state"] == "verified":
                    st, lab = "verified", "Verified"
                elif ver["state"] in ("failed", "ref_failed"):
                    st, lab = "ref_failed", "Consistent; session fails"
                else:
                    st, lab = "consistent", "Chain consistent"
                r.update(key=f"{sid}:{ln.line_no}", line_no=ln.line_no, file=f["filename"],
                         integrity={"state": st, "label": lab, "codes": codes})
                sess_events.append(r)
            del ver["line_codes"]
            meta = analysis.session_meta(sid, [e for e in sess_events], ver, f["filename"])
            meta["malformed_lines"] = len(ver["malformed"])
            sessions.append({"meta": meta, "verification": ver, "events": sess_events})
            events.extend(sess_events)
        for i, e in enumerate(events):
            e["idx"] = i
        states = [s["verification"]["state"] for s in sessions]
        ov = overall_state(states)
        deleted_items = analysis.deleted_activity(events)
        result = {
            "evidence": {k: ev[k] for k in ("id", "case_id", "label", "source_type", "synthetic", "scenario_id",
                                             "acquired_utc", "operator", "method", "source_description",
                                             "reference_sha256", "reference_source")},
            "files": file_info,
            "reference": {"present": ref is not None, "source": ev["reference_source"],
                          "sha256": ev["reference_sha256"],
                          "created_by": ref.get("created_by") if ref else None,
                          "sessions": len(ref["sessions"]) if ref else 0},
            "sessions": [s["meta"] for s in sessions],
            "verification": {"overall_state": ov, "overall_label": STATE_LABELS.get(ov, "No evidence"),
                             "sessions": [s["verification"] for s in sessions]},
            "events": events,
            "deleted": deleted_items,
            "deletion_stats": analysis.deletion_counts(deleted_items),
            "_sessions_raw": [{"session_id": s["meta"]["session_id"], "events": s["events"],
                               "verification": s["verification"]} for s in sessions],
        }
        self._cache[ck] = (stamp, result)
        return result

    def anomalies(self, case_id, eid, thresholds=None):
        b = self.bundle(case_id, eid)
        return analysis.anomalies(b["_sessions_raw"], thresholds)

    def original_bytes(self, case_id, eid, filename) -> bytes:
        for f in self.db.list_files(case_id, eid):
            if f["filename"] == filename:
                return self.resolve_stored(f["original_path"]).read_bytes()
        raise AcquisitionError("file not found in evidence item")

    def reference_entry(self, case_id, eid, session_id):
        ev = self.db.get_evidence(case_id, eid)
        if not ev or not ev["reference_json"]:
            return None
        for s in json.loads(ev["reference_json"])["sessions"]:
            if s["session_id"] == session_id:
                return s
        return None
