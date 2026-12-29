import unittest

from openpilot.selfdrive.navigation.road_voice import RoadVoice, lead_speed_clip
from openpilot.selfdrive.navigation.voice import CLIPS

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
    self.assertEqual(self.close(1, distance=55), [])
    self.assertEqual(self.close(2), ['car_close'])

  def test_close_cooldown(self):
    self.assertEqual(self.close(1), ['car_close'])
    self.close(1, distance=55)
    self.assertEqual(self.close(3), [])

  def test_closing_fast(self):
    self.assertEqual(self.close(2, distance=45, relative=-10), ['car_close'])  # 2.25 s gap, 4.5 s to contact

  def test_close_stays_quiet(self):
    for case in ({'distance': 45}, {'distance': 45, 'relative': -1}, {'lead': False}, {'braking': True}, {'v_ego': 5.0, 'distance': 4}, {'busy': True}):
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

  def follow(self, seconds, distance=15.0, lead=True, relative=0.0, v_ego=20.0, signaling=False, braking=False, busy=False):
    said = []
    for _ in range(round(seconds / DT)):
      self.now += DT
      said += self.road.cut_in(lead, distance, relative, v_ego, signaling, braking, busy, self.now)
      distance += relative * DT
    return said

  def test_cut_in(self):
    self.assertEqual(self.follow(5, distance=60), [])                # normal following
    self.assertEqual(self.follow(5, distance=15), ['cut_in'])        # someone moves in, said once
    self.assertEqual(self.close(5), [])                              # and "close" doesn't repeat it
    self.follow(12, lead=False)
    self.assertEqual(self.follow(5, distance=15), ['cut_in'])        # out of an empty lane

  def test_cut_in_stays_quiet(self):
    self.follow(12, lead=False)
    self.assertEqual(self.follow(5, distance=50), [])                # moved in with plenty of room
    self.assertEqual(self.follow(4, distance=50, relative=-8), [])   # we are closing in on it
    self.follow(12, distance=15)
    self.follow(2, lead=False)
    self.assertEqual(self.follow(5, distance=15), [])                # detection flickered, same car
    for case in ({'signaling': True}, {'braking': True}, {'busy': True}, {'v_ego': 5.0, 'distance': 4}):
      self.follow(12, distance=60)
      self.assertEqual(self.follow(5, **case), [], case)

  def speed_of(self, seconds, speed, lead=True, distance=40.0, v_ego=20.0, metric=False, braking=False, busy=False):
    said = []
    for _ in range(round(seconds / DT)):
      self.now += DT
      said += self.road.lead_speed(lead, distance, speed, v_ego, metric, braking, busy, self.now)
    return said

  def test_lead_speed(self):
    self.assertEqual(self.speed_of(1, 20.1), [])                     # not trusted yet
    self.assertEqual(self.speed_of(20, 20.1), ['lead_speed_45'])
    self.assertEqual(self.speed_of(20, 18.0), [])                    # small changes aren't worth saying
    self.speed_of(1, 0, lead=False)
    self.assertEqual(self.speed_of(20, 20.1), [])                    # a flicker isn't a new car
    self.assertEqual(self.speed_of(20, 0), ['lead_speed_35', 'car_stopped'])
    self.speed_of(5, 0, lead=False)
    self.assertEqual(self.speed_of(20, 20.1, metric=True), ['lead_speed_70'])

  def test_lead_speed_stays_quiet(self):
    for case in ({'distance': 120}, {'braking': True}, {'busy': True}, {'v_ego': 5.0, 'distance': 10}, {'lead': False}):
      self.assertEqual(self.speed_of(5, 20, **case), [], case)
    self.assertLessEqual({lead_speed_clip(mph / 2.23694, False) for mph in range(1, 88)}, set(CLIPS))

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
