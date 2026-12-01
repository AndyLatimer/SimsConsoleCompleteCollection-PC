#!/usr/bin/env python3
"""ObjM object instances, field by field, for any save version (docs/estudio-urbz-mapas.md,
"Hito 3, paso 2"). Transcribed from the game's symmetric serializers (read path):

  sub_000B0290 base object (version in ebx; vcalls +0x27C prefix sub_000B01F0, +0x278 sub_000B06C0)
  sub_000B3680 saved attributes (>= 0x54)     sub_000F65B0 / sub_000F59A0 behaviour stack
  sub_000EB600 / sub_000EB920 / sub_00092E30 per-object lists
  sub_0009AB80 derived class 'OTMX' (base + 6 ints + short)
  sub_000E8150 derived class (OTMX + int list, >= 0xF)
Fields use the bit-packed encoding of lotstate.py (byte widths 2/4/6/8, shorts 5/8/13/16,
ints 6/11/21/32). People and other special classes are not handled: parse() says so.

Usage:
  python -I tools/ports/objm.py save <SaveGame> [lot ...]     check every instance of the lots
  python -I tools/ports/objm.py urbz <Urbz DEFAULT.NGH> [house ...]
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lotstate as ls  # noqa: E402
import savegame as sg  # noqa: E402

WIDTH = {"b": (2, 4, 6, 8), "s": (5, 8, 13, 16), "i": (6, 11, 21, 32)}
URBZ_LOT0, URBZ_LOT_STRIDE = 0x14000, 0x10000


class Unsupported(Exception):
    pass


class R:
    """Bit reader that records every field as (path, kind, value)."""

    def __init__(self, blob):
        self.d, self.p, self.f, self.codes = blob, 0, [], []

    def bits(self, n):
        v = 0
        for _ in range(n):
            k = self.p
            if k >> 3 >= len(self.d):
                raise EOFError
            v = (v << 1) | ((self.d[k >> 3] >> (7 - (k & 7))) & 1)
            self.p += 1
        return v

    def get(self, kind, name):
        code = None
        if not self.bits(1):
            v = 0
        else:
            code = self.bits(2)
            w = WIDTH[kind][code]
            v = self.bits(w)
            if v & (1 << (w - 1)):
                v -= 1 << w
        self.f.append((name, kind, v))
        self.codes.append(code)
        return v

    def arr(self, kind, name, n):
        return [self.get(kind, f"{name}[{k}]") for k in range(n)]


def popcount(v):
    return bin(v & 0xFFFFFFFF).count("1")


def prefix(r, ver):                                     # sub_000B01F0
    for n in ("fp_miny", "fp_minx", "fp_maxy", "fp_maxx", "x", "y"):
        r.get("i", n)
    if ver >= 0x19:
        r.get("i", "level")
    if ver < 0x2F:
        r.get("s", "pre_s_old")
    r.get("s", "pre_one")
    if ver == 0x37:
        r.get("i", "pre_i37")


def attrs(r, ver):                                      # sub_000B3680, read path
    if ver < 0x57:
        n = r.get("b", "attr_n")
        idx = range(n)
    else:                                               # >= 0x57: one bit per saved object-data field
        masks = [r.get(k, f"attr_mask{j}") & (0xFFFFFFFF if k == "i" else 0xFF) for j, k in enumerate("iib")]
        idx = [32 * j + b for j, m in enumerate(masks) for b in range(32) if m >> b & 1]
    for k in idx:
        if ver < 0x55:
            r.arr("b", f"attr{k}", 4)
        elif ver < 0x57:
            r.get("b", f"attr{k}.id")
            r.get("s", f"attr{k}.v")
        else:
            r.get("s", f"od{k}")


def frame(r, ver, k):                                   # sub_000F59A0 + callback sub_000B92A6
    if ver > 0x19:
        r.get("s", f"fr{k}.a")
    r.get("s", f"fr{k}.tree")
    r.get("s", f"fr{k}.node")
    nl = r.get("b", f"fr{k}.nloc") & 0xFF
    na = r.get("b", f"fr{k}.narg") & 0xFF
    r.arr("s", f"fr{k}.arg", na)
    r.arr("s", f"fr{k}.loc", nl)
    r.get("i", f"fr{k}.i")
    r.get("s", f"fr{k}.cb")


def stack(r, ver):                                      # sub_000F65B0
    if ver <= 0xA:
        return
    if ver < 0x19:
        raise Unsupported("stack < 0x19")
    n = r.get("i", "stack_n")
    r.get("i", "stack_size")
    for k in range(n):
        frame(r, ver, k)


def intlist(r, name):                                   # sub_00092E30
    r.arr("i", name, r.get("i", name + ".n"))


def lists(r, ver):                                      # sub_000EB600 (vcall [edi-0x94]+0x24)
    x = r.get("i", "lst_x")
    if x < 0:
        if 0x4E < ver < 0x54:
            r.get("i", "lst_old")
        n = r.get("i", "lst_n")                         # sub_000EB920
        for k in range(n):
            if r.get("i", f"lst{k}.present"):
                if ver >= 1:
                    r.get("i", f"lst{k}.h")
                intlist(r, f"lst{k}")
    else:
        for k in range(x):
            if ver >= 1:
                r.get("i", f"lstx{k}.h")
            intlist(r, f"lstx{k}")


def base(r, ver):                                       # sub_000B0290
    prefix(r, ver)
    if ver < 0x19:
        raise Unsupported("base < 0x19")
    n = r.get("s", "loc_n")
    r.arr("s", "loc", n)
    r.arr("s", "data8", 8)
    if ver < 0x53:
        raise Unsupported("attrs < 0x53")
    if ver >= 0x54:
        attrs(r, ver)
    r.get("s", "b437")
    stack(r, ver)
    if ver >= 5:
        lists(r, ver)
    if 0x42 <= ver < 0x57:
        r.get("i", "b52e")
    if ver >= 5:                                        # sub_000B06C0
        n = r.get("s", "slot_n")
        for k in range(n):
            r.get("s", f"slot{k}.a")
            r.get("s", f"slot{k}.b")
    if ver >= 0x1B:
        r.arr("s", "tail", r.get("s", "tail_n"))


def otmx(r, ver):                                       # sub_0009AB80 after base
    r.get("i", "ot_a")
    r.get("i", "ot_b")
    if ver >= 0x3A:
        r.get("i", "ot_c")
    if ver >= 0x28:
        r.arr("i", "ot_d", 3)
    r.get("s", "ot_s")


def e81(r, ver):                                        # sub_000E8150 after otmx
    if ver >= 0xF:
        r.arr("i", "e8", r.get("i", "e8.n"))


CLASSES = {"obj": (base,), "otmx": (base, otmx), "e81": (base, otmx, e81)}


def try_class(blob, ver, cls):
    r = R(blob)
    try:
        for f in CLASSES[cls]:
            f(r, ver)
        if ver >= 0x36:                                 # sub_000BD??? after vcall +0x270 (0xBD783)
            r.get("i", "objm_word")
    except EOFError:
        return None
    rest = len(blob) * 8 - r.p
    if rest < 0 or rest >= 8 or any(r.d[k >> 3] >> (7 - (k & 7)) & 1 for k in range(r.p, len(blob) * 8)):
        return None
    return r


def parse(blob, ver, full=False):
    """-> (class, fields) or (None, reason). Several fits = ambiguous (padding). full=True gives
    the editable form instead of fields: [name, kind, value, width code or None] per field."""
    fits = []
    for cls in CLASSES:
        try:
            r = try_class(blob, ver, cls)
        except Unsupported as e:
            return None, str(e)
        if r:
            fits.append((cls, [list(t) + [c] for t, c in zip(r.f, r.codes)] if full else r.f))
    if not fits:
        return None, "no class fits"
    if len(fits) > 1:
        return fits[-1][0] + "?", fits[-1][1]
    return fits[0]


# ---------------------------------------------------------------- writer
def _fits(v, w):
    return -(1 << (w - 1)) <= v < (1 << (w - 1))


def encode(fields):
    """Editable fields -> instance blob. A field keeps its width code while its value fits (so an
    unedited instance comes back bit for bit); otherwise the smallest width that holds it."""
    bits = []
    for name, kind, v, code in fields:
        if v == 0 and code is None:
            bits.append("0")
            continue
        ws = WIDTH[kind]
        if code is None or not _fits(v, ws[code]):
            code = next((k for k, w in enumerate(ws) if _fits(v, w)), None)
            if code is None:
                raise ValueError(f"{name} = {v} does not fit a {kind} field")
        bits.append("1" + format(code, "02b") + format(v & ((1 << ws[code]) - 1), f"0{ws[code]}b"))
    s = "".join(bits)
    s += "0" * (-len(s) % 8)
    return bytes(int(s[k:k + 8], 2) for k in range(0, len(s), 8))


def get(fields, name, default=None):
    return next((f[2] for f in fields if f[0] == name), default)


def set_field(fields, name, v):
    for f in fields:
        if f[0] == name:
            f[2] = v
            return
    raise KeyError(name)


def object_data(fields):
    """{index: value} of the saved object data (version >= 0x57)."""
    return {int(f[0][2:]): f[2] for f in fields if f[0].startswith("od")}


def set_object_data(fields, od):
    """Replace the saved object data with `od` ({index: value}; 0 = not saved): masks + values in
    bit order, where the attribute block was."""
    k0 = next(i for i, f in enumerate(fields) if f[0] == "attr_mask0")
    k1 = k0 + 3
    while k1 < len(fields) and fields[k1][0].startswith("od"):
        k1 += 1
    keep = {k: v for k, v in od.items() if v}
    masks = [0, 0, 0]
    for k in keep:
        if not 0 <= k < 72:
            raise ValueError(f"object data {k}")
        masks[k // 32] |= 1 << (k % 32)
    new = [["attr_mask0", "i", masks[0] - (1 << 32) if masks[0] >> 31 else masks[0], None],
           ["attr_mask1", "i", masks[1] - (1 << 32) if masks[1] >> 31 else masks[1], None],
           ["attr_mask2", "b", masks[2] - 256 if masks[2] >> 7 else masks[2], None]]
    old = {f[0]: f for f in fields[k0:k1]}
    for k in sorted(keep):
        f = old.get(f"od{k}")
        new.append([f"od{k}", "s", keep[k], f[3] if f and f[2] == keep[k] else None])
    for f in new[:3]:
        o = old[f[0]]
        if o[2] == f[2]:
            f[3] = o[3]
    fields[k0:k1] = new


def check(lot, label, names=None):
    ver = struct.unpack_from("<I", lot.chunks[lot.k_objm], 4)[0]
    tally, bad = {}, []
    for oid, tid, blob, _ in lot.objects:
        cls, f = parse(blob, ver)
        tally[cls] = tally.get(cls, 0) + 1
        if cls is None:
            bad.append((oid, tid, lot.type_guid(tid), f, len(blob)))
    print(f"{label}: ObjM {ver:#x}, {len(lot.objects)} objects, "
          + ", ".join(f"{k}={v}" for k, v in sorted(tally.items(), key=lambda t: str(t[0]))))
    for oid, tid, g, why, n in bad[:12]:
        name = names.get(g, "") if names else ""
        print(f"   id {oid} type {tid} guid {g:08X} {name} {n} bytes: {why}")
    return bad


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    mode, d = sys.argv[1], Path(sys.argv[2]).read_bytes()
    picks = [int(v) for v in sys.argv[3:]]
    if mode == "save":
        for lot in picks or range(1, len(sg.lot_offsets(d)) + 1):
            try:
                L = ls.Lot(ls.lot_payload(d, lot)[1])
            except Exception as e:                      # empty slots have no ObjM
                print(f"lot {lot}: {type(e).__name__}")
                continue
            check(L, f"lot {lot}")
    elif mode == "urbz":
        for h in picks or range(1, 13):
            o = URBZ_LOT0 + URBZ_LOT_STRIDE * (h - 1)
            t, _, us, cs = struct.unpack_from("<4I", d, o)
            check(ls.Lot(sg.lzss_unpack(d[o + 28:o + 28 + cs], us)[0]), f"urbz house {h}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
