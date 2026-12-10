#!/usr/bin/env python3
"""nps5 cache: the pipeline list and the compiled caches of one title (games/README.md). Standard library only.

  nps5 cache record  <id> [--scene NAME ...] [--secs N] [--dry-run]   one first visit per scene into an EMPTY cache arm
  nps5 cache merge   <id> [--from DIR ...] [--rebuild] [--write]      export one list per recording, merge with the committed list
  nps5 cache share   <id> [--from DIR ...] [--pr]                      SHARE YOUR LIST: your journals -> games/<id>/contrib/<date>-<hash>.kyplst
                                                                      (keys only, verified); prints how many pipelines are new and how to send it
  nps5 cache merge   <id> --contrib FILE... [--write]                  MAINTAINER: fold verified contributions into the shipped list
  nps5 cache verify-list <id> [--list FILE] [--shaders JOURNAL|PROGRAMS.BIN ...]   no game code in the list; writes <list>.verified
  nps5 cache prepare <id> [--secs N] [--single-pass] [--no-warm] [--dry-run]
                                                                      USERS RUN THIS ONCE: fresh cache + fresh Metal cache id, builds
                                                                      every listed pipeline in a start that exits before the game runs;
                                                                      two starts with KK's library cache (see below), --single-pass = one;
                                                                      then two short warm starts (window helper pipelines), --no-warm = none
  nps5 cache metal   <id> [--dry-run] [--reproduce]                   (re)generate our Metal kernels for the listed verified keys from this
                                                                      cache's programs.bin (prepare does it between its passes; metal.py);
                                                                      --reproduce: every row of every GPU class, prints the record line
  nps5 cache heal    <id> [--secs N] [--dry-run]                      after play: metallibs for the shaders KK compiled from source,
                                                                      then one prepare-mode pass over the list + the player's journal so
                                                                      the archive holds those pipelines (the next start compiles nothing)
  nps5 cache check   <id> [--scene NAME ...] [--secs N] [--dry-run]   first-visit runs on a clone of the prepared cache: live compiles, stalls
  nps5 cache status  <id>                                              fresh | partial | prepared | stale (exit 0 only when prepared)

Identity is derived, never typed. stack key = 8 hex of sha256(list sha256, Kyty commit, KosmicKrisp commit, ps5recomp commit,
NPS5_HW_CACHE_KEY of hwpresets). A commit is the checkout's HEAD, with +<hash of the uncommitted changes> when its tracked files
differ (run.py commit_of); KosmicKrisp is read from $NPS5_KK_DIR, else $NPS5_KK_WORK or its mesa/ (the public layout, where the patch
series is applied on the pinned commit without committing). cache dir = <scratch>/cache/<id>/<gpu>-<stack key>/; Metal cache id =
com.nativeps5.<gpu>.<id>.<GPU family-OS build key> (stable across updates). NPS5_CACHE_STABLE_DIR=1 (profile env row) names the dir <gpu>-stable-<hash of hw> instead: an update keeps it, a missing one is an APFS clone of the
newest compatible stack-keyed sibling (never moved), STACK.txt records the stack, every store inside validates itself (STABLE_DIR_CHECKS). A new list, a new KK / Kyty / ps5recomp commit or another GPU family / OS build gives a new
key, so a stale cache is never reused silently. Compiled caches are never committed; only games/<id>/pipelines.kyplst and
its .verified are. The runs go through `nps5 run` (title queue, memory limit, one GPU process); nothing here starts a game itself.
KK_LIBCACHE_DIR (KK's library cache) is set to <cache dir>/kk-libcache. `prepare` is TWO-PASS: pass 1 collects the MSL of every shader,
$NPS5_KK_LIBCACHE_BUILD (default scripts/kk-libcache-build.sh) <dir> <jobs> builds it into metallibs, pass 2 starts again from an empty
cache and a fresh Metal cache id with the metallibs in place. (KK's Metal archive keys a pipeline on its library: a pipeline built from
a source-compiled library never hits when the same shader is later loaded from a metallib, so only pass 2's archive is kept.)
A stopped `prepare` is CONTINUED by the next one (prepresume, prepstate.py): <dir>/prepare.state records each stage boundary for the
list sha + codegen fingerprint, the dir is kept (programs.bin, collected MSL, metallibs, archive) and a resumed pass shows
"resuming (N of M already prepared)" on the card; a list / stack change or a torn record starts clean. NPS5_PREPARE_RESUME=0: off.
After a successful `prepare`, cachezip.py compresses the finished cache dir with APFS LZFSE (about 2x smaller) unless NPS5_CACHE_COMPRESS=0 (default on).
`merge` and `share` export the journals against the shipped list (`--base`): a session played with a list journals only the shaders the
list did not hold, so without it every recorded pipeline with a list shader is dropped (NPS5_CACHE_EXPORT_BASE=0: the old export;
code=ue5 titles: only with =1). NPS5_CACHE_IDENTITY_ALIASES=1 adds `--identity-aliases` (journal records of older builds; needs a tool
that knows the option).
Tool: $NPS5_KYPLST_TOOL, else <kyty>/build-arm64/kyty_pipeline_list. Exit codes: 0 ok, 1 failed / stale, 2 usage."""
import hashlib, importlib.util, json, os, re, shlex, shutil, signal, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import run as runmod  # noqa: E402
import metal as metalmod  # noqa: E402
import kyplst as kyplstmod  # noqa: E402
import prepstate  # noqa: E402

STALL_MS = 250.0
# v14prep: the driver cache file cap the replay limit is sized for. Kyty discards a driver cache above KYTY_DRIVER_CACHE_MAX_MB (its
# own default was 512 before v1.4), so the cap is passed with the limit: a Kyty that does not know the new default still gets it.
DRIVER_CACHE_CAP_MB = 1024
PREPARE_SECS = 1800
KEY_FIELDS = ("list", "kyty", "kk", "ps5recomp", "hw")
# nxprep / prepfast (v1.4): every switch is off by default. NPS5_PREPARE_<NAME>=1 turns one on, NPS5_PREPARE_FAST=1 all of them.
#   FLUSH_SYNC    a prepare pass ends when KosmicKrisp has written its archive (nps5_kk_archive_flush), not after a fixed 13 s sleep
#   COLLECT_ONLY  pass 1 only collects the MSL (KK_MSL_COLLECT_ONLY): no throwaway library / archive builds; pass 2 keeps its archive
#   STABLE_KEYS   archive stamp + library key + cache key do not follow the KK commit (a hand-bumped kosmickrisp/ARCHIVE_EPOCH instead)
#   INCREMENTAL   the pipeline list is not part of the cache key: a changed list re-prepares the SAME dir and builds only what is new
#   PREFAULT      KK pre-faults the archive segments with every core before opening them (cold page cache)
#   COMPACT       the last prepare pass writes ONE archive segment instead of the dozens a cold prepare produces
PREPARE_GATES = ("FLUSH_SYNC", "COLLECT_ONLY", "STABLE_KEYS", "INCREMENTAL", "PREFAULT", "COMPACT")
ARCHIVE_EPOCH_FILE = os.path.join(REPO, "kosmickrisp", "ARCHIVE_EPOCH")


def gate(environ, name):
    return environ.get("NPS5_PREPARE_" + name) == "1" or environ.get("NPS5_PREPARE_FAST") == "1"


def archive_epoch(path=None):
    """The hand-bumped archive epoch (kosmickrisp/ARCHIVE_EPOCH): bump it when a KK change alters pipelines in a way neither the MSL
    text nor Metal's own descriptor key shows. A missing / unreadable file is epoch 1."""
    try:
        with open(path or ARCHIVE_EPOCH_FILE) as f:
            n = int(f.read().split()[0])
        return n if n > 0 else 1
    except (OSError, ValueError, IndexError):
        return 1


class CacheError(Exception):
    def __init__(self, msg, code=1):
        super().__init__(msg); self.code = code


# ---------------------------------------------------------------- identity (pure)
def stack_key(list_sha, kyty, kk, recomp, hw, with_list=True):
    """8 hex of the stack identity. Every input is a string; a missing commit is spelled 'unknown' by the caller. with_list=False
    (NPS5_PREPARE_INCREMENTAL) leaves the pipeline list out: a list update keeps the cache dir and the key."""
    pairs = list(zip(KEY_FIELDS, (list_sha, kyty, kk, recomp, hw)))
    if not with_list:
        pairs = [kv for kv in pairs if kv[0] != "list"]
    s = "\n".join("%s=%s" % (k, v) for k, v in pairs)
    return hashlib.sha256(s.encode()).hexdigest()[:8]


def metal_id(gpu, tid, key):
    return "com.nativeps5.%s.%s.%s" % (gpu, tid, key)


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


STABLE_GATE = "NPS5_CACHE_STABLE_DIR"
STACK_FILE = "STACK.txt"
STABLE_RE = re.compile(r"^[a-z0-9]+-stable-[0-9a-f]{8}$")


def stable_name(gpu, hw):
    """Folder name of the stable cache dir: <gpu>-stable-<8 hex of the hardware class>. Never matches a stack-keyed sibling (<gpu>-<8 hex>)."""
    return "%s-stable-%s" % (gpu, hashlib.sha256(("hw=%s" % hw).encode()).hexdigest()[:8])


def stable_dir_on(environ, p, gpu):
    """NPS5_CACHE_STABLE_DIR=1 / 0 in the environment wins; else the profile's own env row of that name (games/<id>/game.tsv, a promoted word)."""
    v = (environ.get(STABLE_GATE) or "").strip()
    if v in ("0", "1"):
        return v == "1"
    try:
        g = runmod._game()
        for k, val, _layer in g.compose_env(p, gpu=gpu):
            if k == STABLE_GATE:
                return str(val).strip() == "1"
    except Exception:
        pass
    return False


class Ctx:
    """Everything one invocation needs. Built by context(); tests build it with explicit commits."""
    def __init__(self, tid, environ, p, gpu, list_path, commits, hw, scratch, titles, kind="kyplst"):
        self.kind = kind
        self.tid, self.environ, self.p, self.gpu, self.list_path = tid, environ, p, gpu, list_path
        self.commits, self.hw, self.scratch, self.titles = commits, hw, scratch, titles
        self.list_sha = file_sha(list_path) if os.path.isfile(list_path) else "none"
        pred = predicted_path(p) if self.list_sha != "none" else None
        if pred is not None:   # predict=1: the predicted rows are part of what a prepare built
            self.list_sha = hashlib.sha256((self.list_sha + file_sha(pred)).encode()).hexdigest()
        self.stable, self.incremental = gate(environ, "STABLE_KEYS"), gate(environ, "INCREMENTAL")
        # stable keys: the KK commit is replaced by the archive epoch (a KK build-script-only commit no longer opens an empty cache)
        self.kk_id = "epoch%d" % archive_epoch() if self.stable else commits["kk"]
        self.key = stack_key(self.list_sha, commits["kyty"], self.kk_id, commits["ps5recomp"], hw, with_list=not self.incremental)
        self.root = os.path.join(scratch, "cache", tid)
        self.dir = os.path.join(self.root, "%s-%s" % (gpu, self.key))
        # journal titles (no list) and `dir=player` rows: one stable dir per player, no stack key (Kyty's files reject themselves by header
        # identity, the journal stores inputs and survives translator changes, KK's archive has its own stamp)
        self.stable_dir = False
        if kind == "journal" or "dir=player" in (p.one("cache", "") or "").split():
            self.dir = os.path.join(self.root, "%s-player" % gpu)
        elif stable_dir_on(environ, p, gpu):
            # cachekey (v1.4): the dir names (title, gpu, hardware class) only. An update (new Kyty / KK / ps5recomp commit or list) keeps the dir:
            # every store inside it validates itself (see stable_dir_checks), and the commits go to STACK.txt for diagnostics.
            self.stable_dir = True
            self.dir = os.path.join(self.root, stable_name(gpu, hw))
        # the OS Metal cache id is per title / GPU family / OS build, NOT per stack key: an update (new Kyty / KK commit) keeps the compiled MSL->AIR work of every
        # unchanged shader text (upkeys 2026-11-25: about 29 % of the first-start card). `prepare` still removes the OS cache of this id before its passes.
        self.metal = metal_id(gpu, tid, re.sub(r"[^A-Za-z0-9_-]", "_", hw) or "hw")

    def identity(self):
        return dict(list=self.list_sha, kyty=self.commits["kyty"], kk=self.kk_id, ps5recomp=self.commits["ps5recomp"], hw=self.hw)


def hw_key(environ):
    k = environ.get("NPS5_HW_CACHE_KEY")
    if k:
        return k
    import hw as hwmod
    h = hwmod.detect(environ)
    return hwmod.cache_key(h) if h else "unknown"


def stack_commits(environ):
    e = environ
    def pick(var, *dirs, of=runmod.commit_of):
        if e.get(var):
            return e[var]
        for d in dirs:
            c = of(d) if d else None
            if c:
                return c
        return "unknown"
    return dict(kyty=pick("NPS5_STACK_KYTY", e.get("NPS5_KYTY_DIR")),
                kk=pick("NPS5_STACK_KK", e.get("NPS5_KK_DIR"), e.get("NPS5_KK_WORK"), of=runmod.kk_commit),
                ps5recomp=pick("NPS5_STACK_RECOMP", e.get("NPS5_RECOMP_DIR")))


def context(tid, environ, commits=None, hw=None, kinds=("kyplst",)):
    environ = runmod.machine_env(environ)
    g = runmod._game()
    try:
        p = g.Profile(*g.find_profile(tid, environ))
    except g.Err as e:
        raise CacheError(str(e), 2)
    kind = (p.one("cache", "") or "").split()
    row_kind = next((w.partition("=")[2] for w in kind if w.startswith("kind=")), "")
    if row_kind not in kinds:
        raise CacheError("games/%s/game.tsv has no `cache kind=kyplst` row: this title has no pipeline-list cache" % tid, 2)
    tpath = os.path.join(environ.get("NPS5_PUBLIC_DIR", REPO), "titles", tid + ".env")
    titles = runmod.parse_titles_env(tpath, environ)
    game = runmod._pkgsource().detect(titles, environ, environ["NPS5_SCRATCH"])   # GAME/APP0: the dump's folder or its package
    if game["given"]:
        titles["APP0"] = game["app0"]
        if game["kind"] == "package":
            titles["_GAME"] = game
    gpu = titles.get("GPU") or p.one("gpu", "kyty")
    if gpu not in ("kyty", "anyps5"):                 # it becomes part of folder names that are deleted and recreated
        raise CacheError("GPU must be kyty or anyps5 (titles/%s.env)" % tid, 2)
    return Ctx(tid, environ, p, gpu, os.path.join(p.dir, "pipelines.kyplst"), commits or stack_commits(environ),
               hw or hw_key(environ), environ["NPS5_SCRATCH"], titles, row_kind)


def journal_words(ctx):
    """Words of a `kind=journal` title: no pipeline list, the caches fill while it is played."""
    return [("KYTY_PIPELINE_LIST", "0")]


def driver_cap_mb(environ, opts=None):
    """The driver cache cap handed to Kyty: ours (or the title's game.tsv `cache cap_mb=`), or the user's own KYTY_DRIVER_CACHE_MAX_MB
    when it is larger (a user who raised it for a big cache keeps it; the env file is read after these words, so a smaller value
    would win otherwise). finallive (v1.4.9): a title whose complete driver cache is over 7/8 of 1024 MB (ASTRO BOT 01.019 with the
    foliage variants: 939.6 MB) raises its own cap, so that its replay limit sits above the cache: at the 1024 cap the start replay and
    the final archive pass built nothing ("beyond the driver cache limit")."""
    base = DRIVER_CACHE_CAP_MB
    try:
        base = max(base, int((opts or {}).get("cap_mb", "0")))
    except ValueError:
        pass
    try:
        user = int((environ or {}).get("KYTY_DRIVER_CACHE_MAX_MB", "0"))
    except ValueError:
        user = 0
    return min(max(base, user), 3584)


def replay_limit_mb(opts, cap_mb=DRIVER_CACHE_CAP_MB):
    """The replay's cache-size limit (game.tsv `cache limit_mb=`), never above 7/8 of the cap it is passed with: the replay must
    stop before the next start would discard the file."""
    try:
        n = int(opts.get("limit_mb", "896"))
    except ValueError:
        n = 896
    return str(min(max(n, 64), cap_mb // 8 * 7))


def cache_opts(p):
    d = {}
    for w in (p.one("cache", "") or "").split()[1:]:
        k, _, v = w.partition("=")
        d[k] = v
    return d


# ---------------------------------------------------------------- environment words of a cache arm
def cache_env(tid, cdir, mid, with_libcache=True, environ=None):
    """The words that point one run at cache dir `cdir` (file names are <title id>.*, as the Kyty runner always used).
    `environ` carries the prepfast switches: stable keys and the segment pre-fault must be on for EVERY run that uses the cache."""
    e = [("KYTY_PROGRAM_CACHE_PATH", "%s/%s.programs.bin" % (cdir, tid)), ("KYTY_PIPELINE_JOURNAL_PATH", "%s/%s.pipelines.journal" % (cdir, tid)),
         ("KYTY_PIPELINE_KNOWN_PATH", "%s/%s.pipelines.known" % (cdir, tid)), ("KYTY_PIPELINE_CACHE_PATH", "%s/%s.bin" % (cdir, tid)),
         ("KYTY_SHADER_PRECOMPILE_PATH", "%s/%s.shaders.journal" % (cdir, tid)), ("KK_PIPELINE_ARCHIVE_DIR", "%s/kk-archive" % cdir),
         ("KK_METAL_CACHE_ID", mid)]
    if with_libcache:
        e.append(("KK_LIBCACHE_DIR", "%s/kk-libcache" % cdir))
    if environ is not None:
        if gate(environ, "STABLE_KEYS"):
            e += [("KK_ARCHIVE_STAMP_EPOCH", str(archive_epoch())), ("KK_LIBKEY_CONTENT", "1")]
        if gate(environ, "PREFAULT"):
            e.append(("KK_PIPELINE_ARCHIVE_PREFAULT", "1"))
    return e


def compile_jobs(environ):
    """Job count of the metallib build: $NPS5_COMPILE_THREADS, else $NPS5_BUILD_JOBS, else the logical cores minus 4 (at least 2), so the
    Mac stays usable while it compiles; Kyty sizes its prepare / launch-phase workers by the same rule and runs them at utility QoS."""
    for k in ("NPS5_COMPILE_THREADS", "NPS5_BUILD_JOBS"):
        if (environ.get(k) or "").isdigit() and int(environ[k]) > 0:
            return int(environ[k])
    return max(2, (os.cpu_count() or 8) - 4)


def prepare_words(ctx, app0):
    o = cache_opts(ctx.p)
    ue5 = ue5_words(ctx) + unity_words(ctx)   # code=ue5: extract at guest_ready, compile, exit (the eboot is still passed: the list may hold a few executable shaders); code=unity: the code store
    exe = [("KYTY_PIPELINE_LIST_EXE", os.path.join(app0, "eboot.bin"))]   # a code=ue5 list can still hold executable shaders (SAROS: 41); without the eboot Kyty ignores the whole list
    return [("KYTY_PIPELINE_LIST", replay_list(ctx)), ("KYTY_PIPELINE_LIST_PREPARE", "1"),
            ("KYTY_PIPELINE_LIST_APP_VER", o.get("app_ver", ""))] + exe + ue5 + [
            ("KYTY_PIPELINE_LIST_CACHE_LIMIT_MB", replay_limit_mb(o, driver_cap_mb(ctx.environ, o))), ("KYTY_DRIVER_CACHE_MAX_MB", str(driver_cap_mb(ctx.environ, o))), ("KYTY_PIPELINE_STATS", "1"), ("KYTY_PROGRESS_TITLE_LOG", "1"),
            ("KYTY_HELPER_PREWARM", "1"),   # the renderer's own tile/detile pipelines are in no list: built (and archived) by the prepare too
            # v1.1.2: the profile defers KosmicKrisp's archive flush to exit for play; a prepare waits one flush period before it ends
            # (Kyty, pipelineCache.cpp), so it keeps KosmicKrisp's own 32 pipelines / 10 s.
            ("KK_PIPELINE_ARCHIVE_FLUSH_N", "32"), ("KK_PIPELINE_ARCHIVE_FLUSH_S", "10")] + \
        ([("KYTY_PREPARE_FLUSH_SYNC", "1")] if gate(ctx.environ, "FLUSH_SYNC") or gate(ctx.environ, "COMPACT") else [])   # compaction is written by that flush


UE5_NOTE = "shaders come from the game's library at start; `nps5 cache prepare` is optional (it reads the library, compiles and exits)"


def ue5_row(p):
    """The `ue5 decoder= fp= abi=` row of a `cache ... code=ue5` title as a dict, else None (every other title, ASTRO included)."""
    if "code=ue5" not in (p.one("cache", "") or "").split() or not p.one("ue5"):
        return None
    return dict(w.partition("=")[::2] for w in p.one("ue5").split())


def ue5_words(ctx):
    """Run environment of a code=ue5 title (I2): the player's code store, the decoder, its fingerprint and the call convention."""
    u = ue5_row(ctx.p)
    if not u:
        return []
    return [("KYTY_PIPELINE_LIST_CODE_STORE", os.path.join(ctx.dir, ctx.tid + ".codestore")), ("KYTY_UE5_DECODER", u["decoder"]),
            ("KYTY_UE5_DECODER_FP", u["fp"]), ("KYTY_UE5_DECODER_ABI", u["abi"]),
            ("KYTY_LAUNCH_WAIT_BEFORE_ENTRY", "1"),      # the game starts after the compile, as on ASTRO
            ("KYTY_REFUSED_PROGRAMS", "1")]             # refused programs (<program cache>.refused): code=ue5 titles only, off in Kyty without the word (ASTRO never gets it)


def unity_row(p):
    """True for a `cache ... code=unity` title: its list's `<runtime>` shaders resolve from a per-player code store that nps5 builds from the
    player's own game files (nps5lib/unitycode); Kyty needs only KYTY_PIPELINE_LIST_CODE_STORE (no decoder words)."""
    return "code=unity" in (p.one("cache", "") or "").split()


PREDICTED_NAME = "pipelines.predicted.kyplst"
WITH_PREDICTED_NAME = "pipelines.with-predicted.kyplst"


def predicted_path(p):
    """games/<id>/pipelines.predicted.kyplst when the title's `cache` row says `predict=1` and the file is there, else None.
    Predicted rows (Kyty `kyty_pipeline_list predict`: pipelines of shaders no session drew, cloned from drawn siblings, level "~pred") are
    built after every recorded row and counted apart by the replay; a wrong guess costs prepare time and disk, never a picture. Default off."""
    if cache_opts(p).get("predict") != "1":
        return None
    path = os.path.join(p.dir, PREDICTED_NAME)
    return path if os.path.isfile(path) else None


def replay_list(ctx, runner=None):
    """The list the prepare and every start replay: the shipped list, or (predict=1, a predicted list next to it) the merge of both, made in
    the cache root and made again when an input is newer. Without a tool or on a failed merge: the shipped list (said once)."""
    pred = predicted_path(ctx.p)
    if pred is None or not os.path.isfile(ctx.list_path):
        return ctx.list_path
    out = os.path.join(ctx.root, WITH_PREDICTED_NAME)
    if os.path.isfile(out) and os.path.getmtime(out) >= max(os.path.getmtime(pred), os.path.getmtime(ctx.list_path)):
        return out
    try:
        tool = tool_path(ctx)
    except CacheError as e:
        print("predict: %s; the shipped list alone is replayed" % e, flush=True)
        return ctx.list_path
    os.makedirs(ctx.root, exist_ok=True)
    rc, text = (runner or default_runner)([tool, "merge", "--out", out + ".tmp", ctx.list_path, pred], env=ctx.environ, capture=True)
    if rc != 0 or not os.path.isfile(out + ".tmp"):
        print("predict: merging the predicted rows failed (%s); the shipped list alone is replayed" % (text.strip().splitlines() or ["?"])[-1], flush=True)
        return ctx.list_path
    os.replace(out + ".tmp", out)
    print("predict: replaying the shipped list with its predicted rows (%s)" % WITH_PREDICTED_NAME, flush=True)
    return out


def unity_store_path(ctx):
    return os.path.join(ctx.dir, ctx.tid + ".codestore")


def unity_words(ctx):
    return [("KYTY_PIPELINE_LIST_CODE_STORE", unity_store_path(ctx))] if unity_row(ctx.p) else []


def game_source(ctx):
    """The player's game files as a walk source (unitycode.sources): the package through the nps5-pkgfsd helper, else the folder (APP0)."""
    from unitycode import sources
    ps = runmod._pkgsource()
    game = ps.detect(ctx.titles, ctx.environ, ctx.scratch)
    words = dict(game["words"])
    return sources.open_game(ps, game.get("pkg"), words.get("NPS5_PKGFSD"), words.get("NPS5_PKG_CACHE_DIR"), ctx.titles.get("APP0") or game.get("app0"))


def unity_master_path(ctx):
    """The title's code store outside the stack dirs (nps5 build writes it, a prepare wipes only the dir copy)."""
    return os.path.join(ctx.root, ctx.tid + ".codestore")


def ensure_code_store(ctx, force=False, log=print):
    """code=unity: make sure the player's code store is there (a prepare wipes the cache dir; a first start has none). -> 'kept' | 'built' | None
    (not a code=unity title). Raises CacheError when the game files give no code: without it the list's runtime shaders stay unresolved."""
    if not unity_row(ctx.p):
        return None
    from unitycode import ensure
    try:
        return ensure.ensure_copy(unity_master_path(ctx), unity_store_path(ctx), ctx.tid, cache_opts(ctx.p).get("app_ver", ""),
                                  lambda: game_source(ctx), force=force, log=log)
    except (OSError, ValueError) as e:
        raise CacheError("code store of %s: %s" % (ctx.tid, e), 1)


def launch_words(ctx, app0):
    """The launch phase of a normal run on a prepared cache: every pipeline of the list (and of the player's own journal) is created
    again before the game starts, behind the loading card (KYTY_PIPELINE_REPLAY_ALL), together with the renderer's helper pipelines
    (KYTY_HELPER_PREWARM). On a prepared cache each one is a cache hit (about 3 s for 1,500 pipelines); whatever the caches lost since
    compiles there, not at its first draw."""
    o = cache_opts(ctx.p)
    ue5 = ue5_words(ctx) + unity_words(ctx)  # code=ue5: the eboot is still passed (a few executable shaders; the rest of the code comes from the game's shader library); code=unity: the code store
    exe = [("KYTY_PIPELINE_LIST_EXE", os.path.join(app0, "eboot.bin"))]   # a code=ue5 list can still hold executable shaders (SAROS: 41); without the eboot Kyty ignores the whole list
    return [("KYTY_PIPELINE_LIST", replay_list(ctx)), ("KYTY_PIPELINE_LIST_APP_VER", o.get("app_ver", ""))] + exe + \
        [("KYTY_PIPELINE_REPLAY_ALL", "1"), ("KYTY_HELPER_PREWARM", "1"),
            ("KYTY_PIPELINE_LIST_CACHE_LIMIT_MB", replay_limit_mb(o, driver_cap_mb(ctx.environ, o))), ("KYTY_DRIVER_CACHE_MAX_MB", str(driver_cap_mb(ctx.environ, o)))] + ue5 + \
        metalmod.launch_words(ctx.dir, os.path.join(ctx.p.dir, metalmod.LIST_NAME), ctx.environ)[0]


def run_cmd(tid, tag, scene, secs, words, cls="func"):
    cmd = [sys.executable, os.path.join(REPO, "scripts", "nps5"), "run", tid, "--class", cls, "--tag", tag, "--secs", str(secs)]
    if scene:
        cmd += ["--scene", scene]
    for k, v in words:
        cmd += ["--env", "%s=%s" % (k, v)]
    return cmd


def inside(path, root):
    r = os.path.realpath(root)
    return os.path.realpath(path).startswith(r + os.sep)


PLAYERKEEP_MARK = ".nps5-playerkeep"


def restore_playerkeep(dirpath, pkeep):
    """Put the player's journals / code store back from a keep dir a prepare left behind (interrupted between the move and the
    restore). The keep dir is never rmtree'd: it is removed (marker, then rmdir) only once every file is verified in place."""
    if not os.path.isdir(pkeep):
        return
    mark = os.path.join(pkeep, PLAYERKEEP_MARK)
    if not os.path.isfile(mark):
        raise CacheError("%s exists but is not a keep dir of nps5 (no %s): move it away" % (pkeep, PLAYERKEEP_MARK))
    os.makedirs(dirpath, exist_ok=True)
    for f in sorted(os.listdir(pkeep)):
        if f == PLAYERKEEP_MARK:
            continue
        src, dst = os.path.join(pkeep, f), os.path.join(dirpath, f)
        if os.path.exists(dst):
            raise CacheError("cannot restore %s: %s already exists; both stay where they are, resolve by hand" % (src, dst))
        os.replace(src, dst)
        if not os.path.isfile(dst):
            raise CacheError("restoring %s failed" % dst)
    os.remove(mark)
    os.rmdir(pkeep)


JOURNAL_SAVE_DIR = "journals"


def save_journals(ctx, stamp=None):
    """Before a prepare wipes the cache dir: copy the player's journals (<id>.pipelines.journal / <id>.shaders.journal = every pipeline
    and shader the sessions met, the harvest input of `nps5 cache merge --from`) to <cache root>/journals/<stamp>-<dir name>/. A prepare
    never deletes these (v1.4.5: a fresh prepare wiped the journal of a USER playtest before it was harvested). Only non-empty journals
    are kept (a non-empty pipeline journal; the shader journal with it when present); NPS5_PREPARE_SAVE_JOURNALS=0 turns it off. -> the folder written, or None."""
    if (ctx.environ.get("NPS5_PREPARE_SAVE_JOURNALS") or "1") == "0" or not os.path.isdir(ctx.dir):
        return None
    pj = os.path.join(ctx.dir, ctx.tid + ".pipelines.journal")
    if not (os.path.isfile(pj) and os.path.getsize(pj) > 0):
        return None
    names = [f for f in (ctx.tid + ".pipelines.journal", ctx.tid + ".shaders.journal") if os.path.isfile(os.path.join(ctx.dir, f))]
    out = os.path.join(ctx.root, JOURNAL_SAVE_DIR, "%s-%s" % (stamp or time.strftime("%Y%m%d-%H%M%S"), os.path.basename(ctx.dir)))
    os.makedirs(out, exist_ok=True)
    for f in names:
        shutil.copyfile(os.path.join(ctx.dir, f), os.path.join(out, f))
    print("prepare: the journals of earlier sessions are kept in %s (harvest: nps5 cache merge %s --from <that dir>)" % (out, ctx.tid), flush=True)
    return out


def rmtree_inside(path, root):
    if not inside(path, root):
        raise CacheError("refusing to delete %s: not inside %s" % (path, root))
    shutil.rmtree(path, ignore_errors=True)


def os_metal_dir(mid):
    d = subprocess.run(["getconf", "DARWIN_USER_CACHE_DIR"], capture_output=True, text=True).stdout.strip()
    return os.path.join(d, mid) if d else None


def tool_path(ctx):
    t = ctx.environ.get("NPS5_KYPLST_TOOL") or os.path.join(ctx.environ.get("NPS5_KYTY_DIR", ""), "build-arm64", "kyty_pipeline_list")
    if not (os.path.isfile(t) and os.access(t, os.X_OK)):
        raise CacheError("no pipeline-list tool at %s (build the kyty fork's kyty_pipeline_list, or set NPS5_KYPLST_TOOL)" % t, 2)
    return t


def scene_names(ctx, wanted):
    rows = [r[0] for r in ctx.p.scenes() if r and "*" not in r[0]]
    if wanted:
        g = runmod._game()
        for w in wanted:
            if g.scene_lookup(ctx.p.scenes(), w) is None:
                raise CacheError("scene %s is not defined in games/%s/scenes.tsv" % (w, ctx.tid), 2)
        return wanted
    return rows


def app0_of(ctx, dry=False):
    a = ctx.titles.get("APP0")
    if not a and dry:
        return "<APP0 from titles/%s.env>" % ctx.tid
    if not a:
        raise CacheError("no GAME (or APP0) in titles/%s.env" % ctx.tid, 2)
    g = ctx.titles.get("_GAME")
    if g and not dry and not g.get("made"):           # GAME is a package: its game folder is made once (pkgsource.make_game_folder)
        ps = runmod._pkgsource(); w = dict(g["words"])
        try:
            ps.make_game_folder(g["pkg"], w.get("NPS5_PKGFSD", ""), a, w.get("NPS5_PKG_CACHE_DIR"), ps.stubs_tool(ctx.environ),
                                log=lambda m: print(m, file=sys.stderr))
        except OSError as e:
            raise CacheError("cannot make the game folder from %s: %s" % (g["pkg"], e), 2)
        g["made"] = True
    return a


# ---------------------------------------------------------------- status (pure on files)
def read_kv(path):
    out = {}
    try:
        with open(path) as f:
            for line in f:
                if line.strip() and not line.startswith("#") and "=" in line:
                    k, _, v = line.rstrip("\n").partition("=")
                    out[k] = v
    except OSError:
        return None
    return out


def status(ctx):
    """-> (state, lines). fresh: no cache for this key and none older. partial: dir without prepared.tsv. prepared: prepared.tsv with
    this key. stale: only caches of other keys exist (fields that differ are named)."""
    lines = ["title %s gpu %s: stack key %s" % (ctx.tid, ctx.gpu, ctx.key),
             "  list %s kyty %s kk %s ps5recomp %s hw %s" % (ctx.list_sha[:12], ctx.commits["kyty"], ctx.commits["kk"], ctx.commits["ps5recomp"], ctx.hw)]
    unk = [k for k in ("kyty", "kk", "ps5recomp") if ctx.commits[k] == "unknown"]
    if unk:
        lines.append("  warning: no commit known for %s (set NPS5_KYTY_DIR / NPS5_KK_DIR / NPS5_RECOMP_DIR to git checkouts, or NPS5_STACK_KYTY / "
                     "NPS5_STACK_KK / NPS5_STACK_RECOMP to an identity): the key does not track them, so a cache built by another build of them "
                     "would be reused" % ", ".join(unk))
    if ue5_row(ctx.p) and ctx.list_sha != "none":
        store = os.path.join(ctx.dir, ctx.tid + ".codestore")
        held = "code store %d bytes" % os.path.getsize(store) if os.path.isfile(store) else "no code store yet (it is written by the first start)"
        return "prepared", lines + ["  " + UE5_NOTE + ": " + held + " (cache dir %s)" % ctx.dir]
    if ctx.list_sha == "none":
        return "fresh", lines + ["  no games/%s/pipelines.kyplst: nothing to prepare" % ctx.tid]
    prep = read_kv(os.path.join(ctx.dir, "prepared.tsv"))
    if prep is not None and prep.get("key") == ctx.key and prep.get("rc") == "0" and ctx.incremental and prep.get("list") not in (None, ctx.list_sha):
        return "stale", lines + ["  STALE: the pipeline list changed since this cache was prepared (%s -> %s); an incremental prepare builds only what is new: "
                                 "nps5 cache prepare %s" % (prep["list"][:12], ctx.list_sha[:12], ctx.tid)]
    if prep is not None and ctx.stable_dir and prep.get("rc") == "0" and prep.get("hw") in (None, ctx.hw):
        # stable dir: the stack may have moved on since the prepare (STACK.txt keeps the history); Kyty / KK / the libcache judge their own files
        ms = metalmod.index_rows(os.path.join(ctx.dir, metalmod.OUT_NAME))[1]
        gs = metalmod.gfx_index_rows(os.path.join(ctx.dir, metalmod.OUT_NAME))[1]
        mline = ["  Metal shaders: %d generated kernels, %d graphics pairs" % (ms, gs)] if ms or gs else []
        moved = [k for k in KEY_FIELDS if k != "list" and prep.get(k) not in (None, ctx.identity()[k])]
        osp = ["  OS stores pending: this dir came from an older OS build (%s); the Metal archive / library cache / driver cache are rebuilt by the launch replay at the next start" % prep.get("os_from", "?")] if prep.get("os_stores") == "pending" else []
        return "prepared", lines + ["  prepared %s (%s pipelines): %s (stable dir%s)" % (prep.get("date", "?"), prep.get("pipelines", "?"), ctx.dir,
                                    "; built by another " + "/".join(moved) + ": the stores revalidate themselves at the next start" if moved else "")] + osp + mline
    if prep is not None and prep.get("key") == ctx.key and prep.get("rc") == "0":      # no rc line = a torn or foreign file, not a pass
        ms = metalmod.index_rows(os.path.join(ctx.dir, metalmod.OUT_NAME))[1]
        gs = metalmod.gfx_index_rows(os.path.join(ctx.dir, metalmod.OUT_NAME))[1]
        mline = ["  Metal shaders: %d generated kernels, %d graphics pairs%s" % (ms, gs, "" if metalmod.enabled(ctx.environ) else " (off: NPS5_METAL_SHADERS=0)")] if ms or gs or prep.get("metal_shaders") else []
        return "prepared", lines + ["  prepared %s (%s pipelines): %s" % (prep.get("date", "?"), prep.get("pipelines", "?"), ctx.dir)] + mline
    if os.path.isdir(ctx.dir):
        rs = prepstate.read(ctx.dir) if prepstate.enabled(ctx.environ) else None
        if rs and rs.get("stage") in prepstate.RESUMABLE and rs.get("list") == ctx.list_sha:
            done = [rs.get(k) for k in ("p2_done", "p2_total")] if rs["stage"] in ("pass2", "pass2-done", "final-done") else [rs.get("p1_done"), rs.get("p1_total")]
            n = prepstate.card_note(*done)
            return "partial", lines + ["  %s: a prepare was stopped at stage %s%s; `nps5 cache prepare %s` continues it" % (
                ctx.dir, rs["stage"], " (%s)" % n.replace("resuming (", "").rstrip(")") if n else "", ctx.tid)]
        return "partial", lines + ["  %s exists without a good prepared.tsv: run nps5 cache prepare %s" % (ctx.dir, ctx.tid)]
    others = []
    if os.path.isdir(ctx.root):
        for d in sorted(os.listdir(ctx.root)):
            pr = read_kv(os.path.join(ctx.root, d, "prepared.tsv"))
            if pr and pr.get("key"):
                diff = [k for k in KEY_FIELDS if pr.get(k) != ctx.identity()[k]]
                others.append((d, pr.get("date", "?"), diff))
    if others:
        d, date, diff = others[-1]
        return "stale", lines + ["  STALE: the cache %s (prepared %s) was built for another stack; changed: %s" % (d, date, ", ".join(diff) or "?"),
                                 "  first visits will stutter: nps5 cache prepare %s" % ctx.tid]
    return "fresh", lines + ["  no prepared cache: first visits will stutter: nps5 cache prepare %s" % ctx.tid]


# ---------------------------------------------------------------- list counts and review block
def parse_info(text):
    """kyty_pipeline_list info -> dict(shaders, permutations, pipelines, vertex, pixel, compute) (ints) and title / version (strings)."""
    d = {}
    for k in ("shaders", "permutations", "pipelines", "vertex", "pixel", "compute"):
        m = re.search(r"\b%s (\d+)" % k, text)
        if m:
            d[k] = int(m.group(1))
    m = re.search(r"title (\S+), version ([^,\s]+)", text)
    if m:
        d["title"], d["version"] = m.group(1), m.group(2)
    return d


def parse_scene_tags(text):
    """kyty_pipeline_list info -> {scene: pipelines tagged with it} ('  level <name>: <n> pipelines' lines). A recording made by a
    runtime that names the current scene (nps5_vfs_current_scene) tags each pipeline with the scene it was first needed in; export keeps
    the tag and merge unions them. `shader_prepare=scene` needs them: a start whose scene has no tagged pipeline prepares everything."""
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^\s*level (\S+): (\d+) pipelines?\s*$", text, re.M)}


def scene_tag_line(tags):
    if not tags:
        return "scene tags: none (shader_prepare=scene prepares everything; record with the current runtime to get them)"
    return "scene tags: %d pipeline tag(s) in %d scene(s): %s" % (sum(tags.values()), len(tags), ", ".join("%s %d" % kv for kv in sorted(tags.items())))


def stage_summary(d):
    """'shaders 832 (vertex 479, pixel 230, compute 123), permutations 878, pipelines 1544' (the .verified record's wording)."""
    return "shaders %d (vertex %d, pixel %d, compute %d), permutations %d, pipelines %d" % tuple(
        d.get(k, 0) for k in ("shaders", "vertex", "pixel", "compute", "permutations", "pipelines"))


def new_counts(before, after):
    return {k: after.get(k, 0) - before.get(k, 0) for k in ("shaders", "vertex", "pixel", "compute", "permutations", "pipelines")}


PRIVATE = []      # paths of this invocation that must never be printed (the game folder), set by cmd_share


def scrub(text, environ=None):
    """Tool output / errors may carry the user's paths: home and scratch are replaced before anything is printed."""
    e = environ or os.environ
    for v, w in [(x, "<game>") for x in PRIVATE] + [(e.get("NPS5_SCRATCH"), "<scratch>"), (REPO, "<repo>"), (e.get("HOME"), "~"), (os.path.expanduser("~"), "~")]:
        if v and len(v) > 1:
            text = text.replace(v, w)
    return re.sub(r"/Users/[^/\s]+", "~", text)


def count_diff(before, after):
    return ", ".join("%s %d%s" % (k, after.get(k, 0), "" if k not in before else " (%+d)" % (after.get(k, 0) - before[k])) for k in ("shaders", "permutations", "pipelines"))


# ---------------------------------------------------------------- check results (pure)
def parse_check(err_text, frame_ms):
    """-> dict(libraries, slow_libraries, archive_hits, compiled, slow_pipelines, stalls, stall_s, worst_ms, red). From one run's err log
    ([kk-archive] stats line, last one wins) and its per-frame times in ms."""
    d = dict(libraries=None, archive_hits=None, compiled=None, slow_pipelines=None)
    m = re.findall(r"\[kk-archive\] stats[^\n]*libraries (\d+) \((\d+) slow, (\d+) ms\), pipelines archive-hit (\d+) \((\d+) ms\) compiled (\d+) \((\d+) slow, (\d+) ms\)", err_text)
    if m:
        a = m[-1]
        d.update(libraries=int(a[0]), slow_libraries=int(a[1]), archive_hits=int(a[3]), compiled=int(a[5]), slow_pipelines=int(a[6]))
    big = [x for x in frame_ms if x > STALL_MS]
    d.update(stalls=len(big), stall_s=round(sum(big) / 1000.0, 2), worst_ms=round(max(frame_ms), 1) if frame_ms else None,
             red=sorted(set(re.findall(r"\[RED\] ?(\S+)", err_text)))[:5])
    return d


def check_row(scene, rc, res):
    f = lambda v: "-" if v is None else str(v)
    return "\t".join([scene, f(rc), f(res["compiled"]), f(res["libraries"]), f(res["stalls"]), f(res["stall_s"]), f(res["worst_ms"]), ",".join(res["red"]) or "-"])


# ---------------------------------------------------------------- subcommands
def _call(cmd, ctx, runner):
    t0 = time.time()
    rc = runner(cmd, env=dict(ctx.environ, NPS5_RUN_REASON=ctx.environ.get("NPS5_RUN_REASON") or "nps5 cache (%s)" % cmd[cmd.index("--tag") + 1]))
    ctx.last_pass = (cmd[cmd.index("--tag") + 1], rc, t0)   # what the last pass of this command ended with (prepresume: stop or failure)
    return rc


def cmd_record(ctx, o, runner):
    rc_all = 0
    for s in scene_names(ctx, o["scene"]):
        d = os.path.join(ctx.root, "rec", s)
        if os.path.isfile(os.path.join(d, ctx.tid + ".pipelines.journal")):
            print("record %s: exists, skipped (rm -r %s to redo)" % (s, d)); continue
        words = cache_env(ctx.tid, d, metal_id(ctx.gpu, ctx.tid, "rec"), with_libcache=False)
        cmd = run_cmd(ctx.tid, "cache-rec-" + s, s, o["secs"] or 180, words)
        if o["dry"]:
            print("[dry-run] mkdir -p %s && %s" % (d, " ".join(shlex.quote(c) for c in cmd))); continue
        rmtree_inside(d, ctx.root); os.makedirs(d)
        rc = _call(cmd, ctx, runner)
        for junk in ("kk-archive", ctx.tid + ".bin", ctx.tid + ".programs.bin"):   # keep only the journals: the recording
            p = os.path.join(d, junk)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else (os.path.exists(p) and os.remove(p))
        print("record %s: rc=%s" % (s, rc)); rc_all = rc_all or (1 if rc else 0)
    return rc_all


def export_base_words(ctx, rebuild=False):
    """Extra words for `kyty_pipeline_list export` of a player's or a recording's journals.
    `--base <shipped list>`: the emulator journals only the shaders it compiled itself; a permutation it took from the installed list is in
    no journal, and a recorded pipeline with such a stage is dropped without the list (a player with a complete list exported nothing:
    2,804 records -> 0, 2026-11-27). Default on when the shipped list exists; not for --rebuild (the committed list must stay out), not for
    code=ue5 titles unless NPS5_CACHE_EXPORT_BASE=1 (their base lists hold runtime shaders: untested here); =0 switches it off.
    `--identity-aliases` (NPS5_CACHE_IDENTITY_ALIASES=1, default off): stage identities of older specialization layouts resolve too."""
    e = ctx.environ.get("NPS5_CACHE_EXPORT_BASE", "")
    w = []
    if e != "0" and not rebuild and os.path.isfile(ctx.list_path) and (e == "1" or not ue5_row(ctx.p)):
        w += ["--base", ctx.list_path]
    if ctx.environ.get("NPS5_CACHE_IDENTITY_ALIASES", "") == "1":
        w += ["--identity-aliases"]
    return w


def recordings(ctx, extra):
    out = []
    for base in [os.path.join(ctx.root, "rec")] if not extra else []:
        if os.path.isdir(base):
            out += [os.path.join(base, d) for d in sorted(os.listdir(base))]
    out += list(extra)
    return [d for d in out if os.path.isfile(os.path.join(d, ctx.tid + ".pipelines.journal")) and os.path.isfile(os.path.join(d, ctx.tid + ".shaders.journal"))]


def repair_compute_infos(path):
    """A merged candidate's compute input infos must derive the static key each entry was recorded with (kyplst.py: dirty padding of
    lists recorded before async_compute / dispatch_dimensions_indirect existed). Every merge input can bring such entries back (an old
    list, a retargeted one, an upstream list), and the replay then builds keys no dispatch asks for while the game compiles the real
    ones live in every start (seen 2026-12-01: a retargeted list with 61 such entries, 10 permutations compiled at each start). Repaired in
    place; -> the kyplst stats, or None for a file that is not a KYPLST1 list (fake tools in tests)."""
    with open(path, "rb") as f:
        if f.read(len(kyplstmod.MAGIC)) != kyplstmod.MAGIC:
            return None
    try:
        st = kyplstmod.check(path)
        if st["repaired"]:
            st = kyplstmod.fix(path, path)
    except (OSError, kyplstmod.FormatError) as e:
        raise CacheError("%s: compute input infos could not be checked (%s); the candidate is NOT adopted" % (path, e))
    if st["repaired"]:
        print("kyplst: repaired %d compute input info(s) whose padding derived another key (%s)" % (st["repaired"], kyplstmod._line(st)))
    return st


def cmd_merge(ctx, o, runner):
    if o["contrib"]:
        return cmd_merge_contrib(ctx, o, runner)
    tool, app0 = tool_path(ctx), app0_of(ctx)
    recs = recordings(ctx, o["from"])
    if not recs:
        raise CacheError("no recordings (run `nps5 cache record %s`, or give --from DIR holding %s.{shaders,pipelines}.journal)" % (ctx.tid, ctx.tid))
    out_dir = os.path.join(ctx.root, "lists"); os.makedirs(out_dir, exist_ok=True)
    lists = [] if (o["rebuild"] or not os.path.isfile(ctx.list_path)) else [ctx.list_path]
    failed = []
    for d in recs:
        n = os.path.basename(d.rstrip("/"))
        out = os.path.join(out_dir, n + ".kyplst")
        r = runner([tool, "export", "--out", out, "--game", app0, "--shaders", os.path.join(d, ctx.tid + ".shaders.journal"),
                    "--pipelines", os.path.join(d, ctx.tid + ".pipelines.journal"), "--producer", "nps5-cache-" + n] + export_base_words(ctx, o["rebuild"]),
                   env=ctx.environ, capture=True)
        if r[0] != 0:
            print("export %s FAILED:\n%s" % (n, r[1])); failed.append(n); continue
        lists.append(out); print("export %s: ok" % n)
    cand = os.path.join(ctx.root, "merged.kyplst")
    r = runner([tool, "merge", "--out", cand] + lists, env=ctx.environ, capture=True)
    if r[0] != 0:
        raise CacheError("merge failed:\n%s" % r[1])
    repair_compute_infos(cand)
    cand_info = runner([tool, "info", cand], env=ctx.environ, capture=True)[1]
    new = parse_info(cand_info)
    old = parse_info(runner([tool, "info", ctx.list_path], env=ctx.environ, capture=True)[1]) if os.path.isfile(ctx.list_path) else {}
    print("merged %d list(s)%s -> %s\n  %s\n  %s" % (len(lists), " (rebuild: committed list not included)" if o["rebuild"] else "", cand, count_diff(old, new),
                                                   scene_tag_line(parse_scene_tags(cand_info))))
    if failed:
        # a list merged from fewer recordings than were given is smaller than intended, silently so with --rebuild
        print("merge: %d recording(s) could not be exported (%s): the candidate is incomplete and was NOT adopted" % (len(failed), ", ".join(failed)))
        return 1
    if o["write"]:
        shutil.copyfile(cand, ctx.list_path + ".tmp"); os.replace(ctx.list_path + ".tmp", ctx.list_path)
        try: os.remove(ctx.list_path + ".verified")
        except OSError: pass
        print("wrote %s; its .verified is removed: run `nps5 cache verify-list %s` before committing" % (ctx.list_path, ctx.tid))
    else:
        print("candidate only; `nps5 cache verify-list %s --list %s` then --write (or copy it) to adopt it" % (ctx.tid, cand))
    return 0


# ---------------------------------------------------------------- share (users) and contrib merge (maintainers)
def kyplst_rules(path_rel, data, sidecar):
    """scripts/nps5_check.py's rules for a list (single zstd frame, size cap, no payload, .verified for these bytes): -> problems."""
    spec = importlib.util.spec_from_file_location("nps5_check_for_share", os.path.join(HERE, "..", "nps5_check.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.check_kyplst(path_rel, data, sidecar)


def journal_dirs(ctx, extra):
    """Directories that hold this title's shader + pipeline journals: --from dirs, else rec/*, the cache dirs of every stack key and
    their verify clones under <scratch>/cache/<id>/."""
    cands = list(extra)
    if not extra and os.path.isdir(ctx.root):
        for dp, dn, _ in os.walk(ctx.root):
            if os.path.relpath(dp, ctx.root).count(os.sep) >= 3:
                dn[:] = []; continue
            cands.append(dp)
    seen, out = set(), []
    for d in cands:
        r = os.path.realpath(d)
        if r in seen or not (os.path.isfile(os.path.join(d, ctx.tid + ".pipelines.journal")) and os.path.isfile(os.path.join(d, ctx.tid + ".shaders.journal"))):
            continue
        seen.add(r); out.append(d)
    return out


def machine_class(environ):
    try:
        import hw as hwmod
        h = hwmod.detect(environ)
        return (h.get("class") or h.get("chip_key") or "unknown") if h else "unknown"
    except Exception:
        return "unknown"


def same_version(a, b, what_a, what_b):
    """A list is for ONE title and ONE app version: other versions have other shaders (their own list)."""
    if a.get("title") != b.get("title") or a.get("version") != b.get("version"):
        raise CacheError("%s is for %s %s but %s is for %s %s: lists are per game version, never mixed (a new version gets its own list)" % (
            what_a, a.get("title"), a.get("version"), what_b, b.get("title"), b.get("version")), 2)


def pr_texts(tid, name, ver, new, cls, commit):
    title = "Shader list: %s %s, +%d pipelines" % (tid, ver, new["pipelines"])
    body = ("%s\n\n- title / version: %s %s\n- nps5 commit: %s\n- machine class: %s\n- new vs the shipped list: %s\n\n"
            "- [x] The list holds keys and hashes only: no game code, no game data (`nps5 cache share` verified it against my own copy of the game)\n\n"
            "AI assistance: <yes / no; if yes which agent, and a person read this>\n" % (title, tid, ver, commit, cls, stage_summary(new)))
    return title, body


def cmd_share(ctx, o, runner):
    tool = tool_path(ctx)
    dirs = journal_dirs(ctx, o["from"])
    if not dirs:
        raise CacheError("no journals for %s found (play the title with `nps5 run`, or point --from at a folder holding %s.shaders.journal and %s.pipelines.journal)" % (ctx.tid, ctx.tid, ctx.tid))
    app0 = app0_of(ctx); PRIVATE[:] = [app0, os.path.dirname(app0), os.path.dirname(os.path.dirname(os.path.dirname(ctx.list_path)))]
    work = os.path.join(ctx.root, "share"); rmtree_inside(work, ctx.root) if os.path.isdir(work) else None; os.makedirs(work)
    commit = (runmod.commit_of(REPO) or "unknown")[:12]
    cls = machine_class(ctx.environ)
    producer = "nps5-share %s %s" % (commit, cls)
    exp = []
    for i, d in enumerate(dirs):
        out = os.path.join(work, "j%d.kyplst" % i)
        xw = []
        if ue5_row(ctx.p) or unity_row(ctx.p):     # code=ue5 / code=unity: nearly every journaled shader is runtime code, found only in the player's code store
            store = next((q for q in (os.path.join(d, ctx.tid + ".codestore"), os.path.join(ctx.dir, ctx.tid + ".codestore")) if os.path.isfile(q)), "")
            xw = ["--runtime-code"] + (["--code-store", store] if store else [])
        rc, text = runner([tool, "export", "--out", out, "--game", app0, "--shaders", os.path.join(d, ctx.tid + ".shaders.journal"),
                           "--pipelines", os.path.join(d, ctx.tid + ".pipelines.journal"), "--producer", producer] + xw + export_base_words(ctx),
                          env=ctx.environ, capture=True)
        if rc != 0:
            print("share: could not export journal set %d: %s" % (i + 1, scrub(text.strip().splitlines()[-1] if text.strip() else "?", ctx.environ))); continue
        exp.append(out)
    if not exp:
        raise CacheError("none of the %d journal set(s) could be exported against your game copy" % len(dirs))
    mine = os.path.join(work, "mine.kyplst")
    rc, text = runner([tool, "merge", "--out", mine, "--producer", producer] + exp, env=ctx.environ, capture=True)
    if rc != 0:
        raise CacheError("merge of your journals failed: %s" % scrub(text.strip().splitlines()[-1] if text.strip() else "?", ctx.environ))
    # journals recorded by an older build carry dirty compute padding; verify-list below refuses such a list, so the player's own
    # contribution would be deleted for a defect the merge path repairs (review 2026-12-01): repair it here as well
    repair_compute_infos(mine)
    mi = parse_info(runner([tool, "info", mine], env=ctx.environ, capture=True)[1])
    shipped = os.path.isfile(ctx.list_path)
    si = parse_info(runner([tool, "info", ctx.list_path], env=ctx.environ, capture=True)[1]) if shipped else {}
    if shipped:
        same_version(mi, si, "your journals", "the shipped list")
    union = os.path.join(work, "union.kyplst")
    if shipped:
        rc, text = runner([tool, "merge", "--out", union, ctx.list_path, mine], env=ctx.environ, capture=True)
        if rc != 0:
            raise CacheError("could not compare with the shipped list: %s" % scrub(text.strip().splitlines()[-1] if text.strip() else "?", ctx.environ))
        ui = parse_info(runner([tool, "info", union], env=ctx.environ, capture=True)[1])
    else:
        ui = mi
    new = new_counts(si, ui)
    print("title %s %s, %d journal set(s) from your machine" % (mi.get("title"), mi.get("version"), len(dirs)))
    print("your list:    %s" % stage_summary(mi))
    print("shipped list: %s" % (stage_summary(si) if shipped else "none"))
    print("NEW:          %s" % stage_summary(new))
    if new["pipelines"] <= 0 and new["permutations"] <= 0 and new["shaders"] <= 0:
        print("Thanks! Your journals hold nothing the shipped list does not already have: there is nothing to share.")
        return 0
    # The contribution: the user's own list. The tool has no `subtract`, so entries already shipped stay in it; the maintainer merge dedupes.
    h = file_sha(mine)[:8]
    cdir = os.path.join(os.path.dirname(ctx.list_path), "contrib"); os.makedirs(cdir, exist_ok=True)
    name = "%s-%s.kyplst" % (time.strftime("%Y-%m-%d", time.gmtime()), h)
    dest = os.path.join(cdir, name)
    shutil.copyfile(mine, dest)
    rel = "games/%s/contrib/%s" % (ctx.tid, name)
    print("wrote %s (keys and hashes of %d pipelines, %d of them new)" % (rel, mi.get("pipelines", 0), new["pipelines"]))
    vo = dict(o, quiet=True, list=dest, shaders=[os.path.join(d, ctx.tid + ".shaders.journal") for d in dirs])
    if cmd_verify_list(ctx, vo, runner) != 0:
        os.remove(dest); print("share: the list did NOT pass; it was deleted. Nothing to send. Please open an issue with the message above."); return 1
    with open(dest, "rb") as f: data = f.read()
    try:
        with open(dest + ".verified", "rb") as f: side = f.read()
    except OSError:
        side = b""
    bad = kyplst_rules(rel, data, side)
    if bad:
        for f in (dest, dest + ".verified"):
            try: os.remove(f)
            except OSError: pass
        print("share: the repository's list rules reject it; it was deleted:\n  " + "\n  ".join(bad)); return 1
    print("share: passed the no-game-code proof and the list rules (one zstd frame, size cap, no payload).")
    ver = mi.get("version")
    title, body = pr_texts(ctx.tid, name, ver, new, cls, commit)
    print("\nNEXT STEPS. Send these two files (both small, keys only):\n  %s\n  %s.verified\n" % (rel, rel))
    print("With git:\n  gh repo fork --remote --remote-name fork   # once\n  git switch -c share-%s-%s\n  git add %s %s.verified\n"
          "  git commit -m %s\n  git push -u fork HEAD\n  gh pr create --title %s --body-file <(printf '%%s' \"$BODY\")" % (ctx.tid, h, rel, rel, shlex.quote(title), shlex.quote(title)))
    print("\nWithout git: open a 'Shader list' issue (New issue -> Shader list) and attach both files. PR / issue text:\n---\n%s---" % body)
    if o.get("pr"):
        return open_pr(ctx, o, rel, h, title, body, runner)
    print("(`nps5 cache share %s --pr` does the git / gh steps for you after asking.)" % ctx.tid)
    return 0


def open_pr(ctx, o, rel, h, title, body, runner):
    if runner(["gh", "auth", "status"], env=ctx.environ, capture=True)[0] != 0:
        print("share --pr: gh is not logged in (`gh auth login`); use the steps above."); return 1
    steps = ["gh repo fork --remote --remote-name fork   (skipped if the fork exists)", "git switch -c share-%s-%s" % (ctx.tid, h),
             "git add %s %s.verified; git commit" % (rel, rel), "git push -u fork share-%s-%s   <- publishes to YOUR fork on GitHub" % (ctx.tid, h),
             "gh pr create   <- opens a public pull request"]
    print("\n--pr will run, in %s:\n  %s" % (REPO, "\n  ".join(steps)))
    try:
        ans = (o.get("confirm") or input)("Push and open the pull request? [y/N] ")
    except EOFError:                                       # no terminal to ask: the answer is no
        ans = ""
    if ans.strip().lower() not in ("y", "yes"):
        print("Nothing was pushed or created."); return 0
    git = lambda *a: runner(["git", "-C", REPO] + list(a), env=ctx.environ, capture=True)
    runner(["gh", "repo", "fork", "--remote", "--remote-name", "fork"], env=ctx.environ, capture=True)
    br = "share-%s-%s" % (ctx.tid, h)
    # the commit names its two files: whatever else is staged in the user's clone is not committed and not published
    for cmd in (["switch", "-c", br], ["add", rel, rel + ".verified"], ["commit", "-m", title, "--", rel, rel + ".verified"], ["push", "-u", "fork", br]):
        rc, text = git(*cmd)
        if rc != 0:
            print("share --pr: git %s failed: %s" % (cmd[0], scrub(text.strip()[-300:], ctx.environ))); return 1
    rc, text = runner(["gh", "pr", "create", "--title", title, "--body", body], env=ctx.environ, capture=True)
    print(scrub(text.strip(), ctx.environ)); return 0 if rc == 0 else 1


def cmd_merge_contrib(ctx, o, runner):
    tool = tool_path(ctx)
    if not os.path.isfile(ctx.list_path):
        raise CacheError("no shipped list to fold into: %s" % ctx.list_path, 2)
    si = parse_info(runner([tool, "info", ctx.list_path], env=ctx.environ, capture=True)[1])
    prov = os.path.join(os.path.dirname(ctx.list_path), "pipelines.contrib.tsv")
    done = set()
    if os.path.isfile(prov):
        done = {l.split("\t")[1] for l in open(prov) if l.strip() and not l.startswith("#") and "\t" in l}
    good = []
    for c in o["contrib"]:
        if c.endswith(".verified") or not os.path.isfile(c):
            continue
        rel = "games/%s/contrib/%s" % (ctx.tid, os.path.basename(c))
        data = open(c, "rb").read()
        try: side = open(c + ".verified", "rb").read()
        except OSError: side = b""
        bad = kyplst_rules(rel, data, side)
        if bad:
            raise CacheError("%s refused: %s" % (rel, "; ".join(bad)), 2)
        ci = parse_info(runner([tool, "info", c], env=ctx.environ, capture=True)[1])
        same_version(ci, si, rel, "the shipped list")
        good.append((c, ci, hashlib.sha256(data).hexdigest()[:8]))
    if not good:
        raise CacheError("no contribution files given (--contrib games/%s/contrib/*.kyplst)" % ctx.tid, 2)
    out = os.path.join(ctx.root, "merged-contrib.kyplst"); os.makedirs(ctx.root, exist_ok=True)
    rc, text = runner([tool, "merge", "--out", out, ctx.list_path] + [g[0] for g in good], env=ctx.environ, capture=True)
    if rc != 0:
        raise CacheError("merge failed: %s" % scrub(text.strip()[-300:], ctx.environ))
    repair_compute_infos(out)
    ui = parse_info(runner([tool, "info", out], env=ctx.environ, capture=True)[1])
    print("folded %d contribution(s) into %s %s\n  before: %s\n  after:  %s\n  gained: %s" % (
        len(good), ui.get("title"), ui.get("version"), stage_summary(si), stage_summary(ui), stage_summary(new_counts(si, ui))))
    if not o["write"]:
        print("candidate only (%s); add --write to adopt it" % out); return 0
    rows = [(c, sha) for c, _, sha in good if sha not in done]
    shutil.copyfile(out, ctx.list_path + ".tmp"); os.replace(ctx.list_path + ".tmp", ctx.list_path)
    try: os.remove(ctx.list_path + ".verified")
    except OSError: pass
    new_file = not os.path.isfile(prov)
    with open(prov, "a") as f:
        if new_file:
            f.write("# provenance of pipelines.kyplst: one row per folded contribution (date, sha256 prefix, its own counts). No names.\n")
        for c, sha in rows:
            ci = next(g[1] for g in good if g[0] == c)
            f.write("%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d", time.gmtime()), sha, stage_summary(ci)))
    print("wrote %s; provenance: %d contribution(s) recorded in total (%d new rows); its .verified is removed: run `nps5 cache verify-list %s`, then git rm the folded contrib files" % (
        ctx.list_path, len(done) + len(rows), len(rows), ctx.tid))
    return 0


def cmd_verify_list(ctx, o, runner):
    lst = o["list"] or ctx.list_path
    if not os.path.isfile(lst):
        raise CacheError("no list %s" % lst, 2)
    tool = tool_path(ctx)
    with open(lst, "rb") as f:
        is_kyplst = f.read(len(kyplstmod.MAGIC)) == kyplstmod.MAGIC
    if is_kyplst:
        try:
            st = kyplstmod.check(lst)
        except (OSError, kyplstmod.FormatError) as e:
            print("verify-list: compute input infos could not be checked (%s); do not commit this list" % e); return 1
        if st["repaired"]:
            print("verify-list: %d compute input info(s) derive another key than recorded (%s); run `python3 -I scripts/nps5lib/kyplst.py fix "
                  "LIST LIST` (nps5 cache merge does it); do not commit this list" % (st["repaired"], kyplstmod._line(st)))
            return 1
    before = parse_info(runner([tool, "info", ctx.list_path], env=ctx.environ, capture=True)[1]) if os.path.isfile(ctx.list_path) and lst != ctx.list_path else {}
    r = runner([tool, "check", lst, "--game", app0_of(ctx)], env=ctx.environ, capture=True)
    print(scrub(r[1].strip().splitlines()[-1], ctx.environ) if r[1].strip() else "check: (no output)")
    if r[0] != 0:
        print("verify-list: `check` FAILED; do not commit this list"); return 1
    script = os.path.join(REPO, "scripts", "verify-pipeline-list.sh")
    cmd = ["bash", script, lst, app0_of(ctx)] + sum([["%s" % j] for j in o["shaders"]], [])
    if o.get("quiet"):                                     # share: nothing but scrubbed text reaches the terminal
        rc, text = runner(cmd, env=dict(ctx.environ, NPS5_KYPLST_TOOL=tool), capture=True)
        print(scrub(text.strip(), ctx.environ))
    else:
        rc = runner(cmd, env=dict(ctx.environ, NPS5_KYPLST_TOOL=tool))
    if rc != 0:
        return 1
    after = parse_info(runner([tool, "info", lst], env=ctx.environ, capture=True)[1])
    if o.get("quiet"):
        return 0
    print("review block for the PR: %s" % count_diff(before, after))
    return 0


PROGRESS_RE = re.compile(r"^(?:\[[^\]]*\]\s*)?((?:Shader precompile|Pipeline replay|Prepare shaders|Helper prewarm): .*)$", re.M)


def progress_line(text):
    """The newest progress line of a prepare's log ('Pipeline replay: 512/1544 (33%): ...'), shortened for a terminal; '' when none."""
    m = PROGRESS_RE.findall(text)
    return m[-1].strip()[:110] if m else ""


REPLAY_COUNT_RE = re.compile(r"Pipeline replay: (\d+)/(\d+)")


def replay_counts(line):
    """'Pipeline replay: 512/1544 (33%): ...' -> (512, 1544); None for any other line."""
    m = REPLAY_COUNT_RE.search(line or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


class ProgressTail(threading.Thread):
    """While a prepare pass runs, print its newest progress line to the terminal every few seconds (the window shows the same count on
    the loading card). Reads the tail of run.out / run.err of the run folder; never fails the prepare. on_line(line) (prepresume) is
    called with each new line, so the prepare can record how far the pass got."""
    def __init__(self, run_dir, label, every=5.0, out=None, on_line=None):
        super().__init__(daemon=True)
        self.run_dir, self.label, self.every, self.out, self.stop, self.last = run_dir, label, every, out or sys.stdout, threading.Event(), ""
        self.on_line, self.t0 = on_line, time.time()

    def poll(self, since=0.0):
        best = ""
        for n in ("run.out", "run.err"):
            try:
                p = os.path.join(self.run_dir, n)
                if os.stat(p).st_mtime < since:
                    continue                        # the previous pass's log
                with open(p, "rb") as f:
                    f.seek(max(0, os.path.getsize(p) - 65536))
                    line = progress_line(f.read().decode(errors="replace"))
                if line and (not best or line.startswith("Prepare shaders: done")):
                    best = line
            except OSError:
                pass
        return best

    def run(self):
        while not self.stop.wait(self.every):
            line = self.poll(self.t0 - 2)
            if line and line != self.last:
                self.last = line
                print("prepare: %s: %s" % (self.label, line), file=self.out, flush=True)
                self._hook(line)

    def _hook(self, line):
        if self.on_line:
            try:
                self.on_line(line)
            except Exception:
                pass

    def final(self):
        """After the pass: hand its last progress line to on_line once more (a pass shorter than one poll period has none yet)."""
        line = self.poll(self.t0 - 2)
        if line:
            self._hook(line)

    def done(self):
        self.stop.set()


def metallib_store(ctx):
    """The content-addressed metallib store next to the cache root (NPS5_METALLIB_STORE= empty turns it off, a path moves it)."""
    return ctx.environ["NPS5_METALLIB_STORE"] if "NPS5_METALLIB_STORE" in ctx.environ else ctx.root + ".metallib-store"


def pending_lib_count(lcdir):
    """KK's library cache: collected MSL keys (<lcdir>/msl/<key>.metal) without <lcdir>/lib/<key>.metallib = what KK compiles from
    source at every start until the builder has run."""
    try:
        have = {f[:-9] for f in os.listdir(os.path.join(lcdir, "lib")) if f.endswith(".metallib")}
    except OSError:
        have = set()
    try:
        return len([f for f in os.listdir(os.path.join(lcdir, "msl")) if f.endswith(".metal") and f[:-6] not in have])
    except OSError:
        return 0


def count_libs(lcdir):
    """metallibs in KK's library cache (<lcdir>/lib/*.metallib)."""
    try:
        return len([f for f in os.listdir(os.path.join(lcdir, "lib")) if f.endswith(".metallib")])
    except OSError:
        return 0


def count_msl(lcdir):
    """collected shader texts in KK's library cache (<lcdir>/msl/*.metal)."""
    try:
        return len([f for f in os.listdir(os.path.join(lcdir, "msl")) if f.endswith(".metal")])
    except OSError:
        return 0


PASS1_LOG = "prepare-pass1.kklog"
KK_LINE = "[kk-mslinject]"


def keep_kk_lines(text, path):
    """prepresume: append the KosmicKrisp `[kk-mslinject]` lines of a pass-1 run log to <dir>/prepare-pass1.kklog. The Metal step
    reads its `seen` keys from them; a pass 1 that was interrupted and resumed is spread over several runs (the resumed run logs
    only part of them), so the lines of every attempt are kept. Only those lines: the file stays small."""
    try:
        with open(path, "a") as f:
            for line in text.splitlines():
                if KK_LINE in line:
                    f.write(line + "\n")
    except OSError:
        pass


def smst_ok(mst):
    """True when the Metal step's stats can go into the resume record (JSON)."""
    try:
        json.dumps(mst)
        return True
    except (TypeError, ValueError):
        return False


def feed_store_enabled(environ):
    """NPS5_PREPARE_FEED_STORE=1 (default off until a box 3 A/B): while pass 1 runs, build the shader texts it has collected so far
    into the metallib store (only the store, not the cache dir's lib/), so a stopped first prepare keeps its Metal libraries even
    when its dir is later started clean, and the library build after pass 1 clones most of them instead of compiling."""
    return (environ.get("NPS5_PREPARE_FEED_STORE") or "0") == "1"


class StoreFeeder(threading.Thread):
    """prepresume: during pass 1, every NPS5_PREPARE_FEED_STORE_S seconds (default 60) run the library builder in store-only mode
    (NPS5_LIBCACHE_STORE_ONLY=1, NPS5_PREPARE_FEED_STORE_JOBS jobs, default 2) over the collected texts. finish() stops it: a build
    that is still running is ended (its process group gets SIGTERM; the builder renames only finished metallibs into the store).
    popen is injectable for tests."""
    def __init__(self, ctx, lcdir, store, popen=subprocess.Popen, every=None):
        super().__init__(daemon=True)
        e = ctx.environ
        self.cmd = ["bash", libcache_builder(ctx), lcdir, e.get("NPS5_PREPARE_FEED_STORE_JOBS") or "2"]
        self.env = dict(e, NPS5_METALLIB_STORE=store, NPS5_LIBCACHE_STORE_ONLY="1")
        self.popen, self.stop, self.proc, self.runs = popen, threading.Event(), None, 0
        try:
            self.every = float(every if every is not None else (e.get("NPS5_PREPARE_FEED_STORE_S") or 60))
        except ValueError:
            self.every = 60.0
        self.lock = threading.Lock()

    def run(self):
        while not self.stop.wait(self.every):
            with self.lock:
                if self.stop.is_set():
                    break
                try:
                    self.proc = self.popen(self.cmd, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                except OSError:
                    return
                self.runs += 1
            try:
                self.proc.wait()
            except Exception:
                pass
            with self.lock:
                self.proc = None

    def finish(self):
        with self.lock:
            self.stop.set()
            p = self.proc
            if p is not None and p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except (OSError, AttributeError):
                    try:
                        p.terminate()
                    except Exception:
                        pass
        if p is not None:
            try:
                p.wait(timeout=30)
            except Exception:
                pass
        self.join(5)


def build_libcache(ctx, lcdir, runner, label="prepare: "):
    """Build the collected MSL of KK's library cache into metallibs ($NPS5_KK_LIBCACHE_BUILD); -> number of metallibs now present."""
    lc = libcache_builder(ctx)
    if lc and os.path.isdir(os.path.join(lcdir, "msl")):
        benv = dict(ctx.environ, NPS5_METALLIB_STORE=metallib_store(ctx))
        if runner(["bash", lc, lcdir, str(compile_jobs(ctx.environ))], env=benv) != 0:
            print("%swarning: %s failed; the library cache is not (fully) built (pipelines are still prepared)" % (label, lc))
    try:
        return len([f for f in os.listdir(os.path.join(lcdir, "lib")) if f.endswith(".metallib")])
    except OSError:
        return 0


FINAL_PASSES_MAX = 2
JOURNAL_FORCE = ("KYTY_PIPELINE_JOURNAL_FORCE", "1")   # the archive pass rebuilds the player's journal records too, known or not


# finallive (v1.4.9): the margin below the replay limit at which a replay pass still starts on the kept driver cache
DRIVER_CACHE_ASIDE_MARGIN_MB = 64


def driver_cache_at_limit(ctx):
    """finallive (v1.4.9): -> (size MiB, limit MiB) when the driver cache <id>.bin is within DRIVER_CACHE_ASIDE_MARGIN_MB of the
    replay limit (KYTY_PIPELINE_LIST_CACHE_LIMIT_MB, as prepare_words passes it) or over it, else None. Kyty's replay stops adding
    to a driver cache whose data is over the limit (checked every 32 builds), so a replay pass that starts on such a cache builds
    nothing: "1 built ... 4973 beyond the driver cache limit"."""
    p = os.path.join(ctx.dir, "%s.bin" % ctx.tid)
    try:
        size = os.path.getsize(p)
    except OSError:
        return None
    o = cache_opts(ctx.p)
    limit = int(replay_limit_mb(o, driver_cap_mb(ctx.environ, o)))
    if size < (limit - DRIVER_CACHE_ASIDE_MARGIN_MB) * 1048576:
        return None
    return size // 1048576, limit


def driver_cache_aside_at_limit(ctx, label, who="prepare"):
    """finallive (v1.4.9): before a pass that must replay the whole list over a kept driver cache (the final archive passes, heal's
    archive passes): a driver cache at the replay limit is removed, so the pass replays every record and rebuilds the pipelines of
    the libraries that were compiled from source with their metallibs. A list whose driver cache crossed the limit (ASTRO BOT
    01.019 with the foliage variants: 939.6 MB over 896 MiB, box 3 2026-12-06) left the final archive pass empty and the pipelines
    archived from SOURCE libraries compiled live in game (a Sky Garden graphics pair, 72 ms). Under the limit nothing changes (the
    pass replays the kept records as before). -> True when removed."""
    at = driver_cache_at_limit(ctx)
    if at is None:
        return False
    try:
        os.remove(os.path.join(ctx.dir, "%s.bin" % ctx.tid))
    except OSError:
        return False
    print("%s: %s: the driver cache (%d MiB) is at the replay limit (%d MiB): set aside, the pass replays the whole list "
          "(the archive answers the rest)" % (who, label, at[0], at[1]), flush=True)
    return True


def keep1_driver_cache_aside(ctx):
    """gfxlive (v1.4.9): a pass 2 after a KEPT pass 1 (prepfast keep1) must replay the whole list, so that every pipeline with one of
    our generated Metal kernels / graphics pairs is built (and archived) under the progress card. Pass 1's driver cache <id>.bin is
    kept with the directory, and on a full list it already sits at the replay's limit (7/8 of the cap): pass 2's replay stopped after
    its first record ("1 built ... 5175 beyond the driver cache limit"), no graphics pair was compiled ("Metal graphics: 0 pairs
    compiled") and every pipeline with a pair compiled live at its first draw in game (box 3 2026-12-06, a re-prepare whose pass 1
    loaded every shader from the metallib store: 2 pipelines at the first Sky Garden pair override). The file is removed: pass 2
    rebuilds it, the kept archive answers every stock pipeline, the programs file spares the translation. -> True when removed."""
    p = os.path.join(ctx.dir, "%s.bin" % ctx.tid)
    try:
        os.remove(p)
        return True
    except OSError:
        return False


def final_pass_enabled(environ):
    """NPS5_PREPARE_FINAL_PASS: on unless set to 0 (v1.4.5 livefix; =0 is the old prepare: pass 2 is the last pass)."""
    return (environ.get("NPS5_PREPARE_FINAL_PASS") or "1") != "0"


def run_libraries(rd):
    """Libraries KK compiled from source in the run of folder rd (its last `[kk-archive] stats` line), None without a stats line."""
    return parse_check(run_logs(rd), [])["libraries"]


def final_passes(rd, cmd, one_pass, build_libs, label, max_passes=FINAL_PASSES_MAX, first_libs=None, before=None):
    """While the last pass in rd compiled libraries from source (KK `libraries N`, N > 0): build their metallibs, then one more
    prepare-mode pass of `cmd` (+ KYTY_PIPELINE_JOURNAL_FORCE=1) so the archive holds those pipelines built from the metallibs.
    At most max_passes. -> (rc, passes run). The library build is the caller's (build_libs). first_libs (prepresume): the count of the
    pass before, recorded by an interrupted prepare (rd then holds the interrupted pass's log, not pass 2's). before(name): called
    right before each pass (finallive: the driver cache at the replay limit is set aside)."""
    n, rc = 0, 0
    while n < max_passes:
        libs = first_libs if (n == 0 and first_libs is not None) else run_libraries(rd)
        if not libs:
            break
        build_libs()
        n += 1
        print("prepare: %s %d: the last pass compiled %d libraries from source; their metallibs are built, the archive is rebuilt with them" % (
            label, n, libs), flush=True)
        if before:
            before("%s %d" % (label, n))
        rc = one_pass("%s %d" % (label, n), cmd + ["--env", "%s=%s" % JOURNAL_FORCE])
        if rc != 0:
            return rc, n
    left = run_libraries(rd) if n else None
    if left:
        print("prepare: warning: %s: still %d libraries compiled from source after %d pass(es); later starts compile them" % (label, left, n), flush=True)
    return rc, n


def override_pass_words(ctx):
    """The words of a prepare pass that builds our generated Metal kernels / pairs synchronously (pass 2, the final pass, heal)."""
    odir = os.path.join(ctx.dir, metalmod.OUT_NAME)
    mw = [("KK_MSL_OVERRIDE_DIR", odir), ("KK_MSL_OVERRIDE_ASYNC", "0")]
    if metalmod.canon_enabled(ctx.environ):
        mw.append(("KK_MSL_CANON_KEY", "1"))
    return mw + metalmod.mesh_words(odir)


PREPARE_LOG = "prepare.out"


class _Tee:
    """sys.stdout stand-in that also keeps what was written (the prepare's console text)."""

    def __init__(self, out):
        self.out, self.parts = out, []

    def write(self, s):
        self.parts.append(s)
        return self.out.write(s)

    def flush(self):
        self.out.flush()

    def __getattr__(self, name):
        return getattr(self.out, name)


def cmd_prepare(ctx, o, runner):
    """`nps5 cache prepare`. The console text (the Metal shader counts, pass lines, resume notes) is also written to
    <scratch>/runs/<id>/cache-prepare/prepare.out, next to the last pass's run.out / run.err: the release gate
    (shadergate prepare <run dir>) reads the "Metal shaders: ... match on this Mac" line from there, so a run dir alone is enough."""
    if o.get("dry"):
        return _cmd_prepare(ctx, o, runner)
    tee, old = _Tee(sys.stdout), sys.stdout
    sys.stdout = tee
    rc = 1
    ctx.last_pass = None
    try:
        rc = _cmd_prepare(ctx, o, runner)
        return rc
    except CacheError as e:
        rc = e.code or 1
        raise
    except KeyboardInterrupt:
        rc = 130          # Ctrl+C: a stop, never a failure (stopping and continuing is free)
        raise
    finally:
        _note_prepare_failure(ctx, rc)
        rd = os.path.join(ctx.scratch, "runs", ctx.tid, "cache-prepare")
        if os.path.isdir(rd):
            _health_line(ctx, rd)           # inside the tee: the line is also in prepare.out
        sys.stdout = old
        try:
            if os.path.isdir(rd):
                with open(os.path.join(rd, PREPARE_LOG), "w") as f:
                    f.write("".join(tee.parts))
        except OSError as e:
            print("prepare: warning: %s not written (%s)" % (PREPARE_LOG, e), flush=True)


def _health_line(ctx, rd):
    """The HEALTH line of the last prepare pass (health.py, kind prepare). Advice only; NPS5_HEALTH=0 turns it off."""
    try:
        spec = importlib.util.spec_from_file_location("nps5_health", os.path.join(HERE, "health.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        m.report(rd, ctx.environ, title=ctx.tid, kind="prepare")
    except Exception:
        pass


def _note_prepare_failure(ctx, rc):
    """Count a failed attempt at the resume record's stage (prepstate.note_failure): after the first attempt and two resumes failed at
    the same stage, the next prepare starts clean instead of resuming the same failure forever. Stops (Ctrl+C, SIGTERM) do not count."""
    if not prepstate.enabled(ctx.environ) or not os.path.isdir(ctx.dir):
        return
    if rc and rc not in prepstate.STOP_RCS and _last_pass_was_stopped(ctx):
        rc = 143
    new = prepstate.note_failure(prepstate.read(ctx.dir), rc)
    if new:
        try:
            prepstate.write(ctx.dir, new)
        except (OSError, ValueError) as e:
            print("prepare: warning: resume record not updated (%s)" % e, flush=True)


def _last_pass_was_stopped(ctx):
    """True when the pass this prepare ran last was STOPPED, not failed. Its run.json (written by THIS pass: mtime >= the pass start)
    decides when there is one: only the verdict INTERRUPTED (the runner itself was stopped) is a stop. A watcher verdict (EARLY_STALL,
    EARLY_BLACK, TIMEOUT, ENDED_EARLY, LOADED_MISMATCH, DUMP_MODIFIED) or CRASH is a failure whatever its rc (the watcher ends a hung
    title with SIGTERM, so rc -15 says nothing). Without a fresh run.json (a runner that writes none, a pass refused before it ran) the
    pass's own exit code decides: 130 / 143 (SIGINT / SIGTERM) is a stop. prepared.tsv is never read (it may be an earlier attempt's)."""
    last = getattr(ctx, "last_pass", None)
    if not last:
        return False
    tag, rc, t0 = last
    p = os.path.join(ctx.scratch, "runs", ctx.tid, tag, "run.json")
    try:
        if os.path.getmtime(p) >= t0 - 1:
            with open(p) as f:
                rj = json.load(f)
            return pass_stopped(rj.get("verdict"), rj.get("rc"))
    except (OSError, ValueError):
        pass
    return rc in prepstate.STOP_RCS


def pass_stopped(verdict, rc):
    """A prepare pass's run.json -> True for a STOP (never counted as a failed attempt):
      INTERRUPTED                                   the runner itself was stopped (Ctrl+C, SIGTERM to nps5)
      CRASH with rc -15 / 143 / -2 / 130            the title ended by SIGTERM / SIGINT from outside (the user, the OS); the watcher
                                                    never gives CRASH (it gives its own verdicts)
      DONE_FIXED / DONE_UNTIL with rc 0             the title exited by itself: the window was closed (\"the library asked to exit
                                                    (code 0)\") -- a stop or a success, never a failure
    Everything else is a failure: every watcher verdict (EARLY_*, TIMEOUT, ENDED_EARLY, LOADED_MISMATCH, DUMP_MODIFIED), CRASH with any
    other rc (139 / -11 ...), FAIL_RC*, and DONE_FIXED at the time cap (rc 124: the pass did not finish in time)."""
    if verdict == "INTERRUPTED":
        return True
    if verdict == "CRASH":
        return rc in prepstate.STOP_RCS
    if verdict in ("DONE_FIXED", "DONE_UNTIL"):
        return rc == 0
    return False


def _cmd_prepare(ctx, o, runner):
    app0 = app0_of(ctx, o["dry"])
    if not os.path.isfile(ctx.list_path):
        raise CacheError("no %s" % ctx.list_path, 2)
    words = cache_env(ctx.tid, ctx.dir, ctx.metal, environ=ctx.environ) + prepare_words(ctx, app0)
    mlist = metal_list(ctx) or metal_gfx_list(ctx)
    if mlist:
        words.append(("KK_MSL_OVERRIDE_LOG", "1"))     # pass 1: KK names every compute kernel it builds (how many listed keys it sees)
        if metalmod.canon_enabled(ctx.environ):
            words.append(("KK_MSL_CANON_KEY", "1"))    # ... and the canonical (macOS 26 / GPU family 9) key of each: the lists' keys
            gl = metal_gfx_list(ctx)
            if gl and metalmod.list_has_mesh(gl):
                words.append(metalmod.CANON_MESH_WORD)  # ... mesh pipelines included (folfix): their rows are keyed canonically too
                words.append(("KK_MSL_OVERRIDE_MESH", "1"))   # ... and logged (`seen ... mesh`): `nps5 cache metal` needs those lines (patch 0029)
    # A prepare exits by itself when the list is built; --secs is only its ceiling. 180 s (the old default) cut a first prepare of
    # ~1,600 pipelines on a busy Mac (no until target: the watcher ends a run at its secs), so the default is 30 min.
    cmd = run_cmd(ctx.tid, "cache-prepare", None, o["secs"] or PREPARE_SECS, words)
    if o["dry"]:
        print("[dry-run] stack key %s\n  cache dir %s\n  metal id  %s\n  would remove %s and %s, then:\n  %s" % (
            ctx.key, ctx.dir, ctx.metal, ctx.dir, os_metal_dir(ctx.metal) or "<OS metal cache>", " ".join(shlex.quote(c) for c in cmd)))
        return 0
    om = os_metal_dir(ctx.metal)
    lcdir = os.path.join(ctx.dir, "kk-libcache")

    def fresh_dir(keep_libcache=False, keep_archive=False):
        keep = ctx.dir + ".libkeep"
        adir, akeep = os.path.join(ctx.dir, "kk-archive"), ctx.dir + ".archivekeep"
        if keep_archive and os.path.isdir(adir):
            shutil.rmtree(akeep, ignore_errors=True); os.replace(adir, akeep)
        mdir, mkeep = os.path.join(ctx.dir, metalmod.OUT_NAME), ctx.dir + ".metalkeep"
        if keep_libcache and os.path.isdir(lcdir):
            shutil.rmtree(keep, ignore_errors=True); os.replace(lcdir, keep)
        if keep_libcache and os.path.isdir(mdir):
            shutil.rmtree(mkeep, ignore_errors=True); os.replace(mdir, mkeep)
        # the player's own data in a dir=player cache (journals = harvest input, the code store) is never deleted by a prepare. It is
        # moved to a sibling keep dir that carries a marker, moved back after the wipe and the keep dir is removed only when it is
        # empty (rmdir): an interrupted prepare leaves the files in the keep dir and the next prepare restores them first (ue5fix2 n-n1).
        pkeep = ctx.dir + ".playerkeep"
        restore_playerkeep(ctx.dir, pkeep)
        if (ue5_row(ctx.p) or unity_row(ctx.p)) and os.path.isdir(ctx.dir):    # code=unity keeps the player's journals too: they are the harvest input and the prepare replays them
            os.makedirs(pkeep)
            open(os.path.join(pkeep, PLAYERKEEP_MARK), "w").write("files moved out of %s by `nps5 cache prepare`; the next prepare restores them\n" % os.path.basename(ctx.dir))
            for f in os.listdir(ctx.dir):
                if f.endswith(".journal") or f.endswith(".codestore"):
                    os.replace(os.path.join(ctx.dir, f), os.path.join(pkeep, f))
        save_journals(ctx)
        rmtree_inside(ctx.dir, ctx.root); os.makedirs(ctx.dir)
        restore_playerkeep(ctx.dir, pkeep)
        if os.path.isdir(keep):
            os.replace(keep, lcdir)
        if os.path.isdir(mkeep):
            os.replace(mkeep, mdir)
        if os.path.isdir(akeep):
            os.replace(akeep, adir)
        if om and os.path.isdir(om):
            shutil.rmtree(om, ignore_errors=True)

    def pending_libs():
        """Collected MSL keys without a metallib yet = what the builder will compile."""
        return pending_lib_count(lcdir)

    def build_libs():
        """KK's library cache: build the collected MSL into metallibs; returns the number of metallibs now present."""
        return build_libcache(ctx, lcdir, runner)

    # prepfast: a content-addressed metallib store next to the cache root (key = hash of MSL + KK build + macOS build + GPU, so a hit
    # is always valid). Pass 1 starts with every stored metallib linked into kk-libcache/lib: shaders seen before are LOADED instead of
    # compiled from source (a re-prepare after the list grew, or a second cache dir of the same stack, compiles only the new keys), and
    # the builder clones what it builds back into the store. NPS5_METALLIB_STORE= (empty) turns it off, a path moves it.
    store = metallib_store(ctx)

    def seed_libs():
        n = 0
        if store and os.path.isdir(store):
            ldir = os.path.join(lcdir, "lib")
            os.makedirs(ldir, exist_ok=True)
            for fn in os.listdir(store):
                if fn.endswith(".metallib") and not os.path.exists(os.path.join(ldir, fn)):
                    try:
                        os.link(os.path.join(store, fn), os.path.join(ldir, fn))
                    except OSError:
                        shutil.copyfile(os.path.join(store, fn), os.path.join(ldir, fn))
                    n += 1
        return n

    t0 = time.time()
    # Two passes. KK keys a compiled pipeline in its Metal archive on the library it was built from, and a library compiled from
    # source never matches the same shader loaded from an offline-built metallib. Pass 1 collects the MSL (source libraries) and the
    # builder makes the metallibs; pass 2 starts a fresh cache and a fresh Metal cache id WITH the metallibs in place, so its archive
    # is the one later runs hit. Only pass 2's archive is kept. No builder, or nothing collected = a single pass, as before.
    rd = os.path.join(ctx.scratch, "runs", ctx.tid, "cache-prepare")

    # prepresume (v1.4.6, prepstate.py): <dir>/prepare.state names the stage boundary this prepare reached, for this list and this
    # codegen fingerprint. A prepare that was stopped (the player quit, a timed run ended) is continued from there on the KEPT dir
    # instead of a wipe; Kyty resumes its own stores (stamp `preparing`). NPS5_PREPARE_RESUME=0: every prepare starts clean.
    resume_on = prepstate.enabled(ctx.environ)
    flags = dict(collect_gate=int(gate(ctx.environ, "COLLECT_ONLY")), single=int(bool(o.get("single"))), compact=int(gate(ctx.environ, "COMPACT")),
                 final=int(final_pass_enabled(ctx.environ)), keep1=ctx.environ.get("NPS5_PREPARE_KEEP_PASS1", ""), builder=int(bool(libcache_builder(ctx))))
    fp = prepstate.fingerprint(ctx.identity(), words, flags)
    st_old = prepstate.read(ctx.dir) if resume_on and os.path.isdir(ctx.dir) else None
    at, why = prepstate.resume_point(st_old, ctx.list_sha, fp) if resume_on else (None, "off")
    if resume_on and at is None and os.path.isfile(os.path.join(ctx.dir, prepstate.STATE_FILE)) and (st_old is None or st_old.get("stage") != "done"):
        print("prepare: not resuming the earlier prepare: %s; starting clean" % why, flush=True)
    order = prepstate.STAGES
    lock = threading.Lock()
    st = {}

    def todo(reached):
        """True while the work that ends at stage `reached` is still to do (always on a clean start)."""
        return at is None or order.index(at) < order.index(reached)

    def save(stage=None, **kw):
        if not resume_on:
            return
        with lock:
            st.update(kw)
            if stage:
                st["stage"] = stage
            try:
                prepstate.write(ctx.dir, st)
            except (OSError, ValueError) as e:
                print("prepare: warning: resume record not written (%s)" % e, flush=True)

    def progress(which):
        def hook(line):
            c = replay_counts(line)
            if not c:
                return
            done0 = int(st.get(which + "_done", 0) or 0) if str(st.get(which + "_total")) == str(c[1]) else 0
            if c[0] > done0:          # a resumed pass counts from 0 again (Kyty replays the whole list as cache hits): keep the best
                save(**{which + "_done": str(c[0]), which + "_total": str(c[1])})
        return hook

    note = [""]

    def one_pass(label, cmd=cmd, which=None, force=False):
        # code=unity: the code store lives in the cache dir that fresh_dir wipes before each pass; it is made again (seconds) when missing
        ensure_code_store(ctx, log=lambda m: print("prepare: " + m, flush=True))
        # The window shows the loading card ("PREPARING SHADERS X / T") for the whole pass; the terminal gets the same count.
        print("prepare: %s: building the shader list; a window with the progress card is open, the game does not start" % label, flush=True)
        if note[0]:
            cmd = cmd + ["--env", "KYTY_PREPARE_CARD_NOTE=%s" % note[0]]
            note[0] = ""
        if force or unity_row(ctx.p):     # code=unity keeps the player's journal through a prepare: every pass rebuilds its records, known or not
            cmd = cmd + ["--env", "%s=%s" % JOURNAL_FORCE]
        tail = ProgressTail(rd, label, on_line=progress(which) if which and resume_on else None); tail.start()
        try:
            return _call(cmd, ctx, runner)
        finally:
            tail.done()
            if which and resume_on:
                tail.final()

    def resume_line(what, done, total, unit="already prepared"):
        n = prepstate.card_note(done, total)
        print("prepare: resuming %s%s" % (what, " (%s of %s %s)" % (done, total, unit) if n else ""), flush=True)
        return n

    # prepfast S5: the LAST prepare pass writes one archive segment (KK compact mode) instead of dozens; the sync flush above writes it
    compact = gate(ctx.environ, "COMPACT")
    cwords = [("KK_PIPELINE_ARCHIVE_COMPACT", "1")] if compact and not o.get("single") else []
    p1log = os.path.join(ctx.dir, PASS1_LOG)
    if at is not None:
        st.update(st_old)
        st["resumes"] = str(int(st.get("resumes", "0") or 0) + 1)
        collect = st.get("collect") == "1"
        print("prepare: an interrupted prepare of this list and stack is continued (%s, resume %s); nothing it built is thrown away" % (
            why, st["resumes"]), flush=True)
    else:
        # prepfast S4: with NPS5_PREPARE_INCREMENTAL a dir that was prepared for this codegen stack (the key leaves the list out) is KEPT: the
        # archive, the metallibs and Kyty's own caches stay, and only what the new list adds is built. A dir that was never prepared, or
        # whose prepare failed, starts fresh as before.
        prev = read_kv(os.path.join(ctx.dir, "prepared.tsv")) if ctx.incremental else None
        reuse = bool(prev and prev.get("key") == ctx.key and prev.get("rc") == "0" and os.path.isdir(ctx.dir))
        # prepfast S2: pass 1 only COLLECTS the MSL (no library or pipeline compile whose result pass 2 would throw away). A reused dir is
        # always collected-only: its archive is final and pass 1 must not add entries built from source libraries.
        collect = (gate(ctx.environ, "COLLECT_ONLY") or reuse) and not o.get("single") and bool(libcache_builder(ctx))   # no builder / one pass: nothing would ever be compiled
        if reuse:
            print("prepare: incremental: %s is kept (list %s -> %s); only new pipelines are built" % (ctx.dir, (prev.get("list") or "?")[:12], ctx.list_sha[:12]), flush=True)
        else:
            fresh_dir()
        st.update(list=ctx.list_sha, fp=fp, collect="1" if collect else "0", resumes="0", passes="1", started=str(int(t0)))
    cmd1 = run_cmd(ctx.tid, "cache-prepare", None, o["secs"] or PREPARE_SECS, words + [("KK_MSL_COLLECT_ONLY", "1")]) if collect else cmd

    rc = 0
    newlibs = int(st.get("newlibs", "1") or 1)
    if todo("pass1-done"):
        if at == "pass1":
            # the kept dir: no reseed (pass 1's archive entries are keyed on the libraries the first attempt had), texts KosmicKrisp
            # left without complete options are dropped so it collects them again
            dropped = prepstate.sanitize_msl(os.path.join(lcdir, "msl"))
            if dropped:
                print("prepare: %d collected shader texts were cut off by the interruption; they are collected again" % len(dropped), flush=True)
            note[0] = resume_line("pass 1", st.get("p1_done"), st.get("p1_total"))
            st["p1_resumed"] = "1"
        else:
            nseed = seed_libs()
            if nseed:
                print("prepare: %d metallibs from earlier prepares are reused (only new shaders are compiled)" % nseed, flush=True)
            if resume_on:
                with open(p1log, "w"):
                    pass
        save("pass1")
        feeder = StoreFeeder(ctx, lcdir, store) if feed_store_enabled(ctx.environ) and store and libcache_builder(ctx) else None
        if feeder:
            feeder.start()
        try:
            rc = one_pass("pass 1 of 2" if not o.get("single") else "pass 1", cmd1, which="p1", force=at == "pass1")
        finally:
            if feeder:
                feeder.finish()
        if resume_on:
            keep_kk_lines(run_logs(rd), p1log)
        if rc == 0:
            newlibs = pending_libs()           # MSL KK had to compile from source in pass 1 (no metallib for its key yet)
            save("pass1-done", newlibs=str(newlibs))
    p1_logs = None
    if resume_on:
        try:
            p1_logs = open(p1log, errors="replace").read()
        except OSError:
            p1_logs = None

    nlib, mst = 0, None
    if rc == 0 and todo("libs-done"):
        if at == "pass1-done":
            have, coll = count_libs(lcdir), count_msl(lcdir)
            resume_line("the Metal library build", min(have, coll), coll, "already built")
        print("prepare: building Metal libraries from the collected shaders (no window; this takes a few minutes on a first prepare)", flush=True)
        nlib = build_libs()
        mst = metal_step(ctx, runner, rd, logs=p1_logs) if mlist else None
        # prepfast: when every shader of pass 1 was LOADED from a metallib (seeded from the store: nothing new to build), pass 1's archive
        # is already the one later runs hit, so a fresh pass 2 would redo ~1,600 identical pipeline compiles. Keep the directory then: with
        # no generated kernels pass 2 is skipped, with them it only adds the kernel pipelines (everything else is an archive hit).
        # NPS5_PREPARE_KEEP_PASS1=0 restores the always-fresh pass 2. A pass 1 that was resumed never qualifies: its first attempt
        # compiled from source what a later attempt may have found as a metallib.
        keep1 = nlib > 0 and newlibs == 0 and not o.get("single") and ctx.environ.get("NPS5_PREPARE_KEEP_PASS1") != "0" and st.get("p1_resumed") != "1"
        try:
            json.dumps(mst)
            smst = mst
        except (TypeError, ValueError):
            smst = None
        save("libs-done", mst=smst, keep1="1" if keep1 else "0", nlib=str(nlib))
    elif rc == 0:
        nlib = count_libs(lcdir)
        mst = st.get("mst")
        if mst is None and mlist and at == "libs-done":
            mst = metal_step(ctx, runner, rd, logs=p1_logs)
        keep1 = st.get("keep1") == "1"
    else:
        keep1 = False
    passes = int(st.get("passes", "1") or 1)
    written = bool(mst and mst.get("written"))
    kind = None                                          # what follows pass 1: None, "compact" (keep1 + compaction) or "full" (pass 2)
    if rc == 0 and keep1 and not written:
        kind = "compact" if cwords else None
    elif rc == 0 and nlib > 0 and not o.get("single"):
        kind = "full"
    cmd2 = cmd
    if written:
        # pass 2 compiles every generated kernel once, synchronously, under the progress card; KK collects its MSL, so the
        # library build below makes its metallib and normal starts only load it (asynchronously)
        cmd2 = run_cmd(ctx.tid, "cache-prepare", None, o["secs"] or PREPARE_SECS, words + override_pass_words(ctx) + cwords)
    elif cwords:
        cmd2 = run_cmd(ctx.tid, "cache-prepare", None, o["secs"] or PREPARE_SECS, words + cwords)

    if rc == 0 and keep1 and not written and todo("pass2-done"):
        print("prepare: pass 1 loaded all %d shaders from metallibs (nothing new to compile): its cache is final, pass 2 skipped" % nlib)
        if kind == "compact":
            print("prepare: compaction pass: every pipeline is an archive hit, the archive is rewritten as one segment", flush=True)
            save("pass2")
            rc = one_pass("compaction pass", cmd2, which="p2"); passes = 2
            if rc == 0:
                save("pass2-done", passes=str(passes))
    elif kind == "full" and todo("pass2-done"):
        if at == "pass2":
            note[0] = resume_line("pass 2", st.get("p2_done"), st.get("p2_total"))
        else:
            if keep1:
                print("prepare: pass 1 loaded all %d shaders from metallibs; pass 2 only adds the generated kernels to the same cache" % nlib)
                if keep1_driver_cache_aside(ctx):
                    print("prepare: pass 1's driver cache is set aside: pass 2 replays the whole list (the kept archive answers the rest)", flush=True)
            else:
                print("prepare: pass 1 done (%d metallibs); pass 2 re-prepares with them" % nlib)
                fresh_dir(keep_libcache=True, keep_archive=collect)      # collect-only pass 1 built nothing from source: its archive is valid and stays
            save("pass2", passes="2")
        rc = one_pass("pass 2 of 2", cmd2, which="p2", force=at == "pass2"); passes = 2
        if rc == 0:
            nlib = build_libs()
            if mst and mst.get("written"):
                mst["active"], mst["failed"] = metalmod.override_counts(run_logs(rd))
                print("prepare: Metal shaders: %d compiled, %d failed to compile (KosmicKrisp's own kernel is kept for those)" % (mst["active"], mst["failed"]))
                if mst.get("gfx_written"):
                    mst["gfx_active"], mst["gfx_failed"] = metalmod.gfx_override_counts(run_logs(rd))
                    print("prepare: Metal graphics: %d pairs compiled, %d failed to compile (KosmicKrisp's own pair is kept for those)" % (mst["gfx_active"], mst["gfx_failed"]))
            save("pass2-done", passes=str(passes), p2libs=str(run_libraries(rd) or 0), mst=mst if smst_ok(mst) else None)
    # v1.4.5 livefix: pass 2 compiles from source whatever pass 1 could not collect (the generated Metal kernels / pairs, shaders
    # new to this pass) and archives those pipelines with the SOURCE library; build_libs above then turns them into metallibs,
    # and a pipeline archived from a source library never hits once its shader loads from a metallib (KK). Every later start
    # compiled those pipelines again (v145 gate: pass 2 `libraries 9`, pending 6; warm start 1 compiled 33). The final archive
    # pass rebuilds them from the metallibs so the archive holds what every start asks for. NPS5_PREPARE_FINAL_PASS=0: off.
    if rc == 0 and kind == "full" and todo("final-done"):
        if final_pass_enabled(ctx.environ):
            first = int(st.get("p2libs", "0") or 0) if at in ("pass2-done",) else None
            rc, nfinal = final_passes(rd, cmd2, one_pass, build_libs, "final archive pass", first_libs=first,
                                      before=lambda name: driver_cache_aside_at_limit(ctx, name))
            passes += nfinal
            if nfinal:
                nlib = build_libs()
        if rc == 0:
            save("final-done", passes=str(passes))
    warm = 0
    if rc == 0 and (passes >= 2 or keep1) and not o.get("nowarm"):
        warm = warm_starts(ctx, app0, o, runner, build_libs)
    if rc == 0:
        import cachezip  # APFS compression of the finished cache; on by default, NPS5_CACHE_COMPRESS=0 disables
        cachezip.maybe_compress(ctx.dir, ctx.environ)
    info = {}
    try:
        info = parse_info(runner([tool_path(ctx), "info", ctx.list_path], env=ctx.environ, capture=True)[1])
    except CacheError:
        pass
    pt = os.path.join(ctx.dir, "prepared.tsv")
    rfields = [("resumed", st.get("resumes", "0"))] if resume_on and st.get("resumes", "0") != "0" else []
    with open(pt + ".tmp", "w") as f:
        f.write("# written by nps5 cache prepare; read by nps5 cache status (a key mismatch means stale)\n")
        for k, v in [("key", ctx.key), ("gpu", ctx.gpu), ("metal_id", ctx.metal), ("date", time.strftime("%Y-%m-%d", time.gmtime())),
                     ("rc", rc), ("wall_s", int(time.time() - t0)), ("pipelines", info.get("pipelines", "?")), ("passes", passes), ("metallibs", nlib), ("warm", warm)] + rfields + metal_fields(mst) + list(ctx.identity().items()):
            f.write("%s=%s\n" % (k, v))
    os.replace(pt + ".tmp", pt)            # whole or absent: status never reads a half-written record
    if rc == 0:
        save("done", passes=str(passes))
    else:
        print("prepare: stopped before the end; the next `nps5 cache prepare %s` continues from here (stage %s)%s" % (
            ctx.tid, st.get("stage", "?"), "" if resume_on else " -- no: NPS5_PREPARE_RESUME=0, it starts clean"), flush=True)
    print("prepare: rc=%s, %s" % (rc, ctx.dir))
    if rc == 0 and mst and mst.get("mismatch"):
        # v1.1.1: the shipped lists are tied to the pinned Kyty (their `emitter` line); a mismatch is a component problem, not a
        # broken cache (the skipped shaders simply stay KosmicKrisp's), but it must not pass silently
        print("prepare: ERROR: component mismatch: %s" % mst["mismatch"])
        print("prepare: the cache works (KosmicKrisp's own shaders replace the skipped ones); exit code 3 = components differ from the release")
        return 3
    return 0 if rc == 0 else 1


def cmd_heal(ctx, o, runner):
    """nps5 cache heal <id>: after a session that met pipelines the prepare did not build (KK `libraries N` / `compiled M` > 0 in
    play). KK collected their MSL and archived the pipelines at close, but with libraries compiled from SOURCE: with no metallib every
    start compiles those libraries again, and once the metallibs exist the archived pipelines no longer hit. heal = build the metallibs
    of the collected MSL, then one prepare-mode pass (no window game start, the progress card only) that replays the list AND the
    player's journal (KYTY_PIPELINE_JOURNAL_FORCE=1: known records too) so the archive holds them built from the metallibs; a second
    pass only if the first still compiled libraries from source. Needs a prepared cache; nothing pending = nothing run (exit 0)."""
    state = status(ctx)[0]
    if state != "prepared":
        raise CacheError("heal needs a prepared cache (state %s): run `nps5 cache prepare %s`" % (state, ctx.tid))
    lcdir = os.path.join(ctx.dir, "kk-libcache")
    n = pending_lib_count(lcdir)
    if n == 0:
        print("heal: nothing to heal: every shader KK collected has a metallib")
        return 0
    app0 = app0_of(ctx, o["dry"])
    words = cache_env(ctx.tid, ctx.dir, ctx.metal, environ=ctx.environ) + prepare_words(ctx, app0)
    odir = os.path.join(ctx.dir, metalmod.OUT_NAME)
    if os.path.isdir(odir) and any(f.endswith(".metal") for f in os.listdir(odir)):
        words += override_pass_words(ctx)
    # tag cache-prepare: a prepare-mode pass (run.py is_prepare_run: the prepare's time ceiling); the earlier pass folder becomes .prev-*
    cmd = run_cmd(ctx.tid, "cache-prepare", None, o["secs"] or PREPARE_SECS, words)
    if o["dry"]:
        print("[dry-run] %d collected shaders without a metallib in %s\n  would build them, then:\n  %s" % (
            n, lcdir, " ".join(shlex.quote(c) for c in cmd + ["--env", "%s=%s" % JOURNAL_FORCE])))
        return 0
    rd = os.path.join(ctx.scratch, "runs", ctx.tid, "cache-prepare")

    def one_pass(label, c):
        print("heal: %s: rebuilding the archive from the metallibs; a window with the progress card is open, the game does not start" % label, flush=True)
        return _call(c, ctx, runner)

    def build_libs():
        return build_libcache(ctx, lcdir, runner, label="heal: ")

    print("heal: %d shaders KK compiled from source have no metallib yet: building them (no window)" % n, flush=True)
    build_libs()
    driver_cache_aside_at_limit(ctx, "archive pass 1", who="heal")
    rc = one_pass("archive pass 1", cmd + ["--env", "%s=%s" % JOURNAL_FORCE])
    passes = 1
    if rc == 0:
        rc, extra = final_passes(rd, cmd, one_pass, build_libs, "archive pass", max_passes=FINAL_PASSES_MAX - 1,
                                 before=lambda name: driver_cache_aside_at_limit(ctx, name, who="heal"))
        passes += extra
    left = pending_lib_count(lcdir)
    if left:
        build_libs()
    res = parse_check(run_logs(rd), [])
    print("heal: rc=%s, %d pass(es); last pass: libraries from source %s, pipelines compiled %s; %d shaders without a metallib left" % (
        rc, passes, res["libraries"], res["compiled"], pending_lib_count(lcdir)))
    return 0 if rc == 0 else 1


def metal_list(ctx):
    """games/<id>/metal-shaders.tsv when this title has one and NPS5_METAL_SHADERS is not 0, else None."""
    p = os.path.join(ctx.p.dir, metalmod.LIST_NAME)
    return p if os.path.isfile(p) and metalmod.enabled(ctx.environ) else None


def metal_gfx_list(ctx):
    """games/<id>/metal-gfx-pairs.tsv (verified vertex+fragment pairs) under the same switch, else None. A list without pair rows
    (header only: no verified pairs for this title yet) is None too, so a prepare does not run an empty graphics step."""
    p = os.path.join(ctx.p.dir, metalmod.GFX_LIST_NAME)
    if not (os.path.isfile(p) and metalmod.enabled(ctx.environ)):
        return None
    try:
        with open(p) as f:
            if not metalmod.parse_gfx_list(f.read())[1]:
                return None
    except (metalmod.MetalError, OSError):
        pass                                            # a malformed list is reported by the graphics step
    return p


def run_logs(rd):
    t = ""
    for n in ("run.err", "run.out"):
        try:
            with open(os.path.join(rd, n), "rb") as f:
                t += f.read().decode(errors="replace")
        except OSError:
            pass
    return t


def keep_store_note(ctx, g):
    """metalstale 2026-11-27: 0 graphics pairs written because KosmicKrisp's vertex texts are in no store: the sibling keep store
    <cache root>.kk-vs-keep is missing or empty (a `cp -c` clone of the cache DIR alone does not carry it). -> the explicit fix, or None."""
    n = (g.get("reasons") or {}).get("KosmicKrisp vertex text not in the library cache", 0)
    if not g.get("listed") or g.get("written") or not n:
        return None
    keep = ctx.root + "." + metalmod.KK_VS_KEEP
    try:
        have = sum(1 for f in os.listdir(keep) if f.endswith(".metal"))
    except OSError:
        have = 0
    if have:
        return None
    return ("ERROR: 0 of %d graphics pairs generated: the keep store of KosmicKrisp vertex texts is missing or empty (%s). It sits NEXT TO the cache "
            "dir, not inside it, so cloning only the cache dir loses it. Copy it from the cache this one was cloned from (cp -c -R <source>.%s %s) "
            "or run `nps5 cache prepare %s`, then `nps5 cache metal %s` again" % (g["listed"], keep, metalmod.KK_VS_KEEP, keep, ctx.tid, ctx.tid))


def metal_step(ctx, runner, rd=None, label="prepare: ", logs=None):
    """Generate <cache dir>/metal-shaders (compute kernels, then the verified vertex+fragment pairs) from the keys lists, this cache's
    programs.bin and KosmicKrisp's collected MSL (metal.py). Never fails a prepare: any problem means KosmicKrisp's own shaders, as in
    v1.0. -> stats dict (written = kernels + pairs written) or None. logs (prepresume): the pass-1 log text to read the `seen` lines from
    instead of rd's run log (a resumed pass 1 is spread over several runs)."""
    mlist, glist = metal_list(ctx), metal_gfx_list(ctx)
    if logs is not None:
        rd, run_logs_of = True, (lambda _rd: logs)
    else:
        run_logs_of = run_logs
    if not mlist and not glist:
        return None
    print("%sgenerating our Metal shaders from your dump (CPU only, no window)" % label, flush=True)
    seen = metalmod.seen_keys(run_logs_of(rd)) if rd else None
    prog = os.path.join(ctx.dir, "%s.programs.bin" % ctx.tid)
    odir = os.path.join(ctx.dir, metalmod.OUT_NAME)
    st = dict(listed=0, written=0, skipped=0, seen=None, reasons={}, gfx_listed=0, gfx_written=0)
    try:
        if mlist:
            st = dict(st, **metalmod.generate(mlist, prog, odir, ctx.environ, jobs=compile_jobs(ctx.environ), seen=seen or None, label=label))
            print(label + metalmod.summary(st), flush=True)
            why = metalmod.emitter_problem(st, ctx.commits.get("kyty"))
            if why:
                print("%sERROR: Metal shaders: %s" % (label, why), flush=True)
                st["mismatch"] = why
            if st.get("seen") == 0 and st["written"]:
                print("%swarning: KosmicKrisp built none of the listed kernels here (another KosmicKrisp / macOS MSL): nothing will be swapped" % label)
    except (metalmod.MetalError, OSError) as e:
        print("%sMetal shaders: skipped (%s); KosmicKrisp's own kernels are used" % (label, e), flush=True)
        st["error"] = str(e)
    try:
        if glist:
            g = metalmod.generate_gfx(glist, prog, os.path.join(ctx.dir, "kk-libcache", "msl"), odir, ctx.environ, jobs=compile_jobs(ctx.environ), label=label,
                                      lens=metalmod.seen_vertex_lens(run_logs_of(rd)) if rd else None,
                                      alias=metalmod.seen_canon_aliases(run_logs_of(rd)) if rd else None,
                                      keep_dir=ctx.root + "." + metalmod.KK_VS_KEEP)   # outlives the cache dir (a new prepare starts empty)
            st["gfx_listed"], st["gfx_written"] = g["listed"], g["written"]
            st["written"] += g["written"]
            print(label + metalmod.gfx_summary(g), flush=True)
            note = keep_store_note(ctx, g)
            if note:
                print(label + note, flush=True)
            why = metalmod.emitter_problem(g, ctx.commits.get("kyty"))
            if why:
                print("%sERROR: Metal graphics: %s" % (label, why), flush=True)
                st["mismatch"] = (st.get("mismatch", "") + " / " + why).strip(" /")
    except (metalmod.MetalError, OSError) as e:
        print("%sMetal graphics: skipped (%s); KosmicKrisp's own shaders are used" % (label, e), flush=True)
        st["error"] = str(e)
    if rd:
        try:
            ks = {r["kk"] for r in metalmod.parse_list(open(mlist).read())[1]} if mlist else set()
            ps = {(r["kk_vs"], r["kk_fs"]) for r in metalmod.parse_gfx_list(open(glist).read())[1]} if glist else set()
            line = metalmod.key_match_line(run_logs_of(rd), ks, ps)
            if line:
                print("%sMetal shaders: %s" % (label, line), flush=True)
                st["match"] = line
        except (metalmod.MetalError, OSError):
            pass
    try:
        stamp_programs(ctx)
    except OSError:
        pass
    return st


# ---- refresh after a session: the Metal rows are generated from <cache>/<id>.programs.bin, which grows while the title is played (programs compiled live). The
# step records the size it saw; `nps5 run` runs it again (CPU only, after the title exited, bounded) when the file has grown.
PROGRAMS_STAMP = ".programs"


def programs_size(ctx):
    try:
        return os.path.getsize(os.path.join(ctx.dir, "%s.programs.bin" % ctx.tid))
    except OSError:
        return None


def stamp_programs(ctx):
    n = programs_size(ctx)
    d = os.path.join(ctx.dir, metalmod.OUT_NAME)
    if n is not None and os.path.isdir(d):
        with open(os.path.join(d, PROGRAMS_STAMP + ".tmp"), "w") as f:
            f.write("%d\n" % n)
        os.replace(os.path.join(d, PROGRAMS_STAMP + ".tmp"), os.path.join(d, PROGRAMS_STAMP))


def metal_stale(ctx):
    """True when the Metal step has run for this cache before (its output dir has the stamp) and programs.bin is larger than it was then."""
    n = programs_size(ctx)
    try:
        with open(os.path.join(ctx.dir, metalmod.OUT_NAME, PROGRAMS_STAMP)) as f:
            seen = int(f.read().strip() or "0")
    except (OSError, ValueError):
        return False                       # never generated here (a cache `nps5 cache prepare` has not been through): nothing to refresh
    return n is not None and n > seen


def metal_refresh(tid, environ, runner_cmd=None, limit_s=300):
    """After a run: regenerate the Metal rows when programs.bin has grown (compiled live while playing). Quiet, bounded by limit_s, never raises.
    -> a one-line note or None. NPS5_METAL_REFRESH=0 turns it off."""
    if environ.get("NPS5_METAL_REFRESH", "1") == "0" or environ.get("NPS5_METAL_SHADERS", "1") == "0":
        return None
    try:
        ctx = context(tid, environ)
        if not (metal_list(ctx) or metal_gfx_list(ctx)) or not metal_stale(ctx):
            return None
        before = programs_size(ctx)
        cmd = runner_cmd or [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nps5"), "cache", "metal", tid]
        r = subprocess.run(cmd, env=dict(environ), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit_s, text=True)
        return "metal rows refreshed after the session (programs.bin grew to %s bytes): rc %d" % (before, r.returncode)
    except subprocess.TimeoutExpired:
        return "metal refresh after the session timed out (%d s); `nps5 cache metal %s` finishes it" % (limit_s, tid)
    except Exception as e:                  # an optimisation: never fails a run
        return "metal refresh skipped: %s" % (str(e) or type(e).__name__)


def metal_fields(st):
    if not st:
        return []
    return [("metal_shaders", "%d/%d" % (st["written"] - st.get("gfx_written", 0), st["listed"])), ("metal_seen", "" if st.get("seen") is None else st["seen"]),
            ("metal_active", st.get("active", "")), ("metal_failed", st.get("failed", "")),
            ("metal_gfx", "%d/%d" % (st.get("gfx_written", 0), st.get("gfx_listed", 0))), ("metal_gfx_active", st.get("gfx_active", "")),
            ("metal_gfx_failed", st.get("gfx_failed", "")), ("metal_mismatch", "1" if st.get("mismatch") else "")]


def cmd_metal(ctx, o, runner):
    if not metal_list(ctx) and not metal_gfx_list(ctx):
        print("no games/%s/%s or %s, or NPS5_METAL_SHADERS=0: nothing to generate" % (ctx.tid, metalmod.LIST_NAME, metalmod.GFX_LIST_NAME)); return 0
    if o["dry"]:
        print("[dry-run] would generate %s from %s and %s/%s.programs.bin" % (os.path.join(ctx.dir, metalmod.OUT_NAME), metal_list(ctx), ctx.dir, ctx.tid))
        return 0
    if o.get("reproduce"):
        return metal_reproduce(ctx)
    st = metal_step(ctx, runner, None, label="")
    return 0 if st and not st.get("error") and not st.get("mismatch") else 1


def metal_reproduce(ctx):
    """`nps5 cache metal <id> --reproduce`: regenerate every row of both lists for EVERY GPU class (not only this Mac's) from this
    cache and print the `reproduced=N of N` record line the per-class lists' .verified records need. Writes nothing into the cache."""
    import tempfile
    prog = os.path.join(ctx.dir, "%s.programs.bin" % ctx.tid)
    lp, gp = (os.path.join(ctx.p.dir, n) for n in (metalmod.LIST_NAME, metalmod.GFX_LIST_NAME))
    work = tempfile.mkdtemp(prefix="metal-repro-", dir=ctx.root)
    try:
        res = metalmod.reproduce(lp, gp, prog, os.path.join(ctx.dir, "kk-libcache", "msl"), ctx.environ, work, jobs=compile_jobs(ctx.environ),
                                 keep_dir=ctx.root + "." + metalmod.KK_VS_KEEP)
    except (metalmod.MetalError, OSError) as e:
        print("reproduce: %s" % e); return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for kind, key, cls, why in res["failed"]:
        print("NOT reproduced: %s %s class %s: %s" % (kind, key, cls, why))
    for l in metalmod.reproduce_record(res):
        print(l)
    return 0 if res["rows"] and res["reproduced"] == res["rows"] else 1


WARM_SAVE = "nps5-prepare"


def warm_save(ctx):
    """The save a warm start runs with -> (name or None). A title whose profile has `usersettings` rows renders with the settings
    those rows put in the game's own settings file (below /download0); a start without /download0 renders with the game's defaults
    and builds other pipelines (SAROS sg0, 2026-12-03: 124 driver pipelines compiled live in the first minute of the next start
    after a prepare whose warm starts had no settings file). Such a title without titles USERDATA warms with a save of its own,
    <scratch>/userdata/<id>/nps5-prepare, so `nps5 run` writes the settings file there first; the player's saves are never used.
    A titles USERDATA folder is the player's own /download0: the warm start uses it like every run (no --save)."""
    if not ctx.p.get("usersettings") or ctx.titles.get("USERDATA"):
        return None
    os.makedirs(os.path.join(ctx.scratch, "userdata", ctx.tid, WARM_SAVE), exist_ok=True)
    return WARM_SAVE


def warm_starts(ctx, app0, o, runner, build_libs):
    """Two short normal starts after the two passes (--no-warm skips them). The renderer's presentation / overlay blits and a few
    kernels exist only once a real start opens its window, so no list holds them: start 1 compiles them from source and KK collects
    their MSL, the library build turns that into metallibs, start 2 builds them from the metallibs so the Metal archive holds them
    under the identity every later start uses. Without them the first two starts of the player compile 5-6 of these (in the
    window-open half second, never in game). A failed warm start is only a warning: the prepared list is complete either way.
    -> number of warm starts that ended rc 0."""
    scenes = scene_names(ctx, [])
    scene = scenes[0] if scenes else None
    words = cache_env(ctx.tid, ctx.dir, ctx.metal, environ=ctx.environ) + launch_words(ctx, app0)
    save = warm_save(ctx)
    ok = 0
    for i in (1, 2):
        print("prepare: warm start %d of 2: a short normal start builds the window's own helper pipelines (%s)%s"
              % (i, scene or "title", ", with the profile's game settings (save %s)" % save if save else ""), flush=True)
        cmd = run_cmd(ctx.tid, "cache-warm-%d" % i, scene, o["secs"] or 120, words)
        if save:
            cmd += ["--save", save]
        rc = _call(cmd, ctx, runner)
        if rc != 0:
            print("prepare: warning: warm start %d ended rc=%s; the first normal starts may compile a few helper pipelines" % (i, rc), flush=True)
            break
        ok += 1
        if i == 1:
            build_libs()
    return ok


def libcache_builder(ctx):
    """The script that builds <KK_LIBCACHE_DIR>/msl into /lib: $NPS5_KK_LIBCACHE_BUILD, else scripts/kk-libcache-build.sh of this repo."""
    lc = ctx.environ.get("NPS5_KK_LIBCACHE_BUILD") or os.path.join(REPO, "scripts", "kk-libcache-build.sh")
    return lc if os.path.isfile(lc) else None


# ---------------------------------------------------------------- stable dir: adoption, STACK.txt, store checks
def tree_manifest(root):
    """{relative path: size, or 'd' for a directory, 'l:<target>' for a link} of a tree (no content read)."""
    out = {}
    for dp, dn, fn in os.walk(root):
        for n in dn + fn:
            full = os.path.join(dp, n); rel = os.path.relpath(full, root)
            if os.path.islink(full):
                out[rel] = "l:" + os.readlink(full)
            elif os.path.isdir(full):
                out[rel] = "d"
            else:
                out[rel] = os.path.getsize(full)
    return out


def dir_age(d):
    """Newest mtime of the dir and its top-level entries (the files Kyty rewrites in place do not touch the dir's own mtime)."""
    t = 0.0
    try:
        t = os.stat(d).st_mtime
        for n in os.listdir(d):
            try:
                t = max(t, os.lstat(os.path.join(d, n)).st_mtime)
            except OSError:
                pass
    except OSError:
        pass
    return t


def recorded_hw(d):
    """The hardware key a cache dir says it was built for (prepared.tsv or STACK.txt), None when it does not say."""
    for n in ("prepared.tsv", STACK_FILE):
        kv = read_kv(os.path.join(d, n)) or {}
        if kv.get("hw"):
            return kv["hw"]
    return None


def sibling_candidates(ctx):
    """-> [(mtime, path)] newest first: stack-keyed dirs (<gpu>-<8 hex>) of THIS title and GPU whose recorded hardware key is this one's or unrecorded
    (a dir a player filled by playing carries no prepared.tsv; KosmicKrisp's stamp and Kyty's driver signature still reject another GPU / OS).
    Never another title (the root is per title), another GPU back end (the prefix), a dir of another hardware key, or an empty dir."""
    out = []
    try:
        names = os.listdir(ctx.root)
    except OSError:
        return out
    pat = re.compile(r"^%s-[0-9a-f]{8}$" % re.escape(ctx.gpu))
    for n in names:
        d = os.path.join(ctx.root, n)
        if not pat.match(n) or os.path.islink(d) or not os.path.isdir(d):
            continue
        hw = recorded_hw(d)
        if hw is not None and hw != ctx.hw:
            continue
        if not any(os.path.exists(os.path.join(d, f % ctx.tid)) for f in ("%s.programs.bin", "%s.bin", "%s.pipelines.journal")) \
                and not os.path.isdir(os.path.join(d, "kk-archive")):
            continue
        out.append((dir_age(d), d))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def hw_family(hw):
    """'g16-26B131' -> 'g16': the GPU family part of a hardware cache key (hw.cache_key = <gpu family>-<OS build>)."""
    return (hw or "").split("-", 1)[0]


# osadopt 2026-11-27: stores compiled by ONE OS build (KosmicKrisp's Metal binary archive, its metallib library cache, Kyty's driver pipeline
# cache). An adoption across OS builds drops them from the clone (they would only reject themselves and be rebuilt); everything that is
# OS-independent input stays: pipeline + shader journals (what this player has seen), programs.bin, KosmicKrisp's collected MSL texts.
OS_COMPILED = ("kk-archive", os.path.join("kk-libcache", "lib"), "%s.bin")


def os_update_candidates(ctx):
    """-> [(mtime, path)] newest first: STABLE dirs of this title and GPU back end recorded for ANOTHER OS build of the SAME GPU family (the dir
    the player used before an OS update). The stable dir name hashes the full hardware key, so an OS update would otherwise start empty and lose
    the player's journals (macOS 26 -> 27 on 2026-11-27: 2,712 recorded pipelines -> 611). Never another GPU family, title or back end."""
    out = []
    fam = hw_family(ctx.hw)
    if not fam or fam == "unknown":
        return out
    try:
        names = os.listdir(ctx.root)
    except OSError:
        return out
    mine = os.path.basename(ctx.dir)
    for n in names:
        d = os.path.join(ctx.root, n)
        if n == mine or not STABLE_RE.match(n) or not n.startswith(ctx.gpu + "-stable-") or os.path.islink(d) or not os.path.isdir(d):
            continue
        hw = recorded_hw(d)
        if hw is None or hw == ctx.hw or hw_family(hw) != fam:
            continue
        if not any(os.path.exists(os.path.join(d, f % ctx.tid)) for f in ("%s.programs.bin", "%s.pipelines.journal")):
            continue
        out.append((dir_age(d), d))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def drop_os_compiled(d, tid):
    """Remove the OS-build-compiled stores (OS_COMPILED) from a freshly cloned dir; an emptied kk-libcache keeps an empty lib/ so the launch
    still passes KK_LIBCACHE_DIR (KosmicKrisp then records MSL texts again, which the graphics pairs need). -> names dropped."""
    gone = []
    for rel in OS_COMPILED:
        p = os.path.join(d, rel % tid if "%s" in rel else rel)
        if os.path.isdir(p) and not os.path.islink(p):
            rmtree_inside(p, d); gone.append(os.path.basename(p))
        elif os.path.lexists(p):
            os.remove(p); gone.append(os.path.basename(p))
    if os.path.isdir(os.path.join(d, "kk-libcache")):
        os.makedirs(os.path.join(d, "kk-libcache", "lib"), exist_ok=True)
    return gone


def mark_os_pending(d, old_hw, new_hw):
    """osadopt2: after a cross-OS adoption the clone's prepared.tsv still names the OLD hardware key, so status read "not prepared" until a full
    prepare. The list state (journals, programs.bin, the prepared list) did carry over; the OS-compiled stores did not (drop_os_compiled). The record is
    rewritten for the new hw and says so: os_stores=pending (+ os_from=<old hw>). status() reports it prepared with 'OS stores pending'; the launch
    phase (KYTY_PIPELINE_REPLAY_ALL + helper prewarm, always on for a title with a list) rebuilds them at the start, and
    clear_os_pending drops the marker once <id>.bin exists again. A dir without a good prepared.tsv (rc=0) is left alone: it was never prepared."""
    pt = os.path.join(d, "prepared.tsv")
    kv = read_kv(pt)
    if not kv or kv.get("rc") != "0":
        return False
    kv["hw"] = new_hw
    kv["os_stores"] = "pending"
    kv["os_from"] = old_hw or "?"
    write_kv(pt, kv, "# prepared.tsv adopted across an OS update by nps5 (osadopt2): list state kept, OS-compiled stores pending (rebuilt by the launch replay)")
    return True


def write_kv(path, kv, header):
    with open(path + ".tmp", "w") as f:
        f.write(header + "\n")
        for k, v in kv.items():
            f.write("%s=%s\n" % (k, v))
    os.replace(path + ".tmp", path)


def clear_os_pending(ctx):
    """Drop the os_stores=pending marker once a start has rebuilt the driver cache (<id>.bin is back). -> True when cleared."""
    pt = os.path.join(ctx.dir, "prepared.tsv")
    kv = read_kv(pt)
    if not kv or kv.get("os_stores") != "pending" or not os.path.isfile(os.path.join(ctx.dir, "%s.bin" % ctx.tid)):
        return False
    kv.pop("os_stores", None); kv.pop("os_from", None)
    write_kv(pt, kv, "# written by nps5 cache prepare; read by nps5 cache status (a key mismatch means stale)")
    return True


def adopt_sibling(ctx, log=None):
    """The stable dir does not exist yet: APFS-clone (cp -c -R) the newest compatible stack-keyed sibling into it, verify the clone against the
    source (same tree, same sizes), then rename it into place. With no such sibling, the newest stable dir of the same GPU family on another OS
    build (an OS update, os_update_candidates) is cloned the same way and its OS-compiled stores are dropped from the clone. The source is never
    moved or deleted. -> (state, source name or None) with state 'have' (dir existed), 'adopted', 'empty' (no candidate), 'failed' (clone or
    verify failed: nothing left behind, starts empty)."""
    say = log or (lambda m: None)
    if os.path.isdir(ctx.dir):
        return "have", None
    cands, cross_os = sibling_candidates(ctx), False
    if not cands:
        cands = os_update_candidates(ctx); cross_os = bool(cands)
    if not cands:
        return "empty", None
    src = cands[0][1]
    tmp = ctx.dir + ".adopting"
    if os.path.lexists(tmp):
        rmtree_inside(tmp, ctx.root)                          # a leftover of an interrupted adoption (ours)
    os.makedirs(ctx.root, exist_ok=True)
    r = subprocess.run(["cp", "-c", "-R", src, tmp], capture_output=True)   # APFS clone: instant, no extra disk (no plain-copy fallback: 1+ GB)
    if r.returncode != 0 or tree_manifest(src) != tree_manifest(tmp):
        rmtree_inside(tmp, ctx.root)
        say("cache: could not clone %s into the stable cache dir (%s): starting empty" % (os.path.basename(src), (r.stderr or b"").decode(errors="replace").strip()[:120] or "clone differs"))
        return "failed", os.path.basename(src)
    if cross_os:
        try:
            gone = drop_os_compiled(tmp, ctx.tid)
        except OSError as e:
            rmtree_inside(tmp, ctx.root)
            say("cache: could not prepare the clone of %s for this OS build (%s): starting empty" % (os.path.basename(src), e))
            return "failed", os.path.basename(src)
        say("cache: OS update: %s was built for %s, this Mac is %s; kept its journals and inputs, dropped %s (rebuilt at this start)"
            % (os.path.basename(src), recorded_hw(src), ctx.hw, ", ".join(gone) or "nothing"))
    if cross_os:
        mark_os_pending(tmp, recorded_hw(src), ctx.hw)
    os.rename(tmp, ctx.dir)
    say("cache: stable cache dir %s adopted a clone of %s (the old one is kept)" % (os.path.basename(ctx.dir), os.path.basename(src)))
    return "adopted", os.path.basename(src)


def write_stack(ctx, adopted_from=None):
    """STACK.txt: the full stack of the latest start (diagnostics only: nothing reads it for a decision except the Metal rows check below) and a
    short history, one line per change of stack. -> the Kyty commit the dir saw before, None for a new dir."""
    path = os.path.join(ctx.dir, STACK_FILE)
    prev = read_kv(path) or {}
    hist = [l.rstrip("\n") for l in open(path)] if os.path.isfile(path) else []
    hist = [l for l in hist if l.startswith("history\t")]
    ident = ctx.identity(); ident["kk"] = ctx.commits["kk"]
    stack = " ".join("%s=%s" % (k, ident[k]) for k in KEY_FIELDS)
    if not hist or not hist[-1].endswith(" " + stack):
        hist.append("history\t%s %s" % (time.strftime("%Y-%m-%d", time.gmtime()), stack))
    try:
        with open(path + ".tmp", "w") as f:
            f.write("# written by nps5 (cachekey); diagnostics only. The stores in this folder validate themselves.\n")
            for k in KEY_FIELDS:
                f.write("%s=%s\n" % (k, ident[k]))
            f.write("title=%s\ngpu=%s\nkey=%s\n" % (ctx.tid, ctx.gpu, ctx.key))
            if adopted_from or prev.get("adopted_from"):
                f.write("adopted_from=%s\n" % (adopted_from or prev.get("adopted_from")))
            for l in hist[-20:]:
                f.write(l + "\n")
        os.replace(path + ".tmp", path)
    except OSError:
        pass
    return prev.get("kyty")


def metal_rows_aside(ctx, prev_kyty, adopted_from):
    """Our generated Metal rows (metal-shaders/) are verified against the emitter of the Kyty that wrote them (their `b_msl` hashes) and are keyed on
    KosmicKrisp's MSL text, not on Kyty's code: a new Kyty emitter with an unchanged KK text would be served the old replacement. A stable dir
    therefore sets them aside (one generation, `metal-shaders.aside`) when the Kyty commit moved; `nps5 cache metal <id>` regenerates them.
    -> True when they were set aside."""
    d = os.path.join(ctx.dir, metalmod.OUT_NAME)
    if not os.path.isdir(d):
        return False
    if prev_kyty is not None and prev_kyty == ctx.commits["kyty"]:
        return False
    if prev_kyty is None and adopted_from is None:
        return False                                            # a dir without a STACK.txt that was not just adopted (a manual prepare): left alone
    aside = d + ".aside"
    if os.path.lexists(aside):
        rmtree_inside(aside, ctx.dir)
    os.rename(d, aside)
    return True


def prepare_stable_dir(ctx, log=None):
    """For a normal start with the stable dir on: adopt a sibling when the dir is missing, set the Metal rows aside when the Kyty commit moved,
    refresh STACK.txt. -> list of notes for the run's warnings. Never raises (the cache is an optimisation)."""
    notes = []
    try:
        state, src = adopt_sibling(ctx, log)
        if state == "adopted":
            notes.append("stable cache dir: started from a clone of %s (the old dir is kept; Kyty / KosmicKrisp reuse what still matches this build)" % src)
        elif state == "failed":
            notes.append("stable cache dir: could not clone %s: this start begins empty" % src)
        os.makedirs(ctx.dir, exist_ok=True)
        if state != "adopted":
            clear_os_pending(ctx)
        prev = write_stack(ctx, src if state == "adopted" else None)
        aside = metal_rows_aside(ctx, prev if state != "adopted" else (read_kv(os.path.join(ctx.dir, "prepared.tsv")) or {}).get("kyty"), src if state == "adopted" else None)
        regen = metal_autogen(ctx)
        if regen:
            notes.append(regen)
        elif aside:
            notes.append("Metal shaders of this cache were made by another Kyty build and are set aside (metal-shaders.aside): `nps5 cache metal %s` regenerates them" % ctx.tid)
    except (OSError, CacheError) as e:
        notes.append("stable cache dir not prepared: %s" % e)
    return notes


AUTOGEN_FAILED = "metal-shaders.autogen-failed"


def autogen_fingerprint(ctx):
    """osadopt2: what a failed autogen depended on: programs.bin (size + mtime), the MSL tool (path + mtime) and the row lists (sha of their text).
    Any change retries; the same inputs would fail the same way."""
    def st(p):
        try:
            x = os.stat(p); return "%d:%d" % (x.st_size, int(x.st_mtime))
        except OSError:
            return "none"
    tool = metalmod.tool_path(ctx.environ) if hasattr(metalmod, "tool_path") else ""
    try:
        tool = tool if isinstance(tool, str) else ""
    except Exception:
        tool = ""
    h = hashlib.sha256()
    for lst in (metal_list(ctx), metal_gfx_list(ctx)):
        try:
            h.update(open(lst, "rb").read() if lst else b"-")
        except OSError:
            h.update(b"?")
    return "programs=%s tool=%s@%s lists=%s" % (st(os.path.join(ctx.dir, "%s.programs.bin" % ctx.tid)), tool, st(tool), h.hexdigest()[:16])


def metal_autogen(ctx, step=None, show=False):
    """osadopt 2026-11-27: a normal start regenerates our Metal rows when the cache has a programs.bin but no metal-shaders/ (set aside because
    the Kyty build moved, or never generated in this dir: an adopted / OS-updated dir). Before, the rows stayed aside until someone ran
    `nps5 cache metal` by hand, so players (and the laptop since 2026-11-25) ran KosmicKrisp's shaders only. CPU only, ~2 s. A failed or
    mismatched generation leaves no metal-shaders/ (KosmicKrisp's own shaders, as before). NPS5_METAL_AUTOGEN=0 or NPS5_METAL_SHADERS=0: off.
    metalstale 2026-11-27: rows that exist but were made for other lists / another GPU class (metal.launch_words refuses them) are regenerated
    the same way. Before, such a start ran with NO custom shaders and no KK_MSL_CANON_KEY, which changed KosmicKrisp's driver identity and
    made Kyty set the whole driver pipeline cache aside (a full rebuild). show=True prints the progress lines (the run path), else they are swallowed.
    -> a note, or None when nothing was to do."""
    e = ctx.environ
    if e.get("NPS5_METAL_AUTOGEN", "1") == "0" or e.get("NPS5_METAL_SHADERS", "1") == "0":
        return None
    out = os.path.join(ctx.dir, metalmod.OUT_NAME)
    if not os.path.isfile(os.path.join(ctx.dir, "%s.programs.bin" % ctx.tid)) or not (metal_list(ctx) or metal_gfx_list(ctx)):
        return None
    if os.path.isdir(out):
        if os.path.isfile(os.path.join(out, PROGRAMS_STAMP)) and not metalmod.launch_words(ctx.dir, os.path.join(ctx.p.dir, metalmod.LIST_NAME), e)[1]:
            return None                                  # finished and current for these lists and this GPU class
        # rvtoday: every finished generation ends with the programs stamp. A dir without it is a generation that was killed half way (the graphics
        # step writes file by file into the dir): it was never refreshed (metal_stale needs the stamp) and never regenerated. Set it aside, generate anew.
        if not os.path.isfile(os.path.join(out, PROGRAMS_STAMP)):
            part = out + ".partial"
            if os.path.lexists(part):
                rmtree_inside(part, ctx.dir)
            os.rename(out, part)
        # else: finished but stale (lists / GPU class moved): never loaded; generate() replaces it, a failure below removes it
    import contextlib, io
    fp, mark = autogen_fingerprint(ctx), os.path.join(ctx.dir, AUTOGEN_FAILED)
    if e.get("NPS5_METAL_AUTOGEN") != "force" and os.path.isfile(mark):
        kv = read_kv(mark) or {}
        if kv.get("fingerprint") == fp:
            msg = ("Metal shaders: our custom shaders are OFF (KosmicKrisp's own are used): the generation failed (%s) and no input changed since; "
                   "NPS5_METAL_AUTOGEN=force or `nps5 cache metal %s` retries" % (kv.get("why", "?")[:120], ctx.tid))
            print("cache: " + msg, flush=True)
            return msg
    buf = io.StringIO()
    try:
        with (contextlib.nullcontext() if show else contextlib.redirect_stdout(buf)):
            st = (step or metal_step)(ctx, None, None, label="start: ")
    except Exception as ex:                       # an optimisation: never fails a start
        st = dict(error=str(ex) or type(ex).__name__)
    if st and not st.get("error") and not st.get("mismatch") and st.get("written") and os.path.isdir(out):
        stamp_programs(ctx)
        if os.path.lexists(mark):
            os.remove(mark)
        return "Metal shaders generated at start for this Kyty build: %d of our kernels / pairs" % st["written"]
    if os.path.isdir(out):
        rmtree_inside(out, ctx.dir)
    why = (st or {}).get("mismatch") or (st or {}).get("error") or "nothing generated"
    try:
        write_kv(mark, dict(fingerprint=fp, why=str(why).replace("\n", " ")[:200], date=time.strftime("%Y-%m-%d", time.gmtime())),
                 "# nps5: Metal shader autogen failed for these inputs; not retried until one changes (NPS5_METAL_AUTOGEN=force retries)")
    except OSError:
        pass
    print("cache: Metal shaders: our custom shaders are OFF this start: generation failed (%s); KosmicKrisp's own are used" % str(why)[:120], flush=True)
    return "Metal shaders not generated at start (%s): KosmicKrisp's own shaders are used; `nps5 cache metal %s` regenerates them" % (str(why)[:120], ctx.tid)


# What validates each store of a cache dir (checked 2026-11-25 against the RC Kyty / KK sources; tests/test_cache.py T6 pins the list):
STABLE_DIR_CHECKS = (
    ("<id>.bin (driver pipeline cache)", "Kyty: header signature (vendor/device/driver/pipelineCacheUUID) + XXH3; <id>.cacheprep stamp codegen+fp+drv: another identity = Upgrade (old file set aside, full replay)"),
    ("<id>.programs.bin (translated programs)", "Kyty programDiskCache: header identity = CodegenFingerprint (+ device); another identity = file not used, replaced at the next save"),
    ("<id>.pipelines.journal / .shaders.journal", "Kyty: header identity (device, inputs only: guest code + state, never translator output); survives codegen changes by design"),
    ("<id>.pipelines.known (default off)", "Kyty: driver signature + cold salt; dropped when the driver cache started empty"),
    ("kk-archive/<stamp>/", "KosmicKrisp: <stamp> hashes format, KK version + mesa sha (or ARCHIVE_EPOCH), OS build, GPU: a new stamp = a new empty subdir; old stamp dirs stay as dead weight (see report)"),
    ("kk-libcache/", "KosmicKrisp: content key (MSL text, options, KK stamp, GPU); a stale entry can only miss"),
    ("metal-shaders/ (our generated rows)", "launcher: index sha of the lists + GPU class; NOT the emitter: set aside here when the Kyty commit moved (metal_rows_aside)"),
)


def clone_scratch_cache(src_scratch, dst_scratch, tid):
    """metalstale 2026-11-27: a scratch copy of a title's cache (e.g. a playtest scratch) = the cache dir AND its sibling keep store
    <cache root>.kk-vs-keep (KosmicKrisp vertex texts the graphics pairs are made from). Without the store `nps5 cache metal` generates 0 pairs."""
    n = 0
    for name in (tid, tid + "." + metalmod.KK_VS_KEEP):
        s, d = os.path.join(src_scratch, "cache", name), os.path.join(dst_scratch, "cache", name)
        if os.path.isdir(s):
            clone_dir(s, d); n += 1
    return n


def clone_dir(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    r = subprocess.run(["cp", "-c", "-R", src, dst], capture_output=True)       # APFS clone: instant, no extra disk
    if r.returncode != 0:
        subprocess.run(["cp", "-R", src, dst], check=True)


def cmd_check(ctx, o, runner):
    st, lines = status(ctx)
    app0 = app0_of(ctx, o["dry"])
    if st != "prepared" and not o["dry"]:
        raise CacheError("\n".join(lines) + "\ncache check needs a prepared cache for this stack: nps5 cache prepare %s" % ctx.tid)
    rows = ["scene\trc\tcompiled\tlibraries\tstalls>%dms\tstall_s\tworst_ms\tred" % STALL_MS]
    out_dir = os.path.join(ctx.root, "check-%s" % ctx.key); os.makedirs(out_dir, exist_ok=True) if not o["dry"] else None
    bad = 0
    for s in scene_names(ctx, o["scene"]):
        d = os.path.join(ctx.root, "verify", ctx.key, s); mid = ctx.metal + ".v." + s
        words = cache_env(ctx.tid, d, mid, environ=ctx.environ) + launch_words(ctx, app0) + [("KYTY_PROGRESS_TITLE_LOG", "1"), ("KYTY_PIPELINE_STATS", "1")]
        tag = "cache-check-" + s
        cmd = run_cmd(ctx.tid, tag, s, o["secs"] or 180, words)
        if o["dry"]:
            print("[dry-run] clone %s -> %s; %s" % (ctx.dir, d, " ".join(shlex.quote(c) for c in cmd))); continue
        clone_dir(ctx.dir, d)
        om = os_metal_dir(ctx.metal)
        if om and os.path.isdir(om):
            clone_dir(om, os_metal_dir(mid))
        rd = os.path.join(ctx.scratch, "runs", ctx.tid, tag)
        t_start = time.time()
        rc = _call(cmd, ctx, runner)
        ms, err = [], ""
        # only this run's files: when the run was refused or never started, the folder still holds the previous check
        fresh = os.path.isfile(os.path.join(rd, "run.json")) and os.stat(os.path.join(rd, "run.json")).st_mtime >= t_start - 2
        if fresh:
            try:
                import frames as fr
                ms = fr.load_run_frames(rd).ms
            except Exception:
                ms = []
            try:
                with open(os.path.join(rd, "run.err"), errors="replace") as f: err = f.read()
            except OSError:
                err = ""
        bad += 1 if (rc != 0 or not fresh) else 0
        rows.append(check_row(s, rc if fresh or rc != 0 else "norun", parse_check(err, ms)))
        rmtree_inside(d, ctx.root)
        if om: shutil.rmtree(os_metal_dir(mid), ignore_errors=True)
    if not o["dry"]:
        with open(os.path.join(out_dir, "check.tsv"), "w") as f:
            f.write("\n".join(rows) + "\n")
        print("\n".join(rows))
        if bad:
            print("cache check: %d scene run(s) failed or did not start; their rows are not a measurement" % bad)
    return 1 if bad else 0


def cmd_status(ctx, o, runner):
    st, lines = status(ctx)
    print("\n".join(lines)); print("state: %s" % st)
    return 0 if st == "prepared" else 1


def default_runner(cmd, env=None, capture=False):
    if capture:
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, errors="replace")
        return r.returncode, r.stdout + r.stderr
    return subprocess.call(cmd, env=env)


def parse(argv):
    o = dict(scene=[], secs=None, dry=False, rebuild=False, write=False, single=False, nowarm=False, list=None, shaders=[], contrib=[], pr=False, confirm=None, reproduce=False, **{"from": []})
    pos, i = [], 0
    VAL = {"--scene": "scene", "--from": "from", "--shaders": "shaders", "--secs": "secs", "--list": "list"}
    while i < len(argv):
        a = argv[i]
        if a == "--contrib":                       # takes every following non-option word (a shell glob)
            while i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                o["contrib"].append(argv[i + 1]); i += 1
        elif a in VAL:
            if i + 1 >= len(argv):
                raise CacheError("%s needs a value" % a, 2)
            k = VAL[a]; v = argv[i + 1]
            if isinstance(o[k], list): o[k].append(v)
            else: o[k] = v
            i += 1
        elif a in ("--dry-run", "--rebuild", "--write", "--single-pass", "--pr", "--no-warm", "--reproduce"):
            o[{"--dry-run": "dry", "--single-pass": "single", "--no-warm": "nowarm"}.get(a, a[2:])] = True
        elif a.startswith("--"):
            raise CacheError("unknown option %s" % a, 2)
        else:
            pos.append(a)
        i += 1
    if len(pos) != 2:
        raise CacheError("usage: nps5 cache record|merge|share|verify-list|prepare|heal|metal|check|status <id> [options]; see --help", 2)
    if o["secs"] is not None and not re.fullmatch(r"\d+", o["secs"]):
        raise CacheError("--secs must be a number", 2)
    return pos[0], pos[1], o


CMDS = {"heal": cmd_heal, "metal": cmd_metal, "record": cmd_record, "merge": cmd_merge, "share": cmd_share, "verify-list": cmd_verify_list, "prepare": cmd_prepare, "check": cmd_check, "status": cmd_status}


def main(argv, environ=None, runner=default_runner, ctx=None):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0 if argv else 2
    try:
        cmd, tid, o = parse(argv)
        if cmd not in CMDS:
            raise CacheError("unknown cache command %s" % cmd, 2)
        ctx = ctx or context(tid, dict(os.environ if environ is None else environ))
        return CMDS[cmd](ctx, o, runner)
    except CacheError as e:
        print("nps5 cache: %s" % e, file=sys.stderr); return e.code
    except runmod.Refuse as e:
        print("nps5 cache: %s" % e, file=sys.stderr); return e.code
    except OSError as e:
        print("nps5 cache: %s" % e, file=sys.stderr); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
