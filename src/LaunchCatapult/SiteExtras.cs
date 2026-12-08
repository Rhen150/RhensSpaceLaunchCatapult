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

/// <summary>
/// The launch menus' list of places. The game offers every landmark of a body as a place to launch from, in three
/// lists: the vehicle editor's LAUNCH window, the launch menu in flight, and the start-up settings. Every piece of
/// the facility and of the Cape airfield is a landmark (see <see cref="Markers"/>), so each list had some 150 of
/// them, "LC_Cape_03_02" and the like, with the dozen real sites lost among them (owner, 2026-12-06: "it's
/// polluted with every module on the ground, it should only have around 3 for kilamanjaro and 12 or so for the
/// cape runway"). The pieces stay landmarks; they are taken out of each list after the game has filled it.
///
/// <para>The same rule as the markers: a piece's key starts with "LC_", a place a player launches from does not
/// ("Kilimanjaro Catapult", "Kilimanjaro Runway", "Cape Hangar 1", "Cape Runway 09L"). A list is never left
/// empty, as the game takes its first entry without looking.</para>
/// </summary>
[HarmonyPatch]
internal static class LaunchLists
{
    private static void Trim(List<LocationObject>? list)
    {
        if (list is null || list.Count == 0) return;
        static bool Piece(LocationObject o) => o.Situation?.LocationId is { } id && id.StartsWith("LC_", StringComparison.Ordinal);
        if (list.TrueForAll(Piece)) return;
        list.RemoveAll(Piece);
    }

    [HarmonyPatch(typeof(VehicleEditor), "SetLocations")]
    [HarmonyPostfix]
    private static void Editor(List<LocationObject> ____locationObjects) => Trim(____locationObjects);

    [HarmonyPatch(typeof(VehicleLaunchMenu), "SetLocations")]
    [HarmonyPostfix]
    private static void LaunchMenu(List<LocationObject> ____locationObjects) => Trim(____locationObjects);

    [HarmonyPatch(typeof(ConfigOnStartPopup), "SetLocations")]
    [HarmonyPostfix]
    private static void StartUp(List<LocationObject> ____locations) => Trim(____locations);
}
