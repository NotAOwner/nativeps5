#!/usr/bin/env bash
# Start ASTRO's PLAYROOM (PPSA01325) directly in a level, with no input and no save.
#   scripts/playroom-start-level.sh <level> [nps5 run options...]      e.g.  ps_labo_00   (PlayStation Labo)
# Unlike the `level:*` scene (-lvl with -room pri, needs a save past the opening), this needs no save: the start level is
# swapped instead. The hub's two level files (data/prein/levels/cpuplaza_mini_04/{level.lvx,settings.json}) are
# mounted over with the chosen level's through NPS5_OVERLAY_DIR (read-only overlay, the game is not written); they are
# read from the game as `nps5 run` finds it (titles GAME: the dump's folder or its .pkg; NPS5_APP0_DIR wins), see
# scripts/nps5lib/levelstart.py. The chosen level then loads where the hub would; the real hub is not reachable in that
# run. Level names: data/prein/levels/ (product_levels.xml lists them); letters, digits and _ only.
set -euo pipefail
level="${1:?usage: $0 <level> [nps5 run options...]}"; shift
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=nps5-env.sh
. "$here/scripts/nps5-env.sh"
ovl="$(PYTHONPATH="$here/scripts" python3 -c '
import os, sys
from nps5lib import levelstart
level, root, repo = sys.argv[1:4]
try:
    files = levelstart.read_level(level, os.environ, repo)
    print(levelstart.make_overlay(level, root, files))
except levelstart.Err as e:
    sys.exit("playroom-start-level: %s" % e)
' "$level" "$NPS5_SCRATCH/overlays/PPSA01325" "$here")"
exec python3 "$here/scripts/nps5" run PPSA01325 --scene start --env "NPS5_OVERLAY_DIR=$ovl" "$@"
