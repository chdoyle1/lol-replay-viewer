"""
Professional LoL Replay Viewer - Flask Backend
Serves replay data with smooth real-time updates
"""

from flask import Flask, render_template, jsonify, send_from_directory
import sqlite3
import json
from pathlib import Path

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # Disable caching for development

DB_PATH = Path(__file__).parent.parent / "lol_data.db"

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    """Serve the main replay viewer page"""
    return render_template('index.html')

@app.route('/api/games')
def get_games():
    """Get list of available games"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            riot_game_id,
            duration_seconds,
            frame_count
        FROM game_timelines
        ORDER BY riot_game_id DESC
    """)

    games = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return jsonify(games)

@app.route('/api/game/<int:game_id>/info')
def get_game_info(game_id):
    """Get game metadata and participant info"""
    conn = get_db()
    cursor = conn.cursor()

    # Get game info
    cursor.execute("""
        SELECT duration_seconds, frame_count
        FROM game_timelines
        WHERE riot_game_id = ?
    """, (game_id,))

    game_info = dict(cursor.fetchone() or {})

    # Get all participants (1-10)
    participants = []
    for i in range(1, 11):
        team = "Blue" if i <= 5 else "Red"
        role = ["Top", "Jungle", "Mid", "ADC", "Support"][(i - 1) % 5]
        participants.append({
            'participant_id': i,
            'team': team,
            'role': role,
            'champion_name': f'Champion {i}'
        })

    conn.close()

    return jsonify({
        'game': game_info,
        'participants': participants
    })

@app.route('/api/game/<int:game_id>/timeline')
def get_timeline(game_id):
    """Get full timeline data for a game"""
    conn = get_db()
    cursor = conn.cursor()

    # Get all position frames
    cursor.execute("""
        SELECT
            timestamp,
            participant_id,
            position_x,
            position_y,
            level,
            total_gold,
            current_gold,
            xp,
            minions_killed,
            jungle_minions_killed,
            health,
            health_max
        FROM timeline_frames
        WHERE riot_game_id = ?
        ORDER BY timestamp, participant_id
    """, (game_id,))

    frames = {}
    for row in cursor.fetchall():
        timestamp = row['timestamp']
        if timestamp not in frames:
            frames[timestamp] = []

        frames[timestamp].append({
            'participant_id': row['participant_id'],
            'position': {
                'x': row['position_x'],
                'y': row['position_y']
            },
            'stats': {
                'level': row['level'],
                'gold': row['total_gold'],
                'current_gold': row['current_gold'],
                'xp': row['xp'],
                'cs': (row['minions_killed'] or 0) + (row['jungle_minions_killed'] or 0),
                'health': row['health'],
                'health_max': row['health_max']
            }
        })

    # Get all events
    cursor.execute("""
        SELECT
            timestamp,
            event_type,
            killer_id,
            victim_id,
            position_x,
            position_y,
            event_data
        FROM timeline_events
        WHERE riot_game_id = ?
        ORDER BY timestamp
    """, (game_id,))

    events = []
    for row in cursor.fetchall():
        event = {
            'timestamp': row['timestamp'],
            'type': row['event_type'],
            'killer_id': row['killer_id'],
            'victim_id': row['victim_id'],
            'position': {
                'x': row['position_x'],
                'y': row['position_y']
            }
        }

        # Parse additional event data
        if row['event_data']:
            try:
                event['data'] = json.loads(row['event_data'])
            except:
                pass

        events.append(event)

    conn.close()

    return jsonify({
        'frames': frames,
        'events': events
    })

@app.route('/api/game/<int:game_id>/frame/<int:timestamp>')
def get_frame(game_id, timestamp):
    """Get data for a specific timestamp (for smooth seeking)"""
    conn = get_db()
    cursor = conn.cursor()

    # Find closest frame within 2 seconds
    cursor.execute("""
        SELECT
            timestamp,
            participant_id,
            position_x,
            position_y,
            level,
            total_gold,
            health,
            health_max
        FROM timeline_frames
        WHERE riot_game_id = ?
            AND timestamp >= ?
            AND timestamp <= ?
        ORDER BY timestamp, participant_id
    """, (game_id, timestamp - 2000, timestamp + 2000))

    positions = {}
    for row in cursor.fetchall():
        participant_id = row['participant_id']
        if participant_id not in positions:
            positions[participant_id] = {
                'participant_id': participant_id,
                'position': {'x': row['position_x'], 'y': row['position_y']},
                'level': row['level'],
                'gold': row['total_gold'],
                'health': row['health'],
                'health_max': row['health_max']
            }

    conn.close()

    return jsonify({
        'timestamp': timestamp,
        'positions': list(positions.values())
    })

if __name__ == '__main__':
    print("=" * 60)
    print("LoL Replay Viewer - Professional Edition")
    print("=" * 60)
    print("\nServer starting at: http://localhost:5555")
    print("Open your browser and navigate to the URL above")
    print("\nFeatures:")
    print("  - Smooth real-time champion movements")
    print("  - Kills, deaths, and objectives")
    print("  - Gold differential tracking")
    print("  - Vision control and wards")
    print("  - Professional UI with animations")
    print("\n" + "=" * 60 + "\n")

    app.run(debug=True, port=5555, host='0.0.0.0')
