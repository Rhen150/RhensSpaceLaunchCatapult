using System.Diagnostics;
using System.Globalization;
using System.Text;
using Brutal.Numerics;
using KSA;
using StarMap.API;

namespace LaunchCatapult;

/// <summary>
/// The launch catapult mod. Two jobs so far: it places the exported static objects on Earth
/// (StaticSites.cs), and it reads the game's terrain on request, so the Blender model can be fitted
/// to the ground the game really draws. The rest of this comment is about the terrain reading.
///
/// The model was fitted to Copernicus GLO-30 (30 m). KSA's Earth is a 4096-pixel cube map (1.5 to
/// 3 km per pixel) plus procedural modifiers added in code, and other mods shift it again
/// (OblateEarth, EarthCoastFix). None of that can be read from the files on disk, so the heights
/// are asked from the running game with the same call it uses to place static objects.
///
/// Request: a text file logs/launchcatapult_terrain_request.txt holding
///     name lat0 lon0 half_m res_m
/// The mod samples a square grid in the layout of data/sites/&lt;site&gt;.npz (tools/dem_extract.py):
/// row 0 is the north edge, column 0 the west edge, cell centres, east = lon and north = lat on a
/// local flat map at 111,320 m per degree. It writes exports/LaunchCatapult/&lt;name&gt;.f32 (height
/// above sea level, metres, float32, row-major), &lt;name&gt;_sphere.f32 (height above the body's mean
/// sphere, what the game's own call returns) and &lt;name&gt;.json, then deletes the request.
/// Sampling is spread over frames (20 ms each) so the game stays responsive.
///
/// A second request, logs/launchcatapult_points_request.txt holding
///     name file
/// reads the ground at given points in place of a grid (tools/terrain_clearance.py, 2026-12-04: the
/// ground under every bit of pavement, to find where it stands above the pavement). The file is
/// latitude, longitude pairs in degrees, float64. The answer is exports/LaunchCatapult/&lt;name&gt;.f32,
/// one height above sea level per point, and &lt;name&gt;.json.
/// </summary>
[StarMapMod]
public sealed class CatapultMod
{
    private static readonly string UserDir = Path.Combine(
        global::KSA.Constants.DocumentsFolderPath /* the profile; a Borea instance moves it */);
    private static readonly string RequestPath = Path.Combine(UserDir, "logs", "launchcatapult_terrain_request.txt");
    private static readonly string OutDir = Path.Combine(UserDir, "exports", "LaunchCatapult");

    private static readonly string PointsPath = Path.Combine(UserDir, "logs", "launchcatapult_points_request.txt");
    private static string _pointsName = "";
    private static double[]? _points;
    private static float[] _pointsAsl = [];
    private static int _pointsNext;
    private static Stopwatch _pointsTook = new();

    private static readonly Stopwatch Clock = Stopwatch.StartNew();
    private static double _nextPoll;
    private static Job? _job;

    private sealed class Job
    {
        public string Name = "";
        public double Lat0, Lon0, Half, Res;
        public int N, Next;
        public float[] Asl = [], Sphere = [];
        public Stopwatch Took = Stopwatch.StartNew();
        public double Min = double.MaxValue, Max = double.MinValue;
    }

    private HarmonyLib.Harmony? _harmony;
    private static bool _frameSeen, _guiSeen;

    [StarMapAllModsLoaded]
    public void OnAllModsLoaded()
    {
        Log.Info($"LaunchCatapult {typeof(CatapultMod).Assembly.GetName().Version} loaded; " +
                 $"terrain requests are read from {RequestPath}");
        try
        {
            _harmony = new HarmonyLib.Harmony("launchcatapult");
            _harmony.PatchAll(typeof(CatapultMod).Assembly);
            foreach (var m in _harmony.GetPatchedMethods())
                Log.Info($"patched {m.DeclaringType?.Name}.{m.Name}");
        }
        catch (Exception e)
        {
            Log.Error($"patching failed: {e}");
        }
    }

    [StarMapAfterGui]
    public void AfterGui(double dt)
    {
        Perf.OnMainThread();
        if (!_guiSeen)
        {
            _guiSeen = true;
            Log.Info("first GUI frame");
        }
        try
        {
            Sled.Gui();
            ColliderView.Gui(dt);
        }
        catch (Exception e)
        {
            Log.Error($"catapult window failed: {e}");
        }
    }

    [StarMapAfterOnFrame]
    public void AfterFrame(double t, double dt)
    {
        if (!_frameSeen)
        {
            _frameSeen = true;
            Log.Info($"first frame; home body {Universe.CurrentSystem?.HomeBody?.GetType().Name ?? "none"}");
        }
        if (Universe.CurrentSystem?.HomeBody is Celestial home)
        {
            StaticSites.Tick(home);   // once per session
            Clutter.Tick(home);       // clears trees and grass under the objects; cheap after the first frame
            Sled.Tick(home);
            Runway.Tick(home);        // the runway's launch site; after StaticSites has placed the pieces
            Cape.Tick(home);          // the Cape airfield's launch sites; after StaticSites too
            Lights.Tick(home);        // the site's lights; after StaticSites has placed the pieces
            ContactProbe.Drain(home);
            TestRun.Tick(home);       // only when tools/ksa_sled_test.sh asked for it
        }
        try
        {
            if (Universe.CurrentSystem?.HomeBody is Celestial body) Points(body);
        }
        catch (Exception e)
        {
            Log.Error($"reading the ground at points failed: {e}");
            _points = null;
            try { File.Delete(PointsPath); } catch { /* leave it */ }
        }
        try
        {
            if (_job is null)
            {
                double now = Clock.Elapsed.TotalSeconds;
                if (now < _nextPoll) return;
                _nextPoll = now + 1.0;
                if (!File.Exists(RequestPath)) return;
                if (Universe.CurrentSystem?.HomeBody is not Celestial) return;     // no world loaded yet
                _job = Read();
                if (_job is null) return;
                Log.Info($"terrain '{_job.Name}': {_job.N} x {_job.N} samples at {_job.Res:F0} m round " +
                         $"{_job.Lat0.ToString(CultureInfo.InvariantCulture)}, {_job.Lon0.ToString(CultureInfo.InvariantCulture)}");
            }
            Step(_job, (Celestial)Universe.CurrentSystem!.HomeBody!);
        }
        catch (Exception e)
        {
            Log.Error($"terrain sampling failed: {e}");
            _job = null;
            try { File.Delete(RequestPath); } catch { /* leave it */ }
        }
    }

    private static double _pointsPoll;

    private static void Points(Celestial earth)
    {
        if (_points is null)
        {
            double now = Clock.Elapsed.TotalSeconds;
            if (now < _pointsPoll) return;
            _pointsPoll = now + 1.0;
            if (!File.Exists(PointsPath)) return;
            string[] p = File.ReadAllText(PointsPath).Split((char[]?)null, 2, StringSplitOptions.RemoveEmptyEntries);
            if (p.Length < 2) throw new InvalidDataException("the points request needs: name file");
            byte[] bytes = File.ReadAllBytes(p[1].Trim());
            _pointsName = p[0];
            _points = new double[bytes.Length / sizeof(double) / 2 * 2];
            Buffer.BlockCopy(bytes, 0, _points, 0, _points.Length * sizeof(double));
            _pointsAsl = new float[_points.Length / 2];
            _pointsNext = 0;
            _pointsTook = Stopwatch.StartNew();
            Log.Info($"ground at points '{_pointsName}': {_pointsAsl.Length} points");
        }
        var frame = Stopwatch.StartNew();
        while (_pointsNext < _pointsAsl.Length && frame.Elapsed.TotalMilliseconds < 20.0)
        {
            for (int k = 0; k < 256 && _pointsNext < _pointsAsl.Length; k++, _pointsNext++)
            {
                double3 dir = earth.GetDirCcfFromLatLon(_points[2 * _pointsNext], _points[2 * _pointsNext + 1]);
                _pointsAsl[_pointsNext] = (float)(earth.GetTerrainHeightFromDirCcf(dir, accurate: true) - SeaLevelOffset(earth, dir));
            }
        }
        if (_pointsNext < _pointsAsl.Length) return;
        Directory.CreateDirectory(OutDir);
        WriteFloats(Path.Combine(OutDir, _pointsName + ".f32"), _pointsAsl);
        var inv = CultureInfo.InvariantCulture;
        File.WriteAllText(Path.Combine(OutDir, _pointsName + ".json"),
            $"{{\"name\": \"{_pointsName}\", \"points\": {_pointsAsl.Length}, \"mean_radius_m\": {earth.MeanRadius.ToString("R", inv)}, " +
            $"\"oblate_earth\": {(_seaLevel is null ? "false" : "true")}, \"body\": \"{earth.Id}\", " +
            $"\"seconds\": {_pointsTook.Elapsed.TotalSeconds.ToString("F1", inv)}, \"layout\": \"height above sea level per point, float32 metres\"}}",
            Encoding.UTF8);
        File.Delete(PointsPath);
        Log.Info($"ground at points '{_pointsName}' written to {OutDir}: {_pointsAsl.Length} points, {_pointsTook.Elapsed.TotalSeconds:F0} s");
        _points = null;
    }

    private static Job? Read()
    {
        string[] p = File.ReadAllText(RequestPath).Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        if (p.Length < 5)
        {
            Log.Error("terrain request needs: name lat0 lon0 half_m res_m");
            File.Delete(RequestPath);
            return null;
        }
        var inv = CultureInfo.InvariantCulture;
        var j = new Job
        {
            Name = p[0], Lat0 = double.Parse(p[1], inv), Lon0 = double.Parse(p[2], inv),
            Half = double.Parse(p[3], inv), Res = double.Parse(p[4], inv),
        };
        j.N = (int)Math.Round(2.0 * j.Half / j.Res);
        j.Asl = new float[j.N * j.N];
        j.Sphere = new float[j.N * j.N];
        return j;
    }

    private static void Step(Job j, Celestial earth)
    {
        const double MPerDeg = 111320.0;
        double cosLat = Math.Cos(j.Lat0 * Math.PI / 180.0);
        var frame = Stopwatch.StartNew();
        int total = j.N * j.N;
        while (j.Next < total && frame.Elapsed.TotalMilliseconds < 20.0)
        {
            for (int k = 0; k < 256 && j.Next < total; k++, j.Next++)
            {
                int r = j.Next / j.N, c = j.Next % j.N;
                double north = j.Half - (r + 0.5) * j.Res, east = -j.Half + (c + 0.5) * j.Res;
                double lat = j.Lat0 + north / MPerDeg, lon = j.Lon0 + east / (MPerDeg * cosLat);
                double3 dir = earth.GetDirCcfFromLatLon(lat, lon);
                double sphere = earth.GetTerrainHeightFromDirCcf(dir, accurate: true);
                double asl = sphere - SeaLevelOffset(earth, dir);
                j.Sphere[j.Next] = (float)sphere;
                j.Asl[j.Next] = (float)asl;
                if (asl < j.Min) j.Min = asl;
                if (asl > j.Max) j.Max = asl;
            }
        }
        if (j.Next < total) return;

        Directory.CreateDirectory(OutDir);
        WriteFloats(Path.Combine(OutDir, j.Name + ".f32"), j.Asl);
        WriteFloats(Path.Combine(OutDir, j.Name + "_sphere.f32"), j.Sphere);
        var inv = CultureInfo.InvariantCulture;
        string json = "{" +
            $"\"name\": \"{j.Name}\", \"lat0\": {j.Lat0.ToString("R", inv)}, \"lon0\": {j.Lon0.ToString("R", inv)}, " +
            $"\"half\": {j.Half.ToString("R", inv)}, \"res\": {j.Res.ToString("R", inv)}, \"n\": {j.N}, " +
            $"\"min_asl_m\": {j.Min.ToString("F2", inv)}, \"max_asl_m\": {j.Max.ToString("F2", inv)}, " +
            $"\"mean_radius_m\": {earth.MeanRadius.ToString("R", inv)}, \"oblate_earth\": {(_seaLevel is null ? "false" : "true")}, " +
            $"\"body\": \"{earth.Id}\", \"seconds\": {j.Took.Elapsed.TotalSeconds.ToString("F1", inv)}, " +
            "\"layout\": \"row 0 north, column 0 west, cell centres, float32 metres\"}";
        File.WriteAllText(Path.Combine(OutDir, j.Name + ".json"), json, Encoding.UTF8);
        File.Delete(RequestPath);
        Log.Info($"terrain '{j.Name}' written to {OutDir}: {j.Min:F0} to {j.Max:F0} m above sea level, {j.Took.Elapsed.TotalSeconds:F0} s");
        _job = null;
    }

    private static void WriteFloats(string path, float[] data)
    {
        byte[] bytes = new byte[data.Length * sizeof(float)];
        Buffer.BlockCopy(data, 0, bytes, 0, bytes.Length);
        File.WriteAllBytes(path, bytes);
    }

    // KSA measures terrain from the body's mean sphere. With the OblateEarth mod sea level is an
    // ellipsoid plus a geoid, far from that sphere, so its offset is taken off (0 without the mod).
    // Bound by reflection, the way the Airships mod does it.
    private static Func<object, double3, double>? _seaLevel;
    private static bool _seaLevelLooked;

    internal static double SeaLevelOffset(Celestial body, double3 dirCcf)
    {
        if (!_seaLevelLooked)
        {
            _seaLevelLooked = true;
            try
            {
                Type? t = AppDomain.CurrentDomain.GetAssemblies()
                    .FirstOrDefault(a => a.GetName().Name == "OblateEarth")?.GetType("OblateEarth.SeaLevel");
                _seaLevel = t?.GetMethod("OffsetM")?.CreateDelegate<Func<object, double3, double>>();
                Log.Info(_seaLevel is not null ? "OblateEarth found: heights are measured from its sea level"
                                               : "OblateEarth not found: heights are measured from the mean sphere");
            }
            catch (Exception e)
            {
                Log.Warn($"OblateEarth's sea level could not be bound: {e.Message}");
            }
        }
        return _seaLevel?.Invoke(body, dirCcf) ?? 0.0;
    }
}

/// <summary>The mod's own log file (logs/LaunchCatapult.log), beside KSA's.</summary>
internal static class Log
{
    private static readonly object Gate = new();
    private static readonly string? FilePath = Resolve();

    private static string? Resolve()
    {
        try
        {
            string dir = Path.Combine(global::KSA.Constants.DocumentsFolderPath /* the profile; a Borea instance moves it */, "logs");
            Directory.CreateDirectory(dir);
            string p = Path.Combine(dir, "LaunchCatapult.log");
            File.WriteAllText(p, "", Encoding.UTF8);
            return p;
        }
        catch
        {
            return null;
        }
    }

    public static void Info(string message) => Write("INFO", message);
    public static void Warn(string message) => Write("WARN", message);
    public static void Error(string message) => Write("ERROR", message);

    private static void Write(string level, string message)
    {
        Console.WriteLine($"[LaunchCatapult] {message}");
        if (FilePath is null) return;
        lock (Gate)
        {
            try
            {
                File.AppendAllText(FilePath, $"{DateTime.Now:HH:mm:ss.fff} [{level}] {message}\n", Encoding.UTF8);
            }
            catch
            {
                // A log that cannot be written must never take the game down with it.
            }
        }
    }
}
