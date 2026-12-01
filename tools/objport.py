#!/usr/bin/env python3
"""Port objects' art from The Urbz and Bustin' Out (Xbox) into The Sims 2 (Xbox), in batch.

    objport.py S2_DATA URBZ_DATA urbz.json [BO_DATA bo.json] -o OUT_DIR [--only NAME ...]

Each source game comes as a pair DATA MANIFEST; the manifest's "source"
picks its format ("urbz", the default, or "bo": tools/bo.py) and "prefix"
the default DST prefix ("zzz_"). All the pairs go into one install, objects
sorted by DST across games. What follows says Urbz; Bustin' Out works the
same through its format (no animations yet, so static objects only).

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
    (r"^water$", "on_none"),                     # fountains: Sims 2 always on, Urbz off/on
)
GLOBALS = (("Textures", "textures.arc"), ("Shaders", "shaders.arc"), ("Models", "models.arc"),
           ("Animations", "animatio.arc"), ("Characters", "characte.arc"))


def h(name):
    """The engine's name hash (arc.name_hash: non-word characters count as _)."""
    return arc.name_hash(name)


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


class UrbzFormat:
    """The Urbz records and conversions. A source game is one of these
    (tools/bo.py has Bustin' Out's): record readers that return Sims 2
    bodies, the ResData icon/character offsets, catalog texts by Sims 2
    language and the shader conversion."""

    label = "Urbz"
    anims = True
    icon_ofs = so.RESDATA_ICON
    char_ofs = so.RESDATA_CHARACTER

    def load_db(self, data, block="SimsObjects"):
        q = arc.load(Path(data) / "quickdat.arc")
        return so.SimsObjects(q.payload(q.find(block)))

    def model(self, rec):
        ver, name, body = modl.urbz_split(rec)
        if ver != modl.URBZ_VERSION:
            raise so.DBError(f"model {name!r} is v{ver}")
        return name, modl.urbz_to_s2(body)

    def model_raw(self, rec):
        """(name, version, body) without conversion."""
        ver, name, body = modl.urbz_split(rec)
        return name, ver, body

    def shader(self, rec):
        return modl.urbz_split(rec)[1:]

    def texture(self, rec):
        ver, name, body = modl.urbz_split(rec)
        if ver != 8:
            raise so.DBError(f"texture {name!r} is v{ver}, expected 8")
        return name, body

    def anim(self, rec):
        ver, name, body = modl.urbz_split(rec)
        if ver != modl.ANIM_URBZ_VERSION:
            raise so.DBError(f"animation {name!r} is v{ver}")
        return name, modl.anim_urbz_to_s2(body)

    def chrc(self, rec):
        return modl.chrc_urbz_split(rec)

    def catalog_texts(self, db, name):
        return so.catalog_texts(db, name)

    def langs(self, texts):
        """A list of texts by source language -> by Sims 2 language."""
        return texts

    def convert_shader(self, P, body):
        if len(body) != SHDR_SIZE:
            if len(body) == 21:
                refs = hash_refs(body, P.U.sh)
                if [at for at, _ in refs] == [9, 13, 17]:
                    return body, "native 21-byte shader table"
            if len(body) in (41, 86):
                refs = hash_refs(body, P.U.sh)
                # Compact shader tables embed child hashes at fixed four-byte strides.
                start = 13 if len(body) == 41 else 22
                if [at for at, _ in refs] == list(range(start, len(body), 4)):
                    return body, f"native {len(body)}-byte shader table"
            return None
        return P.convert_shader(body)


class Source:
    """One source game's data folder, read through its format."""

    def __init__(self, data, fmt):
        self.data, self.fmt = Path(data), fmt
        self.lib = Lib(data)
        self.um = arc.load(self.data / "models.arc")
        self.ua = arc.load(self.data / "animatio.arc")
        self.uc = arc.load(self.data / "characte.arc")
        self.um_by_hash = {e.hash: e for e in self.um.entries}
        self.ua_by_hash = {e.hash: e for e in self.ua.entries}
        self.uc_by_hash = {e.hash: e for e in self.uc.entries}
        self.db = fmt.load_db(data)


def make_format(kind):
    if kind == "urbz":
        return UrbzFormat()
    if kind == "bo":
        import bo
        return bo.Format()
    raise so.DBError(f"unknown source game {kind!r}")


class Porter:
    def __init__(self, s2, ur, fmt=None):
        self.s2 = Path(s2)
        self.S = Lib(s2)
        self.sources = {}
        self.use(self.source(ur, fmt or UrbzFormat()))
        self.sa = arc.load(self.s2 / "animatio.arc")
        self.sa_by_hash = {e.hash: e for e in self.sa.entries}
        self.sc = arc.load(self.s2 / "characte.arc")
        self.sc_by_hash = {e.hash: e for e in self.sc.entries}
        self.q = arc.load(self.s2 / "quickdat.arc")
        self.db = so.SimsObjects(self.q.payload(self.q.find("SimsObjects")))
        self.et = arc.load(self.s2 / "edithtre.arc")
        self.ds = arc.load(self.s2 / "datasets.arc")
        self.g = {fname: arc.load(self.s2 / fname) for _, fname in GLOBALS}
        self.changed = {"quickdat.arc", "edithtre.arc", "datasets.arc"}

    def source(self, data, fmt):
        """The Source for a data folder, loaded once."""
        key = (str(Path(data).resolve()), fmt.label)
        if key not in self.sources:
            self.sources[key] = Source(data, fmt)
        return self.sources[key]

    def use(self, src):
        """Make `src` the game objects are ported from (self.U, self.um, ...,
        self.udb are its; the names are Urbz's, the first source)."""
        self.src, self.fmt, self.ur, self.U = src, src.fmt, src.data, src.lib
        self.um, self.ua, self.uc = src.um, src.ua, src.uc
        self.um_by_hash, self.ua_by_hash, self.uc_by_hash = src.um_by_hash, src.ua_by_hash, src.uc_by_hash
        self.udb = src.db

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
        ub = self.fmt.chrc(self.uc.payload(self.uc_by_hash[uchar]))[1]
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
            raise so.DBError(f"{self.fmt.label} has no texture {name!r}")
        tname, body = self.fmt.texture(U.textures.payload(e))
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
        src = self.src
        if not hasattr(src, "pairs"):
            src.pairs, src.bysig = [], {}
            for hh, ue in self.U.sh.items():
                if hh not in self.S.sh:
                    continue
                name, ub = self.fmt.shader(self.U.shaders.payload(ue))
                sb = modl.s2_split(self.S.shaders.payload(self.S.sh[hh]))[2]
                if len(ub) == SHDR_SIZE and len(sb) == SHDR_SIZE:
                    u, s = struct.unpack("<57I", ub), struct.unpack("<57I", sb)
                    src.bysig.setdefault(tuple(u[k] for k in SHDR_SIG), []).append(len(src.pairs))
                    src.pairs.append((u, s, name))
        return src.pairs, src.bysig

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
        """Source shader -> Sims 2 v22 (Urbz v20: convert_shader; BO v13:
        bo.Format.convert_shader). Referenced textures and compact child shaders
        come along.
        Returns the model shader's name, or None when it does not convert."""
        conv = self.fmt.convert_shader(self, body)
        if conv is None:
            return None
        if self.fmt.label == "Urbz" and len(body) in (21, 41, 86):
            for sh in sorted({h for _, h in hash_refs(body, self.U.sh)}):
                name, child = self.fmt.shader(self.U.shaders.payload(self.U.sh[sh]))
                if not self._direct_shader(child, name, entries):
                    return None
        for _, th in hash_refs(body, self.U.tx):
            self._texture(th, entries)
        body, like = conv
        entries.append(("Shaders", sname, modl.s2_record("SHDR", sname, body)))
        return like

    def _model(self, model, entries, notes, shader_template, shader_mode, hide=None, turn=0,
               shader_swap=None):
        """An Urbz model (name or name hash), converted, with its shaders and
        textures. Returns (model name, Sims 2 body). `hide` = (joint indices,
        variant name): the parts drawn by those joints are hidden
        (bo.hide_joints; none when the set is empty) and the model is written
        under the variant name. `turn`: quarter turns about the vertical axis
        (bo.turn_model), for a footprint transposed from the base's; it needs
        the variant name too. `shader_swap` maps a source shader name to the
        one the model draws with instead (lower case; BO's monochrome TV
        screen -> tv_screen_search, the shader the engine shows channels on)."""
        S, U = self.S, self.U
        e = self.um.find(model) if isinstance(model, str) else self.um_by_hash.get(model)
        if e is None:
            raise so.DBError(f"{self.fmt.label} has no model {model!r}")
        mname, body = self.fmt.model(self.um.payload(e))
        if hide and hide[0]:
            import bo
            body, n = bo.hide_joints(body, hide[0])
            if not n:
                raise so.DBError(f"{mname!r}: no part is drawn only by joints {sorted(hide[0])}")
            notes.append(f"model {hide[1]}: {mname} without joints {sorted(hide[0])} ({n} batches)")
        if turn:
            import bo
            body = bo.turn_model(body, turn)
            notes.append(f"model {hide[1]}: {mname} turned {90 * turn} degrees")
        if hide:
            mname = hide[1]
        if shader_swap:
            out = bytearray(body)
            for prim in modl.parse(body, modl.S2_VERSION)["prims"]:
                e = self.U.sh.get(prim["shader"])
                to = shader_swap.get(e.name.lower()) if e else None
                if to:
                    struct.pack_into("<I", out, prim["shader_at"], h(to))
                    notes.append(f"model {mname}: shader {e.name} -> {to}")
            body = bytes(out)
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
                sname, sbody = self.fmt.shader(U.shaders.payload(U.sh[sh]))
                like = shader_mode == "direct" and self._direct_shader(sbody, sname, entries)
                if like:
                    notes.append(f"shader {sname}: {self.fmt.label}'s, converted like {like}")
                    continue
                trefs = hash_refs(sbody, U.tx)
                if len(trefs) != 1 and not (trefs and self.first_texture):
                    raise so.DBError(f"{self.fmt.label} shader {sname!r} references {len(trefs)} textures")
                # "first_texture": a layered shader (pachinko_plate_01: 3 textures) keeps its first one
                tname = self._urbz_texture(U.tx[trefs[0][1]].name, entries)
                self._from_template(shader_template, sname, tname, entries)
                notes.append(f"shader {sname}: template + {self.fmt.label} texture {tname}")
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
        aname, abody = self.fmt.anim(self.ua.payload(e))
        entries.append(("Animations", aname, modl.s2_record("ANIM", aname, abody)))
        return aname

    def _character(self, char, entries):
        """An Urbz character (name or hash) as a Sims 2 v9 record. Returns its name."""
        e = self.uc.find(char) if isinstance(char, str) else self.uc_by_hash.get(char)
        if e is None:
            raise so.DBError(f"{self.fmt.label} has no character {char!r}")
        cname, cbody = self.fmt.chrc(self.uc.payload(e))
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
                raise so.DBError(f"{mname!r} uses joints but {self.fmt.label} has no character for it")
            cname, cbody = self.fmt.chrc(self.uc.payload(ce))
            ae = self.ua.find("o_" + mname)
            if ae is None:
                raise so.DBError(f"{mname!r} uses joints but {self.fmt.label} has no animation o_{mname}")
            anim, abody = self.fmt.anim(self.ua.payload(ae))
            entries.append(("Animations", anim, modl.s2_record("ANIM", anim, abody)))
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

    def art_full(self, urbz, base, shader_template, icon_template, shader_mode="direct",
                 states=None, extra_models=(), hide=None, static=False, turn=0,
                 shader_swap=None):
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
        `states` maps each base state to an Urbz group index; `extra_models`
        are Urbz models the engine finds by name rather than through the
        groups (a counter's <model>_sink_base / _sink_countertop under a
        counter sink); a missing one is noted and skipped.
        `hide` lists, per base state, the joint names of the source character
        whose parts that state does not show (a flat list: every state; BO
        hides a plant's dead leaves or a lamp's unlit shade by animation).
        `static`: a state whose animation the source cannot give (BO without
        an ANIM converter, another rig than the base) plays none instead of
        failing; the parts stand at the character's rest pose.
        `turn`: every model turns that many quarter turns (bo.turn_model) and
        is written as <model>_t<turn>, for a footprint that is the base's
        transposed (a BO 2x3 table on a Sims 2 3x2 one). `shader_swap`: see
        _model; it applies to every model of the object.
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
            uchar = self.udb.u32(urd + self.fmt.char_ofs)
            schar = self.db.u32(srd + so.RESDATA_CHARACTER)
            uname = self.uc_by_hash[uchar].name if uchar in self.uc_by_hash else None
            sname = self.sc_by_hash[schar].name if schar in self.sc_by_hash else None
            if uname and sname:
                rigs.append((sname, uname))
            sprefix = f"o_{sname}_".lower() if sname else None
            jnames = []
            if hide:
                if uname is None:
                    raise so.DBError(f"{urbz!r}: 'hide' needs a character, the object has none")
                jnames = [n.lower() for n in self._joint_names(
                    self.fmt.chrc(self.uc.payload(self.uc_by_hash[uchar]))[1])]

            def hide_for(g):
                """Joint indices hidden in base state g."""
                if not hide:
                    return None
                names = hide[g] if isinstance(hide[0], list) and g < len(hide) else (
                    hide[-1] if isinstance(hide[0], list) else hide)
                idx = set()
                for n in names:
                    if n.lower() not in jnames:
                        raise so.DBError(f"{urbz!r}: {uname} has no joint {n!r} ({jnames})")
                    idx.add(jnames.index(n.lower()))
                return idx
            # the Urbz character's animations by suffix: o_<character>_<s>
            # (beds, hot tubs) or <character>_<s> (toilets, showers, bathtubs)
            fam = {}
            # a source without an animation converter (BO) brings none: every
            # state is then filled below with the base's animation when the
            # two characters have the same rig (dining chairs: in/out)
            if uname and self.fmt.anims:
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
                # the Urbz group for base state g: the same index, or the
                # manifest's "states" map when the orders differ (dressers:
                # Sims 2 open/closed/opening/closing, Urbz closed/open/close;
                # counters: Sims 2 clean/dirty/dirty, Urbz straight/corner)
                ui = states[g] if states and g < len(states) else g
                src = ug[ui] if ui < len(ug) else ug[0]
                mh = src[0]
                hid = hide_for(g)
                if mh and (hid or turn):
                    vname = self.um_by_hash[mh].name
                    if hid:
                        vname += f"_h{''.join(map(str, sorted(hid)))}"
                    if turn:
                        vname += f"_t{turn % 4}"
                    if h(vname) not in models_done:
                        self._model(mh, entries, notes, shader_template, shader_mode,
                                    (hid or set(), vname), turn, shader_swap)
                        models_done.add(h(vname))
                    mh = h(vname)
                elif mh and mh not in models_done:
                    self._model(mh, entries, notes, shader_template, shader_mode,
                                shader_swap=shader_swap)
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
                    ah = (src[2] if self.fmt.anims and ui < len(ug) and len(src) > 2
                          and src[2] in self.ua_by_hash else None)
                    how = "Urbz state"
                    if ah is None and self.fmt.anims and uname and sname and grp[2] in self.sa_by_hash:
                        cand = self.sa_by_hash[grp[2]].name.lower().replace(sname.lower(), uname.lower())
                        if h(cand) in self.ua_by_hash:
                            ah, how = h(cand), "renamed from " + self.sa_by_hash[grp[2]].name
                    if ah is None and self.fmt.anims and len(ug[0]) > 2 and ug[0][2] in self.ua_by_hash:
                        ah, how = ug[0][2], "Urbz state 0 (no match)"
                    if ah:
                        an = self._anim(ah, entries)
                        notes.append(f"state {g}: {an} ({how})")
                    else:
                        notes.append(f"state {g}: no animation")
                    grp[2] = ah or 0
                elif uname and self.fmt.anims and len(src) > 2 and src[2] in self.ua_by_hash:
                    # the base state draws without animation (a Sims 2 vase)
                    # but the Urbz one poses its joints with one (counter
                    # plants: alive); without it the parts sit at the origin
                    an = self._anim(src[2], entries)
                    grp[2] = src[2]
                    notes.append(f"state {g}: {an} (Urbz state; the base has none)")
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
                    if missing and static and not fam:
                        gone = {h(f"o_{uname}_{s}") for s in missing}
                        for i in range(2, len(new), 8):
                            if new[i] in gone:
                                new[i] = 0
                        want_anims -= gone
                        notes.append(f"static: no animation for {', '.join(missing)}")
                        missing = []
                    if missing:
                        src = next((fam[k] for k in ANIM_FALLBACK if k in fam), None)
                        if src is None and fam:
                            src = sorted(fam.values(), key=lambda e: e.name)[0]
                        if src is None:
                            raise so.DBError(f"{uname!r} lacks {missing} and has no animation to fill them")
                        body = self.fmt.anim(self.ua.payload(src))[1]
                        for s in missing:
                            nm = f"o_{uname}_{s}"
                            entries.append(("Animations", nm, modl.s2_record("ANIM", nm, body)))
                        notes.append(f"filled {len(missing)} with {src.name}: {', '.join(missing)}")
            ih = self.udb.u32(urd + self.fmt.icon_ofs)
            icon = None
            if ih in self.U.tx:
                icon = self.U.tx[ih].name
                if icon not in icon_done:
                    self._urbz_texture(icon, entries)
                    self._from_template(icon_template, icon, icon, entries)
                    icon_done.add(icon)
            specs.append({"models": new, "icon": h(icon) if icon else None,
                          "character": h(uname) if uname else 0})
        if extra_models and turn:
            raise so.DBError(f"{urbz!r}: 'turn' with extra_models (the engine finds those by name)")
        for m in extra_models:
            if self.um.find(m) is None:
                notes.append(f"extra model {m}: not in {self.fmt.label}")
            elif h(m) not in models_done:
                self._model(m, entries, notes, shader_template, shader_mode,
                            shader_swap=shader_swap)
                models_done.add(h(m))
                notes.append(f"extra model {m}")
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

    first_texture = False

    def port(self, spec, defaults):
        model = spec["model"]
        self.first_texture = bool(spec.get("first_texture"))
        dst = spec.get("dst", "zzz_" + model)  # main() resolves it with the manifest's prefix
        base = spec["base"]
        st = spec.get("shader_template", defaults.get("shader_template"))
        it = spec.get("icon_template", defaults.get("icon_template"))
        sm = spec.get("shaders", defaults.get("shaders", "direct"))
        if spec.get("full"):
            entries, resdatas, notes = self.art_full(model, base, st, it, sm, spec.get("states"),
                                                     spec.get("extra_models", ()), spec.get("hide"),
                                                     spec.get("static", False), spec.get("turn", 0),
                                                     spec.get("shader_swap"))
            art = {"resdatas": resdatas}
        else:
            if spec.get("turn"):
                raise so.DBError(f"{model!r}: 'turn' needs 'full'")
            entries, mname, icon, anim, notes = self.art(model, st, it, sm)
            # one graphic state: the base's first group (its extra words, e.g.
            # word 5 = -1) with the Urbz model and animation
            srds = self._drawing_resdata(self.db, base)
            grp = (self._resdata_list(self.db, srds[0]) if srds else [])[:8]
            grp = (grp + [0] * 8)[:8]
            grp[0], grp[2] = h(mname), h(anim) if anim else 0
            art = {"models": grp, "icon": h(icon), "character": h(mname) if anim else None}
        record = dtst_record(dst, dtst_payload(dst, entries))

        # SimsObjects: texts and price from the source object, overrides on
        # top ("urbz" names the source ResFile, whichever the game)
        urbz = spec.get("urbz", model)
        name_t, desc_t, cat_t = self.fmt.catalog_texts(self.udb, urbz)
        for lang, over in spec.get("texts", {}).items():
            li = so.LANGS.index(lang)
            for t, k in ((name_t, "name"), (desc_t, "desc"), (cat_t, "cat")):
                if k in over:
                    t[li] = over[k]
        price = spec.get("price", so.object_price(self.udb, urbz))
        if not price:
            # 0 in Urbz (community-lot props): a free object would be odd in
            # Buy mode, so it keeps the base's price unless the manifest says
            price = so.object_price(self.db, base)
            notes.append(f"{self.fmt.label} price 0: base price {price}")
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
        Each selected Urbz tile with no matching SimsTiles entry and a usable
        shader is added, with the shader's referenced textures in the global
        arcs.

        Optional selection:
        - "floor_indices" / "wall_indices": source tile indices to port instead
          of every tile. Useful when a district only uses a few non-native tiles.

        Options for later sources (Bustin' Out):
        - "catalog_only": only the tiles in the source's own FloorSet/WallSet.
          BO keeps 39 floors and 24 walls out of its catalog, all drawn with
          one leftover texture (final-floor-tile-01, sims_wall_paper_000).
        - "skip_existing": "globals" skips tiles whose global texture or
          shader is already present. Explicitly selected indices still port,
          since lot grids need their corresponding SimsTiles entry.
        - "tail": the tile's last word (+0x14 floor, +0x10 wall). Sims 2 and
          Urbz use [u8 1][u8 0xFA][u16 mask] (0xFFFF on the starting catalog
          tiles, one bit on others); BO has 1 there.
        A lot saves its floor and its four wall patterns per tile as one
        byte each (Arry 11 and 12 in the SaveGame lot state), so neither
        list may pass 255 entries."""
        U = self.fmt.load_db(self.ur, "SimsTiles")
        S = so.SimsObjects(self.q.payload(self.q.find("SimsTiles")))
        cat = spec.get("category", 1)
        tail = spec.get("tail")
        if isinstance(tail, str):
            tail = int(tail, 0)
        have = set()
        if spec.get("skip_existing") == "globals":
            for fname in ("textures.arc", "shaders.arc"):
                have |= {x.hash for x in self.g[fname].entries}
        entries, notes, counts, by_kind = [], [], {}, {}
        for t, setname, tex_ofs, kinds in (("FloorTile", "FloorSet", 0xC, "floors"),
                                           ("WallTile", "WallSet", 0x8, "walls")):
            if not spec.get(kinds, True):
                continue
            template = spec.get(f"{kinds}_shader_template")
            start = len(entries)
            ud, _, un, usz = U.tinfo(t)
            order = range(un)
            if spec.get("catalog_only"):
                up = U.u32(U.tinfo(setname)[0])
                listed = {(U.u32(up + 4 * k) - ud) // usz for k in range(U.u32(up - 4))}
                order = [i for i in order if i in listed]
            selected = spec.get(f"{kinds[:-1]}_indices")
            if selected is not None:
                selected = set(selected)
                order = [i for i in order if i in selected]
            sd, _, sn, ssz = S.tinfo(t)
            existing = {S.u32(sd + i * ssz + tex_ofs) for i in range(sn)}
            seen, added = set(), []
            for i in order:
                a = ud + i * usz
                th = U.u32(a + tex_ofs)
                # every native tile has a texture of its shader's name (the
                # catalog swatch, presumably); Urbz's wiseguy brick does not
                if (U.u32(a) == 0 or th in seen or th in existing
                        or (th not in self.U.tx and th not in self.U.sh)
                        or (th in have and (selected is None or i not in selected))):
                    continue
                texts = self.fmt.langs([lang.text(U.string_slot(U.u32(a + 4))) for lang in U.langs])
                if not texts[so.LANGS.index("en-us")].strip():
                    continue
                if th not in self.U.sh:
                    raise so.DBError(f"{self.fmt.label} {t} {texts[0]!r}: no shader {th:#x}")
                seen.add(th)
                sname, sbody = self.fmt.shader(self.U.shaders.payload(self.U.sh[th]))
                like = self._direct_shader(sbody, sname, entries)
                if not like:
                    trefs = hash_refs(sbody, self.U.tx)
                    if len(trefs) != 1 or not template:
                        raise so.DBError(f"{self.fmt.label} shader {sname!r}: {len(sbody)} bytes, "
                                         f"{len(trefs)} textures, no template")
                    tname = self._urbz_texture(self.U.tx[trefs[0][1]].name, entries)
                    self._from_template(template, sname, tname, entries)
                data = bytearray(U.b0[a:a + usz])
                struct.pack_into("<I", data, 0, cat)
                struct.pack_into("<I", data, 4, 0)
                if t == "FloorTile":
                    struct.pack_into("<I", data, 8, spec.get("floor_price", 10))
                if tail is not None:
                    struct.pack_into("<I", data, usz - 4, tail)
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
            if S.tinfo(t)[2] > 255:
                raise so.DBError(f"{t}: {S.tinfo(t)[2]} entries; a lot saves the index in one byte")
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
    p.add_argument("sources", nargs="+", metavar="DATA MANIFEST",
                   help="a source game's data folder and its manifest; repeat the pair "
                        "for more games (all go into one install)")
    p.add_argument("--only", nargs="+", help="port only these models")
    p.add_argument("--keep-going", action="store_true",
                   help="an object that fails before its data is written (art, states) is skipped and "
                        "listed at the end; take it out of the manifest before installing, or the next "
                        "run with it would shift the indices of the objects after it")
    p.add_argument("--tiles-only", action="store_true",
                   help="only the manifests' floors and walls (a run over a full build that already has "
                        "the objects)")
    p.add_argument("-o", "--out", required=True)
    a = p.parse_args()
    if len(a.sources) % 2:
        p.error("sources go in pairs: DATA MANIFEST [DATA MANIFEST ...]")
    runs, objs = [], []
    for data, mpath in zip(a.sources[::2], a.sources[1::2]):
        man = json.loads(Path(mpath).read_text(encoding="utf-8"))
        runs.append((data, man))
        prefix = man.get("prefix", "zzz_")
        for o in man["objects"]:
            if a.tiles_only:
                break
            if not a.only or o["model"] in a.only:
                objs.append((dict(o, dst=o.get("dst", prefix + o["model"])), len(runs) - 1))
    # every new SimsObjects key sorts after all earlier ones, whichever game
    objs.sort(key=lambda x: x[0]["dst"].encode("latin1"))
    dsts = [o["dst"] for o, _ in objs]
    if len(set(d.lower() for d in dsts)) != len(dsts):
        p.error("two objects share a dst name")
    try:
        P = Porter(a.s2_data, runs[0][0], make_format(runs[0][1].get("source", "urbz")))
        srcs = [P.source(d, make_format(m.get("source", "urbz"))) for d, m in runs]
        skipped = []
        for spec, k in objs:
            P.use(srcs[k])
            n_rf = P.db.tinfo("ResFile")[2]
            try:
                P.port(spec, runs[k][1].get("defaults", {}))
            except (so.DBError, modl.ModelError) as err:
                if not a.keep_going or P.db.tinfo("ResFile")[2] != n_rf:
                    raise
                print(f"{spec['dst']}: SKIPPED: {err}")
                skipped.append(spec["model"])
        if skipped:
            print(f"skipped {len(skipped)}: {' '.join(skipped)}")
        for (_, man), src in zip(runs, srcs):
            if man.get("tiles") and not a.only:
                P.use(src)
                P.port_tiles(man["tiles"])
        for (_, man), src in zip(runs, srcs):
            if man.get("cas") and not a.only and not a.tiles_only:
                import casport
                P.use(src)
                casport.port_cas(P, man["cas"])
        P.write(a.out)
    except (so.DBError, arc.ArcError, modl.ModelError) as err:
        print(f"error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
