"""A small Tesla-style scene in the corner of the road view: your car, your lane and the car ahead at its distance.

Drawn from data sunnypilot already has: the driving model's lane lines and the lead from radarState (on this Civic,
the camera model's estimate). It's a picture of those numbers, not of the camera, so it never covers the real road.
Only the car directly ahead is known; other lanes stay empty.
"""
from dataclasses import dataclass

import numpy as np
import raylib_nb as rl

PANEL_W, PANEL_H = 128, 90  # device pixels, on the 536x240 comma four screen
MARGIN = 8
BALL_COLUMN = 44  # keep clear of the confidence ball on the right edge when it shows

# a virtual chase camera 6 m behind and 3 m above your car; distance ahead is compressed so 60 m fits
CAM_BACK, CAM_UP, FOCAL = 6.0, 3.0, 150.0
DEPTH_SCALE = 0.45
MAX_AHEAD = 70.0
CAR_WIDTH = 1.85
EGO_X = 1.0  # m: where your car's sprite sits
LEAD_MAX = 60.0
SPRITE = 'vvg/scene_car.qoi'

BG = rl.Color(14, 18, 24, 225)
LANE, EDGE = rl.Color(214, 222, 230, 255), rl.Color(140, 150, 160, 255)
EGO_TINT, LEAD_TINT = rl.Color(255, 255, 255, 255), rl.Color(200, 205, 212, 255)
TEXT = rl.Color(255, 255, 255, 235)


@dataclass
class Scene:
  lanes: list[tuple[np.ndarray, np.ndarray, float]]  # (x, y, alpha) per line, model frame: x ahead, y right (m)
  lead: tuple[float, float] | None  # (distance ahead, lateral y) in m, or None
  label: str = ''


def project(rect: rl.Rectangle, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
  """Screen points for model-frame points `x` ahead, `y` to the right, on the road."""
  depth = CAM_BACK + np.asarray(x, dtype=float) * DEPTH_SCALE
  u = rect.x + rect.width / 2 + FOCAL * np.asarray(y, dtype=float) / depth
  v = rect.y + 12 + FOCAL * CAM_UP / depth * (rect.height - 12) / (FOCAL * CAM_UP / CAM_BACK)
  return u, v


def width_at(rect: rl.Rectangle, x: float) -> float:
  """Screen width of a car at `x` ahead."""
  return FOCAL * CAR_WIDTH / (CAM_BACK + x * DEPTH_SCALE)


def scene_from(model, radar, metric: bool) -> Scene:
  """Build the scene from modelV2 and radarState (either may be None)."""
  lanes = []
  if model is not None and len(model.laneLines) == 4:
    probs = list(model.laneLineProbs) if len(model.laneLineProbs) == 4 else [1.0] * 4
    for i, line in enumerate(model.laneLines):
      x, y = np.asarray(line.x), np.asarray(line.y)
      keep = (x >= -1) & (x <= MAX_AHEAD)
      if keep.sum() >= 2:
        strength = 1.0 if i in (1, 2) else 0.45  # your lane's lines bright, the next lanes' dim
        lanes.append((x[keep], y[keep], strength * float(np.clip(probs[i], 0, 1))))
  if not lanes:  # no model yet: a straight 3.6 m lane
    x = np.array([0.0, MAX_AHEAD])
    lanes = [(x, np.full(2, -1.8), 0.6), (x, np.full(2, 1.8), 0.6)]
  lead, label = None, ''
  if radar is not None and radar.leadOne.present and 0 < radar.leadOne.dRel < LEAD_MAX:
    d = float(radar.leadOne.dRel)
    lead = (d, -float(radar.leadOne.yRel))
    label = f'{round(d)} m' if metric else f'{round(d * 3.28084 / 5) * 5} ft'
  return Scene(lanes, lead, label)


def draw_scene(rect: rl.Rectangle, scene: Scene, car: rl.Texture | None, draw_text=None) -> None:
  """Draw the panel into `rect`. `car` is the scene_car texture; `draw_text(text, x, y)` draws the distance."""
  rl.draw_rectangle_rounded(rect, 0.22, 10, BG)
  # clip lines to the panel (this draws after the road view's own scissor has ended)
  rl.begin_scissor_mode(int(rect.x + 2), int(rect.y + 2), int(rect.width - 4), int(rect.height - 4))
  for x, y, alpha in scene.lanes:
    if alpha < 0.05:
      continue
    u, v = project(rect, x, y)
    color = LANE if alpha > 0.5 else EDGE
    color = rl.Color(color.r, color.g, color.b, round(255 * min(alpha, 1.0)))
    for i in range(len(u) - 1):
      rl.draw_line_ex(rl.Vector2(float(u[i]), float(v[i])), rl.Vector2(float(u[i + 1]), float(v[i + 1])), 2.0, color)
  rl.end_scissor_mode()
  if car is not None:
    if scene.lead is not None:
      _draw_car(rect, car, *scene.lead, LEAD_TINT)
    _draw_car(rect, car, EGO_X, 0.0, EGO_TINT)
  if scene.label and draw_text is not None:
    draw_text(scene.label, rect.x + 9, rect.y + 6)


def _draw_car(rect: rl.Rectangle, car: rl.Texture, x: float, y: float, tint: rl.Color) -> None:
  w = width_at(rect, x) * 1.15  # the sprite includes a little shadow around the body
  h = w * car.height / car.width
  u, v = project(rect, np.array([x]), np.array([y]))
  # the sprite's rear wheels sit near its bottom; put them on the road at (u, v)
  dest = rl.Rectangle(float(u[0]) - w / 2, float(v[0]) - h * 0.92, w, h)
  rl.draw_texture_pro(car, rl.Rectangle(0, 0, car.width, car.height), dest, rl.Vector2(0, 0), 0.0, tint)


class SceneView:
  """The widget-side wrapper: where the panel goes and what feeds it. Rendering lives in draw_scene."""

  def __init__(self):
    self._car: rl.Texture | None = None
    self._enabled, self._enabled_read_at = True, -10.0

  def enabled(self, params) -> bool:
    """The SceneViewEnabled setting, re-read every couple of seconds."""
    now = rl.get_time()
    if now - self._enabled_read_at > 2.0:
      self._enabled, self._enabled_read_at = params.get_bool("SceneViewEnabled"), now
    return self._enabled

  def panel_rect(self, content: rl.Rectangle, ball_showing: bool) -> rl.Rectangle:
    right = content.x + content.width - (BALL_COLUMN if ball_showing else 0) - MARGIN
    return rl.Rectangle(right - PANEL_W, content.y + content.height - MARGIN - PANEL_H, PANEL_W, PANEL_H)

  def render(self, content: rl.Rectangle, ball_showing: bool, sm, metric: bool) -> None:
    from openpilot.system.ui.lib.application import FontWeight, gui_app
    if self._car is None:
      self._car = gui_app.texture(SPRITE, 128, 129)
    font = gui_app.font(FontWeight.SEMI_BOLD)

    def text(s, x, y):
      rl.draw_text_ex(font, s, rl.Vector2(x, y), 17, 0, TEXT)

    model = sm['modelV2'] if sm.valid['modelV2'] else None
    radar = sm['radarState'] if sm.valid['radarState'] else None
    draw_scene(self.panel_rect(content, ball_showing), scene_from(model, radar, metric), self._car, text)
