using System.Globalization;
using System.Numerics;
using Brutal.ImGuiApi;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The catapult's panel, drawn in the hand of Rhen's other KSA mods (SpatialHud, DebrisSweep, the ProcAeroParts
/// flight panel): hairlines and small text straight onto the screen over a black ground, and the bar every panel of
/// those mods has (Chrome.cs: icon, title, a collapse triangle, opacity, scale, minimize, close). Owner, 2026-12-09:
/// "can you make the launch catapult UI consistant with the rest of the other spatial UIs? it also needs an icon", and
/// "make sure the catapult menu doesn't get bigger or smaller".
///
/// <para>So the open panel is ONE size: every row has its place whether the craft waits, runs or has gone, and whether
/// or not a warning shows (an empty row stays empty). Only the triangle changes the height, as on the other panels:
/// collapsed it is the bar and one row, the status and LAUNCH.</para>
///
/// <para>Shown where the old window was: while the sled holds or runs a craft, whenever the flown craft is within
/// 20 km of the site, and while the collision view is on. Minimized, it is its icon where the bar began. Closed, it
/// is nothing, and SpatialHud's panel menu brings it back (its entry is there only while the panel could be shown);
/// without that menu a closed panel shows its icon, or there would be no way back.</para>
///
/// <para>Clicks work as on the other panels: the drawing takes no input, so the thing under the pointer gets a small
/// invisible ImGui window with one button in it (DebrisSweep Panel.Interact, without its loop and test pointer).</para>
/// </summary>
internal static partial class Sled
{
    // The flight panel's colours (ProcAeroParts FlightHud: Ink, Dim, DimA). Owner, 2026-12-09: "the text is a bit dark,
    // can you brighten it up a bit to match the other text in spatial UI?", meaning the flight panel.
    private static readonly Rgb PInk = new(0xff, 0xff, 0xff), PDim = new(0xc8, 0xcd, 0xd6), PBlack = Chrome.Black, PWarn = Chrome.Warn,
        PAmber = Chrome.Caution, PSky = Chrome.Blue;
    private const float DimA = 0.75f;

    private readonly record struct Hit(string Id, Vector2 Min, Vector2 Max, Action Act, Action<Vector2>? Drag = null);

    private static readonly Pen P = new();
    private static readonly List<Hit> Hits = new();
    private static Vector2 _mouse, _vpMin, _vpMax;
    private static float _ts = 1f;
    private static string? _dragId, _tip;
    private static float _speedDrag;          // the speed being pulled to, before it is rounded to 10 m/s

    /// <summary>Whether the panel would be shown now (near the site, holding or running a craft, or the collision view on).</summary>
    private static bool _relevant;

    public static void Gui()
    {
        Hits.Clear();
        _tip = null;
        _relevant = false;
        if (!Ready) return;
        bool near = false;
        if (Program.ControlledVehicle is { } cv && cv.Parent == _earth)
        {
            Frame(_startLen, out double3 p0, out _, out _, out _);
            near = (_earth!.GetPositionCceFromEcl(cv.GetPositionEcl()).Transform(_earth.GetCce2Ccf()) - p0).Length() < 20000.0;
        }
        _relevant = _held is not null || !double.IsNaN(_t0) || near || ColliderView.On;
        PanelLink.Try();
        PanelLink.Sync();
        if (!_relevant) return;
        if (Program.MainViewport is not { } vp) return;
        float w = vp.Size.X, h = vp.Size.Y;
        if (w < 480f || h < 320f) return;
        _vpMin = new Vector2(vp.Position.X, vp.Position.Y);
        _vpMax = _vpMin + new Vector2(w, h);
        // the other panels' scale for the screen's height (DebrisSweep: SpatialHud's, and a fifth more)
        _ts = Math.Clamp(h / 1080f, 0.8f, 1.7f) * 1.2f;
        _mouse = new Vector2(ImGui.GetMousePos().X, ImGui.GetMousePos().Y);

        P.Begin(ImGui.GetBackgroundDrawList(ImGui.GetMainViewport()));
        P.Dl.PushClipRect(F(_vpMin), F(_vpMax), false);
        try
        {
            if (PanelSettings.State == 0) DrawPanel();
            else if (PanelSettings.State == 1 || !PanelLink.Active) DrawMini();
            if (_tip is { } tip) P.Text(_mouse + new Vector2(14f, 20f) * _ts, tip, PInk, 1f, 10f * _ts);
        }
        finally { P.Dl.PopClipRect(); }
        if (Hits.Count > 0) Interact();
    }

    private static float2 F(Vector2 v) => new(v.X, v.Y);
    private static bool In(Vector2 min, Vector2 max) => _mouse.X >= min.X && _mouse.X <= max.X && _mouse.Y >= min.Y && _mouse.Y <= max.Y;
    private static Vector2 Anchor => _vpMin + new Vector2(PanelSettings.X * (_vpMax.X - _vpMin.X), PanelSettings.Y * (_vpMax.Y - _vpMin.Y));

    private static void SetState(int state)
    {
        PanelSettings.State = Math.Clamp(state, 0, 2);
        PanelSettings.Save();
    }

    private static void DrawMini()
    {
        float s = _ts * PanelSettings.Scale, side = MathF.Round(Chrome.MiniSide * s);
        Vector2 min = Vector2.Clamp(Anchor, _vpMin + new Vector2(2f), _vpMax - new Vector2(side + 2f));
        int alert = GearDown ? 1 : 0;
        Chrome.Spot spot = Chrome.Mini(P, new Vector2(MathF.Round(min.X), MathF.Round(min.Y)), s, "catapult", alert, PanelSettings.Backing, _mouse);
        Hits.Add(new Hit("open", spot.Min, spot.Max, () => SetState(0)));
        if (spot.Has(_mouse)) _tip = "CATAPULT";
    }

    /// <summary>The held craft lies on wheels that are down: the warning row shows.</summary>
    private static bool GearDown => _held is not null && _phase == Phase.Armed && _lie.Gear > 0 && !_lie.Stowed;

    private static void DrawPanel()
    {
        float ts = _ts * PanelSettings.Scale, lh = 20f * ts, pad = 10f * ts, width = 330f * ts, bar = MathF.Round(Chrome.BarHeight * ts);
        bool full = PanelSettings.Expanded;
        // One height for each of the two states, worked out from the rows, never from what is in them (Rhen,
        // 2026-12-09: "make sure the catapult menu doesn't get bigger or smaller"). Expanded: status and LAUNCH, the
        // speed slider, the figures, the warning row (empty unless there is a warning). Collapsed: the first row.
        float top = bar + pad + 8f * ts, height = full ? top + lh * 3.5f + pad : top + lh * 0.5f + pad;
        Vector2 o = Anchor;
        o.X = Math.Clamp(o.X, _vpMin.X + 2f, MathF.Max(_vpMin.X + 2f, _vpMax.X - width - 2f));
        o.Y = Math.Clamp(o.Y, _vpMin.Y + 2f, MathF.Max(_vpMin.Y + 2f, _vpMax.Y - height - 2f));
        o = new Vector2(MathF.Round(o.X), MathF.Round(o.Y));
        P.RectFilled(o + new Vector2(0f, bar), o + new Vector2(width, height), PBlack, PanelSettings.Backing);

        string? held = _dragId is "fade" or "scale" ? _dragId : null;
        Chrome.BarSpots b = Chrome.Bar(P, o, width, ts, "catapult", "CATAPULT", full, PanelSettings.Backing, _mouse, held);
        Hits.Add(new Hit("move", b.Bar.Min, b.Bar.Max, () => { }, d =>
        {
            PanelSettings.X = Math.Clamp(PanelSettings.X + d.X / (_vpMax.X - _vpMin.X), 0f, 0.98f);
            PanelSettings.Y = Math.Clamp(PanelSettings.Y + d.Y / (_vpMax.Y - _vpMin.Y), 0f, 0.98f);
        }));
        Hits.Add(new Hit("toggle", b.Toggle.Min, b.Toggle.Max, () => { PanelSettings.Expanded = !PanelSettings.Expanded; PanelSettings.Save(); }));
        Hits.Add(new Hit("fade", b.Fade.Min, b.Fade.Max, () => { }, d => PanelSettings.Backing = Math.Clamp(PanelSettings.Backing + (d.X - d.Y) * 0.006f, 0f, 1f)));
        Hits.Add(new Hit("scale", b.Scale.Min, b.Scale.Max, () => { }, d => PanelSettings.Scale = Math.Clamp(PanelSettings.Scale + (d.X + d.Y) * 0.004f, 0.6f, 2.2f)));
        Hits.Add(new Hit("minimize", b.Minimize.Min, b.Minimize.Max, () => SetState(1)));
        Hits.Add(new Hit("close", b.Close.Min, b.Close.Max, () => SetState(2)));
        if (_dragId is null && Chrome.Tip(b, _mouse, PanelSettings.Backing, full) is { } tip) _tip = tip;

        // Data, not words (Rhen, the same day: "we only really need the data not the words explaining things. the
        // only phrases needed should be the warning. Holding "ShipName" is ok though"). The collision view's switch is
        // gone from here, a debugging tool ("remove collisions, that's a debug feature"); LAUNCH is top right.
        float x0 = o.X + pad, xr = o.X + width - pad, y = o.Y + top;
        bool armed = _held is not null && _phase == Phase.Armed;
        string status = _status.Length > 0 ? _status : "No craft";

        // 1. status, LAUNCH at the right
        float lw = armed ? P.TextWidth("LAUNCH", 11f * ts) : 0f;
        P.Text(new Vector2(x0, y), Fit(status, xr - x0 - lw - 14f * ts, 11.5f * ts), PInk, 1f, 11.5f * ts);
        if (armed) Chip("launch", new Vector2(xr - lw, y), "LAUNCH", _launchRequested, PAmber, () => _launchRequested = true, 11f);
        if (!full) return;
        y += lh;

        // 2. release speed: slider and value
        string v = $"{_releaseSpeed:F0} m/s";
        float vw = P.TextWidth("000 m/s", 12f * ts);
        SpeedSlider(x0 - 8f * ts, xr - vw - 6f * ts, y, ts, armed);
        P.Text(new Vector2(xr, y), v, PInk, armed ? 1f : DimA, 12f * ts, 1f);
        y += lh;

        // 3. the figures: acceleration, its time, the release angle, and the least speed that clears the track
        P.Text(new Vector2(x0, y), string.Create(CultureInfo.InvariantCulture,
            $"{_accel / 9.80665:F1} g    {_releaseSpeed / _accel:F1} s    {_releaseSlopeDeg:F0} deg    MIN {_minSpeed:F0} m/s"), PDim, DimA, 10.5f * ts);
        y += lh;

        // 4. the warning, when the held craft's gear is down: WARNING in red capitals, then what is happening
        if (GearDown)
        {
            float ww = P.Text(new Vector2(x0, y), "WARNING", PWarn, 1f, 11f * ts) + 8f * ts;
            string rest = Lie.CanRaise ? "Landing gear down. Raising it." : "Landing gear down. Raise it.";
            P.Text(new Vector2(x0 + ww, y), Fit(rest, xr - x0 - ww, 10.5f * ts), PAmber, 1f, 10.5f * ts);
        }
    }

    /// <summary>The release speed slider: a hairline from the least to the most, a mark at the speed, pulled to set it
    /// (in steps of 10 m/s, kept for the next launch when let go), and an arrow each end for one step.</summary>
    private static void SpeedSlider(float x0, float xr, float y, float ts, bool live)
    {
        float a0 = x0 + 8f * ts, a1 = xr - 8f * ts, t0 = a0 + 14f * ts, t1 = a1 - 14f * ts;
        double lo = _minSpeed, hi = _designSpeed;
        float f = hi > lo ? (float)Math.Clamp((_releaseSpeed - lo) / (hi - lo), 0.0, 1.0) : 1f;
        float mx = t0 + (t1 - t0) * f;
        float alpha = live ? 1f : 0.5f;
        P.Line(new Vector2(t0, y), new Vector2(t1, y), PDim, DimA * alpha);
        P.Line(new Vector2(t0, y), new Vector2(mx, y), PAmber, 0.95f * alpha, 2f * ts);
        P.Line(new Vector2(t0, y - 3f * ts), new Vector2(t0, y + 3f * ts), PDim, 0.6f * alpha);
        P.Line(new Vector2(t1, y - 3f * ts), new Vector2(t1, y + 3f * ts), PDim, 0.6f * alpha);
        bool hot = live && (_dragId == "speed" || In(new Vector2(t0 - 6f * ts, y - 9f * ts), new Vector2(t1 + 6f * ts, y + 9f * ts)));
        P.Disc(new Vector2(mx, y), (hot ? 5f : 4f) * ts, PInk, alpha);
        if (!live) return;
        Arrow("speed:<", new Vector2(a0, y), -1, () => SetSpeed(_releaseSpeed - 10.0, save: true));
        Arrow("speed:>", new Vector2(a1, y), 1, () => SetSpeed(_releaseSpeed + 10.0, save: true));
        Hits.Add(new Hit("speed", new Vector2(t0 - 6f * ts, y - 9f * ts), new Vector2(t1 + 6f * ts, y + 9f * ts), () => { }, d =>
        {
            if (_dragId != "speed")
            {
                // the first frame of a pull: from where the pointer is on the line, so a press jumps the mark there
                _speedDrag = (float)(lo + (hi - lo) * Math.Clamp((_mouse.X - t0) / (t1 - t0), 0f, 1f));
            }
            else _speedDrag += d.X * (float)((hi - lo) / Math.Max(t1 - t0, 1f));
            SetSpeed(_speedDrag, save: false);
        }));
    }

    private static void SetSpeed(double v, bool save)
    {
        if (_phase != Phase.Armed) return;
        ApplySpeed(Math.Round(v / 10.0) * 10.0);
        ChosenSpeed = _releaseSpeed;
        if (save) EditorGhost.SaveSetting();
    }

    /// <summary>A word that is a switch: dim when off, bright with a hairline under it when on. Returns its width.</summary>
    private static float Chip(string id, Vector2 at, string label, bool on, Rgb accent, Action act, float size = 11f)
    {
        float ts = _ts * PanelSettings.Scale, s = size * ts, w = P.TextWidth(label, s);
        Vector2 min = at + new Vector2(-4f * ts, -9f * ts), max = at + new Vector2(w + 4f * ts, 9f * ts);
        bool hover = In(min, max);
        P.Text(at, label, PInk, hover || on ? 1f : 0.9f, s);
        if (on) P.Line(at + new Vector2(0f, 8.5f * ts), at + new Vector2(w, 8.5f * ts), accent, 0.95f);
        else if (hover) P.Line(at + new Vector2(0f, 8.5f * ts), at + new Vector2(w, 8.5f * ts), accent, 0.4f);
        Hits.Add(new Hit(id, min, max, act));
        return w;
    }

    private static void Arrow(string id, Vector2 c, int dir, Action act)
    {
        float ts = _ts * PanelSettings.Scale;
        Vector2 min = c - new Vector2(8f * ts, 9f * ts), max = c + new Vector2(8f * ts, 9f * ts);
        bool hover = In(min, max);
        Vector2 tip = c + new Vector2(dir * 3.5f * ts, 0f);
        P.Line(tip, c + new Vector2(-dir * 2.5f * ts, -4.5f * ts), PSky, hover ? 1f : 0.7f);
        P.Line(tip, c + new Vector2(-dir * 2.5f * ts, 4.5f * ts), PSky, hover ? 1f : 0.7f);
        Hits.Add(new Hit(id, min, max, act));
    }

    /// <summary>Cuts a line to fit a width, with ".." where it was cut.</summary>
    private static string Fit(string s, float room, float size)
    {
        if (s.Length == 0 || P.TextWidth(s, size) <= room) return s;
        while (s.Length > 4 && P.TextWidth(s + "..", size) > room) s = s[..^1];
        return s + "..";
    }

    private static void Interact()
    {
        bool down = ImGui.IsMouseDown(ImGuiMouseButton.Left);
        Hit? over = null;
        if (_dragId is not null)
        {
            if (!down)
            {
                if (_dragId == "speed") EditorGhost.SaveSetting();
                _dragId = null;
                PanelSettings.Save();
            }
            else foreach (Hit h in Hits) if (h.Id == _dragId) over = h;
        }
        if (over is null)
            foreach (Hit h in Hits)
                if (In(h.Min, h.Max)) over = h;
        if (over is not { } hit) return;

        bool pulling = _dragId is not null;
        Vector2 min, size;
        if (pulling) { min = _mouse - new Vector2(28f, 28f); size = new Vector2(56f, 56f); }
        else { min = hit.Min; size = Vector2.Max(hit.Max - hit.Min, new Vector2(4f, 4f)); }
        ImGui.SetNextWindowPos(F(min), ImGuiCond.Always);
        ImGui.SetNextWindowSize(F(size), ImGuiCond.Always);
        ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, new float2(0f, 0f));
        ImGui.PushStyleVar(ImGuiStyleVar.WindowMinSize, new float2(1f, 1f));
        ImGui.PushStyleVar(ImGuiStyleVar.WindowBorderSize, 0f);
        const ImGuiWindowFlags flags = ImGuiWindowFlags.NoDecoration | ImGuiWindowFlags.NoBackground | ImGuiWindowFlags.NoMove | ImGuiWindowFlags.NoSavedSettings
            | ImGuiWindowFlags.NoFocusOnAppearing | ImGuiWindowFlags.NoNav | ImGuiWindowFlags.NoDocking;
        if (ImGui.Begin("##LaunchCatapultHit", flags))
        {
            bool clicked = ImGui.InvisibleButton("##hit", F(size));
            if (hit.Drag is null) { if (clicked) hit.Act(); }
            else if (ImGui.IsItemActive())
            {
                float2 md = ImGui.GetIO().MouseDelta;
                Vector2 d = new(md.X, md.Y);
                if (_dragId != hit.Id || d != Vector2.Zero) hit.Drag(d);
                _dragId = hit.Id;
            }
            if (ImGui.IsItemHovered() || pulling) ImGui.SetMouseCursor(hit.Drag is null ? ImGuiMouseCursor.Hand : ImGuiMouseCursor.ResizeAll);
        }
        ImGui.End();
        ImGui.PopStyleVar(3);
    }

    /// <summary>
    /// The panel's entry in SpatialHud's panel menu (SpatialHud/src/HudChrome.cs, PanelMenu), made by reflection so this
    /// mod needs SpatialHud neither to build nor to run (DebrisSweep's MenuLink). The entry is there only while the
    /// panel could be shown: a state below 0 leaves it out of the menu.
    /// </summary>
    private static class PanelLink
    {
        private static Func<bool>? _active, _outline;
        private static int _tries;

        public static bool Active
        {
            get
            {
                try { return _active?.Invoke() ?? false; }
                catch { return false; }
            }
        }

        public static void Sync()
        {
            if (_outline is null) return;
            try { Chrome.Outline = _outline(); }
            catch { _outline = null; }
        }

        public static void Try()
        {
            if (_active is not null || _tries > 120) return;
            _tries++;
            try
            {
                Type? menu = null;
                foreach (System.Reflection.Assembly a in AppDomain.CurrentDomain.GetAssemblies())
                    if ((menu = a.GetType("SpatialHud.PanelMenu", false)) is not null) break;
                if (menu?.GetMethod("Register") is not { } register || menu.GetProperty("Active")?.GetGetMethod() is not { } active) return;
                register.Invoke(null, new object[]
                {
                    "catapult", "CATAPULT", "catapult",
                    (Func<int>)(() => _relevant ? PanelSettings.State : -1),
                    (Action<int>)SetState,
                    (Func<int>)(() => GearDown ? 1 : 0),
                });
                _active = (Func<bool>)Delegate.CreateDelegate(typeof(Func<bool>), active);
                if (menu.GetProperty("BarOutline")?.GetGetMethod() is { } outline) _outline = (Func<bool>)Delegate.CreateDelegate(typeof(Func<bool>), outline);
                Log.Info("panel: in SpatialHud's panel menu");
            }
            catch (Exception e) { Log.Warn($"panel: SpatialHud's panel menu: {(e.InnerException ?? e).Message}"); _tries = 1000; }
        }
    }

    /// <summary>Where the panel is (a share of the view, its top left), whether it is open, minimized or closed, and how it is drawn.</summary>
    private static class PanelSettings
    {
        private static readonly string FilePath = Path.Combine(
            global::KSA.Constants.DocumentsFolderPath /* the profile; a Borea instance moves it */, "LaunchCatapult", "panel.txt");
        private static bool _loaded;
        private static int _state;
        private static bool _expanded = true;
        private static float _scale = 1f, _backing = 0.62f, _x = 0.27f, _y = 0.06f;

        /// <summary>0 open, 1 minimized, 2 closed.</summary>
        public static int State { get { Load(); return _state; } set { Load(); _state = value; } }
        public static bool Expanded { get { Load(); return _expanded; } set { Load(); _expanded = value; } }
        public static float Scale { get { Load(); return _scale; } set { Load(); _scale = value; } }
        public static float Backing { get { Load(); return _backing; } set { Load(); _backing = value; } }
        /// <summary>The default is at the top, between SpatialHud's Time panel and its air data strip (the top left has Time and Orbit).</summary>
        public static float X { get { Load(); return _x; } set { Load(); _x = value; } }
        public static float Y { get { Load(); return _y; } set { Load(); _y = value; } }

        private static void Load()
        {
            if (_loaded) return;
            _loaded = true;
            try
            {
                if (!File.Exists(FilePath)) return;
                foreach (string line in File.ReadAllLines(FilePath))
                {
                    string[] kv = line.Split('=', 2);
                    if (kv.Length != 2) continue;
                    string v = kv[1].Trim();
                    bool num = float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out float f);
                    switch (kv[0].Trim())
                    {
                        case "panel": _state = v == "open" ? 0 : v == "minimized" ? 1 : 2; break;
                        case "expanded": _expanded = v == "true"; break;
                        case "scale": if (num) _scale = Math.Clamp(f, 0.6f, 2.2f); break;
                        case "backing": if (num) _backing = Math.Clamp(f, 0f, 1f); break;
                        case "x": if (num) _x = Math.Clamp(f, 0f, 0.98f); break;
                        case "y": if (num) _y = Math.Clamp(f, 0f, 0.98f); break;
                    }
                }
            }
            catch (Exception e) { Log.Warn($"panel settings: {e.Message}"); }
        }

        public static void Save()
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(FilePath)!);
                File.WriteAllLines(FilePath, new[]
                {
                    "# LaunchCatapult: where its panel is (a share of the view), whether it is open, minimized or closed, whether it shows",
                    "# every row or one line, its size (0.6 to 2.2) and how dark its black is (0 to 1). Delete this file to start again.",
                    $"panel = {(State switch { 0 => "open", 1 => "minimized", _ => "closed" })}",
                    $"expanded = {(Expanded ? "true" : "false")}",
                    string.Create(CultureInfo.InvariantCulture, $"scale = {Scale:0.##}"),
                    string.Create(CultureInfo.InvariantCulture, $"backing = {Backing:0.##}"),
                    string.Create(CultureInfo.InvariantCulture, $"x = {X:0.####}"),
                    string.Create(CultureInfo.InvariantCulture, $"y = {Y:0.####}"),
                });
            }
            catch (Exception e) { Log.Warn($"panel settings: {e.Message}"); }
        }
    }
}
