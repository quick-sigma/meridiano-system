# MERIDIANO System

**Desktop studio for content production.** Built with **Python + PyQt6**, local **SQLite** persistence and a versioned filesystem with **local Git**. Designed by **Jaime Adolfo Crispi Torres** as a portfolio project.

[Español](README.md) · [Portfolio](https://pyramidbuilder-portfolio.pyramidbuilder1.workers.dev/?lang=en) · [Release v1.5.2](https://github.com/quick-sigma/meridiano-system/releases/tag/v1.5.2)

## What it is

MERIDIANO System is where the work of a content channel is **viewed, commented, corrected and remembered** without replacing an AI agent: everything written or annotated is stored on disk and exported to a **plain-text inbox** that OpenCode can read and execute locally.

It started with the MERIDIANO documentary channel and works for any content project.

## Main features

- **Content library:** videos, voice tracks, licensed music, papers, sources and scripts, each with a technical sheet, editable metadata and per-item comments.
- **Script editor with visual designs:** edit the script, select a fragment and attach visual designs with images or video; designs stay anchored to the fragment and are exported to the agent inbox.
- **Preview and audit:** video player with time-based annotations and zones drawn over the frame; **keyboard shortcuts and 0.5×–2× playback speed (v1.5.2)**: Space/K play-pause, ←/→ ±5 s, Shift+←/→ ±30 s, J/L ±10 s, M mute, +/− speed, 0 reset.
- **Marketing Scorecard (v1.5):** per-campaign `scorecard.json` built from real files (`CAMPANA.md`, `baseline_*.json`, `resultados/*.json`, reports) with weighted score, goal status, alerts, funnel, Shorts/TikTok pieces and traffic; editable manual overrides persist across rebuilds.
- **Scorecard export (v1.5.1):** **Export** button in the Scorecard tab for a **PNG of the panel**, a **PDF report** or **self-contained HTML** saved to `Marketing/INFORMES/` and versioned in local Git.
- **Local MCP + skills:** Streamable local MCP layer with **56 tools** and resources for inbox, projects, assets, script designs, comments, campaigns, scorecards, versions, memory and reports; works over stdio without opening ports.
- **SQLite + local Git:** 13 SQLite tables in WAL mode; documents versioned and reversible with local snapshots.
- **Native C module:** waveform calculation ~180× faster.
- **Performance:** lazy tabs, deferred video player, background tasks, single-transaction sync and parallel `ffprobe`.

## Stack

Python 3.12 · PyQt6 · SQLite (WAL) · GitPython/local Git · MCP (stdio) · C native binding · pytest.

## Run and test

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m system_app      # or: python scripts/start_system.py
```

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q   # 50 tests
```

## Links

- **Portfolio:** https://pyramidbuilder-portfolio.pyramidbuilder1.workers.dev/?lang=en
- **Spanish documentation:** [README.md](README.md) · `docs/MCP.md` · `docs/MARKETING_SCORECARD.md` · `docs/MANUAL_DE_USO.md` · `docs/ARQUITECTURA.md` · `docs/RENDIMIENTO.md`
- **License:** MIT.

> Note: the desktop UI and most docs are currently in Spanish. English UI localization is pending; this English README covers the public project overview.
