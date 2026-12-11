# VESTIGE Design System — Parchment & Burgundy

## Brand Identity
- **Name**: VESTIGE — *Mobile Interaction Forensics*
- **Tagline**: *Every interaction leaves a trace.*
- **Monogram**: `dashboard/static/icons/vestige.svg` — three layered archival traces forming the letter **V**.

## Colour Tokens (`dashboard/static/css/vestige.css`)
| Role | Token | Hex |
|---|---|---|
| Main background | `--bg-main` | `#F4F0E9` |
| Content surfaces | `--bg-surface` | `#FFFCF7` |
| Secondary panels | `--bg-panel` | `#EAE4DB` |
| Primary accent (burgundy) | `--accent` | `#783D49` |
| Primary text | `--text-primary` | `#30282A` |
| Borders and dividers | `--border` | `#DDD5CA` |
| Secondary text | `--text-secondary` | `#756B65` |
| Selected record background | `--selected-bg` | `#E6D3D6` |
| Top & bottom chrome (espresso) | `--bar-bg` | `#261D1F` |
| Verified status | `--status-verified` | `#426C51` |
| Warning status | `--status-warning` | `#A47936` |
| Integrity failure | `--status-failure` | `#B34242` |
| Information | `--status-info` | `#526E86` |

## Typography
- **UI**: `Inter`, locally hosted `Source Sans 3`, system sans-serif fallback (12–14px).
- **Technical / Monospace**: `IBM Plex Mono`, locally hosted `Source Code Pro`, `Consolas` (11–12px) for hashes, timestamps, IDs, coordinates, and raw JSON.
- **Wordmark & Report Cover**: Locally hosted `Source Serif 4`, `Georgia`.

## Layout Principles
- Evidence-first desktop shell inspired by Autopsy and Wireshark: connected 1px-bordered panels, 2–3px corner radii, 4/8/12/16/24px spacing scale, no oversized KPI card grids, no gradients, no emoji icons.
- Status badges always combine semantic colour, explicit icon glyph (`✓`, `✗`, `!`, `i`), and descriptive text.
