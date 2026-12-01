#!/usr/bin/env python3
"""Urbz clothes, hair and accessories into the Sims 2 Create-a-Sim catalog.

Used by objport.py (manifest key "cas"); see docs/estudio-port-objetos.md,
"Crear un Sim".

quickdat.arc's CreateASim has the SimsObjects layout. Sim::SimPartsS2C
(Sims 2) and Sim::SimParts (Urbz) have one instance per sex (0 female,
1 male) whose words are pointers to count-prefixed arrays of parts. The ones
ported (Sims 2 field: element size, layout; hashes are crc32 of the upper-
case name):

  +0x00  facial hair (male), 24: model, icon, flags, 0, colours, colours2
  +0x14  lower body,         60: model long, model rolled, model short, 0,
                                 icon, 8 colour lists (pairs per style), 0, flags
  +0x18  shoes,              28: model, boot top, icon, colours, reflections, 0, flags
  +0x20  hair,               40: top, bottom (under a hat), 3 accessories,
                                 icon, colours, colours2, flags, unlock (f32)
  +0x30  glasses,            24: as facial hair

The Urbz arrays are 24 bytes: model, level, price, icon, 0, flags (hair
+0x18, hats +0x1C, lower body +0x08, shoes +0x0C, facial hair +0x10,
glasses +0x20). Both games use the same skeletons (characte.arc
female_adult / Male_adult: identical joint lists), so the Urbz models only
need the MODL v53 -> v58 conversion.

Colours: Sims 2 dresses each model instance with ONE texture, the colour
list entry (+"_GAME" in live mode, by hash continuation; models likewise get
"_LOD"): sub_001ABC10 clones every shader of the instance and sets that
texture, except on the prims whose shader is the slot's special one
(am/af_base_face on the hair slots: the face composite) and on shaders with
an animated texture (SHDR word 1 bit 26), which it skips. Urbz parts use up
to five shaders (skin, cloth, _tint, _alpha, belts...), so every converted
Urbz shader is made an animated shader of one frame (its own texture) and
keeps its texture; the colour list holds the part's main texture.

Urbz part shaders are 16-byte switches [2, 0x01000200, <name>_game hash,
<name>_cas hash]; the 228-byte <name>_cas one is converted (objport
convert_shader) under the name "uzc_<name>", which the prims are pointed at.

Skin: Urbz skin prims (shader *skin*, an 8x8 swatch) on hair go to
am/af_base_face with every UV at a skin point of the face texture (the
one Maxis's hair bottoms use), so they take the Sim's skin; on the other
slots they keep the Urbz caucasian swatch.
"""
from __future__ import annotations

import math
import struct

import arc
import modl
import simsobjects as so
import txfl
import numpy as np
from PIL import Image

PREFIX = "uzc_"
FACE = {0: "af_base_face", 1: "am_base_face"}
HAIR_TEMPLATE = {0: "af_hh_flippie", 1: "am_hh_spike"}
# Sims 2 deforms parts with named lattices (head_10 7x6x7x8 on hair, facial
# hair and glasses; torso_40 + legs_50 on lower bodies; none on shoes);
# Urbz's are others (base_10 5x5x5x6, Midriff_50 + four leg lattices,
# LBoot_90...). Each part takes the names and sizes of a Maxis part of its
# category, rebuilt as rigid grids covering the part (covering_lattices).
LATTICE_FROM = {
    "hair": {0: "af_hh_short_lod", 1: "am_hh_fashion"},
    "facial_hair": {0: "am_fh_goatee", 1: "am_fh_goatee"},
    "glasses": {0: "af_gl_plastic_lod", 1: "am_gl_steel_lod"},
    "shoes": {0: None, 1: None},
}
LATTICE_MARGIN = 0.05
# Urbz face -> Sims 2 face, for the parts that sit on the face (HeadFit)
FACES = {0: ("af_ft_base", "af_ft_bases2c"), 1: ("am_ft_base", "am_ft_base_s2c")}
FIT_CATEGORIES = ("facial_hair", "glasses")
FIT_RANGE = 0.03
# Every Maxis colour-list texture is P8 at one size per category (texture,
# then its _game at half the size, one level fewer)
CAS_TEXTURE = {"hair": (128, 5), "facial_hair": (128, 5), "shoes": (128, 5),
               "lower_body": (256, 6), "glasses": (64, 4), "upper_body": (256, 6)}
# hair colours: Urbz's own, then black, brown, blond, red, grey (txfl.recolour)
HAIR_TINTS = [None, (40, 34, 32), (105, 66, 40), (210, 170, 105), (165, 62, 28), (170, 166, 160)]
HAIR_COLOURS = 5          # Maxis hairs have 5+: the Sim's hair colour is an index into the list
SCALP_UV = {0: (0.985, 0.56), 1: (0.97, 0.5833)}
ANIM_FLAG = 0x04000000      # SHDR word 1: animated texture (skipped by the CAS retexture)
FRAME_RATE = 0x3C

# Sims 2 field, element size, Urbz fields, kind
CATEGORIES = {
    "hair": (0x20, 40, (0x18, 0x1C)),
    "lower_body": (0x14, 60, (0x08,)),
    "shoes": (0x18, 28, (0x0C,)),
    "facial_hair": (0x00, 24, (0x10,)),
    "glasses": (0x30, 24, (0x20,)),
    "upper_body": (0x08, 68, (0x00,)),
}
U_STRIDE = 24
# Urbz element layout where it is not (24 bytes, icon at +12): tops are 28
# bytes [model, level, flags, price f32, icon, 0, flags]
U_LAYOUT = {"upper_body": (28, 16)}
# Tops (Sims 2 inner layer, +0x08, 68 bytes): [ti torso, long sleeve, icon,
# 9 lists (ti colours, 0, long sleeve colours, 0, rolled, 0, short, 0, one
# byte 1 per colour), flags, unlock f32, ts torso, rolled sleeve, short
# sleeve]; ts shares ti's UV layout and colour list. Lower bodies (60 bytes):
# [4 models by style slot, icon, 8 lists (slot i colours at 2i), 0, flags];
# Maxis puts short skirts in slot 2 and long ones in slot 1.
# Tops and lower bodies are baked (clothbake.py): the item reuses these Maxis
# models and gets new textures, the Urbz part painted onto their UV layouts
# (texture sizes as Maxis's: torso/legs 256x256, sleeves 256x128).
BAKE = {
    "upper_body": {1: {"ti": "am_ti_tighttee", "ts": "am_ts_tighttee", "sl": "am_sl_tighttee_ln"},
                   0: {"ti": "af_ti_baseball_long", "ts": "af_ts_baseball", "sl": "af_sl_baseball_ln"}},
    "lower_body": {1: {"pants": "am_lb_jeans_long"},
                   0: {"pants": "af_lb_tightbootcutpants_ln", "skirt_sr": "af_lb_tubeskirt_sr",
                       "skirt_ln": "af_lb_tubeskirt_ln"}},
}
BAKE_SIZE = {"ti": (256, 256, 6), "sl": (256, 128, 5), "pants": (256, 256, 6),
             "skirt_sr": (256, 256, 6), "skirt_ln": (256, 256, 6)}
RFL_GAIN = 0.6     # Urbz shine mask (texture alpha under a reflection_* map) -> Maxis _rfl alpha
RFL_MIN = 8        # a part gets reflection lists only if some texel reaches this alpha
RFL_RGB = (244, 0, 243)   # Maxis _rfl colour (only the alpha is used)
LOWER_SLOT = {"pants": 0, "skirt_ln": 1, "skirt_sr": 2}
# Urbz skirts (by eye; the rest are pants or shorts): baked on Maxis's tube skirt
SKIRTS = {
    "skirt_sr": {"af_lb_skirt_mini", "af_lb_miniskirt_apron_stripe_tights", "af_lb_gangster_very_short_skirt",
                 "af_lb_neon_skirt_tube_socks", "af_lb_roxie", "af_lb_musician_gogo", "af_lb_punk_tu_tu",
                 "af_lb_wiseguy_leather_mini", "af_lb_musician_skirt_short_shinguards"},
    "skirt_ln": {"af_lb_hipster_retro_forties", "af_lb_celebrity_skirt_long_sidesplit",
                 "af_lb_celebrity_skirt_long_sidesplit_sparkle", "af_lb_celebrity_skirt_sideslits",
                 "af_lb_hipster_skirt_hvy", "af_lb_celebrity_skirt_hvy", "af_lb_wiseguy_skirt_hvy"},
}
# Urbz _tint shaders: 9 colours (ARGB) at +64 that tint a grey texture: the
# part's colour choices in Urbz's CAS
TINT_AT, TINTS = 64, 9
# copies of a texture side by side in its strip, for u that tiles
MAX_REPEAT = 6


def h(name):
    return arc.name_hash(name)


def lattice_span(body):
    """(start, end) of the lattice section (u32 count + lattices) of a model body."""
    r = modl._R(body)
    r.u32()
    r.skip(48)
    r.u8()
    r.skip(r.u32() * 64)
    start = r.p
    for _ in range(r.u32()):
        if r.u32() == 0:
            r.skip(0x84)
            x, y, z, k = r.u32(), r.u32(), r.u32(), r.u32()
            if k > 1:
                r.skip(k * x * y * z * 12)
    return start, r.p


def rigid_lattices(section):
    """A lattice section with every shape equal to shape 0 (the rest grid):
    Maxis's shapes move the grid for the part they were made for, and bent
    other parts out of shape (Urbz dreads came out as a helmet)."""
    out = bytearray(section)
    p = 4
    for _ in range(struct.unpack_from("<I", out, 0)[0]):
        t = struct.unpack_from("<I", out, p)[0]
        p += 4
        if t == 0:
            p += 0x84
            x, y, z, k = struct.unpack_from("<4I", out, p)
            p += 16
            n = x * y * z * 12
            if k > 1:
                rest = bytes(out[p:p + n])
                for m in range(1, k):
                    out[p + m * n:p + (m + 1) * n] = rest
                p += k * n
    return bytes(out)


def covering_lattices(section, lo, hi):
    """The lattices of `section` (Maxis's names and sizes) rebuilt as uniform
    rigid grids from lo to hi: every shape is the rest grid, so nothing moves.
    The game squashes vertices outside a lattice onto its border (Urbz
    mohawk spikes and fountain dreads lost everything above the head with
    Maxis's own head_10 grid), so each grid covers the whole part."""
    import numpy as np
    out = bytearray(section)
    p = 4
    for _ in range(struct.unpack_from("<I", out, 0)[0]):
        t = struct.unpack_from("<I", out, p)[0]
        p += 4
        if t == 0:
            p += 0x84
            x, y, z, k = struct.unpack_from("<4I", out, p)
            p += 16
            g = np.stack(np.meshgrid(*(np.linspace(lo[a], hi[a], d) for a, d in enumerate((x, y, z))),
                                     indexing="ij"), -1).astype("<f4").tobytes()
            n = x * y * z * 12
            if k > 1:
                for m in range(k):
                    out[p + m * n:p + (m + 1) * n] = g
                p += k * n
    return bytes(out)


def vertex_bounds(body):
    """(min xyz, max xyz) of a model body's uncompressed vertex positions."""
    lo, hi = [1e9] * 3, [-1e9] * 3
    for at in vertex_offsets(body):
        v = struct.unpack_from("<3f", body, at)
        lo = [min(a, b) for a, b in zip(lo, v)]
        hi = [max(a, b) for a, b in zip(hi, v)]
    return lo, hi


def vertex_offsets(body, ns=4):
    """Offsets of every uncompressed vertex position (3 floats) of a model body."""
    out = []
    r = modl._R(body)
    s, e = lattice_span(body)
    r.p = e
    for per in (80, 96):
        for _ in range(r.u32()):
            if r.u32() == 0:
                r.skip(64)
                r.u32()
                r.skip(r.u32() * per)
    r.skip(r.u32() * 28)
    r.u8()
    r.f32()
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            fl = r.u32()
            r.u32()
            r.skip(r.u32())
            r.u32()
            w = False
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    if not fl & 0x10:
                        out += [r.p + 16 * i for i in range(nv)]
                    r.skip(nv * (8 if fl & 0x10 else 16))
                    if fl & 2:
                        r.skip(nv * (4 if fl & 0x40 else 2) * (2 if fl & 0x10 else 4))
                    if fl & 4:
                        r.skip(nv * 4)
                    if fl & 8:
                        r.skip(nv * ns)
                    if w:
                        r.skip(nv * 4)
                    if fl & 0x20:
                        n = r.u32()
                        r.u8()
                        r.skip(2 * n)
                elif op == 1:
                    r.skip(3)
                elif op in (2, 4):
                    w = True
                elif op in (3, 5):
                    w = False
                elif op == 6:
                    break
    return out


class HeadFit:
    """Moves a part made for the Urbz head onto the Sims 2 head of the same
    sex: a per-axis scale + offset taking the Urbz face (am/af_ft_base) to the
    Sims 2 one (am_ft_base_s2c / af_ft_bases2c), bounding box to bounding
    box, then near the face (FIT_RANGE) the residual from the scaled Urbz
    face to the nearest point of the Sims 2 face, averaged over the nearest
    face vertices. The Urbz face is ~10% wider and 2 cm taller, so beards
    and glasses floated off the face."""
    def __init__(self, urbz_face, s2_face):
        import numpy as np
        u, s = np.array(urbz_face), np.array(s2_face)
        ulo, uhi, slo, shi = u.min(0), u.max(0), s.min(0), s.max(0)
        self.scale = (shi - slo) / (uhi - ulo)
        self.off = slo - ulo * self.scale
        us = u * self.scale + self.off
        d = ((us[:, None, :] - s[None, :, :]) ** 2).sum(2)
        self.src = us
        self.res = s[d.argmin(1)] - us

    def __call__(self, pts):
        import numpy as np
        p = np.asarray(pts) * self.scale + self.off
        d = np.sqrt(((p[:, None, :] - self.src[None, :, :]) ** 2).sum(2))
        idx = np.argsort(d, 1)[:, :8]
        dd = np.take_along_axis(d, idx, 1)
        w = 1 / (dd + 1e-3)
        r = (self.res[idx] * w[:, :, None]).sum(1) / w.sum(1)[:, None]
        fade = np.clip(1 - dd[:, 0] / FIT_RANGE, 0, 1)[:, None]
        return p + r * fade


def replace_lattices(body, section):
    s, e = lattice_span(body)
    return body[:s] + section + body[e:]


def prim_layout(body, version):
    """[(flags, shader hash offset, [(uv offset, vertex count)])] of a model body."""
    ns = 4 if version >= 0x3A else 3
    r = modl._R(body)
    r.u32()
    r.skip(48)
    r.u8()
    r.skip(r.u32() * 64)
    for _ in range(r.u32()):
        if r.u32() == 0:
            r.skip(0x84)
            x, y, z, k = r.u32(), r.u32(), r.u32(), r.u32()
            if k > 1:
                r.skip(k * x * y * z * 12)
    for per in (80, 96):
        for _ in range(r.u32()):
            if r.u32() == 0:
                r.skip(64)
                r.u32()
                r.skip(r.u32() * per)
    r.skip(r.u32() * 28)
    r.u8()
    r.f32()
    out = []
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            fl = r.u32()
            so_ = r.p
            r.u32()
            r.skip(r.u32())
            r.u32()
            w = False
            uvs = []
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    r.skip(nv * (8 if fl & 0x10 else 16))
                    if fl & 2:
                        uvs.append((r.p, nv))
                        r.skip(nv * (4 if fl & 0x40 else 2) * (2 if fl & 0x10 else 4))
                    if fl & 4:
                        r.skip(nv * 4)
                    if fl & 8:
                        r.skip(nv * ns)
                    if w:
                        r.skip(nv * 4)
                    if fl & 0x20:
                        n = r.u32()
                        r.u8()
                        r.skip(2 * n)
                elif op == 1:
                    r.skip(3)
                elif op in (2, 4):
                    w = True
                elif op in (3, 5):
                    w = False
                elif op == 6:
                    break
                else:
                    raise modl.ModelError(f"bad opcode {op}")
            out.append((fl, so_, uvs))
    return out


class CasPorter:
    def __init__(self, P):
        self.P = P
        self.uq = arc.load(P.ur / "quickdat.arc")
        self.U = so.SimsObjects(self.uq.payload(self.uq.find("CreateASim")))
        self.C = so.SimsObjects(P.q.payload(P.q.find("CreateASim")))
        self.s2_models = {e.hash for e in P.g["models.arc"].entries}
        self.ush_names = {e.hash: e.name for e in P.U.shaders.entries}
        self.utx_names = {e.hash: e.name for e in P.U.textures.entries}
        self.shaders_done = {}
        self.entries = []
        self.notes = []

    # -- art -------------------------------------------------------------
    def _urbz_shader_body(self, sh):
        """228-byte Urbz body for a part shader hash (the _cas one of a switch)."""
        U = self.P.U
        _, name, body = modl.urbz_split(U.shaders.payload(U.sh[sh]))
        if len(body) == 16:
            game, cas = struct.unpack_from("<II", body, 8)
            for x in (cas, game):
                if x in U.sh:
                    _, n2, b2 = modl.urbz_split(U.shaders.payload(U.sh[x]))
                    if len(b2) == objport_SHDR_SIZE:
                        return name, b2
            raise so.DBError(f"Urbz shader {name!r}: switch without a 228-byte shader")
        if len(body) != objport_SHDR_SIZE:
            raise so.DBError(f"Urbz shader {name!r}: {len(body)} bytes")
        return name, body

    def _shader(self, sh):
        """Sims 2 shader 'uzc_<name>' for an Urbz part shader: converted,
        one layer, animated with one frame (its texture). Returns
        (shader name hash, texture name or None)."""
        if sh in self.shaders_done:
            return self.shaders_done[sh]
        P = self.P
        name, body = self._urbz_shader_body(sh)
        tex = struct.unpack_from("<I", body, 100)[0]
        tname = P._texture(tex, self.entries) if tex in P.U.tx or tex in P.S.tx else None
        body, like = P.convert_shader(body)
        body = bytearray(body)
        body[0] = 1                                   # one layer
        if tname:
            w1 = struct.unpack_from("<I", body, 4)[0] | ANIM_FLAG
            struct.pack_into("<I", body, 4, w1)
            body[0x88] = 1                            # frames
            body[0x89] = FRAME_RATE
            struct.pack_into("<H", body, 0x8A, 1)     # sequence length
            body += struct.pack("<I", h(tname)) + b"\0"
        sname = PREFIX + name
        self.entries.append(("Shaders", sname, modl.s2_record("SHDR", sname, bytes(body))))
        self.shaders_done[sh] = (h(sname), tname)
        return self.shaders_done[sh]

    def _cas_texture(self, tname, cat, keep_alpha):
        """Colour-list texture 'uzc_<tname>' (+ '_game') the way Maxis's are:
        P8, the category's sizes. Urbz alpha is a shine mask unless the
        shader is an '_alpha' one, so it is made opaque otherwise."""
        key = ("castex", tname.lower(), cat, keep_alpha)
        if key in self.shaders_done:
            return self.shaders_done[key]
        P = self.P
        e = P.U.textures.find(tname)
        if e is not None:
            body = modl.urbz_split(P.U.textures.payload(e))[2]
        else:
            body = modl.s2_split(P.S.textures.payload(P.S.tx[h(tname)]))[2]
        img = txfl.decode(body)
        if not keep_alpha:
            img.putalpha(255)
        size, levels = CAS_TEXTURE[cat]
        name = f"{PREFIX}{tname}{'' if keep_alpha else '_op'}{size}"
        for n, s, lv in ((name, size, levels), (name + "_game", size // 2, levels - 1)):
            self.entries.append(("Textures", n, modl.s2_record("TXFL", n, txfl.encode_p8(img, s, s, lv))))
        self.shaders_done[key] = name
        return name

    def _native_lattices(self, cat, sex):
        """Lattice section of the Maxis part the category borrows it from
        (no lattice for shoes, like Maxis's)."""
        src = LATTICE_FROM[cat][sex]
        if src is None:
            return struct.pack("<I", 0)
        key = ("lattice", src)
        if key not in self.shaders_done:
            g = self.P.g["models.arc"]
            body = modl.s2_split(g.payload(g.find(src)))[2]
            s, e = lattice_span(body)
            self.shaders_done[key] = rigid_lattices(body[s:e])
        return self.shaders_done[key]

    def _urbz_texture_of(self, sh):
        """Texture name of an Urbz part shader, or None."""
        try:
            _, body = self._urbz_shader_body(sh)
        except so.DBError:
            return None
        tex = struct.unpack_from("<I", body, 100)[0]
        P = self.P
        if tex in P.S.tx:
            return P.S.tx[tex].name
        if tex in P.U.tx:
            return P.U.tx[tex].name
        return None

    def _hair_shader(self, sh, sex, tname):
        """Sims 2 hair shader for the main hair texture: a copy of Maxis's
        hair shader (one layer, af_hh_dummy, which the CAS retexture replaces
        by the colour list entry) pointing at tname."""
        key = ("hair", sh, sex, tname)
        if key not in self.shaders_done:
            P = self.P
            sname = PREFIX + tname + "_hair"
            P._from_template(HAIR_TEMPLATE[sex], sname, tname, self.entries)
            self.shaders_done[key] = h(sname)
        return self.shaders_done[key]

    def part_model(self, mh, sex, cat):
        """Convert an Urbz part model (hash). Returns (name, main texture
        name or None), None if Sims 2 already has a model of that name, or
        False for a hair whose Urbz model has no hair texture of its own
        (skin-only scalps, "default" placeholders)."""
        P = self.P
        head = cat in ("hair", "facial_hair", "glasses")
        e = P.um_by_hash.get(mh)
        if e is None:
            raise so.DBError(f"Urbz has no model {mh:#x}")
        if mh in self.s2_models or h(e.name + "_lod") in self.s2_models:
            return None
        ver, mname, body = modl.urbz_split(P.um.payload(e))
        if cat in BAKE:
            return self._baked(cat, mname, sex, body)
        body = modl.urbz_to_s2(body)
        if cat in FIT_CATEGORIES:
            body = self._fit_to_face(body, sex)
        if cat in LATTICE_FROM:
            lo, hi = vertex_bounds(body)
            lo = [v - LATTICE_MARGIN for v in lo]
            hi = [v + LATTICE_MARGIN for v in hi]
            body = replace_lattices(body, covering_lattices(self._native_lattices(cat, sex), lo, hi))
        body = bytearray(body)
        layout = prim_layout(bytes(body), modl.S2_VERSION)
        weight, alpha = {}, set()
        for fl, so_, uvs in layout:
            sh = struct.unpack_from("<I", body, so_)[0]
            sname = self.ush_names.get(sh, "")
            if "skin" in sname or sname == "default":
                continue
            tname = self._urbz_texture_of(sh)
            if tname and not tname.lower().startswith("reflection"):
                weight[tname] = weight.get(tname, 0) + max(sum(n for _, n in uvs), 1)
                if "_alpha" in sname.lower():
                    alpha.add(tname)
        main = max(weight, key=weight.get) if weight else None
        if cat == "hair" and main is None:
            return False
        if cat == "hair":
            r = self._hair_atlas(mname, sex, body, layout, sorted(weight, key=weight.get, reverse=True), alpha)
            if r:
                return r
        cas_tex = self._cas_texture(main, cat, main in alpha) if main else None
        for fl, so_, uvs in layout:
            sh = struct.unpack_from("<I", body, so_)[0]
            sname = self.ush_names.get(sh, "")
            if "skin" in sname and head and fl & 2 and not fl & 0x10:
                struct.pack_into("<I", body, so_, h(FACE[sex]))
                u, v = SCALP_UV[sex]
                step = 16 if fl & 0x40 else 8
                for at, n in uvs:
                    for i in range(n):
                        struct.pack_into("<ff", body, at + i * step, u, v)
                        if fl & 0x40:
                            struct.pack_into("<ff", body, at + i * step + 8, u, v)
                continue
            if sh not in P.U.sh:
                raise so.DBError(f"{mname}: shader {sh:#x} not in Urbz")
            if cat == "hair" and self._urbz_texture_of(sh) == main:
                nh = self._hair_shader(sh, sex, cas_tex)
            else:
                nh, _ = self._shader(sh)
            struct.pack_into("<I", body, so_, nh)
        body = bytes(body)
        modl.parse(body, modl.S2_VERSION)
        for n in (mname, mname + "_lod"):
            self.entries.append(("Models", n, modl.s2_record("MODL", n, body)))
        return mname, cas_tex

    def _fit_to_face(self, body, sex):
        key = ("fit", sex)
        if key not in self.shaders_done:
            P = self.P
            ub = modl.urbz_split(P.um.payload(P.um.find(FACES[sex][0])))[2]
            g = P.g["models.arc"]
            sb = modl.s2_split(g.payload(g.find(FACES[sex][1])))[2]
            uf = [struct.unpack_from("<3f", ub, a) for a in vertex_offsets(ub, 3)]
            sf = [struct.unpack_from("<3f", sb, a) for a in vertex_offsets(sb)]
            self.shaders_done[key] = HeadFit(uf, sf)
        fit = self.shaders_done[key]
        body = bytearray(body)
        offs = vertex_offsets(bytes(body))
        if offs:
            new = fit([struct.unpack_from("<3f", body, a) for a in offs])
            for a, v in zip(offs, new):
                struct.pack_into("<3f", body, a, *map(float, v))
        return bytes(body)

    def _texture_image(self, tname, keep_alpha):
        P = self.P
        e = P.U.textures.find(tname)
        if e is not None:
            body = modl.urbz_split(P.U.textures.payload(e))[2]
        else:
            body = modl.s2_split(P.S.textures.payload(P.S.tx[h(tname)]))[2]
        img = txfl.decode(body)
        if not keep_alpha:
            img.putalpha(255)
        return img

    def _part_key(self, sh):
        """Strip key of an Urbz part shader: (texture, mode), mode 'alpha'
        (its alpha is transparency), 'tint' (tinted grey) or 'plain' (alpha
        is a shine mask). Urbz uses one texture under several of these, so
        strips go by key, not by texture. None for skin, placeholders and
        reflection maps."""
        sname = self.ush_names.get(sh, "").lower()
        if "skin" in sname or sname == "default":
            return None
        t = self._urbz_texture_of(sh)
        if not t or t.lower().startswith("reflection"):
            return None
        return (t, "alpha" if "_alpha" in sname else "tint" if "_tint" in sname else "plain")

    def _part_keys(self, body, layout):
        """{key: vertex count} and {key: 9 tint colours} of a part."""
        weight, tints = {}, {}
        for fl, so_, uvs in layout:
            sh = struct.unpack_from("<I", body, so_)[0]
            k = self._part_key(sh)
            if k is None:
                continue
            weight[k] = weight.get(k, 0) + max(sum(c for _, c in uvs), 1)
            if k[1] == "tint" and k not in tints:
                tb = self._urbz_shader_body(sh)[1]
                tints[k] = [struct.unpack_from("<I", tb, TINT_AT + 4 * i)[0] for i in range(TINTS)]
        return weight, tints

    def _strips(self, body, layout, keys, cloth_width):
        """Strip layout of a part's keys in one texture, u only (v keeps
        wrapping): each key gets a strip holding as many copies side by side
        as its u range spans (MAX_REPEAT at most), width proportional.
        Returns ({key: (start, unit, kmin, repeats)}, [(prim offset, uvs,
        step, uv sets, key)]) or None."""
        span = {}
        prims = []
        for fl, so_, uvs in layout:
            k = self._part_key(struct.unpack_from("<I", body, so_)[0])
            if k not in keys:
                continue
            if not fl & 2 or fl & 0x10:
                return None
            step = 16 if fl & 0x40 else 8
            sets = (0, 8) if fl & 0x40 else (0,)
            us = [struct.unpack_from("<f", body, at + i * step + o)[0] for at, c in uvs for i in range(c) for o in sets]
            if us:
                lo, hi = span.get(k, (1e9, -1e9))
                span[k] = (min(lo, min(us)), max(hi, max(us)))
            prims.append((so_, uvs, step, sets, k))
        reps = {}
        for k in keys:
            lo, hi = span.get(k, (0, 1))
            f = math.floor(lo + 1e-4)
            r = max(1, math.ceil(hi - 1e-4) - f)
            if r > MAX_REPEAT:
                return None
            reps[k] = (f, r)
        unit = cloth_width / sum(r for _, r in reps.values())
        plan, x = {}, 0.0
        for k in keys:
            f, r = reps[k]
            plan[k] = (x, unit, f, r)
            x += unit * r
        return plan, prims

    def _strip_image(self, keys, plan, W, H, tint=None):
        atlas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k in keys:
            x, unit, f, r = plan[k]
            tw = max(1, round(unit * W))
            im = self._texture_image(k[0], k[1] == "alpha").resize((tw, H), Image.LANCZOS)
            if tint and k in tint:
                im = txfl.tint(im, tint[k])
            for j in range(r):
                atlas.paste(im, (round((x + j * unit) * W), 0))
        return atlas

    @staticmethod
    def _remap(body, plan, prims):
        for so_, uvs, step, sets, t in prims:
            x, unit, k, r = plan[t]
            for at, c in uvs:
                for i in range(c):
                    for o in sets:
                        a = at + i * step + o
                        u = struct.unpack_from("<f", body, a)[0]
                        struct.pack_into("<f", body, a, x + (u - k) * unit)

    def _hair_atlas(self, mname, sex, body, layout, texs=None, alpha=None):
        """A hair the way Maxis's are: every non-skin prim on one hair
        shader and one texture, here the part's textures side by side in
        vertical strips (u remapped into its strip; v keeps wrapping), in
        HAIR_TINTS colours. Returns (model name, [colour textures]), or None
        when a prim's u spans more than one texture width (it tiles)."""
        weight, tints = self._part_keys(body, layout)
        keys = sorted(weight, key=weight.get, reverse=True)
        if len(keys) == 1:
            # one texture: the hair shader wraps like Urbz's, so the UVs stay
            # as they are and the texture keeps its whole width (strips of
            # copies squeezed a u range of 3 into a third of the 128 pixels;
            # past MAX_REPEAT the hair fell back to one colour)
            plan, prims = {keys[0]: (0.0, 1.0, 0, 1)}, []
        else:
            r = self._strips(body, layout, keys, 1.0)
            if r is None:
                return None
            plan, prims = r
        size, levels = CAS_TEXTURE["hair"]
        atlas = self._strip_image(keys, plan, 256 * max(1, len(keys)), 256,
                                  {k: c[0] for k, c in tints.items()})
        names = []
        for j, tint in enumerate(HAIR_TINTS):
            img = atlas if tint is None else txfl.recolour(atlas, tint)
            name = f"{PREFIX}{mname}_c{j}"
            for nm, s_, lv in ((name, size, levels), (name + "_game", size // 2, levels - 1)):
                self.entries.append(("Textures", nm, modl.s2_record("TXFL", nm, txfl.encode_p8(img, s_, s_, lv))))
            names.append(name)
        shader = PREFIX + mname + "_hair"
        self.P._from_template(HAIR_TEMPLATE[sex], shader, names[0], self.entries)
        for fl, so_, uvs in layout:
            sname = self.ush_names.get(struct.unpack_from("<I", body, so_)[0], "")
            if "skin" not in sname:
                struct.pack_into("<I", body, so_, h(shader))
        self._remap(body, plan, prims)
        for fl, so_, uvs in layout:
            sname = self.ush_names.get(struct.unpack_from("<I", body, so_)[0], "")
            if "skin" in sname and fl & 2 and not fl & 0x10:
                self._scalp(body, so_, uvs, fl, sex)
        body = bytes(body)
        modl.parse(body, modl.S2_VERSION)
        for nm in (mname, mname + "_lod"):
            self.entries.append(("Models", nm, modl.s2_record("MODL", nm, body)))
        return mname, names

    def _bake_target(self, name, size):
        key = ("baketarget", name)
        if key not in self.shaders_done:
            import clothbake
            g = self.P.g["models.arc"]
            body = modl.s2_split(g.payload(g.find(name)))[2]
            W, H, _ = BAKE_SIZE[size]
            self.shaders_done[key] = clothbake.Target(clothbake.read_mesh(body, modl.S2_VERSION), W, H)
        return self.shaders_done[key]

    def _baked(self, cat, mname, sex, urbz_body):
        """A Urbz top or lower body painted onto Maxis models (clothbake).
        Returns (mname, {'models': {slot field: model}, 'lists': {slot field:
        [texture names]}}) or False (no cloth texture)."""
        import clothbake
        try:
            src = clothbake.Source(clothbake.read_mesh(urbz_body, modl.URBZ_VERSION), self._part_key)
        except ValueError:
            return False
        if not src.keys:
            return False
        tints = {}
        for p in clothbake.read_mesh(urbz_body, modl.URBZ_VERSION):
            k = self._part_key(p["shader"])
            if k and k[1] == "tint" and k not in tints:
                tb = self._urbz_shader_body(p["shader"])[1]
                tints[k] = [struct.unpack_from("<I", tb, TINT_AT + 4 * i)[0] for i in range(TINTS)]
        from objport import hash_refs
        refl = set()
        for p in clothbake.read_mesh(urbz_body, modl.URBZ_VERSION):
            k = self._part_key(p["shader"])
            if k and k[1] != "alpha" and k not in refl:
                tb = self._urbz_shader_body(p["shader"])[1]
                if any(self.P.U.tx[th].name.lower().startswith("reflection")
                       for _, th in hash_refs(tb, self.P.U.tx)):
                    refl.add(k)
        base = {k[0]: self._texture_image(k[0], k[1] == "alpha") for k in src.keys}
        cov = {}
        for i, k in enumerate(src.keys):
            W0, H0 = base[k[0]].size
            cov[k] = clothbake.coverage(src, i, W0, H0)
        images = []
        for j in range(TINTS if tints else 1):
            imgs = {}
            for k in src.keys:
                im = base[k[0]]
                if k in tints:
                    im = txfl.tint(im, tints[k][j])
                imgs[k] = clothbake.bleed_source(np.asarray(im.convert("RGBA"), np.float32) / 255, cov[k])
            images.append(imgs)
        # reflection masks: Maxis's _rfl textures carry the amount in alpha
        shine = {}
        for k in src.keys:
            W0, H0 = base[k[0]].size
            m = np.zeros((H0, W0, 4), np.float32)
            m[..., :3] = np.array(RFL_RGB, np.float32) / 255
            if k in refl:
                a = np.asarray(self._texture_image(k[0], True).convert("RGBA"), np.float32)[..., 3] / 255
                m[..., 3] = a * RFL_GAIN
            shine[k] = clothbake.bleed_source(m, cov[k])
        opaque = {k for k in src.keys if k[1] != "alpha"}
        models = BAKE[cat][sex]
        if cat == "upper_body":
            parts = [("ti", models["ti"]), ("sl", models["sl"])]
        else:
            kind = next((s for s, names in SKIRTS.items() if mname in names), "pants")
            parts = [(kind, models[kind])]
        lists, rfls = {}, {}
        for size, model in parts:
            W, H, levels = BAKE_SIZE[size]
            outs = clothbake.bake(src, self._bake_target(model, size), images, opaque)
            names = []
            for j, arr in enumerate(outs):
                img = Image.fromarray(arr, "RGBA")
                nm0 = f"{PREFIX}{mname}_{size}" + (f"_c{j}" if len(outs) > 1 else "")
                for nm, w, hgt, lv in ((nm0, W, H, levels), (nm0 + "_game", W // 2, H // 2, levels - 1)):
                    self.entries.append(("Textures", nm, modl.s2_record(
                        "TXFL", nm, txfl.encode_p8(img, w, hgt, lv, binary_alpha=True))))
                names.append(nm0)
            lists[size] = (model, names)
            rfls[size] = None
            if refl:
                arr, = clothbake.bake(src, self._bake_target(model, size), [shine], set(), binary=False)
                if arr[..., 3].max() >= RFL_MIN:
                    img = Image.fromarray(arr, "RGBA")
                    nm0 = f"{PREFIX}{mname}_{size}_rfl"
                    for nm, w, hgt, lv in ((nm0, W, H, levels), (nm0 + "_game", W // 2, H // 2, levels - 1)):
                        self.entries.append(("Textures", nm, modl.s2_record(
                            "TXFL", nm, txfl.encode_p8(img, w, hgt, lv))))
                    rfls[size] = nm0
        return mname, {"cat": cat, "parts": lists, "rfl": rfls, "ts": models.get("ts")}

    def _scalp(self, body, so_, uvs, fl, sex):
        struct.pack_into("<I", body, so_, h(FACE[sex]))
        u, v = SCALP_UV[sex]
        step = 16 if fl & 0x40 else 8
        for at, n in uvs:
            for i in range(n):
                struct.pack_into("<ff", body, at + i * step, u, v)
                if fl & 0x40:
                    struct.pack_into("<ff", body, at + i * step + 8, u, v)

    def icon(self, ih, fallback):
        P = self.P
        if ih in P.U.tx:
            return h(P._urbz_texture(P.U.tx[ih].name, self.entries))
        return h(fallback)

    # -- catalog ----------------------------------------------------------
    def _extend(self, sex, field, size, new_elems):
        """Replace the Sims 2 array at SimPartsS2C[sex]+field by a copy with
        new_elems appended. new_elems: [(bytes, pointer offsets)]."""
        C = self.C
        fa = C.inst("Sim::SimPartsS2C", sex) + field
        p = C.u32(fa)
        n = C.u32(p - 4)
        data = bytearray(C.b0[p:p + n * size])
        rel = [o for o in range(0, n * size, 4) if (p + o) in C.ptrs]
        ndata, nrel = bytearray(), []
        for b, prel in new_elems:
            nrel += [len(ndata) + o for o in prel]
            ndata += b
        if self.first:
            # test builds: the ported parts first in the catalog, easy to reach with the pad
            rel = nrel + [len(ndata) + o for o in rel]
            data = ndata + data
        else:
            rel += [len(data) + o for o in nrel]
            data += ndata
        q = C.add_array(bytes(data), size, rel)
        C.set_ptr(fa, q)
        return n, n + len(new_elems)

    def _list(self, hashes):
        return self.C.add_array(struct.pack(f"<{len(hashes)}I", *hashes), 4)

    def element(self, cat, mname, tex, icon):
        mh = h(mname)
        L = self._list
        if cat == "upper_body":
            ti, ti_tex = tex["parts"]["ti"]
            sl, sl_tex = tex["parts"]["sl"]
            n = len(ti_tex)
            z = L([0] * n)
            rf = {k: (L([h(v)] * n) if v else z) for k, v in tex.get("rfl", {}).items()}
            lists = [L([h(x) for x in ti_tex]), rf.get("ti", z), L([h(x) for x in sl_tex]), rf.get("sl", z),
                     z, z, z, z,
                     self.C.add_array(b"" * n, 1)]
            w = [h(ti), h(sl), icon] + lists + [0xFAFAFA00, 0, h(tex["ts"]), 0, 0]
            return struct.pack("<17I", *w), [12 + 4 * i for i in range(9)]
        if cat == "lower_body":
            (kind, (model, names)), = tex["parts"].items()
            slot = LOWER_SLOT[kind]
            z = L([0] * len(names))
            lists = [z] * 8
            lists[2 * slot] = L([h(x) for x in names])
            if tex.get("rfl", {}).get(kind):
                lists[2 * slot + 1] = L([h(tex["rfl"][kind])] * len(names))
            models = [0, 0, 0, 0]
            models[slot] = h(model)
            w = models + [icon] + lists + [0, 0xFAFAFA00]
            return struct.pack("<15I", *w), [20 + 4 * i for i in range(8)]
        if cat == "hair":
            hs = [h(x) for x in tex] if isinstance(tex, list) else [h(tex) if tex else 0] * HAIR_COLOURS
            w = [mh, mh, 0, 0, 0, icon, L(hs), L([0] * len(hs)), 0xFAFAFA00, 0]
            return struct.pack("<10I", *w), [24, 28]
        if isinstance(tex, list):
            tex = tex[0]
        t = [h(tex) if tex else 0]
        z = [0]
        if cat == "hair":
            return struct.pack("<10I", *w), [24, 28]
        if cat == "shoes":
            w = [mh, 0, icon, L(t), L(z), 0, 0xFAFAFA00]
            return struct.pack("<7I", *w), [12, 16]
        if cat == "facial_hair":
            # Maxis's beards have empty lists: this slot's list is a texture laid over the
            # face composite (only the costumes' masks use it); a beard texture there
            # painted the whole face
            t = z = []
        # facial hair, glasses
        w = [mh, icon, 0xFAFAFA00, 0, L(t), L(z)]
        return struct.pack("<6I", *w), [16, 20]

    def run(self, spec):
        cats = spec.get("categories", list(CATEGORIES))
        self.first = bool(spec.get("first"))
        report = []
        for cat in cats:
            field, size, ufields = CATEGORIES[cat]
            for sex in (0, 1):
                if cat == "facial_hair" and sex == 0:
                    continue              # Sims 2 female +0x00 is make-up
                new, skipped, no_tex = [], 0, []
                seen = set()
                for uf in ufields:
                    up = self.U.u32(self.U.inst("Sim::SimParts", sex) + uf)
                    for k in range(self.U.u32(up - 4)):
                        stride, icon_at = U_LAYOUT.get(cat, (U_STRIDE, 12))
                        a = up + k * stride
                        mh, ih = self.U.u32(a), self.U.u32(a + icon_at)
                        if not mh or mh in seen:
                            continue
                        seen.add(mh)
                        r = self.part_model(mh, sex, cat)
                        if r is None:
                            skipped += 1
                            continue
                        if r is False:
                            no_tex.append(self.P.um_by_hash[mh].name)
                            continue
                        mname, tex = r
                        icon = self.icon(ih, "place_wear_nothing_action_queue")
                        new.append(self.element(cat, mname, tex, icon))
                if new:
                    before, after = self._extend(sex, field, size, new)
                    report.append(f"{cat} {'fm'[sex]}: {before} -> {after}"
                                  + (f" ({skipped} skipped: name in Sims 2)" if skipped else "")
                                  + (f" (left out, no own texture or tiling: {', '.join(no_tex)})" if no_tex else ""))
        return report


objport_SHDR_SIZE = 228


def port_cas(P, spec):
    """objport.Porter P: add the Urbz parts to CreateASim and their art to
    the global arcs."""
    from objport import GLOBALS, dedupe
    cp = CasPorter(P)
    report = cp.run(spec)
    P.q.put("CreateASim", cp.C.serialize())
    added = {}
    for section, fname in GLOBALS:
        g = P.g[fname]
        have = {x.hash for x in g.entries}
        n = 0
        for sec, rname, rec in dedupe(cp.entries):
            if sec == section and h(rname) not in have:
                g.put(rname, rec)
                have.add(h(rname))
                n += 1
        if n:
            P.changed.add(fname)
        added[fname] = n
    for r in report:
        print(f"cas: {r}")
    print("cas: global " + ", ".join(f"{k} +{v}" for k, v in added.items()))
