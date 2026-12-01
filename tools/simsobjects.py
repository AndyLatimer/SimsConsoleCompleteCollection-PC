#!/usr/bin/env python3
"""Editor for SimsObjects, the object database record in The Sims 2 (Xbox) quickdat.arc.

Layout, as reverse-engineered from the PAL disc (see docs/estudio-port-objetos.md):

    record   21 descriptors [u32 0x18][ofs][size][fix_ofs][fix_size][u32 0],
             then each block and its fixup table, 4-aligned, in order
    block 0  the database: [u32 1][ptr root name][u32 ntypes][u32 unk][0][0],
             ntypes type descriptors [ptr name][ptr data][ptr keys][count][size]
             (keys is a sorted array of name pointers, or 0), the typed
             arrays, a heap of count-prefixed arrays (a pointer addresses the
             first element; the count sits 4 bytes before it) and a string pool
    blocks 1-20  one string table per language: [7001 ptr][UTF-16 strings].
             At run time the chosen table is placed right after block 0, so
             every pointer counts from the start of block 0, and block 0
             refers to a string through the address of its table slot
    fixups   u32 words listing pointer locations: low bits 0/2/3 mean 1/2/3
             consecutive pointers at (word & ~3); low bits 1 mean (word >> 2)
             pointers starting at the offset in the next word

Pointers are stored here as raw values; every edit goes through insert(),
which moves both pointer locations and pointer values, so the database stays
consistent. Standard library only. Never commit extracted game bytes.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

NBLOCKS = 21
LANGS = ["en-us", "en-gb", "fr", "de", "it", "es", "nl", "da", "sv", "no", "fi",
         "l12", "l13", "l14", "l15", "l16", "l17", "l18", "l19", "l20"]


class DBError(Exception):
    pass


def name_hash(name):
    """The engine's name hash (see arc.name_hash: non-word characters count as _)."""
    return zlib.crc32(re.sub(r"[^A-Z0-9_]", "_", name.upper()).encode("latin1")) & 0xFFFFFFFF


def decode_fixups(blob):
    words = struct.unpack_from(f"<{len(blob) // 4}I", blob)
    out, i = [], 0
    while i < len(words):
        w = words[i]
        if w & 3 == 1:
            out += [words[i + 1] + 4 * k for k in range(w >> 2)]
            i += 2
        else:
            out += [(w & ~3) + 4 * k for k in range({0: 1, 2: 2, 3: 3}[w & 3])]
            i += 1
    return out


def encode_fixups(locs):
    locs = sorted(locs)
    out, i = [], 0
    while i < len(locs):
        j = i
        while j + 1 < len(locs) and locs[j + 1] == locs[j] + 4:
            j += 1
        n = j - i + 1
        if n == 1:
            out.append(locs[i])
        elif n <= 3:
            out.append(locs[i] | n)
        else:
            out += [(n << 2) | 1, locs[i]]
        i = j + 1
    return struct.pack(f"<{len(out)}I", *out)


def pad4(b, fill=b"\0"):
    return b + fill * (-len(b) % 4)


class Lang:
    """A string table; pointers are kept relative to the table start."""

    def __init__(self, data, ptrs, base):
        self.data = bytearray(data)
        self.ptrs = ptrs
        self.nslots = len(ptrs)
        if ptrs != [4 * k for k in range(self.nslots)]:
            raise DBError("string table is not one pointer run at offset 0")
        for k in range(self.nslots):
            struct.pack_into("<I", self.data, 4 * k, self.slot_ptr(k) - base)

    def slot_ptr(self, k):
        return struct.unpack_from("<I", self.data, 4 * k)[0]

    def text(self, k):
        p = self.slot_ptr(k)
        e = p
        while self.data[e:e + 2] != b"\0\0":
            e += 2
        return self.data[p:e].decode("utf-16le")

    def add(self, text):
        """Append a slot. Returns its index."""
        k = self.nslots
        self.data[4 * k:4 * k] = b"\0\0\0\0"
        for j in range(k):
            struct.pack_into("<I", self.data, 4 * j, self.slot_ptr(j) + 4)
        if len(self.data) % 2:
            self.data += b"\0"
        p = len(self.data)
        self.data += text.encode("utf-16le") + b"\0\0"
        struct.pack_into("<I", self.data, 4 * k, p)
        self.nslots += 1
        self.ptrs = [4 * j for j in range(self.nslots)]
        return k

    def serialize(self, base):
        d = bytearray(self.data)
        for k in range(self.nslots):
            struct.pack_into("<I", d, 4 * k, self.slot_ptr(k) + base)
        return bytes(d)


class SimsObjects:
    def __init__(self, record):
        self.record = bytes(record)
        descs = [struct.unpack_from("<6I", record, i * 24) for i in range(NBLOCKS)]
        if any(d[0] != 0x18 or d[5] != 0 for d in descs):
            raise DBError("unexpected block descriptor")
        o, n, fo, fn = descs[0][1:5]
        self.b0 = bytearray(record[o:o + n])
        self.ptrs = set(decode_fixups(record[fo:fo + fn]))
        self.langs = []
        for d in descs[1:]:
            o, n, fo, fn = d[1:5]
            self.langs.append(Lang(record[o:o + n], decode_fixups(record[fo:fo + fn]), len(self.b0)))
        self._parse_types()

    # -- raw access ---------------------------------------------------------
    def u32(self, a):
        return struct.unpack_from("<I", self.b0, a)[0]

    def set_u32(self, a, v):
        struct.pack_into("<I", self.b0, a, v & 0xFFFFFFFF)

    def set_ptr(self, a, v):
        self.set_u32(a, v)
        self.ptrs.add(a)

    def cstr(self, a):
        return self.b0[a:self.b0.index(b"\0", a)].decode("latin1")

    def _parse_types(self):
        self.ntypes = self.u32(8)
        self.types = {}
        for i in range(self.ntypes):
            d = 0x18 + 20 * i
            self.types[self.cstr(self.u32(d))] = d

    def tinfo(self, t):
        d = self.types[t]
        data, keys, count, size = struct.unpack_from("<4I", self.b0, d + 4)
        return data, keys, count, size

    def key(self, t, i):
        _, keys, _, _ = self.tinfo(t)
        return self.cstr(self.u32(keys + 4 * i)) if keys else None

    def index(self, t, name):
        _, keys, count, _ = self.tinfo(t)
        for i in range(count):
            if self.cstr(self.u32(keys + 4 * i)) == name:
                return i
        raise DBError(f"{t} has no {name!r}")

    def inst(self, t, i):
        data, _, count, size = self.tinfo(t)
        if not 0 <= i < count:
            raise DBError(f"{t}[{i}] out of range")
        return data + i * size

    def array(self, p):
        """(count, first element address) of a count-prefixed array."""
        return self.u32(p - 4), p

    def string_slot(self, p):
        """String table slot index a block-0 pointer refers to."""
        k = (p - len(self.b0)) // 4
        if not (p >= len(self.b0) and (p - len(self.b0)) % 4 == 0 and k < self.langs[0].nslots):
            raise DBError(f"{p:#x} is not a string slot")
        return k

    def slot_addr(self, k):
        return len(self.b0) + 4 * k

    # -- relocation-aware editing ------------------------------------------
    def insert(self, at, data, ptr_rel=()):
        """Insert bytes at block-0 offset `at`. Every pointer location and
        every pointer value >= at moves by len(data); ptr_rel lists pointer
        locations inside `data`, whose values are given in pre-insert
        addresses and move by the same rule."""
        data = bytearray(data)
        if at % 4 or len(data) % 4:
            raise DBError("inserts must keep 4-byte alignment")
        n = len(data)
        for r in ptr_rel:
            v = struct.unpack_from("<I", data, r)[0]
            if v >= at:
                struct.pack_into("<I", data, r, v + n)
        moved = set()
        for a in self.ptrs:
            na = a + n if a >= at else a
            v = self.u32(a)
            if v >= at:
                struct.pack_into("<I", self.b0, a, v + n)
            moved.add(na)
        self.b0[at:at] = data
        self.ptrs = moved | {at + r for r in ptr_rel}
        return at

    def append(self, data, ptr_rel=()):
        return self.insert(len(self.b0), pad4(bytes(data)), ptr_rel)

    def add_string(self, s):
        a = len(self.b0)
        self.append(s.encode("latin1") + b"\0")
        return a

    def add_array(self, elems, elem_size, ptr_rel=()):
        """Append a count-prefixed array. elems: bytes of all elements;
        ptr_rel: pointer locations relative to the first element.
        Returns the pointer value to store (the first element's address)."""
        count = len(elems) // elem_size if elem_size else 0
        a = self.append(struct.pack("<I", count) + bytes(elems), [4 + r for r in ptr_rel])
        return a + 4

    def add_instance(self, t, data, key=None):
        """Append one instance at the end of a typed array (and its key, which
        must sort after every existing key). Returns its address."""
        tdata, tkeys, count, size = self.tinfo(t)
        if len(data) != size:
            raise DBError(f"{t} instances are {size:#x} bytes")
        if tkeys:
            if key is None:
                raise DBError(f"{t} needs a key")
            last = self.key(t, count - 1).encode("latin1")
            if key.encode("latin1") <= last:
                raise DBError(f"key {key!r} must sort after {last.decode('latin1')!r} "
                              "(inserting in the middle would renumber existing entries)")
        rel = [r for r in range(0, size, 4) if (self._src_inst + r) in self.ptrs] \
            if getattr(self, "_src_inst", None) is not None else []
        at = tdata + count * size
        self.insert(at, data, rel)
        if tkeys:
            kat = tkeys + 4 * count
            self.insert(kat, b"\0\0\0\0", [0])
            s = self.add_string(key)
            self.set_ptr(kat, s)
        d = self.types[t]
        self.set_u32(d + 12, count + 1)
        return self.inst(t, count)

    def copy_instance(self, t, i, key=None):
        """Append a byte copy of t[i]; its pointers keep pointing at the
        same targets."""
        src = self.inst(t, i)
        _, _, _, size = self.tinfo(t)
        self._src_inst = src
        try:
            return self.add_instance(t, bytes(self.b0[src:src + size]), key)
        finally:
            self._src_inst = None

    def add_text(self, texts):
        """One new string slot in every language; texts: list of 20 strings."""
        ks = {lang.add(t) for lang, t in zip(self.langs, texts)}
        if len(ks) != 1:
            raise DBError("string tables out of step")
        return ks.pop()

    # -- serialization ------------------------------------------------------
    def serialize(self):
        base = len(self.b0)
        blocks = [(bytes(self.b0), encode_fixups(self.ptrs))]
        for lang in self.langs:
            blocks.append((lang.serialize(base), encode_fixups([p for p in lang.ptrs])))
        out = bytearray(NBLOCKS * 24)
        for i, (data, fix) in enumerate(blocks):
            o = len(out)
            out += data
            out += b"\xfa" * (-len(out) % 4)  # EA's fill byte
            fo = len(out)
            out += fix
            struct.pack_into("<6I", out, i * 24, 0x18, o, len(data), fo, len(fix), 0)
        return bytes(out)


# -- object cloning ----------------------------------------------------------

CTSS_FIELD = 0x1C      # ResFile: catalog strings, 16-byte {id, name, desc, category}
OBJD_FIELD = 0x00      # ResFile: list of ObjDefinition pointers
HASH_FIELD = 0x0C      # ResFile: crc32(name.upper())
GUID_OFS = 0x1C        # ObjDefinition: GUID
PRICE_OFS = 0x24       # ObjDefinition: catalog price (u16)


RESDATA_MODELS = 0x00  # ObjDefinition::ResData: graphic states, count-prefixed array of 32-byte
                       # groups [model, ?, animation, 0, 0, ?, state key, 0] (count = groups)
RESDATA_ICON = 0x1C    # ObjDefinition::ResData: catalog/queue icon (texture+shader name hash)
RESDATA_CHARACTER = 0x20  # ObjDefinition::ResData: character (skeleton) name hash or 0
                          # (always one or the other: 246/145 in Sims 2, 241/206 in Urbz).
                          # Without it the object has no joint poses in the world, and
                          # a model light on a joint reads a null pose array (crash).
OBJD_RESDATA = 0xC0    # ObjDefinition: -> ObjDefinition::ResData


def catalog_texts(db, name):
    """(name, description, category) of ResFile `name`'s first catalog entry,
    each as a {lang_index: text} dict over all languages."""
    rf = db.inst("ResFile", db.index("ResFile", name))
    n, ct = db.array(db.u32(rf + CTSS_FIELD))
    if not n:
        raise DBError(f"{name!r} has no catalog strings")
    out = []
    for f in (4, 8, 12):
        k = db.string_slot(db.u32(ct + f))
        out.append({li: lang.text(k).rstrip("\r\n") for li, lang in enumerate(db.langs)})
    return tuple(out)


def object_price(db, name):
    """Catalog price of ResFile `name` (the first non-zero ObjDefinition price)."""
    rf = db.inst("ResFile", db.index("ResFile", name))
    n, first = db.array(db.u32(rf + OBJD_FIELD))
    prices = [struct.unpack_from("<H", db.b0, db.u32(first + 4 * k) + PRICE_OFS)[0] for k in range(n)]
    return next((p for p in prices if p), 0)


def clone_object(db, src, dst, guid, name_texts=None, desc_texts=None,
                 models=None, icon=None, cat_texts=None, price=None, character=None,
                 resdatas=None):
    """Clone ResFile `src` as `dst`: own ObjDefinitions (new GUIDs from
    `guid` up), own catalog strings, everything else shared with src.
    name_texts/desc_texts/cat_texts: optional {lang_index: text} overrides;
    the other languages get the source text. models (list of name hashes) /
    icon (name hash) give the clone its own ObjDefinition::ResData, keyed
    dst, so it draws different art from the source. price replaces the
    source's catalog price."""
    used = {db.u32(db.inst("ObjDefinition", i) + GUID_OFS)
            for i in range(db.tinfo("ObjDefinition")[2])}
    si = db.index("ResFile", src)
    rf_src = db.inst("ResFile", si)

    # 1. ObjDefinitions (typed array, appended at its end)
    n_objd, first = db.array(db.u32(rf_src + OBJD_FIELD))
    src_objds = [db.u32(first + 4 * k) for k in range(n_objd)]
    od_data, _, _, od_size = db.tinfo("ObjDefinition")
    src_idx = [(a - od_data) // od_size for a in src_objds]
    new_objd_idx = []
    for k, i in enumerate(src_idx):
        g = guid + k
        if g in used:
            raise DBError(f"GUID {g:#x} already used")
        a = db.copy_instance("ObjDefinition", i)
        db.set_u32(a + GUID_OFS, g)
        new_objd_idx.append(db.tinfo("ObjDefinition")[2] - 1)

    # 1a. price: set on every tile that has one (multi-tile objects keep it
    # on the master ObjDefinition only)
    if price is not None:
        for i in new_objd_idx:
            a = db.inst("ObjDefinition", i)
            if struct.unpack_from("<H", db.b0, a + PRICE_OFS)[0]:
                struct.pack_into("<H", db.b0, a + PRICE_OFS, price)

    # 1b. own art: a ResData copy with new model list / icon / character for
    # each distinct ResData of the tiles that draw (in tile order; most
    # objects have one, double beds two). The other tiles have none.
    if resdatas is None and (models is not None or icon is not None or character is not None):
        resdatas = [{"models": models, "icon": icon, "character": character}]
    if resdatas:
        # indices, not addresses: each copy inserts its key into the key
        # table, which lies before the ResData array and shifts it
        rd_data, _, _, rd_size = db.tinfo("ObjDefinition::ResData")
        olds = {}  # old ResData index -> ObjDefinition indices using it, in tile order
        for i in new_objd_idx:
            r = db.u32(db.inst("ObjDefinition", i) + OBJD_RESDATA)
            if r:
                olds.setdefault((r - rd_data) // rd_size, []).append(i)
        if len(olds) < len(resdatas):
            raise DBError(f"{src!r} has {len(olds)} ResData, {len(resdatas)} given")
        for k, ((old_i, users), spec) in enumerate(zip(olds.items(), resdatas)):
            # keys must sort last: dst, dst_1, ... (digits sort before letters)
            db.copy_instance("ObjDefinition::ResData", old_i,
                             key=dst if k == 0 else f"{dst}_{k}")
            rd_new_i = db.tinfo("ObjDefinition::ResData")[2] - 1
            if spec.get("models") is not None:
                # one 32-byte group per graphic state; the count is in groups
                ms = list(spec["models"])
                ms += [0] * (-len(ms) % 8)
                p = db.add_array(struct.pack(f"<{len(ms)}I", *ms), 32)
                db.set_ptr(db.inst("ObjDefinition::ResData", rd_new_i) + RESDATA_MODELS, p)
            if spec.get("icon") is not None:
                db.set_u32(db.inst("ObjDefinition::ResData", rd_new_i) + RESDATA_ICON, spec["icon"])
            if spec.get("character") is not None:
                db.set_u32(db.inst("ObjDefinition::ResData", rd_new_i) + RESDATA_CHARACTER, spec["character"])
            for i in users:
                db.set_ptr(db.inst("ObjDefinition", i) + OBJD_RESDATA,
                           db.inst("ObjDefinition::ResData", rd_new_i))

    # 2. ResFile entry (key must sort last)
    si = db.index("ResFile", src)
    rf_new = db.copy_instance("ResFile", si, key=dst)
    rf_new_i = db.tinfo("ResFile")[2] - 1
    rf_src = db.inst("ResFile", si)

    # 3. heap: ObjDefinition list
    objd_ptrs = [db.inst("ObjDefinition", i) for i in new_objd_idx]
    p = db.add_array(struct.pack(f"<{len(objd_ptrs)}I", *objd_ptrs), 4,
                     [4 * k for k in range(len(objd_ptrs))])
    rf_new = db.inst("ResFile", rf_new_i)
    db.set_ptr(rf_new + OBJD_FIELD, p)
    db.set_u32(rf_new + HASH_FIELD, name_hash(dst))

    # 4. heap: catalog strings with fresh slots
    n_ct, ct = db.array(db.u32(rf_src + CTSS_FIELD))
    elems = bytearray()
    rel = []
    for e in range(n_ct):
        rec = bytearray(db.b0[ct + 16 * e:ct + 16 * e + 16])
        for f in (4, 8, 12):
            a = ct + 16 * e + f
            if a not in db.ptrs:
                continue
            k = db.string_slot(db.u32(a))
            texts = [lang.text(k) for lang in db.langs]
            over = {4: name_texts, 8: desc_texts, 12: cat_texts}.get(f) if e == 0 else None
            for li, t in (over or {}).items():
                texts[li] = t
            nk = db.add_text(texts)
            struct.pack_into("<I", rec, f, db.slot_addr(nk))
            rel.append(16 * e + f)
        elems += rec
    p = db.add_array(bytes(elems), 16, rel)
    rf_new = db.inst("ResFile", rf_new_i)
    db.set_ptr(rf_new + CTSS_FIELD, p)
    return rf_new_i, new_objd_idx


# -- CLI ---------------------------------------------------------------------

def load_record(path):
    p = Path(path)
    data = p.read_bytes()
    if p.suffix.lower() == ".arc":
        sys.path.insert(0, str(Path(__file__).parent))
        import arc
        a = arc.Arc(data)
        e = a.find("SimsObjects")
        if e is None:
            raise DBError("no SimsObjects record")
        return a.payload(e)
    return data


def cmd_info(args):
    db = SimsObjects(load_record(args.src))
    print(f"block 0: {len(db.b0):#x} bytes, {len(db.ptrs)} pointers, "
          f"{db.langs[0].nslots} string slots, unk {db.u32(0xC):#x}")
    for t in db.types:
        data, keys, count, size = db.tinfo(t)
        print(f"  {t:38s} n={count:5d} size={size:#06x} data@{data:#x} keys@{keys:#x}")


def cmd_roundtrip(args):
    rec = load_record(args.src)
    out = SimsObjects(rec).serialize()
    print("byte-identical" if out == rec else f"DIFFERENT ({len(out)} vs {len(rec)} bytes)")
    if out != rec:
        sys.exit(1)


def cmd_show(args):
    db = SimsObjects(load_record(args.src))
    i = db.index("ResFile", args.name)
    rf = db.inst("ResFile", i)
    print(f"ResFile[{i}] {args.name} @{rf:#x} hash {db.u32(rf + HASH_FIELD):#x}")
    n, first = db.array(db.u32(rf + OBJD_FIELD))
    od_data, _, _, od_size = db.tinfo("ObjDefinition")
    for k in range(n):
        a = db.u32(first + 4 * k)
        u16 = struct.unpack_from("<98H", db.b0, a)
        print(f"  ObjDefinition[{(a - od_data) // od_size}] GUID {db.u32(a + GUID_OFS):#010x} "
              f"price {u16[18]}")
    n, ct = db.array(db.u32(rf + CTSS_FIELD))
    li = LANGS.index(args.lang)
    for e in range(n):
        for f, what in ((4, "name"), (8, "desc"), (12, "category")):
            a = ct + 16 * e + f
            if a in db.ptrs:
                k = db.string_slot(db.u32(a))
                print(f"  {what:8s} slot {k}: {db.langs[li].text(k)}")


def cmd_clone(args):
    src_path = Path(args.arc)
    sys.path.insert(0, str(Path(__file__).parent))
    import arc
    a = arc.load(src_path)
    db = SimsObjects(a.payload(a.find("SimsObjects")))
    es = LANGS.index("es")
    names = {es: args.name_es} if args.name_es else None
    descs = {es: args.desc_es} if args.desc_es else None
    rfi, objds = clone_object(db, args.src, args.dst, int(args.guid, 0), names, descs)
    a.put("SimsObjects", db.serialize())
    Path(args.out).write_bytes(a.rebuild())
    print(f"ResFile[{rfi}] {args.dst}, ObjDefinition {objds} -> {args.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info", help="summary of the database (quickdat.arc or extracted record)")
    s.add_argument("src")
    s.set_defaults(fn=cmd_info)
    s = sub.add_parser("roundtrip", help="prove parse+serialize is byte-identical")
    s.add_argument("src")
    s.set_defaults(fn=cmd_roundtrip)
    s = sub.add_parser("show", help="one object's definitions and catalog strings")
    s.add_argument("src")
    s.add_argument("name")
    s.add_argument("--lang", default="es", choices=LANGS)
    s.set_defaults(fn=cmd_show)
    s = sub.add_parser("clone", help="clone an object inside quickdat.arc")
    s.add_argument("arc")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--guid", required=True)
    s.add_argument("--name-es")
    s.add_argument("--desc-es")
    s.add_argument("-o", "--out", required=True)
    s.set_defaults(fn=cmd_clone)
    args = p.parse_args()
    try:
        args.fn(args)
    except DBError as err:
        print(f"error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
