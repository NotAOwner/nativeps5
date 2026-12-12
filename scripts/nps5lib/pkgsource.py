"""Where a title's files come from: an extracted folder (APP0 alone) or a PS5 debug package (APP0 = a stub tree).

Any title can run from its package. The runtime's rule (ps5recomp kernel/vfs/nps5_pkgref.c, the same rule as
scenery.pkg_settings): when NPS5_PKG and NPS5_PKGFSD are both set, a file under APP0 that is only a stub
`<file>.nps5seg/manifest.json` (format nps5pkgref/1, made by ps5recomp tools/pkgref_stubs.py) is read from the package
through the helper nps5-pkgfsd; real files under APP0 are read as they are. Without the two words every file is read
from the folder. So the source is chosen by the presence of the words, nothing else, and a title without them is
unchanged.

The player does not name the form (detect()): titles `GAME` (or `APP0`) may point at the dump's folder or at the package file
itself. A package is recognised by its first bytes (FIH / CNT), not by its name. For a package nps5 makes the game folder
once, beside the scratch (<scratch>/game/<package name>/app0: the executables copied out as they are, SELF or not, plus the
stubs of ps5recomp tools/pkgref_stubs.py), finds the helper itself (find_helper) and sets the three words. A words-set
environment (ENV, --env) still wins, and PKG / PKGFSD / PKG_CACHE_DIR keep working.

titles/<id>.env may name the package with the keys PKG, PKGFSD and PKG_CACHE_DIR (shorthand for the ENV words
NPS5_PKG, NPS5_PKGFSD and NPS5_PKG_CACHE_DIR; an ENV word of the same name wins). `nps5 run` refuses a start whose
source cannot work, because the runtime would not say so: a stub tree without the words reads every package-backed file
as its 1-line manifest, a package without a helper is ignored, and the translated eboot must be a real file.
"""
import hashlib, json, os, re, shutil, subprocess, sys

SEG = ".nps5seg"
TITLES_PKG_KEYS = (("PKG", "NPS5_PKG"), ("PKGFSD", "NPS5_PKGFSD"), ("PKG_CACHE_DIR", "NPS5_PKG_CACHE_DIR"))
SHALLOW_DIRS = ("", "sce_sys", "sce_module")      # a stub tree has stubs here (eboot/param files, keystone, modules); never a full walk


def titles_words(titles):
    """titles keys -> [(env word, value)] in a fixed order; empty values are skipped."""
    return [(w, titles[k]) for k, w in TITLES_PKG_KEYS if titles.get(k)]


def stub_count(app0, limit=1):
    """Stubs (<name>.nps5seg/manifest.json) in the top folders of APP0 (SHALLOW_DIRS), counted up to `limit`."""
    n = 0
    for sub in SHALLOW_DIRS:
        d = os.path.join(app0, sub)
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            if name.endswith(SEG) and os.path.isfile(os.path.join(d, name, "manifest.json")):
                n += 1
                if n >= limit:
                    return n
    return n


def _same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.abspath(a) == os.path.abspath(b)


def package_mismatch(game, env):
    """GAME names a package (or a game folder nps5 made from one) but the final NPS5_PKG is another file: the executables and
    the stubs would come from one package and every other file from the other. -> the problem, or None."""
    want, got = (game or {}).get("pkg"), env.get("NPS5_PKG", "")
    if not want or not got or _same_file(want, got):
        return None
    return ("GAME is the package %s but NPS5_PKG is %s: the game folder is made from the first and the rest would be read from the "
            "second. Drop the PKG key / NPS5_PKG word (GAME is enough) or point both at the same package" % (want, got))


def source_of(env, app0, game=None):
    """-> dict(mode='dir'|'pkg', problems=[...], notes=[...]) for the final run environment and APP0 (game: detect() of
    titles GAME, checked against NPS5_PKG). A problem stops the start (exit 2); a note is printed and recorded."""
    pkg, helper = env.get("NPS5_PKG", ""), env.get("NPS5_PKGFSD", "")
    problems, notes = [], []
    bad = package_mismatch(game, env)
    if bad:
        problems.append(bad)
    stubs = bool(app0) and os.path.isdir(app0) and stub_count(app0) > 0
    if not pkg and not helper:
        if stubs:
            problems.append("APP0 %s is a package stub tree (%s/manifest.json files) but NPS5_PKG and NPS5_PKGFSD are not set: every "
                            "package-backed file would read as its stub. Set PKG and PKGFSD in titles/<id>.env (or the ENV words), "
                            "or point GAME at the package file itself" % (app0, SEG))
        return dict(mode="dir", problems=problems, notes=notes)
    if not pkg and helper and not stubs:                  # a game FOLDER with the package helper set (the profile's PKGFSD): the helper is unused
        notes.append("NPS5_PKGFSD is set but the game is a folder (no package): the helper is not used")
        return dict(mode="dir", problems=problems, notes=notes)
    if not pkg or not helper:
        a, b = ("NPS5_PKG", "NPS5_PKGFSD") if pkg else ("NPS5_PKGFSD", "NPS5_PKG")
        hint = ("; no %s helper was found beside the toolkit, in ps5recomp/bin or on PATH (or set PKGFSD)" % HELPER) if pkg else ""
        problems.append("%s is set but %s is not: the runtime needs both to read the package (it ignores one alone)%s" % (a, b, hint))
        return dict(mode="pkg", problems=problems, notes=notes)
    if not os.path.isfile(pkg):
        problems.append("NPS5_PKG %s is not a file" % pkg)
    if not (os.path.isfile(helper) and os.access(helper, os.X_OK)):
        problems.append("NPS5_PKGFSD %s is not an executable file (the nps5-pkgfsd helper)" % helper)
    cache = env.get("NPS5_PKG_CACHE_DIR", "")
    if cache and os.path.exists(cache) and not os.path.isdir(cache):
        problems.append("NPS5_PKG_CACHE_DIR %s is not a folder" % cache)
    if app0 and os.path.isdir(app0):
        eboot = os.path.join(app0, "eboot.bin")
        if not os.path.isfile(eboot):
            problems.append("APP0 %s has no real eboot.bin: the eboot (and sce_module/*.prx), as they are in your dump, must be real "
                            "files beside the stubs (tools/pkgref_stubs.py never extracts executables; point GAME at the .pkg "
                            "and nps5 makes the folder itself)" % app0)
        if not stubs:
            notes.append("package words are set but APP0 %s has no stubs in its top folders: files are read from the folder" % app0)
    return dict(mode="pkg", problems=problems, notes=notes)


def describe(src, env):
    """One line for the dry run and run.json warnings."""
    if src["mode"] == "dir":
        return "app0 source: folder"
    return "app0 source: package %s via %s" % (env.get("NPS5_PKG", "?"), os.path.basename(env.get("NPS5_PKGFSD", "") or "?"))


# ---------------------------------------------------------------- the player's game: folder or package, detected
PKG_MAGICS = (b"\x7fFIH", b"\x7fCNT")
EXE_SUFFIXES = (".bin", ".prx", ".sprx", ".elf", ".self")
NEVER_COPY = {"sce_sys/about/right.sprx"}
EXE_MAGICS = (bytes.fromhex("4f153d1d"), bytes.fromhex("5414f5ee"), b"\x7fELF")
FOLDER_FORMAT = "nps5game/1"
MARK = "game.json"
MAKING = "game.json.making"                        # beside app0 while nps5 makes it: a cut-short make is remade from scratch
HELPER = "nps5-pkgfsd"


def is_package(path):
    """A PS5 / PS4 package file, by its first bytes (any name)."""
    try:
        with open(path, "rb") as f:
            return f.read(4) in PKG_MAGICS
    except OSError:
        return False


def find_helper(environ):
    """The nps5-pkgfsd helper: NPS5_PKGFSD if set, else beside the toolkit (<root>/nps5-pkgfsd/target/release, <root>/nps5-pkgfsd,
    <root>/bin), in ps5recomp/bin, or on PATH. -> path or None."""
    if environ.get("NPS5_PKGFSD"):
        return environ["NPS5_PKGFSD"]
    root = environ.get("NPS5_ROOT") or ""
    cands = []
    if root:
        cands += [os.path.join(root, HELPER, "target", "release", HELPER), os.path.join(root, HELPER, HELPER), os.path.join(root, "bin", HELPER)]
    if environ.get("NPS5_RECOMP_DIR"):
        cands.append(os.path.join(environ["NPS5_RECOMP_DIR"], "bin", HELPER))
    for c in cands:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return shutil.which(HELPER, path=environ.get("PATH", os.defpath))


def game_folder(pkg, scratch):
    """Where nps5 keeps the game folder of a package: <scratch>/game/<package file name without .pkg>/app0."""
    stem = os.path.basename(pkg)
    stem = stem[:-4] if stem.lower().endswith(".pkg") else stem
    stem = re.sub(r"[^A-Za-z0-9_.+-]", "_", stem) or "package"
    return os.path.join(scratch, "game", stem, "app0")


def _pkg_stamp(pkg):
    st = os.stat(pkg)
    return dict(format=FOLDER_FORMAT, pkg=os.path.abspath(pkg), size=st.st_size, mtime_ns=st.st_mtime_ns)


def folder_ready(pkg, app0):
    """True when <app0>/../game.json records this package (same path, size, mtime) and eboot.bin is a real file."""
    try:
        with open(os.path.join(os.path.dirname(app0), MARK)) as f:
            m = json.load(f)
        return m == _pkg_stamp(pkg) and os.path.isfile(os.path.join(app0, "eboot.bin"))
    except (OSError, ValueError):
        return False


def detect(titles, environ, scratch):
    """-> dict(given, app0, kind='folder'|'stubs'|'package', pkg, made, words=[(K, V)], notes=[]). No side effects.
    titles GAME (or APP0) is the player's dump: a folder (extracted dump or a stub tree) or a package file."""
    given = titles.get("GAME") or titles.get("APP0") or ""
    out = dict(given=given, app0=given, kind="folder", pkg=None, made=True, words=[], notes=[])
    if titles.get("GAME") and titles.get("APP0") and titles["GAME"] != titles["APP0"]:
        out["notes"].append("GAME and APP0 are both set: GAME %s is used, APP0 %s is not" % (titles["GAME"], titles["APP0"]))
    if given and os.path.isfile(given) and is_package(given):
        out.update(kind="package", pkg=given, app0=game_folder(given, scratch))
        out["made"] = folder_ready(given, out["app0"])
        out["words"].append(("NPS5_PKG", given))
    elif given and os.path.isdir(given) and stub_count(given) > 0:
        out["kind"] = "stubs"
        try:
            with open(os.path.join(os.path.dirname(given.rstrip("/")), MARK)) as f:
                m = json.load(f)                       # a folder nps5 made records its package
            if m.get("format") == FOLDER_FORMAT and os.path.isfile(m.get("pkg", "")):
                out["pkg"] = m["pkg"]; out["words"].append(("NPS5_PKG", m["pkg"]))
        except (OSError, ValueError, AttributeError):
            pass
    if out["kind"] != "folder":
        helper = find_helper(dict(environ, NPS5_PKGFSD=titles.get("PKGFSD") or environ.get("NPS5_PKGFSD", "")))
        if helper:
            out["words"].append(("NPS5_PKGFSD", helper))      # none found: source_of() reports it against the final environment
        if not titles.get("PKG_CACHE_DIR") and out["pkg"]:
            out["words"].append(("NPS5_PKG_CACHE_DIR", os.path.join(os.path.dirname(game_folder(out["pkg"], scratch)), "pkgidx")))
    return out


class PkgClient:
    """The helper's pipe protocol v1 (hello / list / open / read / quit)."""

    def __init__(self, helper, pkg, cache_dir=None, popen=subprocess.Popen):
        cmd = [helper, "serve", pkg] + (["--cache-dir", cache_dir] if cache_dir else [])
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)
        self.p = popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        r = self.call("hello")
        if not r.startswith("ok"):
            raise OSError("%s hello: %s" % (HELPER, r[:200]))
        self.max_read = 1 << 20
        for t in r.split():
            if t.startswith("max_read="):
                self.max_read = max(1, min(int(t[9:]), 4 << 20))

    def call(self, line):
        self.p.stdin.write(line.encode() + b"\n"); self.p.stdin.flush()
        r = self.p.stdout.readline()
        if not r:
            raise OSError("%s went away" % HELPER)
        return r.decode("utf-8", "replace").rstrip("\n")

    def list(self):
        r = self.call("list")
        if not r.startswith("ok "):
            raise OSError("%s list: %s" % (HELPER, r[:200]))
        out = []
        for _ in range(int(r.split()[1])):
            fid, size, path = self.p.stdout.readline().decode("utf-8", "replace").rstrip("\n").split(" ", 2)
            out.append((int(fid), int(size), path))
        return out

    def open(self, path):
        r = self.call("open " + path)
        if not r.startswith("ok "):
            raise OSError("%s: %s is not in the package (%s)" % (HELPER, path, r[:120]))
        w = r.split()
        return int(w[1]), int(w[2])

    def read(self, fid, off, n):
        out = bytearray()
        while len(out) < n:
            r = self.call("read %d %d %d" % (fid, off + len(out), min(self.max_read, n - len(out))))
            if not r.startswith("ok "):
                raise OSError("%s read: %s" % (HELPER, r[:200]))
            k = int(r.split()[1])
            if k == 0:
                break
            b = self.p.stdout.read(k)
            if len(b) != k:
                raise OSError("%s: short read" % HELPER)
            out += b
        return bytes(out)

    def close(self):
        try:
            self.call("quit"); self.p.stdin.close(); self.p.wait(timeout=10)
        except Exception:
            self.p.kill(); self.p.wait()


class PkgReader:
    """One file inside the package as a reader for buildid (read(off, n), size, close)."""

    def __init__(self, client, path, own=False):
        self.c, self.own = client, own
        self.fid, self.size = client.open(path)

    def read(self, off, n):
        b = self.c.read(self.fid, off, n)
        if len(b) != n:
            raise OSError("%s: %d of %d bytes at %d" % (HELPER, len(b), n, off))
        return b

    def close(self):
        if self.own:
            self.c.close()


def safe_rel(path):
    """A package entry name as a relative path inside the game folder, or None (the rule of ps5recomp tools/pkgref_stubs.py:
    no absolute path, no backslash, NUL or control character, no empty, '.' or '..' part)."""
    if not path or path.startswith("/") or "\\" in path or any(ord(c) < 0x20 or ord(c) == 0x7F for c in path):
        return None
    if any(x in ("", ".", "..") for x in path.split("/")):
        return None
    return path


def _inside(root, path):
    r = os.path.realpath(root)
    return os.path.realpath(path) == r or os.path.realpath(path).startswith(r + os.sep)


def make_game_folder(pkg, helper, app0, cache_dir, stubs_tool, log=print, client=None, run=subprocess.run):
    """Makes the game folder of a package (once; again when the package changed): every executable (.bin/.prx/.sprx whose
    first bytes are a SELF or an ELF, except sce_sys/about/right.sprx) is copied out exactly as it is in the package, then
    pkgref_stubs.py writes a stub for every other file and copies sce_sys. game.json beside app0 is written last.
    A folder nps5 made before (game.json or game.json.making beside it) for another package, or a make cut short, is
    emptied first: pkgref_stubs.py never replaces a real file, so the old package's sce_sys, executables and stubs of files
    the new package lacks would stay. Entry names outside the folder (pkgref_stubs.py's rule, symlinks) are never written."""
    if folder_ready(pkg, app0):
        return False
    if not (stubs_tool and os.path.isfile(stubs_tool)):
        raise OSError("ps5recomp tools/pkgref_stubs.py not found (%s): set NPS5_RECOMP_DIR" % stubs_tool)
    parent = os.path.dirname(app0)
    mark, making = os.path.join(parent, MARK), os.path.join(parent, MAKING)
    if os.path.islink(app0):
        raise OSError("game folder %s is a symlink: nps5 only makes a real folder there" % app0)
    if (os.path.exists(mark) or os.path.exists(making)) and os.path.isdir(app0):
        shutil.rmtree(app0)                                # nps5's own folder of another package (or cut short): made again from nothing
    os.makedirs(app0, exist_ok=True)
    with open(making, "w") as f:
        json.dump(_pkg_stamp(pkg), f, sort_keys=True)
    if os.path.exists(mark):
        os.remove(mark)
    c = client or PkgClient(helper, pkg, cache_dir)
    n, refused = 0, 0
    try:
        for fid, size, path in c.list():
            if not path.lower().endswith(EXE_SUFFIXES) or path in NEVER_COPY or size < 4:
                continue
            if safe_rel(path) is None:
                refused += 1; continue
            if c.read(fid, 0, 4) not in EXE_MAGICS:
                continue
            dest = os.path.join(app0, path); tmp = dest + ".part"
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not _inside(app0, os.path.dirname(dest)) or os.path.islink(dest) or os.path.islink(tmp):
                refused += 1; continue
            h = hashlib.sha256()
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644), "wb") as f:
                off = 0
                while off < size:
                    b = c.read(fid, off, min(4 << 20, size - off))
                    if not b:
                        raise OSError("%s: %s ended at %d of %d bytes" % (HELPER, path, off, size))
                    f.write(b); h.update(b); off += len(b)
            os.replace(tmp, dest); n += 1
    finally:
        if client is None:
            c.close()
    log("nps5: game folder %s: %d executables copied from the package as they are%s"
        % (app0, n, "; %d entry names refused (outside the folder)" % refused if refused else ""))
    cmd = [sys.executable or "python3", "-I", stubs_tool, helper, pkg, app0] + (["--cache-dir", cache_dir] if cache_dir else [])
    r = run(cmd)
    if getattr(r, "returncode", 1) != 0:
        raise OSError("pkgref_stubs.py failed (exit %s)" % getattr(r, "returncode", "?"))
    tmp = mark + ".part"
    with open(tmp, "w") as f:
        json.dump(_pkg_stamp(pkg), f, indent=1, sort_keys=True)
    os.replace(tmp, mark)
    os.remove(making)
    return True


def materialize_files(pkg, helper, app0, rels, cache_dir=None, log=print, client=None):
    """Copies the named package members into the game folder as real files (the runtime reads a real file before its stub:
    ps5recomp nps5_pkgref). Needed for files a reader outside the runtime opens straight from the host: Kyty resolves a
    pipeline list's shaders from its data files by path, and a stub there read as "3205 of 3207 shaders differ"
    (raybuild2 12-12, PPSA34056 from its package). A file already real with the member's size is kept; a name outside the
    folder or not in the package is skipped and reported. -> (copied, kept, problems)."""
    copied, kept, problems = 0, 0, []
    c = None
    try:
        for rel in rels:
            if safe_rel(rel) is None:
                problems.append("%s: not a name inside the game folder" % rel); continue
            dest = os.path.join(app0, rel); tmp = dest + ".part"
            if not _inside(app0, os.path.dirname(dest)) or os.path.islink(dest) or os.path.islink(tmp):
                problems.append("%s: refused (outside the folder or a link)" % rel); continue
            c = c or client or PkgClient(helper, pkg, cache_dir)
            try:
                fid, size = c.open(rel)
            except OSError as e:
                problems.append(str(e)); continue
            if os.path.isfile(dest) and os.path.getsize(dest) == size:
                kept += 1; continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644), "wb") as f:
                off = 0
                while off < size:
                    b = c.read(fid, off, min(4 << 20, size - off))
                    if not b:
                        raise OSError("%s: %s ended at %d of %d bytes" % (HELPER, rel, off, size))
                    f.write(b); off += len(b)
            os.replace(tmp, dest); copied += 1
    finally:
        if c is not None and client is None:
            c.close()
    if copied:
        log("nps5: game folder %s: %d data file(s) of the pipeline list copied from the package as real files" % (app0, copied))
    return copied, kept, problems


def stubs_tool(environ):
    root = environ.get("NPS5_RECOMP_DIR") or os.path.join(environ.get("NPS5_ROOT", ""), "ps5recomp")
    return os.path.join(root, "tools", "pkgref_stubs.py")
