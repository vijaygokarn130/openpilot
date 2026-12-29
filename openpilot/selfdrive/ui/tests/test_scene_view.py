import types
import unittest

import numpy as np
import raylib_nb as rl

from openpilot.selfdrive.ui.mici.onroad import scene_view as sv

RECT = rl.Rectangle(0, 0, sv.PANEL_W, sv.PANEL_H)


def ns(**kw):
  return types.SimpleNamespace(**kw)


def model(y0=(-5.4, -1.8, 1.8, 5.4), probs=(0.3, 0.9, 0.9, 0.3)):
  x = list(np.linspace(0, 100, 33))
  return ns(laneLines=[ns(x=x, y=[y] * len(x)) for y in y0], laneLineProbs=list(probs))


def radar(present=True, d=25.0, y=0.5):
  return ns(leadOne=ns(present=present, dRel=d, yRel=y))


class TestSceneView(unittest.TestCase):
  def test_projection(self):
    u, v = sv.project(RECT, np.array([0.0, 30.0, 70.0]), np.array([0.0, 0.0, 0.0]))
    self.assertTrue(np.allclose(u, RECT.width / 2))
    self.assertAlmostEqual(v[0], RECT.height)  # your position is at the panel's bottom edge
    self.assertTrue(v[0] > v[1] > v[2] > 0)    # farther is higher up
    left, _ = sv.project(RECT, np.array([0.0]), np.array([-1.8]))
    self.assertLess(left[0], RECT.width / 2)    # model y is to the right, so negative y draws left
    self.assertGreater(sv.width_at(RECT, 0), sv.width_at(RECT, 40))

  def test_scene_from_model_and_lead(self):
    scene = sv.scene_from(model(), radar(d=25.0, y=0.5), metric=False)
    self.assertEqual(len(scene.lanes), 4)
    self.assertEqual([round(a, 2) for _, _, a in scene.lanes], [0.14, 0.9, 0.9, 0.14])  # your lane bright
    self.assertEqual(scene.lead, (25.0, -0.5))  # radar yRel is to the left
    self.assertEqual(scene.label, '80 ft')
    self.assertEqual(sv.scene_from(model(), radar(d=25.0), metric=True).label, '25 m')

  def test_no_data(self):
    scene = sv.scene_from(None, None, metric=False)
    self.assertEqual(len(scene.lanes), 2)  # a straight default lane
    self.assertIsNone(scene.lead)
    self.assertEqual(scene.label, '')
    self.assertIsNone(sv.scene_from(model(), radar(present=False), False).lead)
    self.assertIsNone(sv.scene_from(model(), radar(d=90.0), False).lead)  # too far to draw
    self.assertEqual(len(sv.scene_from(ns(laneLines=[], laneLineProbs=[]), None, False).lanes), 2)


if __name__ == '__main__':
  unittest.main()
