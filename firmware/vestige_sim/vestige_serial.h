#pragma once
/**
 * VESTIGE Serial Protocol (VSP/1) Handler (Phase C Extended)
 *
 * Backward-compatible commands:
 *   HELLO\n          -> {"type":"hello","protocol":"VSP/1",...}\n
 *   STATUS\n         -> {"type":"status",...}\n
 *   LIST\n           -> {"type":"list","files":[{"name","size","sha256","active"}]}\n
 *   GET <name>\n     -> {"type":"file","name","size","sha256"}\n <raw bytes> {"type":"end","name"}\n
 *   TIME <utc_ms>\n  -> {"type":"time_ack","utc_ms":...}\n
 *   SELFTEST\n       -> {"type":"selftest",...}\n
 *
 * Phase C hybrid-storage / live-monitoring extensions (strictly opt-in):
 *   STREAM ON\n      -> {"type":"stream_ack","enabled":true}\n
 *   STREAM OFF\n     -> {"type":"stream_ack","enabled":false}\n
 *   END_SESSION\n    -> {"type":"session_ended","session_id","seq","final_hash"}\n
 *   NEW_SESSION\n    -> {"type":"session_started","session_id"}\n
 *
 * Unsolicited streaming safety:
 *   - Disabled by default (only enabled after host sends STREAM ON).
 *   - Automatically suppressed during GET file transfers so raw bytes are never corrupted.
 *   - Each live frame is wrapped as {"type":"live_event","persisted":bool,"record":{...}}\n.
 */
#include <stddef.h>
#include <stdint.h>
#include "vestige_clock.h"
#include "vestige_session.h"
#include "vestige_storage.h"

namespace vestige {

class ISerialChannel {
 public:
  virtual ~ISerialChannel() = default;
  virtual bool available() = 0;
  virtual int  readByte() = 0;
  virtual size_t writeBytes(const uint8_t* data, size_t len) = 0;
};

class VspSerialHandler {
 public:
  VspSerialHandler(ISerialChannel* ch, SessionManager* session,
                   ClockManager* clock, StorageManager* storage);

  void setSelfTestPassed(bool ok) { selftest_passed_ = ok; }
  bool isStreaming() const { return streaming_; }

  // Non-blocking poll: reads available bytes and dispatches complete '\n'-terminated commands.
  void poll();

  // Directly process one command line (useful in unit tests).
  void handleCommand(const char* line);

  // Called by SessionManager LiveEventCallback when an event is sealed & persisted.
  void emitLiveEvent(const char* jsonl_line, size_t len, bool persisted);
  static void liveCallbackTrampoline(const char* jsonl_line, size_t len, bool persisted, void* ctx);

 private:
  ISerialChannel* ch_;
  SessionManager* session_;
  ClockManager*   clock_;
  StorageManager* storage_;
  char            rx_buf_[160];
  size_t          rx_len_ = 0;
  bool            streaming_ = false;
  bool            in_transfer_ = false;
  bool            selftest_passed_ = false;

  void sendStr(const char* s);
  void sendError(const char* msg);
  void handleHello();
  void handleList();
  void handleGet(const char* filename);
  void handleTime(const char* arg);
  void handleStatus();
  void handleSelfTest();
  void handleStream(bool enable);
  void handleEndSession();
  void handleNewSession();
};

}  // namespace vestige
