#include "vestige_crypto.h"
#include "vestige_config.h"

#include <stdio.h>
#include <inttypes.h>

#if !defined(VESTIGE_HOST_TEST) && defined(ESP32) && defined(__has_include)
#  if __has_include(<mbedtls/sha256.h>)
#    define VESTIGE_USE_MBEDTLS_SHA256 1
#    include <mbedtls/sha256.h>
#  endif
#endif

namespace vestige {

namespace {

static const char HEX_DIGITS[16] = {
  '0','1','2','3','4','5','6','7','8','9','a','b','c','d','e','f'
};

void bytesToHex(const uint8_t digest[32], char out_hex[HASH_CAP]) {
  for (int i = 0; i < 32; ++i) {
    out_hex[i * 2]     = HEX_DIGITS[(digest[i] >> 4) & 0x0F];
    out_hex[i * 2 + 1] = HEX_DIGITS[digest[i] & 0x0F];
  }
  out_hex[64] = '\0';
}

// ---------------------------------------------------------------------------
// Compact FIPS 180-4 SHA-256 (used in host tests and as portable fallback)
// ---------------------------------------------------------------------------
static const uint32_t SHA256_K[64] = {
  0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
  0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
  0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
  0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
  0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
  0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
  0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
  0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};

inline uint32_t rotr(uint32_t x, uint32_t n) { return (x >> n) | (x << (32 - n)); }

void sha256Transform(uint32_t state[8], const uint8_t block[64]) {
  uint32_t w[64];
  for (int i = 0; i < 16; ++i) {
    w[i] = (static_cast<uint32_t>(block[i * 4]) << 24) |
           (static_cast<uint32_t>(block[i * 4 + 1]) << 16) |
           (static_cast<uint32_t>(block[i * 4 + 2]) << 8) |
           static_cast<uint32_t>(block[i * 4 + 3]);
  }
  for (int i = 16; i < 64; ++i) {
    uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
    uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
    w[i] = w[i - 16] + s0 + w[i - 7] + s1;
  }
  uint32_t a = state[0], b = state[1], c = state[2], d = state[3];
  uint32_t e = state[4], f = state[5], g = state[6], h = state[7];
  for (int i = 0; i < 64; ++i) {
    uint32_t S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
    uint32_t ch = (e & f) ^ ((~e) & g);
    uint32_t t1 = h + S1 + ch + SHA256_K[i] + w[i];
    uint32_t S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
    uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
    uint32_t t2 = S0 + maj;
    h = g; g = f; f = e; e = d + t1;
    d = c; c = b; b = a; a = t1 + t2;
  }
  state[0] += a; state[1] += b; state[2] += c; state[3] += d;
  state[4] += e; state[5] += f; state[6] += g; state[7] += h;
}

bool appendRaw(char* buf, size_t cap, size_t& pos, const char* s) {
  while (*s) {
    if (pos + 1 >= cap) return false;
    buf[pos++] = *s++;
  }
  buf[pos] = '\0';
  return true;
}

bool appendFieldStr(char* buf, size_t cap, size_t& pos, const char* name, const char* val) {
  if (!appendRaw(buf, cap, pos, name)) return false;
  if (!appendRaw(buf, cap, pos, "=")) return false;
  if (!appendRaw(buf, cap, pos, (val && val[0] != '\0') ? val : "~")) return false;
  return appendRaw(buf, cap, pos, "\n");
}

bool appendFieldInt(char* buf, size_t cap, size_t& pos, const char* name, bool present, int64_t val) {
  if (!appendRaw(buf, cap, pos, name)) return false;
  if (!appendRaw(buf, cap, pos, "=")) return false;
  if (!present) {
    return appendRaw(buf, cap, pos, "~\n");
  }
  char tmp[32];
  int n = snprintf(tmp, sizeof(tmp), "%" PRId64 "\n", val);
  if (n < 0 || static_cast<size_t>(n) >= sizeof(tmp)) return false;
  return appendRaw(buf, cap, pos, tmp);
}

bool appendJsonStr(char* buf, size_t cap, size_t& pos, const char* key, const char* val, bool comma) {
  if (comma && !appendRaw(buf, cap, pos, ",")) return false;
  if (!appendRaw(buf, cap, pos, "\"")) return false;
  if (!appendRaw(buf, cap, pos, key)) return false;
  if (!appendRaw(buf, cap, pos, "\":")) return false;
  if (!val || val[0] == '\0') {
    return appendRaw(buf, cap, pos, "null");
  }
  if (!appendRaw(buf, cap, pos, "\"")) return false;
  if (!appendRaw(buf, cap, pos, val)) return false;
  return appendRaw(buf, cap, pos, "\"");
}

bool appendJsonInt(char* buf, size_t cap, size_t& pos, const char* key, bool present, int64_t val, bool comma) {
  if (comma && !appendRaw(buf, cap, pos, ",")) return false;
  if (!appendRaw(buf, cap, pos, "\"")) return false;
  if (!appendRaw(buf, cap, pos, key)) return false;
  if (!appendRaw(buf, cap, pos, "\":")) return false;
  if (!present) {
    return appendRaw(buf, cap, pos, "null");
  }
  char tmp[32];
  int n = snprintf(tmp, sizeof(tmp), "%" PRId64, val);
  if (n < 0 || static_cast<size_t>(n) >= sizeof(tmp)) return false;
  return appendRaw(buf, cap, pos, tmp);
}

}  // namespace

void Sha256Stream::begin() {
  state[0] = 0x6a09e667; state[1] = 0xbb67ae85; state[2] = 0x3c6ef372; state[3] = 0xa54ff53a;
  state[4] = 0x510e527f; state[5] = 0x9b05688c; state[6] = 0x1f83d9ab; state[7] = 0x5be0cd19;
  bitcount = 0;
  buflen = 0;
}

void Sha256Stream::update(const uint8_t* data, size_t len) {
  for (size_t i = 0; i < len; ++i) {
    buf[buflen++] = data[i];
    if (buflen == 64) {
      sha256Transform(state, buf);
      bitcount += 512;
      buflen = 0;
    }
  }
}

void Sha256Stream::finish(char out_hex[HASH_CAP]) {
  uint64_t total_bits = bitcount + static_cast<uint64_t>(buflen) * 8ULL;
  buf[buflen++] = 0x80;
  if (buflen > 56) {
    while (buflen < 64) buf[buflen++] = 0x00;
    sha256Transform(state, buf);
    buflen = 0;
  }
  while (buflen < 56) buf[buflen++] = 0x00;
  for (int i = 7; i >= 0; --i) {
    buf[buflen++] = static_cast<uint8_t>((total_bits >> (i * 8)) & 0xFF);
  }
  sha256Transform(state, buf);

  uint8_t digest[32];
  for (int i = 0; i < 8; ++i) {
    digest[i * 4]     = static_cast<uint8_t>((state[i] >> 24) & 0xFF);
    digest[i * 4 + 1] = static_cast<uint8_t>((state[i] >> 16) & 0xFF);
    digest[i * 4 + 2] = static_cast<uint8_t>((state[i] >> 8) & 0xFF);
    digest[i * 4 + 3] = static_cast<uint8_t>(state[i] & 0xFF);
  }
  bytesToHex(digest, out_hex);
}

void sha256Hex(const uint8_t* data, size_t len, char out_hex[HASH_CAP]) {
#if defined(VESTIGE_USE_MBEDTLS_SHA256)
  uint8_t digest[32];
  mbedtls_sha256_context ctx;
  mbedtls_sha256_init(&ctx);
  mbedtls_sha256_starts(&ctx, 0);  // 0 = SHA-256 (not SHA-224)
  mbedtls_sha256_update(&ctx, data, len);
  mbedtls_sha256_finish(&ctx, digest);
  mbedtls_sha256_free(&ctx);
  bytesToHex(digest, out_hex);
#else
  Sha256Stream s;
  s.begin();
  s.update(data, len);
  s.finish(out_hex);
#endif
}

bool isValidSchemaString(const char* s) {
  if (!s || s[0] == '\0') return false;
  size_t len = 0;
  for (; s[len] != '\0'; ++len) {
    if (len >= 96) return false;
    char c = s[len];
    bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '_' || c == '.' || c == ':' || c == '-' || c == '/';
    if (!ok) return false;
  }
  return len >= 1;
}

bool computeGenesisHash(const char* device_id, const char* session_id, char out_hex[HASH_CAP]) {
  if (!isValidSchemaString(device_id) || !isValidSchemaString(session_id)) return false;
  char buf[256];
  int n = snprintf(buf, sizeof(buf), "%s\n%s\n%s\n", GENESIS_TAG, device_id, session_id);
  if (n <= 0 || static_cast<size_t>(n) >= sizeof(buf)) return false;
  sha256Hex(reinterpret_cast<const uint8_t*>(buf), static_cast<size_t>(n), out_hex);
  return true;
}

size_t buildCanonicalBytes(const EvidenceEvent& ev, char* out_buf, size_t cap) {
  size_t pos = 0;
  bool ok = true;
  ok = ok && appendRaw(out_buf, cap, pos, CANONICAL_TAG);
  ok = ok && appendRaw(out_buf, cap, pos, "\n");
  ok = ok && appendFieldStr(out_buf, cap, pos, "schema_version", ev.schema_version);
  ok = ok && appendFieldStr(out_buf, cap, pos, "device_id", ev.device_id);
  ok = ok && appendFieldStr(out_buf, cap, pos, "firmware_version", ev.firmware_version);
  ok = ok && appendFieldStr(out_buf, cap, pos, "session_id", ev.session_id);
  ok = ok && appendFieldInt(out_buf, cap, pos, "boot_id", true, ev.boot_id);
  ok = ok && appendFieldStr(out_buf, cap, pos, "event_id", ev.event_id);
  ok = ok && appendFieldInt(out_buf, cap, pos, "seq", true, ev.seq);
  ok = ok && appendFieldInt(out_buf, cap, pos, "utc_ms", ev.has_utc_ms, ev.utc_ms);
  ok = ok && appendFieldInt(out_buf, cap, pos, "uptime_ms", true, ev.uptime_ms);
  ok = ok && appendFieldStr(out_buf, cap, pos, "ts_source", ev.ts_source);
  ok = ok && appendFieldStr(out_buf, cap, pos, "clock_sync", ev.clock_sync);
  ok = ok && appendFieldStr(out_buf, cap, pos, "event_type", ev.event_type);
  ok = ok && appendFieldStr(out_buf, cap, pos, "app", ev.app);
  ok = ok && appendFieldStr(out_buf, cap, pos, "prev_screen", ev.prev_screen);
  ok = ok && appendFieldStr(out_buf, cap, pos, "screen", ev.screen);
  ok = ok && appendFieldStr(out_buf, cap, pos, "action", ev.action);
  ok = ok && appendFieldInt(out_buf, cap, pos, "touch_x0", ev.has_touch, ev.touch_x0);
  ok = ok && appendFieldInt(out_buf, cap, pos, "touch_y0", ev.has_touch, ev.touch_y0);
  ok = ok && appendFieldInt(out_buf, cap, pos, "touch_x1", ev.has_touch, ev.touch_x1);
  ok = ok && appendFieldInt(out_buf, cap, pos, "touch_y1", ev.has_touch, ev.touch_y1);
  ok = ok && appendFieldStr(out_buf, cap, pos, "gesture", ev.has_touch ? ev.gesture : nullptr);
  ok = ok && appendFieldInt(out_buf, cap, pos, "duration_ms", ev.has_touch, ev.duration_ms);
  ok = ok && appendFieldInt(out_buf, cap, pos, "distance_px", ev.has_touch, ev.distance_px);
  ok = ok && appendFieldInt(out_buf, cap, pos, "direction_deg", ev.has_touch && ev.has_direction_deg, ev.direction_deg);
  ok = ok && appendFieldInt(out_buf, cap, pos, "speed_pxps", ev.has_touch, ev.speed_pxps);
  ok = ok && appendFieldStr(out_buf, cap, pos, "object_id", ev.object_id);
  ok = ok && appendFieldStr(out_buf, cap, pos, "outcome", ev.outcome);
  ok = ok && appendFieldStr(out_buf, cap, pos, "detail", ev.detail);
  ok = ok && appendFieldStr(out_buf, cap, pos, "prev_hash", ev.prev_hash);
  return ok ? pos : 0;
}

bool computeEventHash(const EvidenceEvent& ev, char out_hex[HASH_CAP]) {
  char buf[CANONICAL_BUF_CAP];
  size_t n = buildCanonicalBytes(ev, buf, sizeof(buf));
  if (n == 0) return false;
  sha256Hex(reinterpret_cast<const uint8_t*>(buf), n, out_hex);
  return true;
}

bool sealEvent(EvidenceEvent& ev, const char prev_hash[HASH_CAP]) {
  copyStr(ev.prev_hash, sizeof(ev.prev_hash), prev_hash);
  return computeEventHash(ev, ev.hash);
}

size_t serializeEventJsonl(const EvidenceEvent& ev, char* out_buf, size_t cap) {
  size_t pos = 0;
  bool ok = appendRaw(out_buf, cap, pos, "{");
  ok = ok && appendJsonStr(out_buf, cap, pos, "schema_version", ev.schema_version, false);
  ok = ok && appendJsonStr(out_buf, cap, pos, "device_id", ev.device_id, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "firmware_version", ev.firmware_version, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "session_id", ev.session_id, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "boot_id", true, ev.boot_id, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "event_id", ev.event_id, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "seq", true, ev.seq, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "utc_ms", ev.has_utc_ms, ev.utc_ms, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "uptime_ms", true, ev.uptime_ms, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "ts_source", ev.ts_source, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "clock_sync", ev.clock_sync, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "event_type", ev.event_type, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "app", ev.app, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "prev_screen", ev.prev_screen, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "screen", ev.screen, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "action", ev.action, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "touch_x0", ev.has_touch, ev.touch_x0, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "touch_y0", ev.has_touch, ev.touch_y0, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "touch_x1", ev.has_touch, ev.touch_x1, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "touch_y1", ev.has_touch, ev.touch_y1, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "gesture", ev.has_touch ? ev.gesture : nullptr, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "duration_ms", ev.has_touch, ev.duration_ms, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "distance_px", ev.has_touch, ev.distance_px, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "direction_deg", ev.has_touch && ev.has_direction_deg, ev.direction_deg, true);
  ok = ok && appendJsonInt(out_buf, cap, pos, "speed_pxps", ev.has_touch, ev.speed_pxps, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "object_id", ev.object_id, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "outcome", ev.outcome, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "detail", ev.detail, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "prev_hash", ev.prev_hash, true);
  ok = ok && appendJsonStr(out_buf, cap, pos, "hash", ev.hash, true);
  ok = ok && appendRaw(out_buf, cap, pos, "}\n");
  return ok ? pos : 0;
}

}  // namespace vestige
