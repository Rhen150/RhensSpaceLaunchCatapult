# LaunchCatapult (working name)

A Kitten Space Agency mod: an electromagnetic launch-assist catapult that
accelerates a rocket on a sled up a mountainside before it flies on its own
engines.

Status: research and Blender concept modules. No game code yet.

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
