"""UnityFS bundle reader (format 6..8): directory + random access to the uncompressed stream.

Only the storage blocks that a read touches are fetched and decoded, so a bundle's small
serialized file can be read without touching its large resource streams.
`rd(off, n) -> bytes` is any positional reader over the bundle file (plain file, package pipe).
"""
import struct

from . import lz4raw

MAGIC = b'UnityFS\x00'
COMP_NONE, COMP_LZMA, COMP_LZ4, COMP_LZ4HC = 0, 1, 2, 3


class BundleError(ValueError):
    pass


def _cstr(b, o):
    e = b.index(b'\x00', o)
    return b[o:e].decode('utf-8', 'replace'), e + 1


def _decomp(data, usize, kind):
    if kind == COMP_NONE:
        return bytes(data)
    if kind in (COMP_LZ4, COMP_LZ4HC):
        return lz4raw.decode(data, usize)
    if kind == COMP_LZMA:
        import lzma
        props = data[0]
        lc, lp, pb = props % 9, (props // 9) % 5, props // 45
        dict_size = struct.unpack_from('<I', data, 1)[0]
        try:
            d = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{
                'id': lzma.FILTER_LZMA1, 'dict_size': dict_size, 'lc': lc, 'lp': lp, 'pb': pb}])
            return d.decompress(bytes(data[5:]), usize)
        except lzma.LZMAError as e:
            raise BundleError('lzma: %s' % e)
    raise BundleError('unknown compression %d' % kind)


class Bundle:
    def __init__(self, rd, file_size=None):
        self.rd = rd
        h = rd(0, 256)
        if h[:8] != MAGIC:
            raise BundleError('not UnityFS')
        self.format = struct.unpack_from('>I', h, 8)[0]
        self.player_version, o = _cstr(h, 12)
        self.engine_version, o = _cstr(h, o)
        self.size, csize, usize, self.flags = struct.unpack_from('>qIII', h, o)
        o += 20
        if self.format >= 7:
            o = (o + 15) & ~15
        if self.flags & 0x80:                       # directory at the end of the file
            if file_size is None:
                file_size = self.size
            raw = rd(file_size - csize, csize)
            data_start = o
        else:
            raw = rd(o, csize)
            data_start = o + csize
        if self.flags & 0x200:                      # data aligned after the directory
            data_start = (data_start + 15) & ~15
        info = _decomp(raw, usize, self.flags & 0x3f)
        p = 16                                      # hash
        nb = struct.unpack_from('>i', info, p)[0]
        p += 4
        self.blocks = []                            # (uoff, usize, coff, csize, kind)
        uo, co = 0, data_start
        for _ in range(nb):
            us, cs, fl = struct.unpack_from('>IIH', info, p)
            p += 10
            self.blocks.append((uo, us, co, cs, fl & 0x3f))
            uo += us
            co += cs
        self.usize = uo
        nn = struct.unpack_from('>i', info, p)[0]
        p += 4
        self.nodes = []                             # (path, offset, size, flags)
        for _ in range(nn):
            off, size, fl = struct.unpack_from('>qqI', info, p)
            p += 20
            name, p = _cstr(info, p)
            self.nodes.append((name, off, size, fl))
        self._ustarts = [b[0] for b in self.blocks]
        self._cache = {}
        self.bytes_fetched = 0

    def block_kinds(self):
        return sorted(set(b[4] for b in self.blocks))

    def _block(self, i):
        c = self._cache.get(i)
        if c is None:
            uo, us, co, cs, kind = self.blocks[i]
            raw = self.rd(co, cs)
            self.bytes_fetched += cs
            c = _decomp(raw, us, kind)
            if len(self._cache) >= 64:
                self._cache.pop(next(iter(self._cache)))
            self._cache[i] = c
        return c

    def read(self, off, n):
        """n bytes of the uncompressed stream at off (short at the end)."""
        import bisect
        out = bytearray()
        end = min(off + n, self.usize)
        i = bisect.bisect_right(self._ustarts, off) - 1
        while off < end and i < len(self.blocks):
            uo, us = self.blocks[i][0], self.blocks[i][1]
            b = self._block(i)
            a = off - uo
            take = min(us - a, end - off)
            out += b[a:a + take]
            off += take
            i += 1
        return bytes(out)

    def node_reader(self, node):
        base, size = node[1], node[2]

        def rd(off, n):
            n = max(0, min(n, size - off))
            return self.read(base + off, n)
        return rd
