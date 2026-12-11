# Hardware Configuration & Verified Wiring (Phase C)

## 1. Confirmed Hardware Inventory
- **Microcontroller**: YD-ESP32-S3 (`2022-V1.3`, ESP32-S3 N16R8, 16 MB Flash, 8 MB OPI PSRAM, dual USB-C, CH343 USB-to-Serial on Windows `COM5` at `115200` baud).
- **Display**: 2.8-inch `KMRTM28028-SPI` TFT (`ILI9341`, 240 × 320 portrait, rotation `0`, 10 MHz SPI, `Adafruit_ILI9341` + `Adafruit_GFX`).
- **Touchscreen**: Resistive `HR2046` / `XPT2046`-compatible controller (`XPT2046_Touchscreen`, single-touch, polling mode, `T_IRQ` not connected).
- **Supporting Components**: Breadboard, jumper wires, 200-ohm resistor for TFT backlight (`3.3V -> 200 Ω -> TFT LED`), USB data cable.
- **Not Installed / Deferred**:
  - **MicroSD module** *(attempted and deferred)*: Disconnected because the ESP32 5V header did not supply the expected voltage in the USB-powered setup (exact electrical cause not conclusively verified). Replaced by internal ESP32 **LittleFS** flash storage (~1.44 MB) + laptop-side hybrid serial storage, while retaining the backend-agnostic `IStorageAdapter` interface.
  - No external RTC module, battery, or enclosure installed.

## 2. Verified Physical GPIO Wiring Table
Display and touchscreen share one SPI bus. Both chip-select pins (`GPIO 10` and `GPIO 15`) are configured as `OUTPUT` and driven `HIGH` in `setup()` before `SPI.begin(12, 13, 11, 10)`.

| Component Pin | ESP32-S3 GPIO / Rail | Notes |
|---|---|---|
| TFT VCC | `3.3V` | Power supply |
| TFT GND | `GND` | Common ground |
| TFT LED | `3.3V` via 200 Ω resistor | Always-on backlight (`tft_bl = -1`) |
| TFT CS | `GPIO 10` | Driven `HIGH` before SPI init |
| TFT RESET | `GPIO 14` | Hardware display reset |
| TFT D/C | `GPIO 9` | Data / Command select |
| TFT SDI / MOSI | `GPIO 11` | Shared SPI MOSI |
| TFT SCK | `GPIO 12` | Shared SPI SCK |
| TFT SDO / MISO | `GPIO 13` | Shared SPI MISO |
| Touch T_CS | `GPIO 15` | Driven `HIGH` before SPI init |
| Touch T_CLK | `GPIO 12` | Shared SPI SCK |
| Touch T_DIN | `GPIO 11` | Shared SPI MOSI |
| Touch T_OUT | `GPIO 13` | Shared SPI MISO |
| Touch T_IRQ | Not connected (`-1`) | Polling-based touch detection |

## 3. Observed Provisional Touch Calibration (KMRTM28028-SPI)
Measured raw coordinates: Top-Left `(3499, 3743)`, Top-Right `(502, 3725)`, Bottom-Left `(3586, 602)`, Bottom-Right `(541, 571)`, Centre `(2090, 2250)`.
- Defaults in `vestige_config.h`: `X_MIN = 522`, `X_MAX = 3543`, `Y_MIN = 587`, `Y_MAX = 3734`, `INVERT_X = true`, `INVERT_Y = true`, `SWAP_XY = false`, `TOUCH_MIN_PRESSURE_Z = 250`.
- User calibration is accessible via **Settings -> Touch Calibration** (persisted in ESP32 `Preferences` NVS) with **Settings -> Reset Calibration** to restore defaults.

## 4. Confirmed LittleFS Storage Validation
Independently tested on the physical YD-ESP32-S3 prior to Phase C firmware integration:
- `LittleFS.begin(false)` mount: **SUCCESS** (previously provisioned with `LittleFS.begin(true)`).
- Allocated LittleFS partition capacity: **`1,441,792 bytes`** (~1.44 MB — distinct from 16 MB total flash chip capacity); `8,192 bytes` used prior to test writes.
- File create, append, read, reset retention, and complete USB power-disconnect retention: **SUCCESS** (4 records retained across power disconnect, 6 records after reconnection + reset).
- **Production rule**: `LittleFsStorageAdapter` ALWAYS calls `LittleFS.begin(false)` and NEVER auto-formats on failure. Do **not** erase flash or change partition scheme when uploading.

## 5. VESTIGE Serial Protocol (`VSP/1`, 115200 baud, CH343 COM5)
- **Core commands**: `HELLO`, `STATUS`, `LIST`, `GET <name>`, `TIME <epoch_ms>`, `SELFTEST` (physical mock-mode tests passed on ESP32-S3: `HELLO`, `STATUS`, `LIST`, `SELFTEST` 5/5 vectors + genesis + final chain).
- **Phase C extensions**: `STREAM ON`, `STREAM OFF`, `END_SESSION`, `NEW_SESSION`.
- Live events are framed as `{"type":"live_event","persisted":true|false,"record":{...}}\n` and automatically suppressed during `GET` raw file transfers so binary transfers are never corrupted.

## 6. Arduino IDE 2.3.11 Upload Settings
- **Sketch**: `firmware/vestige_sim/vestige_sim.ino`
- **Board**: `ESP32S3 Dev Module` (Espressif ESP32 package `4.0.0`)
- **Port**: `COM5` (CH343 — close Arduino Serial Monitor before connecting from VESTIGE workstation!)
- **CPU Frequency**: `240 MHz` | **Flash Mode**: `QIO 80 MHz` | **Flash Size**: `16 MB` | **PSRAM**: `OPI PSRAM`
- **USB CDC On Boot**: `Disabled` | **Upload Mode**: `UART0 / Hardware CDC` | **Upload Speed**: `512000`
- **Partition Scheme**: Existing default 4 MB layout (~1.5 MB / 1.44 MB LittleFS) — **do not change**.
- **Erase All Flash Before Sketch Upload**: **`Disabled`** (preserves LittleFS evidence).

## 7. Troubleshooting
- **`COM5 is busy (Access denied)`**: Close Arduino Serial Monitor or any other terminal holding `COM5`, then click **Connect Physical Serial** in VESTIGE.
- **White or blank TFT screen**: Verify `TFT_CS (10)`, `TFT_DC (9)`, `TFT_RST (14)`, and `3.3V -> 200 Ω -> LED` wiring; ensure `Adafruit_ILI9341` is initialized at `10 MHz`.
- **LittleFS Mount Error banner on Lock screen**: Do not format blindly; inspect via `STATUS` over serial. Only run an explicit administrative recovery sketch with `LittleFS.begin(true)` after confirming no recoverable evidence is needed.
