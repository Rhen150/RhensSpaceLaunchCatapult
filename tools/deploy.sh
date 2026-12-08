#!/usr/bin/env bash
#
# Builds the mod and installs it, with the meshes, textures and site list written by
# tools/make_ksa_mod.py, into KSA's user mods folder, and makes sure the game's manifest enables it.
# It does not start the game.
#
#   python tools/make_ksa_mod.py --export export_kilimanjaro_ksa [--only LC_Station,...]
#   ./tools/deploy.sh
#
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USERDIR="${KSA_USER_DIR:-$USERPROFILE/Documents/My Games/Kitten Space Agency}"
export PATH="$USERPROFILE/.dotnet:$PATH"   # the system dotnet (9) cannot target net10

# ps -W, not tasklist: tasklist hung for minutes on this machine (2026-11-17) and stalled the deploy.
# A program started from this shell is listed as /c/.../StarMap, without .exe; the game runs inside it.
if ps -W 2>/dev/null | grep -qiE '[\\/](KSA|StarMap)(\.exe)?$'; then
    echo "error: KSA is running; it locks the mod DLL. Close it first." >&2
    exit 1
fi

# A failed build must stop the deploy: the old DLL is still in bin/ and would ship silently.
# bin/ is cleared first, so meshes of an earlier, larger selection cannot ride along.
rm -rf "$REPO/src/LaunchCatapult/bin/Release"
if ! BUILD_LOG="$(dotnet build "$REPO/src/LaunchCatapult/LaunchCatapult.csproj" -c Release -v quiet -nologo 2>&1)"; then
    echo "$BUILD_LOG" | grep -E " error " | sort -u >&2
    echo "error: build failed; nothing deployed" >&2
    exit 1
fi
OUT="$REPO/src/LaunchCatapult/bin/Release/net10.0"

DEST="$USERDIR/mods/LaunchCatapult"
rm -rf "$DEST"
mkdir -p "$DEST"
cp "$OUT/LaunchCatapult.dll" "$OUT/mod.toml" "$DEST/"
if [[ -f "$OUT/LaunchCatapultAssets.xml" ]]; then
    cp "$OUT/LaunchCatapultAssets.xml" "$OUT/LaunchCatapultSites.txt" "$DEST/"
    cp -r "$OUT/Meshes" "$OUT/Textures" "$DEST/"
    [[ -f "$OUT/LaunchCatapultTrack.txt" ]] && cp "$OUT/LaunchCatapultTrack.txt" "$DEST/"
    [[ -f "$OUT/LaunchCatapultClear.txt" ]] && cp "$OUT/LaunchCatapultClear.txt" "$DEST/"
    [[ -f "$OUT/LaunchCatapultSledGhost.txt" ]] && cp "$OUT/LaunchCatapultSledGhost.txt" "$DEST/"
    [[ -f "$OUT/LaunchCatapultLights.txt" ]] && cp "$OUT/LaunchCatapultLights.txt" "$DEST/"
    # The Cape airfield (tools/make_cape_mod.py). mod.toml lists its assets file, so it has to be there.
    if [[ ! -f "$OUT/LaunchCatapultCape.xml" ]]; then
        echo "error: no LaunchCatapultCape.xml; run tools/make_cape_mod.py first (mod.toml lists it)" >&2
        exit 1
    fi
    cp "$OUT"/LaunchCatapultCape* "$DEST/"
else
    echo "error: no LaunchCatapultAssets.xml; run tools/make_ksa_mod.py first (mod.toml lists it)" >&2
    exit 1
fi

MANIFEST="$USERDIR/manifest.toml"
if ! grep -q 'id = "LaunchCatapult"' "$MANIFEST"; then
    printf '\n[[mods]]\nid = "LaunchCatapult"\nenabled = true\n' >> "$MANIFEST"
    echo "enabled LaunchCatapult in $MANIFEST"
fi
# The textures go to the game as compressed KTX2, as the stock parts' are: a PNG is held uncompressed, four times
# the video memory and program memory (KSA_Modding/CLAUDE.md, "Measuring what the mods cost"). The PNGs in the
# project stay as they are; this changes the installed copy only. Set KEEP_PNG=1 to install the PNGs as they are.
if [[ -z "${KEEP_PNG:-}" ]]; then
    python "$REPO/../scripts/compress_textures.py" "$DEST"
fi
echo "deployed to $DEST ($(grep -vc '^#' "$DEST/LaunchCatapultSites.txt") static objects, $(du -sh "$DEST" | cut -f1))"
