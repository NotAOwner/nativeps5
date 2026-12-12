#!/usr/bin/env python3
"""Tests for scripts/nps5lib/buildid.py (one build ID for every form of an eboot) and its use by `nps5 run`
(run.canonical_build / verify_binary) and games/game.py (canon= on build rows). Synthetic data only: the executables
below are made here (a tiny ELF, wrapped as a SELF and as a fake-signed SELF with different signature bytes)."""
import hashlib, importlib.util, os, struct, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts", "nps5lib"))
import buildid as B  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


RUN = _load("nps5_run_t", os.path.join(REPO, "scripts", "nps5lib", "run.py"))
GAME = _load("nps5_game_t", os.path.join(REPO, "games", "game.py"))
PT_LOAD, PT_GNU_RELRO, PT_NOTE, PT_SCE_VERSION = 1, 0x6474e552, 4, 0x6fffff01


# ---------------------------------------------------------------- synthetic executables
def elf(seed=1, shnum=7):
    """A 64-bit x86-64 ELF: 2 PT_LOAD (text, data), a GNU_RELRO inside data, a NOTE outside every load (the SCE version
    blob, which no SELF entry carries) and section-header fields that unwrappers drop."""
    text = bytes((i * 7 + seed) & 0xFF for i in range(0x3000))
    data = bytes((i * 13 + seed * 3) & 0xFF for i in range(0x1800))
    note = b"VERSION-BLOB-%d" % seed
    phoff, phnum = 0x40, 4
    t_off, d_off = 0x1000, 0x4000
    n_off = d_off + len(data) + 0x10
    phs = [(PT_LOAD, 5, t_off, 0x0, 0x0, len(text), len(text), 0x1000),
           (PT_LOAD, 6, d_off, 0x8000, 0x8000, len(data), len(data) + 0x400, 0x1000),
           (PT_GNU_RELRO, 4, d_off, 0x8000, 0x8000, 0x800, 0x800, 1),
           (PT_SCE_VERSION, 0, n_off, 0, 0, len(note), len(note), 1)]
    out = bytearray(n_off + len(note))
    eh = bytearray(64)
    eh[0:16] = b"\x7fELF" + bytes([2, 1, 1, 9, 2]) + bytes(7)
    struct.pack_into("<HHIQQQIHHHHHH", eh, 16, 0xfe10, 0x3e, 1, 0x70, phoff, 0x9000 if shnum else 0, 0, 64, 56, phnum,
                     64 if shnum else 0, shnum, shnum - 1 if shnum else 0)
    out[0:64] = eh
    for i, p in enumerate(phs):
        struct.pack_into("<IIQQQQQQ", out, phoff + i * 56, *p)
    out[t_off:t_off + len(text)] = text; out[d_off:d_off + len(data)] = data; out[n_off:n_off + len(note)] = note
    return bytes(out), phs


def self_of(elf_bytes, phs, magic="5414f5ee", sig=b"\x11", digest=b"\x22", tail=b""):
    """Wrap the ELF as a SELF: header, entries (a digest entry and a data entry per PT_LOAD), the ELF header + program
    headers, the segment data, then the version blob after the last segment (as consoles store it) and `tail`
    (signature bytes). magic/sig/digest differ between a retail SELF and a fake-signed one."""
    loads = [(i, p) for i, p in enumerate(phs) if p[0] == PT_LOAD]
    ents = []
    for i, _p in loads:
        ents.append(((i * 2 + 1) << 20) | 0x4)                      # digest entry (no blocks)
        ents.append((i << 20) | (1 << 11) | 0x4)                     # data entry for segment i
    n = len(ents)
    eoff = (0x20 + n * 0x20 + 0xF) & ~0xF
    hdr_end = eoff + 64 + len(phs) * 56
    blob = bytearray(hdr_end)
    struct.pack_into("<4sBBBBIHHQHH", blob, 0, bytes.fromhex(magic), 0, 1, 1, 0x12, 0x101, 0x560, eoff, 0, n, 0x22)
    blob[eoff:eoff + 64] = elf_bytes[0:64]
    blob[eoff + 64:hdr_end] = elf_bytes[64:64 + len(phs) * 56]
    table = []
    for i, p in loads:
        d = digest * 32
        table.append((((i * 2 + 1) << 20) | 0x4, len(blob), len(d), len(d))); blob += d
        seg = elf_bytes[p[2]:p[2] + p[5]]
        table.append(((i << 20) | (1 << 11) | 0x4, len(blob), len(seg), len(seg))); blob += seg
    v = phs[3]
    blob += elf_bytes[v[2]:v[2] + v[5]] + sig * 64 + tail
    for k, (props, off, fs, ms) in enumerate(table):
        struct.pack_into("<QQQQ", blob, 0x20 + k * 0x20, props, off, fs, ms)
    return bytes(blob)


def macho(path, sha=None, input_path=None):
    """A minimal arm64 Mach-O with the translator's build-info symbols (_nps5_input_sha256, _nps5_input_path)."""
    base = 0x100000000
    text = bytearray(0x3000)
    names = []
    if sha:
        text[0x100:0x100 + 65] = sha.encode() + b"\0"; names.append(("_nps5_input_sha256", base + 0x1100))
    if input_path:
        b = input_path.encode() + b"\0"; text[0x200:0x200 + len(b)] = b; names.append(("_nps5_input_path", base + 0x1200))
    strtab = b"\0"; ents = b""
    for n, v in names:
        ents += struct.pack("<IBBHQ", len(strtab), 0x0f, 1, 0, v); strtab += n.encode() + b"\0"
    symoff = 0x4000; stroff = symoff + len(ents)
    seg = struct.pack("<II16sQQQQiiII", 0x19, 72, b"__TEXT", base, 0x10000, 0, 0x4000, 7, 5, 0, 0)
    st = struct.pack("<IIIIII", 2, 24, symoff, len(names), stroff, len(strtab))
    hdr = struct.pack("<IiiIIIII", 0xfeedfacf, 0x0100000c, 0, 2, 2, len(seg) + len(st), 0, 0)
    blob = bytearray(hdr + seg + st); blob += bytes(0x1000 - len(blob))
    with open(path, "wb") as f:
        f.write(bytes(blob) + bytes(text) + ents + strtab)


def write(d, name, data):
    p = os.path.join(d, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def ident(path):
    r = B.FileReader(path)
    try:
        return B.identify(r)
    finally:
        r.close()


def unwrap_like_ps5recomp(self_bytes):
    """Reference for unwrap_sha256: the ELF ps5recomp's ExtractELFFromSELF writes, built the plain way."""
    n = struct.unpack_from("<H", self_bytes, 0x18)[0]
    eoff = (0x20 + n * 0x20 + 0xF) & ~0xF
    if self_bytes[eoff:eoff + 4] != b"\x7fELF":                              # self.go: the first ELF magic from there on
        eoff = self_bytes.find(b"\x7fELF", eoff)
    eh = self_bytes[eoff:eoff + 64]
    phoff = struct.unpack_from("<Q", eh, 32)[0]; phes, phnum = struct.unpack_from("<HH", eh, 54)
    tab = self_bytes[eoff + phoff:eoff + phoff + phes * phnum]
    ph = [struct.unpack_from("<IIQQQQQQ", tab, i * phes) for i in range(phnum)]
    size = max([phoff + phes * phnum] + [p[2] + p[5] for p in ph])
    out = bytearray(size); out[0:64] = eh; out[phoff:phoff + len(tab)] = tab
    out[40:48] = bytes(8); out[60:64] = bytes(4)
    ents = [struct.unpack_from("<QQQQ", self_bytes, 0x20 + i * 0x20) for i in range(n)]
    covered = []
    for i, p in enumerate(ph):
        e = next((e for e in ents if e[0] & 0x800 and (e[0] >> 20) & 0xFFFF == i and e[1] < len(self_bytes) and e[2]), None)
        if e and p[5]:
            out[p[2]:p[2] + p[5]] = self_bytes[e[1]:e[1] + p[5]]; covered.append((p[2], p[2] + p[5]))
    for i, p in enumerate(ph):
        e = next((e for e in ents if e[0] & 0x800 and (e[0] >> 20) & 0xFFFF == i and e[1] < len(self_bytes) and e[2]), None)
        if e or not p[5] or any(p[2] >= a and p[2] + p[5] <= b for a, b in covered):
            continue
        so = eoff + p[2]
        if so < len(self_bytes):
            k = min(p[5], len(self_bytes) - so); out[p[2]:p[2] + k] = self_bytes[so:so + k]
    return hashlib.sha256(out).hexdigest()


class Canonical(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.e, self.ph = elf()
        self.elf = write(self.d, "plain/eboot.bin", self.e)
        self.self = write(self.d, "retail/eboot.bin", self_of(self.e, self.ph, "4f153d1d", b"\x11", b"\x22"))
        self.fself = write(self.d, "fake/eboot.bin", self_of(self.e, self.ph, "5414f5ee", b"\x99", b"\x77", tail=b"FAKE"))

    def test_three_forms_one_canonical_id(self):
        a, b, c = ident(self.elf), ident(self.self), ident(self.fself)
        self.assertEqual(len({a["sha256"], b["sha256"], c["sha256"]}), 3)          # whole-file hashes all differ
        self.assertTrue(a["canon"] and a["canon"] == b["canon"] == c["canon"])
        self.assertEqual((a["form"], b["form"], c["form"]), ("elf", "self", "self"))

    def test_unwrapper_differences_do_not_matter(self):
        # an unwrapper that keeps section-header fields, or pads the file, still names the same build
        e2, _ = elf(shnum=0)
        p = write(self.d, "u2/eboot.bin", e2 + bytes(0x200))
        self.assertEqual(ident(p)["canon"], ident(self.elf)["canon"])

    def test_another_build_another_id(self):
        e2, ph2 = elf(seed=2)
        self.assertNotEqual(ident(write(self.d, "b2/eboot.bin", e2))["canon"], ident(self.elf)["canon"])
        # one changed byte inside a loadable segment
        x = bytearray(self.e); x[0x1000 + 5] ^= 1
        self.assertNotEqual(ident(write(self.d, "b3/eboot.bin", bytes(x)))["canon"], ident(self.elf)["canon"])

    def test_bytes_outside_loadable_segments_are_ignored(self):
        x = bytearray(self.e); x[-3] ^= 0xFF                                      # the version blob
        self.assertEqual(ident(write(self.d, "v/eboot.bin", bytes(x)))["canon"], ident(self.elf)["canon"])

    def test_unwrap_sha_matches_ps5recomp_unwrapper(self):
        for p in (self.self, self.fself):
            with open(p, "rb") as f:
                want = unwrap_like_ps5recomp(f.read())
            self.assertEqual(ident(p)["unwrap_sha256"], want)
        self.assertIsNone(ident(self.elf)["unwrap_sha256"])

    def test_encrypted_or_compressed_segment_has_no_id(self):
        with open(self.fself, "rb") as f:
            s = bytearray(f.read())
        props = struct.unpack_from("<Q", s, 0x20 + 0x20)[0]                      # entry 1 = data of segment 0
        struct.pack_into("<Q", s, 0x20 + 0x20, props | 0x2)
        i = ident(write(self.d, "enc/eboot.bin", bytes(s)))
        self.assertIsNone(i["canon"]); self.assertIn("encrypted", i["problem"])
        struct.pack_into("<Q", s, 0x20 + 0x20, props | 0x8)
        self.assertIn("compressed", ident(write(self.d, "cmp/eboot.bin", bytes(s)))["problem"])

    def test_garbage_and_truncated_files(self):
        self.assertIn("neither", ident(write(self.d, "g/eboot.bin", b"NOPE" * 100))["problem"])
        self.assertIsNotNone(ident(write(self.d, "t/eboot.bin", self.e[:0x1100]))["problem"])
        self.assertIsNotNone(ident(write(self.d, "s/eboot.bin", b"\x54\x14\xf5\xee" + bytes(60)))["problem"])
        self.assertEqual(ident(write(self.d, "z/eboot.bin", b""))["canon"], None)

    def test_elf_header_found_where_ps5recomp_finds_it(self):
        # 16 bytes between the entry table and the ELF header (self.go searches for the magic): same build, same unwrap
        s = bytearray(self_of(self.e, self.ph))
        n = struct.unpack_from("<H", s, 0x18)[0]; eoff = (0x20 + n * 0x20 + 0xF) & ~0xF
        s[eoff:eoff] = b"\0" * 16
        for k in range(n):
            o = struct.unpack_from("<Q", s, 0x20 + k * 0x20 + 8)[0]; struct.pack_into("<Q", s, 0x20 + k * 0x20 + 8, o + 16)
        p = write(self.d, "pad/eboot.bin", bytes(s))
        i = ident(p)
        self.assertEqual(i["canon"], ident(self.elf)["canon"], i["problem"])
        self.assertEqual(i["unwrap_sha256"], unwrap_like_ps5recomp(bytes(s)))

    def test_empty_or_outside_entry_is_skipped_like_ps5recomp(self):
        # an empty blocked entry for segment 0 before the real one: the unwrapper takes the next, so does the ID
        s = bytearray(self_of(self.e, self.ph))                                    # entry 0 was the digest of segment 0
        struct.pack_into("<QQQQ", s, 0x20, (0 << 20) | (1 << 11) | 0x4, len(s) + 100, 0, 0)
        p = write(self.d, "emp/eboot.bin", bytes(s))
        i = ident(p)
        self.assertEqual(i["canon"], ident(self.elf)["canon"], i["problem"])
        self.assertEqual(i["unwrap_sha256"], unwrap_like_ps5recomp(bytes(s)))

    def test_corrupt_program_header_names_no_build_and_does_not_allocate(self):
        s = bytearray(self_of(self.e, self.ph))
        n = struct.unpack_from("<H", s, 0x18)[0]; eoff = (0x20 + n * 0x20 + 0xF) & ~0xF
        struct.pack_into("<Q", s, eoff + 64 + 3 * 56 + 8, 1 << 62)              # the version blob "at" 4 EiB
        i = ident(write(self.d, "huge/eboot.bin", bytes(s)))
        self.assertIsNone(i["unwrap_sha256"])                                     # was a MemoryError out of nps5 run

    def test_not_x86_64_has_no_id(self):
        s = bytearray(self_of(self.e, self.ph))
        n = struct.unpack_from("<H", s, 0x18)[0]; eoff = (0x20 + n * 0x20 + 0xF) & ~0xF
        struct.pack_into("<H", s, eoff + 18, 0xB7)                                # aarch64
        i = ident(write(self.d, "arm/eboot.bin", bytes(s)))
        self.assertIsNone(i["canon"]); self.assertIsNone(i["unwrap_sha256"]); self.assertIn("x86-64", i["problem"])

    def test_cache_answers_are_keyed_by_the_id_format(self):
        cache = os.path.join(self.d, "cachef")
        k = B.file_key(self.fself)
        B._store(cache, {k: dict(sha256="x", canon="stale", unwrap_sha256=None)})   # an answer without the format in its key
        self.assertEqual(B.identify_cached(k, lambda: B.FileReader(self.fself), cache)["canon"], ident(self.fself)["canon"])

    def test_cache_hit_skips_the_reader_and_a_change_misses(self):
        cache = os.path.join(self.d, "cache")
        a = B.identify_file(self.fself, cache)
        calls = []
        k = B.file_key(self.fself)
        b = B.identify_cached(k, lambda: calls.append(1) or B.FileReader(self.fself), cache)
        self.assertEqual((a, calls), (b, []))
        os.utime(self.fself, ns=(1, 1))                                           # new stat = new key
        self.assertNotEqual(B.file_key(self.fself), k)


class Rows(unittest.TestCase):
    ROWS = [("01.001", "aaaaaaaaaaaaaaaa", "1111111111111111"), ("01.002", "bbbbbbbbbbbbbbbb", "")]

    def test_whole_file_hash_first_then_canonical(self):
        self.assertEqual(B.match_rows(self.ROWS, sha="aaaaaaaaaaaaaaaa" + "0" * 48), ("01.001", "eboot"))
        self.assertEqual(B.match_rows(self.ROWS, sha="cc" * 32, canon="1111111111111111" + "f" * 48), ("01.001", "canon"))
        self.assertEqual(B.match_rows(self.ROWS, sha="cc" * 32, canon="22" * 32), (None, None))

    def test_row_validator_and_build_rows(self):
        self.assertIsNone(GAME.v_build(["01.001", "eboot=0123456789abcdef", "canon=fedcba9876543210", "size=10"], ""))
        self.assertIsNotNone(GAME.v_build(["01.001", "eboot=0123456789abcdef", "canon=XYZ"], ""))
        self.assertIsNotNone(GAME.v_build(["01.001", "eboot=0123456789abcdef", "canon=fedcba9876543210", "canon=fedcba9876543211"], ""))
        self.assertIsNone(GAME.v_build(["01.001", "eboot=0123456789abcdef", "size=10"], ""))            # canon= stays optional

    def test_shipped_rows_keep_their_eboot_and_parse_canon(self):
        seen = 0
        for tid in sorted(os.listdir(os.path.join(REPO, "games"))):
            if not os.path.isfile(os.path.join(REPO, "games", tid, "game.tsv")):
                continue
            p = GAME.Profile(os.path.join(REPO, "games", tid), "repo")
            for (v, eb), (v2, eb2, cn) in zip(p.builds(), p.build_rows()):
                self.assertEqual((v, eb), (v2, eb2))                               # the old view is unchanged
                self.assertRegex(eb, r"^[0-9a-f]{16}$")
                if cn:
                    seen += 1; self.assertRegex(cn, r"^[0-9a-f]{16}$"); self.assertNotEqual(cn, eb)
        self.assertGreaterEqual(seen, 5)

    def test_cache_and_env_conditions_stay_keyed_on_the_row(self):
        # compose_env's build= conditions and resolve_build see the row's eboot=, never a local file's hash
        p = GAME.Profile(os.path.join(REPO, "games", "PPSA21567"), "repo")
        ver, eb = GAME.resolve_build(p, None)
        self.assertEqual(eb, "869427fee21bcf26")
        self.assertEqual(GAME.resolve_build(p, "7e7f16a8"), (ver, eb))            # a canon prefix names the same row


class FakeProfile:
    def __init__(self, rows):
        self.id = "PPSA00001"; self.rows = rows

    def build_rows(self):
        return self.rows

    def builds(self):
        return [(v, e) for v, e, _c in self.rows]


class FakePlan:
    def __init__(self, app0, env=None):
        self.titles = {"APP0": app0}; self.env = env or {}


class RunResolution(unittest.TestCase):
    """verify_binary: a binary translated from one form, a dump holding another form of the same build."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        e, ph = elf()
        self.elf = write(self.d, "elfdump/eboot.bin", e)
        self.fself = write(self.d, "fakedump/eboot.bin", self_of(e, ph, "5414f5ee", b"\x99", b"\x77", tail=b"FAKE"))
        self.retail = write(self.d, "retail/eboot.bin", self_of(e, ph, "4f153d1d"))
        self.canon = ident(self.retail)["canon"]
        self.rows = [("01.001", ident(self.retail)["sha256"][:16], self.canon[:16])]
        self.env = {"NPS5_SCRATCH": os.path.join(self.d, "scratch")}

    def verify(self, binsha, app0, input_path=None, rows=None):
        b = os.path.join(self.d, "bin-%s" % binsha[:8]); macho(b, binsha, input_path)
        sel = dict(path=b, patches="", source="explicit")
        return RUN.verify_binary(None, FakeProfile(rows or self.rows), sel, self.env, plan=FakePlan(app0))

    def test_row_form_binary_needs_no_canonical_lookup(self):
        info = self.verify(ident(self.retail)["sha256"], os.path.join(self.d, "nowhere"))
        self.assertEqual(info["build"], "01.001"); self.assertNotIn("canon", info)

    def test_fake_signed_dump_matches_the_retail_row(self):
        info = self.verify(ident(self.fself)["sha256"], os.path.dirname(self.fself))
        self.assertEqual((info["build"], info["canon"]), ("01.001", self.canon[:16]))
        self.assertTrue(any("matched by content" in n for n in info["notes"]))

    def test_unwrapped_dump_matches_the_retail_row(self):
        info = self.verify(ident(self.elf)["sha256"], os.path.dirname(self.elf))
        self.assertEqual(info["build"], "01.001")

    def test_binary_from_unwrapped_elf_with_a_self_dump(self):
        # the box 3 case: the app was translated from the standard unwrapped ELF, the dump now holds the SELF again
        info = self.verify(ident(self.fself)["unwrap_sha256"], os.path.dirname(self.fself))
        self.assertEqual(info["build"], "01.001")

    def test_input_path_recorded_by_the_translator_is_used(self):
        info = self.verify(ident(self.elf)["sha256"], os.path.join(self.d, "nowhere"), input_path=self.elf)
        self.assertEqual(info["build"], "01.001")

    def test_dump_of_another_build_is_refused(self):
        e2, ph2 = elf(seed=5)
        other = write(self.d, "other/eboot.bin", self_of(e2, ph2))
        with self.assertRaises(RUN.Refuse) as c:
            self.verify(ident(other)["sha256"], os.path.dirname(other))
        self.assertEqual(c.exception.code, 78); self.assertIn("no build row", str(c.exception))

    def test_binary_not_from_this_dump_is_refused(self):
        with self.assertRaises(RUN.Refuse) as c:
            self.verify("ee" * 32, os.path.dirname(self.fself))
        self.assertIn("another file", str(c.exception))

    def test_two_builds_of_one_version(self):
        # a re-packaged package of the same version: its patched eboot is another build (own canon=) with the same version
        e2, ph2 = elf(seed=7)
        repack = write(self.d, "repack/eboot.bin", self_of(e2, ph2, "5414f5ee"))
        rows = self.rows + [("01.001", ident(repack)["sha256"][:16], ident(repack)["canon"][:16])]
        self.assertEqual(self.verify(ident(repack)["sha256"], "/nowhere", rows=rows)["build"], "01.001")
        self.assertEqual(self.verify(ident(self.retail)["sha256"], "/nowhere", rows=rows)["build"], "01.001")
        unwrapped = write(self.d, "repack-elf/eboot.bin", e2)                  # another form of the second build, by content
        info = self.verify(ident(unwrapped)["sha256"], os.path.dirname(unwrapped), rows=rows)
        self.assertEqual((info["build"], info["canon"]), ("01.001", ident(repack)["canon"][:16]))
        with self.assertRaises(RUN.Refuse):
            self.verify(ident(repack)["sha256"], os.path.dirname(repack))     # without its row the second build is refused

    def test_rows_without_canon_behave_as_before(self):
        rows = [("01.001", self.rows[0][1], "")]
        with self.assertRaises(RUN.Refuse) as c:
            self.verify(ident(self.fself)["sha256"], os.path.dirname(self.fself), rows=rows)
        self.assertIn("no build row", str(c.exception))
        self.assertEqual(self.verify(ident(self.retail)["sha256"], "/nowhere", rows=rows)["build"], "01.001")


if __name__ == "__main__":
    unittest.main()
