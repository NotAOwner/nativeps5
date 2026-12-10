"""Keep a Unity title's per-player code store present and current (the `cache ... code=unity` rows).

The store holds the guest code of every shader found in the player's own game files, so the shipped
pipeline list's `<runtime>` rows (hash + size only, no code) resolve at start. It is built from the
player's dump (a folder, or a package read through the nps5-pkgfsd helper), takes seconds, stays in the
player's cache dir and is never shared."""
import os
import shutil
import struct

from . import codestore


def store_current(path, title, app_ver):
    """True when `path` is an intact-looking store for this title and build (header stamps equal, at least one record)."""
    try:
        with open(path, 'rb') as f:
            h = f.read(codestore.HEADER_BYTES)
        if len(h) < codestore.HEADER_BYTES or os.path.getsize(path) <= codestore.HEADER_BYTES:
            return False
        want = codestore.header(title, app_ver, 0)
        return h[:8] == codestore.MAGIC and struct.unpack_from('<II', h, 8) == (1, codestore.HEADER_BYTES) and h[16:48] == want[16:48]
    except OSError:
        return False


def ensure(path, title, app_ver, open_source, force=False, log=print):
    """Build the store unless a current one is there. `open_source` -> a source (files / reader / close).
    -> 'kept' | 'built' ; raises OSError / ValueError when the game files cannot be read."""
    if not force and store_current(path, title, app_ver):
        return 'kept'
    log('code store: reading the shaders of your game files (a few seconds, once per build)')
    src = open_source()
    try:
        r = codestore.build(src, path, title, app_ver)
    finally:
        src.close()
    if not r['codes']:
        try:
            os.remove(path)
        except OSError:
            pass
        raise ValueError('no shader code found in the game files')
    log('code store: %d shaders (%.1f MB) written' % (r['codes'], r['bytes'] / 1048576.0))
    return 'built'


def ensure_copy(master, dest, title, app_ver, open_source, force=False, log=print):
    """Keep the title's master store (outside the stack dirs, survives a cache prepare) and a copy at `dest` (the dir Kyty reads).
    -> 'kept' | 'built' (the master) ; the copy is made whenever it is missing, stale or different from the master."""
    res = ensure(master, title, app_ver, open_source, force=force, log=log)
    same = (os.path.isfile(dest) and store_current(dest, title, app_ver) and os.path.getsize(dest) == os.path.getsize(master))
    if not same:
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        tmp = dest + '.tmp'
        shutil.copyfile(master, tmp)
        os.replace(tmp, dest)
    return res
