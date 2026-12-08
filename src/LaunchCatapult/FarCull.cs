using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// Leaves this mod's buildings out of the frame when the camera is too far away to see them.
///
/// The game draws a place's static object whenever the place is on the side of the planet that faces the camera
/// (Camera.IsVisibleTo: nothing more than "this piece of ground faces the camera"). It does not ask how far away
/// the camera is. Every frame it then works out a matrix for every model of the object and queues it
/// (StaticObject.UpdateRenderData). The stock game has a handful of such models. This mod has about 2000, in 160
/// objects, so with the mod enabled the game spent 1.4 ms of every frame on them, from anywhere on that half of
/// the Earth and from orbit: measured 2026-12-07 with the game's own recorder, 0.03 ms without the mod and 1.39 ms
/// with it, on a fast desktop. A slow computer pays several times that, for buildings it cannot see. Owner,
/// 2026-12-07: "i need to make sure nothing in my mods will cause problems for other people's potato computers".
///
/// The rule: an object is left out when the camera is further from it than PerRadius times the object's own
/// radius (and never nearer than Least). At 4000 radii the whole object is half a thousandth of a radian across:
/// half a pixel on a 1080 line screen at the default field of view, and two pixels at the game's narrowest (15
/// degrees). The 2.4 km runway is drawn out to 5000 km, a 10 m shed to 40 km. Nothing changes near the site: all
/// of it is in range there, and the cost is the game's as before.
///
/// Only objects this mod placed (StaticSites.Placed) are touched. The lights have their own range (Lights.cs,
/// 250 km) and are not drawn through here.
/// </summary>
[HarmonyPatch(typeof(LocationReference), nameof(LocationReference.UpdateStaticObjectRenderData))]
internal static class FarCull
{
    /// <summary>Drawn out to this many of its own radii.</summary>
    public const double PerRadius = 4000.0;
    /// <summary>And always out to this far, m, whatever its size.</summary>
    public const double Least = 20000.0;
    /// <summary>False draws everything as the game does (for a comparison).</summary>
    public static bool On = true;

    private sealed class Place
    {
        public double3 Ccf;          // the object's origin, planet-fixed axes, m from the planet's centre
        public double Range;         // drawn while the camera is nearer than this, m
    }

    /// <summary>Every place asked about so far; null for one that is not this mod's.</summary>
    private static readonly Dictionary<LocationReference, Place?> Places = new();
    private static int _counted = -1;

    public static int Skipped { get; private set; }

    [HarmonyPrefix]
    private static bool Prefix(LocationReference __instance, IViewport viewport, Celestial celestial)
    {
        if (!On) return true;
        try
        {
            // the mod's list is filled once, a few frames into a game; what was decided before that is decided again
            if (_counted != StaticSites.Placed.Count) { _counted = StaticSites.Placed.Count; Places.Clear(); }
            if (!Places.TryGetValue(__instance, out Place? place)) Places[__instance] = place = Measure(__instance, celestial);
            if (place is null) return true;
            double3 cam = celestial.GetPositionCceFromEcl(viewport.GetCamera().PositionEcl).Transform(celestial.GetCce2Ccf());
            if ((cam - place.Ccf).LengthSquared() <= place.Range * place.Range) return true;
            Skipped++;
            return false;
        }
        catch (Exception e)
        {
            On = false;
            Log.Error($"far cull switched off, everything is drawn as the game draws it: {e}");
            return true;
        }
    }

    private static Place? Measure(LocationReference location, Celestial celestial)
    {
        if (location is not LandmarkReference lm || !StaticSites.Placed.Contains(lm) || lm.GetStaticObject() is not { } obj) return null;
        // How far from its origin the object reaches: every model's mesh, where it is placed. A mesh whose size is
        // not known counts as large, so that it is drawn rather than lost.
        double radius = 0.0;
        void Models(List<PartModelModule.Template> models, double away)
        {
            foreach (PartModelModule.Template model in models)
                radius = Math.Max(radius, away + (model.Mesh?.Value is { BoundingSphereRadius: > 0.0 } mesh ? mesh.BoundingSphereRadius : 500.0));
        }
        Models(obj.Template.Models, 0.0);
        foreach (var sub in obj.Template.SubObjectInstances)
            if (sub.Value is { } value)
                Models(value.Models, (sub.Transform?.PositionValue ?? double3.Zero).Length());
        if (radius <= 0.0) return null;      // nothing to draw: leave it to the game
        double3 dir = lm.ForwardCcf;
        return new Place
        {
            Ccf = dir * (celestial.MeanRadius + celestial.GetTerrainHeightFromDirCcf(dir)),
            Range = Math.Max(Least, PerRadius * radius),
        };
    }
}
