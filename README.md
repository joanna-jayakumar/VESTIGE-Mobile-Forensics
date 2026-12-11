# VESTIGE — Mobile Interaction Forensics

*Every interaction leaves a trace.*

VESTIGE is a postgraduate digital forensics education and investigation platform combining an assembled ESP32-S3 physical mobile interaction simulator (`YD-ESP32-S3` + 2.8" `ILI9341` TFT + `XPT2046` resistive touchscreen + internal `LittleFS`) with an offline, dual-mode Flask forensic platform.

> **Scope Note**: VESTIGE is a controlled mobile interaction evidence simulator. It does **not** extract historical touch interactions from commercial Android or iOS devices, and USB retrieval is logical file acquisition rather than physical bit-for-bit flash imaging.

## Implemented System Status (v1.0.0)

Physical hardware integration and end-to-end experimental validation are **complete**:
- **Physical Hardware Validated**: `VSTG-ESP32S3-01` (`fw-1.0.0-esp32s3`, `COM5`) captured `64` Schema v1.0 SHA-256 hash-chained records (`40` touch gestures across `6` apps, `2` confirmed simulated deletions, `64/64` synchronized timestamps, `64/64` valid hashes and chain links) in session `S0005.jsonl` (`45,848` bytes), reconciled with `COMPLETE_MATCH` against the secondary laptop live stream, and detected `CHAIN_BREAK` + `SEQ_GAP` in a controlled tampering test (`seq 9` deleted from a disposable laboratory copy) while preserving the original SHA-256 unchanged.
- **Storage Architecture**: Primary append-only JSONL logging uses internal ESP32-S3 **LittleFS** (~1.44 MB allocated partition, mounted strictly with `LittleFS.begin(false)` and a 32 KB safety reserve) paired with optional laptop-side live streaming (`evidence/live_streams/`). Removable microSD storage was attempted and deferred due to breadboard USB 5 V rail voltage issues, with `IStorageAdapter` retained for future expansion.
- Full observed measurements, methodology, interpretation, and limitations are documented in [documentation/EXPERIMENTAL_VALIDATION.md](documentation/EXPERIMENTAL_VALIDATION.md).

## Installation (Fresh Clone — Windows 11, Python 3.13+)

```powershell
git clone <repository-url>
cd Mobile_Forensic_Simulator
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Local runtime storage directories (`evidence/`, `evidence/live_streams/`, `reports/`, and the SQLite database `evidence/vestige_cases.sqlite3`) are excluded from Git and created automatically on first launch.

## Launching the Workstation

Double-click `launch.bat`, or run from the project root:

```powershell
.venv\Scripts\python.exe -m dashboard.app
```

Open `http://127.0.0.1:5050/` in your browser:
- **`/`** — Landing Page (*"Every interaction leaves a trace."*)
- **`/explore`** — **Explore Mode**: Isolated interactive sandbox with virtual 240×320 handset, plain-language live forensic feed, and 5 guided experiences
- **`/investigator`** — **Investigator Mode**: Full evidence-first forensic examination workstation (case management, ESP32-S3 `VSP/1` LittleFS logical acquisition & live monitor, hybrid reconciliation, timeline, replay, touch heatmaps, deleted activity, integrity verification, Tampering Laboratory, chain of custody, and evidence-source-aware ReportLab PDF reports)
- **`/about`** — **About VESTIGE**: Architecture, LittleFS storage (microSD deferred), logical acquisition, cryptographic verification, and limitations

### Using Port 5051 (If Port 5050 Is Occupied)

In PowerShell:

```powershell
$env:VESTIGE_PORT = "5051"
.venv\Scripts\python.exe -m dashboard.app
```

Or in Command Prompt (`cmd.exe`) with `launch.bat`:

```bat
set VESTIGE_PORT=5051
launch.bat
```

Then open `http://127.0.0.1:5051/`.

## Running Automated Validation Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

Automated software tests cover forensic core hashing, tampering verification, all 8 synthetic scenarios, hybrid live streaming/reconciliation, Explore Mode isolation, evidence-source-aware PDF reporting, and firmware compatibility vectors. Physical hardware validation results are tracked separately in [documentation/EXPERIMENTAL_VALIDATION.md](documentation/EXPERIMENTAL_VALIDATION.md).

## Physical Firmware Upload (Arduino IDE 2.3.11)

Open `firmware/vestige_sim/vestige_sim.ino` (`ESP32S3 Dev Module`, `COM5`, `16MB` Flash QIO 80MHz, `OPI PSRAM`, `USB CDC On Boot: Disabled`, `Upload Mode: UART0 / Hardware CDC`, **Erase All Flash: Disabled**, existing default 4 MB partition scheme). See [documentation/HARDWARE_CONFIG.md](documentation/HARDWARE_CONFIG.md).

## Proposed Future Enhancements (Not Implemented in v1.0.0)

- Removable microSD card logging via the existing `IStorageAdapter` interface on a dedicated regulated power rail
- External battery-backed hardware RTC (e.g., DS3231) for offline UTC timekeeping across power cycles
- Keyed cryptographic signing or automated external trusted-reference anchoring to detect full-log replacement independently
- Extended multi-trial hardware benchmarks (9-point calibration accuracy, per-gesture confusion matrices, long-term drift and power-cut latency studies)
- Authenticated local Wi-Fi logical acquisition and custom handheld enclosure with battery power

## Documentation & Third-Party Notices

- [PROJECT_STATE.md](PROJECT_STATE.md) · [TASKS.md](TASKS.md) · [CHANGELOG.md](CHANGELOG.md)
- [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) — MIT license for bundled Plotly.js and SIL OFL 1.1 notices for bundled Adobe Source fonts
- [documentation/EXPERIMENTAL_VALIDATION.md](documentation/EXPERIMENTAL_VALIDATION.md) — Completed physical hardware experimental validation results, methodology, and interpretation
- [documentation/ARCHITECTURE.md](documentation/ARCHITECTURE.md)
- [documentation/HARDWARE_CONFIG.md](documentation/HARDWARE_CONFIG.md)
- [documentation/FIRMWARE_ARCHITECTURE.md](documentation/FIRMWARE_ARCHITECTURE.md)
- [documentation/EVIDENCE_SCHEMA.md](documentation/EVIDENCE_SCHEMA.md)
- [documentation/FORENSIC_METHODOLOGY.md](documentation/FORENSIC_METHODOLOGY.md)
- [documentation/DESIGN_SYSTEM.md](documentation/DESIGN_SYSTEM.md)
- [documentation/TESTING.md](documentation/TESTING.md)
- [documentation/LIMITATIONS.md](documentation/LIMITATIONS.md)
- [documentation/DEMO_GUIDE.md](documentation/DEMO_GUIDE.md)
