#pragma once
/**
 * VESTIGE Session Lifecycle, Sequencing, Hash Chaining & Event Builder
 *
 * - Persists boot_id, session counter, clean-shutdown flag, and touch calibration in Preferences.
 * - Allocates unique, non-overwriting S0001.jsonl..S9999.jsonl session files in LittleFS.
 * - Detects unclean previous shutdowns and emits RESTART_DETECTED (never fabricates SESSION_END).
 * - Invokes optional LiveEventCallback for hybrid laptop-side streaming after persistence.
 */
#include <stdint.h>
#include "vestige_clock.h"
#include "vestige_storage.h"
#include "vestige_types.h"

namespace vestige {

using LiveEventCallback = void (*)(const char* jsonl_line, size_t len, bool persisted, void* ctx);

class IPrefsAdapter {
 public:
  virtual ~IPrefsAdapter() = default;
  virtual bool begin() = 0;
  virtual int32_t getInt(const char* key, int32_t def) = 0;
  virtual void putInt(const char* key, int32_t val) = 0;
  virtual bool getBool(const char* key, bool def) = 0;
  virtual void putBool(const char* key, bool val) = 0;
  virtual void getString(const char* key, char* dst, size_t cap, const char* def) = 0;
  virtual void putString(const char* key, const char* val) = 0;
};

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
class EspPrefsAdapter : public IPrefsAdapter {
 public:
  bool begin() override;
  int32_t getInt(const char* key, int32_t def) override;
  void putInt(const char* key, int32_t val) override;
  bool getBool(const char* key, bool def) override;
  void putBool(const char* key, bool val) override;
  void getString(const char* key, char* dst, size_t cap, const char* def) override;
  void putString(const char* key, const char* val) override;
};
#endif

class MockPrefsAdapter : public IPrefsAdapter {
 public:
  bool begin() override { return true; }
  int32_t getInt(const char* key, int32_t def) override;
  void putInt(const char* key, int32_t val) override;
  bool getBool(const char* key, bool def) override;
  void putBool(const char* key, bool val) override;
  void getString(const char* key, char* dst, size_t cap, const char* def) override;
  void putString(const char* key, const char* val) override;

 private:
  int32_t boot_id_ = 0;
  int32_t session_num_ = 0;
  bool    clean_shutdown_ = true;
  char    last_session_[32] = "";
  int32_t cal_vals_[4] = {CAL_DEFAULT_X_MIN, CAL_DEFAULT_X_MAX, CAL_DEFAULT_Y_MIN, CAL_DEFAULT_Y_MAX};
  bool    cal_flags_[4] = {false, CAL_DEFAULT_INVERT_X, CAL_DEFAULT_INVERT_Y, CAL_DEFAULT_SWAP_XY};
};

class SessionManager {
 public:
  SessionManager(ClockManager* clock, StorageManager* storage, IPrefsAdapter* prefs,
                 const char* device_id = DEFAULT_DEVICE_ID);

  void setLiveCallback(LiveEventCallback cb, void* ctx) { live_cb_ = cb; live_ctx_ = ctx; }

  // Start a new logging session on boot or after controlled termination.
  bool startSession();

  // Controlled session end: logs SESSION_END, flushes, writes reference manifest, marks clean.
  bool endSession();

  // Build, hash-chain, serialize and append a forensic event.
  bool recordEvent(const char* event_type,
                   const char* app,
                   const char* prev_screen,
                   const char* screen,
                   const char* action,
                   const char* object_id = nullptr,
                   const char* outcome = "ok",
                   const char* detail = nullptr,
                   const GestureEvent* gesture = nullptr);

  // Convenience wrapper when host/NTP sync updates the clock.
  bool recordClockSync(int64_t utc_ms, TimeSource src);

  bool active() const { return active_; }
  int32_t bootId() const { return boot_id_; }
  int32_t seq() const { return seq_; }
  const char* deviceId() const { return device_id_; }
  const char* sessionId() const { return session_id_; }
  const char* filename() const { return filename_; }
  const char* genesisHash() const { return genesis_hash_; }
  const char* lastHash() const { return last_hash_; }
  bool previousUnclean() const { return prev_unclean_; }
  bool previousTrailingIncomplete() const { return prev_trailing_incomplete_; }

 private:
  ClockManager*     clock_;
  StorageManager*   storage_;
  IPrefsAdapter*    prefs_;
  LiveEventCallback live_cb_ = nullptr;
  void*             live_ctx_ = nullptr;
  char              device_id_[STR_CAP];
  char              session_id_[32];
  char              filename_[64];
  char              genesis_hash_[HASH_CAP];
  char              last_hash_[HASH_CAP];
  int32_t           boot_id_ = 0;
  int32_t           seq_ = 0;
  bool              active_ = false;
  bool              boot_counted_ = false;
  bool              prev_unclean_ = false;
  bool              prev_trailing_incomplete_ = false;
  bool              storage_err_logged_ = false;

  bool appendSealed(EvidenceEvent& ev, bool is_control);
};

}  // namespace vestige
