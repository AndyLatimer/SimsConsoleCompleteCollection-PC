"""Bustin' Out tolerant SimsObjects loader.
BO: 22 descriptors, word5 = pointer base 0x500000; block0 = [->name][ntypes][ntypes x (name,data,keys,count,size)]."""
import sys, struct
sys.path.insert(0, r"X:/projects/sims2-pc/sims2-recomp/tools")
import arc, simsobjects as so
from pathlib import Path
BO = Path(r"X:/projects/bustinout-pc/upstream/pal/assets")
UR = Path(r"X:/projects/urbz-pc/pal/DATA")
S2 = Path(r"X:/projects/sims2-pc/pal/DATA")

class BODB(so.SimsObjects):
    def __init__(self, record):
        self.record = bytes(record)
        nb = struct.unpack_from("<I", record, 4)[0] // 24
        descs = [struct.unpack_from("<6I", record, i * 24) for i in range(nb)]
        self.descs = descs
        base = self.base = descs[0][5]
        o, n, fo, fn = descs[0][1:5]
        self.b0 = bytearray(record[o:o + n])
        self.ptrs = set(so.decode_fixups(record[fo:fo + fn]))
        for a in self.ptrs:
            v = struct.unpack_from("<I", self.b0, a)[0]
            struct.pack_into("<I", self.b0, a, (v - base) & 0xFFFFFFFF)
        self.langs = []
        self.lang_err = []
        for d in descs[1:]:
            o, n, fo, fn = d[1:5]
            blob = bytearray(record[o:o + n]); fx = so.decode_fixups(record[fo:fo + fn])
            for a in fx:
                v = struct.unpack_from("<I", blob, a)[0]
                struct.pack_into("<I", blob, a, (v - base) & 0xFFFFFFFF)
            try:
                self.langs.append(so.Lang(bytes(blob), fx, len(self.b0)))
                self.lang_err.append(None)
            except Exception as ex:
                self.langs.append(None); self.lang_err.append(str(ex))
        self.ntypes = self.u32(4)
        self.types = {}
        for i in range(self.ntypes):
            dd = 8 + 20 * i
            self.types[self.cstr(self.u32(dd))] = dd

def load(d):
    q = arc.load(Path(d) / "quickdat.arc")
    p = q.payload(q.find("SimsObjects"))
    try:
        return so.SimsObjects(p)
    except so.DBError:
        return BODB(p)
