"""Pothole marks: GPS points you save with the onroad button, and the "Pothole ahead." warning when you near one again.

Pure logic, no messaging. The UI saves marks to the NavPotholes param; soundd warns through voice_player.
A mark is {"latitude", "longitude", "bearing", "time"}: where you were, which way you were driving, and when.
"""
import math

METERS_PER_DEGREE = 111319.49
MERGE_METERS = 20.0     # a new mark this close to an old one replaces it
MAX_MARKS = 500         # oldest marks are dropped past this
WARN_SECONDS = 7.0      # warn about this long before reaching the mark
WARN_MIN_METERS = 40.0
WARN_MAX_METERS = 250.0
MIN_AHEAD_METERS = 5.0  # closer than this it is too late to warn
LANE_METERS = 12.0      # how far beside your path a mark may be (same road, not a parallel one)
SAME_WAY_DEGREES = 60.0  # marks recorded driving the other way are for the other side of the road
MIN_SPEED = 4.0         # m/s: GPS heading is unreliable when crawling
REARM_METERS = 300.0    # a warned mark can warn again once you are this far from it
COOLDOWN_SECONDS = 5.0  # one warning covers a cluster of marks


def offset(latitude: float, longitude: float, mark: dict) -> tuple[float, float]:
  """(east, north) meters from the given point to a mark."""
  north = (mark['latitude'] - latitude) * METERS_PER_DEGREE
  east = (mark['longitude'] - longitude) * METERS_PER_DEGREE * math.cos(math.radians(latitude))
  return east, north


def angle_between(a: float, b: float) -> float:
  """Smallest angle between two compass headings, 0-180 degrees."""
  return abs((a - b + 180) % 360 - 180)


def add_mark(marks: list[dict], latitude: float, longitude: float, bearing: float, time: float) -> list[dict]:
  """The marks with a new one added: it replaces any mark within MERGE_METERS, and the list stays under MAX_MARKS."""
  kept = [m for m in marks if math.hypot(*offset(latitude, longitude, m)) > MERGE_METERS]
  kept.append({'latitude': round(latitude, 7), 'longitude': round(longitude, 7), 'bearing': round(bearing % 360, 1), 'time': round(time)})
  return kept[-MAX_MARKS:]


def valid_marks(value) -> list[dict]:
  """The well-formed marks in a NavPotholes param value (anything else is ignored)."""
  if not isinstance(value, list):
    return []
  keys = ('latitude', 'longitude', 'bearing')
  return [m for m in value if isinstance(m, dict) and all(isinstance(m.get(k), (int, float)) for k in keys)]


class PotholeWarner:
  """Decides when to say "Pothole ahead." Call update() with each GPS fix."""

  def __init__(self):
    self.marks: list[dict] = []
    self._warned: set[int] = set()  # indexes into marks
    self._last_warning = -math.inf

  def set_marks(self, marks: list[dict]) -> None:
    if marks != self.marks:
      self.marks = marks
      self._warned.clear()

  def update(self, latitude: float, longitude: float, bearing: float, speed: float, now: float) -> bool:
    """Whether to warn now. Each mark warns once per pass."""
    warn_distance = min(max(speed * WARN_SECONDS, WARN_MIN_METERS), WARN_MAX_METERS)
    heading = math.radians(bearing)
    due = False
    for i, mark in enumerate(self.marks):
      east, north = offset(latitude, longitude, mark)
      if i in self._warned:
        if math.hypot(east, north) > REARM_METERS:
          self._warned.discard(i)
        continue
      if speed < MIN_SPEED or angle_between(bearing, mark['bearing']) > SAME_WAY_DEGREES:
        continue
      ahead = east * math.sin(heading) + north * math.cos(heading)
      beside = abs(east * math.cos(heading) - north * math.sin(heading))
      if MIN_AHEAD_METERS < ahead <= warn_distance and beside <= LANE_METERS:
        self._warned.add(i)
        due = True
    if due and now - self._last_warning >= COOLDOWN_SECONDS:
      self._last_warning = now
      return True
    return False
