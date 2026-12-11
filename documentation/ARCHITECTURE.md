# VESTIGE Architecture

## System Overview
VESTIGE consists of two coordinated subsystems implementing **hybrid evidence storage** and a **dual-mode offline web platform**:

1. **Physical Mobile Interaction Simulator (`firmware/vestige_sim/`, YD-ESP32-S3, `fw-1.0.0-esp32s3`)**:
   - Captures real single-touch interactions on the 2.8" `KMRTM28028-SPI` ILI9341 + XPT2046 touchscreen over shared SPI (`SCK=12, MISO=13, MOSI=11, TFT_CS=10, DC=9, RST=14, TOUCH_CS=15`).
   - Runs 8 simulated apps (Messages, Gallery, Contacts, Calls, Notes, Settings with NVS Touch Calibration, Calculator, Browser) + Boot/Lock/Home/Evidence Status.
   - Seals every record with `VESTIGE-EVT/1` canonical SHA-256 hash chaining (`VESTIGE-GENESIS/1`) and appends to `/evidence/Sxxxx.jsonl` in internal **LittleFS** (`LittleFS.begin(false)`, ~1.44 MB partition, 32 KB safety reserve). Removable microSD storage was attempted and deferred in favour of internal LittleFS and secondary laptop streaming (`IStorageAdapter` retained for future SD expansion).
   - Serves `VSP/1` over CH343 USB serial (`115200` baud, `COM5`) for live streaming (`STREAM ON/OFF`), clock sync (`TIME`), session control (`END_SESSION` / `NEW_SESSION`), crypto self-test (`SELFTEST`), and logical acquisition (`LIST`, `GET`).
2. **Dual-Mode Offline Forensic Platform (`dashboard/`, Python 3.13 + Flask + SQLite, loopback `127.0.0.1`)**:
   - **Landing (`/`) & About (`/about`)**: Mode selection, controlled-simulator scope notice, and built-in system/limitation documentation.
   - **Explore Mode (`/explore`, `dashboard/services/explore.py`)**: Isolated per-session virtual 240×320 handset (`VSTG-EXPLORE-VIRTUAL`) with plain-language forensic feed and 5 guided experiences (`A`–`E`) using the same real Schema v1.0 SHA-256 verification engine with zero writes to Investigator cases.
   - **Investigator Mode (`/investigator`, `workspace.py`, `casedb.py`, `device.py`, `reporting.py`)**:
     - **Single coordinated serial owner** (`device.py`): manages `COM5`, receives live framed events (`live_event`), validates schema/SHA-256/sequence gaps/duplicates, persists secondary live copies to `evidence/live_streams/<device_id>/<session_id>.LIVE.jsonl`, and reconciles laptop copies against authoritative device LittleFS files.
     - **Formal Logical Acquisition & Preservation**: preserves acquired original bytes read-only in `evidence/<case>/<ev>/original/`, creates hash-verified working copies in `working/`, and logs educational custody records in SQLite.
     - **Forensic Analysis & Reporting**: Evidence Explorer + linked 240×320 reconstructed screen, Timeline Reconstruction, Interaction Replay, Touch & Gesture Analysis (offline Plotly), Deleted Activity Reconstruction, Integrity Verification, Tampering Laboratory (disposable copies), Rule-Based Anomaly Analysis, and evidence-source-aware ReportLab PDF reports.

## Evidence Provenance & Storage Separation
```text
ESP32-S3 Internal Flash (LittleFS, ~1.44 MB allocated)
  /evidence/Sxxxx.jsonl                # Primary device-origin evidence

Workstation (evidence/ — excluded from Git)
  vestige_cases.sqlite3                # Case, bookmark, note, custody & report DB
  live_streams/<DEV>/<SID>.LIVE.jsonl  # Secondary live-streamed laptop copies
  <CASE_ID>/<EV_ID>/original/          # Formally acquired read-only originals
  <CASE_ID>/<EV_ID>/working/           # Hash-verified examiner working copies
  <CASE_ID>/<EV_ID>/reference/         # Independently preserved trusted references (optional)
  <CASE_ID>/<EV_ID>/lab/               # Disposable tampering-laboratory copies
```

## Implemented vs Proposed Future Architecture
- **Implemented (v1.0.0)**: ESP32-S3 + ILI9341 + XPT2046 + LittleFS + `VSP/1` USB serial logical acquisition + hybrid laptop streaming & reconciliation + dual-mode offline Flask platform (Explore & Investigator) + validated physical end-to-end workflow (`documentation/EXPERIMENTAL_VALIDATION.md`).
- **Proposed Future Enhancements**: Removable microSD via `IStorageAdapter`, external battery-backed hardware RTC, keyed signing / automated external trusted-reference anchoring, authenticated local Wi-Fi transfer, and custom battery-powered enclosure.
