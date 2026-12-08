# The Cape airfield

A second airfield, near the game's default launch pad (LC-39A, 28.6083, -80.6041). Started 2026-12-05.
State: **site chosen; three-runway layout approved; the full model (welded pavement, paint, light fixtures,
signs, eight hangars, airship hangar, mooring mast) is built, passes its offline check and is installed
(2026-12-05, evening). It has been compared with the Kilimanjaro runway in textured renders and seen in the
game (one launch through KsaBridge, 21:38): `reference_images/cape_and_kilimanjaro_in_game_wide_textures_2026-12-05.png`.
Nobody has taxied on it.** The block-out placeholder that the owner did
see in the game is kept in `export_cape_c/placeholder_2026-12-05/`.
Read `MODULE_PHASES.md` for how a module
is taken through its five phases, and `EXPORT.md` for how a build reaches the game.

## What the owner asked for (2026-12-05)

- "lets make a new runway stationed close to the default launch pad, are there good flat areas that we can
  clear the trees? also ideally having the runway face due east is ideal. same length as the current one."
- "laurens' multiplayer and KSA's intent on multiplayer means we should consider how people spawn in
  aircraft. KSP has it set up so you always spawn on the runway at the ideal spot, but im thinking we should
  make a more military style airfield so people can spawn in their own aircraft in a hangar without worrying
  where people are spawned."
- "lets plan for 8 hangars, i'm also thinking of one airship hangar."
- "4200 is a good number, some people might bring specialized space planes with very poor flight
  charactersistics that need the space. I'm leaning towards C, if we start running into issues we can adjust.
  something to note is the hangars don't necessarily have to be perfetly at the same height as the runway,
  but if they have different heights they will need very very shallow slopes that meet the runway."
- "is it possible to bring the airship closer to the runway? main reason being some people may want super
  large aircraft and use the airship hangar to deploy it." Then, of plan v2: "looks good".
- After the first block-out: "can we add multiple runways? we don't have to worry about spacing them like
  real life because there are no top vortices of course (but for aesthetics there should be some space).
  also can we have the roads blend more into eachother in terms of angle instead of everything being 90
  degrees?"
- Of the proposal (`reference_images/cape_airfield_plan_v5_proposal_2026-12-05.png`): "looks good, can we
  add few more road connections to the 3rd runway?" and "also the bottom right corner has a weird corner".
- Of block-out v2: "go ahead and drop the placeholder model in KSA so i can see how it looks".

## The ground

`data/sites/cape_ksa.npz`: the game's own ground, 30 km square at 30 m, round the pad
(`./tools/ksa_terrain.sh cape_ksa 28.6083 -80.6041 15000 30`; three seconds of sampling, one launch).

The game's Cape is not Florida. The pad stands at 75 m on hills of 60 to 120 m with 15 to 60 m of relief in
every kilometre. The coast is 3 to 5 km east of the pad. The only smooth ground is the slope down to the sea,
east and south-east. Picture: `reference_images/cape_runway_sites_2026-12-05.png`.

Every due-east 4,200 m strip in the square was scored (the worst departure of its centre line from one
straight grade, plus the relief of a 1.2 km wide zone round it). Four were put to the owner:

| Site | Centre from the pad | Off a straight grade | Grade | Relief of the 1.2 km zone |
|---|---|---|---|---|
| A, in the hills | 1.6 km W, 1.0 km S | 6 m | 0.1 % | 42 m |
| B, east slope | 4.8 km E, 0.1 km S | 2 m | 0.6 % | 43 m, and in line with the pad |
| **C, south-east slope** | **8.0 km E, 2.38 km S** | **1.7 m** | **0.28 %** | **17 m** |
| D, coastal flat | 11.7 km E, 6.0 km S | 0.4 m | level | 3 m |

The owner took C.

## The layout (plan v6)

`tools/cape_airfield_fit.py` holds it, fits it to the ground and writes `data/sites/layout_cape_c.json`
(every centre line with a height every 15 or 30 m, every floor) and the plan picture (`--plot`). Its header
says which numbers are the owner's and which are mine, and how the heights are solved. Pictures:
`reference_images/cape_airfield_plan_v6_2026-12-05.png` (the plan) and
`reference_images/cape_blockout_v2_2026-12-05.png` (the block-out, six views).

History: v1 and v2 were one runway with square taxiways (v2 approved); v5 proposed the second and third
runways and slanted taxiways (approved, with two changes asked); v6 is v5 with those two changes: more
taxiways to the third runway, and the south-east corner redrawn as one bend.

**Fill only.** Plans v1 and v2 put one straight grade through the ground and counted cut as well as fill. The
game's ground cannot be cut: pavement set below it has the ground come up through it (`EXPORT.md`, "Pavement
lifted clear of the game's ground"). Every paved surface now stands at least 0.5 m over the highest ground
under it, the runways follow the ground with long vertical curves, and one solve finds the least fill that
keeps every slope rule and keeps pavement that shares ground at one height.

Frame: x east along the first runway from its centre (28.58692, -80.522241), y north from its centre line.

- **Runway 09R/27L** (the first), 4,200 x 60 m: 17.3 m at the west end, 3.9 m at the east, 0.32 % on
  average, 0.8 % at most. Fill 0.5 to 2.2 m.
- **Runway 09L/27R**, 4,200 x 60 m, 450 m north: 16.1 m down to 3.1 m. Fill under 0.8 m.
- **Runway 06/24**, 2,500 x 60 m, heading 060 from 200 m north of the second runway's west end: 14.3 m
  down to 2.1 m. Fill under 0.7 m.
- **Taxiways**, 30 m wide, 0.8 % at most. A runs 190 m south of the first runway and bends north round the
  east ends to the second. B runs between the parallels. C runs 190 m south-east of the third runway with a
  link to it at each end. Three square crossings join A to the second runway where neighbouring hangar loops
  meet, and the two western ones carry on north to C. Each runway has 30 degree turn-offs, both ways from
  one point. Every corner is an arc.
- **Eight hangars** (H1 to H8, west to east) south of A, doors north, in four pairs. Each pair's loop leaves
  A on a slant, runs along the two aprons and rejoins A on a slant, at 0.5 % at most. Floors: 15.7 m (H1)
  down to 4.9 m (H8). The two floors of a pair are within about a metre of each other, because the loop
  between them is held to 0.5 %; that puts up to 3.5 m of fill under H2 and 2.8 m under H3. Size: the
  Kilimanjaro hangar's, 120 x 85 m (my pick, not asked).
- **Arming pads**, 120 m square, inside the first and the last loop against taxiway A.
- **Airship hangar**, 110 x 360 m, end-on by the 09 thresholds (x = -2040), its door 450 m south of the
  first runway's centre line. A 60 m wide link runs from the door straight across the first runway's
  threshold to the second's, flared to the hangar's width at the door. Floor 18.9 m against the first
  runway's 16.9 m: 0.5 %, downhill out of the door. Fill 0.5 to 3.4 m. A second door at the back leads to
  the mooring circle.
- **Mooring circle**, 300 m radius, south-east of the airship hangar, on the natural ground, which rises
  6.4 m across it (about 1 %): the flattest of four spots tried near the hangar.

## The block-out (phase 1)

History. The block-out script was `blender/cape_airfield.py` as it stood until the evening of 2026-12-05; the
file of that name is now the full model's builder ("The model", below), and the block-out's output is still
at `blender/CapeAirfield_c_blockout.blend`. It held: the game's ground, every runway and taxiway as a strip at its
fitted height with a fill bank down to the ground, the aprons and pads, the hangars as plain shells, an arrow
at each of the nine spawn points. The strips are not welded into one pavement: where two share ground they
lie on each other, and the runways are lifted 15 cm to show through. A real pavement mesh is phase 2 work.
`blender/cape_airfield.py` stands alone and does not go through `build_concept.py`. That script and
`blender/airfield.py` are built round a launch track and one runway, one apron and one hangar (the frame's
origin is the track's start, `put()` places every building at the one apron's height, `make_ksa_mod.py`
takes one export and wipes `Meshes/`). What carries over is piece by piece: `build_hangar()` (it needs no
site), the paint and light fixtures, the 300 m runway pieces and their collision boxes.

By a real airport's rules a 65 m building belongs about 600 m from the centre line, not 450 m. The owner was
told and chose the nearer place for what it is for.

## The model (2026-12-05)

Owner, of the placeholder in the game: "the runway placeholder looks good. work until the model is on parity
with the existing runway in kilamjaro in terms of quality (not in terms of features per se). I'll be running
wardogs so don't use a lot of resources that could cause lag."

    cd %USERPROFILE%\Documents\1d_personal_projects\KSA_Modding\LaunchCatapult
    blender --background --factory-startup -t 2 --python blender/cape_airfield.py -- --dump export_cape_c [--shots DIR] [--lite]
    python tools/make_cape_mod.py
    python tools/check_cape_mod.py
    ./tools/deploy.sh

The build takes about ten seconds on two threads at idle priority, and the pictures are Workbench (a second
of the graphics card each), so it can run while the owner is in another game. It writes
`blender/CapeAirfield_c.blend`.

**Live, in the owner's open Blender** (owner, 2026-12-05: "can you open blender with the latest models? also
ideally use MCP so i can see them update real time"). Start the window with the MCP server as
`~/.claude` memory "reference-blender-mcp-start" says, on `blender/CapeAirfield_c.blend`, then run the same
script over the MCP. Not in the background it takes out only what its last run made (`clear_live()`), rebuilds,
and leaves the view alone; the caller saves. `cape_surface` is a module and stays loaded, so drop it first:

    import sys; sys.modules.pop("cape_surface", None)
    p = r"<repo>\blender\cape_airfield.py"
    g = {"__name__": "__main__", "ARGS": ["--dump", r"<repo>\export_cape_c"]}
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)       # g["RESULT"] holds the figures
    bpy.ops.wm.save_mainfile()

While that window has the file open, do not run the background build onto the same .blend (give it another
`--out`).

| File | What it is |
|---|---|
| `blender/cape_surface.py` | The pavement as one welded mesh, its height field, its banks and its collision boxes. Its header has the method. |
| `blender/cape_airfield.py` | Everything else, and the dump for the game. Its header lists what parity was taken to mean, phase by phase. |
| `tools/make_cape_mod.py` | Cuts the dump into the game's files (same squares, sites and clearing files as the placeholder). |
| `tools/check_cape_mod.py` | Reads the game files back and checks them. Run it after every export. |
| `export_cape_c/model.npz`, `model.json` | The dump: triangles by material with normals and texture coordinates; boxes, sites, clearing, lights. |
| `docs/reference_images/cape_model_blender_2026-12-05.png` | Eight Workbench views (flat colours, no textures). |
| `docs/reference_images/cape_vs_kilimanjaro_2026-12-05.png` | The same four views of both airfields, textured. |
| `docs/reference_images/cape_clamshell_doors_2026-12-05.png` | The clamshell doors, the round door apron and a hangar apron, textured. |

### What is in it

- **Pavement.** 1.96 km2 in 26,404 triangles: the three runways (the dark runway asphalt 60 m wide, 7.5 m
  shoulders), 70 taxiway paths, the hangar aprons (asphalt, as the Kilimanjaro apron) with a strip under each
  door rail, two concrete arming pads, the airship hangar's concrete floor with a round apron 58 m in radius
  outside each end for the doors to swing over, and the mooring circle's ring track. All of it is one mesh
  with shared vertices. Where two strips part at a shallow angle the notch between them is paved (41 notches,
  2,314 m2). No crown: twenty taxiways cross the runways and a crown would be a ridge across each.
- **Height.** Every strip keeps its fitted height; where strips meet they are blended across 32 m, and a
  runway overrules whatever crosses it. Three places are not the fit's: the two taxiways out of the airship
  hangar hold the floor's height across the door aprons and ease back over 90 m, and the mooring ring comes
  to its taxiway's height where they cross. Slopes: median 0.27 %, 99th percentile 1.16 %; 382 m2 of the
  1.96 km2 is steeper than 2 %, the steepest 2.2 %, on the mooring ring where the natural ground falls.
  It was 3.2 % where Loop_2 closes on taxiway A at (-12, -221): four strips lie on each other along the
  taxiway there and outvoted the loop, which comes in half a metre higher. Strips that offer the same height
  now count once (`Surface.share`).
- **Banks.** 1 in 3 earth round the whole edge, 18.4 m at the widest, ending 0.6 m under the ground.
- **Paint**, the Kilimanjaro runway's sizes (ICAO Annex 14 Volume I, 5.2): threshold stripes, designators
  (09R/27L, 09L/27R with the letter nearer the threshold, 06/24), centre lines, aiming points, touchdown zone
  pairs and side stripes on all three runways; a yellow centre line on every taxiway, carried on to the
  runway centre lines along the turn-offs and broken where it would cross white paint; 27 runway-holding
  positions (pattern A, 90 m from the centre line); a lead-in line, a stop bar and "H1" to "H8" at each hangar.
  11,445 pieces, each corner on the drawn surface, 3 cm proud as at Kilimanjaro.
- **Fittings**, the Kilimanjaro fixtures copied into plan coordinates: runway edge lights every 60 m (yellow
  in the last 600 m), threshold and end bars with wing bars, centre line lights every 15 m with the red and
  white end coding, touchdown zone barrettes, distance-remaining signs, four PAPI units on a concrete bench
  at each of the six ends where the ground is free; blue taxiway and apron edge lights wherever the edge is
  the pavement's own, green taxiway centre line lights; guard lights and a red designator sign at each
  holding position. 4,561 fixtures, 95 signs.
- **Hangars.** `airfield.py`'s `build_hangar()` with its extras, called as it is and placed eight times,
  door to the north, with the hangar's number over the door and a floodlight mast each side.
- **Airship hangar.** A double-skinned parabolic shell 110 x 360 x 65 m with a dark base band, an arch rib
  outside and inside every 15 m, seven purlins, a ridge ventilator with obstruction lights, a base course, a
  lean-to annex each side, and clamshell doors at each end. Owner, 2026-12-05: "can we use modern-er clamshell
  doors for the airship hangar? i believe the clamshell type reduces the airflow problem when releasing an
  airship". He is right: the end stays rounded open or shut, so a crosswind runs round it without shedding
  eddies across a flat door face (why the Goodyear Airdock and Moffett's Hangar One have them). The pattern
  is the CargoLifter hall's: half a dome of the hangar's own parabola in eight gores of 22.5 degrees, the one
  next to the hall each side fixed, three each side moving, hung from a pivot on the end frame's crown and
  rolling on three curved rails. They are drawn open, the moving shells nested inside the fixed one: 135
  degrees of the half circle, 93 m clear at the floor. The first version had four flat sliding leaves per end;
  they are gone. Opening and closing them in the game would be mod code and one mesh per shell.
  The fixed shell's edge is the hall's own end arch, point for point, and the end frame sits across the joint
  (owner, 2026-12-05: "there is a seem on the airship hangar doors can you fix that too?": the shells stood
  1.5 m off the hall, `DOOR["gap"]`, now 0, and were cut at other heights than the hall's arch). The shell
  skins are their own mesh, `Cape_Airship_Doors`, with texture coordinates in metres round the shell and up
  the arch; box projection changed sides twice across a shell and showed as seams in the cladding.
- **Mooring.** A lattice mast 42 m tall with a platform, ladder, cone and winch house at the circle's centre.
- **Collision.** 4,358 boxes: 4,076 under the pavement, fitted to the drawn surface and split until within
  2 cm; walls, roof and parked door leaves of each hangar; the airship shell as 24 chords cut every 60 m; its
  annexes; twelve boxes down each parked stack of door shells; the PAPI benches; the mast. The banks have none, as at Kilimanjaro.
- **In the game files.** 67 squares, 690,946 triangles in about 1,000 meshes, 54 MB. Materials are the Kilimanjaro
  facility's own, with its tile sizes. 388 boxes at most on one object.

### What the offline check found (tools/check_cape_mod.py, passed)

Every mesh is wound the way its normals point. At 300,000 points on the drawn pavement, read from the mesh
files, the highest box top read from the XML is between 2.0 cm under and 3.5 cm over the drawn height; 51
points have no box (the outermost 4 m of the round door aprons, and an edge of runway 06/24). All twelve launch sites stand on pavement with a box top
within 2 cm and at least 33 m of headroom.

### Side by side with the Kilimanjaro runway

`docs/reference_images/cape_vs_kilimanjaro_2026-12-05.png`: the same views of both, textured, in Cycles on the
processor (two threads, idle priority, a few minutes; the script is not kept, it is forty lines of camera
placing). Runway from above at the threshold and at mid length, the surface from 1.7 m, the hangar. The
runway reads the same: same asphalt at the same scale, same paint sizes, same fixtures. Kilimanjaro has a
strip of concrete outside its shoulders, which is the edge of its raised deck and has no counterpart on the
ground. The one thing that did not match was the hangar apron, concrete here and asphalt there; it is asphalt
now. Blender's renderer is not the game's, but both sites use the same game materials, so what would differ in
the game is what differs here.

`python tools/compare_cape_kilimanjaro.py` measures the same thing on the game's own files (both sites' mesh
files and assets files, no renderer): for every material, the metres of surface to one repeat of its texture.
All of them agree: runway asphalt 5.00 m at Kilimanjaro and 4.99 m here, apron asphalt 5.00 and 4.99, concrete
3.00 and 3.00, cladding and roof 3.00, painted steel 2.00, galvanised steel 1.56 and 1.50 (tubes of flat
faces, at both). Both are flat shaded. The Cape uses one material the Kilimanjaro runway and apron do not,
the earth bank's, which the Kilimanjaro link road uses.

### Tiling, and the banks (2026-12-05, late)

Owner: "lastly the textures look very tiled, any way to reduce that?" and, of the turf banks, "unless we can do
proper terrain blending we should leave it as concrete".

- **The textures are new, for both airfields.** The asphalt, concrete, cladding and ground sets are now "wide":
  one picture over four of the set's tiles each way (asphalt 20 m where it was 5 m), woven from patches of the
  source so no part is a copy of another. `docs/EXPORT.md`, "Wide texture sets", has how and the commands.
  Before and after: `reference_images/wide_textures_before_after_2026-12-05.png`. The price is half the
  pixels per metre (asphalt 102, was 205); from 3 m up in the game it does not show.
- **What the owner saw in Blender was worse than the game.** The viewport was in Solid mode with textures,
  which ignores a material's texture scale: every texture repeated each metre. It is in Material Preview now,
  which shows the real scale.
- **The banks are concrete** (`M_Concrete`, in meshes named `..._Banks`, still without collision). The game's
  static-object shader has one texture per material and cannot read the terrain's colours, so there is no
  blending to be had. The game's ground at the Cape is sand, as it turns out, and the turf was wrong anyway.
- **Not tried: a shader of our own.** The game loads its static-object shaders as named assets
  (`ModLibrary.Get<ShaderReference>("StaticObjectFrag")`). If a mod can supply one under that name, the things
  Unreal does (stochastic tiling, distance blending, a noise over the colour) could be done there, for every
  static object in the game at once, and would have to be kept in step with each game build.

### In the game, beside Kilimanjaro, and rolled on (2026-12-05, 21:43)

A second launch through KsaBridge. `reference_images/cape_vs_kilimanjaro_in_game_2026-12-05.png` has the same
three views of both runways with the same craft: along the runway from behind, from above, and the surface
from close. Owner, on seeing it: "looks good from what i saw".

- Same asphalt grain at the same size, same paint, same lights, no repeat on either. Both have a concrete edge
  outside the shoulder now: Kilimanjaro's is its deck's kerb, the Cape's is its bank.
- The Kilimanjaro asphalt is about twice as bright in these pictures (linear luminance 0.1225 against 0.0619).
  **Not settled by measurement.** What is known:
  - The files are the same surface. One material `LC_M_RunwayAsphalt` is defined once, in
    `LaunchCatapultAssets.xml`; 14 Kilimanjaro meshes and 46 Cape meshes name it and the Cape file defines no
    material of its own. The texture repeats every 19.99 m at one site and 19.98 m at the other
    (`tools/compare_cape_kilimanjaro.py`). The runway's normals point up at both (up part 0.9998 and 1.0000).
    So nothing in the model can make one darker.
  - The Sun was at 59 degrees at Kilimanjaro and 39 at the Cape. At the Cape alone the same patch was 1.62 times
    brighter at 39 degrees than at 28, which is steeper than the sine of the elevation (1.33). The same
    steepness carried from 39 to 59 degrees predicts 1.7; the pictures show 2.0. About 15 % is left over.
  - Against the yellow paint in the same picture the asphalt is 0.19 at Kilimanjaro and 0.08 at the Cape. That
    comparison is weak: 75 yellow pixels at Kilimanjaro (thin lines mixed with asphalt), and the Cape's yellow
    is near clipping.
  - Candidates for the rest, none tested: the game's exposure (the Cape's picture holds bright sand and sea),
    and the site's height (5 km of air less over Kilimanjaro).
  - What would settle it: one picture of each runway with the Sun at the same elevation, same camera. The
    Cape's half exists (`ksa_20261205_215603` and `_215609`, Sun 39.5 degrees, straight down). The Kilimanjaro
    half was not taken: the owner wanted the game for his own test and the session was closed.
- **Rolled on.** `python tools/roll_line_ksa.py 28.584225 -80.543115 50 <log.json>` (game running) spawns a
  jet on the airship hangar's north apron at 50 m/s, nose north, engines off, and reads telemetry five times
  a second. It rolled 831 m of pavement at 49 to 39 m/s: the door apron, Link_Airship, the taxiways, across
  runway 09R, on to 09L. Height over the pavement stayed within 1.58 to 1.70 m, pitch 3.1 to 3.6 degrees, bank
  under half a degree, never off its wheels, and the most it moved between two samples was 4 cm. Then it ran
  off the far end onto the sand. A craft spawned at a runway site is stopped by the mod (`Cape.cs`,
  `Runway.cs`), so a roll has to start from a latitude and longitude; that is why there is no matching roll
  on Kilimanjaro. Steering round a corner is still untried: the bridge has no ground steering.

### Not done, and not checked

- **Nothing has been seen in the game.** The owner was in another game, so no KSA launch. Textures, tiling,
  shading, the paint against the asphalt, and whether a craft rolls cleanly over the welded joints are all
  unverified. The files have the same structure as the placeholder's, which loaded.
- Features left out on purpose: lights that shine at night (`model.json` lists every fixture with its place
  and colour; `Lights.cs` reads only the Kilimanjaro file), working PAPI, approach lights, arrestor beds,
  tower, fuel.
- The fillets end blunt, 7 m wide. A real one is curved.
- To put the placeholder back: copy `export_cape_c/placeholder_2026-12-05/` over `src/LaunchCatapult/`
  (its `Meshes/LC_Cape_*.glb` and four `LaunchCatapultCape*` files, after deleting the new `LC_Cape_*.glb`)
  and run `./tools/deploy.sh`. Its builder and exporter are gone from the tree; the files are all there is.

## In the game: the placeholder (2026-12-05)

Superseded by "The model" above. Kept for what it found out about the game (squares, landmarks, launch
sites), which the model's export still relies on.

    blender --background --factory-startup --python blender/cape_airfield.py -- --out export_cape_c/game_copy.blend \
        --dump export_cape_c/triangles.npz --runway-lift 0.05
    python tools/make_cape_mod.py
    ./tools/deploy.sh

`tools/make_cape_mod.py` (its header has the reasons) writes into `src/LaunchCatapult`, beside the Kilimanjaro
facility's files and touching none of them:

| File | What | Read by |
|---|---|---|
| `Meshes/LC_Cape_<ix>_<iy>.glb` | the block-out, cut into 400 m squares (66 of them) | `LaunchCatapultCape.xml` |
| `LaunchCatapultCape.xml` | a static object for each square and each launch site, with its collision boxes | `mod.toml` (listed second) |
| `LaunchCatapultCapeSites.txt` | where each stands, the launch sites first | `StaticSites.cs`, after `LaunchCatapultSites.txt` |
| `LaunchCatapultCapeSpawns.txt` | each launch site and the heading a craft faces there | `Cape.cs` |
| `LaunchCatapultCapeClear.txt` | 2,570 circles cleared of trees and grass | `Clutter.cs`, after `LaunchCatapultClear.txt` |

How it is put together:

- **Squares, because of collision.** A craft's body collides with one static object, the launch-pad landmark
  nearest to it within 300 m. So the airfield is one object per 400 m square, and each carries every
  collision box within 350 m of its middle. The pieces are named `LC_Cape_...`: `LC_` hides their marker
  (`SiteExtras.cs`), and they stay clear of `LC_Airfield_Runway`, which `Runway.cs` and `Lights.cs` take for
  the Kilimanjaro runway.
- **Collision is boxes from the layout**, not from the drawing: one 2 m deep box under each 15 or 30 m of
  every runway and taxiway, tilted to its slope, and one under each hangar floor, the airship hangar's floor
  and the arming pads. 3,292 boxes, 8,228 with the copies in neighbouring squares. The fill banks, the
  hangar walls and the roofs have none.
- **Launch sites** are static objects with no drawing: `Cape Hangar 1` to `Cape Hangar 8`,
  `Cape Airship Hangar`, `Cape Runway 09R`, `Cape Runway 09L`, `Cape Runway 06` (100 m in from the
  threshold). A sites-file id without `LC_` becomes a landmark with spaces for underscores
  (`StaticSites.KeyOf`), and that name is what the launch menu shows. Each site's origin is its floor, its
  `SurfaceHeight` 0.5 m and its `FootprintRadius` 40 m, so the game starts a craft half a metre over the
  floor. Each carries the boxes within 250 m, because beside a site the site is the nearest landmark.
- **Laid on its wheels.** `Cape.cs` gives every launch site to `Runway.AddSpot`, and `Runway.cs` lays a new
  craft down there as it does on the Kilimanjaro runway: nose north out of a hangar door, along the runway
  on a runway.
- **Materials** are the Kilimanjaro facility's (`LC_M_RunwayAsphalt`, `LC_M_Apron`, `LC_M_Concrete`,
  `LC_M_EarthBerm`, `LC_M_Cladding`, `LC_M_CladdingDark`, `LC_M_PaintWhite`, `LC_M_PaintYellow`). No paint,
  no lights.
- `tools/make_ksa_mod.py` now keeps `Meshes/LC_Cape_*.glb` when it empties `Meshes/`. `tools/deploy.sh`
  refuses if `LaunchCatapultCape.xml` is missing, because `mod.toml` lists it.

Seen in the game (two small-window launches through KsaBridge, `reference_images/cape_in_game_placeholder_2026-12-05.png`):

- 155 static objects placed, 0 missing. Every square's ground matched the sampled ground within 0.01 m.
- 18,047 clearing circles read (15,477 + 2,570). No tree stood on pavement in the three views taken.
- `Cape Hangar 3`: the test craft started 3.5 m over the floor under the roof, was laid on its wheels facing
  north, and stood on three wheels 2.07 m over the floor (its centre-of-mass height). The roof did not get
  in the way of the start.
- `Cape Runway 09R`: laid on the centre line facing east. It then ran about 1 km down the runway and
  lifted off at 82 m/s on heading 090. Its engines were on at full throttle; the test did not light them
  and why they came on was not found.

Not done or not checked: taxiing (the bridge cannot steer on the ground), the runway to taxiway joints under
a wheel (the runways stand 5 cm over the taxiways that cross them, in the drawing and the collision alike),
the other ten launch sites, two craft on one site, night.

## Laurens' multiplayer mod

Found 2026-12-05: https://github.com/LaurensDeV/KSAMultiplayer (MIT; a StarMap mod and a dedicated server;
"Status: played, not finished"; its README names KSA 2026.11.25.5949). Read from its README, its forum post
and `docs/MOD-API.md`, not from its source:

- A player launches "as usual", through the game's own launch menu. So a hangar that is a launch site in
  that menu works with it as it is.
- "Launchpads are shared out, so two players launching at one site do not land on top of each other." How
  is not said. It has to be read in the source before the hangars are made nine sites or one site with
  nine spots.
- Every player needs every mod the server's world uses, at the same version, or the server refuses them.
  So everyone on a server with this airfield has to have the airfield.
- Its mod API is for sending extra per-craft state between players. It has nothing for spawn points.

## Open

- **Hangar sizes**: all eight alike, or a mix. Asked twice, not answered; the plan uses one size.
- **Which mod**: part of LaunchCatapult, or a mod of its own. Asked twice, not answered.
- **Spawning in a hangar** works under a roof (above). How Laurens' mod shares out pads has still to be read
  in its source.
- The road to the pad (8.3 km over the hills) has not been thought about.

## The CoACD night and this placeholder

A CoACD run over the whole Kilimanjaro facility is scheduled for 2026-12-06 02:00 and rewrites
`src/LaunchCatapult/LaunchCatapultAssets.xml` and `Meshes/*_Col.glb` (`EXPORT.md`, "CoACD over everything").
It does not touch the Cape's files. The placeholder was deployed at 20:12 the evening before and the full
model at 20:51, so the installed mod holds the Kilimanjaro facility as it was before that night. The next `./tools/deploy.sh` also
ships that night's hulls, which nobody has looked at: read the night's log first.

## Parity with the Kilimanjaro runway: where it stands (2026-12-05, 23:30)

The goal was "work until the model is on parity with the existing runway in kilamjaro in terms of quality (not
in terms of features per se)" (owner). Point by point:

| | Kilimanjaro | Cape | verdict |
|---|---|---|---|
| asphalt, concrete, cladding: texture and scale | wide sets, 20 m / 12 m / 12 m repeat | the same files, within 5 % | same, measured from the game files |
| visible tiling | none (wide sets) | none (wide sets) | same; the owner: "looks good from what i saw" |
| paint, lights, signs | build_concept.py's | the same materials by name | same |
| edge of the pavement | the deck's concrete kerb | shoulder, then a concrete bank to the sand | same treatment; the Cape has no terrain blending and neither has Kilimanjaro |
| asphalt brightness in the game | 0.12 at Sun 59 | 0.06 at Sun 39 | **open**: same material and normals by file, about 15 % of the difference not explained (above) |
| rolling | owner's flights | 831 m straight at 49 to 39 m/s, height held to 12 cm, no part lost | good |
| steering on the ground | owner's flights | no tool can: the bridge's rudder at 50 m/s swung the jet 100 degrees in 1.8 s and off the pavement, intact. The owner then drove it himself: "collisions look good enough for now" | owner's word |
| collision shapes | boxes and CoACD hulls | boxes only (below) | good enough for now (owner) |

So: equal on everything that can be read from the files, accepted by the owner on handling, and one open
question, the brightness, which needs the one matched picture named above.

## CoACD at the Cape (2026-12-05, night)

Owner, 22:10: "collisions look good enough for now, though we should schedule CoACD for tonight with the new
runway as well."

`tools/cape_hulls.py` is `tools/hull_colliders.py` for this site (its header has the rules).
`tools/make_cape_mod.py` writes its hulls if `export_cape_c/hulls.json` is there, `tools/check_cape_mod.py`
counts them. The dump now
records each triangle's object (`<material>|o` in model.npz, `objects` in model.json).

**The dry run found nothing for CoACD to improve here: 0 of the 282 building boxes are replaced.** 21 parts
went to CoACD, 349 hulls came back, 212 were turned down for standing in open air over the pavement and 27 for
bridging a hollow.

- The pavement keeps its 4,076 boxes: they follow the drawn surface to 2 cm.
- The eight hangars and the airship hall are thin hollow shells with open fronts. CoACD is for solid bodies; it
  fills the hollow, and a hull inside a hangar is exactly what must not be there.
- The door shells are the one place its hulls all stand (7 or 8 a skin). They are not used: one hand-laid box
  5.9 m thick stands for a whole nest of four shells, about 250 thin hulls would stand for the same 48 boxes,
  and a craft cannot use the 1.1 m between two nested shells anyway.

CoACD's answers are kept in `export_cache/cape_coacd/` (18 minutes the first time, seconds after). The hull
path through the exporter was proved once with one door's hulls forced in (7 hulls, 29 copies in 5 objects, the
game's physics library accepted all, check passed) and then taken out again; `LaunchCatapultCape.xml` is byte
for byte what it was.

The night job does not run the Cape. The step was added to `tools/coacd_night.sh` and taken out again the same
evening (owner's go-ahead): it was not dry-run, and it would have found nothing. `python tools/cape_hulls.py`
by hand is the way if the buildings are ever remodelled as solids.

## Lights at night, and the runways for the autolander (2026-12-08)

Owner: "before we commit we need lights on the cape runway", and the autolander "doesn't know the Cape runways".

    python tools/make_cape_extras.py      # after tools/make_cape_mod.py; then ./tools/deploy.sh

It writes two files beside the Cape's others (its header has the rules):

- `LaunchCatapultCapeLights.txt`: the 4,557 fixtures of `export_cape_c/model.json` as 4,673 lights in the
  Kilimanjaro list's format, each in the frame of the 400 m square that holds it. The export has no facing or kind,
  so they are read from where each lens stands: runway lights (inset within 30 m of a centre line, elevated beyond)
  carry a thirteenth column `runway`, so `Lights.cs` gives them the runway's reach; each green threshold bar light
  becomes two inset lights, green to a craft landing and red to one rolling out; the guard lights alternate within
  each pair; white off the runways is the hangar masts' floodlights, shining down; red off the runways is
  obstruction; blue and green are taxiway edge and centre line. Every other inset light is seen from all round, where
  Kilimanjaro's face along the pavement. `Lights.cs` reads this list after `LaunchCatapultLights.txt`.
- `LaunchCatapultCapeRunways.txt`: each runway's two ends (the fitted centre line's heights). `Cape.cs` hands them
  to `Runway.AddStrip`; `Runway.Strips` is read by name by ProcAeroParts' `AutoLand.CatapultStrips`.

Not yet seen in the game.
