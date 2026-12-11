#pragma once
/**
 * VESTIGE Resistive Single-Touch Acquisition, Calibration & Gesture Engine
 *
 * Phase C Hardware (Verified):
 *   - HR2046 / XPT2046 resistive single-touch controller on shared SPI bus (T_CS = GPIO 15).
 *   - Polling mode (T_IRQ not connected); TFT CS (GPIO 10) driven HIGH before touch reads.
 *   - Pressure threshold filtering (TOUCH_MIN_PRESSURE_Z = 250) + release debounce to
 *     prevent duplicate triggers from a single sustained touch.
 *   - Persistent calibration via Preferences/NVS + calibration reset to provisional defaults.
 */
#include <stddef.h>
#include <stdint.h>
#include "vestige_config.h"
#include "vestige_types.h"

namespace vestige {

class IPrefsAdapter;

// Integer rounded square root matching Python synthetic.py isqrt_round().
int32_t isqrtRound(int64_t n);

class ITouchAdapter {
 public:
  virtual ~ITouchAdapter() = default;
  virtual bool begin() = 0;
  virtual bool readRaw(TouchSample& out, uint64_t now_ms) = 0;
};

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
class Xpt2046TouchAdapter : public ITouchAdapter {
 public:
  explicit Xpt2046TouchAdapter(const HardwarePins& pins);
  bool begin() override;
  bool readRaw(TouchSample& out, uint64_t now_ms) override;

 private:
  HardwarePins pins_;
  bool ready_ = false;
};
#endif

/**
 * Deterministic mock touch adapter that replays scripted touch sequences.
 */
class MockTouchAdapter : public ITouchAdapter {
 public:
  static constexpr size_t MAX_SAMPLES = 128;

  bool begin() override { return true; }
  bool readRaw(TouchSample& out, uint64_t now_ms) override;

  void clear() { count_ = 0; cursor_ = 0; }
  bool pushSample(bool pressed, int16_t raw_x, int16_t raw_y, uint64_t time_ms);
  size_t remaining() const { return (cursor_ < count_) ? (count_ - cursor_) : 0; }

 private:
  TouchSample samples_[MAX_SAMPLES];
  size_t      count_ = 0;
  size_t      cursor_ = 0;
};

class TouchCalibration {
 public:
  void set(const CalibrationData& data) { cal_ = data; }
  const CalibrationData& get() const { return cal_; }

  // Restore provisional measured defaults (X:522..3543, Y:587..3734, invert X & Y).
  void resetDefaults();

  // Persist / restore calibration using Preferences (NVS).
  bool loadFromPrefs(IPrefsAdapter* prefs);
  void saveToPrefs(IPrefsAdapter* prefs) const;

  // Map raw ADC coordinates to calibrated screen coordinates (0..SCREEN_W-1, 0..SCREEN_H-1).
  void mapToScreen(int16_t raw_x, int16_t raw_y, int16_t& out_x, int16_t& out_y) const;

  // Compute linear calibration from two opposite corner touches (handles inverted axes cleanly).
  bool calibrateTwoPoint(int16_t raw_tl_x, int16_t raw_tl_y,
                         int16_t raw_br_x, int16_t raw_br_y,
                         int16_t margin_px = 20);

  // Convert screen coordinates back to raw ADC coordinates (for mock test scripting).
  void screenToRaw(int16_t sx, int16_t sy, int16_t& out_rx, int16_t& out_ry) const;

 private:
  CalibrationData cal_;
};

class GestureEngine {
 public:
  GestureEngine(ITouchAdapter* adapter, const TouchCalibration* cal,
                const GestureThresholds& thresh = GestureThresholds());

  void setThresholds(const GestureThresholds& t) { thresh_ = t; }
  const GestureThresholds& thresholds() const { return thresh_; }

  // Non-blocking poll. Returns true and populates out_gesture when a gesture completes.
  bool poll(uint64_t now_ms, GestureEvent& out_gesture);

  // Feed a pre-calibrated screen coordinate sample directly (useful for unit tests).
  bool processSample(bool pressed, int16_t sx, int16_t sy, uint64_t now_ms, GestureEvent& out_gesture);

  bool isPressed() const { return active_; }
  const TouchSample& lastPressedRaw() const { return last_pressed_raw_; }

 private:
  ITouchAdapter*          adapter_;
  const TouchCalibration* cal_;
  GestureThresholds       thresh_;

  bool        active_ = false;
  bool        release_pending_ = false;
  uint64_t    release_start_ms_ = 0;
  int16_t     x0_ = 0, y0_ = 0;
  int16_t     last_x_ = 0, last_y_ = 0;
  uint64_t    start_ms_ = 0;
  int32_t     path_len_ = 0;
  TouchSample last_pressed_raw_;

  // Pending single tap awaiting double-tap window expiry (non-blocking)
  bool         has_pending_tap_ = false;
  GestureEvent pending_tap_;

  GestureEvent classifyRelease(int16_t x1, int16_t y1, uint64_t end_ms) const;
  bool finalizeRelease(uint64_t release_ms, GestureEvent& out_gesture);
};

}  // namespace vestige
