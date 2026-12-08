using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Text.Json.Nodes;
using Brutal.Numerics;
using HarmonyLib;
using KSA;
using KSA.Rendering.Lighting;

namespace LaunchCatapult;

/// <summary>
/// Makes the site's modelled lights work at night (Rhen, 2026-12-04: "add the lights to the
/// kilimanjaro facility? runway roads and catapult? as well as flood lights around the facility").
///
/// The lights are already in the meshes: 1,613 lenses on the runway, the apron, the station, the
/// track and the road's two gates. tools/make_ksa_lights.py reads them out of the export into
/// LaunchCatapultLights.txt, with each one's place in its object, its facing and its kind. This class
/// does two things with that list, every frame, once the Sun is low:
///
/// 1. A glow at every lens (LightPoints.cs draws them). This is what is seen from the air: the runway's
///    edge and centre lines, the green threshold, the red end, the blue taxiway, the red obstruction
///    lights up the track, the PAPI changing from red to white with the approach angle, the flashers.
///    A light's glow dims with the square of the distance beyond a "reach" set by its class, and never
///    shrinks under about a pixel, so a far light fades out instead of flickering.
///
/// 2. Real game lights for the lamps that are meant to light the ground: floodlights, street lights,
///    walkway lights (kind spot) and wall lamps (kind lamp). KSA's light system lights static objects
///    with up to 1,024 lights, but the ground itself with only the 8 strongest (ClusteredLightSystem,
///    GROUND_FORWARD_LIGHT_LIMIT), and every light costs something. So only the lamps near the camera
///    are given one each. Farther out a whole group of lamps (one mast, one stretch of walkway) is
///    replaced by a single wide light over its middle that carries the group's sum: from the air the
///    apron and the station are still pools of light, at a tenth of the lights. The one fades into the
///    other between seven tenths of RealRange and RealRange.
///
/// What is not here: lights along the link road between its gates and new masts. Those need poles
/// in the model first (blender/road.py, then the export and tools/make_ksa_lights.py again); a pole
/// that the list finds lights up with no change here.
///
/// The numbers in Tune were set by eye in the game. The KsaBridge command "lights" reads and sets them
/// in a running game, and can force the lights on in daylight.
/// </summary>
internal static class Lights
{
    /// <summary>Everything set by eye. Public fields so the "lights" command can set them by name.</summary>
    public static class Tune
    {
        public static float Force = -1f;            // -1: by the Sun; 0: off; 1: on
        public static float OnBelowDeg = 4f;        // the Sun's height at which the lights begin to come on
        public static float FullBelowDeg = -1f;     // and at which they are fully on
        public static float Gain = 40f;             // how bright a glow's middle is, in the picture's own units
        public static float EyeComp = 1f;           // 1: a glow keeps its look when another mod raises the exposure; 0: it does not
        public static float MinPx = 2f;             // the smallest glow, pixels of radius
        public static float RunwayReach = 2200f;    // metres within which a runway light is at full strength
        public static float TaxiReach = 450f;
        public static float ObstacleReach = 1400f;
        public static float FloodReach = 3000f;
        public static float LampReach = 500f;
        public static float BeaconReach = 8000f;
        public static float RunwayGlow = 0.5f;      // glow radius near to, metres
        public static float TaxiGlow = 0.3f;
        public static float ObstacleGlow = 1.0f;
        public static float FloodGlow = 1.8f;
        public static float LampGlow = 0.5f;
        public static float BeaconGlow = 2.5f;
        public static float RealRange = 900f;       // metres within which each lamp has a light of its own
        public static float RealMax = 96f;          // and the most such lights at once, nearest first
        public static float FarRange = 12000f;      // beyond this a group's single light is off as well
        public static float LightScale = 1f;        // multiplies every real light's strength
        public static float RangeScale = 1f;        // and how far it carries
        public static float FarScale = 0.6f;        // a group's single light against the sum of its lamps
    }

    private enum Kind : byte { Omni, Dir, Spot, Lamp, Guard, Flash, Papi, Beacon }
    private enum Class : byte { Runway, Taxi, Obstacle, Flood, Lamp, Beacon }

    private struct L
    {
        public Kind Kind;
        public Class Class;
        public float3 Color;
        public double3 Pos, Dir;        // in the object's frame: up, east, north
        public float Size, A, B;
        public float Bias;              // metres the glow is drawn towards the camera, out of its own lens
        public float Strength, Range, Outer, Inner;     // of its real light
        public int Group;
    }

    private sealed class Group
    {
        public double3 Centre;          // object frame, a little above the lamps' middle
        public float Strength, Range;
        public readonly List<int> Members = new();
        public double W;                // this frame: 0 each lamp on its own, 1 the single light
    }

    private sealed class Site
    {
        public required LandmarkReference Landmark;
        public required string Id;
        public L[] Lights = [];
        public Group[] Groups = [];
    }

    private static readonly List<Site> Sites = new();
    private static Celestial? _earth;
    private static bool _loaded;
    private static readonly Stopwatch Clock = Stopwatch.StartNew();
    private static readonly List<(double Dist, Light Light)> Near = new();
    private static int _total, _real, _far, _bridgeTries;
    private static bool _bridgeDone;
    private static double _sunDeg, _level;

    private static readonly float3 White = new(1.0f, 0.95f, 0.84f), Red = new(1.0f, 0.06f, 0.03f), Green = new(0.08f, 1.0f, 0.3f),
        Yellow = new(1.0f, 0.72f, 0.06f), Blue = new(0.1f, 0.25f, 1.0f), Lamp = new(1.0f, 0.94f, 0.84f);

    /// <summary>Once a frame from the mod's frame hook: loads the list when the sites are placed, and offers the bridge command.</summary>
    public static void Tick(Celestial earth)
    {
        if (!_bridgeDone && _bridgeTries++ < 600 && _bridgeTries % 60 == 1) Bridge();
        if (_loaded || StaticSites.Placed.Count == 0) return;
        _loaded = true;
        try
        {
            Load(earth);
        }
        catch (Exception e)
        {
            Log.Error($"lights failed to load: {e}");
        }
    }

    private static void Load(Celestial earth)
    {
        // The Kilimanjaro facility's list, then the Cape airfield's (tools/make_cape_extras.py; owner, 2026-12-08:
        // "before we commit we need lights on the cape runway"). Same columns; the Cape's lines may carry a
        // thirteenth, the light's class ("runway"), because its objects are 400 m squares, not named by what they hold.
        // Either may be missing: the Cape airfield is also packaged alone, without the Kilimanjaro facility
        // (RhensProceduralAeronautics_release/make_cape_package.py).
        string? file = StaticSites.FindFile("LaunchCatapultLights.txt"), cape = StaticSites.FindFile("LaunchCatapultCapeLights.txt");
        if (file is null && cape is null)
        {
            Log.Info("no LaunchCatapultLights.txt or LaunchCatapultCapeLights.txt beside the mod: the lights stay dark (tools/make_ksa_lights.py and tools/make_cape_extras.py write them)");
            return;
        }
        var inv = CultureInfo.InvariantCulture;
        var byId = new Dictionary<string, List<L>>(StringComparer.Ordinal);
        int unknown = 0;
        var lines = new List<string>();
        if (file is not null) lines.AddRange(File.ReadAllLines(file));
        if (cape is not null) lines.AddRange(File.ReadAllLines(cape));
        foreach (string raw in lines)
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 12 || !Enum.TryParse(p[1], ignoreCase: true, out Kind kind)) { unknown++; continue; }
            float F(int i) => float.Parse(p[i], inv);
            var l = new L
            {
                Kind = kind,
                Color = p[2] switch { "red" => Red, "green" => Green, "yellow" => Yellow, "blue" => Blue, _ => White },
                Pos = new double3(F(3), F(4), F(5)),
                Dir = new double3(F(6), F(7), F(8)),
                Size = F(9), A = F(10), B = F(11),
                Group = -1,
            };
            bool runway = p[0].StartsWith("LC_Airfield_Runway", StringComparison.Ordinal) || (p.Length > 12 && p[12] == "runway");
            bool red = p[2] == "red";
            l.Class = kind switch
            {
                Kind.Spot => Class.Flood,
                Kind.Lamp => Class.Lamp,
                Kind.Beacon => Class.Beacon,
                Kind.Papi or Kind.Flash => Class.Runway,
                Kind.Guard => Class.Taxi,
                _ => red && l.Size >= 0.15f ? Class.Obstacle
                     : runway ? Class.Runway
                     : p[2] == "white" ? Class.Lamp
                     : Class.Taxi,
            };
            // The glow is drawn at the lens's middle, which is inside the lens: it has to come out of it
            // towards the camera or the lens itself hides it. A panel is 15 mm thick; a ball's radius is
            // about 0.56 of its size (size is the square root of a quarter of its skin).
            l.Bias = kind is Kind.Spot ? 0.05f : kind is Kind.Lamp ? (l.Size < 0.45f ? 0.1f : 0.25f) : l.Size * 0.62f + 0.03f;
            if (kind is Kind.Spot)
            {
                // Strength by lit area squared: a floodlight's 0.22 m2 lens gives 250 (about 0.6 of full
                // light on the ground 20 m off), a 0.06 m2 walkway light 19 (2 on the path 3 m under it).
                l.Strength = MathF.Min(5000f * MathF.Pow(l.Size, 4f), 320f);
                l.Range = Math.Clamp(6f * MathF.Sqrt(l.Strength), 10f, 110f);
                bool down = l.Dir.X < -0.95;
                l.Outer = (down ? 72f : 62f) * MathF.PI / 180f;
                l.Inner = (down ? 40f : 30f) * MathF.PI / 180f;
            }
            else if (kind is Kind.Lamp)
            {
                l.Strength = MathF.Min(2500f * MathF.Pow(l.Size, 4f), 60f);
                l.Range = Math.Clamp(6f * MathF.Sqrt(l.Strength), 6f, 46f);
            }
            if (!byId.TryGetValue(p[0], out List<L>? list)) byId[p[0]] = list = new List<L>();
            list.Add(l);
        }

        int groups = 0, spots = 0;
        foreach (LandmarkReference lm in StaticSites.Placed)
        {
            if (!byId.TryGetValue(lm.Key, out List<L>? list)) continue;
            var site = new Site { Landmark = lm, Id = lm.Key, Lights = list.ToArray() };
            site.Groups = MakeGroups(site.Lights);
            groups += site.Groups.Length;
            spots += site.Lights.Count(x => x.Kind is Kind.Spot);
            _total += site.Lights.Length;
            Sites.Add(site);
        }
        _earth = earth;
        Log.Info($"lights: {_total} on {Sites.Count} objects ({spots} light the ground, in {groups} groups)" +
                 (unknown > 0 ? $"; {unknown} lines not understood" : "") +
                 (byId.Count > Sites.Count ? $"; {byId.Count - Sites.Count} objects of the list are not placed" : ""));
    }

    /// <summary>
    /// Lamps that light the ground, gathered by 120 m squares of an object: one mast's eight floodlights, one
    /// stretch of walkway. Far off, each group is one light (the class summary).
    /// </summary>
    private static Group[] MakeGroups(L[] lights)
    {
        var cells = new Dictionary<(int, int), Group>();
        var order = new List<Group>();
        for (int i = 0; i < lights.Length; i++)
        {
            if (lights[i].Kind is not Kind.Spot) continue;
            var key = ((int)Math.Floor(lights[i].Pos.Y / 120.0), (int)Math.Floor(lights[i].Pos.Z / 120.0));
            if (!cells.TryGetValue(key, out Group? g))
            {
                cells[key] = g = new Group();
                order.Add(g);
            }
            lights[i].Group = order.IndexOf(g);
            g.Members.Add(i);
        }
        foreach (Group g in order)
        {
            double3 sum = default;
            float strength = 0f;
            foreach (int i in g.Members)
            {
                sum += lights[i].Pos;
                strength += lights[i].Strength;
            }
            double3 mid = sum / g.Members.Count;
            double spread = 0.0, reach = 0.0;
            foreach (int i in g.Members)
            {
                double3 d = lights[i].Pos - mid;
                spread = Math.Max(spread, Math.Sqrt(d.Y * d.Y + d.Z * d.Z));
                reach = Math.Max(reach, lights[i].Range);
            }
            g.Centre = mid;
            g.Strength = strength;
            g.Range = (float)(spread + reach * 1.3);
        }
        return order.ToArray();
    }

    private static double Smooth(double a, double b, double x)
    {
        double t = Math.Clamp((x - a) / (b - a), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    [HarmonyPatch(typeof(Universe), nameof(Universe.UpdateRenderData))]
    private static class EachView
    {
        [HarmonyPostfix]
        private static void Postfix(IViewport viewport, int frameIndex)
        {
            if (_earth is null || Sites.Count == 0) return;
            using var perfZone = Perf.Zone(Perf.Lights);
            try
            {
                Frame(viewport, ReferenceEquals(viewport, Program.MainViewport));
            }
            catch (Exception e)
            {
                Log.Error($"lights switched off: {e}");
                Sites.Clear();
                LightPoints.Clear();
            }
        }
    }

    private static void Frame(IViewport viewport, bool main)
    {
        Celestial e = _earth!;
        if (main)
        {
            LightPoints.Clear();
            _real = _far = 0;
        }
        Camera camera = viewport.GetCamera();
        doubleQuat q = e.GetCcf2Cce();
        // A mod that turns the picture's exposure up at night (Moonlight's night eyes, 3 times) would turn
        // every glow into a white ball. The glows are drawn that much weaker, so a lamp looks the same.
        double set = GameSettings.Current.Graphics.TonemapExposure;
        double eyes = set > 1e-4 ? Math.Pow(Math.Clamp(set / Math.Max(Program.TonemapData.TonemapExposure, 1e-4), 0.05, 1.0), Tune.EyeComp) : 1.0;

        // How dark it is, at each object: the Sun's height over its ground. Until 2026-12-08 it was read once, at the
        // first object (Kilimanjaro), and the Cape airfield 8,000 km west stayed dark through its own night while
        // the Sun was up over Kilimanjaro (owner: "show me the airfield at night").
        double3 sun = -e.GetPositionEcl().Normalized();
        double nearest = double.MaxValue;
        double now = Clock.Elapsed.TotalSeconds;
        Near.Clear();
        foreach (Site site in Sites)
        {
            StaticObject? so = site.Landmark.GetStaticObject();
            if (so is null) continue;
            // the object's frame as the game draws its mesh (LocationReference.UpdateStaticObjectRenderData)
            double3 dirCce = site.Landmark.ForwardCcf.Transform(q);
            double3 origin = camera.EclToEgo(e.GetSurfacePositionEclFromCce(dirCce));
            double away = origin.Length();
            if (away > 250000.0) continue;
            double sunDeg = Math.Asin(Math.Clamp(double3.Dot(dirCce, sun), -1.0, 1.0)) * (180.0 / Math.PI);
            double level = Tune.Force >= 0f ? Math.Clamp(Tune.Force, 0f, 1f) : 1.0 - Smooth(Tune.FullBelowDeg, Tune.OnBelowDeg, sunDeg);
            if (main && away < nearest)
            {
                nearest = away;
                _sunDeg = sunDeg;
                _level = level;
            }
            if (level <= 0.001) continue;
            site.Landmark.GetAxesCcf(out double3 upCcf, out double3 eastCcf, out double3 northCcf);
            double3 up = upCcf.Transform(q), east = eastCcf.Transform(q), north = northCcf.Transform(q);
            origin += up * so.GroundOffset;

            // which groups are near enough for each lamp to have its own light
            foreach (Group g in site.Groups)
            {
                double3 c = origin + up * g.Centre.X + east * g.Centre.Y + north * g.Centre.Z;
                double dist = c.Length();
                g.W = Smooth(Tune.RealRange * 0.7, Tune.RealRange, dist);
                if (g.W > 0.0 && dist < Tune.FarRange)
                {
                    double fade = 1.0 - Smooth(Tune.FarRange * 0.7, Tune.FarRange, dist);
                    float strength = (float)(g.Strength * Tune.FarScale * Tune.LightScale * level * g.W * fade);
                    if (strength > 0.5f)
                    {
                        // from 12 m over the lamps, straight down, as wide as a light can be
                        Program.LightSystem.CreateLightInstance(Light.CreateSpotLight(c + up * 12.0, -up, g.Range * Tune.RangeScale + 12f,
                            1.5f, 1.1f, Lamp, strength), viewport);
                        if (main) _far++;
                    }
                }
            }

            L[] lights = site.Lights;
            for (int i = 0; i < lights.Length; i++)
            {
                ref L l = ref lights[i];
                double3 pos = origin + up * l.Pos.X + east * l.Pos.Y + north * l.Pos.Z;
                double dist = pos.Length();
                if (dist < 0.2) continue;
                double3 toViewer = pos * (-1.0 / dist);
                double3 dir = up * l.Dir.X + east * l.Dir.Y + north * l.Dir.Z;

                if (l.Strength > 0f)
                {
                    double own = l.Group >= 0 ? 1.0 - site.Groups[l.Group].W : 1.0 - Smooth(180.0, 260.0, dist);
                    float strength = (float)(l.Strength * Tune.LightScale * level * own);
                    if (strength > 0.05f)
                        Near.Add((dist, l.Kind is Kind.Spot
                            ? Light.CreateSpotLight(pos + dir * 0.05, dir, l.Range * Tune.RangeScale, l.Outer, l.Inner, Lamp, strength)
                            : Light.CreatePointLight(pos, l.Range * Tune.RangeScale, Lamp, strength)));
                }
                if (!main) continue;

                // how much of it this camera sees
                double seen = 1.0;
                float3 color = l.Color;
                switch (l.Kind)
                {
                    case Kind.Dir:
                        seen = Smooth(-0.05, 0.3, double3.Dot(dir, toViewer));
                        break;
                    case Kind.Spot:
                        seen = Smooth(-0.02, 0.45, double3.Dot(dir, toViewer));
                        break;
                    case Kind.Guard:
                        seen = Frac(now + l.A) < 0.5 ? 1.0 : 0.0;
                        break;
                    case Kind.Flash:
                        seen = Frac(now / Math.Max(l.A, 0.1) - l.B) * Math.Max(l.A, 0.1) < 0.08 ? 3.0 : 0.0;
                        break;
                    case Kind.Beacon:
                    {
                        // green, then white, every two and a half seconds (ICAO Annex 14 5.3.3: 20 to 30 a minute)
                        double t = Frac(now / 2.5);
                        seen = t < 0.08 || (t >= 0.5 && t < 0.58) ? 1.0 : 0.0;
                        if (t >= 0.5) color = White;
                        break;
                    }
                    case Kind.Papi:
                    {
                        // red under its setting angle, white over it, across 3 minutes of arc; seen only by
                        // an aircraft on the approach (B is the bearing it flies)
                        double elev = Math.Asin(Math.Clamp(double3.Dot(toViewer, up), -1.0, 1.0)) * (180.0 / Math.PI);
                        float white = (float)Math.Clamp((elev - l.A) / 0.05 + 0.5, 0.0, 1.0);
                        color = Red * (1f - white) + White * white;
                        double b = l.B * (Math.PI / 180.0);
                        double3 flies = north * Math.Cos(b) + east * Math.Sin(b);
                        seen = Smooth(0.1, 0.3, double3.Dot(toViewer, -flies)) * 1.5;
                        break;
                    }
                }
                if (seen <= 0.0) continue;
                (float reach, float glow) = l.Class switch
                {
                    Class.Runway => (Tune.RunwayReach, Tune.RunwayGlow),
                    Class.Taxi => (Tune.TaxiReach, Tune.TaxiGlow),
                    Class.Obstacle => (Tune.ObstacleReach, Tune.ObstacleGlow),
                    Class.Flood => (Tune.FloodReach * (l.Size / 0.47f), Tune.FloodGlow * (l.Size / 0.47f)),
                    Class.Beacon => (Tune.BeaconReach, Tune.BeaconGlow),
                    _ => (Tune.LampReach, Tune.LampGlow),
                };
                double dim = Math.Min(1.0, reach * reach / (dist * dist));
                float k = (float)(Tune.Gain * eyes * level * seen * dim);
                if (k < 0.004f) continue;
                double3 at = pos + toViewer * Math.Min(l.Bias, dist * 0.5);
                LightPoints.Add(new float3((float)at.X, (float)at.Y, (float)at.Z), glow, color * k, Tune.MinPx);
            }
        }

        if (Near.Count > 0)
        {
            Near.Sort(static (a, b) => a.Dist.CompareTo(b.Dist));
            int n = Math.Min(Near.Count, (int)Tune.RealMax);
            for (int i = 0; i < n; i++) Program.LightSystem.CreateLightInstance(Near[i].Light, viewport);
            if (main) _real = n;
        }
    }

    private static double Frac(double x) => x - Math.Floor(x);

    // ------------------------------------------------------------------ the KsaBridge command
    /// <summary>
    /// Registers "lights" with KsaBridge if it is loaded, by name, so this mod needs no reference to it
    /// (ProcAeroParts' BridgeCommands does the same). Looked for once a second for the first ten seconds.
    /// </summary>
    private static void Bridge()
    {
        Type? bridge = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a => a.GetName().Name == "KsaBridge")?.GetType("KsaBridge.Bridge");
        if (bridge is null) return;
        _bridgeDone = true;
        try
        {
            MethodInfo? reg = bridge.GetMethod("Register", new[] { typeof(string), typeof(Func<JsonObject, JsonObject>), typeof(string) });
            if (reg is null) { Log.Warn("KsaBridge has no Register(string, Func, string): the lights command is not offered"); return; }
            reg.Invoke(null, new object[] { "lights", (Func<JsonObject, JsonObject>)Command,
                "LaunchCatapult site lights: with no args reads their state; any Tune name sets it, e.g. Force (1 on, 0 off, -1 by the Sun), " +
                "Gain, MinPx, RunwayReach, FloodGlow, RealRange, RealMax, LightScale, RangeScale, FarScale, FarRange" });
            Log.Info("KsaBridge found: lights registered");
        }
        catch (Exception e)
        {
            Log.Error($"KsaBridge registration failed: {(e.InnerException ?? e).Message}");
        }
    }

    private static JsonObject Command(JsonObject args)
    {
        var unknown = new JsonArray();
        foreach (var (name, value) in args)
        {
            FieldInfo? f = typeof(Tune).GetFields(BindingFlags.Public | BindingFlags.Static)
                .FirstOrDefault(x => string.Equals(x.Name, name, StringComparison.OrdinalIgnoreCase));
            if (f is null || value is null) { unknown.Add(name); continue; }
            try
            {
                f.SetValue(null, (float)value.GetValue<double>());
            }
            catch (Exception)
            {
                unknown.Add(name);
            }
        }
        var tune = new JsonObject();
        foreach (FieldInfo f in typeof(Tune).GetFields(BindingFlags.Public | BindingFlags.Static))
            tune[f.Name] = Math.Round((float)f.GetValue(null)!, 3);
        var o = new JsonObject
        {
            ["objects"] = Sites.Count,
            ["lights"] = _total,
            ["sun_deg"] = Math.Round(_sunDeg, 1),
            ["level"] = Math.Round(_level, 2),
            ["glows_drawn"] = LightPoints.Drawn,
            ["glow_drawing"] = LightPoints.State,
            ["real_lights"] = _real,
            ["group_lights"] = _far,
            ["tune"] = tune,
        };
        if (unknown.Count > 0) o["not_understood"] = unknown;
        return o;
    }
}
