#!/usr/bin/env python3
"""The locals of an Urbz district as a Sims 2 family living on its lot (docs/estudio-urbz-mapas.md,
"Hito 4").

The global section of the save (type 1) keeps the people as chunks: NBRS (one chunk, a record per
neighbour), FAMI (one per family, chunk id = family id) and User (one per GUID, its look). For each
local of the Urbz family the converter writes, under a new GUID (some Urbz GUIDs are other characters
in Sims 2):
  - a User record in Sims 2's FEED format (sub_00184710), subversion 2, no precooked sim_ set
    (byte 0xE2 = 0), dressed with the Urbz parts the CAS port put in Sim::SimPartsS2C (hair, shoes,
    glasses, beards by model hash; tops and lower bodies baked as uzc_<urbz model>_ti / _pants ...);
  - an NBRS record copied from a Sims 2 story NPC of the same sex (needs, wants, the person data the
    Urbz save lacks) with the Urbz interests, family id (person data 0x3D), sex (0x41) and personality;
  - and one FAMI with them all, house = the lot, money from Urbz.
The engine side (hooks.cpp ResidentFamily, UrbzStoryLot, UrbzTraveller) makes the family the lot's
own and lets the player's family visit as travellers; the tree scenario_sg 0x2032 creates the locals.

Usage: python -I tools/ports/urbzsims.py <SaveGame> <Urbz DEFAULT.NGH> <out SaveGame> [district] [--data-out DIR]
       district: neon_east (default); --data-out also exports RelationshipTable and thumbnail resources
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import savegame as sg  # noqa: E402
import arc  # noqa: E402
import simsobjects as so  # noqa: E402

REPO = HERE.parent.parent
S2_DATA = REPO / "assets/DATA"
S2_QUICKDAT = S2_DATA / "quickdat.arc"
UZ_DATA = Path(r"X:/projects/urbz-pc/pal/DATA")
UZ_QUICKDAT = UZ_DATA / "quickdat.arc"
UZ_MODEL_NAMES = REPO / "out/hito4-re/uz_models.txt"   # arc listing of the Urbz models (name by hash)

# Urbz family id -> Sims 2 lot, new family id, first new GUID. Personality: Urbz only gives it to some
# locals (person data 2..7); the others get one from their Urbz biography, in Sims 2's CAS points
# (0-10, 25 in all): nice, active, playful, outgoing, neat.
DISTRICTS = {
    "neon_east": dict(urbz_family=0x0008, lot=17, family=0x0011, guid=0x5A5C0001, personality={
        0x2B37C328: (3, 5, 9, 8, 0),    # Venus Moonflower: "really outgoing, really like to dance ... play"
        0xB394A42F: (0, 7, 6, 5, 7),    # Sara Tonin: "I'm an evil genius ... not popular"
        0x3FAAE00A: (2, 10, 8, 4, 1),   # Professor Chewy: "energetic, insane and uncontrollable"
        0xB5FFD72B: (4, 6, 5, 9, 1),    # Loop D. Loop: "dress up ... we'll TAKE this town"
    }),
}
# Sims 2 story NPCs whose NBRS record (and v2 User of a playable Sim) is the template, by sex 0 F / 1 M
NBRS_TEMPLATE = {0: 0xB394A42F, 1: 0x3FAAE00A}
USER_TEMPLATE = {0: 0x86247D48, 1: 0x998D7296}
PD_NICE, PD_ACTIVE, PD_PLAYFUL, PD_OUTGOING, PD_NEAT = 2, 3, 5, 6, 7
PD_INTERESTS = list(range(46, 56)) + list(range(76, 80))
PD_JOB, PD_JOB_LEVEL, PD_FAMILY, PD_FEMALE = 56, 57, 0x3D, 65


# -- global section chunks ------------------------------------------------------------------------------
def global_section(d):
    o = [o for o, t, *_ in sg.sections(d) if t == 1][0]
    return o, sg.chunks_of(d, o)


def tag(t):
    return t[::-1]


class R:
    def __init__(self, b, p=0):
        self.b, self.p = b, p

    def take(self, fmt, n=1):
        v = struct.unpack_from(f"<{n}{fmt}", self.b, self.p)
        self.p += struct.calcsize(f"<{n}{fmt}")
        return v if n > 1 else v[0]

    def cstr(self):  # C string + NUL, padded to even; kept raw (the pad byte is not always 0)
        s, e = self.p, self.b.index(b"\0", self.p) + 1
        self.p = e + (e & 1)
        return self.b[s:self.p]


def parse_nbrs(b):
    """NBRS chunk (reader sub_00049010, record sub_0009DE30): [hdr 12][u32 slots] + per slot."""
    ver = struct.unpack_from("<I", b, 4)[0]
    r = R(b, 12)
    recs = []
    for _ in range(r.take("I")):
        if not r.take("I"):
            recs.append(None)
            continue
        x = dict(subver=r.take("I"), name=r.cstr(), z=r.take("I"), mode=r.take("I"))
        x["pd"] = list(r.take("h", 80)) if x["mode"] else None
        x["f1"], x["f2"] = list(r.take("f", 16)), list(r.take("f", 16))
        x["nid"], x["guid"], x["m1"] = r.take("H"), r.take("I"), r.take("i")
        x["rels"] = []
        for _ in range(r.take("I")):
            if not r.take("I"):
                x["rels"].append(None)
                continue
            other, k = r.take("I"), r.take("I")
            x["rels"].append((other, [r.take("i") for _ in range(k)]))
        if ver >= 0x5E:
            x["z2"] = r.take("I")
            x["wants"] = [r.take("H", 3) + (r.take("h"),) for _ in range(20)]
            x["act"] = list(r.take("i", 7))
        recs.append(x)
    if r.p != len(b):
        raise SystemExit(f"NBRS: parsed {r.p} of {len(b)} bytes")
    return b[:12], ver, recs


def write_nbrs(head, ver, recs):
    w = bytearray(head) + struct.pack("<I", len(recs))
    for x in recs:
        if x is None:
            w += struct.pack("<I", 0)
            continue
        w += struct.pack("<II", 1, x["subver"]) + x["name"] + struct.pack("<II", x["z"], x["mode"])
        if x["mode"]:
            w += struct.pack("<80h", *x["pd"])
        w += struct.pack("<16f", *x["f1"]) + struct.pack("<16f", *x["f2"])
        w += struct.pack("<HIi", x["nid"], x["guid"], x["m1"]) + struct.pack("<I", len(x["rels"]))
        for rel in x["rels"]:
            if rel is None:
                w += struct.pack("<I", 0)
                continue
            other, vals = rel
            w += struct.pack("<III", 1, other, len(vals)) + struct.pack(f"<{len(vals)}i", *vals)
        if ver >= 0x5E:
            w += struct.pack("<I", x["z2"])
            for t0, t1, t2, e in x["wants"]:
                w += struct.pack("<HHHh", t0, t1, t2, e)
            w += struct.pack("<7i", *x["act"])
    return bytes(w)


def parse_fami(b):
    """FAMI (sub_00092B00): [hdr 12] house, seq, money, +0x18, +0x1C, +0x30, n, GUID[n], UTF-16 name."""
    house, seq, money, f18, f1c, f30, n = struct.unpack_from("<iIiIIII", b, 12)
    return dict(house=house, seq=seq, money=money, f18=f18, f1c=f1c, f30=f30,
                members=list(struct.unpack_from(f"<{n}I", b, 40)))


def write_fami(head, f, name):
    w = bytearray(head) + struct.pack("<iIiIIII", f["house"], f["seq"], f["money"], f["f18"], f["f1c"],
                                      f["f30"], len(f["members"]))
    w += struct.pack(f"<{len(f['members'])}I", *f["members"])
    w += b"\0" * (len(w) & 1) + b"\xfe\xff" + name.encode("utf-16le") + b"\0\0"
    return bytes(w + b"\0" * (len(w) & 1))


# -- looks: Urbz User (245 bytes) -> Sims 2 FEED User -----------------------------------------------------
def urbz_user(b):
    p = b[0x93:0x9E]
    c = b[0x9E:0xA9]
    return dict(first=b[0x10:0x50].decode("utf-16le").split("\0")[0], last=b[0x50:0x90].decode("utf-16le").split("\0")[0],
                sex=b[0x90], parts=dict(zip(["glasses", "face", "hair", "upper", "decal", "lower", "shoes", "facial",
                                             "hat", "lipring", "belt"], p)),
                cols=dict(zip(["skin", "hair", "upper", "c3", "lower", "shoes", "c6", "eye", "c8", "c9", "hat"], c)),
                morph=struct.unpack_from("<13f", b, 0xAA))


# Urbz Sim::SimParts[sex] fields (24-byte elements, model first) and Sims 2 Sim::SimPartsS2C[sex] ones
UZ_FIELD = {"hair": 0x18, "hat": 0x1C, "glasses": 0x20, "facial": 0x10, "shoes": 0x0C, "upper": (0x00, 28), "lower": 0x08}
S2_FIELD = {"hair": (0x20, 40, 24), "glasses": (0x30, 24, 16), "facial": (0x00, 24, 16), "shoes": (0x18, 28, 12),
            "upper": (0x08, 68, 12), "lower": (0x14, 60, None)}     # (field, element size, colour list offset)
LOWER_KINDS = ("pants", "skirt_ln", "skirt_sr")                    # style slot 0, 1, 2 (casport LOWER_SLOT)


class Catalog:
    def __init__(self):
        a = arc.load(str(S2_QUICKDAT))
        self.C = so.SimsObjects(a.payload(a.find("CreateASim")))
        u = arc.load(str(UZ_QUICKDAT))
        self.U = so.SimsObjects(u.payload(u.find("CreateASim")))
        self.names = {}
        for line in open(UZ_MODEL_NAMES, encoding="utf-8", errors="replace"):
            f = line.split()
            if len(f) >= 4 and len(f[2]) == 8:
                try:
                    self.names[int(f[2], 16)] = f[3]
                except ValueError:
                    pass

    def _arr(self, S, typ, sex, field):
        p = S.u32(S.inst(typ, sex) + field)
        return p, (S.u32(p - 4) if p else 0)

    def urbz_model(self, sex, part, idx):
        f = UZ_FIELD[part]
        off, stride = f if isinstance(f, tuple) else (f, 24)
        p, n = self._arr(self.U, "Sim::SimParts", sex, off)
        return self.U.u32(p + idx * stride) if idx < n else 0

    def _list(self, p):
        return [self.C.u32(p + 4 * i) for i in range(self.C.u32(p - 4))] if p else []

    def find(self, sex, part, urbz_idx):
        """(Sims 2 index, number of colours, style slot) of an Urbz part, or None (none / not ported)."""
        mh = self.urbz_model(sex, part, urbz_idx)
        if not mh:
            return None
        field, size, col = S2_FIELD[part]
        p, n = self._arr(self.C, "Sim::SimPartsS2C", sex, field)
        name = self.names.get(mh)
        for i in range(n):
            e = p + i * size
            if part in ("hair", "glasses", "facial", "shoes"):
                if self.C.u32(e) == mh:
                    return i, len(self._list(self.C.u32(e + col))), 0
            elif part == "upper" and name:
                l0 = self._list(self.C.u32(e + col))
                if l0 and l0[0] in (so.name_hash(f"uzc_{name}_ti"), so.name_hash(f"uzc_{name}_ti_c0")):
                    return i, len(l0), 0
            elif part == "lower" and name:
                for slot, kind in enumerate(LOWER_KINDS):
                    l0 = self._list(self.C.u32(e + 20 + 8 * slot))
                    if l0 and l0[0] in (so.name_hash(f"uzc_{name}_{kind}"), so.name_hash(f"uzc_{name}_{kind}_c0")):
                        return i, len(l0), slot
        raise SystemExit(f"{part} {name or hex(mh)} (sex {sex}) is not in the Sims 2 catalog: run the CAS port")


def body_morph(x):  # Urbz body morph 0-4 (normal 1) -> Sims 2 0-2 (normal 1)
    return x if x <= 1 else 1 + (x - 1) / 3


def s2_user(tmpl, guid, u, cat, traits):
    """Sims 2 User (FEED, subversion 2) from a v2 template; file offsets of sub_00184710's FEED path."""
    b = bytearray(tmpl)
    struct.pack_into("<I", b, 0x0C, guid)
    struct.pack_into("<HB", b, 0x10, 0xFEED, 2)
    for off, s in ((0x13, u["first"]), (0x53, u["last"])):
        b[off:off + 64] = (s[:31].encode("utf-16le") + bytes(64))[:64]
    sex, P, Cl = u["sex"], u["parts"], u["cols"]
    look = {k: cat.find(sex, k, P[k]) for k in ("hair", "upper", "lower", "shoes", "glasses", "facial")}
    for k in ("hair", "upper", "lower", "shoes"):
        if look[k] is None:
            raise SystemExit(f"{u['first']} {u['last']}: no {k}")

    def colour(k, c):
        return min(c, look[k][1] - 1)
    if P["hat"] and cat.urbz_model(sex, "hat", P["hat"]) != cat.urbz_model(sex, "hair", P["hair"]):
        print(f"   note: {u['first']} {u['last']}'s Urbz hat is not ported; no hat")
    v = {0x93: sex, 0x94: 0, 0x95: min(Cl["skin"], 4),
         0x96: look["glasses"][0] if look["glasses"] else 0, 0x97: 0, 0x98: 0,
         0x99: look["hair"][0], 0x9A: colour("hair", Cl["hair"]), 0x9B: 0, 0x9C: 0,
         # inner top (style 0, 2: long sleeves, the only ones the baked Urbz tops have); middle and outer none
         0x9D: look["upper"][0], 0x9E: colour("upper", Cl["upper"]), 0x9F: 0, 0xA0: 2,
         0xA1: 0, 0xA2: 0, 0xA3: 0, 0xA4: 0, 0xA5: 3, 0xA6: 0, 0xA7: 0, 0xA8: 0, 0xA9: 0, 0xAA: 3,
         0xAB: look["lower"][0], 0xAC: colour("lower", Cl["lower"]), 0xAD: look["lower"][2],
         0xAE: look["shoes"][0], 0xAF: colour("shoes", Cl["shoes"]), 0xB0: 0,
         0xB1: look["facial"][0] if look["facial"] and sex == 1 else 0}
    for off in range(0xB2, 0xBF):
        v.setdefault(off, 0)
    for off, x in v.items():
        b[off] = x
    m = u["morph"]
    morphs = [body_morph((m[0] + m[1]) / 2), body_morph(m[2]), body_morph((m[3] + m[4]) / 2), 3.0, 1.0, 1.0, 1.0, 1.0]
    struct.pack_into("<8f", b, 0xBF, *morphs)
    b[0xDF:0xE3] = bytes(4)                               # tattoos, no precooked set
    nice, active, playful, outgoing, neat = traits
    b[0xE3:0xE8] = bytes((outgoing, nice, playful, neat, active))   # the User order (checked on 15 Sims)
    b[0xE8] = 0                                           # aspiration
    b[0xE9:] = bytes(len(b) - 0xE9)
    return bytes(b), look


def traits_of(pd):
    """Urbz person data personality (0-1000) -> CAS points summing 25."""
    raw = [pd[i] / 100 for i in (PD_NICE, PD_ACTIVE, PD_PLAYFUL, PD_OUTGOING, PD_NEAT)]
    s = sum(raw)
    if not s:
        return None
    t = [round(x * 25 / s) for x in raw]
    while sum(t) != 25:                                   # fix rounding on the biggest
        i = max(range(5), key=lambda k: t[k])
        t[i] += 1 if sum(t) < 25 else -1
    return tuple(min(10, x) for x in t)


def convert(save, ungh, district):
    D = DISTRICTS[district]
    o, ch = global_section(save)
    _, uch = global_section(ungh)
    by = lambda chunks, t: [(i, c, b) for i, (tg, c, b) in enumerate(chunks) if tag(tg) == t]
    users = {struct.unpack_from("<I", b, 12)[0]: b for _, _, b in by(ch, b"User")}
    new_guids = [D["guid"] + k for k in range(16)]
    if any(g in users for g in new_guids) or any(c == D["family"] for _, c, _ in by(ch, b"FAMI")):
        raise SystemExit("this save already has the district's family (or its id is taken)")
    ufam = [parse_fami(b) for _, c, b in by(uch, b"FAMI") if c == D["urbz_family"]][0]
    uusers = {struct.unpack_from("<I", b, 12)[0]: b for _, _, b in by(uch, b"User")}
    (ni, _, nb), = by(ch, b"NBRS")
    head, ver, recs = parse_nbrs(nb)
    if write_nbrs(head, ver, recs) != nb:
        raise SystemExit("NBRS round trip failed")
    _, uver, urecs = parse_nbrs(by(uch, b"NBRS")[0][2])
    unb = {x["guid"]: x for x in urecs if x}
    s2nb = {x["guid"]: x for x in recs if x}
    cat = Catalog()
    nid = max(x["nid"] for x in recs if x) + 1
    uid = max(c for _, c, _ in by(ch, b"User")) + 1
    new_users, members = [], []
    for k, ug in enumerate(ufam["members"]):
        g = D["guid"] + k
        u = urbz_user(uusers[ug])
        ur = unb[ug]
        traits = traits_of(ur["pd"]) or D["personality"].get(ug)
        if traits is None:
            raise SystemExit(f"{u['first']} {u['last']} ({ug:08X}): no personality in Urbz; add one to DISTRICTS")
        rec = dict(s2nb[NBRS_TEMPLATE[u["sex"]]])
        rec["pd"] = list(rec["pd"])
        pd = rec["pd"]
        nice, active, playful, outgoing, neat = traits
        for i, x in ((PD_NICE, nice), (PD_ACTIVE, active), (PD_PLAYFUL, playful), (PD_OUTGOING, outgoing), (PD_NEAT, neat)):
            pd[i] = 100 * x
        for i in PD_INTERESTS:
            pd[i] = 100 * max(0, min(10, ur["pd"][i]))
        pd[PD_JOB] = pd[PD_JOB_LEVEL] = 0
        pd[PD_FAMILY] = D["family"]
        pd[PD_FEMALE] = 1 if u["sex"] == 0 else 0
        rec.update(nid=nid + k, guid=g, rels=[])
        recs.append(rec)
        ub, look = s2_user(users[USER_TEMPLATE[u["sex"]]], g, u, cat, traits)
        new_users.append((b"resU", uid + k, ub))
        members.append(g)
        print(f"  {g:08X} (Urbz {ug:08X}) {u['first']} {u['last']}: neighbour {nid + k}, User {uid + k}, "
              f"traits {traits}, " + ", ".join(f"{p} {v[0]}" + (f"/{v[2]}" if p == 'lower' else "")
                                              for p, v in look.items() if v))
    fam_chunks = by(ch, b"FAMI")
    tmpl_head = [b for _, c, b in fam_chunks if c < 0x4000 and c][0][:12]
    seq = max(parse_fami(b)["seq"] for _, c, b in fam_chunks if parse_fami(b)["seq"] != 0xFFFFFFFF) + 1
    fam = dict(house=D["lot"], seq=seq, money=ufam["money"], f18=ufam["f18"], f1c=0, f30=1, members=members)
    fb = write_fami(tmpl_head, fam, f"house{D['lot']:02d}")
    if parse_fami(fb) != fam:
        raise SystemExit("FAMI round trip failed")
    out = list(ch)
    out[ni] = (out[ni][0], out[ni][1], write_nbrs(head, ver, recs))
    first_fami = fam_chunks[0][0]                         # FAMI chunks go newest (highest seq) first
    out.insert(first_fami, (ch[first_fami][0], D["family"], fb))
    out += new_users
    w = bytearray(save)
    # the global block is 0xA000 bytes at image offset 0x8000 (save layout table 0x324DF0), up to the first
    # Sim section; sg.slot_end stops at the leftovers of an older, longer write, which are not data
    end = min(s for s, *_ in sg.sections(save) if s > o)
    if end - o > 0xA000:
        raise SystemExit(f"unexpected layout: next section at {end:#x}")
    size = sg.put_section(w, o, sg.chunk_payload(out), end, chunks=len(out))
    w[-20:] = sg.signature(w)
    print(f"  family {D['family']:#06x} 'house{D['lot']:02d}' on lot {D['lot']}, seq {seq}, money {fam['money']}; "
          f"global section {size} packed bytes")
    return w


def port_relationships(data_out, ungh, district):
    """Add the district locals' localized relationship records and thumbnails to game data."""
    D = DISTRICTS[district]
    q, uq = arc.load(S2_QUICKDAT), arc.load(UZ_QUICKDAT)
    tex, utex = arc.load(S2_DATA / "textures.arc"), arc.load(UZ_DATA / "textures.arc")
    db, udb = so.SimsObjects(q.payload(q.find("urbzui"))), so.SimsObjects(uq.payload(uq.find("urbzui")))
    if len(db.langs) != len(udb.langs):
        raise SystemExit("Sims 2 and Urbz have different numbers of language tables")

    def chunks(database):
        data, _, count, size = database.tinfo("RelationshipTable")
        return {database.u32(data + i * size): i for i in range(count)}

    # The source family's member order is the same order used for the newly assigned GUIDs.
    _, section_chunks = global_section(ungh)
    source_families = [parse_fami(b) for t, c, b in section_chunks
                       if tag(t) == b"FAMI" and c == D["urbz_family"]]
    if len(source_families) != 1:
        raise SystemExit(f"Urbz DEFAULT.NGH has {len(source_families)} families for {district}")
    source_fami = source_families[0]
    members = source_fami["members"]
    source_rows, target_rows = chunks(udb), chunks(db)
    new_guids = [D["guid"] + k for k in range(len(members))]
    present = [g in target_rows for g in new_guids]
    if any(present) and not all(present):
        raise SystemExit("RelationshipTable has only some of this district's GUIDs; refusing a partial port")
    for uguid, guid in zip(members, new_guids):
        if uguid not in source_rows:
            raise SystemExit(f"Urbz RelationshipTable has no GUID {uguid:08X}")
        src = udb.inst("RelationshipTable", source_rows[uguid])
        row = struct.unpack_from("<6I", udb.b0, src)
        if row[0] != uguid:
            raise SystemExit(f"Urbz RelationshipTable row mismatch for {uguid:08X}")
        for h in row[1:3]:
            image = next((e for e in utex.entries if e.hash == h), None)
            if image is None:
                raise SystemExit(f"Urbz textures.arc has no thumbnail with hash {h:08X}")
            same_hash = next((e for e in tex.entries if e.hash == h), None)
            if same_hash is None:
                tex.put(image.name, utex.payload(image), hash=h, filetime=image.filetime)

        if all(present):
            dst = db.inst("RelationshipTable", target_rows[guid])
            if struct.unpack_from("<II", db.b0, dst + 4) != row[1:3]:
                raise SystemExit(f"RelationshipTable thumbnails for {guid:08X} do not match Urbz")
            continue

        strings = []
        for i, field in enumerate(row[3:]):
            slot = udb.string_slot(field)
            localized = [lang.text(slot) for lang in udb.langs]
            if i == 0:
                localized = [text.split("\r\n\r\n", 1)[0].split("\n\n", 1)[0].rstrip()
                             for text in localized]
            strings.append(db.add_text(localized))

        new = db.copy_instance("RelationshipTable", 0)
        db.set_u32(new, guid)
        db.set_u32(new + 4, row[1])
        db.set_u32(new + 8, row[2])
        for i, slot in enumerate(strings):
            db.set_ptr(new + 12 + 4 * i, db.slot_addr(slot))
        print(f"  RelationshipTable {guid:08X} <- Urbz {uguid:08X}: "
              f"{row[1]:08X}/{row[2]:08X}")

    if not all(present):
        q.put("urbzui", db.serialize())

    data_out.mkdir(parents=True, exist_ok=True)
    (data_out / "quickdat.arc").write_bytes(q.rebuild())
    (data_out / "textures.arc").write_bytes(tex.rebuild())
    idx = (S2_DATA / "index.ind").read_bytes()
    (data_out / "index.ind").write_bytes(arc.reindex(idx, data_out, S2_DATA))
    print(f"relationship resources -> {data_out}: quickdat.arc, textures.arc, index.ind")


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", type=Path)
    parser.add_argument("urbz_default_ngh", type=Path)
    parser.add_argument("out_save", type=Path)
    parser.add_argument("district", nargs="?", choices=DISTRICTS, default="neon_east")
    parser.add_argument("--data-out", type=Path,
                        help="also write the relationship table, thumbnails and index.ind to this directory")
    args = parser.parse_args()
    w = convert(args.save.read_bytes(), args.urbz_default_ngh.read_bytes(), args.district)
    o, ch = global_section(w)                             # read it back
    _, _, recs = parse_nbrs([b for t, _, b in ch if tag(t) == b"NBRS"][0])
    print(f"-> {args.out_save}: {len(ch)} global chunks, {len(recs)} neighbour slots; CRC "
          f"{'ok' if sg.section_crc(w, o) == struct.unpack_from('<I', w, o + 16)[0] else 'BAD'}; signature "
          f"{'ok' if sg.signature(w) == bytes(w[-20:]) else 'BAD'}")
    args.out_save.write_bytes(w)
    if args.data_out:
        port_relationships(args.data_out, args.urbz_default_ngh.read_bytes(), args.district)


if __name__ == "__main__":
    main()
