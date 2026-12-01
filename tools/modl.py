#!/usr/bin/env python3
"""MODL (model) records of the Maxis console engine: The Urbz (v53) and The Sims 2 (v58).

Body layout, from the Sims 2 loader (sub_001E3AD0 and callees, PAL XBE):

    u32, 48 bytes, u8
    u32 n, n x 64 bytes                                  bones
    u32 n, n x lattice   {u32 t; t==0: 0x84 bytes, u32 X,Y,Z,k; k>1: k*X*Y*Z*12}
    u32 n, n x {u32 t; t==0: 64 bytes, u32, u32 m, m x 80 bytes}
    u32 n, n x {u32 t; t==0: 64 bytes, u32, u32 m, m x 96 bytes}
    u32 n, n x 28 bytes
    u8, f32 scale, u32 meshes, per mesh: u32 (-1), u32 prims, prims
    16 + 24 + 24 bytes (bounds), 4 bytes of flags            v58
    the same plus 4 zero bytes                                v53

    primitive: u32 flags F, u32 shader hash (crc32 of the name, upper case),
    u32 n, n bytes, u32, then u8 opcodes until 6:
      0  vertex batch: u32 nv; positions nv*(F&0x10 ? 8 : 16);
         F&2 uv nv*(F&0x40 ? 4 : 2)*(F&0x10 ? 2 : 4); F&4 colour nv*4;
         F&8 normals nv*3 (v53, v57) or nv*4 (v58: the same 3 bytes + 0x7F);
         after opcode 2/4 (until 3/5) weights nv*4;
         F&0x20 indices: u32 n, u8 primitive type, n x u16
      1  3 bytes;  2..5  no data;  6  end

Every model of both games parses to its exact end (3631 Sims 2, 1993 Urbz).
Standard library only.
"""
from __future__ import annotations

import struct

S2_VERSION = 0x3A
URBZ_VERSION = 0x35


class ModelError(Exception):
    pass


class _R:
    def __init__(self, b):
        self.b, self.p = b, 0

    def u8(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def u32(self):
        v = struct.unpack_from("<I", self.b, self.p)[0]
        self.p += 4
        return v

    def f32(self):
        v = struct.unpack_from("<f", self.b, self.p)[0]
        self.p += 4
        return v

    def skip(self, n):
        if self.p + n > len(self.b):
            raise ModelError(f"read of {n} bytes past the end at {self.p:#x}")
        self.p += n


def _prim(r, normal_size, out):
    flags = r.u32()
    shader_at = r.p
    shader = r.u32()
    r.skip(r.u32())
    r.u32()
    prim = {"flags": flags, "shader": shader, "shader_at": shader_at, "batches": []}
    weights = False
    while True:
        op = r.u8()
        if op == 0:
            nv = r.u32()
            r.skip(nv * (8 if flags & 0x10 else 16))
            if flags & 2:
                r.skip(nv * (4 if flags & 0x40 else 2) * (2 if flags & 0x10 else 4))
            if flags & 4:
                r.skip(nv * 4)
            if flags & 8:
                out["normals"].append((r.p, nv))
                r.skip(nv * normal_size)
            if weights:
                r.skip(nv * 4)
            if flags & 0x20:
                n = r.u32()
                r.u8()
                r.skip(2 * n)
            prim["batches"].append(nv)
        elif op == 1:
            r.skip(3)
        elif op in (2, 4):
            weights = True
        elif op in (3, 5):
            weights = False
        elif op == 6:
            return prim
        else:
            raise ModelError(f"bad opcode {op} at {r.p - 1:#x}")


def parse(body, version):
    """Structure of a model body. Returns a dict with 'prims' (flags,
    shader hash and its offset 'shader_at', vertex counts), 'normals'
    [(offset, count)], 'end'."""
    normal_size = 4 if version >= 0x3A else 3
    tail = 4 if version >= 0x39 else 8
    r = _R(body)
    out = {"normals": [], "prims": []}
    r.u32()
    r.skip(48)
    r.u8()
    r.skip(r.u32() * 64)
    for _ in range(r.u32()):
        if r.u32() == 0:
            r.skip(0x84)
            x, y, z, k = r.u32(), r.u32(), r.u32(), r.u32()
            if k > 1:
                r.skip(k * x * y * z * 12)
    for per in (80, 96):
        for _ in range(r.u32()):
            if r.u32() == 0:
                r.skip(64)
                r.u32()
                r.skip(r.u32() * per)
    r.skip(r.u32() * 28)
    r.u8()
    out["scale"] = r.f32()
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            out["prims"].append(_prim(r, normal_size, out))
    out["bounds"] = r.p
    r.skip(16 + 24 + 24 + tail)
    if r.p != len(body):
        raise ModelError(f"{len(body) - r.p} bytes left after the model")
    return out


def urbz_to_s2(body):
    """Convert a v53 body to v58: normals gain a 4th byte (0x7F, as in the
    Sims 2 exports of the same assets) and the 4 extra tail bytes go."""
    m = parse(body, URBZ_VERSION)
    if body[-4:] != b"\0\0\0\0":
        raise ModelError("unexpected v53 tail")
    out = bytearray()
    pos = 0
    for at, nv in m["normals"]:
        out += body[pos:at]
        for i in range(nv):
            out += body[at + 3 * i:at + 3 * i + 3] + b"\x7f"
        pos = at + 3 * nv
    out += body[pos:-4]
    parse(bytes(out), S2_VERSION)
    return bytes(out)


# -- record wrappers ---------------------------------------------------------

S2_RECORDS = {"MODL": (0x3A, b"LDOM"), "SHDR": (0x16, b"RDHS"), "TXFL": (0x09, b"LFXT"),
              "ANIM": (0x12, b"MINA"), "CHRC": (0x09, b"CRHC")}


# -- animations and characters (skeletons) -----------------------------------
#
# ANIM body, from the Sims 2 loader (0x1F8D60, accepts v17-18):
#     u32 frames, 2 x vec3, u32 n + n x 32 bytes (tracks), u32,
#     u32 n + n x u32 (key data), u32 bits + (bits+31)/32 x u32 (bitset),
#     31 bytes (u32 fps as float, u32, u32, u8, u32 x4, u8, u8),
#     u32 n + n x {u32, u32, name cstr} (events),
#     v18 only: u32 n + n x 80 bytes (matrix + 4 u32)
# Every animation of both games parses to its exact end (3221 Urbz v16,
# 3426 Sims 2 v18), so v16 -> v18 is that last list, empty.
#
# CHRC: the Urbz characte.arc record is [name cstr][body]; the body is the
# Sims 2 v9 body unchanged (25 of the 61 shared names are byte-identical,
# 18 more differ only in re-exported values). The loader (0x216C35) takes v9.
#
# Model primitives pick a joint of the object's character with opcode 1
# (first byte); joints > 0 only get a transform from a character + animation.

ANIM_URBZ_VERSION = 0x10


def anim_urbz_to_s2(body):
    """Urbz ANIM v16 body -> Sims 2 v18 body."""
    return body + b"\0\0\0\0"


def chrc_urbz_split(record):
    """(name, body) of an Urbz characte.arc record."""
    z = record.index(b"\0")
    return record[:z].decode("latin1"), record[z + 1:]


def joints(body, version=S2_VERSION):
    """Joint indices (opcode 1, first byte) a model's primitives use."""
    r = _R(body)
    r.u32()
    r.skip(48)
    r.u8()
    r.skip(r.u32() * 64)
    for _ in range(r.u32()):
        if r.u32() == 0:
            r.skip(0x84)
            x, y, z, k = r.u32(), r.u32(), r.u32(), r.u32()
            if k > 1:
                r.skip(k * x * y * z * 12)
    for per in (80, 96):
        for _ in range(r.u32()):
            if r.u32() == 0:
                r.skip(64)
                r.u32()
                r.skip(r.u32() * per)
    r.skip(r.u32() * 28)
    r.u8()
    r.f32()
    normal_size = 4 if version >= 0x3A else 3
    found = set()
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            flags = r.u32()
            r.u32()
            r.skip(r.u32())
            r.u32()
            weights = False
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    r.skip(nv * (8 if flags & 0x10 else 16))
                    if flags & 2:
                        r.skip(nv * (4 if flags & 0x40 else 2) * (2 if flags & 0x10 else 4))
                    if flags & 4:
                        r.skip(nv * 4)
                    if flags & 8:
                        r.skip(nv * normal_size)
                    if weights:
                        r.skip(nv * 4)
                    if flags & 0x20:
                        n = r.u32()
                        r.u8()
                        r.skip(2 * n)
                elif op == 1:
                    found.add(r.b[r.p])
                    r.skip(3)
                elif op in (2, 4):
                    weights = True
                elif op in (3, 5):
                    weights = False
                elif op == 6:
                    break
                else:
                    raise ModelError(f"bad opcode {op} at {r.p - 1:#x}")
    return found


def s2_record(kind, name, body):
    t, cc = S2_RECORDS[kind]
    nb = name.encode("latin1") + b"\0"
    return struct.pack("<I4sII", t, cc, 0xFFFFFFFF, len(nb)) + nb + struct.pack("<I", len(body)) + body


def s2_split(record):
    """(kind, name, body) of a Sims 2 record."""
    t, cc, m1, nl = struct.unpack_from("<I4sII", record, 0)
    name = record[16:16 + nl - 1].decode("latin1")
    (size,) = struct.unpack_from("<I", record, 16 + nl)
    body = record[20 + nl:]
    if len(body) != size:
        raise ModelError(f"record {name!r}: size field {size:#x} != {len(body):#x}")
    return cc[::-1].decode("latin1"), name, body


def urbz_split(record):
    """(version, name, body) of an Urbz model/shader record
    ([u32 version][12 zero][u32 size][name cstr][body]) or texture record
    ([b'TXFL'][u32 version][u32 size][name cstr][body])."""
    if record[:4] == b"TXFL":
        ver = struct.unpack_from("<I", record, 4)[0]
        z = record.index(b"\0", 12)
        return ver, record[12:z].decode("latin1"), record[z + 1:]
    ver = struct.unpack_from("<I", record, 0)[0]
    z = record.index(b"\0", 20)
    return ver, record[20:z].decode("latin1"), record[z + 1:]
