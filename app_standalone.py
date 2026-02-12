"""
Standalone Replay Viewer for Game 2850479
Reads directly from replay folder - NO DATABASE NEEDED
"""

from flask import Flask, render_template, jsonify, send_from_directory
import json
from pathlib import Path

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

REPLAY_DIR = Path(__file__).parent.parent / "replay"

# Cache data in memory
game_data = None

def load_game_data():
    """Load and parse game data from replay folder"""
    global game_data

    if game_data is not None:
        return game_data

    print("Loading game data from replay folder...")

    # Load end state for champion names
    end_state_file = REPLAY_DIR / "end_state_2850479_grid.json"
    with open(end_state_file, 'r', encoding='utf-8') as f:
        end_state = json.load(f)

    # Extract champion mapping
    players = {}
    teams = {}

    for team in end_state['seriesState']['teams']:
        teams[team['id']] = team['name']

    # Only load the FIRST game (game 1)
    first_game = end_state['seriesState']['games'][0]
    for team in first_game['teams']:
        team_id = team['id']
        team_name = teams.get(team_id, 'Unknown')
        side = team['side']

        for player in team['players']:
            player_id = str(player['id'])
            champion_name = player['character']['name']

            players[player_id] = {
                'player_id': player_id,
                'champion_name': champion_name,
                'team_name': team_name,
                'side': side.capitalize(),
                'champion_icon': f'https://ddragon.leagueoflegends.com/cdn/14.1.1/img/champion/{champion_name}.png'
            }

    # Build champion name to GRID player_id mapping for health data matching
    champion_to_player_id = {p['champion_name']: p['player_id'] for p in players.values()}

    # Load ALL data from Riot events file (position + stats)
    print("Loading position and stats from Riot events...")
    riot_events_file = REPLAY_DIR / "events_2850479_1_riot.jsonl"
    frames = {}
    riot_participant_to_player_id = {}  # Map Riot participantId to GRID player_id

    # Build reverse mapping: Riot champion name -> GRID player_id
    # Note: Riot uses different names for some champions
    champion_name_mapping = {
        'MonkeyKing': 'Wukong',
        'XinZhao': 'Xin Zhao'
    }

    with open(riot_events_file, 'r', encoding='utf-8') as f:
        for line_count, line in enumerate(f):
            if not line.strip():
                continue

            try:
                event = json.loads(line)

                # Look for events with participants
                if 'participants' not in event or 'gameTime' not in event:
                    continue

                game_time = event.get('gameTime', 0)
                if game_time <= 0:
                    continue

                timestamp = int(game_time)  # Already in milliseconds

                # Extract position and stats for each participant
                participants = event['participants']
                frame_players = []

                for p in participants:
                    champion_name = p.get('championName', '')
                    participant_id = p.get('participantID')  # Note: capital ID

                    # Map Riot champion names to GRID names
                    mapped_name = champion_name_mapping.get(champion_name, champion_name)

                    # Find corresponding GRID player_id
                    player_id = champion_to_player_id.get(mapped_name)

                    # Build Riot participantId -> GRID player_id mapping
                    if participant_id and player_id:
                        riot_participant_to_player_id[participant_id] = player_id

                    if player_id:
                        # Get position data
                        position = p.get('position', {})
                        if not position or 'x' not in position or 'z' not in position:
                            continue

                        # Build complete player frame with position + all stats
                        frame_players.append({
                            'player_id': player_id,
                            'position': {
                                'x': float(position.get('x', 0)),
                                'y': float(position.get('z', 0))  # Use z as y for 2D map
                            },
                            'health': p.get('health', 0),
                            'healthMax': p.get('healthMax', 1),
                            'alive': p.get('alive', True),
                            'level': p.get('level', 1),
                            'mana': p.get('primaryAbilityResource', 0),
                            'manaMax': p.get('primaryAbilityResourceMax', 100),
                            'currentGold': p.get('currentGold', 0),
                            'totalGold': p.get('totalGold', 0),
                            'items': p.get('items', []),
                            'xp': p.get('XP', 0),
                            'xpForNextLevel': p.get('XPForNextLevel', 100),
                            'ultimateCooldown': p.get('ultimateCooldownRemaining', 0),
                            'summonerSpell1Name': p.get('summonerSpell1Name', ''),
                            'summonerSpell1Cooldown': p.get('summonerSpell1CooldownRemaining', 0),
                            'summonerSpell2Name': p.get('summonerSpell2Name', ''),
                            'summonerSpell2Cooldown': p.get('summonerSpell2CooldownRemaining', 0)
                        })

                # Only add frame if we have data for at least 8 players
                if len(frame_players) >= 8:
                    frames[timestamp] = frame_players

                if line_count % 1000 == 0 and len(frame_players) > 0:
                    print(f"  Processed {line_count} events, {len(frames)} frames...")

            except Exception:
                continue

    print(f"Loaded {len(frames)} frames from Riot events (per-second data)")
    print(f"Found {len(players)} players")
    print(f"Built participantId mapping: {len(riot_participant_to_player_id)} players")

    # Load ward placement data from Riot details file
    print("Loading ward placement data...")
    wards = []
    riot_details_file = REPLAY_DIR / "end_state_details_riot_2850479_1.json"
    with open(riot_details_file, 'r', encoding='utf-8') as f:
        riot_details = json.load(f)

        # Track ward kills to match them to wards
        ward_kill_events = []

        # First pass: collect all ward kill events
        for frame in riot_details.get('frames', []):
            for event in frame.get('events', []):
                if event.get('type') == 'WARD_KILL':
                    killer_id = event.get('killerId')
                    timestamp = event.get('timestamp')

                    if killer_id and timestamp:
                        # Map killer to player and get their position at kill time
                        player_id = riot_participant_to_player_id.get(killer_id)
                        if player_id:
                            # Find position at kill time
                            kill_frame = frames.get(timestamp)
                            if not kill_frame:
                                # Try closest frame
                                closest_ts = min(frames.keys(), key=lambda t: abs(t - timestamp), default=None)
                                if closest_ts and abs(closest_ts - timestamp) <= 2000:
                                    kill_frame = frames.get(closest_ts)

                            if kill_frame:
                                killer_frame = next((p for p in kill_frame if p['player_id'] == player_id), None)
                                if killer_frame and 'position' in killer_frame:
                                    ward_kill_events.append({
                                        'killer_id': player_id,
                                        'timestamp': timestamp,
                                        'position': killer_frame['position']
                                    })

        # Second pass: load ward placements and find player positions
        for frame in riot_details.get('frames', []):
            for event in frame.get('events', []):
                if event.get('type') == 'WARD_PLACED':
                    creator_id = event.get('creatorId')
                    timestamp = event.get('timestamp')
                    ward_type = event.get('wardType', 'UNKNOWN')

                    if not creator_id or not timestamp:
                        continue

                    # Map Riot creatorId to our player_id
                    player_id = riot_participant_to_player_id.get(creator_id)
                    if not player_id:
                        continue

                    # Find player position at this timestamp
                    frame_data = frames.get(timestamp)
                    if not frame_data:
                        # Try to find closest frame (within 2 seconds)
                        closest_timestamp = min(frames.keys(), key=lambda t: abs(t - timestamp), default=None)
                        if closest_timestamp and abs(closest_timestamp - timestamp) <= 2000:
                            frame_data = frames.get(closest_timestamp)

                    if frame_data:
                        # Find the player in this frame
                        player_frame = next((p for p in frame_data if p['player_id'] == player_id), None)
                        if player_frame and 'position' in player_frame:
                            position = player_frame['position']

                            # Determine ward lifetime (in milliseconds)
                            # YELLOW_TRINKET: 90 seconds
                            # CONTROL_WARD: Until end of game (or destroyed)
                            # BLUE_TRINKET: Until end of game (or destroyed)
                            if ward_type == 'YELLOW_TRINKET':
                                lifetime = 90000  # 90 seconds
                            else:
                                lifetime = 999999000  # Essentially permanent

                            wards.append({
                                'player_id': player_id,
                                'position': position,
                                'timestamp': timestamp,
                                'expires_at': timestamp + lifetime,
                                'ward_type': ward_type
                            })

    print(f"Found {len(wards)} ward placements with positions")
    print(f"Found {len(ward_kill_events)} ward kill events")

    # Match ward kills to wards and update expiration times
    wards_cleared = 0
    killed_ward_ids = set()  # Track which wards have been killed to avoid double-matching

    for kill in ward_kill_events:
        # Find the nearest ward that:
        # 1. Was placed before this kill
        # 2. Hasn't already been killed
        # 3. Is still active (not naturally expired)
        # 4. Is close in position (within 200 units - player attack range)

        best_ward = None
        best_ward_id = None
        best_distance = float('inf')

        for idx, ward in enumerate(wards):
            ward_id = id(ward)  # Use object ID as unique identifier

            # Skip if already matched to a kill
            if ward_id in killed_ward_ids:
                continue

            # Ward must be placed before kill
            if ward['timestamp'] >= kill['timestamp']:
                continue

            # Ward must still be naturally active (not expired yet at kill time)
            # For yellow trinkets this is 90s, for control wards it's very long
            natural_expiry = ward['timestamp'] + (90000 if ward['ward_type'] == 'YELLOW_TRINKET' else 999999000)
            if natural_expiry <= kill['timestamp']:
                continue

            # Calculate distance between ward position and kill position
            dx = ward['position']['x'] - kill['position']['x']
            dy = ward['position']['y'] - kill['position']['y']
            distance = (dx**2 + dy**2) ** 0.5

            # Must be within attack range (200 units)
            if distance < 200 and distance < best_distance:
                best_ward = ward
                best_ward_id = ward_id
                best_distance = distance

        # Update the ward's expiration time to the kill time
        if best_ward:
            best_ward['expires_at'] = kill['timestamp']
            killed_ward_ids.add(best_ward_id)
            wards_cleared += 1

    print(f"Matched {wards_cleared} ward kills to wards (within 200 units)")

    # Parse game events (kills, objectives) from GRID events file
    events = []
    print("Parsing game events...")
    grid_events_file = REPLAY_DIR / "events_2850479_grid.jsonl"
    with open(grid_events_file, 'r', encoding='utf-8') as f:
        for line_count, line in enumerate(f):
            if not line.strip():
                continue

            try:
                line_data = json.loads(line)
                line_events = line_data.get('events', [])

                for event in line_events:
                    series_state = event.get('seriesState')
                    if not series_state:
                        continue

                    games = series_state.get('games', [])
                    if not games:
                        continue

                    game_state = games[0]
                    clock = game_state.get('clock', {})
                    game_time = clock.get('currentSeconds', 0)

                    if game_time <= 0:
                        continue

                    # Check for event types
                    event_type = event.get('type', '')

                    # Parse champion kills
                    if event_type == 'player-killed-player':
                        actor = event.get('actor', {})
                        target = event.get('target', {})
                        events.append({
                            'timestamp': int(game_time * 1000),
                            'type': 'kill',
                            'description': f"{actor.get('name', 'Unknown')} killed {target.get('name', 'Unknown')}"
                        })

                    # Parse multikills
                    elif event_type == 'player-multikilled-player':
                        actor = event.get('actor', {})
                        events.append({
                            'timestamp': int(game_time * 1000),
                            'type': 'kill',
                            'description': f"{actor.get('name', 'Unknown')} multikill!"
                        })

                    # Parse objectives
                    elif event_type == 'player-completed-slayDragon':
                        events.append({
                            'timestamp': int(game_time * 1000),
                            'type': 'dragon',
                            'description': f"Dragon slain"
                        })

                    elif event_type == 'player-completed-slayBaron':
                        events.append({
                            'timestamp': int(game_time * 1000),
                            'type': 'baron',
                            'description': f"Baron slain"
                        })

                    elif event_type == 'player-destroyed-tower' or event_type == 'team-destroyed-tower':
                        events.append({
                            'timestamp': int(game_time * 1000),
                            'type': 'tower',
                            'description': f"Tower destroyed"
                        })

            except Exception:
                continue

    print(f"Found {len(events)} game events")

    game_data = {
        'players': list(players.values()),
        'frames': frames,
        'duration': max(frames.keys()) if frames else 0,
        'events': events,
        'wards': wards
    }

    return game_data

@app.route('/')
def index():
    return render_template('standalone.html')

@app.route('/api/game')
def get_game():
    """Get game metadata"""
    data = load_game_data()

    return jsonify({
        'duration_seconds': data['duration'] / 1000,
        'player_count': len(data['players'])
    })

@app.route('/api/players')
def get_players():
    """Get all players with champion info"""
    data = load_game_data()
    return jsonify(data['players'])

@app.route('/api/timeline')
def get_timeline():
    """Get all position frames"""
    data = load_game_data()

    # Convert frames dict to list for JSON
    frames_list = []
    for timestamp, players in sorted(data['frames'].items()):
        frames_list.append({
            'timestamp': int(timestamp),
            'players': players
        })

    return jsonify({
        'frames': frames_list,
        'frame_count': len(frames_list)
    })

@app.route('/api/events')
def get_events():
    """Get game events for timeline"""
    data = load_game_data()
    return jsonify({
        'events': data['events']
    })

@app.route('/api/wards')
def get_wards():
    """Get all ward placements"""
    data = load_game_data()
    return jsonify({
        'wards': data['wards'],
        'ward_count': len(data['wards'])
    })

if __name__ == '__main__':
    print("=" * 60)
    print("Standalone Replay Viewer - Game 2850479")
    print("=" * 60)
    print("\nReading from: replay folder")
    print("Server starting at: http://localhost:5557")
    print("\n" + "=" * 60 + "\n")

    # Preload data on startup
    load_game_data()

    app.run(debug=True, port=5557, host='0.0.0.0')
