#!/usr/bin/env python3
"""ASTRO BOT EU (PPSA21567, 01.019 from the USER's package) profile, started from PPSA21564 (01.007) on 2026-12-01.
Checks the real profile files: title-generic rows carried over unchanged, nothing tied to the 01.007 binary or to level
files that changed in 01.019 is active. Profiles only (no game data is read)."""
import importlib.util, json, os, sys, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("game", os.path.join(HERE, "..", "games", "game.py"))
game = importlib.util.module_from_spec(spec); spec.loader.exec_module(game)
EU, JP = "PPSA21567", "PPSA21564"


def ctlvs_apply(lines):
    """grass019 (v1.4.7): the 01.007 pair rows as the 01.019 list carries them: rows of a dropped pair out, every recorded row with its
    regenerated vertex text (mode + vsmodes, new sha256_vs, same sha256_fs). Record: tests/data/ctlvs019.tsv (hashes only)."""
    rec = [l.split("\t") for l in open(os.path.join(HERE, "data", "ctlvs019.tsv")).read().splitlines() if l and not l.startswith("#")]
    drop = {(c[1], c[2]) for c in rec if c[0] == "pair" and c[3] == "drop"}
    regen = {(c[1], c[2], c[3], c[4], c[6]): (c[5], c[7], c[8]) for c in rec if c[0] == "row"}
    out = []
    for l in lines:
        f = l.split("\t")
        if f[0] != "gfx" or len(f) != 20:
            out.append(l); continue
        if (f[5], f[6]) in drop:
            continue
        n = regen.get((f[5], f[6], f[16], f[15], f[7]))
        if n:
            assert n[2] == f[8], (f[5], f[6], f[16])          # the fragment text never changes
            f[15], f[7] = n[0], n[1]
        out.append("\t".join(f))
    return out


def g17twin_apply(lines):
    """v1.4.8 g17twin: the g17 rows of tests/data/g17twin019.tsv (one-sided LOD-stats groups on M5) leave the 01.019 list."""
    rec = [l.split("\t") for l in open(os.path.join(HERE, "data", "g17twin019.tsv")).read().splitlines() if l and not l.startswith("#")]
    drop = {tuple(c[1:4]) for c in rec if c[0] == "drop"}
    return [l for l in lines if not (l.startswith("gfx\t") and tuple(l.split("\t")[i] for i in (5, 6, 16)) in drop)]


def g18val_apply(raw, lines):
    """v1.4.8 g18val (M6 box 2, 2026-12-04): the M6 (g18) row set on top of ctlvs_apply. raw = the 01.007 rows before ctlvs_apply.
    Record tests/data/g18val019.tsv (hashes only): `pair ... drop` = the class g18 reads no row of the pair (its g18 rows out; an
    every-Mac row becomes the `split` class rows for g16 / g17); `row` = a pre-ctlvs row back as class g18 with its regenerated vertex text."""
    rec = [l.split("\t") for l in open(os.path.join(HERE, "data", "g18val019.tsv")).read().splitlines() if l and not l.startswith("#")]
    drop = {(c[1], c[2]) for c in rec if c[0] == "pair" and c[3] == "drop"}
    split = {}
    for c in rec:
        if c[0] == "split": split.setdefault((c[1], c[2], c[4]), []).append(c[3])
    out = []
    for l in lines:
        f = l.split("\t")
        if f[0] != "gfx" or len(f) != 20 or (f[5], f[6]) not in drop or f[16] not in ("g18", "*"):
            out.append(l); continue
        for k in (split.get((f[5], f[6], f[7]), []) if f[16] == "*" else []):
            out.append("\t".join(f[:16] + [k] + f[17:]))
    for c in rec:
        if c[0] != "row":
            continue
        src = [l.split("\t") for l in raw if l.startswith("gfx\t")]
        src = [f for f in src if (f[5], f[6], f[16], f[15], f[7]) == (c[1], c[2], c[3], c[4], c[6])]
        assert src and all(f[8] == c[8] for f in src), c[1:3]           # the fragment text never changes
        for f in src:
            out.append("\t".join(f[:7] + [c[7]] + f[8:15] + [c[5], "g18"] + f[17:]))
    return out


# level-file sha256 prefixes of 01.019 (box 3, hashes only): two Sky Garden files unchanged since 01.007, and the two files that
# changed (the Apes level, the third Sky Garden file) whose rows were re-derived on 01.019
EU_SRC_OK = ("3819560bb4b3b6a5", "b2d5f51399aa8c0c", "b9e4fc7ba22ff4de", "f844e2822fb48760")
JP_ONLY_SRC = ("717419584dc68f62", "6ef47d87f9abca7e")      # 01.007 files that changed in 01.019: never in this profile


def prof(tid):
    return game.Profile(os.path.join(game.REPO, "games", tid))


def env(tid, gpu="kyty"):
    return {k: v for k, v, _ in game.compose_env(prof(tid), gpu=gpu)}


class AstroEUProfile(unittest.TestCase):
    def test_validates(self):
        errs, warns = game.check_profile(prof(EU), game.load_schema())[:2]
        self.assertEqual(errs, []); self.assertEqual(warns, [])

    def test_identity_and_build(self):
        p = prof(EU)
        self.assertEqual(p.one("title_id"), EU)
        self.assertEqual([r[0] for r in p.get("build")], ["01.019"])
        self.assertEqual([r[0] for r in p.get("lineage")], ["eu_base"])
        self.assertEqual(p.one("canonical_lineage"), "eu_base")
        self.assertIsNone(p.one("patches_default"))
        self.assertFalse(os.path.exists(os.path.join(p.dir if hasattr(p, "dir") else os.path.join(game.REPO, "games", EU), "patches.py")))
        self.assertEqual(p.one("stage"), "S3")

    def test_shader_list_is_the_0119_harvest(self):
        # the shipped list is the 01.019 one (title + version stamped in the zstd list header's info), with its .verified
        d = os.path.join(game.REPO, "games", EU)
        lst, ver = os.path.join(d, "pipelines.kyplst"), os.path.join(d, "pipelines.kyplst.verified")
        self.assertTrue(os.path.isfile(lst) and os.path.isfile(ver))
        jp = os.path.join(game.REPO, "games", JP, "pipelines.kyplst")
        if os.path.isfile(jp):
            self.assertNotEqual(open(lst, "rb").read(), open(jp, "rb").read())   # never the 01.007 list

    def test_env_is_this_title(self):
        for gpu in ("kyty", "anyps5"):
            e = env(EU, gpu)
            self.assertEqual(e["NPS5_TITLE_ID"], EU)
            for k, v in e.items():
                self.assertNotIn(JP, v, (gpu, k))
        e = env(EU)
        self.assertEqual(e["NPS5_FRAMERATE_BLOCK"], "0x93f0040")   # 01.019 block; the 01.007 address must not leak
        self.assertEqual(e["KK_METAL_CACHE_ID"], "com.nativeps5.kyty." + EU)
        self.assertEqual(e["ASTROHYBRID_CACHE_TITLE_ID"], EU)

    # rows measured on 01.019 only (box 3); 01.007 keeps its own set
    EU_ONLY_ENV = {("MallocLargeCache=0", "gpu=kyty,ram<=16"),
                   ("NPS5_PHYS_DTCLAMP_OBJ=all,a4502f90,a4502150,a454d6f0,a454cb30,a451d4c0,a109bb60", "-"),
                   # v1.4.9 defaults measured on 01.019 only (bring-up changes stay config-gated): the foliage lever start state
                   # (its table lists 01.019 programs), the gi_probes patch point and its live key (01.019 recomp table), shmem16
                   ("KYTY_FOLIAGE_START=still=0,fast=1", "gpu=kyty"), ("NPS5_ASTRO_GI_PROBES_OFF=1", "-"),
                   ("NPS5_PATCH_LIVE_KEY=gi_probes", "gpu=kyty"), ("NPS5_PATCH_LIVE_LABEL=GI", "gpu=kyty"),
                   ("NPS5_PATCH_LIVE_INVERT=1", "gpu=kyty"), ("KYTY_DRIVER_CACHE_PERSIST_MAP=1", "gpu=kyty"),
                   ("KK_SPIRV_COMPRESS=2", "gpu=kyty")}
    # each build's own object dt clamp selection (v1.4.8: 01.007 gets its recomp profile words on the nps5 run path too)
    JP_ONLY_ENV = {("NPS5_PHYS_DTCLAMP_OBJ=all", "-")}

    def test_generic_env_rows_carried_over(self):
        def rows(tid):
            return {(r[0], r[1] if len(r) > 1 else "-") for r in prof(tid).get("env") if JP not in r[0] and EU not in r[0]}
        self.assertEqual(rows(JP) - self.JP_ONLY_ENV, rows(EU) - self.EU_ONLY_ENV)

    def test_malloc_large_cache_off_on_kyty_only(self):
        # memtrim019: freed large blocks are returned at once (libmalloc reads the word at process start, so it must be in the
        # launch environment, which the profile env is); not on the anyps5 back end, which was not measured
        # USER 2026-12-04: 16 GB Macs only (ram<=16): on a 24 GB M5 it cost 20.2 vs 25.3 fps p50 (hero_aloy)
        lo, hi = game.resolve_hw("m5-16g"), game.resolve_hw("m5-24g")
        def env_hw(gpu, hw): return {k: v for k, v, _ in game.compose_env(prof(EU), gpu, None, None, "func", hw)}
        self.assertEqual(env_hw("kyty", lo)["MallocLargeCache"], "0")
        self.assertNotIn("MallocLargeCache", env_hw("kyty", hi))
        self.assertNotIn("MallocLargeCache", env_hw("anyps5", lo))
        self.assertTrue(self.EU_ONLY_ENV <= {(r[0], r[1] if len(r) > 1 else "-") for r in prof(EU).get("env")})
        self.assertEqual(prof(JP).get("env_forbidden"), prof(EU).get("env_forbidden"))

    def test_malloc_large_cache_is_astro_eu_profile_only(self):
        # v1.4.7: measured on 01.019 (box 3 + laptop) and on SAROS (sarosmem 2026-12-03, box 3: the guard exit after the prologue gone);
        # the other titles were not A/B-ed, so no other profile or preset sets it
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid not in (EU, "PPSA07631") and os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                self.assertNotIn("MallocLargeCache", env(tid), tid)
        for f in os.listdir(os.path.join(game.REPO, "titles")):
            if f.endswith(".env"):
                self.assertNotIn("MallocLargeCache", open(os.path.join(game.REPO, "titles", f)).read(), f)

    def test_physics_words_on_the_nps5_run_path(self):
        # v1.4.7: the recomp profile env reaches only the .app launcher, so the EU profile carries the same physics words for `nps5 run`
        # (values as recomp v1.4.7 profiles/PPSA21567.json); 01.007 and every other title carry none (unchanged), except PPSA01325, which
        # selects its own object dt clamp slots of its own recomp table (prphys 2026-12-04, test_game.PlayroomPhysClampTests)
        e = env(EU)
        self.assertEqual(e["NPS5_PHYS_SUBSTEP_WORLD_CLAMP"], "1")
        self.assertEqual(e["NPS5_PHYS_DTCLAMP_OBJ"], "all,a4502f90,a4502150,a454d6f0,a454cb30,a451d4c0,a109bb60")
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid not in (EU, JP) and os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                own = {"PPSA01325": ["NPS5_PHYS_DTCLAMP_OBJ", "NPS5_PHYS_LIVE_OBJONLY"]}.get(tid, [])
                self.assertEqual([k for k in env(tid) if k.startswith("NPS5_PHYS_")], own, tid)

    def test_physics_words_on_the_nps5_run_path_01007(self):
        # v1.4.8: 01.007 gets the same fix as 01.019 in v1.4.7: the words of recomp profiles/PPSA21564.json (v1.4.7) on the nps5 run path,
        # on both back ends (the physics runtime is the recompiler's, not the GPU back end's); no 01.019 auto slot leaks into 01.007
        for gpu in ("kyty", "anyps5"):
            e = env(JP, gpu)
            self.assertEqual(e["NPS5_PHYS_SUBSTEP_WORLD_CLAMP"], "1", gpu)
            self.assertEqual(e["NPS5_PHYS_DTCLAMP_OBJ"], "all", gpu)
            self.assertEqual(sorted(k for k in e if k.startswith("NPS5_PHYS_")), ["NPS5_PHYS_DTCLAMP_OBJ", "NPS5_PHYS_SUBSTEP_WORLD_CLAMP"], gpu)
        reg = [l.split("\t") for l in open(os.path.join(game.REPO, "games", JP, "promotions.tsv")) if l.startswith(JP + "\tNPS5_PHYS_")]
        self.assertEqual(sorted((r[1], r[2]) for r in reg), [("NPS5_PHYS_DTCLAMP_OBJ=all", "KEEP"), ("NPS5_PHYS_SUBSTEP_WORLD_CLAMP=1", "KEEP")])

    def test_physics_words_match_the_recomp_profile(self):
        # the nps5 run words must equal the recomp profile the .app reads (NPS5_RECOMP_DIR = a nativeps5-recomp checkout; else skipped)
        rd = os.environ.get("NPS5_RECOMP_DIR", "")
        for tid in (JP, EU):
            f = os.path.join(rd, "profiles", tid + ".json")
            if not os.path.isfile(f):
                self.skipTest("no recomp checkout")
            want = {k: v for k, v in json.load(open(f)).get("env", {}).items() if k.startswith("NPS5_PHYS_")}
            got = {k: v for k, v in env(tid).items() if k.startswith("NPS5_PHYS_")}
            self.assertEqual(got, want, tid)

    def test_flowers_off_rows(self):
        # v1.4.8 flowers off (opt-in, default off): 38 flowers-only mesh rows (n=) on four 01.019 levels, within Kyty's 128 per level;
        # 01.019 only (the hashes are its programs); no profile turns it on (no NPS5_FLOWERS word anywhere)
        rows = prof(EU).get("drawskip")
        self.assertEqual(len(rows), 38)
        levels = {}
        for r in rows:
            w = " ".join(r).split()
            self.assertEqual(w[1], "flowers", r)
            self.assertRegex(w[2], r"^vs=[0-9a-f]{16}$"); self.assertRegex(w[3], r"^ps=([0-9a-f]{16}|-)$"); self.assertRegex(w[4], r"^n=[1-9][0-9]*$")
            levels[w[0]] = levels.get(w[0], 0) + 1
        self.assertEqual(len(levels), 4); self.assertLessEqual(max(levels.values()), 128)
        self.assertEqual(len({tuple(r) for r in rows}), len(rows))
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            f = os.path.join(game.REPO, "games", tid, "game.tsv")
            if os.path.isfile(f):
                self.assertFalse([l for l in open(f).read().splitlines() if not l.startswith("#") and "NPS5_FLOWERS" in l], tid)
                if tid != EU:
                    self.assertFalse(game.Profile(os.path.join(game.REPO, "games", tid)).get("drawskip"), tid)

    def test_no_rows_of_changed_level_files(self):
        p = prof(EU)
        rows = p.get("scenery") + p.get("levelfix")
        self.assertTrue(p.get("scenery"))
        for r in rows:
            src = [c for c in r if c.startswith("src=")][0][4:]
            self.assertTrue(src.startswith(EU_SRC_OK), r[:3]); self.assertFalse(src.startswith(JP_ONLY_SRC), r[:3])
        fb = p.get("framerate_block")
        self.assertEqual(len(fb), 1); self.assertIn("build=01.019", " ".join(fb[0]))

    def test_scenery_rows_cover_the_same_levels_files_and_keys_as_0107(self):
        # re-derived rows keep every (level, category, file, keys) of 01.007; only src= is the 01.019 file
        key = lambda r: tuple(c for c in r if not c.startswith("src="))
        self.assertEqual(sorted(map(key, prof(JP).get("scenery"))), sorted(map(key, prof(EU).get("scenery"))))
        self.assertEqual(len(prof(JP).get("scenery")), len(prof(EU).get("scenery")))

    def test_level_fix_row_is_the_0119_file(self):
        lf = prof(EU).get("levelfix")
        self.assertEqual(len(lf), 1)
        self.assertIn("src=b9e4fc7ba22ff4deb5afdf2d20bb65d6bb1a9439a9969ebf31f0bbc266190ce7", lf[0])
        self.assertEqual([c for c in lf[0] if not c.startswith("src=")], [c for c in prof(JP).get("levelfix")[0] if not c.startswith("src=")])

    def test_metal_lists_follow_the_01007_lists(self):
        # 01.019 carries EVERY 01.007 row of every GPU class (rows are found by key: a row on byte-identical guest code matches as
        # it does in 01.007, a row on recompiled guest code never matches). aeushaders2 (2026-12-01) ADDS rows of its own: texts
        # regenerated from the recompiled 01.019 guest programs and validated on box 3: GPU class g17 rows timed FASTER there, g16 rows
        # (USER 2026-12-01) on the same or the old g16 row's emitter mode, matched but untimed (`m4-matched-untimed`); evidence starts `eu19`. A 01.007 row change (a dropped failing row) must still reach this profile: every 01.007 row
        # line, guest line and deny line is in the 01.019 file, and every 01.019-only row is such an eu19 row.
        names = ("metal-shaders.tsv", "metal-shaders.tsv.verified", "metal-gfx-pairs.tsv", "metal-gfx-pairs.tsv.verified",
                 "metal-guests.tsv", "metal-expected.tsv", "metal-digests.tsv", "fast-math-deny.txt", "keyguard-account.tsv")
        # review 2026-12-01: a Metal key file added to (or removed from) one profile only escaped the fixed name list above
        def keyfiles(gid):
            return {f for f in os.listdir(os.path.join(game.REPO, "games", gid))
                    if f.startswith(("metal-", "keyguard", "fast-math")) and not f.endswith((".bak", "~"))}
        self.assertEqual(keyfiles(EU), keyfiles(JP))
        self.assertLessEqual(set(names), keyfiles(JP))

        def lines(gid, f, pred):
            return [l for l in open(os.path.join(game.REPO, "games", gid, f)).read().split("\n") if pred(l)]
        data = lambda l: l and not l.startswith(("#", "format\t", "title\t", "emitter\t"))
        for f in ("metal-gfx-pairs.tsv", "metal-shaders.tsv"):
            jp, eu = lines(JP, f, data), lines(EU, f, data)
            if f == "metal-gfx-pairs.tsv":   # v1.4.7 grass019 (USER 2026-12-03): the 01.019 list = the 01.007 rows with the recorded VS regeneration
                jp = g17twin_apply(g18val_apply(jp, ctlvs_apply(jp)))   # + v1.4.8 g18val rows, g17twin drops
            self.assertLessEqual(set(jp), set(eu), f)
            for l in sorted(set(eu) - set(jp)):
                c = l.split("\t")
                self.assertTrue(c[-6].startswith("eu19"), (f, l[:60]))
                if c[-4] == "g17":       # timed on box 3 (M5): FASTER only
                    self.assertEqual(c[-2], "faster", (f, l[:60]))
                    self.assertNotIn("m4-matched-untimed", c[-6], (f, l[:60]))
                else:                    # USER 2026-12-01: g16 rows ship matched but untimed (M4 check pending), never as a timing claim
                    self.assertEqual(c[-4], "g16", (f, l[:60]))
                    self.assertIn("m4-matched-untimed", c[-6].split(","), (f, l[:60]))
                    self.assertEqual((c[-2], c[-1]), ("shipped", "-"), (f, l[:60]))
        for f in ("metal-guests.tsv", "fast-math-deny.txt"):
            self.assertLessEqual(set(lines(JP, f, data)), set(lines(EU, f, data)), f)
        for f in ("metal-digests.tsv",):
            self.assertEqual(open(os.path.join(game.REPO, "games", JP, f), "rb").read(),
                             open(os.path.join(game.REPO, "games", EU, f), "rb").read(), f)

    def test_01019_rows_have_guests_and_deny(self):
        # every 01.019-only row names guest hashes in metal-guests.tsv; fragment and compute guests are fast-math denied (ovguard invariant)
        def read(gid, f):
            return open(os.path.join(game.REPO, "games", gid, f)).read().split("\n")
        jp = set(read(JP, "metal-gfx-pairs.tsv")) | set(read(JP, "metal-shaders.tsv"))
        guests = {}
        for l in read(EU, "metal-guests.tsv"):
            c = l.split("\t")
            if len(c) == 3 and c[0] in ("cs", "vs", "fs"):
                guests[(c[0], c[1])] = c[2]
        deny = {l.split()[0] for l in read(EU, "fast-math-deny.txt") if l and not l.startswith("#")}
        for l in read(EU, "metal-gfx-pairs.tsv"):
            if l.startswith("gfx\t") and l not in jp:
                c = l.split("\t")
                self.assertIn(("vs", c[5]), guests, l[:60])
                if c[3] != "-":                      # the fragment stage keeps exact math (the vertex stage only under the vertex rule)
                    self.assertIn(("fs", c[6]), guests, l[:60])
                    self.assertIn(guests[("fs", c[6])], deny, l[:60])
        for l in read(EU, "metal-shaders.tsv"):
            c = l.split("\t")
            if len(c) > 6 and len(c[0]) == 32 and l not in jp:
                self.assertIn(("cs", c[2]), guests, l[:60])
                self.assertIn(guests[("cs", c[2])], deny, l[:60])

    def test_01019_compute_deny_is_shipped_only(self):
        # aeucompute2 (USER 2026-12-01): a denied guest also loses fast math for KosmicKrisp's own kernel, so the aeucompute2 deny entries (the
        # section after its marker line) are exactly guests of shipped rows (keying may deny more, the final list may not). g16 compute rows of aeucompute2 are
        # the base text (the mode the 01.007 M4 verdict timed), one text per (key, class).
        def read(gid, f):
            return open(os.path.join(game.REPO, "games", gid, f)).read().split("\n")
        deny = lambda gid: {l.split()[0] for l in read(gid, "fast-math-deny.txt") if l and not l.startswith("#")}
        guests = {}
        for l in read(EU, "metal-guests.tsv"):
            c = l.split("\t")
            if len(c) == 3 and c[0] in ("cs", "vs", "fs"):
                guests.setdefault(c[2], set()).add((c[0], c[1]))
        rowkeys, seen = set(), {}
        for l in read(EU, "metal-shaders.tsv"):
            c = l.split("\t")
            if len(c) > 6 and len(c[0]) == 32:
                rowkeys.add(("cs", c[2]))
                self.assertEqual(seen.setdefault((c[2], c[7]), c[3]), c[3], l[:60])
                if "eu19-aeuc2" in c[5] and c[7] == "g16":
                    self.assertEqual(c[6], "base", l[:60])
        for l in read(EU, "metal-gfx-pairs.tsv"):
            c = l.split("\t")
            if l.startswith("gfx\t") and len(c) > 6:
                rowkeys.update({("vs", c[5]), ("fs", c[6])})
        lines = read(EU, "fast-math-deny.txt")
        mark = next(i for i, l in enumerate(lines) if l.startswith("# aeucompute2"))
        mine = {l.split()[0] for l in lines[mark + 1:] if l and not l.startswith("#")}
        self.assertTrue(mine)
        self.assertFalse(mine & deny(JP))
        for g in sorted(mine):
            self.assertTrue(guests.get(g, set()) & rowkeys, "deny entry %s has no shipped 01.019 row" % g)


if __name__ == "__main__":
    unittest.main()
