"""Plays the spoken navigation and speed limit prompts through soundd's audio stream."""
import os
import threading

import numpy as np

from openpilot.common.basedir import BASEDIR
from openpilot.selfdrive.navigation.voice import CLIPS, NavVoice

CLIP_DIR = os.path.join(BASEDIR, "openpilot/selfdrive/assets/sounds/nav_voice")
CLIP_RATE = 16000  # clips are raw mono int16 PCM at 16 kHz (see tools/nav_voice/generate_clips.py)
GAP_SECONDS = 0.12
MIN_VOLUME = 0.5   # prompts stay audible even when the cabin is quiet
PARAMS_PERIOD = 50  # updates between param reads


def load_clip(path: str, sample_rate: int) -> np.ndarray:
  pcm = np.fromfile(path, dtype='<i2').astype(np.float32) / 32768
  times = np.arange(int(len(pcm) * sample_rate / CLIP_RATE)) * (CLIP_RATE / sample_rate)
  return np.interp(times, np.arange(len(pcm)), pcm).astype(np.float32)


class VoicePlayer:
  def __init__(self, params, sample_rate: int):
    self.params = params
    self.sample_rate = sample_rate
    self.voice = NavVoice()
    self.clips = {name: load_clip(os.path.join(CLIP_DIR, f'{name}.pcm'), sample_rate)
                  for name in CLIPS if os.path.isfile(os.path.join(CLIP_DIR, f'{name}.pcm'))}
    self._lock = threading.Lock()
    self._buffer = np.zeros(0, dtype=np.float32)
    self._position = 0
    self._frame = 0
    self.nav_enabled = self.limit_enabled = True
    self.metric = False

  def say(self, names: list[str]) -> None:
    gap = np.zeros(int(GAP_SECONDS * self.sample_rate), dtype=np.float32)
    parts = [part for name in names if name in self.clips for part in (self.clips[name], gap)]
    if not parts:
      return
    with self._lock:  # queue after whatever is still playing
      self._buffer = np.concatenate([self._buffer[self._position:], *parts])
      self._position = 0

  def read(self, frames: int, volume: float) -> np.ndarray:
    """The next `frames` samples to mix into the audio stream (called from the audio callback)."""
    out = np.zeros(frames, dtype=np.float32)
    with self._lock:
      chunk = self._buffer[self._position:self._position + frames]
      self._position += len(chunk)
    out[:len(chunk)] = chunk * max(volume, MIN_VOLUME)
    return out

  def update(self, sm, quiet: bool) -> None:
    """Call at soundd's loop rate with a SubMaster that has navInstruction, carState and longitudinalPlanSP."""
    if self._frame % PARAMS_PERIOD == 0:
      self.nav_enabled = self.params.get_bool("NavVoiceEnabled")
      self.limit_enabled = self.params.get_bool("SpeedLimitVoiceEnabled")
      self.metric = self.params.get_bool("IsMetric")
    self._frame += 1
    if quiet:
      return

    names = []
    if self.nav_enabled and sm.updated['navInstruction']:
      nav = sm['navInstruction']
      valid = sm.valid['navInstruction'] and sm.alive['navInstruction']
      names += self.voice.guidance(valid, nav.maneuverType, nav.maneuverModifier, nav.maneuverDistance,
                                   [lane.active for lane in nav.lanes], sm['carState'].vEgo, self.metric)
    if self.limit_enabled and sm.updated['longitudinalPlanSP']:
      resolver = sm['longitudinalPlanSP'].speedLimit.resolver
      names += self.voice.speed_limit(resolver.speedLimitValid, resolver.speedLimit, self.metric)
    self.say(names)
