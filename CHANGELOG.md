# Changelog

## [1.0.0] — 2026-12-10 (Physical Hardware Validation & Release Readiness)
### Validated (Physical Hardware)
- Completed physical end-to-end experimental validation on `VSTG-ESP32S3-01` (`fw-1.0.0-esp32s3`, `COM5`, Case `VST-2026-002` / `EV-001` / `S0005.jsonl`, `45,848` bytes, SHA-256 `a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3`): `64` records, `40` touch gestures across `6` apps, `64/64` synchronized timestamps, `64/64` valid hashes and chain links, `COMPLETE_MATCH` hybrid reconciliation against `S0005.LIVE.jsonl`, `2` confirmed simulated object deletions (`MSG-0102`, `IMG-02`), and `CHAIN_BREAK` + `SEQ_GAP` detection when `seq 9` was deleted from a disposable laboratory copy while preserving the original unchanged.
### Changed
- Corrected PDF report generator (`dashboard/services/reporting.py`) to be evidence-source-aware: replaced outdated Section 10 "pending physical integration" statement with dynamic provenance-aware descriptions distinguishing physical ESP32-S3 LittleFS acquisitions (with microSD deferred in favour of LittleFS and secondary laptop streaming) from synthetic demonstration datasets and manual imports, retaining all legitimate forensic limitations (especially absence of an independent trusted reference when none is supplied) and dynamic count derivation.
- Improved PDF pagination and chart polish (`KeepTogether` on compact Section 3 and Section 6 blocks, integer x-axis ticks on gesture bar charts, widened `Device / Boot` column in Section 4).
- Updated remaining outdated UI limitations and manual-import copy in `dashboard/static/js/app.js` and `dashboard/routes/api.py`, and updated package version in `dashboard/__init__.py` to `1.0.0`.
- Added `documentation/EXPERIMENTAL_VALIDATION.md` and aligned `README.md`, `PROJECT_STATE.md`, `TASKS.md`, `CHANGELOG.md`, and `documentation/*.md` with the validated v1.0.0 system.
### Added
- Automated evidence-source-aware PDF provenance regression test in `tests/test_phase_b2_qa.py`.

## [1.0.0-rc2] — 2026-12-09 (Phase D — Dual-Mode Platform & Final Polish)
### Added
- Polished Parchment & Burgundy Landing Page (`/`, `landing.html`) featuring *"Every interaction leaves a trace."*, clear controlled-simulator disclaimer, and entry pathways into **Explore Mode** and **Investigator Mode**.
- Isolated **Explore Mode** (`/explore`, `explore.html`, `explore.js`, `dashboard/services/explore.py`, `/api/explore/*`) with interactive 240×320 virtual handset (Messages, Gallery, Contacts, Notes), plain-language live forensic explanation feed, progressive technical disclosure, and 5 guided experiences (`A`–`E`) backed by real SHA-256 hashing, deletion reconstruction, replay, tamper verification, and touch heatmaps.
- Built-in **About VESTIGE** page (`/about`, `about.html`) documenting system architecture, LittleFS storage (and deferred microSD), hybrid laptop streaming, logical acquisition, cryptographic verification, and limitations.
- Persistent mode-switching navigation across Landing, Explore Mode, Investigator Mode (`/investigator`), and About, with `sessionStorage` preservation of active Investigator case/evidence/view.
- Phase D automated test suite (`tests/test_phase_d_dual_mode.py`); full suite 31 passed, 1 skipped, 0 failed.

## [1.0.0-rc1] — 2026-12-08 (Phase C — Physical Hardware Integration & Hybrid Storage)
### Added
- `LittleFsStorageAdapter` (`vestige_storage.h/.cpp`) using `LittleFS.begin(false)` (no auto-format) and 32 KB safety reserve (`STOP_RECORDING_FREE_BYTES`), replacing mandatory microSD (attempted & deferred; `IStorageAdapter` retained).
- `AdafruitIli9341DisplayAdapter` (`vestige_display.h/.cpp`) on verified shared SPI (`SCK=12, MISO=13, MOSI=11, CS=10, DC=9, RST=14`, 10 MHz, rotation 0) with non-blocking VESTIGE boot screen.
- Persistent NVS touch calibration (`loadFromPrefs` / `saveToPrefs` / `resetDefaults`), measured KMRTM28028-SPI defaults (`522..3543`, `587..3734`, `invert X/Y`), pressure Z filter (`>= 250`), and release-debounce anti-chatter (`vestige_touch.h/.cpp`).
- Backward-compatible `VSP/1` extensions: `STREAM ON`, `STREAM OFF`, `END_SESSION`, `NEW_SESSION`, framed `live_event` messages with automatic suppression during `GET` raw file transfers (`vestige_serial.h/.cpp`).
- Coordinated workstation `DeviceManager`, secondary laptop-side `LiveStreamStore` (`evidence/live_streams/`), duplicate/missing sequence detection, device-vs-laptop reconciliation, and live 240×320 reconstructed screen monitor (`device.py`, `api.py`, `app.js`).
- Phase C automated tests (`tests/test_phase_c_hybrid.py`); full suite 27 passed, 1 skipped, 0 failed.
### Verified
- Physical ESP32-S3 build (`VESTIGE_MOCK_HARDWARE=0`) compiled with `arduino-cli --warnings all`: 0 errors, 0 warnings (Flash 455,101 B / 34%, RAM 59,500 B / 18%).
- Mock ESP32-S3 build (`-DVESTIGE_MOCK_HARDWARE=1`) compiled with `arduino-cli --warnings all`: 0 errors, 0 warnings (Flash 337,921 B / 25%, RAM 124,828 B / 38%).

## [0.2.2] — 2026-12-07 (Phase B.2 — Workstation Refinement & QA)
### Fixed
- Resolved deleted-activity count discrepancy between Case Explorer, Case Summary, and PDF reports by adding `analysis.deletion_counts()` (`deletion_stats`) and fixing the JavaScript empty-array truthiness bug (`Boolean([]) === true`) in `app.js`.
- Resolved bookmark count sync across Explorer filter label, Case Summary, and PDF reports, and made `BOOKMARK_ADDED` idempotent.
- Added missing audit logging for `BOOKMARK_REMOVED`, `NOTE_MODIFIED` (`PUT /api/cases/<cid>/notes/<nid>`), and `NOTE_DELETED` in `api.py` and `casedb.py`.
- Fixed touch heatmap coordinate stretching with exact `[0, 240]` × `[320, 0]` ranges and `constrain: 'domain'`.
- Resolved PDF table overflow and pagination issues in `reporting.py` by wrapping all cells in `Paragraph` with long-word/CJK wrapping for 64-character SHA-256 hashes and lengthy notes, adding `keepWithNext=True`, `KeepTogether`, and `16 mm` margins.
### Added
- Toggleable 240×320 simulated screen layout overlay and Application filter in Touch & Gesture Analysis (`charts.js`, `app.js`).
- Explicit units (`px`, `ms`, `px/s`, `count`) on all charts and responsive `Plotly.Plots.resize` on window resize and sidebar toggle.
- Full 64-character SHA-256 viewing and one-click `Copy` buttons (`hashBlock()`) across Integrity Verification, Chain of Custody, Reports, and Tampering Laboratory.
- Enlarged reconstructed phone screens (`216×288` in Explorer, `288×384` in Replay) for readability.
- Targeted Phase B.2 regression test suite (`tests/test_phase_b2_qa.py`, 5 tests; total suite 24 passed, 1 skipped).

## [0.2.1] — 2026-12-07 (Phase B.1 — ESP32-S3 Compilation & Debugging)
### Fixed
- Guarded `mbedtls/sha256.h` with `__has_include` in `vestige_crypto.cpp` for Espressif ESP32 Arduino Core 4.0.0 compatibility (uses deterministic FIPS 180-4 `Sha256Stream` fallback).
- Added `#include <stddef.h>` to `vestige_config.h` for `size_t`.
- Resolved `-Wformat-truncation` warnings in `vestige_serial.cpp` and `vestige_apps.cpp`.
- Sized `MockStorageAdapter` to 4 × 16 KB (64 KB) on MCU builds in `vestige_storage.h` to resolve `.dram0.bss` static DRAM overflow on ESP32-S3 (retaining 8 × 64 KB for `VESTIGE_HOST_TEST`).
### Verified
- `arduino-cli compile --fqbn esp32:esp32:esp32s3 --warnings all` succeeded with 0 errors, 0 warnings (Flash: 319,505 B / 24%, RAM: 123,808 B / 37%).
- Full Python regression suite passed (19 passed, 1 skipped, 0 failed) and saved case `VST-2026-001` verified intact.

## [0.2.0] — 2026-12-07 (Phase B — Hardware-Independent Embedded Firmware)
### Added
- Modular Arduino C++ firmware under `firmware/vestige_sim/` (`vestige_sim.ino` + 11 modules for config, types, crypto, self-test, clock, storage, session, touch/gestures, RGB565 display, 8 simulated apps, and `VSP/1` serial protocol).
- Python cross-language test vector generator (`firmware/test_vectors/generate_vectors.py`), `crypto_test_vectors.json`, and `vestige_test_vectors.h`.
- Standalone C++17 host test harness (`firmware/host_test/vestige_host_test.cpp`) and Phase B Pytest suite (`tests/test_phase_b_firmware.py`).
- Firmware architecture and viva documentation (`documentation/FIRMWARE_ARCHITECTURE.md`).
### Changed
- Minimal backward-compatible extension adding `"browser"` application support to `dashboard/services/schema.py`, `dashboard/services/apps.py`, and `dashboard/static/js/phone.js`.
- Recorded Phase A UI/PDF polish backlog items in `TASKS.md`.

## [0.1.0] — 2026-12-07 (Phase A Complete)
### Added
- Forensic core services: `schema.py`, `evidence_io.py`, `integrity.py`, `apps.py`, `synthetic.py`, `analysis.py`, `casedb.py`, `workspace.py`, `tamper.py`, `device.py`, `reporting.py`.
- Eight deterministic synthetic scenarios (`s01_normal_usage` through `s08_unsynced_clock`) with separate trusted reference manifests and ground-truth manifests.
- Flask workstation (`dashboard/app.py`, `routes/api.py`, `routes/views.py`) bound to `127.0.0.1` with CSRF protection and CSP headers.
- Parchment & Burgundy desktop-style browser UI (`vestige.css`, `vestige.svg`, `index.html`, `phone.js`, `charts.js`, `app.js`) with offline Plotly and locally hosted fonts.
- 16 automated Pytest validation tests (`tests/test_forensic_core.py`, `tests/test_workstation_api.py`).
- Windows launcher (`launch.bat`), `requirements.txt`, `README.md`, `PROJECT_STATE.md`, `TASKS.md`, and full `documentation/` suite.
