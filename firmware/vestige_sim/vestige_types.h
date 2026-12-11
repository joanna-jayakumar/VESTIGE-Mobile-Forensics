#pragma once
/**
 * Fixed-width C++ data structures mirroring VESTIGE Evidence Schema v1.0.
 * Zero dynamic heap allocation inside evidence records to prevent fragmentation
 * on long-running ESP32-S3 sessions.
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "vestige_config.h"

namespace vestige {

static constexpr size_t STR_CAP = 97;   // 96 ASCII chars + NUL (schema limit)
static constexpr size_t HASH_CAP = 65;  // 64 lowercase hex chars + NUL

inline void copyStr(char* dst, size_t cap, const char* src) {
  if (!dst || cap == 0) return;
  if (!src) {
    dst[0] = '\0';
    return;
  }
  size_t n = 0;
  while (src[n] != '\0' && n + 1 < cap) {
    dst[n] = src[n];
    ++n;
  }
  dst[n] = '\0';
}

enum class GestureType : uint8_t {
  NONE = 0,
  TAP,
  DOUBLE_TAP,
  LONG_PRESS,
  SWIPE_UP,
  SWIPE_DOWN,
  SWIPE_LEFT,
  SWIPE_RIGHT,
  DRAG
};

inline const char* gestureName(GestureType g) {
  switch (g) {
    case GestureType::TAP:         return "TAP";
    case GestureType::DOUBLE_TAP:  return "DOUBLE_TAP";
    case GestureType::LONG_PRESS:  return "LONG_PRESS";
    case GestureType::SWIPE_UP:    return "SWIPE_UP";
    case GestureType::SWIPE_DOWN:  return "SWIPE_DOWN";
    case GestureType::SWIPE_LEFT:  return "SWIPE_LEFT";
    case GestureType::SWIPE_RIGHT: return "SWIPE_RIGHT";
    case GestureType::DRAG:        return "DRAG";
    default:                       return nullptr;
  }
}

struct TouchSample {
  bool     pressed = false;
  int16_t  raw_x   = 0;
  int16_t  raw_y   = 0;
  uint16_t pressure_z = 0;
  uint64_t time_ms = 0;
};

struct CalibrationData {
  // Provisional measured defaults for 2.8" KMRTM28028-SPI XPT2046 touchscreen
  int16_t raw_x_min = CAL_DEFAULT_X_MIN;
  int16_t raw_x_max = CAL_DEFAULT_X_MAX;
  int16_t raw_y_min = CAL_DEFAULT_Y_MIN;
  int16_t raw_y_max = CAL_DEFAULT_Y_MAX;
  bool    swap_xy   = CAL_DEFAULT_SWAP_XY;
  bool    invert_x  = CAL_DEFAULT_INVERT_X;
  bool    invert_y  = CAL_DEFAULT_INVERT_Y;
  bool    calibrated = false;
};

struct GestureEvent {
  GestureType type = GestureType::NONE;
  int16_t  x0 = 0;
  int16_t  y0 = 0;
  int16_t  x1 = 0;
  int16_t  y1 = 0;
  uint64_t start_ms = 0;
  uint64_t end_ms = 0;
  int32_t  duration_ms = 0;
  int32_t  dx = 0;
  int32_t  dy = 0;
  int32_t  distance_px = 0;     // Straight-line Euclidean displacement (logged in schema)
  int32_t  path_length_px = 0;  // Cumulative travelled path length (diagnostic distinction)
  bool     has_direction = false;
  int32_t  direction_deg = 0;   // 0=right, 90=down, 180=left, 270=up
  int32_t  speed_pxps = 0;      // floor(distance_px * 1000 / max(duration_ms, 1))
};

/**
 * Exact 30-field VESTIGE Schema v1.0 evidence event record.
 */
struct EvidenceEvent {
  char     schema_version[8];
  char     device_id[STR_CAP];
  char     firmware_version[STR_CAP];
  char     session_id[STR_CAP];
  int32_t  boot_id;
  char     event_id[STR_CAP];
  int32_t  seq;
  bool     has_utc_ms;
  int64_t  utc_ms;
  int64_t  uptime_ms;
  char     ts_source[16];     // "ntp" | "host_sync" | "none"
  char     clock_sync[16];    // "synced" | "unsynced"
  char     event_type[32];
  char     app[24];
  char     prev_screen[STR_CAP];  // empty => null
  char     screen[STR_CAP];       // empty => null
  char     action[STR_CAP];       // empty => null
  bool     has_touch;
  int32_t  touch_x0;
  int32_t  touch_y0;
  int32_t  touch_x1;
  int32_t  touch_y1;
  char     gesture[16];           // empty => null
  int32_t  duration_ms;
  int32_t  distance_px;
  bool     has_direction_deg;
  int32_t  direction_deg;
  int32_t  speed_pxps;
  char     object_id[STR_CAP];    // empty => null
  char     outcome[16];           // empty => null
  char     detail[STR_CAP];       // empty => null
  char     prev_hash[HASH_CAP];
  char     hash[HASH_CAP];

  void clear() {
    memset(this, 0, sizeof(*this));
    copyStr(schema_version, sizeof(schema_version), "1.0");
  }
};

enum class StorageHealth : uint8_t {
  OK = 0,
  LOW_SPACE,
  DEGRADED_BUFFERING,
  STOPPED_ERROR
};

inline const char* storageHealthLabel(StorageHealth h) {
  switch (h) {
    case StorageHealth::OK:                 return "ok";
    case StorageHealth::LOW_SPACE:          return "low";
    case StorageHealth::DEGRADED_BUFFERING: return "degraded";
    case StorageHealth::STOPPED_ERROR:      return "stopped";
    default:                                return "stopped";
  }
}

struct StorageInfo {
  bool          mounted = false;
  bool          is_mock = false;
  bool          full_stopped = false;
  StorageHealth health = StorageHealth::STOPPED_ERROR;
  uint64_t      total_bytes = 0;
  uint64_t      used_bytes = 0;
  uint64_t      free_bytes = 0;
  uint32_t      queued_events = 0;
  uint32_t      dropped_events = 0;
  uint32_t      write_errors = 0;
  char          backend_name[16];
  char          last_error[64];
};

struct FileEntry {
  char     name[64];
  uint32_t size_bytes;
  char     sha256[HASH_CAP];
};

}  // namespace vestige
