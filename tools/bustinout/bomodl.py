"""Hypothesis parser for Bustin' Out MODL (record [u32 1][u16 0][name][body], body ver 0x25)."""
import sys, struct, collections
sys.path.insert(0, r"X:/projects/sims2-pc/sims2-recomp/tools")
import modl
def split(p):
    z = p.index(b"\0", 6); return p[6:z].decode("latin1"), p[z+1:]
def parse(b, light=28):
    r = modl._R(b)
    out = {"normals": [], "prims": []}
    ver = r.u32()
    n0, n1, n2, n3 = r.u32(), r.u32(), r.u32(), r.u32()
    if n0 or n1 or n2: raise modl.ModelError(f"lists {n0},{n1},{n2}")
    r.skip(n3 * light)
    r.u8()
    out["scale"] = r.f32()
    for _ in range(r.u32()):
        m = r.u32()
        for _ in range(r.u32()):
            out["prims"].append(modl._prim(r, 3, out))
    out["tail"] = len(b) - r.p
    out["ver"] = ver; out["lights"] = n3
    return out

def to_s2(b):
    """Prototype BO v37 body -> Sims 2 v58 body."""
    o = parse(b)
    r = modl._R(b); r.u32(); r.skip(16); n3 = r.u32() if False else None
    lights_n = struct.unpack_from("<I", b, 16)[0]
    rest_start = 20  # lights list body starts here
    out = bytearray(b"\0" * 4 + b"\0" * 48 + b"\0")
    out += struct.pack("<4I", 0, 0, 0, 0)
    out += struct.pack("<I", lights_n)
    pos = rest_start
    for at, nv in o["normals"]:
        out += b[pos:at]
        for i in range(nv):
            out += b[at + 3 * i:at + 3 * i + 3] + b"\x7f"
        pos = at + 3 * nv
    tail = b[pos:]
    out += tail[:-4]
    modl.parse(bytes(out), modl.S2_VERSION)
    return bytes(out), tail[-4:]
