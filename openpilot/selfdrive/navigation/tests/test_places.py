import unittest

from openpilot.selfdrive.navigation.helpers import MAX_RECENTS, add_recent, named_places, place_options

HOME = {'latitude': 33.0, 'longitude': -96.5}
WORK = {'latitude': 33.1, 'longitude': -96.8}


class TestPlaces(unittest.TestCase):
  def test_named_places_skips_bad_entries(self):
    value = [{'name': ' Kroger ', 'latitude': 33.01, 'longitude': -96.55}, {'name': 'Bad', 'latitude': 200, 'longitude': 0},
             'junk', {'latitude': 33.02, 'longitude': -96.56}]
    self.assertEqual(named_places(value), [{'name': 'Kroger', 'latitude': 33.01, 'longitude': -96.55},
                                           {'name': 'Place', 'latitude': 33.02, 'longitude': -96.56}])
    self.assertEqual(named_places(None), [])
    self.assertEqual(named_places({'name': 'x'}), [])

  def test_add_recent_puts_newest_first_and_drops_repeats(self):
    recents = []
    for i in range(MAX_RECENTS + 2):
      recents = add_recent(recents, 33.0 + i * 0.01, -96.5, f"Street {i}")
    self.assertEqual(len(recents), MAX_RECENTS)
    self.assertEqual(recents[0]['name'], f"Street {MAX_RECENTS + 1}")
    again = add_recent(recents, 33.0 + 0.02 + 0.0001, -96.5, "Street 2 again")  # within 100 m of an older one
    self.assertEqual(again[0]['name'], "Street 2 again")
    self.assertEqual(sum(1 for p in again if abs(p['latitude'] - 33.02) < 0.001), 1)
    self.assertEqual(add_recent([], 33.0, -96.5, None)[0]['name'], 'Recent')
    self.assertEqual(add_recent(again, 33.02, -96.5, '')[0]['name'], "Street 2 again")  # a route with no street name keeps the old one

  def test_place_options_order_and_limit(self):
    places = [{'name': 'Gym', 'latitude': 33.05, 'longitude': -96.6}]
    recents = [{'name': 'Home street', 'latitude': 33.0001, 'longitude': -96.5}, {'name': 'Mall', 'latitude': 33.2, 'longitude': -96.7}]
    options = place_options(HOME, WORK, places, recents, 5)
    self.assertEqual([o['name'] for o in options], ['Home', 'Work', 'Gym', 'Mall'])  # the recent at home isn't repeated
    self.assertEqual(len(place_options(HOME, WORK, places, recents, 2)), 2)
    self.assertEqual([o['name'] for o in place_options(None, None, None, recents, 5)], ['Home street', 'Mall'])


if __name__ == '__main__':
  unittest.main()
