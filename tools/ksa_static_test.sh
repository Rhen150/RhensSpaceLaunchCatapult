#!/usr/bin/env bash
#
# Loads the exported static objects in KSA and reports what the game made of them. Launches KSA
# (through StarMap), waits until the mod has placed its landmarks, prints the mod's log and every
# line of the game's own logs that names one of our objects, then closes the game it started and
# restores settings.toml.
#
#   ./tools/ksa_static_test.sh                # deploy, launch, report, close
#   ./tools/ksa_static_test.sh --keep-open    # leave KSA running to look at the result
#   ./tools/ksa_static_test.sh --sled [craft] # also fly a scripted launch off the sled (default craft
#                                             # CatapultTestRocket, a copy of the game's own "Rocket"); see src/LaunchCatapult/TestRun.cs. New
#                                             # screenshots are copied to blender/renders/ksa_test/.
#
# KSA takes over the screen: ask the owner before running this.
# Same traps as tools/ksa_terrain.sh: it refuses to start while KSA runs (deploy.sh checks).
#
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USERDIR="${KSA_USER_DIR:-$USERPROFILE/Documents/My Games/Kitten Space Agency}"
STARMAP_DIR="${STARMAP_DIR:-$USERPROFILE/Tools/StarMap}"
TIMEOUT="${KSA_STATIC_TIMEOUT:-600}"
KEEP_OPEN=0
SLED=0
MANUAL=0
COLLIDERS=0
CRAFT="CatapultTestRocket"
while (( $# )); do
    case "$1" in
        --keep-open) KEEP_OPEN=1 ;;
        --manual) MANUAL=1; KEEP_OPEN=1 ;;   # rocket crewed and on the sled; the player presses Launch
        --colliders) COLLIDERS=1 ;;          # the collision view (src/LaunchCatapult/ColliderView.cs) on from the start
        --sled) SLED=1; if [[ -n "${2:-}" && "${2:0:2}" != "--" ]]; then CRAFT="$2"; shift; fi ;;
    esac
    shift
done
DONE_LINE="static sites:"
(( SLED )) && DONE_LINE="TEST END"

"$REPO/tools/deploy.sh"

LOG="$USERDIR/logs/LaunchCatapult.log"
SETTINGS="$USERDIR/settings.toml"
BACKUP="$(mktemp)"
cp "$SETTINGS" "$BACKUP"
MYPID=""
cleanup() {
    if (( KEEP_OPEN )); then
        echo "KSA left running. settings.toml backup: $BACKUP (the game rewrites the file on exit)"
        return
    fi
    # Only the game this script started is closed, by its process id, never every KSA there is: the owner may
    # have started a session of their own while a test ran (2026-11-25, after losing a build to a crash that
    # looked like a test taking the screen: "please for the future try to use discretion when differentiating
    # between a user session and an automated session"). No id, nothing is closed.
    if [[ -n "$MYPID" ]]; then
        taskkill //PID "$MYPID" //T //F >/dev/null 2>&1 || true
        sleep 2
    fi
    cp "$BACKUP" "$SETTINGS"
    rm -f "$BACKUP"
}
trap cleanup EXIT

sed -i -e 's/^welcomePopup = true/welcomePopup = false/' -e 's/^checkForUpdates = true/checkForUpdates = false/' "$SETTINGS"
# A test run is silent and small (the owner's rules for the ProcAeroParts tests, 2026-11-24 and 25: "can you mute
# KSA for now?", "when you launch KSA it's super slow"): no sound, and a 1920 x 1080 window with the three big
# shadow maps at a quarter size, for this launch only. --keep-open and --manual are the owner's own session and
# keep their settings. KSA_FULL=1 keeps the display settings for a test too (pictures at full size).
if (( ! KEEP_OPEN )); then
    sed -i -e 's/^masterVolume = .*/masterVolume = 0/' "$SETTINGS"
    if [[ "${KSA_FULL:-0}" != "1" ]]; then
        sed -i -e 's/^width = .*/width = 1920/' -e 's/^height = .*/height = 1080/' -e 's/^mode = "Borderless"/mode = "Windowed"/' \
               -e 's/^terrainShadowMapSize = .*/terrainShadowMapSize = 2048/' -e 's/^cascadedShadowMapSize = .*/cascadedShadowMapSize = 2048/' \
               -e 's/^LightAtlasShadowMapSize = .*/LightAtlasShadowMapSize = 2048/' "$SETTINGS"
    fi
fi
rm -f "$LOG" "$USERDIR/logs/launchcatapult_terrain_request.txt" "$USERDIR/logs/launchcatapult_test.txt"
if (( SLED )); then
    # The game's default vehicles are not in the library a mod can load from, so its "Rocket" is
    # copied into the user's library under a name of our own.
    # Refreshed every run: a copy from an older game build fails to load (KSA 2026.11 update).
    if [[ "$CRAFT" == "CatapultTestRocket" ]]; then
        KSA_DIR="${KSA_DIR:-/c/Program Files/Kitten Space Agency}"
        mkdir -p "$USERDIR/Vehicles/$CRAFT"
        cp "$KSA_DIR/Content/Core/defaultvehicles/Rocket/vehicle.xml" "$USERDIR/Vehicles/$CRAFT/"
        sed 's/^name = "Rocket"/name = "CatapultTestRocket"/' "$KSA_DIR/Content/Core/defaultvehicles/Rocket/meta.toml" > "$USERDIR/Vehicles/$CRAFT/meta.toml"
    fi
    echo "$CRAFT $( (( MANUAL )) && echo manual ) $( (( COLLIDERS )) && echo colliders )" >"$USERDIR/logs/launchcatapult_test.txt"
fi
MARK="$(mktemp)"                       # game log files newer than this belong to this run

echo "launching $STARMAP_DIR/StarMap.exe"
( cd "$STARMAP_DIR" && ./StarMap.exe >/dev/null 2>&1 & )
# the id of the game just started: deploy.sh refused to run with a game open, so the first one seen is it
for _ in 1 2 3 4 5 6 7 8 9 10; do
    MYPID="$(tasklist //FI "IMAGENAME eq StarMap.exe" //FO CSV //NH 2>/dev/null | grep -i '^"StarMap.exe"' | head -1 | cut -d, -f2 | tr -d '"')"
    [[ -n "$MYPID" ]] && break
    sleep 1
done
echo "started as process ${MYPID:-unknown}"

start=$(date +%s)
ok=0
while (( $(date +%s) - start < TIMEOUT )); do
    sleep 3
    if [[ -f "$LOG" ]] && grep -q "$DONE_LINE" "$LOG"; then ok=1; break; fi
    if (( $(date +%s) - start > 60 )) && ! ps -W 2>/dev/null | grep -qiE '[\\/](KSA|StarMap)(\.exe)?$'; then   # the game runs inside StarMap (listed without .exe when started from bash)
        echo "KSA is no longer running" >&2
        break
    fi
done
sleep 5                                # a few frames, so draw errors reach the game's log
echo "---- $LOG"
grep -vE "placed LC_" "$LOG" 2>/dev/null || echo "(no mod log)"
if (( SLED )); then
    SHOTS="$REPO/blender/renders/ksa_test"
    mkdir -p "$SHOTS"
    find "$USERDIR/exports/screenshots" -type f -newer "$MARK" -exec cp {} "$SHOTS/" \; 2>/dev/null || true
    echo "---- screenshots copied to $SHOTS:"
    find "$SHOTS" -type f -newer "$MARK" | sort
fi
echo "---- the game's logs, lines naming our objects or static objects"
find "$USERDIR/logs" -maxdepth 1 -type f -newer "$MARK" ! -name "LaunchCatapult.log" -print0 2>/dev/null \
    | xargs -0 -r grep -HniE "LC_|LaunchCatapult|static ?object|sub-object" | head -80 || true
rm -f "$MARK"
if (( ! ok )); then
    echo "FAILED: the mod's log never reached '$DONE_LINE' within ${TIMEOUT}s" >&2
    exit 1
fi
