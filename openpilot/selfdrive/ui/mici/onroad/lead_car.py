"""A car icon on the road view for the vehicle ahead in your lane, as the comma's camera model sees it.

Shown when sunnypilot isn't controlling gas and brakes (stock ACC), where the lead bar isn't drawn.
The 2022+ Civic has no front radar and the model only tracks the car in your path, so other lanes get no icons.
"""
import numpy as np
import raylib_nb as rl

CAR_WIDTH = 1.8   # m
CAR_HEIGHT = 1.4  # m
MIN_DISTANCE = 2.0  # m

BODY, CABIN, GLASS = rl.Color(235, 240, 244, 255), rl.Color(205, 214, 222, 255), rl.Color(26, 44, 56, 255)
TAIL, TIRE, SHADOW = rl.Color(232, 45, 45, 255), rl.Color(10, 12, 14, 255), rl.Color(0, 0, 0, 255)


def lead_car_corners(d_rel: float, y: float, z_ground: float) -> np.ndarray:
  """The back of the car as four points in car space: bottom left, bottom right, top right, top left (z points down)."""
  half = CAR_WIDTH / 2
  return np.array([[d_rel, y - half, z_ground], [d_rel, y + half, z_ground],
                   [d_rel, y + half, z_ground - CAR_HEIGHT], [d_rel, y - half, z_ground - CAR_HEIGHT]], dtype=np.float32)


def _fade(color: rl.Color, alpha: float) -> rl.Color:
  return rl.Color(color.r, color.g, color.b, round(color.a * alpha))


def draw_lead_car(box: np.ndarray, alpha: float) -> None:
  """Draw the car's back view filling the projected screen box (four points from lead_car_corners)."""
  if alpha < 1e-2 or box.shape != (4, 2):
    return
  left, right = float(box[:, 0].min()), float(box[:, 0].max())
  bottom, top = float(box[:2, 1].mean()), float(box[2:, 1].mean())
  w, h = right - left, bottom - top
  if w < 2 or h < 2:
    return
  rl.draw_ellipse(int(left + w / 2), int(bottom), w * 0.58, max(h * 0.07, 1.0), _fade(SHADOW, 0.45 * alpha))
  if w < 14:  # far away: a simple block reads better than detail
    rl.draw_rectangle_rounded(rl.Rectangle(left, top + h * 0.2, w, h * 0.8), 0.4, 6, _fade(BODY, alpha))
    return

  tire_w, tire_h = w * 0.16, h * 0.18
  for x in (left + w * 0.06, right - w * 0.06 - tire_w):
    rl.draw_rectangle_rounded(rl.Rectangle(x, bottom - tire_h, tire_w, tire_h), 0.4, 6, _fade(TIRE, alpha))
  cabin = rl.Rectangle(left + w * 0.15, top, w * 0.70, h * 0.52)
  rl.draw_rectangle_rounded(cabin, 0.55, 8, _fade(CABIN, alpha))
  rl.draw_rectangle_rounded(rl.Rectangle(cabin.x + w * 0.06, top + h * 0.08, cabin.width - w * 0.12, h * 0.30), 0.5, 8, _fade(GLASS, alpha))
  body = rl.Rectangle(left, top + h * 0.40, w, h * 0.45)
  rl.draw_rectangle_rounded(body, 0.45, 8, _fade(BODY, alpha))
  light_w, light_h = w * 0.18, h * 0.10
  for x in (left + w * 0.05, right - w * 0.05 - light_w):
    rl.draw_rectangle_rounded(rl.Rectangle(x, body.y + h * 0.08, light_w, light_h), 0.6, 6, _fade(TAIL, alpha))
  rl.draw_rectangle_rounded(rl.Rectangle(left + w * 0.34, body.y + h * 0.24, w * 0.32, h * 0.09), 0.3, 4, _fade(GLASS, 0.6 * alpha))  # plate
