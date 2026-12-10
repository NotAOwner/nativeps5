#!/usr/bin/env python3
"""scripts/gen_env_switches.py on a synthetic checkout: hand-written meanings survive a regeneration, a repeated header line is
dropped, rows of components that were not scanned stay, and a switch only a component's shell script names keeps its row."""
import os, shutil, subprocess, sys, tempfile, unittest
sys.dont_write_bytecode = True
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HEAD = "name\tcomponent\tmeaning\tsource\n"
P = "KYTY" + "_"   # spelled apart so that the generator does not list these synthetic names


class Generate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="envsw.")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for d in ("repo/scripts", "repo/docs", "comp/src", "comp/tools"):
            os.makedirs(os.path.join(self.tmp, d))
        shutil.copy(os.path.join(ROOT, "scripts", "gen_env_switches.py"), os.path.join(self.tmp, "repo", "scripts"))
        self.table = os.path.join(self.tmp, "repo", "docs", "env_switches.tsv")

    def write(self, rel, text):
        with open(os.path.join(self.tmp, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def run_gen(self, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(self.tmp, "repo", "scripts", "gen_env_switches.py"), *args,
                               "comp=" + os.path.join(self.tmp, "comp")], capture_output=True, text=True)

    def rows(self):
        with open(self.table, encoding="utf-8") as f:
            return [l.rstrip("\n").split("\t") for l in f]

    def test_regenerate(self):
        self.write("comp/src/a.cpp", 'x = getenv("%sALPHA"); y = getenv("%sNEW");\n' % (P, P))
        self.write("comp/tools/t.sh", 'BIN="${%sTOOL:-}"\n' % P)
        self.write("repo/docs/env_switches.tsv", HEAD
                   + "%sALPHA\tcomp\tkeeps its meaning\told/path.cpp\n" % P
                   + "%sGONE\tcomp\tno longer read\tsrc/a.cpp\n" % P
                   + "%sGONE2\tcomp\tits script is gone\ttools/none.sh\n" % P
                   + HEAD                                                                 # an append repeated the header
                   + "%sTOOL\tcomp\tnamed by a tool script only\ttools/t.sh\n" % P
                   + "%sELSEWHERE\tother\tcomponent not scanned\tb.cpp\n" % P)
        self.assertEqual(self.run_gen("--check").returncode, 1)
        r = self.run_gen()
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = self.rows()
        self.assertEqual(rows[0], ["name", "component", "meaning", "source"])
        self.assertEqual(sum(1 for q in rows if q[0] == "name"), 1)
        by = {(q[0], q[1]): q for q in rows[1:]}
        self.assertEqual(by[(P + "ALPHA", "comp")][2:], ["keeps its meaning", os.path.join("src", "a.cpp")])
        self.assertEqual(by[(P + "NEW", "comp")][2], "")
        self.assertEqual(by[(P + "TOOL", "comp")][2:], ["named by a tool script only", "tools/t.sh"])
        self.assertIn((P + "ELSEWHERE", "other"), by)
        self.assertNotIn((P + "GONE", "comp"), by)
        self.assertNotIn((P + "GONE2", "comp"), by)
        self.assertEqual(self.run_gen("--check").returncode, 0)                           # stable

    def test_shipped_table_shape(self):
        seen = set()
        with open(os.path.join(ROOT, "docs", "env_switches.tsv"), encoding="utf-8") as f:
            for n, line in enumerate(f):
                q = line.rstrip("\n").split("\t")
                self.assertEqual(len(q), 4, line)
                self.assertEqual(n == 0, q[0] == "name", "header line %d" % (n + 1))
                self.assertNotIn((q[0], q[1]), seen, line)
                seen.add((q[0], q[1]))


if __name__ == "__main__":
    unittest.main()
