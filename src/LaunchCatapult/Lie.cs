using System.Reflection;
using Brutal.Numerics;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// How a craft lies on the catapult's deck: which way is forward, which side is down, and how far its
/// centre of mass rides above its lowest side. One rule, used both by the hold (Sled.Step) and by the
/// see-through sled in the vehicle editor (EditorGhost), so the editor shows what the launch does.
///
/// Why this file exists. Until 2026-11-25 each of the two had the rule written into it as "the craft's
/// own +X goes down the track and its +Z away from the deck". Rhen's jet showed what was wrong
/// with that ("there's an issue where the catapult doesn't orient the vehicle as it shows on the
/// preview"):
///
///   - The two were not in the same axes. When a craft leaves the editor the game turns its whole part
///     tree so that the root part has no rotation (VehicleEditor: PartTree.NormalizeRootRotation), and
///     the craft's axes in flight are the root part's. The editor's are the building's. For a rocket
///     built standing up they are the same. Rhen's jet was built lying down, its root part turned
///     a quarter turn, so the editor's preview and the hold disagreed by that quarter turn.
///   - And neither was right for an aeroplane. A plane wants its wheels to the deck and its nose down
///     the track, whichever way it was built.
///
/// The rule now:
///
///   - A craft with landing gear from ProcAeroParts (parts named "ProcAeroParts_Gear_...") lies by its
///     gear: forward is the way the gear rolls (a gear part's own +X) and away from the deck is the
///     way its legs come up into the craft (its own +Z), averaged over the gear. That is the same rule
///     ProcAeroParts flies the craft by (WingFlight.Axes).
///   - Any other craft lies by its ROOT part: the root's own +X down the track, its +Z away from the
///     deck. In flight that is what the hold always did. In the editor it now follows the root part
///     as it is turned, which is what the game is going to do.
///
/// How high it sits. The centre of mass rides above the craft's lowest side, measured along "away
/// from the deck": the lower of the parts' drawn boxes and their colliders' box. With the gear up and
/// stowed, the gear parts' drawn boxes are left out (Rhen, the same day: "can you make sure the
/// closed landing gear put the vehicle as close as possible to the launch catapult"). The game keeps
/// a part's drawn box as it was built, wheels down, whatever the wheels have done since, and a gear's
/// collider is its pod, so with the gear stowed the pods and the body are what is left to sit on.
/// Whether the gear is stowed is ProcAeroParts' to say (GearParts.AllStowed and EditorAllStowed, found
/// by name: this mod does not need the other to be installed).
/// </summary>
internal static class Lie
{
    public const string GearPrefix = "ProcAeroParts_Gear_";

    /// <param name="Fwd">Down the track, in the part tree's own axes.</param>
    /// <param name="Left">To the track's left.</param>
    /// <param name="Up">Away from the deck.</param>
    /// <param name="Com">The centre of mass, the tree's axes, m.</param>
    /// <param name="Belly">The centre of mass above the craft's lowest side, m.</param>
    /// <param name="Size">The craft's length along the track, width across it and height off the deck, m.</param>
    /// <param name="Gear">How many landing gear the craft lies by (0: by its root part).</param>
    /// <param name="Stowed">The gear is up, and left out of the height.</param>
    public readonly record struct Pose(double3 Fwd, double3 Left, double3 Up, double3 Com, double Belly, double3 Size, int Gear, bool Stowed)
    {
        public static readonly Pose None = new(double3.UnitX, double3.UnitY, double3.UnitZ, double3.Zero, 0.0, double3.Zero, 0, false);
    }

    /// <summary>The lowest and highest reach of a box along a direction.</summary>
    private static (double Low, double High) Reach(double3 min, double3 max, double3 d)
    {
        double low = (d.X >= 0.0 ? min.X : max.X) * d.X + (d.Y >= 0.0 ? min.Y : max.Y) * d.Y + (d.Z >= 0.0 ? min.Z : max.Z) * d.Z;
        double high = (d.X >= 0.0 ? max.X : min.X) * d.X + (d.Y >= 0.0 ? max.Y : min.Y) * d.Y + (d.Z >= 0.0 ? max.Z : min.Z) * d.Z;
        return (low, high);
    }

    private static bool IsGear(Part p)
    {
        Part full = p.IsSubPart ? p.FullPart : p;
        return full.Template.Id.StartsWith(GearPrefix, StringComparison.Ordinal);
    }

    public static Pose Of(PartTree parts, bool gearStowed)
    {
        ReadOnlySpan<Part> all = parts.Parts;
        if (all.Length == 0) return Pose.None;
        // which way it lies
        double3 nose = double3.Zero, top = double3.Zero;
        int gear = 0;
        for (int i = 0; i < all.Length; i++)
        {
            Part p = all[i];
            if (p.IsSubPart || !IsGear(p)) continue;
            nose += double3.UnitX.Transform(p.Asmb2VehicleAsmb);
            top += double3.UnitZ.Transform(p.Asmb2VehicleAsmb);
            gear++;
        }
        double3 fwd, up;
        if (gear > 0 && top.Length() > 0.5)
        {
            up = top.Normalized();
            nose -= up * double3.Dot(nose, up);
            if (nose.Length() < 0.1) gear = 0;
            fwd = gear > 0 ? nose.Normalized() : double3.UnitX;
        }
        else
        {
            gear = 0;
            fwd = up = double3.UnitX;
        }
        if (gear == 0)
        {
            doubleQuat root = parts.Root.Asmb2ParentAsmb;
            fwd = double3.UnitX.Transform(root).Normalized();
            up = double3.UnitZ.Transform(root).Normalized();
        }
        double3 left = double3.Cross(up, fwd).Normalized();
        bool stowed = gear > 0 && gearStowed;

        // how big it is and where its lowest side is
        double low = double.MaxValue, high = double.MinValue, back = double.MaxValue, front = double.MinValue, right = double.MaxValue, far = double.MinValue;
        for (int i = 0; i < all.Length; i++)
        {
            Part p = all[i];
            (double3 bmin, double3 bmax) = p.BoundingBoxVehicleAsmb;
            if (!(bmin.X <= bmax.X) || !double.IsFinite(bmin.X + bmin.Y + bmin.Z + bmax.X + bmax.Y + bmax.Z)) continue;
            (double l0, double l1) = Reach(bmin, bmax, fwd);
            (double w0, double w1) = Reach(bmin, bmax, left);
            back = Math.Min(back, l0); front = Math.Max(front, l1);
            right = Math.Min(right, w0); far = Math.Max(far, w1);
            (double h0, double h1) = Reach(bmin, bmax, up);
            high = Math.Max(high, h1);
            if (stowed && IsGear(p)) continue;         // wheels drawn down that are in fact up
            low = Math.Min(low, h0);
        }
        try
        {
            // what the craft collides with can reach lower than its drawn parts: the lower of the two
            (double3 cmin, double3 cmax) = parts.ComputeSpawnBoundingBoxAsmb();
            if (cmin.X <= cmax.X && double.IsFinite(cmin.X + cmin.Y + cmin.Z + cmax.X + cmax.Y + cmax.Z))
            {
                (double c0, _) = Reach(cmin, cmax, up);
                // (with no colliders at all the game hands back the drawn box, wheels and all: no use with the gear stowed)
                if (!stowed || c0 > low - 5.0) low = Math.Min(low, c0);
            }
        }
        catch (Exception)
        {
            // the parts' drawn boxes are enough
        }
        OffsetMassProperties mp = parts.ComputeInertMassPropertiesAsmb() + parts.ComputePropellantMassPropertiesAsmb();
        double3 com = double3.Unpack(in mp.Offset);
        if (low == double.MaxValue) return Pose.None with { Fwd = fwd, Left = left, Up = up, Gear = gear, Stowed = stowed };
        if (!double.IsFinite(com.X) || !double.IsFinite(com.Y) || !double.IsFinite(com.Z))
            com = fwd * (0.5 * (back + front)) + left * (0.5 * (right + far)) + up * (0.5 * (low + high));
        return new Pose(fwd, left, up, com, double3.Dot(com, up) - low, new double3(front - back, far - right, high - low), gear, stowed);
    }

    // ---- ProcAeroParts, by name: whether the craft's gear is up and stowed
    private static bool _looked;
    private static MethodInfo? _flightStowed, _editorStowed, _setGear, _anyUp;

    private static void Look()
    {
        if (_looked) return;
        _looked = true;
        try
        {
            Type? gear = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a => a.GetName().Name == "ProcAeroParts")?.GetType("ProcAeroParts.Ksa.GearParts");
            const BindingFlags any = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
            _flightStowed = gear?.GetMethod("AllStowed", any, new[] { typeof(Vehicle) });
            _editorStowed = gear?.GetMethod("EditorAllStowed", any, Type.EmptyTypes);
            _setGear = gear?.GetMethod("Set", any, new[] { typeof(Vehicle), typeof(bool) });
            _anyUp = gear?.GetMethod("AnyUp", any, new[] { typeof(Vehicle) });            Log.Info(gear is null ? "lie: ProcAeroParts is not installed; a craft's landing gear is taken as down"
                : $"lie: ProcAeroParts found; gear state {(_flightStowed is null || _editorStowed is null ? "NOT readable (an older ProcAeroParts): gear is taken as down" : "readable")}");
        }
        catch (Exception e)
        {
            Log.Warn($"lie: could not look for ProcAeroParts: {e.Message}");
        }
    }

    /// <summary>In flight: every landing gear on the craft is up and stowed. False if that cannot be told.</summary>
    public static bool Stowed(Vehicle v)
    {
        Look();
        try { return _flightStowed?.Invoke(null, new object[] { v }) is true; }
        catch (Exception) { return false; }
    }

    /// <summary>Whether this mod can both raise a craft's gear and tell when it is stowed (ProcAeroParts 0.5 or later).</summary>
    public static bool CanRaise
    {
        get { Look(); return _setGear is not null && _flightStowed is not null; }
    }

    /// <summary>
    /// Raises every landing gear on the craft, the same as the pilot's gear key (ProcAeroParts GearParts.Set,
    /// by name). Does nothing if they are already on their way up. A craft that rides the sled on its wheels
    /// is taken off rails by the wheels' contact with the deck, and Concordia broke up on the pull-up that way
    /// at 536 m/s (2026-12-09); the same craft with its gear up flew off clean at 650 m/s. Owner, the same day:
    /// "can we adjust the catapult mod to always force the gear" up. True if a gear was told to go up.
    /// </summary>
    public static bool Raise(Vehicle v)
    {
        if (!CanRaise) return false;
        try
        {
            if (Stowed(v)) return false;
            // already told to go up and on its way (AnyUp, ProcAeroParts 0.5): nothing to do. The pilot's gear key
            // sets every gear at once, so "any" is "all" in practice.
            if (_anyUp?.Invoke(null, new object[] { v }) is true) return false;
            _setGear!.Invoke(null, new object[] { v, true });
            return true;
        }
        catch (Exception e)
        {
            Log.Warn($"lie: could not raise the landing gear: {(e.InnerException ?? e).Message}");
            return false;
        }
    }

    /// <summary>In the editor: every landing gear on the craft is set to start retracted. False if that cannot be told.</summary>
    public static bool EditorStowed()
    {
        Look();
        try { return _editorStowed?.Invoke(null, null) is true; }
        catch (Exception) { return false; }
    }
}
