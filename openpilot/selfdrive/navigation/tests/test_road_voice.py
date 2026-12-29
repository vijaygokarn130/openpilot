import unittest

from openpilot.selfdrive.navigation.road_voice import RoadVoice

DT = 0.05


class TestRoadVoice(unittest.TestCase):
  def setUp(self):
    self.road = RoadVoice()
    self.now = 100.0

  def close(self, seconds, distance=15.0, relative=0.0, v_ego=20.0, lead=True, braking=False, busy=False):
    said = []
    for _ in range(round(seconds / DT)):
      self.now += DT
      said += self.road.car_close(lead, distance, relative, v_ego, braking, busy, self.now)
    return said

  def stop(self, seconds, end_speed=0.0, valid=True, lead=False, v_ego=15.0, braking=False, busy=False):
    said = []
    for _ in range(round(seconds / DT)):
      self.now += DT
      said += self.road.stop_ahead(valid, end_speed, lead, v_ego, braking, busy, self.now)
    return said

  def test_close_once_until_the_gap_opens(self):
    self.assertEqual(self.close(0.4), [])                      # a brief dip is noise
    self.assertEqual(self.close(30), ['car_close'])            # then once, not every cooldown
    self.assertEqual(self.close(1, distance=40), [])
    self.assertEqual(self.close(2), ['car_close'])

  def test_close_cooldown(self):
    self.assertEqual(self.close(1), ['car_close'])
    self.close(1, distance=40)
    self.assertEqual(self.close(3), [])

  def test_closing_fast(self):
    self.assertEqual(self.close(2, distance=30, relative=-10), ['car_close'])  # 1.5 s gap, 3 s to contact

  def test_close_stays_quiet(self):
    for case in ({'distance': 26}, {'distance': 26, 'relative': -1}, {'lead': False}, {'braking': True}, {'v_ego': 5.0, 'distance': 4}, {'busy': True}):
      self.assertEqual(self.close(3, **case), [], case)
    self.assertEqual(self.close(1), ['car_close'])  # nothing above used up the prompt

  def test_stop_once_per_stop(self):
    self.assertEqual(self.stop(0.4), [])
    self.assertEqual(self.stop(8), ['stop_ahead'])
    self.assertEqual(self.stop(1, end_speed=10), [])
    self.assertEqual(self.stop(3), [])               # a short flicker doesn't repeat it
    self.stop(3, end_speed=10)
    self.assertEqual(self.stop(2), ['stop_ahead'])

  def test_stop_stays_quiet(self):
    for case in ({'end_speed': 3}, {'lead': True}, {'braking': True}, {'v_ego': 3.0}, {'valid': False}, {'busy': True}):
      self.assertEqual(self.stop(3, **case), [], case)

  def approach(self, distance, v_ego=15.0, end_speed=0.0, a_ego=0.0, lead=False, braking=False, busy=False, valid=True, seconds=1.0):
    said = []
    for _ in range(round(seconds / DT)):
      self.now += DT
      self.road.stop_ahead(valid, end_speed, lead, v_ego, braking, True, self.now)
      said += self.road.too_fast(valid, end_speed, distance, lead, v_ego, a_ego, braking, busy, self.now)
    return said

  def test_too_fast_depends_on_speed_and_distance(self):
    self.assertEqual(self.approach(70), [])             # 34 mph, 70 m: 2.0 m/s^2, normal braking
    self.assertEqual(self.approach(50), ['too_fast'])   # 34 mph, 50 m: 3.2 m/s^2
    self.assertEqual(self.approach(30), [])             # once per stop
    self.approach(200, end_speed=15, seconds=3)
    self.assertEqual(self.approach(50, v_ego=10), [])   # 22 mph, 50 m: 1.25 m/s^2
    self.assertEqual(self.approach(100, v_ego=22), ['too_fast'])  # 49 mph, 100 m: 3.1 m/s^2

  def test_too_fast_stays_quiet(self):
    for case in ({'end_speed': 5}, {'lead': True}, {'braking': True}, {'a_ego': -2.0}, {'valid': False}, {'busy': True}, {'v_ego': 5.0, 'distance': 6}):
      self.assertEqual(self.approach(**({'distance': 40} | case)), [], case)

  def test_blinker(self):
    blink = self.road.blinker
    self.assertEqual(blink(True, False, False, False, 20.0, True), [])                      # busy: waits
    self.assertEqual(blink(True, False, False, False, 20.0, False), ['check_left'])
    self.assertEqual(blink(True, False, False, False, 20.0, False), [])
    self.assertEqual(blink(True, False, True, False, 20.0, False), ['blindspot_left'])      # a car arrives while signaling
    self.assertEqual(blink(True, False, True, False, 20.0, False), [])
    self.assertEqual(blink(False, False, True, False, 20.0, False), [])
    self.assertEqual(blink(False, True, True, True, 20.0, False), ['blindspot_right'])
    self.assertEqual(blink(True, True, True, True, 20.0, False), [])                        # hazard lights
    self.assertEqual(blink(True, False, False, False, 8.0, False), [])                      # slow: an ordinary turn


if __name__ == '__main__':
  unittest.main()
