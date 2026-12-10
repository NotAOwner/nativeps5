#!/usr/bin/env python3
"""shadergate: the shader-cache regression gates (v1.4.5, 2026-11-30). Reads Kyty run logs (run.out and run.err together); standard library only.

  shadergate.py prepare RUN_LOG... [--title ID] [--allow FILE] [--gpu CLASS] [--route R]   judge a cache PREPARE run
  shadergate.py game    RUN_LOG... [--title ID] [--allow FILE] [--gpu CLASS] [--route R] [--release]   judge the NEXT run of that title (zero live compiles)
  shadergate.py floors  PREPARE_DIR GAME_DIR... --title ID --gpu CLASS --route R --evidence TEXT   EMIT the custom-shader floor row (v1.4.7)
(--gpu / --route default to env NPS5_GATE_GPU / NPS5_GATE_ROUTE; the GPU class is also read from the prepare log's "GPU class g16@os27".)
RUN_LOG may be several files (run.out run.err) or a run dir (its run.out, run.err and prepare.out): they are read in the order given. Exit 0 pass, 1 fail, 2 usage / bad allowlist.

prepare FAILS unless
  * every "Shader precompile: done, X/Y" line has 0 failed and 0 skipped (X == Y; compiled + reloaded + present == Y),
  * graphics pipelines: 0 failed, "not published" (skipped) <= GFX_SKIP_MAX (20; the 17 ASTRO outdated-binding-hash pipelines fit),
  * "Compute prewarm: N requested, N built and published, ... 0 failed",
  * the last "[kk-archive] stats" line has pending 0 (or that many written by the segment / close flush lines after it) and libraries 0 (libraries compiled from source),
  * "Prepare shaders: done" was reached, no "failed to compile" count > 0, and the last prepare-progress line is complete.
  * no warm start failed ("prepare: warning: warm start N ended rc=X" in prepare.out, v1.4.8: the prepare itself still ends rc 0, and
    the helper pipelines only a warm start builds then compile live in the next start).
  (A progress counter that counts failures as done cannot hide them: the failed/skipped counters are read, not the X/X.)
game FAILS on ANY shader, pipeline or compute compile before the launch line or during the run: precompile "compiled" > 0, the last
  kk-archive stats "libraries" > 0 or pipelines "compiled" > 0, a "[kk-metallib]" miss, or a failed compute prewarm. ("Compute prewarm: N requested, N built" at launch is the list replay loading
  from the archive; a compute pipeline that really compiles is counted in the kk-archive "compiled" number.)
  The only exceptions are lines of the per-title allowlist scripts/gates/allow/<ID>.tsv (kind<TAB>max<TAB>reason; reason required);
  the gate prints the allowlist entry count and allowed total on every run so it cannot grow silently.

CUSTOM SHADERS (v1.4.6): a release must not silently drop our custom Metal shaders. The committed baseline scripts/gates/custom/<ID>.tsv
(gpu_class, route, min_kernels_matched, min_pairs_matched, min_compute_used, min_gfx_used, evidence, reason[, min_compute_distinct,
min_gfx_distinct]; COUNTS only, never keys/hashes)
is the floor per title + route + GPU class. prepare FAILS when "Metal shaders: N of M listed kernels and P of Q listed pairs match on this Mac"
is missing (custom shaders off) or below min_kernels_matched / min_pairs_matched, and on any "N failed to compile" > 0. game FAILS when the
"[kk-mslinject] override" (compute) / "[kk-mslinject] gfx override" (graphics) events of the run are fewer than min_compute_used / min_gfx_used, and (optional columns,
"distinct + tolerance", USER 2026-12-01) when the number of DISTINCT overrides is below min_compute_distinct / min_gfx_distinct: where the
use count was measured to vary run to run (g17 Sky Garden graphics 53..57) the use floor is the low end of that band and the distinct floor
catches a dropped row at any use count. The distinct floor is a count (the floor file holds no keys), so it cannot tell one row from another.
No baseline row for the title / route / GPU class = a WARN line "no baseline", never a FAIL. The counts are printed on every run.
EMITTED FLOORS (v1.4.7, review1203 H4): a use floor of 0 compute AND 0 graphics checks nothing (the 01.019 g16 row was so). `floors` prints the row
from a passing prepare (matched kernels / pairs = the "Metal shaders: N of M listed kernels and P of Q listed pairs match" line the prepare
emits from the lists) and one or more passing game runs of the route (use floor = the lowest event count, distinct floor = the lowest distinct
count over the runs), so a floor is regenerated from the pipeline's own numbers, never typed. `game --release` FAILS a vacuous use floor
(both 0) when the run used any override; without --release it is a WARN.
A floor lowered because rows were pulled from a list carries "FLOOR FOLLOW <date> (<why>): <old> -> <new> ..." in its reason column; that
note is printed on every run (floor_notes), so a floor never drops silently."""
import importlib.util, os, re, sys

GFX_SKIP_MAX = 20
HERE = os.path.dirname(os.path.abspath(__file__))
ALLOW_DIR = os.path.join(HERE, "..", "gates", "allow")
CUSTOM_DIR = os.path.join(HERE, "..", "gates", "custom")
CUSTOM_COLS = ["gpu_class", "route", "min_kernels_matched", "min_pairs_matched", "min_compute_used", "min_gfx_used", "evidence", "reason"]
CUSTOM_OPT = ["min_compute_distinct", "min_gfx_distinct"]      # optional columns 9-10: an integer, or '-' (no distinct floor)
KINDS = {"prepare_shaders_skipped", "prepare_graphics_skipped", "game_shaders_compiled", "game_pipelines_compiled",
         "game_libraries_compiled", "game_compute_built", "game_metallib_miss"}

SHADER_DONE = re.compile(r"Shader precompile: done, (\d+)/(\d+): (\d+) compiled, (\d+) reloaded, (\d+) present, (\d+) skipped, (\d+) failed")
JOURNAL_DONE = re.compile(r"Pipeline journal: replay done after [\d.]+ s: (\d+) built .*?, (\d+) skipped as known, (\d+) with modules not published, (\d+) failed")
JOURNAL_RUN = re.compile(r"Pipeline journal: \d+ recorded this run; replay built (\d+) \(.*?\), skipped (\d+) known to the driver cache, (\d+) with modules not published, (\d+) failed")
REPLAY_PROG = re.compile(r"Pipeline replay: (\d+)/(\d+) \(\d+%\): (\d+) built, (\d+) known, (\d+) not published, (\d+) failed")
COMPUTE = re.compile(r"Compute prewarm: (\d+) requested, (\d+) built and published \([^)]*\), (\d+) dropped[^,]*, (\d+) failed")
PREDICTED = re.compile(r"Pipeline replay: predicted rows \(list level [^)]*\): (\d+) queued, (\d+) built, (\d+) with modules not published, (\d+) failed, (\d+) beyond")
ARCHIVE = re.compile(r"\[kk-archive\] stats \(([a-z]+)\): libraries (\d+) \(\d+ slow, \d+ ms\), pipelines archive-hit \d+ \(\d+ ms\) compiled (\d+) \(\d+ slow, \d+ ms\), pending (\d+)")
LIB_SLOW = re.compile(r"\[kk-archive\] stats \([a-z]+\): libraries \d+ \((\d+) slow, (\d+) ms\)")
PROGRESS = re.compile(r"KYTY_EVENT: prepare-progress .*?shaders=(\d+)/(\d+) pipelines=(\d+)/(\d+) compute=(\d+)/(\d+)")
FAILED_TO_COMPILE = re.compile(r"(\d+) failed to compile")
METALLIB = re.compile(r"\[kk-metallib\] .*hits (\d+) misses (\d+)\)")
SEGMENT = re.compile(r"\[kk-archive\] segment written \([a-z]+\): (\d+) pipelines")
CLOSE_FLUSH = re.compile(r"Close: KosmicKrisp archive flush wrote (\d+) pipelines")
GEN_KERNELS = re.compile(r"Metal shaders: (\d+) of (\d+) verified kernels generated")
GEN_PAIRS = re.compile(r"Metal graphics: (\d+) of (\d+) verified vertex\+fragment pairs generated")
MATCHED = re.compile(r"Metal shaders: (\d+) of (\d+) listed kernels and (\d+) of (\d+) listed pairs match on this Mac")
GPU_CLASS = re.compile(r"GPU class (\S+?)[,;)\s]")
MSL_COMPUTE = re.compile(r"\[kk-mslinject\] override (\S+) ")
MSL_GFX = re.compile(r"\[kk-mslinject\] gfx override (\S+) ")
LAUNCH = re.compile(r"^Launch phase:|KYTY_EVENT: first-flip", re.M)
WARM_FAILED = re.compile(r"prepare: warning: warm start (\d+) ended rc=(-?\d+)")


def read_allow(path):
    """-> {kind: (max, reason)}; ValueError on a bad row (a missing reason is refused)."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    for n, line in enumerate(open(path, errors="replace"), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = line.rstrip("\n").split("\t")
        if len(f) < 3 or f[0] not in KINDS or not f[1].isdigit() or not f[2].strip():
            raise ValueError("%s:%d: need kind<TAB>max<TAB>reason with kind in %s" % (path, n, sorted(KINDS)))
        out[f[0]] = (int(f[1]), f[2].strip())
    return out


def read_custom(path):
    """-> [row dict]; ValueError on a bad row (counts must be integers, evidence and reason required). Counts only: no shader keys."""
    rows = []
    if not path or not os.path.exists(path):
        return rows
    for n, line in enumerate(open(path, errors="replace"), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = line.rstrip("\n").split("\t")
        opt = [x.strip() for x in f[8:10]]
        if (len(f) < 8 or len(f) > 10 or not all(x.strip() for x in f[:2] + f[6:8]) or not all(x.strip().isdigit() for x in f[2:6])
                or not all(x == "-" or x.isdigit() for x in opt)):
            raise ValueError("%s:%d: need %s[<TAB>%s] (counts are integers or '-' for the optional ones; evidence and reason required)" % (
                path, n, "<TAB>".join(CUSTOM_COLS), "<TAB>".join(CUSTOM_OPT)))
        r = dict(zip(CUSTOM_COLS, (x.strip() for x in f)))
        for k in CUSTOM_COLS[2:6]:
            r[k] = int(r[k])
        for k, v in zip(CUSTOM_OPT, opt + ["-"] * (2 - len(opt))):
            r[k] = None if v == "-" else int(v)
        rows.append(r)
    return rows


def custom_rows(rows, gpu, route):
    """Baseline rows for this GPU class (and route when given); -> (rows, note). Unknown GPU class or route -> no rows."""
    if not rows:
        return [], "no baseline file or no rows for this title"
    if not gpu and len({r["gpu_class"] for r in rows}) == 1:     # a game log carries no GPU class: a single-class baseline applies
        gpu = rows[0]["gpu_class"]
    sel = [r for r in rows if gpu and r["gpu_class"] == gpu]
    if not sel:
        return [], "no baseline for GPU class %s" % (gpu or "(unknown: pass --gpu / NPS5_GATE_GPU)")
    if route:
        sel = [r for r in sel if r["route"] == route]
        if not sel:
            return [], "no baseline for route %s on GPU class %s" % (route, gpu)
    return sel, ""


FOLLOW_MARK = "FLOOR FOLLOW"


def floor_notes(sel):
    """A floor that followed a row pull (denyfail1202, 2026-12-02) says so in its reason column ('FLOOR FOLLOW <date> (<why>): old -> new ...');
    the note is printed on every gate run so a lowered floor is never silent. -> [info line] per selected row with such a note."""
    out = []
    for r in sel:
        i = r["reason"].find(FOLLOW_MARK)
        if i >= 0:
            out.append("custom shaders floor %s/%s: %s" % (r["gpu_class"], r["route"], r["reason"][i:]))
    return out


def custom_prepare(text, rows, gpu=None, route=None):
    """-> (info lines, bad lines, warn lines). Pure. Counts of the custom Metal shaders from the prepare log vs the committed floor."""
    info, bad, warn = [], [], []
    gen_k, gen_p, m = last(GEN_KERNELS, text), last(GEN_PAIRS, text), last(MATCHED, text)
    g = last(GPU_CLASS, text)
    gpu = gpu or (g.group(1) if g else None)
    if gen_k:
        info.append("custom shaders generated: %s of %s verified kernels, %s of %s verified pairs" % (gen_k.group(1), gen_k.group(2), *(gen_p.groups() if gen_p else ("?", "?"))))
    if m:
        info.append("custom shaders matched on this Mac: %s of %s listed kernels, %s of %s listed pairs (GPU class %s)" % (*m.groups(), gpu or "?"))
    sel, why = custom_rows(rows, gpu, route)
    gpu = sel[0]["gpu_class"] if sel else gpu
    if not sel:
        warn.append("custom shaders: no baseline (%s)" % why)
        return info, bad, warn
    mink, minp = max(r["min_kernels_matched"] for r in sel), max(r["min_pairs_matched"] for r in sel)
    if not m:
        bad.append("custom shaders: no 'Metal shaders: N of M listed kernels and P of Q listed pairs match' line, baseline needs %d kernels / %d pairs (custom Metal shaders off?)" % (mink, minp))
    else:
        k, p = int(m.group(1)), int(m.group(3))
        if k < mink:
            bad.append("custom shaders: %d kernels match on this Mac, baseline %d" % (k, mink))
        if p < minp:
            bad.append("custom shaders: %d pairs match on this Mac, baseline %d" % (p, minp))
    info.append("custom shaders baseline (GPU class %s%s): >= %d kernels, >= %d pairs matched" % (gpu, ", route " + route if route else "", mink, minp))
    info.extend(floor_notes(sel))
    return info, bad, warn


def custom_game(text, rows, gpu=None, route=None, release=False):
    """-> (info, bad, warn). Pure. Distinct compute / graphics MSL overrides the run used vs the floor (events counted: a pair used by
    several pipelines is one override line each, identical across the v1.4.5 ASTRO runs). release: a vacuous use floor (0 and 0) FAILS."""
    info, bad, warn = [], [], []
    comp, gfx = MSL_COMPUTE.findall(text), MSL_GFX.findall(text)
    info.append("custom shader overrides used: compute %d (%d distinct), graphics %d (%d distinct)" % (len(comp), len(set(comp)), len(gfx), len(set(gfx))))
    sel, why = custom_rows(rows, gpu, route)
    gpu = sel[0]["gpu_class"] if sel else gpu
    if sel and not route and len({r["route"] for r in sel}) > 1:
        sel, why = [], "several routes in the baseline and none given (pass --route / NPS5_GATE_ROUTE)"
    if not sel:
        warn.append("custom shaders: no baseline (%s)" % why)
        return info, bad, warn
    minc, ming = max(r["min_compute_used"] for r in sel), max(r["min_gfx_used"] for r in sel)
    dists = lambda k: [r[k] for r in sel if r.get(k) is not None]
    mincd, mingd = max(dists("min_compute_distinct"), default=None), max(dists("min_gfx_distinct"), default=None)
    if len(comp) < minc:
        bad.append("custom shaders: %d compute overrides used, baseline %d (route %s, GPU class %s)" % (len(comp), minc, sel[0]["route"], gpu))
    if len(gfx) < ming:
        bad.append("custom shaders: %d graphics overrides used, baseline %d (route %s, GPU class %s)" % (len(gfx), ming, sel[0]["route"], gpu))
    # distinct + tolerance (USER 2026-12-01): where run-to-run noise was measured, the use count floor is the low end of the noise band and
    # the number of DISTINCT overrides must reach the baseline's on its own: a dropped row fails however often the others fire.
    if mincd is not None and len(set(comp)) < mincd:
        bad.append("custom shaders: %d distinct compute overrides, baseline %d (route %s, GPU class %s)" % (len(set(comp)), mincd, sel[0]["route"], gpu))
    if mingd is not None and len(set(gfx)) < mingd:
        bad.append("custom shaders: %d distinct graphics overrides, baseline %d (route %s, GPU class %s)" % (len(set(gfx)), mingd, sel[0]["route"], gpu))
    if minc == 0 and ming == 0 and (comp or gfx):
        msg = ("custom shaders: the use floor of route %s on GPU class %s is 0 compute and 0 graphics (checks nothing) while this run used %d + %d"
               " overrides: emit it with `shadergate.py floors`" % (sel[0]["route"], gpu, len(comp), len(gfx)))
        (bad if release else warn).append(msg)
    dtxt = lambda d: "" if d is None else " (%d distinct)" % d
    info.append("custom shaders baseline (route %s, GPU class %s): >= %d compute%s, >= %d graphics%s" % (sel[0]["route"], gpu, minc, dtxt(mincd), ming, dtxt(mingd)))
    info.extend(floor_notes(sel))
    return info, bad, warn


def flushed_after(a, text):
    """Pipelines KK wrote to its archive after the stats line a: the `segment written` lines that follow it (same log) plus Kyty's close
    flush. The periodic stats line is printed BEFORE the flush that empties `pending` (v1.4.5 prepare: pending 5, then a 5-pipeline
    segment; playtest: pending 42, then the close flush wrote 42), so its pending alone is not proof of an unsaved archive."""
    return sum(int(n) for n in SEGMENT.findall(text, a.end())) + sum(int(n) for n in CLOSE_FLUSH.findall(text))


def last(rx, text):
    m = None
    for m in rx.finditer(text):
        pass
    return m


def judge_prepare(text, allow=None, custom=None, gpu=None, route=None):
    """-> (ok, lines). Pure."""
    allow = allow or {}
    bad, info = [], []
    cap = lambda k, d=0: allow.get(k, (d, ""))[0]
    done = SHADER_DONE.findall(text)
    if not done:
        bad.append("no 'Shader precompile: done, X/Y' line (the shader prepare never finished)")
    for x, y, comp, rel, pres, skip, fail in done:
        x, y, comp, rel, pres, skip, fail = map(int, (x, y, comp, rel, pres, skip, fail))
        if fail:
            bad.append("shaders: %d failed of %d" % (fail, y))
        if skip > cap("prepare_shaders_skipped"):
            bad.append("shaders: %d skipped of %d (allowed %d): requested != built" % (skip, y, cap("prepare_shaders_skipped")))
        if comp + rel + pres + skip + fail != y:
            bad.append("shaders: counters do not add up to the requested %d" % y)
        info.append("shaders %d requested: %d compiled, %d reloaded, %d present, %d skipped, %d failed" % (y, comp, rel, pres, skip, fail))
    m = last(JOURNAL_DONE, text) or last(JOURNAL_RUN, text)
    if m:
        built, _known, notpub, fail = map(int, m.groups())
    else:
        p = last(REPLAY_PROG, text)
        if not p:
            bad.append("no graphics pipeline result line (Pipeline journal: replay done / Pipeline replay: N/T)")
            built = notpub = fail = 0
        else:
            _, _, built, _known, notpub, fail = map(int, p.groups())
    if fail:
        bad.append("graphics pipelines: %d failed" % fail)
    gcap = cap("prepare_graphics_skipped", GFX_SKIP_MAX)
    if notpub > gcap:
        bad.append("graphics pipelines: %d skipped (modules not published), allowed %d" % (notpub, gcap))
    info.append("graphics: %d built, %d not published (allowed %d), %d failed" % (built, notpub, gcap, fail))
    pr = last(PREDICTED, text)
    if pr:   # predicted rows (list level ~pred, `cache ... predict=1`): Kyty counts them apart; a wrong guess never fails a prepare
        q, b, np_, f, full = map(int, pr.groups())
        info.append("predicted rows: %d queued, %d built, %d not published, %d failed, %d beyond the driver cache limit (not judged)" % (q, b, np_, f, full))
    c = last(COMPUTE, text)
    if not c:
        bad.append("no 'Compute prewarm: N requested, N built and published' line")
    else:
        req, blt, drop, fail = map(int, c.groups())
        if blt != req or fail:
            bad.append("compute prewarm: %d requested, %d built and published, %d failed" % (req, blt, fail))
        info.append("compute: %d requested, %d built, %d dropped, %d failed" % (req, blt, drop, fail))
    a = last(ARCHIVE, text)
    if not a:
        bad.append("no '[kk-archive] stats' line")
    else:
        _, libs, comp, pend = a.groups()
        later = flushed_after(a, text)
        if int(pend) > later:
            bad.append("kk-archive: last stats line has pending %s and only %d written after it (archive not flushed)" % (pend, later))
        if int(libs):
            bad.append("kk-archive: %s libraries compiled from source (build the metallibs first, then prepare)" % libs)
        info.append("kk-archive (last): pending %s (%d written after that line), libraries from source %s, pipelines compiled %s" % (pend, later, libs, comp))
    if "Prepare shaders: done" not in text:
        bad.append("'Prepare shaders: done' never printed (prepare did not finish)")
    for n in FAILED_TO_COMPILE.findall(text):
        if int(n):
            bad.append("%s failed to compile (Metal shaders/graphics)" % n)
    for i, rc in sorted(set(WARM_FAILED.findall(text))):          # a log given twice (run dir + a copy) counts once
        bad.append("warm start %s ended rc=%s: the window helper pipelines only a warm start builds are not in the archive, the next "
                   "start compiles them live (build folder missing? a run that dies at a [tier1] miss = rebuild, then prepare again)" % (i, rc))
    pr = last(PROGRESS, text)
    if pr:
        v = list(map(int, pr.groups()))
        if v[0] != v[1] or v[2] != v[3] or v[4] != v[5]:
            bad.append("last prepare-progress incomplete: shaders %d/%d pipelines %d/%d compute %d/%d" % tuple(v))
    ci, cb, cw = custom_prepare(text, custom or [], gpu, route)
    info += ci; bad += cb
    return not bad, ["PASS" if not bad else "FAIL"] + ["  " + i for i in info] + ["  WARN: " + w for w in cw] + ["  FAIL: " + b for b in bad]


def judge_game(text, allow=None, custom=None, gpu=None, route=None, release=False):
    """-> (ok, lines). Pure. Any compile before the launch line or during the run fails unless the allowlist covers it."""
    allow = allow or {}
    bad, info = [], []
    cap = lambda k: allow.get(k, (0, ""))[0]
    if not LAUNCH.search(text):
        bad.append("no launch line ('Launch phase:' / first-flip): the run never started the game")
    sh = sum(int(m[2]) for m in SHADER_DONE.findall(text))
    shf = sum(int(m[6]) for m in SHADER_DONE.findall(text))
    if sh > cap("game_shaders_compiled") or shf:
        bad.append("shader compiles: %d compiled, %d failed before launch/in run (allowed %d)" % (sh, shf, cap("game_shaders_compiled")))
    a = last(ARCHIVE, text)
    libs = comp = 0
    if a:
        libs, comp = int(a.group(2)), int(a.group(3))
    else:
        bad.append("no '[kk-archive] stats' line: cannot prove 0 live compiles")
    if libs > cap("game_libraries_compiled"):
        bad.append("%d Metal libraries compiled from source (allowed %d)" % (libs, cap("game_libraries_compiled")))
    ls = LIB_SLOW.match(a.group(0)) if a and libs else None
    if ls:
        # shiallstages 12-10: a library KK compiled from source in an EARLIER run (a pipeline that run compiled live) has no metallib until
        # `nps5 cache heal` / the next prepare builds the collected MSL; every later start compiles it from source again, served by the OS
        # Metal cache in ~0.1 ms (KK counts > 5 ms as slow). Not a new shader of this route: the split says which is which.
        slow, ms = int(ls.group(1)), int(ls.group(2))
        info.append("libraries from source: %d slow (> 5 ms, real compiles), %d fast (OS Metal cache: texts an earlier run compiled live, "
                    "no metallib yet: `nps5 cache heal` or the next prepare builds them), %d ms in all" % (slow, libs - slow, ms))
    if comp > cap("game_pipelines_compiled"):
        bad.append("%d pipelines compiled live (allowed %d)" % (comp, cap("game_pipelines_compiled")))
    ml = last(METALLIB, text)
    miss = int(ml.group(2)) if ml else 0
    if miss > cap("game_metallib_miss"):
        bad.append("%d metallib misses (compiled from MSL source, allowed %d)" % (miss, cap("game_metallib_miss")))
    # "Compute prewarm: N requested, N built and published" at launch is the replay of the list's compute programs: on a prepared cache
    # every one is a KosmicKrisp archive hit (KK counts compute pipelines in the same `[kk-archive] stats` line, compiled vs archive-hit).
    # So the prewarm line is NOT a compile (v1.4.5 playtest: 170 requested/built at launch, KK compiled 0 then); a compute pipeline that
    # really compiled shows up in the stats "compiled" count above. Only a prewarm FAILURE is a finding here.
    reqs = COMPUTE.findall(text)
    live_c = sum(int(m[0]) for m in reqs)
    failed_c = sum(int(m[3]) for m in reqs)
    if failed_c:
        bad.append("compute prewarm: %d failed" % failed_c)
    info.append("live compiles: shaders %d, libraries %d, pipelines %d (compute included), metallib misses %d; compute prewarm requests %d (archive loads, not compiles)" % (sh, libs, comp, miss, live_c))
    total = sum(v[0] for v in allow.values())
    info.append("ALLOWLIST: %d entries, %d allowed compiles in total%s" % (len(allow), total, "".join("\n    %s max %d: %s" % (k, v[0], v[1]) for k, v in sorted(allow.items()))))
    ci, cb, cw = custom_game(text, custom or [], gpu, route, release)
    info += ci; bad += cb
    return not bad, ["PASS" if not bad else "FAIL"] + ["  " + i for i in info] + ["  WARN: " + w for w in cw] + ["  FAIL: " + b for b in bad]


def emit_floor(prep_text, game_texts, gpu, route, evidence, date):
    """-> (row line or None, [errors]). Pure. The custom-shader floor row from a prepare log and >= 1 game logs of one route, all of which
    must pass their gate's compile checks (no baseline needed). Counts only, never keys: matched kernels / pairs from the prepare's emitted
    line, use = lowest event count, distinct = lowest distinct count over the runs."""
    errs = []
    ok, lines = judge_prepare(prep_text)
    if not ok:
        errs.append("prepare gate does not pass: " + "; ".join(l.strip() for l in lines if "FAIL" in l))
    m = last(MATCHED, prep_text)
    g = last(GPU_CLASS, prep_text)
    if not m:
        errs.append("prepare log has no 'Metal shaders: N of M listed kernels and P of Q listed pairs match' line")
    if g and gpu and g.group(1) != gpu:
        errs.append("prepare ran on GPU class %s, not %s" % (g.group(1), gpu))
    if not game_texts:
        errs.append("no game run given")
    uses = []
    for n, t in enumerate(game_texts, 1):
        gok, glines = judge_game(t)
        if not gok:
            errs.append("game run %d does not pass: %s" % (n, "; ".join(l.strip() for l in glines if "FAIL" in l)))
        comp, gfx = MSL_COMPUTE.findall(t), MSL_GFX.findall(t)
        uses.append((len(comp), len(gfx), len(set(comp)), len(set(gfx))))
    if errs:
        return None, errs
    k, p = int(m.group(1)), int(m.group(3))
    lo = [min(u[i] for u in uses) for i in range(4)]
    if lo[0] == 0 and lo[1] == 0:
        return None, ["the runs used no custom shader on route %s: a 0 floor checks nothing (another route?)" % route]
    span = "" if len(uses) == 1 else "; over %d runs compute %d..%d (%d..%d distinct), graphics %d..%d (%d..%d distinct)" % (
        len(uses), lo[0], max(u[0] for u in uses), lo[2], max(u[2] for u in uses), lo[1], max(u[1] for u in uses), lo[3], max(u[3] for u in uses))
    ev = "%s: prepare matched %d of %s kernels / %d of %s pairs; run %d compute (%d distinct) + %d gfx (%d distinct) override events, 0 live compiles%s" % (
        evidence, k, m.group(2), p, m.group(4), lo[0], lo[2], lo[1], lo[3], span)
    why = "EMITTED %s by shadergate.py floors (n=%d run%s): fewer means the custom Metal shaders were silently dropped" % (date, len(uses), "s" if len(uses) > 1 else "")
    return "\t".join([gpu, route, str(k), str(p), str(lo[0]), str(lo[1]), ev, why, str(lo[2]), str(lo[3])]), []


RUN_DIR_LOGS = ("run.out", "run.err", "prepare.out")    # prepare.out: `nps5 cache prepare`'s console text (the Metal shader counts)


def expand_run_dirs(paths):
    """A run dir stands for its run.out, run.err and (a prepare's) prepare.out, in that order; files are kept as given."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += [os.path.join(p, f) for f in RUN_DIR_LOGS if os.path.isfile(os.path.join(p, f))]
        else:
            out.append(p)
    return out


def health_gate(dirs, mode, title, release=False):
    """The HEALTH line (scripts/nps5lib/health.py) of every run dir given: printed; with --release a HEALTH FAIL (crash, driver cache
    refused, runner verdict, footprint over the guard; frozen frames alone never) fails the gate, without it the FAIL is a WARN.
    Dirs without run.json (log files only) are skipped; NPS5_HEALTH_GATE=0 turns it off."""
    ok = True
    try:
        spec = importlib.util.spec_from_file_location("nps5_health_gate", os.path.join(HERE, "health.py"))
        h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
        for d in dirs:
            good, lines = h.gate_result(d, title=title)
            ok = ok and (good or not release)
            if lines:
                print("shadergate %s health: %s" % (mode, os.path.basename(os.path.normpath(d))))
                print("\n".join(("  " + ln) for ln in lines))
                if not good:
                    print("  FAIL: HEALTH FAIL (see above)" if release else "  WARN: HEALTH FAIL (see above; blocks only with --release)")
    except Exception as e:
        print("shadergate: health check skipped (%s)" % (str(e) or type(e).__name__))
    return ok


def main(argv):
    if len(argv) < 2 or argv[0] not in ("prepare", "game", "floors"):
        print(__doc__); return 2
    mode, files, title, allow_path, i = argv[0], [], None, None, 1
    gpu, route = os.environ.get("NPS5_GATE_GPU") or None, os.environ.get("NPS5_GATE_ROUTE") or None
    release, evidence = False, None
    while i < len(argv):
        if argv[i] == "--release":
            release = True; i += 1; continue
        if argv[i] == "--evidence" and i + 1 < len(argv):
            evidence = argv[i + 1]; i += 2; continue
        if argv[i] == "--title" and i + 1 < len(argv):
            title = argv[i + 1]; i += 2
        elif argv[i] == "--gpu" and i + 1 < len(argv):
            gpu = argv[i + 1]; i += 2
        elif argv[i] == "--route" and i + 1 < len(argv):
            route = argv[i + 1]; i += 2
        elif argv[i] == "--allow" and i + 1 < len(argv):
            allow_path = argv[i + 1]; i += 2
        else:
            files.append(argv[i]); i += 1
    if not files:
        print("usage: shadergate.py prepare|game RUN_LOG... [--title ID] [--allow FILE]"); return 2
    if allow_path is None and title:
        allow_path = os.path.join(ALLOW_DIR, title + ".tsv")
    if mode == "floors":
        if not (title and gpu and route and evidence) or len(files) < 2:
            print("usage: shadergate.py floors PREPARE_DIR GAME_DIR... --title ID --gpu CLASS --route R --evidence TEXT"); return 2
        try:
            texts = ["".join(open(f, errors="replace").read() + "\n" for f in expand_run_dirs([d])) for d in files]
        except OSError as e:
            print("shadergate: %s" % e); return 2
        import datetime
        row, errs = emit_floor(texts[0], texts[1:], gpu, route, evidence, datetime.date.today().isoformat())
        if errs:
            print("shadergate floors: FAIL\n" + "\n".join("  " + e for e in errs)); return 1
        print(row); return 0
    dirs = [p for p in files if os.path.isdir(p)]
    files = expand_run_dirs(files)
    try:
        allow = read_allow(allow_path)
        custom = read_custom(os.path.join(CUSTOM_DIR, title + ".tsv")) if title else []
        text = "".join(open(f, errors="replace").read() + "\n" for f in files)
    except (OSError, ValueError) as e:
        print("shadergate: %s" % e); return 2
    ok, lines = judge_prepare(text, allow, custom, gpu, route) if mode == "prepare" else judge_game(text, allow, custom, gpu, route, release)
    print("shadergate %s: " % mode + "\n".join(lines))
    hok = health_gate(dirs, mode, title, release)
    return 0 if ok and hok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
