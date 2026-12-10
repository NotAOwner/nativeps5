#!/usr/bin/env python3
"""Synthetic tests for scripts/nps5lib/addcont.py (add-on packages beside the game -> the nps5addcont/1 manifest of `nps5 build`)
and its use in scripts/nps5. Every package here is made by the test (headers and a param entry only); no game data, no title run."""
import importlib.util, json, os, shutil, struct, sys, tempfile, unittest
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "scripts", "nps5lib")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


ac = _load("nps5_addcont_t", os.path.join(LIB, "addcont.py"))
from importlib.machinery import SourceFileLoader
_cli_path = os.path.join(HERE, "..", "scripts", "nps5")
_spec = importlib.util.spec_from_loader("nps5_cli_t", SourceFileLoader("nps5_cli_t", _cli_path))
cli = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(cli)

GAME_CID = "UP0000-PPSA00001_00-FIXTUREGAME00001"


def cnt(content_id, entries):
    """A CNT header (big endian) with an entry table: entries = [(id, flags1, bytes)]."""
    table = 0x100
    data_at = table + 32 * len(entries)
    h = bytearray(0x100)
    h[0:4] = b"\x7fCNT"
    struct.pack_into(">I", h, 0x10, len(entries)); struct.pack_into(">I", h, 0x18, table)
    struct.pack_into(">I", h, 0x74, 0x21)
    h[0x40:0x40 + len(content_id)] = content_id.encode()
    t, body = bytearray(), bytearray()
    for eid, flags1, b in entries:
        t += struct.pack(">IIIIII", eid, 0, flags1, 0, data_at + len(body), len(b)) + b"\0" * 8
        body += b
    return bytes(h) + bytes(t) + bytes(body)


def ps5_pkg(content_id, param=None, flags1=0, at=0x400):
    """A FIH container whose header names the CNT offset (0x58), the CNT holding param.json (entry 0x2000)."""
    param = {"contentId": content_id, "titleId": content_id[7:16]} if param is None else param
    c = cnt(content_id, [(0x1200, 0x08000000, b"icon"), (0x2000, flags1, json.dumps(param).encode())])
    h = bytearray(at)
    h[0:4] = b"\x7fFIH"
    struct.pack_into("<Q", h, 0x58, at)
    return bytes(h) + c + b"\x5a" * 64


def sfo(kv):
    keys, data, idx = b"", b"", b""
    for k, v in kv.items():
        b = v.encode() + b"\0"
        idx += struct.pack("<HHIII", len(keys), 0x0204, len(b), len(b), len(data))
        keys += k.encode() + b"\0"; data += b
    kt = 20 + len(idx)
    return struct.pack("<4sIIII", b"\0PSF", 0x101, kt, kt + len(keys), len(kv)) + idx + keys + data


def put(path, data):
    with open(path, "wb") as f:
        f.write(data)


class PackageInfo(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="addcont_t.")
        self.addCleanup(shutil.rmtree, self.d, True)

    def p(self, name, data):
        path = os.path.join(self.d, name); put(path, data); return path

    def test_ps5_package(self):
        i = ac.package_info(self.p("a.pkg", ps5_pkg("UP0000-PPSA00001_00-ADDONA0000000001")))
        self.assertEqual(i, dict(content_id="UP0000-PPSA00001_00-ADDONA0000000001", title_id="PPSA00001", label="ADDONA0000000001"))

    def test_ps4_package(self):
        data = cnt("UP0000-CUSA00001_00-ADDONB0000000002", [(0x1000, 0, sfo({"CATEGORY": "ac", "CONTENT_ID": "UP0000-CUSA00001_00-ADDONB0000000002"}))])
        self.assertEqual(ac.package_info(self.p("b.pkg", data))["label"], "ADDONB0000000002")
        game = cnt("UP0000-CUSA00001_00-GAME000000000000", [(0x1000, 0, sfo({"CATEGORY": "gd", "CONTENT_ID": "UP0000-CUSA00001_00-GAME000000000000"}))])
        with self.assertRaises(ac.NotAddon):
            ac.package_info(self.p("g.pkg", game))

    def test_refused(self):
        cid = "UP0000-PPSA00001_00-ADDONA0000000001"
        for name, data in (("app.pkg", ps5_pkg(cid, {"contentId": cid, "applicationCategoryType": 0})),   # the game itself
                           ("enc.pkg", ps5_pkg(cid, flags1=0x80000000)),                                    # encrypted param entry
                           ("bad.pkg", ps5_pkg("not-a-content-id")),
                           ("short.pkg", b"\x7fFIH" + b"\0" * 8),
                           ("off.pkg", b"\x7fFIH" + b"\0" * 0x54 + struct.pack("<Q", 1 << 40) + b"\0" * 0xa0),
                           ("noparam.pkg", b"\x7fFIH" + b"\0" * 0x54 + struct.pack("<Q", 0x100) + b"\0" * 0xa0 + cnt(cid, [(0x1200, 0, b"x")]))):
            with self.assertRaises(ac.NotAddon, msg=name):
                ac.package_info(self.p(name, data))


class Discover(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="addcont_t.")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.game = os.path.join(self.root, "game.pkg")
        put(self.game, cnt(GAME_CID, []))                       # a package file only needs its content id for the title id
        self.dlc = os.path.join(self.root, "DLC"); os.mkdir(self.dlc)
        put(os.path.join(self.dlc, "b.pkg"), ps5_pkg("UP0000-PPSA00001_00-ADDONB0000000002"))
        put(os.path.join(self.dlc, "a.pkg"), ps5_pkg("UP0000-PPSA00001_00-ADDONA0000000001"))
        put(os.path.join(self.dlc, "._a.pkg"), b"\0\5\26\7" + b"\0" * 60)          # macOS AppleDouble twin
        put(os.path.join(self.dlc, "other.pkg"), ps5_pkg("UP0000-PPSA00002_00-ADDONC0000000003"))
        put(os.path.join(self.dlc, "copy.pkg"), ps5_pkg("UP0000-PPSA00001_00-ADDONA0000000001"))
        put(os.path.join(self.dlc, "readme.txt"), b"not a package")
        os.mkdir(os.path.join(self.dlc, "sub"))

    def test_discover(self):
        self.assertEqual(ac.game_title_id(self.game), "PPSA00001")
        self.assertEqual(ac.default_dir(self.game), self.dlc)
        e, notes = ac.discover(self.dlc, "PPSA00001")
        self.assertEqual([x["label"] for x in e], ["ADDONA0000000001", "ADDONB0000000002"])
        self.assertEqual({(x["package_type"], x["download_status"]) for x in e}, {(3, 4)})
        self.assertEqual(len(notes), 2)
        self.assertTrue(any("other.pkg" in n and "PPSA00002" in n for n in notes))
        self.assertTrue(any("copy.pkg" in n and "already listed" in n for n in notes) or any("a.pkg" in n and "already listed" in n for n in notes))

    def test_manifest_is_ids_only(self):
        e, _ = ac.discover(self.dlc, "PPSA00001")
        text = ac.manifest_text(e)
        self.assertEqual(text.splitlines()[0], "# nps5addcont/1")
        self.assertIn("ADDONA0000000001\tUP0000-PPSA00001_00-ADDONA0000000001\t3\t4", text)
        self.assertNotIn(self.root, text); self.assertNotIn(".pkg", text)

    def test_game_folder(self):
        g = os.path.join(self.root, "folder"); os.makedirs(os.path.join(g, "sce_sys"))
        with open(os.path.join(g, "sce_sys", "param.json"), "w") as f:
            json.dump({"titleId": "PPSA00001", "contentId": GAME_CID, "applicationCategoryType": 0}, f)
        self.assertEqual(ac.game_title_id(g), "PPSA00001")
        self.assertEqual(ac.default_dir(g), os.path.join(g, "DLC"))
        g4 = os.path.join(self.root, "ps4"); os.makedirs(os.path.join(g4, "sce_sys"))
        put(os.path.join(g4, "sce_sys", "param.sfo"), sfo({"TITLE_ID": "CUSA00001", "CATEGORY": "gd"}))
        self.assertEqual(ac.game_title_id(g4), "CUSA00001")
        self.assertIsNone(ac.game_title_id(os.path.join(self.root, "missing")))

    def test_build_step(self):
        logs = []
        path = ac.build_step(self.game, None, {}, log=logs.append)
        try:
            with open(path) as f:
                self.assertEqual(len([l for l in f.read().splitlines() if not l.startswith("#")]), 2)
        finally:
            os.remove(path)
        self.assertTrue(any("2 entitled" in l for l in logs))
        self.assertIsNone(ac.build_step(self.game, "off", {}, log=logs.append))
        self.assertIsNone(ac.build_step(self.game, None, {"NPS5_DLC_DIR": "off"}, log=logs.append))
        with self.assertRaises(ValueError):
            ac.build_step(self.game, os.path.join(self.root, "nope"), {}, log=logs.append)
        lone = os.path.join(self.root, "lone"); os.mkdir(lone); put(os.path.join(lone, "g.pkg"), cnt(GAME_CID, []))
        self.assertIsNone(ac.build_step(os.path.join(lone, "g.pkg"), None, {}, log=logs.append))   # no DLC folder: as before
        p2 = ac.build_step(os.path.join(lone, "g.pkg"), self.dlc, {}, log=logs.append)            # --dlc names the folder
        self.assertIsNotNone(p2); os.remove(p2)

    def test_split_args(self):
        self.assertEqual(ac.split_args(["build", "g.pkg", "-o", "x"]), (["build", "g.pkg", "-o", "x"], None))
        self.assertEqual(ac.split_args(["build", "g.pkg", "--dlc", "/d", "-j", "4"]), (["build", "g.pkg", "-j", "4"], "/d"))
        self.assertEqual(ac.split_args(["build", "--dlc=/d", "g.pkg"]), (["build", "g.pkg"], "/d"))
        self.assertEqual(ac.split_args(["build", "g.pkg", "--no-dlc"]), (["build", "g.pkg"], "off"))
        with self.assertRaises(ValueError):
            ac.split_args(["build", "g.pkg", "--dlc"])

    def test_damaged_sfo_is_left_out_not_fatal(self):
        bad = bytearray(sfo({"CATEGORY": "ac", "CONTENT_ID": "UP0000-PPSA00001_00-ADDOND0000000004"}))
        for i in range(20 + 16, len(bad)):                      # no key terminator left: index() raises ValueError
            if bad[i] == 0:
                bad[i] = 0x41
        h = cnt("UP0000-PPSA00001_00-ADDOND0000000004", [(0x1000, 0, bytes(bad))])
        put(os.path.join(self.dlc, "d.pkg"), h)
        e, notes = ac.discover(self.dlc, "PPSA00001")
        self.assertEqual([x["label"] for x in e], ["ADDONA0000000001", "ADDONB0000000002"])
        self.assertTrue(any(n.startswith("d.pkg: left out") for n in notes))

    def test_manifest_file_removed_when_the_build_stops_early(self):
        env = dict(os.environ, NPS5_GO_NPS5=os.path.join(self.root, "missing-go"))
        orig_bfp = cli.build_from_package
        cli.build_from_package = lambda argv, environ: None     # the package could not be made into a folder
        self.addCleanup(setattr, cli, "build_from_package", orig_bfp)
        env.pop("NPS5_DLC_DIR", None)
        g = os.path.join(self.root, "folder3"); os.makedirs(os.path.join(g, "sce_sys"))
        with open(os.path.join(g, "sce_sys", "param.json"), "w") as f:
            json.dump({"titleId": "PPSA00001", "applicationCategoryType": 0}, f)
        shutil.copytree(self.dlc, os.path.join(g, "DLC"))
        tmpd = tempfile.mkdtemp(prefix="addcont_tmp.")
        self.addCleanup(shutil.rmtree, tmpd, True)
        tempfile.tempdir = tmpd
        try:
            rc = cli.main(["build", g], env)
        finally:
            tempfile.tempdir = None
        self.assertEqual(rc, 2)
        self.assertEqual(os.listdir(tmpd), [])

    def test_cli_hands_the_manifest_to_the_go_build(self):
        """scripts/nps5 build: the Go build sees NPS5_ADDCONT_FILE (the manifest) and not the --dlc option; the file is gone afterwards."""
        fake = os.path.join(self.root, "fake-go-nps5")
        out = os.path.join(self.root, "seen.json")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\npython3 -I -c 'import json,os,sys; p=os.environ.get(\"NPS5_ADDCONT_FILE\"); "
                    "json.dump(dict(argv=sys.argv[2:], text=open(p).read() if p else None, path=p), open(sys.argv[1],\"w\"))' %s \"$@\"\n" % out)
        os.chmod(fake, 0o755)
        g = os.path.join(self.root, "folder2"); os.makedirs(os.path.join(g, "sce_sys"))
        with open(os.path.join(g, "sce_sys", "param.json"), "w") as f:
            json.dump({"titleId": "PPSA00001", "applicationCategoryType": 0}, f)
        env = dict(os.environ, NPS5_GO_NPS5=fake, NPS5_SCRATCH=os.path.join(self.root, "scratch"))
        env.pop("NPS5_DLC_DIR", None)
        kept = os.path.join(self.root, "scratch", "build", "PPSA00001", "addcont.tsv")
        rc = cli.main(["build", g, "--dlc", self.dlc, "-j", "2"], env)
        self.assertEqual(rc, 0)
        with open(kept) as f:                                           # the copy `nps5 run` passes as NPS5_ADDCONT_MANIFEST
            self.assertIn("ADDONB0000000002", f.read())
        with open(out) as f:
            seen = json.load(f)
        self.assertEqual(seen["argv"], ["build", g, "-j", "2"])
        self.assertIn("ADDONB0000000002", seen["text"])
        self.assertFalse(os.path.exists(seen["path"]))
        rc = cli.main(["build", g, "-j", "2"], env)                     # no DLC folder in the game folder: no manifest
        with open(out) as f:
            self.assertIsNone(json.load(f)["text"])
        self.assertFalse(os.path.exists(kept))                          # a build without add-ons drops the old copy
        self.assertEqual(cli.main(["build", g, "--dlc", os.path.join(self.root, "nope")], env), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
