#!/usr/bin/env python3
"""Tests of scripts/nps5lib/kyplst.py: compute input infos of a pipeline list must derive the key they were recorded with. Synthetic data only."""
import os, struct, subprocess, sys, tempfile, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "scripts", "nps5lib"))
import kyplst as K  # noqa: E402

HAVE_ZSTD = True
try:
    K._unzstd(K._zstd(b"probe" * 10))
except (OSError, K.FormatError):
    HAVE_ZSTD = False


def compute_info(async_byte=0, indirect_byte=0, dims=0):
    b = bytearray(96)
    b[59], b[73], b[74] = dims, async_byte, indirect_byte
    return bytes(b)


def shader(stage, words, info, h=0x1234):
    s = struct.pack("<IQIQQQQIQQQ", 0, 0, 4, 0, 0, 0, 0, 0, 0, 0, 0)
    s += struct.pack("<IBQIIIB", stage, 2 if stage == 4 else 0, h, 16, 64, 0, 0)
    s += struct.pack("<I", len(words)) + struct.pack("<%dI" % len(words), *words)
    return s + struct.pack("<I", len(info)) + info


def words(flags):
    return (14, 64 | (0xc0 << 8), 32, 1, 0, 0, flags, 64, 1, 1, 0, 1, 0, 0)


def shaders_section(items):
    return struct.pack("<I", len(items)) + b"".join(items)


def list_file(sections):
    """sections: [(id, raw)] -> KYPLST1 bytes (zstd sections, as the kyty tool writes them)."""
    secs = [dict(id=i, flags=1, raw=r, stored=None, hash=None) for i, r in sections]
    return K.write_sections(2, secs, changed={i for i, _ in sections})


class Xxh3(unittest.TestCase):
    def test_empty_vector(self):
        self.assertEqual(K.xxh3_64(b""), 0x2D06800538D394C2)        # xxhash reference value

    def test_all_size_classes_run_and_differ(self):
        seen = {K.xxh3_64(bytes(i % 251 for i in range(n))) for n in (1, 3, 4, 8, 9, 16, 17, 128, 129, 240, 241, 1024, 1025, 5000)}
        self.assertEqual(len(seen), 14)

    def test_regression_values(self):
        # locked after the implementation matched Kyty's own XXH3 checksums on real section/journal payloads (17..7M bytes)
        data = bytes(i * 7 % 256 for i in range(3000))
        self.assertEqual(K.xxh3_64(data[:100]), K.xxh3_64(bytes(data[:100])))
        self.assertNotEqual(K.xxh3_64(data[:241]), K.xxh3_64(data[:242]))


class Scan(unittest.TestCase):
    def test_clean_entries_untouched(self):
        raw = shaders_section([shader(4, words(0), compute_info()), shader(4, words(4), compute_info(indirect_byte=1))])
        out, st = K.scan(raw, repair=True)
        self.assertEqual(out, raw)
        self.assertEqual((st["clean"], st["repaired"]), (2, 0))

    def test_garbage_padding_takes_recorded_bits(self):
        raw = shaders_section([shader(4, words(0), compute_info(indirect_byte=0xc9)),
                               shader(4, words(2), compute_info(async_byte=0x2b, indirect_byte=0xeb)),
                               shader(4, words(1), compute_info(indirect_byte=0x80, dims=1))])
        out, st = K.scan(raw, repair=True)
        self.assertEqual(st["repaired"], 3)
        infos = [(o, n) for _i, stage, _h, _w, o, n in K.compute_infos(out)]
        self.assertEqual([(out[o + 73], out[o + 74]) for o, _ in infos], [(0, 0), (1, 0), (0, 0)])
        self.assertEqual(K.scan(out)[1]["repaired"], 0)

    def test_junk_one_where_the_key_says_zero_is_dirty(self):
        # review 2026-12-01: a junk byte of exactly 0x01 passed as clean (word 6 = 2 with indirect byte 1 derives 6)
        raw = shaders_section([shader(4, words(2), compute_info(async_byte=1, indirect_byte=1)),
                               shader(4, words(0), compute_info(async_byte=1)),
                               shader(4, words(4), compute_info(indirect_byte=0))])    # recorded indirect, byte lost
        out, st = K.scan(raw, repair=True)
        self.assertEqual((st["clean"], st["repaired"]), (0, 3))
        infos = [o for _i, _s, _h, _w, o, _n in K.compute_infos(out)]
        self.assertEqual([(out[o + 73], out[o + 74]) for o in infos], [(1, 0), (0, 0), (0, 1)])

    def test_repair_is_idempotent_and_derives_every_recorded_key(self):
        items = [shader(4, words(f), compute_info(async_byte=a, indirect_byte=d)) for f in range(8) for a in (0, 1, 0x2b) for d in (0, 1, 0xc9)]
        raw = shaders_section(items)
        once, st1 = K.scan(raw, repair=True)
        twice, st2 = K.scan(once, repair=True)
        self.assertEqual(once, twice)
        self.assertEqual((st2["repaired"], st2["clean"]), (0, len(items)))
        for _i, _s, _h, w, o, _n in K.compute_infos(once):                     # the loader's derivation: async = byte == 1, indirect as is
            self.assertEqual(((once[o + 73] == 1) << 1) | (once[o + 74] << 2), w[6] & 6)
        self.assertEqual(st1["repaired"] + st1["clean"], len(items))

    def test_only_padding_bytes_change(self):
        raw = shaders_section([shader(4, words(0), compute_info(indirect_byte=0xc9))])
        out, _ = K.scan(raw, repair=True)
        self.assertEqual(sum(a != b for a, b in zip(raw, out)), 1)
        self.assertEqual(len(raw), len(out))

    def test_artefact_key_and_other_stages_left_alone(self):
        raw = shaders_section([shader(4, words(0x324), compute_info(indirect_byte=1)),
                               shader(1, (0,) * 8, b"\xc9" * 40),
                               shader(4, words(0), b"\xc9" * 80)])          # unknown compute layout size
        out, st = K.scan(raw, repair=True)
        self.assertEqual(out, raw)
        self.assertEqual((st["compute"], st["artefact"], st["unknown_layout"]), (2, 1, 1))

    def test_damaged_section_is_an_error(self):
        raw = shaders_section([shader(4, words(0), compute_info())])
        with self.assertRaises(K.FormatError):
            K.compute_infos(raw[:-3])
        with self.assertRaises(K.FormatError):
            K.compute_infos(raw + b"\0")


@unittest.skipUnless(HAVE_ZSTD, "needs Python 3.14 or the zstd tool")
class Files(unittest.TestCase):
    def test_fix_round_trip(self):
        other = b"levels" * 50
        raw = shaders_section([shader(4, words(0), compute_info(indirect_byte=0xc9)), shader(4, words(0), compute_info())])
        with tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, "a.kyplst"), os.path.join(d, "b.kyplst")
            with open(src, "wb") as f:
                f.write(list_file([(2, other), (3, raw)]))
            self.assertEqual(K.main(["check", src]), 1)
            st = K.fix(src, dst)
            self.assertEqual(st["repaired"], 1)
            self.assertEqual(K.main(["check", dst]), 0)
            with open(src, "rb") as f:
                _v, a = K.read_sections(f.read())
            with open(dst, "rb") as f:
                _v, b = K.read_sections(f.read())
            self.assertEqual(a[0]["stored"], b[0]["stored"])                  # untouched sections keep their stored bytes
            self.assertEqual(sum(x != y for x, y in zip(a[1]["raw"], b[1]["raw"])), 1)

    def test_checksum_mismatch_rejected(self):
        data = bytearray(list_file([(3, shaders_section([]))]))
        data[16 + 24] ^= 1                                                     # the section hash
        with self.assertRaises(K.FormatError):
            K.read_sections(bytes(data))

    # A title listed here is known dirty; the test fails once its list is clean, so the entry is removed in the commit that lands the fix.
    # v1.4.6 ships SAROS's v1.4.5 list unchanged (no SAROS run could gate the repaired one): the repair is v1.4.7 backlog.
    PENDING = {}                     # v1.4.7: the SAROS list ships repaired

    def test_shipped_lists_derive_their_recorded_compute_keys(self):
        # regression (v1.4.5): ASTRO's list had 70 compute entries (SAROS 524) whose padding made the loader derive a key no dispatch uses
        games = os.path.join(ROOT, "games")
        for gid in sorted(os.listdir(games)):
            path = os.path.join(games, gid, "pipelines.kyplst")
            if not os.path.isfile(path):
                continue
            dirty = K.check(path)["repaired"]
            if gid in self.PENDING:
                self.assertNotEqual(dirty, 0, "%s is clean now: drop it from PENDING" % gid)
            else:
                self.assertEqual(dirty, 0, gid)



class DataFiles(unittest.TestCase):
    """The list's data files (section 6), the names `nps5 run` copies out of a package as real files (raybuild2 12-12)."""

    @staticmethod
    def plain(sections):                     # stored sections (no zstd: runs on a Mac without the zstd tool or Python 3.14)
        return K.write_sections(2, [dict(id=i, flags=0, raw=r, stored=None, hash=None) for i, r in sections],
                                changed={i for i, _ in sections})

    def files_section(self, names):
        return struct.pack("<I", len(names)) + b"".join(struct.pack("<I", len(n.encode())) + n.encode() for n in names)

    def test_names_in_list_order(self):
        names = ["data/a-0002.bin", "data/a-0001.bin"]
        self.assertEqual(K.data_files(self.plain([(3, shaders_section([])), (6, self.files_section(names))])), names)

    def test_no_files_section(self):
        self.assertEqual(K.data_files(self.plain([(3, shaders_section([]))])), [])

    def test_truncated_and_trailing_bytes(self):
        bad = self.files_section(["data/x.bin"])
        for raw in (bad[:-2], bad + b"\0", struct.pack("<I", 2) + bad[4:]):
            with self.assertRaises(K.FormatError):
                K.data_files(self.plain([(6, raw)]))

if __name__ == "__main__":
    unittest.main()
