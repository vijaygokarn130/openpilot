"""Signs and incidents along the active route: lane closures, road work, crashes, stop signs, railroad crossings.

Pure logic. navd builds this from the Mapbox route it already downloads, so there are no extra requests and it needs a destination.
It is map data, not something the camera saw: temporary signs that nobody reported are not in it.
"""
import numpy as np

from openpilot.selfdrive.navigation.route import cumulative_distance

SIGN_SECONDS, SIGN_METERS = 8.0, 80.0           # announce a sign this long before it, and at least this far
INCIDENT_SECONDS, INCIDENT_METERS = 20.0, 250.0  # incidents earlier: there may be a lane to change
PASSED_METERS = 10.0

SIGNS = {'railway_crossing': 'railroad_crossing', 'stop_sign': 'stop_sign', 'yield_sign': 'yield_sign'}
INCIDENTS = {'road_closure': 'road_closed', 'lane_restriction': 'lane_closed', 'construction': 'road_work',
             'accident': 'crash', 'disabled_vehicle': 'road_hazard', 'road_hazard': 'road_hazard'}


def incident_clip(incident: dict) -> str | None:
  """The clip for a Mapbox incident, or None for kinds not worth interrupting for (congestion, weather, events)."""
  if incident.get('closed'):
    return 'road_closed'
  lanes = {str(lane).lower() for lane in incident.get('lanes_blocked') or []}
  if lanes:
    return 'left_lane_closed' if lanes == {'left'} else 'right_lane_closed' if lanes == {'right'} else \
           'lane_closed' if len(lanes) == 1 else 'lanes_closed'
  return INCIDENTS.get(incident.get('type') or '')


class RoadAlerts:
  def __init__(self):
    self.alerts: list[tuple[float, float, float, float, tuple]] = []  # (start, end, seconds, meters, key), nearest first
    self._said: set[tuple] = set()  # (clip, place); kept across reroutes so nothing repeats

  def clear(self) -> None:
    self.alerts, self._said = [], set()

  def set_route(self, leg: dict, step_paths: list[np.ndarray]) -> None:
    """Place a route leg's signs and incidents, in meters from its start. Mapbox indexes them into the leg's
    coordinates, where each step's first point is the previous step's last."""
    path = np.concatenate([step_paths[0][:1], *(step[1:] for step in step_paths)])
    distance = cumulative_distance(path)

    def add(clip, start, end, seconds, meters):
      if clip is not None and isinstance(start, int) and 0 <= start < len(path):
        end = end if isinstance(end, int) and start <= end < len(path) else start
        place = tuple(path[start].round(4).tolist())  # about 10 m: a rerouted copy is the same point, the next block's stop sign is not
        alerts.append((float(distance[start]), float(distance[end]), seconds, meters, (clip, place)))

    alerts: list[tuple[float, float, float, float, tuple]] = []
    for incident in leg.get('incidents') or []:
      add(incident_clip(incident), incident.get('geometry_index_start'), incident.get('geometry_index_end'), INCIDENT_SECONDS, INCIDENT_METERS)
    for step in leg.get('steps') or []:
      for intersection in step.get('intersections') or []:
        clip = next((clip for name, clip in SIGNS.items() if intersection.get(name)), None)
        add(clip, intersection.get('geometry_index'), None, SIGN_SECONDS, SIGN_METERS)
    self.alerts = sorted(alerts)

  def next(self, progress: float, speed: float) -> str:
    """The clip to say at `progress` meters along the route, or ''. One per call, once per place."""
    for start, end, seconds, meters, key in self.alerts:
      if key not in self._said and end > progress - (PASSED_METERS if end > start else 0) and start - progress <= max(speed * seconds, meters):
        self._said.add(key)
        return key[0]
    return ''
