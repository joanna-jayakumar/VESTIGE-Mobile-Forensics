#include "vestige_selftest.h"
#include "vestige_config.h"
#include "vestige_crypto.h"
#include "vestige_test_vectors.h"

#include <string.h>

namespace vestige {

SelfTestReport runCryptoSelfTest() {
  SelfTestReport rep;
  rep.vectors_total = TV_COUNT;

  char gen[HASH_CAP];
  if (computeGenesisHash(TV_DEVICE_ID, TV_SESSION_ID, gen) &&
      strcmp(gen, TV_GENESIS_HASH) == 0) {
    rep.genesis_ok = true;
  }

  char prev[HASH_CAP];
  copyStr(prev, sizeof(prev), gen);

  for (int i = 0; i < TV_COUNT; ++i) {
    const CryptoTestVector& tv = CRYPTO_TEST_VECTORS[i];
    EvidenceEvent ev;
    ev.clear();
    copyStr(ev.device_id, sizeof(ev.device_id), tv.device_id);
    copyStr(ev.firmware_version, sizeof(ev.firmware_version), tv.firmware_version);
    copyStr(ev.session_id, sizeof(ev.session_id), tv.session_id);
    ev.boot_id = tv.boot_id;
    copyStr(ev.event_id, sizeof(ev.event_id), tv.event_id);
    ev.seq = tv.seq;
    ev.has_utc_ms = tv.has_utc_ms;
    ev.utc_ms = tv.utc_ms;
    ev.uptime_ms = tv.uptime_ms;
    copyStr(ev.ts_source, sizeof(ev.ts_source), tv.ts_source);
    copyStr(ev.clock_sync, sizeof(ev.clock_sync), tv.clock_sync);
    copyStr(ev.event_type, sizeof(ev.event_type), tv.event_type);
    copyStr(ev.app, sizeof(ev.app), tv.app);
    copyStr(ev.prev_screen, sizeof(ev.prev_screen), tv.prev_screen);
    copyStr(ev.screen, sizeof(ev.screen), tv.screen);
    copyStr(ev.action, sizeof(ev.action), tv.action);
    ev.has_touch = tv.has_touch;
    ev.touch_x0 = tv.touch_x0;
    ev.touch_y0 = tv.touch_y0;
    ev.touch_x1 = tv.touch_x1;
    ev.touch_y1 = tv.touch_y1;
    copyStr(ev.gesture, sizeof(ev.gesture), tv.gesture);
    ev.duration_ms = tv.duration_ms;
    ev.distance_px = tv.distance_px;
    ev.has_direction_deg = tv.has_direction_deg;
    ev.direction_deg = tv.direction_deg;
    ev.speed_pxps = tv.speed_pxps;
    copyStr(ev.object_id, sizeof(ev.object_id), tv.object_id);
    copyStr(ev.outcome, sizeof(ev.outcome), tv.outcome);
    copyStr(ev.detail, sizeof(ev.detail), tv.detail);
    copyStr(ev.prev_hash, sizeof(ev.prev_hash), prev);

    char canon[CANONICAL_BUF_CAP];
    size_t clen = buildCanonicalBytes(ev, canon, sizeof(canon));
    bool canon_ok = (clen > 0) && (strcmp(canon, tv.expected_canonical) == 0);
    bool seal_ok = sealEvent(ev, prev);
    bool prev_ok = (strcmp(ev.prev_hash, tv.expected_prev_hash) == 0);
    bool hash_ok = (strcmp(ev.hash, tv.expected_hash) == 0);

    if (canon_ok && seal_ok && prev_ok && hash_ok) {
      rep.vectors_passed++;
    }
    copyStr(prev, sizeof(prev), ev.hash);
  }

  rep.final_chain_ok = (strcmp(prev, TV_FINAL_CHAIN_HASH) == 0);
  return rep;
}

}  // namespace vestige
