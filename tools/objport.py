#!/usr/bin/env python3
"""Port objects' art from The Urbz (Xbox) into The Sims 2 (Xbox), in batch.

    objport.py S2_DATA URBZ_DATA MANIFEST.json -o OUT_DIR [--only NAME ...]

MANIFEST (see tools/ports/urbz.json) lists the objects:

    {"defaults": {"shader_template": ..., "icon_template": ...},
     "objects": [{"model": "art_wall_poker_dogs", "base": "art_wall_romantic_large",
                  "guid": "0x5A5A0101"}, ...]}

Per object (optional keys: "dst", default "zzz_" + model; "urbz", the Urbz
ResFile whose catalog texts and price are used, default = model; "texts",
{"es": {"name": .., "desc": .., "cat": ..}} overrides; "price"):

- the new object is a clone of the native Sims 2 object BASE (behaviour,
  catalog data, placement rules, tile layout) that draws the Urbz model;
- the Urbz model (MODL v53) is converted to v58 (tools/modl.py);
- each shader the model uses is taken from Sims 2 when one with that name
  exists, otherwise built from shader_template (a Sims 2 shader whose
  texture reference is swapped for the texture the Urbz shader uses);
- the catalog icon is the Urbz <model>_action_queue texture on a copy of
  the icon_template shader;
- textures are Urbz TXFL v8 bodies, unchanged, in v9 records (same layout);
- articulated models (primitives on joints > 0: aquariums, machines) also
  bring their character (CHRC, same name as the model) and the Urbz object
  animation o_<model> (ANIM v16 -> v18); the ResData model list becomes
  [model, 0, animation] and its +0x20 names the character;
- all of it goes into a datasets.arc DTST record named DST, like the native
  objects, and into the global models/shaders/textures.arc, where the Buy
  catalog looks icons and previews up by hash;
- SimsObjects gets the clone with its own ObjDefinition::ResData (the new
  model and icon) and the Urbz catalog name, description, category and
  price in every language.

Clones are added in sorted DST order (new SimsObjects keys must sort last),
always starting from the original Sims 2 data, so a run with the whole
manifest is the install. Writes the changed .arc files and index.ind to
OUT_DIR. Both data folders are only read.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import arc  # noqa: E402
import modl  # noqa: E402
import objclone  # noqa: E402
import simsobjects as so  # noqa: E402

DTST_NAME = 0x40
SHDR_SIZE = 228               # body of (almost) every shader in both games
SHDR_S2_FIELD12 = 0x7C910570  # 1475 of the 1477 same-name, same-size pairs
SHDR_SIG = (0, 1, 2, 28, 29, 33, 34)  # flag words (+0 +4 +8 +112 +116 +132 +136)
ANIM_FALLBACK = ("sleeping_still", "made")  # fill for object animations Urbz lacks
# Base animation suffixes the Urbz object has no state for, played with the
# Urbz animation of another suffix: (regex on the base suffix, replacement);
# the result names an Urbz animation by its suffix (see art_full's lookup).
SUFFIX_SUBST = (
    (r"clogged", "dirty"),                       # Urbz toilets do not clog
    (r"^(healthy|replant)$", "normal"),          # plants: floor ...
    (r"^(healthy|replant)$", "alive"),           # ... and counter ones
    (r"^wilted$", "dying"),
    (r"^open(_loop)?$", "inuse"),                # fridges: off / inuse
    (r"^close$", "off"),
    (r"^close$", "closed"),
    (r"^.*_nobottle$", "bottle_off"),            # drink bars: bottle_on / off
    (r"^.*(drinks?|juggle)$", "bottle_on"),
)
GLOBALS = (("Textures", "textures.arc"), ("Shaders", "shaders.arc"), ("Models", "models.arc"),
           ("Animations", "animatio.arc"), ("Characters", "characte.arc"))


def h(name):
    return zlib.crc32(name.upper().encode("latin1")) & 0xFFFFFFFF


def dedupe(entries):
    seen = set()
    return [e for e in entries if not ((e[0], e[1].lower()) in seen or seen.add((e[0], e[1].lower())))]


def dtst_payload(name, entries):
    """entries: [(section, record name, record bytes)]."""
    out = bytearray(name.encode("latin1").ljust(DTST_NAME, b"\0"))
    out += struct.pack("<I", len(entries))
    for section, rname, rec in entries:
        out += section.encode("latin1").ljust(0x20, b"\0")
        out += struct.pack("<III", h(rname), len(rec), 0)
        out += rec
    return bytes(out)


def dtst_record(name, payload):
    nb = name.encode("latin1") + b"\0"
    return struct.pack("<I4sII", 10, b"TSTD", 0xFFFFFFFF, len(nb)) + nb + struct.pack("<I", len(payload)) + payload


def hash_refs(body, table):
    """Offsets of u32 values in body that are hashes in table."""
    return [(i, struct.unpack_from("<I", body, i)[0]) for i in range(0, len(body) - 3)
            if struct.unpack_from("<I", body, i)[0] in table]


class Lib:
    """Name/hash lookup over one game's shaders.arc and textures.arc."""

    def __init__(self, data):
        self.shaders = arc.load(Path(data) / "shaders.arc")
        self.textures = arc.load(Path(data) / "textures.arc")
        self.sh = {e.hash: e for e in self.shaders.entries}
        self.tx = {e.hash: e for e in self.textures.entries}


class Porter:
    def __init__(self, s2, ur):
        self.s2, self.ur = Path(s2), Path(ur)
        self.S, self.U = Lib(s2), Lib(ur)
        self.um = arc.load(self.ur / "models.arc")
        self.ua = arc.load(self.ur / "animatio.arc")
        self.uc = arc.load(self.ur / "characte.arc")
        self.um_by_hash = {e.hash: e for e in self.um.entries}
        self.ua_by_hash = {e.hash: e for e in self.ua.entries}
        self.uc_by_hash = {e.hash: e for e in self.uc.entries}
        self.sa = arc.load(self.s2 / "animatio.arc")
        self.sa_by_hash = {e.hash: e for e in self.sa.entries}
        self.sc = arc.load(self.s2 / "characte.arc")
        self.sc_by_hash = {e.hash: e for e in self.sc.entries}
        self.q = arc.load(self.s2 / "quickdat.arc")
        self.db = so.SimsObjects(self.q.payload(self.q.find("SimsObjects")))
        uq = arc.load(self.ur / "quickdat.arc")
        self.udb = so.SimsObjects(uq.payload(uq.find("SimsObjects")))
        self.et = arc.load(self.s2 / "edithtre.arc")
        self.ds = arc.load(self.s2 / "datasets.arc")
        self.g = {fname: arc.load(self.s2 / fname) for _, fname in GLOBALS}
        self.changed = {"quickdat.arc", "edithtre.arc", "datasets.arc"}

    @staticmethod
    def _joint_names(body):
        return [m.group(1).decode("latin1")
                for m in re.finditer(rb"([A-Za-z_][A-Za-z0-9_ ()]{2,})\x00", body)]

    def _same_rig(self, schar, uchar):
        """Base (Sims 2) and Urbz characters with the same joint count and the
        animated joints (Bone*, Dummy_Bone_Root) under the same names at the
        same indices."""
        if schar not in self.sc_by_hash or uchar not in self.uc_by_hash:
            return False
        sb = modl.s2_split(self.sc.payload(self.sc_by_hash[schar]))[2]
        ub = modl.chrc_urbz_split(self.uc.payload(self.uc_by_hash[uchar]))[1]
        if struct.unpack_from("<I", sb, 0)[0] != struct.unpack_from("<I", ub, 0)[0]:
            return False
        sn, un = self._joint_names(sb), self._joint_names(ub)
        if len(sn) != len(un):
            return False
        bone = lambda n: n.startswith("Bone") or n == "Dummy_Bone_Root"
        return all((a == b) if (bone(a) or bone(b)) else True for a, b in zip(sn, un))

    def _urbz_texture(self, name, entries):
        U = self.U
        e = U.textures.find(name) or next((x for x in U.textures.entries
                                          if x.name.lower() == name.lower()), None)
        if e is None:
            raise so.DBError(f"Urbz has no texture {name!r}")
        ver, tname, body = modl.urbz_split(U.textures.payload(e))
        if ver != 8:
            raise so.DBError(f"texture {tname!r} is v{ver}, expected 8")
        entries.append(("Textures", tname, modl.s2_record("TXFL", tname, body)))
        return tname

    def _from_template(self, template, new_name, texture_name, entries):
        e = self.S.shaders.find(template)
        if e is None:
            raise so.DBError(f"Sims 2 has no shader {template!r}")
        _, _, body = modl.s2_split(self.S.shaders.payload(e))
        refs = hash_refs(body, self.S.tx)
        if len(refs) != 1:
            raise so.DBError(f"template {template!r} references {len(refs)} textures")
        body = bytearray(body)
        struct.pack_into("<I", body, refs[0][0], h(texture_name))
        entries.append(("Shaders", new_name, modl.s2_record("SHDR", new_name, bytes(body))))

    def _texture(self, th, entries):
        """Texture by name hash: Sims 2's own when it has one (the global
        textures.arc already serves that name), else the Urbz one."""
        if th in self.S.tx:
            te = self.S.tx[th]
            entries.append(("Textures", te.name, self.S.textures.payload(te)))
            return te.name
        return self._urbz_texture(self.U.tx[th].name, entries)

    def _shader_pairs(self):
        """The shaders both games have under one name, both 228 bytes:
        [(Urbz words, Sims 2 words)], indexed by flag signature."""
        if not hasattr(self, "_pairs"):
            self._pairs, self._bysig = [], {}
            for hh, ue in self.U.sh.items():
                if hh not in self.S.sh:
                    continue
                _, name, ub = modl.urbz_split(self.U.shaders.payload(ue))
                sb = modl.s2_split(self.S.shaders.payload(self.S.sh[hh]))[2]
                if len(ub) == SHDR_SIZE and len(sb) == SHDR_SIZE:
                    u, s = struct.unpack("<57I", ub), struct.unpack("<57I", sb)
                    self._bysig.setdefault(tuple(u[k] for k in SHDR_SIG), []).append(len(self._pairs))
                    self._pairs.append((u, s, name))
        return self._pairs, self._bysig

    def convert_shader(self, body):
        """Urbz SHDR v20 body -> Sims 2 v22 body (both 228 bytes).

        Maxis changed some words between the two versions depending on the
        material (flag bit 0x4000 at +4, colour 1.0 -> -1.0 at +48..+56 with
        +132/+136, ...). The pair (Urbz, Sims 2) of a shared shader whose
        Urbz body is closest to ours (same flag words, then most equal words)
        is the model: every word where its Urbz body equals ours takes its
        Sims 2 value; the rest, and every texture hash, stay ours. Checked
        leaving each of the 1477 shared pairs out: 1265 come out identical
        to Maxis's Sims 2 shader (only +12 changed: 436).
        Returns (body, name of the model shader)."""
        pairs, bysig = self._shader_pairs()
        u = struct.unpack("<57I", body)
        pool = bysig.get(tuple(u[k] for k in SHDR_SIG)) or range(len(pairs))
        un, sn, like = max((pairs[j] for j in pool), key=lambda p: sum(a == b for a, b in zip(p[0], u)))
        tex = set(self.U.tx) | set(self.S.tx)
        out = [w if (w in tex or a != w) else b for w, a, b in zip(u, un, sn)]
        if out[3] == 0:
            out[3] = SHDR_S2_FIELD12
        return struct.pack("<57I", *out), like

    def _direct_shader(self, body, sname, entries):
        """Urbz SHDR v20 -> Sims 2 v22 (convert_shader). Textures it
        references come along. Returns the model shader's name, or None."""
        if len(body) != SHDR_SIZE:
            return None
        for _, th in hash_refs(body, self.U.tx):
            self._texture(th, entries)
        body, like = self.convert_shader(body)
        entries.append(("Shaders", sname, modl.s2_record("SHDR", sname, body)))
        return like

    def _model(self, model, entries, notes, shader_template, shader_mode):
        """An Urbz model (name or name hash), converted, with its shaders and
        textures. Returns (model name, Sims 2 body)."""
        S, U = self.S, self.U
        e = self.um.find(model) if isinstance(model, str) else self.um_by_hash.get(model)
        if e is None:
            raise so.DBError(f"Urbz has no model {model!r}")
        ver, mname, body = modl.urbz_split(self.um.payload(e))
        if ver != modl.URBZ_VERSION:
            raise so.DBError(f"model {mname!r} is v{ver}")
        body = modl.urbz_to_s2(body)
        shaders = []
        for prim in modl.parse(body, modl.S2_VERSION)["prims"]:
            if prim["shader"] not in shaders:
                shaders.append(prim["shader"])
        for sh in shaders:
            if sh in S.sh:
                se = S.sh[sh]
                rec = S.shaders.payload(se)
                for _, th in hash_refs(modl.s2_split(rec)[2], S.tx):
                    te = S.tx[th]
                    entries.append(("Textures", te.name, S.textures.payload(te)))
                entries.append(("Shaders", se.name, rec))
                notes.append(f"shader {se.name}: Sims 2's own")
            elif sh in U.sh:
                _, sname, sbody = modl.urbz_split(U.shaders.payload(U.sh[sh]))
                like = shader_mode == "direct" and self._direct_shader(sbody, sname, entries)
                if like:
                    notes.append(f"shader {sname}: Urbz's, converted like {like}")
                    continue
                trefs = hash_refs(sbody, U.tx)
                if len(trefs) != 1:
                    raise so.DBError(f"Urbz shader {sname!r} references {len(trefs)} textures")
                tname = self._urbz_texture(U.tx[trefs[0][1]].name, entries)
                self._from_template(shader_template, sname, tname, entries)
                notes.append(f"shader {sname}: template + Urbz texture {tname}")
            else:
                raise so.DBError(f"shader {sh:#x} found in neither game")
        entries.append(("Models", mname, modl.s2_record("MODL", mname, body)))
        return mname, body

    def _anim(self, anim, entries):
        """An Urbz animation (name or hash) as a Sims 2 v18 record. Returns its name."""
        e = self.ua.find(anim) if isinstance(anim, str) else self.ua_by_hash.get(anim)
        if e is None:
            raise so.DBError(f"Urbz has no animation {anim!r}")
        # a name Sims 2 has too (the vending machines' shared o2a_electronics_
        # vending_kicked, ...): its own record, as for shaders, so that the
        # port's DTST does not carry a second, different animation of that name
        own = self.sa_by_hash.get(e.hash)
        if own is not None:
            entries.append(("Animations", own.name, self.sa.payload(own)))
            return own.name
        aver, aname, abody = modl.urbz_split(self.ua.payload(e))
        if aver != modl.ANIM_URBZ_VERSION:
            raise so.DBError(f"animation {aname!r} is v{aver}")
        entries.append(("Animations", aname, modl.s2_record("ANIM", aname, modl.anim_urbz_to_s2(abody))))
        return aname

    def _character(self, char, entries):
        """An Urbz character (name or hash) as a Sims 2 v9 record. Returns its name."""
        e = self.uc.find(char) if isinstance(char, str) else self.uc_by_hash.get(char)
        if e is None:
            raise so.DBError(f"Urbz has no character {char!r}")
        cname, cbody = modl.chrc_urbz_split(self.uc.payload(e))
        entries.append(("Characters", cname, modl.s2_record("CHRC", cname, cbody)))
        return cname

    def art(self, model, shader_template, icon_template, shader_mode="direct"):
        """DTST entries for an Urbz model, its shaders/textures and icon.
        Returns (entries, model name, icon name, animation name or None, notes)."""
        entries, notes = [], []
        mname, body = self._model(model, entries, notes, shader_template, shader_mode)

        # articulated models (aquariums, machines): their parts hang from
        # joints of a character (skeleton, same name as the model) posed by
        # the object animation o_<model>; the ResData model list carries it
        # as [model, 0, animation], like the native ones (flies, birdbath).
        anim = None
        if max(modl.joints(body), default=0) > 0:
            ce = self.uc.find(mname)
            if ce is None:
                raise so.DBError(f"{mname!r} uses joints but Urbz has no character for it")
            cname, cbody = modl.chrc_urbz_split(self.uc.payload(ce))
            ae = self.ua.find("o_" + mname)
            if ae is None:
                raise so.DBError(f"{mname!r} uses joints but Urbz has no animation o_{mname}")
            aver, anim, abody = modl.urbz_split(self.ua.payload(ae))
            if aver != modl.ANIM_URBZ_VERSION:
                raise so.DBError(f"animation {anim!r} is v{aver}")
            entries.append(("Animations", anim, modl.s2_record("ANIM", anim, modl.anim_urbz_to_s2(abody))))
            notes.append(f"joints {sorted(modl.joints(body))}: character {cname}, animation {anim}")

        icon = self._urbz_texture(model + "_action_queue", entries)
        self._from_template(icon_template, icon, icon, entries)
        if anim:
            entries.append(("Characters", cname, modl.s2_record("CHRC", cname, cbody)))
        return dedupe(entries), mname, icon, anim, notes

    @staticmethod
    def _drawing_resdata(db, obj):
        """Distinct ObjDefinition::ResData addresses of `obj`'s tiles, in tile order."""
        rf = db.inst("ResFile", db.index("ResFile", obj))
        n, first = db.array(db.u32(rf + so.OBJD_FIELD))
        out = []
        for k in range(n):
            rd = db.u32(db.u32(first + 4 * k) + so.OBJD_RESDATA)
            if rd and rd not in out:
                out.append(rd)
        return out

    @staticmethod
    def _resdata_list(db, rd):
        """ResData model list as words: one 32-byte group (8 words) per
        graphic state, [model, ?, animation, 0, 0, ?, state key, 0]. The
        count before the array is the number of GROUPS (checked on every
        Sims 2 and Urbz ResData: each group starts with a model). The engine
        (0x53430) finds a state by its key, word 6; bed_single_brass has 14
        states (made, unmade, getin, getout, sleeping_restless,
        sleeping_still, make, ..., keys 0-13), one per animation."""
        p = db.u32(rd + so.RESDATA_MODELS)
        if not p:
            return []
        return [db.u32(p + 4 * j) for j in range(8 * db.u32(p - 4))]

    def art_full(self, urbz, base, shader_template, icon_template, shader_mode="direct"):
        """A whole Urbz object (ResFile `urbz`) on the behaviour of the Sims 2
        object `base` of the same family: every tile that draws gets the Urbz
        art of the matching tile (models, state animations, character).

        The ResData model list is groups of 8 words, one per graphic state
        ([model, 0, animation, ...]; the behaviour picks a state by index).
        The groups follow the base (its state count and extra words); each
        takes the Urbz group of the same index, or, for a state the Urbz
        object lacks (Sims 2 beds have 'unmade', Urbz ones only 'made'), the
        Urbz animation named like the base one with the character name
        swapped (o_bed_single_brass_unmade -> o_bed_single_futon_unmade).
        All the Urbz animations o_<character>_* come along too.
        Returns (entries, [resdata spec per drawing tile], notes)."""
        entries, notes, specs = [], [], []
        urds = self._drawing_resdata(self.udb, urbz)
        srds = self._drawing_resdata(self.db, base)
        if len(urds) != len(srds):
            raise so.DBError(f"{urbz!r} draws from {len(urds)} tiles, base {base!r} from {len(srds)}")
        models_done, icon_done = set(), set()
        chars, rigs = [], []
        want_anims = set()
        for urd, srd in zip(urds, srds):
            ul = self._resdata_list(self.udb, urd)
            sl = self._resdata_list(self.db, srd)
            ug = [ul[i:i + 8] for i in range(0, len(ul), 8)] or [[0] * 8]
            sg = [sl[i:i + 8] for i in range(0, len(sl), 8)] or [[0] * 8]
            uchar = self.udb.u32(urd + so.RESDATA_CHARACTER)
            schar = self.db.u32(srd + so.RESDATA_CHARACTER)
            uname = self.uc_by_hash[uchar].name if uchar in self.uc_by_hash else None
            sname = self.sc_by_hash[schar].name if schar in self.sc_by_hash else None
            if uname and sname:
                rigs.append((sname, uname))
            sprefix = f"o_{sname}_".lower() if sname else None
            # the Urbz character's animations by suffix: o_<character>_<s>
            # (beds, hot tubs) or <character>_<s> (toilets, showers, bathtubs)
            fam = {}
            if uname:
                for pre in (f"{uname}_".lower(), f"o2a_{uname}_".lower(), f"o_{uname}_".lower()):
                    fam.update({e.name.lower()[len(pre):]: e for e in self.ua.entries
                                if e.name.lower().startswith(pre)})
                # and those its states play under other names (drinkbar_tapioca
                # plays drinkbar_biker_bottle_on), by full name
                for w in ug:
                    e = self.ua_by_hash.get(w[2]) if len(w) > 2 else None
                    if e is not None and e not in fam.values():
                        fam[e.name.lower()] = e

            def lookup(t):
                if t in fam:
                    return fam[t]
                return next((e for k, e in fam.items() if k.endswith("_" + t)), None)

            def resolve(s):
                """Urbz animation for the base suffix s, or for its stand-in
                (SUFFIX_SUBST: a Sims 2 toilet's clogged states -> dirty)."""
                if s in fam:
                    return fam[s]
                for pat, rep in SUFFIX_SUBST:
                    if re.search(pat, s):
                        e = lookup(re.sub(pat, rep, s))
                        if e is not None:
                            return e
                return None
            new = []
            for g, tmpl in enumerate(sg):
                grp = list(tmpl)
                src = ug[g] if g < len(ug) else ug[0]
                mh = src[0]
                if mh and mh not in models_done:
                    self._model(mh, entries, notes, shader_template, shader_mode)
                    models_done.add(mh)
                grp[0] = mh
                bn = self.sa_by_hash[grp[2]].name.lower() if grp[2] in self.sa_by_hash else ""
                if grp[2] and uname and sprefix and bn.startswith(sprefix):
                    # the base state's animation by suffix on the Urbz
                    # character: Urbz's own (beds: its 8 states are the
                    # first 8 of Sims 2, same names), or the fill below
                    s = bn[len(sprefix):]
                    e = resolve(s)
                    an = e.name if e else f"o_{uname}_{s}"
                    grp[2] = h(an)
                    want_anims.add(grp[2])
                    notes.append(f"state {g} (key {grp[6]:#x}): {an}{'' if e else ' (fill)'}")
                elif grp[2]:
                    ah = src[2] if g < len(ug) and len(src) > 2 and src[2] in self.ua_by_hash else None
                    how = "Urbz state"
                    if ah is None and uname and sname and grp[2] in self.sa_by_hash:
                        cand = self.sa_by_hash[grp[2]].name.lower().replace(sname.lower(), uname.lower())
                        if h(cand) in self.ua_by_hash:
                            ah, how = h(cand), "renamed from " + self.sa_by_hash[grp[2]].name
                    if ah is None and len(ug[0]) > 2 and ug[0][2] in self.ua_by_hash:
                        ah, how = ug[0][2], "Urbz state 0 (no match)"
                    if ah:
                        an = self._anim(ah, entries)
                        notes.append(f"state {g}: {an} ({how})")
                    else:
                        notes.append(f"state {g}: no animation")
                    grp[2] = ah or 0
                new += grp
            if uname:
                for e in fam.values():
                    self._anim(e.hash, entries)
                chars.append(uname)
                notes.append(f"character {uname}: {len(fam)} animations")
                # The base has graphic states the Urbz object lacks (a Sims 2
                # bed: relax, read, sleep_to_relax, wake_up, cuddle, woohoo...;
                # Urbz beds have 8), each playing its own animation. Each
                # missing suffix of the base's family is filled with an
                # animation of the same Urbz character (same skeleton):
                # sleeping_still, the covered pose Urbz's getin ends in and
                # getout starts from.
                if sname:
                    sprefix = "o_" + sname.lower() + "_"
                    want = sorted({e.name.lower()[len(sprefix):] for e in self.sa_by_hash.values()
                                   if e.name.lower().startswith(sprefix)})
                    missing = [s for s in want if resolve(s) is None]
                    # Same joint layout as the base's character (same count,
                    # and the animated joints, Bone*/Dummy_Bone_Root, at the
                    # same indices; tracks go by joint index): the base's own
                    # animation fits as it is. The single beds futon, punk,
                    # mission and industrial share bed_single_brass's sheet
                    # rig and order, and the sheet is the same mesh.
                    if missing and self._same_rig(schar, uchar):
                        for s in list(missing):
                            se = next((e for e in self.sa_by_hash.values()
                                       if e.name.lower() == sprefix + s), None)
                            if se is None:
                                continue
                            nm = f"o_{uname}_{s}"
                            body = modl.s2_split(self.sa.payload(se))[2]
                            entries.append(("Animations", nm, modl.s2_record("ANIM", nm, body)))
                            missing.remove(s)
                        notes.append(f"same rig as {sname}: its animations for the missing suffixes")
                    if missing:
                        src = next((fam[k] for k in ANIM_FALLBACK if k in fam), None)
                        if src is None and fam:
                            src = sorted(fam.values(), key=lambda e: e.name)[0]
                        if src is None:
                            raise so.DBError(f"{uname!r} lacks {missing} and has no animation to fill them")
                        body = modl.urbz_split(self.ua.payload(src))[2]
                        for s in missing:
                            nm = f"o_{uname}_{s}"
                            entries.append(("Animations", nm,
                                            modl.s2_record("ANIM", nm, modl.anim_urbz_to_s2(body))))
                        notes.append(f"filled {len(missing)} with {src.name}: {', '.join(missing)}")
            ih = self.udb.u32(urd + so.RESDATA_ICON)
            icon = None
            if ih in self.U.tx:
                icon = self.U.tx[ih].name
                if icon not in icon_done:
                    self._urbz_texture(icon, entries)
                    self._from_template(icon_template, icon, icon, entries)
                    icon_done.add(icon)
            specs.append({"models": new, "icon": h(icon) if icon else None,
                          "character": h(uname) if uname else 0})
        for c in chars:
            self._character(c, entries)
        have = {h(e[1]) for e in entries if e[0] == "Animations"}
        lost = want_anims - have
        if lost:
            raise so.DBError(f"{urbz!r}: states use animations not ported: {sorted(map(hex, lost))}")
        entries = self._order_animations(dedupe(entries), base, rigs, notes)
        return entries, specs, notes

    @staticmethod
    def _dtst_entries(body):
        """[(section, record name, record bytes)] of a DTST body, in order."""
        n = struct.unpack_from("<I", body, DTST_NAME)[0]
        p, out = DTST_NAME + 4, []
        for _ in range(n):
            sec = body[p:p + 0x20].split(b"\0")[0].decode("latin1")
            _, size, pad = struct.unpack_from("<III", body, p + 0x20)
            p += 0x2C + pad
            nl = struct.unpack_from("<I", body, p + 12)[0]
            out.append((sec, body[p + 16:p + 15 + nl].decode("latin1"), bytes(body[p:p + size])))
            p += size
        return out

    def _dtst_animations(self, obj):
        """Names in the Animations section of `obj`'s Sims 2 DTST record, in order."""
        body = modl.s2_split(self.ds.payload(self.ds.find(obj)))[2]
        return [n for s, n, _ in self._dtst_entries(body) if s == "Animations"]

    def _order_animations(self, entries, base, rigs, notes):
        """The port's Animations section in the base's order, suffix by
        suffix (o_<base character>_<s> -> o_<Urbz character>_<s>); extras go
        last. The engine plays an animation through the graphic state that
        names it (ResData groups, see _resdata_list), so the order is not
        what picks it; this only keeps the DTST laid out like the native one."""
        anims = {e[1].lower(): e for e in entries if e[0] == "Animations"}
        if not anims:
            return entries
        order = self._dtst_animations(base)
        used, ordered = set(), []
        for sname, uname in rigs:
            sp, up = f"o_{sname}_".lower(), f"o_{uname}_".lower()
            for bn in order:
                if bn.lower().startswith(sp):
                    k = up + bn.lower()[len(sp):]
                    if k in anims and k not in used:
                        ordered.append(anims[k])
                        used.add(k)
                    elif k not in anims:
                        notes.append(f"no animation for slot {bn}")
            for k in sorted(anims):
                if k.startswith(up) and k not in used:
                    ordered.append(anims[k])
                    used.add(k)
        ordered += [anims[k] for k in anims if k not in used]
        out, placed = [], False
        last_model = max((i for i, e in enumerate(entries) if e[0] == "Models"), default=-1)
        for i, e in enumerate(entries):
            if e[0] == "Animations":
                continue
            out.append(e)
            if i == last_model and not placed:
                out += ordered
                placed = True
        if not placed:
            out += ordered
        notes.append(f"animations in {base}'s order ({len(ordered)})")
        return out

    def port(self, spec, defaults):
        model = spec["model"]
        dst = spec.get("dst", "zzz_" + model)
        base = spec["base"]
        st = spec.get("shader_template", defaults.get("shader_template"))
        it = spec.get("icon_template", defaults.get("icon_template"))
        sm = spec.get("shaders", defaults.get("shaders", "direct"))
        if spec.get("full"):
            entries, resdatas, notes = self.art_full(model, base, st, it, sm)
            art = {"resdatas": resdatas}
        else:
            entries, mname, icon, anim, notes = self.art(model, st, it, sm)
            # one graphic state: the base's first group (its extra words, e.g.
            # word 5 = -1) with the Urbz model and animation
            srds = self._drawing_resdata(self.db, base)
            grp = (self._resdata_list(self.db, srds[0]) if srds else [])[:8]
            grp = (grp + [0] * 8)[:8]
            grp[0], grp[2] = h(mname), h(anim) if anim else 0
            art = {"models": grp, "icon": h(icon), "character": h(mname) if anim else None}
        record = dtst_record(dst, dtst_payload(dst, entries))

        # SimsObjects: texts and price from the Urbz object, overrides on top
        urbz = spec.get("urbz", model)
        name_t, desc_t, cat_t = so.catalog_texts(self.udb, urbz)
        for lang, over in spec.get("texts", {}).items():
            li = so.LANGS.index(lang)
            name_t[li] = over.get("name", name_t[li])
            desc_t[li] = over.get("desc", desc_t[li])
            cat_t[li] = over.get("cat", cat_t[li])
        price = spec.get("price", so.object_price(self.udb, urbz))
        if not price:
            # 0 in Urbz (community-lot props): a free object would be odd in
            # Buy mode, so it keeps the base's price unless the manifest says
            price = so.object_price(self.db, base)
            notes.append(f"Urbz price 0: base price {price}")
        rfi, objds = so.clone_object(self.db, base, dst, int(spec["guid"], 0), name_t, desc_t,
                                     cat_texts=cat_t, price=price, **art)

        # behaviour (clone of the base) and the art record
        be = self.et.find(base)
        self.et.put(dst, objclone.rename_record(self.et.payload(be), base, dst, "edithtre.arc"),
                    filetime=be.filetime)
        self.ds.put(dst, record, filetime=self.ds.find(base).filetime)
        added = {}
        for section, fname in GLOBALS:
            g = self.g[fname]
            have = {x.hash for x in g.entries}
            n = 0
            for sec, rname, rec in entries:
                if sec == section and h(rname) not in have:
                    g.put(rname, rec)
                    have.add(h(rname))
                    n += 1
            if n:
                self.changed.add(fname)
            added[fname] = n
        print(f"{dst}: base {base}, ResFile[{rfi}], ObjDefinition {objds}, {price} §, "
              f"{name_t[so.LANGS.index('es')]!r}")
        for n in notes:
            print(f"    {n}")
        print(f"    DTST {len(entries)} entries, {len(record)} bytes; global "
              + ", ".join(f"{k} +{v}" for k, v in added.items()))

    def port_tiles(self, spec):
        """Urbz floors and wallpapers into the Sims 2 build catalog.

        quickdat.arc's SimsTiles has the SimsObjects layout (same blocks,
        string tables, fixups) with keyless types FloorTile (0x18 bytes:
        +0 category, +4 name, +8 price, +0xC texture/shader name hash, +0x10,
        +0x14) and WallTile (0x14: +0 category, +4 name, +8 texture/shader
        hash, +0xC, +0x10), listed for the catalog by FloorSet / WallSet
        (one instance: count-prefixed array of tile pointers). Sims 2's
        categories 1-5 are the catalog's (0: invisible tiles and terrain,
        0x19: not in the catalog, which is where Urbz has nearly all of its;
        Sims 2 keeps 8 Urbz floors there). Maxis's Sims 2 walls kept the
        Urbz +0xC/+0x10 of the same index, floors 64/69 their +0x10: an
        Urbz tile keeps its own; it gets spec["category"] and, a floor,
        spec["floor_price"] (Sims 2's are 4-13 §, Urbz's 0-3).
        Each Urbz tile whose name hash Sims 2 has no texture or shader for,
        Urbz has a texture of that name for, and whose name is not blank is
        added, with its texture and shader
        (converted like the objects' ones) in the global arcs."""
        uq = arc.load(self.ur / "quickdat.arc")
        U = so.SimsObjects(uq.payload(uq.find("SimsTiles")))
        S = so.SimsObjects(self.q.payload(self.q.find("SimsTiles")))
        cat = spec.get("category", 1)
        entries, notes, counts, by_kind = [], [], {}, {}
        for t, setname, tex_ofs, kinds in (("FloorTile", "FloorSet", 0xC, "floors"),
                                           ("WallTile", "WallSet", 0x8, "walls")):
            if not spec.get(kinds, True):
                continue
            template = spec.get(f"{kinds}_shader_template")
            start = len(entries)
            ud, _, un, usz = U.tinfo(t)
            seen, added = set(), []
            for i in range(un):
                a = ud + i * usz
                th = U.u32(a + tex_ofs)
                # every native tile has a texture of its shader's name (the
                # catalog swatch, presumably); Urbz's wiseguy brick does not
                if (U.u32(a) == 0 or th in seen or th in self.S.sh or th in self.S.tx
                        or th not in self.U.tx):
                    continue
                texts = [lang.text(U.string_slot(U.u32(a + 4))) for lang in U.langs]
                if not texts[so.LANGS.index("en-us")].strip():
                    continue
                if th not in self.U.sh:
                    raise so.DBError(f"Urbz {t} {texts[0]!r}: no shader {th:#x}")
                seen.add(th)
                _, sname, sbody = modl.urbz_split(self.U.shaders.payload(self.U.sh[th]))
                like = self._direct_shader(sbody, sname, entries)
                if not like:
                    trefs = hash_refs(sbody, self.U.tx)
                    if len(trefs) != 1 or not template:
                        raise so.DBError(f"Urbz shader {sname!r}: {len(sbody)} bytes, "
                                         f"{len(trefs)} textures, no template")
                    tname = self._urbz_texture(self.U.tx[trefs[0][1]].name, entries)
                    self._from_template(template, sname, tname, entries)
                data = bytearray(U.b0[a:a + usz])
                struct.pack_into("<I", data, 0, cat)
                struct.pack_into("<I", data, 4, 0)
                if t == "FloorTile":
                    struct.pack_into("<I", data, 8, spec.get("floor_price", 10))
                na = S.add_instance(t, bytes(data))
                S.set_ptr(na + 4, S.slot_addr(S.add_text(texts)))
                added.append(S.tinfo(t)[2] - 1)
                notes.append(f"{t} {texts[so.LANGS.index('es')]!r}: {sname}"
                             + (f" (shader like {like})" if like else " (template)"))
            # the catalog list: a new array with the old entries and ours
            sd = S.tinfo(setname)[0]
            p = S.u32(sd)
            old = [S.u32(p + 4 * k) for k in range(S.u32(p - 4))]
            ptrs = old + [S.inst(t, i) for i in added]
            np_ = S.add_array(struct.pack(f"<{len(ptrs)}I", *ptrs), 4, [4 * k for k in range(len(ptrs))])
            S.set_ptr(S.tinfo(setname)[0], np_)
            counts[kinds] = len(added)
            by_kind[kinds] = entries[start:]
        self.q.put("SimsTiles", S.serialize())
        # The floor catalog's textures and shaders are the DTST 'floortiles'
        # (61 textures, 60 shaders), loaded with the lot: a floor whose
        # material is not in it closed the game on entering a house (null
        # read, guest 0x4, on the loading thread). Walls have no such record.
        if counts.get("floors"):
            fe = self.ds.find("floortiles")
            body = modl.s2_split(self.ds.payload(fe))[2]
            old = self._dtst_entries(body)
            new = dedupe(old + by_kind["floors"])
            self.ds.put("floortiles", dtst_record("floortiles", dtst_payload("floortiles", new)),
                        filetime=fe.filetime)
            print(f"tiles: DTST floortiles {len(old)} -> {len(new)} entries")
        added = {}
        for section, fname in GLOBALS:
            g = self.g[fname]
            have = {x.hash for x in g.entries}
            n = 0
            for sec, rname, rec in dedupe(entries):
                if sec == section and h(rname) not in have:
                    g.put(rname, rec)
                    have.add(h(rname))
                    n += 1
            if n:
                self.changed.add(fname)
            added[fname] = n
        print(f"tiles: {counts}; global " + ", ".join(f"{k} +{v}" for k, v in added.items()))
        for n in notes:
            print(f"    {n}")

    def write(self, out):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        self.q.put("SimsObjects", self.db.serialize())
        arcs = {"quickdat.arc": self.q, "edithtre.arc": self.et, "datasets.arc": self.ds, **self.g}
        for fname in sorted(self.changed):
            (out / fname).write_bytes(arcs[fname].rebuild())
        (out / "index.ind").write_bytes(arc.reindex((self.s2 / "index.ind").read_bytes(), out, self.s2))
        print(f"written: {', '.join(sorted(self.changed))}, index.ind")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("s2_data")
    p.add_argument("urbz_data")
    p.add_argument("manifest")
    p.add_argument("--only", nargs="+", help="port only these models")
    p.add_argument("-o", "--out", required=True)
    a = p.parse_args()
    man = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    objs = [o for o in man["objects"] if not a.only or o["model"] in a.only]
    objs.sort(key=lambda o: o.get("dst", "zzz_" + o["model"]).encode("latin1"))
    try:
        P = Porter(a.s2_data, a.urbz_data)
        for spec in objs:
            P.port(spec, man.get("defaults", {}))
        if man.get("tiles") and not a.only:
            P.port_tiles(man["tiles"])
        if man.get("cas") and not a.only:
            import casport
            casport.port_cas(P, man["cas"])
        P.write(a.out)
    except (so.DBError, arc.ArcError, modl.ModelError) as err:
        print(f"error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
