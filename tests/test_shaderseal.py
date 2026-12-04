#!/usr/bin/env python3
"""Tests for scripts/nps5lib/shaderseal.py: the provenance manifest of a title's generated custom-shader files and the shader policy file.
Synthetic files only (made-up hashes): a consistent manifest passes; one byte changed in any generated file, a hand-added list, a hand-edited
manifest line (seal), a recomputed seal with wrong counts, a changed policy and malformed lines all fail. No game data, no GPU."""
import hashlib, os, sys, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(REPO, "scripts", "nps5lib"))
import shaderseal as S  # noqa: E402


def h(s, n=64):
    return hashlib.sha256(s.encode()).hexdigest()[:n]


def keys_list(n):
    rows = ["format\tnps5-metal-keys\t2", "title\tPPSA00000\t01.000.000"]
    for i in range(n):
        rows.append("\t".join([h("p%d" % i, 32), h("s%d" % i, 16), h("k%d" % i, 16), h("b%d" % i), "64x1x1", "sp:r1:S:timed", "lsel", "g16",
                               "exact", "faster", "0.91"]))
    return ("# synthetic\n" + "\n".join(rows) + "\n").encode()


POLICY = b"format\tnps5-shader-policy\t1\nmin_tier\tcs\tS\nmin_tier\tgfx\tSR\npending_max\t0\nship\toff\n"


def make(files=None, policy=POLICY):
    files = files if files is not None else {"metal-shaders.tsv": keys_list(3), "fast-math-deny.txt": b"# deny\n" + h("g", 16).encode() + b"\n"}
    text = S.build("PPSA00000", "01.000.000", "r1", "shpipe-1.0", [("kyty", "fp-00000000"), ("kk", "x")], [("guests", 3)],
                   [("val", 3), ("time", 3)], policy, files, [("cs", "g16", {"ship": 3, "off": 1})])
    return text, dict(files, **({S.POLICY_NAME: policy} if policy else {}))


class Seal(unittest.TestCase):
    def check(self, text, d):
        return S.check(text, lambda n: d.get(n))

    def test_consistent_passes(self):
        text, d = make()
        self.assertEqual(self.check(text, d), [])
        m = S.parse(text)
        self.assertEqual(m["files"]["metal-shaders.tsv"][1], 3)

    def test_byte_changed_in_generated_file_fails(self):
        text, d = make()
        for name in ("metal-shaders.tsv", "fast-math-deny.txt"):
            dd = dict(d)
            dd[name] = d[name].replace(b"g16", b"g17", 1) if b"g16" in d[name] else d[name] + b"x"
            self.assertTrue(any(name in w for w in self.check(text, dd)), name)

    def test_hand_added_list_fails(self):
        text, d = make()
        d = dict(d, **{"metal-gfx-pairs.tsv": b"format\tnps5-metal-gfx-pairs\t3\n"})
        self.assertTrue(any("not in the manifest" in w for w in self.check(text, d)))

    def test_missing_listed_file_fails(self):
        text, d = make()
        d = dict(d)
        del d["fast-math-deny.txt"]
        self.assertTrue(any("missing" in w for w in self.check(text, d)))

    def test_hand_edited_manifest_fails_seal(self):
        text, d = make()
        t2 = text.replace("ship=3", "ship=4")
        self.assertTrue(any("seal" in w for w in self.check(t2, d)))

    def test_recomputed_seal_with_wrong_rows_fails(self):
        text, d = make()
        lines = [ln for ln in text.splitlines() if not ln.startswith("seal\t")]
        lines = [ln.replace("rows=3", "rows=4") for ln in lines]
        t2 = "\n".join(lines + ["seal\t" + S.seal_of(lines)]) + "\n"
        w = self.check(t2, d)
        self.assertTrue(any("rows" in x for x in w), w)
        self.assertFalse(any("seal" in x for x in w))

    def test_policy_change_fails(self):
        text, d = make()
        d = dict(d, **{S.POLICY_NAME: POLICY.replace(b"ship\toff", b"ship\ton")})
        self.assertTrue(any("policy" in w for w in self.check(text, d)))

    def test_no_policy(self):
        text, d = make(policy=b"")
        self.assertEqual(self.check(text, d), [])

    def test_malformed_lines_refused(self):
        for bad in ("format\tnps5-shader-manifest\t2\nseal\t" + "0" * 64 + "\n",
                    "format\tnps5-shader-manifest\t1\nfile\tgame.tsv\t" + "0" * 64 + "\trows=0\nseal\t" + "0" * 64 + "\n",
                    "format\tnps5-shader-manifest\t1\nnote\tsome " + "/" + "Users/x path\nseal\t" + "0" * 64 + "\n",
                    "format\tnps5-shader-manifest\t1\ntitle\tPPSA00000\t01.000.000\n"):
            self.assertTrue(self.check(bad, {}), bad[:60])

    def test_build_refuses_non_generated_file_and_code(self):
        with self.assertRaises(S.SealError):
            make(files={"game.tsv": b"x"})
        with self.assertRaises(S.SealError):
            S.build("PPSA00000", "1", "r1", "kernel void f() {}", [], [], [], b"", {}, [])

    def test_row_count_skips_headers_and_comments(self):
        self.assertEqual(S.row_count(keys_list(5)), 5)
        self.assertEqual(S.row_count(b"# c\nformat\tx\t1\n\n"), 0)


class Policy(unittest.TestCase):
    def test_defaults_and_fields(self):
        p = S.parse_policy(POLICY + b"block\t" + h("g", 16).encode() + b"\ttwin flicker bisect\nclasses\tg16,g17\n")
        self.assertEqual(p["min_tier"], {"cs": "S", "gfx": "SR"})
        self.assertFalse(p["ship"])
        self.assertEqual(p["classes"], ["g16", "g17"])
        self.assertEqual(len(p["block"]), 1)

    def test_bad_policy(self):
        for bad in (b"min_tier\tcs\tS\n", POLICY + b"min_tier\tcs\tX\n", POLICY + b"block\tnothex\twhy\n", POLICY + b"wat\t1\n",
                    POLICY + b"ship\tmaybe\n", POLICY + b"note\t{code}\n", POLICY + b"classes\tm4\n"):
            self.assertTrue(S.check_policy(bad), bad)


class RealFiles(unittest.TestCase):
    def test_every_title_manifest_matches(self):
        gd = os.path.join(REPO, "games")
        for t in sorted(os.listdir(gd)):
            mp = os.path.join(gd, t, S.MANIFEST_NAME)
            if not os.path.exists(mp):
                continue

            def rd(n, t=t):
                p = os.path.join(gd, t, n)
                return open(p, "rb").read() if os.path.exists(p) else None
            self.assertEqual(S.check(open(mp).read(), rd), [], t)


if __name__ == "__main__":
    unittest.main()
