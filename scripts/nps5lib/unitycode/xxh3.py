"""XXH3 (xxHash 0.8) 64-bit and 128-bit hashes, seed 0, default secret, in pure Python.

The pipeline-list tooling keys shader code by XXH3-128 and checksums code-store records with XXH3-64;
this module lets the code store be written without a native helper. Slow (about 1 MB/s on long
inputs), meant for the few MB of shader code of one title. The algorithm is the public xxHash
specification; the constants are the library's published ones.
"""
import struct

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF
P32_1, P32_2, P32_3 = 0x9E3779B1, 0x85EBCA77, 0xC2B2AE3D
P64_1, P64_2, P64_3 = 0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9
P64_4, P64_5 = 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5
MX1, MX2 = 0x165667919E3779F9, 0x9FB21C651E98DF25

SECRET = bytes((
    0xb8, 0xfe, 0x6c, 0x39, 0x23, 0xa4, 0x4b, 0xbe, 0x7c, 0x01, 0x81, 0x2c, 0xf7, 0x21, 0xad, 0x1c,
    0xde, 0xd4, 0x6d, 0xe9, 0x83, 0x90, 0x97, 0xdb, 0x72, 0x40, 0xa4, 0xa4, 0xb7, 0xb3, 0x67, 0x1f,
    0xcb, 0x79, 0xe6, 0x4e, 0xcc, 0xc0, 0xe5, 0x78, 0x82, 0x5a, 0xd0, 0x7d, 0xcc, 0xff, 0x72, 0x21,
    0xb8, 0x08, 0x46, 0x74, 0xf7, 0x43, 0x24, 0x8e, 0xe0, 0x35, 0x90, 0xe6, 0x81, 0x3a, 0x26, 0x4c,
    0x3c, 0x28, 0x52, 0xbb, 0x91, 0xc3, 0x00, 0xcb, 0x88, 0xd0, 0x65, 0x8b, 0x1b, 0x53, 0x2e, 0xa3,
    0x71, 0x64, 0x48, 0x97, 0xa2, 0x0d, 0xf9, 0x4e, 0x38, 0x19, 0xef, 0x46, 0xa9, 0xde, 0xac, 0xd8,
    0xa8, 0xfa, 0x76, 0x3f, 0xe3, 0x9c, 0x34, 0x3f, 0xf9, 0xdc, 0xbb, 0xc7, 0xc7, 0x0b, 0x4f, 0x1d,
    0x8a, 0x51, 0xe0, 0x4b, 0xcd, 0xb4, 0x59, 0x31, 0xc8, 0x9f, 0x7e, 0xc9, 0xd9, 0x78, 0x73, 0x64,
    0xea, 0xc5, 0xac, 0x83, 0x34, 0xd3, 0xeb, 0xc3, 0xc5, 0x81, 0xa0, 0xff, 0xfa, 0x13, 0x63, 0xeb,
    0x17, 0x0d, 0xdd, 0x51, 0xb7, 0xf0, 0xda, 0x49, 0xd3, 0x16, 0x55, 0x26, 0x29, 0xd4, 0x68, 0x9e,
    0x2b, 0x16, 0xbe, 0x58, 0x7d, 0x47, 0xa1, 0xfc, 0x8f, 0xf8, 0xb8, 0xd1, 0x7a, 0xd0, 0x31, 0xce,
    0x45, 0xcb, 0x3a, 0x8f, 0x95, 0x16, 0x04, 0x28, 0xaf, 0xd7, 0xfb, 0xca, 0xbb, 0x4b, 0x40, 0x7e,
))
SECRET_SIZE = len(SECRET)
STRIPE = 64
_INIT_ACC = (P32_3, P64_1, P64_2, P64_3, P64_4, P32_2, P64_5, P32_1)


def _r32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def _r64(b, o):
    return struct.unpack_from('<Q', b, o)[0]


def _swap32(x):
    return int.from_bytes(x.to_bytes(4, 'little'), 'big')


def _swap64(x):
    return int.from_bytes(x.to_bytes(8, 'little'), 'big')


def _rotl32(x, r):
    return ((x << r) | (x >> (32 - r))) & M32


def _rotl64(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def _fold(a, b):
    p = a * b
    return (p & M64) ^ (p >> 64)


def _avalanche64(h):                    # XXH64 avalanche
    h ^= h >> 33
    h = (h * P64_2) & M64
    h ^= h >> 29
    h = (h * P64_3) & M64
    return h ^ (h >> 32)


def _avalanche(h):                      # XXH3 avalanche
    h ^= h >> 37
    h = (h * MX1) & M64
    return h ^ (h >> 32)


def _rrmxmx(h, n):
    h ^= _rotl64(h, 49) ^ _rotl64(h, 24)
    h = (h * MX2) & M64
    h ^= (h >> 35) + n
    h &= M64
    h = (h * MX2) & M64
    return h ^ (h >> 28)


def _mix16(d, o, s, so):
    return _fold(_r64(d, o) ^ _r64(s, so), _r64(d, o + 8) ^ _r64(s, so + 8))


def _accumulate_512(acc, d, o, s, so):
    for i in range(8):
        v = _r64(d, o + 8 * i)
        k = v ^ _r64(s, so + 8 * i)
        acc[i ^ 1] = (acc[i ^ 1] + v) & M64
        acc[i] = (acc[i] + (k & M32) * (k >> 32)) & M64


def _scramble(acc, s, so):
    for i in range(8):
        a = acc[i]
        a ^= a >> 47
        a ^= _r64(s, so + 8 * i)
        acc[i] = (a * P32_1) & M64


def _hash_long(d, n, s):
    acc = list(_INIT_ACC)
    per_block = (len(s) - STRIPE) // 8
    block = STRIPE * per_block
    nblocks = (n - 1) // block
    for b in range(nblocks):
        for k in range(per_block):
            _accumulate_512(acc, d, b * block + k * STRIPE, s, k * 8)
        _scramble(acc, s, len(s) - STRIPE)
    nstripes = ((n - 1) - block * nblocks) // STRIPE
    for k in range(nstripes):
        _accumulate_512(acc, d, nblocks * block + k * STRIPE, s, k * 8)
    _accumulate_512(acc, d, n - STRIPE, s, len(s) - STRIPE - 7)
    return acc


def _merge(acc, s, so, start):
    r = start
    for i in range(4):
        r = (r + _fold(acc[2 * i] ^ _r64(s, so + 16 * i), acc[2 * i + 1] ^ _r64(s, so + 16 * i + 8))) & M64
    return _avalanche(r)


def xxh3_64(data, s=SECRET):
    d = bytes(data)
    n = len(d)
    if n == 0:
        return _avalanche64(_r64(s, 56) ^ _r64(s, 64))
    if n <= 3:
        comb = (d[0] << 16) | (d[n >> 1] << 24) | d[n - 1] | (n << 8)
        return _avalanche64(comb ^ ((_r32(s, 0) ^ _r32(s, 4)) & M64))
    if n <= 8:
        in1, in2 = _r32(d, 0), _r32(d, n - 4)
        keyed = (in2 + (in1 << 32)) ^ (_r64(s, 8) ^ _r64(s, 16))
        return _rrmxmx(keyed & M64, n)
    if n <= 16:
        lo = _r64(d, 0) ^ (_r64(s, 24) ^ _r64(s, 32))
        hi = _r64(d, n - 8) ^ (_r64(s, 40) ^ _r64(s, 48))
        return _avalanche((n + _swap64(lo) + hi + _fold(lo, hi)) & M64)
    if n <= 128:
        acc = (n * P64_1) & M64
        if n > 32:
            if n > 64:
                if n > 96:
                    acc += _mix16(d, 48, s, 96) + _mix16(d, n - 64, s, 112)
                acc += _mix16(d, 32, s, 64) + _mix16(d, n - 48, s, 80)
            acc += _mix16(d, 16, s, 32) + _mix16(d, n - 32, s, 48)
        acc += _mix16(d, 0, s, 0) + _mix16(d, n - 16, s, 16)
        return _avalanche(acc & M64)
    if n <= 240:
        acc = (n * P64_1) & M64
        rounds = n // 16
        for i in range(8):
            acc += _mix16(d, 16 * i, s, 16 * i)
        acc = _avalanche(acc & M64)
        for i in range(8, rounds):
            acc += _mix16(d, 16 * i, s, 16 * (i - 8) + 3)
        acc += _mix16(d, n - 16, s, 136 - 17)
        return _avalanche(acc & M64)
    acc = _hash_long(d, n, s)
    return _merge(acc, s, 11, (n * P64_1) & M64)


def _mix32(lo, hi, d, o1, o2, s, so):
    lo = (lo + _mix16(d, o1, s, so)) & M64
    lo ^= (_r64(d, o2) + _r64(d, o2 + 8)) & M64
    hi = (hi + _mix16(d, o2, s, so + 16)) & M64
    hi ^= (_r64(d, o1) + _r64(d, o1 + 8)) & M64
    return lo, hi


def _finish128(lo, hi, n):
    low = (lo + hi) & M64
    high = (lo * P64_1 + hi * P64_4 + (n * P64_2)) & M64
    return _avalanche(low), (-_avalanche(high)) & M64


def xxh3_128(data, s=SECRET):
    """-> (low64, high64)."""
    d = bytes(data)
    n = len(d)
    if n == 0:
        return (_avalanche64(_r64(s, 64) ^ _r64(s, 72)), _avalanche64(_r64(s, 80) ^ _r64(s, 88)))
    if n <= 3:
        cl = (d[0] << 16) | (d[n >> 1] << 24) | d[n - 1] | (n << 8)
        ch = _rotl32(_swap32(cl), 13)
        kl = cl ^ (_r32(s, 0) ^ _r32(s, 4))
        kh = ch ^ (_r32(s, 8) ^ _r32(s, 12))
        return _avalanche64(kl), _avalanche64(kh)
    if n <= 8:
        in_lo, in_hi = _r32(d, 0), _r32(d, n - 4)
        keyed = (in_lo + (in_hi << 32)) ^ (_r64(s, 16) ^ _r64(s, 24))
        m = keyed * ((P64_1 + (n << 2)) & M64)
        low, high = m & M64, m >> 64
        high = (high + (low << 1)) & M64
        low ^= high >> 3
        low ^= low >> 35
        low = (low * MX2) & M64
        low ^= low >> 28
        return low, _avalanche(high)
    if n <= 16:
        bl = _r64(s, 32) ^ _r64(s, 40)
        bh = _r64(s, 48) ^ _r64(s, 56)
        in_lo, in_hi = _r64(d, 0), _r64(d, n - 8)
        m = (in_lo ^ in_hi ^ bl) * P64_1
        low, high = m & M64, m >> 64
        low = (low + ((n - 1) << 54)) & M64
        in_hi ^= bh
        high = (high + in_hi + (in_hi & M32) * (P32_2 - 1)) & M64
        low ^= _swap64(high)
        h = low * P64_2
        hl, hh = h & M64, (h >> 64) + high * P64_2
        return _avalanche(hl), _avalanche(hh & M64)
    if n <= 128:
        lo, hi = (n * P64_1) & M64, 0
        if n > 32:
            if n > 64:
                if n > 96:
                    lo, hi = _mix32(lo, hi, d, 48, n - 64, s, 96)
                lo, hi = _mix32(lo, hi, d, 32, n - 48, s, 64)
            lo, hi = _mix32(lo, hi, d, 16, n - 32, s, 32)
        lo, hi = _mix32(lo, hi, d, 0, n - 16, s, 0)
        return _finish128(lo, hi, n)
    if n <= 240:
        lo, hi = (n * P64_1) & M64, 0
        rounds = n // 32
        for i in range(4):
            lo, hi = _mix32(lo, hi, d, 32 * i, 32 * i + 16, s, 32 * i)
        lo, hi = _avalanche(lo), _avalanche(hi)
        for i in range(4, rounds):
            lo, hi = _mix32(lo, hi, d, 32 * i, 32 * i + 16, s, 3 + 32 * (i - 4))
        lo, hi = _mix32(lo, hi, d, n - 16, n - 32, s, 136 - 17 - 16)
        return _finish128(lo, hi, n)
    acc = _hash_long(d, n, s)
    low = _merge(acc, s, 11, (n * P64_1) & M64)
    high = _merge(acc, s, len(s) - STRIPE - 11, (~(n * P64_2)) & M64)
    return low, high
