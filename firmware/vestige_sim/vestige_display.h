#pragma once
/**
 * VESTIGE 240x320 Portrait Display Adapter & Parchment & Burgundy UI Primitives
 *
 * Physical backend (Phase C verified):
 *   - Adafruit_ILI9341 + Adafruit_GFX over shared SPI bus at 10 MHz, rotation 0.
 *   - Drives Touch T_CS (GPIO 15) HIGH before display transactions.
 * Mock backend:
 *   - MockDisplayAdapter records draw calls for hardware-independent testing.
 */
#include <stdint.h>
#include "vestige_config.h"
#include "vestige_types.h"

namespace vestige {

struct Rect {
  int16_t x, y, w, h;
  bool contains(int16_t px, int16_t py) const {
    return px >= x && px < (x + w) && py >= y && py < (y + h);
  }
};

// Shared layout rectangles matching dashboard/services/apps.py
static constexpr Rect RECT_STATUS_BAR   = {0, 0, 240, 16};
static constexpr Rect RECT_HEADER       = {0, 16, 240, 28};
static constexpr Rect RECT_BACK_BTN     = {0, 16, 48, 28};
static constexpr Rect RECT_HEADER_ACT   = {186, 16, 54, 28};
static constexpr Rect RECT_CONTENT      = {0, 44, 240, 256};
static constexpr Rect RECT_NAV_BAR      = {0, 300, 240, 20};
static constexpr Rect RECT_SHEET_OK     = {16, 230, 208, 32};
static constexpr Rect RECT_SHEET_CANCEL = {16, 266, 208, 28};

class IDisplayAdapter {
 public:
  virtual ~IDisplayAdapter() = default;
  virtual bool begin() = 0;
  virtual void fillScreen(uint16_t color) = 0;
  virtual void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) = 0;
  virtual void drawRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) = 0;
  virtual void drawText(int16_t x, int16_t y, const char* text, uint16_t fg, uint16_t bg, uint8_t size = 1) = 0;
};

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
class AdafruitIli9341DisplayAdapter : public IDisplayAdapter {
 public:
  explicit AdafruitIli9341DisplayAdapter(const HardwarePins& pins);
  bool begin() override;
  void fillScreen(uint16_t color) override;
  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) override;
  void drawRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) override;
  void drawText(int16_t x, int16_t y, const char* text, uint16_t fg, uint16_t bg, uint8_t size = 1) override;

 private:
  HardwarePins pins_;
  bool ready_ = false;
  void deselectOtherSpi() const;
};
#endif

class MockDisplayAdapter : public IDisplayAdapter {
 public:
  bool begin() override { ready_ = true; return true; }
  void fillScreen(uint16_t) override { full_redraws_++; draw_ops_++; }
  void fillRect(int16_t, int16_t, int16_t, int16_t, uint16_t) override { draw_ops_++; }
  void drawRect(int16_t, int16_t, int16_t, int16_t, uint16_t) override { draw_ops_++; }
  void drawText(int16_t, int16_t, const char* text, uint16_t, uint16_t, uint8_t) override {
    draw_ops_++;
    if (text) copyStr(last_text_, sizeof(last_text_), text);
  }
  uint32_t drawOps() const { return draw_ops_; }
  uint32_t fullRedraws() const { return full_redraws_; }
  const char* lastText() const { return last_text_; }

 private:
  bool ready_ = false;
  uint32_t draw_ops_ = 0;
  uint32_t full_redraws_ = 0;
  char last_text_[64] = "";
};

/**
 * Reusable Parchment & Burgundy UI drawing components.
 */
class UiRenderer {
 public:
  explicit UiRenderer(IDisplayAdapter* disp) : disp_(disp) {}

  void drawBootScreen(const char* device_id, const char* fw_ver, bool fs_ok, bool selftest_ok);
  void drawStatusBar(const char* time_str, bool recording, StorageHealth storage_health, bool streaming = false);
  void drawHeader(const char* title, bool show_back, const char* right_action = nullptr);
  void drawNavBar();
  void drawButton(const Rect& r, const char* label, bool primary = false, bool danger = false);
  void drawListRow(int index, const char* title, const char* subtitle, bool selected = false);
  void drawAppTile(int index, const char* glyph, const char* label, uint16_t tone);
  void drawConfirmSheet(const char* title, const char* confirm_label = "Delete");
  void drawBanner(const char* title, const char* line1, const char* line2, bool is_error);
  void drawTargetCross(int16_t cx, int16_t cy);

  IDisplayAdapter* display() const { return disp_; }

 private:
  IDisplayAdapter* disp_;
};

}  // namespace vestige
