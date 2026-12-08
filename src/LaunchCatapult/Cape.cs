using System.Globalization;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The Cape airfield's launch sites (docs/CAPE_AIRFIELD.md; owner, 2026-12-05: "a more military style
/// airfield so people can spawn in their own aircraft in a hangar").
///
/// The airfield's pieces and its launch sites are ordinary lines of LaunchCatapultCapeSites.txt, placed by
/// StaticSites like the Kilimanjaro facility's. A launch site there is a static object with no drawing:
/// its origin is the floor (StaticSites sets its GroundOffset so), its SurfaceHeight puts a new craft half
/// a metre over that, and it carries the collision boxes of the pavement round it, because a craft's body
/// collides with the nearest launch-pad landmark only and beside a site that is the site.
///
/// What is added here: a craft that appears on one of those sites is laid down on its wheels, facing the
/// way LaunchCatapultCapeSpawns.txt gives (out of the hangar door, or along the runway), by the same code
/// that lays a craft on the Kilimanjaro runway (Runway.AddSpot).
/// </summary>
internal static class Cape
{
    private static bool _done;

    /// <summary>Once per session, after StaticSites has placed the pieces.</summary>
    public static void Tick(Celestial earth)
    {
        if (_done) return;
        _done = true;
        try { Add(earth); }
        catch (Exception e) { Log.Error($"cape: launch sites failed: {e}"); }
    }

    private static void Add(Celestial earth)
    {
        string? file = StaticSites.FindFile("LaunchCatapultCapeSpawns.txt");
        if (file is null || earth.Id != "Earth") return;
        var inv = CultureInfo.InvariantCulture;
        int made = 0, missing = 0;
        foreach (string raw in File.ReadAllLines(file))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 2) continue;
            LandmarkReference? lm = StaticSites.Placed.FirstOrDefault(l => l.Key == StaticSites.KeyOf(p[0]));
            if (lm?.GetStaticObject() is not { } obj)
            {
                missing++;
                Log.Warn($"cape: launch site '{p[0]}' is not placed (is it in LaunchCatapultCapeSites.txt and LaunchCatapultCape.xml?)");
                continue;
            }
            double heading = double.Parse(p[1], inv) * Math.PI / 180.0;
            lm.GetAxesCcf(out double3 up, out double3 east, out double3 north);
            // The object's origin, as the game sets its collider: on the raw ground, GroundOffset up (Runway.TopOver).
            double3 at = lm.ForwardCcf * (earth.MeanRadius + earth.GetTerrainHeightFromDirCcf(lm.ForwardCcf)) + up * obj.GroundOffset;
            Runway.AddSpot(earth, at, double3.Normalize(north * Math.Cos(heading) + east * Math.Sin(heading)), up);
            made++;
        }
        Log.Info($"cape: {made} launch sites where a new craft is laid on its wheels, {missing} missing");
        AddRunways(earth);
    }

    /// <summary>
    /// The runways' centre lines, end to end, from LaunchCatapultCapeRunways.txt (tools/make_cape_extras.py), for
    /// ProcAeroParts' automatic landing (Runway.Strips; owner, 2026-12-08: it did not know the Cape runways). Each end
    /// is put at its fitted height over sea level the way StaticSites puts an object's origin.
    /// </summary>
    private static void AddRunways(Celestial earth)
    {
        string? file = StaticSites.FindFile("LaunchCatapultCapeRunways.txt");
        if (file is null) return;
        var inv = CultureInfo.InvariantCulture;
        double3 At(double latDeg, double lonDeg, double h)
        {
            double3 dir = earth.GetDirCcfFromLatLon(latDeg, lonDeg);
            return dir * (earth.MeanRadius + h + CatapultMod.SeaLevelOffset(earth, dir));
        }
        int n = 0;
        foreach (string raw in File.ReadAllLines(file))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 7) continue;
            double D(int i) => double.Parse(p[i], inv);
            Runway.AddStrip(p[0].Replace('_', ' '), earth, At(D(1), D(2), D(3)), At(D(4), D(5), D(6)));
            n++;
        }
        Log.Info($"cape: {n} runways handed to the automatic landing");
    }
}
