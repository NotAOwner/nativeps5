#!/usr/bin/env python3
"""Tests of scripts/nps5lib/shadergate.py (prepare gate + zero-live-compile game gate), padcheck.py and the shipped allowlists.
Log lines are the real formats of the 2026-11-30 ASTRO/GTA runs with synthetic numbers."""
import glob, io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "scripts", "nps5lib"))
import shadergate as G  # noqa: E402
import padcheck as P  # noqa: E402


def prep(shader="Shader precompile: done, 100/100: 90 compiled, 0 reloaded, 10 present, 0 skipped, 0 failed, 3.0 s",
         gfx="Pipeline journal: replay done after 35.2 s: 50 built (3323.8 ms; 0 with another translator's modules, 50 from the pipeline list), 7 skipped as known, 3 with modules not published, 0 failed, 0 beyond the driver cache limit",
         comp="Compute prewarm: 20 requested, 20 built and published (2251.9 ms), 0 dropped (a dispatch built it first), 0 failed; 0 requested ahead of their dispatch",
         arch="[kk-archive] stats (sigterm): libraries 0 (0 slow, 0 ms), pipelines archive-hit 10 (12 ms) compiled 5 (5 slow, 99 ms), pending 0, segments written 1 (1.0 MiB), loaded 1.0 MiB",
         done="Prepare shaders: done in 349.9 s (shaders 15.6 s)", prog="KYTY_EVENT: prepare-progress frame=0 t=9.0 phase=saving shaders=100/100 pipelines=57/57 compute=20/20",
         extra=""):
    return "\n".join([shader, gfx, comp, arch, done, prog, extra])


def game(shader="Shader precompile: done, 100/100: 0 compiled, 90 reloaded, 10 present, 0 skipped, 0 failed, 1.0 s",
         arch="[kk-archive] stats (sigterm): libraries 0 (0 slow, 0 ms), pipelines archive-hit 29 (12 ms) compiled 0 (0 slow, 0 ms), pending 0, segments written 0 (0.0 MiB), loaded 1.0 MiB",
         launch="Launch phase: the game's first draw waited 1726 ms for it", extra=""):
    return "\n".join([shader, launch, arch, extra])


class Prepare(unittest.TestCase):
    def ok(self, t, allow=None):
        return G.judge_prepare(t, allow)[0]

    def test_clean_prepare_passes(self):
        self.assertTrue(self.ok(prep()))

    def test_predicted_rows_are_reported_and_never_judged(self):
        # Kyty counts predicted rows (list level ~pred) on their own line, outside the replay-done numbers the gate judges
        line = "Pipeline replay: predicted rows (list level ~pred): 1123 queued, 900 built, 200 with modules not published, 23 failed, 0 beyond the driver cache limit"
        ok, lines = G.judge_prepare(prep(extra=line))
        self.assertTrue(ok, lines)
        self.assertTrue(any(l.strip().startswith("predicted rows: 1123 queued, 900 built, 200 not published, 23 failed") for l in lines), lines)
        ok, lines = G.judge_prepare(prep())
        self.assertFalse(any("predicted rows" in l for l in lines))                      # no such line: nothing printed

    def test_shader_skipped_or_failed_fails(self):
        self.assertFalse(self.ok(prep(shader="Shader precompile: done, 100/100: 90 compiled, 0 reloaded, 9 present, 1 skipped, 0 failed, 3.0 s")))
        self.assertFalse(self.ok(prep(shader="Shader precompile: done, 100/100: 90 compiled, 0 reloaded, 9 present, 0 skipped, 1 failed, 3.0 s")))

    def test_shader_x_over_x_cannot_hide_failures(self):          # "1428 requested, 1346 built, 82 failed" counted as done
        self.assertFalse(self.ok(prep(comp="Compute prewarm: 1428 requested, 1346 built and published (1.0 ms), 0 dropped (x), 82 failed; 0 requested ahead")))

    def test_graphics_failed_and_skip_allowlist(self):
        bad = "Pipeline journal: replay done after 3.0 s: 50 built (1 ms; 0 x, 50 y), 0 skipped as known, 3 with modules not published, 1 failed, 0 beyond"
        self.assertFalse(self.ok(prep(gfx=bad)))
        many = bad.replace("3 with", "%d with" % (G.GFX_SKIP_MAX + 1)).replace("1 failed", "0 failed")
        self.assertFalse(self.ok(prep(gfx=many)))
        self.assertTrue(self.ok(prep(gfx=many), {"prepare_graphics_skipped": (G.GFX_SKIP_MAX + 1, "why")}))

    def test_gta_journal_line_form(self):
        gta = "Pipeline journal: 0 recorded this run; replay built 865 (0 from the pipeline list; 29977.3 ms), skipped 0 known to the driver cache, 541 with modules not published, 0 failed, 0 beyond"
        self.assertFalse(self.ok(prep(gfx=gta)))

    def test_compute_missing_or_unbuilt_fails(self):
        self.assertFalse(self.ok(prep(comp="")))
        self.assertFalse(self.ok(prep(comp="Compute prewarm: 20 requested, 19 built and published (1 ms), 1 dropped (x), 0 failed; 0")))

    def test_archive_pending_and_libraries_fail(self):
        self.assertFalse(self.ok(prep(arch=prep().split("\n")[3].replace("pending 0", "pending 2"))))
        self.assertFalse(self.ok(prep(arch=prep().split("\n")[3].replace("libraries 0", "libraries 3"))))
        self.assertFalse(self.ok(prep(arch="")))

    def test_last_stats_line_counts(self):
        a = prep().split("\n")[3]
        self.assertTrue(self.ok(prep(arch=a.replace("pending 0", "pending 9") + "\n" + a)))

    def test_pending_written_by_a_later_flush_passes(self):
        # v1.4.5 prepare: the last periodic stats line said pending 5, the segment written right after it held those 5
        a = prep().split("\n")[3].replace("pending 0", "pending 5")
        seg = "[kk-archive] segment written (periodic): 5 pipelines, 0.16 MiB, serialize 8.9 ms, reopen 0.1 ms: /x/seg-1.mtl4a"
        self.assertTrue(self.ok(prep(arch=a + "\n" + seg)))
        self.assertFalse(self.ok(prep(arch=a + "\n" + seg.replace(": 5 pipelines", ": 4 pipelines"))))
        self.assertFalse(self.ok(prep(arch=seg + "\n" + a)))                      # a segment BEFORE the stats line does not count
        self.assertTrue(self.ok(prep(arch=a, extra="Close: KosmicKrisp archive flush wrote 5 pipelines in 333 ms (global namespace)")))

    def test_unfinished_prepare_and_incomplete_progress_fail(self):
        self.assertFalse(self.ok(prep(done="")))
        self.assertFalse(self.ok(prep(prog="KYTY_EVENT: prepare-progress frame=0 t=9 phase=compute shaders=100/100 pipelines=57/57 compute=12/20")))
        self.assertFalse(self.ok(prep(extra="prepare: Metal shaders: 40 compiled, 2 failed to compile (x)")))


    def test_failed_warm_start_fails(self):
        # v1.4.8 RC gates: the build folder was gone, so both warm starts died at the first tier-1 miss (rc 1, 2-3 s). The prepare
        # still ended rc 0 and the gate PASSED, and the window helper pipelines (Playroom 4, SAROS 1 + 1 library) that only a warm
        # start builds were compiled live by the next start: zero-live-compile FAIL on two titles.
        w1 = "prepare: warm start 1 of 2: a short normal start builds the window's own helper pipelines (title)"
        w2 = "prepare: warm start 2 of 2: a short normal start builds the window's own helper pipelines (title)"
        bad = "prepare: warning: warm start 1 ended rc=1; the first normal starts may compile a few helper pipelines"
        self.assertTrue(self.ok(prep(extra=w1 + "\n" + w2)))
        self.assertTrue(self.ok(prep()))                                     # --no-warm: no warm start lines at all
        ok, lines = G.judge_prepare(prep(extra=w1 + "\n" + bad))
        self.assertFalse(ok)
        self.assertTrue(any("warm start 1 ended rc=1" in l for l in lines), lines)
        self.assertFalse(self.ok(prep(extra=w1 + "\n" + w2 + "\n" + bad.replace("start 1", "start 2").replace("rc=1", "rc=-15"))))

class GameRun(unittest.TestCase):
    def ok(self, t, allow=None):
        return G.judge_game(t, allow)[0]

    def test_zero_compiles_passes(self):
        self.assertTrue(self.ok(game()))

    def test_each_kind_of_live_compile_fails(self):
        a = game().split("\n")[2]
        self.assertFalse(self.ok(game(shader="Shader precompile: done, 100/100: 12 compiled, 78 reloaded, 10 present, 0 skipped, 0 failed, 1.0 s")))
        self.assertFalse(self.ok(game(arch=a.replace("compiled 0", "compiled 17"))))
        self.assertFalse(self.ok(game(arch=a.replace("libraries 0", "libraries 11"))))
        self.assertFalse(self.ok(game(extra="[kk-metallib] miss ab 1.0 ms (2562 B msl, hits 4 misses 1)")))
        self.assertFalse(self.ok(game(extra="Compute prewarm: 3 requested, 2 built and published (1 ms), 0 dropped (x), 1 failed; 0 requested")))

    def test_library_split_slow_vs_os_cache(self):
        # shiallstages 12-10: 21 libraries in 2 ms = texts an earlier run compiled live (no metallib yet), served by the OS Metal cache;
        # still a FAIL (verdict unchanged), the info line names the split
        a = game().split("\n")[2].replace("libraries 0 (0 slow, 0 ms)", "libraries 21 (3 slow, 40 ms)")
        ok, lines = G.judge_game(game(arch=a))
        self.assertFalse(ok)
        split = [l for l in lines if "libraries from source:" in l]
        self.assertEqual(len(split), 1, lines)
        self.assertIn("3 slow", split[0])
        self.assertIn("18 fast", split[0])
        self.assertIn("40 ms in all", split[0])
        self.assertIn("FAIL: 21 Metal libraries compiled from source (allowed 0)", "\n".join(lines))
        # no libraries: no split line, PASS as before
        ok, lines = G.judge_game(game())
        self.assertTrue(ok)
        self.assertFalse([l for l in lines if "libraries from source:" in l])
        # an allowlisted library count keeps the split line but passes
        ok, lines = G.judge_game(game(arch=a), {"game_libraries_compiled": (21, "test")})
        self.assertTrue(ok, lines)
        self.assertTrue([l for l in lines if "libraries from source:" in l])

    def test_launch_compute_prewarm_is_an_archive_load_not_a_compile(self):
        # v1.4.5 playtest: the launch replay requested and built 170 compute pipelines while KK compiled 0 (all archive hits)
        line = "Compute prewarm: 170 requested, 170 built and published (237.9 ms), 0 dropped (a dispatch built it first), 0 failed; 0 requested ahead"
        self.assertTrue(self.ok(game(extra=line)))
        a = game().split("\n")[2]                                   # a compute pipeline that really compiled is in KK's compiled count
        self.assertFalse(self.ok(game(extra=line, arch=a.replace("compiled 0", "compiled 1"))))
        self.assertIn("compute prewarm requests 170", "\n".join(G.judge_game(game(extra=line))[1]))

    def test_no_launch_or_no_stats_fails(self):
        self.assertFalse(self.ok(game(launch="")))
        self.assertFalse(self.ok(game(arch="")))

    def test_allowlist_covers_exactly_its_count_and_is_printed(self):
        t = game(arch=game().split("\n")[2].replace("compiled 0", "compiled 17"))
        allow = {"game_pipelines_compiled": (17, "outdated binding hashes")}
        self.assertTrue(self.ok(t, allow))
        self.assertFalse(self.ok(t.replace("compiled 17", "compiled 18"), allow))
        out = "\n".join(G.judge_game(t, allow)[1])
        self.assertIn("ALLOWLIST: 1 entries, 17 allowed", out)
        self.assertIn("outdated binding hashes", out)
        self.assertIn("ALLOWLIST: 0 entries", "\n".join(G.judge_game(game())[1]))

    def test_astro_real_gate_b_numbers_fail_without_allowlist(self):    # v145gate_b: 24 shaders, 11 libraries, 17 pipelines compiled
        t = game(shader="Shader precompile: done, 1644/1644: 24 compiled, 1295 reloaded, 325 present, 0 skipped, 0 failed, 0.8 s",
                 arch="[kk-archive] stats (sigterm): libraries 11 (11 slow, 16353 ms), pipelines archive-hit 2931 (9796 ms) compiled 17 (17 slow, 11760 ms), pending 0, x")
        self.assertFalse(self.ok(t))
        self.assertFalse(self.ok(t, {"game_pipelines_compiled": (17, "r")}))

ROW = {"gpu_class": "g16@os27", "route": "hoover_beach", "min_kernels_matched": 68, "min_pairs_matched": 188, "min_compute_used": 19, "min_gfx_used": 73,
       "evidence": "e", "reason": "r"}
GEN = ("prepare: Metal shaders: 75 of 76 verified kernels generated; KosmicKrisp built 68 of the listed kernels in pass 1; GPU class g16@os27, 1 listed for other GPUs only\n"
       "prepare: Metal graphics: 217 of 288 verified vertex+fragment pairs generated; skipped: x 8; GPU class g16@os27, 63 listed for other GPUs only\n")
MATCH = "prepare: Metal shaders: %d of 76 listed kernels and %d of 288 listed pairs match on this Mac (0 + 0 by this Mac's own key, the rest by the canonical key)\n"
COMPILED = "prepare: Metal shaders: 19 compiled, %d failed to compile (KosmicKrisp's own kernel is kept for those)\n"


def overrides(c, g):
    return "".join("[kk-mslinject] override %016x local_size 64 1 1 (KK 32 1 1) 1.3 ms async\n" % i for i in range(c)) + \
        "".join("[kk-mslinject] gfx override %016x/%016x 2.2 ms\n" % (i % 39, i % 39) for i in range(g))


class CustomShaders(unittest.TestCase):
    def prep(self, log, rows=(ROW,), route="hoover_beach"):
        return G.judge_prepare(prep(extra=log), None, list(rows), None, route)

    def test_prepare_at_baseline_passes_and_prints_counts(self):
        ok, lines = self.prep(GEN + MATCH % (68, 188) + COMPILED % 0)
        self.assertTrue(ok)
        out = "\n".join(lines)
        self.assertIn("matched on this Mac: 68 of 76 listed kernels, 188 of 288 listed pairs (GPU class g16@os27)", out)
        self.assertIn(">= 68 kernels, >= 188 pairs", out)

    def test_followed_floor_prints_its_note_on_every_run(self):
        """denyfail1202: a floor lowered after a row pull says so on every prepare and game run; a plain floor prints no note."""
        fol = dict(ROW, min_pairs_matched=177, reason="r. FLOOR FOLLOW 2026-12-02 (denyfail1202, test): pairs matched 188 -> 177")
        ok, lines = self.prep(GEN + MATCH % (68, 177) + COMPILED % 0, rows=(fol,))
        self.assertTrue(ok)
        out = "\n".join(lines)
        self.assertIn("custom shaders floor g16@os27/hoover_beach: FLOOR FOLLOW 2026-12-02 (denyfail1202, test): pairs matched 188 -> 177", out)
        self.assertFalse(self.prep(GEN + MATCH % (68, 176) + COMPILED % 0, rows=(fol,))[0])      # the followed floor still gates
        self.assertNotIn("FLOOR FOLLOW", "\n".join(self.prep(GEN + MATCH % (68, 188) + COMPILED % 0)[1]))
        info, bad, warn = G.custom_game(overrides(19, 73), [fol], "g16@os27", "hoover_beach")
        self.assertEqual(bad, [])
        self.assertTrue([l for l in info if "FLOOR FOLLOW" in l and "188 -> 177" in l])
        self.assertEqual(G.floor_notes([ROW]), [])

    def test_prepare_below_baseline_fails(self):
        self.assertFalse(self.prep(GEN + MATCH % (67, 188))[0])
        self.assertFalse(self.prep(GEN + MATCH % (68, 187))[0])

    def test_prepare_failed_compile_fails(self):
        self.assertFalse(self.prep(GEN + MATCH % (68, 188) + COMPILED % 2)[0])

    def test_prepare_custom_shaders_off_fails_when_baseline_exists(self):    # no Metal shaders line at all
        ok, lines = self.prep("")
        self.assertFalse(ok)
        self.assertIn("custom Metal shaders off?", "\n".join(lines))

    def test_prepare_no_baseline_is_a_warn_not_a_fail(self):
        for rows, route in (((), "hoover_beach"), ((ROW,), "other_route"), ((dict(ROW, gpu_class="g17@os27"),), "hoover_beach")):
            ok, lines = self.prep(GEN + MATCH % (1, 1), rows, route)     # the log's GPU class is g16@os27
            self.assertTrue(ok)
            self.assertIn("WARN: custom shaders: no baseline", "\n".join(lines))

    def test_game_at_baseline_passes_and_prints_counts(self):
        ok, lines = G.judge_game(game(extra=overrides(19, 73)), None, [ROW], None, "hoover_beach")
        self.assertTrue(ok)
        self.assertIn("compute 19 (19 distinct), graphics 73 (39 distinct)", "\n".join(lines))

    def test_game_below_baseline_or_no_overrides_fails(self):
        for c, g in ((18, 73), (19, 72), (0, 0)):
            self.assertFalse(G.judge_game(game(extra=overrides(c, g)), None, [ROW], None, "hoover_beach")[0], (c, g))

    def test_game_no_baseline_warns_only(self):
        for rows, route in (([], None), ([ROW], "other_route")):
            ok, lines = G.judge_game(game(), None, rows, None, route)
            self.assertTrue(ok)
            self.assertIn("WARN: custom shaders: no baseline", "\n".join(lines))

    def test_game_single_class_baseline_applies_without_gpu_argument(self):
        self.assertFalse(G.judge_game(game(), None, [ROW], None, "hoover_beach")[0])

    def test_shipped_baselines_parse_counts_only(self):
        files = glob.glob(os.path.join(G.CUSTOM_DIR, "*.tsv"))
        self.assertTrue(files)
        for f in files:
            rows = G.read_custom(f)
            self.assertTrue(rows, f)
            for line in open(f):                                              # no shader keys / hashes: no 16-hex-digit words
                self.assertIsNone(__import__("re").search(r"\b[0-9a-f]{16}\b", line), f)
        r = G.read_custom(os.path.join(G.CUSTOM_DIR, "PPSA21564.tsv"))[0]
        self.assertEqual((r["gpu_class"], r["route"], r["min_kernels_matched"], r["min_pairs_matched"], r["min_compute_used"], r["min_gfx_used"]),
                         ("g16@os27", "hoover_beach", 64, 177, 19, 73))           # denyfail1202 (2026-12-02): pairs floor followed 188 -> 177; cscapdeny (2026-12-03): kernels 68 -> 64
        self.assertIn("FLOOR FOLLOW 2026-12-02 (denyfail1202", r["reason"])
        self.assertIn("188 -> 177", r["reason"])
        self.assertIn("FLOOR FOLLOW 2026-12-03 (cscapdeny", r["reason"])
        self.assertIn("kernels matched 68 -> 64", r["reason"])
        # ASTRO EU 01.019 (aeushaders2 2026-12-01): one Sky Garden row per class; only g17 (box 3 M5) has measured override use so far
        eu = {r["gpu_class"]: r for r in G.read_custom(os.path.join(G.CUSTOM_DIR, "PPSA21567.tsv"))}
        self.assertEqual(sorted(eu), ["g16@os27", "g17@os27", "g18@os27"])
        # aeucompute2 (2026-12-01): g17 raised by the union run (new compute rows): 106 kernels matched, 21 compute overrides used
        self.assertEqual({c: (r["route"], r["min_kernels_matched"], r["min_pairs_matched"]) for c, r in eu.items()},
                         {"g16@os27": ("underwater_aerial_garden", 101, 52), "g18@os27": ("underwater_aerial_garden", 64, 52),
                          "g17@os27": ("underwater_aerial_garden", 101, 52)})       # cscapdeny (2026-12-03): kernel floors followed the pulled compute rows
        # v1.4.8 (USER OK 12-04 "Yes, lower + resume"): g17set + g18val left 5 matched pair keys and added 2: g17 / g18 pairs 55 -> 52,
        # measured against the RC list of 271 listed pair keys; a list change without a floor review fails here
        keys = {tuple(l.split("\t")[5:7]) for l in open(os.path.join(G.HERE, "..", "..", "games", "PPSA21567", "metal-gfx-pairs.tsv")) if l.startswith("gfx\t")}
        self.assertEqual(len(keys), 271)
        # v1.4.8 g16 (USER push go 12-05, floor to 52 only on a measured laptop prepare): the laptop M4 cold prepare matched 52 of 271
        self.assertIn("FLOOR FOLLOW 2026-12-05 v1.4.8", eu["g16@os27"]["reason"]); self.assertIn("52 of 271 listed pairs match", eu["g16@os27"]["reason"])
        self.assertIn("pairs matched 55 -> 52", eu["g16@os27"]["reason"])
        for c in ("g17@os27", "g18@os27"):
            self.assertIn("USER OK 12-04", eu[c]["reason"]); self.assertIn("7 inexact M5 pairs back to KK", eu[c]["reason"])
            self.assertIn("pairs matched 55 -> 52", eu[c]["reason"])
            self.assertLessEqual(eu[c]["min_pairs_matched"], len(keys))
        # ctlvs (USER OK 2026-12-03 "yes lower the floors"): the 45 pairs the grass-flicker fix dropped deliberately leave every class's pair floor
        for c in eu:
            self.assertIn("USER OK 12-03", eu[c]["reason"]); self.assertIn("45 pairs dropped deliberately", eu[c]["reason"])
        self.assertIn("TO CONFIRM in the laptop smoke", eu["g16@os27"]["reason"])
        for c, old in (("g18@os27", "68 -> 64"), ("g17@os27", "106 -> 101")):
            self.assertIn("FLOOR FOLLOW 2026-12-03 (cscapdeny", eu[c]["reason"])
            self.assertIn("kernels matched " + old, eu[c]["reason"])
        # distinct + tolerance (USER 2026-12-01): graphics use >= 53 (noise band 53..57) AND 22 distinct pairs; compute strict
        # v1.4.7 (ctlvs, USER OK 12-03): g17 re-emitted from the v147rc box-3 prepare + Sky smoke (shadergate.py floors, n=1)
        self.assertEqual((eu["g17@os27"]["min_compute_used"], eu["g17@os27"]["min_gfx_used"]), (20, 4))
        self.assertEqual((eu["g17@os27"]["min_compute_distinct"], eu["g17@os27"]["min_gfx_distinct"]), (20, 3))
        self.assertEqual((eu["g18@os27"]["min_compute_distinct"], eu["g18@os27"]["min_gfx_distinct"]), (None, None))
        # v1.4.7: the g16 row is emitted (shadergate.py floors) from the RC cold prepare + 2 player-path runs, never 0 / 0 again
        # v1.4.8: its use floors follow the 12-03 ctlvs pull (the deferred use part, as g17 above), measured in the laptop M4 Sky Garden smoke
        g16 = eu["g16@os27"]
        self.assertEqual((g16["min_compute_used"], g16["min_gfx_used"], g16["min_compute_distinct"], g16["min_gfx_distinct"]), (20, 14, 20, 12))
        self.assertIn("EMITTED 2026-12-03 by shadergate.py floors", g16["reason"])
        for t in ("FLOOR FOLLOW 2026-12-05 v1.4.8 use (USER OK 12-05", "gfx use 71 -> 14", "distinct 36 -> 12", "ctlvs", "x3_base"):
            self.assertIn(t, g16["reason"])

    def test_distinct_and_tolerance(self):
        """USER 2026-12-01: all baseline distinct pairs must fire AND the use count must reach the low end of the noise band."""
        row = dict(ROW, gpu_class="g17@os27", route="underwater_aerial_garden", min_compute_used=21, min_gfx_used=53,
                   min_compute_distinct=None, min_gfx_distinct=22)

        def gfx(uses, distinct):
            return "".join("[kk-mslinject] gfx override %016x/%016x 2.2 ms\n" % (i % distinct, i % distinct) for i in range(uses))

        def judge(uses, distinct):
            comp = "".join("[kk-mslinject] override %016x local_size 64 1 1 (KK 32 1 1) 1.3 ms async\n" % i for i in range(21))
            return G.judge_game(game(extra=comp + gfx(uses, distinct)), None, [row], None, "underwater_aerial_garden")

        ok, lines = judge(53, 22)                       # 53 uses, all 22 distinct pairs: inside the band
        self.assertTrue(ok, lines)
        self.assertIn(">= 53 graphics (22 distinct)", "\n".join(lines))
        self.assertTrue(judge(57, 22)[0])
        ok, lines = judge(52, 22)                       # below the band
        self.assertFalse(ok)
        self.assertIn("52 graphics overrides used, baseline 53", "\n".join(lines))
        ok, lines = judge(200, 21)                      # one distinct pair missing fails even at a high use count
        self.assertFalse(ok)
        self.assertIn("21 distinct graphics overrides, baseline 22", "\n".join(lines))

    def test_optional_distinct_columns_parse(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.tsv")
            open(p, "w").write("g17@os27\tr\t1\t2\t3\t4\te\tr\t-\t22\n")
            r = G.read_custom(p)[0]
            self.assertEqual((r["min_compute_distinct"], r["min_gfx_distinct"]), (None, 22))
            open(p, "w").write("g17@os27\tr\t1\t2\t3\t4\te\tr\n")          # 8 columns: no distinct floor
            self.assertEqual(G.read_custom(p)[0]["min_gfx_distinct"], None)
            for bad in ("g17@os27\tr\t1\t2\t3\t4\te\tr\tx\t22\n", "g17@os27\tr\t1\t2\t3\t4\te\tr\t1\t2\t3\n"):
                open(p, "w").write(bad)
                with self.assertRaises(ValueError):
                    G.read_custom(p)

    def test_bad_baseline_row_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.tsv")
            for row in ("g16@os27\tr\t1\t2\t3\t4\te\t\n", "g16@os27\tr\tx\t2\t3\t4\te\tr\n", "g16@os27\tr\t1\t2\t3\n"):
                open(p, "w").write(row)
                with self.assertRaises(ValueError):
                    G.read_custom(p)


class EmittedFloors(unittest.TestCase):
    """v1.4.7 (review1203 H4): the 01.019 g16 use floor was 0 / 0 and checked nothing. Floors are emitted from the prepare's matched line and
    the game runs' override events; --release fails a vacuous use floor."""
    PREP = prep(extra=GEN + MATCH % (63, 100) + COMPILED % 0)

    def test_emit_from_prepare_and_runs(self):
        row, errs = G.emit_floor(self.PREP, [game(extra=overrides(19, 57)), game(extra=overrides(19, 53))], "g16@os27", "sky", "ev", "2026-12-03")
        self.assertEqual(errs, [])
        f = row.split("\t")
        self.assertEqual(f[:6] + f[8:], ["g16@os27", "sky", "63", "100", "19", "53", "19", "39"])
        self.assertIn("EMITTED 2026-12-03", f[7]); self.assertIn("n=2", f[7]); self.assertIn("graphics 53..57", f[6])
        with tempfile.TemporaryDirectory() as d:                       # the emitted row parses as a baseline and the runs pass it
            p = os.path.join(d, "x.tsv"); open(p, "w").write(row + "\n")
            rows = G.read_custom(p)
            self.assertTrue(G.judge_game(game(extra=overrides(19, 53)), None, rows, "g16@os27", "sky", True)[0])
            self.assertFalse(G.judge_game(game(extra=overrides(18, 57)), None, rows, "g16@os27", "sky", True)[0])

    def test_emit_refuses_failing_or_empty_inputs(self):
        live = game(arch="[kk-archive] stats (sigterm): libraries 0 (0 slow, 0 ms), pipelines archive-hit 2 (1 ms) compiled 3 (0 slow, 0 ms), pending 0, x",
                    extra=overrides(19, 57))
        for p, gs in ((self.PREP, [live]), (self.PREP, []), (prep(extra=GEN), [game(extra=overrides(1, 1))]), (self.PREP, [game()]),
                      (prep(shader="Shader precompile: done, 100/100: 90 compiled, 0 reloaded, 9 present, 0 skipped, 1 failed, 3.0 s", extra=MATCH % (1, 1)), [game(extra=overrides(1, 1))])):
            row, errs = G.emit_floor(p, gs, "g16@os27", "sky", "ev", "d")
            self.assertIsNone(row); self.assertTrue(errs)
        self.assertTrue(G.emit_floor(self.PREP, [game(extra=overrides(1, 1))], "g17@os27", "sky", "ev", "d")[1])    # prepare ran on g16

    def test_release_fails_a_vacuous_use_floor(self):
        zero = dict(ROW, min_compute_used=0, min_gfx_used=0)
        ok, lines = G.judge_game(game(extra=overrides(19, 57)), None, [zero], "g16@os27", "hoover_beach")
        self.assertTrue(ok); self.assertIn("checks nothing", "\n".join(lines))
        self.assertFalse(G.judge_game(game(extra=overrides(19, 57)), None, [zero], "g16@os27", "hoover_beach", True)[0])
        self.assertTrue(G.judge_game(game(extra=overrides(19, 73)), None, [ROW], "g16@os27", "hoover_beach", True)[0])

    def test_cli_floors(self):
        with tempfile.TemporaryDirectory() as d:
            for n, t in (("p", self.PREP), ("g", game(extra=overrides(2, 3)))):
                os.makedirs(os.path.join(d, n)); open(os.path.join(d, n, "run.out" if n == "g" else "prepare.out"), "w").write(t)
            with redirect_stdout(io.StringIO()) as o:
                rc = G.main(["floors", os.path.join(d, "p"), os.path.join(d, "g"), "--title", "X", "--gpu", "g16@os27", "--route", "r", "--evidence", "e"])
            self.assertEqual(rc, 0); self.assertTrue(o.getvalue().startswith("g16@os27\tr\t63\t100\t2\t3\t"))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(G.main(["floors", os.path.join(d, "p"), "--title", "X"]), 2)


class RunDirInput(unittest.TestCase):
    def test_run_dir_stands_for_run_out_err_and_prepare_out(self):
        with tempfile.TemporaryDirectory() as d:
            rd = os.path.join(d, "cache-prepare"); os.makedirs(rd)
            open(os.path.join(rd, "run.out"), "w").write(prep())
            self.assertEqual(G.expand_run_dirs([rd]), [os.path.join(rd, "run.out")])
            row = os.path.join(d, "PPSA00001.tsv")
            open(row, "w").write("g16@os27\thoover_beach\t68\t188\t0\t0\te\tr\n")
            G.CUSTOM_DIR, keep = d, G.CUSTOM_DIR
            try:
                args = ["prepare", rd, "--title", "PPSA00001", "--route", "hoover_beach", "--gpu", "g16@os27", "--allow", os.path.join(d, "none.tsv")]
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(G.main(args), 1)               # the Metal shaders line is only in the console text: FAIL
                open(os.path.join(rd, "prepare.out"), "w").write(GEN + MATCH % (68, 188) + COMPILED % 0)
                self.assertEqual(G.expand_run_dirs([rd]), [os.path.join(rd, f) for f in ("run.out", "prepare.out")])
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(G.main(args), 0)               # prepare.out next to run.out: the run dir alone is enough
            finally:
                G.CUSTOM_DIR = keep


class Allowlists(unittest.TestCase):
    def test_every_shipped_allowlist_parses_with_reasons(self):
        files = glob.glob(os.path.join(G.ALLOW_DIR, "*.tsv"))
        self.assertTrue(files)
        for f in files:
            # a file without rows is the goal state (zero allowed compiles); what it holds must parse, each row with its reason
            self.assertIsInstance(G.read_allow(f), dict, f)
        self.assertEqual(G.read_allow(os.path.join(G.ALLOW_DIR, "PPSA21564.tsv")), {})   # 2026-11-30: ASTRO needs no exception

    def test_rayman_allowlist_is_the_two_level_start_libraries(self):
        # USER waiver 2026-12-11: 2 small Metal libraries built once at level start on every Rayman level; nothing else, no larger number.
        a = G.read_allow(os.path.join(G.ALLOW_DIR, "PPSA34056.tsv"))
        self.assertEqual({k: v[0] for k, v in a.items()}, {"game_libraries_compiled": 2})
        self.assertIn("USER waiver", a["game_libraries_compiled"][1])
        arch = game().split("\n")[2]
        two = arch.replace("libraries 0", "libraries 2")
        self.assertTrue(G.judge_game(game(arch=two), a)[0])
        self.assertFalse(G.judge_game(game(arch=two), {})[0])
        self.assertFalse(G.judge_game(game(arch=arch.replace("libraries 0", "libraries 3")), a)[0])
        self.assertFalse(G.judge_game(game(arch=arch.replace("compiled 0", "compiled 1")), a)[0])

    def test_saros_allowlist_is_exactly_the_v147_residue(self):
        # USER 2026-12-03: SAROS ships in v1.4.7 with 2 live pipelines / 3 libraries (14 not-published vertex list records + 1
        # utility pipeline in no list); the Kyty fix is v1.4.8. No other kind, no larger number.
        a = G.read_allow(os.path.join(G.ALLOW_DIR, "PPSA07631.tsv"))
        self.assertEqual({k: v[0] for k, v in a.items()}, {"game_pipelines_compiled": 2, "game_libraries_compiled": 3})
        self.assertIn("v1.4.8", a["game_pipelines_compiled"][1])
        arch = game().split("\n")[2]
        sv = arch.replace("compiled 0", "compiled 2").replace("libraries 0", "libraries 3")   # the sv_t1 numbers
        self.assertTrue(G.judge_game(game(arch=sv), a)[0])
        self.assertFalse(G.judge_game(game(arch=sv), {})[0])
        self.assertFalse(G.judge_game(game(arch=sv.replace("compiled 2", "compiled 3")), a)[0])
        self.assertFalse(G.judge_game(game(arch=sv.replace("libraries 3", "libraries 4")), a)[0])

    def test_row_without_reason_or_unknown_kind_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for row in ("game_pipelines_compiled\t3\t\n", "game_pipelines_compiled\t3\n", "bogus\t1\twhy\n", "game_pipelines_compiled\tx\twhy\n"):
                p = os.path.join(d, "a.tsv")
                open(p, "w").write(row)
                with self.assertRaises(ValueError):
                    G.read_allow(p)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "run.out")
            open(p, "w").write(game())
            self.assertEqual(G.main(["game", p]), 0)
            open(p, "w").write(game(launch=""))
            self.assertEqual(G.main(["game", p]), 1)
            self.assertEqual(G.main(["game", os.path.join(d, "none")]), 2)
            self.assertEqual(G.main([]), 2)


class Pad(unittest.TestCase):
    def test_kyty_route_passes_on_its_own_lines(self):
        t = "[pad] kyty-host: scripted pad on port 0 (81 events)\nNPS5_PAD_LOG=1\nkyty-host script: press cross\n"
        self.assertEqual(P.judge(t)[:2], (True, "kyty"))

    def test_kyty_route_without_astro_lines_is_not_a_failure(self):
        self.assertTrue(P.judge("[pad] kyty-host: scripted pad on port 0 (81 events)")[0])

    def test_kyty_pad_log_without_consumed_lines_fails(self):
        self.assertFalse(P.judge("[pad] kyty-host: scripted pad on port 0 (81 events)\nNPS5_PAD_LOG=1\n")[0])
        self.assertFalse(P.judge("[pad] kyty-host: scripted pad on port 0 (0 events)")[0])

    def test_astro_route(self):
        att = "ASTROHYBRID_PAD_VIRTUAL: virtual ps5 pad attached\n"
        good = att + "[pad] motion status: live=yes sdl_queued=3 unrouted=0\n"
        self.assertEqual(P.judge(good)[:2], (True, "astro"))
        self.assertFalse(P.judge(att + "[pad] motion status: live=yes sdl_queued=3 unrouted=2\n")[0])
        self.assertFalse(P.judge(att + "[pad] motion status: live=no sdl_queued=3 unrouted=0\n")[0])

    def test_no_evidence_fails(self):
        self.assertEqual(P.judge("nothing")[:2], (False, "unknown"))


if __name__ == "__main__":
    unittest.main()
