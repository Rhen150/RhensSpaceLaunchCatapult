using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The facility's screen markers. Every piece of the facility is a launch-pad landmark, because that
/// is the only kind of static object the game draws and collides with, and the game labels every
/// landmark on screen: 77 boxes and names over one mountainside (owner, 2026-11-23: "remove all but
/// 2 of the landmarks ... right now the markers are all over the place"). The pieces stay landmarks;
/// only their label is skipped. Every piece's key starts with "LC_"; the two places a player launches
/// from, "Kilimanjaro Catapult" and "Kilimanjaro Runway", do not, and keep their markers.
/// </summary>
[HarmonyPatch(typeof(LocationReference), nameof(LocationReference.DrawUi))]
internal static class Markers
{
    [HarmonyPrefix]
    private static bool Prefix(LocationReference __instance) =>
        !(__instance.Key is { } key && key.StartsWith("LC_", StringComparison.Ordinal));
}
