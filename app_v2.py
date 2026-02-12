"""
Enhanced LoL Replay Viewer V2 - Using GRID High-Frequency Data
~1 second position updates for ultra-smooth playback
"""

from flask import Flask, render_template, jsonify, send_from_directory
import sqlite3
import json
from pathlib import Path

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

DB_PATH = Path(__file__).parent.parent / "lol_data.db"

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    return render_template('index_v2.html')

@app.route('/api/games')
def get_games():
    """Get GRID games with high-frequency position data"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            pp.game_id,
            COUNT(DISTINCT pp.player_id) as player_count,
            COUNT(*) as position_samples,
            MAX(pp.game_time_seconds) as duration_seconds
        FROM player_positions pp
        WHERE pp.game_id LIKE 'grid_%'
        GROUP BY pp.game_id
        HAVING player_count = 10
        ORDER BY duration_seconds DESC
    """)

    games = []
    for row in cursor.fetchall():
        games.append({
            'game_id': row['game_id'],
            'duration_seconds': row['duration_seconds'],
            'position_samples': row['position_samples'],
            'player_count': row['player_count']
        })

    conn.close()
    return jsonify(games)

@app.route('/api/game/<game_id>/info')
def get_game_info(game_id):
    """Get game metadata with champion names and team data"""
    conn = get_db()
    cursor = conn.cursor()

    # Get game duration
    cursor.execute("""
        SELECT MAX(game_time_seconds) as duration
        FROM player_positions
        WHERE game_id = ?
    """, (game_id,))

    duration = cursor.fetchone()['duration'] or 0

    # Need to map GRID game_id to actual game_id for champion_mapping lookup
    # GRID IDs are like "grid_2850475", but champion_mapping uses UUIDs
    # Try to find the game by looking at available champion mappings
    cursor.execute("""
        SELECT DISTINCT game_id FROM champion_mapping
    """)

    mapping_game_ids = [row['game_id'] for row in cursor.fetchall()]
    actual_game_id = mapping_game_ids[0] if mapping_game_ids else None

    # Get unique players
    cursor.execute("""
        SELECT DISTINCT player_id
        FROM player_positions
        WHERE game_id = ?
        ORDER BY player_id
    """, (game_id,))

    players = []
    for row in cursor.fetchall():
        player_id = str(row['player_id'])

        # Try to get champion data from mapping table
        if actual_game_id:
            cursor.execute("""
                SELECT champion_name, champion_id, team_name, side, role
                FROM champion_mapping
                WHERE game_id = ? AND player_id = ?
            """, (actual_game_id, player_id))

            champ_row = cursor.fetchone()
            if champ_row:
                champion_name = champ_row['champion_name']
                team_name = champ_row['team_name']
                side = champ_row['side'].capitalize()
                role = champ_row['role'] or 'Unknown'
            else:
                champion_name = f'Player {player_id}'
                team_name = 'Unknown'
                side = 'Unknown'
                role = 'Unknown'
        else:
            champion_name = f'Player {player_id}'
            team_name = 'Unknown'
            side = 'Unknown'
            role = 'Unknown'

        players.append({
            'player_id': player_id,
            'team': team_name,
            'side': side,
            'role': role,
            'champion_name': champion_name,
            'champion_icon': f'https://ddragon.leagueoflegends.com/cdn/14.1.1/img/champion/{champion_name}.png'
        })

    conn.close()

    return jsonify({
        'game': {'duration_seconds': duration},
        'players': players
    })

@app.route('/api/game/<game_id>/timeline')
def get_timeline(game_id):
    """Get high-frequency GRID position timeline"""
    conn = get_db()
    cursor = conn.cursor()

    # Get all positions - GRID has ~1 second granularity
    cursor.execute("""
        SELECT
            game_time_seconds * 1000 as timestamp,
            player_id,
            position_x,
            position_y
        FROM player_positions
        WHERE game_id = ?
        ORDER BY game_time_seconds, player_id
    """, (game_id,))

    # Group by timestamp
    frames = {}
    for row in cursor.fetchall():
        ts = row['timestamp']
        if ts not in frames:
            frames[ts] = []

        frames[ts].append({
            'player_id': row['player_id'],
            'position': {
                'x': row['position_x'],
                'y': row['position_y']
            }
        })

    # Get stats snapshots if available
    cursor.execute("""
        SELECT
            game_time_seconds * 1000 as timestamp,
            player_id,
            level,
            gold_total,
            kills,
            deaths,
            assists
        FROM player_stats_snapshots
        WHERE game_id = ?
        ORDER BY game_time_seconds, player_id
    """, (game_id,))

    stats_by_time = {}
    for row in cursor.fetchall():
        ts = row['timestamp']
        if ts not in stats_by_time:
            stats_by_time[ts] = {}

        stats_by_time[ts][row['player_id']] = {
            'level': row['level'],
            'gold': row['gold_total'],
            'kills': row['kills'],
            'deaths': row['deaths'],
            'assists': row['assists']
        }

    # Merge stats into frames
    for ts, frame_stats in stats_by_time.items():
        if ts in frames:
            for champion in frames[ts]:
                player_id = champion['player_id']
                if player_id in frame_stats:
                    champion['stats'] = frame_stats[player_id]

    # Get events
    cursor.execute("""
        SELECT
            game_time_seconds * 1000 as timestamp,
            event_type,
            actor_player_id,
            target_player_id,
            event_data
        FROM game_events
        WHERE game_id = ?
        ORDER BY game_time_seconds
    """, (game_id,))

    events = []
    for row in cursor.fetchall():
        event = {
            'timestamp': row['timestamp'],
            'type': row['event_type'],
            'actor_player_id': row['actor_player_id'],
            'target_player_id': row['target_player_id']
        }

        if row['event_data']:
            try:
                event['data'] = json.loads(row['event_data'])
            except:
                pass

        events.append(event)

    conn.close()

    return jsonify({
        'frames': frames,
        'events': events,
        'frame_count': len(frames)
    })

@app.route('/api/champion/<champion_name>/icon')
def get_champion_icon(champion_name):
    """Get champion icon from Data Dragon"""
    # For now, return placeholder
    # TODO: Implement Data Dragon integration
    return jsonify({'icon_url': f'https://ddragon.leagueoflegends.com/cdn/14.1.1/img/champion/{champion_name}.png'})

if __name__ == '__main__':
    print("=" * 60)
    print("LoL Replay Viewer V2 - ENHANCED EDITION")
    print("=" * 60)
    print("\nServer starting at: http://localhost:5556")
    print("\nNEW FEATURES:")
    print("  - HIGH-FREQUENCY DATA: ~1 second position updates")
    print("  - Smoother champion movements")
    print("  - Better event tracking")
    print("  - GRID data integration")
    print("\n" + "=" * 60 + "\n")

    app.run(debug=True, port=5556, host='0.0.0.0')
