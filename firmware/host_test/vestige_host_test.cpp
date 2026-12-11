/**
 * VESTIGE Phase B — Host-Side C++17 Verification Harness
 *
 * Compile & run with any standard C++17 compiler (e.g. MinGW g++ or clang++):
 *   g++ -std=c++17 -DVESTIGE_HOST_TEST -DVESTIGE_MOCK_HARDWARE=1 -Ifirmware/vestige_sim ^
 *       firmware/host_test/vestige_host_test.cpp ^
 *       firmware/vestige_sim/vestige_crypto.cpp ^
 *       firmware/vestige_sim/vestige_selftest.cpp ^
 *       firmware/vestige_sim/vestige_clock.cpp ^
 *       firmware/vestige_sim/vestige_storage.cpp ^
 *       firmware/vestige_sim/vestige_session.cpp ^
 *       firmware/vestige_sim/vestige_touch.cpp ^
 *       firmware/vestige_sim/vestige_display.cpp ^
 *       firmware/vestige_sim/vestige_apps.cpp ^
 *       firmware/vestige_sim/vestige_serial.cpp ^
 *       -o firmware_host_test.exe
 *   firmware_host_test.exe [optional_output_jsonl_path]
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <string>

#include "vestige_apps.h"
#include "vestige_clock.h"
#include "vestige_config.h"
#include "vestige_crypto.h"
#include "vestige_display.h"
#include "vestige_selftest.h"
#include "vestige_serial.h"
#include "vestige_session.h"
#include "vestige_storage.h"
#include "vestige_touch.h"

using namespace vestige;

class BufferSerialChannel : public ISerialChannel {
 public:
  std::string rx;
  std::string tx;
  size_t pos = 0;
  bool available() override { return pos < rx.size(); }
  int readByte() override { return (pos < rx.size()) ? static_cast<unsigned char>(rx[pos++]) : -1; }
  size_t writeBytes(const uint8_t* data, size_t len) override {
    tx.append(reinterpret_cast<const char*>(data), len);
    return len;
  }
  void sendCmd(const char* cmd) { rx.append(cmd); rx.push_back('\n'); }
};

static void testCryptoVectors() {
  SelfTestReport r = runCryptoSelfTest();
  assert(r.genesis_ok);
  assert(r.vectors_passed == r.vectors_total);
  assert(r.final_chain_ok);
  assert(r.all_passed());
  printf("[PASS] Cross-language crypto vectors (%d/%d)\n", r.vectors_passed, r.vectors_total);
}

static void testClockAndRollover() {
  ClockManager clk;
  clk.begin(0xFFFFFFF0u);
  int64_t utc = 0;
  assert(!clk.isSynced());
  assert(!clk.currentUtcMs(utc));

  // Cross 32-bit millis() wraparound
  uint64_t u1 = clk.update(0xFFFFFFF0u);
  uint64_t u2 = clk.update(0x00000010u);  // +32 ms across rollover
  assert(u2 == u1 + 32ULL);

  int64_t delta = 0;
  clk.applySync(1765094400000LL, TimeSource::HOST_SYNC, delta);
  assert(clk.isSynced() && delta == 0);
  assert(clk.currentUtcMs(utc) && utc == 1765094400000LL);
  printf("[PASS] Clock rollover & sync\n");
}

static void testCalibrationAndGestures() {
  TouchCalibration cal;
  assert(cal.calibrateTwoPoint(400, 400, 3600, 3600, 20));
  int16_t sx = 0, sy = 0;
  cal.mapToScreen(400, 400, sx, sy);
  assert(sx >= 18 && sx <= 22 && sy >= 18 && sy <= 22);

  GestureEngine ge(nullptr, &cal);
  GestureEvent g;

  // 1. Debounce (< 20 ms ignored)
  assert(!ge.processSample(true, 100, 100, 1000, g));
  assert(!ge.processSample(false, 100, 100, 1010, g));

  // 2. Single TAP (emitted after double-tap window expires)
  assert(!ge.processSample(true, 100, 100, 2000, g));
  assert(!ge.processSample(false, 101, 100, 2080, g));
  assert(ge.processSample(false, 0, 0, 2500, g));
  assert(g.type == GestureType::TAP && !g.has_direction);

  // 3. DOUBLE_TAP
  assert(!ge.processSample(true, 120, 150, 3000, g));
  assert(!ge.processSample(false, 120, 150, 3070, g));
  assert(!ge.processSample(true, 122, 151, 3200, g));
  assert(ge.processSample(false, 121, 151, 3270, g));
  assert(g.type == GestureType::DOUBLE_TAP);

  // 4. LONG_PRESS
  assert(!ge.processSample(true, 80, 80, 4000, g));
  assert(ge.processSample(false, 82, 81, 4700, g));
  assert(g.type == GestureType::LONG_PRESS);

  // 5. SWIPE_UP (displacement vs path length)
  assert(!ge.processSample(true, 120, 280, 5000, g));
  assert(!ge.processSample(true, 140, 200, 5080, g));  // curved intermediate point
  assert(ge.processSample(false, 120, 120, 5180, g));
  assert(g.type == GestureType::SWIPE_UP);
  assert(g.distance_px == 160);
  assert(g.path_length_px > g.distance_px);
  assert(g.has_direction && g.direction_deg == 270);

  // 6. DRAG (slow movement > 500 ms)
  assert(!ge.processSample(true, 30, 196, 6000, g));
  assert(ge.processSample(false, 180, 196, 6800, g));
  assert(g.type == GestureType::DRAG && g.direction_deg == 0);
  printf("[PASS] Touch calibration & gesture engine\n");
}

static void testEndToEndSessionStorageAndVsp(const char* out_path) {
  ClockManager clk;
  clk.begin(1000);
  MockStorageAdapter raw_sd;
  StorageManager storage(&raw_sd);
  assert(storage.begin());
  MockPrefsAdapter prefs;
  SessionManager sess(&clk, &storage, &prefs);
  assert(sess.startSession());

  TouchCalibration cal;
  MockDisplayAdapter disp;
  UiRenderer ui(&disp);
  PhoneAppController app(&sess, &clk, &storage, &ui, &cal);
  app.begin();

  // Simulate VSP/1 TIME sync
  BufferSerialChannel ch;
  VspSerialHandler vsp(&ch, &sess, &clk, &storage);
  ch.sendCmd("HELLO");
  vsp.poll();
  assert(ch.tx.find("\"protocol\":\"VSP/1\"") != std::string::npos);

  ch.tx.clear();
  ch.sendCmd("TIME 1765094400000");
  vsp.poll();
  assert(ch.tx.find("\"type\":\"time_ack\"") != std::string::npos);
  assert(clk.isSynced());

  // Scripted gestures: unlock -> open Messages -> thread -> long press msg -> cancel -> delete -> home -> Browser -> clear history -> end session
  auto sendG = [&](GestureType t, int16_t x0, int16_t y0, int16_t x1, int16_t y1, int32_t dur, uint32_t adv_ms) {
    clk.update(static_cast<uint32_t>(clk.uptimeMs() + adv_ms));
    GestureEvent g;
    g.type = t; g.x0 = x0; g.y0 = y0; g.x1 = x1; g.y1 = y1;
    g.duration_ms = dur;
    g.dx = x1 - x0; g.dy = y1 - y0;
    g.distance_px = isqrtRound(static_cast<int64_t>(g.dx) * g.dx + static_cast<int64_t>(g.dy) * g.dy);
    g.speed_pxps = (g.distance_px * 1000) / (dur > 0 ? dur : 1);
    g.has_direction = (t >= GestureType::SWIPE_UP);
    g.direction_deg = (t == GestureType::SWIPE_UP) ? 270 : 0;
    app.handleGesture(g);
    app.renderIfNeeded();
  };

  sendG(GestureType::SWIPE_UP, 120, 285, 120, 120, 180, 500);  // Unlock
  sendG(GestureType::TAP, 40, 120, 40, 120, 90, 600);          // Open Messages (tile 0)
  sendG(GestureType::TAP, 100, 64, 100, 64, 85, 600);          // Open thread 0
  sendG(GestureType::LONG_PRESS, 100, 64, 100, 64, 700, 900);  // Options on MSG-0101
  sendG(GestureType::TAP, 100, 276, 100, 276, 80, 400);        // Cancel delete
  sendG(GestureType::LONG_PRESS, 100, 64, 100, 64, 700, 900);  // Options again
  sendG(GestureType::TAP, 100, 244, 100, 244, 80, 400);        // Confirm delete
  sendG(GestureType::SWIPE_UP, 120, 308, 120, 150, 190, 500);  // Home
  sendG(GestureType::TAP, 120, 250, 120, 250, 90, 600);        // Open Browser (tile 7)
  sendG(GestureType::TAP, 210, 28, 210, 28, 80, 500);          // History
  sendG(GestureType::TAP, 210, 28, 210, 28, 80, 500);          // Clear prompt
  sendG(GestureType::TAP, 100, 244, 100, 244, 85, 400);        // Confirm clear

  // Test storage fault injection + recovery without losing records
  raw_sd.setForceWriteError(true);
  sendG(GestureType::SWIPE_UP, 120, 308, 120, 150, 180, 400);  // Home (buffered)
  assert(storage.info().health == StorageHealth::DEGRADED_BUFFERING);
  raw_sd.setForceWriteError(false);
  assert(sess.endSession());
  assert(storage.info().queued_events == 0);
  assert(storage.info().dropped_events == 0);

  // Test VSP/1 LIST, GET, and path traversal rejection
  ch.tx.clear();
  ch.sendCmd("LIST");
  vsp.poll();
  assert(ch.tx.find("S0001.jsonl") != std::string::npos);

  ch.tx.clear();
  ch.sendCmd("GET ../secret.jsonl");
  vsp.poll();
  assert(ch.tx.find("invalid_filename") != std::string::npos);

  ch.tx.clear();
  ch.sendCmd("SELFTEST");
  vsp.poll();
  assert(ch.tx.find("\"passed\":true") != std::string::npos);

  if (out_path && out_path[0] != '\0') {
    size_t len = 0;
    const uint8_t* raw = raw_sd.rawBytes("S0001.jsonl", len);
    assert(raw && len > 0);
    FILE* f = fopen(out_path, "wb");
    assert(f != nullptr);
    fwrite(raw, 1, len, f);
    fclose(f);
  }
  printf("[PASS] End-to-end session, storage fault-recovery & VSP/1\n");
}

int main(int argc, char** argv) {
  testCryptoVectors();
  testClockAndRollover();
  testCalibrationAndGestures();
  testEndToEndSessionStorageAndVsp(argc > 1 ? argv[1] : nullptr);
  printf("ALL VESTIGE C++ HOST TESTS PASSED.\n");
  return 0;
}
