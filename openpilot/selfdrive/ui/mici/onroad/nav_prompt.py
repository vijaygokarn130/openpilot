"""The "Go home?" card: shown once per drive when navigation is on, no destination is set and the car is away from home."""
import raylib_nb as rl

from openpilot.selfdrive.navigation.helpers import away_from, latest_gps_source, saved_place
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, TextAlignment
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import gui_label

SHOW_SECONDS = 20
CARD_W, CARD_H, BUTTON_H, GAP = 300, 150, 52, 10
GREEN, GREY, CARD = rl.Color(23, 134, 68, 255), rl.Color(52, 62, 70, 255), rl.Color(12, 20, 26, 235)


class NavStartPrompt(Widget):
  def __init__(self):
    super().__init__()
    self._home = self._work = None
    self._shown_at: float | None = None
    self._done = False  # offered, answered, or not needed this drive
    self._card = rl.Rectangle()
    self._buttons: list[tuple[rl.Rectangle, str, dict | None]] = []
    self._answered_at = -1.0
    self.set_visible(lambda: self._shown_at is not None and not self._done)

  @property
  def _hit_rect(self) -> rl.Rectangle:
    return self._card  # taps outside the card go to the road view as usual

  def owns_tap(self, x: float, y: float) -> bool:
    """Whether a tap at (x, y) was the card's, so the road view should ignore it (also on the frame the card closed)."""
    showing = self.is_visible or rl.get_time() - self._answered_at < 0.5
    return showing and rl.check_collision_point_rec(rl.Vector2(x, y), self._card)

  def _update_state(self):
    if not ui_state.started:  # a new drive starts over
      self._home = self._work = self._shown_at = None
      self._done = False
      return
    if self._shown_at is not None:
      self._done = self._done or rl.get_time() - self._shown_at > SHOW_SECONDS
      return
    if self._done or not ui_state.navigation_enabled or ui_state.nav_destination_set:
      return
    source = latest_gps_source(ui_state.sm)
    if source is None:
      return  # wait for a GPS fix before deciding
    self._home, self._work = saved_place(ui_state.params.get("NavHome")), saved_place(ui_state.params.get("NavWork"))
    gps = ui_state.sm[source]
    if self._home is None or not away_from(self._home, gps.latitude, gps.longitude):
      self._done = True  # no home saved, or already home
    else:
      self._shown_at = rl.get_time()

  def _layout(self):
    self._card = rl.Rectangle(self._rect.x + (self._rect.width - CARD_W) / 2, self._rect.y + (self._rect.height - CARD_H) / 2, CARD_W, CARD_H)
    options = [("Home", self._home)] + ([("Work", self._work)] if self._work else []) + [("Later", None)]
    width = (CARD_W - 32 - GAP * (len(options) - 1)) / len(options)
    y = self._card.y + CARD_H - BUTTON_H - 16
    self._buttons = [(rl.Rectangle(self._card.x + 16 + i * (width + GAP), y, width, BUTTON_H), label, place)
                     for i, (label, place) in enumerate(options)]

  def _handle_mouse_release(self, mouse_pos):
    for rect, _, place in self._buttons:
      if rl.check_collision_point_rec(rl.Vector2(mouse_pos.x, mouse_pos.y), rect):
        if place is not None:
          ui_state.params.put("NavDestination", {"latitude": place["latitude"], "longitude": place["longitude"]})
        self._done, self._answered_at = True, rl.get_time()
        return

  def _render(self, _):
    rl.draw_rectangle_rounded(self._card, 0.18, 10, CARD)
    gui_label(rl.Rectangle(self._card.x + 16, self._card.y + 14, CARD_W - 32, 40), "Go home?", 34, rl.WHITE, FontWeight.BOLD)
    for rect, label, _ in self._buttons:
      rl.draw_rectangle_rounded(rect, 0.35, 10, GREEN if label == "Home" else GREY)
      gui_label(rect, label, 26, rl.WHITE, FontWeight.BOLD, alignment=TextAlignment.CENTER)
