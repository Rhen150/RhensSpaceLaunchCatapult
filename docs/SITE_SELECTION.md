# Launch site selection

Status 2026-11-15 (latest): the owner chose **no terrain cutting at all** (no cuttings, no tunnels;
the KSA heightmap is never lowered). The track runs on concrete embankments and steel framing, and its
vertical alignment is fitted to the ground (`tools/align_fit.py`, see "Terrain-following alignment"
below). On that basis **Chimborazo** fits best of the high-release sites; Kilimanjaro drops to 7th.
Both are built: `blender/LaunchCatapult_chimborazo.blend`, `blender/LaunchCatapult_kilimanjaro.blend`.

Earlier status: the concept was placed on **Kilimanjaro (Kibo), release angle 30 degrees**, using a
fixed track curve with cuttings and tunnels.
The choice rests on two independent checks. One is a terrain fit computed from real elevation
data. The other is a literature and site-criteria review, kept in
`research_notes/Launch site selection/site_criteria.md`.

## Terrain fit (tools/site_fit.py)

Copernicus GLO-30 elevation (30 m) around eight candidate summits, cut and reprojected with
QGIS's GDAL (`tools/dem_extract.py`). For each mountain the search tried start points on a 300 m
grid within 24 km of the summit. Headings ran from 30 to 150 degrees, roughly eastward. For each
route it dropped the fixed track profile (`tools/track_profile.py`) onto the ground and priced
the civil works: tunnels, cuttings, piers, girders and trestles. Costs are relative units, not
money. Lower is better.

| Site | 45 deg release: cost | 30 deg release: cost | 30 deg: release elev. | 30 deg: tallest structure |
|---|---|---|---|---|
| Kilimanjaro (Kibo) | 972 | **302** | 5,533 m | 73 m |
| Chimborazo | 1,070 | 1,411 | 6,468 m | 1,560 m |
| Puncak Jaya | 1,276 | 806 | 3,682 m | 812 m |
| Cayambe | 1,277 | 1,135 | 6,064 m | 1,277 m |
| Rwenzori | 1,279 | 1,254 | 4,100 m | 391 m |
| Mount Kenya | 1,575 | 1,829 | 5,957 m | 1,779 m |
| Pico de Orizaba | 1,584 | 1,898 | 4,680 m | 905 m |
| Mauna Kea | 1,659 | 1,834 | 4,772 m | 1,004 m |

Full numbers are in `data/sites/fit_*deg.log` and `fit_results_*deg.json`. The route lines are in
`fit_routes_*deg.geojson`, which opens in QGIS.

What the fit shows:
- **No real mountain fits NASA's 45 degree release without very large works.** The 45 degree
  profile climbs about 2,130 m in 4 km, and the braking track climbs another 430 m after
  release. Real summits flatten out, so even Kilimanjaro needs about 3 km of tunnel and trestles
  about 590 m tall above the crater.
- **At 30 degrees Kilimanjaro fits far better than every other candidate.** It needs 1.8 km of
  tunnel, 1.6 km of rock cutting and 1.5 km of bridges, and no structure is taller than 73 m.
  The route starts at 3,783 m on the south-west flank, heads 33 degrees (north-east), and releases
  at 5,533 m below Kibo's rim.
- **The cost of the lower angle.** NASA's payload chart peaks at a 60 to 65 degree release and
  "falls steeply below 30 degrees". A 30 degree release therefore gives up some payload. The
  payload chart has not been digitised, so the exact loss is not measured.
- **Shield volcanoes fail the fit.** Mauna Kea's slope is too gentle for the climb.

## Non-terrain criteria (summary of site_criteria.md)

- **No published study names a best mountain.** NASA's MagLifter study (CR-203492, 1995) used a
  Colorado reference site. Its criteria rule out nearby volcanism and earthquakes above M4, and
  its workshop "voted for Hawaii". StarTram names polar peaks plus an unnamed "Andes" and "Africa".
- **The "Kilimanjaro is best" idea comes from online forums.** It traces back to New Mars forum
  posts from 2003 and 2004.
- **Latitude does not separate the equatorial candidates.** All five are within 1 m/s of the full
  465 m/s eastward bonus.
- **Kilimanjaro's main weaknesses** are its status as a national park and UNESCO World Heritage
  Site, and the Kenyan territory under its first ~300 km downrange (Tsavo, Malindi). It is also
  dormant rather than extinct, and has a cloud belt and rainy seasons.

## Open decision

The release angle is the owner's call. 30 degrees fits the mountain. 45 degrees is NASA's
reference and carries more payload, but it needs about 3 km of tunnel and trestles hundreds of
metres tall. To build the other one:

    blender --background --factory-startup --python blender/build_concept.py -- --release-deg 45

## Terrain-following alignment, no cuts (tools/align_fit.py)

The fixed curve cannot follow lumpy ground. With no cuts allowed it gets pushed up over every bump,
which means 20-265 m of steel on Kilimanjaro. So the vertical alignment is now fitted per route as
a linear programme. The track is as low as possible but never below the ground, sag curves are held
to 0.7 g and crest curves to 0.5 g at the local speed, slopes stay between -3 and +45 degrees, the
yard is level, and the release is at least 30 degrees.

| Site | Cost | Release elev. / angle | <=1.1 m (slab) | 1.1-15 m (embankment) | 15-32 m | 32-80 m | >80 m |
|---|---|---|---|---|---|---|---|
| Rwenzori | 221 | 2,488 m / 30 | 100 m | 2,270 m | 2,430 m | 870 m | 50 m |
| Pico de Orizaba | 316 | 4,327 m / 30 | 370 m | 2,470 m | 1,420 m | 1,440 m | 200 m |
| **Chimborazo** | 323 | **5,795 m / 30** | 30 m | 2,770 m | 1,180 m | 1,560 m | 180 m |
| Mauna Kea | 630 | 3,196 m / 30 | 160 m | 3,180 m | 690 m | 700 m | 1,190 m |
| Cayambe | 686 | 5,449 m / 30 | 570 m | 1,040 m | 650 m | 2,450 m | 1,060 m |
| Puncak Jaya | 815 | 3,664 m / 30 | 0 | 1,240 m | 850 m | 1,560 m | 2,120 m |
| Kilimanjaro | 850 | 5,375 m / 34 | 120 m | 2,010 m | 540 m | 1,190 m | 1,740 m |
| Mount Kenya | 1,302 | 4,080 m / 30 | 0 | 2,060 m | 970 m | 590 m | 2,330 m |

Chimborazo combines a low cost with the highest release of all eight. Rwenzori is cheaper but
releases 3,300 m lower, in much thicker air. Off-terrain caveats from site_criteria.md: Ecuador is
seismically active, Tungurahua (active) lies about 40 km downrange, and NASA's 1995 criteria
"will probably eliminate sites such as the Andes of Equador".

Copernicus GLO-30 is a surface model, so trees and buildings count as ground, which raises the track
slightly. KSA's in-game Earth heightmap is coarser and different. The final fit must sample the
game's own height function (`Celestial.GetTerrainHeightFromDirCcf`), or the GEE mod's real-elevation
option has to be used.

## Smoother ride and faster exit (variants, 2026-11-15)

`tools/align_fit.py` takes `--accel-g`, `--sag-g`, `--crest-g`, `--exit-mps`, `--yard-end` and
`--min-release-m`. It was run on Chimborazo, Kilimanjaro and Pico de Orizaba. Logs are in
`data/sites/variants/` and results in `data/sites/align_results_<tag>.json`.

- **A harder push (1.5 g or 3 g) is infeasible with a release of 30 degrees or more.** The track can
  only turn upward while it is slow. The total turn available is (n / 2a) ln(s_release / s_bend_start),
  where n is the curve limit in g and a is the push in g. At 1.5 g with a 0.7 g curve limit, that
  reaches about 24 degrees.
- **Halving the curve limits (0.35 g sag, 0.25 g crest) at 268 m/s works, but needs more steel.**
  On Chimborazo, track more than 80 m up grows from 0.18 km to 2.1 km. The tallest point stays about
  136 m.
- **300 m/s with the gentle curves:** the track to release is 6.0 km. About 2.8 km of it is more than
  80 m up, and parts reach 770-1,460 m. Not practical.
- **316 m/s (about Mach 1 at release height):** 6.7 km to release. The release lands above Chimborazo's
  summit, and the steel reaches about 1.4 km tall. Not practical.
- The fitted curves are long and gentle. At 0.7 g the radii are kilometres. Ride roughness in
  practice comes from construction tolerance (Transrapid: millimetres), not from the alignment.

## Kilimanjaro, faster exits (2026-11-15)

The owner prefers Kilimanjaro for its eastward launch over the ocean and asked for an exit speed
between 300 m/s and 1 km/s. These runs use `tools/align_fit.py --headings 70 110 --sag-g 2 --crest-g 1
--release-min-deg 20 --decel-g 6` (8 at 650 m/s), plus the exit speed and push below. Logs are in
`data/sites/speed/`.

Air figures are at the release altitude, assuming a standard atmosphere 10 K warmer for the tropics.
Power and energy are for a 1,000 t rocket on a 500 t carrier.

| Exit | Push | Heading | Release | Track to release | Tallest | >32 m up | Mach | q at release | Peak power | Energy |
|---|---|---|---|---|---|---|---|---|---|---|
| 400 m/s | 2 g | 103 | 5,610 m @ 25 deg | 4.1 km | 42 m | 0.36 km | 1.23 | 53 kPa | 12 GW | 120 GJ |
| 450 m/s | 3 g | 102 | 5,365 m @ 20 deg | 3.4 km | 58 m | 0.69 km | 1.38 | 69 kPa | 20 GW | 152 GJ |
| 500 m/s | 3 g | 108 | 5,580 m @ 20 deg | 4.2 km | 65 m | 1.49 km | 1.54 | 83 kPa | 22 GW | 188 GJ |
| 650 m/s | 4 g | 103 | 5,552 m @ 21 deg | 5.4 km | 109 m | 4.3 km | 2.00 | 142 kPa | 38 GW | 317 GJ |

With a 2 g push, 450-500 m/s does not fit on Kibo's cone. The track grows too long and the release
drops to 3,500-3,800 m. Typical rocket max-Q is about 30-35 kPa.

## Design target (owner, 2026-11-15)

- **Site and route:** Kilimanjaro, heading 103 degrees (roughly east, over the Indian Ocean).
- **Speed and loads:** 650 m/s exit capability (the most extreme version), 4 g push, 2 g / 1 g curves,
  release at 5,552 m and 20.7 degrees, 8 g decelerator.
- **Vehicle:** about 750 t (Delta IV Heavy / Ariane 5 launch mass) on a carrier of about 400 t.
  Purpose-built and Skylon-like: a 70 m fuselage, a 25 m wing span with tip nacelles, and a fairing
  shaped for the load at separation.
- **Per launch at 650 m/s for 1,150 t:** about 240 GJ of motion energy (about 67 MWh, a few thousand
  dollars of electricity at grid prices), about 29 GW peak at 4 g, and Mach 2.0 with about 142 kPa
  at separation.
- **Clear zone:** 15 m either side of the centreline above deck level. The fuelling bay was widened
  to 40 m so the umbilical masts stand outside the wing span.
- **Owner's fallback:** if steel, concrete or power grow out of hand, drop to 450-500 m/s.

## Airfield site (2026-11-16)

`tools/airfield_fit.py` searches the same Copernicus terrain for a runway that needs no cutting. It
screens every centre on a 150 m grid within 12 km of the station and every heading in 5 degree steps,
refines the best 40 with a linear programme (pavement never below the highest ground across an 80 m
formation, slope at most 1.5 %, vertical curves of at least 30 km radius), then requires a clear 2 %
obstacle surface off at least one end and an apron site beside the runway.

The search reads the ground at five points across each 30 m station and holds the centerline
0.3 m above the highest of them. That ranks sites well but is too coarse to build from: the pavement
edge is 0.6 m below the centerline (1.5 % crossfall), the turn pads reach 85 m from the centerline,
and the hillside rose up to 0.7 m above the pavement edge between the points read (owner
2026-11-16, `Airfield_Runway_00`). `python tools/airfield_fit.py --refit` keeps the chosen site and
solves the heights again against the ground read every 5 m over the whole formation, turn pads
included, and 10 m beyond its edges (the terrain mesh has 10 m cells). It raised the pavement 1.27 m
on average and 1.94 m at most, and the apron 1.36 m to keep the taxiway under 3 %. Checked in the
built file by casting rays at 2.5 m spacing: no ground above any paved surface of the runway or
apron. The ground still meets the embankment faces near their toes, which is what a bank does.
Order of work is now: search, `--refit`, build, `tools/road_fit.py`, build.

Chosen: **runway 03/21, 4,200 x 60 m, centre 3.0044 S, 37.2548 E, 3,570 m elevation, heading 25
degrees, 6.5 km from the station and about 600 m below it.**

| Variant | Fill, million m3 | Mean fill m | Deepest m | Deck on columns m | Elevation m |
|---|---|---|---|---|---|
| 4,200 m, 1.5 % (chosen), after `--refit` | 2.85 | 8.42 | 26.04 | 390 | 3,571 |
| 4,200 m, 1.5 % (chosen), as searched | 2.59 | 7.7 | 23.5 | 330 | 3,570 |
| 4,200 m, 2 % | 3.09 | 9.1 | 25.2 | 390 | 3,465 |
| 3,000 m, 1.5 % | 1.58 | 6.5 | 28.8 | 90 | 3,438 |
| 4,200 m, search out to 20 km | 3.46 | 10.2 | 25.5 | 960 | 3,588 |

The 2 % and 20 km rows are worse only because the screening step ranks candidates by a straight
grade and refines a different top 40; they are not better sites missed by the chosen run. The Blender
build classifies 600 m as deck, more than the 330 m here, because it also checks the turn pads.

- **Length.** Daocheng Yading, the highest civil airport (4,411 m), has a 4,200 m runway. Thin air at
  3,570 m lengthens every take-off and landing by roughly half, so 3,000 m would limit the airfield
  to light loads. 3,000 m saves about 40 % of the fill and is the fallback.
- **One-way strip.** Ground south-west of the runway rises 210 m above the obstacle surface. Aircraft
  land on 21 from the north-east, slightly uphill, and depart on 03 the way they came.
- **Fill.** 2.6 million cubic metres is ordinary for an airport on sloping ground and about ten times
  the track's embankments. Nowhere within 20 km is flat enough to avoid it.
- **Not checked.** Wind direction, weather, and whether KSA's own heightmap agrees. Like the track,
  the fit must be re-run against the game's terrain.
