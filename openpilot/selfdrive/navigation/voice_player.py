"""Plays the spoken navigation, speed limit, pothole, traffic and road-watch prompts through soundd's audio stream."""
import os
import threading
import time

import numpy as np

from openpilot.common.basedir import BASEDIR
from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.potholes import PotholeWarner, valid_marks
from openpilot.selfdrive.navigation.road_voice import RoadVoice
from openpilot.selfdrive.navigation.voice import CLIPS, NavVoice

CLIP_DIR = os.path.join(BASEDIR, "openpilot/selfdrive/assets/sounds/nav_voice")
CLIP_RATE = 16000  # clips are raw mono int16 PCM at 16 kHz (see tools/nav_voice/generate_clips.py)
GAP_SECONDS = 0.12
MIN_VOLUME = 0.5   # prompts stay audible even when the cabin is quiet
LOUD_DRIVE = 2.0   # how hard speech is pushed into the limiter; the peak stays the same
PARAMS_PERIOD = 50  # updates between param reads
MARKS_PERIOD = 10   # updates between pothole mark reads, so "Pothole marked." follows a tap quickly
E2E_ALERT = 'e2eChime/'  # sunnypilot's green light / lead departure chime, as selfdriveState.alertType
E2E_MAX_DELAY = 4.0  # s: say it within this long after the chime, or not at all


def load_clip(path: str, sample_rate: int) -> np.ndarray:
  pcm = np.fromfile(path, dtype='<i2').astype(np.float32) / 32768
  times = np.arange(int(len(pcm) * sample_rate / CLIP_RATE)) * (CLIP_RATE / sample_rate)
  clip = np.interp(times, np.arange(len(pcm)), pcm)
  return (np.tanh(clip * LOUD_DRIVE) / np.tanh(LOUD_DRIVE)).astype(np.float32)  # louder speech without clipping


class VoicePlayer:
  def __init__(self, params, sample_rate: int):
    self.params = params
    self.sample_rate = sample_rate
    self.voice = NavVoice()
    self.road = RoadVoice()
    self.clips = {name: load_clip(os.path.join(CLIP_DIR, f'{name}.pcm'), sample_rate)
                  for name in CLIPS if os.path.isfile(os.path.join(CLIP_DIR, f'{name}.pcm'))}
    self._lock = threading.Lock()
    self._buffer = np.zeros(0, dtype=np.float32)
    self._position = 0
    self._frame = 0
    self.nav_enabled = self.limit_enabled = self.potholes_enabled = self.traffic_enabled = True
    self.road_enabled = self.blinker_enabled = self.signs_enabled = self.lead_speed_enabled = self.loud = True
    self._chime_active = False
    self._pending: tuple[str, float] | None = None  # (clip, when) waiting for the chime to finish
    self.metric = False
    self.potholes = PotholeWarner()
    self._newest_mark: float | None = None  # time of the newest saved mark; None until first read

  def say(self, names: list[str]) -> None:
    gap = np.zeros(int(GAP_SECONDS * self.sample_rate), dtype=np.float32)
    parts = [part for name in names if name in self.clips for part in (self.clips[name], gap)]
    if not parts:
      return
    with self._lock:  # queue after whatever is still playing
      self._buffer = np.concatenate([self._buffer[self._position:], *parts])
      self._position = 0

  def clear(self) -> None:
    """Drop whatever is queued or playing."""
    with self._lock:
      self._buffer = np.zeros(0, dtype=np.float32)
      self._position = 0

  def busy(self) -> bool:
    with self._lock:
      return self._position < len(self._buffer)

  def read(self, frames: int, volume: float) -> np.ndarray:
    """The next `frames` samples to mix into the audio stream (called from the audio callback)."""
    out = np.zeros(frames, dtype=np.float32)
    with self._lock:
      chunk = self._buffer[self._position:self._position + frames]
      self._position += len(chunk)
    out[:len(chunk)] = chunk * (1.0 if self.loud else max(volume, MIN_VOLUME))
    return out

  def _read_marks(self) -> list[str]:
    """Reload the pothole marks; ["pothole_marked"] if one was just added."""
    marks = valid_marks(self.params.get("NavPotholes"))
    self.potholes.set_marks(marks)
    newest = max((m['time'] for m in marks if isinstance(m.get('time'), (int, float))), default=0)
    added = self._newest_mark is not None and newest > self._newest_mark
    self._newest_mark = newest
    return ['pothole_marked'] if added else []

  def _traffic(self, sm, alert_sounding: bool) -> list[str]:
    """After sunnypilot's green light or lead departure chime: "Light is green." or "Car ahead is moving."

    Both share one chime, so the lead decides which: the green light alert only fires with no car ahead,
    the lead departure alert only with one. The words wait until the chime has finished playing.
    """
    now = time.monotonic()
    chime = sm['selfdriveState'].alertType.startswith(E2E_ALERT)
    if chime and not self._chime_active:
      lead = sm.valid['radarState'] and sm['radarState'].leadOne.present
      self._pending = ('lead_departed' if lead else 'green_light', now)
    self._chime_active = chime
    if self._pending is None or alert_sounding:
      return []
    clip, when = self._pending
    self._pending = None
    return [clip] if now - when <= E2E_MAX_DELAY else []

  def _road(self, sm, busy: bool, alert_sounding: bool) -> list[str]:
    """At most one road-watch prompt; none while anything else is playing, except the urgent ones, which interrupt other prompts."""
    now = time.monotonic()
    car = sm['carState']
    lead_ok = sm.valid['radarState'] and sm.alive['radarState']
    lead = sm['radarState'].leadOne
    names = []
    has_lead = lead_ok and lead.present
    if self.road_enabled:
      signaling = car.leftBlinker or car.rightBlinker
      urgent = self.road.cut_in(has_lead, lead.dRel, lead.vRel, car.vEgo, signaling, car.brakePressed, alert_sounding, now)
      names += self.road.car_close(has_lead, lead.dRel, lead.vRel, car.vEgo, car.brakePressed, busy, now)
      plan = sm['modelV2'].velocity.x
      model_ok = lead_ok and sm.valid['modelV2'] and sm.alive['modelV2'] and len(plan) > 0 and len(sm['modelV2'].position.x) > 0
      names += self.road.stop_ahead(model_ok, plan[-1] if model_ok else 0.0, lead.present, car.vEgo, car.brakePressed, busy or bool(names), now)
      urgent += self.road.too_fast(model_ok, plan[-1] if model_ok else 0.0, sm['modelV2'].position.x[-1] if model_ok else 0.0,
                                  lead.present, car.vEgo, car.aEgo, car.brakePressed, alert_sounding, now)
      if urgent:
        self.clear()
        return urgent[:1]
    if self.lead_speed_enabled:
      names += self.road.lead_speed(has_lead, lead.dRel, lead.vLead, car.vEgo, self.metric, car.brakePressed, busy or bool(names), now)
    if self.blinker_enabled:
      names += self.road.blinker(car.leftBlinker, car.rightBlinker, car.leftBlindspot, car.rightBlindspot, car.vEgo, busy or bool(names))
    return names

  def update(self, sm, quiet: bool, alert_sounding: bool = False) -> None:
    """Call at soundd's loop rate with a SubMaster that has navInstruction, carState, longitudinalPlanSP,
    gpsLocation, gpsLocationExternal, selfdriveState, radarState and modelV2."""
    if self._frame % PARAMS_PERIOD == 0:
      self.nav_enabled = self.params.get_bool("NavVoiceEnabled")
      self.limit_enabled = self.params.get_bool("SpeedLimitVoiceEnabled")
      self.potholes_enabled = self.params.get_bool("PotholeMarksEnabled")
      self.traffic_enabled = self.params.get_bool("TrafficVoiceEnabled")
      self.road_enabled = self.params.get_bool("RoadVoiceEnabled")
      self.blinker_enabled = self.params.get_bool("BlinkerVoiceEnabled")
      self.signs_enabled = self.params.get_bool("SignVoiceEnabled")
      self.lead_speed_enabled = self.params.get_bool("LeadSpeedVoiceEnabled")
      self.loud = self.params.get_bool("LoudVoiceEnabled")
      self.metric = self.params.get_bool("IsMetric")
    names = self._read_marks() if self.potholes_enabled and self._frame % MARKS_PERIOD == 0 else []
    self._frame += 1
    traffic = self._traffic(sm, alert_sounding)  # always tracked, so a chime during Quiet Mode isn't spoken later
    if quiet:
      return
    if self.traffic_enabled:
      names += traffic

    if self.nav_enabled and sm.updated['navInstruction']:
      nav = sm['navInstruction']
      valid = sm.valid['navInstruction'] and sm.alive['navInstruction']
      names += self.voice.guidance(valid, nav.maneuverType, nav.maneuverModifier, nav.maneuverDistance,
                                   [lane.active for lane in nav.lanes], sm['carState'].vEgo, self.metric)
    if self.signs_enabled and sm.updated['navInstruction'] and sm['navInstruction'].roadAlert:
      names.append(sm['navInstruction'].roadAlert)
    if self.limit_enabled and sm.updated['longitudinalPlanSP']:
      resolver = sm['longitudinalPlanSP'].speedLimit.resolver
      names += self.voice.speed_limit(resolver.speedLimitValid, resolver.speedLimit, self.metric)
    source = latest_gps_source(sm) if self.potholes_enabled else None
    if source is not None and sm.updated[source]:
      gps = sm[source]
      if self.potholes.update(gps.latitude, gps.longitude, gps.bearingDeg, gps.speed, time.monotonic()):
        names.append('pothole_ahead')
    self.say(names)
    self.say(self._road(sm, busy=alert_sounding or self.busy(), alert_sounding=alert_sounding))  # last, so it can't hold up the prompts above
