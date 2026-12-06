#!/usr/bin/env bash
# Start ASTRO's PLAYROOM (PPSA01325) directly in a level, with no input.
#   scripts/playroom-start-level.sh <level> [nps5 run options...]      e.g.  ps_labo_00   (PlayStation Labo)
# Unlike the `level:*` scene (-lvl with -room pri, needs a save past the opening), this needs no save: the start level is
# swapped instead: the hub's two level files (data/prein/levels/cpuplaza_mini_04/{level.lvx,settings.json}) are
# mounted over with the chosen level's through NPS5_OVERLAY_DIR (read-only overlay, the game folder is not written).
# The chosen level then loads where the hub would; the real hub is not reachable in that run. Level names:
# data/prein/levels/ (product_levels.xml lists them). Needs a game folder: NPS5_APP0_DIR or ~/Games/Astro's Playroom.
set -euo pipefail
level="${1:?usage: $0 <level> [nps5 run options...]}"; shift
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=nps5-env.sh
. "$here/scripts/nps5-env.sh"
app0="${NPS5_APP0_DIR:-}"
[ -n "$app0" ] || app0="$HOME/Games/Astro's Playroom"
src="$app0/data/prein/levels/$level"
[ -f "$src/level.lvx" ] && [ -f "$src/settings.json" ] || { echo "no level '$level' under $app0/data/prein/levels" >&2; exit 2; }
ovl="$NPS5_SCRATCH/overlays/PPSA01325/start-$level"
rm -rf "$ovl"; mkdir -p "$ovl/data/prein/levels/cpuplaza_mini_04"
cp "$src/level.lvx" "$src/settings.json" "$ovl/data/prein/levels/cpuplaza_mini_04/"
exec python3 "$here/scripts/nps5" run PPSA01325 --scene start --env "NPS5_OVERLAY_DIR=$ovl" "$@"
