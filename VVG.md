# vvg

A small, display-and-voice-only add-on to [sunnypilot](https://github.com/sunnypilot/sunnypilot) for a **comma four** in a **2025 Honda Civic**
(the Civic 2022-26 is already fully supported by stock sunnypilot, so there are no car changes).

None of these changes touch steering, gas, brakes or the driving model. They only change what the screen shows and what the speaker says.

## What it adds

| Feature | What you get |
|---|---|
| Turn-by-turn icons | Sharp vector arrows for left, right, slight, sharp, U-turn, fork, exit, merge, roundabout and arrival, with a soft glow |
| Lane guidance | A row of lane arrows above the map; the lanes that lead to your next turn are highlighted green |
| Street name | The road you turn onto, under the distance |
| Voice prompts | "In 1000 feet, turn right. Use the right lane." about 25 s before a turn, then "Turn right." just before it |
| Speed limit voice | "Speed limit 45." whenever sunnypilot's speed limit (car sign reading + map data) changes and holds for 2 s |
| Avoid highways and tolls | Both on by default; routes are planned without motorways or toll roads |
| Home and Work | Saved places; when you start driving away from home, a "Go home?" card offers Home, Work or Later (hides after 20 s) |
| Places button | A blue pin button on the road view while the car is stopped. Tap it for a "Go to" card: Home, Work, your saved places and your last 5 destinations, plus Stop route while routing. One tap starts the route (and turns navigation on). The card closes when you drive off |
| Upload on home Wi-Fi only | Drives upload to comma connect only on regular Wi-Fi. Nothing uploads on your iPhone's hotspot (detected automatically), a network you marked metered, or cellular; it all waits for home Wi-Fi. Clips you ask for in comma connect or the sunnylink app still upload. On by default |
| Wide camera on turn signal | While a turn signal is on, the road view switches to the wide-angle camera so you see more of the lane beside you; it switches back about 1.5 s after the signal goes off. Hazard lights don't count. None of the comma four's cameras look behind you, so this is not a blind spot camera |
| Pothole marks | A pothole button at the top right of the road view. Tap it right after you hit one: it turns green, says "Pothole marked." and saves the GPS spot and your direction. Next time you drive that way, about 7 s before the spot (40-250 m), it says "Pothole ahead." Works without navigation |
| Light and car ahead voice | After sunnypilot's Green Traffic Light or Lead Departure chime, says "Light is green." or "Car ahead is moving." once the chime finishes. Turn those two alerts on in sunnylink under Visuals (they are off by default) |
| Road watch voice | "Car ahead is close." when you are under 2 seconds behind it, or closing on it fast. "Careful. Car cut in close." when a car moves in less than 2 seconds ahead of you. "Stop ahead." when the driving model expects to stop with no car ahead (a red light, stop sign or similar). "Too fast. Slow down to stop." when stopping there from your current speed would take firm braking (over 2.5 m/s² after a 1 s reaction). Quiet while you brake |
| Road sign voice | While navigating: lane and road closures, road work, accidents and road hazards about 20 s ahead, and stop signs, yield signs and railroad crossings about 8 s ahead. From the Mapbox route data, not the camera |

## Install

1. On the comma four: **Settings → Software → Uninstall** (or a factory reset), then at the setup screen choose **Custom Software** and enter:

   ```
   vijaygokarn130/vvg
   ```
   The setup screen adds `installer.comma.ai/` for you. comma's installer expects the GitHub repo to be named `openpilot`, so rename
   this fork to `openpilot` (GitHub → Settings → Repository name) before installing.
2. After it boots, open **Settings → Developer** and turn on **navigation (alpha)**. The other toggles below it (avoid highways, avoid tolls,
   voice prompts, speed limit voice) are on by default. The same toggles are in the sunnylink app under Developer.
3. Set a destination from **comma connect** (connect.comma.ai on your phone or computer) → your device → navigation. This is the same
   destination flow stock sunnypilot's navigation uses; check that your comma connect account shows it.

### Save Home and Work (once)

Your addresses stay on the device, never in this repo. SSH in (Settings → Developer → SSH) and run, with your own coordinates
(in Google Maps, press and hold a spot to copy them):

```
echo -n '{"latitude": HOME_LAT, "longitude": HOME_LON}' > /data/params/d/NavHome
echo -n '{"latitude": WORK_LAT, "longitude": WORK_LON}' > /data/params/d/NavWork
```

The card shows only when navigation is on, no destination is set, there is a GPS fix and you are more than 300 m from Home.

### More places for the Places button (optional)

Home and Work show first, then up to 8 extra places from the `NavPlaces` setting, then recent destinations (kept on the device in
`NavRecents`, named by street). To save extra places, SSH in and run, with your own names and coordinates:

```
echo -n '[{"name": "Gym", "latitude": LAT, "longitude": LON}, {"name": "School", "latitude": LAT, "longitude": LON}]' > /data/params/d/NavPlaces
```

Routes and the map need internet in the car: join the comma to your phone's hotspot once (Settings → Network).

Optional: to route through your own Mapbox account instead of comma's map proxy, SSH in and run
`echo -n "pk.your_token" > /data/params/d/MapboxToken`.

Pothole marks are kept on the device in the `NavPotholes` setting (up to 500; a new mark within 20 m of an old one replaces it).
To erase them all, SSH in and run `rm /data/params/d/NavPotholes`.

## Uninstall

Uninstall from **Settings → Software**, then reinstall stock sunnypilot from the setup screen with the install URL listed on sunnypilot's
site for the comma four.
The add-on leaves nothing behind except a few unused settings values.

## Safety

- Nothing here touches steering, gas, brakes, the driving model, car code, panda firmware or the safety code (`opendbc`, `panda`,
  `selfdrive/controls`, `selfdrive/car`, `selfdrive/modeld`, `selfdrive/selfdrived` are identical to sunnypilot).
- Alerts always win: no voice prompt plays while an alert sound is playing, and queued prompts are dropped when one starts. Quiet Mode
  silences the prompts too.
- If the add-on code ever hits an error, it is logged and skipped instead of stopping the screen or the sound process (either one stopping
  would make sunnypilot raise a "process not running" alert).
- Home, Work and pothole values typed in by hand are checked; a malformed one is ignored.
- The pothole button is a tap target while driving, like stock's bookmark. Tap it only when it's safe, or have a passenger do it.

## Driving models and sunnylink

vvg does not change the model selector or sunnylink, so every model sunnypilot offers works here.

- Pick a model on the device in **Settings → Models**, or from the sunnylink dashboard after pairing in **Settings → sunnylink**.
- The default model on this build is **Scarab**. A big model (default **Springbock Model**) is only offered when an external GPU (chestnut) is plugged in.
- After you install vvg, re-pair sunnylink if the dashboard shows the device as offline.

## Release notes

The newest notes are at the top of [CHANGELOG.md](CHANGELOG.md); the device shows them after an update.

## What changed (all in `openpilot/`)

| File | Change |
|---|---|
| `selfdrive/navigation/voice.py` | **New.** When to speak and which clips to say (turns, lanes, speed limits) |
| `selfdrive/navigation/voice_player.py` | **New.** Loads the clips and plays them through soundd's audio stream |
| `selfdrive/assets/sounds/nav_voice/*.pcm` | **New.** 66 prerecorded voice clips (raw 16 kHz PCM, kept out of Git LFS) |
| `tools/nav_voice/generate_clips.py` | **New.** Regenerates the clips with the Piper LibriTTS voice (CC BY 4.0) |
| `selfdrive/ui/mici/onroad/nav_icons.py` | **New.** Maneuver and lane icons |
| `selfdrive/ui/mici/onroad/nav_prompt.py` | **New.** The "Go home?" card; shown from `augmented_road_view.py` |
| `selfdrive/navigation/potholes.py` | **New.** Saving pothole marks and deciding when to say "Pothole ahead." |
| `selfdrive/navigation/road_voice.py` | **New.** Decides when to say the road watch prompts; called from `voice_player.py` |
| `selfdrive/navigation/road_alerts.py` | **New.** Finds signs and incidents on the route; used by `navd.py` |
| `cereal/log.capnp` | One new `NavInstruction` field, `roadAlert`, to pass them to the voice |
| `selfdrive/ui/mici/onroad/places_button.py` | **New.** The Places button and its "Go to" card; shown from `augmented_road_view.py`. `navd.py` keeps recent destinations |
| `selfdrive/ui/mici/onroad/pothole_button.py` | **New.** The pothole button; shown from `augmented_road_view.py` |
| `selfdrive/ui/mici/onroad/navigation.py` | Uses the new icons, shows the street name and the lane row |
| `selfdrive/navigation/navd.py`, `helpers.py` | Fills lane guidance, avoids highways and tolls, optional own Mapbox token, away-from-home check |
| `selfdrive/ui/soundd.py` | Mixes the voice prompts into the alert audio (alerts and Quiet Mode still win) |
| `system/loggerd/uploader.py` | Holds uploads off home Wi-Fi when `UploadHomeWifiOnly` is on |
| `common/params_keys.h` | Settings: `NavAvoidHighways`, `NavAvoidTolls`, `NavVoiceEnabled`, `SpeedLimitVoiceEnabled`, `MapboxToken`, `NavHome`, `NavWork`, `NavPotholes`, `NavPlaces`, `NavRecents`, `PotholeMarksEnabled`, `TrafficVoiceEnabled`, `WideCamOnSignal`, `UploadHomeWifiOnly`, `RoadVoiceEnabled`, `SignVoiceEnabled` |
| `selfdrive/ui/mici/layouts/settings/developer.py`, `sunnypilot/sunnylink/settings_ui*` | The toggles, on the device and in sunnylink |
| `selfdrive/navigation/tests/test_voice.py`, `test_road_voice.py`, `test_road_alerts.py`, `test_potholes.py`, `test_navigation.py` | Tests for the above |

## Limits

- Routing and lane data come from Mapbox (via comma's proxy), not Google Maps or Waze: neither offers lane guidance to a device like this.
  Mapbox's routes and lane data are good in the US but can differ from Google's.
- Spoken prompts use fixed phrases; street names are shown on screen, not spoken.
- Navigation (alpha) is a sunnypilot development feature, so this is a development branch, not a release.
- Pothole marks are only the spots you mark yourself; nothing detects potholes automatically, and the marks are not shared.
- The road watch prompts are aids, not safety systems. They can miss things or speak when nothing is there. Silence never means
  the way is clear.
- The driving model doesn't report a traffic light's color, so there is no "red light" or "yellow light" prompt, only "Stop ahead." and "Too fast. Slow down to stop."
  They never say whether you can make a light.
- The road sign voice only works with a destination set, and only knows what is in the map data when the route is planned (at the start and on
  reroutes). It can't read a sign, cone or arrow board on the road. A stop sign it mentions may belong to the cross street.

Voice: Piper "en-us-libritts-high", trained on LibriTTS (CC BY 4.0, http://www.openslr.org/60/).
