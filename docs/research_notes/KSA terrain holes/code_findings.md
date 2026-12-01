# KSA terrain, holes and long static structures: what the code says

Local research note. It quotes RocketWerkz code in a few short excerpts, so it must stay local.

**Build checked.** The decompiled mirror at
`%USERPROFILE%\Documents\1d_personal_projects\KSA_Modding\reference\ksa-game-assemblies\current`
is build **2026.9.10.5438** (`current/KSA_BUILD`). The installed game at
`C:\Program Files\Kitten Space Agency\` is the same build: `KSA.dll`, `Planet.Core.dll` and
`Planet.Render.Core.dll` have identical MD5 hashes to the mirror, and the newest patch-note file in
`Content\Versions\` is `v2026.9.X.5438.json`. No newer assembly exists locally, so nothing was
decompiled again.

**Legend.** *Verified* means read in the code or game data. *Inferred* means reasoned from that
code but not run in the game.

**Scope change.** The owner now plans no terrain edits: the track sits on concrete embankments and
steel framing above the natural ground. Sections 1 to 3 cover the terrain questions briefly.
Sections 4 to 8 cover the new questions: placing kilometre-long statics, their collision, distance
limits, and terrain poking through.

---

## 1. How terrain is represented (verified)

Terrain is a **height field on a sphere**: a cube-map heightmap plus a stack of procedural
"modifiers". There is no voxel terrain in this build.

- `grep -ri voxel` over the whole decompiled source finds only `VolumetricTrailData.cs` and
  `VolumetricTrailRenderer.cs` (exhaust trails). No terrain density, no voxel save data.
- No installed patch note mentions voxel terrain or terrain densities. If a newer KSA build says
  so, it is not installed here. The owner confirmed the live game is a heightmap.
- The one height query is `Celestial.GetTerrainHeightFromDirCcf(double3 dir, bool accurate = true)`
  in `KSA/KSA/Celestial.cs` (line ~787). It returns metres above `MeanRadius` along a direction
  from the body centre. One direction gives one height, so **an overhang cannot be represented**.
- Modifiers are declared in XML (`<Modifier Type="...">` inside the body's terrain block in
  `Content/Core/Astronomicals.xml`) and parsed in `ProceduralModifiersReference.OnDataLoad`. The
  types are listed in `ProceduralModifiersRenderData.ModifierType`: Simplex, HybridMultifractal,
  MountainErosion, Erosion, Decal, Dunes, four crater types, WarpedHybridMultifractal, TilingDetail.
- The same modifiers run twice: in C# (`ModifierReference.Evaluate` overrides, for physics) and in
  GLSL (`Content/Core/Shaders/Planet/ProceduralModifiersLibrary/ProceduralModifiers.comp` and
  `Planet/TerrainMesh/PrepareModifiers.comp`, for the drawn mesh).
- KSArmory's `docs/KSA-TERRAIN.md` (in `reference\KSArmory\docs\`) has a full, measured write-up
  of the field. It was written against 5348 and still matches 5438 in what was spot-checked here.

### The one built-in terrain-shaping tool: the Decal modifier (verified)

`KSA/KSA/DecalModifierReference.cs`. Every shipped launch site has one (`Astronomicals.xml` lines
~734 to 821, e.g. `Name="LaunchSite_CCSFS-LC-39A"`, heightmap `Textures/Planets/_Decals/circle.dds`).
It covers a rotated square of half-width `Radius` around a lat/lon. In `Evaluate`:

```csharp
if ((bool)Additive) { heightKm += num7; return; }
...
heightKm = float.Lerp(heightKm, num8, num6) + num7;   // num8 = AltitudeOffset, num6 = feathered mask
```

So a non-additive Decal **flattens** the ground to a fixed altitude with a feathered rim, and its
heightmap texture can add a shape on top (a trench or a ramp, but never an overhang). It runs on CPU
and GPU, so the drawn ground and the collision ground agree. Limits: modifier textures share 16
slots per body (`ProceduralModifiersRenderData.NUM_TEXTURES = 16`); Earth already uses about nine.
The terrain debug GUI can edit Decal parameters live (`DecalModifierReference.DrawParameters`), but
nothing saves those edits to a save game.

**There is no runtime terrain-edit API.** No crater, brush, dig, or density call exists. Craters in
the modifier list are procedural noise, not impact marks. Terrain edits are not saved anywhere,
because there is nothing to save.

---

## 2. Terrain collision (verified)

Collision is built per vehicle, not per planet.

- `KSA/KSA/TerrainPatch.cs` (static class) samples a small grid of 2 m cells (`BaseQuadWidth = 2.0`,
  4 to 64 quads a side) around each vehicle. Each vertex is
  `dir * (MeanRadius + GetTerrainHeightFromDirCcf(dir))` (`GetTerrainVertexCcf`, `GetTerrainRadiusCcf`).
- `ConstraintSim.UpdateTerrain` (`KSA/KSA/ConstraintSim.cs` ~line 460) uploads those vertices as a
  Bepu `BigCompound` of `Triangle`s, plus "guard" triangles and one **coarse box** under the patch
  (`UploadCoarseBox`: top at the lowest patch vertex, depth = `GuardExtensionDistance`, at least
  2 m). It is added with `Simulation.Statics.Add`.
- The patch only exists when the vehicle is within about 8 m of the terrain surface
  (`TerrainPatch.TryGetTerrainAnchorCcf`: `if (num3 <= 8.0)`, where `num3` is height above the
  ground minus the craft's bounding radius). A craft on a 10 m+ embankment has **no terrain
  collider at all**, only whatever static collider is near it.
- At very high speed the patch drops to "coarse mode": two big triangles across the patch corners
  plus the box (`UploadCoarsePatch`). It triggers when one substep moves more than half the patch
  width, so in practice only at orbital-type speeds.
- The drawn terrain and the collision use the same height function, so a hole in the render mesh
  would **not** be a hole in the collider. They are separate paths that read the same data.

---

## 3. Holes and tunnels (short note, now dropped by the owner)

What a tunnel would have needed, for the record:

- **Render.** OblateEarth already copies `Content/Core/Shaders` and patches it before
  `ShaderModuleUtils.FromFile` compiles it. A `discard` inside a lat/lon mask in
  `Shaders/Planet/Planet.frag` would cut the drawn ground, and the shadow pass would need the same
  cut (`PlanetShadowPass.vert` has no fragment stage, so it would need a different trick). The mod's
  own portal and tube meshes would have to cover the whole hole. *Inferred.*
- **Collision.** A global Harmony postfix on `GetTerrainHeightFromDirCcf` cannot make a tunnel,
  because craft on the hilltop above would fall through. A per-vehicle switch can work: a prefix on
  `ConstraintSim.UpdateTerrain` that sets a thread-static "this vehicle is inside the tunnel" flag
  (mapping the `TerrainPatchState` back to its `Vehicle` via `Vehicle.TryGetTerrainPatch`), read by
  the height postfix, plus `TerrainPatch.Reset(state)` when the flag flips. Deep inside the
  mountain the surface patch hangs above the craft anyway, so only the portal zones really need it.
  *Inferred, untested.*
- **Rating.** High effort and high fragility: private shader text, private physics methods,
  ground clutter, the ocean (lowered ground below sea level floods), and every other caller of the
  height query. An open cutting (no roof) is much easier: a Decal modifier with a trench heightmap
  does it in data, if the mod can get the modifier onto Earth (see section 4 on merging).

**KSArmory does no terrain edits.** It reads the height field only (`Ksa/GroundTest.cs`,
`Ksa/IcbmComputer.cs`, `Ksa/TerrainHeights.cs`). Its `docs/DAMAGE-DECALS.md` plans craters as
screen-space paint decals only, and says plainly they would never change the ground or damage
anything. No other local mod (OblateEarth, LTAK/Airships) edits terrain either. OblateEarth shifts
the whole surface outward along each direction, which is a global reshape and not a local edit.

---

## 4. Placing long static structures on a planet (verified, with inferred parts marked)

KSA has exactly one kind of object fixed to a planet: a **Location** that references a
**StaticObject**. The launch pads use this.

**Data.** In `Content/Core/Astronomicals.xml` (~line 1869):

```xml
<Landmark Id="CCSFS LC-39A" IsLaunchPad="true" StaticObject="CoreLaunchPadA_Prefab_LaunchPadA">
    <Latitude Degrees="28.6082..." /><Longitude Degrees="-80.6041..." />
</Landmark>
```

The static object itself is in `Content/Core/CoreLaunchPadAAssets.xml` (`<StaticObject>` with
`<SubObject>` children, each with a `<Transform>` position and rotation, holding `<PartModel>`
meshes and `<Collider>` shapes). `CoreLaunchPadAGameData.xml` gives `GroundOffset` 0.2 m,
`SurfaceHeight` 1.5537 m and `FootprintRadius` 108.3 m.

**Classes.** `LocationReference`, `LandmarkReference` (adds `IsLaunchPad`), `StaticObjectTemplate`,
`StaticSubObjectTemplate`, `StaticObject` (runtime: models plus one collision shape),
`StaticObjectRenderer`, all in `KSA/KSA/`.

**What the code does with them.**

- **Only launch pads are drawn.** `LocationReference.UpdateStaticObjectRenderData` returns early
  unless `ShowGroundMarker`, which `LandmarkReference` sets to `IsLaunchPad`. So every track
  segment must be a `Landmark` with `IsLaunchPad="true"`.
- **Height.** The object is placed at the terrain height under its own centre
  (`GetSurfacePositionEclFromCce`, accurate) plus `GroundOffset`. Physics does the same
  (`ConstraintSim.ResolveLaunchPads`). So each segment floats or sinks with the ground under its
  centre. A track at a designed elevation needs each segment's `GroundOffset` set from the terrain
  height at that segment's centre. `GroundOffset` lives on the template, not on the landmark, so
  each segment needs its own `StaticObjectTemplate` (or a code mod sets it). If a KSA update
  changes terrain there, every segment steps up or down independently. Measure and log it on load.
- **Orientation is fixed** to local up, east and north (`LocationReference.GetAxesCcf`). There is
  no heading field. The track's azimuth has to be baked into the sub-object rotations.
- **Curvature.** Each segment is flat in its own tangent frame. Earth drops about 0.49 m at 2.5 km
  from a tangent point (d^2 / 2R), so 5 km in one piece needs the curve baked into the mesh.
  Segments of a few hundred metres make this a centimetre-level issue.

**Getting a Landmark onto Earth from a mod.** Templates register first-wins with no merge
(`SerializedCollection.Register` uses `TryAdd`). So a second mod's XML cannot add a Landmark to the
existing Earth. *Inferred route:* a StarMap code mod adds `LandmarkReference` objects to
`((CelestialTemplate)earth).Locations` (a public `List`) before `StaticObject.ResolveAll()` runs,
calling `OnDataLoad` so `ForwardCcf` is set. The `StaticObjectTemplate`s themselves can ship as
ordinary mod asset XML: `ModLibrary.AllStaticObjects` collects them from any mod, as Core's are.
The exact hook timing needs a test.

**Side effects of being a "launch pad".** Every Landmark is listed as a start location in the
new-game popup (`ConfigOnStartPopup.SetLocations` lists all `LandmarkReference`s). Spawning on a
location adds `GroundOffset + SurfaceHeight` when inside `FootprintRadius`
(`Vehicle.GetLaunchPadHeightAtDirCcf`). Contacts with a pad count as ground contact for sleeping
(`ConstraintSim` ~line 1152 sets `IsLaunchPad`). Impacts on a pad suppress dust particles
(`Celestial.cs` ~line 310).

---

## 5. Collision you can land and drive on (verified)

- **Shapes.** `<Collider>` children may be `Box`, `Capsule`, `Cylinder`, `Sphere` or `ConvexHull`
  (`ColliderModule.Template`). There is no triangle-mesh collider. An embankment deck is a row of
  thin boxes; sloped sides are rotated boxes or convex hulls; steel framing is boxes.
  `StaticObject.BuildCollisionShape` packs every collider of the object into one Bepu `BigCompound`,
  which has its own tree, so hundreds of boxes per segment are fine.
- **The 300 m rule.** `ConstraintSim.UpdateStaticObjectCollider` picks, per vehicle, the **single
  nearest** launch-pad landmark whose centre is within 300 m (`double num2 = 90000.0;`, a squared
  distance). Only that one object's collider is added for that vehicle. Consequences:
  - One 5 km object would only collide when a craft is within 300 m of its centre.
  - **Segments must be short and overlap.** With landmark centres every S metres, the nearest
    centre is at most S/2 away along the track, so S must be under 600 m. Each segment's colliders
    must also reach past the hand-over point by at least half the longest craft, because the other
    segment's collider is not present at the same time. A practical layout: centres every 300 to
    400 m, colliders covering about ±250 m. A 5 km track is then about 13 to 17 landmarks.
  - The deck surfaces of neighbouring segments must meet exactly, or wheels and sleds bump at every
    hand-over.
- **Code-mod alternative** (*inferred*). A Harmony postfix on `ConstraintSim.UpdateStaticObjectCollider`
  could add the mod's own Bepu statics (own `StaticHandle`s per vehicle, kept in a dictionary,
  removed in `RemoveStaticObjectCollider`). That lifts the one-object, 300 m limit but ties the mod
  to a private physics path. It is medium effort and medium-to-high fragility.

---

## 6. Distance limits and floating origin for a 5 km structure (verified, with inferred parts marked)

- **Drawing.** There is no distance cull and no LOD for statics. The only test is
  `Camera.IsVisibleTo`: the camera must be above the tangent plane at the landmark's centre. A
  single 5 km object can vanish when the camera is low near one end, because its centre's plane
  passes about 0.5 m above the ground there. Short segments avoid this. Every landmark on the body
  is drawn each frame, so keep the mesh budget sensible. *Inferred:* hundreds of draws are fine.
- **Render precision.** The model matrix is composed in doubles in the camera-relative frame and
  packed to float per object (`StaticObject.UpdateRenderData`: `float4x4.Pack(Model2Asmb * matrixAsmb2Ego)`).
  Vertices are float in model space. At 2.5 km from a model origin float precision is about 0.25 mm.
  Not a problem; segments make it smaller still.
- **Physics precision.** The static pose is placed relative to the physics bubble origin in doubles
  (`positionCcf + up * GroundOffset - states.Origin.PositionBub`), then converted to Bepu floats.
  Compound child offsets are floats relative to the segment centre. With 300 to 400 m segments this
  is sub-millimetre. `ConstraintSim.UpdateSimForSnappedOrigin` re-poses statics when the origin
  snaps.
- **Physics range.** Static colliders are only added while the vehicle is `InPhysicsRadius`, the
  same condition as terrain collision. A craft on rails at speed changes nearest segment every few
  frames; *inferred* this is fine as long as the overlap rule above holds.

---

## 7. Terrain poking through a mod mesh (verified)

KSA does nothing automatic. The ground and the static meshes are drawn separately and depth-tested
against each other, and both colliders exist side by side.

- **How KSA itself handles pads.** It flattens the ground under each pad with a non-additive Decal
  modifier (patch notes rev 5335/5336: "Added decals to each existing launch site to flatten the
  terrain and avoid needing to use a 'mound' for each static"). Static GLB nodes named `_Terrain`
  get the terrain material so they blend in (rev 5336). Our mod could only add Decals to Earth with
  a code change to the terrain modifier list, and with the 16-texture limit in mind.
- **For an embankment above the ground**, the safe design is: the deck always several metres above
  the terrain across the whole corridor width, and the sloped sides carried down below the lowest
  ground nearby, so no gap shows at the toe. Where the ground rises above the deck, it pokes through
  in render, and its collider wins too (the craft hits terrain triangles). Check each segment
  against `GetTerrainHeightFromDirCcf(accurate: true)` at a fine spacing (2 m matches the physics
  grid) when the track is generated, and again at load after KSA updates.
- **Far away**, the drawn terrain uses coarser heightmap mips than physics, so distant ground can
  sit a little above or below the true field. Some poking through at distance is cosmetic.
- **Ground clutter (trees, rocks) is a real problem.** `GroundClutterPlacementData.PopulateLaunchPadExclusionZones`
  clears clutter only around the **first four** launch-pad landmarks, as circles of
  `FootprintRadius + 50 m`. Earth already has five pads, so new segments get no clearing. Trees will
  grow through the embankment. Some clutter is "collideable" and has physics. Fixing it means a
  Harmony patch there, and the exclusion array is a fixed size of four in the shader too
  (`ClutterCubeCellGrid.ExclusionZoneArray`). *Inferred:* a shader-side corridor mask, done the
  OblateEarth way, is the cleaner fix.
- **Ocean.** Not an issue for an embankment above ground. It would only matter if ground were
  lowered below sea level.

---

## 8. Other systems that read terrain height (verified)

With no terrain edits, nothing changes for these. They ignore statics:

- Radar altitude (`Vehicle` ~line 3048) and the physics debug window read terrain only, so a craft on
  the deck shows its height above the natural ground.
- KSArmory's ground test and aim points, and LTAK's `Geo.Ground` (`Airships\src\Airships\Ksa\Autopilot.cs`
  line 49), call `GetTerrainHeightFromDirCcf` directly. They also see natural ground, which is right
  for terrain clearance and slightly wrong for a craft parked on the deck.
- `TerrainImpactFinder` and the freefall impact prediction use terrain only (accurate: false).
  A craft on rails is in full physics, so this should not matter. *Inferred.*

---

## 9. Ratings

| Plan | Effort | Fragility across KSA updates |
| --- | --- | --- |
| Embankment and framing as landmark statics, 300 to 400 m segments, box colliders, landmarks added by a small code hook | Medium (mostly asset generation and a tool that sets each segment's `GroundOffset` from terrain) | Low to medium. Public data formats and one load-time hook. Breaks if KSA changes the 300 m rule, the pad-only drawing, or the Locations list. |
| Same, plus a Harmony patch for clutter clearing along the corridor | Plus medium | Medium. Private method and a shader array. |
| Own Bepu statics via a postfix on `UpdateStaticObjectCollider` | Medium | Medium to high. Private physics path. |
| Flattening with Decal modifiers on Earth | Low to medium in data, but needs a code hook to inject modifiers | Medium. Texture slot limit, and it changes the ground for everyone. |
| Tunnel: shader mask, per-vehicle collision switch, own tube | High | High. Dropped. |

**Classes and methods most likely to need patching or calling:**
`CelestialTemplate.Locations`, `LandmarkReference`, `StaticObject.ResolveAll`,
`ConstraintSim.UpdateStaticObjectCollider` / `ResolveLaunchPads`,
`GroundClutterPlacementData.PopulateLaunchPadExclusionZones`,
`Celestial.GetTerrainHeightFromDirCcf` (read-only, for fitting the track to the ground).
