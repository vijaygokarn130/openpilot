"""A car icon on the road view for the vehicle ahead in your lane, as the comma's camera model sees it.

Shown with stock ACC and with sunnypilot controlling gas and brakes (then on top of sunnypilot's lead bar).
The 2022+ Civic has no front radar and the model only tracks the car in your path, so other lanes get no icons.
"""
import numpy as np
import raylib_nb as rl

from openpilot.selfdrive.ui.mici.onroad.nav_icons import fill_ellipse

CAR_WIDTH = 1.8   # m
CAR_HEIGHT = 1.4  # m
MIN_DISTANCE = 2.0  # m

SILVER, SILVER_DARK, SHINE = rl.Color(196, 201, 206, 255), rl.Color(150, 157, 164, 255), rl.Color(236, 240, 243, 255)
GLASS, TAIL, TIRE, SHADOW = rl.Color(24, 34, 44, 255), rl.Color(222, 30, 38, 255), rl.Color(10, 12, 14, 255), rl.Color(0, 0, 0, 255)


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
  fill_ellipse(left + w / 2, bottom, w * 0.58, max(h * 0.07, 1.0), _fade(SHADOW, 0.45 * alpha))
  if w < 14:  # far away: a simple block reads better than detail
    rl.draw_rectangle_rounded(rl.Rectangle(left, top + h * 0.25, w, h * 0.75), 0.4, 6, _fade(SILVER, alpha))
    return

  # a silver compact sedan from behind: low and wide, fastback roof, thin wraparound tail lights, no badge
  tire_w, tire_h = w * 0.15, h * 0.16
  for x in (left + w * 0.07, right - w * 0.07 - tire_w):
    rl.draw_rectangle_rounded(rl.Rectangle(x, bottom - tire_h, tire_w, tire_h), 0.4, 6, _fade(TIRE, alpha))
  cabin = rl.Rectangle(left + w * 0.17, top + h * 0.06, w * 0.66, h * 0.46)
  rl.draw_rectangle_rounded(cabin, 0.7, 10, _fade(SILVER_DARK, alpha))
  rl.draw_rectangle_rounded(rl.Rectangle(cabin.x + w * 0.05, cabin.y + h * 0.07, cabin.width - w * 0.10, h * 0.25), 0.6, 10, _fade(GLASS, alpha))
  body = rl.Rectangle(left, top + h * 0.42, w, h * 0.44)
  rl.draw_rectangle_rounded(body, 0.5, 10, _fade(SILVER, alpha))
  rl.draw_rectangle_rounded(rl.Rectangle(left + w * 0.04, body.y + h * 0.03, w * 0.92, max(h * 0.04, 1.0)), 1.0, 6, _fade(SHINE, 0.8 * alpha))  # trunk lip
  light_w, light_h = w * 0.30, max(h * 0.065, 1.5)
  for x, outer in ((left + w * 0.02, left + w * 0.02), (right - w * 0.02 - light_w, right - w * 0.02 - w * 0.05)):
    rl.draw_rectangle_rounded(rl.Rectangle(x, body.y + h * 0.10, light_w, light_h), 1.0, 6, _fade(TAIL, alpha))
    rl.draw_rectangle_rounded(rl.Rectangle(outer, body.y + h * 0.10, w * 0.05, h * 0.13), 0.8, 6, _fade(TAIL, alpha))  # wraps the corner
  rl.draw_rectangle_rounded(rl.Rectangle(left + w * 0.36, body.y + h * 0.24, w * 0.28, h * 0.09), 0.3, 4, _fade(SHINE, 0.9 * alpha))  # plate
  rl.draw_rectangle_rounded(rl.Rectangle(left + w * 0.10, bottom - h * 0.20, w * 0.80, h * 0.06), 0.8, 6, _fade(SILVER_DARK, alpha))  # bumper
