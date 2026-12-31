import math
import time

HOME_RADIUS = 300  # meters: closer than this counts as already there


def latest_gps_source(sm) -> str | None:
  """The service with the freshest usable GPS fix, or None."""
  now = time.monotonic()
  sources = [s for s in ('gpsLocation', 'gpsLocationExternal')
             if sm.valid[s] and sm[s].hasFix and 0 <= now - sm.recv_time[s] < 2]
  return max(sources, key=lambda s: sm.logMonoTime[s]) if sources else None


# Mapbox lane indications -> cereal NavInstruction.Direction
LANE_DIRECTIONS = {'left': 'left', 'sharp left': 'left', 'slight left': 'slightLeft', 'straight': 'straight',
                   'slight right': 'slightRight', 'right': 'right', 'sharp right': 'right'}


def lane_guidance(banner) -> list[dict]:
  """The lanes a banner shows, left to right: their arrows, and whether each leads to the maneuver."""
  components = (banner.get('sub') or {}).get('components') or []
  lanes = []
  for component in components:
    if component.get('type') != 'lane':
      continue
    directions = [LANE_DIRECTIONS[d] for d in component.get('directions') or [] if d in LANE_DIRECTIONS]
    active = bool(component.get('active'))
    lanes.append({'directions': directions or ['none'], 'active': active,
                  'activeDirection': LANE_DIRECTIONS.get(component.get('active_direction') or '', 'none') if active else 'none'})
  return lanes


def route_exclusions(params) -> str | None:
  """The Mapbox `exclude` option from the avoid highways and avoid tolls settings."""
  excluded = [name for key, name in (('NavAvoidHighways', 'motorway'), ('NavAvoidTolls', 'toll')) if params.get_bool(key)]
  return ','.join(excluded) or None


def saved_place(value) -> dict | None:
  """A NavHome/NavWork value if it is {latitude, longitude} with numbers in range, else None."""
  if not isinstance(value, dict):
    return None
  lat, lon = value.get('latitude'), value.get('longitude')
  if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
    return None
  return {'latitude': float(lat), 'longitude': float(lon)}


def away_from(place: dict, latitude: float, longitude: float, radius: float = HOME_RADIUS) -> bool:
  """Whether a GPS fix is farther than `radius` meters from a saved place ({latitude, longitude})."""
  north = (latitude - place['latitude']) * 111319.49
  east = (longitude - place['longitude']) * 111319.49 * math.cos(math.radians(latitude))
  return math.hypot(north, east) > radius


MAX_PLACES = 8   # extra saved places kept in NavPlaces
MAX_RECENTS = 5  # recent destinations kept in NavRecents
NAME_LENGTH = 24


def named_places(value, limit: int = MAX_PLACES) -> list[dict]:
  """A NavPlaces/NavRecents value as a list of {name, latitude, longitude}; bad entries are skipped."""
  if not isinstance(value, list):
    return []
  places = []
  for item in value:
    place = saved_place(item)
    if place is None:
      continue
    name = item.get('name')
    place['name'] = name.strip()[:NAME_LENGTH] if isinstance(name, str) and name.strip() else 'Place'
    places.append(place)
  return places[:limit]


def same_place(a: dict, b: dict) -> bool:
  return not away_from(a, b['latitude'], b['longitude'], radius=100)


def add_recent(recents, latitude: float, longitude: float, name: str | None) -> list[dict]:
  """NavRecents with this destination first; an older entry for the same spot is dropped."""
  place = {'name': (name or '').strip()[:NAME_LENGTH], 'latitude': float(latitude), 'longitude': float(longitude)}
  older = named_places(recents, MAX_RECENTS)
  if not place['name']:  # keep the name an earlier route gave this spot
    place['name'] = next((p['name'] for p in older if same_place(p, place)), 'Recent')
  return [place] + [p for p in older if not same_place(p, place)][:MAX_RECENTS - 1]


def place_options(home, work, places, recents, limit: int) -> list[dict]:
  """Home, Work, the saved places, then recent destinations, without repeats, at most `limit`."""
  options: list[dict] = []
  for name, place in (('Home', saved_place(home)), ('Work', saved_place(work))):
    if place is not None:
      options.append({**place, 'name': name})
  for place in named_places(places) + named_places(recents, MAX_RECENTS):
    if not any(same_place(place, o) for o in options):
      options.append(place)
  return options[:limit]
