#!/usr/bin/env python3
"""Build-time step of `nps5 build`: for a title whose profile says Unity (PS5 player), read the shaders out of the player's own
game files (the package in place through nps5-pkgfsd, or the folder) and write the title's code store into the local cache
root (<scratch>/cache/<id>/<id>.codestore). Game-derived data: never into a repository. Idempotent (a current store is kept),
a few seconds, never fails the build. Off: `env NPS5_UNITY_CODESTORE=0` in the profile, or the same word in the environment."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def title_of(app0):
    """-> (title id, content version) from sce_sys/param.json of the game folder, or (None, None)."""
    try:
        with open(os.path.join(app0, "sce_sys", "param.json")) as f:
            j = json.load(f)
        return j.get("titleId") or j.get("title_id"), j.get("contentVersion") or ""
    except (OSError, ValueError, AttributeError):
        return None, None


def is_unity(p):
    """Opt-in: a Unity (PS5 player) title whose `cache` row says code=unity (any other Unity title is left alone)."""
    return (p.one("engine", "") or "").startswith("Unity (PS5") and "code=unity" in (p.one("cache", "") or "").split()


def switched_off(p, environ):
    if environ.get("NPS5_UNITY_CODESTORE") == "0":
        return True
    return any(c and c[0] == "NPS5_UNITY_CODESTORE=0" for c in p.get("env"))


def master_path(environ, tid):
    return os.path.join(environ["NPS5_SCRATCH"], "cache", tid, tid + ".codestore")


def step(app0, pkg, helper, pkg_cache, environ, log=print):
    """-> 'kept' | 'built' | 'off' | None (not a Unity title / no profile / unreadable: a note is logged, the build goes on)."""
    import run as runmod
    from unitycode import ensure, sources
    tid, content_ver = title_of(app0)
    if not tid:
        return None
    g = runmod._game()
    try:
        p = g.Profile(*g.find_profile(tid, environ))
    except g.Err:
        return None
    if not is_unity(p):
        return None
    if switched_off(p, environ):
        log("nps5 build: Unity code store off (NPS5_UNITY_CODESTORE=0)")
        return "off"
    app_ver = next((w[8:] for w in (p.one("cache", "") or "").split() if w.startswith("app_ver=")), "") or content_ver or ""
    ps = runmod._pkgsource()
    try:
        res = ensure.ensure(master_path(environ, tid), tid, app_ver,
                            lambda: sources.open_game(ps, pkg, helper, pkg_cache, app0), log=lambda m: log("nps5 build: " + m))
    except (OSError, ValueError) as e:
        log("nps5 build: Unity code store of %s not written (%s); `nps5 cache prepare` / the first start try again" % (tid, e))
        return None
    if res == "kept":
        log("nps5 build: Unity code store of %s is current" % tid)
    return res
