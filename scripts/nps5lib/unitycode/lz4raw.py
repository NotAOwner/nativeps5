"""Raw LZ4 block decode (no frame). Order: python `lz4` module, macOS libcompression, pure Python.

Own code; the pure-Python path is the reference used by the unit tests.
"""
import ctypes

_impl = None


class Lz4Error(ValueError):   # a ValueError: callers that skip a damaged file (walk, build step) catch it
    pass


def decode_py(src, usize):
    """Reference decoder for one raw LZ4 block."""
    try:
        return _decode_py(src, usize)
    except IndexError:
        raise Lz4Error('truncated block')


def _decode_py(src, usize):
    src = bytes(src)
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off == 0 or off > len(out):
            raise Lz4Error('bad match offset')
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        start = len(out) - off
        if off >= ml:
            out += out[start:start + ml]
        else:
            for k in range(ml):
                out.append(out[start + k])
    if len(out) != usize:
        raise Lz4Error('size mismatch %d != %d' % (len(out), usize))
    return bytes(out)


def _pick():
    try:
        import lz4.block as lb

        def f(src, usize):
            try:
                return lb.decompress(bytes(src), uncompressed_size=usize)
            except Exception as e:  # lz4.block.LZ4BlockError
                raise Lz4Error(str(e))
        return f
    except Exception:
        pass
    try:
        lib = ctypes.CDLL('/usr/lib/libcompression.dylib')
        fn = lib.compression_decode_buffer
        fn.restype = ctypes.c_size_t
        fn.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t,
                       ctypes.c_void_p, ctypes.c_int]

        def f(src, usize):
            dst = ctypes.create_string_buffer(usize)
            got = fn(dst, usize, bytes(src), len(src), None, 0x101)  # COMPRESSION_LZ4_RAW
            if got != usize:
                raise Lz4Error('size mismatch %d != %d' % (got, usize))
            return dst.raw[:usize]
        return f
    except Exception:
        return decode_py


def decode(src, usize):
    global _impl
    if _impl is None:
        _impl = _pick()
    return _impl(src, usize)
