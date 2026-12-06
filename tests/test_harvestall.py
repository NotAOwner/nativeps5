#!/usr/bin/env python3
"""Tests of scripts/nps5lib/harvestall.py: the shipped list must cover what programs.bin / journals hold (not only journals). Synthetic data only."""
import os, struct, sys, tempfile, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "nps5lib"))
import harvestall as H  # noqa: E402

SPEC0 = struct.pack("<II", 0, 0)                                   # no buffers, no images
IMG21 = bytes(32) + b"\0\0"                                       # one int21 image record
SPEC21 = struct.pack("<II", 0, 1) + IMG21
SPEC_CUR = struct.pack("<II", 0, 1) + bytes(32) + b"\0\0\0\0" + bytes(4) + b"\0"
STAT = (0, 64 | (0xc0 << 8), 32, 1, 0, 0, 0, 128, 1, 1, 1, 1, 0, 0)   # 14 compute key words


def ident(stage=H.COMPUTE, h=0x11, code=3, statics=STAT, wave=64, ub=0, plain=0, ud=16):
    return (stage, h, ud, code, tuple(statics), wave, ub, plain)


def key(i):
    k = struct.pack("<IIQIII", 1, i[0], i[1], i[2], i[3], len(i[4])) + struct.pack("<%dI" % len(i[4]), *i[4])
    k += struct.pack("<IIB", i[5], i[6], i[7]) + struct.pack("<I", i[3]) + struct.pack("<%dI" % i[3], *range(i[3])) + struct.pack("<I", 0)
    return k


def rec(kind, payload):
    return struct.pack("<IIQQ", H.KPRC_MAGIC, kind, len(payload), 0) + payload


def programs_file(path, sources, perms):
    """sources [(digest byte, ident)], perms [(digest byte, cursor, spec)]"""
    b = bytearray(16) + struct.pack("<Q", 3) + b"hdr" + struct.pack("<Q", 0)
    for dg, i in sources:
        k = key(i)
        b += rec(1, bytes([dg]) * 16 + struct.pack("<I", len(k)) + k + b"\0" + struct.pack("<I", 0))
    for dg, cur, spec in perms:
        b += rec(2, bytes([dg]) * 16 + struct.pack("<II", cur, len(spec)) + spec + bytes(12))
    open(path, "wb").write(bytes(b))


class T(unittest.TestCase):
    def test_spec_upgrade(self):
        self.assertTrue(H.reads_current(SPEC0) and H.reads_current(SPEC_CUR))
        self.assertFalse(H.reads_current(SPEC21))
        self.assertEqual(H.upgrade_spec(SPEC21), SPEC_CUR)
        self.assertEqual(H.upgrade_spec(SPEC0), SPEC0)
        self.assertIsNone(H.upgrade_spec(b"\xff\xff\xff\xff"))
        self.assertIsNone(H.upgrade_spec(struct.pack("<II", 0, 1) + bytes(5)))

    def test_programs_read_and_upgrade(self):
        a, b = ident(h=1), ident(h=2)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.programs.bin")
            programs_file(p, [(1, a), (2, b)], [(1, 0, SPEC0), (2, 4, SPEC21), (9, 0, SPEC0), (2, 5, b"\x01")])
            idents, perms, bad = H.programs_view(p)
            self.assertEqual(idents, {a, b})
            self.assertEqual(perms, {(a, 0, SPEC0), (b, 4, SPEC_CUR)})   # orphan perm (digest 9) ignored, int21 spec upgraded
            self.assertEqual(bad, 1)                                    # unreadable spec counted

    def test_coverage_finds_programs_only_sources(self):
        # the v1.4 miss: a compute source in programs.bin that no journal recorded
        a, b = ident(h=1), ident(h=2)
        lst = H.ListIndex([a], [(a, 0, SPEC0)])
        ms, mp = H.coverage(lst, [("pb:x", {a, b}, {(a, 0, SPEC0), (b, 0, SPEC0), (a, 7, SPEC0)})])
        self.assertEqual(set(ms), {b})
        self.assertEqual(set(mp), {(b, 0, SPEC0), (a, 7, SPEC0)})
        ms, mp = H.coverage(lst, [("pb:x", {a}, {(a, 0, SPEC0)})])
        self.assertEqual((ms, mp), ({}, {}))

    def test_gate_guest_level(self):
        a = ident(h=0xaa)
        lst = H.ListIndex([a, ident(stage=H.PIXEL, h=0xbb, statics=())], [])
        guests = H.parse_guests("format\tnps5-metal-guests\t1\ncs\t%s\t%016x\nfs\t%s\t%016x\n" % ("1" * 16, 0xaa, "2" * 16, 0xbb))
        self.assertEqual(guests, {("cs", 0xaa), ("fs", 0xbb)})
        self.assertEqual(H.override_gate(lst, guests, set()), [])
        self.assertEqual(len(H.override_gate(lst, {("cs", 0xbb)}, set())), 1)      # a pixel shader is not a cs override
        self.assertEqual(len(H.override_gate(lst, guests, {0xcc})), 1)             # deny hash absent
        self.assertEqual(len(H.override_gate(lst, {("vs", 0xaa)}, set())), 1)      # compute is not a vertex shader

    def test_gate_absent_account(self):
        # rows carried from another build of the game (01.007 rows in the 01.019 lists): a guest the list has no shader for is accounted
        # absent with a reason; the account goes stale when the list gains it, and FAILS when a program cache translated that guest
        a = ident(h=0xaa)
        lst = H.ListIndex([a], [])
        guests, deny = {("cs", 0xaa), ("fs", 0xbb)}, {0xbb, 0xcc}
        self.assertEqual(H.absent_guests(lst, guests, deny), {("fs", 0xbb), ("deny", 0xbb), ("deny", 0xcc)})
        self.assertEqual(len(H.override_gate(lst, guests, deny)), 3)
        acc, errs = H.parse_account("# c\nfs\t%016x\tabsent\t01.007 row\ndeny\t%016x\tabsent\tx\ndeny\t%016x\tabsent\ty\n" % (0xbb, 0xbb, 0xcc))
        self.assertEqual(errs, [])
        self.assertEqual(H.override_gate(lst, guests, deny, account=acc), [])
        stale = dict(acc); stale[("cs", 0xaa)] = "in the list"
        e = H.override_gate(lst, guests, deny, account=stale)
        self.assertEqual(len(e), 1); self.assertIn("stale", e[0])
        drawn = [("pb:x", {ident(stage=H.PIXEL, h=0xbb, statics=())}, set())]
        e = H.override_gate(lst, guests, deny, drawn, acc)
        self.assertTrue(any("translated it" in x for x in e), e)
        for bad in ("fs\t%016x\tabsent\t\n" % 0xbb, "fs\t%016x\tmoved\twhy\n" % 0xbb, "xs\t%016x\tabsent\twhy\n" % 0xbb,
                    "fs\tzz\tabsent\twhy\n", "fs\t%016x\tabsent\ta\nfs\t%016x\tabsent\tb\n" % (0xbb, 0xbb)):
            self.assertEqual(len(H.parse_account(bad)[1]), 1, bad)

    def test_gate_program_variants(self):
        # an override guest hash with ANOTHER static variant that only programs.bin knows (the 38 of v1.4)
        a = ident(h=0xaa)
        variant = ident(h=0xaa, statics=(0, 64 | (0xc0 << 8), 32, 1, 0, 0, 0, 256, 1, 1, 1, 1, 0, 0))
        other = ident(h=0xdd, statics=STAT)
        lst = H.ListIndex([a], [(a, 0, SPEC0)])
        views = [("pb:x", {a, variant, other}, {(a, 0, SPEC0), (a, 3, SPEC0), (variant, 0, SPEC0)})]
        errs = H.override_gate(lst, {("cs", 0xaa)}, set(), views)
        self.assertEqual(len(errs), 2)                                              # variant source + the (a, 3) permutation; `other` is no override
        self.assertTrue(any("source" in e for e in errs) and any("permutation" in e for e in errs))
        full = H.ListIndex([a, variant], [(a, 0, SPEC0), (a, 3, SPEC0), (variant, 0, SPEC0)])
        self.assertEqual(H.override_gate(full, {("cs", 0xaa)}, set(), views), [])

    def test_shipped_list_reads(self):
        p = os.path.join(HERE, "..", "games", "PPSA21564", "pipelines.kyplst")
        if not os.path.isfile(p):
            self.skipTest("no shipped list")
        import shutil
        if shutil.which("zstd") is None:
            self.skipTest("no zstd")
        lst = H.read_list(p)
        self.assertGreater(len(lst.shaders), 1000)
        self.assertGreater(len(lst.perms), 1400)
        self.assertEqual(H.read_list.__name__, "read_list")

    def test_eu_list_has_the_wave32_compute_variants(self):
        # v1.4.7: four compute override guests have a second static variant (word 2 = 32, wave 32) that a fresh player's prepare
        # compiles; the list must carry it next to the word-2 = 64 one, or the level that dispatches it compiles live.
        p = os.path.join(HERE, "..", "games", "PPSA21567", "pipelines.kyplst")
        import shutil
        if not os.path.isfile(p) or shutil.which("zstd") is None:
            self.skipTest("no shipped list or no zstd")
        lst = H.read_list(p)
        for g in (0x7d6adb7b679153e0, 0xb0a23ff741d0a9a3, 0xb2a501f77073243a, 0xd8a91ee3952e4bd3):
            words2 = sorted({s[4][2] for s in lst.shaders if s[0] == H.COMPUTE and s[1] == g})
            self.assertIn(32, words2, "guest %016x" % g)
            self.assertTrue(any(p_[0][1] == g and p_[0][4][2] == 32 for p_ in lst.perms), "permutation of guest %016x" % g)

    def test_eu_list_has_the_1204_session_pipelines(self):
        # v1.4.8: a 23-level play session (2026-12-04) recorded 6 pipelines the v1.4.7 list lacked (0 new shaders or permutations) and
        # tagged a level the list never saw; the harvest (export --base the shipped list + merge) keeps them so a player builds them in
        # the prepare, not in play. The v1.4.7 list had 3536 pipelines and no voxel_challenge_2 tag.
        import shutil
        import struct
        p = os.path.join(HERE, "..", "games", "PPSA21567", "pipelines.kyplst")
        if not os.path.isfile(p) or shutil.which("zstd") is None:
            self.skipTest("no shipped list or no zstd")
        with open(p, "rb") as f:
            secs = H._sections(f.read())
        self.assertGreaterEqual(struct.unpack_from("<I", secs[5], 0)[0], 3542)    # pipelines
        self.assertGreaterEqual(struct.unpack_from("<I", secs[3], 0)[0], 1763)    # shaders: none dropped
        self.assertGreaterEqual(struct.unpack_from("<I", secs[4], 0)[0], 2018)    # permutations: none dropped
        self.assertIn(b"voxel_challenge_2", secs[2])                              # level tag of the session

    def test_eu_list_has_the_1205_session_pipelines(self):
        # v1.4.9: the 2026-12-05 USER sessions (GI probes off, foliage FAST 1 / STILL) recorded 10 pipelines the v1.4.8 list lacked, all on
        # shaders the list already had: the 4 GI-off pipelines of the hub (GI probes off is the v1.4.9 default) and 6 more. The sessions'
        # foliage variant programs (STILL / FAST, same code, other static key) are NOT in the list: Kyty's foliage prewarm builds them from
        # games/PPSA21567/foliage.tsv, so the list keeps exactly the v1.4.8 shaders and permutations.
        import shutil
        import struct
        p = os.path.join(HERE, "..", "games", "PPSA21567", "pipelines.kyplst")
        if not os.path.isfile(p) or shutil.which("zstd") is None:
            self.skipTest("no shipped list or no zstd")
        with open(p, "rb") as f:
            secs = H._sections(f.read())
        raw, pos, keys = secs[5], 4, set()
        for _ in range(struct.unpack_from("<I", raw, 0)[0]):
            keys.add(struct.unpack_from("<Q", raw, pos)[0]); pos += 8
            pos += 4 + 2 * struct.unpack_from("<I", raw, pos)[0]                      # levels
            pos += 4 + 13 * struct.unpack_from("<I", raw, pos)[0]                     # stages: permutation, plain, bindings
            pos += 4; pos += 4 + 4 * struct.unpack_from("<I", raw, pos)[0]            # snapshot words, words
        self.assertEqual(pos, len(raw))
        gioff = {0x3cc04c08c313b674, 0x9694ee73c58035f8, 0xc1fae28e0c402db3, 0xd52ed3d5aaefee75}
        more = {0x24923106f358319b, 0xa526d69e2a519a42, 0x622578b44be73f82, 0x27cd45674fb7baa4, 0x883fe1045aee46ad, 0x7360ad6feed69930}
        self.assertEqual(gioff - keys, set()); self.assertEqual(more - keys, set())
        # harvest 2 (every 01.019 journal of 12-01..12-06, USER sessions + rig/foliage/gikey homes): 4 more pipelines, 2 of them on one new
        # vertex shader (lvlcap019 rig + the 12-05 21:45 session), still no foliage variant records
        rig = {0x37df5762266dfad9, 0x44f3a5464791eaa4, 0x6d16c6678ee2f50c, 0x81fdaa3e9463ab6d}
        self.assertEqual(rig - keys, set())
        self.assertGreaterEqual(struct.unpack_from("<I", raw, 0)[0], 3557)  # pipeline records (a few share a key)
        self.assertEqual(struct.unpack_from("<I", secs[3], 0)[0], 1764)    # +1 vertex shader, no foliage variant shader records
        self.assertEqual(struct.unpack_from("<I", secs[4], 0)[0], 2020)

    def test_bad_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x")
            open(p, "wb").write(b"nope" * 8)
            with self.assertRaises(H.FormatError):
                H.read_list(p)


if __name__ == "__main__":
    unittest.main()
