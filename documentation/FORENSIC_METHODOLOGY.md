# Forensic Methodology & Logical Acquisition (Phase C)

## 1. Scope & Accurate Terminology
VESTIGE is an **educational mobile interaction evidence simulator**, **controlled interaction capture prototype**, and **logical evidence acquisition and reconstruction platform**. It is **not** a commercial mobile extraction tool, physical smartphone memory acquisition system, certified legal custody ledger, or biometric identification system.

## 2. Hybrid Evidence Preservation & Logical Acquisition
Removable microSD storage was attempted and deferred in Phase C due to USB 5V rail voltage issues on the breadboard setup. Evidence preservation now uses a hybrid architecture:
1. **Device-Side Internal Flash (LittleFS)**: Primary append-oriented JSONL storage mounted strictly with `LittleFS.begin(false)` (never auto-formatted on failure). A 32 KB reserve stops normal logging cleanly before flash exhaustion without overwriting prior sessions.
2. **Laptop-Side Live Streaming (`evidence/live_streams/`)**: Secondary real-time copy validated for schema, SHA-256 hash, duplicates, and sequence gaps over CH343 USB serial (`VSP/1`).
3. **Formal USB Logical Acquisition**: Finalizing an active session (`END_SESSION`) and transferring `/evidence/Sxxxx.jsonl` via `VSP/1 GET` performs a **logical file acquisition** (not physical bit-for-bit flash imaging). Original bytes are verified against device-reported SHA-256, written read-only in `evidence/<case>/<ev>/original/`, and examined via a hash-verified working copy.
4. **Hybrid Reconciliation**: Compares device LittleFS file SHA-256, event counts, and sequence numbers against any laptop live-stream copy to detect missed frames (`MISSING_RECORDS_RECOVERABLE`) or confirm byte parity (`COMPLETE_MATCH`).

## 3. Integrity & Reconstruction Boundaries
- **Matching SHA-256**: Establishes byte identity between two copies, **not** user identity, authorship, or absolute authenticity. An unkeyed hash chain can be recomputed by an adversary with full write access unless checked against an independently preserved trusted reference manifest.
- **Deleted Activity**: Reconstructed strictly from retained interaction logs (`OBJECT_DELETE` and touch events) — **never** recovered from unallocated smartphone storage.
- **Chain of Custody**: Stored in local SQLite for educational workflow demonstration (including acquisition, working copies, bookmark/note creation/modification/deletion, lab actions, and PDF reports).
