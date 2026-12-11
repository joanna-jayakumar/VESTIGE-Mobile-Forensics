"""Simulated mobile application definitions.

Single source of truth for the 240x320 simulated phone layout and fictional content.
Used by the synthetic generator (to place touches on real UI targets), by the
workstation screen reconstruction (served as JSON to phone.js), and mirrored by
the ESP32-S3 firmware (firmware/vestige_sim/vestige_apps.cpp).
All content is fictional.
"""
from __future__ import annotations

W, H = 240, 320
STATUS_BAR = (0, 0, 240, 16)
HEADER = (0, 16, 240, 28)
BACK_BTN = (0, 16, 44, 28)
HEADER_ACTION = (192, 16, 48, 28)
NAV_BAR = (0, 300, 240, 20)
CONTENT_TOP = 44
ROW_H = 40
SHEET_DELETE = (16, 230, 208, 32)
SHEET_CANCEL = (16, 266, 208, 28)
END_SESSION_BTN = (24, 240, 192, 34)
SLIDER = {"x0": 24, "x1": 216, "y": 196}

HOME_APPS = ["messages", "gallery", "contacts", "calls", "files", "notes",
             "settings", "calculator", "evidence"]

APP_META = {
    "system": {"label": "System", "glyph": "S", "tone": "taupe"},
    "messages": {"label": "Messages", "glyph": "M", "tone": "burgundy"},
    "gallery": {"label": "Gallery", "glyph": "G", "tone": "info"},
    "contacts": {"label": "Contacts", "glyph": "C", "tone": "verified"},
    "calls": {"label": "Calls", "glyph": "P", "tone": "verified"},
    "files": {"label": "Files", "glyph": "F", "tone": "warning"},
    "notes": {"label": "Notes", "glyph": "N", "tone": "warning"},
    "settings": {"label": "Settings", "glyph": "*", "tone": "taupe"},
    "calculator": {"label": "Calculator", "glyph": "=", "tone": "info"},
    "browser": {"label": "Browser", "glyph": "B", "tone": "info"},
    "evidence": {"label": "Evidence", "glyph": "V", "tone": "burgundy"},
}

MAIN_SCREEN = {
    "messages": "messages.list", "gallery": "gallery.grid", "contacts": "contacts.list",
    "calls": "calls.list", "files": "files.list", "notes": "notes.list",
    "settings": "settings.main", "calculator": "calculator.main",
    "browser": "browser.main", "evidence": "evidence.status",
}

CALC_KEYS = [["7", "8", "9", "div"], ["4", "5", "6", "mul"],
             ["1", "2", "3", "sub"], ["clr", "0", "eq", "add"]]
KEY_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
KEY_ROW_X0 = [0, 12, 36]
KEY_Y0, KEY_W, KEY_H = 198, 24, 32
SPACE_KEY = (204, 198 + 2 * 34, 36, 32)

SETTINGS = [
    {"key": "wifi", "label": "Wi-Fi (simulated)", "default": "on"},
    {"key": "bluetooth", "label": "Bluetooth (simulated)", "default": "off"},
    {"key": "auto_lock", "label": "Auto-lock", "default": "on"},
]

CONTENT = {
    "threads": [
        {"id": "THR-01", "name": "Priya Nair", "messages": [
            {"id": "MSG-0101", "out": False, "text": "Are we still on for Thursday?"},
            {"id": "MSG-0102", "out": True, "text": "Yes, 10:30 at the quay office."},
            {"id": "MSG-0103", "out": False, "text": "Bring the signed copy please."},
            {"id": "MSG-0104", "out": True, "text": "Will do."}]},
        {"id": "THR-02", "name": "Harbour Storage", "messages": [
            {"id": "MSG-0201", "out": False, "text": "Unit 14 access code changed."},
            {"id": "MSG-0202", "out": True, "text": "Thanks. New code received."},
            {"id": "MSG-0203", "out": False, "text": "Invoice 0412 is now overdue."}]},
        {"id": "THR-03", "name": "Daniel Okafor", "messages": [
            {"id": "MSG-0301", "out": True, "text": "Did the parcel arrive?"},
            {"id": "MSG-0302", "out": False, "text": "Arrived. Label was torn."},
            {"id": "MSG-0303", "out": True, "text": "Keep the photo of it."},
            {"id": "MSG-0304", "out": False, "text": "Sent it to the gallery."}]},
        {"id": "THR-04", "name": "+44 7700 900123", "messages": [
            {"id": "MSG-0401", "out": False, "text": "Meet at level 3, not 2."},
            {"id": "MSG-0402", "out": True, "text": "Understood."},
            {"id": "MSG-0403", "out": False, "text": "Delete this after reading."}]},
        {"id": "THR-05", "name": "Mira (Lab)", "messages": [
            {"id": "MSG-0501", "out": False, "text": "Samples logged at 09:12."},
            {"id": "MSG-0502", "out": True, "text": "Great, thank you."}]},
    ],
    "images": [
        {"id": "IMG-01", "title": "Quay at dusk", "motif": "horizon", "tone": "info"},
        {"id": "IMG-02", "title": "Receipt scan", "motif": "receipt", "tone": "taupe"},
        {"id": "IMG-03", "title": "Whiteboard", "motif": "grid", "tone": "verified"},
        {"id": "IMG-04", "title": "Car park L3", "motif": "stairs", "tone": "warning"},
        {"id": "IMG-05", "title": "Parcel label", "motif": "label", "tone": "burgundy"},
        {"id": "IMG-06", "title": "Office door", "motif": "door", "tone": "taupe"},
        {"id": "IMG-07", "title": "Storage unit 14", "motif": "grid", "tone": "warning"},
        {"id": "IMG-08", "title": "Map sketch", "motif": "horizon", "tone": "verified"},
        {"id": "IMG-09", "title": "Signed form", "motif": "receipt", "tone": "burgundy"},
    ],
    "contacts": [
        {"id": "CON-01", "name": "Priya Nair", "number": "+44 7700 900451"},
        {"id": "CON-02", "name": "Daniel Okafor", "number": "+44 7700 900872"},
        {"id": "CON-03", "name": "Harbour Storage", "number": "+44 1632 960014"},
        {"id": "CON-04", "name": "Mira (Lab)", "number": "+44 1632 960555"},
        {"id": "CON-05", "name": "Tomas Varga", "number": "+44 7700 900318"},
        {"id": "CON-06", "name": "Front Desk", "number": "+44 1632 960100"},
    ],
    "calls": [
        {"id": "CALL-01", "contact": "Priya Nair", "dir": "in", "dur_s": 184, "when": "Mon 09:41"},
        {"id": "CALL-02", "contact": "+44 7700 900123", "dir": "missed", "dur_s": 0, "when": "Mon 11:02"},
        {"id": "CALL-03", "contact": "Harbour Storage", "dir": "out", "dur_s": 62, "when": "Tue 14:15"},
        {"id": "CALL-04", "contact": "+44 7700 900123", "dir": "in", "dur_s": 41, "when": "Tue 18:30"},
        {"id": "CALL-05", "contact": "Daniel Okafor", "dir": "out", "dur_s": 305, "when": "Wed 08:05"},
        {"id": "CALL-06", "contact": "Mira (Lab)", "dir": "in", "dur_s": 97, "when": "Wed 12:47"},
    ],
    "files": [
        {"id": "FILE-01", "name": "invoice_0412.pdf", "size": "88 KB"},
        {"id": "FILE-02", "name": "route_notes.txt", "size": "2 KB"},
        {"id": "FILE-03", "name": "scan_0031.jpg", "size": "412 KB"},
        {"id": "FILE-04", "name": "ledger_q3.csv", "size": "19 KB"},
        {"id": "FILE-05", "name": "boarding_pass.pdf", "size": "130 KB"},
        {"id": "FILE-06", "name": "unit14_codes.txt", "size": "1 KB"},
    ],
    "notes": [
        {"id": "NOTE-01", "title": "Thursday checklist"},
        {"id": "NOTE-02", "title": "Parcel reference"},
    ],
}


def home_cell(i: int):
    c, r = i % 3, i // 3
    return (c * 80, 92 + r * 68, 80, 68)


def row_rect(i: int):
    return (0, CONTENT_TOP + i * ROW_H, 240, ROW_H)


def thumb_rect(i: int):
    c, r = i % 3, i // 3
    return (6 + c * 77, 50 + r * 77, 74, 74)


def bubble_rect(k: int, outgoing: bool):
    return (88 if outgoing else 8, 52 + k * 48, 144, 42)


def calc_rect(r: int, c: int):
    return (c * 60, 112 + r * 46, 60, 46)


def key_rect(ch: str):
    for r, row in enumerate(KEY_ROWS):
        if ch in row:
            return (KEY_ROW_X0[r] + row.index(ch) * KEY_W, KEY_Y0 + r * 34, KEY_W, KEY_H)
    return SPACE_KEY


def toggle_rect(i: int):
    return (180, CONTENT_TOP + i * ROW_H + 10, 44, 20)


def definitions() -> dict:
    """JSON-serialisable definitions for the reconstruction renderer."""
    return {
        "screen": {"w": W, "h": H},
        "rects": {"status_bar": STATUS_BAR, "header": HEADER, "back": BACK_BTN,
                  "header_action": HEADER_ACTION, "nav_bar": NAV_BAR,
                  "sheet_delete": SHEET_DELETE, "sheet_cancel": SHEET_CANCEL,
                  "end_session": END_SESSION_BTN},
        "content_top": CONTENT_TOP, "row_h": ROW_H, "slider": SLIDER,
        "home_apps": HOME_APPS, "home_cells": [home_cell(i) for i in range(len(HOME_APPS))],
        "apps": APP_META, "main_screen": MAIN_SCREEN,
        "calc_keys": CALC_KEYS, "key_rows": KEY_ROWS, "key_row_x0": KEY_ROW_X0,
        "key_geom": {"y0": KEY_Y0, "w": KEY_W, "h": KEY_H, "space": SPACE_KEY},
        "settings": SETTINGS, "content": CONTENT,
    }
