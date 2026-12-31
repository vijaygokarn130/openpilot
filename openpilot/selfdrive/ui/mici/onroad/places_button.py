"""The Places button: while stopped, tap it to pick Home, Work, a saved place or a recent destination, or to stop the route."""
import raylib_nb as rl

from openpilot.selfdrive.navigation.helpers import place_options
from openpilot.selfdrive.ui.mici.onroad.nav_icons import fill_triangle
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignment
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import gui_label

RADIUS = 26
MARGIN = 12
BALL_COLUMN = 44       # room for the confidence ball on the right edge when it shows
STOPPED_SPEED = 1.0    # m/s: the button shows only below this
COLUMNS, ROWS = 2, 3   # buttons on the card
CARD_PAD, GAP, TITLE_H = 12, 8, 34

GREEN, GREY, RED = rl.Color(23, 134, 68, 255), rl.Color(52, 62, 70, 255), rl.Color(150, 40, 48, 255)
CARD, ROAD, WHITE, BLUE = rl.Color(12, 20, 26, 250), rl.Color(12, 20, 26, 200), rl.Color(255, 255, 255, 255), rl.Color(70, 150, 255, 255)


def draw_pin(cx: float, cy: float, size: float, color: rl.Color) -> None:
  """A map pin: a round head over a point."""
  rl.draw_circle_v(rl.Vector2(cx, cy - size * 0.35), size * 0.55, color)
  fill_triangle(rl.Vector2(cx - size * 0.48, cy - size * 0.1), rl.Vector2(cx + size * 0.48, cy - size * 0.1), rl.Vector2(cx, cy + size * 0.85), color)
  rl.draw_circle_v(rl.Vector2(cx, cy - size * 0.35), size * 0.22, ROAD)


class PlacesButton(Widget):
  def __init__(self):
    super().__init__()
    self._open = False
    self._closed_at = -1.0
    self._center = rl.Vector2(0, 0)
    self._button = rl.Rectangle()
    self._screen = rl.Rectangle()
    self._card = rl.Rectangle()
    self._entries: list[tuple[str, dict | None, str]] = []  # (label, place, kind), read when the card opens
    self._choices: list[tuple[rl.Rectangle, str, dict | None, str]] = []  # the entries with their buttons
    self._hidden = False
    self._ball_showing = True
    self._top = 0.0
    self.set_visible(lambda: ui_state.started and (self._open or (self._stopped() and not self._hidden)))

  @staticmethod
  def _stopped() -> bool:
    return ui_state.sm['carState'].vEgo < STOPPED_SPEED

  def place(self, hidden: bool, ball_showing: bool, top: float, screen: rl.Rectangle) -> None:
    """Call every frame before render: whether something else needs the space, whether the confidence ball shows,
    the button's top edge, and the whole screen for the open card."""
    self._hidden, self._ball_showing, self._top, self._screen = hidden, ball_showing, top, screen

  @property
  def is_open(self) -> bool:
    return self._open

  @property
  def _hit_rect(self) -> rl.Rectangle:
    return self._screen if self._open else self._button  # an open card takes every tap; outside its buttons it closes

  def owns_tap(self, x: float, y: float) -> bool:
    """Whether a tap at (x, y) was the button's or the card's, so the road view should ignore it (also on the frame the card closed)."""
    if self._open or rl.get_time() - self._closed_at < 0.5:
      return True
    return self.is_visible and rl.check_collision_point_rec(rl.Vector2(x, y), self._button)

  def _close(self):
    self._open, self._closed_at = False, rl.get_time()

  def _update_state(self):
    if self._open and (not ui_state.started or not self._stopped()):
      self._close()  # the car moved off: the card goes away

  def _layout(self):
    right = self._rect.x + self._rect.width - (BALL_COLUMN if self._ball_showing else 0)
    self._center = rl.Vector2(right - MARGIN - RADIUS, self._top + RADIUS)
    self._button = rl.Rectangle(self._center.x - RADIUS - 6, self._center.y - RADIUS - 6, 2 * RADIUS + 12, 2 * RADIUS + 12)
    self._card = rl.Rectangle(self._screen.x + 8, self._screen.y + 8, self._screen.width - 16, self._screen.height - 16)
    if self._open:
      self._layout_choices()

  def _read_entries(self):
    end = [("Stop route", None, "stop")] if ui_state.nav_destination_set else []
    end.append(("Close", None, "close"))
    params = ui_state.params
    places = place_options(params.get("NavHome"), params.get("NavWork"), params.get("NavPlaces"), params.get("NavRecents"),
                           COLUMNS * ROWS - len(end))
    self._entries = [(p['name'], p, "place") for p in places] + end

  def _layout_choices(self):
    width = (self._card.width - 2 * CARD_PAD - GAP * (COLUMNS - 1)) / COLUMNS
    height = (self._card.height - TITLE_H - CARD_PAD - GAP * (ROWS - 1)) / ROWS
    self._choices = []
    for i, (label, place, kind) in enumerate(self._entries):
      row, col = divmod(i, COLUMNS)
      rect = rl.Rectangle(self._card.x + CARD_PAD + col * (width + GAP), self._card.y + TITLE_H + row * (height + GAP), width, height)
      self._choices.append((rect, label, place, kind))

  def _handle_mouse_release(self, mouse_pos):
    point = rl.Vector2(mouse_pos.x, mouse_pos.y)
    if not self._open:
      self._open = True
      self._read_entries()
      self._layout_choices()
      return
    for rect, _, place, kind in self._choices:
      if rl.check_collision_point_rec(point, rect):
        if kind == "place" and place is not None:
          ui_state.params.put_bool("NavigationEnabled", True)  # picking a place means navigation should be on
          ui_state.params.put("NavDestination", {"latitude": place["latitude"], "longitude": place["longitude"]})
        elif kind == "stop":
          ui_state.params.remove("NavDestination")
        self._close()
        return
    if not rl.check_collision_point_rec(point, self._card):
      self._close()  # a tap outside the card

  def _render(self, _):
    if not self._open:
      rl.draw_circle_v(self._center, RADIUS, ROAD)
      rl.draw_ring(self._center, RADIUS - 2.5, RADIUS, 0, 360, 36, BLUE)
      draw_pin(self._center.x, self._center.y, 15, BLUE)
      return
    rl.draw_rectangle_rounded(self._card, 0.12, 10, CARD)
    title = "Go to" if any(kind == "place" for _, _, _, kind in self._choices) else "No saved places yet"
    gui_label(rl.Rectangle(self._card.x + CARD_PAD, self._card.y + 4, self._card.width - 2 * CARD_PAD, TITLE_H - 4), title, 28, WHITE,
              FontWeight.BOLD)
    for rect, label, _, kind in self._choices:
      color = GREEN if label == "Home" else RED if kind == "stop" else GREY
      rl.draw_rectangle_rounded(rect, 0.35, 10, color)
      gui_label(rl.Rectangle(rect.x + 8, rect.y, rect.width - 16, rect.height), label, 24, WHITE, FontWeight.BOLD,
                alignment=TextAlignment.CENTER)
