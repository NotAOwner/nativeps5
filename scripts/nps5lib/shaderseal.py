"""shaderseal: provenance of a title's generated custom-shader files (games/<id>/shader-manifest.tsv) and the one hand-edited shader
policy file (games/<id>/shader-policy.tsv).

A title's custom Metal shader rows (metal-shaders.tsv, metal-gfx-pairs.tsv and their sidecars) are EMITTED by the local shader pipeline
from its store; nobody edits them by hand. The emitter writes shader-manifest.tsv next to them: the sha256 and row count of every
generated file, the sha256 of the policy file, the corpus / results digests and counts of the run, and a seal over all of it.
`check()` refuses a tree whose generated files, policy or counts no longer match the manifest, and a manifest whose seal does not match
its own lines. Hashes, counts and short words only: no shader code, no paths, safe for the public repository.

The seal is not cryptographic (anyone can recompute a sha256); it stops accidents and partial edits. The real guard is the local
re-emit (`shpipe emit --check`), which compares every file byte for byte with what the store produces."""
import hashlib
import re

FORMAT = ("nps5-shader-manifest", "1")
POLICY_FORMAT = ("nps5-shader-policy", "1")
MANIFEST_NAME = "shader-manifest.tsv"
POLICY_NAME = "shader-policy.tsv"
GENERATED = ("metal-shaders.tsv", "metal-gfx-pairs.tsv", "metal-shaders.tsv.verified", "metal-gfx-pairs.tsv.verified", "metal-guests.tsv",
             "metal-digests.tsv", "metal-expected.tsv", "keyguard-account.tsv", "fast-math-deny.txt")
ROW_FILES = ("metal-shaders.tsv", "metal-gfx-pairs.tsv")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
WORD = r"[A-Za-z0-9_.:@+=*#-]{1,80}"
LINE_RE = re.compile(r"^(?:format|title|run|tool|toolchain|corpus|results|policy|file|count|seal|note)(?:\t%s)+$" % WORD)
POLICY_KEYS = {"format": 2, "min_tier": 2, "near_exact": 3, "block": 2, "star_rule": 1, "floor_lower": 3, "pending_max": 1, "classes": 1,
               "ship": 1}
STAGES = ("cs", "gfx")
TIERS = ("S", "SR", "R")


class SealError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def row_count(data):
    """key rows of a metal list: lines that are not empty, comments or header lines (format / title / emitter)"""
    n = 0
    for ln in data.decode(errors="replace").splitlines():
        if ln.strip() and not ln.startswith("#") and ln.split("\t", 1)[0] not in ("format", "title", "emitter"):
            n += 1
    return n


def seal_of(lines):
    return sha256(("\n".join(lines) + "\n").encode())


def build(title, ver, run, tool, toolchain, corpus, results, policy_data, files, counts, notes=()):
    """-> manifest text. toolchain / corpus / results: ordered (key, value) pairs; files {name: bytes} (generated files only);
    counts [(stage, cls, {state: n})]; policy_data: bytes of shader-policy.tsv (b'' = none)."""
    lines = ["format\t%s\t%s" % FORMAT, "title\t%s\t%s" % (title, ver), "run\t%s" % run, "tool\t%s" % tool]
    lines.append("toolchain\t" + "\t".join("%s=%s" % kv for kv in toolchain))
    lines.append("corpus\t" + "\t".join("%s=%s" % kv for kv in corpus))
    lines.append("results\t" + "\t".join("%s=%s" % kv for kv in results))
    lines.append("policy\t%s" % (sha256(policy_data) if policy_data else "-"))
    for name in sorted(files):
        if name not in GENERATED:
            raise SealError("%s is not a generated shader file" % name)
        d = files[name]
        lines.append("file\t%s\t%s\trows=%d" % (name, sha256(d), row_count(d) if name in ROW_FILES else 0))
    for stage, cls, st in sorted(counts, key=lambda x: (x[0], x[1])):
        lines.append("count\t%s\t%s\t" % (stage, cls) + "\t".join("%s=%d" % (k, st[k]) for k in sorted(st)))
    for nt in notes:
        lines.append("note\t%s" % nt)
    for ln in lines:
        if not LINE_RE.match(ln):
            raise SealError("manifest line is not hashes / counts / short words: %r" % ln[:120])
    lines.append("seal\t%s" % seal_of(lines))
    return "\n".join(lines) + "\n"


def parse(text):
    """-> dict(lines, files {name: (sha, rows)}, policy, seal, title, counts). Raises SealError on a malformed manifest."""
    lines = text.splitlines()
    if not lines or lines[0] != "format\t%s\t%s" % FORMAT:
        raise SealError("missing or unknown format line (want %s %s)" % FORMAT)
    out = dict(lines=lines, files={}, policy=None, seal=None, title=None, counts=[])
    for n, ln in enumerate(lines, 1):
        if not LINE_RE.match(ln):
            raise SealError("line %d is not a manifest line (hashes, counts and short words only)" % n)
        f = ln.split("\t")
        if f[0] == "file":
            if len(f) != 4 or f[1] not in GENERATED or not HEX64.match(f[2]) or not re.match(r"^rows=\d+$", f[3]):
                raise SealError("line %d: file <generated name> <sha256> rows=<n>" % n)
            if f[1] in out["files"]:
                raise SealError("line %d: %s listed twice" % (n, f[1]))
            out["files"][f[1]] = (f[2], int(f[3][5:]))
        elif f[0] == "policy":
            if len(f) != 2 or not (f[1] == "-" or HEX64.match(f[1])):
                raise SealError("line %d: policy <sha256|->" % n)
            out["policy"] = f[1]
        elif f[0] == "seal":
            if n != len(lines) or len(f) != 2 or not HEX64.match(f[1]):
                raise SealError("the seal is the last line: seal <sha256>")
            out["seal"] = f[1]
        elif f[0] == "title":
            out["title"] = tuple(f[1:])
        elif f[0] == "count":
            out["counts"].append(tuple(f[1:]))
    if out["seal"] is None:
        raise SealError("no seal line")
    return out


def check(text, read):
    """manifest text + read(name) -> bytes or None (a sibling file of the title dir) -> list of reasons (empty = consistent).
    Generated files present in the dir but missing from the manifest are refused too (a hand-added list)."""
    try:
        m = parse(text)
    except SealError as e:
        return [str(e)]
    bad = []
    if seal_of(m["lines"][:-1]) != m["seal"]:
        bad.append("seal does not match the manifest lines (the manifest was edited by hand)")
    for name in GENERATED:
        d = read(name)
        if name in m["files"]:
            sha, rows = m["files"][name]
            if d is None:
                bad.append("%s is in the manifest but missing" % name)
            elif sha256(d) != sha:
                bad.append("%s does not match its manifest sha256 (edited by hand? re-emit with the shader pipeline)" % name)
            elif name in ROW_FILES and row_count(d) != rows:
                bad.append("%s has %d rows, the manifest says %d" % (name, row_count(d), rows))
        elif d is not None and name in ROW_FILES:
            bad.append("%s exists but is not in the manifest (not emitted by the shader pipeline)" % name)
    p = read(POLICY_NAME)
    want = sha256(p) if p else "-"
    if m["policy"] != want:
        bad.append("%s does not match the manifest policy sha256" % POLICY_NAME)
    if p:
        bad += ["%s: %s" % (POLICY_NAME, w) for w in check_policy(p)]
    return bad


def parse_policy(data):
    """shader-policy.tsv -> dict(min_tier {stage: tier}, near_exact [(guest, rule, why)], block [(guest, why)], star_rule, floor_lower
    [(cls, route, why)], pending_max, classes [..], ship bool). Raises SealError on a malformed line. Hashes and short words only."""
    out = dict(min_tier={"cs": "S", "gfx": "SR"}, near_exact=[], block=[], star_rule="g16+g17", floor_lower=[], pending_max=0, classes=[],
               ship=False)
    lines = data.decode(errors="replace").splitlines()
    fmt = [ln for ln in lines if ln.startswith("format\t")]
    if fmt != ["format\t%s\t%s" % POLICY_FORMAT]:
        raise SealError("missing or unknown format line (want %s %s)" % POLICY_FORMAT)
    for n, ln in enumerate(lines, 1):
        if not ln.strip() or ln.startswith("#") or ln.startswith("format\t"):
            continue
        if re.search(r"[{};]|/Users/|~/", ln) or len(ln) > 300:
            raise SealError("line %d: hashes and short words only" % n)
        f = ln.split("\t")
        k = f[0]
        if k not in POLICY_KEYS or len(f) - 1 < POLICY_KEYS[k]:
            raise SealError("line %d: unknown key or too few fields (%s)" % (n, k))
        if k == "min_tier":
            if f[1] not in STAGES or f[2] not in TIERS:
                raise SealError("line %d: min_tier <cs|gfx> <S|SR|R>" % n)
            out["min_tier"][f[1]] = f[2]
        elif k == "near_exact":
            if not re.match(r"^[0-9a-f]{16}$", f[1]):
                raise SealError("line %d: near_exact <guest hash> <rule> <why>" % n)
            out["near_exact"].append((f[1], f[2], "\t".join(f[3:])))
        elif k == "block":
            if not re.match(r"^[0-9a-f]{16}$", f[1]):
                raise SealError("line %d: block <guest hash> <why>" % n)
            out["block"].append((f[1], "\t".join(f[2:])))
        elif k == "star_rule":
            out["star_rule"] = f[1]
        elif k == "floor_lower":
            out["floor_lower"].append((f[1], f[2], "\t".join(f[3:])))
        elif k == "pending_max":
            if not f[1].isdigit():
                raise SealError("line %d: pending_max <n>" % n)
            out["pending_max"] = int(f[1])
        elif k == "classes":
            out["classes"] = [x for x in f[1].split(",") if x]
            if not all(re.match(r"^g\d{2}$", x) for x in out["classes"]):
                raise SealError("line %d: classes g16,g17,..." % n)
        elif k == "ship":
            if f[1] not in ("on", "off"):
                raise SealError("line %d: ship on|off" % n)
            out["ship"] = f[1] == "on"
    return out


def check_policy(data):
    try:
        parse_policy(data)
    except SealError as e:
        return [str(e)]
    return []
