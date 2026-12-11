/**
 * VESTIGE — Mobile Interaction Forensics
 * Embedded Mobile Interaction Evidence Simulator (YD-ESP32-S3 N16R8, Arduino C++)
 *
 * Phase C Verified Physical Hardware (default build: VESTIGE_MOCK_HARDWARE = 0):
 *   - Shared SPI: SCK=12, MISO=13, MOSI=11
 *   - Display:    2.8" ILI9341 (Adafruit_ILI9341, 10 MHz, CS=10, DC=9, RST=14, rot=0)
 *   - Touch:      HR2046/XPT2046 (T_CS=15, polling, T_IRQ unused)
 *   - Storage:    Internal LittleFS mounted with LittleFS.begin(false) (no auto-format)
 *   - Serial:     CH343 USB-to-Serial (115200 baud, VSP/1 protocol)
 *
 * To build hardware-independent mock mode for automated tests, pass -DVESTIGE_MOCK_HARDWARE=1.
 */
#include <Arduino.h>
#include <SPI.h>

#include "vestige_config.h"
#include "vestige_types.h"
#include "vestige_clock.h"
#include "vestige_crypto.h"
#include "vestige_storage.h"
#include "vestige_session.h"
#include "vestige_touch.h"
#include "vestige_display.h"
#include "vestige_apps.h"
#include "vestige_serial.h"
#include "vestige_selftest.h"

using namespace vestige;

class ArduinoSerialChannel : public ISerialChannel {
 public:
  bool available() override { return Serial.available() > 0; }
  int  readByte() override { return Serial.read(); }
  size_t writeBytes(const uint8_t* data, size_t len) override { return Serial.write(data, len); }
};

static HardwarePins          g_pins;
static ClockManager          g_clock;
static TouchCalibration      g_calib;
static ArduinoSerialChannel  g_serial_ch;

#if VESTIGE_MOCK_HARDWARE
static MockStorageAdapter           g_storage_adapter;
static MockPrefsAdapter             g_prefs_adapter;
static MockTouchAdapter             g_touch_adapter;
static MockDisplayAdapter           g_display_adapter;
#else
static LittleFsStorageAdapter       g_storage_adapter;
static EspPrefsAdapter              g_prefs_adapter;
static Xpt2046TouchAdapter          g_touch_adapter(g_pins);
static AdafruitIli9341DisplayAdapter g_display_adapter(g_pins);
#endif

static StorageManager        g_storage(&g_storage_adapter);
static SessionManager        g_session(&g_clock, &g_storage, &g_prefs_adapter);
static GestureEngine         g_gesture(&g_touch_adapter, &g_calib);
static UiRenderer            g_ui(&g_display_adapter);
static PhoneAppController    g_app(&g_session, &g_clock, &g_storage, &g_ui, &g_calib, &g_prefs_adapter);
static VspSerialHandler      g_vsp(&g_serial_ch, &g_session, &g_clock, &g_storage);

static uint32_t g_last_status_ms = 0;
static uint32_t g_boot_start_ms = 0;
static bool     g_boot_splash_active = true;

void setup() {
  Serial.begin(VSP_BAUD);
  g_clock.begin(millis());

#if !VESTIGE_MOCK_HARDWARE
  // CRITICAL: Drive both shared-SPI chip-select pins HIGH before SPI.begin()
  pinMode(g_pins.tft_cs, OUTPUT);
  digitalWrite(g_pins.tft_cs, HIGH);
  pinMode(g_pins.touch_cs, OUTPUT);
  digitalWrite(g_pins.touch_cs, HIGH);
  SPI.begin(g_pins.spi_sck, g_pins.spi_miso, g_pins.spi_mosi, g_pins.tft_cs);
#endif

  g_display_adapter.begin();
  g_touch_adapter.begin();

  // Mount LittleFS with LittleFS.begin(false) -- never auto-formats preserved evidence.
  bool fs_ok = g_storage.begin();

  // Load persisted touch calibration from Preferences (falls back to measured defaults).
  g_prefs_adapter.begin();
  g_calib.loadFromPrefs(&g_prefs_adapter);

  // Run embedded cross-language SHA-256 self-test (no unsolicited serial output).
  SelfTestReport st = runCryptoSelfTest();
  g_vsp.setSelfTestPassed(st.all_passed());

  // Wire hybrid live-event callback (inactive until workstation sends STREAM ON).
  g_session.setLiveCallback(&VspSerialHandler::liveCallbackTrampoline, &g_vsp);

  // Start a new forensic session (records SESSION_START and any RESTART_DETECTED).
  if (fs_ok) {
    g_session.startSession();
  }

  // Show non-blocking boot screen briefly before entering Lock screen.
  g_ui.drawBootScreen(g_session.deviceId(), FIRMWARE_VERSION, fs_ok, st.all_passed());
  g_boot_start_ms = millis();
  g_boot_splash_active = true;
}

void loop() {
  uint32_t now32 = millis();
  uint64_t now64 = g_clock.update(now32);

  // 1. Always service VSP/1 USB serial protocol (non-blocking, even during boot splash)
  g_vsp.poll();
  g_app.setStreamingIndicator(g_vsp.isStreaming());

  // 2. Exit boot splash after 1500 ms into the Lock screen
  if (g_boot_splash_active) {
    if (static_cast<uint32_t>(now32 - g_boot_start_ms) >= 1500) {
      g_boot_splash_active = false;
      g_app.begin();
      g_app.renderIfNeeded();
    }
    return;
  }

  // 3. Poll resistive touch & gesture classifier (non-blocking)
  GestureEvent g;
  if (g_gesture.poll(now64, g)) {
    const TouchSample& raw = g_gesture.lastPressedRaw();
    g_app.handleGesture(g, &raw);
  }

  // 4. Refresh status bar once per second without expensive full-screen redraws
  if (static_cast<uint32_t>(now32 - g_last_status_ms) >= 1000) {
    g_last_status_ms = now32;
    g_app.markStatusDirty();
  }

  // 5. Redraw dirty UI regions
  g_app.renderIfNeeded();
}
