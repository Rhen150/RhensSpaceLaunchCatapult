using System.Globalization;
using Brutal.ImGuiApi;
using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The sled as a launch site (Rhen's choice, 2026-11-16: "the rocket spawns on it and the mod
/// carries it up the track").
///
/// How it plays:
/// 1. The mod adds a launch site "Kilimanjaro Catapult" at the start of the track. It has no static
///    object of its own; it only gives the launch menu a place to spawn at.
/// 2. A craft that is landed within <see cref="CaptureRadius"/> of the sled's start is picked up: laid
///    on the sled's deck, nose along the track, and held there.
/// 3. The catapult window's Launch button starts the run. The sled accelerates at a constant rate
///    to the release speed the player set in the window (up to 650 m/s, at 4 g), holds it to the top of the track's pull-up, and lets
///    the craft go there along the track. From there the game's own physics flies it and the mod does
///    nothing more to it.
/// 4. The empty sled brakes to the end of the track, waits, and goes back to the start.
/// 5. A craft that arrives at a catapult already used finds it ready all the same: the sled is brought
///    back at once if it is still away, a craft left on it unlaunched is recovered, and so is anything
///    standing still near the start or on the track (ClearArea).
///
/// How the craft is moved. KSA runs physics on worker threads from a copy of each vehicle's state
/// made in Vehicle.PrepareWorker on the main thread. A Harmony prefix there overwrites the held
/// craft's state every frame with PhysicsStates.UpdateFromSurface and Situation.Landed. A landed
/// craft is "on rails": the worker skips gravity, drag and collision and re-emits the position and
/// attitude it was given (PhysicsBubble.ApplySurfaceMotion). So nothing pushes the craft; it is placed
/// along the path as a function of simulation time, and the release is one last write with the track
/// velocity and Situation.Maneuvering. The Airships mod writes vehicle properties from the same hook.
/// Known soft spot: a craft with engines or SAS active drops off rails for that frame and runs real
/// physics from the placed state; the next frame places it again.
///
/// How the sled is drawn. Its three units are StaticObjects (LC_Carrier_0..2 in
/// LaunchCatapultAssets.xml) with no landmark, so the game loads them and draws nothing. A postfix on Universe.UpdateRenderData adds each
/// unit per viewport at its pose on the rail, the way LocationReference draws a launch pad.
///
/// The path comes from LaunchCatapultTrack.txt (tools/make_ksa_mod.py): the guideway underside every
/// 2 m as latitude, longitude and height above sea level. Distances are measured along those points
/// in the game's own space, so the flat-map scale of the Blender model does not enter.
///
/// Untested in game as of this writing.
/// </summary>
internal static partial class Sled
{
    public const string SiteId = "Kilimanjaro Catapult";
    private const double CaptureRadius = 60.0;    // m from the deck point over the sled's start
    // Where the craft is let go, and nothing after it. Rhen's rule (2026-11-17): "after release the
    // catapult shouldn't do anything". The release is one write of the track's velocity; from then on the
    // game's physics has the craft and the mod never touches it again.
    //
    // The release point is the top of the pull-up: the place after the end of the acceleration where the
    // track is steepest. The alignment's own release chainage (where 650 m/s is reached) comes 280 m
    // earlier, and the track is still curving upward there, 22.8 degrees on its way to 25.8. Let go at
    // that point a craft flies straight on while the rail rises into its path: it was 13 m below the
    // rail a second later (Rhen: "it's supposed to pull a few gs and go up but it flies through the
    // rails instead"). Earlier tries papered over this with a mod-flown arc after release, first a
    // free-fall one, then a 3 g pull-up; both are gone. From the top of the pull-up the track only falls
    // away: a free-falling craft is 0.4 m clear of the rail line after 0.1 s, 2.5 m after 0.25 s and
    // 45 m after 1 s. Between the end of the acceleration and the release the sled holds its speed.
    private const double ReleaseSearch = 600.0;   // m after the end of the acceleration to look for the steepest point
    private const double SpawnGap = 1.0;          // m between the deck and a freshly spawned craft
    private const double ParkSeconds = 10.0;      // the empty sled's wait at the end before it returns
    // Making room for the next craft (ClearArea): anything standing still this near the sled's start, or this near
    // the track's line anywhere along it, is in the way.
    private const double ClearRadius = 80.0, ClearTrack = 20.0, ClearSpeed = 3.0;
    internal const double DeckClearance = 0.05;  // m between the deck and the craft's lowest side (EditorGhost too)

    private enum Phase { Waiting, Armed, Running }

    // ---- the path
    private static double3[] _p = [];             // planet-fixed (Ccf) positions of the guideway underside
    private static double[] _len = [];            // true distance along the path to each point
    private static double _startLen, _accelEndLen, _releaseLen, _stopLen;
    private static double _releaseSpeed, _accel, _brake, _deckTop, _releaseSlopeDeg;
    // The release speed is the player's choice (2026-12-09: players' craft broke up at the design speed, and the
    // Rhen asked for "a slider to adjust power at launch"). The track's design speed is the most; the least is
    // the slowest an unpowered craft can be let go at and still fly clear of the track (MinSafeSpeed). The
    // acceleration follows from it over the same stretch of track: 4 g at 650 m/s, 0.85 g at 300.
    private static double _designSpeed, _minSpeed;
    /// <summary>The release speed the player picked, m/s; NaN for the track's design speed. Kept in the settings file.</summary>
    internal static double ChosenSpeed = double.NaN;
    // The sled's units, front to back as in the file: static object id, the unit's middle ahead of the
    // sled's middle, and its two bogies from the unit's middle (m).
    private static readonly List<(string Id, double Offset, double Rear, double Front)> Units = new();
    private const double BogieDefault = 5.75;     // m; the middle unit's bogies, which carry the craft
    private static Celestial? _earth;
    private static bool _initTried;

    // ---- the run
    private static Phase _phase = Phase.Waiting;
    private static Vehicle? _held;
    private static Lie.Pose _lie = Lie.Pose.None; // how the held craft lies on the deck: its own forward, left and up (Lie.cs)
    private static double _lieNext;               // simulation time of the next look at how it lies, while it waits
    private static double _belly;                 // craft's centre of mass above its lowest side when lying down (eased toward _lie.Belly)
    private static double _t0 = double.NaN;       // simulation time the run started, s
    private static double _now;                   // latest simulation time seen, s
    private static bool _launchRequested;
    private static Vehicle? _watch;               // the craft just released, logged for a second (never written to)
    private static double _watchT0;
    private static double3 _watchP0, _watchFwd;
    private static bool _onSled;                  // the held craft is on the deck (not on its free-fall arc)
    private static double _maxSide, _maxLift;     // largest offsets of the drawn craft from its place on the deck, m
    private static double3 _seenOffset;           // the game's drawn position of the craft from its centre of mass, sled axes
    private static double _maxLag;                // largest gap closed by drawing the sled under the craft, m
    private static int _offRails;                 // frames the game ran the held craft off rails during a run
    private static readonly HashSet<Vehicle> Released = new();
    private static string _status = "";

    public static bool Ready => _p.Length > 1 && _earth is not null;
    public static Vehicle? Held => _held;
    public static string StatusLine => _status;
    public static void RequestLaunch() => _launchRequested = true;

    /// <summary>When Launch was pressed and the run is waiting on the gear (NaN: not waiting), and the longest wait, s.</summary>
    private static double _launchWaitSince = double.NaN;
    private const double LaunchWaitMax = 20.0;
    private static bool _gearWarned;
    /// <summary>Since when the held craft's gear has read as stowed (NaN: not stowed), and how long it must before a launch, s.</summary>
    private static double _stowedSince = double.NaN;
    private const double StowedSettle = 2.0;
    internal static Vehicle? Watched => _watch;
    internal static Celestial? Earth => _earth;

    /// <summary>A planet-fixed direction in the track's axes at the release point: along, left, up.</summary>
    internal static double3 TrackDir(double3 d)
    {
        Chord(_releaseLen, -BogieDefault, BogieDefault, out _, out double3 f, out double3 l, out double3 n);
        return new double3(double3.Dot(d, f), double3.Dot(d, l), double3.Dot(d, n));
    }

    /// <summary>A planet-fixed point in the track's frame near the release: metres along from the
    /// release point, to the left of the centreline, and above the guideway underside.</summary>
    internal static double3 TrackCoords(double3 p)
    {
        double along = _releaseLen + double3.Dot(p - _watchP0, _watchFwd);
        for (int k = 0; k < 4; k++)
        {
            Chord(along, -BogieDefault, BogieDefault, out double3 cp, out double3 cf, out _, out _);
            along += double3.Dot(p - cp, cf);
        }
        Chord(along, -BogieDefault, BogieDefault, out double3 rp, out _, out double3 rl, out double3 rn);
        return new double3(along - _releaseLen, double3.Dot(p - rp, rl), double3.Dot(p - rp, rn));
    }

    /// <summary>Latitude and longitude of the launch site, degrees.</summary>
    public static (double Lat, double Lon) SiteLatLon()
    {
        Frame(_startLen, out double3 p0, out _, out _, out _);
        double3 d = double3.Normalize(p0);
        return (Math.Asin(d.Z) * 180.0 / Math.PI, Math.Atan2(d.Y, d.X) * 180.0 / Math.PI);
    }

    // ------------------------------------------------------------------ set-up
    public static void Tick(Celestial earth)
    {
        if (_initTried) return;
        _initTried = true;
        try
        {
            Init(earth);
        }
        catch (Exception e)
        {
            Log.Error($"sled set-up failed: {e}");
            _p = [];
        }
    }

    private static void Init(Celestial earth)
    {
        string? file = StaticSites.FindFile("LaunchCatapultTrack.txt");
        if (file is null)
        {
            Log.Info("no LaunchCatapultTrack.txt beside the mod: no sled");
            return;
        }
        if (earth.Id != "Earth") return;
        var inv = CultureInfo.InvariantCulture;
        var keys = new Dictionary<string, string>();
        var pts = new List<double3>();
        var chain = new List<double>();
        foreach (string raw in File.ReadAllLines(file))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] f = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (f[0] == "unit" && f.Length == 5)
            {
                Units.Add((f[1], double.Parse(f[2], inv), double.Parse(f[3], inv), double.Parse(f[4], inv)));
                continue;
            }
            if (f.Length == 2)
            {
                keys[f[0]] = f[1];
                continue;
            }
            if (f.Length < 5) continue;
            double lat = double.Parse(f[1], inv), lon = double.Parse(f[2], inv), h = double.Parse(f[3], inv);
            double3 dir = earth.GetDirCcfFromLatLon(lat, lon);
            pts.Add(dir * (earth.MeanRadius + CatapultMod.SeaLevelOffset(earth, dir) + h));
            chain.Add(double.Parse(f[0], inv));
        }
        if (pts.Count < 10) throw new InvalidDataException("the track file has no path");
        double Key(string k) => double.Parse(keys[k], inv);

        var len = new double[pts.Count];
        for (int i = 1; i < pts.Count; i++) len[i] = len[i - 1] + (pts[i] - pts[i - 1]).Length();
        double AtChainage(double s)
        {
            for (int i = 1; i < chain.Count; i++)
                if (chain[i] >= s)
                    return len[i - 1] + (len[i] - len[i - 1]) * (s - chain[i - 1]) / (chain[i] - chain[i - 1]);
            return len[^1];
        }
        _startLen = AtChainage(0.0);
        _accelEndLen = AtChainage(Key("release_chainage_m"));
        _stopLen = Math.Min(AtChainage(Key("stop_chainage_m")), len[^1] - 40.0);
        _releaseSpeed = Key("release_speed_mps");
        _accel = _releaseSpeed * _releaseSpeed / (2.0 * (_accelEndLen - _startLen));
        _deckTop = Key("deck_top_m");
        _p = pts.ToArray();
        _len = len;
        _earth = earth;
        // the release point: the steepest place within ReleaseSearch after the end of the acceleration
        _releaseLen = _accelEndLen;
        double steepest = double.MinValue;
        for (double at = _accelEndLen; at <= Math.Min(_accelEndLen + ReleaseSearch, _stopLen - 500.0); at += 2.0)
        {
            Chord(at, -BogieDefault, BogieDefault, out double3 cp, out double3 cf, out _, out _);
            double slope = double3.Dot(cf, double3.Normalize(cp));
            if (slope > steepest)
            {
                steepest = slope;
                _releaseLen = at;
            }
        }
        _releaseSlopeDeg = Math.Asin(steepest) * 180.0 / Math.PI;
        _designSpeed = _releaseSpeed;
        _minSpeed = MinSafeSpeed();
        EditorGhost.ReadSettings();
        ApplySpeed(double.IsNaN(ChosenSpeed) ? _designSpeed : ChosenSpeed);

        // The launch site: a landmark with no static object, at the sled's start.
        CelestialTemplate template = earth.BodyTemplate;
        if (!template.Locations.Any(l => l.Key == SiteId))
        {
            Frame(_startLen, out double3 p0, out _, out _, out _);
            double3 d = double3.Normalize(p0);
            var lm = new LandmarkReference
            {
                Key = SiteId,
                IsLaunchPad = true,
                StaticObjectReference = StaticSites.Ref("LC_LaunchSite"),
                Latitude = new RadianReference { Radians = Math.Asin(d.Z) },
                Longitude = new RadianReference { Radians = Math.Atan2(d.Y, d.X) },
            };
            lm.OnDataLoad(template.Mod!);
            // The game spawns a craft on the raw ground at the site, which is under the station's deck:
            // the first test craft appeared inside the structure and broke up. LC_LaunchSite is an empty
            // static object whose SurfaceHeight lifts the spawn to just over the sled's deck. First in
            // the list, because the first launch pad whose footprint holds the point decides.
            if (StaticSites.Resolve(lm))
            {
                double lift = p0.Length() + _deckTop + SpawnGap - (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(d));
                lm.GetStaticObject()!.Template.SurfaceHeight = new DistanceReference(lift);
                Log.Info($"launch site: craft spawn {lift:F1} m above the raw ground, {SpawnGap:F1} m over the sled's deck");
            }
            else Log.Warn("launch site: LC_LaunchSite is not loaded; craft will spawn on the ground under the deck");
            template.Locations.Insert(0, lm);
            StaticSites.Register(template, lm);
        }
        // a check on the collider angles written by the exporter: the box of LC_Track_16's middle trough
        // unit, Collider2Asmb (1.64103, -0.15991, 1.1548), should point its length along (0.428, 0.890, 0.157)
        // and its height along (0.904, -0.422, -0.074) in the object's up/east/north axes
        doubleQuat cq = QuaternionEx.CreateFromXyzRadians(new double3(1.64103, -0.15991, 1.1548));
        double3 cx = new double3(1.0, 0.0, 0.0).Transform(cq), cz = new double3(0.0, 0.0, 1.0).Transform(cq);
        Log.Info($"collider angle check: length axis ({cx.X:F3}, {cx.Y:F3}, {cx.Z:F3}), height axis ({cz.X:F3}, {cz.Y:F3}, {cz.Z:F3})");
        Log.Info($"sled ready: {_accel / 9.80665:F2} g for {_releaseSpeed / _accel:F1} s over {_accelEndLen - _startLen:F0} m to {_releaseSpeed:F0} m/s, " +
                 $"held for {_releaseLen - _accelEndLen:F0} m to the top of the pull-up, release at {_releaseSlopeDeg:F1} deg; " +
                 $"release speed {_minSpeed:F0} to {_designSpeed:F0} m/s (the least an unpowered craft clears the track at); " +
                 $"brakes at {_brake / 9.80665:F1} g over {_stopLen - _releaseLen:F0} m; " +
                 $"sled: {Units.Count(u => StaticObject.Find(u.Id) is not null)} of {Units.Count} units loaded; launch site '{SiteId}' added");
    }

    /// <summary>Sets the release speed, and the acceleration and braking that go with it over the fixed
    /// stretches of track. Only while the sled is at its start: the run's timing is worked out from these.</summary>
    private static void ApplySpeed(double v)
    {
        _releaseSpeed = Math.Clamp(v, _minSpeed, _designSpeed);
        _accel = _releaseSpeed * _releaseSpeed / (2.0 * (_accelEndLen - _startLen));
        _brake = _releaseSpeed * _releaseSpeed / (2.0 * (_stopLen - _releaseLen));
    }

    /// <summary>
    /// The slowest release speed, in steps of 10 m/s, at which a craft let go at the release point with no thrust
    /// and no drag stays clear of the track: its underside never more than half a metre below the deck line,
    /// which leaves the half metre to the top of the guideway trough (the deck is 3.25 m over the guideway
    /// underside, the trough's top 2.2 m). Followed under gravity until it is past the end of the track. A
    /// craft with its engines burning does better; this is the floor for one that is only thrown.
    /// </summary>
    private static double MinSafeSpeed()
    {
        const double Margin = -0.5, Dt = 0.01;
        Chord(_releaseLen, -BogieDefault, BogieDefault, out double3 r0, out double3 f0, out _, out double3 n0);
        for (double v = 100.0; v < _designSpeed; v += 10.0)
        {
            double3 p = r0 + n0 * (_deckTop + DeckClearance), vel = f0 * v;
            double along = _releaseLen, worst = double.MaxValue;
            for (double t = 0.0; t < 120.0; t += Dt)
            {
                double r = p.Length();
                vel -= p / r * (9.80665 * Math.Pow(_earth!.MeanRadius / r, 2) * Dt);
                p += vel * Dt;
                for (int k = 0; k < 3; k++)
                {
                    Chord(along, -BogieDefault, BogieDefault, out double3 cp, out double3 cf, out _, out _);
                    along += double3.Dot(p - cp, cf);
                }
                if (along >= _len[^1] - 10.0) break;
                Chord(along, -BogieDefault, BogieDefault, out double3 rp, out _, out _, out double3 rn);
                worst = Math.Min(worst, double3.Dot(p - rp, rn) - _deckTop);
                if (worst < Margin) break;
            }
            if (worst >= Margin) return v;
        }
        return _designSpeed;
    }

    // ------------------------------------------------------------------ the path
    /// <summary>Pose on the path at a true distance: the guideway underside, the forward direction,
    /// the track's left and its normal (up, tilted with the slope).</summary>
    private static void Frame(double length, out double3 pos, out double3 fwd, out double3 left, out double3 normal)
    {
        length = Math.Clamp(length, _len[0], _len[^1]);
        int lo = 0, hi = _len.Length - 1;
        while (hi - lo > 1)
        {
            int mid = (lo + hi) / 2;
            if (_len[mid] <= length) lo = mid; else hi = mid;
        }
        double u = (length - _len[lo]) / Math.Max(_len[hi] - _len[lo], 1e-9);
        pos = _p[lo] + (_p[hi] - _p[lo]) * u;
        // direction from the points 3 either side (12 m), so it turns smoothly over the 2 m segments
        int a = Math.Max(lo - 2, 0), b = Math.Min(hi + 2, _p.Length - 1);
        fwd = double3.Normalize(_p[b] - _p[a]);
        double3 up = double3.Normalize(pos);
        left = double3.Normalize(double3.Cross(up, fwd));
        normal = double3.Cross(fwd, left);
    }

    /// <summary>
    /// Pose of something riding on two bogies: its middle is `length` along the path, the bogies `rear`
    /// and `front` metres from the middle. It sits on the chord between the two bogie points, as a rigid
    /// unit on a curved rail does. (Set on the tangent at its middle, a 21.5 m unit stands 11 cm off the
    /// rail at its bogies in the tightest part of the pull-up, and the 65 m sled as one piece a metre.)
    /// </summary>
    private static void Chord(double length, double rear, double front, out double3 pos, out double3 fwd, out double3 left, out double3 normal)
    {
        Frame(length + rear, out double3 a, out _, out _, out _);
        Frame(length + front, out double3 b, out _, out _, out _);
        double t = -rear / (front - rear);
        pos = a + (b - a) * t;
        fwd = double3.Normalize(b - a);
        left = double3.Normalize(double3.Cross(double3.Normalize(pos), fwd));
        normal = double3.Cross(fwd, left);
    }

    /// <summary>Where the sled is and how fast, at a time since the run started: accelerate, hold the
    /// speed to the release point, brake, wait.</summary>
    private static void Motion(double tau, out double length, out double speed, out bool released, out bool done)
    {
        double tAccel = _releaseSpeed / _accel;
        double tRelease = tAccel + (_releaseLen - _accelEndLen) / _releaseSpeed;
        double tStop = tRelease + _releaseSpeed / _brake;
        released = tau >= tRelease;
        done = tau >= tStop + ParkSeconds;
        if (tau <= 0.0)
        {
            length = _startLen;
            speed = 0.0;
        }
        else if (tau < tAccel)
        {
            length = _startLen + 0.5 * _accel * tau * tau;
            speed = _accel * tau;
        }
        else if (tau < tRelease)
        {
            length = _accelEndLen + _releaseSpeed * (tau - tAccel);
            speed = _releaseSpeed;
        }
        else if (tau < tStop)
        {
            double d = tau - tRelease;
            length = _releaseLen + _releaseSpeed * d - 0.5 * _brake * d * d;
            speed = _releaseSpeed - _brake * d;
        }
        else
        {
            length = _stopLen;
            speed = 0.0;
        }
    }

    private static void SledNow(out double length, out double speed)
    {
        if (double.IsNaN(_t0))
        {
            length = _startLen;
            speed = 0.0;
            return;
        }
        Motion(_now - _t0, out length, out speed, out _, out bool done);
        if (done && _phase != Phase.Running)
        {
            _t0 = double.NaN;                 // back to the start, ready for the next craft
            length = _startLen;
            speed = 0.0;
        }
    }

    // ------------------------------------------------------------------ holding the craft
    [HarmonyPatch(typeof(Vehicle), nameof(Vehicle.PrepareWorker))]
    private static class Hold
    {
        // A prefix, so the write lands before PrepareFromVehicle stages the worker's copy.
        [HarmonyPrefix]
        private static void Prefix(Vehicle __instance, SimStep simStep)
        {
            if (!Ready) return;
            try
            {
                _now = simStep.NextTime.Seconds();
                Step(__instance, simStep);
            }
            catch (Exception e)
            {
                Log.Error($"sled hold failed, letting go: {e}");
                _held = null;
                _phase = Phase.Waiting;
            }
        }
    }

    private static void Step(Vehicle v, SimStep simStep)
    {
        PhysicsStates ps = v.GetPhysicsStatesMutable();
        if (v == _watch)
        {
            // Read only: the first second after release, every frame, for the log. Nothing is written
            // to the craft here.
            double since = _now - _watchT0;
            if (since > 1.0 || !ps.Origin.BubFrame.IsCcf()) _watch = null;
            else
            {
                double3 wat = ps.Origin.PositionBub + ps.Kinematic.PositionPhys;
                double3 wv = ps.Origin.VelocityBub + ps.Kinematic.VelocityPhys;
                double along = _releaseLen + double3.Dot(wat - _watchP0, _watchFwd);
                for (int k = 0; k < 4; k++)
                {
                    Chord(along, -BogieDefault, BogieDefault, out double3 cp, out double3 cf, out _, out _);
                    along += double3.Dot(wat - cp, cf);
                }
                Chord(along, -BogieDefault, BogieDefault, out double3 rp, out double3 rf, out double3 rl, out double3 rn);
                double3 nose = _lie.Fwd.Transform(ps.Kinematic.Body2Phys);
                Log.Info($"after release {since:F3} s: {along - _releaseLen:F0} m on, {double3.Dot(wat - rp, rn) - _deckTop - _belly:F2} m over the deck line, " +
                         $"{double3.Dot(wat - rp, rl):F2} m left, speed {wv.Length():F1}, nose {Math.Asin(Math.Clamp(double3.Dot(nose, rn), -1, 1)) * 180 / Math.PI:F1} deg up and " +
                         $"{Math.Asin(Math.Clamp(double3.Dot(nose, rl), -1, 1)) * 180 / Math.PI:F1} deg left of the rail, {ps.Props.Situation}");
            }
        }
        // A new craft at a catapult that has been used (Rhen, 2026-11-25: "can you also make the catapult
        // automatically reset and clear the area when it has already been used?"). Three things may be in its way:
        // a craft still held on the sled that was never launched, the sled itself away up the track after a
        // launch, and whatever is lying about from before. The first is recovered here, the other two just below.
        if (_held is not null && v != _held && _phase == Phase.Armed && ReferenceEquals(v, Program.ControlledVehicle)
            && !Released.Contains(v) && ps.Origin.BubFrame.IsCcf())
        {
            Frame(_startLen, out double3 q0, out _, out _, out double3 qn);
            if ((ps.Origin.PositionBub + ps.Kinematic.PositionPhys - (q0 + qn * _deckTop)).Length() <= CaptureRadius)
            {
                Log.Info($"sled: '{v.Id}' has come to the catapult while it still holds '{_held.Id}', which was never launched: that one is recovered");
                Remove(_held);
                _held = null;
                _phase = Phase.Waiting;
                _launchRequested = false;
            }
        }
        // The held craft was destroyed on the sled (Concordia on its wheels, 2026-12-09): nothing calls this for it any
        // more, so the sled stood frozen halfway up with its last status. It is let go here, on the next craft's or
        // wreck's step; the sled runs on to the end of its motion and comes back as after a launch.
        if (_held is { IsDisposed: true } lost)
        {
            Log.Warn($"sled: '{lost.Id}' was lost on the sled ({_status})");
            _status = $"Lost {lost.Id} on the sled";
            _held = null;
            _phase = Phase.Waiting;
            _launchRequested = false;
            _launchWaitSince = double.NaN;
        }
        if (_held is null)
        {
            // pick up a craft that is sitting near the sled's start
            if (_phase != Phase.Waiting || Released.Contains(v)) return;
            // Any situation: a fresh craft is caught on its first frame, before it can drop onto the deck.
            if (!ps.Origin.BubFrame.IsCcf()) return;
            Frame(_startLen, out double3 p0, out _, out _, out double3 n0);
            double3 at = ps.Origin.PositionBub + ps.Kinematic.PositionPhys;
            if ((at - (p0 + n0 * _deckTop)).Length() > CaptureRadius) return;
            if (!double.IsNaN(_t0))
            {
                // The sled is still away after the last launch (braking, parked at the top, or on its ten seconds'
                // wait): it is brought back to the start now, for the craft that has just arrived.
                Log.Info($"sled: back to the start at once for '{v.Id}' ({_now - _t0:F0} s after the last launch)");
                _t0 = double.NaN;
            }
            int cleared = ClearArea(v);
            if (cleared > 0) Log.Info($"sled: {cleared} craft or wreck{(cleared == 1 ? "" : "s")} recovered from the catapult to make room for '{v.Id}'");
            // How it lies, and its centre of mass above its lowest side (Lie.cs has the rule: by its landing
            // gear if it has any, else by its root part). Measured from the parts, as the launch menu does: on
            // the first frames after a spawn the vehicle's own bounding box is still empty (first test,
            // 2026-11-16: it gave 0.10 m for a craft 10.7 m across, the craft was half buried in the deck and
            // blew up 850 m down the track).
            _lie = Lie.Of(v.Parts, Lie.Stowed(v));
            _belly = _lie.Belly;
            _lieNext = _now + 0.25;
            _offRails = 0;
            _maxLag = _maxSide = _maxLift = 0.0;
            Log.Info($"sled: craft {_lie.Size.X:F1} m long, {_lie.Size.Y:F1} m wide, {_lie.Size.Z:F1} m tall as it lies, " +
                     (_lie.Gear > 0 ? $"by its {_lie.Gear} landing gear ({(_lie.Stowed ? "stowed: on its pods and body" : "down: on its wheels")})" : "by its root part") +
                     $"; forward is its own ({_lie.Fwd.X:F2}, {_lie.Fwd.Y:F2}, {_lie.Fwd.Z:F2}), away from the deck ({_lie.Up.X:F2}, {_lie.Up.Y:F2}, {_lie.Up.Z:F2})");
            _held = v;
            _phase = Phase.Armed;
            _launchRequested = false;
            _launchWaitSince = double.NaN;
            _stowedSince = _lie.Stowed ? _now - StowedSettle : double.NaN;      // stowed from the start: no wait
            Log.Info($"sled: picked up '{v.Id}' {(at - p0).Length():F0} m from the start; centre of mass {_belly:F2} m above its lowest side");
            // Always on its pods and body, never on its wheels (Lie.Raise has why): the gear goes up now, and the
            // craft settles lower as it does (the Armed step below follows it).
            if (_lie.Gear > 0 && !_lie.Stowed && Lie.Raise(v))
                Log.Info($"sled: raising the landing gear of '{v.Id}' for the run");
        }
        if (v != _held) return;
        // The game took the craft off rails last frame (engines, SAS, an animation...): count it.
        if (_phase == Phase.Running && ps.Props.Situation != Situation.Landed && _offRails++ == 0)
            Log.Warn($"sled: the game changed the held craft to {ps.Props.Situation} at {_now - _t0:F2} s; placing it again");

        if (_phase == Phase.Armed)
        {
            // While it waits it is looked at again four times a second: the game fills in the parts' colliders
            // a few frames after a spawn, and a craft whose landing gear goes up or down sits lower or higher
            // for it. The height follows at half a metre a second, so the craft settles and does not jump.
            if (_now >= _lieNext)
            {
                _lieNext = _now + 0.25;
                Lie.Pose now = Lie.Of(v.Parts, Lie.Stowed(v));
                if (now.Stowed != _lie.Stowed || Math.Abs(now.Belly - _lie.Belly) > 0.01)
                    Log.Info($"sled: the craft's centre of mass is now {now.Belly:F2} m above its lowest side (was {_lie.Belly:F2})" +
                             (now.Gear > 0 ? $", landing gear {(now.Stowed ? "stowed" : "down")}" : ""));
                _lie = now;
                if (!now.Stowed) _stowedSince = double.NaN;
                else if (double.IsNaN(_stowedSince)) _stowedSince = _now;
                if (now.Gear > 0 && !now.Stowed && Lie.Raise(v))
                    Log.Info($"sled: the landing gear of '{v.Id}' was lowered on the sled; raising it again");
            }
            double ease = 0.5 * Math.Clamp(simStep.DeltaTime, 0.0, 0.1);
            _belly += Math.Clamp(_lie.Belly - _belly, -ease, ease);
        }
        else if (_phase == Phase.Running && _now >= _lieNext)
        {
            // gear lowered during the run: straight back up (the craft is not lowered or raised for it mid-run)
            _lieNext = _now + 0.25;
            if (_lie.Gear > 0 && Lie.Raise(v) && !_gearWarned && (_gearWarned = true))
                Log.Warn($"sled: the landing gear of '{v.Id}' was lowered during the run, {_now - _t0:F1} s in; raising it again");
        }
        if (_phase == Phase.Armed && _launchRequested)
        {
            // Launch waits for the gear to be stowed and the craft to have settled onto its pods and body, so
            // the run never starts on wheels. Twenty seconds at most: a gear that never reads as stowed (a
            // broken one) does not keep the craft on the sled for ever.
            // Stowed for a moment, not just this frame: launched 1.3 s after the gear read as stowed, Concordia was
            // off rails for 53 frames at the start of the run (2026-12-09); with the gear up from the start, none.
            bool gearUp = _lie.Gear == 0 || !Lie.CanRaise || _lie.Stowed && _now - _stowedSince >= StowedSettle;
            bool settled = Math.Abs(_lie.Belly - _belly) < 0.02;
            if (double.IsNaN(_launchWaitSince)) _launchWaitSince = _now;
            bool tooLong = _now - _launchWaitSince > LaunchWaitMax;
            if ((gearUp && settled) || tooLong)
            {
                if (tooLong && !(gearUp && settled))
                    Log.Warn($"sled: launching '{v.Id}' after {LaunchWaitMax:F0} s with its landing gear {(gearUp ? "up but the craft not settled" : "not stowed")}");
                _phase = Phase.Running;
                _t0 = simStep.NextTime.Seconds();
                _launchRequested = false;
                _launchWaitSince = double.NaN;
                _gearWarned = false;
                Log.Info($"sled: launch, '{v.Id}'");
            }
        }
        double tau = _phase == Phase.Running ? _now - _t0 : 0.0;
        Motion(tau, out double length, out double speed, out bool released, out _);
        if (released)
        {
            length = _releaseLen;
            speed = _releaseSpeed;
        }
        // the craft rides the middle unit, so it takes that unit's pose: the chord between its bogies
        Chord(length, -BogieDefault, BogieDefault, out double3 pos, out double3 fwd, out double3 left, out double3 normal);
        double3 com = pos + normal * (_deckTop + DeckClearance + _belly);
        _onSled = true;
        // The craft's own forward goes along the track, its left to the track's left, its "away from the
        // deck" along the deck's normal (_lie). Each row is where one of the craft's axes ends up.
        double3 f = _lie.Fwd, l = _lie.Left, u = _lie.Up;
        double3 bx = fwd * f.X + left * l.X + normal * u.X, by = fwd * f.Y + left * l.Y + normal * u.Y, bz = fwd * f.Z + left * l.Z + normal * u.Z;
        doubleQuat body2Ccf = doubleQuat.CreateFromRotationMatrix(new double4x4(
            bx.X, bx.Y, bx.Z, 0.0, by.X, by.Y, by.Z, 0.0, bz.X, bz.Y, bz.Z, 0.0, 0.0, 0.0, 0.0, 1.0));
        double3 vel = fwd * speed;
        bool ccf = ps.Origin.BubFrame.IsCcf();

        if (!released)
        {
            ps.UpdateFromSurface(simStep.NextTime, _earth!, com, body2Ccf, Situation.Landed);
            if (ccf) ps.Kinematic.VelocityPhys = vel - ps.Origin.VelocityBub;      // so the speed read-outs show the run
            _status = _phase == Phase.Armed
                ? $"Holding {v.Id}"   // LAUNCH underlined while the run waits for the gear (SledPanel)
                : $"{speed:F0} m/s    {length - _startLen:F0} / {_releaseLen - _startLen:F0} m";
            return;
        }
        // release: one last write, off rails, with the track's velocity
        ps.UpdateFromSurface(simStep.NextTime, _earth!, com, body2Ccf, Situation.Maneuvering);
        if (ccf) ps.Kinematic.VelocityPhys = vel - ps.Origin.VelocityBub;
        else Log.Warn("sled: the craft's physics frame is not planet-fixed at release; its velocity was not set");
        double3 upDir = double3.Normalize(com);
        Log.Info($"sled: released '{v.Id}' at {speed:F1} m/s, {Math.Asin(double3.Dot(fwd, upDir)) * 180.0 / Math.PI:F1} deg above the horizon, " +
                 $"{com.Length() - _earth!.MeanRadius - CatapultMod.SeaLevelOffset(_earth, upDir):F0} m above sea level, {tau:F2} s after launch; " +
                 $"off rails on {_offRails} frames; the sled was drawn up to {_maxLag:F2} m from its clock position to stay under the craft " +
                 $"(the game's position for it is {_seenOffset.X:F2} m ahead, {_seenOffset.Y:F2} m left, {_seenOffset.Z:F2} m above its centre of mass); " +
                 $"the craft was drawn up to {_maxSide:F2} m sideways and {_maxLift:F2} m in height from its place on the deck");
        Released.Add(v);
        _watch = v;
        _watchT0 = _now;
        _watchP0 = pos;
        _watchFwd = fwd;
        _held = null;
        _phase = Phase.Waiting;
        _status = $"Released at {speed:F0} m/s";
    }

    // ------------------------------------------------------------------ making room
    /// <summary>
    /// Recovers a craft through the game's own queue, the way its Recover button does: the crew go home, and
    /// the craft and the wreckage that came off it are gone at the start of the next frame. It is marked as
    /// done with, so the sled does not pick it up in the frame it still has.
    /// </summary>
    private static void Remove(Vehicle craft)
    {
        Released.Add(craft);
        InputEvents.VehicleDestroyBuffer.Add(new InputEvents.VehicleDestroyData { Vehicle = craft, Recovered = true });
    }

    /// <summary>
    /// Clears the catapult for a craft that has just arrived: every other craft or wreck standing still within
    /// ClearRadius of the sled's start, or within ClearTrack of the track's line anywhere along it, is recovered.
    /// Left alone: the arriving craft, anything moving (a craft on its way off the end is not in the way),
    /// kittens on foot, and anything about another body. Returns how many went.
    /// </summary>
    private static int ClearArea(Vehicle arriving)
    {
        if (_earth is null || Universe.CurrentSystem is not { } system) return 0;
        Frame(_startLen, out double3 start, out _, out _, out _);
        var gone = new List<Vehicle>();
        ReadOnlySpan<Astronomical> all = system.All.AsSpan();
        for (int i = 0; i < all.Length; i++)
        {
            if (all[i] is not Vehicle other || ReferenceEquals(other, arriving) || other is KittenEva || other.IsDisposed) continue;
            if (other.Parent != _earth || Released.Contains(other) && other.GetSurfaceSpeed() > ClearSpeed) continue;
            if (other.GetSurfaceSpeed() > ClearSpeed) continue;
            double3 at = _earth.GetPositionCceFromEcl(other.GetPositionEcl()).Transform(_earth.GetCce2Ccf());
            bool inTheWay = (at - start).Length() < ClearRadius;
            if (!inTheWay && (at - start).Length() < _len[^1] + 2000.0)
                for (int k = 0; k < _p.Length && !inTheWay; k += 4)
                    inTheWay = (at - _p[k]).Length() < ClearTrack + 8.0;        // every fourth point: 8 m apart
            if (inTheWay) gone.Add(other);
        }
        foreach (Vehicle craft in gone) Remove(craft);
        if (gone.Count > 0) _cleared = $"Cleared {gone.Count} craft or wreck{(gone.Count == 1 ? "" : "s")} from the catapult";
        return gone.Count;
    }

    private static string _cleared = "";

    // ------------------------------------------------------------------ drawing the sled
    [HarmonyPatch(typeof(Universe), nameof(Universe.UpdateRenderData))]
    private static class Draw
    {
        [HarmonyPostfix]
        private static void Postfix(IViewport viewport, int frameIndex)
        {
            if (!Ready) return;
            using var perfZone = Perf.Zone(Perf.Sled);
            try
            {
                StaticSites.DrawHidden(viewport, frameIndex);
                SledNow(out double length, out _);
                Celestial e = _earth!;
                doubleQuat q = e.GetCcf2Cce();
                Camera camera = viewport.GetCamera();
                // While a craft is on the deck the sled is drawn under the craft as the game draws it this
                // frame, not where the sled's own clock puts it. The craft's state is written for the next
                // physics step, and what is on screen can be a step behind: at 650 m/s that is metres, and
                // the craft seemed to slide about on the deck (Rhen 2026-11-16: "the vehicle appears to
                // not be attached to the sled"). The craft's drawn position is projected onto the path.
                if (_held is { } held && _onSled)
                {
                    double3 seen = e.GetPositionCceFromEcl(held.GetPositionEcl()).Transform(e.GetCce2Ccf());
                    double h = _deckTop + DeckClearance + _belly;
                    if (_phase == Phase.Armed)
                    {
                        // Standing still, drawn and placed agree in time, so whatever separates them is where
                        // the game's position for a vehicle lies relative to its centre of mass (measured:
                        // not the same point). Kept in the sled's axes and taken off from here on.
                        Chord(_startLen, -BogieDefault, BogieDefault, out double3 sp, out double3 sf, out double3 sl, out double3 sn);
                        double3 d0 = seen - (sp + sn * h);
                        _seenOffset = new double3(double3.Dot(d0, sf), double3.Dot(d0, sl), double3.Dot(d0, sn));
                    }
                    double at = length;
                    for (int k = 0; k < 4; k++)
                    {
                        Chord(at, -BogieDefault, BogieDefault, out double3 cp, out double3 cf, out _, out _);
                        at += double3.Dot(seen - cp, cf) - _seenOffset.X;
                    }
                    if (Math.Abs(at - length) < 200.0)
                    {
                        _maxLag = Math.Max(_maxLag, Math.Abs(at - length));
                        length = at;
                        // what is left once the sled is under the craft: the craft off the deck sideways or in height
                        Chord(at, -BogieDefault, BogieDefault, out double3 rp, out _, out double3 rl, out double3 rn);
                        double3 off = seen - (rp + rn * h);
                        _maxSide = Math.Max(_maxSide, Math.Abs(double3.Dot(off, rl) - _seenOffset.Y));
                        _maxLift = Math.Max(_maxLift, Math.Abs(double3.Dot(off, rn) - _seenOffset.Z));
                    }
                }
                foreach ((string id, double offset, double rear, double front) in Units)
                {
                    StaticObject? unit = StaticObject.Find(id);
                    if (unit is null) continue;
                    Chord(length + offset, rear, front, out double3 pos, out double3 fwd, out double3 left, out double3 normal);
                    double3 p = camera.EclToEgo(e.GetPositionEclFromCce(pos.Transform(q)));
                    double3 x = fwd.Transform(q), y = left.Transform(q), z = normal.Transform(q);
                    // a unit's mesh: x forward, y left, z up, origin on the guideway underside under its middle
                    var m = new double4x4(x.X, x.Y, x.Z, 0.0, y.X, y.Y, y.Z, 0.0, z.X, z.Y, z.Z, 0.0, p.X, p.Y, p.Z, 1.0);
                    unit.UpdateRenderData(viewport, frameIndex, in m);
                }
            }
            catch (Exception e)
            {
                Log.Error($"sled draw failed: {e}");
                _p = [];                      // stop trying
            }
        }
    }

    // the panel: SledPanel.cs
}
