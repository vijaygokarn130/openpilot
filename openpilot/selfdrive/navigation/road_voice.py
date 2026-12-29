"""Spoken road-watch prompts: car ahead close, cutting in, its speed, stop ahead, too fast to stop, and blind spot on the turn signal.

Pure decision logic, like voice.py. It only reads what sunnypilot already publishes and returns clips to say.
A missed prompt never means the road is clear, so nothing here ever says "clear".
"""
from collections import deque
from dataclasses import dataclass, field

from openpilot.selfdrive.navigation.voice import CLIPS, KPH_PER_MS, MPH_PER_MS

CLOSE_MIN_SPEED = 7.0      # m/s (16 mph); below this, small gaps are normal
CLOSE_GAP = 2.0            # s behind the car ahead; a cautious following distance
CLOSE_GAP_RESET = 2.5      # s; must open to this before the next prompt
CLOSE_COLLISION_TIME = 5.0  # s until contact at the current closing speed
CLOSE_CLOSING_SPEED = 2.0  # m/s; slower closing is just normal following
CLOSE_HOLD = 0.7           # s; the condition must last this long, since camera distances are noisy
CLOSE_COOLDOWN = 10.0      # s between prompts

CUT_IN_GAP = 2.0           # s behind the car that moved in
CUT_IN_JUMP = 8.0          # m; the car ahead is suddenly this much closer than closing speed explains
CUT_IN_LOOKBACK = 0.5      # s between the two distances compared
CUT_IN_HOLD = 0.3          # s
CUT_IN_MEMORY = 3.0        # s; a car lost for less than this and found at about the same place didn't cut in
CUT_IN_EXPIRES = 1.5       # s to say it before it is old news
LANE_CHANGE_TIME = 5.0     # s after our own turn signal: we moved, not them

LEAD_MIN_SPEED = 7.0       # m/s (16 mph), our own speed
LEAD_RANGE = 100.0         # m; beyond this the camera can't judge speed
LEAD_SETTLE = 1.5          # s to follow a car before trusting its speed
LEAD_SMOOTHING = 0.05      # weight of each new reading at 20 Hz, about 1 s
LEAD_CHANGE = 4.4          # m/s (10 mph) change before saying it again
LEAD_STOPPED = 1.5         # m/s
LEAD_COOLDOWN = 10.0       # s between prompts

STOP_MIN_SPEED = 6.0       # m/s (13 mph)
STOP_END_SPEED = 1.0       # m/s; the model expects to be this slow at the end of its 10 s plan
STOP_RESET_SPEED = 4.0     # m/s; it must expect to keep going again before the next prompt
STOP_HOLD = 0.6            # s
STOP_RESET_HOLD = 2.0      # s

BRAKE_DECEL = 2.5          # m/s^2; needing more than this to stop in time is firmer than normal braking
BRAKE_REACTION = 1.0       # s for the driver to react
BRAKE_SLOWING = -1.5       # m/s^2; the car is already slowing this hard (cruise control or engine braking)
BRAKE_HOLD = 0.3           # s

BLINKER_MIN_SPEED = 11.0   # m/s (25 mph); skips turns at intersections and parking lots


@dataclass
class Hold:
  """True once a condition has been true without a break for `seconds`."""
  seconds: float
  _since: float | None = None

  def update(self, condition: bool, now: float) -> bool:
    if not condition:
      self._since = None
      return False
    if self._since is None:
      self._since = now
    return now - self._since >= self.seconds


def lead_speed_clip(speed: float, metric: bool) -> str | None:
  """The clip for the car ahead's speed in m/s, rounded to 5 mph or 10 km/h."""
  if speed < LEAD_STOPPED:
    return 'car_stopped'
  value, step = (speed * KPH_PER_MS, 10) if metric else (speed * MPH_PER_MS, 5)
  clip = f'lead_speed_{max(step, int(round(value / step) * step))}'
  return clip if clip in CLIPS else None


@dataclass
class RoadVoice:
  """Each method is called every update. While `busy` (a prompt is playing) it stays silent and re-checks later, so nothing is said late."""
  _close: Hold = field(default_factory=lambda: Hold(CLOSE_HOLD))
  _close_armed: bool = True
  _close_time: float = float('-inf')
  _seen: deque = field(default_factory=deque)  # (time, distance) of the car ahead
  _cut_in: Hold = field(default_factory=lambda: Hold(CUT_IN_HOLD))
  _cut_in_time: float = float('-inf')
  _cut_in_pending: bool = False
  _signal_time: float = float('-inf')
  _lead_since: float | None = None
  _lead_seen: float = float('-inf')
  _lead_speed: float = 0.0
  _lead_said: float | None = None
  _lead_time: float = float('-inf')
  _stop: Hold = field(default_factory=lambda: Hold(STOP_HOLD))
  _go: Hold = field(default_factory=lambda: Hold(STOP_RESET_HOLD))
  _stop_armed: bool = True
  _brake: Hold = field(default_factory=lambda: Hold(BRAKE_HOLD))
  _brake_armed: bool = True
  _blinker: str | None = None
  _blinker_said: set = field(default_factory=set)

  def car_close(self, lead: bool, distance: float, relative_speed: float, v_ego: float, braking: bool, busy: bool, now: float) -> list[str]:
    gap = distance / max(v_ego, 0.1)
    closing = -relative_speed
    if not lead or gap > CLOSE_GAP_RESET:
      self._close_armed = True
    short_gap = gap < CLOSE_GAP
    closing_fast = closing > CLOSE_CLOSING_SPEED and distance / closing < CLOSE_COLLISION_TIME
    held = self._close.update(lead and not braking and v_ego > CLOSE_MIN_SPEED and (short_gap or closing_fast), now)
    if held and self._close_armed and not busy and now - self._close_time >= CLOSE_COOLDOWN:
      self._close_armed, self._close_time = False, now
      return ['car_close']
    return []

  def cut_in(self, lead: bool, distance: float, relative_speed: float, v_ego: float, signaling: bool, braking: bool, busy: bool,
             now: float) -> list[str]:
    """A car moved in close ahead of us. Replaces the "close" prompt for that car."""
    if signaling:
      self._signal_time = now
    while self._seen and now - self._seen[0][0] > CUT_IN_MEMORY:
      self._seen.popleft()
    jumped = False
    if lead:
      self._seen.append((now, distance))
      # with nothing seen before the last moment, the car came from nowhere
      then, before = next((seen for seen in reversed(self._seen) if now - seen[0] >= CUT_IN_LOOKBACK), (now, float('inf')))
      jumped = before - distance > CUT_IN_JUMP + max(-relative_speed, 0.0) * (now - then)
    close = lead and v_ego > CLOSE_MIN_SPEED and distance < CUT_IN_GAP * v_ego
    if self._cut_in.update(jumped and close and now - self._signal_time > LANE_CHANGE_TIME, now) and now - self._cut_in_time > CLOSE_COOLDOWN:
      self._cut_in_time, self._cut_in_pending = now, True
    if not close or braking or now - self._cut_in_time > CUT_IN_EXPIRES:
      self._cut_in_pending = False
    if self._cut_in_pending and not busy:
      self._cut_in_pending = False
      self._close_armed, self._close_time = False, now
      return ['cut_in']
    return []

  def lead_speed(self, lead: bool, distance: float, speed: float, v_ego: float, metric: bool, braking: bool, busy: bool, now: float) -> list[str]:
    """The car ahead's speed: when we start following it, and again when it changes by 10 mph."""
    if not lead or distance > LEAD_RANGE:
      if now - self._lead_seen > CUT_IN_MEMORY:
        self._lead_since = self._lead_said = None
      return []
    self._lead_seen = now
    if self._lead_since is None:
      self._lead_since, self._lead_speed = now, speed
    self._lead_speed += (speed - self._lead_speed) * LEAD_SMOOTHING
    changed = self._lead_said is None or abs(self._lead_speed - self._lead_said) >= LEAD_CHANGE
    if busy or braking or not changed or v_ego < LEAD_MIN_SPEED or now - self._lead_since < LEAD_SETTLE or now - self._lead_time < LEAD_COOLDOWN:
      return []
    clip = lead_speed_clip(self._lead_speed, metric)
    if clip is None:
      return []
    self._lead_said, self._lead_time = self._lead_speed, now
    return [clip]

  def stop_ahead(self, valid: bool, end_speed: float, lead: bool, v_ego: float, braking: bool, busy: bool, now: float) -> list[str]:
    """The driving model plans a stop with no car ahead: a red light, a stop sign or similar. It doesn't say which."""
    if self._go.update(valid and end_speed > STOP_RESET_SPEED, now):
      self._stop_armed = self._brake_armed = True
    held = self._stop.update(valid and end_speed < STOP_END_SPEED and not lead and not braking and v_ego > STOP_MIN_SPEED, now)
    if held and self._stop_armed and not busy:
      self._stop_armed = False
      return ['stop_ahead']
    return []

  def too_fast(self, valid: bool, end_speed: float, distance: float, lead: bool, v_ego: float, a_ego: float, braking: bool,
               busy: bool, now: float) -> list[str]:
    """Stopping where the model expects to stop, `distance` m ahead, now takes firm braking. Call after stop_ahead, which re-arms it.
    This can't know a light's color or how long it stays yellow, so it never says whether you can make it through."""
    needed = v_ego ** 2 / (2 * max(distance - v_ego * BRAKE_REACTION, 1.0))
    stopping = valid and end_speed < STOP_END_SPEED and not lead and v_ego > STOP_MIN_SPEED
    held = self._brake.update(stopping and not braking and a_ego > BRAKE_SLOWING and needed > BRAKE_DECEL, now)
    if held and self._brake_armed and not busy:
      self._brake_armed = self._stop_armed = False  # it already says there is a stop
      return ['too_fast']
    return []

  def blinker(self, left: bool, right: bool, left_blindspot: bool, right_blindspot: bool, v_ego: float, busy: bool) -> list[str]:
    """Once per signal: the car's own blind spot warning if sunnypilot can read it, else a reminder to look."""
    side = None if left == right else 'left' if left else 'right'  # both on: hazard lights
    if side != self._blinker:
      self._blinker, self._blinker_said = side, set()
    if side is None or busy or v_ego < BLINKER_MIN_SPEED:
      return []
    occupied = left_blindspot if side == 'left' else right_blindspot
    if occupied and 'car' not in self._blinker_said:
      self._blinker_said |= {'car', 'check'}
      return [f'blindspot_{side}']
    if 'check' not in self._blinker_said:
      self._blinker_said.add('check')
      return [f'check_{side}']
    return []
