#!/usr/bin/env python3
"""nps5 health: one title-agnostic shader / pipeline cache HEALTH line for a finished run. Python 3, standard library only.

  nps5 health <run dir>... [--title ID] [--kind play|prepare] [--json] [--record] [--strict] [--quiet] [--history-dir D] [--trend-n N]
  nps5 health --last <title id> [--n N] ...            the N (default 1) newest runs of a title under the runs root
  nps5 health --arm-gate ARM [--cap-mb N]              pre-run gate on a cache dir's recorded history
  nps5 health --shared-check --arm ARM --base FILE [--cur FILE] [--env K=V]...   pollution guard for shared cache dirs

Reads <run dir>/run.out, run.err, run.json, run.summary.txt, flightrec/ and the frame dumps, and prints ONE line per run
  HEALTH <OK|WARN|FAIL> cap=.. replay=..s/..built notpub=.. rtbuilt=.. skipped=.. live=.. crash=.. frozen=.. fp=.. arm_mutated=..
plus indented reason lines (FAIL / WARN / info). `nps5 run` and `nps5 cache prepare` print it at their end (NPS5_HEALTH=0 turns it off;
NPS5_HEALTH_RECORD=0 keeps the history untouched) and `shadergate.py` consumes it for run dirs (NPS5_HEALTH_GATE=0 turns that off).
Exit 0 (OK / WARN), 1 any FAIL (--strict: or WARN), 2 usage. The line is advice for a person, never a reason to stop a run.

What counts (thresholds are constants of this file, the per-title numbers come from games/<id>/game.tsv and the run's own env):
  cap        the Vulkan driver-cache cap: KYTY_DRIVER_CACHE_MAX_MB of the run, else `cache cap_mb=` of the profile, else 1024 MB.
             FAIL when Kyty refuses to save ("bytes exceed the cap": new pipelines are rebuilt every boot), WARN above 7/8 of the cap
             or when the cache is invalidated at load (cold boot) or is over the replay limit (`cache limit_mb=` / Kyty's own line)
  replay     boot replay time of the pipeline journal: WARN > 20 s, FAIL > 30 s (play runs; a prepare builds the list, so it is info)
  trend      WARN when the replay is > 1.5x the median of the arm's last N runs and >= 5 s slower (needs --record history)
  notpub     journal records not published at replay (dead records): WARN > 0
  rtbuilt / skipped   pipelines built at runtime and draws skipped meanwhile: WARN at >= 40 skipped draws
  live       live shader / pipeline compiles of a play run (run.summary.txt or the kk-archive stats): WARN > 0 (the release gate FAILs)
  crash      signal / abort lines, crash flight records, the summary's `crashes` row, runner verdict CRASH/FAIL*: FAIL
  frozen     the last 4 frame dumps byte-identical over more than 10 s: FAIL (a same-second burst is not a freeze)
  fp         peak footprint vs the memory guard (NPS5_SELF_MEM_LIMIT_MB): WARN >= 90 %, FAIL >= 100 %
  arm_mutated  the run changed its cache dir (bin saved / journal appended): info; WARN or FAIL with NPS5_HEALTH_RO_MODE=warn|fail on a
             shared dir (NPS5_HEALTH_SHARED_ARMS, comma list; none by default)"""
import hashlib, importlib.util, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DEF_CAP_MB = 1024
REPLAY_WARN, REPLAY_FAIL = 20.0, 30.0
SKIP_WARN = 40
FP_WARN = 0.90
TREND_FACTOR, TREND_MIN_S = 1.5, 5.0
FROZEN_FRAMES, BURST_S = 4, 10
EXIT_SAVE_S = 90                      # a run's cache files are written up to this long after run.json's end time

RX_EXCEED = re.compile(r"Vulkan pipeline cache: (\d+) bytes exceed the (\d+) byte cap")
RX_LOADED = re.compile(r"Vulkan pipeline cache: loaded ([\d.]+) MB from (\S+)")
RX_SAVED = re.compile(r"Vulkan pipeline cache: saved (\d+) bytes")
RX_INVAL = re.compile(r"Vulkan pipeline cache: invalidating (\S+) \(([^)]*)\)")
RX_JNL = re.compile(r"Pipeline journal: (\S+) (\d+) pipelines loaded")
RX_REPLAY = re.compile(r"Pipeline journal: replay done after ([\d.]+) s: (\d+) built \(([\d.]+) ms.*?(\d+) with modules not published, (\d+) failed, (\d+) beyond the driver cache limit.*?driver cache (\d+) bytes")
RX_REPLAY_LIM = re.compile(r"Pipeline replay: the driver cache holds (\d+) bytes, over the replay limit of (\d+) bytes")
RX_SKIP = re.compile(r"Pipeline skip: (\d+) draws skipped so far; (\d+) pipelines queued \((\d+) ms building\), (\d+) published")
RX_EXITJ = re.compile(r"Pipeline journal: (\d+) recorded this run; .*?(\d+) of (\d+) pipelines created were not in the journal at start-up")
RX_ARCH = re.compile(r"\[kk-archive\] stats \(([a-z]+)\): libraries (\d+) \(\d+ slow, \d+ ms\), pipelines archive-hit \d+ \(\d+ ms\) compiled (\d+)")
RX_FATAL = re.compile(r"FATAL: Signal (\d+)")
RX_COMP_SUM = re.compile(r"^compiles\s+(\d+) live")
RX_CRASH_SUM = re.compile(r"^crashes\s+(.*)$")
BAD_VERDICT = re.compile(r"^(FAIL|EARLY_|CRASH|STALL|ABORT|HANG|BLACK|ERROR|DUMP_MODIFIED|LOADED_MISMATCH)")
TS_FMT = "%Y-%m-%dT%H:%M:%S"
HIST_COLS = ["tag", "start", "verdict", "cap_bytes", "cache_bytes", "cap_refused", "replay_s", "replay_built", "notpub", "skipped", "rtbuilt", "crash", "frozen"]


def _mb(n):
    return "%.0fM" % (n / 1048576.0)


def _lines(path):
    try:
        with open(path, "rb") as f:
            for raw in f:
                yield raw.decode("utf-8", "replace").rstrip("\r\n")
    except OSError:
        return


def _read_json(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _env(environ, *names, default=""):
    for n in names:
        if environ.get(n):
            return environ[n]
    return default


# ---------------------------------------------------------------- title rules (games/<id>/game.tsv)
def title_rules(tid, environ=None):
    """{'cap_mb': int, 'limit_mb': int|None} for a title from its profile's `cache` row (cap_mb= / limit_mb=); defaults when the
    profile is unknown or unreadable. Never raises: a health check must work on a run of a title without a profile."""
    out = {"cap_mb": DEF_CAP_MB, "limit_mb": None}
    if not tid:
        return out
    try:
        spec = importlib.util.spec_from_file_location("nps5_game_health", os.path.join(REPO, "games", "game.py"))
        g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
        d, prov = g.find_profile(tid, environ if environ is not None else os.environ)
        p = g.Profile(d, prov)
        for cols in p.get("cache"):
            for w in " ".join(cols).split():
                k, _, v = w.partition("=")
                if k == "cap_mb" and v.isdigit():
                    out["cap_mb"] = max(DEF_CAP_MB, int(v))
                elif k == "limit_mb" and v.isdigit():
                    out["limit_mb"] = int(v)
    except Exception:
        pass
    return out


def shared_arms(environ=None):
    e = os.environ if environ is None else environ
    return [x for x in _env(e, "NPS5_HEALTH_SHARED_ARMS").split(",") if x]


def ro_mode(environ=None):
    e = os.environ if environ is None else environ
    m = _env(e, "NPS5_HEALTH_RO_MODE", default="off")
    return m if m in ("off", "warn", "fail") else "off"


# ---------------------------------------------------------------- frames
def _frames(run, env):
    """frame dump files that belong to the run: <run>/frames and the dump dirs its env names (KYTY_DUMP_DIR, KYTY_KO_CTL)."""
    dirs = [os.path.join(run, "frames")]
    for k in ("KYTY_DUMP_DIR", "KYTY_KO_CTL"):
        v = env.get(k)
        if v:
            dirs.append(v)
    out, seen = [], set()
    for d in dirs:
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if n.lower().endswith((".bmp", ".png")) and n.startswith(("frame_", "f_", "dump")):
                p = os.path.join(d, n)
                if p not in seen and os.path.isfile(p):
                    seen.add(p)
                    out.append(p)
    out.sort(key=lambda p: (os.path.getmtime(p), p))
    return out


def _hash(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:8]


def frozen_state(frames):
    """-> ('n/a'|'no'|'burst'|'FROZEN', hash). The last FROZEN_FRAMES dumps byte-identical: FROZEN, or 'burst' when they were all written
    within BURST_S seconds (a diagnostic burst, not evidence of a freeze)."""
    if len(frames) < FROZEN_FRAMES:
        return "n/a", None
    last = frames[-FROZEN_FRAMES:]
    try:
        hs = [_hash(p) for p in last]
        span = os.path.getmtime(last[-1]) - os.path.getmtime(last[0])
    except OSError:
        return "n/a", None
    if len(set(hs)) > 1:
        return "no", None
    return ("burst" if span < BURST_S else "FROZEN"), hs[0]


# ---------------------------------------------------------------- the analysis
def is_prepare(run, js):
    env = js.get("env")
    env = env if isinstance(env, dict) else {}
    return env.get("KYTY_PIPELINE_LIST_PREPARE") == "1" or os.path.basename(os.path.normpath(run)).startswith("cache-prepare")


def parse_log(lines):
    """One pass over run.out lines -> dict of the facts. Pure; truncated or foreign lines simply do not match."""
    f = dict(exceed=[], loaded=None, saved=[], inval=[], replay_lim=None, replay=None, notpub={}, skip=None, exitj=None, arch=None,
             jnl_dir=None, signals=[])
    for line in lines:
        c = line[:1]
        if c == "V" and line.startswith("Vulkan pipeline cache:"):
            m = RX_EXCEED.match(line)
            if m:
                f["exceed"].append((int(m.group(1)), int(m.group(2)))); continue
            m = RX_LOADED.match(line)
            if m:
                f["loaded"] = int(float(m.group(1)) * 1e6); continue
            m = RX_SAVED.match(line)
            if m:
                f["saved"].append(int(m.group(1))); continue
            m = RX_INVAL.match(line)
            if m:
                f["inval"].append(m.group(2))
        elif c == "P" and line.startswith("Pipeline "):
            if line.startswith("Pipeline journal:"):
                m = RX_REPLAY.match(line)
                if m:
                    cur = dict(s=float(m.group(1)), built=int(m.group(2)), ms=float(m.group(3)), notpub=int(m.group(4)),
                               failed=int(m.group(5)), beyond=int(m.group(6)), size=int(m.group(7)))
                    if f["replay"] is None:      # the boot replay is the first one
                        f["replay"] = cur
                    continue
                m = RX_JNL.match(line)
                if m:
                    if f["jnl_dir"] is None:
                        f["jnl_dir"] = os.path.dirname(m.group(1))
                    continue
                m = RX_EXITJ.match(line)
                if m:
                    f["exitj"] = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            elif line.startswith("Pipeline replay: not published:"):
                key = "no module" if "no module with this identity" in line else ("bindings mismatch" if "the module has bindings" in line else "other")
                f["notpub"][key] = f["notpub"].get(key, 0) + 1
            elif line.startswith("Pipeline replay: the driver cache holds"):
                m = RX_REPLAY_LIM.match(line)
                if m:
                    f["replay_lim"] = (int(m.group(1)), int(m.group(2)))
            elif line.startswith("Pipeline skip:"):
                m = RX_SKIP.match(line)
                if m:
                    f["skip"] = tuple(int(x) for x in m.groups())   # cumulative counters: the last line wins
        elif c == "[" and line.startswith("[kk-archive] stats"):
            m = RX_ARCH.match(line)
            if m:
                f["arch"] = int(m.group(3))
    return f


def analyze(run, title=None, kind=None, environ=None, rules=None):
    """-> result dict for one run dir (keys: run tag title kind fails warns infos cap replay notpub skipped rtbuilt live crash frozen fp mutated ...)."""
    environ = os.environ if environ is None else environ
    r = {"run": run, "tag": os.path.basename(os.path.normpath(run)), "fails": [], "warns": [], "infos": []}
    js = _read_json(os.path.join(run, "run.json"))
    env = js.get("env", {}) or {}
    if not isinstance(env, dict):
        env = {}
    r["title"] = title or js.get("title")
    r["kind"] = kind or ("prepare" if is_prepare(run, js) else "play")
    prep = r["kind"] == "prepare"
    rules = rules or title_rules(r["title"], environ)
    out_p, err_p = os.path.join(run, "run.out"), os.path.join(run, "run.err")
    sum_p = os.path.join(run, "run.summary.txt")
    if not os.path.isfile(out_p):
        r["fails"].append("no run.out in %s" % run)
    f = parse_log(_lines(out_p))
    # --- driver cache cap: the run's own word, else the profile's cap, else the default
    cap_env = _int(env.get("KYTY_DRIVER_CACHE_MAX_MB"))
    cap = (cap_env if cap_env else (rules.get("cap_mb") or DEF_CAP_MB)) * 1048576   # the run's own word is what Kyty was given (the launch words already took the max)
    if f["exceed"]:
        cap = f["exceed"][-1][1]
    replay = f["replay"]
    size = max([replay["size"] if replay else 0, f["loaded"] or 0, 0] + f["saved"] + [e[0] for e in f["exceed"]])
    arm_dir = os.path.dirname(env.get("KYTY_PIPELINE_JOURNAL_PATH", "")) or f["jnl_dir"] or None
    r["cap_bytes"], r["cache_bytes"], r["cap_refused"] = cap, size, bool(f["exceed"])
    r["arm"] = os.path.basename(arm_dir) if arm_dir else None
    if f["exceed"]:
        r["cap"] = "REFUSED(%s>%s)" % (_mb(f["exceed"][-1][0]), _mb(cap))
        r["fails"].append("driver cache %s over the %s cap: Kyty stops saving, new pipelines are rebuilt every boot (raise KYTY_DRIVER_CACHE_MAX_MB, e.g. 2048)" % (_mb(f["exceed"][-1][0]), _mb(cap)))
    elif size and size > cap * 7 // 8:
        r["cap"] = "NEAR(%s/%s)" % (_mb(size), _mb(cap))
        r["warns"].append("driver cache %s is > 7/8 of the %s cap: raise KYTY_DRIVER_CACHE_MAX_MB before saves stop" % (_mb(size), _mb(cap)))
    else:
        r["cap"] = "ok(%s/%s)" % (_mb(size) if size else "?", _mb(cap))
    if f["inval"]:
        r["warns"].append("driver cache invalidated at load (%s): cold boot" % "; ".join(sorted(set(f["inval"]))))
    if f["replay_lim"]:
        r["warns"].append("driver cache %s over the replay limit %s: records after it are not built" % (_mb(f["replay_lim"][0]), _mb(f["replay_lim"][1])))
    elif rules.get("limit_mb") and size > rules["limit_mb"] * 1048576 and not f["exceed"]:
        r["warns"].append("driver cache %s is over the profile's replay limit %d M (cache limit_mb=): later records are not built" % (_mb(size), rules["limit_mb"]))
    # --- boot replay
    r["replay_s"], r["replay_built"] = (replay["s"], replay["built"]) if replay else (None, None)
    if replay:
        r["replay"] = "%.1fs/%dbuilt" % (replay["s"], replay["built"])
        if prep:
            r["infos"].append("prepare run: replay %.1f s is the list being built, not a boot cost" % replay["s"])
        elif replay["s"] > REPLAY_FAIL:
            r["fails"].append("boot replay %.1f s > %d s (%d built, %.0f ms cumulative)" % (replay["s"], REPLAY_FAIL, replay["built"], replay["ms"]))
        elif replay["s"] > REPLAY_WARN:
            r["warns"].append("boot replay %.1f s > %d s" % (replay["s"], REPLAY_WARN))
        if replay["failed"]:
            r["warns"].append("%d journal records failed to build" % replay["failed"])
        if replay["beyond"]:
            r["warns"].append("%d records beyond the driver cache limit" % replay["beyond"])
        r["notpub"] = replay["notpub"]
    else:
        r["replay"] = "n/a"
        r["notpub"] = sum(f["notpub"].values()) if f["notpub"] else None
    r["notpub_reasons"] = f["notpub"]
    if r["notpub"]:
        why = ("of the %d logged: " % sum(f["notpub"].values()) + ", ".join("%d %s" % (v, k) for k, v in sorted(f["notpub"].items()))) if f["notpub"] else "no per-record lines (KYTY_PIPELINE_REPLAY_MISSING_LOG=N logs them)"
        r["warns"].append("%d journal records not published at replay (%s): dead records, on-demand builds + skipped draws" % (r["notpub"], why))
    # --- runtime builds / skipped draws
    if f["skip"]:
        r["skipped"], r["rtbuilt"], r["rtms"] = f["skip"][0], f["skip"][1], f["skip"][2]
        if f["skip"][0] >= SKIP_WARN and not prep:
            r["warns"].append("%d draws skipped while %d pipelines built at runtime (%d ms): one-frame drops" % (f["skip"][0], f["skip"][1], f["skip"][2]))
    else:
        r["skipped"] = r["rtbuilt"] = r["rtms"] = None
    exitj = f["exitj"]
    if exitj and exitj[1]:
        r["infos"].append("%d of %d pipelines created were not in the journal at start-up" % (exitj[1], exitj[2]))
    # --- live compiles: the run summary's line and the kk-archive 'compiled N' (run.err is searched only when run.out has none)
    live = None
    for line in _lines(sum_p):
        m = RX_COMP_SUM.match(line)
        if m:
            live = int(m.group(1))
    arch = f["arch"]
    if live is None and arch is None:
        for line in _lines(err_p):
            m = RX_ARCH.search(line)
            if m:
                arch = int(m.group(3))
    vals = [x for x in (live, arch) if x is not None]
    r["live"] = max(vals) if vals else None
    if r["live"] and not prep:
        r["warns"].append("%d live shader/pipeline compile(s) in the run" % r["live"])
    elif r["live"]:
        r["infos"].append("prepare run: %d compile(s) is the cache being built" % r["live"])
    # --- crash / abort
    crash = []
    for line in _lines(sum_p):
        m = RX_CRASH_SUM.match(line)
        if m and not m.group(1).strip().startswith("none"):
            m2 = re.search(r"Signal (\d+)", m.group(1))
            crash.append("SIG%s" % m2.group(1) if m2 else "crash")
    fr = os.path.join(run, "flightrec")
    try:
        for n in sorted(os.listdir(fr)):
            if ".abort." in n:
                crash.append("flightrec-abort")
            elif ".sigterm." not in n and ".exit." not in n and n.endswith(".flightrec") and any(k in n for k in (".crash.", ".fatal.", ".signal.")):
                crash.append("flightrec-" + n.split(".")[-2])
    except OSError:
        pass
    if not crash:
        for line in _lines(err_p):
            m = RX_FATAL.search(line)
            if m:
                crash.append("SIG" + m.group(1))
                break
    crash = sorted(set(crash))
    r["crash"] = ",".join(crash) if crash else "none"
    if crash:
        r["fails"].append("crash/abort: %s" % r["crash"])
    # --- verdict of the runner
    v = js.get("verdict")
    if v is None:
        for line in _lines(sum_p):
            if line.startswith("verdict"):
                v = line.split()[1] if len(line.split()) > 1 else None
                break
    v = str(v) if v not in (None, "") else None
    r["verdict"] = v or "?"
    if v and BAD_VERDICT.match(v):
        r["fails"].append("runner verdict %s (rc %s)" % (v, js.get("rc")))
    elif js.get("rc") not in (None, 0, 124) and not v:
        r["fails"].append("rc %s" % js.get("rc"))
    # --- frozen
    frames = _frames(run, env)
    r["frames"] = len(frames)
    r["frozen"], fh = frozen_state(frames) if not prep else ("n/a", None)
    if r["frozen"] == "FROZEN":
        r["fails"].append("frozen: the last %d frame dumps are byte-identical (%s; %s)" % (FROZEN_FRAMES, fh, os.path.dirname(frames[-1])))
    # --- arm mutated
    mutated(r, js, arm_dir, f, exitj, out_p, environ)
    # --- footprint vs the memory guard
    t = js.get("timings") if isinstance(js.get("timings"), dict) else {}
    fp = t.get("peak_footprint_mib")
    lim = _int(env.get("NPS5_SELF_MEM_LIMIT_MB")) or _int(environ.get("NPS5_SELF_MEM_LIMIT_MB"))
    lim = lim if lim and lim > 0 else None
    r["fp"] = "%s/%s" % (fp if fp is not None else "?", lim if lim else "?")
    if isinstance(fp, (int, float)) and lim:
        if fp >= lim:
            r["fails"].append("peak footprint %d MiB >= guard %d MiB" % (fp, lim))
        elif fp >= lim * FP_WARN:
            r["warns"].append("peak footprint %d MiB is %.0f %% of the %d MiB guard" % (fp, 100.0 * fp / lim, lim))
    r["start"] = t.get("start") or ""
    return r


def mutated(r, js, arm_dir, f, exitj, out_p, environ):
    """Did the run write its cache dir? Log evidence first (valid after the fact), then file mtimes inside the run window."""
    r["mutated"], r["mutated_files"] = "?", []
    logm = []
    if f["saved"]:
        logm.append("bin saved x%d (%dK)" % (len(f["saved"]), f["saved"][-1] // 1024))
    if exitj and exitj[0]:
        logm.append("journal +%d recorded" % exitj[0])
    t = js.get("timings") if isinstance(js.get("timings"), dict) else {}
    try:
        t0 = time.mktime(time.strptime(t["start"], TS_FMT))
        t1 = time.mktime(time.strptime(t["end"], TS_FMT)) + EXIT_SAVE_S
        if arm_dir and os.path.isdir(arm_dir):
            for n in sorted(os.listdir(arm_dir)):
                p = os.path.join(arm_dir, n)
                if os.path.isfile(p) and n.endswith((".bin", ".journal", ".known")) and t0 <= os.path.getmtime(p) <= t1:
                    r["mutated_files"].append("%s:%dK" % (n.split(".", 1)[-1], os.path.getsize(p) // 1024))
            r["mutated"] = "yes" if r["mutated_files"] else "no"
    except (KeyError, ValueError, OSError, TypeError):
        pass
    if logm:
        r["mutated"], r["mutated_files"] = "yes", logm + r["mutated_files"]
    elif os.path.isfile(out_p) and r["mutated"] == "?":
        r["mutated"] = "no"
    if r["mutated"] == "yes":
        msg = "arm mutated by this run: %s" % ", ".join(r["mutated_files"])
        mode = ro_mode(environ)
        if mode == "fail" and r["arm"] in shared_arms(environ):
            r["fails"].append(msg + " (arm is read-only in play)")
        elif mode == "warn" and r["arm"] in shared_arms(environ):
            r["warns"].append(msg + " (arm is read-only in play)")
        else:
            r["infos"].append(msg)


def verdict_of(r):
    return "FAIL" if r["fails"] else ("WARN" if r["warns"] else "OK")


def line_of(r):
    def n(x):
        return "?" if x is None else str(x)
    rt = "?" if r["rtbuilt"] is None else "%d(%dms)" % (r["rtbuilt"], r["rtms"])
    return "HEALTH %s cap=%s replay=%s notpub=%s rtbuilt=%s skipped=%s live=%s crash=%s frozen=%s fp=%s arm_mutated=%s" % (
        verdict_of(r), r["cap"], r["replay"], n(r["notpub"]), rt, n(r["skipped"]), n(r["live"]), r["crash"], r["frozen"], r["fp"], r["mutated"])


def lines_of(r, quiet=False):
    out = [line_of(r)]
    if not quiet:
        for k, lab in (("fails", "FAIL"), ("warns", "WARN"), ("infos", "info")):
            out += ["    %s %s" % (lab, m) for m in r[k]]
    return out


# ---------------------------------------------------------------- history / trend
def hist_dir(arg=None, environ=None):
    e = os.environ if environ is None else environ
    if arg:
        return arg
    if e.get("NPS5_HEALTH_DIR"):
        return e["NPS5_HEALTH_DIR"]
    return os.path.join(e.get("NPS5_SCRATCH") or os.path.join(REPO, "scratch"), "health")


def hist_path(arm, hd):
    return os.path.join(hd, re.sub(r"[^A-Za-z0-9_.-]", "_", arm) + ".tsv")


def hist_read(arm, hd):
    rows = []
    try:
        with open(hist_path(arm, hd)) as f:
            for ln in f:
                p = ln.rstrip("\n").split("\t")
                if p and p[0] != "tag" and len(p) >= len(HIST_COLS):
                    rows.append(dict(zip(HIST_COLS, p)))
    except OSError:
        pass
    return rows


def hist_record(r, hd):
    """Append the run once per tag to its arm's history; returns True when a row was written."""
    if not r.get("arm"):
        return False
    if any(x["tag"] == r["tag"] for x in hist_read(r["arm"], hd)):
        return False
    os.makedirs(hd, exist_ok=True)
    p = hist_path(r["arm"], hd)
    new = not os.path.exists(p)

    def e(x):
        return "" if x is None else x
    with open(p, "a") as f:
        if new:
            f.write("\t".join(HIST_COLS) + "\n")
        vals = [r["tag"], r["start"], verdict_of(r), r["cap_bytes"], r["cache_bytes"], int(r["cap_refused"]), e(r["replay_s"]), e(r["replay_built"]),
                e(r["notpub"]), e(r["skipped"]), e(r["rtbuilt"]), r["crash"], r["frozen"]]
        f.write("\t".join(str(v) for v in vals) + "\n")
    return True


def trend(r, hd, n=5):
    """WARN when this replay is > TREND_FACTOR x the median of the arm's last n earlier replays (and >= TREND_MIN_S slower)."""
    if not r.get("arm") or r["replay_s"] is None or r.get("kind") == "prepare":
        return
    prev = []
    for x in hist_read(r["arm"], hd):
        try:
            if x["replay_s"] and x["tag"] != r["tag"] and x["start"] < r["start"]:
                prev.append(float(x["replay_s"]))
        except ValueError:
            continue
    prev = prev[-n:]
    if len(prev) < 3:
        return
    med = sorted(prev)[len(prev) // 2]
    r["trend_median"] = med
    if r["replay_s"] > TREND_FACTOR * med and r["replay_s"] - med >= TREND_MIN_S:
        if any("boot replay" in w for w in r["fails"] + r["warns"]):
            r["infos"].append("trend: replay %.1f s vs %.1f s median of the last %d runs" % (r["replay_s"], med, len(prev)))
        else:
            r["warns"].append("boot replay %.1f s vs %.1f s median of the arm's last %d runs: the arm is getting slower" % (r["replay_s"], med, len(prev)))


# ---------------------------------------------------------------- gates
def arm_gate(arm, cap_mb, hd, environ=None, out=print):
    """Pre-run gate on an arm's recorded history. -> exit code (0 pass / warn, 1 fail)."""
    environ = os.environ if environ is None else environ
    arm = os.path.basename(os.path.normpath(arm))
    rows = hist_read(arm, hd)
    ok = environ.get("HEALTH_OK")
    if not rows:
        out("PASS  arm-health     arm %s: no health history yet (nps5 health --record <run>...)" % arm)
        return 0
    last = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    bad = []
    planned = cap_mb * 1048576 if cap_mb else None
    try:
        last_cap, last_bytes = int(last["cap_bytes"]), int(last["cache_bytes"])
    except ValueError:
        last_cap = last_bytes = 0
    if last["cap_refused"] == "1" and not (planned and planned > last_cap):
        bad.append("last run %s: driver cache %s over its %s cap (saves refused)" % (last["tag"], _mb(last_bytes), _mb(last_cap)))
    elif last["cap_refused"] == "1":
        out("INFO  arm-health     arm %s: last run %s hit the cap; this run's cap %s is larger (heal run)" % (arm, last["tag"], _mb(planned)))
    try:
        rs = float(last["replay_s"]) if last["replay_s"] else None
    except ValueError:
        rs = None
    if rs is not None and rs > REPLAY_FAIL:
        if prev is not None and prev["cap_refused"] == "1" and last["cap_refused"] != "1":
            out("WARN  arm-health     arm %s: last run %s replay %.1f s but it was the cap heal run (the next replay should be fast)" % (arm, last["tag"], rs))
        else:
            bad.append("last run %s: boot replay %.1f s > %d s" % (last["tag"], rs, REPLAY_FAIL))
    if not bad:
        out("PASS  arm-health     arm %s: last run %s %s replay %ss" % (arm, last["tag"], last["verdict"], last["replay_s"] or "n/a"))
        return 0
    for b in bad:
        out("%s  arm-health     arm %s: %s" % ("WARN" if ok else "FAIL", arm, b))
    if ok:
        out("      HEALTH_OK set (%s): continuing" % ok)
        return 0
    out("      fix the arm (cap: KYTY_DRIVER_CACHE_MAX_MB=2048; slow replay: re-prepare/restore the arm), or HEALTH_OK=<reason> for a heal run")
    return 1


# words that never matter for the cache dir (paths, logging, windows, diagnostics): ignored by the shared-dir pollution check
IGN = re.compile(r"(^NPS5_(WINDOW|RUN_|VPAD|GUEST_ARGS|HAPTICS|RUMBLE|AUDIO|USERDATA|SCRATCH)|_TAG$|FLIGHTREC|_DIR$|_PATH$|_FILE$|DUMP|_LOG$|_LOG_|STATS|TRACE|"
                 r"CENSUS|^KYTY_KO_|KOSEQ|FRAMES|HIST|^APS5_|PROFILE|_CTL$|PROBE|MEASURE|BLAME|CAPTURE|^KYTY_LOG|^NPS5_KYTY_GPU_LIB$)")


def read_words(path):
    out = {}
    try:
        with open(path) as f:
            for ln in f:
                ln = ln.strip()
                if "=" in ln and not ln.startswith("-") and not ln.startswith("#"):
                    k, v = ln.split("=", 1)
                    out[k] = v
    except OSError:
        pass
    return out


def shared_check(arm, base, cur, envs, environ=None, out=print):
    """Pollution guard: words that are not in the rig word list must not target a shared cache dir. -> 0 ok, 4 WARN, 5 FAIL."""
    environ = os.environ if environ is None else environ
    if os.path.basename(os.path.normpath(arm)) not in shared_arms(environ) or environ.get("NPS5_HEALTH_ALLOW_SHARED") == "1":
        return 0
    b = read_words(base)
    c = dict(read_words(cur)) if cur else {}
    for e in envs:
        if "=" in e:
            k, v = e.split("=", 1)
            c[k] = v
    rc = 0
    mode = ro_mode(environ)
    if mode != "off":
        need = [w for w in _env(environ, "NPS5_HEALTH_RO_WORDS", default="KYTY_PIPELINE_CACHE_SAVE=0").split() if "=" in w]
        have = dict(b)
        have.update(c)
        miss = [w for w in need if have.get(w.split("=", 1)[0]) != w.split("=", 1)[1]]
        if miss:
            out("%s  shared-arm     run on the SHARED arm %s lacks the read-only words: %s (the arm must not be written in play)" % ("FAIL" if mode == "fail" else "WARN", arm, " ".join(miss)))
            rc = 5 if mode == "fail" else 4
    diff = ["%s=%s" % (k, v) for k, v in sorted(c.items()) if not IGN.search(k) and b.get(k) != v]
    diff += ["%s(unset; base has %s)" % (k, v) for k, v in sorted(b.items()) if not IGN.search(k) and k not in c and cur]
    if not diff:
        return rc
    out("WARN  shared-arm     non-base words target the SHARED arm %s: %s" % (arm, " ".join(diff[:12]) + (" ..." if len(diff) > 12 else "")))
    out("      codegen/cfg variants are written into the arm's programs/journal/archive and slow every later boot: use an own copy of the arm, or NPS5_HEALTH_ALLOW_SHARED=1 if intended")
    return max(rc, 4)


# ---------------------------------------------------------------- entry points for the runner / prepare / gates
def enabled(environ):
    return (environ.get("NPS5_HEALTH", "1") or "1") != "0"


def report(run, environ=None, title=None, kind=None, record=None, out=print):
    """What `nps5 run` / `nps5 cache prepare` print at their end: the HEALTH line + reasons (+ the history row). NEVER raises, never changes
    the caller's exit code. -> the result dict, or None when disabled / unreadable."""
    environ = os.environ if environ is None else environ
    if not enabled(environ):
        return None
    try:
        r = analyze(run, title, kind, environ)
        hd = hist_dir(None, environ)
        if record is None:
            record = (environ.get("NPS5_HEALTH_RECORD", "1") or "1") != "0"
        if record:
            try:
                trend(r, hd, 5)
                hist_record(r, hd)
            except OSError:
                pass
        for ln in lines_of(r):
            out(ln)
        return r
    except Exception as e:          # a health check is advice: a parser bug must not turn a good run into an error
        try:
            out("HEALTH ?  (check failed: %s)" % (str(e) or type(e).__name__))
        except Exception:
            pass
        return None


def gate_result(run, environ=None, title=None):
    """For the release gate (shadergate.py): -> (ok, [lines]); every FAIL except "frozen" blocks; (True, []) when the dir is not an nps5 run dir (no run.json) or NPS5_HEALTH_GATE=0."""
    environ = os.environ if environ is None else environ
    if (environ.get("NPS5_HEALTH_GATE", "1") or "1") == "0" or not os.path.isfile(os.path.join(run, "run.json")):
        return True, []
    r = analyze(run, title, None, environ)
    # frame dumps of a static scene (a menu, a loading screen) repeat: "frozen" is shown but never blocks a release by itself
    blocking = [m for m in r["fails"] if not m.startswith("frozen:")]
    return not blocking, lines_of(r)


def newest_runs(tid, environ, n=1):
    root = environ.get("NPS5_RUNS_ROOT") or os.path.join(environ.get("NPS5_SCRATCH") or os.path.join(REPO, "scratch"), "runs")
    base = os.path.join(root, tid)
    rows = []
    try:
        for d in os.listdir(base):
            p = os.path.join(base, d)
            if os.path.isfile(os.path.join(p, "run.json")):
                rows.append(((_read_json(os.path.join(p, "run.json")).get("timings") or {}).get("start") or "", p))
    except OSError:
        return []
    rows.sort()
    return [p for _, p in rows[-n:]]


def parse_args(argv):
    o = dict(runs=[], title=None, kind=None, json=False, record=False, strict=False, quiet=False, hd=None, tn=5, gate=None, cap_mb=0,
             shared=False, arm=None, base=None, cur=None, envs=[], last=None, n=1)
    i = 0
    need = {"--title": "title", "--kind": "kind", "--history-dir": "hd", "--arm-gate": "gate", "--arm": "arm", "--base": "base", "--cur": "cur", "--last": "last"}
    flags = {"--json": "json", "--record": "record", "--strict": "strict", "--quiet": "quiet", "--shared-check": "shared"}
    while i < len(argv):
        a = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if a in flags:
            o[flags[a]] = True
        elif a in need or a in ("--trend-n", "--cap-mb", "--n", "--env"):
            if nxt is None:
                raise ValueError("%s needs a value" % a)
            i += 1
            if a in need:
                o[need[a]] = nxt
            elif a == "--env":
                o["envs"].append(nxt)
            else:
                if not nxt.isdigit():
                    raise ValueError("%s needs a number, got %r" % (a, nxt))
                o[{"--trend-n": "tn", "--cap-mb": "cap_mb", "--n": "n"}[a]] = int(nxt)
        elif a.startswith("--"):
            raise ValueError("unknown option %s" % a)
        else:
            o["runs"].append(a)
        i += 1
    if o["kind"] not in (None, "play", "prepare"):
        raise ValueError("--kind is play or prepare")
    return o


def main(argv, environ=None):
    environ = dict(os.environ if environ is None else environ)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    try:
        o = parse_args(argv)
    except ValueError as e:
        print("nps5 health: %s" % e, file=sys.stderr)
        return 2
    hd = hist_dir(o["hd"], environ)
    if o["gate"] is not None:
        return arm_gate(o["gate"], o["cap_mb"], hd, environ)
    if o["shared"]:
        return shared_check(o["arm"] or "", o["base"] or "", o["cur"], o["envs"], environ)
    runs = list(o["runs"])
    if o["last"]:
        runs += newest_runs(o["last"], environ, o["n"])
        o["title"] = o["title"] or o["last"]
    missing = [x for x in runs if not os.path.isdir(x)]
    for m in missing:
        print("nps5 health: not a directory: %s" % m, file=sys.stderr)
    runs = [x for x in runs if os.path.isdir(x)]
    if not runs:
        print("nps5 health: no run dir given" if not missing else "nps5 health: no usable run dir", file=sys.stderr)
        return 2
    runs.sort(key=lambda p: ((_read_json(os.path.join(p, "run.json")).get("timings") or {}).get("start") or "", p))
    res, rc = [], 0
    for run in runs:
        r = analyze(run, o["title"], o["kind"], environ)
        trend(r, hd, o["tn"])
        if o["record"]:
            hist_record(r, hd)
        res.append(r)
        v = verdict_of(r)
        if v == "FAIL" or (o["strict"] and v == "WARN"):
            rc = 1
        if not o["json"]:
            for k, ln in enumerate(lines_of(r, o["quiet"])):
                print(("%s  " % r["tag"] if len(runs) > 1 and k == 0 else "") + ln)
    if o["json"]:
        print(json.dumps([dict(x, health=verdict_of(x), line=line_of(x)) for x in res], indent=1, default=str))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
