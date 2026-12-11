#include "vestige_session.h"
#include "vestige_crypto.h"

#include <stdio.h>
#include <inttypes.h>
#include <string.h>

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
#include <Preferences.h>
static Preferences g_prefs;
#endif

namespace vestige {

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
bool EspPrefsAdapter::begin() { return g_prefs.begin("vestige", false); }
int32_t EspPrefsAdapter::getInt(const char* key, int32_t def) { return g_prefs.getInt(key, def); }
void EspPrefsAdapter::putInt(const char* key, int32_t val) { g_prefs.putInt(key, val); }
bool EspPrefsAdapter::getBool(const char* key, bool def) { return g_prefs.getBool(key, def); }
void EspPrefsAdapter::putBool(const char* key, bool val) { g_prefs.putBool(key, val); }
void EspPrefsAdapter::getString(const char* key, char* dst, size_t cap, const char* def) {
  String s = g_prefs.getString(key, def ? def : "");
  copyStr(dst, cap, s.c_str());
}
void EspPrefsAdapter::putString(const char* key, const char* val) { g_prefs.putString(key, val ? val : ""); }
#endif

int32_t MockPrefsAdapter::getInt(const char* key, int32_t def) {
  if (strcmp(key, "boot_id") == 0) return boot_id_;
  if (strcmp(key, "sess_num") == 0) return session_num_;
  if (strcmp(key, "cal_x0") == 0) return cal_vals_[0];
  if (strcmp(key, "cal_x1") == 0) return cal_vals_[1];
  if (strcmp(key, "cal_y0") == 0) return cal_vals_[2];
  if (strcmp(key, "cal_y1") == 0) return cal_vals_[3];
  return def;
}
void MockPrefsAdapter::putInt(const char* key, int32_t val) {
  if (strcmp(key, "boot_id") == 0) boot_id_ = val;
  else if (strcmp(key, "sess_num") == 0) session_num_ = val;
  else if (strcmp(key, "cal_x0") == 0) cal_vals_[0] = val;
  else if (strcmp(key, "cal_x1") == 0) cal_vals_[1] = val;
  else if (strcmp(key, "cal_y0") == 0) cal_vals_[2] = val;
  else if (strcmp(key, "cal_y1") == 0) cal_vals_[3] = val;
}
bool MockPrefsAdapter::getBool(const char* key, bool def) {
  if (strcmp(key, "clean") == 0) return clean_shutdown_;
  if (strcmp(key, "cal_set") == 0) return cal_flags_[0];
  if (strcmp(key, "cal_ix") == 0) return cal_flags_[1];
  if (strcmp(key, "cal_iy") == 0) return cal_flags_[2];
  if (strcmp(key, "cal_sw") == 0) return cal_flags_[3];
  return def;
}
void MockPrefsAdapter::putBool(const char* key, bool val) {
  if (strcmp(key, "clean") == 0) clean_shutdown_ = val;
  else if (strcmp(key, "cal_set") == 0) cal_flags_[0] = val;
  else if (strcmp(key, "cal_ix") == 0) cal_flags_[1] = val;
  else if (strcmp(key, "cal_iy") == 0) cal_flags_[2] = val;
  else if (strcmp(key, "cal_sw") == 0) cal_flags_[3] = val;
}
void MockPrefsAdapter::getString(const char* key, char* dst, size_t cap, const char* def) {
  if (strcmp(key, "last_sid") == 0) {
    copyStr(dst, cap, last_session_[0] ? last_session_ : (def ? def : ""));
  } else {
    copyStr(dst, cap, def ? def : "");
  }
}
void MockPrefsAdapter::putString(const char* key, const char* val) {
  if (strcmp(key, "last_sid") == 0) copyStr(last_session_, sizeof(last_session_), val);
}

SessionManager::SessionManager(ClockManager* clock, StorageManager* storage, IPrefsAdapter* prefs,
                               const char* device_id)
    : clock_(clock), storage_(storage), prefs_(prefs) {
  copyStr(device_id_, sizeof(device_id_), device_id);
  session_id_[0] = '\0';
  filename_[0] = '\0';
  genesis_hash_[0] = '\0';
  last_hash_[0] = '\0';
}

bool SessionManager::startSession() {
  if (active_) return true;
  if (prefs_) prefs_->begin();
  storage_err_logged_ = false;

  char prev_sid[32] = "";
  if (!boot_counted_) {
    boot_id_ = (prefs_ ? prefs_->getInt("boot_id", 0) : 0) + 1;
    if (prefs_) prefs_->putInt("boot_id", boot_id_);
    prev_unclean_ = prefs_ ? !prefs_->getBool("clean", true) : false;
    if (prefs_) prefs_->getString("last_sid", prev_sid, sizeof(prev_sid), "");
    boot_counted_ = true;
  } else {
    prev_unclean_ = false;
  }

  prev_trailing_incomplete_ = false;
  if (prev_unclean_ && prev_sid[0] != '\0' && storage_ && storage_->adapter()) {
    char prev_fn[64];
    snprintf(prev_fn, sizeof(prev_fn), "%s.jsonl", prev_sid);
    bool complete = true;
    if (storage_->adapter()->checkTrailingNewline(prev_fn, complete) && !complete) {
      prev_trailing_incomplete_ = true;
    }
  }

  // Allocate next unused session ID; never overwrite an existing file in LittleFS.
  int32_t snum = (prefs_ ? prefs_->getInt("sess_num", 0) : 0) + 1;
  while (snum < 9999) {
    snprintf(session_id_, sizeof(session_id_), "S%04ld", static_cast<long>(snum));
    snprintf(filename_, sizeof(filename_), "%s.jsonl", session_id_);
    if (!storage_ || !storage_->adapter() || !storage_->adapter()->exists(filename_)) {
      break;
    }
    snum++;
  }
  if (prefs_) {
    prefs_->putInt("sess_num", snum);
    prefs_->putString("last_sid", session_id_);
    prefs_->putBool("clean", false);  // Cleared only on controlled endSession()
  }

  seq_ = 0;
  if (!computeGenesisHash(device_id_, session_id_, genesis_hash_)) return false;
  copyStr(last_hash_, sizeof(last_hash_), genesis_hash_);
  active_ = true;

  char boot_detail[32];
  snprintf(boot_detail, sizeof(boot_detail), "boot:%ld", static_cast<long>(boot_id_));
  recordEvent("SESSION_START", "system", nullptr, "lock", "logging_started", nullptr, "ok", boot_detail);

  if (prev_unclean_ && prev_sid[0] != '\0') {
    char rdet[80];
    snprintf(rdet, sizeof(rdet), "prev_session:%s%s", prev_sid,
             prev_trailing_incomplete_ ? "/incomplete_tail" : "");
    recordEvent("RESTART_DETECTED", "system", nullptr, "lock", "unclean_shutdown_detected",
                nullptr, "ok", rdet);
  }
  return true;
}

bool SessionManager::endSession() {
  if (!active_) return false;
  EvidenceEvent ev;
  ev.clear();
  copyStr(ev.device_id, sizeof(ev.device_id), device_id_);
  copyStr(ev.firmware_version, sizeof(ev.firmware_version), FIRMWARE_VERSION);
  copyStr(ev.session_id, sizeof(ev.session_id), session_id_);
  ev.boot_id = boot_id_;
  ev.seq = ++seq_;
  snprintf(ev.event_id, sizeof(ev.event_id), "%s-%06ld", session_id_, static_cast<long>(ev.seq));
  if (clock_) {
    ev.uptime_ms = static_cast<int64_t>(clock_->uptimeMs());
    ev.has_utc_ms = clock_->currentUtcMs(ev.utc_ms);
    copyStr(ev.ts_source, sizeof(ev.ts_source), clock_->sourceLabel());
    copyStr(ev.clock_sync, sizeof(ev.clock_sync), clock_->syncLabel());
  } else {
    copyStr(ev.ts_source, sizeof(ev.ts_source), "none");
    copyStr(ev.clock_sync, sizeof(ev.clock_sync), "unsynced");
  }
  copyStr(ev.event_type, sizeof(ev.event_type), "SESSION_END");
  copyStr(ev.app, sizeof(ev.app), "evidence");
  copyStr(ev.prev_screen, sizeof(ev.prev_screen), "evidence.status");
  copyStr(ev.screen, sizeof(ev.screen), "evidence.status");
  copyStr(ev.action, sizeof(ev.action), "logging_stopped");
  copyStr(ev.outcome, sizeof(ev.outcome), "ok");
  copyStr(ev.detail, sizeof(ev.detail), "controlled");

  if (storage_) storage_->retryQueued(filename_);
  appendSealed(ev, true);
  if (storage_) {
    storage_->writeReferenceManifest(session_id_, filename_, seq_, last_hash_, genesis_hash_);
  }
  if (prefs_) prefs_->putBool("clean", true);
  active_ = false;
  return true;
}

bool SessionManager::recordClockSync(int64_t utc_ms, TimeSource src) {
  if (!clock_) return false;
  bool was_synced = clock_->isSynced();
  int64_t delta = 0;
  clock_->applySync(utc_ms, src, delta);
  if (!active_) return true;
  char det[80];
  if (was_synced) {
    snprintf(det, sizeof(det), "source:%s/step_ms:%" PRId64, clock_->sourceLabel(), delta);
  } else {
    snprintf(det, sizeof(det), "source:%s", clock_->sourceLabel());
  }
  return recordEvent("CLOCK_SYNC", "system", nullptr, nullptr,
                     was_synced ? "clock_adjusted" : "clock_set", nullptr, "ok", det);
}

bool SessionManager::appendSealed(EvidenceEvent& ev, bool is_control) {
  if (!sealEvent(ev, last_hash_)) return false;
  copyStr(last_hash_, sizeof(last_hash_), ev.hash);

  char line[JSONL_BUF_CAP];
  size_t n = serializeEventJsonl(ev, line, sizeof(line));
  if (n == 0) return false;

  bool persisted = true;
  if (storage_) {
    persisted = is_control ? storage_->appendControlLine(filename_, line, n)
                           : storage_->appendLine(filename_, line, n);
  }
  if (live_cb_) {
    live_cb_(line, n, persisted, live_ctx_);
  }
  return persisted;
}

bool SessionManager::recordEvent(const char* event_type,
                                 const char* app,
                                 const char* prev_screen,
                                 const char* screen,
                                 const char* action,
                                 const char* object_id,
                                 const char* outcome,
                                 const char* detail,
                                 const GestureEvent* gesture) {
  if (!active_) return false;

  // If storage reached the 32 KB safety reserve, log one STORAGE_ERROR into reserve and stop cleanly.
  if (storage_ && storage_->isFullStopped()) {
    if (!storage_err_logged_) {
      storage_err_logged_ = true;
      EvidenceEvent err_ev;
      err_ev.clear();
      copyStr(err_ev.device_id, sizeof(err_ev.device_id), device_id_);
      copyStr(err_ev.firmware_version, sizeof(err_ev.firmware_version), FIRMWARE_VERSION);
      copyStr(err_ev.session_id, sizeof(err_ev.session_id), session_id_);
      err_ev.boot_id = boot_id_;
      err_ev.seq = ++seq_;
      snprintf(err_ev.event_id, sizeof(err_ev.event_id), "%s-%06ld", session_id_, static_cast<long>(err_ev.seq));
      if (clock_) {
        err_ev.uptime_ms = static_cast<int64_t>(clock_->uptimeMs());
        err_ev.has_utc_ms = clock_->currentUtcMs(err_ev.utc_ms);
        copyStr(err_ev.ts_source, sizeof(err_ev.ts_source), clock_->sourceLabel());
        copyStr(err_ev.clock_sync, sizeof(err_ev.clock_sync), clock_->syncLabel());
      } else {
        copyStr(err_ev.ts_source, sizeof(err_ev.ts_source), "none");
        copyStr(err_ev.clock_sync, sizeof(err_ev.clock_sync), "unsynced");
      }
      copyStr(err_ev.event_type, sizeof(err_ev.event_type), "STORAGE_ERROR");
      copyStr(err_ev.app, sizeof(err_ev.app), "system");
      copyStr(err_ev.screen, sizeof(err_ev.screen), screen);
      copyStr(err_ev.action, sizeof(err_ev.action), "recording_stopped_low_space");
      copyStr(err_ev.outcome, sizeof(err_ev.outcome), "error");
      copyStr(err_ev.detail, sizeof(err_ev.detail), "littlefs_reserve_reached");
      appendSealed(err_ev, true);
      active_ = false;
    }
    return false;
  }

  EvidenceEvent ev;
  ev.clear();
  copyStr(ev.device_id, sizeof(ev.device_id), device_id_);
  copyStr(ev.firmware_version, sizeof(ev.firmware_version), FIRMWARE_VERSION);
  copyStr(ev.session_id, sizeof(ev.session_id), session_id_);
  ev.boot_id = boot_id_;
  ev.seq = ++seq_;
  snprintf(ev.event_id, sizeof(ev.event_id), "%s-%06ld", session_id_, static_cast<long>(ev.seq));

  if (clock_) {
    ev.uptime_ms = static_cast<int64_t>(clock_->uptimeMs());
    ev.has_utc_ms = clock_->currentUtcMs(ev.utc_ms);
    copyStr(ev.ts_source, sizeof(ev.ts_source), clock_->sourceLabel());
    copyStr(ev.clock_sync, sizeof(ev.clock_sync), clock_->syncLabel());
  } else {
    ev.uptime_ms = 0;
    ev.has_utc_ms = false;
    copyStr(ev.ts_source, sizeof(ev.ts_source), "none");
    copyStr(ev.clock_sync, sizeof(ev.clock_sync), "unsynced");
  }

  copyStr(ev.event_type, sizeof(ev.event_type), event_type);
  copyStr(ev.app, sizeof(ev.app), app);
  copyStr(ev.prev_screen, sizeof(ev.prev_screen), prev_screen);
  copyStr(ev.screen, sizeof(ev.screen), screen);
  copyStr(ev.action, sizeof(ev.action), action);
  copyStr(ev.object_id, sizeof(ev.object_id), object_id);
  copyStr(ev.outcome, sizeof(ev.outcome), outcome);
  copyStr(ev.detail, sizeof(ev.detail), detail);

  if (gesture && gesture->type != GestureType::NONE) {
    ev.has_touch = true;
    ev.touch_x0 = gesture->x0;
    ev.touch_y0 = gesture->y0;
    ev.touch_x1 = gesture->x1;
    ev.touch_y1 = gesture->y1;
    copyStr(ev.gesture, sizeof(ev.gesture), gestureName(gesture->type));
    ev.duration_ms = gesture->duration_ms;
    ev.distance_px = gesture->distance_px;
    ev.has_direction_deg = gesture->has_direction;
    ev.direction_deg = gesture->direction_deg;
    ev.speed_pxps = gesture->speed_pxps;
  }

  return appendSealed(ev, false);
}

}  // namespace vestige
