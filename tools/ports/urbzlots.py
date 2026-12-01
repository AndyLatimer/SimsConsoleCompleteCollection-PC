#!/usr/bin/env python3
"""Give the new lots 17-28 the outer environment of an Urbz district (docs/estudio-urbz-mapas.md, hito 2).

HouseData +0x24 (urbzui, quickdat.arc) names the lot's level, an ERLevel record, and the model of the
same name: the surroundings drawn outside the parcel (the parcel itself comes from the save). +0x28 is
the terrain shader. In Sims 2 a house's level and model travel inside its preload dataset housepreNN
(datasets.arc, sections "Levels" and "Models", next to their shaders and textures) as well as in the
global levels.arc / models.arc.

Urbz keeps each district's surroundings as outer_lot_<district> (its housepre01..12 load them). Per lot:

- the Urbz level record goes in unchanged: Sims 2's ERLevel reader (vtable 0x3143F8, sub_001AF020)
  switches on the version stored in the file (cases 0..6; Urbz writes 5, Sims 2 6), and the class
  table at the head of the record (EInstance, EStorable, EResource, EIStaticSubModel, ERLevel: hash,
  u16 version, u32 count) is looked up by hash, so its different order does not matter;
- the Urbz model is converted (MODL v53 -> v58) with its shaders and textures (objport.Porter._model);
- housepreNN is rebuilt from housepre16 (the empty free-play house lot NN's save state copies) with
  lot_16's model and level replaced by the district's; housepreNNb/c stay copies (tools/ports/housepre.py);
- HouseData "house NN" gets the district's level hash and the Urbz house's terrain shader.

Usage: python -I tools/ports/urbzlots.py <S2 DATA> <URBZ DATA> <out dir> [LOT:DISTRICT ...]
<S2 DATA> is the installed data (after objport, taxi_lot14 and housepre). Default pair: 17:neon_east.
Writes levels/models/shaders/textures/datasets/quickdat.arc and index.ind to <out dir>.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import arc  # noqa: E402
import objport  # noqa: E402
import simsobjects as so  # noqa: E402

DEFAULT = [(17, "neon_east")]
TEMPLATE_LOT = 16
# Urbz HouseData house numbers of the districts (its +0x28 is the terrain shader).
URBZ_HOUSE = {"neon_east": 1, "cozmo_street": 2, "diamond_heights": 3, "south_side_bridge": 4,
              "125th_street": 5, "gasoline_row": 6, "central_station": 7, "kicktail_park": 8,
              "the_foundry": 9, "bonus_apartment_01": 10, "bonus_apartment_02": 11, "penthouse": 12}


def dtst_body(payload):
    """Sims 2 DTST record -> its name and body (what objport._dtst_entries reads)."""
    nl = struct.unpack_from("<I", payload, 12)[0]
    return payload[16:15 + nl].decode("latin1"), payload[16 + nl + 4:]


def house_field(db, n, off):
    return db.inst("HouseData", db.index("HouseData", f"house {n:02d}")) + off


def main():
    s2, ur, out = (Path(x) for x in sys.argv[1:4])
    pairs = [(int(a), b) for a, b in (s.split(":") for s in sys.argv[4:])] or DEFAULT
    out.mkdir(parents=True, exist_ok=True)
    P = objport.Porter(s2, ur)
    levels = arc.load(s2 / "levels.arc")
    ulevels = arc.load(ur / "levels.arc")
    uq = arc.load(ur / "quickdat.arc")
    udb = so.SimsObjects(uq.payload(uq.find("urbzui")))
    q = arc.load(s2 / "quickdat.arc")
    db = so.SimsObjects(q.payload(q.find("urbzui")))
    tmpl_name = f"lot_{TEMPLATE_LOT:02d}"
    tmpl = P.ds.payload(P.ds.find(f"housepre{TEMPLATE_LOT:02d}"))
    _, tmpl_body = dtst_body(tmpl)
    tmpl_entries = objport.Porter._dtst_entries(tmpl_body)

    for lot, district in pairs:
        level = f"outer_lot_{district}"
        le = ulevels.find(level)
        if le is None:
            raise SystemExit(f"Urbz has no level {level}")
        lrec = ulevels.payload(le)
        entries, notes = [], []
        mname, _ = P._model(level, entries, notes, P_TEMPLATE, "direct")
        new = objport.dedupe(entries)
        # global archives: the level, and model/shaders/textures Sims 2 lacks
        levels.put(level, lrec)
        for section, fname in objport.GLOBALS:
            g = P.g[fname]
            have = {x.hash for x in g.entries}
            for sec, rname, rec in new:
                if sec == section and objport.h(rname) not in have:
                    g.put(rname, rec)
                    have.add(objport.h(rname))
                    P.changed.add(fname)
        # housepreNN = housepre16 with lot_16's model and level swapped for the district's
        hp, swapped = [], 0
        names = {(s, n.lower()) for s, n, _ in new}
        for sec, rname, rec in tmpl_entries:
            if sec == "Models" and rname == tmpl_name:
                hp += [e for e in new if e[0] != "Models"] + [e for e in new if e[0] == "Models"]
                swapped += 1
            elif sec == "Levels":
                hp.append(("Levels", level, lrec))
                swapped += 1
            elif (sec, rname.lower()) not in names:
                hp.append((sec, rname, rec))
        if swapped != 2:
            raise SystemExit(f"housepre{TEMPLATE_LOT:02d}: lot_16 model/level not found ({swapped})")
        dname = f"housepre{lot:02d}"
        P.ds.put(dname, objport.dtst_record(dname, objport.dtst_payload(dname, hp)))
        # HouseData: level and terrain
        terrain = udb.u32(house_field(udb, URBZ_HOUSE[district], 0x28))
        db.set_u32(house_field(db, lot, 0x24), arc.name_hash(level))
        db.set_u32(house_field(db, lot, 0x28), terrain)
        print(f"lot {lot}: {level} (model {mname}, level {len(lrec)} bytes, terrain {terrain:#x}); "
              f"{dname} {len(hp)} entries")
        for n in notes:
            print(f"    {n}")

    q.put("urbzui", db.serialize())
    (out / "levels.arc").write_bytes(levels.rebuild())
    (out / "quickdat.arc").write_bytes(q.rebuild())
    for fname in sorted(P.changed - {"quickdat.arc", "edithtre.arc"}):
        (out / fname).write_bytes(P.g[fname].rebuild() if fname in P.g else P.ds.rebuild())
    idx = (s2 / "index.ind").read_bytes()
    (out / "index.ind").write_bytes(arc.reindex(idx, out, s2))
    print(f"written to {out}: levels.arc, quickdat.arc, {', '.join(sorted(P.changed - {'quickdat.arc', 'edithtre.arc'}))}, index.ind")


P_TEMPLATE = "art_wall_painting_plumbobwarhol"   # urbz.json defaults: fallback for shaders that do not convert

if __name__ == "__main__":
    main()
