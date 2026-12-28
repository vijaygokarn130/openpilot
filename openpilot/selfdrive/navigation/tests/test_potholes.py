import math
import types
import unittest
from unittest.mock import MagicMock

import numpy as np

from openpilot.selfdrive.navigation.helpers import saved_place
from openpilot.selfdrive.navigation.voice_player import VoicePlayer
from openpilot.selfdrive.navigation.potholes import (MAX_MARKS, METERS_PER_DEGREE, PotholeWarner, add_mark, angle_between, valid_marks)

ORIGIN = (40.0, -100.0)  # an arbitrary test spot


def moved(east: float, north: float, origin=ORIGIN) -> tuple[float, float]:
  lat, lon = origin
  return lat + north / METERS_PER_DEGREE, lon + east / (METERS_PER_DEGREE * math.cos(math.radians(lat)))


def mark(east: float, north: float, bearing: float) -> dict:
  lat, lon = moved(east, north)
  return {'latitude': lat, 'longitude': lon, 'bearing': bearing, 'time': 1}


def drive(warner: PotholeWarner, bearing: float, speed: float, start: float, end: float, step: float = 2.0, east_offset: float = 0.0,
          t0: float = 0.0) -> list[float]:
  """Drive along `bearing` from `start` to `end` meters past ORIGIN; the distances where a warning was given."""
  heading = math.radians(bearing)
  warnings, now, distance = [], t0, start
  while distance <= end:
    east = distance * math.sin(heading) + east_offset * math.cos(heading)
    north = distance * math.cos(heading) - east_offset * math.sin(heading)
    if warner.update(*moved(east, north), bearing, speed, now):
      warnings.append(distance)
    distance += step
    now += step / speed
  return warnings


class TestPotholes(unittest.TestCase):
  def test_angle_between(self):
    self.assertEqual(angle_between(350, 10), 20)
    self.assertEqual(angle_between(90, 270), 180)

  def test_add_mark_merges_close_marks_and_caps(self):
    marks = add_mark([], *moved(0, 0), 0, 100)
    marks = add_mark(marks, *moved(5, 5), 10, 200)  # same pothole, tapped again
    self.assertEqual(len(marks), 1)
    self.assertEqual(marks[0]['time'], 200)
    marks = add_mark(marks, *moved(0, 100), 0, 300)
    self.assertEqual(len(marks), 2)
    for i in range(MAX_MARKS + 10):
      marks = add_mark(marks, *moved(0, 1000 + 50 * i), 0, 400 + i)
    self.assertEqual(len(marks), MAX_MARKS)
    self.assertEqual(marks[-1]['time'], 400 + MAX_MARKS + 9)

  def test_valid_marks(self):
    good = mark(0, 0, 0)
    self.assertEqual(valid_marks([good, {'latitude': 'x'}, 3, None]), [good])
    self.assertEqual(valid_marks(None), [])
    self.assertEqual(valid_marks({'latitude': 1}), [])

  def test_warns_once_ahead_at_speed(self):
    warner = PotholeWarner()
    warner.set_marks([mark(0, 0, 0)])  # marked driving north
    warnings = drive(warner, 0, 20.0, -400, 50)  # about 45 mph north
    self.assertEqual(len(warnings), 1)
    self.assertTrue(-150 <= warnings[0] <= -130, warnings)  # about 7 s ahead

  def test_warning_distance_is_bounded(self):
    slow, fast = PotholeWarner(), PotholeWarner()
    slow.set_marks([mark(0, 0, 0)])
    fast.set_marks([mark(0, 0, 0)])
    self.assertGreaterEqual(drive(slow, 0, 5.0, -300, 50)[0], -42)    # at least 40 m warning when slow
    self.assertGreaterEqual(drive(fast, 0, 60.0, -400, 50)[0], -252)  # never more than 250 m

  def test_ignores_other_direction_parallel_road_and_slow(self):
    for bearing, speed, east_offset in ((180, 20.0, 0.0), (0, 20.0, 40.0), (0, 2.0, 0.0)):
      warner = PotholeWarner()
      warner.set_marks([mark(0, 0, 0)])
      # distances are along the heading, so -400..50 always drives through (or past) the mark
      self.assertEqual(drive(warner, bearing, speed, -400, 50, east_offset=east_offset), [], (bearing, speed, east_offset))

  def test_rearms_after_leaving(self):
    warner = PotholeWarner()
    warner.set_marks([mark(0, 0, 0)])
    self.assertEqual(len(drive(warner, 0, 20.0, -400, 50)), 1)
    drive(warner, 0, 20.0, 60, 400)  # drive away
    self.assertEqual(len(drive(warner, 0, 20.0, -400, 50, t0=600)), 1)  # a later pass warns again

  def test_cluster_gives_one_warning(self):
    warner = PotholeWarner()
    warner.set_marks([mark(0, 0, 0), mark(0, 30, 0), mark(0, 60, 0)])
    self.assertEqual(len(drive(warner, 0, 20.0, -400, 100)), 1)


  def test_saved_place_rejects_bad_values(self):
    self.assertEqual(saved_place({'latitude': 40, 'longitude': -100.5}), {'latitude': 40.0, 'longitude': -100.5})
    for bad in (None, [], {'latitude': 40}, {'latitude': '40', 'longitude': -100}, {'latitude': True, 'longitude': 1},
                {'latitude': 91, 'longitude': 0}, {'lat': 1, 'lon': 2}):
      self.assertIsNone(saved_place(bad), bad)

  def test_voice_player_marks_and_clear(self):
    values = {'NavPotholes': None}
    params = MagicMock()
    params.get.side_effect = lambda key: values.get(key)
    params.get_bool.return_value = True
    player = VoicePlayer(params, 48000)
    self.assertEqual(player._read_marks(), [])  # first read: nothing to announce
    values['NavPotholes'] = [mark(0, 0, 0), {**mark(0, 100, 0), 'time': 'bad'}]
    self.assertEqual(player._read_marks(), ['pothole_marked'])
    self.assertEqual(player._read_marks(), [])
    player.say(['pothole_ahead'])
    self.assertGreater(np.abs(player.read(4800, 1.0)).max(), 0)
    player.clear()
    self.assertEqual(np.abs(player.read(4800, 1.0)).max(), 0)


  def test_traffic_voice_waits_for_the_chime(self):
    params = MagicMock()
    params.get.return_value = None
    player = VoicePlayer(params, 48000)

    def sm(alert: str, lead: bool):
      msgs = {'selfdriveState': types.SimpleNamespace(alertType=alert),
              'radarState': types.SimpleNamespace(leadOne=types.SimpleNamespace(present=lead))}
      return _Msgs(msgs)

    self.assertEqual(player._traffic(sm('', False), False), [])
    self.assertEqual(player._traffic(sm('e2eChime/permanent', False), True), [])  # chime still playing
    self.assertEqual(player._traffic(sm('e2eChime/permanent', False), False), ['green_light'])
    self.assertEqual(player._traffic(sm('e2eChime/permanent', False), False), [])  # once per chime
    player._traffic(sm('', True), False)
    self.assertEqual(player._traffic(sm('e2eChime/permanent', True), False), ['lead_departed'])
    self.assertEqual(player._traffic(sm('someOtherAlert/warning', True), False), [])


class _Msgs:
  def __init__(self, msgs):
    self.msgs, self.valid = msgs, dict.fromkeys(msgs, True)

  def __getitem__(self, key):
    return self.msgs[key]


if __name__ == '__main__':
  unittest.main()
