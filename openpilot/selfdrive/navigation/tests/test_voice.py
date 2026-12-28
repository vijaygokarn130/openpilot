import os
import unittest
from unittest.mock import MagicMock

from openpilot.selfdrive.navigation.helpers import away_from, lane_guidance, route_exclusions
from openpilot.selfdrive.navigation.voice import CLIPS, NavVoice, SPEED_LIMIT_SETTLE_FRAMES, action_clip, distance_clip, lane_clip, speed_limit_clip
from openpilot.selfdrive.navigation.voice_player import CLIP_DIR

MPH = 0.44704  # m/s


class TestVoice(unittest.TestCase):
  def test_every_clip_is_recorded(self):
    missing = [name for name in CLIPS if not os.path.isfile(os.path.join(CLIP_DIR, f'{name}.pcm'))]
    self.assertEqual(missing, [], 'run tools/nav_voice/generate_clips.py')

  def test_actions(self):
    cases = {('turn', 'left'): 'turn_left', ('turn', 'slight right'): 'turn_slight_right', ('turn', 'sharp left'): 'turn_sharp_left',
             ('turn', 'uturn'): 'uturn', ('turn', 'straight'): None, ('new name', 'straight'): None, ('new name', 'slight left'): 'keep_left',
             ('fork', 'right'): 'keep_right', ('off ramp', 'right'): 'exit_right', ('on ramp', 'left'): 'ramp_left',
             ('merge', ''): 'merge', ('roundabout', 'left'): 'roundabout', ('arrive', ''): 'arrived', ('notification', 'left'): None}
    for (maneuver, modifier), clip in cases.items():
      self.assertEqual(action_clip(maneuver, modifier), clip, (maneuver, modifier))
      self.assertTrue(clip is None or clip in CLIPS)

  def test_distances_and_lanes(self):
    self.assertEqual(distance_clip(160, metric=False), 'in_500_ft')
    self.assertEqual(distance_clip(780, metric=False), 'in_half_mile')
    self.assertEqual(distance_clip(480, metric=True), 'in_500_m')
    self.assertEqual(lane_clip([True, True, False]), 'lane_left_plural')
    self.assertEqual(lane_clip([False, False, True]), 'lane_right')
    self.assertEqual(lane_clip([False, True, False]), 'lane_middle')
    for lanes in ([], [True, True], [False, False], [True, False, True]):
      self.assertIsNone(lane_clip(lanes))

  def test_guidance_timing(self):
    voice = NavVoice()
    say = lambda d, v=15.0: voice.guidance(True, 'turn', 'right', d, [False, True], v, metric=False)  # noqa: E731
    self.assertEqual(say(1000), [])                                       # 67 s out: quiet
    self.assertEqual(say(330), ['in_1000_ft', 'turn_right', 'lane_right'])  # 22 s out
    self.assertEqual(say(300), [])                                        # said once only
    self.assertEqual(say(70), ['turn_right'])                             # under 5 s
    self.assertEqual(say(20), [])
    self.assertEqual(voice.guidance(True, 'turn', 'left', 340, [], 15.0, False), ['in_1000_ft', 'turn_left'])  # next maneuver
    self.assertEqual(voice.guidance(False, 'turn', 'left', 340, [], 15.0, False), [])
    self.assertEqual(voice.guidance(True, 'arrive', '', 200, [], 15.0, False), [])                 # arrival: only at the end
    self.assertEqual(voice.guidance(True, 'arrive', '', 25, [], 15.0, False), ['arrived'])

  def test_speed_limit_settles_before_speaking(self):
    voice = NavVoice()
    for _ in range(SPEED_LIMIT_SETTLE_FRAMES - 1):
      self.assertEqual(voice.speed_limit(True, 45 * MPH, metric=False), [])
    self.assertEqual(voice.speed_limit(True, 45 * MPH, metric=False), ['speed_limit_45_mph'])
    self.assertEqual(voice.speed_limit(True, 45 * MPH, metric=False), [])  # unchanged: quiet
    flicker = [voice.speed_limit(True, 30 * MPH, metric=False) for _ in range(5)] + [voice.speed_limit(True, 45 * MPH, metric=False)]
    self.assertFalse(any(flicker))                                           # a brief change is ignored
    self.assertEqual(speed_limit_clip(100 / 3.6, metric=True), 'speed_limit_100_kph')
    self.assertIsNone(speed_limit_clip(200 * MPH, metric=False))


class TestRouteHelpers(unittest.TestCase):
  def test_lane_guidance(self):
    banner = {'sub': {'components': [
      {'type': 'lane', 'directions': ['left'], 'active': False},
      {'type': 'lane', 'directions': ['straight', 'slight right'], 'active': True, 'active_direction': 'slight right'},
      {'type': 'text', 'text': 'Exit 12'},
    ]}}
    self.assertEqual(lane_guidance(banner), [
      {'directions': ['left'], 'active': False, 'activeDirection': 'none'},
      {'directions': ['straight', 'slightRight'], 'active': True, 'activeDirection': 'slightRight'},
    ])
    self.assertEqual(lane_guidance({'primary': {'text': 'Main St'}}), [])

  def test_away_from_home(self):
    home = {'latitude': 33.0, 'longitude': -96.5}
    self.assertFalse(away_from(home, 33.001, -96.5))  # 111 m: still home
    self.assertTrue(away_from(home, 33.004, -96.5))   # 445 m
    self.assertTrue(away_from(home, 33.0, -96.504))   # 373 m east

  def test_route_exclusions(self):
    for highways, tolls, expected in [(True, True, 'motorway,toll'), (True, False, 'motorway'), (False, False, None)]:
      params = MagicMock()
      params.get_bool.side_effect = {'NavAvoidHighways': highways, 'NavAvoidTolls': tolls}.get
      self.assertEqual(route_exclusions(params), expected)


if __name__ == '__main__':
  unittest.main()
