# Rhenium Aerospace Launch Facilities

An electromagnetic launch catapult on Kilimanjaro and a military-style airfield at the Cape. Rhenium Aerospace is the label Rhen (GitHub [Rhen150](https://github.com/Rhen150)) publishes his Kitten Space Agency mods under.

By Rhen (GitHub [Rhen150](https://github.com/Rhen150)). The mod's id in KSA and StarMap is `LaunchCatapult`.

## Launching from the catapult

Pick the launch site "Kilimanjaro Catapult". The craft is laid on the sled, and the Catapult window shows a
**Release speed** slider and a Launch button. The highest speed is 650 m/s at 4 g. A slower release is gentler on
the craft: 300 m/s takes 0.85 g. The slider's lowest speed is the slowest at which a craft without thrust still
flies clear of the track. The speed you pick is kept for the next launch.

**Launch with the landing gear up.** A craft riding the sled on its wheels can break up on the run: the wheels
touch the deck and pull the craft off the sled's hold. Since 0.1.2 the catapult raises Procedural Aeronautics
landing gear by itself when it picks a craft up, and Launch waits until the gear is stowed. Landing gear from
other mods is not raised for you: raise it before you press Launch.

A Kitten Space Agency mod: an electromagnetic launch-assist catapult that
accelerates a rocket on a sled up a mountainside before it flies on its own
engines.

Status: a working StarMap mod for KSA 2026.11.16.5901. The sled is a launch site, holds the craft and
releases it at the top of the pull-up; the first launches off it worked end to end on 2026-11-16.

## Layout

| Folder | What is in it |
|---|---|
| `docs/research_notes/` | Raw research notes, one file per topic |
| `docs/reports/` | The synthesized research report |
| `blender/` | Build scripts that generate the concept modules, and the `.blend` they write |
| `src/` | Mod code (empty for now) |
| `tools/` | Siting tools that run before the Blender build: `site_fit.py`, `align_fit.py` (track), `airfield_fit.py` (runway), `road_fit.py` (link road from the runway to the station) |

## Concept modules

1. Launch pad / start station
2. Rails (guideway with the linear motor)
3. Concrete foundation and shallow concrete rail supports
4. Steel bridge framing sections for the deep parts of the mountain slope

Sibling projects in `..\` (Airships, OblateEarth) show the deploy and
scenario-test patterns this mod will reuse once it has code.

## Launch menus list only the launch sites (2026-12-06)

Every piece of the facility and of the Cape airfield is a landmark, because that is the only kind of static object
the game draws and collides with, and the game offers every landmark as a place to launch from. The three lists
(the vehicle editor's LAUNCH window, the launch menu in flight, the start-up settings) had some 150 pieces in them.
`src/LaunchCatapult/SiteExtras.cs`, `LaunchLists`, takes every entry whose key starts with `LC_` out of each list
after the game has filled it. What is left of this mod's: Kilimanjaro Catapult, Kilimanjaro Runway, and the Cape's
eight hangars, airship hangar and three runways. Checked in the log only ("patched VehicleEditor.SetLocations" and
the two others); not yet looked at on screen.
