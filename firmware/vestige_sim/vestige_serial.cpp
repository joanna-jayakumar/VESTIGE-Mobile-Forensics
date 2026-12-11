#include "vestige_serial.h"
#include "vestige_config.h"
#include "vestige_selftest.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>

namespace vestige {

VspSerialHandler::VspSerialHandler(ISerialChannel* ch, SessionManager* session,
                                   ClockManager* clock, StorageManager* storage)
    : ch_(ch), session_(session), clock_(clock), storage_(storage) {
  rx_buf_[0] = '\0';
}

void VspSerialHandler::liveCallbackTrampoline(const char* jsonl_line, size_t len, bool persisted, void* ctx) {
  if (ctx) {
    static_cast<VspSerialHandler*>(ctx)->emitLiveEvent(jsonl_line, len, persisted);
  }
}

void VspSerialHandler::emitLiveEvent(const char* jsonl_line, size_t len, bool persisted) {
  if (!streaming_ || in_transfer_ || !ch_ || !jsonl_line || len == 0) return;
  // Strip trailing '\n' from JSONL record so the wrapper stays on one line.
  while (len > 0 && (jsonl_line[len - 1] == '\n' || jsonl_line[len - 1] == '\r')) {
    --len;
  }
  sendStr(persisted ? "{\"type\":\"live_event\",\"persisted\":true,\"record\":"
                    : "{\"type\":\"live_event\",\"persisted\":false,\"record\":");
  ch_->writeBytes(reinterpret_cast<const uint8_t*>(jsonl_line), len);
  sendStr("}\n");
}

void VspSerialHandler::sendStr(const char* s) {
  if (!ch_ || !s) return;
  ch_->writeBytes(reinterpret_cast<const uint8_t*>(s), strlen(s));
}

void VspSerialHandler::sendError(const char* msg) {
  char out[160];
  snprintf(out, sizeof(out), "{\"type\":\"error\",\"message\":\"%.96s\"}\n", msg ? msg : "error");
  sendStr(out);
}

void VspSerialHandler::poll() {
  if (!ch_) return;
  while (ch_->available()) {
    int b = ch_->readByte();
    if (b < 0) break;
    if (b == '\r') continue;
    if (b == '\n') {
      rx_buf_[rx_len_] = '\0';
      if (rx_len_ > 0) handleCommand(rx_buf_);
      rx_len_ = 0;
      return;  // Process at most one command per loop iteration
    }
    if (rx_len_ + 1 < sizeof(rx_buf_)) {
      rx_buf_[rx_len_++] = static_cast<char>(b);
    } else {
      rx_len_ = 0;
      sendError("command_too_long");
      return;
    }
  }
}

void VspSerialHandler::handleCommand(const char* line) {
  if (!line || line[0] == '\0') return;
  if (strcmp(line, "HELLO") == 0) {
    handleHello();
  } else if (strcmp(line, "LIST") == 0) {
    handleList();
  } else if (strncmp(line, "GET ", 4) == 0) {
    handleGet(line + 4);
  } else if (strncmp(line, "TIME ", 5) == 0) {
    handleTime(line + 5);
  } else if (strcmp(line, "STATUS") == 0) {
    handleStatus();
  } else if (strcmp(line, "SELFTEST") == 0) {
    handleSelfTest();
  } else if (strcmp(line, "STREAM ON") == 0) {
    handleStream(true);
  } else if (strcmp(line, "STREAM OFF") == 0) {
    handleStream(false);
  } else if (strcmp(line, "END_SESSION") == 0) {
    handleEndSession();
  } else if (strcmp(line, "NEW_SESSION") == 0) {
    handleNewSession();
  } else {
    sendError("unknown_command");
  }
}

void VspSerialHandler::handleHello() {
  StorageInfo si = storage_ ? storage_->info() : StorageInfo();
  char out[448];
  snprintf(out, sizeof(out),
           "{\"type\":\"hello\",\"protocol\":\"%s\",\"device_id\":\"%.64s\","
           "\"firmware_version\":\"%.48s\",\"simulated\":%s,\"uptime_ms\":%" PRIu64 ","
           "\"clock_sync\":\"%s\",\"storage\":\"%.15s\",\"storage_mounted\":%s,"
           "\"storage_total\":%" PRIu64 ",\"storage_used\":%" PRIu64 ",\"storage_free\":%" PRIu64 ","
           "\"selftest_passed\":%s,\"screen\":[%d,%d]}\n",
           VSP_PROTOCOL,
           session_ ? session_->deviceId() : DEFAULT_DEVICE_ID,
           FIRMWARE_VERSION,
           (VESTIGE_MOCK_HARDWARE ? "true" : "false"),
           clock_ ? clock_->uptimeMs() : 0ULL,
           clock_ ? clock_->syncLabel() : "unsynced",
           si.mounted ? si.backend_name : "error",
           si.mounted ? "true" : "false",
           si.total_bytes, si.used_bytes, si.free_bytes,
           selftest_passed_ ? "true" : "false",
           SCREEN_W, SCREEN_H);
  sendStr(out);
}

void VspSerialHandler::handleList() {
  FileEntry entries[16];
  size_t n = (storage_ && storage_->adapter())
                 ? storage_->adapter()->listJsonlFiles(entries, 16)
                 : 0;
  sendStr("{\"type\":\"list\",\"files\":[");
  for (size_t i = 0; i < n; ++i) {
    bool is_act = session_ && session_->active() &&
                  strcmp(session_->filename(), entries[i].name) == 0;
    char item[248];
    snprintf(item, sizeof(item), "%s{\"name\":\"%.63s\",\"size\":%lu,\"sha256\":\"%.64s\",\"active\":%s}",
             (i > 0) ? "," : "", entries[i].name,
             static_cast<unsigned long>(entries[i].size_bytes), entries[i].sha256,
             is_act ? "true" : "false");
    sendStr(item);
  }
  sendStr("]}\n");
}

void VspSerialHandler::handleGet(const char* filename) {
  if (!isSafeEvidenceFilename(filename)) {
    sendError("invalid_filename");
    return;
  }
  if (!storage_ || !storage_->adapter() || !storage_->adapter()->exists(filename)) {
    sendError("file_not_found");
    return;
  }
  // Suppress live events while transferring raw file bytes to guarantee clean framing.
  in_transfer_ = true;
  if (session_ && strcmp(session_->filename(), filename) == 0) {
    storage_->retryQueued(filename);
  }
  uint32_t sz = 0;
  char sha[HASH_CAP];
  if (!storage_->adapter()->fileSize(filename, sz) ||
      !storage_->adapter()->fileSha256(filename, sha)) {
    in_transfer_ = false;
    sendError("read_failed");
    return;
  }
  char head[224];
  snprintf(head, sizeof(head), "{\"type\":\"file\",\"name\":\"%.63s\",\"size\":%lu,\"sha256\":\"%.64s\"}\n",
           filename, static_cast<unsigned long>(sz), sha);
  sendStr(head);

  uint8_t chunk[256];
  uint32_t off = 0;
  while (off < sz) {
    size_t want = ((sz - off) < sizeof(chunk)) ? (sz - off) : sizeof(chunk);
    size_t got = storage_->adapter()->readChunk(filename, off, chunk, want);
    if (got == 0) break;
    ch_->writeBytes(chunk, got);
    off += static_cast<uint32_t>(got);
  }
  char tail[128];
  snprintf(tail, sizeof(tail), "{\"type\":\"end\",\"name\":\"%.63s\"}\n", filename);
  sendStr(tail);
  in_transfer_ = false;
}

void VspSerialHandler::handleTime(const char* arg) {
  if (!arg || arg[0] == '\0') {
    sendError("invalid_time");
    return;
  }
  for (size_t i = 0; arg[i] != '\0'; ++i) {
    if (arg[i] < '0' || arg[i] > '9') {
      sendError("invalid_time");
      return;
    }
  }
  int64_t utc_ms = strtoll(arg, nullptr, 10);
  if (utc_ms <= 0) {
    sendError("invalid_time");
    return;
  }
  if (session_) {
    session_->recordClockSync(utc_ms, TimeSource::HOST_SYNC);
  } else if (clock_) {
    int64_t d = 0;
    clock_->applySync(utc_ms, TimeSource::HOST_SYNC, d);
  }
  char out[96];
  snprintf(out, sizeof(out), "{\"type\":\"time_ack\",\"utc_ms\":%" PRId64 "}\n", utc_ms);
  sendStr(out);
}

void VspSerialHandler::handleStatus() {
  StorageInfo si = storage_ ? storage_->info() : StorageInfo();
  char out[512];
  snprintf(out, sizeof(out),
           "{\"type\":\"status\",\"session_id\":\"%.31s\",\"active\":%s,\"seq\":%ld,"
           "\"boot_id\":%ld,\"clock_sync\":\"%s\",\"storage\":\"%.15s\","
           "\"storage_mounted\":%s,\"storage_health\":\"%s\","
           "\"storage_total\":%" PRIu64 ",\"storage_used\":%" PRIu64 ",\"storage_free\":%" PRIu64 ","
           "\"queued\":%lu,\"dropped\":%lu,\"write_errors\":%lu,"
           "\"last_error\":\"%.63s\",\"streaming\":%s,\"selftest_passed\":%s}\n",
           session_ ? session_->sessionId() : "",
           (session_ && session_->active()) ? "true" : "false",
           static_cast<long>(session_ ? session_->seq() : 0),
           static_cast<long>(session_ ? session_->bootId() : 0),
           clock_ ? clock_->syncLabel() : "unsynced",
           si.backend_name,
           si.mounted ? "true" : "false",
           storageHealthLabel(si.health),
           si.total_bytes, si.used_bytes, si.free_bytes,
           static_cast<unsigned long>(si.queued_events),
           static_cast<unsigned long>(si.dropped_events),
           static_cast<unsigned long>(si.write_errors),
           si.last_error,
           streaming_ ? "true" : "false",
           selftest_passed_ ? "true" : "false");
  sendStr(out);
}

void VspSerialHandler::handleSelfTest() {
  SelfTestReport r = runCryptoSelfTest();
  selftest_passed_ = r.all_passed();
  char out[192];
  snprintf(out, sizeof(out),
           "{\"type\":\"selftest\",\"passed\":%s,\"genesis_ok\":%s,"
           "\"vectors_passed\":%d,\"vectors_total\":%d,\"final_chain_ok\":%s}\n",
           r.all_passed() ? "true" : "false",
           r.genesis_ok ? "true" : "false",
           r.vectors_passed, r.vectors_total,
           r.final_chain_ok ? "true" : "false");
  sendStr(out);
}

void VspSerialHandler::handleStream(bool enable) {
  streaming_ = enable;
  char out[64];
  snprintf(out, sizeof(out), "{\"type\":\"stream_ack\",\"enabled\":%s}\n", streaming_ ? "true" : "false");
  sendStr(out);
}

void VspSerialHandler::handleEndSession() {
  if (!session_ || !session_->active()) {
    sendError("no_active_session");
    return;
  }
  char sid[32];
  copyStr(sid, sizeof(sid), session_->sessionId());
  session_->endSession();
  char out[224];
  snprintf(out, sizeof(out),
           "{\"type\":\"session_ended\",\"session_id\":\"%.31s\",\"seq\":%ld,\"final_hash\":\"%.64s\"}\n",
           sid, static_cast<long>(session_->seq()), session_->lastHash());
  sendStr(out);
}

void VspSerialHandler::handleNewSession() {
  if (!session_) {
    sendError("no_session_manager");
    return;
  }
  if (session_->active()) {
    sendError("session_already_active");
    return;
  }
  if (!session_->startSession()) {
    sendError("session_start_failed");
    return;
  }
  char out[96];
  snprintf(out, sizeof(out), "{\"type\":\"session_started\",\"session_id\":\"%.31s\"}\n",
           session_->sessionId());
  sendStr(out);
}

}  // namespace vestige
