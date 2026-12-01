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

    // per landmark: box corners in the object's frame (x up, y east, z north) and each box's centre
    // and half diagonal, read once from its static object
    private sealed class Boxes
    {
        public double3[] Corners = [];          // 8 per box
        public double3[] Centres = [];
        public double[] Radii = [];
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
        foreach (ColliderModule.Template module in so.Template.Colliders)
        {
            foreach (ColliderTemplate c in module.Colliders)
            {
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
            GroundCcf = lm.ForwardCcf * (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(lm.ForwardCcf)),
            Extent = corners.Count == 0 ? 0.0 : corners.Max(c => c.Length()),
        };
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
            if (!Cache.TryGetValue(lm, out Boxes? b) || b.Centres.Length == 0) continue;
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
