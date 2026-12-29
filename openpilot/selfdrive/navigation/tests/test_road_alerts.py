import unittest

import numpy as np

from openpilot.selfdrive.navigation.road_alerts import SIGNS, INCIDENTS, RoadAlerts, incident_clip
from openpilot.selfdrive.navigation.voice import CLIPS

METER = 1 / 111194.93  # degrees of latitude


def leg():
  """Two 1000 m steps due north with a point every 100 m, so leg index n is n * 100 m along."""
  paths = [np.array([(-96.5, 33 + m * METER) for m in range(start, start + 1001, 100)]) for start in (0, 1000)]
  steps = [{'intersections': [{'geometry_index': 0}, {'geometry_index': 5, 'stop_sign': True}]},
           {'intersections': [{'geometry_index': 18, 'railway_crossing': True, 'stop_sign': True}]}]
  incidents = [{'type': 'construction', 'lanes_blocked': ['right'], 'geometry_index_start': 12, 'geometry_index_end': 15},
               {'type': 'congestion', 'geometry_index_start': 2, 'geometry_index_end': 3}]
  return {'steps': steps, 'incidents': incidents}, paths


def drive(alerts, start=10, end=2000, speed=20):
  said = [(progress, alerts.next(progress, speed)) for progress in range(start, end, speed)]
  return [(progress, clip) for progress, clip in said if clip]


class TestRoadAlerts(unittest.TestCase):
  def test_incident_clips(self):
    cases = [({'closed': True, 'type': 'construction'}, 'road_closed'), ({'type': 'road_closure'}, 'road_closed'),
             ({'type': 'accident', 'lanes_blocked': ['LEFT']}, 'left_lane_closed'), ({'lanes_blocked': ['center']}, 'lane_closed'),
             ({'lanes_blocked': ['left', 'center']}, 'lanes_closed'), ({'type': 'construction', 'lanes_blocked': []}, 'road_work'),
             ({'type': 'accident'}, 'crash'), ({'type': 'weather'}, None), ({}, None)]
    for incident, clip in cases:
      self.assertEqual(incident_clip(incident), clip, incident)
    self.assertLessEqual({*SIGNS.values(), *INCIDENTS.values()}, set(CLIPS))

  def test_said_once_ahead_of_each_place(self):
    alerts = RoadAlerts()
    alerts.set_route(*leg())
    self.assertEqual(drive(alerts), [(350, 'stop_sign'), (810, 'right_lane_closed'), (1650, 'railroad_crossing')])
    alerts.set_route(*leg())                     # a reroute over the same road doesn't repeat them
    self.assertEqual(drive(alerts), [])
    alerts.clear()
    alerts.set_route(*leg())
    self.assertEqual(drive(alerts, start=1310), [(1310, 'right_lane_closed'), (1650, 'railroad_crossing')])  # starts inside the closure

  def test_stop_signs_a_block_apart(self):
    paths = [np.array([(-96.5, 33 + m * METER) for m in range(0, 1001, 100)])]
    alerts = RoadAlerts()
    alerts.set_route({'steps': [{'intersections': [{'geometry_index': i, 'stop_sign': True} for i in (3, 4, 5)]}]}, paths)
    self.assertEqual([clip for _, clip in drive(alerts, end=1000)], ['stop_sign'] * 3)  # 100 m apart: each one is said

  def test_malformed_data_is_ignored(self):
    _, paths = leg()
    alerts = RoadAlerts()
    for bad in ({}, {'incidents': None, 'steps': None}, {'incidents': [{'type': 'accident'}, {'type': 'accident', 'geometry_index_start': 999}]},
                {'steps': [{'intersections': [{'stop_sign': True}]}]}):
      alerts.set_route(bad, paths)
      self.assertEqual(alerts.alerts, [], bad)


if __name__ == '__main__':
  unittest.main()
