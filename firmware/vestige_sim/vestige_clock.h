#pragma once
/**
 * VESTIGE Clock & Monotonic Uptime Manager (No External RTC Required)
 *
 * - Tracks 64-bit monotonic uptime (survives 32-bit millis() rollover at ~49.7 days).
 * - Never fabricates UTC calendar timestamps when unsynchronised.
 * - Supports host USB serial sync (VSP/1 TIME <utc_ms>) and optional Wi-Fi NTP.
 * - Records clock correction deltas when UTC is adjusted after initial sync.
 */
#include <stdint.h>

namespace vestige {

enum class TimeSource : uint8_t {
  NONE = 0,
  HOST_SYNC,
  NTP
};

class ClockManager {
 public:
  void begin(uint32_t initial_millis = 0);

  // Call regularly from loop() with millis() (or synthetic clock in mock/test mode).
  uint64_t update(uint32_t now_millis);
  uint64_t uptimeMs() const { return uptime_ms_; }

  bool isSynced() const { return synced_; }
  const char* syncLabel() const { return synced_ ? "synced" : "unsynced"; }
  const char* sourceLabel() const;

  // Compute current UTC ms if synced; returns false without writing out_utc_ms if unsynced.
  bool currentUtcMs(int64_t& out_utc_ms) const;

  // Apply external UTC synchronization. Writes correction delta (0 on first sync) into out_delta_ms.
  void applySync(int64_t utc_ms, TimeSource source, int64_t& out_delta_ms);

  // Reset sync state (e.g., on reboot simulation).
  void clearSync();

 private:
  uint32_t   last_raw_ms_ = 0;
  uint64_t   uptime_ms_ = 0;
  bool       synced_ = false;
  int64_t    utc_offset_ms_ = 0;
  TimeSource source_ = TimeSource::NONE;
};

}  // namespace vestige
