"""Spoken road-watch prompts: car ahead close, stop ahead, too fast to stop, and blind spot on the turn signal.

Pure decision logic, like voice.py. It only reads what sunnypilot already publishes and returns clips to say.
A missed prompt never means the road is clear, so nothing here ever says "clear".
"""
from dataclasses import dataclass, field

CLOSE_MIN_SPEED = 7.0      # m/s (16 mph); below this, small gaps are normal
CLOSE_GAP = 1.0            # s behind the car ahead
CLOSE_GAP_RESET = 1.5      # s; must open to this before the next prompt
CLOSE_COLLISION_TIME = 3.5  # s until contact at the current closing speed
CLOSE_CLOSING_SPEED = 2.0  # m/s; slower closing is just normal following
CLOSE_HOLD = 0.7           # s; the condition must last this long, since camera distances are noisy
CLOSE_COOLDOWN = 10.0      # s between prompts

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


@dataclass
class RoadVoice:
  """Each method is called every update. While `busy` (a prompt is playing) it stays silent and re-checks later, so nothing is said late."""
  _close: Hold = field(default_factory=lambda: Hold(CLOSE_HOLD))
  _close_armed: bool = True
  _close_time: float = float('-inf')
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
