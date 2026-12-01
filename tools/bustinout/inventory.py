"""Inventory of BO ResFiles vs Sims 2 / Urbz / Urbz port. Writes inv.json."""
import sys, struct, collections, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from bodb import *
import bomodl, modl
G = {"bo": (BO, 6, 0x14, 0x18), "s2": (S2, so.LANGS.index("es"), 0x1C, 0x20), "ur": (UR, so.LANGS.index("es"), 0x1C, 0x20)}
man = json.load(open(r"X:/projects/sims2-pc/sims2-recomp/tools/ports/urbz.json", encoding="utf-8"))
ported_models = {o["model"].lower() for o in man["objects"]}
ported_rf = {o.get("urbz", o["model"]).lower() for o in man["objects"]}
def info(g):
    d, es, icon_o, char_o = G[g]
    db = load(d)
    nm = {}
    for f in ("models", "animatio", "characte"):
        for e in arc.load(d / (f + ".arc")).entries: nm.setdefault(e.hash, (f, e.name))
    out = {}
    for i in range(db.tinfo("ResFile")[2]):
        k = db.key("ResFile", i)
        rf = db.inst("ResFile", i)
        n, first = db.array(db.u32(rf)) if rf in db.ptrs else (0, 0)
        if n > 64: n = 0
        try:
            t = so.catalog_texts(db, k); name, desc = t[0][es], t[1][es]; cat = t[2][es]
        except Exception: name = desc = cat = ""
        price = 0; ff = 0; parts = []; models = []; states = None; anims = set(); char = 0
        for j in range(n):
            if (first + 4 * j) not in db.ptrs: continue
            a = db.u32(first + 4 * j); hw = struct.unpack_from("<100H", db.b0, a)
            price = max(price, hw[18]); ff |= hw[40]
            rd = db.u32(a + 0xC0) if (a + 0xC0) in db.ptrs else 0
            parts.append(f"{hw[11]:x}{'*' if rd else ''}")
            if rd:
                p = db.u32(rd) if rd in db.ptrs else 0; cnt = db.u32(p - 4) if p else 0
                if char == 0: char = db.u32(rd + char_o)
                ks = []
                if p + 32 * cnt > len(db.b0) or cnt > 64: cnt = 0
                for q in range(cnt):
                    w = struct.unpack_from("<8I", db.b0, p + 32 * q)
                    if w[0] in nm: models.append(nm[w[0]][1])
                    if w[2]: anims.add(nm.get(w[2], ("?", hex(w[2])))[1])
                    ks.append(w[6] if w[6] != 0xffffffff else -1)
                if states is None: states = ks
        out[k] = dict(name=name, desc=desc, cat=cat, price=price, ff=ff, layout=" ".join(parts),
                      models=sorted(set(models)), states=states or [], anims=sorted(anims),
                      char=nm.get(char, ("", ""))[1] if char else "")
    return out
R = {g: info(g) for g in G}
s2models = {e.name.lower() for e in arc.load(S2 / "models.arc").entries}
urmodels = {e.name.lower() for e in arc.load(UR / "models.arc").entries}
bm = arc.load(BO / "models.arc"); bmn = {e.name.lower(): e for e in bm.entries}
for k, o in R["bo"].items():
    o["in_s2_rf"] = k in R["s2"]; o["in_ur_rf"] = k in R["ur"]
    ml = [m.lower() for m in o["models"]]
    o["models_in_s2"] = sum(m in s2models for m in ml); o["models_in_ur"] = sum(m in urmodels for m in ml)
    o["ported"] = k.lower() in ported_rf or any(m in ported_models for m in ml)
    js = set()
    for m in ml:
        if m in bmn:
            try: js |= modl.joints(bomodl.to_s2(bomodl.split(bm.payload(bmn[m]))[1])[0])
            except Exception: pass
    o["maxjoint"] = max(js) if js else 0
json.dump(R, open("inv.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print({g: len(R[g]) for g in R})
