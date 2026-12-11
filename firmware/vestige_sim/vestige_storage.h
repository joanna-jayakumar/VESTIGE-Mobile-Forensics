#pragma once
/**
 * VESTIGE Append-Oriented Evidence Storage Abstraction (Phase C: LittleFS)
 *
 * - Primary physical backend: LittleFsStorageAdapter (ESP32 internal flash LittleFS).
 *   CRITICAL: Production firmware ALWAYS mounts with LittleFS.begin(false) and NEVER
 *   auto-formats on mount failure, preserving any existing flash evidence.
 * - Optional future backend: IStorageAdapter keeps the contract backend-agnostic so
 *   removable microSD can be re-added later without redesign.
 * - Mock backend: MockStorageAdapter for hardware-independent automated testing.
 * - Enforces STOP_RECORDING_FREE_BYTES (32 KB) reserve so old evidence is never
 *   silently overwritten or deleted when flash fills up.
 */
#include <stddef.h>
#include <stdint.h>
#include "vestige_config.h"
#include "vestige_types.h"

namespace vestige {

// Validate safe session filename (^[A-Za-z0-9_.\-]{1,60}\.jsonl$).
bool isSafeEvidenceFilename(const char* name);

class IStorageAdapter {
 public:
  virtual ~IStorageAdapter() = default;
  virtual bool mount() = 0;
  virtual bool isMounted() const = 0;
  virtual bool isMock() const = 0;
  virtual const char* backendName() const = 0;
  virtual uint64_t totalBytes() const = 0;
  virtual uint64_t usedBytes() const = 0;
  virtual uint64_t freeBytes() const = 0;
  virtual bool exists(const char* filename) const = 0;
  virtual bool appendBytes(const char* filename, const uint8_t* data, size_t len, bool flush_now) = 0;
  virtual bool writeFile(const char* filename, const uint8_t* data, size_t len) = 0;
  virtual bool checkTrailingNewline(const char* filename, bool& out_complete) const = 0;
  virtual size_t listJsonlFiles(FileEntry* out, size_t max_entries) const = 0;
  virtual bool fileSize(const char* filename, uint32_t& out_size) const = 0;
  virtual bool fileSha256(const char* filename, char out_hex[HASH_CAP]) const = 0;
  virtual size_t readChunk(const char* filename, uint32_t offset, uint8_t* dst, size_t len) const = 0;
};

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
class LittleFsStorageAdapter : public IStorageAdapter {
 public:
  bool mount() override;
  bool isMounted() const override { return mounted_; }
  bool isMock() const override { return false; }
  const char* backendName() const override { return "littlefs"; }
  uint64_t totalBytes() const override;
  uint64_t usedBytes() const override;
  uint64_t freeBytes() const override;
  bool exists(const char* filename) const override;
  bool appendBytes(const char* filename, const uint8_t* data, size_t len, bool flush_now) override;
  bool writeFile(const char* filename, const uint8_t* data, size_t len) override;
  bool checkTrailingNewline(const char* filename, bool& out_complete) const override;
  size_t listJsonlFiles(FileEntry* out, size_t max_entries) const override;
  bool fileSize(const char* filename, uint32_t& out_size) const override;
  bool fileSha256(const char* filename, char out_hex[HASH_CAP]) const override;
  size_t readChunk(const char* filename, uint32_t offset, uint8_t* dst, size_t len) const override;

 private:
  bool mounted_ = false;
};
#endif

/**
 * Deterministic in-memory storage adapter for hardware-independent development
 * and automated failure-injection / storage-full testing.
 */
class MockStorageAdapter : public IStorageAdapter {
 public:
#ifdef VESTIGE_HOST_TEST
  static constexpr size_t MAX_FILES = 8;
  static constexpr size_t MAX_FILE_BYTES = 65536;
#else
  static constexpr size_t MAX_FILES = 4;
  static constexpr size_t MAX_FILE_BYTES = 16384;
#endif

  MockStorageAdapter();
  bool mount() override;
  bool isMounted() const override { return mounted_; }
  bool isMock() const override { return true; }
  const char* backendName() const override { return "simulated"; }
  uint64_t totalBytes() const override { return total_bytes_; }
  uint64_t usedBytes() const override { return (total_bytes_ > free_bytes_) ? (total_bytes_ - free_bytes_) : total_bytes_; }
  uint64_t freeBytes() const override { return free_bytes_; }
  bool exists(const char* filename) const override;
  bool appendBytes(const char* filename, const uint8_t* data, size_t len, bool flush_now) override;
  bool writeFile(const char* filename, const uint8_t* data, size_t len) override;
  bool checkTrailingNewline(const char* filename, bool& out_complete) const override;
  size_t listJsonlFiles(FileEntry* out, size_t max_entries) const override;
  bool fileSize(const char* filename, uint32_t& out_size) const override;
  bool fileSha256(const char* filename, char out_hex[HASH_CAP]) const override;
  size_t readChunk(const char* filename, uint32_t offset, uint8_t* dst, size_t len) const override;

  // Test fault injection helpers
  void setForceWriteError(bool fail) { force_write_error_ = fail; }
  void setFreeBytes(uint64_t bytes) { free_bytes_ = bytes; }
  const uint8_t* rawBytes(const char* filename, size_t& out_len) const;

 private:
  struct MemFile {
    bool     used = false;
    char     name[64];
    uint8_t  data[MAX_FILE_BYTES];
    size_t   len = 0;
  };
  bool     mounted_ = false;
  bool     force_write_error_ = false;
  uint64_t total_bytes_ = 1441792ULL;  // Matches observed LittleFS capacity
  uint64_t free_bytes_  = 1433600ULL;
  MemFile  files_[MAX_FILES];
  int findFile(const char* filename) const;
  int findOrCreate(const char* filename);
};

/**
 * High-level evidence storage manager with bounded retry buffering,
 * storage-full protection, and health reporting.
 */
class StorageManager {
 public:
  explicit StorageManager(IStorageAdapter* adapter);
  bool begin();

  // Normal append: enforces STOP_RECORDING_FREE_BYTES reserve (never overwrites old evidence).
  bool appendLine(const char* filename, const char* line, size_t len);

  // Control append (SESSION_END / STORAGE_ERROR): allowed into the reserved 32 KB headroom.
  bool appendControlLine(const char* filename, const char* line, size_t len);

  void retryQueued(const char* filename);
  bool writeReferenceManifest(const char* session_id, const char* filename,
                              int32_t event_count, const char final_hash[HASH_CAP],
                              const char genesis_hash[HASH_CAP]);

  IStorageAdapter* adapter() const { return adapter_; }
  bool isFullStopped() const { return full_stopped_; }
  StorageInfo info() const;

 private:
  IStorageAdapter* adapter_;
  struct QueuedLine {
    char   data[JSONL_BUF_CAP];
    size_t len = 0;
  };
  QueuedLine queue_[EVENT_QUEUE_CAP];
  size_t     q_head_ = 0;
  size_t     q_count_ = 0;
  bool       full_stopped_ = false;
  uint32_t   dropped_ = 0;
  uint32_t   write_errors_ = 0;
  uint32_t   writes_since_flush_ = 0;
  char       last_error_[64];

  void recordError(const char* msg);
  bool enqueue(const char* line, size_t len);
};

}  // namespace vestige
