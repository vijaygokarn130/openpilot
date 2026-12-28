import time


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
