#!/usr/bin/env python3
"""Always offer extra lots (now 15-16, the empty free-play houses, and 17, the first Urbz district lot; 13-14 have families) in the story-mode taxi menu
(docs/estudio-solar-nuevo.md).

The taxi's destination list is built by BHAV 0x2001 "Interaction - Leave Lot TEST" of vehicle_sg:
for Local[0] = 1..12 it skips the current lot (Global[10]), tests the lot unlock (prim 0x38,
category 2) and adds a menu entry with prim 0x32, the lot number in StackObjID[0]/Temp[0]; the
chosen entry runs "Interaction - Leave Lot" (0x2002) with that number as Param[0].

The tree exists twice: in edithtre.arc (record vehicle_sg) and in datasets.arc inside the
mainmenu dataset, which preloads object trees and is the copy the game runs. This patch keeps
the tree's size (15 instructions), so both copies are rewritten in place:

    3  Local[0] := 0            T 8  -> 4      (Local[1] only fed the final TRUE/TRUE test)
    4  Local[0] ++< 13          13   -> LAST+1 (loop 1..LAST)
    12 Global[10] == Local[0]   F 13 -> 2      (not the current lot: go to the new test)
    2  Local[0] >= FIRST        new: T -> 6 (add the entry, no unlock test), F -> 13 (unlock test)
    5  prim 0x32 (add entry)    T 2  -> 4      (next lot)

Lots FIRST..LAST show at any point of the story; the story lots 1..12 keep their unlock test.
An earlier variant (only lot 14) is recognised and replaced in place.

Usage: python -I tools/ports/taxi_lot14.py <edithtre.arc> <datasets.arc> <index dir> <out dir>
Writes <out>/edithtre.arc, <out>/datasets.arc, <out>/quickdat.arc (taxi names, HOUSE_NAMES; read
from beside edithtre.arc) and <out>/index.ind (rebuilt against <out> first, then <index dir>).
"""
import importlib.util
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arcmod", HERE.parent / "arc.py")
arc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arc)
spec = importlib.util.spec_from_file_location("simsobjects", HERE.parent / "simsobjects.py")
so = importlib.util.module_from_spec(spec)
spec.loader.exec_module(so)

# Taxi menu names (HouseData field 0 of urbzui, the house's address in the free-play screen)
# of the free-play houses the taxi offers in story mode; the story lots have one-line names
HOUSE_NAMES = {15: {"es": "Mi casa"}, 17: {"es": "Urbz (prueba)"}}
# HouseData +0x24 (level: the lot record with its parcel) and +0x28 (terrain shader) of new lots.
# Houses 17-26 point at outer_lot_freeplay_03, an outer environment with no lot record, and
# terrain_freeplay_3: loading lot 17 with them never ends (log 123). Until each Urbz district has
# its own level (milestone 2) they use lot 16's.
HOUSE_LEVELS = {17: ("lot_16", "floor_grass_green")}

ORIGINAL = bytes.fromhex(
    "02800f00000002000f000000"
    "0200ff014a00030000081207" "02000afd0000040000050a22" "020004fd0100010000051907"
    "020008fd0000000000051907" "02000c0900000d00000b1907" "320002fd2e01000001000000"
    "020007fd0000000000050a19" "020005fd0000000000050819" "020004fd0100000000051907"
    "0200fefe0100010000021907" "02000bfd0000000000050a18" "0200ff0e0000000000020a07"
    "0200040d0a00000000020619" "380006040000000000190302" "2a2003ffffffffffffffffff")


FIRST, LAST = 15, 17                                             # lots always offered
# (lots 17-28 are real save lots: src/game_pal/hooks.cpp, namespaces lots28 and housekeys)


def patched(first=FIRST, last=LAST):
    """Loop lots 1..last; lots >= first are offered with no unlock test."""
    d = bytearray(ORIGINAL)
    ins = lambda k: 12 + 12 * k
    d[ins(3) + 2] = 4                                              # Local[0] := 0 -> loop
    struct.pack_into("<H", d, ins(4) + 6, last + 1)                # ++< 13 -> ++< last+1
    d[ins(12) + 3] = 2                                             # not current lot -> new test
    op = 2 if first == last else 14                                # == or >=
    d[ins(2):ins(2) + 12] = struct.pack("<HBBHHBBBB", 2, 6, 13, 0, first, 0, op, 0x19, 7)
    d[ins(5) + 2] = 4                                              # after adding -> next lot
    return bytes(d)


PATCHED = patched()
OLDER = [patched(14, 14), patched(13, 16), patched(15, 16), patched(15, 17)]                                        # earlier variants, replaced in place


def patch_bytes(blob, where):
    if blob.count(PATCHED) == 1:
        print(f"  {where}: already patched")
        return blob
    for old in [ORIGINAL] + OLDER:
        if blob.count(old) == 1:
            print(f"  {where}: patched")
            return blob.replace(old, PATCHED)
    raise SystemExit(f"{where}: tree not found")


def patch_arc(path, name, out):
    a = arc.load(path)
    e = a.find(name)
    p = patch_bytes(a.payload(e), f"{path.name}:{name}")
    a.put(name, p)                                                 # same size: offsets kept
    out.write_bytes(a.rebuild())


def rename_houses(quickdat, out):
    """HOUSE_NAMES into urbzui's HouseData (a new string slot per renamed house)."""
    a = arc.load(quickdat)
    db = so.SimsObjects(a.payload(a.find("urbzui")))
    for house, texts in HOUSE_NAMES.items():
        field = db.inst("HouseData", db.index("HouseData", f"house {house:02d}"))
        k = db.string_slot(db.u32(field))
        old = [lang.text(k) for lang in db.langs]
        new = list(old)
        for lang, t in texts.items():
            new[so.LANGS.index(lang)] = t
        if new == old:
            print(f"  house {house}: already named")
            continue
        db.set_u32(field, db.slot_addr(db.add_text(new)))
        print(f"  house {house}: {texts}")
    for house, (level, terrain) in HOUSE_LEVELS.items():
        rec = db.inst("HouseData", db.index("HouseData", f"house {house:02d}"))
        db.set_u32(rec + 0x24, arc.name_hash(level))
        db.set_u32(rec + 0x28, arc.name_hash(terrain))
        print(f"  house {house}: level {level}, terrain {terrain}")
    a.put("urbzui", db.serialize())
    out.write_bytes(a.rebuild())


def main():
    edith, datasets, index_dir, out = (Path(x) for x in sys.argv[1:5])
    out.mkdir(parents=True, exist_ok=True)
    patch_arc(edith, "vehicle_sg", out / "edithtre.arc")
    patch_arc(datasets, "mainmenu", out / "datasets.arc")
    rename_houses(edith.parent / "quickdat.arc", out / "quickdat.arc")
    idx = (index_dir / "index.ind").read_bytes()
    new_idx = arc.reindex(idx, str(out), str(index_dir))
    (out / "index.ind").write_bytes(new_idx)
    print(f"index.ind -> {out / 'index.ind'} (changed: {new_idx != idx})")


if __name__ == "__main__":
    main()
