# VESTIGE Demonstration Guide

## 1. Launch the Platform
Run `launch.bat` from the project root (or `.venv\Scripts\python.exe -m dashboard.app`) and open `http://127.0.0.1:5050/` (or `http://127.0.0.1:5051/` if `VESTIGE_PORT=5051` is set).

## 2. Landing & Explore Mode Walkthrough (`/`, `/explore`, `/about`)
1. **Landing Page (`/`)**: Introduce VESTIGE (*"Every interaction leaves a trace."*) and highlight the explicit controlled-simulator scope notice.
2. **Explore Mode (`/explore`)**: Demonstrate the isolated virtual 240×320 handset (Messages, Gallery, Contacts, Notes) and walk through the five guided interactive experiences (`A` Invisible Trail, `B` Deleted but Not Forgotten, `C` Reconstructing the Past, `D` Can Evidence Be Trusted?, `E` Where Did You Touch?) while pointing out that real `VESTIGE-EVT/1` SHA-256 hashing and verification run live without touching Investigator cases.
3. **About VESTIGE (`/about`)**: Reference the concise architecture, internal LittleFS storage (and deferred microSD), logical acquisition, and limitations overview.

## 3. Investigator Mode Walkthrough (`/investigator`)

### A. Physical ESP32-S3 Hardware Acquisition (Optional Live Hardware Demo)
1. Connect the YD-ESP32-S3 over USB (`COM5`; ensure Arduino Serial Monitor is closed).
2. Open **Device Acquisition**, select `COM5`, click **Connect Physical Serial**, run **Crypto Self-Test (`SELFTEST`)**, and click **Sync Device Clock (`TIME`)**.
3. Enable **Live Stream (`STREAM ON`)** to watch real physical touchscreen taps, swipes, and deletions render live on the 240×320 monitor and persist to `evidence/live_streams/`.
4. End the session cleanly (**End Session**), run **Reconcile** to compare device LittleFS against the laptop live-stream copy (`COMPLETE_MATCH`), and perform **Acquire Selected** (`VSP/1 GET`) into a case.

### B. Synthetic Validation & Examination Walkthrough (No Hardware Required)
1. **Create a Case**: Click **New Case**, enter a case name and investigator name.
2. **Acquire Synthetic Evidence**: Click **Acquire Evidence** and load **`s02_deleted_items`** (Deleted messages, images and files). Note the prominent `SYNTHETIC DEMONSTRATION EVIDENCE` banner.
3. **Activity Records & Linked Inspector**: Browse the evidence table, filter by app/gesture, use Up/Down arrows, inspect parsed fields, full 64-hex SHA-256 hashes, raw JSON, and the reconstructed 240×320 screen. Bookmark a key deletion event and add an investigator note.
4. **Timeline & Interaction Replay**: Switch to **Timeline Reconstruction** for multi-track events, then **Interaction Replay** to step through the session frame-by-frame.
5. **Touch Analysis & Deleted Activity**: Inspect the 240×320 touch-down heatmap (with screen layout overlay), gesture/duration charts, and the **Deleted Activity** table (distinguishing confirmed deletions from cancelled attempts) plus rule-based indicators in **Anomaly Analysis**.
6. **Tampering Laboratory**: Load **`s04_modified_records`** or open **Tampering Laboratory** on an existing evidence item to demonstrate:
   - Deleting a record -> `SEQ_GAP` + `CHAIN_BREAK` (`failed`), as demonstrated on physical evidence `S0005.LAB.jsonl` (`seq 9`).
   - Single-field edit -> `HASH_MISMATCH` (`failed`).
   - **Recompute Hash Chain** -> internally consistent chain, yet still caught as `ref_failed` when an independently preserved trusted reference is present.
   - Confirm the read-only original file SHA-256 remains unchanged.
7. **Disputed Timeline & Unsynced Clock**: Import **`s03_disputed_timeline`** (UTC stepped back 420 s; compare UTC vs Monotonic Uptime) or **`s08_unsynced_clock`** (`utc_ms = null`).
8. **Generate Evidence-Source-Aware PDF Report**: Open **Reports**, generate a ReportLab PDF, and verify that physical acquisitions and synthetic datasets are clearly distinguished with dynamic counts, charts, and accurate limitations.
