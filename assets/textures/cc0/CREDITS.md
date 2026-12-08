# CC0 texture sets

All sets are from ambientCG (https://ambientcg.com), created by Lennart Demes, released under
Creative Commons CC0 1.0 (public domain, no attribution required; recorded here anyway).
Downloaded 2026-11-15 as `<id>_1K-JPG.zip`; only Color, Roughness and NormalGL are kept.

| Set | Page | Used for |
|---|---|---|
| Concrete034 | https://ambientcg.com/view?id=Concrete034 | concrete, footings, grout |
| PaintedMetal007 | https://ambientcg.com/view?id=PaintedMetal007 | painted steel, handrails, carrier, tanks, vehicle (tinted) |
| Metal032 | https://ambientcg.com/view?id=Metal032 | galvanized and bare metal (tinted) |
| CorrugatedSteel005 | https://ambientcg.com/view?id=CorrugatedSteel005 | building cladding and roofs (tinted) |
| Asphalt012 | https://ambientcg.com/view?id=Asphalt012 | platform decks and apron |
| Rock030 | https://ambientcg.com/view?id=Rock030 | terrain, steep ground |
| Ground037 | https://ambientcg.com/view?id=Ground037 | terrain, gentle ground; earth berm |

The materials are built in `blender/build_concept.py` (`tex_material`, `terrain_tex_material`).

Five of the sets (Asphalt012, Concrete034, CorrugatedSteel005, Ground037, Rock030) are also laid out "wide", over four
of their own tiles each way with no part a copy of another: `tools/make_wide_textures.py` writes them to
`assets/textures/wide/`, and `docs/EXPORT.md` ("Wide texture sets") says who reads them.
