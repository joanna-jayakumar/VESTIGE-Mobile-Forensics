#include "vestige_storage.h"
#include "vestige_crypto.h"

#include <stdio.h>
#include <string.h>

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
#include <Arduino.h>
#include <FS.h>
#include <LittleFS.h>
#endif

namespace vestige {

bool isSafeEvidenceFilename(const char* name) {
  if (!name) return false;
  size_t len = strlen(name);
  if (len < 7 || len > 60) return false;
  if (strcmp(name + len - 6, ".jsonl") != 0) return false;
  if (strstr(name, "..") != nullptr) return false;
  for (size_t i = 0; i < len; ++i) {
    char c = name[i];
    bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-';
    if (!ok) return false;
  }
  return true;
}

// ---------------------------------------------------------------------------
// ESP32 Internal Flash LittleFS Adapter (Production Phase C Backend)
// CRITICAL: Uses LittleFS.begin(false) ONLY -- never auto-formats on mount failure.
// ---------------------------------------------------------------------------
#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)

static void makeEvidencePath(const char* filename, char out[96]) {
  snprintf(out, 96, "/evidence/%s", filename);
}

bool LittleFsStorageAdapter::mount() {
  // NEVER pass true here: formatting on failure would destroy preserved evidence.
  mounted_ = LittleFS.begin(false);
  if (mounted_ && !LittleFS.exists("/evidence")) {
    LittleFS.mkdir("/evidence");
  }
  return mounted_;
}

uint64_t LittleFsStorageAdapter::totalBytes() const {
  return mounted_ ? static_cast<uint64_t>(LittleFS.totalBytes()) : 0;
}

uint64_t LittleFsStorageAdapter::usedBytes() const {
  return mounted_ ? static_cast<uint64_t>(LittleFS.usedBytes()) : 0;
}

uint64_t LittleFsStorageAdapter::freeBytes() const {
  if (!mounted_) return 0;
  uint64_t total = totalBytes();
  uint64_t used  = usedBytes();
  return (total > used) ? (total - used) : 0;
}

bool LittleFsStorageAdapter::exists(const char* filename) const {
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  return LittleFS.exists(path);
}

bool LittleFsStorageAdapter::appendBytes(const char* filename, const uint8_t* data, size_t len, bool flush_now) {
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_APPEND);
  if (!f) return false;
  size_t w = f.write(data, len);
  if (flush_now) f.flush();
  f.close();
  return w == len;
}

bool LittleFsStorageAdapter::writeFile(const char* filename, const uint8_t* data, size_t len) {
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_WRITE);
  if (!f) return false;
  size_t w = f.write(data, len);
  f.flush();
  f.close();
  return w == len;
}

bool LittleFsStorageAdapter::checkTrailingNewline(const char* filename, bool& out_complete) const {
  out_complete = true;
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_READ);
  if (!f) return false;
  size_t sz = f.size();
  if (sz > 0) {
    f.seek(sz - 1);
    int b = f.read();
    out_complete = (b == '\n');
  }
  f.close();
  return true;
}

size_t LittleFsStorageAdapter::listJsonlFiles(FileEntry* out, size_t max_entries) const {
  if (!mounted_) return 0;
  File dir = LittleFS.open("/evidence");
  if (!dir || !dir.isDirectory()) return 0;
  size_t count = 0;
  File f = dir.openNextFile();
  while (f && count < max_entries) {
    if (!f.isDirectory()) {
      const char* base = f.name();
      const char* slash = strrchr(base, '/');
      if (slash) base = slash + 1;
      if (isSafeEvidenceFilename(base)) {
        copyStr(out[count].name, sizeof(out[count].name), base);
        out[count].size_bytes = static_cast<uint32_t>(f.size());
        f.close();
        fileSha256(out[count].name, out[count].sha256);
        count++;
        f = dir.openNextFile();
        continue;
      }
    }
    f.close();
    f = dir.openNextFile();
  }
  dir.close();
  return count;
}

bool LittleFsStorageAdapter::fileSize(const char* filename, uint32_t& out_size) const {
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_READ);
  if (!f) return false;
  out_size = static_cast<uint32_t>(f.size());
  f.close();
  return true;
}

bool LittleFsStorageAdapter::fileSha256(const char* filename, char out_hex[HASH_CAP]) const {
  if (!mounted_) return false;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_READ);
  if (!f) return false;
  Sha256Stream hs;
  hs.begin();
  uint8_t buf[512];
  while (f.available()) {
    size_t n = f.read(buf, sizeof(buf));
    if (n > 0) hs.update(buf, n);
  }
  f.close();
  hs.finish(out_hex);
  return true;
}

size_t LittleFsStorageAdapter::readChunk(const char* filename, uint32_t offset, uint8_t* dst, size_t len) const {
  if (!mounted_) return 0;
  char path[96];
  makeEvidencePath(filename, path);
  File f = LittleFS.open(path, FILE_READ);
  if (!f) return 0;
  if (!f.seek(offset)) { f.close(); return 0; }
  size_t n = f.read(dst, len);
  f.close();
  return n;
}
#endif

// ---------------------------------------------------------------------------
// Mock In-Memory Storage Adapter
// ---------------------------------------------------------------------------
MockStorageAdapter::MockStorageAdapter() {
  for (size_t i = 0; i < MAX_FILES; ++i) {
    files_[i].used = false;
    files_[i].name[0] = '\0';
    files_[i].len = 0;
  }
}

bool MockStorageAdapter::mount() {
  mounted_ = true;
  return true;
}

int MockStorageAdapter::findFile(const char* filename) const {
  for (size_t i = 0; i < MAX_FILES; ++i) {
    if (files_[i].used && strcmp(files_[i].name, filename) == 0) return static_cast<int>(i);
  }
  return -1;
}

int MockStorageAdapter::findOrCreate(const char* filename) {
  int idx = findFile(filename);
  if (idx >= 0) return idx;
  for (size_t i = 0; i < MAX_FILES; ++i) {
    if (!files_[i].used) {
      files_[i].used = true;
      copyStr(files_[i].name, sizeof(files_[i].name), filename);
      files_[i].len = 0;
      return static_cast<int>(i);
    }
  }
  return -1;
}

bool MockStorageAdapter::exists(const char* filename) const {
  return mounted_ && findFile(filename) >= 0;
}

bool MockStorageAdapter::appendBytes(const char* filename, const uint8_t* data, size_t len, bool) {
  if (!mounted_ || force_write_error_) return false;
  int idx = findOrCreate(filename);
  if (idx < 0) return false;
  MemFile& mf = files_[idx];
  if (mf.len + len > MAX_FILE_BYTES) return false;
  memcpy(mf.data + mf.len, data, len);
  mf.len += len;
  if (free_bytes_ > len) free_bytes_ -= len;
  else free_bytes_ = 0;
  return true;
}

bool MockStorageAdapter::writeFile(const char* filename, const uint8_t* data, size_t len) {
  if (!mounted_ || force_write_error_) return false;
  int idx = findOrCreate(filename);
  if (idx < 0 || len > MAX_FILE_BYTES) return false;
  MemFile& mf = files_[idx];
  memcpy(mf.data, data, len);
  mf.len = len;
  return true;
}

bool MockStorageAdapter::checkTrailingNewline(const char* filename, bool& out_complete) const {
  int idx = findFile(filename);
  if (idx < 0) return false;
  const MemFile& mf = files_[idx];
  out_complete = (mf.len == 0) || (mf.data[mf.len - 1] == '\n');
  return true;
}

size_t MockStorageAdapter::listJsonlFiles(FileEntry* out, size_t max_entries) const {
  size_t count = 0;
  for (size_t i = 0; i < MAX_FILES && count < max_entries; ++i) {
    if (files_[i].used && isSafeEvidenceFilename(files_[i].name)) {
      copyStr(out[count].name, sizeof(out[count].name), files_[i].name);
      out[count].size_bytes = static_cast<uint32_t>(files_[i].len);
      sha256Hex(files_[i].data, files_[i].len, out[count].sha256);
      count++;
    }
  }
  return count;
}

bool MockStorageAdapter::fileSize(const char* filename, uint32_t& out_size) const {
  int idx = findFile(filename);
  if (idx < 0) return false;
  out_size = static_cast<uint32_t>(files_[idx].len);
  return true;
}

bool MockStorageAdapter::fileSha256(const char* filename, char out_hex[HASH_CAP]) const {
  int idx = findFile(filename);
  if (idx < 0) return false;
  sha256Hex(files_[idx].data, files_[idx].len, out_hex);
  return true;
}

size_t MockStorageAdapter::readChunk(const char* filename, uint32_t offset, uint8_t* dst, size_t len) const {
  int idx = findFile(filename);
  if (idx < 0) return 0;
  const MemFile& mf = files_[idx];
  if (offset >= mf.len) return 0;
  size_t avail = mf.len - offset;
  size_t n = (len < avail) ? len : avail;
  memcpy(dst, mf.data + offset, n);
  return n;
}

const uint8_t* MockStorageAdapter::rawBytes(const char* filename, size_t& out_len) const {
  int idx = findFile(filename);
  if (idx < 0) { out_len = 0; return nullptr; }
  out_len = files_[idx].len;
  return files_[idx].data;
}

// ---------------------------------------------------------------------------
// StorageManager
// ---------------------------------------------------------------------------
StorageManager::StorageManager(IStorageAdapter* adapter) : adapter_(adapter) {
  last_error_[0] = '\0';
}

bool StorageManager::begin() {
  if (!adapter_) {
    recordError("no_storage_adapter");
    return false;
  }
  if (!adapter_->mount()) {
    recordError("littlefs_mount_failed_no_autoformat");
    return false;
  }
  last_error_[0] = '\0';
  full_stopped_ = (adapter_->freeBytes() < STOP_RECORDING_FREE_BYTES);
  if (full_stopped_) {
    recordError("storage_full_recording_stopped");
  }
  return true;
}

void StorageManager::recordError(const char* msg) {
  write_errors_++;
  copyStr(last_error_, sizeof(last_error_), msg);
}

bool StorageManager::enqueue(const char* line, size_t len) {
  if (len >= JSONL_BUF_CAP) {
    dropped_++;
    recordError("line_exceeds_queue_cap");
    return false;
  }
  if (q_count_ >= EVENT_QUEUE_CAP) {
    dropped_++;
    recordError("retry_buffer_full");
    return false;
  }
  size_t tail = (q_head_ + q_count_) % EVENT_QUEUE_CAP;
  memcpy(queue_[tail].data, line, len);
  queue_[tail].len = len;
  q_count_++;
  return true;
}

void StorageManager::retryQueued(const char* filename) {
  if (!adapter_ || !adapter_->isMounted() || full_stopped_) return;
  while (q_count_ > 0) {
    QueuedLine& q = queue_[q_head_];
    if (!adapter_->appendBytes(filename, reinterpret_cast<const uint8_t*>(q.data), q.len, true)) {
      return;
    }
    q_head_ = (q_head_ + 1) % EVENT_QUEUE_CAP;
    q_count_--;
  }
}

bool StorageManager::appendControlLine(const char* filename, const char* line, size_t len) {
  if (!adapter_ || !adapter_->isMounted()) {
    recordError("storage_not_mounted");
    return false;
  }
  if (!adapter_->appendBytes(filename, reinterpret_cast<const uint8_t*>(line), len, true)) {
    recordError("control_write_failed");
    return false;
  }
  return true;
}

bool StorageManager::appendLine(const char* filename, const char* line, size_t len) {
  if (!adapter_ || !adapter_->isMounted()) {
    recordError("storage_not_mounted");
    enqueue(line, len);
    return false;
  }
  if (full_stopped_ || adapter_->freeBytes() < STOP_RECORDING_FREE_BYTES) {
    full_stopped_ = true;
    dropped_++;
    recordError("storage_full_recording_stopped");
    return false;
  }
  retryQueued(filename);
  if (q_count_ > 0) {
    enqueue(line, len);
    return false;
  }
  bool flush_now = (++writes_since_flush_ >= FLUSH_EVERY_N_EVENTS);
  if (flush_now) writes_since_flush_ = 0;
  if (!adapter_->appendBytes(filename, reinterpret_cast<const uint8_t*>(line), len, flush_now)) {
    recordError("append_write_failed");
    enqueue(line, len);
    return false;
  }
  if (adapter_->freeBytes() < STOP_RECORDING_FREE_BYTES) {
    full_stopped_ = true;
  }
  return true;
}

bool StorageManager::writeReferenceManifest(const char* session_id, const char* filename,
                                            int32_t event_count, const char final_hash[HASH_CAP],
                                            const char genesis_hash[HASH_CAP]) {
  if (!adapter_ || !adapter_->isMounted()) return false;
  uint32_t sz = 0;
  char fsha[HASH_CAP];
  if (!adapter_->fileSize(filename, sz) || !adapter_->fileSha256(filename, fsha)) return false;

  char manifest[768];
  int n = snprintf(
      manifest, sizeof(manifest),
      "{\"manifest_version\":\"1.0\",\"manifest_type\":\"vestige.trusted_reference\","
      "\"synthetic\":%s,\"device_id\":\"%s\","
      "\"preservation_note\":\"Generated on-device at session end; copy to an independent store before relying on it as a trusted reference.\","
      "\"sessions\":[{\"session_id\":\"%s\",\"filename\":\"%s\",\"sha256\":\"%s\","
      "\"size_bytes\":%lu,\"event_count\":%ld,\"genesis_hash\":\"%s\",\"final_hash\":\"%s\"}]}\n",
      adapter_->isMock() ? "true" : "false",
      DEFAULT_DEVICE_ID, session_id, filename, fsha,
      static_cast<unsigned long>(sz), static_cast<long>(event_count), genesis_hash, final_hash);
  if (n <= 0 || static_cast<size_t>(n) >= sizeof(manifest)) return false;
  char ref_name[64];
  snprintf(ref_name, sizeof(ref_name), "%s_reference.json", session_id);
  return adapter_->writeFile(ref_name, reinterpret_cast<const uint8_t*>(manifest), static_cast<size_t>(n));
}

StorageInfo StorageManager::info() const {
  StorageInfo st;
  st.mounted = adapter_ && adapter_->isMounted();
  st.is_mock = adapter_ && adapter_->isMock();
  st.full_stopped = full_stopped_;
  st.total_bytes = st.mounted ? adapter_->totalBytes() : 0;
  st.used_bytes  = st.mounted ? adapter_->usedBytes() : 0;
  st.free_bytes  = st.mounted ? adapter_->freeBytes() : 0;
  st.queued_events = static_cast<uint32_t>(q_count_);
  st.dropped_events = dropped_;
  st.write_errors = write_errors_;
  copyStr(st.backend_name, sizeof(st.backend_name), adapter_ ? adapter_->backendName() : "none");
  copyStr(st.last_error, sizeof(st.last_error), last_error_);
  if (!st.mounted || full_stopped_ || dropped_ > 0) {
    st.health = StorageHealth::STOPPED_ERROR;
  } else if (q_count_ > 0) {
    st.health = StorageHealth::DEGRADED_BUFFERING;
  } else if (st.free_bytes < LOW_STORAGE_WARN_BYTES) {
    st.health = StorageHealth::LOW_SPACE;
  } else {
    st.health = StorageHealth::OK;
  }
  return st;
}

}  // namespace vestige
