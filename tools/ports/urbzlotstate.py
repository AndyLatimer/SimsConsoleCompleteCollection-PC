#!/usr/bin/env python3
"""Give a new lot (17-28) the ground plan of its Urbz district (docs/estudio-urbz-mapas.md, hito 3, paso 1).

The Urbz starting lots are DEFAULT.NGH type-3 sections at 0x14000 + 0x10000*(house-1), no prefix, the
same five chunks as a Sims 2 lot (lotstate.py): Arry 11 (floor, 1 byte per tile), Arry 12 (walls,
8 bytes per tile: segments, flags, two bytes the engine shares, four wallpapers), Arry 8 (tile flags),
objt, ObjM. Step 1 takes the three grids from Urbz and keeps the lot's own Sims 2 objects (taxi, car
column, mailbox, controllers), because ObjM has one version for every object in it (Urbz 0x5B, Sims 2
0x61) and the taxi only exists as a 0x61 instance. The Urbz objects come in step 2.
- Arry headers are [0][w][h][element size][1] then a byte RLE: u16 n, bit 15 = repeat the next byte
  n times (pad to 2), else n literal bytes (pad to even). Decoded, remapped, re-encoded.
- Floors and wallpapers are indices into SimsTiles FloorTile / WallTile (0 = none, 255 on a floor =
  a tile split by a diagonal wall). Urbz index -> Sims 2 index by the tile's texture hash (FloorTile
  +0xC, WallTile +0x8); a tile with no match is an error (ported tiles keep their Urbz hash).
- The lot's objects keep their bits except the position prefix (footprint minY minX maxY maxX, x, y;
  16 units per tile). An object whose GUID the Urbz lot also has goes where Urbz had it; the others
  go where PLACE says or stay put; every placed object must end up on the grid, outside the Urbz
  buildings' walls.
- The save section keeps its Sims 2 header (sub_000A67D0 only loads section versions 7 and 8; Urbz
  wrote 6).

Usage: python -I tools/ports/urbzlotstate.py <SaveGame> <Urbz DEFAULT.NGH> <S2 DATA> <Urbz DATA>
          <out SaveGame> [LOT:HOUSE] [step1|step2[:limit[:offset]]]
           (default 17:1, Neon East, step1)
"""
import struct
import sys
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import arc  # noqa: E402
import lotstate as ls  # noqa: E402
import objm  # noqa: E402
import savegame as sg  # noqa: E402
import simsobjects as so  # noqa: E402

ARRY = 0x41727279
URBZ_LOT0, URBZ_LOT_STRIDE = 0x14000, 0x10000
RUN_MIN = 8                     # the game's encoder keeps shorter runs literal; its reader takes either

# Objects to put somewhere else than the Urbz lot's copy of their GUID or their old place, per Urbz
# house: {object id in the save lot: ("at", x, y) in tiles | ("by", dx, dy)}. Neon East: the car column
# and the taxi stay on the x = 2 sidewalk (x = 1 and 3 have Urbz street furniture; the car's side piece
# at x = 4.5 is outside, against the west building's wall); mailbox and outdoor trashcan join them
# there. The second walk-by marker (0x81E6BEF9) goes to an open sidewalk tile.
# In Cozmo Street, taxi marker 70 shifts past the Urbz street prop at (2, 31).
PLACE = {
    1: {7: ("at", 2.5, 23.5), 23: ("at", 2.5, 9.5), 2: ("at", 2.5, 34.5)},
    2: {2: ("at", 2.5, 48.5), 70: ("at", 2.5, 32.5)},
}


# ---------------------------------------------------------------- grids
def arry_decode(c):
    _, w, h, es, _ = struct.unpack_from("<5I", c, 0)
    o, out = 20, bytearray()
    while len(out) < w * h * es:
        n = struct.unpack_from("<H", c, o)[0]
        o += 2
        if n & 0x8000:
            out += bytes([c[o]]) * (n & 0x7FFF)
            o += 2
        else:
            out += c[o:o + n]
            o += n + (n & 1)
    if len(out) != w * h * es or o != len(c):
        raise SystemExit(f"Arry: {len(out)} bytes for {w}x{h}x{es}, {o} of {len(c)} read")
    return (w, h, es), bytes(out)


def arry_encode(head, g):
    out, lit, i = bytearray(head[:20]), bytearray(), 0

    def flush():
        if lit:
            out.extend(struct.pack("<H", len(lit)) + lit + bytes(len(lit) & 1))
            lit.clear()
    while i < len(g):
        j = i
        while j < len(g) and g[j] == g[i] and j - i < 0x7FFF:
            j += 1
        if j - i >= RUN_MIN:
            flush()
            out.extend(struct.pack("<H", 0x8000 | (j - i)) + bytes([g[i], 0]))
        else:
            lit.extend(g[i:j])
            if len(lit) >= 0x7000:
                flush()
        i = j
    flush()
    return bytes(out)


def outdoors(walls, w, h):
    """Tiles reachable from the lot's corner without crossing a wall. A wall is kept on both tiles it
    separates (segment bits of Arry 12 byte 0: 1 = north edge, 2 = west, 4 = south, 8 = east); a
    tile with any higher bit (a diagonal wall) is not entered."""
    seg = [walls[i * 8] for i in range(w * h)]
    todo, seen = [(0, 0)], {(0, 0)}
    steps = ((1, 0, 8, 2), (-1, 0, 2, 8), (0, 1, 4, 1), (0, -1, 1, 4))
    while todo:
        x, y = todo.pop()
        for dx, dy, mine, theirs in steps:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in seen:
                continue
            a, b = seg[y * w + x], seg[ny * w + nx]
            if a & mine or b & theirs or b & ~0xF:
                continue
            seen.add((nx, ny))
            todo.append((nx, ny))
    return seen


def tile_map(u_data, s_data, kind, tex_ofs):
    def hashes(p):
        q = arc.load(Path(p) / "quickdat.arc")
        db = so.SimsObjects(q.payload(q.find("SimsTiles")))
        d, _, n, sz = db.tinfo(kind)
        return [db.u32(d + i * sz + tex_ofs) for i in range(n)]
    uh, sh = hashes(u_data), hashes(s_data)
    return {i: sh.index(h) for i, h in enumerate(uh) if h in sh}


# ---------------------------------------------------------------- objects
def prefix(blob):
    r = ls.BitReader(blob, 0)
    return [r.field(True) for _ in range(7)]


def move(blob, x, y):
    """Object at tile position (x, y), footprint moved with it."""
    f = prefix(blob)
    dx, dy = round(x * 16) - f[4], round(y * 16) - f[5]
    ch = {0: f[0] + dy, 1: f[1] + dx, 2: f[2] + dy, 3: f[3] + dx, 4: f[4] + dx, 5: f[5] + dy}
    nb = ls.rewrite_instance(blob, ch)
    nf = prefix(nb)
    assert nf[:6] == [ch[k] for k in range(6)], (f, nf)
    fo, _ = ls.instance_fields(blob)
    fn, _ = ls.instance_fields(nb)
    assert [v for v, *_ in fn[6:]] == [v for v, *_ in fo[6:]]
    return nb


def clone_at(base_blob, source_blob, x, y):
    """Clone the base instance and copy Urbz footprint, position and level."""
    source = prefix(source_blob)
    target = prefix(base_blob)
    source_x, source_y = source[4], source[5]
    changes = {k: v for k, v in enumerate(source)}
    if x is not None:
        dx = round(x * 16) - source_x
        dy = round(y * 16) - source_y
        for k in range(4):
            changes[k] = source[k] + (dy if k in (0, 2) else dx)
        changes[4] = round(x * 16)
        changes[5] = round(y * 16)
    nf = ls.rewrite_instance(base_blob, changes)
    parsed = prefix(nf)
    if parsed[:6] != [changes[k] for k in range(6)]:
        raise ValueError("prefix rewrite did not preserve Urbz footprint")
    return nf


def footprint_tiles(f):
    y0, x0, y1, x1 = (v / 16 for v in f[:4])
    import math
    return [(x, y) for y in range(math.floor(y0), max(math.ceil(y1), math.floor(y0) + 1))
            for x in range(math.floor(x0), max(math.ceil(x1), math.floor(x0) + 1))]


# ---------------------------------------------------------------- main
def convert(save, ungh, s_data, u_data, lot, house):
    o = URBZ_LOT0 + URBZ_LOT_STRIDE * (house - 1)
    t, h, us, cs = struct.unpack_from("<4I", ungh, o)
    if t != 3:
        raise SystemExit(f"Urbz DEFAULT.NGH {o:#x}: section type {t}")
    U = ls.Lot(sg.lzss_unpack(ungh[o + 28:o + 28 + cs], us)[0])
    so_, sp = ls.lot_payload(save, lot)
    L = ls.Lot(sp)
    if [L.ids[k] for k in range(3)] != [U.ids[k] for k in range(3)] or L.tags[:3] != (ARRY,) * 3:
        raise SystemExit("grid chunks differ in order")
    fmap = tile_map(u_data, s_data, "FloorTile", 0xC)
    wmap = tile_map(u_data, s_data, "WallTile", 0x8)

    # grids
    dims, walls = None, None
    for k in range(3):
        c = U.chunks[k]
        (w, hh, es), g = arry_decode(c)
        dims = dims or (w, hh)
        if (w, hh) != dims:
            raise SystemExit("Urbz grids differ in size")
        g = bytearray(g)
        if U.ids[k] == 11:
            for i, v in enumerate(g):
                if v not in (0, 255):
                    if v not in fmap:
                        raise SystemExit(f"Urbz floor {v} has no Sims 2 tile")
                    g[i] = fmap[v]
        elif U.ids[k] == 12:
            for i in range(len(g)):
                if i % 8 >= 4 and g[i]:
                    if g[i] not in wmap:
                        raise SystemExit(f"Urbz wallpaper {g[i]} has no Sims 2 tile")
                    g[i] = wmap[g[i]]
            walls = bytes(g)
        nc = arry_encode(c, bytes(g))
        assert arry_decode(nc) == ((w, hh, es), bytes(g))
        L.chunks[k] = nc
    w, hh = dims
    print(f"lot {lot} <- Urbz house {house}: grids {w}x{hh} (was "
          f"{'x'.join(map(str, arry_decode(ls.Lot(sp).chunks[0])[0][:2]))})")

    # objects
    ug = {tid: g for tid, g, _ in U.types}
    upos = {}
    for oid, tid, blob, _ in U.objects:
        f = prefix(blob)
        if f[4] >= 0:
            upos.setdefault(ug[tid], []).append((f[4] / 16, f[5] / 16))
    out_tiles = outdoors(walls, w, hh)
    taken = set()                                   # Urbz objects' tiles (they arrive in step 2)
    for oid, tid, blob, _ in U.objects:
        f = prefix(blob)
        if f[4] >= 0:
            taken.update(footprint_tiles(f))
    sg_ = {tid: g for tid, g, _ in L.types}
    place = PLACE.get(house, {})
    for obj in L.objects:
        oid, tid, blob, _ = obj
        f = prefix(blob)
        if f[4] < 0:
            continue                                # controllers, off the grid
        guid = sg_[tid]
        if oid in place:
            how, a, b = place[oid]
            to = (a, b) if how == "at" else (f[4] / 16 + a, f[5] / 16 + b)
            why = "PLACE"
        elif upos.get(guid):
            to, why = upos[guid].pop(0), "Urbz"
        else:
            to, why = (f[4] / 16, f[5] / 16), "kept"
        if to != (f[4] / 16, f[5] / 16):
            obj[2] = move(blob, *to)
        nf = prefix(obj[2])
        bad = []
        for x, y in footprint_tiles(nf):
            if not (0 <= x < w and 0 <= y < hh):
                bad.append("off the lot")
            elif (x, y) not in out_tiles:
                bad.append(f"tile {x},{y} is inside a building")
            elif (x, y) in taken and why != "Urbz":
                bad.append(f"Urbz object on tile {x},{y}")
        print(f"  obj {oid:4} {guid:08X} ({f[4] / 16:5.2f},{f[5] / 16:5.2f}) -> "
              f"({nf[4] / 16:5.2f},{nf[5] / 16:5.2f}) {why}" + (f"  BAD: {bad}" if bad else ""))
        if bad:
            raise SystemExit(f"object {oid} misplaced")

    new = L.build()
    check = ls.Lot(new)
    assert [x[:3] for x in check.objects] == [x[:3] for x in L.objects]
    assert check.chunks[:3] == L.chunks[:3]
    out = bytearray(save)
    size = sg.put_section(out, so_, new, sg.slot_end(save, so_))
    out[-20:] = sg.signature(out)
    print(f"lot {lot}: {len(sp)} -> {len(new)} bytes ({size} packed)")
    return bytes(out)


def resfile_guids(db, name):
    """Every piece GUID of a ResFile (multi-tile objects have one ObjDefinition per piece)."""
    try:
        i = db.index("ResFile", name)
    except so.DBError:
        return []
    rf = db.inst("ResFile", i)
    n, first = db.array(db.u32(rf + so.OBJD_FIELD))
    return [db.u32(db.u32(first + 4 * k) + so.GUID_OFS) for k in range(n)]


def pieces_by_first_guid(db):
    out = {}
    for i in range(db.tinfo("ResFile")[2]):
        g = resfile_guids(db, db.key("ResFile", i))
        if g:
            out[g[0]] = g
    return out


def bhav_heads(data, name):
    """{tree id: (arguments, locals, version)} of an object's private BHAVs (edithtre.arc)."""
    a = arc.load(data / "edithtre.arc")
    e = a.find(name)
    if e is None:
        return {}
    p, out, o = a.payload(e), {}, 0
    while (i := p.find(b"BHAV", o)) >= 0:
        o = i + 4
        if i + 88 > len(p):
            break
        cid = struct.unpack_from(">H", p, i + 8)[0]
        h = p[i + 76:i + 88]
        if h[1] == 0x80:
            out.setdefault(cid, (h[5], h[6], struct.unpack_from("<I", h, 8)[0]))
    return out


PREFIX_COPY = ("fp_miny", "fp_minx", "fp_maxy", "fp_maxx", "x", "y", "level")
OD_FROM_URBZ = (1, 5, 29)


def clone_piece(tmpl_blob, tmpl_oid, ublob, new_oid, umap, any_class=False, start=None):
    """A base instance of Sims 2 at the place of an Urbz instance, as a fresh object of this lot.

    Behaviour, locals, object data and attributes stay the template's (the clone runs the base's
    trees). Object ids are not the template lot's any more: stack frames run on the new id, slots are
    emptied (they held the template's things on the table), and the multi-tile fields (ot_*: piece
    offset from the lead piece, ot_s = the lead's id) come from Urbz with the lead's new id.
    """
    cls, f = objm.parse(tmpl_blob, 0x61, full=True)
    if cls is None:
        raise ValueError(f"template: {f}")
    ucls, uf = objm.parse(ublob, 0x5B)
    if ucls is None:
        raise ValueError(f"Urbz instance: {uf}")
    if (cls.rstrip("?"), ucls.rstrip("?")) == ("e81", "otmx"):   # Sims 2 doors e81, Urbz's otmx
        any_class = True
    if ucls.rstrip("?") != cls.rstrip("?") and not any_class:
        r = objm.try_class(ublob, 0x5B, cls.rstrip("?")) if ucls.endswith("?") else None
        if r is None:                   # an ambiguous parse (padding) may also fit the template's class
            raise ValueError(f"class {cls} vs Urbz {ucls}")
        uf = r.f
    u = {n: v for n, k, v in uf}
    for fld in f:
        n = fld[0]
        if n in PREFIX_COPY:
            fld[2] = u[n]
        elif n.startswith("fr") and n.endswith(".a"):
            if fld[2] not in (0, tmpl_oid):
                raise ValueError(f"template frame on object {fld[2]}")
            fld[2] = new_oid if fld[2] else 0
        elif n.startswith("slot") and n.endswith(".b"):
            fld[2] = 0
        elif n.startswith("lst") and n not in ("lst_x", "lst_n") and fld[2]:
            raise ValueError("template has object lists")
        elif n.startswith("ot_"):
            v = u.get(n, 0)
            if n == "ot_s" and v:
                if v not in umap:
                    raise ValueError(f"lead piece {v} not ported")
                v = umap[v]
            fld[2] = v
    # object data (SimAntics numbering, checked against Neon East): od1 direction (0/2/4/6), od5 wall
    # adjacency, od29 room come with the Urbz placement; od11 is the object's own id; od26 names the
    # object it holds (emptied like the slots). The template kept its own, so every clone faced the
    # template's way and carried another lot's id.
    if start:
        tree, nloc = start
        k = next(i for i, x in enumerate(f) if x[0] == "fr0.tree")
        f[k][2], f[k][3] = tree, None
        k = next(i for i, x in enumerate(f) if x[0] == "fr0.nloc")
        f[k][2], f[k][3] = nloc, None
        f[:] = [x for x in f if not x[0].startswith("fr0.loc[")]
        k = next(i for i, x in enumerate(f) if x[0] == "fr0.i")
        f[k:k] = [[f"fr0.loc[{j}]", "s", 0, None] for j in range(nloc)]
    od, uod = objm.object_data(f), objm.object_data(uf)
    for k in OD_FROM_URBZ:
        od[k] = uod.get(k, 0)
    od[11] = new_oid
    od[26] = 0
    objm.set_object_data(f, od)
    nb = objm.encode(f)
    chk_cls, chk = objm.parse(nb, 0x61)
    if chk_cls is None or [v for n, k, v in chk if n in PREFIX_COPY] != [u[n] for n in PREFIX_COPY]:
        raise ValueError("clone does not parse back")
    return nb


def add_ported_objects(save, ungh, s_data, u_data, lot, house, limit=0, offset=0):
    """Add Urbz models that already have a Sims 2 base clone (hito 3, paso 2).

    Each Urbz instance becomes an instance of the base object taken from a template (a lot of the
    game's own default.NGH first: never played, so no stale state; the save after that), with the
    clone's GUID for that piece, the Urbz position and new object ids (clone_piece). Multi-tile
    objects go in whole (every piece) or not at all; `limit`/`offset` count whole objects.
    """
    sq = arc.load(s_data / "quickdat.arc")
    sdb = so.SimsObjects(sq.payload(sq.find("SimsObjects")))
    uq = arc.load(u_data / "quickdat.arc")
    udb = so.SimsObjects(uq.payload(uq.find("SimsObjects")))
    manifest = json.loads((HERE / "urbz.json").read_text(encoding="utf-8"))
    clones = pieces_by_first_guid(sdb)
    mapping = {}                    # Urbz piece GUID -> (base piece GUID, clone piece GUID, base name)
    lead_only = set()
    for spec in manifest["objects"]:
        ug, bg = resfile_guids(udb, spec["model"]), resfile_guids(sdb, spec["base"])
        cg = clones.get(int(spec["guid"], 0), [])
        if ug and len(ug) == len(bg) == len(cg):
            for a, b, c in zip(ug, bg, cg):
                mapping[a] = (b, c, spec["base"])
        elif ug and spec.get("lead_only") and len(bg) == len(cg) == 1:
            # a multi-tile Urbz object on a one-tile base (hydrant, grates, bottomless dumpster): only
            # the lead piece (ot_s = 0) comes, the others only held tiles
            for a in ug:
                mapping[a] = (bg[0], cg[0], spec["base"])
                lead_only.add(a)
        elif ug and spec.get("pieces") and len(bg) == len(cg):
            # a bigger Urbz object on a smaller base (the 2x2 armoire on the 2x1 dresser): "pieces" maps
            # each kept Urbz piece GUID to a base piece index; the other Urbz pieces are left out
            for a, j in spec["pieces"].items():
                mapping[int(a, 0)] = (bg[j], cg[j], spec["base"])
    # objects with the same GUID in both games (wall lamps, toilet stalls, public sinks...): the Sims 2
    # object itself, from a Sims 2 template, at the Urbz place
    for name in manifest.get("same_guid", []):
        ug, bg = resfile_guids(udb, name), resfile_guids(sdb, name)
        if not ug or ug != bg:
            raise SystemExit(f"same_guid {name}: Urbz {ug} vs Sims 2 {bg}")
        for g in ug:
            mapping[g] = (g, g, name)

    templates = {}                  # base GUID -> (Lot, oid, blob)
    sources = []
    default_ngh = s_data.parent / "default.NGH"
    if default_ngh.exists():
        sources.append(default_ngh.read_bytes())
    sources.append(save)
    for src in sources:
        for lot_number in range(1, len(sg.lot_offsets(src)) + 1):
            try:
                _, payload = ls.lot_payload(src, lot_number)
                candidate = ls.Lot(payload)
            except Exception:
                continue
            for oid, tid, blob, _ in candidate.objects:
                guid = candidate.type_guid(tid)
                if guid in templates:
                    continue
                try:
                    if objm.parse(blob, 0x61)[0] is None:
                        continue
                except Exception:
                    continue
                templates[guid] = (candidate, oid, blob)
    # Bases no lot has (loveseat_groovy, drinkbar_contemporary): a sibling of the same family with as
    # many pieces, piece by piece. Their start trees are the family's semi-global ones (0x2000+), which
    # carry the same numbers in both games (Urbz 208 and the romantic loveseat both start in 8218).
    names = [sdb.key("ResFile", i) for i in range(sdb.tinfo("ResFile")[2])]
    sibling_of, start_of = {}, {}
    # "template": a base no lot has takes the unplayed instances of a donor with as many pieces, and
    # "start": [tree, locals] the base's own start tree when the donor's family starts elsewhere
    # (default.NGH: every scenery_* starts in 0x2001 with one local, art_* in 0x2005, rugs in 0x2006;
    # placeholder_box_* has its own 0x1000, 4 arguments, 1 local)
    for spec in manifest["objects"]:
        if "template" not in spec:
            continue
        bg, dg = resfile_guids(sdb, spec["base"]), resfile_guids(sdb, spec["template"])
        if len(bg) != len(dg):
            raise SystemExit(f"{spec['model']}: template {spec['template']} has {len(dg)} pieces, base {len(bg)}")
        for a, b in zip(bg, dg):
            if a not in templates and b in templates:
                templates[a] = templates[b]
                sibling_of[a] = (spec["template"], b)
                if spec.get("start"):
                    start_of[a] = tuple(spec["start"])
    for spec in manifest["objects"]:
        bg = resfile_guids(sdb, spec["base"])
        enough = max(1, len(bg) - 1)            # one piece of a multi-tile ResFile has no instance
        if not bg or sum(g in templates for g in bg) >= enough:
            continue
        fam = spec["base"].rsplit("_", 1)[0] + "_"
        for sib in sorted(n for n in names if n.startswith(fam) and n != spec["base"]):
            sg_ = resfile_guids(sdb, sib)
            if len(sg_) == len(bg) and sum(g in templates for g in sg_) >= enough:
                for a, b in zip(bg, sg_):
                    if a not in templates and b in templates:
                        templates[a] = templates[b]
                        sibling_of[a] = (sib, b)
                break

    o, sp = ls.lot_payload(save, lot)
    L = ls.Lot(sp)
    (lot_w, lot_h, _), _ = arry_decode(L.chunks[0])
    max_tid = max((t for t, _, _ in L.types), default=0)
    max_oid = max((x[0] for x in L.objects), default=0)
    target_by_guid = {g: tid for tid, g, _ in L.types}

    uo = URBZ_LOT0 + URBZ_LOT_STRIDE * (house - 1)
    ut, _, us, cs = struct.unpack_from("<4I", ungh, uo)
    if ut != 3:
        raise SystemExit(f"Urbz DEFAULT.NGH {uo:#x}: section type {ut}")
    U = ls.Lot(sg.lzss_unpack(ungh[uo + 28:uo + 28 + cs], us)[0])
    ug = {tid: g for tid, g, _ in U.types}

    # piece pairing: the ResFile order puts the piece without instance in different places in the two
    # games (Urbz dance machine vs Sims 2 DJ booth): lead with lead (ot_s = 0), then pieces with
    # instances in order, then the rest
    ulead = {}
    for oid, tid, blob, _ in U.objects:
        cls, f = objm.parse(blob, 0x5B)
        if cls:
            ulead.setdefault(ug[tid], objm.get(f, "ot_s", 0) == 0)

    def is_lead(g):
        cls, f = objm.parse(templates[g][2], 0x61)
        return bool(cls) and objm.get(f, "ot_s", 0) == 0

    for spec in manifest["objects"]:
        ugs, bgs = resfile_guids(udb, spec["model"]), resfile_guids(sdb, spec["base"])
        cgs = clones.get(int(spec["guid"], 0), [])
        if spec.get("lead_only") or len(ugs) < 2 or not len(ugs) == len(bgs) == len(cgs):
            continue
        if all(mapping[a][0] in templates for a in ugs if a in ulead):
            continue
        uo_ = sorted(range(len(ugs)), key=lambda i: (not ulead.get(ugs[i], False), ugs[i] not in ulead, i))
        bo_ = sorted(range(len(bgs)), key=lambda i: (not (bgs[i] in templates and is_lead(bgs[i])),
                                                     bgs[i] not in templates, i))
        for i, j in zip(uo_, bo_):
            mapping[ugs[i]] = (bgs[j], cgs[j], spec["base"])

    heads = {}

    def urbz_template_ok(blob, base_name):
        """An unplayed Urbz instance can stand for a base no Sims 2 lot has (the hotdog machine) when
        every private tree on its stack (0x1000-0x1FFF) has, in the base's Sims 2 BHAV, the frame's
        argument and local counts and the version the frame saved (fr.cb): then the Sims 2 trees run it."""
        if base_name not in heads:
            heads[base_name] = bhav_heads(s_data, base_name)
        cls, f = objm.parse(blob, 0x5B)
        if cls is None:
            return False
        d = {n: v for n, k, v in f}
        for k in range(d.get("stack_n", 0)):
            tree = d[f"fr{k}.tree"]
            if d.get(f"fr{k}.a"):
                return False
            # fr.cb differs between unplayed instances of one object (not the BHAV version); an
            # unplayed frame sits on the tree's first instruction (fr.i = 0 in every default.NGH one)
            if 0x1000 <= tree < 0x2000 and (d.get(f"fr{k}.i", 0) != 0 or heads[base_name].get(tree, ())[:2] != (
                    d[f"fr{k}.narg"], d[f"fr{k}.nloc"])):
                return False
        return d.get("stack_n", 0) > 0

    # Urbz objects grouped by lead piece (a secondary piece names its lead in ot_s)
    groups, skipped = {}, []
    for oid, tid, blob, _ in U.objects:
        uguid = ug[tid]
        if uguid not in mapping:
            continue
        cls, f = objm.parse(blob, 0x5B)
        lead = objm.get(f, "ot_s", 0) if cls else 0
        if uguid in lead_only and lead:
            continue
        groups.setdefault(lead or oid, []).append((oid, uguid, blob))
    accepted = []
    for lead in sorted(groups):
        group = sorted(groups[lead])
        why = None
        if lead not in [g[0] for g in group]:
            why = "lead piece not ported"
        for oid, uguid, blob in group:
            if why:
                break
            bguid, cguid, base_name = mapping[uguid]
            uf = prefix(blob)
            if uf[4] < 0:
                why = "off the grid"
            elif bguid not in templates and not urbz_template_ok(blob, base_name):
                why = "no base template"
            elif any(tx < 0 or ty < 0 or tx >= lot_w or ty >= lot_h
                     for tx, ty in footprint_tiles(uf)):
                why = f"footprint outside {lot_w}x{lot_h} at {uf[4] / 16:.2f},{uf[5] / 16:.2f}"
        if why:
            skipped.append((lead, mapping[group[0][1]][2], why))
        else:
            accepted.append(group)
    if limit:
        accepted = accepted[offset:offset + limit]

    umap = {}
    for group in accepted:
        for oid, _, _ in group:
            max_oid += 1
            umap[oid] = max_oid
    added, new_objects = [], []
    for group in accepted:
        try:
            blobs = []
            for oid, uguid, blob in group:
                bguid, cguid, base_name = mapping[uguid]
                tl, toid, tblob = templates.get(bguid) or (U, oid, blob)
                blobs.append((oid, uguid, bguid, cguid, tl, clone_piece(tblob, toid, blob, umap[oid], umap, uguid in lead_only,
                                                                     start_of.get(bguid))))
        except ValueError as e:
            skipped.append((group[0][0], mapping[group[0][1]][2], f"unsupported: {e}"))
            continue
        for oid, uguid, bguid, cguid, tl, nb in blobs:
            target_tid = target_by_guid.get(cguid)
            if target_tid is None:
                max_tid += 1
                target_tid = max_tid
                tg = bguid if tl is not U else uguid
                tg = sibling_of.get(bguid, (None, tg))[1]
                raw = bytearray(next(r for _, g, r in tl.types if g == tg))
                struct.pack_into("<I", raw, 0, cguid)
                struct.pack_into("<H", raw, 12, target_tid)
                L.types.append([target_tid, cguid, bytes(raw)])
                target_by_guid[cguid] = target_tid
            new_objects.append([umap[oid], target_tid, nb, 0])
            f = prefix(nb)
            added.append((oid, uguid, cguid, umap[oid], f[4] / 16, f[5] / 16))

    if not added:
        print("step 2: no ported Urbz instances were added")
        return save
    # the game writes the newest object first
    L.objects = sorted(new_objects, key=lambda x: -x[0]) + L.objects
    new = L.build()
    check = ls.Lot(new)
    for oid, tid, blob, _ in check.objects:
        if oid in umap.values() and objm.parse(blob, 0x61)[0] is None:
            raise SystemExit(f"object {oid} does not parse")
    out = bytearray(save)
    sg.put_section(out, o, new, sg.slot_end(save, o))
    out[-20:] = sg.signature(out)
    print(f"lot {lot}: step 2 added {len(added)} instances ({len(accepted)} objects)")
    for oid, uguid, cguid, noid, x, y in added:
        print(f"  Urbz {oid:3} {uguid:08X} -> Sims {cguid:08X} id {noid} at {x:.2f},{y:.2f}")
    for lead, base_name, why in skipped:
        print(f"  skipped Urbz {lead:3} {base_name}: {why}")
    return bytes(out)


def main():
    if len(sys.argv) < 6:
        raise SystemExit(__doc__)
    save, ungh = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes()
    s_data, u_data, out = Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5])
    lot, house = (int(v) for v in (sys.argv[6] if len(sys.argv) > 6 else "17:1").split(":"))
    step_arg = sys.argv[7].lower() if len(sys.argv) > 7 else "step1"
    w = convert(save, ungh, s_data, u_data, lot, house)
    if step_arg.startswith("step2"):
        parts = step_arg.split(":")
        limit = int(parts[1]) if len(parts) > 1 else 0
        offset = int(parts[2]) if len(parts) > 2 else 0
        w = add_ported_objects(w, ungh, s_data, u_data, lot, house, limit, offset)
    bad = [hex(o) for o, t, us, cs, x in sg.sections(w) if sg.section_crc(w, o) != x[0]]
    print(f"-> {out}; CRC {'ok' if not bad else bad}; signature "
          f"{'ok' if sg.signature(w) == w[-20:] else 'BAD'}")
    out.write_bytes(w)


if __name__ == "__main__":
    main()
