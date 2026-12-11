#include "vestige_clock.h"

namespace vestige {

void ClockManager::begin(uint32_t initial_millis) {
  last_raw_ms_ = initial_millis;
  uptime_ms_ = initial_millis;
  synced_ = false;
  utc_offset_ms_ = 0;
  source_ = TimeSource::NONE;
}

uint64_t ClockManager::update(uint32_t now_millis) {
  // Unsigned subtraction handles 32-bit wraparound cleanly.
  uint32_t delta = static_cast<uint32_t>(now_millis - last_raw_ms_);
  last_raw_ms_ = now_millis;
  uptime_ms_ += delta;
  return uptime_ms_;
}

const char* ClockManager::sourceLabel() const {
  if (!synced_) return "none";
  switch (source_) {
    case TimeSource::HOST_SYNC: return "host_sync";
    case TimeSource::NTP:       return "ntp";
    default:                    return "none";
  }
}

bool ClockManager::currentUtcMs(int64_t& out_utc_ms) const {
  if (!synced_) return false;
  out_utc_ms = static_cast<int64_t>(uptime_ms_) + utc_offset_ms_;
  return true;
}

void ClockManager::applySync(int64_t utc_ms, TimeSource source, int64_t& out_delta_ms) {
  int64_t new_offset = utc_ms - static_cast<int64_t>(uptime_ms_);
  if (synced_) {
    out_delta_ms = new_offset - utc_offset_ms_;
  } else {
    out_delta_ms = 0;
  }
  utc_offset_ms_ = new_offset;
  synced_ = true;
  source_ = source;
}

void ClockManager::clearSync() {
  synced_ = false;
  utc_offset_ms_ = 0;
  source_ = TimeSource::NONE;
}

}  // namespace vestige
