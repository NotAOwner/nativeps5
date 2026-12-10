"""Unity SerializedFile reader (format 17..22): type table, type trees, object table, and a
generic type-tree value reader. `rd(off, n) -> bytes` is a positional reader over the file.

A file written without type trees (the player's own data files) can be read with a tree
borrowed from another file of the same engine version (`borrow_types`).
"""
import struct

# Engine common-string table, in engine order; the offsets follow from the order.
_COMMON = (
    'AABB AnimationClip AnimationCurve AnimationState Array Base BitField bitset bool char ColorRGBA '
    'Component data deque double dynamic_array FastPropertyName first float Font GameObject|Generic Mono|'
    'GradientNEW GUID GUIStyle int list|long long|map Matrix4x4f MdFour MonoBehaviour MonoScript m_ByteSize '
    'm_Curve m_EditorClassIdentifier m_EditorHideFlags m_Enabled m_ExtensionPtr m_GameObject m_Index '
    'm_IsArray m_IsStatic m_MetaFlag m_Name m_ObjectHideFlags m_PrefabInternal m_PrefabParentObject '
    'm_Script m_StaticEditorFlags m_Type m_Version Object pair PPtr<Component> PPtr<GameObject> '
    'PPtr<Material> PPtr<MonoBehaviour> PPtr<MonoScript> PPtr<Object> PPtr<Prefab> PPtr<Sprite> '
    'PPtr<TextAsset> PPtr<Texture> PPtr<Texture2D> PPtr<Transform> Prefab Quaternionf Rectf RectInt '
    'RectOffset second set short size SInt16 SInt32 SInt64 SInt8 staticvector string TextAsset TextMesh '
    'Texture Texture2D Transform TypelessData UInt16 UInt32 UInt64 UInt8|unsigned int|unsigned long long|'
    'unsigned short|vector Vector2f Vector3f Vector4f m_ScriptingClassIdentifier Gradient Type* '
    'int2_storage int3_storage BoundsInt m_CorrespondingSourceObject m_PrefabInstance m_PrefabAsset '
    'FileSize Hash128'
)


def _common_table():
    names = []
    for part in _COMMON.split('|'):
        part = part.strip()
        if ' ' in part and part in ('Generic Mono', 'long long', 'unsigned int', 'unsigned long long',
                                    'unsigned short'):
            names.append(part)
        else:
            names.extend(part.split())
    t, o = {}, 0
    for s in names:
        t[o] = s
        o += len(s) + 1
    return t


COMMON = _common_table()
CLASS_SHADER = 48
ALIGN = 0x4000


class SerializedError(Exception):
    pass


class Node:
    __slots__ = ('level', 'type', 'name', 'size', 'meta', 'kids')

    def __init__(self, level, typ, name, size, meta):
        self.level, self.type, self.name, self.size, self.meta = level, typ, name, size, meta
        self.kids = []

    def dump(self, out, depth=0):
        out.append('%s%s %s size=%d meta=0x%x' % ('  ' * depth, self.type, self.name, self.size, self.meta))
        for k in self.kids:
            k.dump(out, depth + 1)


class _R:
    def __init__(self, b, o=0, big=False):
        self.b, self.o, self.e = b, o, '>' if big else '<'

    def u(self, fmt):
        v = struct.unpack_from(self.e + fmt, self.b, self.o)
        self.o += struct.calcsize(fmt)
        return v[0] if len(v) == 1 else v

    def cstr(self):
        e = self.b.index(b'\x00', self.o)
        s = self.b[self.o:e].decode('utf-8', 'replace')
        self.o = e + 1
        return s

    def align(self, n=4):
        self.o = (self.o + n - 1) & ~(n - 1)


def _parse_tree(r, fmt):
    n, slen = r.u('ii')
    rec = 32 if fmt >= 19 else 24
    base = r.o
    strings = r.b[base + n * rec: base + n * rec + slen]

    def s(off):
        if off & 0x80000000:
            return COMMON.get(off & 0x7fffffff, '?%d' % (off & 0x7fffffff))
        e = strings.index(b'\x00', off)
        return strings[off:e].decode('utf-8', 'replace')

    stack, root = [], None
    for i in range(n):
        ver, level, flags, to, no, size, idx, meta = struct.unpack_from('<HBBIIiii', r.b, base + i * rec)
        nd = Node(level, s(to), s(no), size, meta)
        del stack[level:]
        if stack:
            stack[-1].kids.append(nd)
        else:
            root = nd
        stack.append(nd)
    r.o = base + n * rec + slen
    return root


class SerializedFile:
    def __init__(self, rd):
        self.rd = rd
        h = rd(0, 48)
        msize, fsize, self.format, doff = struct.unpack_from('>IIII', h, 0)
        if not 17 <= self.format <= 30:
            raise SerializedError('unsupported serialized file format %d' % self.format)
        big = h[16] != 0
        hl = 20
        if self.format >= 22:
            msize, fsize, doff = struct.unpack_from('>Iqq', h, 20)
            hl = 48
        self.data_offset, self.file_size = doff, fsize
        r = _R(rd(hl, msize), 0, big)
        self.engine_version = r.cstr()
        self.platform = r.u('i')
        self.has_trees = bool(r.u('B'))
        self.types = []                              # (class_id, tree or None)
        for _ in range(r.u('i')):
            cid = r.u('i')
            r.u('B')                                 # stripped
            script = r.u('h')
            if cid == 114:
                r.o += 16
            r.o += 16
            tree = None
            if self.has_trees:
                tree = _parse_tree(r, self.format)
                if self.format >= 21:
                    ndeps = r.u('i')
                    r.o += 4 * ndeps
            self.types.append((cid, tree))
        self.objects = []                            # (path_id, offset, size, class_id, type_index)
        for _ in range(r.u('i')):
            r.align()
            pid = r.u('q')
            start = r.u('q') if self.format >= 22 else r.u('I')
            size, ti = r.u('Ii')
            self.objects.append((pid, start + doff, size, self.types[ti][0], ti))

    def tree_for(self, class_id):
        for cid, t in self.types:
            if cid == class_id and t is not None:
                return t
        return None

    def read_object(self, obj):
        return self.rd(obj[1], obj[2])


_PRIM = {
    'SInt8': 'b', 'UInt8': 'B', 'char': 'B', 'bool': '?', 'SInt16': 'h', 'short': 'h', 'UInt16': 'H',
    'unsigned short': 'H', 'SInt32': 'i', 'int': 'i', 'UInt32': 'I', 'unsigned int': 'I', 'Type*': 'I',
    'SInt64': 'q', 'long long': 'q', 'UInt64': 'Q', 'unsigned long long': 'Q', 'FileSize': 'Q',
    'float': 'f', 'double': 'd',
}


def read_value(node, b, o, raw_bytes=True):
    """Decode one value of type-tree `node` from bytes `b` at `o`; returns (value, new offset).
    Structs -> dict, arrays -> list (byte arrays -> bytes), strings -> str."""
    t = node.type
    f = _PRIM.get(t)
    if f is not None and not node.kids:
        v = struct.unpack_from('<' + f, b, o)[0]
        o += struct.calcsize(f)
    elif t == 'string':
        n = struct.unpack_from('<i', b, o)[0]
        if n < 0 or o + 4 + n > len(b):
            raise SerializedError('string overruns object')
        v = b[o + 4:o + 4 + n].decode('utf-8', 'replace')
        o = (o + 4 + n + 3) & ~3
        return v, o
    elif t == 'TypelessData':
        n = struct.unpack_from('<i', b, o)[0]
        if n < 0 or o + 4 + n > len(b):
            raise SerializedError('data overruns object')
        v = b[o + 4:o + 4 + n]
        o += 4 + n
    elif node.kids and node.kids[0].type == 'Array':
        arr = node.kids[0]
        v, o = _read_array(arr, b, o)
        if arr.meta & ALIGN:
            o = (o + 3) & ~3
    elif t == 'Array':
        v, o = _read_array(node, b, o)
    else:
        v = {}
        for k in node.kids:
            v[k.name], o = read_value(k, b, o)
    if node.meta & ALIGN:
        o = (o + 3) & ~3
    return v, o


def _read_array(arr, b, o):
    n = struct.unpack_from('<i', b, o)[0]
    o += 4
    el = arr.kids[1]
    f = _PRIM.get(el.type)
    if f is not None and not el.kids:
        w = struct.calcsize(f)
        if n < 0 or o + n * w > len(b):
            raise SerializedError('array overruns object')
        if f == 'B':
            return b[o:o + n], o + n
        return list(struct.unpack_from('<%d%s' % (n, f), b, o)), o + n * w
    if n < 0 or n > len(b):
        raise SerializedError('array overruns object')
    out = []
    for _ in range(n):
        v, o = read_value(el, b, o)
        out.append(v)
    return out, o
