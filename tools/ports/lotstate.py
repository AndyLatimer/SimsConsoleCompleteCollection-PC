#!/usr/bin/env python3
"""Read and edit the saved state of a lot (SaveGame type-3 section, docs/estudio-solar-nuevo.md).

A lot payload (after LZSS) is a little chunk file, the console form of The Sims 1 house IFF:
  header: n tags (u32 each, here Arry Arry Arry objt ObjM), n offsets (u32, relative to the
          section start, i.e. payload offset + 0x1C), n sizes (u32), n ids (u16), pad to 4.
  Arry 11/12/8  per-tile grids (floors, walls, rooms...), untouched here.
  objt          [u32 0][u32 version 2]['objt'] then entries [GUID][u16 a, b, c, d][u16 type id]
                [u16 kind][name NUL, padded to even], a zero GUID ends the list. Type ids run
                1..n in list order.
  ObjM          [u32 0][u32 version 0x61]['ObjM'] base:[u8 1] then a field-encoded table of
                (object id, type id) pairs ending with id 0; after the table's last byte, per
                object [i32 end offset from base][field-encoded instance]; then a short trailer.
Field encoding (as FreeSO's IffFieldEncode): bits MSB first; 0 = value 0, else 2-bit code and a
signed value of 5/8/13/16 bits (shorts) or 6/11/21/32 bits (ints).
Instance prefix: footprint minY minX maxY maxX, x, y, level (ints, 16 units per tile), then
shorts. The type id sits 6 fields after the first -3072 field (0xF400); multitile pieces carry
their lead object's id near the end. No absolute positions follow the prefix.

Usage:
  python -I tools/ports/lotstate.py <SaveGame> show <lot>
  python -I tools/ports/lotstate.py <SaveGame> graft-taxi <src lot> <dst lot> <dy> <out SaveGame>
      copies the taxi (portal_taxi's six pieces, phone + car stop) from lot <src> into lot <dst>,
      moved <dy> units along y. Object ids are kept (they must be free in <dst>); the pieces get
      new type ids appended to <dst>'s objt.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import savegame as sg  # noqa: E402

SMALL, BIG = (5, 8, 13, 16), (6, 11, 21, 32)
TAXI = (0x0D4B4AD7, 0x4A11D11B, 0x79BC3346, 0xCD4ABF55, 0xE0C088ED, 0x5909A56D)
TYPE_ANCHOR = -3072


class BitReader:
    def __init__(self, d, pos):
        self.d, self.p, self.b = d, pos, 0

    def bit(self):
        v = (self.d[self.p] >> (7 - self.b)) & 1 if self.p < len(self.d) else 0
        self.b += 1
        if self.b == 8:
            self.b, self.p = 0, self.p + 1
        return v

    def bits(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | self.bit()
        return v

    def tell(self):
        return self.p * 8 + self.b

    def field(self, big=False):
        if not self.bit():
            return 0
        w = (BIG if big else SMALL)[self.bits(2)]
        v = self.bits(w)
        return v - (1 << w) if v & (1 << (w - 1)) else v


def encode_field(v, big=False, min_code=0):
    """Bit string for one field (smallest code >= min_code that holds v)."""
    if v == 0 and min_code == 0:
        return "0"
    for code, w in enumerate(BIG if big else SMALL):
        if code >= min_code and -(1 << (w - 1)) <= v < (1 << (w - 1)):
            return "1" + format(code, "02b") + format(v & ((1 << w) - 1), f"0{w}b")
    raise ValueError(f"{v} does not fit a field")


def bits_of(d, start_bit, end_bit):
    return "".join(str((d[k >> 3] >> (7 - (k & 7))) & 1) for k in range(start_bit, end_bit))


def to_bytes(bits):
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))


class Lot:
    def __init__(self, payload):
        d = self.d = bytes(payload)
        n = 0
        while struct.unpack_from("<I", d, 4 * n)[0] in (0x41727279, 0x6F626A74, 0x4F626A4D, 0x44554D50):
            n += 1
        self.tags = struct.unpack_from(f"<{n}I", d, 0)
        self.offs = [o - 0x1C for o in struct.unpack_from(f"<{n}I", d, 4 * n)]
        self.sizes = list(struct.unpack_from(f"<{n}I", d, 8 * n))
        self.ids = struct.unpack_from(f"<{n}H", d, 12 * n)
        self.hdr_end = 14 * n
        self.chunks = [d[o:o + s] for o, s in zip(self.offs, self.sizes)]
        self.k_objt = self.tags.index(0x6F626A74)
        self.k_objm = self.tags.index(0x4F626A4D)
        self._parse_objt()
        self._parse_objm()

    # objt
    def _parse_objt(self):
        c = self.chunks[self.k_objt]
        self.objt_head = c[:12]
        o = 12
        self.types = []                         # [type id, guid, raw entry]
        while o + 4 <= len(c):
            guid = struct.unpack_from("<I", c, o)[0]
            if guid == 0:
                break
            tid = struct.unpack_from("<H", c, o + 12)[0]
            p = c.index(b"\0", o + 16) + 1
            p += (p - o) & 1
            self.types.append([tid, guid, c[o:p]])
            o = p
        self.objt_tail = c[o:]                  # zero GUID terminator (+ pad)

    def type_guid(self, tid):
        return next(g for t, g, _ in self.types if t == tid)

    # ObjM
    def _parse_objm(self):
        c = self.chunks[self.k_objm]
        self.objm_head = c[:13]                 # 0, version, 'ObjM', compression byte 1
        base = 12
        r = BitReader(c, base + 1)
        self.table = []
        while True:
            oid = r.field()
            if oid == 0:
                break
            self.table.append((oid, r.field()))
        p = r.p + (1 if r.b else 0)
        self.objects = []                       # [oid, tid, blob, offset of blob from base]
        for oid, tid in self.table:
            end = struct.unpack_from("<i", c, p)[0] + base
            self.objects.append([oid, tid, c[p + 4:end], p + 4 - base])
            p = end
        self.objm_trailer = c[p:]

    def build(self):
        # objt
        objt = bytearray(self.objt_head)
        for tid, guid, raw in self.types:
            objt += raw
        objt += self.objt_tail
        # ObjM: the table, then [end offset][instance] per object back to back (the game packs
        # them with no alignment), then the trailer
        bits = ""
        for oid, tid, *_ in self.objects:
            bits += encode_field(oid) + encode_field(tid)
        bits += "0"                             # id 0 ends the table; offsets start at the next byte
        out = bytearray(self.objm_head) + to_bytes(bits)
        base = 12
        for oid, tid, blob, rel in self.objects:
            out += struct.pack("<i", len(out) + 4 + len(blob) - base) + blob
        out += self.objm_trailer
        chunks = list(self.chunks)
        chunks[self.k_objt] = bytes(objt)
        chunks[self.k_objm] = bytes(out)
        # header + chunks, each chunk 4-aligned
        n = len(self.tags)
        hdr = bytearray(self.d[:self.offs[0]])  # keep the original pad bytes
        body = bytearray()
        offs, pos = [], len(hdr)
        for k, c in enumerate(chunks):
            pad = -pos % 4
            body += bytes(pad)
            pos += pad
            offs.append(pos)
            body += c
            pos += len(c)
        body += bytes(-pos % 4)
        struct.pack_into(f"<{n}I", hdr, 4 * n, *[o + 0x1C for o in offs])
        struct.pack_into(f"<{n}I", hdr, 8 * n, *[len(c) for c in chunks])
        return bytes(hdr + body)


def instance_fields(blob, upto_anchor=True):
    """Decode the instance prefix: 7 ints then shorts through the type field.
    Returns [(value, start bit, end bit, big)] and the index of the type field."""
    r = BitReader(blob, 0)
    out = []
    for k in range(7):
        s = r.tell()
        out.append((r.field(True), s, r.tell(), True))
    while r.p < len(blob):
        s = r.tell()
        v = r.field()
        out.append((v, s, r.tell(), False))
        if v == TYPE_ANCHOR and len(out) > 25:
            for _ in range(6):
                s = r.tell()
                out.append((r.field(), s, r.tell(), False))
            return out, len(out) - 1
    raise SystemExit("type field not found")


def rewrite_instance(blob, changes):
    """changes: {field index: new value}; untouched fields and the tail keep their bits."""
    fields, _ = instance_fields(blob)
    bits = ""
    for k, (v, s, e, big) in enumerate(fields):
        bits += encode_field(changes[k], big) if k in changes else bits_of(blob, s, e)
    bits += bits_of(blob, fields[-1][2], len(blob) * 8)
    return to_bytes(bits)


def lot_payload(d, lot):
    o = sg.lot_offsets(d)[lot - 1]
    t, h, us, cs = struct.unpack_from("<4I", d, o)
    return o, sg.lzss_unpack(d[o + 28:o + 28 + cs], us)[0]


def show(d, lot):
    o, payload = lot_payload(d, lot)
    L = Lot(payload)
    print(f"lot {lot} @{o:#x}: {len(payload)} bytes, {len(L.types)} types, {len(L.objects)} objects")
    for oid, tid, blob, rel in L.objects:
        try:
            f, ti = instance_fields(blob)
        except SystemExit:                      # people and controllers: no type anchor
            print(f"  obj {oid:4} type {tid:3} {L.type_guid(tid):08X} ({len(blob)} bytes)")
            continue
        print(f"  obj {oid:4} type {tid:3} {L.type_guid(tid):08X} x={f[4][0]:4} y={f[5][0]:4} "
              f"typefield={f[ti][0]}")


def graft_taxi(d, src, dst, dy):
    _, sp = lot_payload(d, src)
    do, dp = lot_payload(d, dst)
    S, D = Lot(sp), Lot(dp)
    used = {oid for oid, *_ in D.objects}
    next_tid = max(t for t, *_ in D.types) + 1
    for guid in TAXI:
        stype = next(t for t, g, _ in S.types if g == guid)
        raw = next(r for t, g, r in S.types if g == guid)
        if any(g == guid for _, g, _ in D.types):
            raise SystemExit(f"lot {dst} already has {guid:08X}")
        new_raw = bytearray(raw)
        struct.pack_into("<H", new_raw, 12, next_tid)
        D.types.append([next_tid, guid, bytes(new_raw)])
        for oid, tid, blob, rel in S.objects:
            if tid != stype:
                continue
            if oid in used:
                raise SystemExit(f"object id {oid} is taken in lot {dst}")
            fields, ti = instance_fields(blob)
            if fields[ti][0] != stype:
                raise SystemExit(f"obj {oid}: type field {fields[ti][0]} != {stype}")
            ch = {0: fields[0][0] + dy, 2: fields[2][0] + dy, 5: fields[5][0] + dy, ti: next_tid}
            nb = rewrite_instance(blob, ch)
            nf, nti = instance_fields(nb)
            assert [f[0] for f in nf] == [ch.get(k, f[0]) for k, f in enumerate(fields)]
            D.objects.append([oid, next_tid, nb, rel])
            used.add(oid)
            print(f"  + obj {oid} {guid:08X} type {stype}->{next_tid} y {fields[5][0]}->{fields[5][0] + dy}")
        next_tid += 1
    new = D.build()
    check = Lot(new)
    assert [(o[0], o[1], o[2]) for o in check.objects] == [(o[0], o[1], o[2]) for o in D.objects]
    assert [t[:2] for t in check.types] == [t[:2] for t in D.types]
    assert check.chunks[:3] == D.chunks[:3]
    w = bytearray(d)
    size = sg.put_section(w, do, new, sg.slot_end(d, do))
    w[-20:] = sg.signature(w)
    print(f"lot {dst}: {len(dp)} -> {len(new)} bytes ({size} packed)")
    return bytes(w)


def main():
    d = Path(sys.argv[1]).read_bytes()
    cmd = sys.argv[2]
    if cmd == "show":
        show(d, int(sys.argv[3]))
    elif cmd == "graft-taxi":
        src, dst, dy, out = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), Path(sys.argv[6])
        w = graft_taxi(d, src, dst, dy)
        out.write_bytes(w)
        bad = [hex(o) for o, t, us, cs, x in sg.sections(w) if sg.section_crc(w, o) != x[0]]
        print(f"-> {out}; CRC {'ok' if not bad else bad}; signature "
              f"{'ok' if sg.signature(w) == w[-20:] else 'BAD'}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
