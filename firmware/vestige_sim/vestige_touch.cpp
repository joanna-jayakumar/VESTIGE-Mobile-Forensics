#include "vestige_touch.h"
#include "vestige_session.h"

#include <math.h>
#include <stdlib.h>

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
#include <Arduino.h>
#include <SPI.h>
#include <XPT2046_Touchscreen.h>
static XPT2046_Touchscreen* g_ts = nullptr;
#endif

namespace vestige {

int32_t isqrtRound(int64_t n) {
  if (n <= 0) return 0;
  int64_t r = static_cast<int64_t>(sqrt(static_cast<double>(n)));
  while ((r + 1) * (r + 1) <= n) ++r;
  while (r * r > n) --r;
  return static_cast<int32_t>((n - r * r > r) ? (r + 1) : r);
}

static int16_t clampCoord(int32_t v, int16_t hi) {
  if (v < 0) return 0;
  if (v > hi) return hi;
  return static_cast<int16_t>(v);
}

// ---------------------------------------------------------------------------
// Hardware XPT2046 Adapter (Phase C Verified: shared SPI, T_CS = GPIO 15, polling)
// ---------------------------------------------------------------------------
#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
Xpt2046TouchAdapter::Xpt2046TouchAdapter(const HardwarePins& pins) : pins_(pins) {}

bool Xpt2046TouchAdapter::begin() {
  if (pins_.touch_cs < 0) return false;
  if (pins_.tft_cs >= 0) digitalWrite(pins_.tft_cs, HIGH);
  if (!g_ts) {
    // T_IRQ is not connected; construct in verified polling mode.
    g_ts = new XPT2046_Touchscreen(pins_.touch_cs);
  }
  ready_ = g_ts->begin(SPI);
  if (ready_) {
    g_ts->setRotation(DISPLAY_ROTATION);
  }
  return ready_;
}

bool Xpt2046TouchAdapter::readRaw(TouchSample& out, uint64_t now_ms) {
  out.time_ms = now_ms;
  out.pressed = false;
  out.pressure_z = 0;
  if (!ready_ || !g_ts) return false;
  // Ensure TFT CS is deselected before touching the shared SPI bus.
  if (pins_.tft_cs >= 0) digitalWrite(pins_.tft_cs, HIGH);
  if (pins_.sd_cs >= 0)  digitalWrite(pins_.sd_cs, HIGH);

  if (g_ts->touched()) {
    TS_Point p = g_ts->getPoint();
    out.raw_x = p.x;
    out.raw_y = p.y;
    out.pressure_z = static_cast<uint16_t>(p.z > 0 ? p.z : 0);
    // Pressure filter rejects phantom/electrical-noise touches.
    out.pressed = (out.pressure_z >= TOUCH_MIN_PRESSURE_Z) &&
                  (p.x > 50 && p.x < 4050) && (p.y > 50 && p.y < 4050);
  }
  return true;
}
#endif

// ---------------------------------------------------------------------------
// Mock Touch Adapter
// ---------------------------------------------------------------------------
bool MockTouchAdapter::pushSample(bool pressed, int16_t raw_x, int16_t raw_y, uint64_t time_ms) {
  if (count_ >= MAX_SAMPLES) return false;
  samples_[count_++] = {pressed, raw_x, raw_y, static_cast<uint16_t>(pressed ? 1000 : 0), time_ms};
  return true;
}

bool MockTouchAdapter::readRaw(TouchSample& out, uint64_t now_ms) {
  out.time_ms = now_ms;
  if (cursor_ < count_ && samples_[cursor_].time_ms <= now_ms) {
    out = samples_[cursor_++];
    return true;
  }
  out.pressed = false;
  return false;
}

// ---------------------------------------------------------------------------
// Calibration (with Preferences/NVS persistence and reset)
// ---------------------------------------------------------------------------
void TouchCalibration::resetDefaults() {
  cal_ = CalibrationData();
}

bool TouchCalibration::loadFromPrefs(IPrefsAdapter* prefs) {
  if (!prefs || !prefs->getBool("cal_set", false)) return false;
  CalibrationData c;
  c.raw_x_min = static_cast<int16_t>(prefs->getInt("cal_x0", CAL_DEFAULT_X_MIN));
  c.raw_x_max = static_cast<int16_t>(prefs->getInt("cal_x1", CAL_DEFAULT_X_MAX));
  c.raw_y_min = static_cast<int16_t>(prefs->getInt("cal_y0", CAL_DEFAULT_Y_MIN));
  c.raw_y_max = static_cast<int16_t>(prefs->getInt("cal_y1", CAL_DEFAULT_Y_MAX));
  c.invert_x  = prefs->getBool("cal_ix", CAL_DEFAULT_INVERT_X);
  c.invert_y  = prefs->getBool("cal_iy", CAL_DEFAULT_INVERT_Y);
  c.swap_xy   = prefs->getBool("cal_sw", CAL_DEFAULT_SWAP_XY);
  c.calibrated = true;
  if (abs(c.raw_x_max - c.raw_x_min) < 200 || abs(c.raw_y_max - c.raw_y_min) < 200) {
    return false;
  }
  cal_ = c;
  return true;
}

void TouchCalibration::saveToPrefs(IPrefsAdapter* prefs) const {
  if (!prefs) return;
  prefs->putInt("cal_x0", cal_.raw_x_min);
  prefs->putInt("cal_x1", cal_.raw_x_max);
  prefs->putInt("cal_y0", cal_.raw_y_min);
  prefs->putInt("cal_y1", cal_.raw_y_max);
  prefs->putBool("cal_ix", cal_.invert_x);
  prefs->putBool("cal_iy", cal_.invert_y);
  prefs->putBool("cal_sw", cal_.swap_xy);
  prefs->putBool("cal_set", cal_.calibrated);
}

void TouchCalibration::mapToScreen(int16_t raw_x, int16_t raw_y, int16_t& out_x, int16_t& out_y) const {
  int32_t rx = cal_.swap_xy ? raw_y : raw_x;
  int32_t ry = cal_.swap_xy ? raw_x : raw_y;

  int32_t span_x = cal_.raw_x_max - cal_.raw_x_min;
  int32_t span_y = cal_.raw_y_max - cal_.raw_y_min;
  if (span_x == 0) span_x = 1;
  if (span_y == 0) span_y = 1;

  int32_t sx = ((rx - cal_.raw_x_min) * (SCREEN_W - 1)) / span_x;
  int32_t sy = ((ry - cal_.raw_y_min) * (SCREEN_H - 1)) / span_y;
  if (cal_.invert_x) sx = (SCREEN_W - 1) - sx;
  if (cal_.invert_y) sy = (SCREEN_H - 1) - sy;

  out_x = clampCoord(sx, SCREEN_W - 1);
  out_y = clampCoord(sy, SCREEN_H - 1);
}

bool TouchCalibration::calibrateTwoPoint(int16_t raw_tl_x, int16_t raw_tl_y,
                                         int16_t raw_br_x, int16_t raw_br_y,
                                         int16_t margin_px) {
  int32_t adx = abs(raw_br_x - raw_tl_x);
  int32_t ady = abs(raw_br_y - raw_tl_y);
  if (adx < 200 || ady < 200) return false;

  cal_.invert_x = (raw_tl_x > raw_br_x);
  cal_.invert_y = (raw_tl_y > raw_br_y);
  cal_.swap_xy = false;

  int32_t low_x  = cal_.invert_x ? raw_br_x : raw_tl_x;
  int32_t high_x = cal_.invert_x ? raw_tl_x : raw_br_x;
  int32_t low_y  = cal_.invert_y ? raw_br_y : raw_tl_y;
  int32_t high_y = cal_.invert_y ? raw_tl_y : raw_br_y;

  int32_t eff_w = (SCREEN_W - 1) - 2 * margin_px;
  int32_t eff_h = (SCREEN_H - 1) - 2 * margin_px;
  cal_.raw_x_min = static_cast<int16_t>(low_x  - (adx * margin_px) / eff_w);
  cal_.raw_x_max = static_cast<int16_t>(high_x + (adx * margin_px) / eff_w);
  cal_.raw_y_min = static_cast<int16_t>(low_y  - (ady * margin_px) / eff_h);
  cal_.raw_y_max = static_cast<int16_t>(high_y + (ady * margin_px) / eff_h);
  cal_.calibrated = true;
  return true;
}

void TouchCalibration::screenToRaw(int16_t sx, int16_t sy, int16_t& out_rx, int16_t& out_ry) const {
  int32_t x = cal_.invert_x ? ((SCREEN_W - 1) - sx) : sx;
  int32_t y = cal_.invert_y ? ((SCREEN_H - 1) - sy) : sy;
  int32_t rx = cal_.raw_x_min + (x * (cal_.raw_x_max - cal_.raw_x_min)) / (SCREEN_W - 1);
  int32_t ry = cal_.raw_y_min + (y * (cal_.raw_y_max - cal_.raw_y_min)) / (SCREEN_H - 1);
  if (cal_.swap_xy) { out_rx = static_cast<int16_t>(ry); out_ry = static_cast<int16_t>(rx); }
  else              { out_rx = static_cast<int16_t>(rx); out_ry = static_cast<int16_t>(ry); }
}

// ---------------------------------------------------------------------------
// Gesture Engine (with release-debounce anti-chatter)
// ---------------------------------------------------------------------------
GestureEngine::GestureEngine(ITouchAdapter* adapter, const TouchCalibration* cal,
                             const GestureThresholds& thresh)
    : adapter_(adapter), cal_(cal), thresh_(thresh) {}

bool GestureEngine::poll(uint64_t now_ms, GestureEvent& out_gesture) {
  TouchSample s;
  bool got = adapter_ && adapter_->readRaw(s, now_ms);
  int16_t sx = 0, sy = 0;
  if (got && s.pressed) {
    last_pressed_raw_ = s;
    if (cal_) cal_->mapToScreen(s.raw_x, s.raw_y, sx, sy);
  }
  return processSample(got && s.pressed, sx, sy, got ? s.time_ms : now_ms, out_gesture);
}

GestureEvent GestureEngine::classifyRelease(int16_t x1, int16_t y1, uint64_t end_ms) const {
  GestureEvent g;
  g.x0 = x0_;
  g.y0 = y0_;
  g.x1 = x1;
  g.y1 = y1;
  g.start_ms = start_ms_;
  g.end_ms = end_ms;
  g.duration_ms = (end_ms >= start_ms_) ? static_cast<int32_t>(end_ms - start_ms_) : 0;
  g.dx = static_cast<int32_t>(x1) - static_cast<int32_t>(x0_);
  g.dy = static_cast<int32_t>(y1) - static_cast<int32_t>(y0_);
  g.distance_px = isqrtRound(static_cast<int64_t>(g.dx) * g.dx + static_cast<int64_t>(g.dy) * g.dy);
  g.path_length_px = path_len_;
  int32_t denom = (g.duration_ms > 0) ? g.duration_ms : 1;
  g.speed_pxps = static_cast<int32_t>((static_cast<int64_t>(g.distance_px) * 1000LL) / denom);

  if (static_cast<uint32_t>(g.duration_ms) < thresh_.debounce_ms) {
    g.type = GestureType::NONE;
    return g;
  }

  if (g.distance_px <= thresh_.tap_max_move_px) {
    g.type = (static_cast<uint32_t>(g.duration_ms) >= thresh_.long_press_ms)
                 ? GestureType::LONG_PRESS
                 : GestureType::TAP;
    g.has_direction = false;
    return g;
  }

  double rad = atan2(static_cast<double>(g.dy), static_cast<double>(g.dx));
  int32_t deg = static_cast<int32_t>(lround(rad * 180.0 / 3.14159265358979323846)) % 360;
  if (deg < 0) deg += 360;
  g.has_direction = true;
  g.direction_deg = deg;

  if (g.distance_px >= thresh_.swipe_min_dist_px &&
      static_cast<uint32_t>(g.duration_ms) <= thresh_.swipe_max_ms) {
    if (abs(g.dx) >= abs(g.dy)) {
      g.type = (g.dx > 0) ? GestureType::SWIPE_RIGHT : GestureType::SWIPE_LEFT;
    } else {
      g.type = (g.dy > 0) ? GestureType::SWIPE_DOWN : GestureType::SWIPE_UP;
    }
  } else if (g.distance_px >= thresh_.drag_min_dist_px) {
    g.type = GestureType::DRAG;
  } else {
    g.type = GestureType::TAP;
    g.has_direction = false;
  }
  return g;
}

bool GestureEngine::finalizeRelease(uint64_t release_ms, GestureEvent& out_gesture) {
  active_ = false;
  release_pending_ = false;
  GestureEvent g = classifyRelease(last_x_, last_y_, release_ms);
  if (g.type == GestureType::NONE) return false;

  if (g.type == GestureType::TAP) {
    if (has_pending_tap_) {
      int32_t ddx = g.x0 - pending_tap_.x0;
      int32_t ddy = g.y0 - pending_tap_.y0;
      int32_t ddist = isqrtRound(static_cast<int64_t>(ddx) * ddx + static_cast<int64_t>(ddy) * ddy);
      uint64_t gap = (g.start_ms >= pending_tap_.end_ms) ? (g.start_ms - pending_tap_.end_ms) : 0;
      if (gap <= thresh_.double_tap_gap_ms && ddist <= thresh_.double_tap_dist_px) {
        g.type = GestureType::DOUBLE_TAP;
        g.start_ms = pending_tap_.start_ms;
        g.duration_ms = static_cast<int32_t>(g.end_ms - g.start_ms);
        g.x0 = pending_tap_.x0;
        g.y0 = pending_tap_.y0;
        g.dx = g.x1 - g.x0;
        g.dy = g.y1 - g.y0;
        g.distance_px = isqrtRound(static_cast<int64_t>(g.dx) * g.dx + static_cast<int64_t>(g.dy) * g.dy);
        g.speed_pxps = static_cast<int32_t>((static_cast<int64_t>(g.distance_px) * 1000LL) /
                                            (g.duration_ms > 0 ? g.duration_ms : 1));
        has_pending_tap_ = false;
        out_gesture = g;
        return true;
      }
      out_gesture = pending_tap_;
      pending_tap_ = g;
      return true;
    }
    has_pending_tap_ = true;
    pending_tap_ = g;
    return false;
  }

  has_pending_tap_ = false;
  out_gesture = g;
  return true;
}

bool GestureEngine::processSample(bool pressed, int16_t sx, int16_t sy, uint64_t now_ms,
                                  GestureEvent& out_gesture) {
  if (!active_ && !pressed && has_pending_tap_) {
    if (now_ms >= pending_tap_.end_ms &&
        (now_ms - pending_tap_.end_ms) > thresh_.double_tap_gap_ms) {
      out_gesture = pending_tap_;
      has_pending_tap_ = false;
      return true;
    }
  }

  if (pressed) {
    release_pending_ = false;
    if (!active_) {
      active_ = true;
      x0_ = last_x_ = sx;
      y0_ = last_y_ = sy;
      start_ms_ = now_ms;
      path_len_ = 0;
    } else {
      int32_t step_dx = sx - last_x_;
      int32_t step_dy = sy - last_y_;
      path_len_ += isqrtRound(static_cast<int64_t>(step_dx) * step_dx +
                              static_cast<int64_t>(step_dy) * step_dy);
      last_x_ = sx;
      last_y_ = sy;
    }
    return false;
  }

  if (active_ && !pressed) {
    // Release-debounce immunity: brief contact drops (< release_debounce_ms) during a
    // sustained resistive press do not split one touch into duplicate gestures.
    if (thresh_.release_debounce_ms == 0) {
      return finalizeRelease(now_ms, out_gesture);
    }
    if (!release_pending_) {
      release_pending_ = true;
      release_start_ms_ = now_ms;
      return false;
    }
    if (now_ms >= release_start_ms_ && (now_ms - release_start_ms_) >= thresh_.release_debounce_ms) {
      return finalizeRelease(release_start_ms_, out_gesture);
    }
  }

  return false;
}

}  // namespace vestige
