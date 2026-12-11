#pragma once
/**
 * VESTIGE Mobile Interaction Forensics -- Centralized Hardware & Firmware Config
 *
 * Phase C Confirmed Hardware:
 *   - MCU:        YD-ESP32-S3 (2022-V1.3, ESP32-S3 N16R8, 16MB Flash, 8MB OPI PSRAM)
 *   - Serial:     CH343 USB-to-Serial (COM5, 115200 baud; USB CDC On Boot: Disabled)
 *   - Display:    2.8" KMRTM28028-SPI TFT (ILI9341, 240x320, rotation 0, 10 MHz SPI)
 *                 Backlight LED wired to 3.3V through 200-ohm resistor (always on)
 *   - Touch:      HR2046/XPT2046 resistive single-touch (polling; T_IRQ not connected)
 *   - Storage:    Internal LittleFS partition (~1.44 MB; microSD deferred/disconnected)
 *
 * Build Modes:
 *   - Physical hardware (default for Arduino IDE upload):
 *       VESTIGE_MOCK_HARDWARE = 0, VESTIGE_HARDWARE_VERIFIED = 1
 *   - Hardware-independent mock mode (automated tests):
 *       Compile with -DVESTIGE_MOCK_HARDWARE=1
 */
#include <stddef.h>
#include <stdint.h>

// ---------------------------------------------------------------------------
// Hardware Mode & Compile-Time Safeguard
// ---------------------------------------------------------------------------
#ifndef VESTIGE_MOCK_HARDWARE
#define VESTIGE_MOCK_HARDWARE 0
#endif

// Confirmed during Phase C physical hardware verification (YD-ESP32-S3 + ILI9341 + XPT2046 + LittleFS).
// Safety guard below still blocks physical builds if VESTIGE_HARDWARE_VERIFIED is explicitly disabled.
#ifndef VESTIGE_HARDWARE_VERIFIED
#define VESTIGE_HARDWARE_VERIFIED 1
#endif

#if (VESTIGE_MOCK_HARDWARE == 0) && (!defined(VESTIGE_HARDWARE_VERIFIED) || (VESTIGE_HARDWARE_VERIFIED == 0))
#error "VESTIGE SAFETY GUARD: Physical hardware mode enabled without VESTIGE_HARDWARE_VERIFIED=1. Verify GPIO pinouts and voltages in vestige_config.h before compiling for real hardware."
#endif

// Optional Wi-Fi NTP time sync (disabled by default; never hardcode credentials).
#ifndef VESTIGE_ENABLE_WIFI_NTP
#define VESTIGE_ENABLE_WIFI_NTP 0
#endif

// Never enable diagnostic prints on the VSP/1 USB serial port during normal use.
#ifndef VESTIGE_DIAG_SERIAL
#define VESTIGE_DIAG_SERIAL 0
#endif

namespace vestige {

// ---------------------------------------------------------------------------
// Identity & Protocol Constants (matches dashboard/services/schema.py & device.py)
// ---------------------------------------------------------------------------
static constexpr const char* SCHEMA_VERSION = "1.0";
static constexpr const char* CANONICAL_TAG  = "VESTIGE-EVT/1";
static constexpr const char* GENESIS_TAG    = "VESTIGE-GENESIS/1";
static constexpr const char* VSP_PROTOCOL   = "VSP/1";
static constexpr uint32_t    VSP_BAUD       = 115200;

#if VESTIGE_MOCK_HARDWARE
static constexpr const char* DEFAULT_DEVICE_ID   = "VSTG-FW-MOCK-01";
static constexpr const char* FIRMWARE_VERSION    = "fw-1.0.0-mock";
#else
static constexpr const char* DEFAULT_DEVICE_ID   = "VSTG-ESP32S3-01";
static constexpr const char* FIRMWARE_VERSION    = "fw-1.0.0-esp32s3";
#endif

// ---------------------------------------------------------------------------
// Display Geometry (240x320 portrait, origin top-left, rotation 0)
// ---------------------------------------------------------------------------
static constexpr int16_t SCREEN_W = 240;
static constexpr int16_t SCREEN_H = 320;
static constexpr uint8_t DISPLAY_ROTATION = 0;

// ---------------------------------------------------------------------------
// Parchment & Burgundy Palette converted to 16-bit RGB565
//   RGB565 = ((R & 0xF8) << 8) | ((G & 0xFC) << 3) | (B >> 3)
// ---------------------------------------------------------------------------
static constexpr uint16_t COL_PARCHMENT  = 0xF79D;  // #F4F0E9
static constexpr uint16_t COL_SURFACE    = 0xFFFE;  // #FFFCF7
static constexpr uint16_t COL_PANEL      = 0xEF1B;  // #EAE4DB
static constexpr uint16_t COL_BURGUNDY   = 0x79E9;  // #783D49
static constexpr uint16_t COL_ESPRESSO   = 0x3145;  // #30282A
static constexpr uint16_t COL_BAR_BG     = 0x20E3;  // #261D1F
static constexpr uint16_t COL_BORDER     = 0xDEB9;  // #DDD5CA
static constexpr uint16_t COL_MUTED      = 0x734C;  // #756B65
static constexpr uint16_t COL_SELECTED   = 0xE69A;  // #E6D3D6
static constexpr uint16_t COL_VERIFIED   = 0x436A;  // #426C51
static constexpr uint16_t COL_WARNING    = 0xA3C6;  // #A47936
static constexpr uint16_t COL_FAILURE    = 0xB208;  // #B34242
static constexpr uint16_t COL_INFO       = 0x5370;  // #526E86

// ---------------------------------------------------------------------------
// Verified Physical GPIO Configuration (YD-ESP32-S3 + KMRTM28028-SPI TFT + XPT2046)
// Display and touchscreen share one SPI bus; both CS lines are driven HIGH before init.
// ---------------------------------------------------------------------------
static constexpr int8_t PIN_UNASSIGNED = -1;

struct HardwarePins {
  // Shared SPI Bus (verified)
  int8_t spi_sck   = 12;              // TFT SCK & Touch T_CLK
  int8_t spi_mosi  = 11;              // TFT SDI/MOSI & Touch T_DIN
  int8_t spi_miso  = 13;              // TFT SDO/MISO & Touch T_OUT

  // 2.8" ILI9341 TFT Display (verified)
  int8_t tft_cs    = 10;              // TFT CS
  int8_t tft_dc    = 9;               // TFT D/C
  int8_t tft_rst   = 14;              // TFT RESET
  int8_t tft_bl    = PIN_UNASSIGNED;  // TFT LED wired to 3.3V via 200-ohm resistor

  // HR2046 / XPT2046 Resistive Touch Controller (verified, polling mode)
  int8_t touch_cs  = 15;              // Touch T_CS
  int8_t touch_irq = PIN_UNASSIGNED;  // Touch T_IRQ not connected

  // MicroSD module disconnected / deferred (LittleFS internal flash used instead)
  int8_t sd_cs     = PIN_UNASSIGNED;

  // Conservative independently verified SPI frequencies (Hz)
  uint32_t tft_spi_hz   = 10000000;   // 10 MHz verified with Adafruit_ILI9341
  uint32_t touch_spi_hz =  2000000;
};

// ---------------------------------------------------------------------------
// Provisional Physical Calibration Defaults (Observed on KMRTM28028-SPI)
// Persistent user overrides are stored in ESP32 Preferences (NVS).
// ---------------------------------------------------------------------------
static constexpr int16_t  CAL_DEFAULT_X_MIN     = 522;
static constexpr int16_t  CAL_DEFAULT_X_MAX     = 3543;
static constexpr int16_t  CAL_DEFAULT_Y_MIN     = 587;
static constexpr int16_t  CAL_DEFAULT_Y_MAX     = 3734;
static constexpr bool     CAL_DEFAULT_INVERT_X  = true;
static constexpr bool     CAL_DEFAULT_INVERT_Y  = true;
static constexpr bool     CAL_DEFAULT_SWAP_XY   = false;
static constexpr uint16_t TOUCH_MIN_PRESSURE_Z  = 250;  // Minimum XPT2046 Z to accept contact

// ---------------------------------------------------------------------------
// Provisional Gesture Classification Thresholds
// ---------------------------------------------------------------------------
struct GestureThresholds {
  uint32_t debounce_ms        = 25;   // Minimum contact duration to ignore resistive bounce
  uint32_t release_debounce_ms = 35;  // Brief release glitch immunity during sustained press
  uint32_t long_press_ms      = 550;  // Hold duration for LONG_PRESS
  uint32_t double_tap_gap_ms  = 320;  // Max gap between two taps for DOUBLE_TAP
  int16_t  double_tap_dist_px = 26;   // Max distance between two tap centres
  int16_t  tap_max_move_px    = 16;   // Max displacement still classified as TAP/LONG_PRESS
  int16_t  swipe_min_dist_px  = 36;   // Minimum displacement for directional SWIPE
  uint32_t swipe_max_ms       = 550;  // Faster than this -> SWIPE; slower -> DRAG
  int16_t  drag_min_dist_px   = 17;   // Minimum displacement for DRAG
};

// ---------------------------------------------------------------------------
// Storage & Buffering Limits (LittleFS ~1.44 MB partition; bounded RAM)
// ---------------------------------------------------------------------------
static constexpr size_t   EVENT_QUEUE_CAP           = 16;     // Bounded retry ring buffer
static constexpr size_t   CANONICAL_BUF_CAP         = 1536;   // Max canonical byte length
static constexpr size_t   JSONL_BUF_CAP             = 2048;   // Max single JSONL line length
static constexpr uint32_t FLUSH_EVERY_N_EVENTS      = 1;      // Flush every record for power-loss safety
static constexpr uint32_t LOW_STORAGE_WARN_BYTES    = 131072; // 128 KB low-space warning
static constexpr uint32_t STOP_RECORDING_FREE_BYTES = 32768;  // 32 KB reserved; stop normal logging here

}  // namespace vestige
