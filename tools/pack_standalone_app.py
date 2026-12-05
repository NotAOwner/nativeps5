#!/usr/bin/env python3
"""Build a title with `nps5 build` and make its .app run with Kyty and the title's composed environment.

`nps5 build` makes an AnyPS5-only .app: no Kyty library, none of the profile, preset or title environment that
`nps5 run` composes. This tool composes that environment (scripts/nps5lib/run.py), checks it, and hands both to
`nps5 build` (NPS5_BUILD_KYTY_LIB, NPS5_LAUNCH_ENV_FILE: ps5recomp pkg/pack), which bundles the library and writes
launch.env. Afterwards it adds the title's small support files to Contents/Resources, seeds the prepared
shader caches into the support folder, and signs the bundle last, so `codesign --verify --strict` passes.

What it does not do, on purpose:
  - the trophy viewer (tools/trophies) is built and bundled when the title runs with NPS5_TROPHIES=1
  - the game dump is never copied, moved or cloned into the .app: the .app points at it (PS4_APP_DIR, read-only);
  - nothing is deleted from the support folder or the build folder;
  - user data and saves stay where `nps5 run` and `nps5 build` put them (${SUPPORT}/userdata, ${SUPPORT}/savedata).

It fails when a value of the composed environment is still an absolute path of this machine after the rewrite
(only the dump and the user data folders may be), and names the variable.

Usage:
  python3 tools/pack_standalone_app.py <DUMP_DIR> [-j 4]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NPS5_BIN = os.path.join(REPO, "scripts", "nps5")
NPS5_ENV_SH = os.path.join(REPO, "scripts", "nps5-env.sh")
sys.path.insert(0, os.path.join(REPO, "scripts", "nps5lib"))

# Test sessions and diagnostics of `nps5 run`: not part of a double-clickable .app.
SKIP_KEYS = {
    "NPS5_AUDIO_NULL", "NPS5_RUN_TAG", "NPS5_RUN_CLASS", "NPS5_TITLE_RUN", "NPS5_PERF", "NPS5_KYTY_STATS",
    "KYTY_CP_PASS_STATS", "KYTY_CP_GAP_STATS", "KK_COMPILE_STATS", "KYTY_DUMP_FRAMES", "KYTY_DUMP_FRAMES_EVERY",
    "KYTY_DUMP_DIR", "NPS5_VPAD_SCRIPT", "KYTY_VPAD_RECORD", "KYTY_SCENE_KEYS_SCRIPT",
    # game data derived from the dump (a patched copy of level files): not put into a bundle
    "NPS5_OVERLAY_DIR",
}

# Machine-specific, or written by `nps5 build` itself with paths inside the bundle.
BUILD_WRITES = {
    "HOME", "TMPDIR", "DYLD_LIBRARY_PATH", "VK_DRIVER_FILES", "VK_ICD_FILENAMES", "SDL_VULKAN_LIBRARY", "NPS5_GPU",
    "NPS5_KYTY_GPU_LIB", "NPS5_RUNS_DIR", "PS4RECOMP_CACHE_DIR", "PS4RECOMP_DATA_DIR", "NPS5_USERDATA_DIR",
    "NPS5_SAVEDATA_DIR", "ANYPS5_SHADER_CACHE_DIR", "NPS5_GPU_CACHE_DIR", "NPS5_TIER1_CACHE", "NPS5_TITLE_ID",
    "NPS5_TITLE", "NPS5_MKDIR", "PS4_APP_DIR",
}

# Point outside the .app on purpose (the dump, read-only); everything else must be inside it or in ${SUPPORT}.
ABSOLUTE_ALLOWED = {"NPS5_APP0_DIR", "PS4_APP_DIR", "KYTY_PIPELINE_LIST_EXE"}

# /var and /private/var are not here: per-user temporary folders (/var/folders/...) live there and differ per machine.
SYSTEM_PREFIXES = ("/usr/", "/bin/", "/sbin/", "/System/", "/Library/", "/dev/")

# Prepared caches: variable -> copied into ${SUPPORT}/kyty-cache/<fingerprint>/<name> (seeded once, never overwritten).
# The folder is named by the fingerprint of the bundled Kyty library, so an update with new codegen starts from its own
# seed instead of the old one (the old folder stays; nothing is deleted).
CACHE_KEYS = (
    "KYTY_PROGRAM_CACHE_PATH", "KYTY_PIPELINE_JOURNAL_PATH", "KYTY_PIPELINE_KNOWN_PATH", "KYTY_PIPELINE_CACHE_PATH",
    "KYTY_SHADER_PRECOMPILE_PATH", "KK_PIPELINE_ARCHIVE_DIR", "KK_LIBCACHE_DIR", "KK_MSL_OVERRIDE_DIR",
)
# Small support files of the title: copied into Contents/Resources/<name>.
RESOURCE_KEYS = {"KYTY_FAST_MATH_DENY": "fast-math-deny.txt", "KYTY_PIPELINE_LIST": "pipelines.kyplst"}


def absolute_path(value: str) -> str:
    """The first element of a colon-separated value that is an absolute path outside the operating system's
    folders, "" if none (URLs are not paths)."""
    if "://" in value:
        return ""
    for part in value.split(":"):
        if part.startswith("/") and not part.startswith(SYSTEM_PREFIXES):
            return part
    return ""


def kyty_fingerprint(lib: str) -> str:
    """12 hex of the SHA-256 of the Kyty library that goes into the .app ("" when there is none): the key of the seed folder."""
    if not lib or not os.path.isfile(lib):
        return ""
    h = hashlib.sha256()
    with open(lib, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def rewrite_env(
    env: dict[str, str], fingerprint: str = ""
) -> tuple[dict[str, str], list[tuple[str, str]], list[tuple[str, str]]]:
    """The environment for launch.env, the cache files to seed [(source, name)] and the support files for
    Resources [(source, name)]. Raises SystemExit naming every variable that keeps an absolute path."""
    seed = (fingerprint + "/") if fingerprint else ""
    out: dict[str, str] = {}
    caches: list[tuple[str, str]] = []
    resources: list[tuple[str, str]] = []
    for key, value in env.items():
        if key in SKIP_KEYS or key in BUILD_WRITES or "\n" in value:
            continue
        if key in RESOURCE_KEYS and os.path.isfile(value):
            resources.append((value, RESOURCE_KEYS[key]))
            out[key] = "${CONTENTS}/Resources/" + RESOURCE_KEYS[key]
        elif key in CACHE_KEYS and value:
            name = seed + os.path.basename(value.rstrip("/"))
            caches.append((value, name))
            out[key] = "${SUPPORT}/kyty-cache/" + name
        elif key == "KYTY_FLIGHTREC_DIR":
            out[key] = "${SUPPORT}/runs/flightrec"
        else:
            out[key] = value
    left = sorted(k for k, v in out.items() if k not in ABSOLUTE_ALLOWED and absolute_path(v))
    if left:
        raise SystemExit(
            "these variables still hold an absolute path of this machine: "
            + ", ".join(f"{k}={absolute_path(out[k])}" for k in left)
            + "\nadd them to SKIP_KEYS (a test setting), or give them a ${SUPPORT} / ${CONTENTS} form"
        )
    return out, caches, resources


TROPHY_VIEWER_DIR = os.path.join(REPO, "tools", "trophies")
TROPHY_VIEWER_NAME = "NPS5Trophies"


def build_trophy_viewer() -> str:
    """Builds the SwiftUI trophy viewer (tools/trophies, release) and returns the path of its executable. The game's menu bar
    (Trophies Viewer) starts it from NPS5_TROPHY_VIEWER, so a title that runs with NPS5_TROPHIES=1 needs it inside the .app."""
    if shutil.which("swift") is None:
        raise SystemExit("NPS5_TROPHIES=1 needs the trophy viewer in the .app, and `swift` was not found (Xcode command line tools)")
    subprocess.run(["swift", "build", "-c", "release", "--quiet"], cwd=TROPHY_VIEWER_DIR, check=True)
    bin_dir = subprocess.check_output(["swift", "build", "-c", "release", "--show-bin-path"], cwd=TROPHY_VIEWER_DIR).decode().strip()
    exe = os.path.join(bin_dir, TROPHY_VIEWER_NAME)
    if not os.path.isfile(exe):
        raise SystemExit(f"{exe} was not built")
    return exe


def launch_env_text(env: dict[str, str]) -> str:
    lines = ["# composed by tools/pack_standalone_app.py"]
    lines += [f"{k}={env[k]}" for k in sorted(env)]
    # a cache folder (KK_*_DIR) must exist when the app starts: the launcher creates it
    lines += [f"NPS5_MKDIR={env[k]}" for k in sorted(env) if k in CACHE_KEYS and k.endswith("_DIR")]
    return "\n".join(lines) + "\n"


def _resolve_env() -> dict[str, str]:
    out = subprocess.check_output(["bash", "-c", '. "$1" && env -0', "_", NPS5_ENV_SH], env=dict(os.environ)).decode(
        errors="replace"
    )
    env = dict(os.environ)
    for kv in out.split("\0"):
        k, eq, v = kv.partition("=")
        if eq and k.startswith("NPS5_"):
            env[k] = v
    return env


def _compose(title_id: str, environ: dict[str, str]):
    import run as runmod

    opts = {"play": True, "dry": True, "class": "func", "patch": "dr", "env": [], "secs": None, "until": None,
            "scene": None, "arm": None, "bin": None, "gpu": None, "workdir": None, "save": None, "scenery": None,
            "tag": "app-pack"}
    return runmod.compose(title_id, opts, environ)


def _clone(src: str, dst: str) -> None:
    """Copy src to dst, APFS copy-on-write when possible; never overwrites."""
    if os.path.exists(dst):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if subprocess.run(["cp", "-c", "-R", src, dst], stderr=subprocess.DEVNULL).returncode != 0:
        if os.path.exists(dst):
            shutil.rmtree(dst, ignore_errors=True)
        subprocess.run(["cp", "-R", src, dst], check=True)


def _find_app(apps_dir: str, title_id: str) -> str:
    for entry in sorted(os.listdir(apps_dir)):
        plist = os.path.join(apps_dir, entry, "Contents", "Info.plist")
        if entry.endswith(".app") and os.path.isfile(plist):
            with open(plist, errors="replace") as f:
                if f"com.nativeps5.{title_id}" in f.read():
                    return os.path.join(apps_dir, entry)
    raise SystemExit(f"no .app for {title_id} in {apps_dir} after nps5 build")


def bundle_problems(app: str, env: dict[str, str], kyty_lib: str) -> list[str]:
    """What the .app that `nps5 build` made lacks: every composed KEY=VALUE line in Contents/Resources/launch.env and, with a Kyty
    library, that library in Contents/Frameworks and the launch lines that select it. A ps5recomp without NPS5_LAUNCH_ENV_FILE /
    NPS5_BUILD_KYTY_LIB ignores both variables and builds an AnyPS5-only .app; this names that instead of printing "Ready"."""
    path = os.path.join(app, "Contents", "Resources", "launch.env")
    if not os.path.isfile(path):
        return [f"{path} is missing"]
    with open(path, encoding="utf-8", errors="replace") as f:
        have = {l.rstrip("\r") for l in f.read().split("\n")}
    out = [f"launch.env lacks {k}={v}" for k, v in sorted(env.items()) if f"{k}={v}" not in have]
    if kyty_lib:
        name = os.path.basename(kyty_lib)
        if not os.path.isfile(os.path.join(app, "Contents", "Frameworks", name)):
            out.append(f"Contents/Frameworks/{name} is missing")
        for line in ("NPS5_GPU=kyty", "NPS5_KYTY_GPU_LIB=${CONTENTS}/Frameworks/" + name):
            if line not in have:
                out.append(f"launch.env lacks {line}")
    if out:
        out.append("is the ps5recomp `nps5 build` one that reads NPS5_LAUNCH_ENV_FILE and NPS5_BUILD_KYTY_LIB?")
    return out


def pack(dump_dir: str, jobs: int) -> str:
    environ = _resolve_env()
    param = os.path.join(dump_dir, "sce_sys", "param.json")
    if not os.path.isfile(param):
        raise SystemExit(f"{param} not found: is {dump_dir} an extracted title folder?")
    with open(param, encoding="utf-8") as f:
        title_id = json.load(f)["titleId"]

    plan = _compose(title_id, environ)
    kyty_lib = plan.env.get("NPS5_KYTY_GPU_LIB", "") if plan.gpu == "kyty" else ""
    env, caches, resources = rewrite_env(plan.env, kyty_fingerprint(kyty_lib))
    viewer = ""
    if plan.env.get("NPS5_TROPHIES") == "1" and kyty_lib:
        viewer = build_trophy_viewer()
        env["NPS5_TROPHY_VIEWER"] = "${CONTENTS}/Resources/" + TROPHY_VIEWER_NAME

    support = os.path.join(environ.get("NPS5_HOME", os.path.expanduser("~/Library/Application Support/nativeps5")), title_id)
    apps_dir = os.path.join(environ["NPS5_SCRATCH"], "apps")
    os.makedirs(apps_dir, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="nps5-pack-") as tmp:
        env_file = os.path.join(tmp, "launch.env")
        with open(env_file, "w", encoding="utf-8") as f:
            f.write(launch_env_text(env))
        build_env = dict(os.environ, NPS5_LAUNCH_ENV_FILE=env_file)
        if kyty_lib:
            build_env["NPS5_BUILD_KYTY_LIB"] = kyty_lib  # the opt-in of `nps5 build`; NPS5_KYTY_GPU_LIB (nps5-env.sh) does not switch it
        subprocess.run([NPS5_BIN, "build", dump_dir, "-o", apps_dir, "-j", str(jobs)], check=True, env=build_env)

    app = _find_app(apps_dir, title_id)
    bad = bundle_problems(app, env, kyty_lib)
    if bad:
        raise SystemExit(f"{app}: the .app does not carry the composed environment:\n  " + "\n  ".join(bad))
    res = os.path.join(app, "Contents", "Resources")
    for src, name in resources:
        shutil.copy2(src, os.path.join(res, name))
    if viewer:
        shutil.copy2(viewer, os.path.join(res, TROPHY_VIEWER_NAME))
        subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", os.path.join(res, TROPHY_VIEWER_NAME)], check=True)
    for src, name in caches:
        if not os.path.exists(src):  # not produced yet (no prepared cache, or a journal only): the app creates it
            continue
        _clone(src, os.path.join(support, "kyty-cache", name))
    for sub in ("kk-archive", "kk-libcache", "metal-shaders"):
        os.makedirs(os.path.join(support, "kyty-cache", sub), exist_ok=True)

    # The last change to the bundle is made: sign it (frameworks and executables were signed by nps5 build).
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", app], check=True)
    subprocess.run(["codesign", "--verify", "--strict", app], check=True)
    print(f"Ready: {app}")
    return app


def main() -> int:
    p = argparse.ArgumentParser(description="nps5 build, with Kyty and the title's composed environment in the .app.")
    p.add_argument("dump_dir", help="the extracted title folder (read-only; never copied into the .app)")
    p.add_argument("-j", "--jobs", type=int, default=4)
    ns = p.parse_args()
    pack(ns.dump_dir, ns.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
