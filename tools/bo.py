#!/usr/bin/env python3
"""The Sims Bustin' Out (Xbox PAL) as a source for tools/objport.py.

Formats (docs/estudio-port-bustinout.md), each against the Sims 2 one:

- quickdat.arc SimsObjects: 22 block descriptors (21 languages); word 5 of
  each descriptor is a pointer base (0x500000) that every fixed-up pointer
  carries; block 0 is [->name][ntypes][...], type descriptors at +8 (Sims 2:
  [1][->name][n], at +0x18). BODB rebases the pointers to 0 so the rest of
  simsobjects.SimsObjects reads it as it is. ResFile, ObjDefinition (0xC4,
  v138) and the ResData groups are laid out as in Sims 2; ResData is 0x30
  bytes, with the icon at +0x14 and the character at +0x18.
- Languages: BO 0 en-us, 1 a pseudo-locale, 2 en-gb ... 6 es ... 11 fi;
  Sims 2 language i is BO language i + 1, except en-us (0 -> 0).
- Records: models [u32 1][u16 0][name][body v37]; shaders [u32 13][12 zero]
  [name][body]; textures [b'TXFL'][u32 7][12 zero][name][body]; animations
  and characters [name][body].
- MODL v37 body: u32 0x25, 3 empty lists, lights (n x 28), u8, scale and
  meshes whose primitives are those of Urbz v53 (3-byte normals), then a
  72-byte tail. Sims 2 v58: u32, 48 bytes, u8 (all zero in the 47 Maxis
  models that are byte-identical to BO's), 4 lists, lights, the same
  primitives with 4-byte normals (+0x7F) and a 68-byte tail. 1843/1843 BO
  models convert and parse as v58.
- TXFL v7 body: 20-byte header (kind 0x90/0x8E/0x8D/0x8C = DXT3/DXT1/P8/
  32-bit, flags = Sims 2's + 0x10, mip levels at +14), then the Sims 2 v9
  data unchanged; the v9 header is 32 bytes. 207 of the 219 textures whose
  data equals a Maxis one come out with Maxis's exact header.
- SHDR v13 body: 129 bytes with one texture hash at +78, or 152 with a
  second at +101. Bytes +1, +82 and +86 track Sims 2 words +8, +112 and
  +116, but Maxis re-authored many materials for Sims 2, so the Sims 2 body
  is not computed: it is the one of the shared-name pair (BO, Sims 2) whose
  BO body is closest (flag bytes weigh 10), with our texture hash swapped
  in. Leaving each of the 539 pairs out, 69% get Maxis's exact flag words.
- ANIM: no converter yet (another track layout), so articulated objects
  cannot be ported from BO.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import arc  # noqa: E402
import modl  # noqa: E402
import simsobjects as so  # noqa: E402

MODL_VERSION = 0x25
SHDR_VERSION = 13
TXFL_VERSION = 7
RESDATA_ICON = 0x14
RESDATA_CHARACTER = 0x18
TXFL_KIND = {0x90: bytes.fromhex("8f000800"), 0x8E: bytes.fromhex("8e000400"),
             0x8D: bytes.fromhex("8d020820"), 0x8C: bytes.fromhex("8c002000")}
# BO shader body bytes that carry render flags (weighted in the match)
SHDR_FLAG_BYTES = (0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13,
                   82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96)
SHDR_TEX = {129: (78,), 152: (78, 101)}


class BODB(so.SimsObjects):
    """SimsObjects (or SimsTiles) of Bustin' Out, read-only."""

    def __init__(self, record):
        self.record = bytes(record)
        nb = struct.unpack_from("<I", record, 4)[0] // 24
        self.descs = [struct.unpack_from("<6I", record, i * 24) for i in range(nb)]
        base = self.base = self.descs[0][5]

        def block(d):
            o, n, fo, fn = d[1:5]
            blob = bytearray(record[o:o + n])
            fx = so.decode_fixups(record[fo:fo + fn])
            for a in fx:
                v = struct.unpack_from("<I", blob, a)[0]
                struct.pack_into("<I", blob, a, (v - base) & 0xFFFFFFFF)
            return blob, fx

        self.b0, fx = block(self.descs[0])
        # the string tables start 4-aligned after block 0 (SimsTiles: 0x1746 -> 0x1748)
        self.b0 += b"\0" * (-len(self.b0) % 4)
        self.ptrs = set(fx)
        self.langs = []
        for d in self.descs[1:]:
            blob, fx = block(d)
            self.langs.append(so.Lang(bytes(blob), fx, len(self.b0)))
        self.ntypes = self.u32(4)
        self.types = {}
        for i in range(self.ntypes):
            dd = 8 + 20 * i
            self.types[self.cstr(self.u32(dd))] = dd

    def serialize(self):
        raise so.DBError("Bustin' Out SimsObjects is read-only")


def lang_map(texts):
    """{BO language index: text} -> {Sims 2 language index: text}."""
    return {li: texts[0 if li == 0 else li + 1] for li in range(len(so.LANGS))}


def _cstr(rec, at):
    z = rec.index(b"\0", at)
    return rec[at:z].decode("latin1"), z + 1


def split_model(rec):
    if rec[:6] != b"\x01\0\0\0\0\0":
        raise so.DBError(f"not a BO model record: {rec[:6].hex()}")
    name, p = _cstr(rec, 6)
    return name, rec[p:]


def split_shader(rec):
    ver = struct.unpack_from("<I", rec, 0)[0]
    if ver != SHDR_VERSION or any(rec[4:16]):
        raise so.DBError(f"not a BO v13 shader record: {rec[:16].hex()}")
    name, p = _cstr(rec, 16)
    return name, rec[p:]


def split_texture(rec):
    if rec[:4] != b"TXFL" or struct.unpack_from("<I", rec, 4)[0] != TXFL_VERSION:
        raise so.DBError(f"not a BO TXFL v7 record: {rec[:8].hex()}")
    name, p = _cstr(rec, 20)
    return name, rec[p:]


def split_plain(rec):
    """Animations and characters: [name][body]."""
    name, p = _cstr(rec, 0)
    return name, rec[p:]


def _parse_v37(b):
    """Offsets of a v37 body: (lights, normals [(offset, count)], end of meshes)."""
    r = modl._R(b)
    if r.u32() != MODL_VERSION:
        raise modl.ModelError(f"BO model version {struct.unpack_from('<I', b, 0)[0]:#x}")
    lists = r.u32(), r.u32(), r.u32()
    if any(lists):
        raise modl.ModelError(f"BO model lists {lists}")
    lights = r.u32()
    r.skip(lights * 28)
    r.u8()
    r.f32()
    out = {"normals": [], "prims": []}
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            modl._prim(r, 3, out)
    return lights, out["normals"], r.p


def model_to_s2(b):
    """BO MODL v37 body -> Sims 2 v58 body."""
    lights, normals, end = _parse_v37(b)
    if len(b) - end != 16 + 24 + 24 + 8:
        raise modl.ModelError(f"BO model tail of {len(b) - end} bytes")
    if b[-4:] != b"\0\0\0\0":
        raise modl.ModelError("unexpected BO model tail")
    out = bytearray(4 + 48 + 1)
    out += struct.pack("<5I", 0, 0, 0, 0, lights)
    pos = 20
    for at, nv in normals:
        out += b[pos:at]
        for i in range(nv):
            out += b[at + 3 * i:at + 3 * i + 3] + b"\x7f"
        pos = at + 3 * nv
    out += b[pos:-4]
    modl.parse(bytes(out), modl.S2_VERSION)
    return bytes(out)


def _batches(body, info=None):
    """[{at, nv, flags, scale, joints}] of the vertex batches of a v58 body:
    `at` = offset of the positions, `joints` = the joints the batch is drawn
    by (opcode 1 [joint, slot, ?] binds a slot to a joint, per primitive; an
    unweighted batch is all on slot 0, a weighted one on the slots its
    weights use). `info`, a dict, gets the light count ("lights")."""
    r = modl._R(body)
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
    lights = r.u32()
    r.skip(lights * 28)
    if info is not None:
        info["lights"] = lights
    r.u8()
    scale = r.f32()
    out = []
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            flags = r.u32()
            r.u32()
            r.skip(r.u32())
            r.u32()
            weights, slots = False, {0: 0, 1: 1, 2: 2, 3: 3}
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    b = {"at": r.p, "nv": nv, "flags": flags, "scale": scale, "joints": {slots[0]}}
                    out.append(b)
                    r.skip(nv * (8 if flags & 0x10 else 16))
                    if flags & 2:
                        r.skip(nv * (4 if flags & 0x40 else 2) * (2 if flags & 0x10 else 4))
                    if flags & 4:
                        r.skip(nv * 4)
                    if flags & 8:
                        r.skip(nv * 4)
                    if weights:
                        w = body[r.p:r.p + nv * 4]
                        b["joints"] = {slots[k] for k in range(4) if any(w[k::4])}
                        r.skip(nv * 4)
                    if flags & 0x20:
                        n = r.u32()
                        r.u8()
                        r.skip(2 * n)
                elif op == 1:
                    slots[body[r.p + 1]] = body[r.p]
                    r.skip(3)
                elif op in (2, 4):
                    weights = True
                elif op in (3, 5):
                    weights = False
                elif op == 6:
                    break
    return out


def _positions(body):
    """[(offset, count, flags, scale)] of the vertex positions of a v58 body."""
    return [(b["at"], b["nv"], b["flags"], b["scale"]) for b in _batches(body)]


def hide_joints(body, joints):
    """(body, batches hidden): every batch drawn only by `joints` (indices)
    collapses onto its first vertex, so its triangles have no area. BO shows
    or hides a part (a plant's dead leaves, a lamp's lit shade) with its
    animations, which are not converted; this picks the parts per state."""
    out, n = bytearray(body), 0
    for b in _batches(body):
        if not b["joints"] or not b["joints"] <= set(joints):
            continue
        size = 8 if b["flags"] & 0x10 else 16
        first = bytes(out[b["at"]:b["at"] + size])
        out[b["at"]:b["at"] + size * b["nv"]] = first * b["nv"]
        n += 1
    return bytes(out), n


def place_in_object_space(body):
    """(body, shift or None). The tail of a model holds two boxes: where the
    object stands (posed) and where its vertices are. A BO model on one joint
    with a character (dining chairs) has its vertices around the joint, which
    BO's animations lift into place (0.66 up for seating_chair_dining_heart);
    the Sims 2 base's animations, which objport gives it, keep the joint at
    the floor because Maxis's chairs are modelled standing on it, so the
    chair sank halfway through the floor. When the two boxes have the same
    size, the vertices move by the difference and the model stands as in BO."""
    tail = len(body) - (16 + 24 + 24 + 4)
    t = struct.unpack_from("<16f", body, tail)
    posed, local = t[4:10], t[10:16]
    shift = [(posed[i] + posed[i + 3] - local[i] - local[i + 3]) / 2 for i in range(3)]
    size_diff = max(abs((posed[i + 3] - posed[i]) - (local[i + 3] - local[i])) for i in range(3))
    if max(abs(s) for s in shift) < 0.02 or size_diff > 0.05 or modl.joints(body) - {0}:
        return body, None
    out = bytearray(body)
    for at, nv, flags, scale in _positions(body):
        for i in range(nv):
            if flags & 0x10:
                v = list(struct.unpack_from("<4h", out, at + 8 * i))
                for k in range(3):
                    v[k] += round(shift[k] / scale)
                    if not -0x8000 <= v[k] < 0x8000:
                        raise modl.ModelError("shifted packed position out of range")
                struct.pack_into("<4h", out, at + 8 * i, *v)
            else:
                v = list(struct.unpack_from("<4f", out, at + 16 * i))
                for k in range(3):
                    v[k] += shift[k]
                struct.pack_into("<4f", out, at + 16 * i, *v)
    struct.pack_into("<6f", out, tail + 40, *(local[k] + shift[k % 3] for k in range(6)))
    return bytes(out), shift


def turn_model(body, quarters):
    """The v58 body turned by `quarters` x 90 degrees about the vertical axis
    (z), counter-clockwise seen from above: (x, y) -> (-y, x) per quarter.
    A multi-tile model is centred on its whole footprint in both games (a
    3x1 sofa spans x -1.42..1.42 whichever tile draws it), so a BO object
    whose footprint is the base's transposed (a 2x3 table on a 3x2 base)
    fits once turned. Positions (packed int16 or float), normals (signed
    bytes) and the tail (bounding sphere, posed and local boxes) turn; a
    model with lights or with parts on other joints is refused, since those
    live outside the vertices."""
    q = quarters % 4
    if not q:
        return body
    info = {}
    batches = _batches(body, info)
    if info["lights"]:
        raise modl.ModelError(f"turning a model with {info['lights']} lights")
    if modl.joints(body) - {0}:
        raise modl.ModelError("turning a model drawn by joints other than 0")

    def rot(x, y):
        for _ in range(q):
            x, y = -y, x
        return x, y

    out = bytearray(body)
    for b in batches:
        at, nv = b["at"], b["nv"]
        for i in range(nv):
            if b["flags"] & 0x10:
                v = list(struct.unpack_from("<4h", out, at + 8 * i))
                v[0], v[1] = (max(-0x8000, min(0x7FFF, c)) for c in rot(v[0], v[1]))
                struct.pack_into("<4h", out, at + 8 * i, *v)
            else:
                v = list(struct.unpack_from("<4f", out, at + 16 * i))
                v[0], v[1] = rot(v[0], v[1])
                struct.pack_into("<4f", out, at + 16 * i, *v)
    for at, nv in modl.parse(body, modl.S2_VERSION)["normals"]:
        for i in range(nv):
            x, y = struct.unpack_from("<2b", out, at + 4 * i)
            x, y = (max(-128, min(127, c)) for c in rot(x, y))
            struct.pack_into("<2b", out, at + 4 * i, x, y)
    tail = len(body) - (16 + 24 + 24 + 4)
    t = list(struct.unpack_from("<16f", body, tail))
    t[0], t[1] = rot(t[0], t[1])
    for o in (4, 10):
        xs, ys = zip(*(rot(x, y) for x in (t[o], t[o + 3]) for y in (t[o + 1], t[o + 4])))
        t[o], t[o + 1], t[o + 3], t[o + 4] = min(xs), min(ys), max(xs), max(ys)
    struct.pack_into("<16f", out, tail, *t)
    return bytes(out)


def txfl_to_s2(b):
    """BO TXFL v7 body -> Sims 2 v9 body."""
    kind, _bpp, w, hh, _z0, _z1, flags, _z2, levels = struct.unpack_from("<BBHHHHHHB", b, 0)
    if kind not in TXFL_KIND:
        raise so.DBError(f"BO texture kind {kind:#x}")
    hdr = bytearray(32)
    struct.pack_into("<I", hdr, 8, flags - 0x10)
    struct.pack_into("<HH", hdr, 0x10, w, hh)
    hdr[0x15] = 1 if kind == 0x8D else 0
    hdr[0x16] = levels
    hdr[0x18:0x1C] = TXFL_KIND[kind]
    return bytes(hdr) + b[20:]


class Format:
    """Bustin' Out records and conversions, the interface objport.Porter
    uses for the source game (see objport.UrbzFormat)."""

    label = "BO"
    anims = False   # no ANIM converter: objport fills states from the base when the rigs match
    icon_ofs = RESDATA_ICON
    char_ofs = RESDATA_CHARACTER
    has_tiles = False

    def load_db(self, data, block="SimsObjects"):
        q = arc.load(Path(data) / "quickdat.arc")
        return BODB(q.payload(q.find(block)))

    def model(self, rec):
        name, body = split_model(rec)
        body, shift = place_in_object_space(model_to_s2(body))
        if shift:
            print(f"    model {name}: vertices moved by ({shift[0]:.3f}, {shift[1]:.3f}, {shift[2]:.3f})"
                  " to where BO's animations stand it")
        return name, body

    def model_raw(self, rec):
        """(name, version, body) without conversion."""
        name, body = split_model(rec)
        return name, struct.unpack_from("<I", body, 0)[0], body

    def shader(self, rec):
        return split_shader(rec)

    def texture(self, rec):
        name, body = split_texture(rec)
        return name, txfl_to_s2(body)

    def anim(self, rec):
        name, _ = split_plain(rec)
        raise so.DBError(f"BO animation {name!r}: no ANIM converter yet")

    def chrc(self, rec):
        return split_plain(rec)

    def catalog_texts(self, db, name):
        """(name, description, category); BO's third catalog text is a short
        name, not a category, so the category stays the base's ({})."""
        name_t, desc_t, _ = so.catalog_texts(db, name)
        return lang_map(name_t), lang_map(desc_t), {}

    def langs(self, texts):
        """A list of texts by BO language -> by Sims 2 language."""
        return [texts[0 if li == 0 else li + 1] for li in range(len(so.LANGS))]

    def _pairs(self, P):
        """[(BO body, Sims 2 body, texture word offsets in it, name)] of the
        shaders both games have under one name, by BO body size."""
        if not hasattr(self, "_pool"):
            self._pool = {}
            for hh, be in P.U.sh.items():
                if hh not in P.S.sh:
                    continue
                name, bb = split_shader(P.U.shaders.payload(be))
                sb = modl.s2_split(P.S.shaders.payload(P.S.sh[hh]))[2]
                tw = SHDR_TEX.get(len(bb))
                refs = [o for o, _ in _hash_refs(sb, P.S.tx)]
                if tw and len(sb) == 228 and len(refs) == len(tw):
                    self._pool.setdefault(len(bb), []).append((bb, sb, refs, name))
        return self._pool

    def convert_shader(self, P, body):
        """BO SHDR v13 body -> (Sims 2 v22 body, name of the pair it copies),
        or None when no pair fits (see the module docstring)."""
        tw = SHDR_TEX.get(len(body))
        pool = self._pairs(P).get(len(body))
        if not tw or not pool:
            return None
        skip = {i for t in tw for i in range(t, t + 4)}
        weight = [0 if i in skip else (10 if i in SHDR_FLAG_BYTES else 1) for i in range(len(body))]
        bb, sb, refs, like = max(pool, key=lambda p: sum(w for a, b, w in zip(p[0], body, weight)
                                                       if a == b))
        out = bytearray(sb)
        for o, t in zip(refs, tw):
            out[o:o + 4] = body[t:t + 4]
        return bytes(out), like


def _hash_refs(body, table):
    return [(i, struct.unpack_from("<I", body, i)[0]) for i in range(0, len(body) - 3)
            if struct.unpack_from("<I", body, i)[0] in table]
