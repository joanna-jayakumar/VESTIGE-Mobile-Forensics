#include "vestige_display.h"

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
#include <Arduino.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
static Adafruit_ILI9341* g_tft = nullptr;
#endif

namespace vestige {

#if !VESTIGE_MOCK_HARDWARE && !defined(VESTIGE_HOST_TEST) && defined(ESP32)
AdafruitIli9341DisplayAdapter::AdafruitIli9341DisplayAdapter(const HardwarePins& pins) : pins_(pins) {}

void AdafruitIli9341DisplayAdapter::deselectOtherSpi() const {
  if (pins_.touch_cs >= 0) digitalWrite(pins_.touch_cs, HIGH);
  if (pins_.sd_cs >= 0)    digitalWrite(pins_.sd_cs, HIGH);
}

bool AdafruitIli9341DisplayAdapter::begin() {
  deselectOtherSpi();
  if (pins_.tft_bl >= 0) {
    pinMode(pins_.tft_bl, OUTPUT);
    digitalWrite(pins_.tft_bl, HIGH);
  }
  if (!g_tft) {
    g_tft = new Adafruit_ILI9341(&SPI, pins_.tft_dc, pins_.tft_cs, pins_.tft_rst);
  }
  g_tft->begin(pins_.tft_spi_hz);
  g_tft->setRotation(DISPLAY_ROTATION);
  g_tft->setTextWrap(false);
  g_tft->fillScreen(COL_PARCHMENT);
  ready_ = true;
  return true;
}

void AdafruitIli9341DisplayAdapter::fillScreen(uint16_t color) {
  if (!ready_ || !g_tft) return;
  deselectOtherSpi();
  g_tft->fillScreen(color);
}

void AdafruitIli9341DisplayAdapter::fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) {
  if (!ready_ || !g_tft) return;
  deselectOtherSpi();
  g_tft->fillRect(x, y, w, h, color);
}

void AdafruitIli9341DisplayAdapter::drawRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) {
  if (!ready_ || !g_tft) return;
  deselectOtherSpi();
  g_tft->drawRect(x, y, w, h, color);
}

void AdafruitIli9341DisplayAdapter::drawText(int16_t x, int16_t y, const char* text, uint16_t fg, uint16_t bg, uint8_t size) {
  if (!ready_ || !g_tft) return;
  deselectOtherSpi();
  g_tft->setCursor(x, y);
  g_tft->setTextColor(fg, bg);
  g_tft->setTextSize(size);
  g_tft->print(text ? text : "");
}
#endif

void UiRenderer::drawBootScreen(const char* device_id, const char* fw_ver, bool fs_ok, bool selftest_ok) {
  if (!disp_) return;
  disp_->fillScreen(COL_BAR_BG);
  disp_->drawRect(14, 24, 212, 272, COL_BURGUNDY);
  disp_->drawText(54, 62, "VESTIGE", COL_PARCHMENT, COL_BAR_BG, 3);
  disp_->drawText(30, 100, "Mobile Interaction Forensics", COL_BORDER, COL_BAR_BG, 1);
  disp_->drawText(26, 118, "Every interaction leaves a trace.", COL_MUTED, COL_BAR_BG, 1);

  disp_->fillRect(26, 148, 188, 1, COL_BURGUNDY);
  disp_->drawText(28, 164, device_id ? device_id : "-", COL_PARCHMENT, COL_BAR_BG, 1);
  disp_->drawText(28, 182, fw_ver ? fw_ver : "-", COL_BORDER, COL_BAR_BG, 1);

  disp_->drawText(28, 212, fs_ok ? "LittleFS: MOUNTED" : "LittleFS: MOUNT ERROR",
                  fs_ok ? COL_VERIFIED : COL_FAILURE, COL_BAR_BG, 1);
  disp_->drawText(28, 232, selftest_ok ? "SHA-256 Self-Test: PASS" : "SHA-256 Self-Test: FAIL",
                  selftest_ok ? COL_VERIFIED : COL_FAILURE, COL_BAR_BG, 1);
  disp_->drawText(28, 266, "Initializing simulator...", COL_MUTED, COL_BAR_BG, 1);
}

void UiRenderer::drawStatusBar(const char* time_str, bool recording, StorageHealth storage_health, bool streaming) {
  if (!disp_) return;
  disp_->fillRect(0, 0, SCREEN_W, 16, COL_BAR_BG);
  disp_->drawText(4, 4, time_str ? time_str : "UNSYNC", COL_PARCHMENT, COL_BAR_BG, 1);

  const char* st = "FS:OK";
  uint16_t st_col = COL_VERIFIED;
  if (storage_health == StorageHealth::LOW_SPACE) { st = "FS:LOW"; st_col = COL_WARNING; }
  else if (storage_health == StorageHealth::DEGRADED_BUFFERING) { st = "FS:BUF"; st_col = COL_WARNING; }
  else if (storage_health == StorageHealth::STOPPED_ERROR) { st = "FS:ERR"; st_col = COL_FAILURE; }

  disp_->drawText(98, 4, streaming ? "LIVE" : "    ", streaming ? COL_INFO : COL_BAR_BG, COL_BAR_BG, 1);
  disp_->drawText(138, 4, recording ? "REC" : "IDLE", recording ? COL_BURGUNDY : COL_MUTED, COL_BAR_BG, 1);
  disp_->drawText(184, 4, st, st_col, COL_BAR_BG, 1);
}

void UiRenderer::drawHeader(const char* title, bool show_back, const char* right_action) {
  if (!disp_) return;
  disp_->fillRect(0, 16, SCREEN_W, 28, COL_PANEL);
  disp_->drawRect(0, 16, SCREEN_W, 28, COL_BORDER);
  if (show_back) {
    disp_->drawText(6, 26, "<Back", COL_BURGUNDY, COL_PANEL, 1);
  }
  disp_->drawText(show_back ? 52 : 10, 26, title ? title : "", COL_ESPRESSO, COL_PANEL, 1);
  if (right_action && right_action[0] != '\0') {
    disp_->drawText(192, 26, right_action, COL_BURGUNDY, COL_PANEL, 1);
  }
}

void UiRenderer::drawNavBar() {
  if (!disp_) return;
  disp_->fillRect(0, 300, SCREEN_W, 20, COL_PANEL);
  disp_->drawRect(0, 300, SCREEN_W, 20, COL_BORDER);
  disp_->fillRect(86, 308, 68, 4, COL_MUTED);
}

void UiRenderer::drawButton(const Rect& r, const char* label, bool primary, bool danger) {
  if (!disp_) return;
  uint16_t bg = danger ? COL_FAILURE : (primary ? COL_BURGUNDY : COL_PANEL);
  uint16_t fg = (danger || primary) ? COL_SURFACE : COL_ESPRESSO;
  disp_->fillRect(r.x, r.y, r.w, r.h, bg);
  disp_->drawRect(r.x, r.y, r.w, r.h, COL_BORDER);
  disp_->drawText(r.x + 10, r.y + (r.h / 2) - 4, label ? label : "", fg, bg, 1);
}

void UiRenderer::drawListRow(int index, const char* title, const char* subtitle, bool selected) {
  if (!disp_ || index < 0 || index >= 6) return;
  int16_t y = 44 + index * 40;
  uint16_t bg = selected ? COL_SELECTED : ((index % 2) ? COL_PARCHMENT : COL_SURFACE);
  disp_->fillRect(0, y, SCREEN_W, 40, bg);
  disp_->drawRect(0, y, SCREEN_W, 40, COL_BORDER);
  disp_->drawText(10, y + 8, title ? title : "", COL_ESPRESSO, bg, 1);
  if (subtitle && subtitle[0] != '\0') {
    disp_->drawText(10, y + 23, subtitle, COL_MUTED, bg, 1);
  }
}

void UiRenderer::drawAppTile(int index, const char* glyph, const char* label, uint16_t tone) {
  if (!disp_ || index < 0 || index >= 9) return;
  int16_t c = index % 3;
  int16_t r = index / 3;
  int16_t cx = c * 80 + 40;
  int16_t cy = 92 + r * 68 + 24;
  disp_->fillRect(cx - 19, cy - 19, 38, 38, tone);
  disp_->drawText(cx - 5, cy - 7, glyph ? glyph : "?", COL_SURFACE, tone, 2);
  disp_->drawText(c * 80 + 10, cy + 24, label ? label : "", COL_ESPRESSO, COL_PARCHMENT, 1);
}

void UiRenderer::drawConfirmSheet(const char* title, const char* confirm_label) {
  if (!disp_) return;
  disp_->fillRect(8, 206, 224, 92, COL_SURFACE);
  disp_->drawRect(8, 206, 224, 92, COL_ESPRESSO);
  disp_->drawText(16, 214, title ? title : "Confirm action", COL_ESPRESSO, COL_SURFACE, 1);
  drawButton(RECT_SHEET_OK, confirm_label, false, true);
  drawButton(RECT_SHEET_CANCEL, "Cancel", false, false);
}

void UiRenderer::drawBanner(const char* title, const char* line1, const char* line2, bool is_error) {
  if (!disp_) return;
  uint16_t border = is_error ? COL_FAILURE : COL_BURGUNDY;
  disp_->fillRect(14, 68, 212, 128, COL_SURFACE);
  disp_->drawRect(14, 68, 212, 128, border);
  disp_->drawText(24, 82, title ? title : "", border, COL_SURFACE, 1);
  disp_->drawText(24, 108, line1 ? line1 : "", COL_ESPRESSO, COL_SURFACE, 1);
  disp_->drawText(24, 130, line2 ? line2 : "", COL_MUTED, COL_SURFACE, 1);
}

void UiRenderer::drawTargetCross(int16_t cx, int16_t cy) {
  if (!disp_) return;
  disp_->fillRect(cx - 10, cy - 1, 21, 3, COL_BURGUNDY);
  disp_->fillRect(cx - 1, cy - 10, 3, 21, COL_BURGUNDY);
  disp_->drawRect(cx - 6, cy - 6, 13, 13, COL_ESPRESSO);
}

}  // namespace vestige
