#!/usr/bin/env python3
"""Tests for scripts/nps5lib/unitycode (Unity PS5 shader extraction, XXH3, the KYCODE1 code store, the build-time step) and its
cache wiring (`cache ... code=unity`). Synthetic data only: toy UnityFS bundles, toy serialized files, toy shader ELF images; no game bytes."""
import os, shutil, struct, sys, tempfile, unittest, warnings
warnings.simplefilter("ignore", ResourceWarning)
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
LIB = os.path.join(REPO, "scripts", "nps5lib")
sys.path.insert(0, LIB)
from unitycode import codestore, ensure, lz4raw, serialized, sources, unityfs, ushader, walk, xxh3  # noqa: E402
import unitybuild  # noqa: E402


def lz4_literals(data):
    """A valid raw LZ4 block that stores `data` as literals only."""
    n = len(data)
    if n < 15:
        return bytes([n << 4]) + data
    out, rest = bytearray([0xF0]), n - 15
    while rest >= 255:
        out.append(255)
        rest -= 255
    out.append(rest)
    return bytes(out) + data


def make_bundle(nodes, block=64, compress=True, at_end=False):
    """nodes: [(name, flags, bytes)] -> UnityFS v8 image with LZ4-literal blocks."""
    stream = b''.join(n[2] for n in nodes)
    blocks, data = [], b''
    for i in range(0, len(stream), block):
        u = stream[i:i + block]
        c = lz4_literals(u) if compress else u
        blocks.append((len(u), len(c), 2 if compress else 0))
        data += c
    info = b'\x00' * 16 + struct.pack('>i', len(blocks))
    for us, cs, fl in blocks:
        info += struct.pack('>IIH', us, cs, fl)
    info += struct.pack('>i', len(nodes))
    off = 0
    for name, fl, b in nodes:
        info += struct.pack('>qqI', off, len(b), fl) + name.encode() + b'\x00'
        off += len(b)
    cinfo = lz4_literals(info)
    flags = 2 | 0x40 | 0x200 | (0x80 if at_end else 0)
    head = unityfs.MAGIC + struct.pack('>I', 8) + b'5.x.x\x002021.3.0f1\x00'
    body_len = len(head) + 20
    pad = (-body_len) % 16
    if at_end:
        total = body_len + pad + len(data) + len(cinfo)
        head += struct.pack('>qIII', total, len(cinfo), len(info), flags) + b'\x00' * pad
        return head + data + cinfo
    pre = body_len + pad + len(cinfo)
    pad2 = (-pre) % 16
    total = pre + pad2 + len(data)
    head += struct.pack('>qIII', total, len(cinfo), len(info), flags) + b'\x00' * pad
    return head + cinfo + b'\x00' * pad2 + data


def rd_of(b):
    return lambda off, n: b[off:off + n]


def tree_blob(nodes):
    """nodes: [(level, type, name, size, meta)] -> type tree blob (format 22 rows)."""
    strings, offs = b'', {}

    def s(x):
        for o, v in serialized.COMMON.items():
            if v == x:
                return o | 0x80000000
        nonlocal strings
        if x not in offs:
            offs[x] = len(strings)
            strings += x.encode() + b'\x00'
        return offs[x]
    rows = b''
    for i, (lvl, typ, name, size, meta) in enumerate(nodes):
        rows += struct.pack('<HBBIIiiiQ', 1, lvl, 0, s(typ), s(name), size, i, meta, 0)
    return struct.pack('<ii', len(nodes), len(strings)) + rows + strings


TOY_TREE = [
    (0, 'Toy', 'Base', -1, 0),
    (1, 'string', 'm_Name', -1, 0x8000), (2, 'Array', 'Array', -1, 0x4001), (3, 'int', 'size', 4, 1), (3, 'char', 'data', 1, 1),
    (1, 'vector', 'nums', -1, 0), (2, 'Array', 'Array', -1, 0), (3, 'int', 'size', 4, 0), (3, 'unsigned int', 'data', 4, 0),
    (1, 'vector', 'blob', -1, 0), (2, 'Array', 'Array', -1, 0x4000), (3, 'int', 'size', 4, 0), (3, 'UInt8', 'data', 1, 0),
    (1, 'vector', 'pairs', -1, 0), (2, 'Array', 'Array', -1, 0), (3, 'int', 'size', 4, 0),
    (3, 'pair', 'data', -1, 0), (4, 'UInt8', 'first', 1, 0x4000), (4, 'SInt64', 'second', 8, 0),
    (1, 'bool', 'flag', 1, 0x4000),
]


def toy_object():
    b = struct.pack('<i', 3) + b'abc\x00'
    b += struct.pack('<i3I', 3, 7, 8, 9)
    b += struct.pack('<i', 5) + b'\x01\x02\x03\x04\x05' + b'\x00' * 3
    b += struct.pack('<i', 2) + b'\x09\x00\x00\x00' + struct.pack('<q', -2) + b'\x0a\x00\x00\x00' + struct.pack('<q', 5)
    b += b'\x01\x00\x00\x00'
    return b


def make_serialized(objects, class_id=48, tree=TOY_TREE, with_tree=True):
    meta = b'2021.3.0f1\x00' + struct.pack('<iB', 44, 1 if with_tree else 0)
    meta += struct.pack('<i', 1) + struct.pack('<iBh', class_id, 0, -1) + b'\x11' * 16
    if with_tree:
        meta += tree_blob(tree) + struct.pack('<i', 0)
    meta += struct.pack('<i', len(objects))
    off = 0
    for i, o in enumerate(objects):
        meta += b'\x00' * ((-len(meta)) % 4)
        meta += struct.pack('<qqIi', i + 1, off, len(o), 0)
        off += (len(o) + 7) & ~7
    meta += struct.pack('<iii', 0, 0, 0) + b'\x00'
    data_off = (48 + len(meta) + 15) & ~15
    body = b''.join(o + b'\x00' * ((-len(o)) % 8) for o in objects)
    head = struct.pack('>IIII', 0, 0, 22, 0) + b'\x00' * 4 + struct.pack('>Iqqq', len(meta), data_off + len(body), data_off, 0)
    return head + meta + b'\x00' * (data_off - 48 - len(meta)) + body


def make_elf(code, header, extra=b'meta'):
    names = b'\x00.shader_text\x00.shader_header\x00.metadata\x00.shstrtab\x00'
    secs = [(0, 0, b''), (1, 1, code), (14, 1, header), (29, 1, extra), (39, 3, names)]
    body, offs = b'', []
    for _n, _t, b in secs:
        offs.append(64 + len(body))
        body += b
    shoff = 64 + len(body)
    eh = ushader.ELF_MAGIC + b'\x02\x01\x01' + b'\x00' * 9
    eh += struct.pack('<HHIQQQIHHHHHH', 2, ushader.EM_AMDGPU, 1, 0, 0, shoff, 0, 64, 0, 0, 64, len(secs), 4)
    sh = b''
    for (n, t, b), o in zip(secs, offs):
        sh += struct.pack('<IIQQQQIIQQ', n, t, 0, 0, o, len(b), 0, 0, 1, 0)
    return eh + body + sh


def agc_header(code_len, size=0x60):
    h = bytearray(size)
    h[0:4] = ushader.AGC_MAGIC
    struct.pack_into('<I', h, 4, 0x18)
    struct.pack_into('<II', h, 0x40, size, code_len)
    return bytes(h)


def program_entry(typ, chunk_list):
    code = b''.join(struct.pack('<III', 23, k, len(p)) + p for k, p in chunk_list)
    return struct.pack('<II', 202012090, typ) + b'\x00' * 16 + struct.pack('<I', 0) + struct.pack('<I', len(code)) + code


def shader_value(entries, split=False):
    """A Shader value dict whose blob holds `entries` (12-byte table rows)."""
    if split:
        seg1 = b''.join(entries)
        table, o = struct.pack('<I', len(entries)), 0
        for e in entries:
            table += struct.pack('<III', o, len(e), 1)
            o += len(e)
        segs = [table, seg1]
    else:
        base = 4 + 12 * len(entries)
        table, o = struct.pack('<I', len(entries)), base
        for e in entries:
            table += struct.pack('<III', o, len(e), 0)
            o += len(e)
        segs = [table + b''.join(entries)]
    comp = [lz4_literals(s) for s in segs]
    offs, o = [], 0
    for c in comp:
        offs.append(o)
        o += len(c)
    return {'platforms': [23], 'offsets': [offs], 'compressedLengths': [[len(c) for c in comp]],
            'decompressedLengths': [[len(s) for s in segs]], 'compressedBlob': b''.join(comp)}




def _vec(name, depth):
    """Type-tree rows of a `vector<...>` field: depth 1 = vector<u32>, 2 = vector<vector<u32>>."""
    rows = [(1, 'vector', name, -1, 0), (2, 'Array', 'Array', -1, 0), (3, 'int', 'size', 4, 0)]
    if depth == 1:
        return rows + [(3, 'unsigned int', 'data', 4, 0)]
    return rows + [(3, 'vector', 'data', -1, 0), (4, 'Array', 'Array', -1, 0), (5, 'int', 'size', 4, 0), (5, 'unsigned int', 'data', 4, 0)]


SHADER_TREE = ([(0, 'Shader', 'Base', -1, 0)] + _vec('platforms', 1) + _vec('offsets', 2) + _vec('compressedLengths', 2) + _vec('decompressedLengths', 2)
               + [(1, 'vector', 'compressedBlob', -1, 0), (2, 'Array', 'Array', -1, 0), (3, 'int', 'size', 4, 0), (3, 'UInt8', 'data', 1, 0)])


def shader_object(entries):
    """Serialized bytes of a Shader (class 48) whose blob holds `entries` (see shader_value)."""
    v = shader_value(entries)
    u32s = lambda xs: struct.pack('<i', len(xs)) + struct.pack('<%dI' % len(xs), *xs)
    nested = lambda ll: struct.pack('<i', len(ll)) + b''.join(u32s(x) for x in ll)
    return (u32s(v['platforms']) + nested(v['offsets']) + nested(v['compressedLengths']) + nested(v['decompressedLengths'])
            + struct.pack('<i', len(v['compressedBlob'])) + v['compressedBlob'])


def code_of(tag, n=8):
    """Distinct fake shader code: n words, a footer, so len differs per tag."""
    return struct.pack('<I', tag) * n + b'barefoot' + b'\x00' * 40


def elf_of(code):
    return make_elf(code, agc_header(len(code)))


def game_files(root, specs=(1, 2), dup=True):
    """A toy game folder: one bundle holding a serialized file with Shader objects, an executable with an embedded image, a data stream.
    Returns the set of codes a walk must find."""
    vs, ps3, ps4 = code_of(0xA1), code_of(0xA2, 12), code_of(0xA3, 12)
    exe_code = code_of(0xE1, 4)
    objs = [shader_object([program_entry(26, [(0, elf_of(vs))]), program_entry(27, [(3, elf_of(ps3)), (4, elf_of(ps4))])])]
    if dup:
        objs.append(objs[0])
    sfile = make_serialized(objs, tree=SHADER_TREE)
    os.makedirs(os.path.join(root, 'Media'), exist_ok=True)
    with open(os.path.join(root, 'Media', 'a.bundle'), 'wb') as f:
        f.write(make_bundle([('CAB-1', 4, sfile), ('CAB-1.resS', 0, bytes(500))]))
    with open(os.path.join(root, 'eboot.bin'), 'wb') as f:
        f.write(b'\x90' * 33 + elf_of(exe_code) + b'\xcc' * 9)
    with open(os.path.join(root, 'Media', 'stream.resS'), 'wb') as f:
        f.write(b'\x00' * 100)
    return {'vs': vs, 'ps3': ps3, 'ps4': ps4, 'exe': exe_code}


# XXH3 reference values (library output for data[i] = ((i * 131 + 7) ^ (i >> 3)) & 255): (length, xxh3_64, xxh3_128 low, xxh3_128 high)
XXH_REF = (
    (0, 0x2d06800538d394c2, 0x6001c324468d497f, 0x99aa06d3014798d8), (1, 0x4c5cca45d0f4811f, 0x4c5cca45d0f4811f, 0x495b62073ef70ca4),
    (3, 0x6e3e2670e61106ac, 0x6e3e2670e61106ac, 0x390cdc5b4a895dd7), (4, 0x5c4c63133443d03f, 0x3d668af6f2a44d77, 0xaa6e2f274640a3f4),
    (8, 0xf9fd4dd0b04d78f5, 0x61ddbe7f31a6100d, 0x6a86a3bda6af4e3d), (9, 0xd366b661d7117290, 0x8514906474fd80de, 0x588b2b20b393e213),
    (16, 0x56b3a067e7b10ce6, 0x173139e45628ea5a, 0xeee80693cdc0eec0), (17, 0x588b39e11135884f, 0x7c7912d4eceb794b, 0x71191903bf4778f7),
    (33, 0xf6ac09fadbb82efe, 0xd99b33623885598d, 0xcc578bd330af2ccf), (97, 0x5302eddaea69b273, 0x1a1025544573e6c0, 0xd1b1acd2d456d91b),
    (129, 0x2e6e2ec2125d828d, 0x04d3811d69c5fca9, 0x52f927989bece438), (240, 0x96220c5de8b65169, 0x4c7f81f6c777d0d5, 0x9d5f4fa691ab7315),
    (241, 0x74c78117e21dc518, 0x74c78117e21dc518, 0xd40099fd9de7ff6a), (1024, 0x593b79c5f7e7abcb, 0x593b79c5f7e7abcb, 0xb39b738005d8b938),
    (1025, 0x1b40bb3e101aead4, 0x1b40bb3e101aead4, 0xda2d3aa4fa7a3c4b), (3000, 0x06764ed73b4cbb93, 0x06764ed73b4cbb93, 0xcc148dd91c1de095),
)


class Xxh3(unittest.TestCase):
    def test_matches_the_library_at_every_size_class(self):
        data = bytes(((i * 131 + 7) ^ (i >> 3)) & 255 for i in range(3000))
        for n, h64, lo, hi in XXH_REF:
            self.assertEqual(xxh3.xxh3_64(data[:n]), h64, n)
            self.assertEqual(xxh3.xxh3_128(data[:n]), (lo, hi), n)


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_format_and_roundtrip(self):
        p = os.path.join(self.tmp, 's.codestore')
        c1, c2 = code_of(1), code_of(2, 20)
        n, size = codestore.write_store(p, 'PPSA00002', '01.000.000', [c1, c2, c1, b''])
        self.assertEqual(n, 2)
        d = open(p, 'rb').read()
        self.assertEqual(len(d), size)
        self.assertEqual((d[:8], struct.unpack_from('<II', d, 8), d[16:32].rstrip(b'\0'), d[32:48].rstrip(b'\0'), d[48:64]),
                         (b'KYCODE1\x00', (1, 64), b'PPSA00002', b'01.000.000', b'\0' * 16))
        magic, nbytes, lo, hi, pre = struct.unpack_from('<IIQQQ', d, 64)
        self.assertEqual((magic, nbytes, (lo, hi), pre), (0x45444F43, len(c1), xxh3.xxh3_128(c1), xxh3.xxh3_64(c1[:64])))
        body = 32 + ((len(c1) + 7) & ~7)
        self.assertEqual(struct.unpack_from('<Q', d, 64 + body)[0], xxh3.xxh3_64(d[64:64 + body]))
        self.assertEqual(codestore.read_codes(p), {xxh3.xxh3_128(c1): c1, xxh3.xxh3_128(c2): c2})

    def test_damaged_tail_keeps_the_intact_prefix(self):
        p = os.path.join(self.tmp, 's')
        codestore.write_store(p, 't', 'v', [code_of(1), code_of(2)])
        d = bytearray(open(p, 'rb').read()); d[-3] ^= 0xFF
        open(p, 'wb').write(bytes(d))
        self.assertEqual(len(codestore.read_codes(p)), 1)

    def test_cap_leaves_room_for_the_mark(self):
        p = os.path.join(self.tmp, 's')
        old = codestore.CAP_BYTES, codestore.MARK_RESERVE
        codestore.CAP_BYTES, codestore.MARK_RESERVE = 5000, 1000
        try:
            n, size = codestore.write_store(p, 't', 'v', [bytes([i]) * 1500 for i in range(1, 6)])
            self.assertEqual(n, 2)
            self.assertLessEqual(size + codestore.MARK_RESERVE, codestore.CAP_BYTES)
        finally:
            codestore.CAP_BYTES, codestore.MARK_RESERVE = old


class Walk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.codes = game_files(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_walk_finds_bundle_and_executable_programs(self):
        st = walk.Stats()
        got = list(walk.walk_programs(sources.DirSource(self.tmp), st))
        kinds = sorted((k, code) for _o, _t, k, _h, code in got)
        self.assertEqual(sorted(c for _k, c in kinds), sorted(self.codes.values()))
        self.assertEqual((st['objects_class48'], st['exe_images']), (1, 1))      # the duplicate object is read once

    def test_build_skips_the_second_pixel_form_unless_asked(self):
        p = os.path.join(self.tmp, 'out.codestore')
        r = codestore.build(sources.DirSource(self.tmp), p, 'PPSA00002', '01.000.000')
        self.assertEqual(r['codes'], 3)
        stored = set(codestore.read_codes(p).values())
        self.assertEqual(stored, {self.codes['vs'], self.codes['ps3'], self.codes['exe']})
        r = codestore.build(sources.DirSource(self.tmp), p, 'PPSA00002', '01.000.000', skip_second_form=False)
        self.assertEqual(r['codes'], 4)

    def test_tree_less_file_borrows_the_bundles_tree(self):
        os.makedirs(os.path.join(self.tmp, 'x'))
        bare = make_serialized([shader_object([program_entry(26, [(0, elf_of(code_of(0xB7)))])])], tree=SHADER_TREE, with_tree=False)
        open(os.path.join(self.tmp, 'x', 'resources.assets'), 'wb').write(bare)
        r = codestore.build(sources.DirSource(self.tmp), os.path.join(self.tmp, 'o'), 't', 'v')
        self.assertEqual((r['codes'], r['borrowed_tree_objects']), (4, 1))

    def test_container_modules_are_selectable_and_extensible(self):
        src = sources.DirSource(self.tmp)
        only_raw = list(walk.walk_programs(src, walk.Stats(), modules=('raw-elf',)))
        self.assertEqual([c for *_x, c in only_raw], [self.codes['exe']])
        only_unity = list(walk.walk_programs(src, walk.Stats(), modules=('unity',)))
        self.assertEqual(len(only_unity), 3)
        # the default raw scan also finds images in data files of a given suffix (an engine whose shaders sit raw in its containers)
        open(os.path.join(self.tmp, 'Media', 'pack.sdf'), 'wb').write(b'\x00' * 20 + elf_of(code_of(0xC9)) + b'\x00' * 7)
        got = list(walk.raw_elf_module(src, walk.Stats(), suffixes=('.sdf',)))
        self.assertEqual([c for *_x, c in got], [code_of(0xC9)])
        walk.MODULES['toy'] = lambda s, st: iter([('toy', 0, 3, b'', b'toycode')])
        try:
            self.assertEqual(list(walk.walk_programs(src, walk.Stats(), modules=('toy',)))[0][4], b'toycode')
        finally:
            del walk.MODULES['toy']

    def test_garbage_files_are_counted_not_fatal(self):
        open(os.path.join(self.tmp, 'Media', 'bad.bundle'), 'wb').write(b'UnityFS\x00' + b'\x01' * 40)
        st = walk.Stats()
        list(walk.walk_programs(sources.DirSource(self.tmp), st))
        self.assertEqual(st['bad_containers'], 1)


class Damaged(unittest.TestCase):
    def test_truncated_lz4_is_a_value_error(self):
        for bad in (b'\xf0', b'\x10a\x01', b'\x1f' + b'a'):
            with self.assertRaises(ValueError):
                lz4raw.decode_py(bad, 50)

    def test_corrupt_directory_block_is_counted_not_fatal(self):
        b = bytearray(make_bundle([('CAB-x', 4, b'x' * 40)]))
        hdr_end = len(unityfs.MAGIC) + 4 + len(b'5.x.x\x00') + len(b'2021.3.0f1\x00') + 20
        o = (hdr_end + 15) & ~15
        b[o:o + 4] = b'\xf0\xff\xff\xff'                 # directory block: literal run beyond its end
        tmp = tempfile.mkdtemp()
        try:
            open(os.path.join(tmp, 'a.bundle'), 'wb').write(bytes(b))
            st = walk.Stats()
            list(walk.walk_programs(sources.DirSource(tmp), st))
            self.assertEqual(st['bad_containers'], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_string_and_data_lengths_are_bounded(self):
        for t in ('string', 'TypelessData'):
            node = serialized.Node(0, t, 'x', -1, 0)
            for n in (-8, 1000):
                with self.assertRaises(serialized.SerializedError):
                    serialized.read_value(node, struct.pack('<i', n) + b'abcd', 0)
        node = serialized.Node(0, 'string', 'x', -1, 0)
        self.assertEqual(serialized.read_value(node, struct.pack('<i', 2) + b'ab\0\0', 0), ('ab', 8))


class Ensure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.game = os.path.join(self.tmp, 'game'); game_files(self.game)
        self.logs = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def src(self):
        return sources.DirSource(self.game)

    def test_idempotent_and_header_bound(self):
        p = os.path.join(self.tmp, 'm.codestore')
        self.assertEqual(ensure.ensure(p, 'PPSA00002', '01.000.000', self.src, log=self.logs.append), 'built')
        self.assertEqual(ensure.ensure(p, 'PPSA00002', '01.000.000', self.src, log=self.logs.append), 'kept')
        self.assertEqual(ensure.ensure(p, 'PPSA00002', '01.000.001', self.src, log=self.logs.append), 'built')     # another build: made again
        self.assertEqual(ensure.ensure(p, 'PPSA00002', '01.000.001', self.src, force=True, log=self.logs.append), 'built')
        self.assertEqual(len([l for l in self.logs if 'written' in l]), 3)

    def test_copy_follows_the_master(self):
        m, d = os.path.join(self.tmp, 'm'), os.path.join(self.tmp, 'dir', 'd')
        self.assertEqual(ensure.ensure_copy(m, d, 't', 'v', self.src, log=self.logs.append), 'built')
        self.assertEqual(open(m, 'rb').read(), open(d, 'rb').read())
        os.remove(d)                                                  # a prepare wipes the dir: the master is kept, no second walk
        self.assertEqual(ensure.ensure_copy(m, d, 't', 'v', lambda: 1 / 0, log=self.logs.append), 'kept')
        self.assertEqual(open(m, 'rb').read(), open(d, 'rb').read())

    def test_a_game_without_shaders_is_an_error_and_leaves_no_store(self):
        empty = os.path.join(self.tmp, 'empty'); os.makedirs(empty)
        p = os.path.join(self.tmp, 'm')
        with self.assertRaises(ValueError):
            ensure.ensure(p, 't', 'v', lambda: sources.DirSource(empty), log=self.logs.append)
        self.assertFalse(os.path.exists(p))


class BuildStep(unittest.TestCase):
    ROWS = "engine\tUnity (PS5 player, IL2CPP)\ncache\tkind=kyplst\tdir=player\tcode=unity\tapp_ver=01.000.000\n"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.app0 = os.path.join(self.tmp, 'app0'); game_files(self.app0)
        os.makedirs(os.path.join(self.app0, 'sce_sys'))
        open(os.path.join(self.app0, 'sce_sys', 'param.json'), 'w').write('{"titleId": "PPSA00002", "contentVersion": "01.000.000"}')
        self.env = dict(NPS5_GAMES_DIR=os.path.join(self.tmp, 'games'), NPS5_GAMES_FIRST='1', NPS5_SCRATCH=os.path.join(self.tmp, 'scratch'), PATH=os.environ['PATH'])
        self.logs = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def profile(self, rows, tid='PPSA00002'):
        d = os.path.join(self.tmp, 'games', tid); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, 'game.tsv'), 'w').write(rows)

    def step(self, **env):
        return unitybuild.step(self.app0, None, None, None, dict(self.env, **env), log=self.logs.append)

    def test_unity_title_gets_its_store_once(self):
        self.profile(self.ROWS)
        self.assertEqual(self.step(), 'built')
        store = os.path.join(self.tmp, 'scratch', 'cache', 'PPSA00002', 'PPSA00002.codestore')
        self.assertEqual(len(codestore.read_codes(store)), 3)
        self.assertEqual(self.step(), 'kept')
        self.assertTrue(any('current' in l for l in self.logs))

    def test_app_ver_falls_back_to_the_content_version(self):
        self.profile("engine\tUnity (PS5 player)\ncache\tkind=kyplst\tdir=player\tcode=unity\n")
        self.assertEqual(self.step(), 'built')
        store = os.path.join(self.tmp, 'scratch', 'cache', 'PPSA00002', 'PPSA00002.codestore')
        self.assertTrue(ensure.store_current(store, 'PPSA00002', '01.000.000'))

    def test_off_switch_in_profile_and_environment(self):
        self.profile(self.ROWS + "env\tNPS5_UNITY_CODESTORE=0\t-\tbring-up\n")
        self.assertEqual(self.step(), 'off')
        self.profile(self.ROWS)
        self.assertEqual(self.step(NPS5_UNITY_CODESTORE='0'), 'off')
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'scratch')))

    def test_unity_title_without_the_code_unity_row_is_untouched(self):
        self.profile("engine\tUnity (PS5 player)\ncache\tkind=kyplst\tdir=player\tcode=ue5\tapp_ver=01.000.000\n")
        self.assertIsNone(self.step())
        self.profile("engine\tUnity (PS5 player)\n")
        self.assertIsNone(self.step())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'scratch')))

    def test_other_engines_and_unknown_titles_are_untouched(self):
        self.profile("engine\tUnreal Engine 5.5 line\n")
        self.assertIsNone(self.step())
        shutil.rmtree(os.path.join(self.tmp, 'games'))
        self.assertIsNone(self.step())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'scratch')))

    def test_unreadable_game_never_raises(self):
        self.profile(self.ROWS)
        shutil.rmtree(os.path.join(self.app0, 'Media')); os.remove(os.path.join(self.app0, 'eboot.bin'))
        self.assertIsNone(self.step())
        self.assertTrue(any('not written' in l for l in self.logs))


class Schema(unittest.TestCase):
    def test_cache_row_code_unity(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('nps5_game', os.path.join(REPO, 'games', 'game.py'))
        g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
        self.assertIsNone(g.v_cache(['kind=kyplst', 'dir=player', 'code=unity', 'app_ver=01.200.000'], None))
        self.assertIn('code must be', g.v_cache(['kind=kyplst', 'dir=player', 'code=unreal', 'app_ver=01.2'], None))
        self.assertIn('dir=player', g.v_cache(['kind=kyplst', 'code=unity', 'app_ver=01.2'], None))


if __name__ == '__main__':
    unittest.main()
