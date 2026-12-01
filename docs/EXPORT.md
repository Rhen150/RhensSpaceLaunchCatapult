# KSA export

    blender --background --factory-startup --python blender/build_concept.py -- --site kilimanjaro --fit <align_results file> --name v650 --export
    python tools/make_ksa_mod.py --export export_kilimanjaro_ksa [--only LC_Station,LC_Track_00]
    ./tools/deploy.sh                 # build the mod and install it; does not start the game
    ./tools/ksa_static_test.sh        # deploy, launch KSA, report what loaded (ask the owner first)

The Blender step writes `export/` for the site `kilimanjaro` and `export_<site>/` for any other
(ignored by git, about 180 MB). `make_ksa_mod.py` turns that into what KSA loads, see "Into the game".

| File | What it is |
|---|---|
| `LC_Track_NN.glb` | One static object per 347.2 m of track (14 bays). |
| `LC_Station.glb`, `LC_PowerPlant.glb`, `LC_SMESRing.glb`, `LC_ControlCentre.glb` | Each platform with everything standing on it. |
| `LC_Airfield_Runway_NN.glb` | One static object per 300 m of runway (10 bays of 30 m), with its lights and markings. |
| `LC_Airfield_Apron.glb` | The apron platform, taxiway, road ramp and all airfield buildings. |
| `LC_Carrier.glb` | The carrier, in its own frame (x forward, z up, origin on the guideway underside). Its top is a flat attachment deck; `manifest.json` gives the deck's height and size under `carrier.deck`. |
| `LC_Marshalling.glb` | The manoeuvring deck beside the station, with its border walls. One box collider for the deck. |
| `LC_LinkRoad_NN.glb` | One static object per 300 m of the link road, with a box collider on the pavement every 20 m. |
| `manifest.json` | Per object: anchor latitude and longitude, origin elevation, triangle count, material names, box colliders. |
| `materials.json` | How each material is built; `tools/make_export_textures.py` bakes the PNG textures from it. |

## Conventions

- Each object's geometry is in metres relative to its anchor, in KSA's static-object frame:
  **x up, y east, z north**, exported with glTF Y-up off. KSA builds a static object's matrix from
  the landmark's up, east and north in that order and ignores node transforms, so the track heading
  is baked into the vertices. The swap from east/north/up is cyclic, so winding is unchanged.
- The anchor of a track segment is the point on the track at its mid chainage. `origin_elev_m` is
  the ground height there on the terrain the model was built on. KSA puts the object's origin on
  its own terrain at the landmark plus `GroundOffset`, so on the game-terrain build the offset is 0.
- `horizontal_scale` (about 1.0006 on the game-terrain build): every object is stretched in plan
  about its anchor by this factor. The model is drawn on a flat map of 111,320 m per degree, the
  scale the terrain was sampled at, but the game's ground is further from the planet's centre
  (6,371 km sphere, OblateEarth's sea level about 7 km above it here, 4 to 5 km of mountain), so
  anchors are that much further apart in the game. Without it every 347 m track joint opens 24 cm.
  Checked on the export: the running strips of neighbouring track pieces meet within 3 cm.
  Mod code that moves anything along the track must use the same factor.
- Colliders are oriented boxes: `center` and `half` in the object's frame, `quat_wxyz`, and
  `euler_xyz` (KSA's Collider2Asmb, Blender "XYZ" order, checked against the game's own pad file).
  KSA has no mesh collider. A craft only collides with the nearest launch-pad landmark within 300 m,
  so every object carries colliders out to 250 m from its anchor and neighbours overlap.
- UVs are divided by each material's tile size, so each texture maps 0..1 once per tile.

## Into the game

`tools/make_ksa_mod.py` writes, into `src/LaunchCatapult/` (all ignored by git):

- `Meshes/<object>.glb`: KSA draws only the first primitive of a glTF mesh and a PartModel holds
  one mesh and one material, so every material's primitive becomes its own mesh named
  `<object>__<material>` (mesh names are ids, global across mods).
- `Textures/`: per material a colour map and an `AoRoughMetal` map (R = AO, G = roughness,
  B = metal), one normal map per CC0 set, `Flat_Normal.png` for flat colours. PNG, 1024 px.
- `LaunchCatapultAssets.xml`: a `MeshAtlas` per file, a `PbrMaterial` per material, and one
  `StaticObject` per object holding its PartModels and box colliders directly (no sub-objects).
- `LaunchCatapultSites.txt`: id, latitude, longitude, origin height. KSA draws a static object only
  at a `Landmark` with `IsLaunchPad="true"`, and landmarks live inside Earth in the game's own
  Astronomicals.xml, which mod XML cannot extend. `src/LaunchCatapult/StaticSites.cs` adds them in
  code once a world is loaded, and logs the game's ground height against the modelled one per object.
- `LaunchCatapultClear.txt`: circles covering every object's plan plus 15 m, where the mod removes
  the game's trees, shrubs and grass (see "Clearing the trees").

The whole facility is 78 objects, 1,160 meshes, 44 materials, 8,629 boxes, 2.6 million triangles,
222 MB. The first test set is the station, the manoeuvring deck and four track pieces (57 MB).

## The sled as a launch site (`src/LaunchCatapult/Sled.cs`)

Owner's choice 2026-11-16: the rocket spawns at the catapult and the mod carries it up the track.

- The export's `manifest.json` has `track`: the guideway underside every 2 m as latitude, longitude,
  height above sea level and pitch, plus the release chainage (5,384 m), release speed (650 m/s) and
  where the empty sled stops. `make_ksa_mod.py` writes it to `LaunchCatapultTrack.txt` and writes the
  sled (`LC_Carrier`) as a StaticObject with no landmark.
- The mod adds a launch site "Kilimanjaro Catapult" at the start of the track. A craft landed within
  250 m of the sled's start is laid on the deck, nose along the track, and held. The "Catapult"
  window's Launch button starts the run: constant acceleration (4 g, 16.6 s) to the release point,
  then the craft is let go with the track's velocity and the game's physics takes over. The sled
  brakes to the end, waits 10 s and returns.
- The craft is not pushed. A Harmony prefix on `Vehicle.PrepareWorker` overwrites its state every
  frame as a landed ("on rails") craft, which the physics workers leave alone; the release is one
  last write with `Situation.Maneuvering`. The sled is drawn by a postfix on
  `Universe.UpdateRenderData`. The reasons are in the class comment.
- Distances are measured along the path in the game's own space, so `horizontal_scale` does not
  enter the sled code.
- Open points: a craft with engines or SAS on leaves rails for a frame; time warp during the run is
  not blocked; the craft lies on its -Z side whatever its shape; no check that the craft fits the
  65.5 m deck; nothing stops a second craft spawning while the sled is away.

## First runs in KSA (2026-11-16, `./tools/ksa_static_test.sh --sled`)

The scripted test (`src/LaunchCatapult/TestRun.cs`) warps to daylight, spawns CatapultTestRocket (a
copy of the game's "Rocket") at the launch site, lets the sled pick it up, presses Launch and logs
the flight. Result: 26 objects placed with no errors; picked up 0.4 s after spawning; released at
650.0 m/s, 22.7 degrees, 5,290 m, 16.58 s after launch, never off rails; 20 s later still flying
under the game's physics (unpowered, 318 m/s at 7,559 m). Screenshots: `blender/renders/ksa_test/`.
Axes, winding, material order, tiling and the sled's pose all look right.

What the runs taught, each fixed in code with the reason beside it:

- The game's ground at an anchor differs from the 30 m sample the model was fitted to by up to
  3.56 m, so the mod sets each object's GroundOffset to put its origin at the modelled height.
- The game draws a landmark's object only while the camera is above the horizontal plane through
  the landmark's ground point. Uphill pieces vanish. `StaticSites.DrawHidden` draws those.
- The launch menu spawns on the raw ground, here inside the station's structure. The launch site
  has an empty static object `LC_LaunchSite` whose SurfaceHeight lifts the spawn to the deck.
- A vehicle's own bounding box is empty on its first frames; measure the parts instead.
- Handed to physics at the release point the craft sinks onto the trough walls 1 m below it. It is
  carried on a free-fall arc for 2 s first.
- The game runs inside StarMap.exe; there is no KSA.exe process to look for.

Owner's review of the first runs (2026-11-16), and what changed:

- "The attached vehicle doesn't follow the path very well": the game shows a held craft up to 19.6 m
  behind where the mod places it at 650 m/s (about two frames), exactly on the path. The sled is now
  drawn under the craft as shown, by projecting the craft's drawn position onto the path. The craft
  takes the pose of the middle sled unit (the chord between its bogies).
- The sled is exported as its three units (`LC_Carrier_0..2`), each set on the rail by its bogies.
- "It's supposed to pull a few gs and go up but it flies through the rails", then "after release
  the catapult shouldn't do anything" (2026-11-17): the mod no longer moves the craft after release
  at all (a free-fall arc and a 3 g pull-up were tried and removed). The fault was the release
  point: the alignment reaches 650 m/s at chainage 5,384, where the track is still curving upward
  (22.8 degrees on its way to 25.8), so the rail rose into the craft's path. The sled now holds
  650 m/s for 278 m to the steepest point and releases there; from that point the track only falls
  away. Better fixed in the fit, so the acceleration ends at the top of the pull-up.
- Track colliders (resolved 2026-11-19). With the trough boxes in, every craft broke up just after
  the release; riding 5 m over the deck it survived, with ground contact flagged for 60 to 100 m.
  It looked as if the boxes acted 6 m higher than built. They do not. A probe in the mod
  (`ContactProbe.cs`) showed the game places the boxes exactly where the object is drawn, and the
  craft starts exactly where the mod puts it, 1.1 m over the wall tops. One physics step later it had
  turned 24 degrees nose down with no overlap anywhere, and the step after, its nose tip was in the
  right trough wall 20 m on. The cause is the physics engine's speculative contacts. KSA leaves a
  vehicle's speculative margin uncapped, so at 650 m/s every box within about 11 m gets a straight-line
  contact guess. The top edge at the rear of the next 6.2 m wall box ahead looks like a wall in the
  path, and the solver pushes the craft's lower side back. The same contacts set the terrain-contact
  flag, since `ConstraintSim.DetectTerrainContact` checks no depth. Part damage counts real overlap
  only (`PartContactLoad`). The fix is in `make_ksa_mod.py` (`drop_release_colliders`): the track keeps
  its boxes except on the release stretch, from 40 m before the release point to 700 m past it (548
  of 6,591 boxes). Before the release the craft is held "landed", which the game does not collide, and
  by 700 m it is well clear of the margin. `--no-track-colliders` drops all track boxes as before.
  Verified in KSA: no overlap, no contact flag, 123 m over the ground after 1 s, 3.4 km after 20 s.
- Collision view (`ColliderView.cs`): the "Show collisions" box in the Catapult window draws every
  station and track box within 1.5 km of the camera as a wire box. Boxes are grey, green for the object
  the game collides the flown craft with (the nearest launch-pad landmark within 300 m), and orange
  inside the craft's speculative reach. It also turns on the game's own drawing of the craft's
  colliders (`Program.DrawColliders`), marks real overlaps with red circles, and labels the craft
  "ground contact" while the game flags it. A test request with `colliders`
  (`ksa_static_test.sh --colliders`) switches it on. Known: with it on, KSA fell to about 8 frames a
  second near the rocket, although the mod's own drawing takes 1.7 ms a frame; the game's drawing of the
  rocket's 89 part colliders is the suspect, not measured. The owner set it aside (2026-11-19).
- "Can you deepen the foundations a bit": `--bury <m>` on the Blender build makes every footing,
  wall, plinth, embankment toe and road body reach that much further below the lowest ground under
  it. The game build uses `--bury 4` (the game's ground was up to 3.56 m off the 30 m sample).

## Known limits and untested points

- Tiling is fine by the code: StaticObjectRenderer creates its sampler with Repeat on every axis. Not yet seen in game.
- Primitive order: Blender's placeholder-material export writes no material names, so the tool
  assumes one primitive per used slot in slot order (it checks the count).
- Every landmark shows a label and a ground marker; 78 of them will crowd the map.
- KSA clears ground clutter only round the first four launch pads, and the game's own pads fill
  those slots. The mod clears it itself: see "Clearing the trees" below.
- Normal maps are OpenGL convention; the game's is unknown.
- No glow: the static-object shader declares an emissive texture and never reads it. Lenses carry
  their glow colour as plain colour.

## Clearing the trees (`src/LaunchCatapult/Clutter.cs`, 2026-11-17)

Owner: "clear the trees". The game's ground clutter (Earth ecotypes Grass, Shrub, Tree, SmallTree)
grew inside the station and along the track.

- `make_ksa_mod.py` writes `LaunchCatapultClear.txt`: each written object's glb seen from above,
  rasterized on a 10 m grid (edges sampled, large triangles filled, so long deck slabs and rails
  count, not only their vertices), one circle per occupied cell, radius = half the cell diagonal
  plus `CLEAR_MARGIN_M` (15 m), as latitude, longitude, radius. Object meters go to degrees on the
  model's flat map (111,320 m per degree, after undoing `horizontal_scale`). Test set: 3,856 circles
  (station 510). Whole manifest: 10,317.
- The mod clears per instance. Clutter is generated on the GPU, one candidate instance per sub-cell,
  16 x 16 per cell, cell = 16 object separations (Grass 23.2 m, Shrub 80 m, Tree 293 m, SmallTree
  480 m). The game has no CPU code that places instances (its only CPU positions are collision data
  read back near vessels, collideable ecotypes only), so `Clutter.InstanceDir` ports the shader's
  placement (`GroundClutterCommon.glsl`: hash, jitter, `GetCellInstanceDirection`). Every instance
  inside a circle gets its bit cleared in the game's own exclusion table
  (`GroundClutterPlacementData.ExcludeCell`) and the cell is queued for upload
  (`GroundClutterRenderer.QueueExclusionUpload`), the path a knocked-down tree takes. The generate
  shaders skip excluded instances and the cull shader hides already generated ones; physics skips
  them too. Offline estimate for the test set: about 422,000 grass slots in 2,140 cells, 36,000
  shrub slots in 270 cells, 2,700 tree slots in 46 cells, 970 small-tree slots in 26 cells. A slot
  is a place a plant may grow; most stay empty for other reasons.
- Kept applied: a postfix on `GroundClutterPlacementData.Reset` (loading a save empties the table)
  puts the bits back at once; a per-frame check of one bit per ecotype and of the renderer's
  identity catches the rest (clutter switched off and on builds a new renderer). The bits are
  computed once per ecotype and grid size.
- Saves: the game writes its whole exclusion table into every save (`CelestialSystemData`,
  `<GroundClutter>`, a base64 mask per cell) and in build 5901 reads none of it back
  (`GroundClutterRenderer.DeserializeSave` is empty). A postfix on
  `GroundClutterPlacementData.SerializeSave` takes the mod's bits back out first, so saves do not
  grow by about 2,500 cells and a later build that does read them cannot keep the site bare after
  the mod is removed. Knocked-down trees stay in the save as the game wrote them.
- Log line: `clutter clearing: N circles ...` with instances and cells per ecotype and the time it
  took. The first time the game reads collision data back on Earth (a vessel near trees), each
  collideable ecotype logs `placement check`: the GPU's positions against the port. Worst
  difference above 0.5 m is a warning: the port no longer matches the game build.

Untested, all of it in game. Not yet seen: that the trees and grass actually go; the placement
check's numbers (the port's vertical axis convention and hash are read from the shader, not
measured); the time the first frame takes (estimated tens of milliseconds); a save written and
reloaded with the mod on; clutter switched off and on in the settings. A craft already standing in
the site at load may keep invisible tree colliders for cells its physics loaded before the mod's
first frame, until it moves away.

## Lights that need mod code (`manifest.json`, `visual_aids`)

glTF cannot carry a material that changes with the viewing angle or with time, so three kinds of
light are exported as plain white emissive lenses plus data:

- `papi`: the four approach-slope units. Each has `lat`, `lon`, `elev_m`, `setting_deg`, `runway`
  and `unit` (A is furthest from the runway, D nearest). Show red when the viewer's elevation angle
  from the unit is below `setting_deg` and white above it, with about 3 arc minutes of transition,
  visible only from the approach side (`approach_bearing_deg` is the landing direction).
- `approach_flashers`: `period_s` 0.5 and a `phase` from 0 to 1. A flasher is lit for a short
  moment at time = (phase + n) x period, which runs the flash towards the threshold.
- `threshold_flashers`: the two units either side of the threshold, flashing together.

In the .blend the same lights already work: the PAPI lens materials read the view direction and the
flasher materials are driven by the scene frame (press play).

## Fitting to the game's own ground (2026-11-16)

KSA's Earth is a 4096-pixel cube map (1.5 to 3 km per pixel) plus procedural modifiers added in code, and other mods shift it again (OblateEarth, EarthCoastFix). The ground the player sees can only be read from the running game.

    ./tools/ksa_terrain.sh            # builds and installs src/LaunchCatapult, launches KSA, samples, closes it

writes `data/sites/kilimanjaro_ksa.npz` in the layout of the Copernicus file (60 km square, 30 m, heights above sea level). The site key `kilimanjaro_ksa` then runs through the same tools:

    python tools/align_fit.py kilimanjaro_ksa --headings 70 110 --sag-g 2 --crest-g 1 --release-min-deg 20 --decel-g 8 --exit-mps 650 --accel-g 4 --min-release-m 5000
    python tools/airfield_fit.py --site kilimanjaro_ksa --fit <the _rel5000 result>
    python tools/airfield_fit.py --refit --site kilimanjaro_ksa
    blender ... build_concept.py -- --site kilimanjaro_ksa --fit <the _rel5000 result> --name v650 --marshal north --bury 4
    python tools/road_fit.py --site kilimanjaro_ksa --name v650 --plot
    (build again)

On the vanilla terrain of KSA 2026.11 (since 2026-11-17) the road takes these settings:

    python tools/road_fit.py --site kilimanjaro_ksa --name v650 --max-fill 60 --fill-step 6 --k-fill 0.08 --turn-cost 60 --plot

Airfield and link road on the vanilla terrain (2026-11-19, owner: "start building things like the
airfield and roadway"):

- Airfield: the closest site stays (`airfield_kilimanjaro_ksa.json`, first entry): runway 13/31 at
  3,680 m, 8.8 km from the station and 75 m below it. The vanilla ground is rough at this scale all
  round the mountain. With `--max-drop 1500` the best site lies 1,350 m below the station and still
  averages 36 m of fill. The chosen one averages 49 m, so 3,900 of the runway's 4,200 m stand on
  columns, the tallest 164 m. Its approach light bars are left out because the ground is more than
  45 m below them.
- Link road, `tools/road_fit.py`. The first search found no way off the runway. Its candidate exits
  stood every 300 m, and the runway's only embankment stretch (u 1,440 to 1,710 m) fell between two
  of them. They now stand every gap between edge lights that is 120 or 180 m past a distance sign, on
  both sides of the runway (`r_side`). The search then needed fill up to 60 m to cross the gullies
  (`--max-fill`). With the old fill weight it looped back on itself to avoid fill that cannot be
  avoided here; `--k-fill 0.08 --turn-cost 60` gives a straight 9 km. Other changes: the station exit
  is chosen with a 0.5 m-of-fill-per-degree charge for pointing away from the runway (the least-fill
  exit pointed 80 degrees away and hooked round at a 22 m radius), runway exits may leave up to 40
  degrees off square, and the ends are held straight for 60 m, not 100 m, before the smoothing
  (100 m packed the turn off the runway into a 34 m radius). Result: 9.04 km, 62 m of climb, 6 % at
  most, 71 m tightest radius, no cut.
- Road bridges, `blender/road.py`. Fill deeper than 15 m becomes a bridge, the runway's rule: a
  concrete box girder (three webs, bottom slab) under a 0.35 m deck slab, 0.8 m parapets, piers about
  every 30 m with a crosshead on two columns, each column on a footing below the lowest ground round
  it and thicker as it gets taller. Embankment shorter than 30 m between bridges joins them, and a
  bridge shorter than 30 m stays embankment. An abutment wall closes the fill where a bridge meets
  an embankment. Result: 11 bridges, 7,191 m, 235 piers, the tallest 100 m. The rest is embankment no
  deeper than 14.7 m, 82 % with 2:1 earth banks. The pavement colliders are the same on a bridge.
- Export: 75 objects (station, three platforms, 24 track pieces, 14 runway pieces, the apron, 31
  road pieces), 2.7 million triangles, 7,703 box colliders, 15,194 clutter-clearing circles.

30 degree release (2026-11-19, owner: "30 degrees seems more reasonable"; 45 needed towers near 3 km):
built from `align_results_v650_a4g_sag2g_crest1g_rmin30_dec8g_hdg70-110_rel5000.json` with
`--release-min-deg 30`. Station -3.08793, 37.28178 at 3,656 m (420 m south-west of the 24 degree one,
95 m lower), heading 72, release 5,329 m at 29.9 degrees, tallest support 160 m. The rougher pad
raises the station's tallest border wall from 95 to 181 m and the manoeuvring deck's from 78 to
129 m. The airfield stays. Road re-fitted with the vanilla settings above: 9.63 km, 6 % max, 71 m
radius, 9 bridges, tallest pier 62 m. In-game test: released at 30.1 degrees, 650 m/s, 5,347 m.

What came out: the game's Kilimanjaro is 833 to 6,040 m in that square, and under the Copernicus route its ground was 349 m higher on average (245 m lower to 620 m higher). No sideways shift improves the match, so the model was fitted afresh. Route A: station 3,725 m, release 5,282 m at 22.8 degrees, heading 80, tallest support 66 m. Runway 13/31 at 3,602 m, 8 km from the station. `--marshal north` puts the manoeuvring deck on the station's north edge, towards the runway (owner's call): the south side falls 100 to 200 m there. Link road 10.2 km.

`align_fit.py` writes one result file per set of limits and merges sites into it; the Copernicus result for the same limits is `align_results_v650_..._hdg70-110.json`, the game's is the `_rel5000` file.

The export for this build is in `export_kilimanjaro_ksa/`; "Into the game" above covers the rest. Still to do: the first in-game load (`tools/ksa_static_test.sh`), then lights that work without emission, and the landmark clutter.

## The runway as a launch site (2026-11-23)

Owner: "make the runway that is in the catapult mod usable", with the launch point "at the
intersection of the hangar road and the runway, so if a craft faces backwards it can still take off".

- `src/LaunchCatapult/Runway.cs` adds the launch site **Kilimanjaro Runway** on the runway's centre
  line at the apron taxiway's station (u = -1,320 m of the layout: 780 m of runway behind the nose,
  3,420 m ahead). The empty static object `LC_RunwaySite` (written by `tools/make_ksa_mod.py`, 40 m
  footprint) carries the SurfaceHeight that lifts the game's spawn from the raw ground to the deck,
  as `LC_LaunchSite` does for the sled. The deck's height is read from the runway pieces' own
  collision shapes by a ray from above (39.74 m over the raw ground there on the first run).
- A craft whose first frame is within 40 m of that point is laid down once: nose along the runway
  toward the long end, wheels down, 0.15 m over the deck, at rest. Up and forward come from the
  craft's ProcAeroParts gear parts (their legs and rolling direction, whatever axis the craft was
  built along); with no such gear, -Z goes down and +X is the nose, as on the sled. One write, then
  the mod leaves the craft alone.
- `src/LaunchCatapult/SiteExtras.cs` skips the on-screen label of every landmark whose key starts
  with `LC_` (the facility's 77 pieces). The two launch sites keep theirs.
- Tested with ProcAeroParts' in-game gear test at the site
  (`GEAR_LOCATION="-3.015626809,37.226804635" bash tools/scenario_ksa.sh GearPodTest1` in the
  ProcAeroParts repo): laid down on the deck, then drop, retract, extend, taxi, 0.31 g braking and
  the steering turn all pass on the runway. That test now warps the clock 12 hours first when the Sun
  is down at its place; the mods themselves never change the clock.

Open: the owner reports trees floating at the site and suspects a height correction; not looked into
yet (which trees, how high, and where is not known).

## Runway colliders follow the crown (2026-11-23)

The runway falls 1.5 % from its centre line (`CROWN` in `blender/airfield.py`), and its collider was
one flat box per 30 m bay at the crown's mean height: 0.30 m under the pavement on the centre line,
0.30 m over it at the 40 m edge. A craft's wheels stood 0.3 m into the visible runway. Each bay now
has two boxes, one per side of the centre line, tilted with the fall, tops on the pavement.
`blender/airfield.py` writes them on a fresh export (edited, not yet run in Blender);
`python tools/crown_colliders.py` makes the same change to the exported
`src/LaunchCatapult/LaunchCatapultAssets.xml` (218 boxes became 436; safe to run twice). In the game
the test craft now rests 0.29 m higher on the centre line (41.48 m over the height map, was 41.19).
The taxiway, apron and turn-pad boxes are unchanged: flat boxes on surfaces taken as flat.

## Launch sites added at run time must be entered in the body's lookup (2026-11-23)

The game's launch code finds the chosen site with `Celestial.GetLocation(key)`, which reads
`CelestialTemplate._locationLookup`, a table filled once when the body's data loads. A landmark that
is only added to `Locations` shows in the site list but is not found by name. `StaticSites.Register`
now enters every landmark the mod adds (the pieces, the sled's site, the runway's site) by reflection.
Found when the owner reported the Kilimanjaro pad "placed in the center of the earth"; whether that
symptom was this fault is not proven, but with it `GEAR_LOCATION="site:Kilimanjaro_Runway"` in
ProcAeroParts' test now finds the site and the craft is spawned on the deck and laid down. `Runway.cs`
also refuses to write a pose that is not a number and logs the craft's axes when it lays one down.
