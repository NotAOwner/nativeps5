#!/usr/bin/env python3
"""Fixture tests for games/game.py. Synthetic profiles are written to a temp dir; no real title is read."""
import importlib.util, os, re, sys, tempfile, unittest, io, contextlib
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("game", os.path.join(HERE, "..", "games", "game.py"))
game = importlib.util.module_from_spec(spec); spec.loader.exec_module(game)

GAME = """# fixture
title_id\tPPSA00001
name\tFixture Game
build\t01.001\teboot=0123456789abcdef\tsize=10
build\t01.002\teboot=fedcba9876543210
package\t01.001
gpu\tkyty
env\tA_ALL=1
env\tA_KYTY=1\tgpu=kyty\twhy
env\tA_ANY=1\tgpu=anyps5
env\tA_OLD=1\tbuild=01.001
env\tA_NEW=1\tbuild=01.002
env\tA_SCENE=1\tscene=hoover
env\tA_LVL=1\tscene=level:*
env\tA_PERF=1\tclass=perf
env\tA_ALL=2\tgpu=kyty
env_forbidden\tBAD_VAR=on\tkills the machine
lineage\tbase\trecomp=abc1234\tshift=0x0\nmarker\tworldmap\topen:levels/worldmap/
direct_mem_mib\t1024
stage\tS3
fact.note\tanything at all
"""
SCENES = """title\t-\t-\tmarker:worldmap\t90\tnew\tTitle
hoover\t-skipIntro -lvl hoover\tplay.vpad\tscene:hoover\t120/180\tnew\tLevel
level:*\t-skipIntro -lvl {name}\t20000:tap=cross\tscene:{name}\t150/180\tnew\tAny level
"""


# ASTRO BOT: PPSA21564 (01.007) and its EU package build PPSA21567 (01.019) are one game with two profiles; the
# ASTRO-only words and rows belong to both.
ASTRO_IDS = ("PPSA21564", "PPSA21567")


def make(root, tid="PPSA00001", game_tsv=GAME, scenes=SCENES, extra=None):
    d = os.path.join(root, tid); os.makedirs(os.path.join(d, "pad"), exist_ok=True)
    open(os.path.join(d, "game.tsv"), "w").write(game_tsv)
    if scenes is not None: open(os.path.join(d, "scenes.tsv"), "w").write(scenes)
    open(os.path.join(d, "pad", "play.vpad"), "w").write("0:tap=cross\n")
    for k, v in (extra or {}).items(): open(os.path.join(d, k), "w").write(v)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.schema = game.load_schema()
    def tearDown(self): self.tmp.cleanup()
    def prof(self, **kw):
        return game.Profile(make(self.root, **kw))
    def check(self, **kw):
        p = self.prof(**kw); return game.check_profile(p, self.schema)
    def has(self, msgs, text): return any(text in m for m in msgs)


class CheckTests(Base):
    def test_valid(self):
        errs, warns = self.check()
        self.assertEqual(errs, [])

    def test_kyplst_needs_cache_title_id(self):
        # a Kyty kyplst cache without the cache title id env row: the list is never replayed (warned)
        _, warns = self.check(game_tsv=GAME + "cache\tkind=kyplst\tdir=player\n")
        self.assertTrue(self.has(warns, "ASTROHYBRID_CACHE_TITLE_ID=PPSA00001"), warns)
        _, warns = self.check(game_tsv=GAME + "cache\tkind=kyplst\tdir=player\nenv\tASTROHYBRID_CACHE_TITLE_ID=PPSA00001\tgpu=kyty\n")
        self.assertFalse(self.has(warns, "ASTROHYBRID_CACHE_TITLE_ID"), warns)
        _, warns = self.check(game_tsv=GAME + "cache\tkind=journal\tdir=player\n")
        self.assertFalse(self.has(warns, "ASTROHYBRID_CACHE_TITLE_ID"), warns)
        _, warns = self.check(game_tsv=GAME.replace("gpu\tkyty", "gpu\tanyps5") + "cache\tkind=kyplst\n")
        self.assertFalse(self.has(warns, "ASTROHYBRID_CACHE_TITLE_ID"), warns)

    def test_cache_kinds(self):
        # uewarmC: kind=journal is valid (with dir=player), kind=foo is still refused
        for row, ok in (("cache\tkind=journal\n", True), ("cache\tkind=kyplst\tdir=player\tlimit_mb=448\n", True), ("cache\tkind=none\n", True),
                        ("cache\tkind=foo\n", False), ("cache\tkind=journal\tdir=elsewhere\n", False)):
            errs, _ = self.check(game_tsv=GAME + row)
            self.assertEqual(errs == [], ok, (row, errs))

    def test_cache_cap_mb(self):
        # finallive (v1.4.9): the title's own driver cache cap, 1024..3584 decimal
        for row, ok in (("cache\tkind=kyplst\tlimit_mb=1344\tcap_mb=1536\n", True), ("cache\tkind=kyplst\tcap_mb=3584\n", True),
                        ("cache\tkind=kyplst\tcap_mb=512\n", False), ("cache\tkind=kyplst\tcap_mb=4096\n", False),
                        ("cache\tkind=kyplst\tcap_mb=1.5g\n", False), ("cache\tkind=kyplst\tcapmb=1536\n", False)):
            errs, _ = self.check(game_tsv=GAME + row)
            self.assertEqual(errs == [], ok, (row, errs))

    UE5 = "ue5\tdecoder=0x926510\tfp=1f82e44a65371db3\tabi=oodlelz14\n"
    UE5C = "cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.001\tlimit_mb=448\n"
    UE5ENV = ("env\tNPS5_UECVAR_SET=g.TimeoutForBlockOnRenderFence=1800000\t-\tfence\n" "env\tNPS5_UECVAR_SET_FOR=100000\t-\tkeep applied\n"
              "env_required\tNPS5_UECVAR_LIST\tthe cvar list\n")

    def test_ue5_rows(self):
        # synthetic values only; the schema accepts a good pair and refuses every malformed or half-present one
        ok = ((self.UE5C + self.UE5 + self.UE5ENV, True), (self.UE5C, False), (self.UE5, False),
              ("cache\tkind=kyplst\tcode=ue5\n" + self.UE5, False), ("cache\tkind=journal\tdir=player\tcode=ue5\n" + self.UE5, False),
              (self.UE5C + "cache\tkind=none\n", False),
              (self.UE5C + self.UE5.replace("0x926510", "926510"), False), (self.UE5C + self.UE5.replace("1f82e44a65371db3", "1f82e4"), False),
              (self.UE5C + self.UE5.replace("oodlelz14", "oodle"), False), (self.UE5C + "ue5\tdecoder=0x1\tfp=1f82e44a65371db3\n", False),
              (self.UE5C + self.UE5 + self.UE5, False), (self.UE5C.replace("code=ue5", "code=ue4") + self.UE5, False))
        for rows, good in ok:
            errs, _ = self.check(game_tsv=GAME + rows)
            self.assertEqual(errs == [], good, (rows, errs))

    def test_ue5_title_rows_with_the_fence_cvar_and_launch_knob(self):
        # T1/T5: the per-version knobs are data rows; a new UE 5.x needs only these (cvar row and decoder row), no code
        rows = self.UE5C + self.UE5 + self.UE5ENV
        errs, _ = self.check(game_tsv=GAME + rows)
        self.assertEqual(errs, [])
        p = self.prof(game_tsv=GAME + rows)
        self.assertIn("NPS5_UECVAR_SET=g.TimeoutForBlockOnRenderFence=1800000", [r[0] for r in p.get("env")])

    def test_ue5_needs_the_cvar_machinery_and_a_build(self):
        # ue5fix M2/m7: code=ue5 must carry the fence cvar, SET_FOR and the cvar-list requirement; app_ver names a build; no repeated words
        base = self.UE5C + self.UE5
        fence, setfor, lst = self.UE5ENV.splitlines(keepends=True)
        for what, rows, msg in (("no fence", base + setfor + lst, "TimeoutForBlockOnRenderFence"), ("no SET_FOR", base + fence + lst, "NPS5_UECVAR_SET_FOR=<seconds>"),   # unit is seconds (ue5fix2 n-n3)
                                ("no list", base + fence + setfor, "NPS5_UECVAR_LIST"),
                                ("no app_ver", self.UE5C.replace("app_ver=01.001\t", "") + self.UE5 + self.UE5ENV, "app_ver"),
                                ("app_ver not a build", self.UE5C.replace("01.001", "09.009") + self.UE5 + self.UE5ENV, "not a build row"),
                                ("not the package", self.UE5C.replace("01.001", "01.002") + self.UE5 + self.UE5ENV, "package version"),
                                ("repeated word", self.UE5C.replace("limit_mb=448", "limit_mb=448\tcode=ue5") + self.UE5 + self.UE5ENV, "repeats a word")):
            errs, _ = self.check(game_tsv=GAME + rows)
            self.assertTrue(self.has(errs, msg), (what, errs))
        self.assertEqual(self.check(game_tsv=GAME + base + self.UE5ENV)[0], [])
        # ue5fix2 n-n2: env_advised satisfies the list rule too (a title that must run without the list)
        self.assertEqual(self.check(game_tsv=GAME + base + fence + setfor + lst.replace("env_required", "env_advised"))[0], [])

    def test_shipped_ue5_profiles_carry_the_cvar_machinery(self):
        for tid in ("PPSA07631", "PPSA24096"):
            p = game.Profile(os.path.join(game.REPO, "games", tid))
            envs = [r[0] for r in p.get("env")]
            self.assertTrue([e for e in envs if e.startswith("NPS5_UECVAR_SET=") and "g.TimeoutForBlockOnRenderFence=" in e], tid)
            self.assertTrue([e for e in envs if e.startswith("NPS5_UECVAR_SET_FOR=")], tid)
            self.assertIn("NPS5_UECVAR_LIST", [r[0] for r in p.get("env_required") + p.get("env_advised")], tid)
            self.assertEqual(game.check_profile(p, self.schema)[0], [], tid)
        self.assertIn("NPS5_UECVAR_LIST", [r[0] for r in game.Profile(os.path.join(game.REPO, "games", "PPSA24096")).get("env_advised")])

    def test_cronos_cache_row_is_the_journal_cache_until_a_list_ships(self):
        # M3 (decision: keep): Cronos is a code=ue5 journal cache (kyplst + dir=player), not kind=none; its footprint is a WP8 check
        c = game.Profile(os.path.join(game.REPO, "games", "PPSA24096"))
        self.assertEqual(c.one("cache"), "kind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.010.000\tlimit_mb=896")
        self.assertFalse(os.path.exists(os.path.join(game.REPO, "games", "PPSA24096", "pipelines.kyplst")))

    def test_saros_cache_rows(self):
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA07631"))
        self.assertEqual(p.one("cache"), "kind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.005.002\tlimit_mb=896")
        self.assertEqual(p.one("ue5"), "decoder=0x924e80\tfp=1f82e44a65371db3\tabi=oodlelz14")
        self.assertTrue([r for r in p.get("env") if r[0].startswith("NPS5_UECVAR_SET=") and "g.TimeoutForBlockOnRenderFence=1800000" in r[0]])
        c = game.Profile(os.path.join(game.REPO, "games", "PPSA24096"))
        self.assertEqual(c.one("ue5"), "decoder=0x6ea51c0\tfp=de94b558d54b8f29\tabi=oodlelz14")
        self.assertIn("NPS5_UECVAR_SET=g.TimeoutForBlockOnRenderFence=1800000", [r[0] for r in c.get("env")])
        rows = {r[0] for r in p.get("env")}
        for w in ("ASTROHYBRID_CACHE_TITLE_ID=PPSA07631", "KYTY_PIPELINE_CACHE_SAVE_INTERVAL_S=300", "KYTY_PIPELINE_CACHE_SAVE_QUIET_S=5",
                  "KYTY_PIPELINE_CACHE_SAVE_MIN_NEW=64", "KYTY_PIPELINE_CACHE_SAVE_ON_TERM=1"):
            self.assertIn(w, rows)
        self.assertFalse([w for w in rows if w.startswith("KK_METAL_CACHE_ID")])

    def test_missing_required(self):
        errs, _ = self.check(game_tsv=GAME.replace("gpu\tkyty\n", ""))
        self.assertTrue(self.has(errs, "missing required key 'gpu'"))

    def test_unknown_key(self):
        errs, _ = self.check(game_tsv=GAME + "mystery\t1\n")
        self.assertTrue(self.has(errs, "unknown key 'mystery'"))

    def test_bad_types(self):
        for line, msg in (("direct_mem_mib\tabc\n", "decimal"), ("window\t1920\n", "<width>x<height>"),
                          ("guest_bias\t10\n", "hex"), ("stage\tS9\n", "S0..S8"), ("gpu_profile_ban\tmaybe\n", "on|off")):
            errs, _ = self.check(game_tsv=GAME + line)
            self.assertTrue(self.has(errs, msg), (line, errs))
        errs, _ = self.check(game_tsv=GAME.replace("eboot=0123456789abcdef", "eboot=xyz"))
        self.assertTrue(self.has(errs, "eboot"))

    def test_two_builds_of_one_version(self):
        # a re-packaged package of the same content version (patched eboot, other canonical ID) is its own row with the same version
        two = GAME.replace("build\t01.002\teboot=fedcba9876543210\n",
                           "build\t01.002\teboot=fedcba9876543210\n"
                           "build\t01.001\teboot=aaaaaaaaaaaaaaaa\tcanon=1111111111111111\n").replace(
                           "eboot=0123456789abcdef\tsize=10", "eboot=0123456789abcdef\tcanon=2222222222222222\tsize=10")
        errs, _ = self.check(game_tsv=two)
        self.assertFalse(self.has(errs, "duplicate build version"), errs)
        p = self.prof(game_tsv=two)
        self.assertEqual(game.resolve_build(p, "aaaaaaaa"), ("01.001", "aaaaaaaaaaaaaaaa"))
        self.assertEqual(game.resolve_build(p, None), ("01.001", "0123456789abcdef"))      # the package version names the first row
        d1 = {k: v for k, v, _ in game.compose_env(p)}; d2 = {k: v for k, v, _ in game.compose_env(p, build="aaaaaaaa")}
        self.assertEqual(d1, d2); self.assertIn("A_OLD", d2); self.assertNotIn("A_NEW", d2)  # build=<version> rows cover both builds
        no_canon = two.replace("\tcanon=1111111111111111", "")
        errs, _ = self.check(game_tsv=no_canon)
        self.assertTrue(self.has(errs, "duplicate build version 01.001"), errs)
        same_eboot = two.replace("eboot=aaaaaaaaaaaaaaaa", "eboot=0123456789abcdef")
        errs, _ = self.check(game_tsv=same_eboot)
        self.assertTrue(self.has(errs, "duplicate build version 01.001"), errs)
        errs, _ = self.check(game_tsv=GAME.replace("build\t01.002", "build\t01.001").replace("package\t01.001", "package\t01.001"))
        self.assertTrue(self.has(errs, "duplicate build version"), errs)                   # rows without canon= stay one per version

    def test_duplicate_single_key(self):
        errs, _ = self.check(game_tsv=GAME + "name\tSecond\n")
        self.assertTrue(self.has(errs, "may appear once"))

    def test_bad_condition(self):
        errs, _ = self.check(game_tsv=GAME + "env\tX=1\tmoon=full\n")
        self.assertTrue(self.has(errs, "bad condition"))
        errs, _ = self.check(game_tsv=GAME + "env\tX=1\tgpu=vulkan\n")
        self.assertTrue(self.has(errs, "gpu= must be"))

    def test_absolute_path_rejected(self):
        errs, _ = self.check(game_tsv=GAME + "fact.where\t/Users/someone/dump\n")
        self.assertTrue(self.has(errs, "absolute"))
        errs, _ = self.check(game_tsv=GAME + "preset\t/etc/x.env\n")
        self.assertTrue(self.has(errs, "relative"))

    def test_env_row_hits_forbidden(self):
        errs, _ = self.check(game_tsv=GAME + "env\tBAD_VAR=on\n")
        self.assertTrue(self.has(errs, "refused by env_forbidden"))

    def test_mem_limit_refused(self):
        errs, _ = self.check(game_tsv=GAME + "env\tNPS5_SELF_MEM_LIMIT_MB=24000\n")
        self.assertTrue(self.has(errs, "18944"))

    def test_title_id_folder_mismatch_and_package(self):
        errs, _ = self.check(game_tsv=GAME.replace("title_id\tPPSA00001", "title_id\tPPSA00002").replace("package\t01.001", "package\t09.9"))
        self.assertTrue(self.has(errs, "does not match folder"))
        self.assertTrue(self.has(errs, "package 09.9"))

    def test_scene_checks(self):
        errs, _ = self.check(scenes="hoover\t-\tmissing.vpad\tscene:hoover\t90\tnew\tx\n")
        self.assertTrue(self.has(errs, "pad file pad/missing.vpad"))
        errs, _ = self.check(scenes="a\t-\t-\tmarker:nope\t90\tnew\tx\n")
        self.assertTrue(self.has(errs, "marker 'nope'"))
        errs, _ = self.check(scenes="a\t-\t-\tsometime\t90\tnew\tx\n")
        self.assertTrue(self.has(errs, "bad until"))
        errs, _ = self.check(scenes="a\t/Users/x/a\t-\tpic\t90\tnew\tx\n")
        self.assertTrue(self.has(errs, "absolute"))

    def test_bench_smoke_scene_reference(self):
        bench = "b1\thoover\tmarker:worldmap+15\tperf\tok\nb2\tgone\tmarker:worldmap+15\tperf\tbad\nb3\tlevel:ice\t5s..9s\tperf\ttemplate\n"
        errs, _ = self.check(extra={"bench.tsv": bench})
        self.assertEqual(len([e for e in errs if "bench.tsv" in e]), 1)
        self.assertTrue(self.has(errs, "scene 'gone' is not defined"))
        errs, _ = self.check(extra={"bench.tsv": "b1\thoover\tmarker:worldmap+15\tperf\tok\n", "smoke.tsv": "s1\ttitle\tquick\tmarker:worldmap@60\t18000\t500\tok\n"})
        self.assertEqual(errs, [])

    def test_stage_evidence(self):
        errs, _ = self.check(game_tsv=GAME.replace("stage\tS3", "stage\tS8"))
        for need in ("bench.tsv missing", "smoke.tsv missing", "no full row"):
            self.assertTrue(self.has(errs, need), need)

    def test_patches_builds_cross_check(self):
        errs, _ = self.check(extra={"patches.py": "BUILDS = {'01.001': '0123456789abcdef', '03.1': 'aaaaaaaaaaaaaaaa'}\ndef main():\n    pass\n"})
        self.assertTrue(self.has(errs, "BUILDS version 03.1"))
        errs, _ = self.check(extra={"patches.py": "BUILDS = {'01.001': 'ffffffffffffffff'}\n"})
        self.assertTrue(self.has(errs, "differs"))
        for bad in ("''", "'0123'", "5"):           # an empty or short prefix is a prefix of every build ID
            errs, _ = self.check(extra={"patches.py": "BUILDS = {'01.001': %s}\n" % bad})
            self.assertTrue(self.has(errs, "at least 16 lowercase hex"), bad)
        errs, _ = self.check(extra={"patches.py": "BUILDS = [1]\n"}); self.assertTrue(self.has(errs, "cannot parse"))

    def test_smoke_reach_is_an_until_spec(self):
        for bad, need in (("nonsense@60", "bad reach target"), ("marker:nomarker@60", "is not defined"), ("marker:worldmap@0", "at least 1")):
            errs, _ = self.check(extra={"smoke.tsv": "s1\ttitle\tquick\t%s\t18000\t500\tok\n" % bad})
            self.assertTrue(self.has(errs, need), bad)

    def test_validated_rows_are_checked(self):
        ok = "# c\nfull\tkyty=329f43a6 kk=8110779 ps5recomp=ce4c7dd lineage=kyty6+dr date=2026-11-17 class=m4pro-24g machine=Mac16,8 macos=26.6.2\n" \
             "quick\tanyps5=abcdef1 kk=0123456789+89abcdef ps5recomp=ce4c7dd date=2026-11-17\n"
        errs, _ = self.check(extra={"validated.tsv": ok}); self.assertEqual(errs, [])
        for bad, need in (("full kyty=1234567 kk=1234567 ps5recomp=1234567 date=2026-11-17\n", "needs <quick|full>"),
                          ("fast\tkyty=1234567 kk=1234567 ps5recomp=1234567 date=2026-11-17\n", "needs <quick|full>"),
                          ("full\tkk=1234567 ps5recomp=1234567 date=2026-11-17\n", "exactly one of"),
                          ("full\tkyty=1234567 anyps5=1234567 kk=1234567 ps5recomp=1234567 date=2026-11-17\n", "exactly one of"),
                          ("full\tkyty=unknown kk=1234567 ps5recomp=1234567 date=2026-11-17\n", "must be commits"),
                          ("full\tkyty=1234567 kk=1234567 ps5recomp=1234567 date=yesterday\n", "date=")):
            errs, _ = self.check(extra={"validated.tsv": bad}); self.assertTrue(self.has(errs, need), bad)


class EnvTests(Base):
    def env(self, **kw):
        p = self.prof(); d = {k: v for k, v, _ in game.compose_env(p, **kw)}; return d

    def test_layers_and_defaults(self):
        d = self.env()
        self.assertEqual(d["NPS5_TITLE_ID"], "PPSA00001"); self.assertEqual(d["PS4_DIRECT_MEM_SIZE"], "1024m")
        self.assertEqual(d["A_ALL"], "2"); self.assertIn("A_KYTY", d); self.assertNotIn("A_ANY", d)
        self.assertIn("A_OLD", d); self.assertNotIn("A_NEW", d)          # package build 01.001
        self.assertNotIn("A_SCENE", d); self.assertNotIn("A_PERF", d)    # inputs not given

    def test_gpu_build_scene_class(self):
        d = self.env(gpu="anyps5"); self.assertIn("A_ANY", d); self.assertNotIn("A_KYTY", d); self.assertEqual(d["A_ALL"], "1")
        d = self.env(build="01.002"); self.assertIn("A_NEW", d); self.assertNotIn("A_OLD", d)
        d = self.env(build="fedcba98"); self.assertIn("A_NEW", d)       # eboot prefix
        d = self.env(scene="hoover"); self.assertIn("A_SCENE", d); self.assertNotIn("A_LVL", d)
        d = self.env(scene="level:ice"); self.assertIn("A_LVL", d); self.assertNotIn("A_SCENE", d)
        d = self.env(cls="perf"); self.assertIn("A_PERF", d)

    def test_errors(self):
        p = self.prof()
        with self.assertRaises(game.Err): game.compose_env(p, scene="nope")
        with self.assertRaises(game.Err): game.compose_env(p, build="77.7")

    def test_forbidden_exit_78(self):
        p = self.prof(game_tsv=GAME + "env\tBAD_VAR=on\n")
        with self.assertRaises(game.Err) as c: game.compose_env(p)
        self.assertEqual(c.exception.code, 78)
        p = self.prof(game_tsv=GAME + "env\tBAD_VAR=off\n")      # other value is fine
        game.compose_env(p)
        p = self.prof(game_tsv=GAME.replace("BAD_VAR=on", "BAD_VAR") + "env\tBAD_VAR=whatever\n")  # key-only rule
        with self.assertRaises(game.Err) as c: game.compose_env(p)
        self.assertEqual(c.exception.code, 78)

    def test_mem_limit_78(self):
        p = self.prof(game_tsv=GAME + "env\tNPS5_SELF_MEM_LIMIT_MB=30000\n")
        with self.assertRaises(game.Err) as c: game.compose_env(p)
        self.assertEqual(c.exception.code, 78)

    def test_preset_and_framerate_block(self):
        extra = GAME + "preset\ttitles/kyty-preset.env\nframerate_block\t0x10\tbuild=01.002\nframerate_block\t0x20\tbuild=01.001\n"
        p = self.prof(game_tsv=extra); d = {k: v for k, v, _ in game.compose_env(p)}
        self.assertEqual(d["NPS5_FRAMERATE_BLOCK"], "0x20")
        self.assertIn("KYTY_PIPELINE_JOURNAL", d) if os.path.isfile(os.path.join(game.REPO, "titles/kyty-preset.env")) else None


class PresetFastFirstTests(unittest.TestCase):
    """v1.4.5: pipeline fast-first is off in the shipped Kyty preset (no measured gain on KosmicKrisp; crashed Sparta)."""
    def preset_words(self):
        txt = open(os.path.join(game.REPO, "titles", "kyty-preset.env")).read()
        return [w for w in txt.split() if w.startswith("KYTY_PIPELINE_FAST_FIRST=")]

    def test_fast_first_default_off(self):
        self.assertEqual(self.preset_words(), ["KYTY_PIPELINE_FAST_FIRST=0"])

    def test_no_title_profile_turns_it_back_on(self):
        for tid in os.listdir(os.path.join(game.REPO, "games")):
            f = os.path.join(game.REPO, "games", tid, "game.tsv")
            if os.path.isfile(f):
                self.assertNotIn("KYTY_PIPELINE_FAST_FIRST=1", open(f).read(), tid)


class SarosShaderGateTests(unittest.TestCase):
    """sarosset 2026-12-03: the shader gate proves 0 live driver compiles from the "[kk-archive] stats" line; a SAROS run ends at its
    --secs (SIGTERM, no exit line), so the profile asks for the periodic line like the ASTRO profiles do."""

    def test_saros_prints_the_driver_stats_line(self):
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA07631"))
        rows = [r for r in p.get("env") if r and r[0] == "KK_COMPILE_STATS=10"]
        self.assertEqual(len(rows), 1); self.assertIn("gpu=kyty", rows[0][1])


class SarosMemoryBundleTests(unittest.TestCase):
    """sarosmem 2026-12-03: SAROS (PPSA07631) carries the memory bundle measured on it (box 3, 150 s at a flat 16.4 GB under the
    17408 MiB guard instead of the guard exit after the prologue movie); Kyty only, alias trim stays off (it crashed this title)."""
    BUNDLE = {"MallocLargeCache": "0", "KYTY_TEXTURE_STAGING_MB": "64", "KYTY_TEXTURE_RESIDENT_TRIM": "1", "KYTY_TEX_MIP_SKIP": "2",
              "KYTY_MEMTRIM_BIG_WIDTH": "2400"}

    def compose(self, gpu):
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA07631"))
        return {k: v for k, v, _ in game.compose_env(p, gpu=gpu)}

    def test_bundle_on_kyty(self):
        d = self.compose("kyty")
        for k, v in self.BUNDLE.items():
            self.assertEqual(d.get(k), v, k)
        # MIP_SKIP is inert without the resident trim: they ship as a pair
        self.assertEqual(d["KYTY_TEXTURE_RESIDENT_TRIM"], "1")
        self.assertEqual(d["NPS5_SELF_MEM_LIMIT_MB"], "18432")   # USER-raised 12-03 (SAROS only); never above that by an agent

    def test_alias_trim_and_unsafe_memtrim_off(self):
        d = self.compose("kyty")
        self.assertNotIn("NPS5_KYTY_ALIAS_TRIM_MS", d)
        self.assertNotIn("KYTY_BDA_PAGETABLE_MB", d)              # playbook row 183: unsafe on UE titles

    def test_bundle_not_on_anyps5(self):
        d = self.compose("anyps5")
        for k in self.BUNDLE:
            self.assertNotIn(k, d, k)

    def test_bundle_words_registered(self):
        reg = {l.split("\t")[0] for l in open(os.path.join(game.REPO, "docs", "env_switches.tsv")).read().splitlines()}
        for k in self.BUNDLE:
            if k != "MallocLargeCache":   # a libmalloc word, not one of ours
                self.assertIn(k, reg, k)


class SpartaCronosProfileTests(unittest.TestCase):
    """v1.4.5 ships Sons of Sparta (PPSA28997) and Cronos (PPSA24096): the entries parse, compose on the Kyty preset
    (the env_forbidden counter-heap timestamps are overridden) and keep fast-first off."""
    def compose(self, tid):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p)}

    def test_both_compose_with_forbidden_word_overridden(self):
        for tid in ("PPSA28997", "PPSA24096"):
            d = self.compose(tid)
            self.assertEqual(d["KYTY_EOP_TIMESTAMPS"], "cbtime", tid)
            self.assertEqual(d["KYTY_PIPELINE_FAST_FIRST"], "0", tid)

    def test_sparta_switches_registered(self):
        reg = {l.split("\t")[0] for l in open(os.path.join(game.REPO, "docs", "env_switches.tsv")).read().splitlines()}
        d = self.compose("PPSA28997")
        for k in ("NPS5_WINDOW_TITLE_NAME", "NPS5_SELF_MEM_LIMIT_MB", "KYTY_PIPELINE_FAST_FIRST", "KYTY_EOP_TIMESTAMPS", "NPS5_VQ_RESERVED_UNCOMMITTED", "NPS5_PRX_ENTRY_ARGS", "NPS5_PTHREAD_ATTR_REAL", "NPS5_UMTX_OP", "NPS5_SAVEDATA_PREPARE_RW", "NPS5_AVPLAYER_UNITY", "NPS5_ACM_CONTEXT_OK"):
            self.assertIn(k, d)
            self.assertIn(k, reg, k)

    def test_sparta_cache_row_is_the_journal_cache(self):
        # kind=none kept no cache between launches (every start recompiled); journal = stable per-player dir
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA28997"))
        self.assertEqual((p.one("cache", "") or "").split(), ["kind=journal"])

    def test_sparta_pad_script_has_no_semicolon_in_comments(self):
        # a ';' inside a vpad comment made the pad parser reject the whole script (v1.4.4)
        for f in os.listdir(os.path.join(game.REPO, "games", "PPSA28997", "pad")):
            for line in open(os.path.join(game.REPO, "games", "PPSA28997", "pad", f)).read().splitlines():
                if line.lstrip().startswith("#"):
                    self.assertNotIn(";", line, f)


class AstroProfileTests(unittest.TestCase):
    """The shipped ASTRO BOT profile (real file): the v1.4 depth-compression word is on for Kyty only and a later --env row can switch it off."""
    def compose(self, **kw):
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA21564"))
        return {k: v for k, v, _ in game.compose_env(p, **kw)}

    def test_depth_feedback_usage_off_for_kyty_only(self):
        self.assertEqual(self.compose(gpu="kyty")["KYTY_DEPTH_FEEDBACK_USAGE"], "0")
        self.assertNotIn("KYTY_DEPTH_FEEDBACK_USAGE", self.compose(gpu="anyps5"))

    def test_best_run_words_not_in_the_profile(self):
        d = self.compose(gpu="kyty")
        for k in ("KYTY_MEMTRIM_BIG_WIDTH", "KYTY_FLIGHTREC", "NPS5_QOS_LOG"):   # test-rig words stay out of the shipped env
            self.assertNotIn(k, d)
        self.assertEqual(d["NPS5_QOS_GPU"], "rt")


class PlayroomListTests(unittest.TestCase):
    """playroom (2026-12-03): PPSA01325 ships a kyplst cache: the upstream KytyPS5 list (Jetsku 1dcc839f, 732 pipelines) + the harvested
    play sessions, rebound (prlvl: 462 pipelines).
    The row is in that profile only; the list's .verified record must name these exact bytes and the profile's version."""
    D = os.path.join(game.REPO, "games", "PPSA01325")

    def row(self, tid):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return p.one("cache", "")

    def test_cache_row_is_kyplst_for_this_title(self):
        words = self.row("PPSA01325").split("\t")
        self.assertEqual(words[0], "kind=kyplst")
        self.assertIn("app_ver=01.905.000", words)

    def test_verified_record_matches_the_list(self):
        import hashlib
        data = open(os.path.join(self.D, "pipelines.kyplst"), "rb").read()
        rec = dict(l.split("=", 1) for l in open(os.path.join(self.D, "pipelines.kyplst.verified")).read().splitlines() if "=" in l and not l.startswith("#"))
        self.assertEqual(rec["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(rec["result"], "verify: no shader code in the list")
        self.assertEqual(rec["title"], "PPSA01325 01.905.000")
        self.assertEqual(data[:7], b"KYPLST1")

    def test_synthetic_profile_without_the_row_has_no_list(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "PPSA00001"))
            open(os.path.join(d, "PPSA00001", "game.tsv"), "w").write("title_id\tPPSA00001\nname\tFixture\ncache\tkind=journal\tdir=player\n")
            self.assertEqual(game.Profile(os.path.join(d, "PPSA00001")).one("cache", "").split("\t")[0], "kind=journal")


class PlayroomPhysClampTests(unittest.TestCase):
    """prphys (2026-12-04): PPSA01325 selects its own three object dt clamp slots (big-leaf plant, dynamic grass mover, fan lift); the recomp table
    of 01.905.000 defines exactly these. No Havok world clamp word for this title, and the ASTRO BOT selections do not leak in."""
    WANT = "bigleafplant,acf7910,a248920"

    def env(self, tid, gpu="kyty"):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, gpu)}

    def test_playroom_selects_its_three_slots(self):
        for gpu in ("kyty", "anyps5"):
            e = self.env("PPSA01325", gpu)
            self.assertEqual(e["NPS5_PHYS_DTCLAMP_OBJ"], self.WANT, gpu)
            self.assertNotIn("NPS5_PHYS_SUBSTEP_WORLD_CLAMP", e)
            # the live key (playtest only) toggles the object clamps; the key itself stays off by default
            self.assertEqual(e.get("NPS5_PHYS_LIVE_OBJONLY"), "1", gpu)
            self.assertNotIn("NPS5_PHYS_LIVE_KEY", e)

    def test_other_titles_keep_their_selection(self):
        self.assertEqual(self.env("PPSA21567")["NPS5_PHYS_DTCLAMP_OBJ"], "all,a4502f90,a4502150,a454d6f0,a454cb30,a451d4c0,a109bb60")
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid != "PPSA01325" and os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                self.assertNotIn("acf7910", self.env(tid).get("NPS5_PHYS_DTCLAMP_OBJ", ""), tid)
                self.assertNotIn("NPS5_PHYS_LIVE_OBJONLY", self.env(tid), tid)

    def test_register_row_present(self):
        with open(os.path.join(game.REPO, "games", "PPSA01325", "promotions.tsv")) as f:
            rows = [l.split("\t") for l in f if l.startswith("PPSA01325\t")]
        self.assertIn("NPS5_PHYS_DTCLAMP_OBJ=" + self.WANT, [r[1] for r in rows])


class PlayroomRayTracingTests(unittest.TestCase):
    """pr10 (2026-12-09, contributed nativeps5 #10): PPSA01325 turns on Kyty's native hardware ray tracing (KYTY_RT_HW=1, Metal ray queries
    through KosmicKrisp 0052) for PlayStation Labo and keeps the software-RT budget guard for Macs without ray queries. Both are Kyty words:
    the AnyPS5 back end and the other titles do not get them. The `start` scene (scripts/playroom-start-level.sh) starts without a save."""

    def env(self, tid, gpu="kyty"):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, gpu)}

    def test_playroom_rt_words_on_kyty_only(self):
        e = self.env("PPSA01325", "kyty")
        self.assertEqual(e.get("KYTY_RT_HW"), "1")
        self.assertEqual(e.get("KYTY_RT_BUDGET_GUARD"), "1")      # guards Labo wherever KYTY_RT_HW turns itself off (M1/M2)
        # pr10m: the Kyty start-up prewarm of the ray tracing pipelines (on by default under KYTY_RT_HW) is what keeps the first Labo
        # frame free of live compiles after a prepare (zero-live-compile release gate): the profile must not turn it off
        self.assertNotEqual(e.get("KYTY_RT_HW_PREWARM"), "0")
        a = self.env("PPSA01325", "anyps5")
        self.assertNotIn("KYTY_RT_HW", a)
        self.assertNotIn("KYTY_RT_BUDGET_GUARD", a)

    def test_other_titles_without_rt_hw(self):
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid != "PPSA01325" and os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                for gpu in ("kyty", "anyps5"):
                    self.assertNotIn("KYTY_RT_HW", self.env(tid, gpu), (tid, gpu))
                    self.assertNotIn("KK_RAYTRACING", self.env(tid, gpu), (tid, gpu))

    def test_start_scene_needs_no_save(self):
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA01325"))
        row = game.scene_lookup(p.scenes(), "start")
        self.assertIsNotNone(row)
        d = game.scene_dict(row)
        self.assertIn("-skipIntro", d["args"])
        self.assertNotIn("-lvl", d["args"])                   # the level is swapped by the overlay, not named
        self.assertIn(d.get("save"), (None, "", "-"))

    def test_title_stays_the_first_scene(self):
        # `nps5 cache prepare` runs its two warm starts with the FIRST scene row (cache.warm_starts): `start` placed first would have
        # changed every player's prepare from the title screen to a hub start without a save
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA01325"))
        self.assertEqual([r[0] for r in p.scenes() if r and "*" not in r[0]][0], "title")

    def test_register_row_present(self):
        with open(os.path.join(game.REPO, "games", "PPSA01325", "promotions.tsv")) as f:
            rows = [l.rstrip("\n").split("\t") for l in f if l.startswith("PPSA01325\t")]
        self.assertIn(("KYTY_RT_HW=1", "KEEP"), [(r[1], r[2]) for r in rows])


class Ppsa34056ProfileTests(unittest.TestCase):
    """v1.5.1 (rel151, 2026-12-09): the PPSA34056 profile IS the best-of test rig (arm_best6 best12p rows + the replay hand-over),
    so a merge or a later edit that drops or changes one of them fails here (carry-over proof, USER 12-09). Rig diagnostics and run
    rules never reach the player path, every word is documented in docs/env_switches.tsv, and no other title names the bring-up words."""
    TID = "PPSA34056"
    RIG = {
        "KYTY_INDIRECT_GPU_ARGS": "1", "KYTY_CS_INPUT_ZERO": "e2e5d3d7510d7bc4:0", "KYTY_CFG_CLONE_REGIONS": "1",
        "KYTY_HTILE_SLICE_CLEAR": "1", "KYTY_KILL_EXITS_SHADERS": "auto",
        "KYTY_CS_PREFILL": "e97f9da4006968c1:0:fffc000f,6a1a571ae1094552:0:ffffffff:4000",
        "KYTY_SAMPLER_PHI": "1", "KYTY_PS_FIELD_BITS": "1", "KYTY_CMASK_FILL_CLEAR": "1",
        "KYTY_UNMAP_SAFE_READS": "1", "KYTY_IMAGE_UNMAPPED_ZERO": "1", "KYTY_DCC_KNOWN_FILL_ALIASED": "1",
        "KYTY_CERT_SETTLE": "2", "KYTY_CERT_SETTLE_MS": "10", "KYTY_CERT_SETTLE_GUARD": "1",
        "NPS5_TICK_MAXDT": "0x81c7928,0x743a760,0xa4,4,0xa0:2", "NPS5_KYTY_RANGES_FAST": "1",
        "KYTY_BDA_FENCE": "1", "KYTY_BDA_FENCE_FLIP": "gate", "KYTY_DMA_PREFAULT_EXTENT_KB": "4096", "KYTY_PS_UINT32_TARGETS": "1",
        "KYTY_BDA_FENCE_EXACT": "1", "KYTY_FAULT_HOST_READBACK": "1", "KYTY_BDA_FENCE_HISTORY": "8", "KYTY_UNMAP_HOST_READBACK": "3",
        "KYTY_WRITE_RANGE_GATHER": "1", "KYTY_WRITE_RANGE_GATHER_EXACT_TAIL": "1", "KYTY_WRITE_RANGE_GATHER_SHADERS": "767501249fd1c77a",
        "NPS5_KK_RESIDENCY_LOCK": "1", "KYTY_STENCIL_WRITE_PARTIAL": "1", "KYTY_COPY_SLICES": "1",
        "KYTY_TEXCACHE_OVERLAP_RESOLVE": "1", "KYTY_BACK_ADDRESS_BASES": "1", "KYTY_PACER": "30",
        "KYTY_STENCIL_RECORD_TO_TARGET": "1", "NPS5_DMEM_FASTMAP": "1", "KYTY_UNMAP_DRAIN_SKIP": "1", "NPS5_RY_VP9_HOST": "vt",
        "KYTY_PIPELINE_ADOPT": "1", "KYTY_PIPELINE_SKIP_PROBE": "1", "KYTY_PIPELINE_PREFETCH": "0",
        "NPS5_RY_FOG_INJECT": "-CUSTOM_SW,-CUSTOM_SW_POINT,+BOX32@0x77f18c9,+CACHE_INDOOR@0x77f1a6d",
        "KYTY_CS_INPUT_FILL_UNLESS_WRITTEN": "e2e5d3d7510d7bc4,b48ff38a1ed5b1c3", "KYTY_CS_INPUT_FILL_UNLESS_WRITTEN_HOLD": "60",
    }
    FILL = ["2e55ee1d616fab97:9:4a00:80000000", "61a61b1015daf34b:13:4a00:80000000", "a611ec53bad34a00:8:4a00:80000000",
            "4360d3c46a990139:11:4a00:80000000", "e2e5d3d7510d7bc4:0:390cedba:39fba882:39c44b1e:3cf5c28f/24",
            "b48ff38a1ed5b1c3:0:0:0:0:0", "b48ff38a1ed5b1c3:0:390cedba:39fba882:39c44b1e:3cf5c28f/24"]
    NEVER = ("KYTY_LIMITER", "KYTY_UNMAP_STATS", "NPS5_GAMETIME_PROBE", "NPS5_AUDIO_NULL", "KYTY_DUMP_FRAMES", "KYTY_KO_CTL",
             "KYTY_LOG_CONSOLE", "KYTY_CP_GAP_STATS", "KYTY_PIPELINE_CACHE_SAVE", "KYTY_PIPELINE_JOURNAL_PATH")

    def env(self, tid=None, gpu="kyty"):
        p = game.Profile(os.path.join(game.REPO, "games", tid or self.TID))
        return {k: v for k, v, _ in game.compose_env(p, gpu)}

    def test_strobe_fix_and_metalfx_cas_rows(self):
        # v1.5.1 scope change (USER 12-09): the LVD3 strobe fix and MetalFX temporal + CAS are this title's settings (both default off
        # in the Kyty code); the words are the ones of the USER-approved mcB1 / mcV1 arm. Only this profile names them with these values.
        e = self.env()
        self.assertEqual(e.get("KYTY_TEXCACHE_FORMAT_SEPARATE"), "1")
        self.assertEqual(e.get("KYTY_METALFX"), "temporal")
        self.assertEqual(e.get("KYTY_METALFX_UE"), "fsr30")
        self.assertEqual(e.get("KYTY_METALFX_UE_ROLES"),
                         "color=cd72ea0ff64ae83c:6,depth=cd72ea0ff64ae83c:1,motion=cd72ea0ff64ae83c:3:uv,"
                         "output=c6a73a4ec52657b4:13,keep=cd72ea0ff64ae83c")
        self.assertEqual(e.get("KYTY_METALFX_MV_SIGN"), "-1")
        self.assertEqual(e.get("KYTY_METALFX_JITTER_SIGN"), "1")
        self.assertEqual(e.get("KYTY_SHARPEN"), "cas:0.4")
        self.assertEqual(e.get("KYTY_STENCIL_SAME_PLANE"), "1")
        for w in ("KYTY_DMA_PREFAULT_BASES_KB", "KYTY_BDA_FAULT_NEIGHBOURS_KB", "KYTY_DMA_PREFAULT_LEAN"):
            self.assertNotIn(w, e)   # vertex-heap first touch stays off in v1.5.1 (SIGBUS in a playtest; v1.5.2)
        for tid in ("PPSA21567", "PPSA21564", "PPSA01325"):
            self.assertNotIn("KYTY_TEXCACHE_FORMAT_SEPARATE", self.env(tid))
            self.assertNotIn("KYTY_METALFX_UE_ROLES", self.env(tid))
            self.assertNotIn("KYTY_STENCIL_SAME_PLANE", self.env(tid))
        self.assertNotEqual(self.env("PPSA07631").get("KYTY_METALFX_UE"), "fsr30")   # the other MetalFX title keeps its own adapter

    def test_lit_particle_standin_rows(self):
        # v1.5.2 (rydust 12-10): under -noraytracing the lit particle programs read their lighting volume from the black 3D default
        # texture; the stand-in rows give those bindings a neutral value. Every entry is program:slot:4 words, the irradiance family
        # (v,v,v,1) and the SH family (0,1/255,0,v) at v = 0.4, and the entries act only on that placeholder (_ONLY).
        e = self.env()
        self.assertEqual(e.get("KYTY_PS_INPUT_STANDIN_ONLY"), "4020002800")
        items = e.get("KYTY_PS_INPUT_STANDIN", "").split(",")
        self.assertEqual(len(items), 24)
        self.assertLessEqual(len(items), 32)   # the Kyty list cap
        seen = set()
        for item in items:
            f = item.split(":")
            self.assertEqual(len(f), 6, item)
            self.assertRegex(f[0], r"^[0-9a-f]{16}$")
            self.assertNotIn((f[0], f[1]), seen)
            seen.add((f[0], f[1]))
            self.assertIn(f[2:], (["3ecccccd", "3ecccccd", "3ecccccd", "3f800000"],
                                  ["00000000", "3b808081", "00000000", "3ecccccd"]), item)
            self.assertNotIn("@", item)   # no gates in the shipped row
        for tid in ("PPSA21567", "PPSA21564", "PPSA01325", "PPSA07631"):
            self.assertNotIn("KYTY_PS_INPUT_STANDIN", self.env(tid))
            self.assertNotIn("KYTY_PS_INPUT_STANDIN_ONLY", self.env(tid))

    def test_depth_compress_disable_bind_row(self):
        # 2026-12-11: the white light bars of the invaded castle level: a draw that only expands a cleared HTILE depth target must run
        # (Kyty KYTY_DEPTH_COMPRESS_DISABLE_BIND, default off in the code, so the row is the whole fix). Rayman only.
        self.assertEqual(self.env().get("KYTY_DEPTH_COMPRESS_DISABLE_BIND"), "1")
        for tid in ("PPSA21567", "PPSA21564", "PPSA01325", "PPSA07631"):
            self.assertNotIn("KYTY_DEPTH_COMPRESS_DISABLE_BIND", self.env(tid))

    def test_second_build_row(self):
        # USER 12-12: the re-packaged fpkg of 01.000.000 (b1) is build d3600f63105125bb / canonical f0e0a60e91124d7c; same layout and
        # data as the first build, so it composes exactly the same environment (every v1.5.2 fix, the address-keyed words included)
        p = game.Profile(os.path.join(game.REPO, "games", self.TID))
        rows = p.build_rows()
        self.assertIn(("01.000.000", "d12f8848fdbf6210", "1df437974d0217fa"), rows)
        self.assertIn(("01.000.000", "d3600f63105125bb", "f0e0a60e91124d7c"), rows)
        self.assertEqual(p.one("package"), "01.000.000")
        errs, _ = game.check_profile(p, game.load_schema())
        self.assertEqual(errs, [])
        self.assertEqual(game.resolve_build(p, None), ("01.000.000", "d12f8848fdbf6210"))
        self.assertEqual(game.resolve_build(p, "f0e0a60e"), ("01.000.000", "d3600f63105125bb"))
        e1 = {k: v for k, v, _ in game.compose_env(p, "kyty")}
        e2 = {k: v for k, v, _ in game.compose_env(p, "kyty", build="d3600f63")}
        self.assertEqual(e1, e2)
        for k in ("NPS5_TICK_MAXDT", "NPS5_RY_FOG_INJECT", "KYTY_DEPTH_COMPRESS_DISABLE_BIND", "KYTY_TEXCACHE_FORMAT_SEPARATE",
                  "KYTY_PS_INPUT_STANDIN_ONLY", "ASTROHYBRID_CACHE_TITLE_ID"):
            self.assertIn(k, e2)

    def test_compile_stats_line_for_the_shader_gate(self):
        # shadergate proves 0 live compiles from the "[kk-archive] stats" line, which KosmicKrisp prints only with KK_COMPILE_STATS
        # (every other shipped title names it; the v1.5.1 player-path prepare gate failed without it)
        self.assertEqual(self.env().get("KK_COMPILE_STATS"), "10")

    def test_every_rig_row_is_in_the_profile(self):
        e = self.env()
        for k, v in self.RIG.items():
            self.assertEqual(e.get(k), v, k)

    def test_fill_list_is_the_seven_rig_items(self):
        self.assertEqual(self.env()["KYTY_CS_INPUT_FILL"].split(","), self.FILL)   # Kyty caps the list at 16 items

    def test_fog_guard_producers(self):
        by = self.env()["KYTY_CS_INPUT_FILL_UNLESS_WRITTEN_BY"].split(",")
        self.assertEqual(len(by), 34)                                  # the 33 calculate-volume programs + the integration program
        self.assertEqual(len(set(by)), 34)
        self.assertIn("e2e5d3d7510d7bc4", by)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", h) for h in by))
        fill = self.env()["KYTY_CS_INPUT_FILL"]
        self.assertIn("b48ff38a1ed5b1c3:0:0:0:0:0", fill)              # the fogint fill stays for levels without an injection

    def test_guest_args_and_guard(self):
        e = self.env()
        self.assertEqual(e["NPS5_GUEST_ARGS"].split(), ["-noraytracing", "-1080p"])
        guard = [l.split("\t") for l in open(os.path.join(game.REPO, "games", self.TID, "game.tsv")).read().splitlines()
                 if l.startswith("env\tNPS5_SELF_MEM_LIMIT_MB=")]
        self.assertEqual([(g[1], g[2]) for g in guard], [("NPS5_SELF_MEM_LIMIT_MB=18432", "gpu=kyty,ram>=24")])   # owner-raised, never higher

    def test_cache_row_cap_and_limit(self):
        p = game.Profile(os.path.join(game.REPO, "games", self.TID))
        words = p.one("cache", "").split("\t")
        self.assertEqual(words[0], "kind=kyplst")
        self.assertIn("cap_mb=3072", words)               # v1.5.1 headroom: the list's cache is ~1.75 GB (2048 left ~50 MiB under the limit)
        self.assertIn("limit_mb=2688", words)             # = 7/8 of the cap (scripts/nps5lib/cache.py)
        self.assertIn("app_ver=01.000.000", words)

    def test_cache_words_composed(self):
        spec_c = importlib.util.spec_from_file_location("nps5cache", os.path.join(game.REPO, "scripts", "nps5lib", "cache.py"))
        c = importlib.util.module_from_spec(spec_c); spec_c.loader.exec_module(c)   # the player cache words the run composes
        p = game.Profile(os.path.join(game.REPO, "games", self.TID))
        o = dict(w.split("=", 1) for w in p.one("cache", "").split("\t") if "=" in w)
        self.assertEqual(c.driver_cap_mb({}, o), 3072)
        self.assertEqual(c.replay_limit_mb(o, c.driver_cap_mb({}, o)), "2688")

    def test_no_diagnostic_or_run_rule_word(self):
        e = self.env()
        for k in self.NEVER:
            self.assertNotIn(k, e, k)
        self.assertNotEqual(e.get("KYTY_FLIGHTREC"), "1")   # release default off for players

    def test_kyty_words_only_on_kyty(self):
        a = self.env(gpu="anyps5")
        for k in self.RIG:
            if k.startswith("KYTY_"):
                self.assertNotIn(k, a, k)

    def test_other_titles_do_not_name_the_bring_up_words(self):
        # words that existed before the bring-up and that other titles set with their own evidence
        shared = {"NPS5_KK_RESIDENCY_LOCK", "KYTY_PIPELINE_PREFETCH", "KYTY_UNMAP_DRAIN_SKIP", "KYTY_FAULT_HOST_READBACK",
                  "KYTY_DCC_KNOWN_FILL_ALIASED", "KYTY_PS_UINT32_TARGETS"}
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid == self.TID or not os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                continue
            text = open(os.path.join(game.REPO, "games", tid, "game.tsv")).read()
            for k in self.RIG:
                if k == "KYTY_PACER" and tid == "PPSA19461":      # the frame pacer at 60 fps is that title's own default (USER 12-10)
                    continue
                if k not in shared:
                    self.assertNotIn("\tenv\t" + k + "=", "\t" + text.replace("\n", "\t"), "%s names %s" % (tid, k))

    def test_words_registered(self):
        reg = {l.split("\t")[0] for l in open(os.path.join(game.REPO, "docs", "env_switches.tsv")).read().splitlines()}
        for k in list(self.RIG) + ["KYTY_CS_INPUT_FILL", "NPS5_GUEST_ARGS", "NPS5_SELF_MEM_LIMIT_MB"]:
            self.assertIn(k, reg, k)


class EnvSwitchTableTests(unittest.TestCase):
    """rtreview (2026-12-09): docs/env_switches.tsv has four columns on every row: name, component, meaning, source. A row with
    a missing tab (KYTY_RT_HW_VERIFY read `kytywith KYTY_RT_HW: ...`) is skipped by scripts/gen_env_switches.py (it keeps rows
    of len >= 4): the meaning is lost when that component is scanned, and the whole row is dropped when it is not."""

    def lines(self):
        with open(os.path.join(game.REPO, "docs", "env_switches.tsv"), encoding="utf-8") as f:
            return f.read().splitlines()

    def test_every_row_has_four_columns(self):
        lines = self.lines()
        self.assertEqual(lines[0], "name\tcomponent\tmeaning\tsource")
        bad = [(i + 1, l[:60]) for i, l in enumerate(lines) if l and len(l.split("\t")) != 4]
        self.assertEqual(bad, [])

    def test_name_component_and_source_set(self):
        # the meaning may be empty (the generator adds new names without one); the other three never are
        for l in self.lines()[1:]:
            if l:
                c = (l.split("\t") + ["", "", ""])[:4]
                self.assertTrue(c[0].strip() and c[1].strip() and c[3].strip(), l[:60])

    def test_no_duplicate_rows(self):
        keys = [tuple(l.split("\t")[:2]) for l in self.lines()[1:] if l]
        seen, dups = set(), []
        for k in keys:
            if k in seen:
                dups.append(k)
            seen.add(k)
        self.assertEqual(dups, [])

    def test_ray_tracing_rows_have_a_meaning(self):
        rows = {tuple(l.split("\t")[:2]): l.split("\t") for l in self.lines()[1:] if l}
        for name, comp in (("KYTY_RT_HW", "kyty"), ("KYTY_RT_HW_VERIFY", "kyty"), ("KYTY_RT_HW_PREWARM", "kyty"),
                           ("KK_RAYTRACING", "kosmickrisp")):
            r = rows.get((name, comp))
            self.assertIsNotNone(r, name)
            self.assertEqual(len(r), 4, name)
            self.assertTrue(r[2].strip(), name)


class GuardRowSmallMacTests(unittest.TestCase):
    """revfix 2026-12-03: a fixed NPS5_SELF_MEM_LIMIT_MB profile row above a Mac's own limit (37/48 of its RAM) refuses the title on
    that Mac, so a profile row is only for a title that targets 24 GB Macs. Every other title composes on a 16 GB and an 18 GB Mac
    with that Mac's own limit. TARGET_24G: titles whose row refuses smaller Macs (each with its reason)."""
    TARGET_24G = {"PPSA07631": "UE5 title, 24 GB Macs and up (USER 2026-12-03); guard row USER-set",
                  "PPSA24096": "UE5 title, guard row USER-raised (2026-11-24)",
                  "PPSA28997": "guard row since v1.4.5; a 16 GB refusal there is a USER call (title stays at about 7.4 GB)"}

    def compose(self, tid, spec):
        hw = game.hwlib().parse_spec(spec)
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, hw=hw)}, game.mem_limit_for(hw)

    def test_titles_compose_on_small_macs(self):
        lib = game.hwlib()
        if lib is None:
            self.skipTest("no hardware library")
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid in self.TARGET_24G or not os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                continue
            for spec in ("m1-16g", "m3pro-18g"):
                try:
                    d, lim = self.compose(tid, spec)
                except game.Err as e:
                    self.fail("%s on %s: %s" % (tid, spec, e))
                if "NPS5_SELF_MEM_LIMIT_MB" in d:
                    self.assertLessEqual(int(d["NPS5_SELF_MEM_LIMIT_MB"]), lim, (tid, spec))

    def test_playroom_guard_row_only_on_24g_and_up(self):
        if game.hwlib() is None:
            self.skipTest("no hardware library")
        for spec, want in (("m1-16g", None), ("m3pro-18g", None), ("m4pro-24g", "17408"), ("m4max-36g", "17408")):
            d, _ = self.compose("PPSA01325", spec)
            self.assertEqual(d.get("NPS5_SELF_MEM_LIMIT_MB"), want, spec)
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA01325"))          # no hardware known: no hardware row holds
        self.assertFalse("NPS5_SELF_MEM_LIMIT_MB" in {k for k, v, _ in game.compose_env(p)}, "PPSA01325 without hw")


class Ppsa19461ProfileTests(unittest.TestCase):
    """v1.5.2: the PPSA19461 profile is the bring-up rig; a merge that drops one of these words breaks the start, the sound or the
    zero-live-compile gate of that title. The words stay off for every other title."""
    TID = "PPSA19461"
    WORDS = {"NPS5_NP_WEBAPI_INIT_OK": "1", "NPS5_AJM_INIT_ANY_RESERVED": "1", "NPS5_AJM_OPUS": "1", "NPS5_HLE2612": "1",
             "NPS5_AO2_PUSH_ROOM": "1", "NPS5_ULT": "1", "KYTY_PACER": "60", "ASTROHYBRID_CACHE_TITLE_ID": "PPSA19461",
             "KYTY_PIPELINE_LIST_TWINS": "1", "KYTY_JOURNAL_GENERATED_STAGES": "1", "KYTY_PIPELINE_JOURNAL_STAGES": "4"}
    OWN = ("NPS5_AO2_PUSH_ROOM", "NPS5_ULT", "KYTY_JOURNAL_GENERATED_STAGES", "KYTY_PIPELINE_JOURNAL_STAGES")

    def test_words(self):
        p = game.Profile(os.path.join(game.REPO, "games", self.TID))
        env = {k: v for k, v, _ in game.compose_env(p, gpu="kyty")}
        for k, v in self.WORDS.items():
            self.assertEqual(env.get(k), v, k)

    def test_other_titles_do_not_name_them(self):
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            f = os.path.join(game.REPO, "games", tid, "game.tsv")
            if tid == self.TID or not os.path.isfile(f):
                continue
            with open(f) as fh:
                text = fh.read()
            for k in self.OWN:
                self.assertNotIn("env\t%s=" % k, text, "%s %s" % (tid, k))

    def test_no_predicted_rows(self):
        # predicted list rows are an experiment (cache ... predict=1, off): neither the word nor the file ships with this title
        d = os.path.join(game.REPO, "games", self.TID)
        self.assertNotIn("predict=1", open(os.path.join(d, "game.tsv")).read())
        self.assertFalse(os.path.exists(os.path.join(d, "pipelines.predicted.kyplst")))


class AstroListTwinsTests(unittest.TestCase):
    """lcdiag (2026-11-30): KYTY_PIPELINE_LIST_TWINS=1 is a kyty profile word (the list replay also builds each list pipeline's other
    mip-statistics form, so it does not compile in play). A title carries it only once a fresh prepare + play run proved it there:
    ASTRO BOT (lcdiag), SAROS (sarosvar 2026-12-03, its list holds one form per pipeline too) and PPSA01325 (prlvl 2026-12-03: fresh
    prepare + hub run from the USER save), PPSA19461 (2026-12-10: fresh prepare + two warm runs, 44 live libraries -> 0). No other
    profile carries it."""
    WORD = "KYTY_PIPELINE_LIST_TWINS"
    VALIDATED = ASTRO_IDS + ("PPSA07631", "PPSA01325", "PPSA19461")

    def compose(self, tid, **kw):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, **kw)}

    def test_astro_kyty_env_carries_the_word(self):
        self.assertEqual(self.compose("PPSA21564", gpu="kyty")[self.WORD], "1")

    def test_astro_anyps5_does_not(self):
        self.assertNotIn(self.WORD, self.compose("PPSA21564", gpu="anyps5"))

    def test_saros_kyty_env_carries_the_word_once(self):
        self.assertEqual(self.compose("PPSA07631", gpu="kyty")[self.WORD], "1")
        p = game.Profile(os.path.join(game.REPO, "games", "PPSA07631"))
        rows = [r for r in p.get("env") if r and r[0].startswith(self.WORD + "=")]
        self.assertEqual(len(rows), 1); self.assertIn("gpu=kyty", rows[0][1])

    def test_validated_titles_have_a_register_row(self):
        for tid in self.VALIDATED:
            f = os.path.join(game.REPO, "games", tid, "promotions.tsv")
            rows = [l.split("\t") for l in open(f) if l.startswith(tid + "\t" + self.WORD + "=1\t")]
            self.assertEqual(len(rows), 1, tid); self.assertEqual(rows[0][2], "KEEP", tid)

    def test_other_titles_do_not(self):
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid in self.VALIDATED or not os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                continue
            for gpu in ("kyty", "anyps5"):
                try:
                    env = self.compose(tid, gpu=gpu)
                except Exception:   # a title whose profile does not compose for that back end carries nothing either
                    continue
                self.assertNotIn(self.WORD, env, "%s %s" % (tid, gpu))
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            f = os.path.join(game.REPO, "games", tid, "game.tsv")
            if tid not in ASTRO_IDS and os.path.isfile(f):
                self.assertNotIn("KYTY_PIPELINE_FAST_FIRST=1", open(f).read(), tid)

    def test_validated_titles_carry_it_kyty_only_with_a_register_row(self):
        for tid in self.VALIDATED:
            self.assertEqual(self.compose(tid, gpu="kyty")[self.WORD], "1", tid)
            self.assertNotIn(self.WORD, self.compose(tid, gpu="anyps5"), tid)
            reg = open(os.path.join(game.REPO, "games", tid, "promotions.tsv")).read()
            self.assertIn("%s\t%s=1\tKEEP" % (tid, self.WORD), reg, tid)


class AstroV149DefaultsTests(unittest.TestCase):
    """v1.4.9 (USER 2026-12-05): ASTRO BOT EU 01.019 turns on the wind-foliage lever FAST 1 (foliage_table + KYTY_FOLIAGE_START) and the
    shmem16 memory words (KYTY_DRIVER_CACHE_PERSIST_MAP=1 + KK_SPIRV_COMPRESS=2), kyty back end only; no other title carries them."""
    WORDS = {"KYTY_FOLIAGE_START": "still=0,fast=1", "KYTY_DRIVER_CACHE_PERSIST_MAP": "1", "KK_SPIRV_COMPRESS": "2",
             "NPS5_PATCH_LIVE_KEY": "gi_probes", "NPS5_PATCH_LIVE_LABEL": "GI", "NPS5_PATCH_LIVE_INVERT": "1"}

    def compose(self, tid, **kw):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, **kw)}

    def test_astro_eu_kyty_carries_the_words_and_the_table(self):
        env = self.compose("PPSA21567", gpu="kyty")
        for k, v in self.WORDS.items():
            self.assertEqual(env.get(k), v, k)
        t = env["KYTY_FOLIAGE_FILE"]
        self.assertEqual(os.path.realpath(t), os.path.realpath(os.path.join(game.REPO, "games", "PPSA21567", "foliage.tsv")))
        self.assertEqual(game.foliage_table_problems(t), [])
        rows = game.read_rows(t)
        nostore = {c[2] for _, c in rows if c[0] == "fast" and "nostore" in c[4].split(",")}
        self.assertEqual(len(nostore), 12)                      # every wind program with the feedback atomic
        self.assertGreaterEqual(len([c for _, c in rows if c[0] == "still"]), 54)

    def test_gi_probes_off_on_every_back_end(self):
        # v1.4.9: GI probes off is the ASTRO EU default (USER 12-05); the word is a recomp run-time patch word, so it is in both compositions
        for gpu in ("kyty", "anyps5"):
            self.assertEqual(self.compose("PPSA21567", gpu=gpu).get("NPS5_ASTRO_GI_PROBES_OFF"), "1", gpu)
        reg = open(os.path.join(game.REPO, "games", "PPSA21567", "promotions.tsv")).read()
        self.assertIn("PPSA21567\tNPS5_ASTRO_GI_PROBES_OFF=1\tKEEP", reg)

    def test_astro_eu_anyps5_carries_none(self):
        env = self.compose("PPSA21567", gpu="anyps5")
        for k in list(self.WORDS) + ["KYTY_FOLIAGE_FILE"]:
            self.assertNotIn(k, env, k)

    def test_other_titles_unchanged(self):
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid == "PPSA21567" or not os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                continue
            for gpu in ("kyty", "anyps5"):
                try:
                    env = self.compose(tid, gpu=gpu)
                except Exception:
                    continue
                for k in list(self.WORDS) + ["KYTY_FOLIAGE_FILE"]:
                    self.assertNotIn(k, env, "%s %s %s" % (tid, gpu, k))

    def test_register_rows(self):
        reg = open(os.path.join(game.REPO, "games", "PPSA21567", "promotions.tsv")).read()
        for k, v in self.WORDS.items():
            self.assertIn("PPSA21567\t%s=%s\tKEEP" % (k, v), reg, k)


class FoliageTableTests(Base):
    """games/game.py foliage_table: the row grammar of Kyty's foliage lever table (synthetic tables only)."""
    def table(self, text):
        f = os.path.join(self.root, "fol.tsv"); open(f, "w").write(text); return game.foliage_table_problems(f)

    def test_good_rows(self):
        self.assertEqual(self.table("# c\nstill\t*\t00000000000000c1\t-\t196,200\nstill\tlvl_a\t00000000000000c2\t00000000000000d2\t8\t3f800000\n"
                                    "fast\t*\t00000000000000c1\t-\tnostore,1w=0x,2x=0y\n"), [])

    def test_bad_rows(self):
        bad = self.table("thin\t*\t00000000000000c1\t-\t196\n"            # removed kind
                         "still\t*\t00000000000000C1\t-\t196\n"            # upper case
                         "still\t*\t00000000000000c1\t-\t198\n"            # not dword aligned
                         "still\t*\t00000000000000c1\t-\t4,8,12,16,20\n"   # five pins
                         "fast\t*\t00000000000000c1\tzz\tnostore\n"        # bad pixel program
                         "fast\t*\t00000000000000c1\t-\tdrop\n"            # unknown op
                         "fast\t../x\t00000000000000c1\t-\tnostore\n")     # bad scene
        self.assertEqual(len(bad), 7, bad)

    def test_profile_key(self):
        ok = GAME + "foliage_table\tgames/PPSA21567/foliage.tsv\n"
        errs, _ = self.check(game_tsv=ok)
        self.assertEqual(errs, [])
        p = self.prof(game_tsv=ok)
        self.assertIn("KYTY_FOLIAGE_FILE", {k for k, _, _ in game.compose_env(p, gpu="kyty")})
        self.assertNotIn("KYTY_FOLIAGE_FILE", {k for k, _, _ in game.compose_env(p, gpu="anyps5")})
        errs, _ = self.check(game_tsv=GAME + "foliage_table\tgames/nope/foliage.tsv\n")
        self.assertTrue(self.has(errs, "foliage_table games/nope/foliage.tsv not found"), errs)


class AstroIndirectMeshTests(unittest.TestCase):
    """c2exec (D120): KYTY_NATIVE_INDIRECT_MESH=1 is an ASTRO BOT kyty profile word. 0 and "empty" change the Kyty codegen fingerprint
    (cold pipeline cache), so no profile may carry them; an empty value (--env KYTY_NATIVE_INDIRECT_MESH=) is the off switch."""
    WORD = "KYTY_NATIVE_INDIRECT_MESH"

    def compose(self, tid, **kw):
        p = game.Profile(os.path.join(game.REPO, "games", tid))
        return {k: v for k, v, _ in game.compose_env(p, **kw)}

    def test_astro_kyty_env_carries_the_word(self):
        self.assertEqual(self.compose("PPSA21564", gpu="kyty")[self.WORD], "1")

    def test_astro_anyps5_does_not(self):
        self.assertNotIn(self.WORD, self.compose("PPSA21564", gpu="anyps5"))

    def test_other_titles_do_not(self):
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            if tid in ASTRO_IDS or not os.path.isfile(os.path.join(game.REPO, "games", tid, "game.tsv")):
                continue
            for gpu in ("kyty", "anyps5"):
                try:
                    env = self.compose(tid, gpu=gpu)
                except Exception:   # a title whose profile does not compose for that back end carries nothing either
                    continue
                self.assertNotIn(self.WORD, env, "%s gpu=%s" % (tid, gpu))

    def test_no_profile_row_sets_zero_or_empty(self):
        files = [os.path.join(game.REPO, "titles", "kyty-preset.env")]
        for tid in os.listdir(os.path.join(game.REPO, "games")):
            files.append(os.path.join(game.REPO, "games", tid, "game.tsv"))
        seen = 0
        for f in files:
            if not os.path.isfile(f):
                continue
            for line in open(f).read().splitlines():
                if line.startswith("#"):
                    continue
                for m in re.finditer(r"(?:^|[\s\t])%s=(\S*)" % self.WORD, line):
                    seen += 1
                    self.assertNotIn(m.group(1), ("0", "empty"), "%s: %s" % (f, line))
        self.assertGreaterEqual(seen, 1)


class AstroPairRowTests(unittest.TestCase):
    """folship: the v1.4 foliage / skinned-bone rows (evidence autoval,folship) in the ASTRO Metal pair list."""
    def rows(self):
        p = os.path.join(game.REPO, "games", "PPSA21564", "metal-gfx-pairs.tsv")
        return [l.split("\t") for l in open(p).read().splitlines() if l.startswith("gfx\t")]

    def test_folship_rows_exact_and_faster(self):
        fs = [r for r in self.rows() if r[14] == "autoval,folship"]
        self.assertEqual(len(fs), 14)  # 16 before the shipgate drop
        for r in fs:
            self.assertEqual(r[18], "faster"); self.assertIn(r[17], ("exact", "outprec:1"))  # relabel56: D9-class rows are outprec:1
            self.assertIn(r[16], ("g16", "g17", "g18"))
            self.assertLess(float(r[19]), 1.0)
            self.assertRegex(r[5] + r[6], r"^[0-9a-f]{32}$")
        self.assertEqual({c: sum(1 for r in fs if r[16] == c) for c in ("g16", "g17", "g18")}, {"g16": 3, "g17": 7, "g18": 4})

    def test_383alias_row_is_outprec1_like_its_approved_twins(self):
        """USER 2026-11-27: 383bf9ae/001316dd g16 (re-keyed alias of the approved 40a5c3f4 and 51a10cb6 rows) ships as outprec:1."""
        rows = [r for r in self.rows() if r[5].startswith("383bf9ae")]
        by = {r[6][:8]: r for r in rows if r[16] == "g16"}
        for fs in ("40a5c3f4", "51a10cb6", "001316dd"):
            self.assertEqual(by[fs][17], "outprec:1", fs)
        self.assertEqual(by["001316dd"][14], "rekey-383bf9ae-40a5c3f4")     # validated alias row (no pendval)
        self.assertEqual(by["001316dd"][9], by["40a5c3f4"][9])               # same twin class and same program digests as its source
        self.assertEqual(by["001316dd"][7:9], by["40a5c3f4"][7:9])

    def test_shipgate_readmit_1201_outprec_labels(self):
        """USER 2026-12-01: 52118121 and baac0e29 rows (<= 1 stored unit on every level profile) ship as outprec:1, d5159d49 (1 lane beyond 1 unit on one p7 profile, none beyond 2) as outprec:2; 70e345eb and f36e436c stay out (valfix_dropped.tsv)."""
        rows = self.rows()
        want = {"52118121e0953070": ("outprec:1", 4), "baac0e290c28c4f6": ("outprec:1", 4), "d5159d49442567cc": ("outprec:2", 4)}
        for vs, (rule, n) in want.items():
            got = [r for r in rows if r[5] == vs and r[6][:8] in ("abc1761f", "99dcbb7f", "7466e026", "cba0d16c") and ("vregion" in r[15] or "lsel" in r[15])
                   and r[16] in ("g16", "g18") and r[17] == rule]
            self.assertEqual(len(got), n, vs)
        for vs in ("70e345eb9d6cb92c",):
            self.assertFalse([r for r in rows if r[5] == vs and r[6][:8] in ("abc1761f", "99dcbb7f")])
        self.assertFalse([r for r in rows if r[5] == "f36e436c020af866" and r[6][:8] == "3b412d66"])

    def test_g17_macos27_decisions(self):
        """USER 2026-11-27 (g17 on 26A428): eb9f0e4b/0d7ff969 g17 rows are outprec:1, no g17 row of fc219b57 44b67584 / fd2dd3e1 is shipped."""
        for r in self.rows():
            if r[16] == "g17" and r[5].startswith("eb9f0e4b") and r[6][:8] in ("0d7ff969", "0f2cc7c4"):
                self.assertEqual(r[17], "outprec:1")
            if r[16] == "g17" and r[5].startswith("fc219b57"):
                self.assertNotIn(r[6][:8], ("44b67584", "fd2dd3e1"))
        self.assertTrue(any(r[16] == "g17" and r[5].startswith("eb9f0e4b") for r in self.rows()))

    def test_folship_rows_do_not_shadow_other_rows(self):
        rows = self.rows()
        old = {(r[5], r[6], r[16]) for r in rows if r[14] != "autoval,folship"}
        for r in rows:
            if r[14] == "autoval,folship":
                self.assertNotIn((r[5], r[6], r[16]), old | {(r[5], r[6], "*")})

    def test_vregion_rows(self):
        """vregion (2026-11-27): rows whose mode carries the vregion token need the pinned emitter that has it; exact, faster on their class,
        no class row shadowed, and the guest sidecar knows the key (hashes only)."""
        d = os.path.join(game.REPO, "games", "PPSA21564")
        head = open(os.path.join(d, "metal-gfx-pairs.tsv")).read().splitlines()
        emitter = next(l for l in head if l.startswith("emitter\t")).split("\t")
        self.assertRegex(emitter[1], r"^[0-9a-f]{40}$")
        rows = self.rows()
        vr = [r for r in rows if "vregion" in r[15].split("+") and "pendval" not in r[14] and "rekey-" not in r[14]]   # folfix2 alias rows: AstroPairAliasRowTests
        self.assertEqual({c: sum(1 for r in vr if r[16] == c) for c in ("g16", "g17", "g18")}, {"g16": 10, "g17": 1, "g18": 15})  # 2026-12-01 shipgate: 4 vregion rows out (70e345eb, f36e436c), 6 re-admitted; before:  # 30 rows (g18 incl. 2301c3b7/efe411f8 after 6 timings); the vsmodes (deb14f6d) rows have no vregion token
        self.assertIn(("g17", "713f3ea8c4014632", "6200c07426976d4f"), {(r[16], r[5], r[6]) for r in vr})
        for r in vr:
            self.assertEqual(r[18], "faster"); self.assertLess(float(r[19]), 1.0)
            self.assertEqual(r[15], "fix6+vsmodes+vregion")
            self.assertIn(r[17], ("exact", "outprec:1", "outprec:2"))   # outprec:2: d5159d49 (2026-12-01)
            self.assertRegex(r[7] + r[8], r"^[0-9a-f]{128}$")
            self.assertEqual([x for x in rows if (x[5], x[6]) == (r[5], r[6]) and x[16] in (r[16], "*")], [r])
        guests = [l.split("\t") for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines() if "\t" in l]
        self.assertIn(["vs", "713f3ea8c4014632", "a94af9723b60975e"], guests)
        deny = {l.strip() for l in open(os.path.join(d, "fast-math-deny.txt")) if l.strip() and not l.startswith("#")}
        self.assertIn("9056f3f00ae72940", deny)
        self.assertIn(["fs", "6200c07426976d4f", "9056f3f00ae72940"], guests)
        for r in vr:  # every row's vertex and pixel key has a guest, and every pixel guest is on the deny list
            self.assertTrue([g for g in guests if g[0] == "vs" and g[1] == r[5]], r[5])
            fsg = [g for g in guests if g[0] == "fs" and g[1] == r[6]]
            self.assertTrue(fsg, r[6])
            for g in fsg:
                self.assertIn(g[2], deny)

    def test_valfix_dropped_rows_stay_out(self):
        """valfix: no row may carry the text of a row removed after the level-profile check (hashes in tests/data/valfix_dropped.tsv)."""
        p = os.path.join(HERE, "data", "valfix_dropped.tsv")
        gone = {tuple(l.split("\t")[2:4]) for l in open(p).read().splitlines() if l and not l.startswith("#") and l.split("\t")[6] != "DENYFAIL"}
        self.assertEqual(len(gone), 119)      # tier DENYFAIL is per class (test_denyfail1202_rows_stay_out)      # 117 + 8 texts of the 2026-12-01 shipgate drop - 6 texts re-admitted the same day (USER OK)
        for r in self.rows():
            self.assertNotIn((r[7], r[8]), gone)

    def test_shipgate_dropped_rows_stay_out_and_lists_are_consistent(self):
        """v1.4 fin2: the 32 texts with a shipgate FAIL (tier SHIPGATE) do not ship; the guest sidecar holds no key of a removed row; the deny list holds every guest."""
        p = os.path.join(HERE, "data", "valfix_dropped.tsv")
        sg = [l.split("\t") for l in open(p).read().splitlines() if l and not l.startswith("#")]
        sg = [r for r in sg if r[6] == "SHIPGATE"]
        self.assertEqual(len({(r[2], r[3]) for r in sg}), 34)      # 32 (v1.4 fin2) + 2 (2026-12-01: the 6 failing pairs, 4 re-admitted as outprec the same day: 70e345eb, f36e436c stay)
        shipped = {(r[7], r[8]) for r in self.rows()}
        for r in sg:
            self.assertNotIn((r[2], r[3]), shipped)
        d = os.path.join(game.REPO, "games", "PPSA21564")
        deny = {l.strip() for l in open(os.path.join(d, "fast-math-deny.txt")) if l.strip() and not l.startswith("#")}
        keys = {("vs", r[5]) for r in self.rows()} | {("fs", r[6]) for r in self.rows()}
        for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines():
            f = l.split("\t")
            if len(f) == 3 and f[0] in ("vs", "fs"):
                self.assertIn((f[0], f[1]), keys)
            if len(f) == 3 and f[0] in ("cs", "fs"):
                self.assertIn(f[2], deny)

    def test_denyfail1202_rows_stay_out(self):
        """denyfail1202 (USER 2026-12-02 "check then pull"): the 32 shipped v1.4.6 rows (14 texts) whose own rule failed on the laptop M4
        re-validation or on own-class box verdicts are out of BOTH ASTRO lists, for that class (row key + texts + mode + class); a text may
        still ship on a class where it was re-validated within its rule. Their metal-expected lines say off:dropped-correctness:denyfail-1202."""
        dr = denyfail_rows()
        self.assertEqual(len(dr), 31)                                     # 32 less the g16 world-map row re-admitted as outprec:1d (v1.4.7, D122)
        self.assertEqual(len({(r[2], r[3]) for r in dr}), 14)
        self.assertEqual(sorted({r[5] for r in dr}), ["g16", "g17", "g18"])
        for gid in ASTRO_IDS:
            rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", gid, "metal-gfx-pairs.tsv")).read().splitlines() if l.startswith("gfx\t")]
            shipped = {(r[5], r[6], r[7], r[8], r[15], r[16]) for r in rows}
            for r in dr:
                self.assertNotIn(tuple(r[:6]), shipped, (gid, r[:2], r[5]))
                same_text = [x for x in rows if (x[7], x[8]) == (r[2], r[3]) and x[16] in (r[5], "*")]
                self.assertFalse(same_text, (gid, r[:2], r[5]))                  # no other row serves the pulled text on that class
            exp = open(os.path.join(game.REPO, "games", gid, "metal-expected.tsv")).read().splitlines()
            off = {tuple(l.split("\t")[1:3]) for l in exp if "\toff:dropped-correctness:denyfail-1202\t" in l}
            self.assertEqual({("%s/%s" % (r[0], r[1]), r[5]) for r in dr}, off, gid)

    def test_relabel56_d9_rows_are_outprec1(self):
        """relabel56: the 56 D9-class rows ship as outprec:1 (never exact); none of the 33 P7-only dropped rows ships."""
        p = os.path.join(HERE, "data", "relabel56.tsv")
        keys = {tuple(l.split("\t")) for l in open(p).read().splitlines() if l and not l.startswith("#")}
        self.assertEqual(len(keys), 56)
        rows = self.rows()
        got = {(r[5], r[6], r[15], r[16]): r[17] for r in rows}
        pulled = {tuple(r[:2] + r[4:6]) for r in denyfail_rows()}        # denyfail1202: 10 of the 56 are pulled (rule broken on re-validation)
        self.assertEqual(len(keys & pulled), 9)                         # v1.4.7: one of the 10 back as outprec:1d (D122 denormal exception)
        for k in keys - pulled:
            self.assertEqual(got.get(k), D122_ROWS.get(k, "outprec:1"), k)
        for k in keys & pulled:
            self.assertNotIn(k, got)
        p7 = [l.split("\t") for l in open(os.path.join(HERE, "data", "valfix_dropped.tsv")).read().splitlines()
              if l and not l.startswith("#")]
        p7 = [r for r in p7 if r[6] == "P7"]
        self.assertEqual(len(p7), 33)
        shipped = {(r[5], r[6], r[15], r[16]) for r in rows}
        for r in p7:
            self.assertNotIn((r[0], r[1], r[4], r[5]), shipped)
            self.assertNotIn((r[2], r[3]), {(x[7], x[8]) for x in rows})

    def test_verified_record_matches_row_count(self):
        d = os.path.join(game.REPO, "games", "PPSA21564")
        rec = open(os.path.join(d, "metal-gfx-pairs.tsv.verified")).read()
        self.assertIn("reproduced=%d of %d" % (len(self.rows()), len(self.rows())), rec)


class AstroComputeAliasRowTests(unittest.TestCase):
    """keyalias 2026-11-27: the g17 alias row of a compute kernel whose KosmicKrisp key moved (computereval, box 3 M5 Pro, macOS 27.0)."""
    def rows(self):
        p = os.path.join(game.REPO, "games", "PPSA21564", "metal-shaders.tsv")
        return [l.split("\t") for l in open(p).read().splitlines() if re.match(r"^[0-9a-f]{32}\t", l)]

    def test_g17_alias_row_only_for_the_kernel_that_is_faster(self):
        g17 = [r for r in self.rows() if r[7] == "g17"]
        self.assertEqual([(r[2], r[5], r[8], r[9]) for r in g17], [("68d59c988691ec1a", "exact+rekeyef0b2622", "exact", "faster")])
        self.assertLess(float(g17[0][10]), 1.0)
        old = [r for r in self.rows() if r[2] == "ef0b262245d9f2dc"]
        self.assertEqual(len(old), 1)                                    # the old key row stays for every other class / build
        self.assertEqual((old[0][0], old[0][1], old[0][3]), (g17[0][0], g17[0][1], g17[0][3]))     # same program, spec and verified text
        keys = {r[2] for r in self.rows()}
        self.assertNotIn("33a534f1bb01ad53", keys)      # not faster: no row (7f80c1e6, the fba4b753 alias, is a g16 row since bestrows)

    def test_two_compute_rows_carry_rule_ulp4(self):
        """m4checks 2026-11-27 (USER): 83d00d01 / f55326d9 (relaxed mul+add vs explicit fma, at most 1 ulp on sane inputs) are rule ulp:4, nothing else is."""
        got = {r[2]: r[5 + 3] for r in self.rows() if r[2] in ("83d00d01e31034c3", "f55326d99d2e50dd")}
        self.assertEqual(got, {"83d00d01e31034c3": "ulp:4", "f55326d99d2e50dd": "ulp:4"})
        self.assertEqual(sorted({r[2] for r in self.rows() if r[8].startswith("ulp:")}), ["83d00d01e31034c3", "f55326d99d2e50dd"])

    def test_alias_key_has_a_guest_sidecar_entry(self):
        d = os.path.join(game.REPO, "games", "PPSA21564")
        guests = {l.split("\t")[1]: l.split("\t")[2] for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines() if l.startswith("cs\t")}
        self.assertEqual(guests["7f80c1e653ea1124"], guests["fba4b753afd16fb8"])
        self.assertEqual(guests["68d59c988691ec1a"], guests["ef0b262245d9f2dc"])
        self.assertEqual(guests["b98b48c2745e55a7"], guests["84b2db9850828961"])

    def test_g16_alias_row_only_for_the_kernel_that_is_faster_on_the_laptop(self):
        """osgaps 2026-11-27, M4 Pro laptop macOS 27.2.1: 84b2db98 > b98b48c2 timed B/A 0.883 0.879 0.881; ef0b2622 (1.09) and e1216d46 (1.13) slower. bestrows: fba4b753 > 7f80c1e6 pair PASS with the final tool, B/A 0.927 0.927 0.902."""
        al = [r for r in self.rows() if r[7] == "g16" and r[5].startswith("exact+rekey")]
        self.assertEqual([(r[2], r[5], r[8], r[9]) for r in al], [("b98b48c2745e55a7", "exact+rekey84b2db98", "exact", "faster"),
                                                                  ("7f80c1e653ea1124", "exact+rekeyfba4b753", "exact", "faster")])
        self.assertLess(float(al[0][10]), 1.0)
        self.assertEqual(al[1][10], "0.927")                                  # worst of 0.927 0.927 0.902 (18 us kernel)
        fb = [r for r in self.rows() if r[2] == "fba4b753afd16fb8"]
        self.assertEqual(len(fb), 1)                                          # the old key row stays
        self.assertEqual((fb[0][0], fb[0][1], fb[0][3], fb[0][4]), (al[1][0], al[1][1], al[1][3], al[1][4]))
        old = [r for r in self.rows() if r[2] == "84b2db9850828961"]
        self.assertEqual(len(old), 1)
        self.assertEqual((old[0][0], old[0][1], old[0][3]), (al[0][0], al[0][1], al[0][3]))
        keys = {r[2] for r in self.rows()}
        self.assertNotIn("33a534f1bb01ad53", keys)
        self.assertEqual([r[7] for r in self.rows() if r[2] == "68d59c988691ec1a"], ["g17"])    # ef0b2622's alias stays g17 only (slower on g16)


class AstroCscapDenyTests(unittest.TestCase):
    """cscapdeny 2026-12-03 (USER "check then pull"): compute rows whose exact rule failed on real captured 01.019 inputs
    (tests/data/cscap_dropped.tsv, tier CSCAP) are out of BOTH ASTRO lists for their class, no other row serves the pulled text on
    that class, the presence manifest says why, and the guest sidecar keeps a key only while a row still uses it."""
    REASON = "off:dropped-correctness:cscapdeny-1203"

    @staticmethod
    def dropped():
        p = os.path.join(HERE, "data", "cscap_dropped.tsv")
        return [l.split("\t") for l in open(p).read().splitlines() if l and not l.startswith("#")]

    def test_data_shape(self):
        d = self.dropped()
        self.assertEqual(len(d), 6)
        self.assertEqual(len({r[1] for r in d}), 5)                          # 5 texts, one of them on two classes
        for r in d:
            self.assertEqual(len(r), 6)
            self.assertRegex(r[0], r"^[0-9a-f]{16}$")
            self.assertRegex(r[1], r"^[0-9a-f]{64}$")
            self.assertEqual(r[4], "CSCAP")

    def test_rows_stay_out(self):
        expand = lambda c: ("g16", "g17", "g18") if c == "*" else (c,)
        for gid in ASTRO_IDS:
            d = os.path.join(game.REPO, "games", gid)
            rows = [l.split("\t") for l in open(os.path.join(d, "metal-shaders.tsv")).read().splitlines() if re.match(r"^[0-9a-f]{32}\t", l)]
            exp = {tuple(l.split("\t")[1:4]) for l in open(os.path.join(d, "metal-expected.tsv")).read().splitlines() if l.startswith("compute\t")}
            guests = {l.split("\t")[1] for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines() if l.startswith("cs\t")}
            for key, sha, _mode, cls, _t, _w in self.dropped():
                for c in expand(cls):
                    self.assertFalse([r for r in rows if r[2] == key and r[7] in (c, "*")], (gid, key, c))
                    self.assertFalse([r for r in rows if r[3] == sha and r[7] in (c, "*")], (gid, sha[:8], c))    # no alias row serves the text
                    if any(e[0] == key for e in exp):
                        self.assertIn((key, c, self.REASON), exp, (gid, key, c))
                self.assertEqual(key in guests, any(r[2] == key for r in rows), (gid, key))

    def test_sibling_perm_of_the_spec_mismatch_guest_still_ships(self):
        """7db3d851 has two keys; only the layout-fit perm failed, the other perm passed on the same capture and keeps its * row."""
        for gid in ASTRO_IDS:
            rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", gid, "metal-shaders.tsv")).read().splitlines() if re.match(r"^[0-9a-f]{32}\t", l)]
            self.assertEqual([r[7] for r in rows if r[2] == "8520f8897060e959"], ["*"], gid)



class AstroBestRowsTests(unittest.TestCase):
    """bestrows 2026-11-27 (USER): 5 g16 rows from the BEST / foliage candidate set (emitter modes only) and 3 g18 rows of g16 rows that are FASTER on M6."""
    def rows(self):
        p = os.path.join(game.REPO, "games", "PPSA21564", "metal-gfx-pairs.tsv")
        return [l.split("\t") for l in open(p).read().splitlines() if l.startswith("gfx\t")]

    def test_g16_rows_exact_faster_and_in_the_guest_sidecar(self):
        g = [r for r in self.rows() if r[14] == "autoval,bestrows-os27"]
        self.assertEqual(sorted((r[5][:8], r[6][:8], r[15], r[16], r[17], r[18]) for r in g), sorted([
            ("5fa94a60", "e692d52d", "fix6+vsperf", "g16", "exact", "faster"), ("af60b35a", "20a150f7", "fix6+vsperf", "g16", "exact", "faster"),
            ("509e2bf1", "e1ced2aa", "fix6+vsperf", "g16", "exact", "faster"), ("671e90bf", "0a7adc2a", "fix6+vsperf", "g16", "exact", "faster"),
            ("91f49fd3", "9b1fe280", "fix6+perfr+vsperf", "g16", "exact", "faster")]))
        for r in g:
            self.assertLess(float(r[19]), 0.95, r[5:7])
        d = os.path.join(game.REPO, "games", "PPSA21564")
        deny = {l.strip() for l in open(os.path.join(d, "fast-math-deny.txt")) if l.strip() and not l.startswith("#")}
        guests = [l.split("\t") for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines() if l.startswith(("vs\t", "fs\t"))]
        for r in g:
            self.assertTrue([x for x in guests if x[0] == "vs" and x[1] == r[5]], r[5])
            fsg = [x for x in guests if x[0] == "fs" and x[1] == r[6]]
            self.assertTrue(fsg, r[6])
            for x in fsg:
                self.assertIn(x[2], deny)

    def test_029f39ac_xf13_text_stays_out(self):
        """029f39ac/7e08c3be fix6+xf=13 was a candidate (timed FASTER 3x) but its text is a shipgate FAIL (tests/data/valfix_dropped.tsv): no row."""
        self.assertFalse([r for r in self.rows() if r[7].startswith("f17710c143b574e7")])

    def test_g18_rows_copy_the_g16_text(self):
        g18 = [r for r in self.rows() if r[14] == "autoval,m6flags-bestrows"]
        self.assertEqual(sorted((r[5][:8], r[6][:8], r[19]) for r in g18), [("30694d82", "498960f2", "0.6802"), ("9b8c69da", "90c2ee57", "0.9005")])   # e6452675/70ffd7b9 g18 pulled by denyfail1202 (exact rule, 1 word on M6)
        for r in g18:
            self.assertEqual((r[16], r[17], r[18]), ("g18", "exact", "faster"))
            self.assertLess(float(r[19]), 0.95)
            twin = [x for x in self.rows() if x[16] == "g16" and x[5] == r[5] and x[6] == r[6]]
            self.assertEqual(len(twin), 1, r[5:7])
            self.assertEqual((twin[0][7], twin[0][8], twin[0][15]), (r[7], r[8], r[15]))      # same text, same mode as the g16 row


# Near-exact rules a Metal list row may carry (column 18). A new rule needs a decisions entry and the validator change first.
# outprec:1d (USER 2026-12-02 "Allow denormal-only", D122): outprec:1, plus a lane beyond 1 unit passes when both values are zero/subnormal
# in the RT's f16/f32 format and differ by at most that format's smallest normal (never unorm/packed/integer RTs, NaN/inf, buffers).
REGISTERED_RULES = ("exact", "outprec:1", "outprec:2", "outprec:2,nanedge", "outprec:1d", "edgeword:32", "edgeword:32,vary:1e-3", "prepack-f16ulp:2")
D122_ROWS = {("6b84023b62d7e3e7", "c9d177f337fe0935", "fix6+perfr+xf=3", "g16"): "outprec:1d"}


class RuleRegistryTests(unittest.TestCase):
    def test_every_row_rule_is_registered(self):
        for gid in ASTRO_IDS:
            for l in open(os.path.join(game.REPO, "games", gid, "metal-gfx-pairs.tsv")).read().splitlines():
                if l.startswith("gfx\t"):
                    self.assertIn(l.split("\t")[17], REGISTERED_RULES, (gid, l.split("\t")[5:7]))

    def test_denormal_rule_rows(self):
        """v1.4.7 (D122): exactly the g16 world-map row ships as outprec:1d in both ASTRO lists, with the texts it was re-validated with;
        its g17 and g18 rows stay pulled (own-class box FAIL)."""
        for gid in ASTRO_IDS:
            rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", gid, "metal-gfx-pairs.tsv")).read().splitlines() if l.startswith("gfx\t")]
            d = [r for r in rows if r[17] == "outprec:1d"]
            self.assertEqual({(r[5], r[6], r[15], r[16]): r[17] for r in d}, D122_ROWS, gid)
            self.assertEqual((d[0][7][:8], d[0][8][:8]), ("26249e5a", "6d0dd204"))
            self.assertFalse([r for r in rows if (r[5], r[6]) == ("6b84023b62d7e3e7", "c9d177f337fe0935") and r[16] in ("g17", "g18")], gid)
            exp = open(os.path.join(game.REPO, "games", gid, "metal-expected.tsv")).read().splitlines()
            self.assertIn("gfx\t6b84023b62d7e3e7/c9d177f337fe0935\tg16\tship\t1", exp)
            guests = open(os.path.join(game.REPO, "games", gid, "metal-guests.tsv")).read().splitlines()
            self.assertIn("fs\tc9d177f337fe0935\t0f2fb49469523911", guests)


LAPTOP = ("g16", "*")      # the classes the laptop GPU (M4 family) reads: its own class row first, else the every-Mac row
VS_OK = ("VERIFIED", "VERIFIED_ULP4")


G18 = ("g18", "*")          # the classes an M6 (g18val, v1.4.8) reads


def ctlvs_record(name="ctlvs019.tsv"):
    """tests/data/ctlvs019.tsv (grass019, v1.4.7, laptop g16) or another class's record (g18val019.tsv, v1.4.8, M6 g18): pair lines
    {(kk_vs, kk_fs): (state, sha256_vs, verdict, position words)}, row lines."""
    rec = [l.split("\t") for l in open(os.path.join(HERE, "data", name)).read().splitlines() if l and not l.startswith("#")]
    pairs = {(c[1], c[2]): (c[3], c[4], c[5], c[6]) for c in rec if c[0] == "pair"}
    return pairs, [c[1:] for c in rec if c[0] == "row"]


def class_rows(rows, kv, kf, cls="g16"):
    """the rows of pair kv/kf a Mac of GPU class cls reads: its own class rows, else the every-Mac rows"""
    own = [r for r in rows if (r[5], r[6]) == (kv, kf) and r[16] == cls]
    return own or [r for r in rows if (r[5], r[6]) == (kv, kf) and r[16] == "*"]


def laptop_rows(rows, kv, kf):
    """the rows of pair kv/kf the laptop class reads: its g16 rows, else its every-Mac rows"""
    return class_rows(rows, kv, kf, "g16")


def vs_exact_problems(rows, pairs, cls="g16", kept_elsewhere=None):
    """grass019 list gate (VS exact) for the record of GPU class cls: a KEPT pair needs a passing vertex check (verdict VERIFIED /
    VERIFIED_ULP4, 0 position words) of exactly the vertex text that class reads (sha256_vs), with the vsmodes float model in every row
    of the pair. A DROPPED pair has no row, except rows of a class whose own record keeps it (kept_elsewhere: {class: {pair}},
    v1.4.8 per-class sets) - and then none that this class reads (no every-Mac row)."""
    out = []
    ke = kept_elsewhere or {}
    for (kv, kf), (state, vs, verdict, pos) in sorted(pairs.items()):
        allr = [r for r in rows if (r[5], r[6]) == (kv, kf)]
        if state == "drop":
            left = [r for r in allr if (kv, kf) not in ke.get(r[16], ())]
            if left:
                out.append("%s_%s: dropped pair still has %d row(s)" % (kv, kf, len(left)))
            continue
        if verdict not in VS_OK or pos != "0":
            out.append("%s_%s: kept without a passing vertex check (%s, %s position words)" % (kv, kf, verdict, pos))
        lr = class_rows(rows, kv, kf, cls)
        if not lr:
            out.append("%s_%s: kept pair has no %s row" % (kv, kf, "laptop" if cls == "g16" else cls))
        for r in lr:
            if r[7] != vs:
                out.append("%s_%s %s: vertex text %s is not the checked one" % (kv, kf, r[16], r[7][:8]))
        for r in allr:
            if "vsmodes" not in r[15].split("+"):
                out.append("%s_%s %s: mode %s lacks vsmodes" % (kv, kf, r[16], r[15]))
    return out


def twin_open(rows, pairs, classes=LAPTOP):
    """grass019 list gate (twin closure): an LOD-stats group (same vertex + pixel program and specialization) that holds a kept pair keeps
    both its instrumented (mipstats) and plain (twin) rows on the record's classes (laptop: g16 + *, M6: g18 + *), else the driver and our
    text alternate on that cadence. Vertex-only (depth) rows have no twin. Returns the open groups."""
    kept = {k for k, v in pairs.items() if v[0] == "keep"}
    g = {}
    for r in rows:
        if r[16] in classes and r[3] != "-":
            e = g.setdefault((r[1], r[2], r[3], r[4]), [set(), set()])
            e[0].add(r[9].replace("mesh-", "")); e[1].add((r[5], r[6]))
    return sorted(k for k, (var, ps) in g.items() if ps & kept and var != {"mipstats", "twin"})


class AstroVsExactGateTests(unittest.TestCase):
    """grass019 (v1.4.7, USER 2026-12-03 "black flicker is gone"): the 01.019 pair rows with vertex texts regenerated as <mode>+vsmodes
    (exact positions against KosmicKrisp's own vertex text) and the pairs left to KosmicKrisp (tests/data/ctlvs019.tsv)."""
    V, F = "1" * 32, "2" * 32

    def row(self, kv, kf, variant="twin", vs="a" * 64, mode="fix6+vsmodes", cls="g16", ps=None):
        return ["gfx", self.V, "3" * 16 + ":0", ps or self.F, "4" * 16 + ":0", kv, kf, vs, "b" * 64, variant, "0:0", "0:0:92", "1",
                "0:0:0:0:0:0:0:15:f:4", "autoval", mode, cls, "exact", "faster", "0.9"]

    def test_vs_exact_on_synthetic_rows(self):
        a, b, d = ("a1" * 8, "b1" * 8), ("a2" * 8, "b2" * 8), ("a3" * 8, "b3" * 8)
        pairs = {a: ("keep", "a" * 64, "VERIFIED", "0"), b: ("keep", "c" * 64, "VERIFIED_ULP4", "0"), d: ("drop", "-", "FAIL", "0")}
        good = [self.row(*a, variant="mipstats"), self.row(*b, vs="c" * 64), self.row(*b, vs="e" * 64, cls="g18", mode="fix6+xf=7+vsmodes")]
        self.assertEqual(vs_exact_problems(good, pairs), [])
        self.assertIn("dropped pair", vs_exact_problems(good + [self.row(*d, cls="g17")], pairs)[0])          # a drop leaves every class
        self.assertIn("not the checked one", vs_exact_problems([self.row(*a, vs="f" * 64), good[1]], pairs)[0])
        self.assertIn("lacks vsmodes", vs_exact_problems([self.row(*a, mode="fix6"), good[1]], pairs)[0])
        self.assertIn("lacks vsmodes", vs_exact_problems(good + [self.row(*a, cls="g17", mode="fix6+vsperf")], pairs)[0])
        self.assertIn("no laptop row", vs_exact_problems([self.row(*a, cls="g18"), good[1]], pairs)[0])
        # the laptop reads its own class row before the every-Mac row: an unchecked * text beside a checked g16 row is not what it draws
        self.assertEqual(vs_exact_problems([self.row(*a), self.row(*a, cls="*", vs="9" * 64), good[1]], pairs), [])
        self.assertIn("not the checked one", vs_exact_problems([self.row(*a, cls="*", vs="9" * 64), good[1]], pairs)[0])
        for bad in (("keep", "a" * 64, "VERIFIED", "3"), ("keep", "a" * 64, "SKIP", "-"), ("keep", "a" * 64, "FAIL", "0")):
            self.assertIn("passing vertex check", vs_exact_problems(good, {**pairs, a: bad})[0])

    def test_twin_closure_on_synthetic_rows(self):
        a, b = ("a1" * 8, "b1" * 8), ("a2" * 8, "b2" * 8)
        pairs = {a: ("keep", "a" * 64, "VERIFIED", "0"), b: ("keep", "a" * 64, "VERIFIED", "0")}
        both = [self.row(*a, variant="mipstats"), self.row(*b, variant="twin")]
        self.assertEqual(twin_open(both, pairs), [])
        self.assertEqual(len(twin_open(both[:1], pairs)), 1)                                     # instrumented row alone: open
        self.assertEqual(len(twin_open(both[1:], pairs)), 1)                                     # plain row alone: open
        self.assertEqual(twin_open([self.row(*a, variant="mesh-twin"), self.row(*b, variant="mipstats")], pairs), [])
        self.assertEqual(twin_open([self.row(*a, variant="mipstats", cls="g18")], pairs), [])    # other GPU classes: not the laptop
        self.assertEqual(twin_open([self.row(*a, variant="mipstats", ps="-")], pairs), [])       # vertex-only (depth) row: no twin
        self.assertEqual(twin_open(both[:1], {b: pairs[b]}), [])                                 # a group without a kept pair is not gated
        self.assertEqual(len(twin_open([self.row(*a, variant="mipstats"), self.row(*b, variant="twin", ps="5" * 32)], pairs)), 2)

    def test_eu_list_passes_the_gate(self):
        pairs, regen = ctlvs_record()
        self.assertEqual(len(pairs), 88)
        self.assertEqual(sum(1 for v in pairs.values() if v[0] == "keep"), 43)
        self.assertEqual(sum(1 for v in pairs.values() if v[0] == "drop"), 45)
        rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", "PPSA21567", "metal-gfx-pairs.tsv")).read().splitlines()
                if l.startswith("gfx\t")]
        self.assertEqual(len(rows), 454)        # 465 in v1.4.7; v1.4.8: g17twin -7 (g17), g18val -6 +2 (g18)
        g18, _ = ctlvs_record("g18val019.tsv")
        g18keep = {p for p, v in g18.items() if v[0] == "keep"}
        self.assertEqual(vs_exact_problems(rows, pairs, kept_elsewhere={"g18": g18keep}), [])
        self.assertEqual(twin_open(rows, pairs), [])
        have = {(r[5], r[6], r[16], r[15], r[7], r[8]) for r in rows}
        out = set(g17twin_record()[1])  # v1.4.8 g17twin: rows taken out later
        for c in regen:              # every regenerated row ships with its new vertex text and its unchanged fragment text
            if tuple(c[:3]) in out:
                continue
            if c[2] == "g18" and g18.get((c[0], c[1]), ("keep",))[0] == "drop":
                continue                 # ... except a g18 row of a pair the M6 check dropped (g18val019.tsv)
            self.assertEqual(c[4], "+".join([t for t in c[3].split("+") if t != "base"] + ["vsmodes"]), c[:3])
            self.assertIn((c[0], c[1], c[2], c[4], c[6], c[7]), have, c[:3])
            self.assertNotEqual(c[5], c[6], c[:3])

    def test_eu_list_passes_the_g18_gate(self):
        # v1.4.8 g18val (M6 box 2, 2026-12-04): the class g18 reads exactly the regenerated texts that passed on M6
        g18, back = ctlvs_record("g18val019.tsv")
        self.assertEqual((len(g18), sum(1 for v in g18.values() if v[0] == "keep")), (50, 25))
        rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", "PPSA21567", "metal-gfx-pairs.tsv")).read().splitlines()
                if l.startswith("gfx\t")]
        lap, _ = ctlvs_record()
        # g16 rows follow the laptop record, g17 rows the M5 record (g17val, judged there): here only what g18 reads
        ke = {"g16": {p for p, v in lap.items() if v[0] == "keep"}, "g17": set(g18)}
        self.assertEqual(vs_exact_problems(rows, g18, cls="g18", kept_elsewhere=ke), [])
        self.assertEqual(twin_open(rows, g18, G18), [])
        have = {(r[5], r[6], r[16], r[15], r[7], r[8]) for r in rows}
        for c in back:               # every row back for g18 ships with its regenerated vertex text and its unchanged fragment text
            self.assertIn((c[0], c[1], "g18", c[4], c[6], c[7]), have, c[:3])

    def test_jp_list_unchanged(self):
        # the 01.007 list is not part of this change (no 01.007 input to re-check it): none of its rows carries a grass019 text
        pairs, regen = ctlvs_record()
        new = {c[6] for c in regen}
        rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", "PPSA21564", "metal-gfx-pairs.tsv")).read().splitlines()
                if l.startswith("gfx\t")]
        self.assertFalse([r for r in rows if r[7] in new])


def g17twin_record():
    """tests/data/g17twin019.tsv (v1.4.8): {LOD-stats group: set of fragment variants the M5 pipeline list holds}, [dropped (kk_vs, kk_fs, class)]"""
    rec = [l.split("\t") for l in open(os.path.join(HERE, "data", "g17twin019.tsv")).read().splitlines() if l and not l.startswith("#")]
    groups = {tuple(c[1:5]): {"mipstats" if v == "0" else "twin" for v in c[5].split(",")} for c in rec if c[0] == "group"}
    return groups, [tuple(c[1:4]) for c in rec if c[0] == "drop"]


def class_twin_open(rows, cls, groups):
    """g17twin list gate: on GPU class cls (its own rows + the every-Mac rows), a LOD-stats group whose pipeline list holds BOTH fragment
    variants on that class (groups: measured on that GPU) keeps both its instrumented (mipstats) and plain (twin) rows, or neither.
    A group that runs only one variant there may have that one row. Vertex-only (depth) rows have no twin. Returns the open groups."""
    g = {}
    for r in rows:
        if r[16] in (cls, "*") and r[3] != "-":
            g.setdefault((r[1], r[2], r[3], r[4]), set()).add(r[9].replace("mesh-", ""))
    return sorted(k for k, var in g.items() if groups.get(k) == {"mipstats", "twin"} and var != {"mipstats", "twin"})


class AstroG17TwinGateTests(unittest.TestCase):
    """v1.4.8 g17twin (box 3 M5, 2026-12-04): no one-sided LOD-stats group on g17 where M5 runs both fragment variants."""
    row = AstroVsExactGateTests.row
    V, F = AstroVsExactGateTests.V, AstroVsExactGateTests.F

    def test_class_twin_on_synthetic_rows(self):
        V, F = self.V, self.F
        both = {(V, "3" * 16 + ":0", F, "4" * 16 + ":0"): {"mipstats", "twin"}}
        one = {(V, "3" * 16 + ":0", F, "4" * 16 + ":0"): {"twin"}}
        a, b = ("a1" * 8, "b1" * 8), ("a2" * 8, "b2" * 8)
        m = self.row(*a, variant="mipstats", cls="g17")
        t = self.row(*b, variant="twin", cls="g17")
        self.assertEqual(class_twin_open([m, t], "g17", both), [])
        self.assertEqual(len(class_twin_open([m], "g17", both)), 1)                           # instrumented alone, both run: open
        self.assertEqual(len(class_twin_open([t], "g17", both)), 1)                           # plain alone, both run: open
        self.assertEqual(class_twin_open([t], "g17", one), [])                                # only the plain variant runs: fine
        self.assertEqual(class_twin_open([m], "g17", {}), [])                                 # no M5 evidence for the group: not gated
        self.assertEqual(class_twin_open([m, self.row(*b, variant="mesh-twin", cls="*")], "g17", both), [])  # every-Mac twin closes it
        self.assertEqual(class_twin_open([m, self.row(*b, variant="twin", cls="g16")], "g17", both)[0][0], V)  # another class does not
        self.assertEqual(class_twin_open([self.row(*a, variant="mipstats", cls="g17", ps="-")], "g17",
                                         {(V, "3" * 16 + ":0", "-", "4" * 16 + ":0"): {"mipstats", "twin"}}), [])     # vertex-only row

    def test_eu_list_has_no_open_g17_twin(self):
        groups, drops = g17twin_record()
        self.assertEqual(len(groups), 22)
        self.assertEqual(sum(1 for v in groups.values() if v == {"mipstats", "twin"}), 15)
        self.assertEqual(len(drops), 7)
        rows = [l.split("\t") for l in open(os.path.join(game.REPO, "games", "PPSA21567", "metal-gfx-pairs.tsv")).read().splitlines()
                if l.startswith("gfx\t")]
        self.assertEqual(class_twin_open(rows, "g17", groups), [])
        have = {(r[5], r[6], r[16]) for r in rows}
        for d in drops:
            self.assertNotIn(d, have)
        exp = [l.split("\t") for l in open(os.path.join(game.REPO, "games", "PPSA21567", "metal-expected.tsv")).read().splitlines()
               if l.startswith("gfx\t")]
        off = {(e[1], e[2]): e[3] for e in exp}
        for kv, kf, cls in drops:
            self.assertEqual(off[(kv + "/" + kf, cls)], "off:dropped-correctness:g17twin-1204")

class AstroClassGateTests(unittest.TestCase):
    """v1.4.8 per-class row sets (g18val 2026-12-04): the VS exact + twin closure gate read for another GPU class (synthetic rows)."""
    V, F, row = AstroVsExactGateTests.V, AstroVsExactGateTests.F, AstroVsExactGateTests.row

    def test_class_rows_reads_own_class_first(self):
        a = ("a1" * 8, "b1" * 8)
        star, g18 = self.row(*a, cls="*", vs="9" * 64), self.row(*a, cls="g18", vs="8" * 64)
        self.assertEqual(class_rows([star, g18], *a, cls="g18"), [g18])
        self.assertEqual(class_rows([star, g18], *a, cls="g17"), [star])
        self.assertEqual(class_rows([star, g18], *a), [star])                       # the laptop reads the every-Mac row
        self.assertEqual(laptop_rows([star, g18], *a), [star])

    def test_vs_exact_for_g18(self):
        a, b = ("a1" * 8, "b1" * 8), ("a2" * 8, "b2" * 8)
        pairs = {a: ("keep", "a" * 64, "VERIFIED", "0"), b: ("drop", "-", "FAIL", "0")}
        rows = [self.row(*a, cls="g18"), self.row(*a, cls="g16", vs="c" * 64)]     # g18 reads its own row: the g16 text is not judged here
        self.assertEqual(vs_exact_problems(rows, pairs, cls="g18"), [])
        self.assertIn("no g18 row", vs_exact_problems([self.row(*a, cls="g16")], pairs, cls="g18")[0])
        self.assertIn("not the checked one", vs_exact_problems([self.row(*a, cls="*", vs="c" * 64)], pairs, cls="g18")[0])
        # a pair dropped on g18 may keep the rows of a class whose own record keeps it, never an every-Mac row (g18 would read it)
        self.assertIn("dropped pair", vs_exact_problems(rows + [self.row(*b, cls="g16")], pairs, cls="g18")[0])
        self.assertEqual(vs_exact_problems(rows + [self.row(*b, cls="g16")], pairs, cls="g18", kept_elsewhere={"g16": {b}}), [])
        self.assertIn("dropped pair", vs_exact_problems(rows + [self.row(*b, cls="*")], pairs, cls="g18", kept_elsewhere={"g16": {b}})[0])

    def test_twin_closure_for_g18(self):
        a, b = ("a1" * 8, "b1" * 8), ("a2" * 8, "b2" * 8)
        pairs = {a: ("keep", "a" * 64, "VERIFIED", "0"), b: ("keep", "a" * 64, "VERIFIED", "0")}
        one = [self.row(*a, variant="mipstats", cls="g18")]
        self.assertEqual(len(twin_open(one, pairs, G18)), 1)
        self.assertEqual(twin_open(one, pairs), [])                                   # the laptop does not read g18 rows
        self.assertEqual(twin_open(one + [self.row(*b, variant="twin", cls="*")], pairs, G18), [])


def denyfail_rows():
    """tests/data/valfix_dropped.tsv rows of tier DENYFAIL (2026-12-02): kk_vs kk_fs sha256_vs sha256_fs mode class tier reason"""
    p = os.path.join(HERE, "data", "valfix_dropped.tsv")
    return [l.split("\t") for l in open(p).read().splitlines() if l and not l.startswith("#") and l.split("\t")[6] == "DENYFAIL"]


REKEY_ROW_RE = re.compile(r"^rekey-([0-9a-f]{8})-([0-9a-f]{8})(?:,pendval)?$")   # an alias row's whole evidence (the checker allows 48 characters)


def pair_alias_problems(rows, guests):
    """folfix2: why the alias rows (evidence rekey-<old vs 8>-<old fs 8>,pendval) of a pair list are not sound. rows: split gfx rows,
    guests: {(stage, kk key): {guest hash}}. An alias row must repeat ONE listed row of its class (same program digests, specialization,
    texts, state columns, mode, rule, verdict, B/A) under another pair, and its keys must belong to the guest shaders of that row's keys."""
    out = []
    alias = lambda r: REKEY_ROW_RE.match(r[14])
    plain = [r for r in rows if not alias(r)]
    for r in rows:
        m = alias(r)
        if not m:
            if "pendval" in r[14] or "rekey-" in r[14]:
                out.append("%s_%s: an alias row's evidence is exactly rekey-<vs 8>-<fs 8>,pendval" % (r[5], r[6]))
            continue
        ov, of = m.groups()
        src = [o for o in plain if o[5].startswith(ov) and o[6].startswith(of) and o[16] == r[16]]
        if len({(o[5], o[6]) for o in src}) != 1:
            out.append("%s_%s: no single listed pair %s/%s for class %s" % (r[5], r[6], ov, of, r[16]))
            continue
        o = src[0]
        if (o[5], o[6]) == (r[5], r[6]):
            out.append("%s_%s: an alias row must carry another pair than its source" % (r[5], r[6]))
        same = lambda a, b: a[1:5] == b[1:5] and a[7:14] == b[7:14] and a[15:] == b[15:]
        if not any(same(x, r) for x in src):
            out.append("%s_%s: differs from its source row in more than the pair" % (r[5], r[6]))
        for st, new, old in (("vs", r[5], o[5]), ("fs", r[6], o[6])):
            g_new, g_old = guests.get((st, new), set()), guests.get((st, old), set())
            if not g_new or not g_new <= g_old:
                out.append("%s_%s: %s key %s is not recorded for the guest shader of %s" % (r[5], r[6], st, new, old))
    return out


class AstroPairAliasRowTests(unittest.TestCase):
    """folfix2 2026-11-27: alias rows for pairs whose KosmicKrisp canonical key moved with the v1.4 Kyty base (pending validation)."""
    V, F, T = "1" * 32, "2" * 32, "a" * 64

    def row(self, kv, kf, ev="autoval", cls="g16", text=None, ba="0.9"):
        return ["gfx", self.V, "3" * 16 + ":0", self.F, "4" * 16 + ":0", kv, kf, text or self.T, "b" * 64, "twin", "0:0", "0:0:92", "1", "0:0:0:0:0:0:0:15:f:4",
                ev, "fix6", cls, "exact", "faster", ba]

    def test_rule_on_synthetic_rows(self):
        old, new = ("a1" * 8, "b1" * 8), ("c1" * 8, "d1" * 8)
        g = {("vs", old[0]): {"e" * 16}, ("fs", old[1]): {"f" * 16}, ("vs", new[0]): {"e" * 16}, ("fs", new[1]): {"f" * 16}}
        tok = "rekey-%s-%s,pendval" % (old[0][:8], old[1][:8])
        good = [self.row(*old), self.row(*new, ev=tok)]
        self.assertEqual(pair_alias_problems(good, g), [])
        self.assertEqual(pair_alias_problems([self.row(*old)], g), [])                                    # no alias rows: nothing to say
        bad = lambda rows, gg=g: pair_alias_problems(rows, gg)
        self.assertIn("exactly rekey", bad([self.row(*old), self.row(*new, ev="autoval,pendval")])[0])    # pendval without its source row
        self.assertIn("exactly rekey", bad([self.row(*old), self.row(*new, ev="autoval," + tok)])[0])
        self.assertEqual(bad([self.row(*old), self.row(*new, ev=tok[:-8])]), [])                         # rekeymerge: a validated alias row (no pendval) is sound
        self.assertIn("exactly rekey", bad([self.row(*old), self.row(*new, ev=tok[:-8] + ",pend")])[0])  # any other suffix is refused
        self.assertIn("no single listed pair", bad([self.row(*new, ev=tok)])[0])                           # the source row is gone
        self.assertIn("no single listed pair", bad([self.row(*old, cls="g18"), self.row(*new, ev=tok)])[0])   # source only in another class
        self.assertIn("another pair", bad([self.row(*old), self.row(*old, ev=tok)])[0])
        self.assertIn("more than the pair", bad([self.row(*old), self.row(*new, ev=tok, text="c" * 64)])[0])   # another text
        self.assertIn("more than the pair", bad([self.row(*old), self.row(*new, ev=tok, ba="0.5")])[0])        # another timing claim
        wrong = {**g, ("fs", new[1]): {"9" * 16}}                                                          # the new fragment key is another guest shader
        self.assertIn("not recorded for the guest", bad(good, wrong)[0])
        self.assertIn("not recorded for the guest", bad(good, {k: v for k, v in g.items() if k[1] != new[0]})[0])   # no sidecar row
        import importlib.util
        spec = importlib.util.spec_from_file_location("nps5_check", os.path.join(game.REPO, "scripts", "nps5_check.py"))
        chk = importlib.util.module_from_spec(spec); spec.loader.exec_module(chk)
        line = "\t".join(self.row(*new, ev=tok)).encode()                                                 # the checker takes the evidence form
        self.assertTrue(chk.METAL_GFX_ROW3_RE.match(line))

    def real(self):
        d = os.path.join(game.REPO, "games", "PPSA21564")
        rows = [l.split("\t") for l in open(os.path.join(d, "metal-gfx-pairs.tsv")).read().splitlines() if l.startswith("gfx\t")]
        guests = {}
        for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines():
            f = l.split("\t")
            if len(f) == 3 and f[0] in ("vs", "fs"):
                guests.setdefault((f[0], f[1]), set()).add(f[2])
        return rows, guests

    def test_astro_alias_rows_are_sound(self):
        rows, guests = self.real()
        self.assertEqual(pair_alias_problems(rows, guests), [])

    def test_astro_atomic_vertex_aliases(self):
        """Set 1: the 9 vertex shaders with a float atomic max (7 Sky Garden foliage + 2 others), exact new vertex key per old key (rowkey,
        work/research/folfix2-2026-11-27.md), all 8 g16 foliage rows covered, every row still pending validation."""
        rows, _ = self.real()
        want = {"4e832ad6e06dadb4": "c896f56d96959591", "52ed886c3e2db1a5": "3cbdead3087a3b9b", "664068b256513b13": "e64526757d69d643",
                "9e7ca1d0543f2ea9": "71064d62644e15bc", "afb0260edaa9599d": "6450e8d7401febb2", "d1c15bc8138ca5fb": "7cd7295616b14c41",
                "f347191aba839bf5": "07c231aaec915562", "39478dacd8a02253": "75f24040fe7a4fc5", "b1c17b27db220a80": "abf97253b36aacd1"}
        old8 = {k[:8]: k for k in want}
        al = [r for r in rows if REKEY_ROW_RE.match(r[14])]
        self.assertEqual([r for r in rows if "pendval" in r[14]], [])   # rekeymerge: no alias row is pending in the release list (no mesh alias rows: the mesh rows are plain rows)
        moved = [r for r in al if REKEY_ROW_RE.match(r[14]).group(1) in old8 and not r[5].startswith(REKEY_ROW_RE.match(r[14]).group(1))]
        self.assertEqual(len(moved), 12)    # rekeymerge: the two 07c231aa rows (no reproducible A text) are dropped
        for r in moved:
            self.assertEqual(r[5], want[old8[REKEY_ROW_RE.match(r[14]).group(1)]])
        self.assertEqual({r[5] for r in moved}, set(want.values()) - {"07c231aaec915562"})
        g16 = sorted((r[14][6:23], r[5][:8], r[6][:8]) for r in moved if r[16] == "g16")
        self.assertEqual(g16, [("4e832ad6-c9aa9169", "c896f56d", "50e4d770"), ("52ed886c-266ce5e7", "3cbdead3", "6aa6cde8"),
                               ("52ed886c-ccf8c6db", "3cbdead3", "f9ac37e2"), ("664068b2-46a52ea0", "e6452675", "70ffd7b9"),
                               ("9e7ca1d0-ff4af8d8", "71064d62", "629f8da4"), ("afb0260e-ff4af8d8", "6450e8d7", "629f8da4"),
                               ("d1c15bc8-46a52ea0", "7cd72956", "70ffd7b9")])
        for k in want:                                                       # the old rows stay (older Kyty builds, older caches)
            self.assertTrue([r for r in rows if r[5] == k and "pendval" not in r[14]], k)

    def test_astro_fragment_only_aliases(self):
        """Set 2: 93 rows whose vertex key is the old one and whose fragment key moved; with set 1 that is every alias row. No alias row
        claims more than its source (same class, verdict and B/A: the claim is re-measured before pendval goes)."""
        rows, _ = self.real()
        al = [r for r in rows if REKEY_ROW_RE.match(r[14])]
        tok = lambda r: REKEY_ROW_RE.match(r[14]).groups()
        fs_only = [r for r in al if r[5].startswith(tok(r)[0])]
        mesh = [r for r in al if r[9].startswith("mesh")]
        al, fs_only = [r for r in al if r not in mesh], [r for r in fs_only if r not in mesh]
        self.assertEqual((len(al), len(fs_only)), (88, 76))      # denyfail1202 (2026-12-02): 7 fragment-only alias rows pulled from 95 / 83; 97 / 85 less the 2 alias rows of 70e345eb that stay dropped (2026-12-01);      # rekeymerge: 107 - 11 dropped, 383alias: one of them (383bf9ae/001316dd g16) restored under outprec:1
        for r in fs_only:
            self.assertFalse(r[6].startswith(tok(r)[1]), r[6])
        by_cls = {}
        for r in al:
            by_cls[r[16]] = by_cls.get(r[16], 0) + 1
        self.assertEqual(by_cls, {"*": 5, "g16": 48, "g17": 5, "g18": 30})    # denyfail1202: g16 -4, g18 -3 from 52 / 33; 53 / 34 less 1 + 1 (70e345eb alias rows, 2026-12-01 shipgate)
        self.assertEqual(len(rows) - len(al) - len(mesh), 405)               # v1.4.7: +1 (g16 world-map row back as outprec:1d, D122); denyfail1202: 25 plain rows pulled from 429; 433 less the 4 non-alias rows of 70e345eb / f36e436c (2026-12-01 shipgate); 433 = the v1.4.4 rows are all still there (352 + the 9 mesh rows, plain rows) + 8 bestrows rows + 64 g17add rows
        self.assertFalse([r for r in al if r[9].startswith("mesh")])         # mesh pipelines: test_astro_mesh_rows

    def test_astro_mesh_rows(self):
        """meshback 2026-11-27: the 9 mesh-twin rows (g16 5, g17 2, g18 2) under the pair KosmicKrisp gives their pipelines after the Kyty mesh
        precision fix (rowkey.py with patch 0044's canonical mesh key, final tool fp-8c4b096b). Plain rows (the pre-fix rows are not listed):
        one mesh key per old one (all 5 pairs share one guest mesh program), the fragment key moved only for the fb6239fe rows."""
        rows, guests = self.real()
        mesh = [r for r in rows if r[9].startswith("mesh")]
        self.assertEqual({r[9] for r in mesh}, {"mesh-twin"})
        got = sorted((r[16], r[5], r[6]) for r in mesh)
        fb = [("4cfed5ecb35fda81", "1ddfff5e6fcff57c"), ("4cfed5ecb35fda81", "defd4f564acba8ce")]
        g16 = [("739f3fc213b3e04d", "88fed1657d7c535c"), ("739f3fc213b3e04d", "ff81917e43b7d772"), ("35689ac49e4816bd", "15a08f9f5aa7e37c")] + fb
        self.assertEqual(got, sorted([("g16",) + x for x in g16] + [(c,) + x for c in ("g17", "g18") for x in fb]))
        for r in mesh:
            self.assertEqual((r[15] == "fix6+meshspill"), r[16] == "g16")     # g16 spills the guest LDS (patch 0030), g17 / g18 do not
            self.assertEqual((r[17], r[18]), ("exact", "faster"))
            self.assertNotIn("pendval", r[14])
            self.assertEqual(guests.get(("vs", r[5])), {"c739f9614016bed4"})   # every mesh key is the one guest mesh program
        self.assertEqual({r[7] for r in mesh if r[16] == "g16"}, {"ee0bd14226f02129bc7b1bff61be6a82b0092b0ead2a2e078aa9a5fad952f635"})
        self.assertEqual({r[7] for r in mesh if r[16] != "g16"}, {"dc562afbb8318b9589e39522f33ddd4c608904add21f3486928184f3e82464a7"})


class Ue5RowTests(Base):
    """UE5 extraction profile rows (cache code=ue5 + ue5 decoder row): every form the schema accepts or refuses, synthetic values only."""
    UE5C, UE5, UE5ENV = CheckTests.UE5C, CheckTests.UE5, CheckTests.UE5ENV

    def errs(self, ue5=None, cache=None, extra=""):
        rows = (cache if cache is not None else self.UE5C) + (ue5 if ue5 is not None else self.UE5) + self.UE5ENV + extra
        return self.check(game_tsv=GAME + rows)[0]

    def test_decoder_forms(self):
        for dec, ok in (("0x926510", True), ("0xABCDEF01", True), ("0xabcdef01", True), ("0x1", True), ("0xFFFFFFFFFFFFFFFF", True),
                        ("0x", False), ("0X926510", False), ("926510", False), ("0xZZ", False), ("0x92 6510", False), ("-0x1", False), ("", False)):
            e = self.errs(ue5="ue5\tdecoder=%s\tfp=1f82e44a65371db3\tabi=oodlelz14\n" % dec)
            self.assertEqual(e == [], ok, (dec, e))

    def test_fingerprint_forms(self):
        for fp, ok in (("1f82e44a65371db3", True), ("0000000000000000", True), ("1F82E44A65371DB3", False), ("1f82e44a65371db", False),
                       ("1f82e44a65371db3a", False), ("zf82e44a65371db3", False), ("0x1f82e44a65371db", False), ("", False)):
            e = self.errs(ue5="ue5\tdecoder=0x926510\tfp=%s\tabi=oodlelz14\n" % fp)
            self.assertEqual(e == [], ok, (fp, e))

    def test_abi_is_the_one_known_convention(self):
        for abi, ok in (("oodlelz14", True), ("oodlelz15", False), ("OodleLZ14", False), ("oodle", False), ("", False)):
            e = self.errs(ue5="ue5\tdecoder=0x926510\tfp=1f82e44a65371db3\tabi=%s\n" % abi)
            self.assertEqual(e == [], ok, (abi, e))

    def test_missing_unknown_and_repeated_words(self):
        for row in ("ue5\tdecoder=0x926510\tabi=oodlelz14\n", "ue5\tfp=1f82e44a65371db3\tabi=oodlelz14\n", "ue5\tdecoder=0x926510\tfp=1f82e44a65371db3\n",
                    "ue5\tdecoder=0x926510\tfp=1f82e44a65371db3\tabi=oodlelz14\textra=1\n", "ue5\tdecoder\tfp=1f82e44a65371db3\tabi=oodlelz14\n",
                    "ue5\tdecoder=0x926510\tdecoder=0x926511\tfp=1f82e44a65371db3\tabi=oodlelz14\n", "ue5\n"):
            self.assertTrue(self.errs(ue5=row), row)
        self.assertTrue(self.has(self.errs(ue5=self.UE5 + self.UE5), "may appear once"))

    def test_cache_row_forms_for_code_ue5(self):
        for row, msg in (("cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=abc\n", "app_ver"), ("cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.\n", "app_ver"),
                         ("cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.001\tlimit_mb=44x\n", "limit_mb"),
                         ("cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.001\tbogus=1\n", "unknown cache word"),
                         ("cache\tkind=kyplst\tdir=elsewhere\tcode=ue5\tapp_ver=01.001\n", "dir must be player"),
                         ("cache\tkind=none\tdir=player\tcode=ue5\tapp_ver=01.001\n", "needs kind=kyplst"),
                         ("cache\tkind=kyplst\tcode=ue5\tapp_ver=01.001\n", "needs kind=kyplst and dir=player"),
                         ("cache\tkind=kyplst\tdir=player\tcode=ue4\tapp_ver=01.001\n", "code must be ue5")):
            self.assertTrue(self.has(self.errs(cache=row), msg), (row, self.errs(cache=row)))
        self.assertEqual(self.errs(cache="cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.001\n"), [])               # limit_mb is optional
        self.assertEqual(self.errs(cache="cache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.001\tlimit_mb=896\n"), [])

    def test_the_ue5_row_is_needed_exactly_with_code_ue5(self):
        self.assertTrue(self.has(self.errs(ue5=""), "needs a `ue5 decoder="))
        for plain in ("cache\tkind=kyplst\tdir=player\tapp_ver=01.001\n", "cache\tkind=kyplst\tapp_ver=01.001\n", "cache\tkind=journal\tdir=player\n", "cache\tkind=none\n"):
            self.assertTrue(self.has(self.errs(cache=plain), "needs `cache ... code=ue5`"), plain)

    def test_shipped_code_ue5_profiles_are_complete(self):
        # every shipped title with `cache ... code=ue5`: a valid ue5 row, a build row for app_ver, the cvar machinery; none ships a store or journal
        found = []
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            d = os.path.join(game.REPO, "games", tid)
            if not os.path.isfile(os.path.join(d, "game.tsv")): continue
            p = game.Profile(d)
            if "code=ue5" not in (p.one("cache", "") or "").split(): continue
            found.append(tid)
            u = dict(w.partition("=")[::2] for w in p.one("ue5").split())
            self.assertRegex(u["decoder"], r"^0x[0-9a-fA-F]+$"); self.assertRegex(u["fp"], r"^[0-9a-f]{16}$"); self.assertEqual(u["abi"], "oodlelz14")
            av = [w[8:] for w in p.one("cache").split() if w.startswith("app_ver=")][0]
            self.assertIn(av, [b[0] for b in p.builds()], tid)
            self.assertEqual(game.check_profile(p, self.schema)[0], [], tid)
            for f in os.listdir(d):
                self.assertFalse(f.endswith((".codestore", ".journal", ".stale", ".lock", ".bin", ".dylib")), (tid, f))
        self.assertIn("PPSA24096", found)

    def test_every_shipped_list_record_names_its_title_and_the_profile_build(self):
        # the no-code record next to a shipped list says which title (and, for code=ue5, which build) it was made for
        for tid in sorted(os.listdir(os.path.join(game.REPO, "games"))):
            d = os.path.join(game.REPO, "games", tid)
            rec = os.path.join(d, "pipelines.kyplst.verified")
            if not os.path.isfile(rec): continue
            kv = dict(l.split("=", 1) for l in open(rec).read().splitlines() if "=" in l and not l.startswith("#"))
            self.assertTrue(kv["title"].startswith(tid + " "), (tid, kv["title"]))
            self.assertEqual(kv["result"], "verify: no shader code in the list")
            self.assertRegex(kv["sha256"], r"^[0-9a-f]{64}$")
            p = game.Profile(d)
            av = [w[8:] for w in (p.one("cache", "") or "").split() if w.startswith("app_ver=")]
            if av:
                self.assertEqual(kv["title"].split()[1], av[0], (tid, kv["title"], av))


class SceneTests(Base):
    def test_lookup(self):
        p = self.prof(); rows = p.scenes()
        r = game.scene_dict(game.scene_lookup(rows, "hoover")); self.assertEqual(r["args"], "-skipIntro -lvl hoover")
        r = game.scene_dict(game.scene_lookup(rows, "level:ice_iceberg"))
        self.assertEqual((r["args"], r["until"]), ("-skipIntro -lvl ice_iceberg", "scene:ice_iceberg"))
        self.assertIsNone(game.scene_lookup(rows, "nope")); self.assertIsNone(game.scene_lookup(rows, "level:*"))
        self.assertIsNone(game.scene_lookup(rows, "other:x"))


class SearchPathTests(Base):
    def setUp(self):
        Base.setUp(self)
        self.prov = os.path.join(self.root, "prov"); os.makedirs(self.prov)

    def test_repo_only_and_provisional_new_title(self):
        make(self.prov, tid="PPSA00009")
        found = game.find_all({"NPS5_GAMES_DIR": self.prov})
        self.assertIn("PPSA00009", found); d, prov = found["PPSA00009"][0]; self.assertTrue(prov)
        self.assertNotIn("PPSA00009", game.find_all({}))

    def test_override_precedence(self):
        # the repo games/ folder is stood in for by REPO; shadow a real repo id from the provisional folder
        repo_ids = list(game.find_all({}))
        if not repo_ids: self.skipTest("no repo profile to shadow")
        tid = repo_ids[0]; make(self.prov, tid=tid, game_tsv=GAME.replace("PPSA00001", tid).replace("Fixture Game", "Shadow"))
        env = {"NPS5_GAMES_DIR": self.prov}
        d, prov = game.find_profile(tid, env); self.assertFalse(prov)                       # repo first by default
        d, prov = game.find_profile(tid, dict(env, NPS5_GAMES_FIRST="1")); self.assertTrue(prov)  # provisional first
        self.assertEqual(game.Profile(d, prov).one("name"), "Shadow")
        self.assertEqual(len(game.find_all(env)[tid]), 2)

    def test_two_provisional_dirs_order(self):
        a = os.path.join(self.root, "a"); b = os.path.join(self.root, "b")
        make(a, tid="PPSA00007", game_tsv=GAME.replace("PPSA00001", "PPSA00007").replace("Fixture Game", "A"))
        make(b, tid="PPSA00007", game_tsv=GAME.replace("PPSA00001", "PPSA00007").replace("Fixture Game", "B"))
        d, _ = game.find_profile("PPSA00007", {"NPS5_GAMES_DIR": a + ":" + b})
        self.assertEqual(game.Profile(d).one("name"), "A")

    def test_unknown_id(self):
        with self.assertRaises(game.Err): game.find_profile("PPSA99999", {})


class AstroG17AddRowTests(unittest.TestCase):
    """g17add 2026-11-28 (USER): 64 g17 rows, each the g16 row of the same KosmicKrisp pair (same B texts and modes), validated and timed on M5 macOS 27 (autoval os27 g17 + perf)."""
    HELD_OUT = {"0a908242723d84ac:b7bfc763afbc9f23", "407d7680da893cf3:2f2339e6280b1910", "45c5cbfeaef6a160:b7e120af08f942d6",
                "4999e916b42089d7:280602873b1e052d", "4999e916b42089d7:5d1c846e8cba7b01", "a0765260df7818ac:02db1d938f8728b2",
                "a0765260df7818ac:2f2339e6280b1910", "e53777dc66f2181f:9f7f9428c1071fff", "f36e436c020af866:9568e8c4fe0eee2f"}   # edgeword:32 by word count only
    SHIPGATE_DROPPED = {"572210467077757f:2f2339e6280b1910"}                                                               # shipgate drop (valfix_dropped.tsv), stays off on g17

    def rows(self):
        p = os.path.join(game.REPO, "games", "PPSA21564", "metal-gfx-pairs.tsv")
        return [l.split("\t") for l in open(p).read().splitlines() if l.startswith("gfx\t")]

    def add(self):
        return [r for r in self.rows() if r[14] == "autoval,g17add-os27"]

    def test_count_and_shape(self):
        a = self.add()
        self.assertEqual(len(a), 51)                                     # 64 less the 13 g17 rows pulled by denyfail1202 (2026-12-02)
        self.assertEqual(len({(r[5], r[6]) for r in a}), 51)
        for r in a:
            self.assertEqual(len(r), 20)
            self.assertEqual((r[16], r[18]), ("g17", "faster"), r[5:7])
            self.assertLess(float(r[19]), 0.95, r[5:7])

    def test_each_row_is_its_g16_row_with_a_g17_class(self):
        g16 = {}
        for r in self.rows():
            if r[16] == "g16": g16.setdefault((r[5], r[6]), []).append(r)
        g17 = {}
        for r in self.rows():
            if r[16] == "g17": g17.setdefault((r[5], r[6]), []).append(r)
        for r in self.add():
            k = (r[5], r[6])
            self.assertEqual(len(g16.get(k, [])), 1, k)
            self.assertEqual(len(g17[k]), 1, k)                                    # one g17 row per key, no duplicates
            b = g16[k][0]
            self.assertEqual(r[:14], b[:14], k)                                    # guest hashes, kk keys, B text sha256, variant, set0, va, mask, blend
            self.assertEqual(r[15], b[15], k)                                      # emitter modes
            self.assertEqual(r[17], b[17], k)                                      # rule as the g16 row

    def test_held_out_rows_have_no_g17_row(self):
        have = {(r[5] + ":" + r[6]) for r in self.rows() if r[16] == "g17"}
        for k in self.HELD_OUT | self.SHIPGATE_DROPPED:
            self.assertNotIn(k, have, k)
        for r in self.add():
            self.assertNotIn(r[5] + ":" + r[6], self.HELD_OUT | self.SHIPGATE_DROPPED)

    def test_guest_sidecar_and_fast_math_deny_cover_the_rows(self):
        d = os.path.join(game.REPO, "games", "PPSA21564")
        deny = {l.strip() for l in open(os.path.join(d, "fast-math-deny.txt")) if l.strip() and not l.startswith("#")}
        guests = [l.split("\t") for l in open(os.path.join(d, "metal-guests.tsv")).read().splitlines() if l.startswith(("vs\t", "fs\t"))]
        for r in self.add():
            self.assertTrue([x for x in guests if x[0] == "vs" and x[1] == r[5]], r[5])
            fsg = [x for x in guests if x[0] == "fs" and x[1] == r[6]]
            if r[6] != "1d32563db057a71b": self.assertTrue(fsg, r[6])                # that fragment key has no sidecar line on its g16 / g18 rows either
            for x in fsg: self.assertIn(x[2], deny)

    def test_manifest_ships_the_rows_and_names_the_held_out_ones(self):
        m = {}
        for l in open(os.path.join(game.REPO, "games", "PPSA21564", "metal-expected.tsv")).read().splitlines():
            p = l.split("\t")
            if len(p) == 5 and p[0] == "gfx": m[(p[1], p[2])] = p[3]
        for r in self.add():
            self.assertEqual(m[(r[5] + "/" + r[6], "g17")], "ship", r[5:7])
        for k in self.HELD_OUT:
            self.assertEqual(m[(k.replace(":", "/"), "g17")], "off:edgeword-unenforced-g17", k)
        self.assertEqual(m[("572210467077757f/2f2339e6280b1910", "g17")], "off:dropped-correctness:b66a26e")


class CliTests(Base):
    def run_cli(self, argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = game.main(argv, env)
        return rc, out.getvalue(), err.getvalue()

    def test_cli(self):
        make(self.root); env = {"NPS5_GAMES_DIR": self.root}
        rc, out, _ = self.run_cli(["list"], env); self.assertEqual(rc, 0); self.assertIn("PPSA00001", out); self.assertIn("provisional", out)
        rc, out, _ = self.run_cli(["PPSA00001", "gpu"], env); self.assertEqual((rc, out.strip()), (0, "kyty"))
        rc, out, _ = self.run_cli(["PPSA00001", "nokey"], env); self.assertEqual(rc, 1)
        rc, out, _ = self.run_cli(["PPSA00001", "--env", "--scene", "hoover"], env); self.assertIn("A_SCENE=1", out)
        rc, out, _ = self.run_cli(["PPSA00001", "--scene", "level:x"], env); self.assertIn("args=-skipIntro -lvl x", out)
        rc, out, _ = self.run_cli(["check", "PPSA00001"], env); self.assertEqual(rc, 0, out)
        rc, _, err = self.run_cli(["PPSA00002", "gpu"], env); self.assertEqual(rc, 2)
        rc, _, _ = self.run_cli([], env); self.assertEqual(rc, 64)

    def test_schema_loads_every_validator(self):
        for key, s in self.schema.items():
            self.assertIn(s["type"], game.VALIDATORS, key)


if __name__ == "__main__":
    unittest.main()
