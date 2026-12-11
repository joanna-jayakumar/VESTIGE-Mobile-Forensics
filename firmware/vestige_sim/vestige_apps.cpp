#include "vestige_apps.h"
#include "vestige_selftest.h"

#include <stdio.h>
#include <string.h>

namespace vestige {

namespace {

struct HomeAppDef {
  const char* app;
  const char* glyph;
  const char* label;
  uint16_t    tone;
  ScreenId    entry;
};

static const HomeAppDef HOME_APPS[9] = {
  {"messages",   "M", "Messages", COL_BURGUNDY, ScreenId::MESSAGES_LIST},
  {"gallery",    "G", "Gallery",  COL_INFO,     ScreenId::GALLERY_GRID},
  {"contacts",   "C", "Contacts", COL_VERIFIED, ScreenId::CONTACTS_LIST},
  {"calls",      "P", "Calls",    COL_VERIFIED, ScreenId::CALLS_LIST},
  {"notes",      "N", "Notes",    COL_WARNING,  ScreenId::NOTES_LIST},
  {"settings",   "*", "Settings", COL_MUTED,    ScreenId::SETTINGS_MAIN},
  {"calculator", "=", "Calc",     COL_INFO,     ScreenId::CALCULATOR_MAIN},
  {"browser",    "B", "Browser",  COL_INFO,     ScreenId::BROWSER_MAIN},
  {"evidence",   "V", "Evidence", COL_BURGUNDY, ScreenId::EVIDENCE_STATUS},
};

static const char* THREAD_IDS[3]   = {"THR-01", "THR-02", "THR-04"};
static const char* THREAD_NAMES[3] = {"Priya Nair", "Harbour Storage", "+44 7700 900123"};
static const char* MSG_IDS[3][4]   = {
  {"MSG-0101", "MSG-0102", "MSG-0103", "MSG-0104"},
  {"MSG-0201", "MSG-0202", "MSG-0203", "MSG-0204"},
  {"MSG-0401", "MSG-0402", "MSG-0403", "MSG-0404"},
};
static const char* MSG_TEXTS[3][4] = {
  {"Thursday 10:30?", "Yes, quay office.", "Bring signed copy.", "Will do."},
  {"Unit 14 code set.", "Code received.", "Invoice overdue.", "Paid today."},
  {"Meet at level 3.", "Understood.", "Delete after read.", "Acknowledged."},
};

static const char* IMG_IDS[6]    = {"IMG-01", "IMG-02", "IMG-03", "IMG-04", "IMG-05", "IMG-06"};
static const char* IMG_TITLES[6] = {"Quay dusk", "Receipt", "Whiteboard", "Car park", "Parcel", "Door"};
static const uint16_t IMG_TONES[6] = {COL_INFO, COL_MUTED, COL_VERIFIED, COL_WARNING, COL_BURGUNDY, COL_MUTED};

static const char* CON_IDS[4]   = {"CON-01", "CON-02", "CON-03", "CON-04"};
static const char* CON_NAMES[4] = {"Priya Nair", "Daniel Okafor", "Harbour Storage", "Mira (Lab)"};
static const char* CON_NUMS[4]  = {"+44 7700 900451", "+44 7700 900872", "+44 1632 960014", "+44 1632 960555"};

static const char* CALL_IDS[4]  = {"CALL-01", "CALL-02", "CALL-03", "CALL-04"};
static const char* CALL_SUBS[4] = {"Priya (IN 184s)", "+44..123 (MISS)", "Harbour (OUT 62s)", "+44..123 (IN 41s)"};

static const char* NOTE_IDS[4]    = {"NOTE-01", "NOTE-02", "NOTE-03", "NOTE-04"};
static const char* NOTE_TITLES[4] = {"Thursday checklist", "Parcel reference", "New lab note", "Follow-up note"};

static const char* PAGE_IDS[3]    = {"PAGE-01", "PAGE-02", "PAGE-03"};
static const char* PAGE_TITLES[3] = {"local://quay-schedule", "local://unit14-map", "local://lab-notes"};

static const char* CALC_LABELS[4][4] = {
  {"7","8","9","/"}, {"4","5","6","*"}, {"1","2","3","-"}, {"C","0","=","+"}
};
static const char* CALC_KEYS[4][4] = {
  {"7","8","9","div"}, {"4","5","6","mul"}, {"1","2","3","sub"}, {"clr","0","eq","add"}
};

}  // namespace

PhoneAppController::PhoneAppController(SessionManager* session, ClockManager* clock,
                                       StorageManager* storage, UiRenderer* ui,
                                       TouchCalibration* cal, IPrefsAdapter* prefs)
    : session_(session), clock_(clock), storage_(storage), ui_(ui), cal_(cal), prefs_(prefs) {}

void PhoneAppController::begin() {
  screen_ = ScreenId::LOCK;
  full_dirty_ = true;
  status_dirty_ = true;
}

void PhoneAppController::setStreamingIndicator(bool streaming) {
  if (streaming_ != streaming) {
    streaming_ = streaming;
    status_dirty_ = true;
  }
}

const char* PhoneAppController::screenName() const {
  switch (screen_) {
    case ScreenId::BOOT:            return "boot";
    case ScreenId::LOCK:            return "lock";
    case ScreenId::HOME:            return "home";
    case ScreenId::MESSAGES_LIST:   return "messages.list";
    case ScreenId::MESSAGES_THREAD: return "messages.thread";
    case ScreenId::MESSAGES_SHEET:  return "messages.sheet";
    case ScreenId::GALLERY_GRID:    return "gallery.grid";
    case ScreenId::GALLERY_VIEW:    return "gallery.view";
    case ScreenId::GALLERY_SHEET:   return "gallery.sheet";
    case ScreenId::CONTACTS_LIST:   return "contacts.list";
    case ScreenId::CONTACTS_DETAIL: return "contacts.detail";
    case ScreenId::CONTACTS_SHEET:  return "contacts.sheet";
    case ScreenId::CALLS_LIST:      return "calls.list";
    case ScreenId::CALLS_DIAL:      return "calls.dial";
    case ScreenId::CALLS_ACTIVE:    return "calls.active";
    case ScreenId::CALLS_SHEET:     return "calls.sheet";
    case ScreenId::NOTES_LIST:      return "notes.list";
    case ScreenId::NOTES_EDIT:      return "notes.edit";
    case ScreenId::NOTES_SHEET:     return "notes.sheet";
    case ScreenId::SETTINGS_MAIN:   return "settings.main";
    case ScreenId::SETTINGS_DIAG:   return "settings.diag";
    case ScreenId::SETTINGS_CALIB:  return "settings.calib";
    case ScreenId::CALCULATOR_MAIN: return "calculator.main";
    case ScreenId::BROWSER_MAIN:    return "browser.main";
    case ScreenId::BROWSER_PAGE:    return "browser.page";
    case ScreenId::BROWSER_HISTORY: return "browser.history";
    case ScreenId::BROWSER_SHEET:   return "browser.sheet";
    case ScreenId::EVIDENCE_STATUS: return "evidence.status";
    default:                        return "lock";
  }
}

const char* PhoneAppController::appName() const {
  switch (screen_) {
    case ScreenId::MESSAGES_LIST:
    case ScreenId::MESSAGES_THREAD:
    case ScreenId::MESSAGES_SHEET:  return "messages";
    case ScreenId::GALLERY_GRID:
    case ScreenId::GALLERY_VIEW:
    case ScreenId::GALLERY_SHEET:   return "gallery";
    case ScreenId::CONTACTS_LIST:
    case ScreenId::CONTACTS_DETAIL:
    case ScreenId::CONTACTS_SHEET:  return "contacts";
    case ScreenId::CALLS_LIST:
    case ScreenId::CALLS_DIAL:
    case ScreenId::CALLS_ACTIVE:
    case ScreenId::CALLS_SHEET:     return "calls";
    case ScreenId::NOTES_LIST:
    case ScreenId::NOTES_EDIT:
    case ScreenId::NOTES_SHEET:     return "notes";
    case ScreenId::SETTINGS_MAIN:
    case ScreenId::SETTINGS_DIAG:
    case ScreenId::SETTINGS_CALIB:  return "settings";
    case ScreenId::CALCULATOR_MAIN: return "calculator";
    case ScreenId::BROWSER_MAIN:
    case ScreenId::BROWSER_PAGE:
    case ScreenId::BROWSER_HISTORY:
    case ScreenId::BROWSER_SHEET:   return "browser";
    case ScreenId::EVIDENCE_STATUS: return "evidence";
    default:                        return "system";
  }
}

void PhoneAppController::goTo(ScreenId next) {
  screen_ = next;
  full_dirty_ = true;
}

void PhoneAppController::goHome(const GestureEvent& g) {
  const char* prev_app = appName();
  const char* prev_scr = screenName();
  goTo(ScreenId::HOME);
  session_->recordEvent("TOUCH", prev_app, prev_scr, "home", "go_home", nullptr, "ok", nullptr, &g);
  if (strcmp(prev_app, "system") != 0) {
    session_->recordEvent("APP_CLOSE", prev_app, prev_scr, "home", "app_backgrounded");
  }
}

void PhoneAppController::openAppByIndex(int idx, const GestureEvent& g) {
  if (idx < 0 || idx >= 9) return;
  const HomeAppDef& def = HOME_APPS[idx];
  goTo(def.entry);
  char det[32];
  snprintf(det, sizeof(det), "app:%s", def.app);
  session_->recordEvent("TOUCH", "system", "home", screenName(), "open_app", nullptr, "ok", det, &g);
  session_->recordEvent("APP_OPEN", def.app, "home", screenName(), "app_foreground");
}

void PhoneAppController::handleGesture(const GestureEvent& g, const TouchSample* raw_sample) {
  if (g.type == GestureType::NONE) return;

  // Bottom navigation bar swipe-up OR tap on nav bar returns Home from any app (except Calibration)
  if (screen_ != ScreenId::LOCK && screen_ != ScreenId::HOME && screen_ != ScreenId::SETTINGS_CALIB) {
    if ((g.type == GestureType::SWIPE_UP && g.y0 >= 280) ||
        (g.type == GestureType::TAP && RECT_NAV_BAR.contains(g.x0, g.y0))) {
      goHome(g);
      return;
    }
  }

  switch (screen_) {
    case ScreenId::LOCK:            handleLock(g); break;
    case ScreenId::HOME:            handleHome(g); break;
    case ScreenId::MESSAGES_LIST:
    case ScreenId::MESSAGES_THREAD:
    case ScreenId::MESSAGES_SHEET:  handleMessages(g); break;
    case ScreenId::GALLERY_GRID:
    case ScreenId::GALLERY_VIEW:
    case ScreenId::GALLERY_SHEET:   handleGallery(g); break;
    case ScreenId::CONTACTS_LIST:
    case ScreenId::CONTACTS_DETAIL:
    case ScreenId::CONTACTS_SHEET:  handleContacts(g); break;
    case ScreenId::CALLS_LIST:
    case ScreenId::CALLS_DIAL:
    case ScreenId::CALLS_ACTIVE:
    case ScreenId::CALLS_SHEET:     handleCalls(g); break;
    case ScreenId::NOTES_LIST:
    case ScreenId::NOTES_EDIT:
    case ScreenId::NOTES_SHEET:     handleNotes(g); break;
    case ScreenId::SETTINGS_MAIN:
    case ScreenId::SETTINGS_DIAG:
    case ScreenId::SETTINGS_CALIB:  handleSettings(g, raw_sample); break;
    case ScreenId::CALCULATOR_MAIN: handleCalculator(g); break;
    case ScreenId::BROWSER_MAIN:
    case ScreenId::BROWSER_PAGE:
    case ScreenId::BROWSER_HISTORY:
    case ScreenId::BROWSER_SHEET:   handleBrowser(g); break;
    case ScreenId::EVIDENCE_STATUS: handleEvidenceStatus(g); break;
    default: break;
  }
}

void PhoneAppController::handleLock(const GestureEvent& g) {
  if (g.type == GestureType::SWIPE_UP) {
    goTo(ScreenId::HOME);
    session_->recordEvent("TOUCH", "system", "lock", "home", "unlock", nullptr, "ok", nullptr, &g);
    session_->recordEvent("UNLOCK", "system", "lock", "home", "unlocked");
  } else {
    session_->recordEvent("TOUCH", "system", "lock", "lock", "lock_touch", nullptr, "ok", nullptr, &g);
  }
}

void PhoneAppController::handleHome(const GestureEvent& g) {
  if (g.type == GestureType::TAP && g.y0 >= 92 && g.y0 < 296) {
    int col = g.x0 / 80;
    int row = (g.y0 - 92) / 68;
    int idx = row * 3 + col;
    if (col >= 0 && col < 3 && row >= 0 && row < 3) {
      openAppByIndex(idx, g);
      return;
    }
  } else if (g.type == GestureType::LONG_PRESS && g.y0 < 92) {
    goTo(ScreenId::LOCK);
    session_->recordEvent("TOUCH", "system", "home", "lock", "manual_lock", nullptr, "ok", nullptr, &g);
    session_->recordEvent("LOCK", "system", "home", "lock", "screen_locked");
    return;
  }
  session_->recordEvent("TOUCH", "system", "home", "home", "home_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleMessages(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::MESSAGES_LIST) {
    if (g.type == GestureType::TAP && g.y0 >= 44 && g.y0 < 44 + MAX_THREADS * 40) {
      sel_thread_ = (g.y0 - 44) / 40;
      goTo(ScreenId::MESSAGES_THREAD);
      session_->recordEvent("TOUCH", "messages", prev, "messages.thread", "open_thread",
                            THREAD_IDS[sel_thread_], "ok", nullptr, &g);
      session_->recordEvent("OBJECT_VIEW", "messages", prev, "messages.thread", "view_thread",
                            THREAD_IDS[sel_thread_]);
      return;
    }
  } else if (screen_ == ScreenId::MESSAGES_THREAD) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::MESSAGES_LIST);
      session_->recordEvent("TOUCH", "messages", prev, "messages.list", "back", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && RECT_HEADER_ACT.contains(g.x0, g.y0)) {
      msg_reply_count_[sel_thread_]++;
      char det[32];
      snprintf(det, sizeof(det), "reply:%d", msg_reply_count_[sel_thread_]);
      session_->recordEvent("TOUCH", "messages", prev, prev, "send_reply", THREAD_IDS[sel_thread_], "ok", det, &g);
      session_->recordEvent("TEXT_ENTRY", "messages", prev, prev, "reply_sent", THREAD_IDS[sel_thread_], "ok", det);
      full_dirty_ = true;
      return;
    }
    if (g.type == GestureType::LONG_PRESS && g.y0 >= 44 && g.y0 < 44 + MAX_MSGS * 40) {
      int k = (g.y0 - 44) / 40;
      int vis = 0;
      for (int m = 0; m < MAX_MSGS; ++m) {
        if (!msg_deleted_[sel_thread_][m]) {
          if (vis == k) {
            sel_msg_ = m;
            goTo(ScreenId::MESSAGES_SHEET);
            session_->recordEvent("TOUCH", "messages", prev, "messages.sheet", "message_options",
                                  MSG_IDS[sel_thread_][sel_msg_], "ok", nullptr, &g);
            return;
          }
          vis++;
        }
      }
    }
  } else if (screen_ == ScreenId::MESSAGES_SHEET) {
    const char* mid = MSG_IDS[sel_thread_][sel_msg_];
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      msg_deleted_[sel_thread_][sel_msg_] = true;
      goTo(ScreenId::MESSAGES_THREAD);
      session_->recordEvent("TOUCH", "messages", prev, "messages.thread", "delete_message", mid, "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "messages", prev, "messages.thread", "message_deleted", mid);
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::MESSAGES_THREAD);
      session_->recordEvent("TOUCH", "messages", prev, "messages.thread", "cancel_delete", mid, "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "messages", prev, prev, "messages_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleGallery(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::GALLERY_GRID) {
    if (g.type == GestureType::TAP && g.y0 >= 50 && g.y0 < 204) {
      int c = (g.x0 - 6) / 77;
      int r = (g.y0 - 50) / 77;
      int target = r * 3 + c;
      int vis = 0;
      for (int i = 0; i < MAX_IMAGES; ++i) {
        if (!img_deleted_[i]) {
          if (vis == target) {
            sel_img_ = i;
            goTo(ScreenId::GALLERY_VIEW);
            session_->recordEvent("TOUCH", "gallery", prev, "gallery.view", "open_image", IMG_IDS[i], "ok", nullptr, &g);
            session_->recordEvent("OBJECT_VIEW", "gallery", prev, "gallery.view", "view_image", IMG_IDS[i]);
            return;
          }
          vis++;
        }
      }
    }
  } else if (screen_ == ScreenId::GALLERY_VIEW) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::GALLERY_GRID);
      session_->recordEvent("TOUCH", "gallery", prev, "gallery.grid", "back", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::SWIPE_LEFT || g.type == GestureType::SWIPE_RIGHT) {
      int step = (g.type == GestureType::SWIPE_LEFT) ? 1 : -1;
      for (int n = sel_img_ + step; n >= 0 && n < MAX_IMAGES; n += step) {
        if (!img_deleted_[n]) {
          sel_img_ = n;
          full_dirty_ = true;
          session_->recordEvent("TOUCH", "gallery", prev, prev,
                                step > 0 ? "next_image" : "previous_image", IMG_IDS[n], "ok", nullptr, &g);
          session_->recordEvent("OBJECT_VIEW", "gallery", prev, prev, "view_image", IMG_IDS[n]);
          return;
        }
      }
    }
    if (g.type == GestureType::DOUBLE_TAP) {
      session_->recordEvent("TOUCH", "gallery", prev, prev, "zoom_toggle", IMG_IDS[sel_img_], "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::LONG_PRESS) {
      goTo(ScreenId::GALLERY_SHEET);
      session_->recordEvent("TOUCH", "gallery", prev, "gallery.sheet", "image_options",
                            IMG_IDS[sel_img_], "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::GALLERY_SHEET) {
    const char* iid = IMG_IDS[sel_img_];
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      img_deleted_[sel_img_] = true;
      goTo(ScreenId::GALLERY_GRID);
      session_->recordEvent("TOUCH", "gallery", prev, "gallery.grid", "delete_image", iid, "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "gallery", prev, "gallery.grid", "image_deleted", iid);
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::GALLERY_VIEW);
      session_->recordEvent("TOUCH", "gallery", prev, "gallery.view", "cancel_delete", iid, "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "gallery", prev, prev, "gallery_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleContacts(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::CONTACTS_LIST) {
    if (g.type == GestureType::TAP && g.y0 >= 44 && g.y0 < 44 + MAX_CONTACTS * 40) {
      int k = (g.y0 - 44) / 40;
      int vis = 0;
      for (int i = 0; i < MAX_CONTACTS; ++i) {
        if (!contact_deleted_[i]) {
          if (vis == k) {
            sel_contact_ = i;
            goTo(ScreenId::CONTACTS_DETAIL);
            session_->recordEvent("TOUCH", "contacts", prev, "contacts.detail", "open_contact", CON_IDS[i], "ok", nullptr, &g);
            session_->recordEvent("OBJECT_VIEW", "contacts", prev, "contacts.detail", "view_contact", CON_IDS[i]);
            return;
          }
          vis++;
        }
      }
    }
  } else if (screen_ == ScreenId::CONTACTS_DETAIL) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::CONTACTS_LIST);
      session_->recordEvent("TOUCH", "contacts", prev, "contacts.list", "back", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 190 && g.y0 < 226) {
      goTo(ScreenId::CALLS_ACTIVE);
      session_->recordEvent("TOUCH", "contacts", prev, "calls.active", "initiate_sim_call", CON_IDS[sel_contact_], "ok", nullptr, &g);
      session_->recordEvent("SCREEN_CHANGE", "calls", prev, "calls.active", "sim_call_started", CON_IDS[sel_contact_]);
      return;
    }
    if (g.type == GestureType::LONG_PRESS) {
      goTo(ScreenId::CONTACTS_SHEET);
      session_->recordEvent("TOUCH", "contacts", prev, "contacts.sheet", "contact_options", CON_IDS[sel_contact_], "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::CONTACTS_SHEET) {
    const char* cid = CON_IDS[sel_contact_];
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      contact_deleted_[sel_contact_] = true;
      goTo(ScreenId::CONTACTS_LIST);
      session_->recordEvent("TOUCH", "contacts", prev, "contacts.list", "delete_contact", cid, "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "contacts", prev, "contacts.list", "contact_deleted", cid);
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::CONTACTS_DETAIL);
      session_->recordEvent("TOUCH", "contacts", prev, "contacts.detail", "cancel_delete", cid, "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "contacts", prev, prev, "contacts_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleCalls(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::CALLS_LIST) {
    if (g.type == GestureType::TAP && RECT_HEADER_ACT.contains(g.x0, g.y0)) {
      dial_buf_[0] = '\0';
      goTo(ScreenId::CALLS_DIAL);
      session_->recordEvent("TOUCH", "calls", prev, "calls.dial", "open_dialpad", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.y0 >= 44 && g.y0 < 44 + MAX_CALLS * 40) {
      int k = (g.y0 - 44) / 40;
      int vis = 0;
      for (int i = 0; i < MAX_CALLS; ++i) {
        if (!call_deleted_[i]) {
          if (vis == k) {
            sel_call_ = i;
            if (g.type == GestureType::LONG_PRESS) {
              goTo(ScreenId::CALLS_SHEET);
              session_->recordEvent("TOUCH", "calls", prev, "calls.sheet", "call_options", CALL_IDS[i], "ok", nullptr, &g);
            } else {
              session_->recordEvent("TOUCH", "calls", prev, prev, "open_call", CALL_IDS[i], "ok", nullptr, &g);
              session_->recordEvent("OBJECT_VIEW", "calls", prev, prev, "view_call_record", CALL_IDS[i]);
            }
            return;
          }
          vis++;
        }
      }
    }
  } else if (screen_ == ScreenId::CALLS_DIAL) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::CALLS_LIST);
      session_->recordEvent("TOUCH", "calls", prev, "calls.list", "back", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 248 && g.y0 < 284) {
      goTo(ScreenId::CALLS_ACTIVE);
      session_->recordEvent("TOUCH", "calls", prev, "calls.active", "initiate_sim_call", nullptr, "ok", "dialpad", &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 96 && g.y0 < 240) {
      int c = g.x0 / 80, r = (g.y0 - 96) / 36;
      static const char KEYS[4][3] = {{'1','2','3'},{'4','5','6'},{'7','8','9'},{'*','0','#'}};
      size_t len = strlen(dial_buf_);
      if (r >= 0 && r < 4 && c >= 0 && c < 3 && len + 1 < sizeof(dial_buf_)) {
        dial_buf_[len] = KEYS[r][c];
        dial_buf_[len + 1] = '\0';
        full_dirty_ = true;
      }
      session_->recordEvent("TOUCH", "calls", prev, prev, "dial_key", nullptr, "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::CALLS_ACTIVE) {
    if (g.type == GestureType::TAP && g.y0 >= 230 && g.y0 < 270) {
      goTo(ScreenId::CALLS_LIST);
      session_->recordEvent("TOUCH", "calls", prev, "calls.list", "end_sim_call", nullptr, "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::CALLS_SHEET) {
    const char* cid = CALL_IDS[sel_call_];
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      call_deleted_[sel_call_] = true;
      goTo(ScreenId::CALLS_LIST);
      session_->recordEvent("TOUCH", "calls", prev, "calls.list", "delete_call", cid, "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "calls", prev, "calls.list", "call_deleted", cid);
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::CALLS_LIST);
      session_->recordEvent("TOUCH", "calls", prev, "calls.list", "cancel_delete", cid, "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "calls", prev, prev, "calls_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleNotes(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::NOTES_LIST) {
    if (g.type == GestureType::TAP && RECT_HEADER_ACT.contains(g.x0, g.y0)) {
      if (note_count_ < MAX_NOTES) note_count_++;
      sel_note_ = note_count_ - 1;
      note_deleted_[sel_note_] = false;
      goTo(ScreenId::NOTES_EDIT);
      session_->recordEvent("TOUCH", "notes", prev, "notes.edit", "new_note", NOTE_IDS[sel_note_], "ok", nullptr, &g);
      session_->recordEvent("OBJECT_CREATE", "notes", prev, "notes.edit", "note_created", NOTE_IDS[sel_note_]);
      return;
    }
    if (g.y0 >= 44 && g.y0 < 44 + note_count_ * 40) {
      int k = (g.y0 - 44) / 40;
      int vis = 0;
      for (int i = 0; i < note_count_; ++i) {
        if (!note_deleted_[i]) {
          if (vis == k) {
            sel_note_ = i;
            if (g.type == GestureType::LONG_PRESS) {
              goTo(ScreenId::NOTES_SHEET);
              session_->recordEvent("TOUCH", "notes", prev, "notes.sheet", "note_options", NOTE_IDS[i], "ok", nullptr, &g);
            } else {
              goTo(ScreenId::NOTES_EDIT);
              session_->recordEvent("TOUCH", "notes", prev, "notes.edit", "open_note", NOTE_IDS[i], "ok", nullptr, &g);
              session_->recordEvent("OBJECT_VIEW", "notes", prev, "notes.edit", "view_note", NOTE_IDS[i]);
            }
            return;
          }
          vis++;
        }
      }
    }
  } else if (screen_ == ScreenId::NOTES_EDIT) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::NOTES_LIST);
      session_->recordEvent("TOUCH", "notes", prev, "notes.list", "back", NOTE_IDS[sel_note_], "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 198) {
      session_->recordEvent("TOUCH", "notes", prev, prev, "key_press", NOTE_IDS[sel_note_], "ok", nullptr, &g);
      session_->recordEvent("TEXT_ENTRY", "notes", prev, prev, "text_committed", NOTE_IDS[sel_note_], "ok", "len:1");
      return;
    }
  } else if (screen_ == ScreenId::NOTES_SHEET) {
    const char* nid = NOTE_IDS[sel_note_];
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      note_deleted_[sel_note_] = true;
      goTo(ScreenId::NOTES_LIST);
      session_->recordEvent("TOUCH", "notes", prev, "notes.list", "delete_note", nid, "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "notes", prev, "notes.list", "note_deleted", nid);
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::NOTES_LIST);
      session_->recordEvent("TOUCH", "notes", prev, "notes.list", "cancel_delete", nid, "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "notes", prev, prev, "notes_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleSettings(const GestureEvent& g, const TouchSample* raw_sample) {
  const char* prev = screenName();
  if (screen_ == ScreenId::SETTINGS_MAIN) {
    if (g.type == GestureType::TAP && g.y0 >= 164 && g.y0 < 204) {
      goTo(ScreenId::SETTINGS_DIAG);
      session_->recordEvent("TOUCH", "settings", prev, "settings.diag", "open_diagnostics", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 204 && g.y0 < 244) {
      calib_step_ = 0;
      goTo(ScreenId::SETTINGS_CALIB);
      session_->recordEvent("TOUCH", "settings", prev, "settings.calib", "open_calibration", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 244 && g.y0 < 284) {
      if (cal_) {
        cal_->resetDefaults();
        cal_->saveToPrefs(prefs_);
      }
      full_dirty_ = true;
      session_->recordEvent("TOUCH", "settings", prev, prev, "reset_calibration", nullptr, "ok", nullptr, &g);
      session_->recordEvent("SETTING_CHANGE", "settings", prev, prev, "calibration_reset", nullptr, "ok", "defaults");
      return;
    }
  } else if (screen_ == ScreenId::SETTINGS_DIAG) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::SETTINGS_MAIN);
      session_->recordEvent("TOUCH", "settings", prev, "settings.main", "back", nullptr, "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::SETTINGS_CALIB) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::SETTINGS_MAIN);
      session_->recordEvent("TOUCH", "settings", prev, "settings.main", "cancel_calibration", nullptr, "cancelled", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP) {
      if (calib_step_ == 0) {
        if (raw_sample) { calib_tl_rx_ = raw_sample->raw_x; calib_tl_ry_ = raw_sample->raw_y; }
        calib_step_ = 1;
        full_dirty_ = true;
      } else {
        bool ok = false;
        if (cal_ && raw_sample) {
          ok = cal_->calibrateTwoPoint(calib_tl_rx_, calib_tl_ry_, raw_sample->raw_x, raw_sample->raw_y, 24);
          if (ok) cal_->saveToPrefs(prefs_);
        }
        goTo(ScreenId::SETTINGS_MAIN);
        session_->recordEvent("SETTING_CHANGE", "settings", prev, "settings.main",
                              "calibration_updated", nullptr, ok ? "ok" : "error",
                              ok ? "points:2/saved" : "points:2/rejected");
      }
      return;
    }
  }
  session_->recordEvent("TOUCH", "settings", prev, prev, "settings_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleCalculator(const GestureEvent& g) {
  const char* prev = screenName();
  if (g.type == GestureType::TAP && g.y0 >= 112 && g.y0 < 296) {
    int c = g.x0 / 60;
    int r = (g.y0 - 112) / 46;
    if (r >= 0 && r < 4 && c >= 0 && c < 4) {
      const char* k = CALC_KEYS[r][c];
      if (k[0] >= '0' && k[0] <= '9') {
        calc_cur_ = calc_cur_ * 10 + (k[0] - '0');
      } else if (strcmp(k, "clr") == 0) {
        calc_acc_ = calc_cur_ = 0; calc_op_ = 0;
      } else if (strcmp(k, "eq") == 0) {
        if (calc_op_ == '+') calc_cur_ = calc_acc_ + calc_cur_;
        else if (calc_op_ == '-') calc_cur_ = calc_acc_ - calc_cur_;
        else if (calc_op_ == '*') calc_cur_ = calc_acc_ * calc_cur_;
        else if (calc_op_ == '/' && calc_cur_ != 0) calc_cur_ = calc_acc_ / calc_cur_;
        calc_acc_ = 0; calc_op_ = 0;
      } else {
        calc_acc_ = calc_cur_; calc_cur_ = 0;
        calc_op_ = (strcmp(k, "add") == 0) ? '+' : (strcmp(k, "sub") == 0) ? '-' :
                   (strcmp(k, "mul") == 0) ? '*' : '/';
      }
      full_dirty_ = true;
      char det[24];
      snprintf(det, sizeof(det), "key:%s", k);
      session_->recordEvent("TOUCH", "calculator", prev, prev, "calc_key", nullptr, "ok", det, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "calculator", prev, prev, "calc_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleBrowser(const GestureEvent& g) {
  const char* prev = screenName();
  if (screen_ == ScreenId::BROWSER_MAIN) {
    if (g.type == GestureType::TAP && RECT_HEADER_ACT.contains(g.x0, g.y0)) {
      goTo(ScreenId::BROWSER_HISTORY);
      session_->recordEvent("TOUCH", "browser", prev, "browser.history", "open_history", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && g.y0 >= 84 && g.y0 < 84 + MAX_PAGES * 40) {
      sel_page_ = (g.y0 - 84) / 40;
      goTo(ScreenId::BROWSER_PAGE);
      session_->recordEvent("TOUCH", "browser", prev, "browser.page", "open_local_page", PAGE_IDS[sel_page_], "ok", nullptr, &g);
      session_->recordEvent("OBJECT_VIEW", "browser", prev, "browser.page", "view_page", PAGE_IDS[sel_page_]);
      return;
    }
  } else if (screen_ == ScreenId::BROWSER_PAGE) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::BROWSER_MAIN);
      session_->recordEvent("TOUCH", "browser", prev, "browser.main", "back", nullptr, "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::BROWSER_HISTORY) {
    if (g.type == GestureType::TAP && RECT_BACK_BTN.contains(g.x0, g.y0)) {
      goTo(ScreenId::BROWSER_MAIN);
      session_->recordEvent("TOUCH", "browser", prev, "browser.main", "back", nullptr, "ok", nullptr, &g);
      return;
    }
    if (g.type == GestureType::TAP && RECT_HEADER_ACT.contains(g.x0, g.y0)) {
      goTo(ScreenId::BROWSER_SHEET);
      session_->recordEvent("TOUCH", "browser", prev, "browser.sheet", "clear_history_prompt", "HIST-01", "ok", nullptr, &g);
      return;
    }
  } else if (screen_ == ScreenId::BROWSER_SHEET) {
    if (g.type == GestureType::TAP && RECT_SHEET_OK.contains(g.x0, g.y0)) {
      history_cleared_ = true;
      goTo(ScreenId::BROWSER_HISTORY);
      session_->recordEvent("TOUCH", "browser", prev, "browser.history", "clear_history", "HIST-01", "ok", nullptr, &g);
      session_->recordEvent("OBJECT_DELETE", "browser", prev, "browser.history", "history_cleared", "HIST-01");
      return;
    }
    if (g.type == GestureType::TAP && RECT_SHEET_CANCEL.contains(g.x0, g.y0)) {
      goTo(ScreenId::BROWSER_HISTORY);
      session_->recordEvent("TOUCH", "browser", prev, "browser.history", "cancel_clear_history", "HIST-01", "cancelled", nullptr, &g);
      return;
    }
  }
  session_->recordEvent("TOUCH", "browser", prev, prev, "browser_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::handleEvidenceStatus(const GestureEvent& g) {
  const char* prev = screenName();
  Rect btn = {24, 240, 192, 34};
  if (g.type == GestureType::TAP && btn.contains(g.x0, g.y0)) {
    if (session_->active()) {
      session_->recordEvent("TOUCH", "evidence", prev, prev, "end_session", nullptr, "ok", nullptr, &g);
      session_->endSession();
    } else if (storage_ && !storage_->isFullStopped()) {
      session_->startSession();
    }
    full_dirty_ = true;
    return;
  }
  session_->recordEvent("TOUCH", "evidence", prev, prev, "evidence_touch", nullptr, "ok", nullptr, &g);
}

void PhoneAppController::formatStatusTime(char out[12]) const {
  int64_t utc = 0;
  if (clock_ && clock_->currentUtcMs(utc)) {
    int64_t secs = (utc / 1000LL) % 86400LL;
    if (secs < 0) secs += 86400LL;
    int hh = static_cast<int>(secs / 3600LL);
    int mm = static_cast<int>((secs % 3600LL) / 60LL);
    snprintf(out, 12, "%02d:%02dZ", hh, mm);
  } else {
    copyStr(out, 12, "UNSYNC");
  }
}

void PhoneAppController::renderIfNeeded() {
  if (!ui_) return;
  char tstr[12];
  formatStatusTime(tstr);
  StorageInfo si = storage_ ? storage_->info() : StorageInfo();

  if (status_dirty_ && !full_dirty_) {
    ui_->drawStatusBar(tstr, session_ && session_->active(), si.health, streaming_);
    status_dirty_ = false;
    return;
  }
  if (!full_dirty_) return;
  full_dirty_ = false;
  status_dirty_ = false;

  IDisplayAdapter* d = ui_->display();
  d->fillRect(0, 16, SCREEN_W, SCREEN_H - 16, COL_PARCHMENT);
  ui_->drawStatusBar(tstr, session_ && session_->active(), si.health, streaming_);

  if (screen_ == ScreenId::LOCK) {
    d->drawText(52, 82, "VESTIGE SIM", COL_BURGUNDY, COL_PARCHMENT, 2);
    d->drawText(76, 126, tstr, COL_ESPRESSO, COL_PARCHMENT, 2);
    if (!si.mounted) {
      ui_->drawBanner("STORAGE ERROR", "LittleFS mount failed", "Recording stopped", true);
    } else if (si.full_stopped) {
      ui_->drawBanner("STORAGE FULL", "32 KB reserve reached", "Acquire via USB", true);
    }
    d->drawText(54, 272, "Swipe up to unlock", COL_MUTED, COL_PARCHMENT, 1);
    return;
  }
  if (screen_ == ScreenId::HOME) {
    d->drawText(26, 48, "VESTIGE HANDSET · 240x320", COL_MUTED, COL_PARCHMENT, 1);
    if (!si.mounted || si.full_stopped) {
      d->drawText(26, 66, "WARNING: STORAGE STOPPED", COL_FAILURE, COL_PARCHMENT, 1);
    } else if (si.health == StorageHealth::LOW_SPACE) {
      d->drawText(26, 66, "NOTICE: LOW FLASH SPACE", COL_WARNING, COL_PARCHMENT, 1);
    }
    for (int i = 0; i < 9; ++i) {
      ui_->drawAppTile(i, HOME_APPS[i].glyph, HOME_APPS[i].label, HOME_APPS[i].tone);
    }
    ui_->drawNavBar();
    return;
  }

  switch (screen_) {
    case ScreenId::MESSAGES_LIST:
      ui_->drawHeader("Messages", false);
      for (int i = 0; i < MAX_THREADS; ++i) ui_->drawListRow(i, THREAD_NAMES[i], THREAD_IDS[i]);
      break;
    case ScreenId::MESSAGES_THREAD:
    case ScreenId::MESSAGES_SHEET: {
      ui_->drawHeader(THREAD_NAMES[sel_thread_], true, "Reply");
      int row = 0;
      for (int m = 0; m < MAX_MSGS; ++m) {
        if (!msg_deleted_[sel_thread_][m]) {
          ui_->drawListRow(row++, MSG_TEXTS[sel_thread_][m], MSG_IDS[sel_thread_][m]);
        }
      }
      if (screen_ == ScreenId::MESSAGES_SHEET) ui_->drawConfirmSheet("Delete message?");
      break;
    }
    case ScreenId::GALLERY_GRID: {
      ui_->drawHeader("Gallery", false);
      int vis = 0;
      for (int i = 0; i < MAX_IMAGES; ++i) {
        if (!img_deleted_[i]) {
          int c = vis % 3, r = vis / 3;
          d->fillRect(6 + c * 77, 50 + r * 77, 74, 74, IMG_TONES[i]);
          d->drawText(10 + c * 77, 56 + r * 77, IMG_IDS[i], COL_SURFACE, IMG_TONES[i], 1);
          d->drawText(10 + c * 77, 108 + r * 77, IMG_TITLES[i], COL_SURFACE, IMG_TONES[i], 1);
          vis++;
        }
      }
      break;
    }
    case ScreenId::GALLERY_VIEW:
    case ScreenId::GALLERY_SHEET:
      ui_->drawHeader(IMG_TITLES[sel_img_], true);
      d->fillRect(14, 56, 212, 216, IMG_TONES[sel_img_]);
      d->drawText(84, 150, IMG_IDS[sel_img_], COL_SURFACE, IMG_TONES[sel_img_], 2);
      d->drawText(46, 250, "Swipe L/R · Hold to del", COL_SURFACE, IMG_TONES[sel_img_], 1);
      if (screen_ == ScreenId::GALLERY_SHEET) ui_->drawConfirmSheet("Delete image?");
      break;
    case ScreenId::CONTACTS_LIST: {
      ui_->drawHeader("Contacts", false);
      int vis = 0;
      for (int i = 0; i < MAX_CONTACTS; ++i)
        if (!contact_deleted_[i]) ui_->drawListRow(vis++, CON_NAMES[i], CON_NUMS[i]);
      break;
    }
    case ScreenId::CONTACTS_DETAIL:
    case ScreenId::CONTACTS_SHEET:
      ui_->drawHeader(CON_NAMES[sel_contact_], true);
      d->drawText(16, 72, CON_NAMES[sel_contact_], COL_ESPRESSO, COL_PARCHMENT, 2);
      d->drawText(16, 108, CON_NUMS[sel_contact_], COL_MUTED, COL_PARCHMENT, 1);
      ui_->drawButton({16, 190, 208, 34}, "Simulated Call", true, false);
      if (screen_ == ScreenId::CONTACTS_SHEET) ui_->drawConfirmSheet("Delete contact?");
      break;
    case ScreenId::CALLS_LIST:
    case ScreenId::CALLS_SHEET: {
      ui_->drawHeader("Calls", false, "Dial");
      int vis = 0;
      for (int i = 0; i < MAX_CALLS; ++i)
        if (!call_deleted_[i]) ui_->drawListRow(vis++, CALL_IDS[i], CALL_SUBS[i]);
      if (screen_ == ScreenId::CALLS_SHEET) ui_->drawConfirmSheet("Delete call entry?");
      break;
    }
    case ScreenId::CALLS_DIAL: {
      ui_->drawHeader("Dial Pad (Sim)", true);
      d->fillRect(12, 52, 216, 36, COL_SURFACE);
      d->drawRect(12, 52, 216, 36, COL_BORDER);
      d->drawText(20, 64, dial_buf_[0] ? dial_buf_ : "Tap digits", COL_ESPRESSO, COL_SURFACE, 1);
      static const char* DKEYS[4][3] = {{"1","2","3"},{"4","5","6"},{"7","8","9"},{"*","0","#"}};
      for (int r = 0; r < 4; ++r) {
        for (int c = 0; c < 3; ++c) {
          ui_->drawButton({static_cast<int16_t>(c * 80 + 4), static_cast<int16_t>(96 + r * 36 + 2), 72, 32}, DKEYS[r][c]);
        }
      }
      ui_->drawButton({24, 248, 192, 34}, "Start Sim Call", true, false);
      break;
    }
    case ScreenId::CALLS_ACTIVE:
      ui_->drawHeader("Simulated Call", false);
      d->drawText(40, 120, "SIMULATED CALL", COL_BURGUNDY, COL_PARCHMENT, 2);
      ui_->drawButton({24, 230, 192, 36}, "End Call", false, true);
      break;
    case ScreenId::NOTES_LIST:
    case ScreenId::NOTES_SHEET: {
      ui_->drawHeader("Notes", false, "+New");
      int vis = 0;
      for (int i = 0; i < note_count_; ++i)
        if (!note_deleted_[i]) ui_->drawListRow(vis++, NOTE_TITLES[i], NOTE_IDS[i]);
      if (screen_ == ScreenId::NOTES_SHEET) ui_->drawConfirmSheet("Delete note?");
      break;
    }
    case ScreenId::NOTES_EDIT:
      ui_->drawHeader(NOTE_IDS[sel_note_], true);
      d->fillRect(8, 52, 224, 136, COL_SURFACE);
      d->drawRect(8, 52, 224, 136, COL_BORDER);
      d->drawText(14, 68, NOTE_TITLES[sel_note_], COL_ESPRESSO, COL_SURFACE, 1);
      ui_->drawButton({16, 204, 208, 72}, "Tap to log text entry", false, false);
      break;
    case ScreenId::SETTINGS_MAIN: {
      ui_->drawHeader("Settings", false);
      char line[48];
      snprintf(line, sizeof(line), "Dev: %.36s", session_ ? session_->deviceId() : "-");
      ui_->drawListRow(0, line, FIRMWARE_VERSION);
      snprintf(line, sizeof(line), "Sess: %s (seq %ld)",
               session_ ? session_->sessionId() : "-", static_cast<long>(session_ ? session_->seq() : 0));
      ui_->drawListRow(1, line, clock_ ? clock_->syncLabel() : "unsynced");
      snprintf(line, sizeof(line), "FS: %lu/%lu KB",
               static_cast<unsigned long>(si.used_bytes / 1024ULL),
               static_cast<unsigned long>(si.total_bytes / 1024ULL));
      ui_->drawListRow(2, line, si.mounted ? si.backend_name : "MOUNT ERROR");
      ui_->drawListRow(3, "Logging Diagnostics", "Self-test & health");
      ui_->drawListRow(4, "Touch Calibration", cal_ && cal_->get().calibrated ? "Calibrated (NVS)" : "Provisional");
      ui_->drawListRow(5, "Reset Calibration", "Restore measured defaults");
      break;
    }
    case ScreenId::SETTINGS_DIAG: {
      ui_->drawHeader("Diagnostics", true);
      SelfTestReport st = runCryptoSelfTest();
      char l1[48], l2[48];
      snprintf(l1, sizeof(l1), "Crypto TV: %d/%d %s", st.vectors_passed, st.vectors_total,
               st.all_passed() ? "PASS" : "FAIL");
      snprintf(l2, sizeof(l2), "Q:%lu Drop:%lu Err:%lu",
               static_cast<unsigned long>(si.queued_events),
               static_cast<unsigned long>(si.dropped_events),
               static_cast<unsigned long>(si.write_errors));
      ui_->drawBanner("Device Self-Test", l1, l2, !st.all_passed());
      break;
    }
    case ScreenId::SETTINGS_CALIB:
      ui_->drawHeader("Touch Calibration", true);
      d->drawText(26, 148, calib_step_ == 0 ? "Tap TOP-LEFT cross" : "Tap BOTTOM-RIGHT cross",
                  COL_ESPRESSO, COL_PARCHMENT, 1);
      if (calib_step_ == 0) {
        ui_->drawTargetCross(24, 68);
      } else {
        ui_->drawTargetCross(SCREEN_W - 24, SCREEN_H - 44);
      }
      break;
    case ScreenId::CALCULATOR_MAIN: {
      ui_->drawHeader("Calculator", false);
      char num[24];
      snprintf(num, sizeof(num), "%ld", static_cast<long>(calc_cur_));
      d->fillRect(8, 52, 224, 48, COL_SURFACE);
      d->drawRect(8, 52, 224, 48, COL_BORDER);
      d->drawText(16, 68, num, COL_ESPRESSO, COL_SURFACE, 2);
      for (int r = 0; r < 4; ++r) {
        for (int c = 0; c < 4; ++c) {
          ui_->drawButton({static_cast<int16_t>(c * 60 + 2), static_cast<int16_t>(112 + r * 46 + 2), 56, 42},
                          CALC_LABELS[r][c], c == 3, false);
        }
      }
      break;
    }
    case ScreenId::BROWSER_MAIN:
      ui_->drawHeader("Browser (Local)", false, "Hist");
      for (int i = 0; i < MAX_PAGES; ++i) ui_->drawListRow(i + 1, PAGE_TITLES[i], PAGE_IDS[i]);
      break;
    case ScreenId::BROWSER_PAGE:
      ui_->drawHeader(PAGE_IDS[sel_page_], true);
      ui_->drawBanner("Offline Local Page", PAGE_TITLES[sel_page_], "No network access", false);
      break;
    case ScreenId::BROWSER_HISTORY:
    case ScreenId::BROWSER_SHEET:
      ui_->drawHeader("History", true, "Clear");
      if (history_cleared_) {
        ui_->drawBanner("History Empty", "Browsing history cleared", "Log preserved in flash", false);
      } else {
        for (int i = 0; i < MAX_PAGES; ++i) ui_->drawListRow(i, PAGE_TITLES[i], "Visited (local)");
      }
      if (screen_ == ScreenId::BROWSER_SHEET) ui_->drawConfirmSheet("Clear browsing history?", "Clear");
      break;
    case ScreenId::EVIDENCE_STATUS: {
      ui_->drawHeader("Evidence Status", false);
      char l2[48];
      snprintf(l2, sizeof(l2), "%s: %lu KB free", si.backend_name,
               static_cast<unsigned long>(si.free_bytes / 1024ULL));
      ui_->drawBanner(session_ && session_->active() ? "RECORDING ACTIVE" : "SESSION FINALIZED",
                      session_ ? session_->sessionId() : "-",
                      si.mounted ? l2 : "LittleFS MOUNT ERROR",
                      !si.mounted || si.full_stopped);
      ui_->drawButton({24, 240, 192, 34},
                      (session_ && session_->active()) ? "End Logging Session" : "Start New Session",
                      true, false);
      break;
    }
    default: break;
  }
  ui_->drawNavBar();
}

}  // namespace vestige
