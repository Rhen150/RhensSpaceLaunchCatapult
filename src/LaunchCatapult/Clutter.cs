using System.Diagnostics;
using System.Globalization;
using System.Text;
using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// Clears the game's ground clutter (trees, small trees, shrubs, grass) wherever the catapult stands.
///
/// What the game offers. Clutter is generated on the GPU in cells of a cube-sphere grid: each ecotype
/// (Earth: Grass, Tree, SmallTree, Shrub) has its own grid, with cells 16 x 16 "object separations"
/// wide and one candidate instance per sub-cell, 256 per cell. The game keeps, per ecotype, a
/// dictionary of excluded instances (GroundClutterPlacementData._exclusionCache: per cell 8 uints,
/// one bit per sub-cell, a cleared bit is excluded). The generate shaders (Generate.comp,
/// GenerateCollision.comp) skip an excluded instance, and the cull shader (CullInstances.comp) hides
/// one that was already generated, so a cleared bit removes the tree from the picture and its collider
/// from physics. This is how a crashed craft knocks trees down. Its own clearing round launch pads is
/// different: up to 4 circles per ecotype (PopulateLaunchPadExclusionZones, FootprintRadius + 50 m),
/// far too few for an 8 km track.
///
/// What this does. LaunchCatapultClear.txt (tools/make_ksa_mod.py) lists circles covering every
/// object's plan plus a margin. Once per ecotype, every candidate instance in the cells under those
/// circles is placed on the CPU exactly as the shader places it, and the ones inside a circle get
/// their bit cleared (GroundClutterPlacementData.ExcludeCell), with the cell queued for upload to the
/// GPU (GroundClutterRenderer.QueueExclusionUpload, the call the game makes for a knocked-down tree).
/// Cells generated later read the bits from the same dictionary, so nothing has to follow the camera.
///
/// Why the placement is recomputed here. The game has no CPU code that places instances. The only
/// CPU positions are the GPU's collision output read back (ClutterEcotypePhysicalData.TryGetCellData),
/// and only for ecotypes with colliders, only in cells round a vessel. So the shader's placement is
/// ported below (GroundClutterCommon.glsl: GetInstanceHashCoord, hash22, GetInstanceLocalUv,
/// GetCellInstanceDirection), in double precision. The instance's lateral position is decided there
/// and nowhere else; later passes only move it up or down to the ground (snap to mesh, height).
/// Whether the port matches is checked in game: the first time the GPU's collision positions are read
/// back for a collideable ecotype, they are compared with the port and the worst difference is logged.
///
/// Keeping it applied. Loading a save calls GroundClutterRenderer.Reset (Universe.DeserializeSave),
/// which empties every exclusion dictionary; turning clutter off and on in the settings builds a new
/// renderer with new dictionaries. A postfix on GroundClutterPlacementData.Reset puts the bits back at
/// once, and every frame a cheap check (one bit per ecotype, and the renderer's identity) catches
/// anything else. The bits per cell are computed once per ecotype and grid size and kept.
///
/// Save files. GroundClutterRenderer.SerializeSave writes every exclusion dictionary into the save
/// (CelestialSystemData.GroundClutter, a base64 bit mask per cell), and this build's DeserializeSave is
/// empty: nothing is read back. Left alone the mod would add thousands of cells to every save, which
/// a later game build that does read them would keep applying after the mod is removed. So a postfix
/// on GroundClutterPlacementData.SerializeSave gives the mod's bits back (sets them to included)
/// before the save is written and drops cells left with no exclusions; the game's own exclusions,
/// knocked-down trees, are kept as they were.
/// </summary>
internal static class Clutter
{
    private const int Edge = CubeCellGrid.NUM_OBJECTS_PER_CELL_EDGE;   // 16 sub-cells a side, 256 per cell
    private const double BucketM = 32.0;                                // spatial hash for the circles, m

    private readonly record struct Circle(double3 P, double R2);

    /// <summary>One ecotype's cleared bits, for one grid size.</summary>
    private sealed class Mask
    {
        public string Ecotype = "";
        public int Resolution;
        public double CellM, SeparationM;
        public readonly Dictionary<CubeCellGrid.Cell, GroundClutterRenderer.ExclusionData> Cells = new();
        public CubeCellGrid.Cell Sentinel;
        public uint SentinelBit;
        public int Candidates, Slots;
        public bool Checked;          // the port was compared with the GPU's collision positions
    }

    /// <summary>An ecotype of the live renderer and the bits that belong to it.</summary>
    private sealed class Applied
    {
        public GroundClutterPlacementData Placement = null!;
        public int Index;
        public Mask Mask = null!;
    }

    private static bool _loaded, _disabled;
    private static Celestial? _earth;
    private static Circle[] _circles = [];
    private static readonly Dictionary<long, List<int>> Buckets = new();
    private static readonly Dictionary<(string, int), Mask> Masks = new();
    private static GroundClutterRenderer? _renderer;
    private static GroundClutterPlacementData[]? _placements;
    private static readonly List<Applied> Live = new();
    private static readonly Stopwatch CheckClock = Stopwatch.StartNew();
    private static double _nextCheck;

    public static void Tick(Celestial earth)
    {
        if (_disabled) return;
        try
        {
            if (!_loaded)
            {
                _loaded = true;
                if (!Load(earth))
                {
                    _disabled = true;
                    return;
                }
            }
            GroundClutterRenderer? r = Program.GetPlanetRenderer()?.GroundClutterRenderer;
            if (r is null || !r.PlanetPlacementData.TryGetValue(earth.Hash, out GroundClutterPlacementData[]? pds))
            {
                _renderer = null;          // clutter off, or not built yet
                return;
            }
            if (!ReferenceEquals(r, _renderer) || !ReferenceEquals(pds, _placements))
                Attach(r, pds!);
            foreach (Applied a in Live)
            {
                if (a.Mask.Cells.Count > 0 && a.Placement.IsInstanceIncluded(a.Mask.Sentinel, a.Mask.SentinelBit))
                {
                    int n = Apply(a);
                    Log.Info($"clutter clearing: {a.Mask.Ecotype} had lost its exclusions; {n} cells put back");
                }
            }
            if (CheckClock.Elapsed.TotalSeconds >= _nextCheck)
            {
                _nextCheck = CheckClock.Elapsed.TotalSeconds + 2.0;
                CheckPort(r, earth);
            }
        }
        catch (Exception e)
        {
            _disabled = true;
            Log.Error($"clutter clearing failed, switched off for this session: {e}");
        }
    }

    // ------------------------------------------------------------------ the circles
    private static bool Load(Celestial earth)
    {
        string? file = StaticSites.FindFile("LaunchCatapultClear.txt");
        if (file is null)
        {
            Log.Info("no LaunchCatapultClear.txt beside the mod: ground clutter left as it is");
            return false;
        }
        if (earth.Id != "Earth")
        {
            Log.Warn($"the home body is '{earth.Id}', not Earth: ground clutter left as it is");
            return false;
        }
        _earth = earth;
        var inv = CultureInfo.InvariantCulture;
        var list = new List<Circle>();
        // The Cape airfield's circles follow (tools/make_cape_mod.py).
        string[] cape = StaticSites.FindFile("LaunchCatapultCapeClear.txt") is { } capeFile ? File.ReadAllLines(capeFile) : [];
        foreach (string raw in File.ReadAllLines(file).Concat(cape))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 3) continue;
            double lat = double.Parse(p[0], inv), lon = double.Parse(p[1], inv), r = double.Parse(p[2], inv);
            // The same call that places the landmarks (StaticSites), so circles and objects agree. The
            // test is a chord on the mean sphere: the ground here is about 0.2 % further out, which
            // changes a 22 m radius by 4 cm.
            list.Add(new Circle(earth.GetDirCcfFromLatLon(lat, lon) * earth.MeanRadius, r * r));
        }
        _circles = list.ToArray();
        for (int i = 0; i < _circles.Length; i++)
        {
            double r = Math.Sqrt(_circles[i].R2);
            double3 lo = _circles[i].P - new double3(r, r, r), hi = _circles[i].P + new double3(r, r, r);
            for (long x = B(lo.X); x <= B(hi.X); x++)
            for (long y = B(lo.Y); y <= B(hi.Y); y++)
            for (long z = B(lo.Z); z <= B(hi.Z); z++)
            {
                long k = Key(x, y, z);
                if (!Buckets.TryGetValue(k, out List<int>? b)) Buckets[k] = b = new List<int>(8);
                b.Add(i);
            }
        }
        return _circles.Length > 0;
    }

    private static long B(double v) => (long)Math.Floor(v / BucketM);
    private static long Key(long x, long y, long z) => ((x & 0x1FFFFF) << 42) | ((y & 0x1FFFFF) << 21) | (z & 0x1FFFFF);

    private static bool Inside(double3 p)
    {
        if (!Buckets.TryGetValue(Key(B(p.X), B(p.Y), B(p.Z)), out List<int>? b)) return false;
        foreach (int i in b)
            if ((p - _circles[i].P).LengthSquared() < _circles[i].R2) return true;
        return false;
    }

    // ------------------------------------------------------------------ attaching to the renderer
    private static void Attach(GroundClutterRenderer r, GroundClutterPlacementData[] pds)
    {
        _renderer = r;
        _placements = pds;
        Live.Clear();
        var took = Stopwatch.StartNew();
        var sb = new StringBuilder();
        int cells = 0;
        long slots = 0;
        for (int i = 0; i < pds.Length; i++)
        {
            GroundClutterPlacementData? pd = pds[i];
            if (pd is null) continue;
            // The grid the instances are generated on. The physics, render and residency grids are all
            // built from the body's mean radius and the ecotype's object separation; the physics one is
            // public, and the render one is checked against it.
            ClutterEcotypePhysicalData phys = r.PlanetPhysicalData[_earth!.Hash][i];
            int res = phys.VesselGrid.GridResolution;
            int renderRes = r.PlanetEcotypeRenderData[_earth.Hash][i].CubeCellGrid.GridResolution;
            if (renderRes != res)
                Log.Warn($"clutter clearing: {pd.EcotypeId} render grid {renderRes} cells a face, physics grid {res}; using the physics grid");
            if (!Masks.TryGetValue((pd.EcotypeId, res), out Mask? m))
                Masks[(pd.EcotypeId, res)] = m = Build(pd.EcotypeId, res, phys.VesselGrid.ObjectSeparation);
            var a = new Applied { Placement = pd, Index = i, Mask = m };
            Live.Add(a);
            Apply(a);
            cells += m.Cells.Count;
            slots += m.Slots;
            sb.Append($"; {m.Ecotype} (cell {m.CellM:F1} m, {Edge * Edge} instances a cell): {m.Slots:N0} instances in {m.Cells.Count:N0} of {m.Candidates:N0} cells");
        }
        Log.Info($"clutter clearing: {_circles.Length:N0} circles from LaunchCatapultClear.txt, per-instance exclusion " +
                 $"(CPU copy of the shader's placement); {slots:N0} instance slots in {cells:N0} cells excluded{sb}; " +
                 $"{took.Elapsed.TotalMilliseconds:F0} ms. A slot is a place a plant may grow; most hold nothing " +
                 "(distribution texture, biome, slope).");
    }

    /// <summary>The cleared bits of one ecotype: every candidate instance in the cells near a circle,
    /// placed as the shader places it and tested against the circles.</summary>
    private static Mask Build(string ecotype, int res, double separation)
    {
        Celestial earth = _earth!;
        var m = new Mask
        {
            Ecotype = ecotype, Resolution = res, SeparationM = separation,
            CellM = CubeCellGrid.GetCellWidth(earth.MeanRadius * 2.0 * Math.PI, separation),
        };
        // Candidate cells: those under each circle widened by one object separation, since the jitter
        // can carry an instance up to half a sub-cell outside its own cell. Found from 16 points on the
        // widened circle and its center, per cube face, as the box of cells they fall in.
        var candidates = new HashSet<CubeCellGrid.Cell>();
        Span<int> minX = stackalloc int[6], minY = stackalloc int[6], maxX = stackalloc int[6], maxY = stackalloc int[6];
        foreach (Circle c in _circles)
        {
            minX.Fill(int.MaxValue); minY.Fill(int.MaxValue); maxX.Fill(int.MinValue); maxY.Fill(int.MinValue);
            double3 n = double3.Normalize(c.P);
            double3 t1 = double3.Normalize(double3.Cross(n, Math.Abs(n.Z) < 0.9 ? new double3(0, 0, 1) : new double3(1, 0, 0)));
            double3 t2 = double3.Cross(n, t1);
            double reach = Math.Sqrt(c.R2) + separation + 1.0;
            for (int k = -1; k < 16; k++)
            {
                double3 p = k < 0 ? c.P : c.P + (t1 * Math.Cos(k * Math.PI / 8.0) + t2 * Math.Sin(k * Math.PI / 8.0)) * reach;
                double2 uv = CubeCellGrid.DirectionToQscUv(p, out int face);
                int2 cell = CubeCellGrid.GetCellOnFace(uv, res);
                minX[face] = Math.Min(minX[face], cell.X); maxX[face] = Math.Max(maxX[face], cell.X);
                minY[face] = Math.Min(minY[face], cell.Y); maxY[face] = Math.Max(maxY[face], cell.Y);
            }
            for (int f = 0; f < 6; f++)
                for (int x = Math.Max(0, minX[f]); x <= Math.Min(res - 1, maxX[f]); x++)
                    for (int y = Math.Max(0, minY[f]); y <= Math.Min(res - 1, maxY[f]); y++)
                        candidates.Add(new CubeCellGrid.Cell(x, y, f));
        }
        m.Candidates = candidates.Count;
        double radius = earth.MeanRadius;
        bool first = true;
        foreach (CubeCellGrid.Cell cell in candidates)
        {
            GroundClutterRenderer.ExclusionData bits = GroundClutterRenderer.ExclusionData.AllIncluded;
            int cleared = 0;
            for (uint s = 0; s < Edge * Edge; s++)
            {
                if (!Inside(InstanceDir(cell, s, res) * radius)) continue;
                bits[(int)(s / 32)] &= ~(1u << (int)(s % 32));
                cleared++;
                if (first)
                {
                    first = false;
                    m.Sentinel = cell;
                    m.SentinelBit = s;
                }
            }
            if (cleared == 0) continue;
            m.Cells[cell] = bits;
            m.Slots += cleared;
        }
        return m;
    }

    /// <summary>Puts one ecotype's bits into the game's dictionary (keeping any the game set itself)
    /// and queues the changed cells for upload. Returns the number of cells changed.</summary>
    private static int Apply(Applied a)
    {
        int changed = 0;
        foreach (var (cell, ours) in a.Mask.Cells)
        {
            bool had = a.Placement.HasExclusions(cell);
            GroundClutterRenderer.ExclusionData cur = a.Placement.GetExclusionData(cell);
            bool diff = !had;
            for (int w = 0; w < 8; w++)
            {
                uint v = cur[w] & ours[w];
                if (v != cur[w]) diff = true;
                cur[w] = v;
            }
            if (!diff) continue;
            a.Placement.ExcludeCell(cell, cur);
            _renderer!.QueueExclusionUpload(_earth!.Hash, a.Index, cell);
            changed++;
        }
        return changed;
    }

    // ------------------------------------------------------------------ the shader's placement, ported
    /// <summary>The unit direction (planet-fixed, Ccf) of candidate instance <paramref name="subCellId"/>
    /// of a cell: GroundClutterCommon.glsl GetInstanceHashCoord, hash22, GetInstanceLocalUv and
    /// GetCellInstanceDirection. The shader adds an offset to the cell's center in fp32 to keep
    /// precision; the same point in double is simply the face coordinate below.</summary>
    internal static double3 InstanceDir(CubeCellGrid.Cell cell, uint subCellId, int res)
    {
        unchecked
        {
            uint sx = subCellId % Edge, sy = subCellId / Edge;   // subCellId = y * 16 + x
            uint seed = (uint)cell.X * 0x1f123bb5u ^ (uint)cell.Y * 0x5bd1e995u;
            uint hx = (sx * 17u + sy * 131u) ^ seed;
            uint hy = (sx * 269u + sy * 23u) ^ (seed * 0x9e3779b9u);
            const float inv = 1.0f / 4294967295.0f;
            float jx = Pcg32(hx ^ 0x7f4a7c15u, hy ^ 0x7f4a7c15u) * inv;
            float jy = Pcg32(hx ^ 0x2545f491u, hy ^ 0x2545f491u) * inv;
            const float sub = 1.0f / Edge;
            const float jitter = (float)GroundClutterRenderer.CLUTTER_JITTER_STRENGTH;
            float lx = (sx + 0.5f) * sub + (jx - 0.5f) * sub * jitter;
            float ly = (sy + 0.5f) * sub + (jy - 0.5f) * sub * jitter;
            // GetCellInstanceDirection: x runs with the face's u, the local y against its v.
            double u = (cell.X + (double)lx) / res;
            double v = (cell.Y + 1.0 - ly) / res;
            return CubeCellGrid.QscUvToDirection(cell.FaceId, new double2(u, v));
        }
    }

    private static uint Pcg32(uint vx, uint vy)
    {
        unchecked
        {
            uint rot = ((vx >> 28) + (vy >> 2)) & 31u;
            uint x = vx * 1664525u + 1013904223u;
            x ^= x >> 16;
            x *= 2246822519u;
            // A shift by 32 when rot is 0: C# masks it to 0 (x | x), a GPU gives x or 0 (x | 0). Same.
            return (x << (int)rot) | (x >> (int)(32u - rot));
        }
    }

    /// <summary>Compares the port with the GPU's collision positions, once per collideable ecotype,
    /// the first time the game has read some back (cells round a vessel on Earth).</summary>
    private static void CheckPort(GroundClutterRenderer r, Celestial earth)
    {
        foreach (Applied a in Live)
        {
            if (a.Mask.Checked) continue;
            ClutterEcotypePhysicalData phys = r.PlanetPhysicalData[earth.Hash][a.Index];
            if (!phys.EcotypeReference.Collideable)
            {
                a.Mask.Checked = true;
                continue;
            }
            int n = 0, cellsSeen = 0;
            double worst = 0.0, sum = 0.0;
            foreach (CubeCellGrid.Cell cell in phys.VesselGrid.loadedCells)
            {
                if (!phys.TryGetCellData(cell, out ReadOnlySpan<ClutterEcotypePhysicalData.CollisionData> inst) || inst.Length == 0) continue;
                cellsSeen++;
                double3 anchor = phys.VesselGrid.GetCellAnchorDirection(cell);
                foreach (ref readonly ClutterEcotypePhysicalData.CollisionData d in inst)
                {
                    double3 gpu = (anchor + double3.Unpack(in d.CcfDirDelta)).Normalized();
                    double err = (gpu - InstanceDir(cell, d.SubCellId, a.Mask.Resolution)).Length() * earth.MeanRadius;
                    worst = Math.Max(worst, err);
                    sum += err;
                    n++;
                }
                if (n >= 200) break;
            }
            if (n < 20) continue;      // not enough read back yet; try again in two seconds
            a.Mask.Checked = true;
            string msg = $"clutter clearing: placement check, {a.Mask.Ecotype}: {n} instances in {cellsSeen} cells read back from the GPU, " +
                         $"CPU copy off by {sum / n:F3} m on average, {worst:F3} m at worst";
            if (worst > 0.5) Log.Warn(msg + ". The copy of the shader no longer matches the game: the cleared area is not where the circles are.");
            else Log.Info(msg);
        }
    }

    // ------------------------------------------------------------------ hooks
    /// <summary>Loading a save empties the exclusions (GroundClutterRenderer.Reset); put ours back at
    /// once so no frame is drawn with the trees.</summary>
    [HarmonyPatch(typeof(GroundClutterPlacementData), nameof(GroundClutterPlacementData.Reset))]
    private static class AfterReset
    {
        [HarmonyPostfix]
        private static void Postfix(GroundClutterPlacementData __instance)
        {
            try
            {
                foreach (Applied a in Live)
                    if (ReferenceEquals(a.Placement, __instance) && _renderer is not null)
                        Apply(a);
            }
            catch (Exception e)
            {
                Log.Error($"clutter clearing after a reset failed: {e}");
            }
        }
    }

    /// <summary>Keeps the mod's bits out of the save file (see the class comment).</summary>
    [HarmonyPatch(typeof(GroundClutterPlacementData), nameof(GroundClutterPlacementData.SerializeSave))]
    private static class KeepOutOfSave
    {
        [HarmonyPostfix]
        private static void Postfix(GroundClutterPlacementData __instance, ClutterEcotypeSaveData data)
        {
            try
            {
                Mask? m = null;
                foreach (Applied a in Live)
                    if (ReferenceEquals(a.Placement, __instance)) m = a.Mask;
                if (m is null) return;
                for (int k = data.Excluded.Count - 1; k >= 0; k--)
                {
                    ClutterEcotypeSaveData.Cell c = data.Excluded[k];
                    if (!m.Cells.TryGetValue(new CubeCellGrid.Cell(c.X, c.Y, c.FaceId), out GroundClutterRenderer.ExclusionData ours)) continue;
                    bool all = true;
                    for (int w = 0; w < 8; w++)
                    {
                        c.ExclusionData[w] |= ~ours[w];
                        all &= c.ExclusionData[w] == uint.MaxValue;
                    }
                    if (all) data.Excluded.RemoveAt(k);
                    else data.Excluded[k] = c;
                }
            }
            catch (Exception e)
            {
                Log.Error($"keeping the clutter clearing out of the save failed (the save holds it, harmlessly in this build): {e}");
            }
        }
    }
}
