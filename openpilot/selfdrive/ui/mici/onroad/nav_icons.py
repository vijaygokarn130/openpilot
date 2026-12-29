"""Vector maneuver and lane icons for the navigation panel.

Shapes live on a unit grid (x right, y down, about -1..1) so they are crisp at any size and easy to test.
`maneuver_shape` returns the main stroke (ending in an arrowhead), faded context strokes, and an optional ring.
"""
import itertools
import math
from dataclasses import dataclass, field

import raylib_nb as rl

Point = tuple[float, float]
ROUNDABOUTS = ('roundabout', 'rotary', 'roundabout turn')


@dataclass
class Shape:
  path: list[Point]                                         # drawn bright, arrowhead at the end
  context: list[list[Point]] = field(default_factory=list)  # roads not taken, drawn faded
  ring: tuple[Point, float] | None = None                   # roundabout circle (center, radius)
  flag: bool = False                                        # destination flag instead of an arrow


def _arc(center: Point, radius: float, start_deg: float, end_deg: float, steps: int = 10) -> list[Point]:
  return [(center[0] + radius * math.cos(math.radians(a)), center[1] + radius * math.sin(math.radians(a)))
          for a in (start_deg + (end_deg - start_deg) * i / steps for i in range(steps + 1))]


def _mirror(shape: Shape) -> Shape:
  flip = lambda points: [(-x, y) for x, y in points]  # noqa: E731
  ring = ((-shape.ring[0][0], shape.ring[0][1]), shape.ring[1]) if shape.ring else None
  return Shape(flip(shape.path), [flip(c) for c in shape.context], ring, shape.flag)


def _right_shape(maneuver_type: str, modifier: str) -> Shape:
  """The right-hand version of each icon; left icons are mirrored."""
  stem = [(-0.3, 0.9), (-0.3, 0.05)]
  if maneuver_type == 'arrive':
    return Shape([(0.0, 0.9), (0.0, -0.85)], flag=True)
  if maneuver_type in ROUNDABOUTS:
    # Enter at the bottom (90 deg, y down) and go counterclockwise on screen (decreasing angle) to the exit.
    ring = ((0.0, -0.1), 0.38)
    exit_angle = {'sharp right': 45, 'right': 0, 'slight right': -40, 'straight': -90,
                  'slight left': -140, 'left': -180, 'sharp left': -225, 'uturn': -270}.get(modifier, -90)
    path = [(0.0, 0.9), (0.0, 0.28)] + _arc(ring[0], ring[1], 90, exit_angle, 16)
    end = path[-1]
    path.append((end[0] + 0.45 * math.cos(math.radians(exit_angle)), end[1] + 0.45 * math.sin(math.radians(exit_angle))))
    return Shape(path, ring=ring)
  if modifier == 'uturn':
    return _mirror(Shape([(0.35, 0.9), (0.35, -0.2)] + _arc((0.0, -0.2), 0.35, 0, -180)[1:] + [(-0.35, 0.55)]))
  if maneuver_type in ('fork', 'off ramp', 'on ramp'):
    return Shape([(0.0, 0.9), (0.0, 0.2), (0.55, -0.7)], context=[[(0.0, 0.2), (0.0, -0.85)]])
  if maneuver_type == 'merge':
    return Shape([(-0.45, 0.9), (-0.45, 0.45), (0.0, 0.0), (0.0, -0.85)], context=[[(0.45, 0.9), (0.45, 0.45), (0.0, 0.0)]])
  if 'sharp' in modifier:
    return Shape([(-0.35, 0.9), (-0.35, -0.55), (0.45, 0.25)], context=[[(-0.35, -0.55), (-0.35, -0.9)]])
  if 'slight' in modifier:
    return Shape([(-0.25, 0.9), (-0.25, 0.1), (0.4, -0.65)], context=[[(-0.25, 0.1), (-0.25, -0.85)]])
  if 'right' in modifier or 'left' in modifier:
    curve = _arc((0.15, 0.05), 0.45, 180, 270, 8)
    return Shape(stem + curve[1:] + [(0.75, -0.4)], context=[[(-0.3, 0.05), (-0.3, -0.85)]])
  return Shape([(0.0, 0.9), (0.0, -0.85)])  # straight / depart / continue


def maneuver_shape(maneuver_type: str, modifier: str) -> Shape:
  if maneuver_type in ROUNDABOUTS:
    return _right_shape(maneuver_type, modifier)  # one counterclockwise ring; the exit angle carries the side
  right = _right_shape(maneuver_type, modifier.replace('left', 'right'))
  return _mirror(right) if 'left' in modifier else right


LANE_SHAPES = {  # lane arrow per cereal NavInstruction.Direction
  'straight': ('', 'straight'), 'none': ('', 'straight'),
  'left': ('turn', 'left'), 'right': ('turn', 'right'),
  'slightLeft': ('turn', 'slight left'), 'slightRight': ('turn', 'slight right'),
}


def _stroke(points: list[rl.Vector2], width: float, color: rl.Color) -> None:
  for a, b in itertools.pairwise(points):
    rl.draw_line_ex(a, b, width, color)
  for point in points:
    rl.draw_circle_v(point, width / 2, color)


def fill_triangle(a: rl.Vector2, b: rl.Vector2, c: rl.Vector2, color: rl.Color) -> None:
  """A filled triangle, either winding. Uses draw_triangle_fan: comma's raylib bindings have no draw_triangle."""
  rl.draw_triangle_fan([a, b, c], 3, color)
  rl.draw_triangle_fan([a, c, b], 3, color)  # raylib skips one of the two windings; drawing both is order-proof


def fill_ellipse(cx: float, cy: float, rx: float, ry: float, color: rl.Color) -> None:
  """A filled ellipse, drawn as a fully rounded rectangle: comma's raylib bindings have no draw_ellipse."""
  if rx > 0 and ry > 0:
    rl.draw_rectangle_rounded(rl.Rectangle(cx - rx, cy - ry, 2 * rx, 2 * ry), 1.0, 16, color)


def _arrowhead(tip: rl.Vector2, previous: rl.Vector2, size: float, color: rl.Color) -> None:
  angle = math.atan2(tip.y - previous.y, tip.x - previous.x)
  point = lambda a, r: rl.Vector2(tip.x + r * math.cos(a), tip.y + r * math.sin(a))  # noqa: E731
  nose, left, right = point(angle, size * 0.55), point(angle + 2.5, size), point(angle - 2.5, size)
  fill_triangle(nose, right, left, color)


def draw_maneuver(shape: Shape, center: rl.Vector2, scale: float, color: rl.Color, faded: rl.Color, width: float, glow: bool = True) -> None:
  to_screen = lambda points: [rl.Vector2(center.x + x * scale, center.y + y * scale) for x, y in points]  # noqa: E731
  for road in shape.context:
    _stroke(to_screen(road), width * 0.75, faded)
  if shape.ring is not None:
    (cx, cy), r = shape.ring
    rl.draw_ring(rl.Vector2(center.x + cx * scale, center.y + cy * scale), r * scale - width * 0.375, r * scale + width * 0.375, 0, 360, 48, faded)
  path = to_screen(shape.path)
  if glow:
    _stroke(path, width * 1.7, rl.Color(color.r, color.g, color.b, 45))  # soft glow under the stroke
  if shape.flag:
    _stroke(path, width, color)
    top = path[-1]
    fill_triangle(top, rl.Vector2(top.x, top.y + 0.5 * scale), rl.Vector2(top.x + 0.7 * scale, top.y + 0.25 * scale), color)
    return
  stem_end = rl.Vector2((path[-1].x + path[-2].x) / 2, (path[-1].y + path[-2].y) / 2)  # the arrowhead covers the rest
  _stroke(path[:-1] + [stem_end], width, color)
  _arrowhead(path[-1], path[-2], width * 2.8, color)


def draw_lanes(lanes, rect: rl.Rectangle, active_color: rl.Color, idle_color: rl.Color) -> None:
  """A row of lane arrows, the lanes that lead to the maneuver highlighted."""
  if not lanes:
    return
  slot = min(rect.width / len(lanes), rect.height * 1.1)
  x0 = rect.x + (rect.width - slot * len(lanes)) / 2
  for i, lane in enumerate(lanes):
    color = active_color if lane.active else idle_color
    if i:
      x = x0 + i * slot
      for y in range(int(rect.y + 3), int(rect.y + rect.height - 3), 8):  # dashed lane divider
        rl.draw_line_ex(rl.Vector2(x, y), rl.Vector2(x, min(y + 4, rect.y + rect.height - 3)), 2, idle_color)
    direction = str(lane.activeDirection) if lane.active else 'none'
    if direction == 'none' and len(lane.directions):
      direction = str(lane.directions[0])
    maneuver_type, modifier = LANE_SHAPES.get(direction, LANE_SHAPES['none'])
    center = rl.Vector2(x0 + (i + 0.5) * slot, rect.y + rect.height / 2)
    draw_maneuver(maneuver_shape(maneuver_type, modifier), center, rect.height * 0.42, color, rl.Color(0, 0, 0, 0), max(3.0, rect.height * 0.12),
                  glow=False)
