"""Writer of the per-player code store (KYCODE1, Kyty pipelineCodeStore.h) from a program walk.

File: 64-byte header (magic "KYCODE1\0", u32 version 1, u32 header bytes 64, char title[16],
char app_ver[16], u64 decoder fingerprint, u64 reserved), then records
  { u32 'CODE', u32 code_bytes, u64 hash_low, u64 hash_high, u64 prefix_hash, code, zero pad to 8,
    u64 XXH3-64 of everything from the record magic to the padding }
with hash = XXH3-128 of the code and prefix_hash = XXH3-64 of its first 64 bytes. The file never
grows past 64 MB (the reader's cap), less a reserve for the search mark."""
import os
import struct

from . import xxh3
from .walk import Stats, walk_programs

MAGIC = b'KYCODE1\x00'
HEADER_BYTES = 64
RECORD_MAGIC = 0x45444F43
CAP_BYTES = 64 << 20
MARK_RESERVE = 64 << 10
MAX_CODE = 16 << 20
SECOND_PIXEL_FORM = 4        # kind 4: the unused second colour-export form (same pixel shader)


def stamp(text):
    return text.encode('utf-8')[:16].ljust(16, b'\x00')


def header(title, app_ver, fp=0):
    return MAGIC + struct.pack('<II', 1, HEADER_BYTES) + stamp(title) + stamp(app_ver) + struct.pack('<QQ', fp, 0)


def record(code):
    lo, hi = xxh3.xxh3_128(code)
    body = struct.pack('<IIQQQ', RECORD_MAGIC, len(code), lo, hi, xxh3.xxh3_64(code[:64])) + code
    body += b'\x00' * ((-len(body)) % 8)
    return body + struct.pack('<Q', xxh3.xxh3_64(body))


def write_store(path, title, app_ver, codes, fp=0):
    """Write `codes` (iterable of bytes, duplicates ignored) to `path` atomically. -> (count, bytes)."""
    seen, out, size = set(), [header(title, app_ver, fp)], HEADER_BYTES
    for code in codes:
        if not code or len(code) > MAX_CODE:
            continue
        key = xxh3.xxh3_128(code)
        if key in seen:
            continue
        rec = record(code)
        if size + len(rec) + MARK_RESERVE > CAP_BYTES:
            break
        seen.add(key)
        out.append(rec)
        size += len(rec)
    tmp = path + '.tmp'
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(tmp, 'wb') as f:
        f.write(b''.join(out))
    os.replace(tmp, path)
    return len(seen), size


def build(src, path, title, app_ver, skip_second_form=True):
    """Walk `src` and write the store. -> dict of counts."""
    stats = Stats()
    codes = []
    for _origin, _typ, kind, _hdr, code in walk_programs(src, stats):
        if skip_second_form and kind == SECOND_PIXEL_FORM:
            continue
        codes.append(code)
    n, size = write_store(path, title, app_ver, codes)
    return dict(stats, programs=len(codes), codes=n, bytes=size)


def read_codes(path):
    """-> {(hash_low, hash_high): code} of an intact store (stops at a damaged record). For tests and tools."""
    with open(path, 'rb') as f:
        d = f.read()
    if d[:8] != MAGIC:
        raise ValueError('not a KYCODE1 store')
    out, at = {}, HEADER_BYTES
    while at + 40 <= len(d):
        magic, n, lo, hi, _p = struct.unpack_from('<IIQQQ', d, at)
        if magic != RECORD_MAGIC:
            break
        body = 32 + ((n + 7) & ~7)
        if at + body + 8 > len(d) or xxh3.xxh3_64(d[at:at + body]) != struct.unpack_from('<Q', d, at + body)[0]:
            break
        out[(lo, hi)] = d[at + 32:at + 32 + n]
        at += body + 8
    return out
