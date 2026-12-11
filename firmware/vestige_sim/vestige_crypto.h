#pragma once
/**
 * VESTIGE Cryptographic Integrity Module (Cross-Language Compatible with Python)
 *
 * Implements:
 *   - SHA-256 (mbedTLS on ESP32-S3; self-contained FIPS 180-4 in host tests)
 *   - Session genesis hash: SHA-256("VESTIGE-GENESIS/1\n" + device_id + "\n" + session_id + "\n")
 *   - Canonical event bytes: "VESTIGE-EVT/1\n" + 29 key=value lines in exact schema order
 *   - Schema-compliant JSON Lines serializer
 *
 * Security note: An unkeyed SHA-256 hash chain detects isolated edits, deletions,
 * insertions or reordering, but does not prove authorship or prevent an attacker
 * with full file write access from recomputing an entire chain.
 */
#include <stddef.h>
#include <stdint.h>
#include "vestige_types.h"

namespace vestige {

// Compute lowercase 64-char hex SHA-256 digest of arbitrary bytes.
void sha256Hex(const uint8_t* data, size_t len, char out_hex[HASH_CAP]);

// Incremental SHA-256 streaming helper (used for file hashing during VSP/1 transfers).
struct Sha256Stream {
  uint32_t state[8];
  uint64_t bitcount;
  uint8_t  buf[64];
  size_t   buflen;
#if !defined(VESTIGE_HOST_TEST) && defined(ESP32)
  void*    hw_ctx;
#endif
  void begin();
  void update(const uint8_t* data, size_t len);
  void finish(char out_hex[HASH_CAP]);
};

// Validate whether a string satisfies schema ASCII regex ^[A-Za-z0-9_.:\-/]{1,96}$.
bool isValidSchemaString(const char* s);

// Compute session genesis hash for seq == 1 prev_hash.
bool computeGenesisHash(const char* device_id, const char* session_id, char out_hex[HASH_CAP]);

// Build canonical VESTIGE-EVT/1 ASCII bytes into out_buf. Returns byte length, or 0 on overflow.
size_t buildCanonicalBytes(const EvidenceEvent& ev, char* out_buf, size_t cap);

// Compute event hash from canonical bytes and write to out_hex. Returns true on success.
bool computeEventHash(const EvidenceEvent& ev, char out_hex[HASH_CAP]);

// Seal an event with prev_hash and computed hash. Returns true on success.
bool sealEvent(EvidenceEvent& ev, const char prev_hash[HASH_CAP]);

// Serialize event to one '\n'-terminated JSON Lines record matching Python evidence_io.py.
// Returns byte length written, or 0 on overflow.
size_t serializeEventJsonl(const EvidenceEvent& ev, char* out_buf, size_t cap);

}  // namespace vestige
