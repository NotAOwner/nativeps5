"""Find every compiled guest program in a Unity PS5 player: Shader and ComputeShader objects of the
UnityFS bundles and player data files, and the shader images embedded in executables.
A source is anything with files() -> [(name, size)] and reader(name) -> rd(off, n)."""
import hashlib
import struct

from . import serialized, unityfs, ushader

PLAYER_FILES = ('globalgamemanagers', 'globalgamemanagers.assets', 'resources.assets',
                'unity default resources', 'unity_builtin_extra')
CLASSES = (serialized.CLASS_SHADER, 72)            # Shader, ComputeShader
EXE_SUFFIX = ('.bin', '.prx', '.sprx', '.elf', '.self')


class Stats(dict):
    def __missing__(self, k):
        return 0


def serialized_files(src):
    """Yield (container name, node name, positional reader) for every serialized file."""
    for name, size in sorted(src.files()):
        base = name.rsplit('/', 1)[-1]
        if base.endswith(('.resS', '.resource')) or size < 8:
            continue
        rd = src.reader(name)
        if base.endswith('.bundle') or rd(0, 8) == unityfs.MAGIC:
            try:
                b = unityfs.Bundle(rd, size)
            except (unityfs.BundleError, struct.error, ValueError) as e:
                yield name, None, e
                continue
            for node in b.nodes:
                if node[3] & 4:
                    yield name, node[0], b.node_reader(node)
        elif base in PLAYER_FILES or base.startswith(('sharedassets', 'level')):
            yield name, base, rd


def walk_objects(src, stats):
    """Yield (container, class id, object sha, value dict) once per distinct Shader / ComputeShader
    object. Files without type trees borrow a tree from a file of the same engine version."""
    seen, trees, deferred = set(), {}, []
    for cont, node, rd in serialized_files(src):
        if node is None:
            stats['bad_containers'] += 1
            continue
        try:
            sf = serialized.SerializedFile(rd)
        except (serialized.SerializedError, struct.error, ValueError):
            stats['bad_files'] += 1
            continue
        stats['serialized_files'] += 1
        for cid in CLASSES:
            objs = [o for o in sf.objects if o[3] == cid]
            if not objs:
                continue
            t = sf.tree_for(cid)
            if t is None:
                deferred.append((cont, sf, objs, cid))
                continue
            trees.setdefault(cid, t)
            yield from _objects(cont, sf, objs, t, cid, seen, stats)
    for cont, sf, objs, cid in deferred:
        if cid not in trees:
            stats['no_tree_objects'] += len(objs)
            continue
        stats['borrowed_tree_objects'] += len(objs)
        yield from _objects(cont, sf, objs, trees[cid], cid, seen, stats)


def _objects(cont, sf, objs, tree, cid, seen, stats):
    for o in objs:
        try:
            raw = sf.read_object(o)
        except (unityfs.BundleError, struct.error, ValueError):     # a damaged storage block (Lz4Error is a ValueError): count it, go on
            stats['object_parse_errors'] += 1
            continue
        sha = hashlib.sha256(raw).hexdigest()[:16]
        if sha in seen:
            continue
        seen.add(sha)
        try:
            v, end = serialized.read_value(tree, raw, 0)
            if end != len(raw):
                raise serialized.SerializedError('object not consumed (%d of %d)' % (end, len(raw)))
        except (serialized.SerializedError, struct.error, ValueError, KeyError):
            stats['object_parse_errors'] += 1
            continue
        stats['objects_class%d' % cid] += 1
        yield cont, cid, sha, v


def compute_programs(v):
    """Yield (platform, kind, payload, header size) for every kernel variant of a ComputeShader value."""
    for var in v.get('variants') or []:
        for k in var.get('kernels') or []:
            for pr in k.get('variantMap') or []:
                for plat, kind, payload, hs in ushader.chunks(pr['second']['code']):
                    if payload:
                        yield plat, kind, payload, hs


def scan_raw_elves(d):
    """Embedded shader ELF images in a plain byte image (an executable): [(offset, elf)]."""
    out, i = [], d.find(ushader.ELF_MAGIC + b'\x02\x01')
    while i >= 0:
        try:
            if struct.unpack_from('<H', d, i + 18)[0] == ushader.EM_AMDGPU:
                shoff = struct.unpack_from('<Q', d, i + 40)[0]
                shentsize, shnum = struct.unpack_from('<HH', d, i + 58)
                end = shoff + shentsize * shnum
                if 0 < shnum < 64 and end < (1 << 24):
                    for k in range(shnum):
                        st, _f, _a, off, sz = struct.unpack_from('<IQQQQ', d, i + shoff + shentsize * k + 4)
                        if st != 8:
                            end = max(end, off + sz)
                    if i + end <= len(d):
                        out.append((i, d[i:i + end]))
        except struct.error:
            pass
        i = d.find(ushader.ELF_MAGIC + b'\x02\x01', i + 4)
    return out


def _emit(stats, origin, typ, kind, elf, hs=0, plat=23):
    stats['program_chunks'] += 1
    try:
        hdr, code = ushader.split_program(elf, hs)
    except (ushader.ShaderError, struct.error):
        stats['elf_errors'] += 1
        return None
    return origin, typ, kind + 100 * (plat == 24), hdr, code


def unity_module(src, stats, suffixes=None):
    """Plug-in: Unity player data (UnityFS bundles, serialized files, type trees) -> Shader / ComputeShader programs."""
    for cont, cid, sha, v in walk_objects(src, stats):
        try:
            if cid == serialized.CLASS_SHADER:
                it = ((typ, kind, elf, hs, plat) for plat, typ, kind, elf, hs in ushader.programs(v))
            else:
                it = ((0, kind, elf, hs, plat) for plat, kind, elf, hs in compute_programs(v))
            for typ, kind, elf, hs, plat in it:
                r = _emit(stats, sha, typ, kind, elf, hs, plat)
                if r:
                    yield r
        except (ushader.ShaderError, struct.error, KeyError, IndexError, TypeError, ValueError):   # ValueError: Lz4Error of a damaged blob
            stats['blob_errors'] += 1


def raw_elf_module(src, stats, suffixes=EXE_SUFFIX):
    """Default plug-in: PS5 guest shader ELF images (e_machine 224) found by a plain byte scan of every uncompressed file whose
    name ends in one of `suffixes` (executables by default; a title's container module can pass its own data-file suffixes)."""
    for name, size in sorted(src.files()):
        base = name.rsplit('/', 1)[-1]
        if base.endswith(tuple(suffixes)) and 8 <= size < (1 << 30):
            rd = src.reader(name)
            if rd(0, 8) == unityfs.MAGIC:
                continue
            for _off, elf in scan_raw_elves(rd(0, size)):
                stats['exe_images'] += 1
                r = _emit(stats, 'exe:' + base, 0, -1, elf)
                if r:
                    yield r


# Container modules: name -> generator function(src, stats) yielding programs. A module reads whatever container format its engine uses
# through the source (files() / reader(name)) and yields (origin, gpu type, kind, Agc header, code). Add engines here.
MODULES = {'unity': unity_module, 'raw-elf': raw_elf_module}
DEFAULT_MODULES = ('unity', 'raw-elf')


def walk_programs(src, stats, modules=DEFAULT_MODULES):
    """Yield (origin, gpu type, kind, Agc header, code) for every program found by the named modules (not deduped).
    `code` is the code section as the run-time key holds it (ISA + footer). kind 4 = the second
    colour-export form of a pixel shader; platform 24 kinds are +100."""
    for m in modules:
        yield from MODULES[m](src, stats)
