# LoL Replay Viewer

A web-based League of Legends replay viewer that renders all 10 champions moving across Summoner's Rift in real-time, built with Flask and vanilla JavaScript Canvas API.

![Python](https://img.shields.io/badge/Python-3.8+-blue?logo=python)
![Flask](https://img.shields.io/badge/Backend-Flask-000000?logo=flask)
![JavaScript](https://img.shields.io/badge/Frontend-JavaScript-F7DF1E?logo=javascript)

## Features

- **Smooth 60fps playback** - Canvas-based rendering with `requestAnimationFrame`
- **Variable speed** - 0.5x to 10x playback speed
- **Timeline scrubbing** - Drag slider for instant seeking
- **Live stats** - Health bars, levels, gold, CS for all 10 players
- **Kill feed** - Real-time kill/death event display
- **Objective tracking** - Dragon, Baron, and tower events
- **Keyboard controls** - Space (play/pause), arrow keys (seek)
- **Professional dark theme UI**

## Architecture

Three backend variants for different data sources:

```
lol-replay-viewer/
├── app.py                 # Main viewer (reads from SQLite timeline_frames table)
├── app_v2.py              # Enhanced viewer with additional stat overlays
├── app_standalone.py      # Standalone viewer (reads directly from JSONL files)
├── templates/
│   ├── index.html         # Main viewer template
│   ├── index_v2.html      # V2 template with enhanced stats
│   └── standalone.html    # Standalone template (no database needed)
├── static/
│   ├── css/style.css      # Professional dark theme styling
│   ├── js/
│   │   ├── replay.js      # Core replay engine (animation, canvas, controls)
│   │   └── replay_v2.js   # V2 replay engine with enhanced features
│   └── images/
│       └── summoners_rift.png  # Map background image
└── README.md
```

## REST API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /api/games` | List all available games |
| `GET /api/game/<id>/info` | Game metadata and participant info |
| `GET /api/game/<id>/timeline` | Full timeline data (all frames + events) |
| `GET /api/game/<id>/frame/<ts>` | Single frame at specific timestamp |

## Setup

### Option 1: Database Mode (requires populated SQLite)

```bash
pip install flask

# Ensure lol_data.db exists in parent directory with timeline data
python app.py
# Opens at http://localhost:5555
```

### Option 2: Standalone Mode (reads JSONL directly)

```bash
pip install flask

# Place GRID events JSONL and end_state JSON in ../replay/
python app_standalone.py
# Opens at http://localhost:5557
```

## Data Sources

- **SQLite `timeline_frames`** - Minute-by-minute position data from Riot API timelines (60s intervals)
- **GRID `events_*_grid.jsonl`** - Per-second position snapshots from GRID event streams (~1900 frames per game)

## Controls

| Key | Action |
|-----|--------|
| `Space` | Play / Pause |
| `Left Arrow` | Seek back 5 seconds |
| `Right Arrow` | Seek forward 5 seconds |
| Slider drag | Instant seek to any timestamp |

## Sample Game

The viewer was developed against Game 2850479 (KT Rolster vs T1):
- 10 champions: Rumble, Ryze, Wukong, Ashe, Braum vs Xin Zhao, Varus, Taliyah, Ambessa, Poppy
- ~58 minute game duration
- ~1900 position snapshots

## License

MIT
