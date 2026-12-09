#!/usr/bin/env python3
"""Tests of scripts/nps5lib/health.py (the HEALTH line): every log rule, thresholds, title rules from a profile, history / trend, frozen
detection, crash records, arm gate, shared-dir check, JSON and CLI exit codes, edge cases (truncated, missing, mixed-format logs), the hooks
used by `nps5 run`, `nps5 cache prepare` and the release gate. Synthetic run dirs only; no title is run."""
import contextlib, io, json, os, shutil, sys, tempfile, time, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "nps5lib"))
import health as H  # noqa: E402
import shadergate as SG  # noqa: E402

JNL = "Pipeline journal: /x/cache/armA/T.pipelines.journal: 2738 pipelines loaded (7 ms)\n"
LOAD = "Vulkan pipeline cache: loaded 500.00 MB from /x/cache/armA/T.bin\n"
SUM_OK = "verdict   DONE_FIXED (10s wall)\ncompiles  0 live shader compile(s) at the peak\ncrashes    none\n"
ARCH = "[kk-archive] stats (sigterm): libraries 0 (0 slow, 0 ms), pipelines archive-hit 29 (12 ms) compiled %d (0 slow, 0 ms), pending 0, segments written 0\n"


def replay(s=9.1, built=2352, notpub=0, size=500000000, failed=0, beyond=0):
    return ("Pipeline journal: replay done after %s s: %d built (83985.3 ms; 0 with another translator's modules, 0 from the pipeline list), "
            "0 skipped as known, %d with modules not published, %d failed, %d beyond the driver cache limit (0 of the boot level '' first); "
            "driver cache %d bytes\n" % (s, built, notpub, failed, beyond, size))


def skip(n=3, q=5, ms=0):
    return "Pipeline skip: %d draws skipped so far; %d pipelines queued (%d ms building), %d published (14 within the wait); 0 lookups found the queue full\n" % (n, q, ms, q)


def exceed(n=1200000000, cap=1073741824):
    return "Vulkan pipeline cache: %d bytes exceed the %d byte cap, not saving\n" % (n, cap)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.n = 0
        self.env = {"NPS5_SCRATCH": os.path.join(self.tmp, "scratch"), "NPS5_GAMES_DIR": os.path.join(self.tmp, "games")}

    def mk(self, out="", env=None, verdict="DONE_FIXED", rc=0, fp=1000, summary=SUM_OK, flight=(), frames=(), err="", start="2026-12-09T12:00:00",
           end=None, title="PPSA00001", tag=None, js=True, arm="armA", jenv=None):
        self.n += 1
        run = os.path.join(self.tmp, "runs", title, tag or "t%02d" % self.n)
        os.makedirs(os.path.join(run, "flightrec")); os.makedirs(os.path.join(run, "frames"))
        if out is not None:
            open(os.path.join(run, "run.out"), "w").write(out)
        open(os.path.join(run, "run.err"), "w").write(err)
        e = {"NPS5_SELF_MEM_LIMIT_MB": "2000"}
        if arm:
            e["KYTY_PIPELINE_JOURNAL_PATH"] = "/x/cache/%s/T.pipelines.journal" % arm
        e.update(env or {})
        tm = {"start": start, "peak_footprint_mib": fp}
        if end:
            tm["end"] = end
        if js:
            json.dump({"title": title, "rc": rc, "verdict": verdict, "env": e if jenv is None else jenv, "timings": tm}, open(os.path.join(run, "run.json"), "w"))
        if summary is not None:
            open(os.path.join(run, "run.summary.txt"), "w").write(summary)
        for n in flight:
            open(os.path.join(run, "flightrec", n), "w").write("x")
        for i, (data, age) in enumerate(frames):
            p = os.path.join(run, "frames", "frame_%03d.bmp" % i)
            open(p, "wb").write(data)
            os.utime(p, (time.time() - age, time.time() - age))
        return run

    def an(self, run, **kw):
        kw.setdefault("environ", self.env)
        return H.analyze(run, **kw)

    def cli(self, *argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        e = dict(self.env); e.update(env or {})
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = H.main(list(argv), e)
        return rc, out.getvalue(), err.getvalue()


class Rules(Base):
    def test_clean_run_is_ok(self):
        r = self.an(self.mk(JNL + LOAD + replay() + skip()))
        self.assertEqual(H.verdict_of(r), "OK")
        self.assertEqual((r["fails"], r["warns"]), ([], []))
        self.assertEqual(r["replay"], "9.1s/2352built")
        self.assertEqual(r["arm"], "armA")

    def test_line_format(self):
        line = H.line_of(self.an(self.mk(JNL + LOAD + replay() + skip(3, 5, 12))))
        self.assertTrue(line.startswith("HEALTH OK cap=ok(477M/1024M) replay=9.1s/2352built notpub=0 rtbuilt=5(12ms) skipped=3 live=0 crash=none frozen=n/a fp=1000/2000"), line)

    def test_empty_log_everything_unknown(self):
        r = self.an(self.mk("", summary=None))
        self.assertEqual((r["replay"], r["notpub"], r["rtbuilt"], r["skipped"], r["live"]), ("n/a", None, None, None, None))
        self.assertEqual(H.verdict_of(r), "OK")
        self.assertIn("notpub=? rtbuilt=? skipped=? live=?", H.line_of(r))

    def test_missing_run_out_fails(self):
        r = self.an(self.mk(None))
        self.assertEqual(H.verdict_of(r), "FAIL")
        self.assertTrue(any("no run.out" in m for m in r["fails"]))

    def test_missing_run_json_still_analyzes(self):
        r = self.an(self.mk(JNL + replay(), js=False, summary=None))
        self.assertEqual(r["verdict"], "?")
        self.assertEqual(r["arm"], "armA")          # the arm comes from the journal line when run.json is absent
        self.assertEqual(r["fp"], "?/?")

    def test_broken_run_json_is_ignored(self):
        run = self.mk(JNL + replay())
        open(os.path.join(run, "run.json"), "w").write("{not json")
        self.assertEqual(H.verdict_of(self.an(run)), "OK")
        open(os.path.join(run, "run.json"), "w").write("[1,2]")
        self.assertEqual(H.verdict_of(self.an(run)), "OK")

    def test_run_json_with_odd_types(self):
        run = self.mk("x\n")
        json.dump({"env": "nope", "timings": ["x"], "verdict": 5}, open(os.path.join(run, "run.json"), "w"))
        r = self.an(run)
        self.assertIn(H.verdict_of(r), ("OK", "WARN", "FAIL"))

    # ---- driver cache cap
    def test_cap_refused_fails(self):
        r = self.an(self.mk(JNL + exceed() + replay(size=1200000000)))
        self.assertEqual(H.verdict_of(r), "FAIL")
        self.assertTrue(r["cap"].startswith("REFUSED(1144M>1024M)"), r["cap"])
        self.assertTrue(r["cap_refused"])

    def test_cap_near_warns(self):
        r = self.an(self.mk(JNL + replay(size=950000000)))          # > 7/8 of 1024 MiB
        self.assertEqual(H.verdict_of(r), "WARN")
        self.assertTrue(r["cap"].startswith("NEAR("))

    def test_cap_just_under_seven_eighths_is_ok(self):
        r = self.an(self.mk(JNL + replay(size=1073741824 * 7 // 8)))
        self.assertTrue(r["cap"].startswith("ok("), r["cap"])

    def test_cap_from_run_env(self):
        r = self.an(self.mk(JNL + replay(size=1500000000), env={"KYTY_DRIVER_CACHE_MAX_MB": "2048"}))
        self.assertEqual(r["cap_bytes"], 2048 * 1048576)
        self.assertEqual(H.verdict_of(r), "OK")

    def test_cap_env_is_what_kyty_got(self):
        r = self.an(self.mk(JNL + replay(), env={"KYTY_DRIVER_CACHE_MAX_MB": "64"}))
        self.assertEqual(r["cap_bytes"], 64 * 1048576)
        self.assertEqual(self.an(self.mk(JNL + replay(), env={"KYTY_DRIVER_CACHE_MAX_MB": "x"}))["cap_bytes"], 1024 * 1048576)

    def test_cap_refusal_reports_the_cap_kyty_used(self):
        r = self.an(self.mk(JNL + exceed(3000000000, 2147483648)))
        self.assertEqual(r["cap_bytes"], 2147483648)

    def test_size_from_load_save_when_no_replay(self):
        r = self.an(self.mk(LOAD + "Vulkan pipeline cache: saved 700000000 bytes\n"))
        self.assertEqual(r["cache_bytes"], 700000000)

    def test_cache_invalidated_warns(self):
        r = self.an(self.mk("Vulkan pipeline cache: invalidating /x/T.bin (driver version changed)\n"))
        self.assertEqual(H.verdict_of(r), "WARN")
        self.assertTrue(any("cold boot" in m and "driver version changed" in m for m in r["warns"]))

    def test_replay_limit_line_warns(self):
        r = self.an(self.mk("Pipeline replay: the driver cache holds 900000000 bytes, over the replay limit of 800000000 bytes\n"))
        self.assertTrue(any("replay limit" in m for m in r["warns"]))

    # ---- title rules from a profile
    def profile(self, cache_row):
        d = os.path.join(self.tmp, "games", "PPSA00001"); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "game.tsv"), "w").write("title_id\tPPSA00001\nname\tFixture\ngpu\tkyty\ncache\t%s\n" % cache_row)

    def test_title_rules_from_game_tsv(self):
        self.profile("kind=kyplst\tlimit_mb=448\tcap_mb=2048")
        self.assertEqual(H.title_rules("PPSA00001", self.env), {"cap_mb": 2048, "limit_mb": 448})

    def test_title_rules_default_for_unknown_or_missing(self):
        self.assertEqual(H.title_rules("NOPE", self.env), {"cap_mb": 1024, "limit_mb": None})
        self.assertEqual(H.title_rules(None, self.env), {"cap_mb": 1024, "limit_mb": None})

    def test_title_rules_never_lower_the_default_cap(self):
        self.profile("kind=kyplst\tcap_mb=512")
        self.assertEqual(H.title_rules("PPSA00001", self.env)["cap_mb"], 1024)

    def test_profile_cap_is_used_for_the_near_check(self):
        self.profile("kind=kyplst\tcap_mb=2048")
        r = self.an(self.mk(JNL + replay(size=1500000000), env={"KYTY_DRIVER_CACHE_MAX_MB": ""}))
        self.assertEqual(r["cap_bytes"], 2048 * 1048576)
        self.assertEqual(H.verdict_of(r), "OK")

    def test_profile_limit_warns_when_cache_is_over_it(self):
        self.profile("kind=kyplst\tlimit_mb=400")
        r = self.an(self.mk(JNL + replay(size=500000000)))
        self.assertTrue(any("profile's replay limit 400 M" in m for m in r["warns"]), r["warns"])

    def test_explicit_rules_argument_wins(self):
        r = self.an(self.mk(JNL + replay(size=500000000)), rules={"cap_mb": 400, "limit_mb": None})
        self.assertEqual(r["cap_bytes"], 400 * 1048576)

    # ---- boot replay
    def test_replay_thresholds(self):
        for s, want in ((20.0, "OK"), (20.1, "WARN"), (30.0, "WARN"), (30.1, "FAIL")):
            self.assertEqual(H.verdict_of(self.an(self.mk(JNL + replay(s=s)))), want, s)

    def test_replay_first_line_is_the_boot_replay(self):
        r = self.an(self.mk(JNL + replay(s=5.0) + replay(s=99.0)))
        self.assertEqual(r["replay_s"], 5.0)

    def test_replay_failed_and_beyond_warn(self):
        r = self.an(self.mk(JNL + replay(failed=3, beyond=7)))
        self.assertTrue(any("3 journal records failed" in m for m in r["warns"]))
        self.assertTrue(any("7 records beyond" in m for m in r["warns"]))

    def test_notpub_from_replay_line(self):
        r = self.an(self.mk(JNL + replay(notpub=383)))
        self.assertEqual(r["notpub"], 383)
        self.assertEqual(H.verdict_of(r), "WARN")
        self.assertTrue(any("no per-record lines" in m for m in r["warns"]))

    def test_notpub_reasons_from_record_lines(self):
        lines = ("Pipeline replay: not published: k1: the module has bindings x\n" * 2 + "Pipeline replay: not published: k2: no module with this identity\n"
                 "Pipeline replay: not published: k3: weird\n")
        r = self.an(self.mk(JNL + replay(notpub=4) + lines))
        self.assertEqual(r["notpub_reasons"], {"bindings mismatch": 2, "no module": 1, "other": 1})
        self.assertTrue(any("2 bindings mismatch" in m for m in r["warns"]))

    def test_notpub_without_a_replay_line_counts_record_lines(self):
        r = self.an(self.mk("Pipeline replay: not published: k: no module with this identity\n"))
        self.assertEqual(r["notpub"], 1)

    # ---- runtime builds / skipped draws
    def test_skipped_threshold(self):
        self.assertEqual(H.verdict_of(self.an(self.mk(skip(39)))), "OK")
        self.assertEqual(H.verdict_of(self.an(self.mk(skip(40)))), "WARN")

    def test_skip_last_line_wins(self):
        r = self.an(self.mk(skip(5, 2, 10) + skip(50, 9, 700)))
        self.assertEqual((r["skipped"], r["rtbuilt"], r["rtms"]), (50, 9, 700))

    def test_exit_journal_info(self):
        r = self.an(self.mk("Pipeline journal: 12 recorded this run; replay built 0, 4 of 90 pipelines created were not in the journal at start-up\n"))
        self.assertTrue(any("4 of 90 pipelines created" in m for m in r["infos"]))

    # ---- live compiles
    def test_live_from_summary(self):
        r = self.an(self.mk("", summary="compiles  7 live shader compile(s)\ncrashes none\n"))
        self.assertEqual(r["live"], 7)
        self.assertEqual(H.verdict_of(r), "WARN")

    def test_live_from_archive_stats_in_out(self):
        r = self.an(self.mk(ARCH % 5, summary=None))
        self.assertEqual(r["live"], 5)

    def test_live_from_archive_stats_in_err(self):
        r = self.an(self.mk("", summary=None, err=ARCH % 3))
        self.assertEqual(r["live"], 3)

    def test_live_takes_the_larger_of_the_sources(self):
        r = self.an(self.mk(ARCH % 9, summary="compiles  2 live shader compile(s)\n"))
        self.assertEqual(r["live"], 9)

    def test_live_zero_is_ok(self):
        self.assertEqual(self.an(self.mk(ARCH % 0))["live"], 0)

    # ---- prepare runs
    def test_prepare_replay_and_compiles_are_info(self):
        run = self.mk(JNL + replay(s=120.0, notpub=0) + ARCH % 50 + skip(90), tag="cache-prepare", summary=None)
        r = self.an(run)
        self.assertEqual(r["kind"], "prepare")
        self.assertEqual(H.verdict_of(r), "OK", r)
        self.assertEqual(r["frozen"], "n/a")
        self.assertTrue(any("prepare run" in m for m in r["infos"]))

    def test_prepare_detected_from_env_and_forced_by_kind(self):
        r = self.an(self.mk(replay(s=99), env={"KYTY_PIPELINE_LIST_PREPARE": "1"}))
        self.assertEqual(r["kind"], "prepare")
        r = self.an(self.mk(replay(s=99), tag="cache-prepare"), kind="play")
        self.assertEqual(H.verdict_of(r), "FAIL")

    def test_prepare_still_fails_on_crash(self):
        r = self.an(self.mk("", tag="cache-prepare", err="FATAL: Signal 11\n"))
        self.assertEqual(H.verdict_of(r), "FAIL")

    # ---- crash
    def test_crash_from_summary_row(self):
        r = self.an(self.mk("", summary="verdict DONE_FIXED\ncrashes   1 (FATAL: Signal 6)\n"))
        self.assertEqual(r["crash"], "SIG6")
        self.assertEqual(H.verdict_of(r), "FAIL")

    def test_crash_summary_row_without_signal(self):
        r = self.an(self.mk("", summary="crashes   1 crash report\n"))
        self.assertEqual(r["crash"], "crash")

    def test_crashes_none_is_fine(self):
        self.assertEqual(self.an(self.mk("", summary="crashes   none\n"))["crash"], "none")

    def test_flightrec_records(self):
        r = self.an(self.mk("", flight=["a.abort.flightrec", "b.crash.flightrec", "c.sigterm.flightrec", "d.exit.flightrec", "e.flightrec"]))
        self.assertEqual(r["crash"], "flightrec-abort,flightrec-crash")

    def test_flightrec_sigterm_only_is_not_a_crash(self):
        self.assertEqual(self.an(self.mk("", flight=["a.sigterm.flightrec", "a.exit.flightrec"]))["crash"], "none")

    def test_crash_from_err_log(self):
        r = self.an(self.mk("", err="x\nFATAL: Signal 11 (SEGV)\n", summary=None))
        self.assertEqual(r["crash"], "SIG11")

    def test_err_log_is_only_read_when_nothing_else_says_crash(self):
        r = self.an(self.mk("", summary="crashes 1 Signal 6\n", err="FATAL: Signal 11\n"))
        self.assertEqual(r["crash"], "SIG6")

    # ---- runner verdict
    def test_bad_verdicts_fail(self):
        for v in ("CRASH", "EARLY_BLACK", "EARLY_STALL", "FAIL_RC3", "ERROR", "DUMP_MODIFIED", "LOADED_MISMATCH"):
            self.assertEqual(H.verdict_of(self.an(self.mk("", verdict=v, summary=None))), "FAIL", v)

    def test_good_verdicts_pass(self):
        for v in ("DONE_FIXED", "DONE_UNTIL", "TIMEOUT", "ENDED_EARLY", "RUNNING"):
            self.assertEqual(self.an(self.mk("", verdict=v, summary=None))["fails"], [], v)

    def test_rc_without_verdict(self):
        run = self.mk("")
        d = json.load(open(os.path.join(run, "run.json"))); d["verdict"] = None; d["rc"] = 3
        json.dump(d, open(os.path.join(run, "run.json"), "w"))
        os.remove(os.path.join(run, "run.summary.txt"))
        self.assertTrue(any("rc 3" in m for m in self.an(run)["fails"]))
        d["rc"] = 124; json.dump(d, open(os.path.join(run, "run.json"), "w"))
        self.assertEqual(self.an(run)["fails"], [])

    def test_verdict_from_summary_when_run_json_has_none(self):
        run = self.mk("", summary="verdict   CRASH (3s wall)\n")
        d = json.load(open(os.path.join(run, "run.json"))); d["verdict"] = None
        json.dump(d, open(os.path.join(run, "run.json"), "w"))
        r = self.an(run)
        self.assertEqual(r["verdict"], "CRASH")
        self.assertEqual(H.verdict_of(r), "FAIL")

    # ---- footprint
    def test_footprint_vs_guard(self):
        self.assertEqual(H.verdict_of(self.an(self.mk("", fp=1799))), "OK")
        self.assertEqual(H.verdict_of(self.an(self.mk("", fp=1800))), "WARN")
        self.assertEqual(H.verdict_of(self.an(self.mk("", fp=2000))), "FAIL")

    def test_footprint_without_guard_or_peak(self):
        r = self.an(self.mk("", fp=5000, env={"NPS5_SELF_MEM_LIMIT_MB": ""}))
        self.assertEqual(r["fp"], "5000/?")
        self.assertEqual(H.verdict_of(r), "OK")
        self.assertEqual(self.an(self.mk("", fp=None))["fp"], "?/2000")

    def test_guard_falls_back_to_the_caller_environment(self):
        r = self.an(self.mk("", fp=2500, env={"NPS5_SELF_MEM_LIMIT_MB": ""}), environ=dict(self.env, NPS5_SELF_MEM_LIMIT_MB="2400"))
        self.assertEqual(H.verdict_of(r), "FAIL")

    # ---- frozen
    def test_frozen_four_identical_dumps(self):
        r = self.an(self.mk("", frames=[(b"same", 100 - 20 * i) for i in range(4)]))
        self.assertEqual(r["frozen"], "FROZEN")
        self.assertEqual(H.verdict_of(r), "FAIL")

    def test_burst_is_not_frozen(self):
        r = self.an(self.mk("", frames=[(b"same", 50) for _ in range(4)]))
        self.assertEqual(r["frozen"], "burst")
        self.assertEqual(H.verdict_of(r), "OK")

    def test_moving_frames_are_fine(self):
        r = self.an(self.mk("", frames=[(b"a%d" % i, 100 - 20 * i) for i in range(5)]))
        self.assertEqual(r["frozen"], "no")

    def test_only_the_last_four_count(self):
        r = self.an(self.mk("", frames=[(b"x0", 200), (b"x1", 180)] + [(b"same", 100 - 20 * i) for i in range(4)]))
        self.assertEqual(r["frozen"], "FROZEN")
        r = self.an(self.mk("", frames=[(b"same", 200 - 20 * i) for i in range(3)] + [(b"moved", 20)]))
        self.assertEqual(r["frozen"], "no")

    def test_too_few_frames(self):
        r = self.an(self.mk("", frames=[(b"same", 100 - 20 * i) for i in range(3)]))
        self.assertEqual((r["frozen"], r["frames"]), ("n/a", 3))

    def test_frames_from_dump_dir_env(self):
        d = os.path.join(self.tmp, "dump"); os.makedirs(d)
        for i in range(4):
            p = os.path.join(d, "frame_%d.bmp" % i); open(p, "wb").write(b"z"); os.utime(p, (time.time() - 100 + 20 * i,) * 2)
        r = self.an(self.mk("", env={"KYTY_DUMP_DIR": d}))
        self.assertEqual(r["frozen"], "FROZEN")

    def test_non_frame_files_are_ignored(self):
        run = self.mk("")
        for i in range(5):
            open(os.path.join(run, "frames", "notes%d.txt" % i), "w").write("x")
        self.assertEqual(self.an(run)["frames"], 0)

    # ---- arm mutated
    def test_arm_mutated_from_log(self):
        r = self.an(self.mk("Vulkan pipeline cache: saved 12345678 bytes\n"))
        self.assertEqual(r["mutated"], "yes")
        r = self.an(self.mk("Pipeline journal: 5 recorded this run; replay built 0, 1 of 9 pipelines created were not in the journal at start-up\n"))
        self.assertIn("journal +5 recorded", r["mutated_files"])

    def test_arm_untouched(self):
        self.assertEqual(self.an(self.mk(JNL + replay()))["mutated"], "no")

    def test_arm_mutated_from_file_mtimes(self):
        arm = os.path.join(self.tmp, "cache", "armB"); os.makedirs(arm)
        now = time.time()
        for n, age in (("T.bin", 30), ("T.pipelines.journal", 30), ("old.bin", 3600), ("T.txt", 30)):
            p = os.path.join(arm, n); open(p, "wb").write(b"x" * 2048); os.utime(p, (now - age, now - age))
        st = time.strftime(H.TS_FMT, time.localtime(now - 60)); en = time.strftime(H.TS_FMT, time.localtime(now - 40))
        r = self.an(self.mk("x\n", jenv={"KYTY_PIPELINE_JOURNAL_PATH": os.path.join(arm, "T.pipelines.journal")}, start=st, end=en))
        self.assertEqual(r["mutated"], "yes")
        self.assertEqual(sorted(r["mutated_files"]), ["bin:2K", "pipelines.journal:2K"])

    def test_arm_files_outside_window_are_not_mutations(self):
        arm = os.path.join(self.tmp, "cache", "armC"); os.makedirs(arm)
        p = os.path.join(arm, "T.bin"); open(p, "wb").write(b"x"); os.utime(p, (time.time() - 5000,) * 2)
        st = time.strftime(H.TS_FMT, time.localtime(time.time() - 60)); en = time.strftime(H.TS_FMT, time.localtime(time.time() - 40))
        r = self.an(self.mk("x\n", jenv={"KYTY_PIPELINE_JOURNAL_PATH": os.path.join(arm, "T.pipelines.journal")}, start=st, end=en))
        self.assertEqual(r["mutated"], "no")

    def test_ro_policy(self):
        out = "Vulkan pipeline cache: saved 12345678 bytes\n"
        env = dict(self.env, NPS5_HEALTH_SHARED_ARMS="armA,other")
        self.assertEqual(H.verdict_of(H.analyze(self.mk(out), environ=env)), "OK")                       # mode off: info only
        self.assertEqual(H.verdict_of(H.analyze(self.mk(out), environ=dict(env, NPS5_HEALTH_RO_MODE="warn"))), "WARN")
        self.assertEqual(H.verdict_of(H.analyze(self.mk(out), environ=dict(env, NPS5_HEALTH_RO_MODE="fail"))), "FAIL")
        self.assertEqual(H.verdict_of(H.analyze(self.mk(out, arm="armZ"), environ=dict(env, NPS5_HEALTH_RO_MODE="fail"))), "OK")   # not a shared arm
        self.assertEqual(H.verdict_of(H.analyze(self.mk(out), environ=dict(self.env, NPS5_HEALTH_RO_MODE="fail"))), "OK")           # no shared arms by default
        self.assertEqual(H.ro_mode({"NPS5_HEALTH_RO_MODE": "bogus"}), "off")

    # ---- robustness
    def test_truncated_lines_do_not_match_or_crash(self):
        txt = replay()[:60] + "\n" + "Vulkan pipeline cache: 12 bytes exc\n" + "Pipeline skip: 5 draws sk\n" + "[kk-archive] stats (sig"
        r = self.an(self.mk(txt, summary=None))
        self.assertEqual((r["replay"], r["skipped"], r["live"]), ("n/a", None, None))

    def test_crlf_and_invalid_utf8(self):
        run = self.mk("")
        open(os.path.join(run, "run.out"), "wb").write(JNL.encode().replace(b"\n", b"\r\n") + b"\xff\xfe junk\n" + replay(s=31).encode().replace(b"\n", b"\r\n"))
        r = self.an(run)
        self.assertEqual(r["replay_s"], 31.0)
        self.assertEqual(H.verdict_of(r), "FAIL")

    def test_mixed_log_formats(self):
        out = "some engine chatter\n[nps5] hello\n" + JNL + "KYTY_EVENT: x=1\n" + LOAD + replay(s=7) + "\n\n" + skip(1) + "Pipeline tuning: unknown\n"
        r = self.an(self.mk(out))
        self.assertEqual((r["replay_s"], r["skipped"]), (7.0, 1))

    def test_empty_run_dir(self):
        d = os.path.join(self.tmp, "empty"); os.makedirs(d)
        r = self.an(d)
        self.assertEqual(H.verdict_of(r), "FAIL")

    def test_no_title_ids_in_module(self):
        src = open(os.path.join(HERE, "..", "scripts", "nps5lib", "health.py")).read().lower()
        for w in ("ppsa", "cusa", "title_id"):
            self.assertNotIn(w, src)


class History(Base):
    def rec(self, run, hd):
        r = self.an(run); H.trend(r, hd); H.hist_record(r, hd); return r

    def test_record_once_per_tag(self):
        hd = os.path.join(self.tmp, "h")
        r = self.an(self.mk(JNL + replay()))
        self.assertTrue(H.hist_record(r, hd))
        self.assertFalse(H.hist_record(r, hd))
        rows = H.hist_read("armA", hd)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["tag"], rows[0]["verdict"], rows[0]["replay_s"], rows[0]["cap_refused"]), (r["tag"], "OK", "9.1", "0"))

    def test_run_without_arm_is_not_recorded(self):
        hd = os.path.join(self.tmp, "h")
        self.assertFalse(H.hist_record(self.an(self.mk("x\n", arm=None)), hd))
        self.assertFalse(os.path.exists(hd))

    def test_arm_name_is_sanitised(self):
        self.assertTrue(H.hist_path("a/b c", "/h").endswith("a_b_c.tsv"))

    def test_hist_read_skips_garbage_and_header(self):
        hd = os.path.join(self.tmp, "h"); os.makedirs(hd)
        open(H.hist_path("armA", hd), "w").write("\t".join(H.HIST_COLS) + "\nshort\trow\n" + "\t".join(["t1", "s", "OK", "1", "2", "0", "3.0", "4", "0", "", "", "none", "n/a"]) + "\n")
        self.assertEqual([x["tag"] for x in H.hist_read("armA", hd)], ["t1"])

    def test_hist_dir_resolution(self):
        self.assertEqual(H.hist_dir("/a", {}), "/a")
        self.assertEqual(H.hist_dir(None, {"NPS5_HEALTH_DIR": "/b"}), "/b")
        self.assertEqual(H.hist_dir(None, {"NPS5_SCRATCH": "/s"}), "/s/health")
        self.assertTrue(H.hist_dir(None, {}).endswith(os.path.join("scratch", "health")))

    def test_trend_warns_when_replay_grows(self):
        hd = os.path.join(self.tmp, "h")
        for i, s in enumerate((8.0, 9.0, 8.5, 9.5)):
            self.rec(self.mk(JNL + replay(s=s), start="2026-12-09T10:0%d:00" % i), hd)
        r = self.rec(self.mk(JNL + replay(s=18.0), start="2026-12-09T11:00:00"), hd)
        self.assertTrue(any("getting slower" in m for m in r["warns"]), r["warns"])
        self.assertEqual(H.verdict_of(r), "WARN")

    def test_trend_needs_five_seconds_and_three_runs(self):
        hd = os.path.join(self.tmp, "h")
        for i, s in enumerate((1.0, 1.0)):
            self.rec(self.mk(JNL + replay(s=s), start="2026-12-09T10:0%d:00" % i), hd)
        self.assertEqual(self.rec(self.mk(JNL + replay(s=9.0), start="2026-12-09T11:00:00"), hd)["warns"], [])   # only 2 earlier runs
        self.rec(self.mk(JNL + replay(s=1.0), start="2026-12-09T10:30:00"), hd)
        r = self.rec(self.mk(JNL + replay(s=4.5), start="2026-12-09T12:00:00"), hd)      # > 1.5x but < +5 s
        self.assertEqual(r["warns"], [])

    def test_trend_over_threshold_is_info_not_second_warning(self):
        hd = os.path.join(self.tmp, "h")
        for i in range(4):
            self.rec(self.mk(JNL + replay(s=5.0), start="2026-12-09T10:0%d:00" % i), hd)
        r = self.rec(self.mk(JNL + replay(s=25.0), start="2026-12-09T11:00:00"), hd)
        self.assertEqual(len([m for m in r["warns"] if "boot replay" in m]), 1)
        self.assertTrue(any(m.startswith("trend:") for m in r["infos"]))

    def test_trend_ignores_later_runs_and_prepare(self):
        hd = os.path.join(self.tmp, "h")
        for i in range(4):
            self.rec(self.mk(JNL + replay(s=5.0), start="2026-12-09T13:0%d:00" % i), hd)     # all LATER than the run below
        r = self.rec(self.mk(JNL + replay(s=19.0), start="2026-12-09T09:00:00"), hd)
        self.assertEqual(r["warns"], [])
        p = self.an(self.mk(JNL + replay(s=60.0), tag="cache-prepare"))
        H.trend(p, hd)
        self.assertNotIn("trend_median", p)

    def test_trend_median_of_last_n(self):
        hd = os.path.join(self.tmp, "h")
        for i, s in enumerate((50, 50, 50, 5, 5, 5)):
            self.rec(self.mk(JNL + replay(s=s), start="2026-12-09T10:0%d:00" % i), hd)
        r = self.an(self.mk(JNL + replay(s=19.0), start="2026-12-09T12:00:00")); H.trend(r, hd, 3)
        self.assertEqual(r["trend_median"], 5.0)
        self.assertTrue(any("getting slower" in m for m in r["warns"]))


class Gates(Base):
    def row(self, hd, tag, **kw):
        r = self.an(self.mk(kw.pop("out"), tag=tag, **kw)); H.hist_record(r, hd); return r

    def gate(self, hd, cap_mb=0, **env):
        lines = []
        rc = H.arm_gate("armA", cap_mb, hd, dict(env), out=lines.append)
        return rc, "\n".join(lines)

    def test_no_history_passes(self):
        rc, txt = self.gate(os.path.join(self.tmp, "h"))
        self.assertEqual(rc, 0); self.assertIn("no health history", txt)

    def test_healthy_last_run_passes(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + replay())
        self.assertEqual(self.gate(hd)[0], 0)

    def test_cap_refusal_blocks(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + exceed())
        rc, txt = self.gate(hd)
        self.assertEqual(rc, 1); self.assertIn("saves refused", txt)

    def test_larger_planned_cap_is_a_heal_run(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + exceed())
        rc, txt = self.gate(hd, cap_mb=2048)
        self.assertEqual(rc, 0); self.assertIn("heal run", txt)
        self.assertEqual(self.gate(hd, cap_mb=512)[0], 1)

    def test_slow_replay_blocks_unless_cap_heal(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + replay(s=45))
        self.assertEqual(self.gate(hd)[0], 1)
        hd2 = os.path.join(self.tmp, "h2")
        self.row(hd2, "h2a", out=JNL + exceed() + replay(s=5), start="2026-12-09T10:00:00")
        self.row(hd2, "h2b", out=JNL + replay(s=45), start="2026-12-09T11:00:00")
        rc, txt = self.gate(hd2)
        self.assertEqual(rc, 0); self.assertIn("cap heal run", txt)

    def test_health_ok_turns_fail_into_warn(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + exceed())
        rc, txt = self.gate(hd, HEALTH_OK="heal run")
        self.assertEqual(rc, 0); self.assertIn("WARN  arm-health", txt); self.assertIn("HEALTH_OK set", txt)

    def test_gate_accepts_an_arm_path(self):
        hd = os.path.join(self.tmp, "h"); self.row(hd, "a", out=JNL + exceed())
        self.assertEqual(H.arm_gate("/some/where/cache/armA/", 0, hd, {}, out=lambda s: None), 1)

    def test_gate_with_corrupt_history_numbers(self):
        hd = os.path.join(self.tmp, "h"); os.makedirs(hd)
        open(H.hist_path("armA", hd), "w").write("\t".join(["t", "s", "OK", "x", "y", "1", "zz", "", "", "", "", "none", "n/a"]) + "\n")
        H.arm_gate("armA", 0, hd, {}, out=lambda s: None)       # must not raise

    # ---- shared check
    def words(self, name, lines):
        p = os.path.join(self.tmp, name); open(p, "w").write("\n".join(lines) + "\n"); return p

    def test_shared_check_only_for_shared_arms(self):
        base = self.words("base", ["A=1"])
        self.assertEqual(H.shared_check("armA", base, None, ["A=2"], {}, out=lambda s: None), 0)
        self.assertEqual(H.shared_check("armA", base, None, ["A=2"], {"NPS5_HEALTH_SHARED_ARMS": "armA"}, out=lambda s: None), 4)

    def test_shared_check_ignores_diagnostic_words_and_same_values(self):
        base = self.words("base", ["A=1", "# c"])
        e = {"NPS5_HEALTH_SHARED_ARMS": "armA"}
        self.assertEqual(H.shared_check("armA", base, None, ["A=1", "NPS5_RUN_TAG=x", "KYTY_DUMP_DIR=/y", "FOO_LOG=1"], e, out=lambda s: None), 0)

    def test_shared_check_allow_override(self):
        base = self.words("base", ["A=1"])
        e = {"NPS5_HEALTH_SHARED_ARMS": "armA", "NPS5_HEALTH_ALLOW_SHARED": "1"}
        self.assertEqual(H.shared_check("armA", base, None, ["A=2"], e, out=lambda s: None), 0)

    def test_shared_check_unset_words_with_cur_file(self):
        base = self.words("base", ["A=1", "B=2"]); cur = self.words("cur", ["A=1"])
        out = []
        rc = H.shared_check("armA", base, cur, [], {"NPS5_HEALTH_SHARED_ARMS": "armA"}, out=out.append)
        self.assertEqual(rc, 4); self.assertIn("B(unset; base has 2)", "\n".join(out))

    def test_shared_check_ro_words(self):
        base = self.words("base", ["A=1"])
        e = {"NPS5_HEALTH_SHARED_ARMS": "armA", "NPS5_HEALTH_RO_MODE": "fail"}
        self.assertEqual(H.shared_check("armA", base, None, [], e, out=lambda s: None), 5)
        base2 = self.words("base2", ["A=1", "KYTY_PIPELINE_CACHE_SAVE=0"])
        self.assertEqual(H.shared_check("armA", base2, None, [], e, out=lambda s: None), 0)
        self.assertEqual(H.shared_check("armA", base, None, [], dict(e, NPS5_HEALTH_RO_MODE="warn"), out=lambda s: None), 4)
        self.assertEqual(H.shared_check("armA", self.words("b3", ["X=1"]), None, [], dict(e, NPS5_HEALTH_RO_WORDS="X=1"), out=lambda s: None), 0)

    def test_shared_check_diff_list_truncated(self):
        base = self.words("base", ["A=1"]); out = []
        H.shared_check("armA", base, None, ["W%d=1" % i for i in range(20)], {"NPS5_HEALTH_SHARED_ARMS": "armA"}, out=out.append)
        self.assertIn("...", out[0])

    def test_missing_words_files(self):
        self.assertEqual(H.read_words("/nonexistent/x"), {})


class Cli(Base):
    def test_usage_and_help(self):
        self.assertEqual(self.cli()[0], 2)
        rc, out, _ = self.cli("--help"); self.assertEqual(rc, 0); self.assertIn("HEALTH", out)

    def test_exit_codes(self):
        ok, bad, warn = self.mk(JNL + replay()), self.mk(JNL + exceed()), self.mk(JNL + replay(notpub=3))
        self.assertEqual(self.cli(ok)[0], 0)
        self.assertEqual(self.cli(warn)[0], 0)
        self.assertEqual(self.cli(warn, "--strict")[0], 1)
        self.assertEqual(self.cli(bad)[0], 1)
        self.assertEqual(self.cli(ok, bad)[0], 1)

    def test_output_has_reasons_and_quiet_hides_them(self):
        bad = self.mk(JNL + exceed())
        rc, out, _ = self.cli(bad)
        self.assertTrue(out.startswith("HEALTH FAIL")); self.assertIn("    FAIL driver cache", out)
        self.assertEqual(len(self.cli(bad, "--quiet")[1].splitlines()), 1)

    def test_multi_run_lines_are_prefixed_and_time_sorted(self):
        a = self.mk(JNL + replay(), tag="late", start="2026-12-09T13:00:00")
        b = self.mk(JNL + replay(), tag="early", start="2026-12-09T09:00:00")
        lines = [l for l in self.cli(a, b)[1].splitlines() if l.startswith(("early", "late"))]
        self.assertEqual([l.split()[0] for l in lines], ["early", "late"])

    def test_json_output(self):
        a = self.mk(JNL + replay(notpub=2), tag="j1")
        rc, out, _ = self.cli(a, "--json")
        d = json.loads(out)
        self.assertEqual((rc, len(d), d[0]["health"], d[0]["tag"]), (0, 1, "WARN", "j1"))
        self.assertTrue(d[0]["line"].startswith("HEALTH WARN")); self.assertIn("warns", d[0])

    def test_record_and_history_dir(self):
        hd = os.path.join(self.tmp, "hh")
        a = self.mk(JNL + replay(), tag="r1")
        self.cli(a, "--record", "--history-dir", hd); self.cli(a, "--record", "--history-dir", hd)
        self.assertEqual(len(H.hist_read("armA", hd)), 1)
        self.assertEqual(len(H.hist_read("armA", H.hist_dir(None, self.env))), 0)
        self.cli(a, "--record", env={"NPS5_HEALTH_DIR": os.path.join(self.tmp, "viaenv")})
        self.assertEqual(len(H.hist_read("armA", os.path.join(self.tmp, "viaenv"))), 1)

    def test_not_a_directory(self):
        rc, out, err = self.cli("/no/such/dir")
        self.assertEqual(rc, 2); self.assertIn("not a directory", err)
        a = self.mk(JNL + replay())
        rc, out, err = self.cli("/no/such/dir", a)
        self.assertEqual(rc, 0); self.assertIn("HEALTH OK", out)

    def test_bad_options(self):
        a = self.mk("x\n")
        for argv in ([a, "--nope"], [a, "--title"], [a, "--trend-n", "x"], [a, "--kind", "weird"], [a, "--cap-mb"]):
            self.assertEqual(self.cli(*argv)[0], 2, argv)

    def test_kind_and_title_options(self):
        a = self.mk(replay(s=99.0), tag="plain")
        self.assertEqual(self.cli(a)[0], 1)
        self.assertEqual(self.cli(a, "--kind", "prepare")[0], 0)
        rc, out, _ = self.cli(a, "--json", "--title", "OTHER")
        self.assertEqual(json.loads(out)[0]["title"], "OTHER")

    def test_last(self):
        self.mk(JNL + replay(), title="TT", tag="old", start="2026-12-09T08:00:00")
        self.mk(JNL + exceed(), title="TT", tag="new", start="2026-12-09T09:00:00")
        rc, out, _ = self.cli("--last", "TT", env={"NPS5_RUNS_ROOT": os.path.join(self.tmp, "runs")})
        self.assertEqual(rc, 1); self.assertEqual(len(out.splitlines()) >= 1, True); self.assertIn("REFUSED", out)
        rc, out, _ = self.cli("--last", "TT", "--n", "2", "--quiet", env={"NPS5_RUNS_ROOT": os.path.join(self.tmp, "runs")})
        self.assertEqual(len([l for l in out.splitlines() if "HEALTH" in l]), 2)
        self.assertEqual(self.cli("--last", "NOPE", env={"NPS5_RUNS_ROOT": os.path.join(self.tmp, "runs")})[0], 2)

    def test_arm_gate_cli(self):
        hd = os.path.join(self.tmp, "g")
        self.assertEqual(self.cli("--arm-gate", "armA", "--history-dir", hd)[0], 0)
        self.cli(self.mk(JNL + exceed(), tag="g1"), "--record", "--history-dir", hd)
        self.assertEqual(self.cli("--arm-gate", "armA", "--history-dir", hd)[0], 1)
        self.assertEqual(self.cli("--arm-gate", "armA", "--cap-mb", "4096", "--history-dir", hd)[0], 0)

    def test_shared_check_cli(self):
        base = os.path.join(self.tmp, "b"); open(base, "w").write("A=1\n")
        e = {"NPS5_HEALTH_SHARED_ARMS": "armA"}
        self.assertEqual(self.cli("--shared-check", "--arm", "armA", "--base", base, "--env", "A=2", env=e)[0], 4)
        self.assertEqual(self.cli("--shared-check", "--arm", "armA", "--base", base, "--env", "A=1", env=e)[0], 0)

    def test_dispatch_from_the_nps5_command(self):
        import importlib.util, importlib.machinery
        path = os.path.join(HERE, "..", "scripts", "nps5")
        loader = importlib.machinery.SourceFileLoader("nps5_cmd", path)
        spec = importlib.util.spec_from_loader("nps5_cmd", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
        a = self.mk(JNL + replay())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = m.main(["health", a], dict(self.env, PATH=os.environ["PATH"]))
        self.assertEqual(rc, 0); self.assertIn("HEALTH OK", out.getvalue())


class Hooks(Base):
    """report() = what nps5 run / nps5 cache prepare print; gate_result() = what shadergate consumes."""

    def rep(self, run, **env):
        out = []
        r = H.report(run, dict(self.env, **env), title="PPSA00001", out=out.append)
        return r, out

    def test_report_prints_line_and_reasons_and_records(self):
        r, out = self.rep(self.mk(JNL + replay(notpub=2), tag="rp1"))
        self.assertTrue(out[0].startswith("HEALTH WARN")); self.assertTrue(any("WARN" in l for l in out[1:]))
        self.assertEqual(len(H.hist_read("armA", H.hist_dir(None, self.env))), 1)

    def test_opt_out(self):
        r, out = self.rep(self.mk(JNL + replay()), NPS5_HEALTH="0")
        self.assertEqual((r, out), (None, []))
        self.assertEqual(H.hist_read("armA", H.hist_dir(None, self.env)), [])

    def test_record_opt_out(self):
        self.rep(self.mk(JNL + replay()), NPS5_HEALTH_RECORD="0")
        self.assertEqual(H.hist_read("armA", H.hist_dir(None, self.env)), [])

    def test_report_never_raises(self):
        out = []
        H.report("/no/such/run", dict(self.env), out=out.append)       # missing dir: a FAIL line, not an exception
        self.assertTrue(out[0].startswith("HEALTH FAIL"))
        orig = H.analyze
        H.analyze = lambda *a, **k: 1 / 0
        try:
            r = H.report(self.mk("x\n"), dict(self.env), out=out.append)
        finally:
            H.analyze = orig
        self.assertIsNone(r); self.assertTrue(any("check failed" in l for l in out))

    def test_report_survives_unwritable_history(self):
        f = os.path.join(self.tmp, "afile"); open(f, "w").write("x")
        r, out = self.rep(self.mk(JNL + replay()), NPS5_HEALTH_DIR=os.path.join(f, "sub"))
        self.assertIsNotNone(r); self.assertTrue(out[0].startswith("HEALTH"))

    def test_report_kind_prepare(self):
        r, out = self.rep(self.mk(replay(s=99.0), tag="cache-prepare"))
        self.assertEqual(r["kind"], "prepare"); self.assertTrue(out[0].startswith("HEALTH OK"))

    def test_gate_does_not_block_on_frozen_dumps_alone(self):
        run = self.mk(JNL + replay(), frames=[(b"same", 100 - 20 * i) for i in range(4)])
        ok, lines = H.gate_result(run, self.env)
        self.assertTrue(ok); self.assertTrue(lines[0].startswith("HEALTH FAIL")); self.assertTrue(any("frozen" in l for l in lines))
        run = self.mk(JNL + exceed(), frames=[(b"same", 100 - 20 * i) for i in range(4)])
        self.assertFalse(H.gate_result(run, self.env)[0])

    def test_run_hook_prints_and_never_raises(self):
        import run as runmod
        a = self.mk(JNL + replay(), tag="hk1")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            runmod._health(a, "PPSA00001", dict(self.env))
            runmod._health("/no/such/dir", "PPSA00001", dict(self.env, NPS5_HEALTH="0"))
        self.assertIn("HEALTH OK", buf.getvalue()); self.assertEqual(buf.getvalue().count("HEALTH"), 1)

    def test_prepare_console_carries_the_health_line(self):
        import cache
        d = self.mk(JNL + replay(s=99), tag="cache-prepare")
        class Ctx: environ = dict(self.env); tid = "PPSA00001"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cache._health_line(Ctx, d)
        self.assertTrue(buf.getvalue().startswith("HEALTH OK"), buf.getvalue())

    def test_gate_result(self):
        ok, lines = H.gate_result(self.mk(JNL + replay()), self.env)
        self.assertEqual((ok, lines[0][:9]), (True, "HEALTH OK"))
        ok, lines = H.gate_result(self.mk(JNL + exceed()), self.env)
        self.assertFalse(ok)
        ok, lines = H.gate_result(self.mk(JNL + exceed(), tag="plain", js=False), self.env)
        self.assertEqual((ok, lines), (True, []))                     # not an nps5 run dir: the gate leaves it to its own checks
        ok, lines = H.gate_result(self.mk(JNL + exceed()), dict(self.env, NPS5_HEALTH_GATE="0"))
        self.assertEqual((ok, lines), (True, []))
        ok, _ = H.gate_result(self.mk(JNL + replay(notpub=5)), self.env)
        self.assertTrue(ok)                                           # WARN does not fail the gate

    def test_shadergate_consumes_health(self):
        good = "Shader precompile: done, 10/10: 0 compiled, 10 reloaded, 0 present, 0 skipped, 0 failed, 1.0 s\nLaunch phase: x\n" + ARCH % 0
        run = self.mk(good + JNL + replay(), tag="gg1")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SG.main(["game", run])
        self.assertEqual(rc, 0, buf.getvalue()); self.assertIn("health", buf.getvalue()); self.assertIn("HEALTH OK", buf.getvalue())
        bad = self.mk(good + JNL + replay(), tag="gg2", verdict="CRASH")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SG.main(["game", bad, "--release"])
        self.assertEqual(rc, 1); self.assertIn("FAIL: HEALTH FAIL", buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SG.main(["game", bad])                                # without --release a HEALTH FAIL is printed as a WARN
        self.assertEqual(rc, 0, buf.getvalue()); self.assertIn("WARN: HEALTH FAIL", buf.getvalue())
        old = os.environ.get("NPS5_HEALTH_GATE"); os.environ["NPS5_HEALTH_GATE"] = "0"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(SG.main(["game", bad, "--release"]), 0)
        finally:
            if old is None: del os.environ["NPS5_HEALTH_GATE"]
            else: os.environ["NPS5_HEALTH_GATE"] = old

    def test_shadergate_log_files_are_not_health_checked(self):
        good = "Shader precompile: done, 10/10: 0 compiled, 10 reloaded, 0 present, 0 skipped, 0 failed, 1.0 s\nLaunch phase: x\n" + ARCH % 0
        p = os.path.join(self.tmp, "x.log"); open(p, "w").write(good)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SG.main(["game", p])
        self.assertEqual(rc, 0); self.assertNotIn("HEALTH", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
