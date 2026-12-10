"""Game sources for the walk: a plain folder, or a package read through the nps5-pkgfsd helper.
Nothing is ever written to a source."""
import os


class DirSource:
    def __init__(self, root):
        self.root = root

    def files(self):
        out = []
        for dp, _dn, fn in os.walk(self.root):
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    if os.path.isfile(p) and not os.path.islink(p):
                        out.append((os.path.relpath(p, self.root), os.path.getsize(p)))
                except OSError:
                    pass
        return out

    def reader(self, name):
        path = os.path.join(self.root, name)

        def rd(off, n):
            with open(path, 'rb') as f:
                f.seek(off)
                return f.read(n)
        return rd

    def close(self):
        pass


class PkgSource:
    """client: nps5lib.pkgsource.PkgClient (list / read / close)."""

    def __init__(self, client):
        self.c = client
        self._files = {name: (fid, size) for fid, size, name in client.list()}

    def files(self):
        return [(n, s) for n, (_f, s) in self._files.items()]

    def reader(self, name):
        fid = self._files[name][0]
        return lambda off, n: self.c.read(fid, off, n)

    def close(self):
        self.c.close()


def open_game(pkgsource, pkg, helper, pkg_cache, app0):
    """The player's game as a walk source: the package through the helper when both are known, else the folder `app0`.
    `pkgsource` is nps5lib/pkgsource.py (PkgClient)."""
    if pkg and helper:
        return PkgSource(pkgsource.PkgClient(helper, pkg, pkg_cache))
    if not app0 or not os.path.isdir(app0):
        raise OSError('no game folder or package to read the shaders from')
    return DirSource(app0)
