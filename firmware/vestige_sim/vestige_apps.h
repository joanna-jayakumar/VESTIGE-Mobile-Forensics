#pragma once
/**
 * VESTIGE Simulated Smartphone Application State Machine (240x320)
 *
 * Implements Boot, Lock, Home, and 8 simulated applications:
 *   Messages, Gallery, Contacts, Calls, Notes, Settings (incl. persistent Calibration
 *   & Diagnostics), Calculator, Browser (offline local pages), plus Evidence Status.
 */
#include <stdint.h>
#include "vestige_display.h"
#include "vestige_session.h"
#include "vestige_touch.h"
#include "vestige_types.h"

namespace vestige {

enum class ScreenId : uint8_t {
  BOOT = 0,
  LOCK,
  HOME,
  MESSAGES_LIST,
  MESSAGES_THREAD,
  MESSAGES_SHEET,
  GALLERY_GRID,
  GALLERY_VIEW,
  GALLERY_SHEET,
  CONTACTS_LIST,
  CONTACTS_DETAIL,
  CONTACTS_SHEET,
  CALLS_LIST,
  CALLS_DIAL,
  CALLS_ACTIVE,
  CALLS_SHEET,
  NOTES_LIST,
  NOTES_EDIT,
  NOTES_SHEET,
  SETTINGS_MAIN,
  SETTINGS_DIAG,
  SETTINGS_CALIB,
  CALCULATOR_MAIN,
  BROWSER_MAIN,
  BROWSER_PAGE,
  BROWSER_HISTORY,
  BROWSER_SHEET,
  EVIDENCE_STATUS
};

class PhoneAppController {
 public:
  PhoneAppController(SessionManager* session, ClockManager* clock,
                     StorageManager* storage, UiRenderer* ui,
                     TouchCalibration* cal, IPrefsAdapter* prefs = nullptr);

  void begin();
  void setStreamingIndicator(bool streaming);

  // Handle one completed gesture from GestureEngine (plus raw sample for calibration).
  void handleGesture(const GestureEvent& g, const TouchSample* raw_sample = nullptr);

  // Redraw screen if dirty (or update status bar periodically without full redraw).
  void renderIfNeeded();

  // Trigger a partial status-bar refresh (e.g. every second).
  void markStatusDirty() { status_dirty_ = true; }
  void markFullDirty() { full_dirty_ = true; }

  ScreenId screenId() const { return screen_; }
  const char* screenName() const;
  const char* appName() const;

 private:
  SessionManager*   session_;
  ClockManager*     clock_;
  StorageManager*   storage_;
  UiRenderer*       ui_;
  TouchCalibration* cal_;
  IPrefsAdapter*    prefs_;

  ScreenId screen_ = ScreenId::LOCK;
  bool     full_dirty_ = true;
  bool     status_dirty_ = true;
  bool     streaming_ = false;

  static constexpr int MAX_THREADS = 3;
  static constexpr int MAX_MSGS = 4;
  static constexpr int MAX_IMAGES = 6;
  static constexpr int MAX_CONTACTS = 4;
  static constexpr int MAX_CALLS = 4;
  static constexpr int MAX_NOTES = 4;
  static constexpr int MAX_PAGES = 3;

  bool msg_deleted_[MAX_THREADS][MAX_MSGS] = {};
  int  msg_reply_count_[MAX_THREADS] = {};
  bool img_deleted_[MAX_IMAGES] = {};
  bool contact_deleted_[MAX_CONTACTS] = {};
  bool call_deleted_[MAX_CALLS] = {};
  bool note_deleted_[MAX_NOTES] = {};
  int  note_count_ = 2;
  bool history_cleared_ = false;

  int  sel_thread_ = 0;
  int  sel_msg_ = 0;
  int  sel_img_ = 0;
  int  sel_contact_ = 0;
  int  sel_call_ = 0;
  int  sel_note_ = 0;
  int  sel_page_ = 0;
  char dial_buf_[16] = "";
  int32_t calc_acc_ = 0;
  int32_t calc_cur_ = 0;
  char    calc_op_ = 0;
  int     calib_step_ = 0;
  int16_t calib_tl_rx_ = 0;
  int16_t calib_tl_ry_ = 0;

  void goTo(ScreenId next);
  void goHome(const GestureEvent& g);
  void openAppByIndex(int idx, const GestureEvent& g);

  void handleLock(const GestureEvent& g);
  void handleHome(const GestureEvent& g);
  void handleMessages(const GestureEvent& g);
  void handleGallery(const GestureEvent& g);
  void handleContacts(const GestureEvent& g);
  void handleCalls(const GestureEvent& g);
  void handleNotes(const GestureEvent& g);
  void handleSettings(const GestureEvent& g, const TouchSample* raw_sample);
  void handleCalculator(const GestureEvent& g);
  void handleBrowser(const GestureEvent& g);
  void handleEvidenceStatus(const GestureEvent& g);

  void formatStatusTime(char out[12]) const;
};

}  // namespace vestige
