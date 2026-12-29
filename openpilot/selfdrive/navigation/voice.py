"""Spoken prompts: turn-by-turn guidance, speed limit changes, pothole warnings, and the green light and car ahead chimes.

Pure decision logic. It picks which prerecorded clips to say and when; soundd plays them.
The clip texts below are the single source of truth for tools/nav_voice/generate_clips.py.
"""
from dataclasses import dataclass, field

FEET_PER_METER = 3.28084
METERS_PER_MILE = 1609.344
MPH_PER_MS = 2.23694
KPH_PER_MS = 3.6

EARLY_SECONDS = 25.0  # first prompt: about this long before the maneuver
NOW_SECONDS = 5.0     # second prompt: just before it
NOW_METERS = 30.0
MIN_SPEED = 5.0       # m/s floor, so time-to-maneuver stays sane when stopped
SPEED_LIMIT_SETTLE_FRAMES = 40  # a new limit must hold this many updates (2 s at 20 Hz) before it is spoken

IMPERIAL_DISTANCES = [  # (meters, clip)
  (150, 'in_500_ft'), (300, 'in_1000_ft'), (400, 'in_quarter_mile'), (800, 'in_half_mile'),
  (METERS_PER_MILE, 'in_1_mile'), (2 * METERS_PER_MILE, 'in_2_miles'),
]
METRIC_DISTANCES = [(100, 'in_100_m'), (200, 'in_200_m'), (300, 'in_300_m'), (500, 'in_500_m'), (1000, 'in_1_km'), (2000, 'in_2_km')]

CLIPS = {
  'in_500_ft': 'In 500 feet,', 'in_1000_ft': 'In 1000 feet,', 'in_quarter_mile': 'In a quarter mile,',
  'in_half_mile': 'In half a mile,', 'in_1_mile': 'In 1 mile,', 'in_2_miles': 'In 2 miles,',
  'in_100_m': 'In 100 meters,', 'in_200_m': 'In 200 meters,', 'in_300_m': 'In 300 meters,',
  'in_500_m': 'In 500 meters,', 'in_1_km': 'In 1 kilometer,', 'in_2_km': 'In 2 kilometers,',
  'turn_left': 'turn left.', 'turn_right': 'turn right.',
  'turn_slight_left': 'bear left.', 'turn_slight_right': 'bear right.',
  'turn_sharp_left': 'make a sharp left.', 'turn_sharp_right': 'make a sharp right.',
  'uturn': 'make a U-turn.', 'keep_left': 'keep left.', 'keep_right': 'keep right.',
  'merge_left': 'merge left.', 'merge_right': 'merge right.', 'merge': 'merge.',
  'ramp_left': 'take the ramp on the left.', 'ramp_right': 'take the ramp on the right.',
  'exit_left': 'take the exit on the left.', 'exit_right': 'take the exit on the right.',
  'roundabout': 'enter the roundabout.', 'arrived': 'You have arrived at your destination.',
  'lane_left': 'Use the left lane.', 'lane_left_plural': 'Use the left lanes.',
  'lane_right': 'Use the right lane.', 'lane_right_plural': 'Use the right lanes.',
  'lane_middle': 'Use the middle lane.', 'lane_middle_plural': 'Use the middle lanes.',
  'pothole_ahead': 'Pothole ahead.', 'pothole_marked': 'Pothole marked.',
  'green_light': 'Light is green.', 'lead_departed': 'Car ahead is moving.',
  'road_closed': 'Road closed ahead.', 'road_work': 'Road work ahead.', 'crash': 'Accident ahead.', 'road_hazard': 'Road hazard ahead.',
  'lane_closed': 'Lane closed ahead.', 'lanes_closed': 'Lanes closed ahead.',
  'left_lane_closed': 'Left lane closed ahead.', 'right_lane_closed': 'Right lane closed ahead.',
  'stop_sign': 'Stop sign ahead.', 'yield_sign': 'Yield sign ahead.', 'railroad_crossing': 'Railroad crossing ahead.',
  'cut_in': 'Careful. Car cut in close.', 'car_stopped': 'Car ahead is stopped.',
  **{f'lead_speed_{v}': f'Car ahead is going {v}.' for v in (*range(5, 90, 5), *range(90, 140, 10))},
  'car_close': 'Car ahead is close.', 'stop_ahead': 'Stop ahead.', 'too_fast': 'Too fast. Slow down to stop.',
  'blindspot_left': 'Car in your left blind spot.', 'blindspot_right': 'Car in your right blind spot.',
  'check_left': 'Check your left blind spot.', 'check_right': 'Check your right blind spot.',
  **{f'speed_limit_{v}_mph': f'Speed limit {v}.' for v in range(5, 90, 5)},
  **{f'speed_limit_{v}_kph': f'Speed limit {v}.' for v in range(10, 140, 10)},
}


def distance_clip(meters: float, metric: bool) -> str:
  """The spoken distance closest to `meters`."""
  table = METRIC_DISTANCES if metric else IMPERIAL_DISTANCES
  return min(table, key=lambda entry: abs(entry[0] - meters))[1]


def action_clip(maneuver_type: str, modifier: str) -> str | None:
  """The clip for a Mapbox maneuver type and modifier, or None if it needs no prompt."""
  side = 'left' if 'left' in modifier else 'right' if 'right' in modifier else ''
  if maneuver_type == 'arrive':
    return 'arrived'
  if maneuver_type in ('roundabout', 'rotary', 'roundabout turn'):
    return 'roundabout'
  if maneuver_type == 'fork':
    return f'keep_{side}' if side else None
  if maneuver_type == 'merge':
    return f'merge_{side}' if side else 'merge'
  if maneuver_type == 'on ramp':
    return f'ramp_{side}' if side else None
  if maneuver_type == 'off ramp':
    return f'exit_{side}' if side else None
  if maneuver_type in ('turn', 'end of road', 'new name', 'continue') or not maneuver_type:
    if modifier == 'uturn':
      return 'uturn'
    if not side:
      return None  # straight on: nothing to say
    if maneuver_type in ('new name', 'continue') and 'slight' in modifier:
      return f'keep_{side}'
    strength = 'slight_' if 'slight' in modifier else 'sharp_' if 'sharp' in modifier else ''
    return f'turn_{strength}{side}'
  return None


def lane_clip(active: list[bool]) -> str | None:
  """'Use the left lanes' and similar, when only some lanes are right for the maneuver."""
  if not active or all(active) or not any(active):
    return None
  first = active.index(True)
  last = len(active) - 1 - active[::-1].index(True)
  if not all(active[first:last + 1]):
    return None  # scattered lanes: no simple phrase
  count = last - first + 1
  where = 'left' if first == 0 else 'right' if last == len(active) - 1 else 'middle'
  return f'lane_{where}' + ('_plural' if count > 1 else '')


def speed_limit_clip(limit_ms: float, metric: bool) -> str | None:
  value, step, unit = (limit_ms * KPH_PER_MS, 10, 'kph') if metric else (limit_ms * MPH_PER_MS, 5, 'mph')
  clip = f'speed_limit_{int(round(value / step) * step)}_{unit}'
  return clip if clip in CLIPS else None


@dataclass
class NavVoice:
  """Turns navInstruction and speed limit updates into lists of clip names to say."""
  _maneuver: tuple = ()
  _said: set = field(default_factory=set)
  _last_distance: float = 0.0
  _spoken_limit: str | None = None
  _pending_limit: str | None = None
  _pending_frames: int = 0

  def guidance(self, valid: bool, maneuver_type: str, modifier: str, distance: float, lanes: list[bool],
               v_ego: float, metric: bool) -> list[str]:
    if not valid:
      self._maneuver, self._said = (), set()
      return []
    key = (maneuver_type, modifier)
    if key != self._maneuver or distance > self._last_distance + 50:  # a new maneuver, or a reroute
      self._maneuver, self._said = key, set()
    self._last_distance = distance

    action = action_clip(maneuver_type, modifier)
    if action is None:
      return []
    seconds = distance / max(v_ego, MIN_SPEED)
    if 'now' not in self._said and (seconds <= NOW_SECONDS or distance <= NOW_METERS):
      self._said |= {'early', 'now'}
      return [action]
    if 'early' not in self._said and seconds <= EARLY_SECONDS and action != 'arrived':
      self._said.add('early')
      lane = lane_clip(lanes)
      return [distance_clip(distance, metric), action] + ([lane] if lane else [])
    return []

  def speed_limit(self, valid: bool, limit_ms: float, metric: bool) -> list[str]:
    clip = speed_limit_clip(limit_ms, metric) if valid and limit_ms > 0 else None
    if clip != self._pending_limit:
      self._pending_limit, self._pending_frames = clip, 0
    self._pending_frames += 1
    if clip is not None and clip != self._spoken_limit and self._pending_frames >= SPEED_LIMIT_SETTLE_FRAMES:
      self._spoken_limit = clip
      return [clip]
    return []
