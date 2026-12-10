"""Add-ons (downloadable content) for `nps5 build`: the add-on packages a player keeps beside the game become the title's
entitlements.

Where: `<the folder that holds the game>/DLC/` by default (the folder of the .pkg file, or the game folder itself), or the folder
`nps5 build <game> --dlc <folder>` / the environment word NPS5_DLC_DIR names; `--no-dlc` (or NPS5_DLC_DIR=off) builds without
add-ons. No such folder = a build as before.

What is read: only the plain (unencrypted) package header of each file and its plain metadata entry: param.json for a PS5 package
(FIH container with its CNT header), param.sfo for a PS4 one (CNT). Nothing is decrypted, extracted or copied, and the packages are
only read. An add-on counts when its content id names the same title as the game (characters 7-15, PPSA12345 / CUSA12345); its
entitlement label is the last 16 characters of the content id.

What is written: the manifest `nps5addcont/1` (ids only: label, content id, package type, download status; no paths, no names, no
keys), handed to ps5recomp's `nps5 build` as NPS5_ADDCONT_FILE. It bundles it as Contents/Resources/addcont.tsv and the runtime answers
the title's entitlement queries from it (sceNpEntitlementAccessGetAddcontEntitlementInfo(List), sceAppContentGetAddcontInfo(List)):
each add-on is reported entitled as an additional license whose package is installed (package type PSAL 3, download status
INSTALLED 4). An add-on's own data (an encrypted image in these packages) is not used: a title that mounts add-on data gets NOT_FOUND.
"""
import json, os, re, shutil, struct, tempfile

FORMAT = "nps5addcont/1"
FIH, CNT = b"\x7fFIH", b"\x7fCNT"
CONTENT_ID_RE = re.compile(r"^[A-Z]{2}[0-9]{4}-([A-Z]{4}[0-9]{5})_[0-9]{2}-([A-Z0-9_]{16})$")
PSAL, INSTALLED = 3, 4
ENTRY_PARAM_SFO, ENTRY_PARAM_JSON = 0x1000, 0x2000
MAX_ENTRIES, MAX_META = 4096, 1 << 20
DEFAULT_SUBDIR = "DLC"


class NotAddon(ValueError):
    """A file in the add-on folder that is not an add-on package of ours to list (the reason is the message)."""


def _be32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _read(f, off, n):
    f.seek(off)
    b = f.read(n)
    if len(b) != n:
        raise NotAddon("cut short at %#x" % off)
    return b


def _sfo(b):
    """param.sfo bytes -> {key: str|int} (the PS4 system file object)."""
    if b[:4] != b"\0PSF":
        raise NotAddon("param.sfo has no PSF magic")
    _, _, kt, dt, n = struct.unpack_from("<IIIII", b, 0)
    out = {}
    for i in range(min(n, 256)):
        ko, fmt, ln, _, do = struct.unpack_from("<HHIII", b, 20 + 16 * i)
        k = b[kt + ko:b.index(b"\0", kt + ko)].decode("ascii", "replace")
        v = b[dt + do:dt + do + ln]
        out[k] = struct.unpack("<I", v[:4])[0] if fmt == 0x0404 else v.rstrip(b"\0").decode("utf-8", "replace")
    return out


def _cnt_meta(f, cnt_off, size):
    """The CNT header at cnt_off: (content id, {entry id: plain entry bytes}) for the param entries."""
    h = _read(f, cnt_off, 0x100)
    if h[:4] != CNT:
        raise NotAddon("no CNT header at %#x" % cnt_off)
    cid = h[0x40:0x64].split(b"\0")[0].decode("ascii", "replace")
    n, table = _be32(h, 0x10), _be32(h, 0x18)
    if n > MAX_ENTRIES or cnt_off + table + 32 * n > size:
        raise NotAddon("entry table out of range")
    t = _read(f, cnt_off + table, 32 * n)
    meta = {}
    for i in range(n):
        eid, _, flags1, _, eoff, esize = struct.unpack_from(">IIIIII", t, 32 * i)
        if eid not in (ENTRY_PARAM_SFO, ENTRY_PARAM_JSON):
            continue
        if flags1 & 0x80000000:
            continue                                 # encrypted entry: not read
        if esize > MAX_META or cnt_off + eoff + esize > size:
            raise NotAddon("param entry out of range")
        meta[eid] = _read(f, cnt_off + eoff, esize)
    return cid, meta


def package_info(path):
    """One add-on package -> dict(content_id, title_id, label). Raises NotAddon (with the reason) for anything else."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = _read(f, 0, 0x100)
        if head[:4] == FIH:                          # PS5: the CNT header sits at the offset the FIH header names
            cnt_off = struct.unpack_from("<Q", head, 0x58)[0]
            if not 0 < cnt_off < size:
                raise NotAddon("no CNT header offset")
        elif head[:4] == CNT:                        # PS4
            cnt_off = 0
        else:
            raise NotAddon("not a package")
        cid, meta = _cnt_meta(f, cnt_off, size)
    if ENTRY_PARAM_JSON in meta:
        try:
            pj = json.loads(meta[ENTRY_PARAM_JSON].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise NotAddon("param.json does not parse")
        if not isinstance(pj, dict) or "applicationCategoryType" in pj:
            raise NotAddon("an application, not an add-on")
        cid = pj.get("contentId") or cid
    elif ENTRY_PARAM_SFO in meta:
        sfo = _sfo(meta[ENTRY_PARAM_SFO])
        if not str(sfo.get("CATEGORY", "")).lower().startswith("ac"):
            raise NotAddon("category %r is not additional content" % sfo.get("CATEGORY"))
        cid = sfo.get("CONTENT_ID") or cid
    else:
        raise NotAddon("no plain param.json / param.sfo")
    m = CONTENT_ID_RE.match(cid or "")
    if not m:
        raise NotAddon("content id %r is not of the form XX0000-ABCD12345_00-LABEL16CHARACTERS" % cid)
    return dict(content_id=cid, title_id=m.group(1), label=m.group(2))


def game_title_id(src):
    """The game's title id: from a package's content id, or a game folder's sce_sys/param.json (PS5) / param.sfo (PS4). None if unknown."""
    try:
        if os.path.isfile(src):
            with open(src, "rb") as f:
                head = f.read(0x100)
                size = os.path.getsize(src)
                off = struct.unpack_from("<Q", head, 0x58)[0] if head[:4] == FIH else 0
                if head[:4] not in (FIH, CNT) or not 0 <= off < size:
                    return None
                cid = _read(f, off, 0x100)[0x40:0x64].split(b"\0")[0].decode("ascii", "replace")
            m = CONTENT_ID_RE.match(cid)
            return m.group(1) if m else None
        pj = os.path.join(src, "sce_sys", "param.json")
        if os.path.isfile(pj):
            with open(pj, "rb") as f:
                tid = json.loads(f.read(MAX_META).decode("utf-8")).get("titleId")
            return tid if isinstance(tid, str) and re.fullmatch(r"[A-Z]{4}[0-9]{5}", tid) else None
        ps = os.path.join(src, "sce_sys", "param.sfo")
        if os.path.isfile(ps):
            with open(ps, "rb") as f:
                tid = _sfo(f.read(MAX_META)).get("TITLE_ID")
            return tid if isinstance(tid, str) and re.fullmatch(r"[A-Z]{4}[0-9]{5}", tid) else None
    except (OSError, ValueError, struct.error, NotAddon):
        return None
    return None


def default_dir(src):
    """<the folder that holds the game>/DLC: beside a package file, inside a game folder."""
    base = os.path.dirname(os.path.abspath(src)) if os.path.isfile(src) else os.path.abspath(src)
    return os.path.join(base, DEFAULT_SUBDIR)


def discover(dlc_dir, title_id=None):
    """The add-on packages in dlc_dir (not its subfolders) -> (entries sorted by label, notes). An entry: dict(label, content_id,
    package_type, download_status, file). Notes name the files that were left out and why."""
    entries, notes, seen = [], [], {}
    try:
        names = sorted(os.listdir(dlc_dir))
    except OSError as e:
        return [], ["cannot list %s: %s" % (dlc_dir, e.strerror or e)]
    for name in names:
        p = os.path.join(dlc_dir, name)
        if name.startswith(".") or not os.path.isfile(p):
            continue                                 # dot files (macOS ._ AppleDouble twins), folders
        try:
            with open(p, "rb") as f:
                if f.read(4) not in (FIH, CNT):
                    continue                         # not a package: nothing to say
            info = package_info(p)
        except NotAddon as e:
            notes.append("%s: left out (%s)" % (name, e)); continue
        except (OSError, struct.error, ValueError) as e:   # ValueError: a damaged param.sfo (unterminated key) must not abort the build
            notes.append("%s: left out (unreadable: %s)" % (name, e)); continue
        if title_id and info["title_id"] != title_id:
            notes.append("%s: left out (an add-on of %s, the game is %s)" % (name, info["title_id"], title_id)); continue
        if info["label"] in seen:
            notes.append("%s: left out (the add-on %s is already listed from %s)" % (name, info["label"], seen[info["label"]])); continue
        seen[info["label"]] = name
        entries.append(dict(label=info["label"], content_id=info["content_id"], package_type=PSAL, download_status=INSTALLED, file=name))
    entries.sort(key=lambda e: e["label"])
    return entries, notes


def manifest_text(entries):
    """The nps5addcont/1 manifest of the entries (ids only)."""
    lines = ["# " + FORMAT, "# label\tcontent_id\tpackage_type\tdownload_status"]
    lines += ["%s\t%s\t%d\t%d" % (e["label"], e["content_id"] or "-", e["package_type"], e["download_status"]) for e in entries]
    return "\n".join(lines) + "\n"


def split_args(argv):
    """`nps5 build` arguments -> (argv without the add-on options, dlc option): None (default folder), "off" (--no-dlc) or a folder.
    Raises ValueError for --dlc without a folder."""
    out, opt, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--no-dlc", "-no-dlc"):
            opt = "off"
        elif a in ("--dlc", "-dlc"):
            if i + 1 >= len(argv) or not argv[i + 1]:
                raise ValueError("--dlc needs the folder of the add-on packages")
            opt = argv[i + 1]; i += 1
        elif a.startswith(("--dlc=", "-dlc=")):
            opt = a.split("=", 1)[1]
            if not opt:
                raise ValueError("--dlc needs the folder of the add-on packages")
        else:
            out.append(a)
        i += 1
    return out, opt


def build_step(src, opt, environ, log=print):
    """For `nps5 build <src>`: finds the add-ons, writes the manifest to a temporary file and returns its path (the caller sets
    NPS5_ADDCONT_FILE and removes the file after the build), or None (no add-ons). An explicit folder that does not exist raises
    ValueError; the default folder may be missing."""
    if opt is None:
        opt = environ.get("NPS5_DLC_DIR") or None
    if opt in ("off", "0", "none"):
        log("nps5 build: add-ons off (--no-dlc / NPS5_DLC_DIR=off)")
        return None
    explicit = opt is not None
    d = os.path.abspath(os.path.expanduser(opt)) if explicit else default_dir(src)
    if not os.path.isdir(d):
        if explicit:
            raise ValueError("the add-on folder %s does not exist" % d)
        return None
    tid = game_title_id(src)
    entries, notes = discover(d, tid)
    for n in notes:
        log("nps5 build: add-ons: " + n)
    if not entries:
        log("nps5 build: add-ons: none usable in %s" % d)
        return None
    log("nps5 build: add-ons: %d entitled from %s%s: %s" % (len(entries), d, "" if tid else " (game title id unknown: not checked)",
                                                         " ".join("%s (%s)" % (e["label"], e["content_id"]) for e in entries)))
    fd, path = tempfile.mkstemp(prefix="nps5-addcont-", suffix=".tsv")
    with os.fdopen(fd, "w") as f:
        f.write(manifest_text(entries))
    return path


# ---- the manifest beside the build, for runs that do not start the .app's own binary --------------------------------------------
# The runtime finds the manifest at <executable>/../Resources/addcont.tsv, or at NPS5_ADDCONT_MANIFEST (a file, or "off"). `nps5 run <id>`
# without --bin starts the build directory's native binary, which is not inside the .app: so `nps5 build` keeps a copy of the manifest
# at <scratch>/build/<id>/addcont.tsv and `nps5 run` passes it as NPS5_ADDCONT_MANIFEST (never over a value the caller set).
MANIFEST_NAME = "addcont.tsv"


def build_copy_path(scratch, title_id, root=None):
    return os.path.join(root or os.path.join(scratch, "build", title_id), MANIFEST_NAME)


def keep_build_copy(manifest, src, environ, log=print):
    """After a successful `nps5 build <src>`: copy the manifest (a temp file path, or None = no add-ons this build) to the title's
    build directory; with None a copy of an earlier build is removed (the build without add-ons must not keep entitling them)."""
    scratch, tid = environ.get("NPS5_SCRATCH"), game_title_id(src)
    if not scratch or not tid:
        return None
    dest = build_copy_path(scratch, tid)
    try:
        if manifest:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(manifest, dest + ".tmp"); os.replace(dest + ".tmp", dest)
            return dest
        if os.path.isfile(dest):
            os.remove(dest)
    except OSError as e:
        log("nps5 build: add-on manifest copy for `nps5 run` not kept: %s" % (e.strerror or e))
    return None


def run_manifest(title_id, scratch, bin_path, env_value, no_dlc=False, root=None):
    """For `nps5 run`: -> (value or None, note or None). value is what NPS5_ADDCONT_MANIFEST should be set to, None = leave the
    environment alone. env_value = the variable as the caller/titles/profile already set it (any value wins; --no-dlc turns it off)."""
    if no_dlc:
        return "off", "add-ons off (--no-dlc)"
    if env_value:
        return None, None
    if bin_path:       # the .app's own binary finds its manifest itself
        res = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(bin_path))), "Resources", MANIFEST_NAME)
        if os.path.basename(os.path.dirname(os.path.abspath(bin_path))) == "MacOS" and os.path.isfile(res):
            return None, None
    cand = build_copy_path(scratch or "", title_id, root)
    if scratch or root:
        if os.path.isfile(cand):
            return cand, "add-ons: manifest of the build %s" % cand
    return None, None
