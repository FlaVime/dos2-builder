"""Minimal read-only reader for Larian LSF binary resources (DOS2 DE saves: LSOF version 3).

Layout follows Norbyte's LSLib (LSFReader): header, then four LZ4-compressed blocks:
strings (hash table of names), nodes, attributes, values. Only what save inspection needs.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

import lz4.block
import lz4.frame

# value type ids (LSLib NodeAttribute.DataType)
T_BYTE, T_SHORT, T_USHORT, T_INT, T_UINT, T_FLOAT, T_DOUBLE = 1, 2, 3, 4, 5, 6, 7
T_IVEC2, T_IVEC3, T_IVEC4, T_VEC2, T_VEC3, T_VEC4 = 8, 9, 10, 11, 12, 13
T_BOOL, T_STRING, T_PATH, T_FIXEDSTRING, T_LSSTRING = 19, 20, 21, 22, 23
T_ULONGLONG, T_SCRATCH, T_LONG, T_INT8, T_TRANSLATED, T_WSTRING, T_LSWSTRING, T_UUID, T_INT64 = \
    24, 25, 26, 27, 28, 29, 30, 31, 32

_FMT = {T_BYTE: "<B", T_SHORT: "<h", T_USHORT: "<H", T_INT: "<i", T_UINT: "<I", T_FLOAT: "<f", T_DOUBLE: "<d",
        T_BOOL: "<?", T_ULONGLONG: "<Q", T_LONG: "<q", T_INT8: "<b", T_INT64: "<q"}


class Translated(str):
    """Text of a TranslatedString; .handle is its localization key."""

    def __new__(cls, text: str, handle: str = ""):
        obj = super().__new__(cls, text)
        obj.handle = handle
        return obj


@dataclass
class Node:
    name: str
    parent: int
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def child(self, name: str):
        return next((c for c in self.children if c.name == name), None)

    def all(self, name: str) -> list:
        return [c for c in self.children if c.name == name]


def _decompress(data: bytes, size: int, flags: int) -> bytes:
    if size == 0:
        return b""
    method = flags & 0x0F
    if method == 0:
        return data
    if method == 2:
        try:
            return lz4.block.decompress(data, uncompressed_size=size)
        except Exception:  # noqa: BLE001
            return lz4.frame.decompress(data)
    import zlib
    return zlib.decompress(data)


def _value(t: int, raw: bytes):
    if t in _FMT:
        return struct.unpack(_FMT[t], raw[:struct.calcsize(_FMT[t])])[0]
    if t in (T_STRING, T_PATH, T_FIXEDSTRING, T_LSSTRING, T_WSTRING, T_LSWSTRING):
        return raw.rstrip(b"\0").decode("utf-8", "replace")
    if t == T_UUID:
        return raw.hex()
    if t in (T_IVEC2, T_IVEC3, T_IVEC4):
        return struct.unpack(f"<{len(raw) // 4}i", raw)
    if t in (T_VEC2, T_VEC3, T_VEC4):
        return struct.unpack(f"<{len(raw) // 4}f", raw)
    if t == T_TRANSLATED:
        # value (int32 length + text), then handle (int32 length + text); templates leave the value
        # empty and point at the localization handle, which is returned instead
        n = struct.unpack_from("<i", raw)[0]
        value = raw[4:4 + n].rstrip(b"\0").decode("utf-8", "replace")
        handle = ""
        if len(raw) >= 8 + n:
            m = struct.unpack_from("<i", raw, 4 + n)[0]
            handle = raw[8 + n:8 + n + m].rstrip(b"\0").decode("utf-8", "replace")
        return Translated(value or handle, handle)
    return raw


def read(data: bytes) -> list[Node]:
    """Return all nodes; nodes[i].children is filled, roots have parent == -1."""
    if data[:4] != b"LSOF":
        raise ValueError("not an LSF file")
    version = struct.unpack_from("<I", data, 4)[0]
    if version >= 5:
        raise ValueError(f"LSF version {version} is not supported (DOS2 uses 3)")
    pos = 12  # magic, version, engine version (int32)
    (s_unc, s_disk, n_unc, n_disk, a_unc, a_disk, v_unc, v_disk) = struct.unpack_from("<8I", data, pos)
    pos += 32
    flags = data[pos]
    pos += 4
    has_sibling = struct.unpack_from("<I", data, pos)[0]
    pos += 4

    def block(disk, unc):
        nonlocal pos
        raw = data[pos:pos + disk] if disk else data[pos:pos + unc]
        pos += disk if disk else unc
        return _decompress(raw, unc, flags) if disk else raw

    strings_b = block(s_disk, s_unc)
    nodes_b = block(n_disk, n_unc)
    attrs_b = block(a_disk, a_unc)
    values_b = block(v_disk, v_unc)

    # names hash table
    names: list[list[str]] = []
    p = 0
    (buckets,) = struct.unpack_from("<I", strings_b, p)
    p += 4
    for _ in range(buckets):
        (cnt,) = struct.unpack_from("<H", strings_b, p)
        p += 2
        chain = []
        for _ in range(cnt):
            (ln,) = struct.unpack_from("<H", strings_b, p)
            p += 2
            chain.append(strings_b[p:p + ln].decode("utf-8", "replace"))
            p += ln
        names.append(chain)

    def name(idx: int) -> str:
        return names[idx >> 16][idx & 0xFFFF]

    nodes: list[Node] = []
    first_attr: list[int] = []
    if has_sibling:
        for off in range(0, len(nodes_b), 16):
            nh, parent, _sib, fa = struct.unpack_from("<Iiii", nodes_b, off)
            nodes.append(Node(name(nh), parent))
            first_attr.append(fa)
    else:
        for off in range(0, len(nodes_b), 12):
            nh, fa, parent = struct.unpack_from("<Iii", nodes_b, off)
            nodes.append(Node(name(nh), parent))
            first_attr.append(fa)

    if has_sibling:
        # extended layout (game templates): each node points at its first attribute, attributes chain
        # through "next" and carry their own value offset
        attrs = [struct.unpack_from("<IIiI", attrs_b, off) for off in range(0, len(attrs_b), 16)]
        for node, fa in zip(nodes, first_attr):
            i = fa
            while 0 <= i < len(attrs):
                nh, tl, nxt, voff = attrs[i]
                t, ln = tl & 0x3F, tl >> 6
                node.attrs[name(nh)] = _value(t, values_b[voff:voff + ln])
                i = nxt
    else:
        voff = 0
        for off in range(0, len(attrs_b), 12):
            nh, tl, node_idx = struct.unpack_from("<IIi", attrs_b, off)
            t, ln = tl & 0x3F, tl >> 6
            if 0 <= node_idx < len(nodes):
                nodes[node_idx].attrs[name(nh)] = _value(t, values_b[voff:voff + ln])
            voff += ln

    for i, n in enumerate(nodes):
        if n.parent >= 0:
            nodes[n.parent].children.append(n)
    return nodes
