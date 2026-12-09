using System.Globalization;
using Brutal.ImGuiApi;
using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The catapult sled drawn see-through in the vehicle editor, where it will sit under the craft at
/// launch, with the launch direction (Rhen, 2026-11-19: "the player can see the sled in relation to
/// where it is placed in the VAB as well as the direction it points ... an xray material
/// (transparent) and should be toggleable").
///
/// Where it goes. The hold (Sled.Step) lays the craft on the deck by one rule, Lie.Of, and this draws
/// the sled by the same rule, so what is shown is what happens: the craft's forward (the way its
/// landing gear rolls, or its root part's own +X if it has no gear) along the track, its lowest side
/// Sled.DeckClearance over the deck top, its centre of mass over the middle unit's middle. A sled
/// point (x, y, z) in the sled's axes is the editor point com + forward x + left y + up (z - the
/// height of the centre of mass over the sled's underside).
///
/// Until 2026-11-25 this drew the sled along the EDITOR's own axes, +X forward and +Z up, on the word
/// that the editor's frame is the craft's frame in flight. It is not, for a craft whose root part is
/// turned: the game turns the whole craft at launch so that the root has no rotation (Lie.cs). The
/// Rhen's jet, built lying down, was shown one way and launched another.
///
/// How it is drawn. The game's mesh pipelines are all opaque, so the x-ray look is drawn on the
/// editor's screen overlay, as the game draws its own collider and aero debug views there
/// (VehicleEditor.OnDrawUi). Every face is a translucent triangle, more opaque where it is seen
/// edge-on (a Fresnel x-ray look), sorted far to near, plus the sled's outline edges. The overlay lies
/// over the whole scene, so the sled shows through the craft. The mesh is LaunchCatapultSledGhost.txt
/// (tools/make_ksa_mod.py, from the same glb files the game draws the sled with). It also outlines
/// the guideway trough under the sled and the 15 m clear zone each side at deck height, and an arrow
/// shows the launch direction.
///
/// The switch is a checkbox in a small "Catapult sled" window in the editor. Its state is kept in
/// LaunchCatapult_settings.txt in the game's user folder.
/// </summary>
internal static class EditorGhost
{
    public static bool On = true;
    internal static string StatusLine = "not drawn yet";   // for the scripted test (TestRun)

    // ---- the sled mesh, in sled axes
    private static double3[] _v = [];
    private static int[] _t = [];          // 3 per triangle
    private static int[] _e = [];          // 2 per edge
    private static double _deckTop = 3.25, _deckLength = 65.5, _deckWidth = 7.0;
    private static bool _loadTried, _broken;

    // ---- per frame scratch
    private static double3[] _ego = [];
    private static float2[] _scr = [];
    private static double[] _depth = [];
    private static int[] _order = [];
    private static double[] _keys = [];

    // ---- the craft, measured a few times a second
    private static double _nextMeasure;
    private static Lie.Pose _lie = Lie.Pose.None;      // how the craft will lie on the deck (Lie.cs)
    private static bool _haveCraft;

    // guideway trough (blender/build_concept.py TR_W, TR_IN, TR_FLOOR, TR_TOP) and clear zone (CLEAR_HALF_WIDTH)
    private const double TroughHalf = 2.5, TroughInHalf = 1.7, TroughFloor = 0.6, TroughTop = 2.2;
    private const double ClearHalf = 15.0;
    private const double UnitLength = 6.2;          // trough units, so the outline shows the joints
    private const double TroughReach = 62.0;        // m of trough drawn ahead of and behind the sled's middle

    private static readonly string SettingsPath = Path.Combine(
        global::KSA.Constants.DocumentsFolderPath /* the profile; a Borea instance moves it */, "LaunchCatapult_settings.txt");

    private static readonly System.Diagnostics.Stopwatch Clock = System.Diagnostics.Stopwatch.StartNew();

    // ABGR
    private const uint FaceRgb = 0x00FFC850;        // light blue
    private const uint EdgeColor = 0x90FFD278;
    private const uint TroughColor = 0x70C8C8C8;
    private const uint ClearColor = 0x9040B4FF;     // amber
    private const uint ArrowColor = 0xFF50FF50;     // green
    private const uint TextColor = 0xFFFFFFFF;

    [HarmonyPatch(typeof(VehicleEditor), nameof(VehicleEditor.OnDrawUi), new[] { typeof(IGameViewport) })]
    private static class Hook
    {
        [HarmonyPostfix]
        private static void Postfix(VehicleEditor __instance, IGameViewport inViewport)
        {
            if (_broken) return;
            try
            {
                Frame(__instance, inViewport);
            }
            catch (Exception e)
            {
                Log.Error($"editor sled failed, turned off for this session: {e}");
                _broken = true;
            }
        }
    }

    private static void Frame(VehicleEditor editor, IGameViewport viewport)
    {
        if (!_loadTried)
        {
            _loadTried = true;
            ReadSettings();
            Load();
        }
        Window(viewport);
        if (!On || _v.Length == 0) return;
        double now = Clock.Elapsed.TotalSeconds;
        if (now >= _nextMeasure)
        {
            _nextMeasure = now + 0.25;
            Measure(editor);
        }
        Draw(editor, viewport);
    }

    // ------------------------------------------------------------------ the window
    private static void Window(IGameViewport viewport)
    {
        ImGui.SetNextWindowPos(viewport.Position + new float2((float)viewport.Size.X - 360f, 90f), ImGuiCond.FirstUseEver);
        if (ImGui.Begin("Catapult sled", ImGuiWindowFlags.AlwaysAutoResize))
        {
            bool was = On;
            ImGui.Checkbox("Show the catapult sled", ref On);
            if (was != On) SaveSetting();
            if (_v.Length == 0)
                ImGui.Text("The sled mesh file is missing.");
            else if (On)
            {
                ImGui.Text("The see-through sled shows where this craft sits at launch.");
                ImGui.Text("The green arrow is the launch direction.");
                if (_haveCraft)
                {
                    double3 size = _lie.Size;
                    ImGui.Text(_lie.Gear > 0
                        ? $"It lies by its landing gear: {(_lie.Stowed ? "gear stowed, on its pods and body" : "gear down, on its wheels")}, nose down the track."
                        : "No landing gear: its root part's top points down the track.");
                    if (_lie.Gear > 0 && !_lie.Stowed) ImGui.Text("The catapult raises the gear before the run, and the craft sits lower.");
                    ImGui.Text($"Craft {size.X:F1} m long, {size.Y:F1} m wide, {size.Z:F1} m tall off the deck.");
                    ImGui.Text($"Deck {_deckLength:F1} m long, {_deckWidth:F1} m wide.");
                    if (size.Y > 2.0 * ClearHalf)
                        ImGui.Text($"Wider than the {2.0 * ClearHalf:F0} m clear zone: it can hit things beside the track.");
                }
                else ImGui.Text("Add parts to see the sled under them.");
            }
        }
        ImGui.End();
    }

    private static bool _settingsRead;

    /// <summary>Reads the settings file once. The catapult calls it too, for its release speed, and before it
    /// writes the file, so a write from flight never puts back the editor sled's default.</summary>
    internal static void ReadSettings()
    {
        if (_settingsRead) return;
        _settingsRead = true;
        LoadSetting();
    }

    private static void LoadSetting()
    {
        try
        {
            if (!File.Exists(SettingsPath)) return;
            foreach (string line in File.ReadAllLines(SettingsPath))
            {
                string[] f = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                if (f.Length == 2 && f[0] == "editor_sled") On = f[1] != "0";
                if (f.Length == 2 && f[0] == "release_speed_mps"
                    && double.TryParse(f[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double v))
                    Sled.ChosenSpeed = v;
            }
        }
        catch (Exception e)
        {
            Log.Warn($"could not read {SettingsPath}: {e.Message}");
        }
    }

    internal static void SaveSetting()
    {
        ReadSettings();
        try
        {
            string speed = double.IsNaN(Sled.ChosenSpeed) ? "" : $"release_speed_mps {Sled.ChosenSpeed.ToString("F0", System.Globalization.CultureInfo.InvariantCulture)}\n";
            File.WriteAllText(SettingsPath, $"# LaunchCatapult mod settings\neditor_sled {(On ? 1 : 0)}\n{speed}");
        }
        catch (Exception e)
        {
            Log.Warn($"could not write {SettingsPath}: {e.Message}");
        }
    }

    // ------------------------------------------------------------------ the mesh
    private static void Load()
    {
        string? file = StaticSites.FindFile("LaunchCatapultSledGhost.txt");
        if (file is null)
        {
            Log.Warn("no LaunchCatapultSledGhost.txt beside the mod: no sled in the vehicle editor");
            return;
        }
        var inv = CultureInfo.InvariantCulture;
        var v = new List<double3>();
        var t = new List<int>();
        var e = new List<int>();
        foreach (string raw in File.ReadAllLines(file))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            string[] f = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            switch (f[0])
            {
                case "v" when f.Length == 4:
                    v.Add(new double3(double.Parse(f[1], inv), double.Parse(f[2], inv), double.Parse(f[3], inv)));
                    break;
                case "t" when f.Length == 4:
                    t.Add(int.Parse(f[1], inv)); t.Add(int.Parse(f[2], inv)); t.Add(int.Parse(f[3], inv));
                    break;
                case "e" when f.Length == 3:
                    e.Add(int.Parse(f[1], inv)); e.Add(int.Parse(f[2], inv));
                    break;
                case "deck_top_m" when f.Length == 2: _deckTop = double.Parse(f[1], inv); break;
                case "deck_length_m" when f.Length == 2: _deckLength = double.Parse(f[1], inv); break;
                case "deck_width_m" when f.Length == 2: _deckWidth = double.Parse(f[1], inv); break;
            }
        }
        if (t.Any(i => i < 0 || i >= v.Count) || e.Any(i => i < 0 || i >= v.Count))
            throw new InvalidDataException("LaunchCatapultSledGhost.txt: an index is out of range");
        _v = v.ToArray();
        _t = t.ToArray();
        _e = e.ToArray();
        _ego = new double3[_v.Length];
        _scr = new float2[_v.Length];
        _depth = new double[_v.Length];
        _order = new int[_t.Length / 3];
        _keys = new double[_t.Length / 3];
        Log.Info($"editor sled: {_v.Length} vertices, {_t.Length / 3} triangles, {_e.Length / 2} outline edges");
    }

    // ------------------------------------------------------------------ the craft
    private static void Measure(VehicleEditor editor)
    {
        PartTree? parts = editor.EditingSpace?.Parts;
        _haveCraft = parts is not null && parts.Count > 0;
        _lie = _haveCraft ? Lie.Of(parts!, Lie.EditorStowed()) : Lie.Pose.None;
    }

    // ------------------------------------------------------------------ drawing
    private static double3 Asmb(double x, double y, double z) =>
        _lie.Com + _lie.Fwd * x + _lie.Left * y + _lie.Up * (z - _deckTop - Sled.DeckClearance - _lie.Belly);

    private static void Draw(VehicleEditor editor, IGameViewport viewport)
    {
        Camera camera = viewport.GetCamera();
        double4x4 m = editor.EditingSpace.GetMatrixAsmb2Ego(camera);
        float2 origin = viewport.Position;
        double3 fwd = camera.GetForwardEcl();
        bool ortho = camera.Orthographic;
        ImDrawListPtr list = ImGuiHelper.GetMainOverlayDrawList();

        for (int i = 0; i < _v.Length; i++)
        {
            double3 p = Asmb(_v[i].X, _v[i].Y, _v[i].Z).Transform(m);
            _ego[i] = p;
            _depth[i] = double3.Dot(p, fwd);
            _scr[i] = origin + camera.EgoToScreen(p);
        }

        // faces, far to near
        int n = 0;
        for (int k = 0; k < _t.Length / 3; k++)
        {
            int a = _t[3 * k], b = _t[3 * k + 1], c = _t[3 * k + 2];
            if (float.IsNaN(_scr[a].X) || float.IsNaN(_scr[b].X) || float.IsNaN(_scr[c].X)) continue;
            _order[n] = k;
            _keys[n] = -(_depth[a] + _depth[b] + _depth[c]);
            n++;
        }
        Array.Sort(_keys, _order, 0, n);
        StatusLine = $"{n} of {_t.Length / 3} faces in front of the camera, craft {(_haveCraft ? $"{_lie.Size.X:F1} x {_lie.Size.Y:F1} x {_lie.Size.Z:F1} m" : "none")}, " +
                     $"centre of mass {_lie.Com.X:F2}, {_lie.Com.Y:F2}, {_lie.Com.Z:F2}, {_lie.Belly:F2} m over its lowest side, " +
                     (_lie.Gear > 0 ? $"lying by {_lie.Gear} landing gear ({(_lie.Stowed ? "stowed" : "down")})" : "lying by its root part");
        for (int s = 0; s < n; s++)
        {
            int k = _order[s];
            int a = _t[3 * k], b = _t[3 * k + 1], c = _t[3 * k + 2];
            double3 nrm = double3.Cross(_ego[b] - _ego[a], _ego[c] - _ego[a]);
            double len = nrm.Length();
            if (len < 1e-12) continue;
            double3 view = ortho ? fwd : double3.Normalize(_ego[a] + _ego[b] + _ego[c]);
            double facing = Math.Abs(double3.Dot(nrm / len, view));
            double rim = 1.0 - facing;
            uint alpha = (uint)Math.Clamp(14.0 + 90.0 * rim * rim, 0.0, 255.0);
            list.AddTriangleFilled(in _scr[a], in _scr[b], in _scr[c], (alpha << 24) | FaceRgb);
        }
        for (int k = 0; k < _e.Length; k += 2)
        {
            float2 a = _scr[_e[k]], b = _scr[_e[k + 1]];
            if (float.IsNaN(a.X) || float.IsNaN(b.X)) continue;
            list.AddLine(in a, in b, EdgeColor, 1f);
        }

        float2 Screen(double x, double y, double z) => origin + camera.EgoToScreen(Asmb(x, y, z).Transform(m));
        void Line(double3 p, double3 q, uint color, float width)
        {
            float2 a = Screen(p.X, p.Y, p.Z), b = Screen(q.X, q.Y, q.Z);
            if (!float.IsNaN(a.X) && !float.IsNaN(b.X)) list.AddLine(in a, in b, color, width);
        }

        // the trough: its U section at every unit joint, joined along the track
        ReadOnlySpan<double2> u =
        [
            new(-TroughHalf, 0.0), new(TroughHalf, 0.0), new(TroughHalf, TroughTop), new(TroughInHalf, TroughTop),
            new(TroughInHalf, TroughFloor), new(-TroughInHalf, TroughFloor), new(-TroughInHalf, TroughTop), new(-TroughHalf, TroughTop),
        ];
        int joints = (int)Math.Floor(TroughReach / UnitLength);
        for (int j = -joints; j <= joints; j++)
        {
            double x = j * UnitLength;
            for (int q = 0; q < u.Length; q++)
            {
                double2 p0 = u[q], p1 = u[(q + 1) % u.Length];
                Line(new double3(x, p0.X, p0.Y), new double3(x, p1.X, p1.Y), TroughColor, 1f);
                if (j < joints)
                    Line(new double3(x, p0.X, p0.Y), new double3(x + UnitLength, p0.X, p0.Y), TroughColor, 1f);
            }
        }

        // the clear zone at deck height, dashed
        double reach = joints * UnitLength;
        for (double x = -reach; x < reach; x += 4.0)
            foreach (double y in (ReadOnlySpan<double>)[-ClearHalf, ClearHalf])
                Line(new double3(x, y, _deckTop), new double3(Math.Min(x + 2.0, reach), y, _deckTop), ClearColor, 1.5f);
        foreach (double x in (ReadOnlySpan<double>)[-reach, reach])
            Line(new double3(x, -ClearHalf, _deckTop), new double3(x, ClearHalf, _deckTop), ClearColor, 1f);
        float2 zl = Screen(-reach, ClearHalf, _deckTop);
        if (!float.IsNaN(zl.X)) list.AddText(zl + new float2(6f, -18f), ClearColor | 0xFF000000u, "clear zone, 15 m each side");

        // the launch direction
        double x0 = _deckLength * 0.5 + 4.0, x1 = x0 + 30.0, zA = _deckTop + 1.0;
        float2 s0 = Screen(x0, 0.0, zA), s1 = Screen(x1, 0.0, zA);
        if (!float.IsNaN(s0.X) && !float.IsNaN(s1.X))
        {
            ImGuiHelper.DrawArrow(list, s0, s1, new byte4(0x50, 0xFF, 0x50, 0xFF), 22f, 3f);
            list.AddText(s1 + new float2(8f, -8f), TextColor, "launch direction");
        }
        float2 sd = Screen(-_deckLength * 0.5, 0.0, _deckTop);
        if (!float.IsNaN(sd.X)) list.AddText(sd + new float2(6f, 4f), EdgeColor | 0xFF000000u, "catapult sled");
    }
}
