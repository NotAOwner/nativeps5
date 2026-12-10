"""Unity Shader object -> per-platform compiled programs (engine level, no title knowledge).

Layout as found in a 2021.3 PS5 player (validated on every Shader object of one title):

  Shader.platforms[p]                         compiler platform id (23 = PS5)
  Shader.offsets/compressedLengths/decompressedLengths[p][s]   LZ4 segments of compressedBlob
  segment 0 = u32 n, n x (u32 offset, u32 length, u32 segment)  entry table (12-byte rows)
  entry     = u32 blob version, u32 gpu program type, 3 x u32 stats, u32 temp registers,
              u32 keyword count (+ aligned strings, 0 in this engine line), u32 code length, code
              (parameter-only entries carry type 2 and no code: skipped by `programs`)
  code      = chunks of (u32 platform, u32 kind, u32 size, payload[size]); payload = ELF64
              (e_machine 224) with sections: code (ISA + 48-byte footer), Agc `Shader` header
              (magic "1234"), reflection, strings.

Older engine lines (8-byte table rows, one segment) are handled by `entry_table`.
"""
import struct

from . import lz4raw

PLATFORM_PS5 = 23
PT_NAMES = {26: 'vs', 27: 'ps', 28: 'hs', 29: 'ds', 30: 'gs', 31: 'rt', 32: 'nggc'}
AGC_MAGIC = b'1234'
ELF_MAGIC = b'\x7fELF'
EM_AMDGPU = 224


class ShaderError(Exception):
    pass


def segments(shader, platform=PLATFORM_PS5):
    """Decompressed blob segments of one platform ([] when the platform is absent)."""
    plats = list(shader['platforms'])
    if platform not in plats:
        return []
    p = plats.index(platform)
    blob = shader['compressedBlob']
    offs, cl, dl = shader['offsets'][p], shader['compressedLengths'][p], shader['decompressedLengths'][p]
    return [lz4raw.decode(blob[o:o + c], d) for o, c, d in zip(offs, cl, dl)]


def entry_table(segs):
    """[(segment, offset, length)] for every blob entry."""
    if not segs:
        return []
    d = segs[0]
    n = struct.unpack_from('<I', d, 0)[0]
    if len(segs) > 1 or (n and 4 + 12 * n <= len(d) and _rows_ok(d, n, 12, segs)):
        rows = [struct.unpack_from('<III', d, 4 + 12 * i) for i in range(n)]
        return [(s, o, l) for o, l, s in rows]
    return [(0,) + struct.unpack_from('<II', d, 4 + 8 * i) for i in range(n)]


def _rows_ok(d, n, w, segs):
    for i in range(n):
        o, l, s = struct.unpack_from('<III', d, 4 + w * i)
        if s >= len(segs) or o + l > len(segs[s]):
            return False
    return True


def parse_entry(e):
    """-> dict(version, type, keywords, code) ; code is b'' for parameter-only entries."""
    if len(e) < 28:
        raise ShaderError('entry too short')
    ver, typ = struct.unpack_from('<II', e, 0)
    o = 8 + 12
    if ver >= 201608170:
        o += 4
    nk = struct.unpack_from('<I', e, o)[0]
    o += 4
    out = {'version': ver, 'type': typ, 'keywords': [], 'code': b''}
    if typ not in PT_NAMES:
        return out                                   # parameter blob: its own layout, no program
    for _ in range(nk):
        n = struct.unpack_from('<I', e, o)[0]
        out['keywords'].append(e[o + 4:o + 4 + n].decode('utf-8', 'replace'))
        o = (o + 4 + n + 3) & ~3
    if 201806140 <= ver < 202012090:
        nl = struct.unpack_from('<I', e, o)[0]
        o += 4
        for _ in range(nl):
            n = struct.unpack_from('<I', e, o)[0]
            o = (o + 4 + n + 3) & ~3
    n = struct.unpack_from('<I', e, o)[0]
    if o + 4 + n > len(e):
        raise ShaderError('code beyond entry')
    out['code'] = e[o + 4:o + 4 + n]
    return out


def chunks(code):
    """[(platform, kind, payload, header_size)] of one program's code.
    Platform 23: payload is an ELF image (header_size 0). Platform 24: the chunk run is preceded
    by a 16-byte prefix (u32 header size, u32 hash, 2 x u32) and the payload is ISA + footer
    followed by the Agc header (header_size bytes)."""
    out, o, hs = [], 0, 0
    while o + 12 <= len(code):
        plat, kind, size = struct.unpack_from('<III', code, o)
        if plat not in (23, 24):
            if o + 28 > len(code) or struct.unpack_from('<I', code, o + 16)[0] not in (23, 24):
                raise ShaderError('unknown chunk platform %d' % plat)
            hs = plat
            o += 16
            continue
        if o + 12 + size > len(code):
            raise ShaderError('chunk beyond code')
        out.append((plat, kind, code[o + 12:o + 12 + size], hs if plat == 24 else 0))
        o += 12 + size
    if o != len(code):
        raise ShaderError('trailing bytes after chunks')
    return out


def split_program(payload, header_size=0):
    """-> (Agc header bytes, code bytes) for either payload form."""
    if payload[:4] == ELF_MAGIC:
        h, c, _ = split_agc(payload)
        return h, c
    if header_size and len(payload) > header_size:
        h = payload[len(payload) - header_size:]
        if h[:4] == AGC_MAGIC:
            return h, payload[:len(payload) - header_size]
    raise ShaderError('unknown program payload')


def elf_sections(elf):
    """[(name, type, bytes)] of an ELF64 little-endian image."""
    if elf[:4] != ELF_MAGIC or elf[4] != 2 or elf[5] != 1:
        raise ShaderError('not ELF64 LE')
    machine = struct.unpack_from('<H', elf, 18)[0]
    shoff = struct.unpack_from('<Q', elf, 40)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', elf, 58)
    raw = []
    for k in range(shnum):
        nm, st, _fl, _ad, off, sz = struct.unpack_from('<IIQQQQ', elf, shoff + shentsize * k)
        if st != 8 and off + sz > len(elf):
            raise ShaderError('section beyond image')
        raw.append((nm, st, elf[off:off + sz] if st != 8 else b''))
    names = raw[shstrndx][2] if shstrndx < len(raw) else b''

    def nm(o):
        e = names.find(b'\x00', o)
        return names[o:e].decode('ascii', 'replace') if e >= 0 else ''
    return machine, [(nm(n), t, b) for n, t, b in raw]


def split_agc(elf):
    """-> (header bytes, code bytes, section names). The header section starts with "1234";
    the code section is the one whose size equals the header's shader_size."""
    machine, secs = elf_sections(elf)
    if machine != EM_AMDGPU:
        raise ShaderError('unexpected machine %d' % machine)
    hdr = None
    for name, t, b in secs:
        if b[:4] == AGC_MAGIC and len(b) >= 0x60:
            hdr = b
            break
    if hdr is None:
        raise ShaderError('no Agc header section')
    hsize, ssize = struct.unpack_from('<II', hdr, 0x40)
    code = None
    for name, t, b in secs:
        if b is not hdr and t == 1 and len(b) == ssize:
            code = b
            break
    if code is None:
        raise ShaderError('no code section of the declared size')
    return hdr, code, [s[0] for s in secs]


def programs(shader, platforms=(23, 24)):
    """Yield (platform, type, kind, payload, header_size) for every non-empty program chunk."""
    for platform in platforms:
        segs = segments(shader, platform)
        for s, o, l in entry_table(segs):
            e = parse_entry(segs[s][o:o + l])
            if not e['code']:
                continue
            for plat, kind, payload, hs in chunks(e['code']):
                if payload:
                    yield plat, e['type'], kind, payload, hs


def variant_census(shader):
    """Counts from the parsed form: passes, sub-programs per stage, distinct keyword sets."""
    out = {'passes': 0, 'sub': {}, 'kwsets': set(), 'blob_idx': set(), 'keywords': 0}
    pf = shader.get('m_ParsedForm') or {}
    out['keywords'] = len(pf.get('m_KeywordNames') or [])
    for ss in pf.get('m_SubShaders') or []:
        for p in ss.get('m_Passes') or []:
            out['passes'] += 1
            for st in ('progVertex', 'progFragment', 'progGeometry', 'progHull', 'progDomain', 'progRayTracing'):
                prog = p.get(st) or {}
                subs = list(prog.get('m_SubPrograms') or [])
                for tier in prog.get('m_PlayerSubPrograms') or []:
                    subs.extend(tier)
                for sp in subs:
                    out['sub'][st] = out['sub'].get(st, 0) + 1
                    out['blob_idx'].add(sp.get('m_BlobIndex'))
                    out['kwsets'].add(tuple(sp.get('m_KeywordIndices') or ()))
    return out
