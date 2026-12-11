"""PDF forensic report generator using ReportLab and Matplotlib.

Matches the VESTIGE Parchment & Burgundy visual identity in a restrained,
print-friendly layout. All statistics are derived strictly from the same
evidence bundle calculations used by the workstation UI, and all table cells
are Paragraph-wrapped to prevent horizontal overflow on long hashes or notes.
"""
from __future__ import annotations

import io
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from .analysis import deletion_counts
from .integrity import sha256_file

# Parchment & Burgundy print palette
C_ESPRESSO = colors.HexColor("#261D1F")
C_BURGUNDY = colors.HexColor("#783D49")
C_TEXT = colors.HexColor("#30282A")
C_MUTED = colors.HexColor("#756B65")
C_PARCHMENT = colors.HexColor("#F4F0E9")
C_SURFACE = colors.HexColor("#FFFCF7")
C_PANEL = colors.HexColor("#EAE4DB")
C_BORDER = colors.HexColor("#DDD5CA")
C_VERIFIED = colors.HexColor("#426C51")
C_WARNING = colors.HexColor("#A47936")
C_FAILURE = colors.HexColor("#B34242")
C_INFO = colors.HexColor("#526E86")

# A4 usable width with 16mm left/right margins = 178mm
CONTENT_W = 178 * mm


def _esc(val) -> str:
    s = "" if val is None else str(val)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt_utc(ms) -> str:
    if ms is None:
        return "Unsynchronised (null)"
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _gesture_chart(events: list[dict]) -> io.BytesIO | None:
    touches = [e for e in events if e.get("gesture")]
    if not touches:
        return None
    counts = Counter(e["gesture"] for e in touches)
    labels = sorted(counts.keys(), key=lambda k: -counts[k])
    vals = [counts[k] for k in labels]
    fig, ax = plt.subplots(figsize=(6.4, 2.4), dpi=150)
    fig.patch.set_facecolor("#FFFCF7")
    ax.set_facecolor("#FFFCF7")
    bars = ax.barh(labels, vals, color="#783D49", height=0.6)
    ax.invert_yaxis()
    ax.set_xlabel("Recorded touch events (count)", fontsize=8, color="#30282A")
    ax.set_title("Recorded Gesture Distribution", fontsize=9.5, color="#30282A", fontweight="bold", loc="left")
    ax.tick_params(colors="#30282A", labelsize=8)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#DDD5CA")
    for b, v in zip(bars, vals):
        ax.text(v + max(vals) * 0.02, b.get_y() + b.get_height() / 2, str(v),
                va="center", fontsize=7.5, color="#30282A")
    ax.set_xlim(0, max(vals) * 1.18)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


def _touch_map_chart(events: list[dict]) -> io.BytesIO | None:
    touches = [e for e in events if e.get("touch_x0") is not None and e.get("touch_y0") is not None]
    if not touches:
        return None
    xs = [e["touch_x0"] for e in touches]
    ys = [e["touch_y0"] for e in touches]
    fig, ax = plt.subplots(figsize=(2.9, 3.6), dpi=150)
    fig.patch.set_facecolor("#FFFCF7")
    ax.set_facecolor("#F4F0E9")
    # Subtle 240x320 simulated screen regions (status bar, header, nav bar)
    ax.axhspan(0, 16, color="#261D1F", alpha=0.12)
    ax.axhspan(16, 44, color="#EAE4DB", alpha=0.45)
    ax.axhspan(300, 320, color="#EAE4DB", alpha=0.45)
    ax.scatter(xs, ys, s=16, c="#783D49", alpha=0.6, edgecolors="#30282A", linewidths=0.35)
    ax.set_xlim(0, 240)
    ax.set_ylim(320, 0)  # origin top-left (0..239 x 0..319)
    ax.set_aspect("equal")
    ax.set_xticks([0, 60, 120, 180, 240])
    ax.set_yticks([0, 80, 160, 240, 320])
    ax.set_xlabel("Screen X (px, 0-239)", fontsize=7.5, color="#30282A")
    ax.set_ylabel("Screen Y (px, 0-319)", fontsize=7.5, color="#30282A")
    ax.set_title("Touch-Down Coordinates (240x320)", fontsize=8.5, color="#30282A", fontweight="bold")
    ax.tick_params(colors="#30282A", labelsize=7)
    for spine in ax.spines.values():
        spine.set_color("#756B65")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


def _styles():
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle("brand", parent=base["Normal"], fontName="Times-Bold",
                                fontSize=24, leading=28, textColor=C_BURGUNDY),
        "sub": ParagraphStyle("sub", parent=base["Normal"], fontName="Helvetica",
                              fontSize=11, leading=14, textColor=C_TEXT),
        "tag": ParagraphStyle("tag", parent=base["Normal"], fontName="Times-Italic",
                              fontSize=10, leading=13, textColor=C_MUTED),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold",
                             fontSize=12.5, leading=16, textColor=C_BURGUNDY,
                             spaceBefore=10, spaceAfter=4.5, keepWithNext=True),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold",
                             fontSize=10, leading=13, textColor=C_TEXT,
                             spaceBefore=7, spaceAfter=3, keepWithNext=True),
        "body": ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica",
                               fontSize=8.8, leading=12.2, textColor=C_TEXT, spaceAfter=3.5,
                               splitLongWords=1, allowWidows=0, allowOrphans=0),
        "muted": ParagraphStyle("muted", parent=base["Normal"], fontName="Helvetica",
                                fontSize=7.8, leading=10.8, textColor=C_MUTED, spaceAfter=4,
                                splitLongWords=1),
        "th": ParagraphStyle("th", parent=base["Normal"], fontName="Helvetica-Bold",
                             fontSize=7.8, leading=10, textColor=C_TEXT),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName="Helvetica",
                               fontSize=7.6, leading=10.2, textColor=C_TEXT,
                               splitLongWords=1),
        "cell_bold": ParagraphStyle("cell_bold", parent=base["Normal"], fontName="Helvetica-Bold",
                                    fontSize=7.6, leading=10.2, textColor=C_TEXT,
                                    splitLongWords=1),
        "mono": ParagraphStyle("mono", parent=base["Normal"], fontName="Courier",
                               fontSize=6.8, leading=9.2, textColor=C_TEXT,
                               wordWrap="CJK", splitLongWords=1),
        "warn": ParagraphStyle("warn", parent=base["Normal"], fontName="Helvetica-Bold",
                               fontSize=8.3, leading=11.5, textColor=C_WARNING,
                               backColor=C_PARCHMENT, borderPadding=6, spaceAfter=6),
        "info": ParagraphStyle("info", parent=base["Normal"], fontName="Helvetica-Bold",
                               fontSize=8.2, leading=11.5, textColor=C_INFO,
                               backColor=C_PARCHMENT, borderPadding=6, spaceAfter=6),
    }


def _classify_evidence_origin(ev: dict, sessions: list[dict]) -> dict:
    """Derive evidence-source-aware provenance metadata dynamically from evidence fields."""
    is_synthetic = bool(ev.get("synthetic"))
    source_type = (ev.get("source_type") or "").strip().lower()
    source_desc = (ev.get("source_description") or "").strip().lower()
    method = (ev.get("method") or "").strip().lower()

    devices = sorted({s.get("device_id") for s in sessions if s.get("device_id")})
    firmwares = sorted({s.get("firmware_version") for s in sessions if s.get("firmware_version")})
    device_summary = ", ".join(devices) if devices else "-"
    fw_summary = ", ".join(firmwares) if firmwares else "-"

    if is_synthetic:
        if source_type == "serial_simulated":
            return {
                "kind": "synthetic_simulated",
                "is_physical": False,
                "is_synthetic": True,
                "origin_label": "Synthetic demonstration dataset (simulated VSP/1 serial device; no physical hardware)",
                "conclusion_label": "synthetic simulated-device demonstration evidence",
                "device_summary": device_summary,
                "fw_summary": fw_summary,
            }
        return {
            "kind": "synthetic",
            "is_physical": False,
            "is_synthetic": True,
            "origin_label": "Synthetic demonstration dataset (software-generated; no physical hardware)",
            "conclusion_label": "synthetic demonstration evidence",
            "device_summary": device_summary,
            "fw_summary": fw_summary,
        }

    if (
        source_type == "esp32_littlefs_serial"
        or "esp32" in source_type
        or "esp32" in source_desc
        or "littlefs" in method
    ):
        return {
            "kind": "physical_esp32",
            "is_physical": True,
            "is_synthetic": False,
            "origin_label": "Physical hardware-generated interaction evidence (ESP32-S3 simulator via VSP/1 USB serial logical acquisition)",
            "conclusion_label": "physical ESP32-S3 hardware-generated interaction evidence",
            "device_summary": device_summary,
            "fw_summary": fw_summary,
        }

    return {
        "kind": "manual_import",
        "is_physical": False,
        "is_synthetic": False,
        "origin_label": f"Manually imported logical JSONL evidence ({ev.get('source_type') or 'manual_import'})",
        "conclusion_label": "manually imported logical JSONL evidence",
        "device_summary": device_summary,
        "fw_summary": fw_summary,
    }


def _build_limitations(origin: dict, ref: dict) -> list[str]:
    """Assemble accurate, evidence-source-aware Section 10 examination limitations."""
    lims = [
        "VESTIGE is an educational mobile interaction simulator, not a commercial Android or iOS forensic extraction tool.",
    ]
    if origin["is_physical"]:
        lims.extend([
            "Evidence in this report was generated on the physical VESTIGE ESP32-S3 hardware simulator (2.8-inch ILI9341 TFT display, XPT2046 single-touch resistive touchscreen, internal LittleFS flash storage) and transferred via VSP/1 USB serial logical file acquisition, not physical bit-for-bit flash imaging.",
            "Removable microSD card storage was deferred during hardware integration in favour of internal ESP32-S3 LittleFS flash storage (mounted without auto-format) paired with optional secondary laptop live streaming and reconciliation.",
            "The XPT2046 resistive touchscreen supports single-touch polling only; multitouch, pinch-to-zoom, and biometric pressure attribution are not supported.",
        ])
    elif origin["is_synthetic"]:
        lims.extend([
            "This report examines a software-generated synthetic demonstration dataset, not evidence acquired from physical ESP32-S3 hardware or a commercial smartphone. Findings must not be presented as a physical hardware acquisition.",
            "For architectural context, VESTIGE's implemented physical simulator uses an ESP32-S3, ILI9341 TFT display, XPT2046 resistive touchscreen, internal LittleFS storage (with microSD integration deferred in favour of LittleFS and secondary laptop streaming), and VSP/1 USB serial logical acquisition; those hardware components were not used to generate this synthetic dataset.",
        ])
    else:
        lims.extend([
            "This report examines manually imported logical JSON Lines evidence; provenance prior to workstation import depends on the external handling process documented by the operator.",
            "VESTIGE's implemented physical simulator uses internal ESP32-S3 LittleFS storage and VSP/1 USB serial logical acquisition, with removable microSD integration deferred in favour of internal LittleFS and secondary laptop streaming.",
        ])

    if ref.get("present"):
        lims.append(
            f"A trusted reference manifest ({ref.get('source') or 'supplied'}) was evaluated alongside internal chain checks. "
            "However, SHA-256 hash chains and reference matching establish byte identity between copies rather than user identity, authorship, or intent."
        )
    else:
        lims.append(
            "No independently preserved trusted reference manifest was supplied for this evidence item. "
            "Cryptographic verification therefore confirms internal SHA-256 hash-chain consistency only and cannot independently rule out full-file replacement or end-truncation by an adversary with write access."
        )

    lims.extend([
        "Reconstructed mobile screens are visual reconstructions derived from logged coordinates and state transitions, not actual device screenshots; swipe paths connecting start and end points are linear approximations.",
        "Deleted-activity findings are reconstructed strictly from retained interaction records (OBJECT_DELETE and associated touch events); underlying object contents are not stored in the evidence log or recovered from unallocated storage.",
        "No external hardware real-time clock (RTC) is fitted on the simulator. When the clock is unsynchronised (utc_ms = null), event order relies on sequence numbers and monotonic uptime within a boot; wall-clock time is never fabricated.",
        "Rule-based behavioural indicators require examiner interpretation and never establish identity, intent, or guilt. The local SQLite chain-of-custody log demonstrates forensic workflow practices and is not an independently certified immutable custody ledger.",
    ])
    return lims


def _wrapped_table(headers: list[str], body_rows: list[list], col_widths: list[float],
                   st: dict, mono_cols: tuple[int, ...] = (), bold_cols: tuple[int, ...] = ()) -> Table:
    """Build a ReportLab table where every cell is a wrapping Paragraph to prevent overflow."""
    data = [[Paragraph(_esc(h), st["th"]) for h in headers]]
    for row in body_rows:
        out_row = []
        for idx, val in enumerate(row):
            if isinstance(val, Paragraph):
                out_row.append(val)
            elif idx in mono_cols:
                out_row.append(Paragraph(_esc(val), st["mono"]))
            elif idx in bold_cols:
                out_row.append(Paragraph(_esc(val), st["cell_bold"]))
            else:
                out_row.append(Paragraph(_esc(val), st["cell"]))
        data.append(out_row)

    t = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_PANEL),
        ("GRID", (0, 0), (-1, -1), 0.4, C_BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_SURFACE, C_PARCHMENT]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def generate_pdf_report(
    out_path: Path,
    case: dict,
    bundle: dict,
    anomalies_data: dict,
    bookmarks: list[dict],
    notes: list[dict],
    custody: list[dict],
    author: str,
    objectives: str = "",
) -> dict:
    """Build a forensic examination PDF report and return {path, filename, sha256}."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    st = _styles()
    ev = bundle["evidence"]
    ver = bundle["verification"]
    events = bundle["events"]
    sessions = bundle["sessions"]
    deleted = bundle["deleted"]
    del_stats = bundle.get("deletion_stats") or deletion_counts(deleted)
    inds = anomalies_data.get("indicators", [])
    origin = _classify_evidence_origin(ev, sessions)
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    def on_page(canvas, doc):
        canvas.saveState()
        w, h = A4
        if doc.page > 1:
            canvas.setStrokeColor(C_BORDER)
            canvas.setLineWidth(0.5)
            canvas.line(16 * mm, h - 14 * mm, w - 16 * mm, h - 14 * mm)
            canvas.setFont("Helvetica-Bold", 7.5)
            canvas.setFillColor(C_BURGUNDY)
            canvas.drawString(16 * mm, h - 12 * mm, "VESTIGE  |  Mobile Interaction Forensics")
            canvas.setFont("Courier", 7)
            canvas.setFillColor(C_MUTED)
            canvas.drawRightString(w - 16 * mm, h - 12 * mm, f"Case {case['id']} / {ev['id']}")
        canvas.setStrokeColor(C_BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(16 * mm, 13 * mm, w - 16 * mm, 13 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(C_MUTED)
        canvas.drawString(16 * mm, 9.5 * mm, f"Generated {generated_utc}  |  Examiner: {author[:48]}")
        canvas.drawRightString(w - 16 * mm, 9.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=19 * mm, bottomMargin=18 * mm,
        title=f"VESTIGE Forensic Examination Report - {case['id']} {ev['id']}",
        author=author,
    )
    story = []

    # --- Cover / Header block ---
    story.append(Spacer(1, 3.5 * mm))
    story.append(Paragraph("VESTIGE", st["brand"]))
    story.append(Paragraph("Mobile Interaction Forensics — Examination Report", st["sub"]))
    story.append(Paragraph("Every interaction leaves a trace.", st["tag"]))
    story.append(Spacer(1, 3.5 * mm))

    if origin["is_synthetic"]:
        story.append(Paragraph(
            "NOTICE: SYNTHETIC DEMONSTRATION EVIDENCE — This examination covers synthetic "
            "evidence generated in software for academic validation and training, not data "
            "acquired from a physical ESP32-S3 simulator device or commercial mobile handset.",
            st["warn"],
        ))
    elif origin["is_physical"]:
        story.append(Paragraph(
            "PROVENANCE: PHYSICAL SIMULATOR EVIDENCE — This examination covers interaction "
            "evidence generated on the physical VESTIGE ESP32-S3 hardware simulator (2.8-inch "
            "ILI9341 TFT display, XPT2046 resistive touchscreen, internal LittleFS storage) and "
            "retrieved via VSP/1 USB serial logical file acquisition. It is not a commercial "
            "Android or iOS device extraction.",
            st["info"],
        ))

    cover_rows = [
        ["Case Identifier", case["id"]],
        ["Case Name", case["name"]],
        ["Evidence Item", f"{ev['id']} — {ev['label']}"],
        ["Evidence Origin", origin["origin_label"]],
        ["Device / Firmware", f"{origin['device_summary']} / {origin['fw_summary']}"],
        ["Lead Investigator / Report Author", f"{case['investigator']} / {author}"],
        ["Acquisition Time (UTC)", ev["acquired_utc"]],
        ["Acquisition Method", ev["method"]],
        ["Overall Integrity Status", ver["overall_label"]],
        ["Evidence Summary Counts",
         f"{len(events)} parsed events across {len(sessions)} session(s); "
         f"{del_stats['confirmed']} confirmed deletion(s), "
         f"{del_stats['cancelled_attempts']} cancelled deletion attempt(s), "
         f"{len(bookmarks)} bookmarked event(s), {len(inds)} anomaly indicator(s)"],
        ["Report Generated (UTC)", generated_utc],
    ]
    story.append(_wrapped_table(["Field", "Value"], cover_rows, [52 * mm, 126 * mm], st, bold_cols=(0,)))
    story.append(Spacer(1, 4 * mm))

    # --- 1. Examination Objectives ---
    story.append(Paragraph("1. Examination Objectives", st["h1"]))
    obj_text = objectives.strip() or (
        f"Examine mobile interaction evidence item {ev['id']} ({ev['label']}) under case {case['id']} "
        "to verify cryptographic file and hash-chain integrity, reconstruct session timelines and "
        "simulated screen interactions, identify retained deletion records, and evaluate rule-based "
        "behavioural indicators."
    )
    story.append(Paragraph(_esc(obj_text), st["body"]))
    if case.get("description"):
        story.append(Paragraph(f"<b>Case Background:</b> {_esc(case['description'])}", st["body"]))

    # --- 2. Evidence Inventory & Acquisition Methodology ---
    story.append(Paragraph("2. Evidence Inventory and Acquisition Methodology", st["h1"]))
    if origin["is_physical"]:
        acq_context = (
            "Interactions were generated on the physical VESTIGE ESP32-S3 simulator equipped with a "
            "2.8-inch 240x320 ILI9341 TFT display and XPT2046 single-touch resistive touchscreen, "
            "persisted as hash-chained JSON Lines in internal ESP32-S3 LittleFS flash storage "
            "(with removable microSD integration deferred in favour of internal LittleFS and optional "
            "secondary laptop live streaming), and retrieved via VSP/1 USB serial logical file "
            "acquisition rather than physical bit-for-bit flash imaging. "
        )
    elif origin["kind"] == "synthetic_simulated":
        acq_context = (
            "This dataset consists of synthetic demonstration records generated in software and "
            "transferred through the simulated VSP/1 serial transport (no physical ESP32-S3 "
            "hardware was involved). "
        )
    elif origin["is_synthetic"]:
        acq_context = (
            "This dataset is a software-generated synthetic demonstration scenario loaded for "
            "academic validation and training; no physical ESP32-S3 hardware or commercial mobile "
            "device was acquired. "
        )
    else:
        acq_context = (
            "Evidence files were imported manually as logical JSON Lines copies into the local "
            "workstation case store. "
        )
    story.append(Paragraph(
        f"<b>Origin Classification:</b> {_esc(origin['origin_label'])}<br/>"
        f"<b>Source:</b> {_esc(ev.get('source_description') or '-')}<br/>"
        f"<b>Method:</b> {_esc(ev['method'])} &nbsp;|&nbsp; <b>Operator:</b> {_esc(ev['operator'])}<br/>"
        f"{_esc(acq_context)}"
        "Original evidence bytes were preserved read-only upon acquisition and hashed with SHA-256. "
        "All workstation examination was performed against a hash-verified working copy.",
        st["body"],
    ))
    inv_rows = [
        [f["filename"], f["session_id"], str(f["size_bytes"]), f["sha256_original"],
         "Match" if f["working_matches_original"] else "MISMATCH"]
        for f in bundle["files"]
    ]
    story.append(_wrapped_table(
        ["File", "Session", "Size (B)", "Original SHA-256 (Full 64-hex)", "Working"],
        inv_rows, [26 * mm, 16 * mm, 16 * mm, 102 * mm, 18 * mm], st, mono_cols=(0, 1, 2, 3),
    ))

    # --- 3. Cryptographic Integrity Verification ---
    ref = bundle["reference"]
    ref_line = (
        f"Present ({_esc(ref.get('source'))}) — Full SHA-256: "
        f"<font face='Courier' size='7'>{_esc(ref.get('sha256') or '-')}</font>"
        if ref.get("present")
        else "Not supplied — only internal hash-chain consistency can be evaluated."
    )
    ver_rows = []
    for sv in ver["sessions"]:
        rm = "N/A"
        if sv["reference"]["present"]:
            rm = "Match" if (sv["reference"]["file_hash_match"] and sv["reference"]["count_match"]
                             and sv["reference"]["final_hash_match"]) else "MISMATCH"
        ver_rows.append([
            sv["session_id"] or sv["filename"],
            str(sv["internal"]["records_checked"]),
            f"{sv['internal']['hash_ok']}/{sv['internal']['links_ok']}",
            rm,
            sv["internal"].get("genesis_hash") or "-",
            sv["label"],
        ])
    ver_hdr = Paragraph("3. Cryptographic Integrity Verification", st["h1"])
    ver_intro = Paragraph(
        f"<b>Overall State:</b> {_esc(ver['overall_label'])}<br/>"
        f"<b>Trusted Reference Manifest:</b> {ref_line}",
        st["body"],
    )
    ver_tbl = _wrapped_table(
        ["Session", "Recs", "Hash/Link", "Ref", "Genesis SHA-256", "Status"],
        ver_rows, [16 * mm, 12 * mm, 18 * mm, 16 * mm, 64 * mm, 52 * mm],
        st, mono_cols=(0, 1, 2, 4),
    )
    if len(ver_rows) <= 4:
        story.append(KeepTogether([ver_hdr, ver_intro, ver_tbl]))
    else:
        story.extend([ver_hdr, ver_intro, ver_tbl])

    all_findings = [(sv["session_id"], f) for sv in ver["sessions"] for f in sv["findings"]]
    if all_findings:
        story.append(Paragraph(f"Integrity Findings ({len(all_findings)} total)", st["h2"]))
        f_rows = [
            [sid or "-", str(f.get("line_no") or "-"), f["code"], f["severity"], f["message"]]
            for sid, f in all_findings[:60]
        ]
        story.append(_wrapped_table(
            ["Session", "Line", "Code", "Severity", "Detail"],
            f_rows, [16 * mm, 12 * mm, 34 * mm, 16 * mm, 100 * mm], st, mono_cols=(0, 1, 2),
        ))
        if len(all_findings) > 60:
            story.append(Paragraph(
                f"Showing first 60 of {len(all_findings)} integrity findings.", st["muted"],
            ))
    story.append(Paragraph(
        "Note: An unkeyed SHA-256 hash chain detects isolated modification, omission, duplication, or "
        "reordering, but an adversary who can rewrite an entire log file can recompute a consistent "
        "chain. Verification against an independently preserved trusted reference is required to detect "
        "full-file replacement or truncation. Hash chains do not establish authorship or user identity.",
        st["muted"],
    ))

    # --- 4. Session & Timeline Summary ---
    story.append(Paragraph("4. Session and Timeline Summary", st["h1"]))
    sess_rows = [
        [
            s["session_id"],
            f"{s.get('device_id', '-')} (boot {','.join(map(str, s.get('boot_ids', [])))})",
            str(s["event_count"]),
            f"{s.get('synced_events', 0)}/{s['event_count']} synced",
            _fmt_utc(s.get("utc_first")),
            ", ".join(s.get("apps", [])) or "-",
        ]
        for s in sessions
    ]
    story.append(_wrapped_table(
        ["Session", "Device / Boot", "Events", "Clock Sync", "First Recorded UTC", "Apps Opened"],
        sess_rows, [16 * mm, 38 * mm, 14 * mm, 24 * mm, 38 * mm, 48 * mm], st, mono_cols=(0, 2, 4),
    ))

    # --- 5. Touch & Interaction Visualisations ---
    g_buf = _gesture_chart(events)
    t_buf = _touch_map_chart(events)
    chart_block = [Paragraph("5. Interaction and Gesture Analysis", st["h1"])]
    if g_buf:
        chart_block.append(Image(g_buf, width=158 * mm, height=59 * mm))
        chart_block.append(Spacer(1, 3 * mm))
    if t_buf:
        chart_block.append(Image(t_buf, width=70 * mm, height=87 * mm))
    if not g_buf and not t_buf:
        chart_block.append(Paragraph("No touch interaction records were present in this evidence item.", st["body"]))
    story.append(KeepTogether(chart_block))

    # --- 6. Deleted Activity Reconstruction ---
    del_hdr = Paragraph("6. Retained Deletion and Object Activity", st["h1"])
    del_sum = Paragraph(
        f"<b>Confirmed Deletions:</b> {del_stats['confirmed']} &nbsp;|&nbsp; "
        f"<b>Cancelled-Only Objects:</b> {del_stats['cancelled_only']} &nbsp;|&nbsp; "
        f"<b>Total Cancelled Attempts:</b> {del_stats['cancelled_attempts']} &nbsp;|&nbsp; "
        f"<b>Total Objects with Deletion Activity:</b> {del_stats['objects_with_deletion_activity']}",
        st["body"],
    )
    del_only = [d for d in deleted if d["deleted"] is not None or bool(d["cancelled"])]
    if del_only:
        d_rows = [
            [d["session_id"], d["object_id"], d["app"], d["status"], d["reconstruction"]]
            for d in del_only[:50]
        ]
        del_body = _wrapped_table(
            ["Session", "Object", "App", "Status", "Reconstructed Activity"],
            d_rows, [16 * mm, 22 * mm, 20 * mm, 36 * mm, 84 * mm], st, mono_cols=(0, 1),
        )
    else:
        del_body = Paragraph("No object deletion or cancelled-deletion events were recorded.", st["body"])
    del_lim = Paragraph(
        "Limitation: Deleted-activity findings are reconstructed strictly from retained interaction "
        "records (OBJECT_DELETE and associated touch events). Underlying object contents are not "
        "stored in the evidence log and are not recovered.",
        st["muted"],
    )
    if len(del_only) <= 4:
        story.append(KeepTogether([del_hdr, del_sum, del_body, del_lim]))
    else:
        story.extend([del_hdr, del_sum, del_body, del_lim])

    # --- 7. Rule-Based Anomaly Indicators ---
    story.append(Paragraph("7. Rule-Based Behavioural and Structural Indicators", st["h1"]))
    if inds:
        a_rows = [
            [a["id"], a["session_id"], a["title"], a["severity"], a["explanation"]]
            for a in inds[:50]
        ]
        story.append(_wrapped_table(
            ["ID", "Session", "Indicator", "Severity", "Explanation"],
            a_rows, [14 * mm, 16 * mm, 38 * mm, 16 * mm, 94 * mm], st, mono_cols=(0, 1),
        ))
    else:
        story.append(Paragraph("No rule-based anomaly indicators were triggered under the active thresholds.", st["body"]))
    story.append(Paragraph(_esc(anomalies_data.get("disclaimer", "")), st["muted"]))

    # --- 8. Bookmarked Events & Investigator Notes ---
    story.append(Paragraph(f"8. Bookmarked Events ({len(bookmarks)}) and Investigator Observations ({len(notes)})", st["h1"]))
    if bookmarks:
        b_rows = [[b["event_id"], b.get("label") or "-", b["created_utc"]] for b in bookmarks]
        story.append(_wrapped_table(
            ["Event ID", "Label", "Recorded (UTC)"],
            b_rows, [40 * mm, 96 * mm, 42 * mm], st, mono_cols=(0, 2),
        ))
    else:
        story.append(Paragraph("No events were bookmarked during this examination.", st["body"]))
    story.append(Spacer(1, 3 * mm))
    if notes:
        n_rows = [
            [n["created_utc"], n["author"], n.get("event_id") or n.get("evidence_id") or "Case", n["body"]]
            for n in notes
        ]
        story.append(_wrapped_table(
            ["Time (UTC)", "Author", "Scope", "Observation"],
            n_rows, [34 * mm, 26 * mm, 28 * mm, 90 * mm], st, mono_cols=(0, 2),
        ))
    else:
        story.append(Paragraph("No investigator notes have been recorded.", st["body"]))

    # --- 9. Chain of Custody (Simulated Educational Log) ---
    story.append(Paragraph("9. Chain of Custody Log (Simulated Workflow)", st["h1"]))
    if custody:
        c_rows = [
            [c["ts_utc"], c["actor"], c["action"],
             (c.get("details") or "") + (f" [SHA-256: {c['sha256']}]" if c.get("sha256") else "")]
            for c in custody[-40:]
        ]
        story.append(_wrapped_table(
            ["Time (UTC)", "Actor", "Action", "Details & Integrity Hash"],
            c_rows, [32 * mm, 22 * mm, 36 * mm, 88 * mm], st, mono_cols=(0, 2),
        ))
    story.append(Paragraph(
        "Notice: This chain-of-custody log is stored in a local SQLite database for educational "
        "workflow demonstration and is not an independently certified or tamper-proof custody system.",
        st["muted"],
    ))

    # --- 10. Limitations & Conclusion ---
    story.append(Paragraph("10. Examination Limitations and Conclusion", st["h1"]))
    for lim in _build_limitations(origin, ref):
        story.append(Paragraph(f"&bull; {_esc(lim)}", st["body"]))

    ref_concl = (
        f"Verification included comparison against a supplied trusted reference manifest ({ref.get('source') or 'supplied'})."
        if ref.get("present")
        else "No independently preserved trusted reference manifest was supplied; verification reflects internal hash-chain consistency and original-to-working copy parity."
    )
    concl = (
        f"Examination of {ev['id']} ({origin['conclusion_label']}; {len(events)} parsed events across "
        f"{len(sessions)} session(s)) completed with overall integrity status: {ver['overall_label']}. "
        f"{ref_concl} "
        f"Analysis identified {del_stats['confirmed']} confirmed deletion(s), "
        f"{del_stats['cancelled_attempts']} cancelled deletion attempt(s), "
        f"{len(bookmarks)} bookmarked event(s), and {len(inds)} rule-based indicator(s)."
    )
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(f"<b>Conclusion:</b> {_esc(concl)}", st["body"]))

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return {"path": out_path, "filename": out_path.name, "sha256": sha256_file(out_path)}
