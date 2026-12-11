# VESTIGE — Embedded Firmware Architecture

## 1. Overview & Design Philosophy
The embedded firmware under `firmware/vestige_sim/` implements an educational 240×320 mobile interaction simulator for the **YD-ESP32-S3** (`fw-1.0.0-esp32s3`, default device ID `VSTG-ESP32S3-01`). It is structured as a multi-file Arduino C++ sketch with strict separation between **hardware-independent forensic logic** and **replaceable hardware adapters**.

Key embedded design decisions:
- **Zero unbounded heap allocation in the interaction loop**: `EvidenceEvent` and storage retry queues use fixed-size stack/static buffers (`STR_CAP = 97`, `HASH_CAP = 65`, `EVENT_QUEUE_CAP = 16`) to prevent heap fragmentation over long sessions.
- **Non-blocking main loop**: `loop()` polls `VSP/1` serial, polls the resistive touch/gesture state machine, refreshes the status bar once per second, and redraws dirty UI regions without blocking `delay()` calls.
- **Compile-time safety guard**: `vestige_config.h` defaults to physical hardware mode (`VESTIGE_MOCK_HARDWARE 0`, `VESTIGE_HARDWARE_VERIFIED 1` after wiring verification) and enforces a compile-time `#error` if `VESTIGE_MOCK_HARDWARE == 0` while `VESTIGE_HARDWARE_VERIFIED` is disabled. Automated hardware-independent mock builds compile with `-DVESTIGE_MOCK_HARDWARE=1`.
- **No auto-format on LittleFS mount failure**: `LittleFsStorageAdapter` strictly calls `LittleFS.begin(false)` so existing on-device evidence is never silently wiped if a mount error occurs, and enforces a 32 KB reserve (`STOP_RECORDING_FREE_BYTES = 32768`) before flash exhaustion.

## 2. Module Responsibilities (`firmware/vestige_sim/`)
| Module | Responsibility |
|---|---|
| `vestige_sim.ino` | Arduino `setup()` / `loop()` lifecycle; drives both SPI CS pins (`GPIO 10`, `GPIO 15`) `HIGH` before `SPI.begin(12, 13, 11, 10)`, wires physical (`LittleFsStorageAdapter`, `AdafruitIli9341DisplayAdapter`, `Xpt2046TouchAdapter`) or mock adapters |
| `vestige_config.h` | Verified YD-ESP32-S3 shared SPI pinout (`SCK=12, MISO=13, MOSI=11, TFT_CS=10, DC=9, RST=14, TOUCH_CS=15`), RGB565 Parchment & Burgundy palette, measured KMRTM28028-SPI calibration defaults, gesture thresholds, and LittleFS buffer limits |
| `vestige_types.h` | Fixed-width Schema v1.0 `EvidenceEvent`, `GestureEvent`, `TouchSample`, `CalibrationData`, `StorageInfo` |
| `vestige_crypto.h/.cpp` | `VESTIGE-EVT/1` canonical byte builder, `VESTIGE-GENESIS/1` genesis hash, SHA-256 (`mbedTLS` when available; deterministic FIPS 180-4 `Sha256Stream` fallback for ESP32 Arduino Core 4.0.0 & host tests), JSONL serializer |
| `vestige_test_vectors.h` & `vestige_selftest.h/.cpp` | Python-generated cross-language test vectors + on-device/host verification (`runCryptoSelfTest()`) |
| `vestige_clock.h/.cpp` | 64-bit monotonic uptime (handles 32-bit `millis()` rollover), explicit `synced`/`unsynced` state, host `TIME` sync, clock-step delta tracking |
| `vestige_storage.h/.cpp` | Backend-agnostic `IStorageAdapter`, implemented `LittleFsStorageAdapter` (`LittleFS.begin(false)`), `MockStorageAdapter`, bounded retry ring buffer, trailing-newline check, and session reference helpers (removable microSD deferred; `IStorageAdapter` preserved for future SD expansion) |
| `vestige_session.h/.cpp` | Persistent `boot_id` & `session_id` via ESP32 `Preferences` NVS (or mock), non-overwriting `S0001.jsonl` allocation, `RESTART_DETECTED` on unclean prior shutdown, monotonic `seq` and `prev_hash` chaining |
| `vestige_touch.h/.cpp` | `ITouchAdapter`, `Xpt2046TouchAdapter` (polling mode, pressure Z filter `>= 250`), `MockTouchAdapter`, NVS-persisted calibration (`loadFromPrefs` / `saveToPrefs` / `resetDefaults`), debounce, release-debounce anti-chatter, single-touch gesture engine |
| `vestige_display.h/.cpp` | `IDisplayAdapter`, `AdafruitIli9341DisplayAdapter` (10 MHz SPI, rotation `0`), `MockDisplayAdapter`, Parchment & Burgundy RGB565 UI primitives, non-blocking boot screen, partial status-bar redraws |
| `vestige_apps.h/.cpp` | Boot, Lock, Home, and 8 simulated apps (Messages, Gallery, Contacts, Calls, Notes, Settings with Touch Calibration, Calculator, Browser) + Evidence Status / Controlled Session End |
| `vestige_serial.h/.cpp` | Line-oriented `VSP/1` serial responder (`HELLO`, `STATUS`, `LIST`, `GET`, `TIME`, `SELFTEST`, `STREAM ON`, `STREAM OFF`, `END_SESSION`, `NEW_SESSION`) with path validation, framed `live_event` emission, and automatic live-frame suppression during `GET` raw transfers |

## 3. Gesture Recognition Algorithm (`vestige_touch.cpp`)
- Single-touch resistive model (no multitouch, no pinch-to-zoom, no biometric pressure attribution).
- **Debounce & Release Glitch Immunity**: Contacts shorter than `debounce_ms` (`25 ms`) or below `TOUCH_MIN_PRESSURE_Z` (`250`) are ignored; brief resistive lift glitches shorter than `release_debounce_ms` (`35 ms`) do not prematurely split a sustained press.
- **Tap vs Long Press vs Double Tap**: Displacement `<= tap_max_move_px` (`16 px`) and duration `>= long_press_ms` (`550 ms`) emits `LONG_PRESS`. Shorter taps enter a non-blocking `double_tap_gap_ms` (`320 ms`) pending window; a second tap within `double_tap_dist_px` (`26 px`) merges into a single `DOUBLE_TAP` without emitting a duplicate `TAP`.
- **Swipe vs Drag**: Displacement `>= swipe_min_dist_px` (`36 px`) within `swipe_max_ms` (`550 ms`) classifies as `SWIPE_UP/DOWN/LEFT/RIGHT` by dominant axis; slower movements `>= drag_min_dist_px` (`17 px`) classify as `DRAG`.
- **Displacement vs Path Length**: `distance_px` stores rounded Euclidean start-to-end displacement (`isqrtRound(dx^2 + dy^2)`) as required by Schema v1.0, while `path_length_px` tracks cumulative travelled distance separately.

## 4. Cryptographic Compatibility & Validation
- `firmware/test_vectors/generate_vectors.py` generates `crypto_test_vectors.json` and `vestige_test_vectors.h` directly from Python's `integrity.py`, covering unsynced `SESSION_START`, `SWIPE_UP` touch kinematics, `CLOCK_SYNC`, 96-char maximum-length `detail`, and `browser` cancelled deletion.
- Cross-language parity was verified both via on-device `SELFTEST` (5/5 vectors + genesis + chain) and during end-to-end physical hardware validation (`S0005.jsonl`, `64/64` valid event hashes and `64/64` valid chain links verified by Python's `verify_session()`).
- **Forensic Limitation**: An unkeyed SHA-256 hash chain does not prove authorship and can be recomputed by an adversary with full write access to storage unless checked against an independently preserved trusted reference manifest.

## 5. Verified Arduino IDE 2.3.11 Build & Upload Settings
1. Open `firmware/vestige_sim/vestige_sim.ino` in **Arduino IDE 2.3.11**.
2. Confirmed **Tools** settings (YD-ESP32-S3 N16R8, Espressif ESP32 package `4.0.0`):
   - **Board**: `ESP32S3 Dev Module` (`esp32:esp32:esp32s3`)
   - **Port**: `COM5` (CH343 USB-to-Serial; close Serial Monitor before connecting from VESTIGE workstation)
   - **USB CDC On Boot**: `Disabled`
   - **Upload Mode**: `UART0 / Hardware CDC`
   - **CPU Frequency**: `240MHz (WiFi)` | **Flash Mode**: `QIO 80MHz` | **Flash Size**: `16MB` | **PSRAM**: `OPI PSRAM`
   - **Partition Scheme**: Existing default 4 MB layout (~1.44 MB LittleFS) — **do not change**
   - **Erase All Flash Before Sketch Upload**: **`Disabled`** (preserves LittleFS evidence)
   - **Upload Speed**: `512000` | **Compiler Warnings**: `All`
3. Verified compilation via `arduino-cli --warnings all` with **0 errors and 0 warnings**:
   - Physical build (`VESTIGE_MOCK_HARDWARE=0`): Flash `455,101 B` (34%), RAM `59,500 B` (18%).
   - Mock build (`-DVESTIGE_MOCK_HARDWARE=1`): Flash `337,921 B` (25%), RAM `124,828 B` (38%).
