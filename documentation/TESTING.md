# Scientific Validation & Testing Summary

VESTIGE separates **automated software and firmware verification** from **manually observed physical hardware experimental validation** so that software test coverage is never conflated with physical measurements.

## 1. Automated Software & Firmware Validation (Pytest & `arduino-cli`)

Executed via `.venv\Scripts\python.exe -m pytest -v` on Windows 11 (Python 3.13):

- **Core Forensic Engine (`tests/test_forensic_core.py`, 13 tests)**:
  - Schema v1.0 valid and invalid record checks
  - Canonical `VESTIGE-EVT/1` byte serialization and SHA-256 determinism
  - Valid hash-chain verification (with and without an independent trusted reference)
  - Tamper detection: modified record (`HASH_MISMATCH`), missing record (`SEQ_GAP` + `CHAIN_BREAK`), duplicate record (`DUPLICATE`), reordered record (`SEQ_REVERSAL` + `UPTIME_REVERSAL`), timestamp reversal (`UTC_REVERSAL`), and truncation / full-chain recomputation (`ref_failed` + `RECORD_COUNT_SHORTFALL`)
  - Malformed evidence handling (incomplete final line, invalid JSON, oversized file) and CSV formula-injection neutralization
  - All 8 synthetic scenarios (`s01`–`s08`) verified against ground-truth manifests
  - Deleted-activity reconstruction (including cancelled deletion) and rule-based anomaly detection
- **Workstation API Integration (`tests/test_workstation_api.py`, 3 tests)**:
  - CSRF protection, SQLite case persistence, read-only original preservation across Tampering Laboratory mutations, ReportLab PDF generation (`%PDF-`), path-traversal rejection, manual file import, and simulated `VSP/1` acquisition
- **QA & Evidence-Source-Aware Reporting (`tests/test_phase_b2_qa.py`, 6 tests)**:
  - Deletion count parity (confirmed vs cancelled vs accessed), bookmark/note create/modify/delete custody auditing, PDF wrapping stress tests, all 8 synthetic scenarios through the API, frontend chart/hash contracts, and evidence-source-aware PDF provenance (distinguishing physical ESP32-S3 LittleFS acquisitions from synthetic datasets)
- **Embedded Firmware Compatibility (`tests/test_phase_b_firmware.py`, 3 passed + 1 skipped when host `g++` is absent)**:
  - Cross-language `VESTIGE-EVT/1` SHA-256 vector parity between Python and `vestige_test_vectors.h`, C++ source guards, and browser app schema compatibility
- **Hybrid Storage & `VSP/1` Protocol (`tests/test_phase_c_hybrid.py`, 3 tests)**:
  - Live-stream schema/SHA-256/duplicate/missing-sequence validation, device-vs-laptop reconciliation (`MISSING_RECORDS_RECOVERABLE` and `COMPLETE_MATCH`), `END_SESSION` without stream corruption, and physical SPI/calibration firmware guards
- **Dual-Mode Platform & Explore Isolation (`tests/test_phase_d_dual_mode.py`, 4 tests)**:
  - Landing/Explore/Investigator/About routes and CSP headers, virtual 240×320 handset real SHA-256 logging with strict case DB isolation, real tamper verification in Explore Mode, CSRF enforcement, and honest disconnected hardware reporting
- **Firmware Compilation (`arduino-cli --warnings all`)**:
  - Physical ESP32-S3 build (`VESTIGE_MOCK_HARDWARE=0`): **0 errors, 0 warnings** (Flash `455,101 B` / 34%, RAM `59,500 B` / 18%)
  - Mock ESP32-S3 build (`-DVESTIGE_MOCK_HARDWARE=1`): **0 errors, 0 warnings** (Flash `337,921 B` / 25%, RAM `124,828 B` / 38%)

## 2. Completed Manual Physical Hardware Validation

End-to-end physical hardware testing on `VSTG-ESP32S3-01` (`fw-1.0.0-esp32s3`, `COM5`, internal LittleFS + hybrid laptop streaming) was completed under Case `VST-2026-002` / `EV-001` / `S0005.jsonl`:

- **64 records** (`45,848` bytes, SHA-256 `a5ba32098a2940d0596ac3fde6bdcd9d78004e945cb1a1f6c5582e15536530d3`) acquired via `VSP/1` USB serial logical acquisition
- **40 physical touch interactions** (`25` taps, `6` swipe up, `4` long press, `3` swipe left, `1` swipe right, `1` drag) across **6 distinct apps**
- **64/64** synchronized timestamps, **64/64** valid event hashes, **64/64** valid chain links, original/working SHA-256 match, and **`COMPLETE_MATCH`** hybrid reconciliation against `S0005.LIVE.jsonl`
- **2 confirmed simulated object deletions** (`MSG-0102`, `IMG-02`), **0 cancelled attempts**, **1 rule-based indicator** (`A001` unusual app switching during controlled testing), and **no independent trusted reference supplied**
- **Controlled tampering test**: Deletion of `seq 9` (`OBJECT_DELETE`, `MSG-0102`) from disposable laboratory copy `S0005.LAB.jsonl` (`64` → `63` records) triggered **`CHAIN_BREAK`** and **`SEQ_GAP`** while preserving the original SHA-256 and internal consistency unchanged

See [EXPERIMENTAL_VALIDATION.md](EXPERIMENTAL_VALIDATION.md) for full methodology, results, forensic interpretation, and limitations.

## 3. Proposed Future Extended Hardware Benchmarks (Not Measured in v1.0.0)

The following formal multi-trial bench characterizations are proposed for future research iterations and were not numerically measured in v1.0.0:
1. **9-Point Touch Calibration Accuracy**: Quantitative Euclidean error distribution (px) across a calibrated 9-point grid on the XPT2046 panel.
2. **Gesture Classification Confusion Matrix**: Multi-trial (`N ≥ 20` per gesture) accuracy across all 8 gesture classes.
3. **Long-Duration Timestamp Drift**: Monotonic uptime drift and wall-clock offset over extended sessions after `TIME` synchronization.
4. **Flash Flush Latency & Mid-Write Power-Cut Trials**: Millisecond-level touch-to-LittleFS `flush()` latency and repeated hard power-cut recovery statistics.
5. **Removable Storage & Wireless Transfer Parity**: Byte-for-byte SHA-256 validation once optional microSD (`IStorageAdapter`) or authenticated local Wi-Fi transfer is implemented.
