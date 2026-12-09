#!/usr/bin/env python3
"""Synthetic tests for scripts/nps5lib/levelstart.py (scripts/playroom-start-level.sh). No game data, no title run."""
import os, sys, tempfile, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from nps5lib import levelstart  # noqa: E402


class FakeClient:
    """The nps5-pkgfsd pipe client's open/read over a dict of package entries."""

    def __init__(self, entries):
        self.entries = entries
        self.names = list(entries)

    def open(self, path):
        if path not in self.entries:
            raise OSError("not in the package")
        return self.names.index(path), len(self.entries[path])

    def read(self, fid, off, n):
        return self.entries[self.names[fid]][off:off + n]


class LevelStartTests(unittest.TestCase):
    def test_level_names(self):
        for good in ("ps_labo_00", "A1_b"):
            self.assertEqual(levelstart.check_level(good), good)
        for bad in ("", "../x", "a/b", "a b", "lvl;rm", "x.y", "-x"):
            with self.assertRaises(levelstart.Err):
                levelstart.check_level(bad)

    def test_folder_source(self):
        with tempfile.TemporaryDirectory() as t:
            app0 = os.path.join(t, "app0")
            d = os.path.join(app0, "data", "prein", "levels", "lvl_a")
            os.makedirs(d)
            for n in levelstart.FILES:
                with open(os.path.join(d, n), "wb") as f:
                    f.write(n.encode())
            game = dict(kind="folder", app0=app0)
            files = levelstart.read_level("lvl_a", {}, t, game=game)
            self.assertEqual(files, {n: n.encode() for n in levelstart.FILES})
            ovl = levelstart.make_overlay("lvl_a", os.path.join(t, "ovl"), files)
            for n in levelstart.FILES:
                with open(os.path.join(ovl, "data", "prein", "levels", levelstart.HUB, n), "rb") as f:
                    self.assertEqual(f.read(), n.encode())
            with self.assertRaises(levelstart.Err):
                levelstart.read_level("lvl_missing", {}, t, game=game)

    def test_package_source(self):
        entries = {"data/prein/levels/lvl_b/%s" % n: ("pkg " + n).encode() for n in levelstart.FILES}
        game = dict(kind="package", app0="/srv/none", pkg="/srv/game.pkg")
        files = levelstart.read_level("lvl_b", {}, "/srv", game=game, client=FakeClient(entries))
        self.assertEqual(files, {n: ("pkg " + n).encode() for n in levelstart.FILES})
        with self.assertRaises(levelstart.Err):
            levelstart.read_level("lvl_c", {}, "/srv", game=game, client=FakeClient(entries))

    def test_no_game_named(self):
        # no titles/PPSA01325.env and no NPS5_APP0_DIR: a clear refusal naming the file, not a guessed folder
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(levelstart.Err) as cm:
                levelstart.read_level("lvl_a", {"NPS5_PUBLIC_DIR": t, "NPS5_SCRATCH": t}, t)
            self.assertIn(os.path.join(t, "titles", "PPSA01325.env"), str(cm.exception))

    def test_bad_titles_file_is_an_err(self):
        # a malformed titles file is reported as the script's own error (run.Refuse would end in a traceback)
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "titles"))
            with open(os.path.join(t, "titles", "PPSA01325.env"), "w") as f:
                f.write("NOT_A_KEY=1\n")
            with self.assertRaises(levelstart.Err):
                levelstart.read_level("lvl_a", {"NPS5_PUBLIC_DIR": t, "NPS5_SCRATCH": t}, t)

    def test_app0_dir_wins(self):
        # NPS5_APP0_DIR (as nps5 run) names the dump folder even when the titles file names no game
        with tempfile.TemporaryDirectory() as t:
            app0 = os.path.join(t, "dump")
            d = os.path.join(app0, "data", "prein", "levels", "lvl_a")
            os.makedirs(d)
            os.makedirs(os.path.join(app0, "sce_sys"))
            with open(os.path.join(app0, "eboot.bin"), "wb") as f:
                f.write(b"\0" * 16)
            for n in levelstart.FILES:
                with open(os.path.join(d, n), "wb") as f:
                    f.write(n.encode())
            env = {"NPS5_PUBLIC_DIR": t, "NPS5_SCRATCH": os.path.join(t, "scratch"), "NPS5_APP0_DIR": app0}
            self.assertEqual(levelstart.read_level("lvl_a", env, t), {n: n.encode() for n in levelstart.FILES})

    def test_overlay_replaced(self):
        with tempfile.TemporaryDirectory() as t:
            root = os.path.join(t, "ovl")
            ovl = levelstart.make_overlay("lvl_a", root, {"level.lvx": b"1"})
            stale = os.path.join(ovl, "stale")
            open(stale, "w").close()
            levelstart.make_overlay("lvl_a", root, {"level.lvx": b"2"})
            self.assertFalse(os.path.exists(stale))


if __name__ == "__main__":
    unittest.main()
