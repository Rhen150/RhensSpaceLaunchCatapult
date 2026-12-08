#!/usr/bin/env bash
#
# CoACD over the whole facility, unattended: tools/hull_colliders.py --coacd-all, one piece at a time.
#
#   ./tools/coacd_night.sh          # the whole facility (hours)
#   ./tools/coacd_night.sh --dry    # one small piece, --report-only: proves the starter works, writes nothing
#
# Owner, 2026-12-05: "can you schedule the CoACD to run on the whole thing at 2am?" It is started by the
# Windows scheduled task "LaunchCatapult CoACD night" (made with Register-ScheduledTask; see docs/EXPORT.md,
# "CoACD over everything").
#
# What it does, in order:
#   1. Copies the assets file and every Meshes/*_Col.glb to export_cache/coacd_night/before_<stamp>/, so the
#      night can be undone: copy them back (and delete any _Col.glb the folder does not hold).
#   2. Runs hull_colliders.py --piece <name> --coacd-all for each piece in turn. Each run writes its own
#      result, and the next starts from it, so a piece CoACD crashes on costs that piece and not the night.
#   3. Stops starting pieces after HOURS (default 9) and names the ones left.
#   4. Runs tools/check_colliders.py for the morning's reading.
#
# The Cape airfield is not part of the night. tools/cape_hulls.py ran over it on 2026-12-05 and CoACD had
# nothing to give its hollow buildings (docs/CAPE_AIRFIELD.md, "CoACD at the Cape").
#
# It does NOT deploy: nothing in the game changes until tools/deploy.sh is run. The result has not been
# seen in the game, and a hull the game refuses stops it while loading (hull_colliders.py checks every
# hull against the game's own physics library first, but a look is still owed).
#
# The log is export_cache/coacd_night/<stamp>.log; the last line says how it ended.
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
export PATH="$USERPROFILE/.dotnet:$PATH"
PY="/c/Program Files/Python311/python.exe"      # the one that has coacd, numpy and scipy
[ -x "$PY" ] || PY=python
OUT="$REPO/export_cache/coacd_night"
STAMP="$(date +%Y-%m-%d_%H%M)"
mkdir -p "$OUT"
LOG="$OUT/$STAMP.log"
HOURS="${HOURS:-9}"
MOD="$REPO/src/LaunchCatapult"

say() { echo "$(date +%H:%M:%S) $*" | tee -a "$LOG"; }

LOCK="$OUT/running.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
    say "another coacd_night is running (or died without tidying: delete $LOCK); nothing done"
    exit 1
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

if ! "$PY" -c "import coacd, numpy, scipy" 2>>"$LOG"; then
    say "ENDED: $PY cannot import coacd, numpy and scipy; nothing done"
    exit 1
fi

if [ "${1:-}" = "--dry" ]; then
    say "dry run: LC_ControlCentre, --report-only"
    "$PY" tools/hull_colliders.py --piece LC_ControlCentre --coacd-all --report-only >>"$LOG" 2>&1
    say "ENDED: dry run, exit $?"
    exit 0
fi

BEFORE="$OUT/before_$STAMP"
mkdir -p "$BEFORE"
cp "$MOD/LaunchCatapultAssets.xml" "$BEFORE/" && cp "$MOD"/Meshes/*_Col.glb "$BEFORE/" 2>>"$LOG"
say "copied the assets file and $(ls "$BEFORE"/*_Col.glb 2>/dev/null | wc -l) hull files to $BEFORE"

NAMES="$("$PY" -c "
import sys; sys.path.insert(0, 'tools')
import fit_colliders as FC
print(' '.join(FC.Facility().names))" 2>>"$LOG")"
if [ -z "$NAMES" ]; then
    say "ENDED: could not read the facility's pieces; nothing done"
    exit 1
fi

END=$(( $(date +%s) + HOURS * 3600 ))
done_n=0; failed=""; left=""
for k in $NAMES; do
    if [ "$(date +%s)" -ge "$END" ]; then left="$left $k"; continue; fi
    say "$k"
    if "$PY" tools/hull_colliders.py --piece "$k" --coacd-all >>"$LOG" 2>&1; then
        done_n=$((done_n + 1))
    else
        say "$k FAILED (exit $?); its hulls are as they were, going on"
        failed="$failed $k"
    fi
done

say "check_colliders:"
"$PY" tools/check_colliders.py >>"$LOG" 2>&1 || say "check_colliders failed (exit $?)"
say "ENDED: $done_n pieces done; failed:${failed:- none}; not started in $HOURS h:${left:- none}. Not deployed: ./tools/deploy.sh"
