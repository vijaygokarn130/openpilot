"""The pothole button: tap it right after you hit one, and the spot is saved so you hear "Pothole ahead." next time."""
import raylib_nb as rl

from openpilot.selfdrive.navigation.helpers import latest_gps_source
from openpilot.selfdrive.navigation.potholes import add_mark, valid_marks
from openpilot.selfdrive.ui.mici.onroad.nav_icons import fill_ellipse
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignment
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import gui_label

RADIUS = 26
MARGIN = 12
BALL_COLUMN = 44     # room for the confidence ball on the right edge when it shows
FEEDBACK_SECONDS = 1.5
PARAM_SECONDS = 2.0  # how often the on/off setting is re-read

AMBER, ROAD, HOLE = rl.Color(255, 176, 32, 255), rl.Color(12, 20, 26, 200), rl.Color(28, 20, 12, 255)
GREEN, RED, WHITE = rl.Color(23, 134, 68, 255), rl.Color(201, 34, 49, 255), rl.Color(255, 255, 255, 255)


def draw_pothole(cx: float, cy: float, size: float, rim: rl.Color) -> None:
  """A road going away from you with a hole in it; `size` sets the scale (about the hole's width)."""
  for side in (-1, 1):  # road edges in perspective
    rl.draw_line_ex(rl.Vector2(cx + side * size * 0.35, cy - size * 1.05), rl.Vector2(cx + side * size * 1.25, cy + size * 0.95), 2.5, rim)
  blobs = ((-0.18, 0.25, 0.62, 0.32), (0.2, 0.18, 0.45, 0.28))  # two overlapping ellipses make an uneven hole
  for grow, color in ((2, rim), (0, HOLE)):
    for dx, dy, rx, ry in blobs:
      fill_ellipse(cx + dx * size, cy + dy * size, size * rx + grow, size * ry + grow, color)


class PotholeButton(Widget):
  def __init__(self):
    super().__init__()
    self._enabled = True
    self._enabled_read_at = -PARAM_SECONDS
    self._feedback: tuple[float, bool] | None = None  # (when, saved) after a tap
    self._center = rl.Vector2(0, 0)
    self._button = rl.Rectangle()
    self._hidden = False
    self._ball_showing = True
    self.set_visible(lambda: ui_state.started and self._enabled and not self._hidden)

  def place(self, hidden: bool, ball_showing: bool) -> None:
    """Call every frame before render: whether something else needs the space, and whether the confidence ball shows."""
    self._hidden, self._ball_showing = hidden, ball_showing

  @property
  def _hit_rect(self) -> rl.Rectangle:
    return self._button

  def owns_tap(self, x: float, y: float) -> bool:
    """Whether a tap at (x, y) was the button's, so the road view should ignore it."""
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(x, y), self._button)

  def _update_state(self):
    now = rl.get_time()
    if now - self._enabled_read_at > PARAM_SECONDS:
      self._enabled, self._enabled_read_at = ui_state.params.get_bool("PotholeMarksEnabled"), now

  def _layout(self):
    right = self._rect.x + self._rect.width - (BALL_COLUMN if self._ball_showing else 0)
    self._center = rl.Vector2(right - MARGIN - RADIUS, self._rect.y + MARGIN + RADIUS)
    self._button = rl.Rectangle(self._center.x - RADIUS - 6, self._center.y - RADIUS - 6, 2 * RADIUS + 12, 2 * RADIUS + 12)

  def _handle_mouse_release(self, mouse_pos):
    source = latest_gps_source(ui_state.sm)
    if source is not None:
      gps = ui_state.sm[source]
      marks = add_mark(valid_marks(ui_state.params.get("NavPotholes")), gps.latitude, gps.longitude, gps.bearingDeg,
                       gps.unixTimestampMillis / 1000)  # GPS time: also orders marks across reboots
      ui_state.params.put("NavPotholes", marks)
    self._feedback = (rl.get_time(), source is not None)

  def _render(self, _):
    feedback = self._feedback if self._feedback and rl.get_time() - self._feedback[0] < FEEDBACK_SECONDS else None
    fill = (GREEN if feedback[1] else RED) if feedback else ROAD
    rl.draw_circle_v(self._center, RADIUS, fill)
    rl.draw_ring(self._center, RADIUS - 2.5, RADIUS, 0, 360, 36, WHITE if feedback else AMBER)
    draw_pothole(self._center.x, self._center.y + 3, 13, WHITE if feedback else AMBER)
    if feedback:
      label = "marked" if feedback[1] else "no GPS"
      gui_label(rl.Rectangle(self._center.x - RADIUS - 110, self._center.y - 16, 100, 32), label, 24, WHITE, FontWeight.BOLD,
                alignment=TextAlignment.RIGHT)
