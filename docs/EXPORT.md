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
  so every object carries colliders out to 250 m from its anchor and neighbours overlap. That covered
  an object's own family only (runway pieces carried runway boxes, not the taxiway's); since
  2026-12-04 `tools/fit_colliders.py` gives every box to every piece that can be the nearest. See
  "Collision on everything that is drawn" below.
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

## Wide texture sets (2026-12-05)

The game's static-object shader takes position, normal and one UV, three textures per material and a repeating
sampler, and nothing else: no vertex colours, no second texture, no noise. A repeat can only be taken out in
the texture. `tools/make_wide_textures.py` does that for the sets in its `SETS` table: it writes
`assets/textures/wide/<Set>_{Color,NormalGL,Roughness}.png`, each over K x K of the set's tiles with no part a
copy of another, and `assets/textures/wide.json` ({set: K}). Its docstring has the method.

Everything reads wide.json, and a set not in it is used as it came:

| Who | What it does |
|---|---|
| `blender/build_concept.py` `_image`, `tex_material`, `terrain_tex_material` | the wide picture at K times the tile; `MATINFO` keeps the tile itself |
| `tools/make_export_textures.py` `bake` | reads the wide set, writes it at twice the size, puts `wide: K` in `Textures/index.json` |
| `tools/make_ksa_mod.py` | after baking, `wide_uv.apply_all`: texture coordinates divided by K |
| `tools/make_cape_mod.py` | divides by tile and by K |
| `tools/wide_uv.py` (run alone) | bakes the textures again and fixes the Kilimanjaro meshes in place, without a new export; touches neither `LaunchCatapultAssets.xml` nor the hulls |

A mesh file remembers the K applied to it, so any of these can be run twice. To change K or the look: edit
`SETS`, then

    python tools/make_wide_textures.py --sheet <folder for before-and-after pictures>
    python tools/wide_uv.py
    python tools/make_cape_mod.py && python tools/check_cape_mod.py
    ./tools/deploy.sh

A Blender scene built before a set was made wide keeps its old materials (`tex_material` returns a material
that exists); swap the image and divide the Mapping node's scale by K, or build into a new file.
`export_cache/before_wide_2026-12-05/` has the textures and Kilimanjaro meshes from before.

## A second site: the Cape airfield (2026-12-05)

The Cape airfield does not come through `export_ksa.py` and `make_ksa_mod.py`. `tools/make_cape_mod.py`
writes its own assets file (`LaunchCatapultCape.xml`, second in `mod.toml`), its own sites, spawns and
clearing files (`LaunchCatapultCape*.txt`) and `Meshes/LC_Cape_*.glb`, which `make_ksa_mod.py` leaves alone.
`StaticSites.cs` and `Clutter.cs` read the Cape's sites and circles after the Kilimanjaro facility's, and
`Cape.cs` makes its launch sites. `CAPE_AIRFIELD.md`, "In the game: the placeholder", has what was learned
about the game doing it.

Since the evening of 2026-12-05 the exporter no longer builds anything itself. `blender/cape_airfield.py
--dump export_cape_c` writes `model.npz` (triangles by material, with normals and texture coordinates in
metres) and `model.json` (collision boxes as top-face centre, axes, sizes; launch sites; clearing circles;
each material's tile size), and `tools/make_cape_mod.py` only cuts that into squares. Three things it does
that the Kilimanjaro export does not need: it stops if the model uses a material `LaunchCatapultAssets.xml`
does not have; it takes whole repeats off each triangle's texture coordinates (the model is drawn in site
coordinates, up to 2 km from the origin, and a 0.5 m tile would otherwise put them near 4,000); and it cuts
every mesh into parts of 21,845 triangles so indices fit 16 bits. `tools/check_cape_mod.py` reads the game
files back and compares box tops with the drawn pavement; run it after every export.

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

## The lights at night (`src/LaunchCatapult/Lights.cs`, `LightPoints.cs`, 2026-12-04)

Owner: "add the lights to the kilimanjaro facility? runway roads and catapult? as well as flood
lights around the facility".

The site already has 1,613 modelled lenses. `tools/make_ksa_lights.py --export export_kilimanjaro_ksa`
cuts them out of the exported meshes into `src/LaunchCatapult/LaunchCatapultLights.txt` (place in the
object, facing, kind, colour; its header says how a lens's shape gives its kind). Run it again after
every export, then `./tools/deploy.sh`. A new pole in the model lights up with no code change.

In the game, once the Sun is under 4 degrees (fully on at -1):

- **A glow at every lens**, drawn by the mod in the game's main pass (`LightPoints.cs`: its own two
  shaders, compiled from strings at first use, depth-tested against the scene, added to the picture).
  Inset lights are seen only from the side they face, so the threshold is green from the approach and
  the runway end red from the runway. The PAPI turns from red to white at each unit's setting angle
  and is seen only from the approach. The threshold flashers, the guard lights and the beacon run on
  the clock. `dotnet run -c Release --project tools/ShaderCheck` compiles the shaders without the game.
- **Real game lights** for the 123 floodlights, street lights and walkway lights, and for wall lamps:
  one each within 900 m of the camera, and one wide light for each group of lamps (a mast, a stretch
  of walkway) farther out. The game lights the ground itself with only its 8 strongest lights.

`lights` is a KsaBridge command: it reads the state and sets any number in `Lights.Tune` in a running
game (`Force` 1 switches the lights on in daylight). First seen in the game 2026-12-04: the runway
reads as a runway from a few hundred metres up, and the hangar and one other building are lit by
their floodlights.

Not done, not checked:

- The link road has lights only at its two gates (9 street lights). Lights along its 17 km need poles
  in `blender/road.py`, a new export and the list tool. The same goes for any new mast.
- Not looked at in the game yet: the apron's and the station's floodlights from near to, the track's
  obstruction lights, the PAPI's colours on an approach, the flashers, the change at dusk and the cost
  in frame time. The strengths in `Lights.Tune` are first guesses apart from `Gain` and `MinPx`.
- A light's glow is hidden when the middle of its lens is hidden. A lens seen through a railing blinks.

With the Moonlight mod (`..\Moonlight`, 2026-12-04) the picture's exposure is 3 times higher at night. The
glows are drawn that much weaker (`Lights.Tune.EyeComp`), so a lamp looks the same with or without it. The
real lights are not turned down: lit ground is brighter to eyes used to the dark.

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

The export for this build is in `export_kilimanjaro_ksa/`; "Into the game" above covers the rest. Still to do: the first in-game load (`tools/ksa_static_test.sh`), and the landmark clutter. The lights work since 2026-12-04, see "The lights at night".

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

## Collision on everything that is drawn, and open joints (2026-12-04)

The owner: "there's some walls that stop the player from rolling off the runway into the hanger or the
roadway to the electronic catapult, can you make it so the road is seamless between them? also make
sure all of the kilimanjaro facility has collisions set up."

Four tools now run at the end of `tools/make_ksa_mod.py`, in this order (`--no-fixes` skips them). Each
works on the files in `src/LaunchCatapult/`, says in its header what it does, and does nothing on a
second run. `blender/airfield.py` has the same fixes for a fresh export, **edited but not yet run in
Blender**.

| Tool | What it mends |
|---|---|
| `crown_colliders.py` | The runway's boxes follow its crown (2026-11-23, above). It now refuses a file `fit_colliders.py` has fitted: that tool renames every box, so the "already split" mark is gone, and a second crowning tilted the halves twice. |
| `open_taxiway_mouth.py` | The wall. The runway's 1.1 m deck parapet ran straight across the mouth of the apron taxiway (`deck_bay` drew it with no gap). It is cut out over 70.6 m and the cut ends are capped. Behind it was a step: the taxiway's end was drawn level, but the runway climbs 1.5 % along its length, so across the 70 m mouth the taxiway stood up to 0.46 m above or below the runway's edge. The apron mesh is warped over the 45 m flare so its end lies on the edge. |
| `flush_hangar_door.py` | The hangar's floor slab stood 0.15 m above the apron and the door rail 0.30 m, across the whole doorway. Both are now 2 to 3 cm. Neither had a box. |
| `fit_colliders.py` | Everything about the boxes. See below. |
| `hull_colliders.py` | Last of all: convex hulls in place of the boxes of tapered solids (2026-12-05, below). |

`tools/make_ksa_lights.py` moves the apron taxiway's lights with the warp (it reads the export, which
still has the level taxiway). Run it after `make_ksa_mod.py`.

The link road's mouth on the runway and the road's joints with the manoeuvring deck and the station
had no wall: the runway's kerb already stops at the road (`runway_gap_u`).

### What `fit_colliders.py` does

It compares each piece's drawn mesh with the boxes on a 0.5 m grid, looking straight down
(`tools/facility.py`, cached in `export_cache/surfaces/`), and rewrites the boxes:

1. **Platforms are solid.** A platform was a 0.6 m slab on walls with no collision, so a craft flew
   through the wall and under the deck. The deck box of the station, manoeuvring deck, power plant,
   SMES ring, control centre and apron now reaches down to the lowest point of the piece's mesh
   (23 to 140 m).
2. **Floor boxes lie on the drawn ground.** 194 floor boxes were more than 4 cm off it and were laid
   again as 855 (a plane fitted to the drawn surface, cut in two wherever one plane does not fit within
   3 cm). The worst: the link road's first 60 m, 0.1 to 0.4 m above its boxes; the turn pads at the
   runway's ends, 0.2 to 1 m above theirs; the power plant's yard, 8 to 20 cm. Track boxes are never
   touched.
3. **Buildings have shapes.** Whatever stands more than 1.2 m above the collision surface and is at
   least 2 m across gets boxes on a 1 m grid, up to its drawn top: 1,687 boxes for the station's hall
   and tanks, the power plant, the SMES ring, the control centre and the apron's buildings. Thin things
   (posts, rails, fences, pipes, parapets, kerbs) got none from this pass; since 2026-12-05 they have
   boxes of their own, see "A box for every object" below. Nothing is added within 8 m of a track box
   or within 30 m of the sled's path.
4. **Pavement with no box gets one.** 3,498 m2: the taxiway's flare (1,274 m2, it had a 30 m box in a
   70 m mouth), the road's mouth and the insides of its bends, strips along platform edges, and low
   pads (tank pads, plinths) up to 1.2 m high and at least 2.5 m across.
5. **Every piece carries what a craft near it can touch.** The game collides a craft's body with ONE
   static object, the pad whose anchor is nearest (`ConstraintSim.UpdateStaticObjectCollider`). On the
   taxiway's upper half the nearest anchor is the runway's, which had no taxiway box, so a craft's body
   met nothing there; the same at the road's mouth and over large parts of the station and manoeuvring
   decks: 25,842 m2 of pavement in all. Each box now goes to every piece whose anchor is the nearest, or
   within 60 m of the nearest, anywhere on the box's top. (ProcAeroParts' wheels were never affected:
   `PadSurface` casts rays at every pad in reach.)

5,502 different boxes became 10,363 (7,318 became 16,687 with the copies). The most in one piece went
from 298 to 1,163 (the station). The game builds a `BigCompound`, a tree, per static object, so the
number costs little. Boxes the tool made are keyed `Fit`, `Cov` and `Bldg` in the assets file.

### Measured (`python tools/check_colliders.py`, areas in m2 over 827,839 m2 of drawn pavement)

| | before | after |
|---|---|---|
| pavement with no box within 8 cm | 31,443 | 6,141 |
| pavement where the piece the game would use has no box | 25,842 | 0 |
| pavement with a box more than 30 cm above it | 2,639 | 3,920 |
| boxes in the sled's corridor that are not the track's own | 0 | 0 |

What is left of the first row is not pavement: tops of kerbs, parapets and bund walls, and 3,400 m2 of
low concrete beside the road's mouth. The third row grew because a building's boxes are cut on a 1 m
grid and overhang the pavement beside its walls by up to about 0.7 m. At the taxiway's mouth the box
tops are within 3 cm of the drawn pavement (95 % within 1.7 cm) and step by at most 4 cm from one to
the next.

### In the game (KsaBridge, 2026-12-04, two small-window launches)

- Pictures: the parapet is gone from the taxiway's mouth and the taxiway meets the runway
  (`ksa_20261204_141004`, `_141102`); the road's mouth (`_141117`); the hangar's doorway from inside,
  floor level with the apron (`_141954`). All in `Documents\My Games\Kitten Space Agency\exports\screenshots\`.
- A craft with its gear up, dropped on the taxiway's flare 4 m off the runway's edge, came to rest on
  it (1.25 m over the deck, "Landed"). The same on the road's mouth. Both places had no box for a
  craft's body before.
- The same craft dropped on the station hall's roof came to rest on the roof (`_141314`).
- A craft spawned at "Kilimanjaro Catapult" sits on the sled, level, heading 72 (`_142049`).
- `LaunchCatapult.log`: 77 static sites placed, no errors.

### Not done, and known

- **No craft was driven across a joint.** The bridge could not steer the test craft on the ground. The
  joints are measured offline and looked at; the owner should roll across them.
- **The sled launch was not flown** with the new boxes (`./tools/ksa_static_test.sh --sled` takes the
  screen, so it waits for the owner). `check_colliders.py` finds no box made by the fit from 0.5 to 40 m
  above the guideway.
- **Thin things had no collision.** Done 2026-12-05, see "A box for every object".
- **Embankment slopes have no collision**: the banks of the runway and of the road. A craft that leaves
  the pavement there falls through the drawn bank to the game's ground inside it. Covering them would
  about double the number of boxes.
- **The game's ground came through the runway** near the link road's junction. Fixed the same day: see
  "Pavement lifted clear of the game's ground" below.
- **A craft put inside a platform is thrown out.** The decks are solid now. A bridge spawn 7.7 m under
  the apron's surface was ejected upwards. The game's own sites put a craft above the deck, so only a
  test that names a wrong height meets this.
- Nothing under a roof is seen by these tools: they look straight down. The hangar is open because its
  boxes were written by hand as three walls and a roof (`blender/airfield.py`).
- **More of it to CoACD.** The owner, 2026-12-05, after looking in the game: "roll fix and collisions look good
  for the most part, though i think a lot of things should get coacd", then "can you schedule the CoACD to
  run on the whole thing at 2am?". See "CoACD over everything" below.
- `tools/fit_colliders.py --again` refits a fitted file and adds a few tiles each time; the normal
  route is a fresh `make_ksa_mod.py`.

### A box for every object (2026-12-05)

The owner: "can you work some more on collisions? basically every mesh needs one unless it's a small object,
for example the flood light can use a single cube for the pole and a single cube for the lights. most
cylinders can be cubes." Until then columns, footings, girders, parapets, posts, masts and trusses had none.

`tools/fit_colliders.py` has a sixth pass, `objects()`, with the box fitting in `tools/object_colliders.py`:

- **What counts as having no shape.** Every triangle whose middle is not inside an existing box, or within
  0.3 m of one. Left out as before: what is within 8 m of a track box or within 30 m of the sled's path. New
  exception: what is drawn more than 4 m under the sled's path is taken (piers and trusses under the guideway).
- **What an object is.** For solid materials, each connected part of the mesh (corners welded at 1 mm): a
  column, a footing, a length of parapet. For thin steel (`LATTICE` in the tool: handrail, painted and
  galvanized steel, grating, signs, lights), whatever stands within 1 m of each other: a handrail's posts and
  rails are one object, a flood light is one object.
- **Small objects get none.** Largest size under 1 m (`SMALL`).
- **The boxes.** Oriented boxes. The object is put on a 0.25 m grid in its own frame, closed outlines are
  filled (a column drawn as a tube is solid), and the box is cut in two where that saves most, until each part
  fills 60 % of its box. A flood light comes out as a pole box and a head box. A round column is one square box.
- **Joined.** Boxes in one line or one plane are joined when the box round them holds under 15 % of air.
- **Decks first.** Before the pass, the floor boxes of the runway and the link road are deepened to take in the
  girders under them (`decks()`). The depth is the MEDIAN underside found within 12 m under the box, measured
  per half-metre cell. It was the lowest underside at first, and the owner found those floors too tall: "it's
  better to have too little collision than too much generally speaking." Runway floors are now 3.5 m deep
  (were 9.7), link-road floors up to 5.4 m. Without this step every girder got its own box, 1,700 for one
  runway piece.
- **Two rules afterwards (`tidy()`).** No object box may hold a point of the sled's corridor: 4 were taken out.
  None may stand over open pavement, meaning pavement more than 1 m from anything drawn above it: 53 were
  lowered under the road and 1 taken out. The link road runs on walled fill in places, and the box round the
  fill stood up to 2.4 m over the road.

`python tools/fit_colliders.py --objects` adds the pass to a file fitted before it existed, `--tidy` applies the
two rules again, `--no-objects` leaves the pass out of a fresh fit. A full run takes about 25 minutes at low
priority.

Measured (`python tools/check_colliders.py`, which has a new column `unseen` for boxes over open pavement):

| | before | after |
|---|---|---|
| different boxes | 10,488 | 27,284 (16,796 of them objects) |
| with the copies given to neighbours | 16,904 | 39,123 |
| most in one piece | 1,163 (Station) | 1,883 (Station) |
| `tall`: drawn things with no box, m2 | 139,473 | 23,363 |
| `no box`: pavement with no box, m2 | 6,684 | 5,416 |
| `unseen`: box over open pavement, m2 | 1,340 | 1,358 |
| sled corridor | clear | clear |

Known, and left: `LinkRoad_00` gained 78 m2 of `unseen` (its mouth is buried in the knoll, none of it is road
anyone drives). The 23,363 m2 still `tall` is small things, what is near the sled's path, and tops of objects
whose box was lowered. The sled launch has not been flown with these boxes. In the game (2026-12-05, the first
run's 37,183 boxes): loaded in 39 s, the mod's log clean, a jet stood and rolled 300 m at 17 m/s with no bumps,
75 to 82 frames a second with the collision view on. The table is the second run, with the shallower decks.

### Convex hulls where a box is the wrong shape (2026-12-05)

`tools/hull_colliders.py`, run LAST (`fit_colliders.py` refuses a file that holds hulls). The owner asked
whether a few hulls beat hundreds of boxes and named CoACD. A solid part of a piece's mesh becomes one convex
hull when it is convex, is a closed solid whose volume fills its hull, is not box-shaped, and already had object
boxes in it. Those boxes are taken out. Tapered buttresses are the case: 1,052 hulls (1,656 with the copies, in
25 pieces) replace 2,216 boxes, leaving 35,778 boxes with their copies. `--coacd` adds 146 more, below.

- The hulls are meshes in `Meshes/<piece>_Col.glb`, listed as `<MeshAtlas ... HostOnly="true" />`, and each
  collider is `<ConvexHull><Mesh Ref=".."/></ConvexHull>`, the stock parts' own layout
  (`Content/Core/CoreCommandAAssets.xml`).
- The game takes them on a static object. Loaded in 30 s with no error; over a buttress whose nearest box was
  32 m lower the ray test read the hull's top (telemetry `deck_m`). A craft resting on one has not been seen yet.
- "Show collisions" draws hulls in blue (`ColliderView.cs`, which now needs `Brutal.Render.Mesh.dll`).
- `check_colliders.py` does not see hulls; its `tall` counts what they cover as bare.
- Trap paid for: "nearly all of the surface lies on the hull" passes anything flat and bent. A curved kerb's top
  and bottom lie on its hull's top and bottom, and the hull is a slab over the inside of the bend. The first run
  made 44 such hulls on the link road, 200,000 m2 of plan over air and 82,000 m2 standing on open pavement.
  Now the part's volume must fill 88 % of the hull, and every hull's top is measured against the drawn surface
  (`clear()`): after that, 3 m2 over air in all, none on pavement, none in the sled's corridor.
- `--coacd` runs CoACD (`pip install coacd`, https://github.com/SarahWeiii/CoACD) on parts that are not convex
  and have eight or more boxes in their bounds. Every hull it gives goes through the same checks, and what
  stands is kept only when it is under half as many hulls as the boxes inside them. Run 2026-12-05 over the
  whole facility: 39 parts decomposed, 146 hulls, 910 boxes taken out. With the convex ones that is 1,198 hulls
  (1,912 with the copies, in 43 pieces) and 34,611 boxes with their copies. Measured afterwards: 680 m2 of
  65,419 m2 of hull plan over nothing drawn, no hull over 10 % air, 6 m2 on open pavement. Not seen in the game.
  - CoACD's threshold is a share of the part's size (`FINE`, 0.03). On a 280 m part the default 0.08 allows
    20 m, and a curved kerb came back as one hull. Its finest is 0.01, so long thin curved things stay boxes.
  - A hull whose top is the pavement is a deck with its girders. It is not made (`FLOOR`): that is the deep
    floor the owner found too tall.
  - **The game can refuse a sound hull, and one refusal stops it while loading.** Two CoACD hulls on
    `LC_Track_14` (30 and 42 corners, some bunched close together, 41 m3) gave "collision mesh .. has no volume.
    It needs to be a closed, non-degenerate solid" from `ConvexHullColliderTemplate.EnsureBaseHull`: the physics
    library's hull builder answered false. `tools/hullcheck/` is a few lines of C# that call that same library
    the same way. `hull_colliders.py` puts every copy of every hull through it before writing; a refused one is
    tried with 16 corners, then 8, then left out. Both passed with 16.
  - A convex part must have an object box INSIDE its hull, not only inside its bounds. Without that a second
    run made 68 hulls twice, and the first run had made 187 hulls for parts the fit had left bare on purpose.
    Final count 2026-12-05: 1,011 hulls (865 convex, 146 CoACD), 1,635 with the copies, in 43 pieces; 3,128
    boxes taken out, 34,609 left with their copies. Loaded in the game in 30 s with no error.
  - It is slow: 30 to 70 s a part, about 50 minutes for the facility at low priority. Running it again keeps
    the hulls already in the `_Col.glb` files and only looks for more.

#### CoACD over everything (scheduled for 2026-12-06, 02:00)

`hull_colliders.py --coacd-all` is `--coacd` without its two economies: every part that is not convex and has
even one object box is tried (1,623 parts, counted 2026-12-05, against 297), and the hulls that pass the checks
are kept however many they are, so long as they hold a box. The checks stay: clear of the sled's corridor, no
more than what is drawn, no hull whose top is pavement. So does the 3 m floor on size (38,320 smaller parts stay
boxes) and the rule that a part the fit left without a box stays bare. `--piece NAME` takes pieces by exact
name (`--only LC_Track_1` also takes `LC_Track_10` to `19`).

Tried on three pieces without writing: the Control Centre gave nothing (1 part, 8 hulls, none passed), the
Power Plant 3 hulls for 1 box, `LC_LinkRoad_05` 40 hulls for 41 boxes (32 parts, 147 hulls made, 116 passed,
7.6 minutes). About 14 s a part: seven hours for the facility.

`tools/coacd_night.sh` is the unattended run: it copies the assets file and the `_Col.glb` files to
`export_cache/coacd_night/before_<stamp>/`, runs the tool one piece at a time (a part CoACD crashes on costs
that piece, not the night), stops starting pieces after nine hours, then runs `check_colliders.py`. Its log is
`export_cache/coacd_night/<stamp>.log` and its last line says how it ended. **It does not deploy.**
`tools/coacd_night.ps1` starts it and keeps the PC awake (it sleeps after an hour idle). The Windows scheduled
task "LaunchCatapult CoACD night" runs that once at 02:00 on 2026-12-06, waking the PC; delete the task
afterwards. `--dry` (`-Dry`) is one small piece with nothing written, and was run through the scheduler once.

To undo a night: copy the assets file and the `_Col.glb` files back from the `before_` folder, and delete any
`Meshes/*_Col.glb` that folder does not hold.

**How the night went (2026-12-06, 02:00 to 09:45).** All 77 pieces done, none failed, none left unstarted. Log:
`export_cache/coacd_night/2026-12-06_0200.log`; the files as they were: `export_cache/coacd_night/before_2026-12-06_0200/`.

| | before the night | after |
|---|---|---|
| hulls | 1,011 | 3,270 (4,530 with the copies, in 69 pieces) |
| different boxes | 27,284 | 21,369 (31,081 with the copies) |
| most boxes in one piece | 1,883 (Station) | 1,344 (Track_00) |
| `_Col.glb` files | 43, 2.3 MB | 69, 12 MB |
| sled corridor | clear | clear |

CoACD was given 1,612 parts and made 5,424 hulls; 4,334 passed the checks (drawn, clear of the sled) and the rest
were dropped, their boxes kept. The game's physics refused one hull (`LC_Track_00`, part 1020); the script made it
again with 16 corners and that one was taken. `check_colliders.py` reads boxes only, so its `tall` (51,993 m2,
from 23,363) and `no box` (5,552 m2, from 5,416) rose. The likely reason is hulls standing where boxes were
taken out; that was not checked hull by hull. `unseen` is 1,356 m2 (1,358) and `body` is 0. No mesh was changed for CoACD: nothing failed that a changed mesh would mend.
**Not deployed and not seen in the game.** Next: `./tools/deploy.sh`, load the game, read the mod's log, and roll
a jet along the link road and the apron. Then delete the scheduled task "LaunchCatapult CoACD night".

Traps paid for, all in `object_colliders.py`:

- A ring of sampled surface points has cells missing all the way up, because the judging grid is turned against
  the sampling grid. One gap let the air out of a 92 m column and it came out as four plates. The outline is
  thickened by a cell before it is judged closed.
- Closing with a large element does not close a small gap in a thin line. It only closes gaps between bulky things.
- A solid cut in two is two open shells unless each half is given a lid at the cut. Without lids a 176 m
  buttress under the Station became 116 boxes; with them, 5.
- Joining judged pair by pair snowballs: 4,898 boxes of the Station became one box 337 m long, 15 % of air at a
  time. Each joined box now carries the sum of the volumes that went into it.
- A fence round a yard is a closed outline. Filling it laid one box over the whole apron. Only outlines up to
  150 m2 are filled (`HOLE`).

### Pavement lifted clear of the game's ground (2026-12-04)

The owner: "can you fix the runway terrain bump at the end?" The grass patch on the runway's threshold at the
link road's junction was the game's ground standing above the pavement. A mod cannot cut that ground at run
time (`research_notes/KSA terrain holes/code_findings.md`, sections 1 and 7), so the pavement goes up.

- `src/LaunchCatapult/CatapultMod.cs` answers a second request, `logs/launchcatapult_points_request.txt`
  ("name file"): the ground at a list of points, not a square grid. 965,186 points take two seconds.
- `tools/terrain_clearance.py ask` (game running and loaded) asks for the ground under every square metre of
  pavement of every piece; `read` keeps the answer in `data/sites/pavement_ground_kilimanjaro_ksa.npz` (not in
  git, like the other ground samples) and prints where the ground is above the pavement.
- `tools/lift_over_ground.py` lifts every mesh in reach so the pavement of the runway and of the link road
  ends at least 0.30 m above the ground. The runway's lift falls away at 0.3 %, smoothed over 50 m so its crest
  has a radius of about 21 km. The link road's falls away at 1.5 %, smoothed over 20 m (radius about 1.7 km, a
  twentieth of a craft's weight at 30 m/s). One field for every piece, feet and toes more than 2.5 m under the
  pavement left where they are.
  It lifts and tilts the boxes of the assets file the same way (a line in the file's head says so) and never
  moves track pieces. It runs in `make_ksa_mod.py` after `flush_hangar_door.py` and before `fit_colliders.py`.
  The lift is kept in `data/sites/pavement_lift_kilimanjaro_ksa.npz`; `make_ksa_lights.py` moves the lights
  by it. `--dry` writes nothing. A second run finds nothing to do.

**Measured.** One knoll under `Airfield_Runway_12`, 47 m from its anchor (-3.032480, 37.246978): the ground was
above the runway over 697 m2, by up to 2.11 m, far more than the 0.1 m read at one point earlier that day. The
30 m sample the runway was sited on steps over it.

**Done.** Lift of up to 2.42 m, reaching about 1 km: `Airfield_Runway_09` to `_13` (0.45, 1.35, 2.25, 2.42,
1.98 m) and `LinkRoad_00` to `_03` (2.39, 1.69, 0.82, 0.01 m). 215 boxes lifted with it; after the fit the box
tops on those pieces are within 0.5 to 2.6 cm of the pavement (95 %), as before the lift. `check_colliders.py`:
10,430 different boxes, pavement where the game's chosen piece has no box 0 m2, sled corridor clear.

**In the game** (same day): asked again against the lifted meshes, the ground's highest point under
`Airfield_Runway_12` is 0.30 m below the pavement, and no runway piece has ground above it. A craft put down on
the knoll's top stands on the threshold markings, "Landed", deck 0.31 m over the ground. Pictures
`ksa_20261204_190323` and `_190333`: no grass on the runway, the road's mouth still meets it. Log clean.

**The link road, later the same day.** The owner, asked what to run: "Lift the road spots". The same
measurement showed eight places where the hillside came over the road's uphill edge, 1 to 4.5 m in from the
edge of a road 30 m wide: `LinkRoad_07` 33 m2 up to 1.61 m, `_22` 26 m2 up to 1.01 m, `_16` 36 m2 up to 0.78 m,
`_27` 14 m2 up to 0.73 m, `_28` 4 m2 up to 0.45 m, `_18` 6 m2 up to 0.29 m, `_10` 24 m2 up to 0.22 m, `_29` 3 m2.
`ONLY` in the tool now names both kinds of pavement, each with its slope, and `LEAVE` names `LinkRoad_00`.

- Lift of up to 1.92 m (`LinkRoad_07`), within about 210 m of each spot: `_07` 1.92, `_08` 1.72, `_22` 1.31,
  `_16` 1.09, `_27` and `_28` 1.03, `_15` 0.92, `_21` 0.70, `_18` 0.60, `_17` 0.56, `_10` 0.53 m, the rest of
  `_09` to `_30` under 0.4 m. 29 meshes and 428 boxes moved in all, the runway's included. The runway's own
  lift came out the same to the centimetre. No track piece is within reach of any lift (checked at every
  measured track point: 0).
- The road stands on piers and deep walls there (its sides go 40 m and more under the slab), so nothing is left
  hanging by the lift.
- `_29`'s "3.44 m above the road" was three cells of a ledge 3 m under the slab at its edge. Points more than
  1 m under the highest pavement within 3 m are not counted (`LOW`). The real need there was 0.36 m.
- `check_colliders.py` afterwards: 10,488 different boxes, 16,904 with copies, "body" 0 m2, sled corridor
  clear, box tops within 2.3 to 3.5 cm (95 %) on the road, as before.
- In the game, asked again at 630,854 points of the lifted runway and road: no pavement of either has ground
  nearer than 0.30 m under it (`LinkRoad_00` aside, and one ledge cell of `_29`). A craft dropped on `_07`'s
  spot stands on the road. Pictures `ksa_20261204_210054` and `_210110`: clean pavement up to the barrier.

**Left as it is, on purpose:**

- Every platform's ramp runs down into natural ground, so its foot is "under the ground": PowerPlant, SMESRing,
  ControlCentre, the apron's road ramp (19 to 92 m2 each, up to 1.9 m).
- `LinkRoad_00`: 2,800 m2 of concrete beside the road's mouth is buried in the same knoll, up to 21 m deep.
  None of it is road surface.
- The track's pieces were asked with their highest drawn surface, banks included, so their numbers say nothing
  about the guideway. A check of the guideway alone is not written.

Traps paid for: the fit took 2.4 m of raised runway for buildings while the old boxes were still down (72,000 m2
of "plant" boxed), hence the box lift; and a box's depth under the pavement must be judged from before the lift.
The first runs of the lift left the copy of the file before the fit in `export_cache/prefit/`; a fresh
`make_ksa_mod.py` needs none of that. To lift more pavement on an export that is already lifted, put back the
meshes and the assets file from before the lift first: the tool refuses meshes that are partly lifted. And never
run `terrain_clearance.py read` after a lift: it would replace the measurement the lift is worked out from.

