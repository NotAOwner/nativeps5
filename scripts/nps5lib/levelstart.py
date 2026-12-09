"""scripts/playroom-start-level.sh: the overlay that makes ASTRO's PLAYROOM (PPSA01325) start in another level.

The title loads the hub's two level files (data/prein/levels/cpuplaza_mini_04/{level.lvx,settings.json}) at its start;
the overlay (NPS5_OVERLAY_DIR, read-only, the game folder is not written) holds the chosen level's two files under the
hub's names. The files are read from the player's game as `nps5 run` finds it (pkgsource.detect): the dump's folder, or
the package itself through the nps5-pkgfsd helper.
"""
import os, re, shutil

TITLE = "PPSA01325"
HUB = "cpuplaza_mini_04"
FILES = ("level.lvx", "settings.json")
LEVEL_NAME = re.compile(r"[A-Za-z0-9_]+\Z")


class Err(Exception):
    pass


def check_level(level):
    """A level folder name: letters, digits and _ only (the overlay path removed and rebuilt is made from it)."""
    if not LEVEL_NAME.match(level or ""):
        raise Err("level name %r: letters, digits and _ only (a folder of data/prein/levels)" % level)
    return level


def _game(environ, repo):
    from nps5lib import pkgsource, run as runmod
    path = os.path.join(environ.get("NPS5_PUBLIC_DIR", repo), "titles", TITLE + ".env")
    try:
        titles = runmod.parse_titles_env(path, environ)
    except runmod.Refuse as e:
        raise Err(str(e))
    if environ.get("NPS5_APP0_DIR"):
        titles["GAME"] = environ["NPS5_APP0_DIR"]
    if not (titles.get("GAME") or titles.get("APP0")):
        # the same place `nps5 run` reads the game from: no guessed default folder
        raise Err("no game: set GAME in %s to the dump folder or the .pkg (as for nps5 run)" % path)
    return pkgsource, titles, pkgsource.detect(titles, environ, environ.get("NPS5_SCRATCH", ""))


def read_level(level, environ, repo, game=None, client=None):
    """-> {file name: bytes} of the level's two files, from the dump's folder or from the package."""
    check_level(level)
    rel = ["data/prein/levels/%s/%s" % (level, n) for n in FILES]
    from nps5lib import pkgsource
    titles = {}
    if game is None:
        pkgsource, titles, game = _game(environ, repo)
    if game["kind"] == "folder":
        out = {}
        for n, r in zip(FILES, rel):
            path = os.path.join(game["app0"], r)
            if not os.path.isfile(path):
                raise Err("no level %r: %s is missing (level names: data/prein/levels/)" % (level, path))
            with open(path, "rb") as f:
                out[n] = f.read()
        return out
    if client is None:
        if not game.get("pkg"):
            raise Err("the game folder %s is a package stub tree whose package is unknown: set GAME to the .pkg" % game["app0"])
        helper = pkgsource.find_helper(dict(environ, NPS5_PKGFSD=titles.get("PKGFSD") or environ.get("NPS5_PKGFSD", "")))
        if not helper:
            raise Err("reading the level from %s needs the nps5-pkgfsd helper (set PKGFSD or NPS5_PKGFSD)" % game["pkg"])
        client, own = pkgsource.PkgClient(helper, game["pkg"]), True
    else:
        own = False
    try:
        out = {}
        for n, r in zip(FILES, rel):
            try:
                fid, size = client.open(r)
            except OSError:
                raise Err("no level %r in the package: %s is missing (level names: data/prein/levels/)" % (level, r))
            out[n] = client.read(fid, 0, size)
        return out
    finally:
        if own:
            client.close()


def make_overlay(level, overlay_root, files):
    """Writes <overlay_root>/start-<level>/data/prein/levels/<hub>/{files} (the folder is made again) -> its path."""
    check_level(level)
    ovl = os.path.join(overlay_root, "start-" + level)
    if os.path.isdir(ovl):
        shutil.rmtree(ovl)
    dest = os.path.join(ovl, "data", "prein", "levels", HUB)
    os.makedirs(dest)
    for n, data in files.items():
        with open(os.path.join(dest, n), "wb") as f:
            f.write(data)
    return ovl
