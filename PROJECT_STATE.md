# VESTIGE — Project State

**Last updated:** 2026-12-10
**Version:** `1.0.0`
**Current status:** Physical hardware integration and end-to-end experimental validation **complete**; PDF reporting and documentation stabilized for final academic submission and GitHub release.

## 1. Completed Functionality (v1.0.0)

### Physical Hardware Integration & End-to-End Experimental Validation
- **Physical Handset (`VSTG-ESP32S3-01`, `fw-1.0.0-esp32s3`)**: YD-ESP32-S3 (N16R8) wired over shared SPI to 2.8" `ILI9341` TFT (`240×320`) and `HR2046`/`XPT2046` resistive touchscreen, persisting append-only `VESTIGE-EVT/1` SHA-256 hash-chained JSONL sessions to internal **LittleFS** (`LittleFS.begin(false)`, ~1.44 MB allocated partition, 32 KB safety reserve; microSD deferred with `IStorageAdapter` retained).
- **Observed Validation Run (`VST-2026-002` / `EV-001` / `S0005.jsonl`)**:
  - `VSP/1` USB serial logical acquisition via `COM5`: `45,848` bytes, `64` records (`64/64` synchronized UTC timestamps, `64/64` valid hashes, `64/64` valid chain links), `40` touch interactions (`25` taps, `6` swipe up, `4` long press, `3` swipe left, `1` swipe right, `1` drag) across `6` distinct apps, `2` confirmed simulated object deletions (`MSG-0102`, `IMG-02`), `0` cancelled deletion attempts, `1` informational rule-based indicator (`A001` unusual application switching during controlled testing).
  - Original acquisition SHA-256: `a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3` (matches working copy and secondary live-stream copy `S0005.LIVE.jsonl`; hybrid reconciliation status `COMPLETE_MATCH`).
  - Controlled tampering test (`S0005.LAB.jsonl`): deleting `seq 9` (`OBJECT_DELETE`, `MSG-0102`) reduced records from `64` to `63` and triggered `CHAIN_BREAK` and `SEQ_GAP`, while the preserved original retained its SHA-256 and internal consistency.
  - Full details recorded in `documentation/EXPERIMENTAL_VALIDATION.md`.

### Dual-Mode Offline Forensic Platform
- **Landing Page (`/`, `landing.html`)**: Parchment & Burgundy entry page with headline *"Every interaction leaves a trace."*, controlled-simulator scope note, and side-by-side entry into **Explore Mode** and **Investigator Mode**.
- **Explore Mode (`/explore`, `explore.html`, `explore.js`, `dashboard/services/explore.py`)**: Isolated per-session virtual 240×320 handset (`VSTG-EXPLORE-VIRTUAL`) with plain-language live forensic feed and 5 guided experiences (`A`–`E`) backed by real Schema v1.0 SHA-256 hashing and verification.
- **Investigator Mode (`/investigator`, `index.html`, `app.js`)**: Evidence-first forensic workstation with SQLite case management, read-only original preservation, `VSP/1` serial acquisition & live monitor, hybrid reconciliation, timeline reconstruction, interaction replay, 240×320 touch heatmaps, deleted-activity reconstruction, integrity verification, Tampering Laboratory, educational chain of custody, and **evidence-source-aware ReportLab PDF reports** (`dashboard/services/reporting.py`, distinguishing physical ESP32-S3 LittleFS acquisitions from synthetic demonstration datasets dynamically without hardcoded experimental counts).
- **Built-In About VESTIGE (`/about`, `about.html`)**: Documents implemented architecture, LittleFS + hybrid storage (microSD deferred), logical acquisition, cryptographic verification, and forensic limitations.

### Preserved Local Evidence & Cases (Excluded from Public Git)
- Case `VST-2026-001` (*"Suspected Deletion of Mobile Evidence"*, synthetic `EV-001` / `S0001.jsonl`) preserved intact.
- Case `VST-2026-002` (*"VST-2026-002"*, physical `EV-001` / `S0005.jsonl`, SHA-256 `a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3`), live-stream archives (`evidence/live_streams/VSTG-ESP32S3-01/`), custody records, and previously generated reports preserved intact.

## 2. Automated Verification Summary
- `.venv\Scripts\python.exe -m pytest -v`: **32 passed, 1 skipped, 0 failed**:
  - 13 core forensic tests (`tests/test_forensic_core.py`)
  - 3 workstation API integration tests (`tests/test_workstation_api.py`)
  - 6 QA & evidence-source-aware PDF reporting regression tests (`tests/test_phase_b2_qa.py`)
  - 3 Phase B firmware Python tests + 1 skipped host C++ compiler test (`tests/test_phase_b_firmware.py`)
  - 3 Phase C hybrid storage & `VSP/1` tests (`tests/test_phase_c_hybrid.py`)
  - 4 Phase D dual-mode, isolation, virtual logging, real tamper verification & CSRF tests (`tests/test_phase_d_dual_mode.py`)
- Physical ESP32-S3 firmware (`VESTIGE_MOCK_HARDWARE=0`) previously verified compiling cleanly with `arduino-cli --warnings all` (0 errors, 0 warnings; Flash 34%, RAM 18%) and unmodified during final stabilization.

## 3. Known Limitations & Proposed Future Work
- No independently preserved trusted reference manifest was supplied for `VST-2026-002` / `EV-001` (internal consistency only).
- Removable microSD storage remains deferred in favour of internal LittleFS + secondary laptop streaming; no external hardware RTC or hardware-backed signing key is fitted.
- Proposed future enhancements (microSD via `IStorageAdapter`, external RTC, keyed signatures/external anchoring, multi-trial statistical hardware benchmarks, authenticated local Wi-Fi transfer) are out of scope for v1.0.0.
