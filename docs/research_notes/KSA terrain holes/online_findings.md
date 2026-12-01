# KSA terrain holes and surface structures: online findings

Researched 2026-11-15. Scope moved during the search: it started as "can KSA terrain be cut
(holes, tunnels, craters)", then became "how do mods cut or override the heightmap", and finally
"how do mods place large static structures on a planet's surface". All three are recorded. The
last one is the current priority, so section 1 covers it first.

Every claim carries one of these tags:

- **[primary]**: read directly in a repository's source or docs, in the game's own shipped
  content, or in a developer's own post.
- **[secondary]**: a fan wiki or tracker that cites a developer source I could not open myself,
  such as a Discord message.
- **[hearsay]**: a forum post, a video description, or a search-engine summary that I could not
  check against a primary source.

Repositories were read through `gh` on 2026-11-15. Repo-internal claims about KSA's engine come
from the modders' own decompilation of the game. They are primary for "what the modder found",
not official documentation from RocketWerkz.

---

## 0. Short answers

- **Did LaurensDeV "figure out" terrain holes?** Partly. LaurensDeV's **KSAStructures** mod digs
  real pits into Earth's terrain heightmap at load time, using the game's own terrain-decal
  modifiers. It then roofs those pits with meshes drawn as terrain, which makes an underground
  garage and a ramp down to a hall 54 m below ground. That is a pit with a lid. It is not a true
  hole or tunnel through the heightfield. **[primary]**
  https://github.com/LaurensDeV/KSAStructures
- **Does KSA have voxel or diggable terrain?** No. Nothing announced or shipped says so. The
  terrain is a cubemap heightmap with a stack of procedural modifiers. **[primary]** A fan wiki
  lists caves as *disconfirmed*, citing developer Discord messages. **[secondary]**
- **The SteamDB note about "terrain voxel densities" is not about KSA.**
  https://steamdb.info/patchnotes/17747366 is a **Stationeers** patch, another RocketWerkz game.
  It matches Stationeers update v0.2.5499.24517 of 2025-03-17. KSA is not sold on Steam at all.
  **[hearsay]** Two search engines tied it to Stationeers. SteamDB itself returned 403 to me, so I
  could not open the page.
- **Best prior art for a kilometres-long structure:** the **GEE** mod
  (KarloDerEchte/KSA-GEE-General-Earth-Enhancements). It draws roads and bridges through KSA's
  static-object renderer with no collision. It then adds its own physics collision only near each
  vessel, and moves those colliders whenever the physics frame's origin moves. **[primary]**

---

## 1. Large static structures on a KSA planet (current priority)

### 1.1 How KSA itself places structures

- A launch pad is a `LandmarkReference` in the body template's `Locations`, with `IsLaunchPad` set
  and a `StaticObject` behind it. The static object supplies the concrete, its collider and its
  ground offset. **[primary]** LaurensDeV/KSAMultiplayer `src/Mod/Pads.cs`, header comment.
  https://github.com/LaurensDeV/KSAMultiplayer/blob/main/src/Mod/Pads.cs
- **A kitten or a craft collides with one launch pad only: the nearest landmark flagged
  `IsLaunchPad`, and only within 300 m of it. A static object is drawn and collided only for such a
  landmark.** **[primary]** KSAStructures `CLAUDE.md`, section "Engine facts this stands on"
  (KSA build 2026.10.7.5541).
  https://github.com/LaurensDeV/KSAStructures/blob/main/CLAUDE.md
  - **This is the most important limit for a long track.** One landmark gives at most about a
    300 m collision reach. KSAStructures works around it with two landmarks 3 m apart, the tower
    and the lift car. A track several kilometres long cannot be one stock static object with stock
    collision.
- A static object stands at the terrain height of its landmark's single point. It does not
  follow the ground along its length. **[primary]** Same `CLAUDE.md`.
- The engine draws a landmark's object only to a camera above the tangent plane at that point of
  the raw heightmap. KSAStructures had to draw the tower itself when the camera was below that
  plane. **[primary]** Same `CLAUDE.md`.
- Static objects cast no sun shadow, have their ambient occlusion forced to one, and have no
  emissive term. KSAStructures fakes darkness with invisible shadow-caster meshes and a compute
  pass. **[primary]** Same `CLAUDE.md`.
- **Wheels follow the terrain-height function, not colliders.** A car's wheel asks
  `Celestial.GetTerrainHeightFromDirCce` for the ground height and ignores static meshes above it.
  KSAStructures patches that function so a wheel over the garage finds the roof or the ramp
  instead. Physics reads a lower-level call, which KSAStructures leaves alone. **[primary]** Same
  `CLAUDE.md` and `src/KSAStructures/Ksa/OfficeTerrain.cs`.
  - For a wheeled sled on a track this matters. Rail colliders alone will not hold the wheels up;
    the height answer has to be overridden along the track too.
- A craft placed by latitude and longitude stands on the highest ground under its box, plus the
  launch pad's `SurfaceHeight`. KSAStructures lends the tower a surface height during
  `Vehicle.TeleportToLocation`. **[primary]** Same `CLAUDE.md`.
- KSA resolves a location's static object once, as the celestial loads, through a private method.
  A pad added later has no model and no collider until `LocationReference.ResolveStaticObject` is
  called by reflection. KSAMultiplayer does exactly this. **[primary]** `Pads.cs`.
- Since build 5801, `LocationReference` carries a `StaticObjectReference` with a public
  `GetStaticObject()` and declared `GroundOffset`, `SurfaceHeight` and `FootprintRadius`. Core's
  launch pad is a 108.3 m circle. **[primary]** LaurensDeV/KSArmory `docs/BLOCKED-ON-KSA.md`.
  https://github.com/LaurensDeV/KSArmory/blob/main/docs/BLOCKED-ON-KSA.md
- The engine's ground contact pushes a body out at 1.5 m/s. **[primary]** KSAStructures `CLAUDE.md`.

### 1.2 GEE: kilometres of roads, bridges and launch towers

https://github.com/KarloDerEchte/KSA-GEE-General-Earth-Enhancements (last push 2026-11-09)

- GEE streams OpenStreetMap buildings, roads, bridges and launch complexes around the camera.
  Buildings are "drawn through the game's static object renderer (no collisions)". **[primary]**
  `src/GeeMod.cs` header.
- **Road collision** (`src/RoadCollision.cs`) **[primary]**:
  - The game's own terrain colliders (`BubbleTerrainBlocks`) follow the bare ground.
  - Within `ReachM = 90` m of every vessel, plus the vessel's bounding radius, each road piece gets
    a Bepu static convex hull in that vessel's physics bubble. The hull has the slab's top plate
    and sloped shoulders.
  - The set is refreshed every 0.4 s (`RefreshSeconds`). It hooks
    `PhysicsBubble.SyncGroundClutterStatics`.
  - When the bubble origin snaps, `UpdateBepuStatesForSnappedOrigin` is patched to re-place every
    hull, because the hulls are stored relative to that origin. This is KSA's floating origin.
  - Hulls are dropped on `ConstraintSim.TryResetForPool`.
  - **This is the most directly reusable pattern for a long track.** Draw the whole structure
    without collision, and build colliders only for the stretch near each vessel.
- Bridges are lifted into overpasses with pillars and approach ramps (`src/RoadBridges.cs`).
  **[primary]**
- `RealTerrain` (off by default) replaces the heightmap with real elevation data in an 80 km window
  around the camera. It works by patching the terrain mesh shaders and `GenerateCollision.comp`.
  This is the only mod found that overrides the heightmap's actual values rather than adding
  modifiers. **[primary]** `src/Elevation.cs`, `src/LakeOcean.cs`.
- Clearing ground clutter (trees, rocks) from under structures uses the game's own exclusion path,
  `PhysicsBubble.PopulatePendingExclusions`, which also removes the clutter's colliders.
  **[primary]** `src/ClutterClearing.cs`. KSAStructures has its own `Ksa/ClutterZones.cs` for the
  same job.

### 1.3 KSAMultiplayer: more launch pads at each site

- Adds extra launch-pad landmarks in a ring around each site. **[primary]** `Pads.cs`.
- Overlapping, exactly coplanar levelled pad discs z-fight, showing as a patchwork. The spacing was
  set so the discs no longer overlap. **[primary]** `Pads.cs`, the `Spacing` comment.
- Pads standing on the sloped rim of the site's flattening decal end up buried on one side and
  hanging over a drop on the other: 1.6 m and 2.8 m at the Cape, 5.8 m and 10.5 m at Vandenberg.
  The mod fixes this by **widening the existing site decal's flat core** before the planet
  renderer is built, rather than adding a new decal. **[primary]** `Pads.cs`, `Level()`.

### 1.4 KSP analogs (Kerbal Konstructs and similar)

- Kerbal Konstructs places statics by Cartesian coordinates relative to the planet's centre. A
  long runway is usually built as several shorter static sections. Statics usually carry
  `VisibilityRange = 25000` (25 km) and are not drawn beyond it. **[hearsay]** Forum threads,
  e.g. https://forum.kerbalspaceprogram.com/topic/204210-ksp-18-kerbal-konstructs-continued/page/14
- The KSP2 dev diary says surface colliders and buildings were positioned relative to a local
  origin at the planet's surface, not its centre, to keep precision. **[hearsay]** Search summary of
  https://kerbalspaceprogram.com/news/dev-diaries-developer-insights-10-collisions , not opened.
- KK flattens ground with **MapDecals**, which are KSP's `PQSMod_MapDecal` and
  `PQSMod_MapDecalTangent`. Fields include `absolute`, `absoluteOffset`, `cullBlack` and
  `removeScatter`. **[primary]** for the field list:
  https://kerbalspaceprogram.com/ksp/api/class_p_q_s_mod___map_decal_tangent.html .
  **[hearsay]** for the usage, from forum threads:
  https://forum.kerbalspaceprogram.com/topic/142045-pqscity-pqsmod_mapdecaltangent ,
  https://forum.kerbalspaceprogram.com/topic/177831-how-do-i-make-a-flat-site-with-kopernicus/
- Grass pokes through KK decals. Users raise KK groups by 2 to 3 m to hide it. **[hearsay]**

---

## 2. Cutting or overriding the KSA heightmap (secondary now)

### 2.1 What the terrain is

- Shipped `Content/Core/Astronomicals.xml` (local install, read 2026-11-15) defines each body's
  terrain as a heightmap plus `<Modifier>` entries. **[primary]** The types used:
  - Earth: `Simplex`, `Erosion`, `TilingDetail`, `Dunes`, and five `Decal` entries, one per launch
    site.
  - Moon: `SimpleCraters`, `SimpleCratersEjecta`, and a test `Decal`.
  - Mars: a `MarsTestDecal`.
  - Phobos: `SimpleCraters`.
- The LC-39A launch site decal reads `Amplitude 0`, `Order 9999`, `Radius 275`,
  `AltitudeOffset Km="16.97"`, `SmoothFactor 0.69`, `Additive false`, with heightmap
  `Textures/Planets/_Decals/circle.dds`. **[primary]**
- KSArmory's `docs/KSA-TERRAIN.md` explains this, from a decompile of builds 5348 to 5638.
  **[primary]** https://github.com/LaurensDeV/KSArmory/blob/main/docs/KSA-TERRAIN.md
  - `GetTerrainHeightFromDirCcf` is the engine's only height query. It does a cubemap lookup, then
    runs the procedural modifier stack.
  - Earth's heightmap is 4096×4096 per face, `R16_UNORM`, about 0.30 m per height step. Its texels
    are 1.5 to 3.1 km apart on the ground.
  - "A launch site is a levelled disc, not terrain." A zero-amplitude, non-additive decal reduces
    to `lerp(height, AltitudeOffset, mask)`. (`DistanceReference` multiplies `Km` by 1000.)
  - The modifiers are evaluated on a single-precision direction, so below about 0.3 to 0.4 m the
    surface is a staircase.
- Fan wiki: "Fixed collisions with the Hybrid Multifractal terrain modifier", the Eroded Craters
  modifier added in 2025-09, and the Moon's test decal re-enabled in 2025-11. **[secondary]**
  https://kittenspaceagency.wiki.gg/wiki/Version_2025.9.13.2415 and neighbouring version pages.

### 2.2 KSAStructures: pits dug with decals (LaurensDeV, 2026-10-04)

https://github.com/LaurensDeV/KSAStructures . One commit, c247593, "feat: Kessler Systems office
tower, garage and deep ramp", built against KSA 2026.10.7.5541. **[primary]**

- README: "The site is dug into the terrain while the game loads, so the mod cannot be switched on
  or off in a running game."
- `src/KSAStructures/Ksa/OfficeTerrain.cs`, `Dig()`, builds the decals from XML:
  - One absolute levelling decal, radius 240 m, at order 10000. It runs after Core's pad flattening.
  - One additive pit decal, amplitude 12.
  - Absolute-level decals for the deep shaft and the vault.
  - Each is deserialised as `DecalModifierReference` and added to **both**
    `terrain.ProceduralModifiers.Modifiers` and `terrain.TerrainModifiers`, which are then sorted
    by order.
  - This runs only from `[StarMapAllModsLoaded]`.
- "Terrain decals can only be added at load. The planet's renderer sizes its buffers from the
  modifier count when it is built, so a decal added later overruns them." (`CLAUDE.md`)
- A planet has 16 terrain textures, and a decal uses one whatever map it names. Earth's own
  modifiers take nine. That leaves only a few decals per body. (`OfficeTerrain.cs` comment)
- A grayscale map's neutral grey "is not quite half", which lifts the ground around a deep pit by
  decimetres. KSAStructures uses absolute levels instead of map depth for that reason.
- The pit is roofed by `StaticSubObject` meshes with `<Terrain>true</Terrain>`, "shaded as the
  ground they replace", in `KSAStructuresOffice.xml`.
- "Pits render badly from more than about 100 m away." The pit rim shows as a band of cliff
  material, displaced up to 0.3 m within 50 m of the camera. The mod writes the renderer's live
  material buffer (`PlanetRenderer._biomeMaterialsMap`, by reflection) to hold it down.
- Terrain under the floor sits half a metre below the slabs, because it is drawn as cells metres
  wide and pokes through where it bends.
- The ocean is one sphere with no land under it, so a pit below sea level is underwater. The mod
  hides the ocean inside a "dry" volume for craft and for the camera.

### 2.3 KSAMultiplayer: adding decals at runtime crashes (LaurensDeV, 2026-11-05)

https://github.com/LaurensDeV/KSAMultiplayer/blob/main/errors.md , entry "adding terrain modifiers
at runtime: don't". **[primary]**

- LaurensDeV appended a `DecalModifierReference` from a prefix on
  `Astronomical.SetupModifierRenderData` and rebuilt the list with `ProcessModifiers()`.
- The game died on the first frame with `ArgumentOutOfRangeException` in
  `GroundClutterRenderer.GenerateBatch(..., numModifiers, ...)`.
- "The modifier count is read in at least three places at three different times ... there is no
  window that is before all of them." The change was reverted.
- This sits uneasily with KSAStructures, by the same author a month earlier, which adds decals at
  `[StarMapAllModsLoaded]` and apparently works. The difference is probably timing: StarMap's
  all-mods-loaded hook against a hook inside world setup. **Anyone adding a new decal should test it
  against the current build and with ground clutter on.** Widening an existing decal, as Pads.cs
  does, is the lower-risk route.

### 2.4 Other KSA mods and experiments

- **meow-sci/gatOS** and **meow-sci/unscience**: projected "sticker"/graffiti decals onto terrain,
  clutter and vessels. These are visual only and do not change the ground. The gatOS terrain FX
  editor can write `HeightReference.Minimum/Maximum` live through the render UBOs. **[primary]**
  https://github.com/meow-sci/gatOS (`scope/ksa-write-surface.md`),
  https://github.com/meow-sci/unscience (`scope/decals.md`)
- **KSArmory** "craters" are dents in tank walls (`Sim/WallCraters.cs`). Its `docs/DAMAGE-DECALS.md`
  plans a ground-burst crater only as a projected visual decal. **No terrain deformation in
  KSArmory.** **[primary]**
- **LonelyPlanets**: no public listing found on SpaceDock or GitHub under that name. The only trace
  is the owner's local `KSA_Modding\LonelyPlanets_fix` folder. Not researched further.
- A community guide on planet heightmaps, biomes and the Terrain Editor, by UriahGnu, 2025-11-26,
  covers making heightmaps (16-bit PNG to KTX2 `R16_UNORM`). Its "Procedural Modifiers" section is
  empty. **[primary]** for what the guide says.
  https://forums.ahwoo.com/threads/planet-textures-materials-and-biomes.572

### 2.5 KSP prior art for holes and tunnels

- **"Building a tunnel UNDER the terrain in KSP"**, YouTube channel Treiakuar, 2024-05-01. Its
  description: "Using map decals added by Kerbal Konstructs I managed to dig a tunnel through the
  terrain", together with structure packs. This is the same pattern as KSAStructures: dig a
  heightmap trench, then roof it with statics. **[primary]** for the description only; the video was
  not watched. https://www.youtube.com/watch?v=GjSFwcYyDng
- **KSP-Brush-Terraformer** adds a PQS "delta layer" edit on top of the generated height, saved
  into the save file, with colliders rebuilt per quad. Its README says "Every direction has exactly
  one height, so caves, overhangs and tunnels are impossible". It proposes a local voxel or
  signed-distance-field mesh drawn in place of the terrain, with the terrain hidden underneath.
  **[primary]** https://github.com/KSPRehber/KSP-Brush-Terraformer
- KSP forum consensus: terrain colliders cannot be disabled selectively, and hiding whole PQS
  tiles leaves visible gaps. **[hearsay]**
  https://forum.kerbalspaceprogram.com/topic/199589-idea-underground/ (403 to me),
  https://forum.kerbalspaceprogram.com/topic/168101-tunnels-and-caves/
- "Launch Sites Appended", a KK pack, excavates its sites from the terrain with decals. One tester
  reported the decals did not take effect. **[hearsay]**
  https://forum.kerbalspaceprogram.com/topic/216527-112xlaunch-sites-appended-a-kerbal-konstructs-scenery-pack/

---

## 3. Official direction: voxels, caves, digging

- **No voxel terrain is announced or shipped for KSA.** The current terrain is a heightmap plus
  modifiers (section 2.1). **[primary]** No devlog or patch note mentioning KSA voxels was found.
- Fan wiki "Planned features" lists **Caves: disconfirmed**: "Extraordinary increase in necessary
  data, terrain patching poorly performant, additional complexity to collision and rendering". It
  cites Discord #ksa-general messages from Linx (2025-07-17) and Dean Hall (2024-11-18). It also
  cites a Discord suggestion thread by Linx, "Idea for making caves possible without redoing the
  terrain system" (2025-07-18), whose content I could not see. **[secondary]**
  https://kittenspaceagency.wiki.gg/wiki/Planned_features
- The same page lists:
  - terramechanics (vehicles interacting with dirt): confirmed, not implemented;
  - ground anchoring of vehicles: confirmed, not implemented;
  - colonies: semi-confirmed.
  - It has nothing on terrain deformation, mining or digging. **[secondary]**
- The fan wiki and the "Are we KSA yet?" tracker both say there is no official roadmap.
  **[secondary]** https://areweksayet.com/
- Dev post "Putting Rocks on the Moon" (Linx, Ahwoo, 2026-01-20): ground clutter is a system
  separate from the terrain mesh. **[secondary]** The page came back empty when fetched.
  https://ahwoo.com/news/1482717/kitten-space-agency/putting-rocks-on-the-moon

---

## 4. Pitfalls collected (for the track plan)

1. **Collision reach.** Stock static-object collision covers only the nearest `IsLaunchPad`
   landmark within 300 m. For a km-scale track, follow GEE: draw without collision, and inject
   Bepu static hulls per physics bubble near each vessel. Re-place them when the bubble origin
   snaps.
2. **Wheels and height.** Wheels and craft placement read the terrain-height function, not
   colliders. Anything that must ride on the structure needs the height answer patched along it
   (KSAStructures), or collision that does not depend on wheels.
3. **Drawing.** Static objects are culled when the camera drops below the landmark's tangent
   plane, cast no sun shadow, and stand at the height of one point. A long structure on rolling
   ground needs to be segmented or to sample the ground per segment.
4. **Terrain edits only at load.** New decals can only be added before the planet renderer is
   built, if at all. Three consumers read the modifier count. There are only 16 terrain-texture
   slots per body.
5. **Ground clutter.** Clear trees and rocks under the structure through the game's exclusion path
   (GEE `ClutterClearing.cs`, KSAStructures `ClutterZones.cs`).
6. **Multiplayer.** KSAMultiplayer derives its added pads from template data, so every client lays
   them out the same way without network traffic. A track could work the same way. Runtime terrain
   edits are what crashed (section 2.3).
7. **Build churn.** Every mod above pins a KSA build and expects to be rebuilt for the next one. They
   rely on Harmony patches and reflection into private fields.
