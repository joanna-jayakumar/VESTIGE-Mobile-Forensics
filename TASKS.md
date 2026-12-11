# VESTIGE — Task Tracker

## Completed Release Milestones (v1.0.0)

### Phase A, B, B.1, B.2 & C — Core Platform & Physical Hardware Integration
- [x] Phase A: Offline Flask forensic examination workstation, Parchment & Burgundy UI, SQLite case management, 8 synthetic scenarios, ReportLab PDF reports, Tampering Laboratory
- [x] Phase B & B.1: Modular ESP32-S3 Arduino C++ firmware, cross-language `VESTIGE-EVT/1` SHA-256 vectors, `arduino-cli` compile (0 errors, 0 warnings)
- [x] Phase B.2: All 12 workstation & PDF QA backlog items resolved
- [x] Phase C: Physical YD-ESP32-S3 + `Adafruit_ILI9341` + `XPT2046` + `LittleFS.begin(false)` firmware compiled (Flash 34%, RAM 18%; mock build Flash 25%, RAM 38%); hybrid laptop live streaming, reconciliation & dashboard integration

### Phase D — Dual-Mode Experience & Built-In Documentation
- [x] Implement Landing Page (`/`, `landing.html`) with *"Every interaction leaves a trace."*, controlled-simulator scope note, and dual-mode entry cards
- [x] Implement persistent mode navigation (`Home` | `Explore Mode` | `Investigator Mode` | `About VESTIGE`) preserving Investigator case state via `sessionStorage`
- [x] Implement isolated Explore Mode backend (`dashboard/services/explore.py`, `/api/explore/*`) using real Schema v1.0, `VESTIGE-EVT/1` SHA-256 hashing, `verify_session()`, and `deleted_activity()`
- [x] Implement interactive virtual 240×320 handset (Messages, Gallery, Contacts, Notes), plain-language live interaction feed, and all 5 guided experiences (`A`–`E`)
- [x] Implement built-in About VESTIGE page (`/about`, `about.html`) accurately documenting LittleFS & deferred microSD
- [x] Add Phase D automated test suite (`tests/test_phase_d_dual_mode.py`)

### Physical Experimental Validation & Final Release Readiness (v1.0.0)
- [x] Physical ESP32-S3 firmware upload on `COM5` (`VSTG-ESP32S3-01`, `fw-1.0.0-esp32s3`) and end-to-end physical hardware validation (`VST-2026-002` / `EV-001` / `S0005.jsonl`, `64` records, `COMPLETE_MATCH` reconciliation, controlled `seq 9` tampering test)
- [x] Update PDF report generator (`dashboard/services/reporting.py`) to be evidence-source-aware (removing outdated "pending physical integration" statement, accurately documenting physical ESP32-S3/LittleFS/deferred microSD vs synthetic datasets, preserving dynamic counts and legitimate limitations)
- [x] Remove outdated pending-hardware and mandatory-microSD UI copy in `dashboard/static/js/app.js` and `dashboard/routes/api.py`, and align package version to `1.0.0`
- [x] Create `documentation/EXPERIMENTAL_VALIDATION.md` and synchronize `README.md`, `PROJECT_STATE.md`, `TASKS.md`, `CHANGELOG.md`, and `documentation/*.md`
- [x] Audit `.gitignore`, verify preservation of `VST-2026-001`, `VST-2026-002` (`S0005.jsonl` SHA-256 unchanged), live streams, custody records, and existing reports, and pass complete automated test suite

## Proposed Future Enhancements (Out of Scope for v1.0.0)
- [ ] Removable microSD storage adapter re-enabled on a dedicated regulated power rail via `IStorageAdapter`
- [ ] External battery-backed hardware RTC (e.g., DS3231) for autonomous UTC timekeeping
- [ ] Keyed cryptographic signing or automated external trusted-reference manifest anchoring
- [ ] Extended multi-trial quantitative hardware benchmarks (9-point calibration accuracy, per-gesture confusion matrices, long-duration clock drift, controlled mid-write power-cut studies)
- [ ] Optional authenticated local Wi-Fi logical acquisition and custom battery-powered handheld enclosure
