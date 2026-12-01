using System.Diagnostics;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// A scripted launch, for tools/ksa_sled_test.sh: no hands on the controls.
///
/// Request: a text file logs/launchcatapult_test.txt holding the craft's name in the vehicle library
/// (the test script uses CatapultTestRocket, its copy of the game's own "Rocket"). The run:
///   1. once the sled is ready, spawn the craft at the catapult's launch site;
///   2. wait for the sled to pick it up, take a screenshot;
///   3. press Launch, take screenshots during the run;
///   4. after release, log speed, climb angle and height every second for 20 s;
///   5. open the vehicle editor on the flown craft, screenshot it with the editor sled shown and hidden;
///   6. write "TEST END" to the mod's log.
/// Every step is a "TEST" line in logs/LaunchCatapult.log. Screenshots use the game's own console
/// command and land in the game's screenshot folder.
/// </summary>
internal static class TestRun
{
    private static readonly string RequestPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "My Games", "Kitten Space Agency",
        "logs", "launchcatapult_test.txt");

    private enum Stage { Idle, Daylight, Spawn, WaitPickup, Hold, Run, Fly, Editor, Done }
    private static int _editorShots;

    private static Stage _stage = Stage.Idle;
    private static bool _checked;
    private static string _craft = "CatapultTestRocket";
    private static readonly Stopwatch Wall = new();
    private static double _mark, _nextLog;
    private static int _shots;
    private static bool _manual;
    private static Vehicle? _vehicle;

    public static void Tick(Celestial earth)
    {
        if (!_checked)
        {
            _checked = true;
            if (!File.Exists(RequestPath)) return;
            // "<craft> [manual]": manual leaves the Launch button to the player (owner 2026-11-17: "do one
            // more launch, and include kittens so I can ignite the rocket")
            string[] words = File.ReadAllText(RequestPath).Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            if (words.Length > 0) _craft = words[0];
            _manual = words.Contains("manual");
            if (words.Contains("colliders")) ColliderView.On = true;   // the collision view on from the start
            File.Delete(RequestPath);
            _stage = Stage.Daylight;
            Wall.Start();
            Log.Info($"TEST requested with craft '{_craft}'");
        }
        if (_stage is Stage.Idle or Stage.Done) return;
        try
        {
            Step(earth);
        }
        catch (Exception e)
        {
            Log.Error($"TEST failed: {e}");
            Log.Info("TEST END");
            _stage = Stage.Done;
        }
    }

    private static void Shot(string what)
    {
        Program.TerminalInterface.Execute("screenshot 1 ui");
        Log.Info($"TEST screenshot {++_shots}: {what}");
    }

    private static void Step(Celestial earth)
    {
        double t = Wall.Elapsed.TotalSeconds;
        switch (_stage)
        {
            case Stage.Daylight:
                // Screenshots at night show nothing (first test). Warp an hour at a time until the sun is
                // 40 degrees up at the site.
                if (!Sled.Ready || t < 5.0 || t < _mark) return;
                double sun = SunElevationDeg(earth);
                UniverseTime now = Universe.GetNextSimStep().NextTime;
                if (sun >= 40.0 && now.Seconds() >= _warpTo)
                {
                    Log.Info($"TEST sun {sun:F0} deg above the horizon at the site");
                    _stage = Stage.Spawn;
                    _mark = t + 5.0;
                    return;
                }
                if (now.Seconds() >= _warpTo)
                {
                    _warpTo = now.Seconds() + 3600.0;
                    Universe.AutoWarpTo(now + 3600.0);
                    Log.Info($"TEST sun {sun:F0} deg: warping an hour");
                }
                _mark = t + 1.0;
                break;
            case Stage.Spawn:
                if (t < _mark) return;                          // a few seconds for the world to settle
                (double lat, double lon) = Sled.SiteLatLon();
                Spawn(earth, lat, lon);
                Log.Info($"TEST spawned '{_craft}' at {lat:F6}, {lon:F6}");
                _stage = Stage.WaitPickup;
                _mark = t;
                break;
            case Stage.WaitPickup:
                if (Sled.Held is not null)
                {
                    _vehicle = Sled.Held;
                    Log.Info($"TEST picked up after {t - _mark:F1} s");
                    _stage = Stage.Hold;
                    _mark = t;
                }
                else if (t - _mark > 60.0) throw new TimeoutException("the sled never picked the craft up");
                break;
            case Stage.Hold:
                if (t - _mark > 6.0 && _shots == 0) Shot("held on the sled");
                if (_manual)
                {
                    if (t - _mark > 7.0)
                    {
                        Log.Info("TEST manual: craft on the sled, waiting for the player to press Launch");
                        Log.Info("TEST END");
                        _stage = Stage.Done;
                    }
                    break;
                }
                if (t - _mark > 9.0)
                {
                    Sled.RequestLaunch();
                    Log.Info("TEST launch pressed");
                    _stage = Stage.Run;
                    _mark = t;
                    _nextLog = 0.0;
                }
                break;
            case Stage.Run:
                if (t - _mark >= _nextLog)
                {
                    Report(earth, $"run t={t - _mark:F1}");
                    if (_nextLog is 4.0 or 10.0 or 15.0) Shot($"run at {_nextLog:F0} s");
                    _nextLog += 1.0;
                }
                if (Sled.Held is null)
                {
                    Log.Info($"TEST released after {t - _mark:F1} s of wall time");
                    _stage = Stage.Fly;
                    _mark = t;
                    _nextLog = 0.0;
                }
                else if (t - _mark > 90.0) throw new TimeoutException("the run never released");
                break;
            case Stage.Fly:
                if (t - _mark >= _nextLog)
                {
                    Report(earth, $"flight t={t - _mark:F0}");
                    if (_nextLog is 1.0 or 8.0) Shot($"flight at {_nextLog:F0} s");
                    _nextLog += 1.0;
                }
                if (t - _mark > 20.0)
                {
                    // the editor sled (EditorGhost): open the vehicle editor on the flown craft, as the
                    // debug menu's "Editor Toggle" does
                    Program.EditorFlag = true;
                    _editorShots = _shots;
                    Log.Info("TEST opening the vehicle editor");
                    _stage = Stage.Editor;
                    _mark = t;
                }
                break;
            case Stage.Editor:
                if (t - _mark > 6.0 && _shots == _editorShots)
                {
                    Log.Info($"TEST editor sled on: {EditorGhost.StatusLine}");
                    Shot("vehicle editor, sled shown");
                    EditorGhost.On = false;   // not saved: only the checkbox writes the setting
                }
                else if (t - _mark > 8.0 && _shots == _editorShots + 1)
                {
                    Shot("vehicle editor, sled hidden");
                    EditorGhost.On = true;
                }
                else if (t - _mark > 9.0 && _shots == _editorShots + 2)
                {
                    Log.Info("TEST END");
                    _stage = Stage.Done;
                }
                else if (t - _mark > 30.0) throw new TimeoutException("the vehicle editor step never finished");
                break;
        }
    }

    private static double _warpTo;

    private static double SunElevationDeg(Celestial earth)
    {
        if (Universe.WorldSun is not { } sunBody) return 90.0;
        (double lat, double lon) = Sled.SiteLatLon();
        // both in the planet-centred frame: its axes are not the ecliptic's (the first try mixed them
        // and called dusk "34 degrees up")
        double3 up = earth.GetDirCcfFromLatLon(lat, lon).Transform(earth.GetCcf2Cce());
        double3 toSun = double3.Normalize(earth.GetPositionCceFromEcl(sunBody.GetPositionEcl()));
        return Math.Asin(Math.Clamp(double3.Dot(up, toSun), -1.0, 1.0)) * 180.0 / Math.PI;
    }

    private static void Report(Celestial earth, string label)
    {
        if (_vehicle is null) return;
        ReadOnlyPhysicsStates ps = _vehicle.GetPhysicsStates();
        if (!ps.Origin.BubFrame.IsCcf())
        {
            Log.Info($"TEST {label}: physics frame {ps.Origin.BubFrame}, situation {ps.Props.Situation}");
            return;
        }
        double3 pos = ps.Origin.PositionBub + ps.Kinematic.PositionPhys;
        double3 vel = ps.Origin.VelocityBub + ps.Kinematic.VelocityPhys;
        double3 up = double3.Normalize(pos);
        double speed = vel.Length();
        double climb = speed > 0.01 ? Math.Asin(Math.Clamp(double3.Dot(vel, up) / speed, -1.0, 1.0)) * 180.0 / Math.PI : 0.0;
        double asl = pos.Length() - earth.MeanRadius - CatapultMod.SeaLevelOffset(earth, up);
        double ground = earth.GetTerrainHeightFromDirCcf(up, accurate: true) - CatapultMod.SeaLevelOffset(earth, up);
        Log.Info($"TEST {label}: speed {speed:F1} m/s, climb {climb:F1} deg, height {asl:F0} m, {asl - ground:F0} m above ground, " +
                 $"situation {ps.Props.Situation}, sled {Sled.StatusLine}");
    }

    // The same call sequence as the launch menu (VehicleLaunchMenu.LaunchVehicle).
    private static void Spawn(Celestial earth, double lat, double lon)
    {
        VehicleSaves.Refresh();
        VehicleSave? save = null;
        var names = new List<string>();
        foreach (VehicleSave s in VehicleSaves.AsSpan())
        {
            names.Add(s.Id);
            if (s.Id == _craft) save = s;
        }
        if (save is null) throw new InvalidOperationException($"no craft '{_craft}' in the vehicle library; it has: {string.Join(", ", names)}");
        PartTree tree = save.Load(Program.MainViewport) ?? throw new InvalidOperationException("craft failed to load");
        // crew every seat from the roster, as the launch menu does (VehicleLaunchMenu: CrewAssignmentWindow.FillSeats)
        var seats = new List<IVASeat>();
        foreach (IVASeat seat in tree.Modules.Get<IVASeat>()) seats.Add(seat);
        CrewAssignmentWindow.FillSeats(seats, tree, _craft, hasLaunched: false);
        int crewed = 0;
        foreach (IVASeat seat in seats) if (seat.AssignedKittenHash != KeyHash.Zero) crewed++;
        Log.Info($"TEST crew: {crewed} of {seats.Count} seats filled");
        OffsetMassProperties mp = tree.ComputeInertMassPropertiesAsmb() + tree.ComputePropellantMassPropertiesAsmb();
        (double3 min, double3 max) = tree.ComputeBoundingBoxAsmb();
        Log.Info($"TEST craft box {max.X - min.X:F1} x {max.Y - min.Y:F1} x {max.Z - min.Z:F1} m (x is its long axis when it stands)");
        Vehicle.InitialKinematicState ks = Vehicle.GetInitialKinematicStateForLocation(
            earth, Universe.GetNextSimStep().NextTime, lat, lon, min, max, double3.Unpack(in mp.Offset), new byte4(255, 200, 0, 255));
        InputEvents.CreateVehicleBuffer.Add(new InputEvents.CreateVehicleData
        {
            System = Universe.CurrentSystem!,
            Parent = ks.Orbit.Parent,
            Id = _craft,
            Body2Cce = ks.Body2Cce,
            BodyRates = ks.BodyRates,
            Orbit = ks.Orbit,
            Root = tree.Root,
        });
    }
}
