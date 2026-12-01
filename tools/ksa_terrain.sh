#!/usr/bin/env bash
#
# Reads the game's own terrain round a site and turns it into data/sites/<name>.npz, the file the
# fitting tools and the Blender build read. Launches KSA (through StarMap), waits for the mod to
# finish sampling, closes the game it started and restores settings.toml.
#
#   ./tools/ksa_terrain.sh                                   # kilimanjaro_ksa, 60 km square at 30 m
#   ./tools/ksa_terrain.sh <name> <lat0> <lon0> <half_m> <res_m>
#
# The other mods enabled in manifest.toml stay enabled on purpose: OblateEarth and EarthCoastFix
# change the terrain height the game returns, and the model has to fit what the player will see.
# Same shape and same traps as Airships' tools/scenario.sh: it refuses to start while KSA runs,
# and on exit it kills StarMap.exe and KSA.exe.
#
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USERDIR="${KSA_USER_DIR:-$USERPROFILE/Documents/My Games/Kitten Space Agency}"
STARMAP_DIR="${STARMAP_DIR:-$USERPROFILE/Tools/StarMap}"
NAME="${1:-kilimanjaro_ksa}"
LAT0="${2:--3.0758}"
LON0="${3:-37.3533}"
HALF="${4:-30000}"
RES="${5:-30}"
TIMEOUT="${KSA_TERRAIN_TIMEOUT:-1500}"
export PATH="$USERPROFILE/.dotnet:$PATH"   # the system dotnet (9) cannot target net10

if ps -W 2>/dev/null | grep -qiE '[\\/](KSA|StarMap)(\.exe)?$'; then
    echo "error: KSA is already running; refusing to touch somebody's session." >&2
    exit 1
fi

# ---- build and install the mod (with whatever static objects tools/make_ksa_mod.py last wrote)
"$REPO/tools/deploy.sh"

# ---- request, launch, wait
LOG="$USERDIR/logs/LaunchCatapult.log"
SETTINGS="$USERDIR/settings.toml"
RESULT="$USERDIR/exports/LaunchCatapult/$NAME.json"
BACKUP="$(mktemp)"
cp "$SETTINGS" "$BACKUP"
cleanup() {
    taskkill //IM StarMap.exe //F >/dev/null 2>&1 || true
    taskkill //IM KSA.exe //F >/dev/null 2>&1 || true
    sleep 2
    cp "$BACKUP" "$SETTINGS"
    rm -f "$BACKUP" "$USERDIR/logs/launchcatapult_terrain_request.txt"
}
trap cleanup EXIT

sed -i -e 's/^vsync = true/vsync = false/' -e 's/^welcomePopup = true/welcomePopup = false/' -e 's/^checkForUpdates = true/checkForUpdates = false/' "$SETTINGS"
rm -f "$RESULT" "$LOG"
echo "$NAME $LAT0 $LON0 $HALF $RES" > "$USERDIR/logs/launchcatapult_terrain_request.txt"

echo "launching $STARMAP_DIR/StarMap.exe to sample '$NAME' ($HALF m half width at $RES m)"
( cd "$STARMAP_DIR" && ./StarMap.exe >/dev/null 2>&1 & )

start=$(date +%s)
ok=0
while (( $(date +%s) - start < TIMEOUT )); do
    sleep 3
    if [[ -f "$RESULT" ]]; then ok=1; break; fi
    if [[ -f "$LOG" ]] && grep -q "ERROR" "$LOG"; then break; fi
done
cat "$LOG" 2>/dev/null || echo "(no mod log at $LOG)"
if (( ! ok )); then
    echo "FAILED: no terrain written within ${TIMEOUT}s" >&2
    exit 1
fi
python "$REPO/tools/ksa_terrain_to_npz.py" "$USERDIR/exports/LaunchCatapult" "$NAME"
