using Brutal.ImGuiApi;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// Shows the catapult's collision boxes in the running game, drawn as wire boxes over the scene
/// (owner, 2026-11-19: "can you visualize the collisions ... in runtime"). Switched on with the
/// "Show collisions" box in the Catapult window, or by the word "colliders" in a test request.
///
/// What is drawn:
/// - every box of the station and track within <see cref="Range"/> of the camera: grey for objects
///   the game is not colliding the flown craft with, green for the one it is (KSA collides a craft with
///   the static object of the nearest launch-pad landmark within 300 m only, see
///   ConstraintSim.UpdateStaticObjectCollider), orange for the boxes inside the physics engine's look-ahead
///   of the craft (its speed times one 1/60 s step, plus the craft's size). Orange boxes are the ones that
///   can give the craft contacts, including the straight-line guesses that tipped the craft into the
///   trough before the release stretch was left bare (tools/make_ksa_mod.py, drop_release_colliders);
/// - convex hulls (tools/hull_colliders.py, 2026-12-05) the same way, as the edges of their faces;
/// - the craft's own colliders, by the game's own debug drawing (Program.DrawColliders);
/// - red circles where the game reported real overlap between the craft and anything, for 3 s, sized by
///   the overlap depth (ContactProbe);
/// - "ground contact" over the craft while the game flags it as touching the ground or a pad.
/// The boxes are read from the loaded static objects and placed the way the game places them
/// (landmark ground point, GroundOffset, up/east/north axes), so they show what the physics uses.
/// </summary>
internal static class ColliderView
{
    public static bool On;
    private const double Range = 1500.0;          // m from the camera
    private const double StepSeconds = 1.0 / 60.0;
    private static bool _gameFlagBefore;
    private static bool _wasOn;

    private static readonly byte4 Idle = new(170, 175, 190, 110);
    private static readonly byte4 Active = new(80, 220, 120, 190);
    private static readonly byte4 InReach = new(255, 165, 40, 240);
    private static readonly byte4 Hit = new(255, 60, 60, 255);
    private static readonly byte4 HullIdle = new(150, 190, 230, 130);       // hulls in blue, so they tell from boxes
    private static readonly byte4 HullActive = new(90, 190, 255, 210);

    // per landmark: box corners in the object's frame (x up, y east, z north) and each box's centre
    // and half diagonal, read once from its static object
    private sealed class Boxes
    {
        public double3[] Corners = [];          // 8 per box
        public double3[] Centres = [];
        public double[] Radii = [];
        public double3[] HullEdges = [];        // two ends per edge, every hull's one after another
        public int[] HullStart = [];            // where each hull's edges begin in HullEdges; one more entry than hulls
        public double3[] HullCentres = [];
        public double[] HullRadii = [];
        public double3 GroundCcf;               // the landmark's ground point, as the physics takes it
        public double Extent;                   // farthest corner from the object's origin, m
    }
    internal static double GameDrawMs;
    private static readonly System.Diagnostics.Stopwatch GameClock = new();

    // times the game's own drawing of a craft's colliders (Program.DrawColliders), for the log line
    [HarmonyLib.HarmonyPatch(typeof(ColliderDebugDraw), nameof(ColliderDebugDraw.Draw))]
    private static class TimeGameDraw
    {
        [HarmonyLib.HarmonyPrefix]
        private static void Prefix() => GameClock.Restart();

        [HarmonyLib.HarmonyPostfix]
        private static void Postfix() => GameDrawMs += GameClock.Elapsed.TotalMilliseconds;
    }

    private static Vehicle? _sizedFor;
    private static double _craftRadius;
    private static readonly System.Diagnostics.Stopwatch Clock = new();
    private static double _drawMs, _logAt;
    private static int _frames, _drawn;
    private static readonly Dictionary<LandmarkReference, Boxes> Cache = new();

    private record struct Mark(double3 Ccf, float Depth, double Time);
    private static readonly List<Mark> Marks = new();
    private static double _now;

    public static void AddHit(double3 ccf, float depth) => ContactQueue.Enqueue((ccf, depth));
    private static readonly System.Collections.Concurrent.ConcurrentQueue<(double3, float)> ContactQueue = new();

    public static void Gui(double dt)
    {
        if (On != _wasOn)
        {
            // the game's own drawing of the craft's colliders goes on and off with ours
            if (On)
            {
                _gameFlagBefore = Program.DrawColliders;
                Program.DrawColliders = true;
            }
            else Program.DrawColliders = _gameFlagBefore;
            _wasOn = On;
        }
        _now += dt;
        while (ContactQueue.TryDequeue(out (double3 P, float D) c)) Marks.Add(new Mark(c.P, c.D, _now));
        Marks.RemoveAll(m => _now - m.Time > 3.0);
        if (!On || Sled.Earth is not { } earth) return;
        try
        {
            Clock.Restart();
            Draw(earth);
            _drawMs += Clock.Elapsed.TotalMilliseconds;
            if (++_frames >= 300 || _now - _logAt > 10.0)
            {
                Log.Info($"collision view: {_drawn} boxes drawn, {_drawMs / _frames:F2} ms per frame on the CPU; the game's craft collider drawing " +
                         $"{GameDrawMs / _frames:F2} ms; {_frames / Math.Max(_now - _logAt, 1e-6):F0} frames a second");
                _drawMs = 0.0;
                GameDrawMs = 0.0;
                _frames = 0;
                _logAt = _now;
            }
        }
        catch (Exception e)
        {
            Log.Error($"collision view failed, switched off: {e}");
            On = false;
        }
    }

    private static Boxes Read(LandmarkReference lm, StaticObject so, Celestial earth)
    {
        var corners = new List<double3>();
        var centres = new List<double3>();
        var radii = new List<double>();
        var hullEdges = new List<double3>();
        var hullStart = new List<int> { 0 };
        var hullCentres = new List<double3>();
        var hullRadii = new List<double>();
        foreach (ColliderModule.Template module in so.Template.Colliders)
        {
            foreach (ColliderTemplate c in module.Colliders)
            {
                if (c is ConvexHullColliderTemplate hull)
                {
                    try
                    {
                        double3[] p = HullPoints(hull);
                        if (p.Length < 4) continue;
                        double3 mid = default;
                        foreach (double3 v in p) mid += v;
                        mid /= p.Length;
                        double r = 0.0;
                        foreach (double3 v in p) r = Math.Max(r, (v - mid).Length());
                        AddHullEdges(p, hullEdges);
                        hullStart.Add(hullEdges.Count);
                        hullCentres.Add(mid);
                        hullRadii.Add(r);
                    }
                    catch (Exception e)
                    {
                        Log.Warn($"collision view: hull {c.Key} of {so.Template.Id} not drawn: {e.Message}");
                    }
                    continue;
                }
                if (c is not BoxColliderTemplate box) continue;
                doubleQuat q = QuaternionEx.CreateFromXyzRadians(c.Collider2Asmb.ToDouble3());
                double3 centre = c.LocationAsmb.ToDouble3();
                var half = new double3((double)box.LengthX / 2, (double)box.LengthY / 2, (double)box.LengthZ / 2);
                for (int k = 0; k < 8; k++)
                {
                    var s = new double3((k & 1) != 0 ? half.X : -half.X, (k & 2) != 0 ? half.Y : -half.Y, (k & 4) != 0 ? half.Z : -half.Z);
                    corners.Add(centre + s.Transform(q));
                }
                centres.Add(centre);
                radii.Add(half.Length());
            }
        }
        return new Boxes
        {
            Corners = corners.ToArray(),
            Centres = centres.ToArray(),
            Radii = radii.ToArray(),
            HullEdges = hullEdges.ToArray(),
            HullStart = hullStart.ToArray(),
            HullCentres = hullCentres.ToArray(),
            HullRadii = hullRadii.ToArray(),
            GroundCcf = lm.ForwardCcf * (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(lm.ForwardCcf)),
            Extent = Math.Max(corners.Count == 0 ? 0.0 : corners.Max(c => c.Length()), hullEdges.Count == 0 ? 0.0 : hullEdges.Max(c => c.Length())),
        };
    }

    /// <summary>A hull collider's points in the object's frame, from the mesh the game builds the hull from.</summary>
    private static double3[] HullPoints(ConvexHullColliderTemplate hull)
    {
        MeshReference? mesh = hull.Mesh?.Value;
        if (mesh?.HostPrimitives is null) return [];
        Span<float3> span = mesh.HostMesh.GetVertexSpan<float3>(RenderCore.MeshAttribute.Position);
        doubleQuat q = QuaternionEx.CreateFromXyzRadians(hull.Collider2Asmb.ToDouble3());
        double3 at = hull.LocationAsmb.ToDouble3();
        double3 scale = hull.ScaleValue;
        var p = new double3[span.Length];
        for (int i = 0; i < span.Length; i++)
            p[i] = at + new double3(span[i].X * scale.X, span[i].Y * scale.Y, span[i].Z * scale.Z).Transform(q);
        return p;
    }

    /// <summary>
    /// The edges of the convex hull of a few points, found the plain way: every plane through three of them that
    /// has all the others on one side is a face; of the points on a face, a pair is an edge if the rest of the
    /// face lies on one side of the line through them. Hulls here have 8 corners, 48 at most, and each is done
    /// once and kept.
    /// </summary>
    private static void AddHullEdges(double3[] p, List<double3> edges)
    {
        int n = p.Length;
        double size = 0.0;
        for (int i = 1; i < n; i++) size = Math.Max(size, (p[i] - p[0]).Length());
        double eps = Math.Max(1e-4 * size, 1e-4);
        var done = new HashSet<long>();
        var face = new List<int>();
        for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++)
        for (int k = j + 1; k < n; k++)
        {
            double3 nrm = double3.Cross(p[j] - p[i], p[k] - p[i]);
            double len = nrm.Length();
            if (len < eps * eps) continue;
            nrm /= len;
            bool above = false, below = false;
            face.Clear();
            for (int m = 0; m < n && !(above && below); m++)
            {
                double d = double3.Dot(p[m] - p[i], nrm);
                if (d > eps) above = true;
                else if (d < -eps) below = true;
                else face.Add(m);
            }
            if (above && below) continue;
            for (int a = 0; a < face.Count; a++)
            for (int b = a + 1; b < face.Count; b++)
            {
                int ia = face[a], ib = face[b];
                long key = (long)ia * n + ib;
                if (done.Contains(key)) continue;
                double3 side = double3.Cross(p[ib] - p[ia], nrm);
                bool left = false, right = false;
                foreach (int m in face)
                {
                    double d = double3.Dot(p[m] - p[ia], side);
                    if (d > eps) left = true;
                    else if (d < -eps) right = true;
                }
                if (left && right) continue;
                done.Add(key);
                edges.Add(p[ia]);
                edges.Add(p[ib]);
            }
        }
    }

    private static void Draw(Celestial earth)
    {
        Camera camera = Program.GetMainCamera();
        float2 viewportPos = ImGui.GetMainViewport().Pos;
        ImDrawListPtr list = ImGuiHelper.GetMainOverlayDrawList();
        doubleQuat ccf2Cce = earth.GetCcf2Cce();
        doubleQuat cce2Ccf = earth.GetCce2Ccf();
        double3 ToEgo(double3 ccf) => camera.EclToEgo(earth.GetPositionEclFromCce(ccf.Transform(ccf2Cce)));
        float2 Screen(double3 ego) => viewportPos + camera.EgoToScreen(ego);

        // the flown craft: where it is, how far the physics looks ahead of it, which pad it collides with
        Vehicle? craft = Program.ControlledVehicle;
        double3 craftCcf = default, craftEgo = default;
        double reach = 0.0;
        LandmarkReference? active = null;
        if (craft is not null && craft.Parent == earth)
        {
            craftCcf = earth.GetPositionCceFromEcl(craft.GetPositionEcl()).Transform(cce2Ccf);
            craftEgo = ToEgo(craftCcf);
            if (craft != _sizedFor)
            {
                (double3 bmin, double3 bmax) = craft.Parts.ComputeBoundingBoxAsmb();
                _craftRadius = 0.5 * (bmax - bmin).Length();
                _sizedFor = craft;
            }
            reach = craft.GetSurfaceSpeed() * StepSeconds + _craftRadius;
        }
        // a craft on the sled is held "landed": the game does not collide it with anything
        bool held = craft is not null && craft == Sled.Held;
        double3 forward = camera.GetForwardEcl();
        _drawn = 0;

        Span<float2> pts = stackalloc float2[8];
        double best = 300.0 * 300.0;
        foreach (LandmarkReference lm in StaticSites.Placed)
        {
            if (lm.GetStaticObject() is not { } so) continue;
            if (!Cache.TryGetValue(lm, out Boxes? b)) Cache[lm] = b = Read(lm, so, earth);
            if (b.Centres.Length == 0) continue;
            double d2 = (b.GroundCcf - craftCcf).LengthSquared();
            if (craft is not null && d2 < best)
            {
                best = d2;
                active = lm;
            }
        }
        foreach (LandmarkReference lm in StaticSites.Placed)
        {
            if (!Cache.TryGetValue(lm, out Boxes? b) || (b.Centres.Length == 0 && b.HullCentres.Length == 0)) continue;
            StaticObject so = lm.GetStaticObject()!;
            lm.GetAxesCcf(out double3 up, out double3 east, out double3 north);
            double3 o = ToEgo(b.GroundCcf + up * so.GroundOffset);
            if (o.Length() > Range + b.Extent) continue;
            double3 u = up.Transform(ccf2Cce), e = east.Transform(ccf2Cce), n = north.Transform(ccf2Cce);
            double3 Ego(double3 a) => o + u * a.X + e * a.Y + n * a.Z;
            bool isActive = lm == active;
            for (int i = 0; i < b.Centres.Length; i++)
            {
                double3 c = Ego(b.Centres[i]);
                double dist = c.Length();
                // out of range, or reaching behind the camera: a corner just in front of the eye
                // projects far off screen and smears a line across the view
                if (dist > Range || double3.Dot(c, forward) < b.Radii[i] + 1.0) continue;
                bool near = isActive && !held && (c - craftEgo).Length() - b.Radii[i] < reach;
                bool ok = true;
                for (int k = 0; k < 8 && ok; k++)
                {
                    pts[k] = Screen(Ego(b.Corners[8 * i + k]));
                    ok = !float.IsNaN(pts[k].X);
                }
                if (!ok) continue;
                ImGuiHelper.DrawWireBox(list, pts, near ? InReach : isActive ? Active : Idle, near ? 2.5f : isActive ? 1.5f : 1f);
                _drawn++;
            }
            for (int i = 0; i < b.HullCentres.Length; i++)
            {
                double3 c = Ego(b.HullCentres[i]);
                if (c.Length() > Range || double3.Dot(c, forward) < b.HullRadii[i] + 1.0) continue;
                bool near = isActive && !held && (c - craftEgo).Length() - b.HullRadii[i] < reach;
                byte4 colour = near ? InReach : isActive ? HullActive : HullIdle;
                float thick = near ? 2.5f : isActive ? 1.5f : 1f;
                for (int k = b.HullStart[i]; k < b.HullStart[i + 1]; k += 2)
                {
                    float2 p0 = Screen(Ego(b.HullEdges[k])), p1 = Screen(Ego(b.HullEdges[k + 1]));
                    if (!float.IsNaN(p0.X) && !float.IsNaN(p1.X)) list.AddLine(in p0, in p1, colour, thick);
                }
                _drawn++;
            }
        }

        foreach (Mark m in Marks)
        {
            float2 p = Screen(ToEgo(m.Ccf));
            if (float.IsNaN(p.X)) continue;
            ImGuiHelper.DrawCircle(list, p, 6f + 40f * Math.Min(m.Depth, 1f), Hit, 2.5f);
        }
        if (craft is not null && (held || craft.Situation.HasTerrainContact()))
        {
            float2 p = Screen(craftEgo);
            if (!float.IsNaN(p.X))
            {
                if (held) list.AddText(p + new float2(12f, -20f), 0xFFFFFFFFu, "on the sled: not collided");
                else list.AddText(p + new float2(12f, -20f), 0xFF3C3CFFu, "ground contact");
            }
        }
    }
}
