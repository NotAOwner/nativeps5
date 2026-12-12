#!/usr/bin/env python3
"""kyplst: checks and repairs the compute stage input infos of a KYPLST1 pipeline list (games/<id>/pipelines.kyplst).

Why (v1.4.5, 2026-11-30): ShaderComputeInputInfo gained async_compute and dispatch_dimensions_indirect in what had been padding (shader.h in
the kyty fork; the struct kept its size). Lists hold the stored input info bytes, and entries recorded before those fields existed carry
whatever the padding held (0xc9, 0xeb, 0x2b ...). Kyty's list loader (NormalizeListSource) derives each source's static key again from
those bytes; ShaderSanitizeStoredInputInfo repairs async_compute only, so a garbage indirect byte made a key no dispatch ever asks for
(key word 6 = garbage << 2). The prepare then built that key and never the recorded one: in ASTRO's list 70 compute sources (49 program
keys, 76 permutations, the 8 "not published" software-RT permutations among them) were compiled live in game, and their Metal kernels were
"not in programs.bin". The fix is in the data: a padding byte that differs from the key the entry was recorded with (word 6: bit 1
async, bit 2 indirect; a junk 0x01 where the key says 0 counts too) is set from that key, so the loader derives exactly that key again. No Kyty change, so the codegen fingerprint is untouched.

Layout table (one row per stored compute input info size; an unknown size is left alone and reported):
    96 bytes: async_compute at 73, dispatch_dimensions_indirect at 74; static key word 6 = thread dims | async << 1 | indirect << 2.

Commands (python3 -I scripts/nps5lib/kyplst.py ...):
    check LIST                      counts; exit 1 when a compute entry's padding would not derive its recorded key
    fix LIST OUT                    write OUT with those bytes repaired (only the shaders section is re-encoded); exit 0
Reads and writes hashes, keys and input infos only (the list holds no game code). Needs the zstd tool (or Python 3.14).
Exit: 0 ok, 1 dirty (check), 2 usage / unreadable input."""
import os, struct, subprocess, sys, tempfile

MAGIC = b"KYPLST1\0"
SECTION_SHADERS = 3
COMPUTE_STAGE = 4                      # ShaderType::Compute
# stored compute input info size -> (async_compute offset, dispatch_dimensions_indirect offset)
COMPUTE_LAYOUTS = {96: (73, 74)}
KEY_WORD_FLAGS = 6                     # BuildStageStaticKey(ShaderComputeInputInfo): dispatch_thread_dimensions | async << 1 | indirect << 2


class FormatError(Exception):
    pass


# ---- XXH3-64 (seed 0, default secret): the section checksum of KYPLST1 ------------------------------------------------------
_M = (1 << 64) - 1
_P32 = (0x9E3779B1, 0x85EBCA77, 0xC2B2AE3D)
_P64 = (0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5)
_MX1, _MX2 = 0x165667919E3779F9, 0x9FB21C651E98DF25
_SECRET = bytes.fromhex(
    "b8fe6c3923a44bbe7c01812cf721ad1cded46de9839097db7240a4a4b7b3671f"
    "cb79e64eccc0e578825ad07dccff7221b8084674f743248ee03590e6813a264c"
    "3c2852bb91c300cb88d0658b1b532ea371644897a20df94e3819ef46a9deacd8"
    "a8fa763fe39c343ff9dcbbc7c70b4f1d8a51e04bcdb45931c89f7ec9d9787364"
    "eac5ac8334d3ebc3c581a0fffa1363eb170ddd51b7f0da49d316552629d4689e"
    "2b16be587d47a1fc8ff8b8d17ad031ce45cb3a8f95160428afd7fbcabb4b407e")


def _r64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def _r32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def _fold(a, b):
    p = a * b
    return (p ^ (p >> 64)) & _M


def _avalanche(h):
    h ^= h >> 37
    h = (h * _MX1) & _M
    return h ^ (h >> 32)


def _av64(h):
    h ^= h >> 33
    h = (h * _P64[1]) & _M
    h ^= h >> 29
    h = (h * _P64[2]) & _M
    return h ^ (h >> 32)


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & _M


def _mix16(b, o, so):
    return _fold(_r64(b, o) ^ _r64(_SECRET, so), _r64(b, o + 8) ^ _r64(_SECRET, so + 8))


def xxh3_64(b):
    """XXH3_64bits(b) (xxhash 0.8, seed 0)."""
    n, S = len(b), _SECRET
    if n == 0:
        return _av64(_r64(S, 56) ^ _r64(S, 64))
    if n <= 3:
        c = (b[0] << 16) | (b[n >> 1] << 24) | b[n - 1] | (n << 8)
        return _av64(c ^ (_r32(S, 0) ^ _r32(S, 4)))
    if n <= 8:
        h = ((_r32(b, n - 4) + (_r32(b, 0) << 32)) & _M) ^ (_r64(S, 8) ^ _r64(S, 16))
        h ^= _rotl(h, 49) ^ _rotl(h, 24)
        h = (h * _MX2) & _M
        h ^= (h >> 35) + n
        h = (h * _MX2) & _M
        return h ^ (h >> 28)
    if n <= 16:
        lo = _r64(b, 0) ^ (_r64(S, 24) ^ _r64(S, 32))
        hi = _r64(b, n - 8) ^ (_r64(S, 40) ^ _r64(S, 48))
        swapped = int.from_bytes(lo.to_bytes(8, "little"), "big")
        return _avalanche((n + swapped + hi + _fold(lo, hi)) & _M)
    if n <= 128:
        acc = n * _P64[0]
        if n > 32:
            if n > 64:
                if n > 96:
                    acc += _mix16(b, 48, 96) + _mix16(b, n - 64, 112)
                acc += _mix16(b, 32, 64) + _mix16(b, n - 48, 80)
            acc += _mix16(b, 16, 32) + _mix16(b, n - 32, 48)
        acc += _mix16(b, 0, 0) + _mix16(b, n - 16, 16)
        return _avalanche(acc & _M)
    if n <= 240:
        acc = n * _P64[0]
        for i in range(8):
            acc += _mix16(b, 16 * i, 16 * i)
        acc = _avalanche(acc & _M)
        for i in range(8, n // 16):
            acc += _mix16(b, 16 * i, 16 * (i - 8) + 3)
        acc += _mix16(b, n - 16, 136 - 17)
        return _avalanche(acc & _M)
    acc = [_P32[2], _P64[0], _P64[1], _P64[2], _P64[3], _P32[1], _P64[4], _P32[0]]
    keys = [struct.unpack_from("<8Q", S, 8 * i) for i in range(17)]

    def stripe(o, key):
        d = struct.unpack_from("<8Q", b, o)
        for i in range(8):
            v = d[i]
            k = v ^ key[i]
            acc[i ^ 1] = (acc[i ^ 1] + v) & _M
            acc[i] = (acc[i] + (k & 0xFFFFFFFF) * (k >> 32)) & _M

    scramble = struct.unpack_from("<8Q", S, 192 - 64)
    stripes = (192 - 64) // 8
    block = 64 * stripes
    blocks = (n - 1) // block
    for blk in range(blocks):
        for s in range(stripes):
            stripe(blk * block + 64 * s, keys[s])
        for i in range(8):
            a = acc[i]
            a ^= a >> 47
            a ^= scramble[i]
            acc[i] = (a * _P32[0]) & _M
    for s in range(((n - 1) - block * blocks) // 64):
        stripe(blocks * block + 64 * s, keys[s])
    stripe(n - 64, struct.unpack_from("<8Q", S, 192 - 64 - 7))
    res = n * _P64[0]
    for i in range(4):
        res += _fold(acc[2 * i] ^ _r64(S, 11 + 16 * i), acc[2 * i + 1] ^ _r64(S, 19 + 16 * i))
    return _avalanche(res & _M)


# ---- zstd -------------------------------------------------------------------------------------------------------------------
def _unzstd(data):
    try:
        from compression import zstd           # Python 3.14+
        return zstd.decompress(data)
    except ImportError:
        pass
    r = subprocess.run(("zstd", "-d", "-c", "-q"), input=data, capture_output=True)
    if r.returncode != 0:
        raise FormatError("zstd could not decompress a section")
    return r.stdout


def _zstd(raw):
    """One zstd frame with the content size in its header (as ZSTD_compress writes it)."""
    try:
        from compression import zstd
        return zstd.compress(raw, level=19)
    except ImportError:
        pass
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(raw)
        name = f.name
    try:
        r = subprocess.run(("zstd", "-19", "-q", "-c", "--no-check", name), capture_output=True)
    finally:
        os.unlink(name)
    if r.returncode != 0:
        raise FormatError("zstd could not compress a section")
    return r.stdout


# ---- file -------------------------------------------------------------------------------------------------------------------
def read_sections(data):
    """-> (version, [dict(id, flags, stored, raw, hash)]) with every section decompressed and its checksum verified."""
    if len(data) < 16 or data[:8] != MAGIC:
        raise FormatError("not a KYPLST1 list")
    version, count = struct.unpack_from("<II", data, 8)
    pos, out = 16, []
    for _ in range(count):
        if pos + 32 > len(data):
            raise FormatError("truncated section header")
        sid, flags, stored, raw_size, h = struct.unpack_from("<IIQQQ", data, pos)
        pos += 32
        if pos + stored > len(data):
            raise FormatError("section %d beyond the file" % sid)
        comp = data[pos:pos + stored]
        pos += stored
        raw = _unzstd(comp) if flags & 1 else comp
        if len(raw) != raw_size:
            raise FormatError("section %d: size differs from its header" % sid)
        if xxh3_64(raw) != h:
            raise FormatError("section %d: checksum mismatch" % sid)
        out.append(dict(id=sid, flags=flags, stored=comp, raw=raw, hash=h))
    return version, out


FILES_SECTION = 6   # pipelineList.h SectionId::Files: the game data files shaders are read from (CodeFile 1..n)


def data_files(data):
    """-> [relative path] of the list's data files (section 6: u32 count, then u32 length + UTF-8 path each; [] without it)."""
    _v, secs = read_sections(data)
    raw = next((s["raw"] for s in secs if s["id"] == FILES_SECTION), b"")
    if not raw:
        return []
    if len(raw) < 4:
        raise FormatError("files section: truncated")
    n, pos, out = struct.unpack_from("<I", raw, 0)[0], 4, []
    for _ in range(n):
        if pos + 4 > len(raw):
            raise FormatError("files section: truncated")
        k = struct.unpack_from("<I", raw, pos)[0]; pos += 4
        if pos + k > len(raw):
            raise FormatError("files section: a path runs past the end")
        out.append(raw[pos:pos + k].decode("utf-8")); pos += k
    if pos != len(raw):
        raise FormatError("files section: %d trailing bytes" % (len(raw) - pos))
    return out


def write_sections(version, sections, changed=()):
    """Sections whose id is in `changed` are compressed and hashed again; the others keep their stored bytes."""
    out = bytearray(MAGIC + struct.pack("<II", version, len(sections)))
    for s in sections:
        if s["id"] in changed:
            stored = _zstd(s["raw"]) if s["flags"] & 1 else s["raw"]
            h = xxh3_64(s["raw"])
        else:
            stored, h = s["stored"], s["hash"]
        out += struct.pack("<IIQQQ", s["id"], s["flags"], len(stored), len(s["raw"]), h) + stored
    return bytes(out)


def compute_infos(raw):
    """Walks the shaders section (pipelineList.cpp EncodeShaders) -> [(index, stage, hash, static key words, input info offset, size)]."""
    p, out = 0, []

    def get(f):
        nonlocal p
        v = struct.unpack_from("<" + f, raw, p)
        p += struct.calcsize("<" + f)
        return v

    try:
        (count,) = get("I")
        for i in range(count):
            get("IQIQQQQIQQQ")
            stage, _kind, h, _ud, _wave, _udb, _plain = get("IBQIIIB")
            (ns,) = get("I")
            words = get("%dI" % ns) if ns else ()
            (ni,) = get("I")
            out.append((i, stage, h, tuple(words), p, ni))
            p += ni
    except struct.error as e:
        raise FormatError("shaders section: %s" % e)
    if p != len(raw):
        raise FormatError("shaders section: %d trailing bytes" % (len(raw) - p))
    return out


def scan(raw, repair=False):
    """Checks (and with repair=True fixes in a copy) every compute entry's padding bytes. -> (raw', stats).
    stats: compute, clean, repaired (dirty before), artefact (recorded key word 6 > 7: a key no build derives from clean bytes; left
    as is), unknown_layout (input info size not in COMPUTE_LAYOUTS)."""
    buf = bytearray(raw)
    st = dict(compute=0, clean=0, repaired=0, artefact=0, unknown_layout=0)
    for _i, stage, _h, words, off, size in compute_infos(raw):
        if stage != COMPUTE_STAGE:
            continue
        st["compute"] += 1
        if size not in COMPUTE_LAYOUTS or len(words) <= KEY_WORD_FLAGS:
            st["unknown_layout"] += 1
            continue
        flags = words[KEY_WORD_FLAGS]
        if flags > 7:
            st["artefact"] += 1
            continue
        a, d = COMPUTE_LAYOUTS[size]
        want = {a: (flags >> 1) & 1, d: (flags >> 2) & 1}
        # A byte is dirty whenever it differs from the recorded bit, not only when it is outside 0/1: a junk 0x01 where the key says 0
        # derives bit 1 / bit 2 just as 0xc9 does (Kyty reads async as byte == 1 and the indirect byte as is).
        dirty = any(buf[off + o] != v for o, v in want.items())
        if not dirty:
            st["clean"] += 1
            continue
        st["repaired"] += 1
        if repair:
            for o, v in want.items():
                buf[off + o] = v
    return bytes(buf), st


def check(path):
    with open(path, "rb") as f:
        _v, secs = read_sections(f.read())
    shaders = next((s for s in secs if s["id"] == SECTION_SHADERS), None)
    if shaders is None:
        raise FormatError("no shaders section")
    return scan(shaders["raw"])[1]


def fix(path, out_path):
    with open(path, "rb") as f:
        version, secs = read_sections(f.read())
    shaders = next((s for s in secs if s["id"] == SECTION_SHADERS), None)
    if shaders is None:
        raise FormatError("no shaders section")
    raw, st = scan(shaders["raw"], repair=True)
    if st["repaired"]:
        shaders["raw"] = raw
        data = write_sections(version, secs, changed={SECTION_SHADERS})
        read_sections(data)                          # the written file must read back with valid checksums
    else:
        data = write_sections(version, secs)
    with open(out_path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(out_path + ".tmp", out_path)
    return st


def _line(st):
    return "compute %(compute)d: clean %(clean)d, padding to repair %(repaired)d, artefact keys %(artefact)d, unknown layout %(unknown_layout)d" % st


def main(argv):
    try:
        if len(argv) == 2 and argv[0] == "check":
            st = check(argv[1])
            print("kyplst: %s" % _line(st))
            return 1 if st["repaired"] else 0
        if len(argv) == 3 and argv[0] == "fix":
            st = fix(argv[1], argv[2])
            print("kyplst: repaired %d compute input infos -> %s (%s)" % (st["repaired"], argv[2], _line(st)))
            return 0
    except (OSError, FormatError) as e:
        print("kyplst: %s" % e, file=sys.stderr)
        return 2
    print(__doc__.split("Commands")[1].split("Reads")[0].strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
