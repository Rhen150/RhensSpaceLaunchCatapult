using System.Numerics;
using BepuPhysics;
using BepuPhysics.Collidables;
using BepuPhysics.Trees;
using BepuUtilities.Memory;
using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The airfield's runway as a place to launch from (owner, 2026-11-23: "make the runway that is in
/// the catapult mod usable", and "make the launchpad point at the intersection of the hangar road and
/// the runway, so if a craft faces backwards it can still take off").
///
/// What was missing. The runway's fourteen 300 m pieces are in the game with their colliders, but
/// nothing put a craft on them: the game spawns a craft on the raw ground at a launch site, and most
/// of the runway stands on fill, up to tens of metres over that ground. And the game stands every
/// new craft on its tail, the way a rocket stands on a pad.
///
/// What this adds:
/// 1. A launch site "Kilimanjaro Runway" on the runway's centre line where the apron's taxiway meets
///    it (u = -1,320 m of the layout: 780 m of runway one way, 3,420 m the other). As with the sled's
///    site, an empty static object (LC_RunwaySite) carries the SurfaceHeight that lifts the game's
///    spawn from the raw ground to just over the deck. The deck's height is read from the runway
///    pieces' own collision shapes with a ray from above.
/// 2. A craft that first appears within <see cref="CaptureRadius"/> of that point is laid down once:
///    nose along the runway toward its long end, wheels down, its lowest point a hand's breadth over
///    the deck, at rest. After that one write the mod never touches it again. "Wheels down" and
///    "nose" are taken from the craft's ProcAeroParts gear when it has any (their legs' and their
///    rolling directions, whatever axis the craft was built along); otherwise the craft's -Z side
///    goes down and its +X is the nose, as on the sled.
/// </summary>
internal static class Runway
{
    public const string SiteId = "Kilimanjaro Runway";
    private const string PiecePrefix = "LC_Airfield_Runway_";
    private const string GearPrefix = "ProcAeroParts_Gear_";
    /// <summary>Layout numbers (data/sites/layout_*.json, airfield): the taxiway's station, the first piece's middle, a piece's length, m.</summary>
    private const double TaxiU = -1320.0, FirstMiddleU = -1950.0, PieceLength = 300.0;
    private const double CaptureRadius = 40.0;
    private const double SpawnGap = 0.5;          // m between the deck and a freshly spawned craft's reference point
    private const double LayGap = 0.15;           // m between the deck and the laid-down craft's lowest point

    private static bool _initTried;
    private static Celestial? _earth;
    private static double3 _spot, _fwd, _left, _up;     // on the deck, planet-fixed
    private static readonly HashSet<Vehicle> Seen = new();
    private static readonly BufferPool RayPool = new(16384);

    public static bool Ready => _earth is not null;

    /// <summary>Other places where a new craft is laid down on its wheels, as on the runway's launch site:
    /// the Cape airfield's hangars and runways (Cape.cs). At: the floor there, planet-fixed.</summary>
    private static readonly List<(Celestial Body, double3 At, double3 Fwd, double3 Left, double3 Up)> Spots = new();

    public static void AddSpot(Celestial body, double3 at, double3 fwd, double3 up) => Spots.Add((body, at, fwd, double3.Cross(up, fwd), up));

    private static readonly List<(string Name, Celestial Body, double3 A, double3 B)> ExtraStrips = new();

    /// <summary>A runway of another airfield (Cape.cs), for <see cref="Strips"/>.</summary>
    public static void AddStrip(string name, Celestial body, double3 a, double3 b) => ExtraStrips.Add((name, body, a, b));

    /// <summary>
    /// Every runway besides the Kilimanjaro one (that is <see cref="Ends"/>): its name and the two ends of its centre
    /// line, planet-fixed, on the surface. Read by name by ProcAeroParts' automatic landing (AutoLand.CatapultStrips),
    /// so keep the name and the shape.
    /// </summary>
    public static List<(string Name, Celestial Body, double3 A, double3 B)> Strips => ExtraStrips;

    /// <summary>
    /// The two ends of the runway deck's centre line, planet-fixed: its short end (780 m behind the launch
    /// site) and its long end (3,420 m ahead of it). Null until the runway has been found. Read by name by
    /// ProcAeroParts' automatic landing (AutoLand.CatapultRunway), so keep the name and the shape.
    /// </summary>
    public static (Celestial Body, double3 A, double3 B)? Ends
        => _earth is null ? null : (_earth, _spot + _fwd * (FirstMiddleU - PieceLength / 2.0 - TaxiU), _spot + _fwd * (FirstMiddleU - PieceLength / 2.0 + 14 * PieceLength - TaxiU));

    public static void Tick(Celestial earth)
    {
        if (_initTried) return;
        _initTried = true;
        try { Init(earth); }
        catch (Exception e) { Log.Error($"runway set-up failed: {e}"); _earth = null; }
    }

    private struct Nearest : IShapeRayHitHandler
    {
        public float T;
        public bool AllowTest(int childIndex) => true;
        public void OnRayHit(in RayData ray, ref float maximumT, float t, Vector3 normal, int childIndex)
        {
            if (t <= 1e-4f) return;
            if (t < T) T = t;
            if (t < maximumT) maximumT = t;
        }
    }

    /// <summary>The height over the raw ground of the topmost surface of one static object under a direction, or null.</summary>
    private static double? TopOver(Celestial earth, LandmarkReference piece, double3 dir)
    {
        if (piece.GetStaticObject() is not { } obj || !obj.CollisionShape.Exists) return null;
        const double from = 400.0;
        piece.GetAxesCcf(out double3 up, out double3 east, out double3 north);
        // The object's own frame, as the game sets its collider: X up, Y east, Z north, at its ground point GroundOffset up.
        double3 origin = piece.ForwardCcf * (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(piece.ForwardCcf)) + up * obj.GroundOffset;
        double3 d = dir * (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(dir) + from) - origin;
        ref BigCompound shape = ref ConstraintSim.ReadOnlyShapes.GetShape<BigCompound>(obj.CollisionShape.Index);
        RigidPose pose = RigidPose.Identity;
        var ray = new RayData
        {
            Origin = new Vector3((float)double3.Dot(d, up), (float)double3.Dot(d, east), (float)double3.Dot(d, north)),
            Direction = new Vector3(-1f, 0f, 0f),
        };
        float maxT = (float)(from + 50.0);
        var nearest = new Nearest { T = float.MaxValue };
        shape.RayTest(ref pose, ref ray, ref maxT, ConstraintSim.ReadOnlyShapes, RayPool, ref nearest);
        return nearest.T <= (float)(from + 50.0) ? from - nearest.T : null;
    }

    private static void Init(Celestial earth)
    {
        CelestialTemplate template = earth.BodyTemplate;
        var pieces = template.Locations.OfType<LandmarkReference>()
            .Where(l => l.Key.StartsWith(PiecePrefix, StringComparison.Ordinal)).OrderBy(l => l.Key, StringComparer.Ordinal).ToList();
        if (pieces.Count < 4) { Log.Warn($"runway: only {pieces.Count} runway pieces are placed; no runway launch site"); return; }

        // The taxiway's station between two piece middles.
        double k = (TaxiU - FirstMiddleU) / PieceLength;
        int i = Math.Clamp((int)Math.Floor(k), 0, pieces.Count - 2);
        double f = k - i;
        double3 dir = double3.Normalize(pieces[i].ForwardCcf * (1.0 - f) + pieces[i + 1].ForwardCcf * f);
        // Along the runway toward its long end (rising piece numbers).
        double3 along = pieces[^1].ForwardCcf - pieces[0].ForwardCcf;
        _up = dir;
        _fwd = double3.Normalize(along - double3.Dot(along, dir) * dir);
        _left = double3.Cross(_up, _fwd);

        double? top = null;
        foreach (LandmarkReference piece in new[] { pieces[i], pieces[i + 1] })
            if (TopOver(earth, piece, dir) is { } t && (top is null || t > top)) top = t;
        if (top is null) { Log.Warn("runway: no runway surface found under the launch point; no runway launch site"); return; }
        double ground = earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(dir);
        _spot = dir * (ground + top.Value);

        if (!template.Locations.Any(l => l.Key == SiteId))
        {
            var lm = new LandmarkReference
            {
                Key = SiteId,
                IsLaunchPad = true,
                StaticObjectReference = StaticSites.Ref("LC_RunwaySite"),
                Latitude = new RadianReference { Radians = Math.Asin(dir.Z) },
                Longitude = new RadianReference { Radians = Math.Atan2(dir.Y, dir.X) },
            };
            lm.OnDataLoad(template.Mod!);
            if (StaticSites.Resolve(lm))
                lm.GetStaticObject()!.Template.SurfaceHeight = new DistanceReference(top.Value + SpawnGap);
            else Log.Warn("runway: LC_RunwaySite is not loaded; a craft will spawn on the ground under the runway and be lifted from there");
            // Ahead of the runway's own pieces: the first launch pad whose footprint holds the point decides the spawn height.
            template.Locations.Insert(0, lm);
            StaticSites.Register(template, lm);
        }
        _earth = earth;
        Log.Info($"runway launch site '{SiteId}' at {Math.Asin(dir.Z) * 180.0 / Math.PI:F6}, {Math.Atan2(dir.Y, dir.X) * 180.0 / Math.PI:F6}: " +
                 $"deck {top.Value:F2} m over the raw ground, between pieces {pieces[i].Key} and {pieces[i + 1].Key}; " +
                 $"{TaxiU - (FirstMiddleU - PieceLength / 2):F0} m of runway behind, {pieces.Count * PieceLength - (TaxiU - (FirstMiddleU - PieceLength / 2)):F0} m ahead");
    }

    [HarmonyPatch(typeof(Vehicle), nameof(Vehicle.PrepareWorker))]
    private static class Lay
    {
        // A prefix, so the write lands before the worker's copy is staged (as the sled's hold).
        [HarmonyPrefix]
        private static void Prefix(Vehicle __instance, SimStep simStep)
        {
            if (!Ready && Spots.Count == 0) return;
            try { Step(__instance, simStep); }
            catch (Exception e) { Log.Error($"runway: laying a craft down failed: {e}"); }
        }
    }

    private static void Step(Vehicle v, SimStep simStep)
    {
        // Only a craft whose first frame is here: one that taxis onto the spot later is left alone.
        if (Seen.Contains(v)) return;
        PhysicsStates ps = v.GetPhysicsStatesMutable();
        if (!ps.Origin.BubFrame.IsCcf()) return;
        Seen.Add(v);
        double3 at = ps.Origin.PositionBub + ps.Kinematic.PositionPhys;
        if (v is KittenEva) return;
        // The Kilimanjaro runway's launch site, or one of the Cape airfield's.
        (Celestial Body, double3 At, double3 Fwd, double3 Left, double3 Up)? found = null;
        if (Ready && (at - _spot).Length() <= CaptureRadius) found = (_earth!, _spot, _fwd, _left, _up);
        else
            foreach (var s in Spots)
                if ((at - s.At).Length() <= CaptureRadius) { found = s; break; }
        if (found is not { } sp) return;

        // Which way is up and which way is forward for this craft: from its gear if it has any (a
        // ProcAeroParts gear part's +Z points up its leg and its +X is the way it rolls), whatever
        // axis the craft was built along. Without gear, +Z is its top and +X its nose, as on the sled.
        double3 top = double3.Zero, ahead = double3.Zero;
        int gear = 0;
        ReadOnlySpan<Part> parts = v.Parts.Parts;
        for (int i = 0; i < parts.Length; i++)
            if (!parts[i].IsSubPart && parts[i].Template.Id.StartsWith(GearPrefix, StringComparison.Ordinal))
            {
                top += double3.UnitZ.Transform(parts[i].Asmb2VehicleAsmb);
                ahead += double3.UnitX.Transform(parts[i].Asmb2VehicleAsmb);
                gear++;
            }
        if (gear > 0 && top.Length() > 0.5 * gear)
        {
            top = double3.Normalize(top);
            ahead -= double3.Dot(ahead, top) * top;
            // Gear that rolls in opposing directions (pods set back to back) gives no forward: then
            // the craft's +X, or whichever of its axes lies most across "up", is taken as the nose.
            if (ahead.Length() <= 0.3 * gear)
            {
                ahead = double3.UnitX - double3.Dot(double3.UnitX, top) * top;
                if (ahead.Length() < 0.3) ahead = double3.UnitZ - double3.Dot(double3.UnitZ, top) * top;
            }
            ahead = double3.Normalize(ahead);
        }
        else
        {
            gear = 0;
            top = double3.UnitZ;
            ahead = double3.UnitX;
        }
        // A craft does not stand level on its gear: the owner's FlyerTest_001 has its nose gear's tyres
        // 1.2 m lower than its mains', and laid level by its legs' direction its tail fell that far and
        // broke a main gear on the first frame of every test (2026-11-23). So "up" is square to the
        // plane through the lowest points of three gear parts (the widest three of them), and the craft
        // is set down on all of them at once.
        var feet = new List<double3>();
        for (int i = 0; i < parts.Length && gear > 0; i++)
            if (!parts[i].IsSubPart && parts[i].Template.Id.StartsWith(GearPrefix, StringComparison.Ordinal))
            {
                (double3 lo, double3 hi) = parts[i].BoundingBoxPartAsmb;
                double3 foot = double3.Zero;
                double depth = double.MaxValue;
                for (int c = 0; c < 8; c++)
                {
                    double3 corner = new double3((c & 1) == 0 ? lo.X : hi.X, (c & 2) == 0 ? lo.Y : hi.Y, (c & 4) == 0 ? lo.Z : hi.Z)
                        .Transform(parts[i].Asmb2VehicleAsmb) + parts[i].PositionVehicleAsmb;
                    if (double3.Dot(corner, top) < depth) { depth = double3.Dot(corner, top); foot = corner; }
                }
                // The middle of the part's underside, not one corner of it.
                double3 mid = (0.5 * (lo + hi)).Transform(parts[i].Asmb2VehicleAsmb) + parts[i].PositionVehicleAsmb;
                feet.Add(mid + top * (depth - double3.Dot(mid, top)));
            }
        if (feet.Count >= 3)
        {
            // The two feet furthest apart, and the one furthest from the line through them.
            int a = 0, b = 1;
            for (int i = 0; i < feet.Count; i++)
                for (int j = i + 1; j < feet.Count; j++)
                    if ((feet[i] - feet[j]).Length() > (feet[a] - feet[b]).Length()) { a = i; b = j; }
            double3 line = double3.Normalize(feet[b] - feet[a]);
            int third = -1;
            double off = 0.5;
            for (int i = 0; i < feet.Count; i++)
            {
                double3 d = feet[i] - feet[a];
                double away = (d - double3.Dot(d, line) * line).Length();
                if (i != a && i != b && away > off) { off = away; third = i; }
            }
            if (third >= 0)
            {
                double3 n = double3.Normalize(double3.Cross(feet[b] - feet[a], feet[third] - feet[a]));
                if (double3.Dot(n, top) < 0.0) n = -n;
                // Only a tilt of a few degrees is a craft standing on its gear; more is a craft whose gear points every way.
                if (double3.Dot(n, top) > 0.94)
                {
                    top = n;
                    ahead = double3.Normalize(ahead - double3.Dot(ahead, top) * top);
                }
            }
        }
        double3 side = double3.Cross(top, ahead);                 // the craft's left

        // Lowest point along "down", from the parts (the vehicle's own box is still empty on its first frames).
        (double3 bmin, double3 bmax) = v.Parts.ComputeBoundingBoxAsmb();
        OffsetMassProperties mp = v.Parts.ComputeInertMassPropertiesAsmb() + v.Parts.ComputePropellantMassPropertiesAsmb();
        double3 com = double3.Unpack(in mp.Offset);
        double low = double.MaxValue;
        for (int c = 0; c < 8; c++)
            low = Math.Min(low, double3.Dot(top, new double3((c & 1) == 0 ? bmin.X : bmax.X, (c & 2) == 0 ? bmin.Y : bmax.Y, (c & 4) == 0 ? bmin.Z : bmax.Z)));
        double belly = double3.Dot(top, com) - low;
        // With gear aboard, the lowest of their feet, not the craft's whole box: tilted to stand on its
        // gear, a 20 m box's far corner is a metre and more under the wheels, and the craft was set
        // down that much too high.
        if (feet.Count > 0) belly = double3.Dot(top, com) - feet.Min(f => double3.Dot(top, f));

        // Craft axes onto the runway's: nose along it, its left to the runway's left, its top up.
        double3 Image(double3 e) => sp.Fwd * double3.Dot(e, ahead) + sp.Left * double3.Dot(e, side) + sp.Up * double3.Dot(e, top);
        double3 ix = Image(double3.UnitX), iy = Image(double3.UnitY), iz = Image(double3.UnitZ);
        doubleQuat body2Ccf = doubleQuat.CreateFromRotationMatrix(new double4x4(
            ix.X, ix.Y, ix.Z, 0.0, iy.X, iy.Y, iy.Z, 0.0, iz.X, iz.Y, iz.Z, 0.0, 0.0, 0.0, 0.0, 1.0));
        double3 place = sp.At + sp.Up * (belly + LayGap);
        // Never write a pose that is not a number: the game would put the craft at the middle of the
        // planet (owner, 2026-11-23). Leave the craft where the game spawned it and say why.
        if (!(double.IsFinite(place.X + place.Y + place.Z) && double.IsFinite(body2Ccf.X + body2Ccf.Y + body2Ccf.Z + body2Ccf.W) && double.IsFinite(belly)))
        {
            Log.Error($"runway: could not work out how to lay '{v.Id}' down (up {top.X:F2} {top.Y:F2} {top.Z:F2}, forward {ahead.X:F2} {ahead.Y:F2} {ahead.Z:F2}, " +
                      $"lowest point {belly:F2} m, {gear} gear parts); left as the game spawned it");
            return;
        }
        ps.UpdateFromSurface(simStep.NextTime, sp.Body, place, body2Ccf, Situation.Maneuvering);
        ps.Kinematic.VelocityPhys = -ps.Origin.VelocityBub;       // at rest on the runway
        Log.Info($"runway: craft axes up {top.X:F2} {top.Y:F2} {top.Z:F2}, forward {ahead.X:F2} {ahead.Y:F2} {ahead.Z:F2}; box {bmin.X:F1} {bmin.Y:F1} {bmin.Z:F1} to {bmax.X:F1} {bmax.Y:F1} {bmax.Z:F1}; " +
                 $"it was at {(at - sp.At).Length():F1} m from the launch point, {double3.Dot(at - sp.At, sp.Up):F1} m over the deck");
        Log.Info($"runway: laid '{v.Id}' down on the deck, nose along the runway, {(gear > 0 ? $"wheels down by its {gear} gear parts" : "its -Z side down (no ProcAeroParts gear aboard)")}; " +
                 $"lowest point {belly:F2} m under its centre of mass, set {LayGap:F2} m over the deck");
    }
}
