# VESTIGE — Experimental Validation Report

This document records the manually observed physical hardware experimental validation of **VESTIGE** (`VSTG-ESP32S3-01`, firmware `fw-1.0.0-esp32s3`) and distinguishes those manual physical observations from automated software tests and proposed future enhancements.

---

## 1. Validation Scope & Methodology

Physical end-to-end validation was performed using the assembled VESTIGE hardware simulator connected to the offline Flask forensic workstation over Windows `COM5` (`115200` baud, CH343 USB-to-Serial, `VSP/1` protocol):

1. **Physical Hardware Configuration**:
   - **Microcontroller**: YD-ESP32-S3 (`2022-V1.3`, ESP32-S3 N16R8, 16 MB Flash, 8 MB OPI PSRAM).
   - **Display**: 2.8-inch `KMRTM28028-SPI` TFT (`ILI9341`, 240 × 320 portrait, rotation `0`, 10 MHz shared SPI).
   - **Touchscreen**: Single-touch resistive `HR2046` / `XPT2046`-compatible controller (polling mode, `T_IRQ` not connected, NVS-backed calibration).
   - **Primary Device Storage**: Internal ESP32-S3 **LittleFS** flash partition (~1.44 MB allocated, mounted strictly with `LittleFS.begin(false)` and a 32 KB low-space reserve). Removable microSD storage was attempted and deferred due to breadboard USB 5 V rail voltage issues, with the `IStorageAdapter` abstraction retained for future expansion.
2. **Controlled Session Execution**:
   - Host UTC synchronization was applied via `VSP/1 TIME <epoch_ms>` prior to recording.
   - Live streaming (`STREAM ON`) persisted a secondary laptop-side copy (`evidence/live_streams/VSTG-ESP32S3-01/S0005.LIVE.jsonl`) concurrently with primary device-side LittleFS logging (`/evidence/S0005.jsonl`).
   - Controlled manual touch interactions were performed directly on the physical touchscreen across multiple simulated applications, including two intentional simulated object deletions (`MSG-0102` in `messages` and `IMG-02` in `gallery`), followed by a clean session termination (`SESSION_END`).
3. **Logical Acquisition, Preservation & Reconciliation**:
   - Session `S0005.jsonl` was retrieved from ESP32-S3 LittleFS via `VSP/1 GET` logical file acquisition under Case `VST-2026-002` / Evidence `EV-001`.
   - Original evidence bytes were preserved read-only under `evidence/VST-2026-002/EV-001/original/S0005.jsonl`, hashed with SHA-256, and copied into a hash-verified working copy (`working/S0005.jsonl`) for examination.
   - Hybrid storage reconciliation compared the authoritative LittleFS acquisition against the secondary laptop live-stream copy (`S0005.LIVE.jsonl`).
4. **Controlled Tampering Verification**:
   - A disposable laboratory copy (`lab/S0005.LAB.jsonl`) was mutated inside the Tampering Laboratory by deleting sequence `9` (`S0005-000009`, `OBJECT_DELETE`, `MSG-0102`), then verified alongside the untouched preserved original.

---

## 2. Observed Physical Experimental Results

All values below were manually observed during physical hardware validation and independently confirmed against the preserved original evidence file `S0005.jsonl`.

### 2.1 Acquisition & Provenance Summary

| Parameter | Observed Value |
|---|---|
| Device ID | `VSTG-ESP32S3-01` |
| Firmware Version | `fw-1.0.0-esp32s3` |
| Case ID / Evidence ID | `VST-2026-002` / `EV-001` |
| Session ID / Boot ID | `S0005` / Boot `4` |
| Primary Storage | ESP32-S3 internal `LittleFS` (~1.44 MB partition; microSD deferred) |
| Acquisition Method | `VSP/1` USB serial logical file acquisition via `COM5` |
| Original Evidence File | `S0005.jsonl` |
| File Size | `45,848` bytes |
| Original Acquisition SHA-256 | `a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3` |
| Session Genesis SHA-256 | `c7aa7663190b8f751686e7711f1ab72771ec14b153bf9b3efa20c05653def9c0` |
| Original vs Working Copy SHA-256 | **Match** |
| Hybrid Storage Reconciliation | **`COMPLETE_MATCH`** (LittleFS original matches `S0005.LIVE.jsonl` byte-for-byte) |
| Independent Trusted Reference | **Not supplied** (evaluated for internal hash-chain consistency only) |

### 2.2 Recorded Evidence & Interaction Metrics

| Metric | Observed Value |
|---|---|
| Total Evidence Records | `64` (`seq` 1–64, clean `SESSION_END`) |
| Synchronized Timestamps (`clock_sync == "synced"`) | `64 / 64` |
| Valid Event Hashes (`VESTIGE-EVT/1` SHA-256) | `64 / 64` |
| Valid Hash-Chain Links (`prev_hash`) | `64 / 64` |
| Total Touch Interactions | `40` |
| — `TAP` | `25` |
| — `SWIPE_UP` | `6` |
| — `LONG_PRESS` | `4` |
| — `SWIPE_LEFT` | `3` |
| — `SWIPE_RIGHT` | `1` |
| — `DRAG` | `1` |
| Distinct Applications Opened | `6` (`messages`, `gallery`, `contacts`, `browser`, `evidence`, `calculator`) |
| Confirmed Simulated Object Deletions | `2` (`MSG-0102` in `messages` at `seq 9`; `IMG-02` in `gallery` at `seq 21`) |
| Cancelled Deletion Attempts Recorded | `0` |
| Rule-Based Behavioural Indicators | `1` (`A001` — Unusual application switching, severity `info`: 5 app openings within 60 s during controlled testing) |

### 2.3 Controlled Tampering Experiment

| Check | Result |
|---|---|
| Mutation Applied (Disposable Lab Copy Only) | Deleted sequence `9` (`S0005-000009`, `OBJECT_DELETE`, `MSG-0102`) from `S0005.LAB.jsonl` |
| Record Count Change | `64` → `63` records (`45,848` B → `45,108` B) |
| Integrity Findings Detected by VESTIGE | **`CHAIN_BREAK`** and **`SEQ_GAP`** at line `9` (verification state: `failed`) |
| Preserved Original Integrity | Original `S0005.jsonl` remained untouched with identical SHA-256 (`a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3`) and `64 / 64` internal consistency |

---

## 3. Forensic Interpretation

1. **Cross-Language Cryptographic Compatibility**: Every one of the `64` records generated on the physical ESP32-S3 (`fw-1.0.0-esp32s3` in C++) validated identically under Python's `VESTIGE-EVT/1` canonical SHA-256 verification engine (`64/64` hashes and `64/64` chain links), confirming byte-level hash determinism between embedded firmware and workstation software.
2. **End-to-End Hybrid Storage Parity**: Live streaming over `COM5` (`VSP/1`) and persistent storage on internal LittleFS yielded byte-identical `45,848`-byte files (`COMPLETE_MATCH`), demonstrating that real-time monitoring and logical acquisition operate without serial framing corruption.
3. **Retained Deletion Reconstruction**: Both simulated deletions (`MSG-0102` and `IMG-02`) were accurately reconstructed from retained `OBJECT_DELETE` records and associated touch gestures without claiming recovery of deleted file content.
4. **Contextual Evaluation of Rule-Based Indicators**: Indicator `A001` (*Unusual application switching*, 5 application openings within 60 seconds: `gallery > contacts > browser > evidence > calculator`) fired as an informational rule-based observation directly resulting from the tester systematically exercising six apps during controlled validation. This illustrates VESTIGE's core methodological principle: automated indicators highlight recorded patterns for human examination and never imply suspicious intent or user guilt.
5. **Tamper Sensitivity & Original Preservation**: Removing a single deletion record (`seq 9`) from the disposable laboratory copy immediately triggered both `SEQ_GAP` and `CHAIN_BREAK` while leaving the read-only original cryptographically unchanged.

---

## 4. Limitations Observed & Retained

- **No Independently Preserved Trusted Reference**: No external trusted reference manifest was supplied for `VST-2026-002` / `EV-001`. Accordingly, VESTIGE reports `Internally consistent - no trusted reference` rather than `Verified against trusted reference`. While isolated tampering (as shown by the `seq 9` deletion test) is detected immediately, an unkeyed hash chain without an independent external reference cannot rule out full-file replacement or end-truncation by an adversary with write access.
- **Logical Acquisition Scope**: Retrieval via `VSP/1 GET` acquires logical JSONL files from LittleFS, not a physical bit-for-bit dump of ESP32-S3 flash memory.
- **Deferred microSD Storage**: Removable microSD card storage was deferred due to breadboard USB 5 V rail voltage issues; internal LittleFS (~1.44 MB allocated partition) paired with secondary laptop streaming was used instead.
- **Single-Touch Resistive Sensing & Approximate Paths**: The XPT2046 resistive touchscreen supports single-touch polling only (no multitouch, pinch-to-zoom, or biometric pressure attribution). Workstation screen reconstructions are derived from logged coordinates and state transitions rather than device screenshots, and swipe vectors are linear start-to-end approximations.
- **Clock Dependency**: Because no external hardware RTC is fitted, synchronized wall-clock timestamps (`64/64`) depended on prior host `TIME` synchronization.
- **Educational Simulator Scope**: VESTIGE is an academic mobile interaction simulator and does not extract historical touch interactions from commercial Android or iOS handsets.

---

## 5. Manual Physical Validation vs Automated Software Tests

To avoid conflating software unit/integration coverage with physical hardware measurements, VESTIGE tracks them separately:

| Category | Evidence / Source | Scope |
|---|---|---|
| **Manual Physical Hardware Validation** *(this document)* | Real ESP32-S3 (`VSTG-ESP32S3-01`, `fw-1.0.0-esp32s3`), `COM5`, Case `VST-2026-002`, `S0005.jsonl` | Real ILI9341 TFT display, XPT2046 resistive touchscreen gestures, LittleFS persistence, `VSP/1` USB serial acquisition, live-stream reconciliation (`COMPLETE_MATCH`), and manual Tampering Laboratory `seq 9` deletion test. |
| **Automated Software & Firmware Validation** *(Pytest & `arduino-cli`)* | `tests/` (`test_forensic_core.py`, `test_workstation_api.py`, `test_phase_b_firmware.py`, `test_phase_b2_qa.py`, `test_phase_c_hybrid.py`, `test_phase_d_dual_mode.py`) | Deterministic schema validation, cross-language `VESTIGE-EVT/1` SHA-256 test vectors, all 8 synthetic scenarios (`s01`–`s08`), simulated `VSP/1` hybrid streaming/reconciliation, Explore Mode isolation, CSRF/path-traversal guards, evidence-source-aware PDF reporting, and zero-warning ESP32-S3 firmware compilation. |

---

## 6. Implemented Features vs Proposed Future Enhancements

### Implemented and Validated (v1.0.0)
- Physical ESP32-S3 mobile interaction simulator (`YD-ESP32-S3`, 2.8" ILI9341 TFT, XPT2046 single-touch resistive touchscreen, NVS calibration, 8 simulated apps).
- Deterministic `VESTIGE-EVT/1` SHA-256 hash-chained Schema v1.0 JSONL logging to internal ESP32-S3 LittleFS (`LittleFS.begin(false)`, 32 KB safety reserve).
- `VSP/1` USB serial logical acquisition (`HELLO`, `STATUS`, `LIST`, `GET`, `TIME`, `SELFTEST`, `STREAM ON/OFF`, `END_SESSION`, `NEW_SESSION`).
- Hybrid laptop-side live streaming (`evidence/live_streams/`) and device-vs-laptop reconciliation (`COMPLETE_MATCH` / `MISSING_RECORDS_RECOVERABLE`).
- Dual-mode offline Flask platform: Landing (`/`), isolated Explore Mode (`/explore`), full Investigator Mode (`/investigator`), and About (`/about`).
- Read-only original evidence preservation, working-copy examination, Tampering Laboratory on disposable copies, SQLite educational chain of custody, interactive replay/heatmaps/timelines, and evidence-source-aware ReportLab PDF reports.

### Proposed Future Enhancements (Not Implemented in v1.0.0)
- **Removable microSD Storage**: Re-enabling removable SD card logging via the existing `IStorageAdapter` interface on a regulated 3.3 V/5 V PCB power rail.
- **External Hardware RTC**: Battery-backed I²C RTC (e.g., DS3231) to retain accurate UTC time across power cycles without host synchronization.
- **Cryptographic Signing / Independent External Reference Anchoring**: Keyed signatures (e.g., Ed25519/HMAC with hardware-protected key storage) or automated external anchor export to independently detect full-log replacement.
- **Extended Quantitative Hardware Benchmarking**: Formal multi-trial statistical benchmarks (e.g., 9-point Euclidean calibration accuracy, N ≥ 20 confusion matrices per gesture, long-duration clock-drift characterization, and controlled mid-write power-cut latency studies).
- **Authenticated Local Wi-Fi Transfer & Custom Enclosure**: Optional authenticated wireless logical acquisition and a dedicated 3D-printed handheld enclosure with battery power.
