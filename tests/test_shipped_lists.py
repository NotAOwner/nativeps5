#!/usr/bin/env python3
"""Every shipped games/*/pipelines.kyplst must be free of dirty compute input-info bytes (kyplst.py check), the 2026-11-30 ASTRO
regression (junk indirect/async bytes -> the prepare built keys the game never dispatches -> live compiles).

KNOWN_DIRTY is the explicit exemption list (v1.4.6: SAROS ships its v1.4.5 list; the repair waits for a SAROS run). An id listed there FAILS once its list is
clean, so an exemption cannot outlive its reason.
A list repaired after its no-game-code proof keeps the proof's counts: its .verified names the proved bytes (proof_sha256) and the
shaders count of the counts= line must still equal the list's entries."""
import glob, os, re, sys, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "scripts", "nps5lib"))
import kyplst as K  # noqa: E402

KNOWN_DIRTY = set()                  # v1.4.7: SAROS ships the repaired union list (prepare + run on box 3, 2026-12-03)

# SAROS pin: v1.4.7 ships the union of the v1.4.5 list and a USER playtest's journals + program cache (1988 shaders, 2245 permutations,
# 468 pipelines; compute padding repaired), proved with verify --programs and prepared + run on box 3 (2026-12-03). Changing it is a
# deliberate act: update this sha only together with a SAROS prepare + run.
SAROS_V145_SHA256 = "99132a84c213879424a43e625fc4ed051238c3dd1894aa8db973e377172c6b46"

# PPSA01325 pin (prlvl 2026-12-03): the upstream KytyPS5 list (732 pipelines) + the USER's laptop play sessions (journals + program
# cache) + the box 3 sessions (1012 pipelines), rebound with kyrebind (USER 2026-12-03, pipelines.kyplst.ship): the upstream records
# carried another binding layout and never published (719 of 1012). 370 shaders, 423 permutations, 462 pipelines; verify --programs,
# fresh prepare + hub run from the USER's save. Update only together with a PPSA01325 prepare + run.
# v1.4.8 (prlist + prlvl 2026-12-04): + 27 pipelines from a play session past the hub, + 5 shaders / 10 permutations / 22 pipelines from the
# level harvest: 380 shaders (vertex 123, pixel 179, compute 78), 444 permutations, 511 pipelines (PLAYROOM_COUNTS, read from the bytes).
PLAYROOM_COUNTS = dict(shaders=380, vertex=123, pixel=179, compute=78, permutations=444, pipelines=511)
PLAYROOM_SHA256 = "bd65f801203a7696c26d5f7b018ea7bcdbd960d059564cd1732733b52edcc286"

HAVE_ZSTD = True
try:
    K._unzstd(K._zstd(b"probe" * 10))
except (OSError, K.FormatError):
    HAVE_ZSTD = False


@unittest.skipUnless(HAVE_ZSTD, "needs Python 3.14 or the zstd tool")
class Shipped(unittest.TestCase):
    def test_lists_are_clean(self):
        lists = sorted(glob.glob(os.path.join(ROOT, "games", "*", "pipelines.kyplst")))
        self.assertTrue(lists)
        for path in lists:
            gid = os.path.basename(os.path.dirname(path))
            st = K.check(path)
            if gid in KNOWN_DIRTY:
                self.assertTrue(st["repaired"], "%s is clean now: remove it from KNOWN_DIRTY (the SAROS fix landed)" % gid)
                continue
            self.assertEqual(st["repaired"], 0, "%s: %d compute entries with dirty padding; run: python3 -I scripts/nps5lib/kyplst.py fix LIST OUT" % (gid, st["repaired"]))
            self.assertEqual(st["unknown_layout"], 0, "%s: compute input info of an unknown layout" % gid)

    def test_saros_list_is_the_v145_one(self):
        import hashlib
        with open(os.path.join(ROOT, "games", "PPSA07631", "pipelines.kyplst"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), SAROS_V145_SHA256)

    def test_playroom_list_is_the_harvested_union(self):
        import hashlib
        with open(os.path.join(ROOT, "games", "PPSA01325", "pipelines.kyplst"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), PLAYROOM_SHA256)

    def test_playroom_list_counts(self):
        # the counts of the shipped list, read from its sections (shaders: per stage; permutations / pipelines: the section's count word),
        # must be PLAYROOM_COUNTS and the counts= line of its .verified record (the no-game-code proof ran on these entries)
        path = os.path.join(ROOT, "games", "PPSA01325", "pipelines.kyplst")
        with open(path, "rb") as f:
            got = list_counts(f.read())
        self.assertEqual(got, PLAYROOM_COUNTS)
        with open(path + ".verified") as r:
            line = [l for l in r.read().splitlines() if l.startswith("counts=")]
        self.assertEqual(line, ["counts=shaders %(shaders)d (vertex %(vertex)d, pixel %(pixel)d, compute %(compute)d), permutations %(permutations)d, "
                                "pipelines %(pipelines)d" % got])

    def test_repaired_lists_keep_their_proved_counts(self):
        for path in sorted(glob.glob(os.path.join(ROOT, "games", "*", "pipelines.kyplst"))):
            if os.path.isfile(path + ".verified"):
                with open(path, "rb") as f, open(path + ".verified") as r:
                    self.assertEqual(proved_count_problems(f.read(), r.read()), [], path)


SECTION_PERMUTATIONS, SECTION_PIPELINES = 4, 5
VERTEX_STAGES, PIXEL_STAGE = (1, 5), 2       # Kyty ShaderType: Vertex and Mesh (the verify tool counts mesh under vertex), Pixel; compute = K.COMPUTE_STAGE


def list_counts(data):
    """-> dict(shaders, vertex, pixel, compute, permutations, pipelines) of a kyplst: shader stages from the shaders section, the other two
    from the leading count word of their sections."""
    import struct
    _v, secs = K.read_sections(data)
    by = {s["id"]: s["raw"] for s in secs}
    st = [e[1] for e in K.compute_infos(by[K.SECTION_SHADERS])]
    return dict(shaders=len(st), vertex=sum(1 for x in st if x in VERTEX_STAGES), pixel=st.count(PIXEL_STAGE), compute=st.count(K.COMPUTE_STAGE),
                permutations=struct.unpack_from("<I", by[SECTION_PERMUTATIONS])[0], pipelines=struct.unpack_from("<I", by[SECTION_PIPELINES])[0])


def proved_count_problems(data, record):
    """A list repaired after its proof (record has proof_sha256) must keep the proof's entry and compute counts. -> problems."""
    rec = dict(l.split("=", 1) for l in record.splitlines() if "=" in l and not l.startswith("#"))
    if "proof_sha256" not in rec:
        return []
    bad = []
    if not re.match(r"^[0-9a-f]{64}$", rec["proof_sha256"]) or rec["proof_sha256"] == rec.get("sha256"):
        bad.append("proof_sha256 must name the proved bytes, which differ from these")
    if "repair" not in rec:
        bad.append("a repaired list says what the repair changed")
    m = re.match(r"shaders (\d+) \(vertex \d+, pixel \d+, compute (\d+)\)", rec.get("counts", ""))
    if not m:
        return bad + ["no counts line"]
    _v, secs = K.read_sections(data)
    entries = K.compute_infos(next(s for s in secs if s["id"] == K.SECTION_SHADERS)["raw"])
    if len(entries) != int(m.group(1)):
        bad.append("entry count %d differs from the proved %s" % (len(entries), m.group(1)))
    if sum(1 for e in entries if e[1] == K.COMPUTE_STAGE) != int(m.group(2)):
        bad.append("compute count differs from the proved list")
    return bad


@unittest.skipUnless(HAVE_ZSTD, "needs Python 3.14 or the zstd tool")
class ProvedCounts(unittest.TestCase):
    """Synthetic lists (tests/test_kyplst.py builders)."""
    def setUp(self):
        sys.path.insert(0, HERE)
        import test_kyplst as T
        self.T = T
        dirty = T.compute_info(0xc9, 0x01)
        self.data = T.list_file([(K.SECTION_SHADERS, T.shaders_section([T.shader(4, T.words(0), dirty, h=1), T.shader(1, T.words(0), b"", h=2)]))])
        self.rec = "sha256=%s\nproof_sha256=%s\nrepair=kyplst fix\ncounts=shaders %%d (vertex 1, pixel 0, compute %%d)\n" % ("a" * 64, "b" * 64)

    def test_kept_counts_pass(self):
        self.assertEqual(proved_count_problems(self.data, self.rec % (2, 1)), [])

    def test_lost_entry_fails(self):
        self.assertTrue(proved_count_problems(self.data, self.rec % (3, 1)))
        self.assertTrue(proved_count_problems(self.data, self.rec % (2, 2)))

    def test_unrepaired_record_is_not_judged(self):
        self.assertEqual(proved_count_problems(self.data, "sha256=%s\n" % ("a" * 64)), [])

    def test_proof_hash_must_differ_and_repair_is_named(self):
        self.assertTrue(proved_count_problems(self.data, ("sha256=%s\nproof_sha256=%s\nrepair=x\ncounts=shaders 2 (vertex 1, pixel 0, compute 1)\n" % ("a" * 64, "a" * 64))))
        self.assertTrue(proved_count_problems(self.data, self.rec.replace("repair=kyplst fix\n", "") % (2, 1)))

if __name__ == "__main__":
    unittest.main()
