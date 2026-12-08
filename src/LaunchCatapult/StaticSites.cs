using System.Globalization;
using System.Reflection;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// Puts the catapult's static objects on Earth.
///
/// KSA draws a static object only where a Landmark with IsLaunchPad="true" names it
/// (LocationReference.UpdateStaticObjectRenderData), and a craft collides only with the nearest such
/// landmark within 300 m (ConstraintSim.UpdateStaticObjectCollider). Landmarks are children of the
/// Earth entry in the game's own Astronomicals.xml, which a mod's XML cannot extend, so they are
/// added here: one LandmarkReference per line of LaunchCatapultSites.txt, appended to Earth's
/// template once a world is loaded. The static objects themselves come from
/// LaunchCatapultAssets.xml, which KSA loads as ordinary mod content.
///
/// The game resolves a landmark's static object once, at load (StaticObject.ResolveAll), before
/// this runs, so the internal LocationReference.ResolveStaticObject is called by reflection.
///
/// Each object's origin was modelled at the ground height under its anchor. The log reports how far
/// the game's ground at that exact point is from the modelled height, so a wrong fit shows up as a
/// number, not as a floating or buried building.
/// </summary>
internal static class StaticSites
{
    private static bool _done;
    private static readonly List<LandmarkReference> Ours = new();
    internal static IReadOnlyList<LandmarkReference> Placed => Ours;
    private static Celestial? _earth;
    /// <summary>Where each placed object stands, in the planet's own turning axes, m from its centre. In step with Ours.</summary>
    private static double3[] _fixed = [];

    /// <summary>
    /// Draws the objects the game skips. The game draws a landmark's static object only while the
    /// camera is above the horizontal plane through the landmark's ground point (Camera.IsVisibleTo:
    /// a test meant for "is it on this side of the planet"). On a mountainside that hides every piece
    /// uphill of the camera: in the first launch test the track was invisible from the sled until the
    /// sled had climbed past each piece. This repeats LocationReference.UpdateStaticObjectRenderData
    /// for exactly the pieces that test rejects, within 150 km. Called from the sled's render hook.
    /// </summary>
    public static void DrawHidden(IViewport viewport, int frameIndex)
    {
        if (_earth is not { } e || Ours.Count == 0) return;
        Camera camera = viewport.GetCamera();
        doubleQuat q = e.GetCcf2Cce();
        // Far from all of it, nothing below can draw (its own limit is 150 km), and finding that out one place at
        // a time cost 1.3 ms of every frame anywhere on Earth or in orbit: each place had the game work out its
        // ground position under the camera's frame first (measured 2026-12-07, new game, the game's own recorder;
        // the owner: "i need to make sure nothing in my mods will cause problems for other people's potato
        // computers"). So the camera is put into the planet's own axes once, and each place's fixed position there
        // is compared with it: a subtraction. 160 km, a little over the 150 below, so that test still decides.
        if (_fixed.Length != Ours.Count)
        {
            _fixed = new double3[Ours.Count];
            for (int i = 0; i < _fixed.Length; i++)
                _fixed[i] = Ours[i].ForwardCcf * (e.MeanRadius + e.GetTerrainHeightFromDirCcf(Ours[i].ForwardCcf));
        }
        double3 cam = e.GetPositionCceFromEcl(camera.PositionEcl).Transform(e.GetCce2Ccf());
        for (int i = 0; i < Ours.Count; i++)
        {
            if ((cam - _fixed[i]).LengthSquared() > 160000.0 * 160000.0) continue;
            LandmarkReference lm = Ours[i];
            StaticObject? so = lm.GetStaticObject();
            if (so is null) continue;
            double3 dirCce = lm.ForwardCcf.Transform(q);
            if (camera.IsVisibleTo(dirCce, e)) continue;          // the game draws this one itself
            double3 p = camera.EclToEgo(e.GetSurfacePositionEclFromCce(dirCce));
            if (p.Length() > 150000.0) continue;
            lm.GetAxesCcf(out double3 upCcf, out double3 eastCcf, out double3 northCcf);
            double3 up = upCcf.Transform(q), east = eastCcf.Transform(q), north = northCcf.Transform(q);
            p += up * so.GroundOffset;
            var m = new double4x4(up.X, up.Y, up.Z, 0.0, east.X, east.Y, east.Z, 0.0, north.X, north.Y, north.Z, 0.0, p.X, p.Y, p.Z, 1.0);
            so.UpdateRenderData(viewport, frameIndex, in m);
        }
    }

    public static void Tick(Celestial earth)
    {
        if (_done) return;
        _done = true;
        try
        {
            Add(earth);
        }
        catch (Exception e)
        {
            Log.Error($"static sites failed: {e}");
        }
    }

    /// <summary>A data file installed beside the mod's DLL, or null.</summary>
    public static string? FindFile(string name)
    {
        // The mods/LaunchCatapult folder only when this DLL is not in a mod folder of its own. The Cape
        // airfield is also packaged alone (RhensCapeAirfield, RhensProceduralAeronautics_release/
        // make_cape_package.py), and it read the Kilimanjaro track, sites and lights out of an installed,
        // disabled LaunchCatapult beside it (clean-install test, 2026-12-08).
        string? own = Path.GetDirectoryName(typeof(StaticSites).Assembly.Location);
        bool ownMod = !string.IsNullOrEmpty(own) && File.Exists(Path.Combine(own, "mod.toml"));
        string?[] dirs = ownMod ? [own] :
        [
            own,
            Path.Combine(global::KSA.Constants.DocumentsFolderPath /* the profile; a Borea instance moves it */, "mods", "LaunchCatapult"),
        ];
        foreach (string? d in dirs)
        {
            if (string.IsNullOrEmpty(d)) continue;
            string p = Path.Combine(d, name);
            if (File.Exists(p)) return p;
        }
        return null;
    }

    /// <summary>The reference a landmark holds to its static object (KSA 2026.11: a StaticObject child
    /// element with a Ref, resolved to the template; before that, a plain id attribute).</summary>
    public static DataReference<StaticObjectTemplate> Ref(string id) =>
        new() { Ref = id, Value = StaticObject.Find(id)?.Template };

    /// <summary>
    /// Enters a landmark added at run time in the body's by-name lookup. The game fills that lookup
    /// once, when the body's data loads (CelestialTemplate.OnDataLoad), and its launch code finds the
    /// chosen site through it (Celestial.GetLocation in VehicleEditor and VehicleLaunchMenu): a site
    /// that is only in the Locations list shows in the menu and then launches nothing, or worse
    /// (owner, 2026-11-23: the Kilimanjaro pad "got placed in the center of the earth").
    /// </summary>
    public static void Register(CelestialTemplate template, LocationReference lm)
    {
        try
        {
            if (typeof(CelestialTemplate).GetField("_locationLookup", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(template)
                is Dictionary<KeyHash, LocationReference> lookup)
                lookup[KeyHash.Make(lm.Key.AsSpan())] = lm;
            else Log.Warn($"could not reach the body's location lookup; '{lm.Key}' may not launch from the menu");
        }
        catch (Exception e)
        {
            Log.Warn($"could not enter '{lm.Key}' in the body's location lookup: {e.Message}");
        }
    }

    /// <summary>The landmark's name for a static object's id in a sites file.</summary>
    public static string KeyOf(string id) => id.StartsWith("LC_", StringComparison.Ordinal) ? id : id.Replace('_', ' ');

    /// <summary>Makes a landmark find its static object (the game only does this once, at load).</summary>
    public static bool Resolve(LocationReference lm)
    {
        MethodInfo? resolve = typeof(LocationReference).GetMethod("ResolveStaticObject",
            BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        resolve?.Invoke(lm, null);
        return lm.GetStaticObject() is not null;
    }

    private static void Add(Celestial earth)
    {
        string? file = FindFile("LaunchCatapultSites.txt");
        if (file is null)
        {
            Log.Info("no LaunchCatapultSites.txt beside the mod: no static objects placed");
            return;
        }
        if (earth.Id != "Earth")
        {
            Log.Warn($"the home body is '{earth.Id}', not Earth: no static objects placed");
            return;
        }
        _earth = earth;
        CelestialTemplate template = earth.BodyTemplate;
        MethodInfo? resolve = typeof(LocationReference).GetMethod("ResolveStaticObject",
            BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
        if (resolve is null)
        {
            Log.Error("LocationReference.ResolveStaticObject not found: the game changed, nothing placed");
            return;
        }

        var inv = CultureInfo.InvariantCulture;
        int placed = 0, missing = 0;
        double worst = 0.0, sum = 0.0, rawWorst = 0.0;
        string worstId = "";
        // The Cape airfield's pieces and launch sites follow the Kilimanjaro facility's (tools/make_cape_mod.py, Cape.cs).
        string[] cape = FindFile("LaunchCatapultCapeSites.txt") is { } capeFile ? File.ReadAllLines(capeFile) : [];
        foreach (string raw in File.ReadAllLines(file).Concat(cape))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 4) continue;
            string id = p[0];
            double lat = double.Parse(p[1], inv), lon = double.Parse(p[2], inv), elev = double.Parse(p[3], inv);
            // A piece's landmark has its object's name. A launch site's (no "LC_": the Cape airfield's) is what the
            // launch menu shows, so its underscores become spaces: "Cape Hangar 1".
            string key = KeyOf(id);
            if (template.Locations.Any(l => l.Key == key)) continue;

            var lm = new LandmarkReference
            {
                Key = key,
                IsLaunchPad = true,
                StaticObjectReference = Ref(id),
                Latitude = new RadianReference { Degrees = lat },
                Longitude = new RadianReference { Degrees = lon },
            };
            lm.OnDataLoad(template.Mod!);       // fills the direction from the latitude and longitude
            resolve.Invoke(lm, null);
            if (lm.GetStaticObject() is null)
            {
                missing++;
                Log.Warn($"static object '{id}' is not loaded (is it in LaunchCatapultAssets.xml or LaunchCatapultCape.xml, and that file in mod.toml?)");
                continue;
            }
            template.Locations.Add(lm);
            Register(template, lm);
            Ours.Add(lm);
            placed++;

            double3 dir = earth.GetDirCcfFromLatLon(lat, lon);
            double ground = earth.GetTerrainHeightFromDirCcf(dir, accurate: true) - CatapultMod.SeaLevelOffset(earth, dir);
            double d = ground - elev;
            double rawGround = earth.GetTerrainHeightFromDirCcf(dir) - CatapultMod.SeaLevelOffset(earth, dir);
            rawWorst = Math.Max(rawWorst, Math.Abs(rawGround - ground));
            // The model was fitted to a 30 m sample of this ground; the game's ground at the exact anchor
            // differs by up to a few metres (first load, 2026-11-16: worst +3.56 m). GroundOffset lifts the
            // object's origin off the game's ground, so this puts every origin at its modelled height and
            // neighbouring pieces line up.
            lm.GetStaticObject()!.Template.GroundOffset = new DistanceReference(-d);
            sum += d;
            if (Math.Abs(d) > Math.Abs(worst))
            {
                worst = d;
                worstId = id;
            }
            Log.Info($"placed {id} at {lat.ToString("F6", inv)}, {lon.ToString("F6", inv)}: game ground {ground:F2} m, " +
                     $"modelled {elev:F2} m, difference {d:+0.00;-0.00} m");
        }
        Log.Info($"static sites: {placed} placed, {missing} missing" +
                 (placed > 0 ? $"; ground against the model: mean {sum / placed:+0.00;-0.00} m, worst {worst:+0.00;-0.00} m at {worstId}; " +
                               $"colliders sit on the raw ground, up to {rawWorst:F2} m from the drawn ground" : ""));
    }
}
