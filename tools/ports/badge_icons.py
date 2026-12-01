#!/usr/bin/env python3
"""A badge on the Buy-catalog icon of every ported object, so Urbz and Bustin' Out furniture can be
told apart from the Sims 2 one: a disc at the bottom right with a white letter, "U" on purple for
The Urbz and "B" on orange for Bustin' Out.

    python -I tools/ports/badge_icons.py <full data dir> <out dir>

Run on a full data folder after the taxi patch (assemble_full.py / assemble_overlay.py output).
The game of each ported object comes from its manifest (tools/ports/urbz.json, bo.json: the DST
names); a ResFile named zzz* that no manifest lists is an error.

The icon is ObjDefinition::ResData+0x1C, the name hash of a shader and a texture with the same name
(<x>_action_queue), 64x64 with 4 levels, DXT3 or P8. Per ResData of a ported object:
- own icon (the texture is in the object's DTST with the same bytes as the global one, and no
  native ResData uses it): painted in place, in the global textures.arc and in every DTST that has it;
- shared icon (a native Sims 2 one: 49 Urbz ResData point at groovy_loveseat_action_queue and the
  like), or one whose global texture is a native one (electronics_vending_drink_redbull), or no
  texture at all (the dishwasher's shader has only colour variants: <shader>_color_0 is used):
  a copy named <ResData key>_action_queue, texture and shader (the manifests' icon_template with its
  texture reference changed), into the global textures/shaders.arc and the object's DTST (before
  its first model), and ResData+0x1C is changed to it. Later, a rendered icon can replace that
  texture under the same name.
Every painted texture is re-encoded as P8 (txfl.encode_p8), like the 198 Urbz icons that already
are. An icon that already has the badge is left alone, so running it twice changes nothing.

Writes <out>/quickdat.arc, textures.arc, shaders.arc, datasets.arc and index.ind (rebuilt against
<out> first, then <full data dir>). --sheet PNG saves every painted icon on one contact sheet.
Not covered: Urbz floors and walls (Build) and clothes (Create a Sim).
"""
import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import arc  # noqa: E402
import modl  # noqa: E402
import simsobjects as so  # noqa: E402
import txfl  # noqa: E402

MANIFESTS = (("urbz.json", "U"), ("bo.json", "B"))
FILL = {"U": (122, 58, 196), "B": (240, 120, 16)}         # disc colour per game
RIM = (24, 24, 24, 170)                                     # thin dark edge, for light icons
RING = (255, 255, 255, 255)                                 # white ring, for dark icons
GLYPH = {"U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
         "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110")}
ICON = 64
R_OUT, R_RING, R_FILL = 11.0, 10.0, 9.0                     # disc radii in icon pixels
CX = CY = ICON - 1 - R_OUT                                  # bottom right, 1 px margin
SS = 4                                                      # supersampling of the disc edge
DTST_NAME = 0x40
OBJD_FIELD, OBJD_RESDATA = so.OBJD_FIELD, so.OBJD_RESDATA


def h(name):
    return arc.name_hash(name)


# -- the badge ----------------------------------------------------------------

def badge(game):
    """(RGBA float image of the badge over transparent, core mask where it is fully opaque)."""
    n = ICON * SS
    c = (np.arange(n) + 0.5) / SS
    d = np.hypot(c[None, :] - CX, c[:, None] - CY)
    img = np.zeros((n, n, 4), np.float32)
    img[d < R_OUT] = RIM
    img[d < R_RING] = RING
    img[d < R_FILL] = FILL[game] + (255,)
    img = img.reshape(ICON, SS, ICON, SS, 4)
    a = img[..., 3:4]
    rgb = (img[..., :3] * a).sum((1, 3)) / np.maximum(a.sum((1, 3)), 1e-6)
    out = np.concatenate([rgb, a.mean((1, 3))], -1)
    rows = GLYPH[game]
    x0, y0 = round(CX - len(rows[0])), round(CY - len(rows))  # 5x7 at scale 2, centred
    for y, row in enumerate(rows):
        for x, bit in enumerate(row):
            if bit == "1":
                out[y0 + 2 * y:y0 + 2 * y + 2, x0 + 2 * x:x0 + 2 * x + 2] = (255, 255, 255, 255)
    core = out[:, :, 3] >= 254.5
    return out, core


BADGES = {g: badge(g) for g in FILL}


def paint(img, game):
    """img (PIL RGBA 64x64) with the badge composited over it."""
    b, _ = BADGES[game]
    a = np.array(img.convert("RGBA"), np.float32)
    ba = b[:, :, 3:4] / 255
    aa = a[:, :, 3:4] / 255
    out_a = ba + aa * (1 - ba)
    rgb = (b[:, :, :3] * ba + a[:, :, :3] * aa * (1 - ba)) / np.maximum(out_a, 1e-6)
    return Image.fromarray(np.clip(np.concatenate([rgb, out_a * 255], -1) + 0.5, 0, 255).astype(np.uint8), "RGBA")


def has_badge(img, game):
    b, core = BADGES[game]
    a = np.array(img.convert("RGBA"), np.float32)
    return float(np.abs(a[core] - b[core]).mean()) < 12


def badged_body(body, game, picture=None):
    """(new TXFL body, image as seen) or (None, image) if it already has the badge.
    Icons are stored upside down (the catalog draws them flipped: a sofa decodes legs up), so the
    badge goes on the flipped image; build36 painted it unflipped and the game showed it top right
    with the U as an n. picture: an image as seen (render_icons.py) instead of the body's."""
    levels = max(body[0x16], 1)
    if picture is None:
        w, hh = txfl.size(body)
        if (w, hh) != (ICON, ICON):
            raise SystemExit(f"icon of {w}x{hh}, expected {ICON}x{ICON}")
        seen = txfl.decode(body).transpose(Image.FLIP_TOP_BOTTOM)
        if has_badge(seen, game):
            return None, seen
    else:
        seen = picture.convert("RGBA").resize((ICON, ICON), Image.LANCZOS)
    new = paint(seen, game)
    return txfl.encode_p8(new.transpose(Image.FLIP_TOP_BOTTOM), ICON, ICON, levels), new


# -- DTST records ---------------------------------------------------------------

def dtst_split(rec):
    """(record header bytes, DTST body prefix, [(section, name, record)]) of a datasets.arc record."""
    nl = struct.unpack_from("<I", rec, 12)[0]
    head = rec[:16 + nl]
    body = rec[20 + nl:]
    n = struct.unpack_from("<I", body, DTST_NAME)[0]
    p, ents = DTST_NAME + 4, []
    for _ in range(n):
        sec = body[p:p + 0x20].split(b"\0")[0].decode("latin1")
        _, size, pad = struct.unpack_from("<III", body, p + 0x20)
        if pad:
            raise SystemExit("DTST entry with padding: not written by objport")
        p += 0x2C
        r = body[p:p + size]
        ents.append((sec, modl.s2_split(r)[1], bytes(r)))
        p += size
    if p != len(body):
        raise SystemExit(f"DTST parse ended at {p:#x} of {len(body):#x}")
    return head, body[:DTST_NAME], ents


def dtst_join(head, prefix, ents):
    out = bytearray(prefix)
    out += struct.pack("<I", len(ents))
    for sec, name, r in ents:
        out += sec.encode("latin1").ljust(0x20, b"\0")
        out += struct.pack("<III", h(name), len(r), 0)
        out += r
    return bytes(head) + struct.pack("<I", len(out)) + bytes(out)


# -- main -----------------------------------------------------------------------

def manifest_games():
    games = {}
    for fname, g in MANIFESTS:
        m = json.loads((HERE / fname).read_text(encoding="utf-8"))
        prefix = m.get("prefix", "zzz_")
        for o in m["objects"]:
            games[o.get("dst", prefix + o["model"])] = g
    return games


class Scan:
    """The data folder's SimsObjects, textures/shaders/datasets.arc and its ported ResData."""

    def __init__(self, D):
        D = Path(D)
        self.q = q = arc.load(D / "quickdat.arc")
        self.db = db = so.SimsObjects(q.payload(q.find("SimsObjects")))
        self.tex, self.shd, self.ds = tex, shd, ds = [arc.load(D / f) for f in ("textures.arc", "shaders.arc", "datasets.arc")]
        self.tx = tx = {e.hash: e for e in tex.entries}
        self.sh = sh = {e.hash: e for e in shd.entries}
        games = manifest_games()

        # ported ResFiles -> their ResData (index, key) through the ObjDefinitions
        rd_data, _, n_rd, rd_size = db.tinfo("ObjDefinition::ResData")
        self.ported = ported = {}                                    # ResData index -> (ResFile name, game)
        for i in range(db.tinfo("ResFile")[2]):
            name = db.key("ResFile", i)
            if not name.startswith("zzz"):
                continue
            if name not in games:
                raise SystemExit(f"ResFile {name!r} is in no manifest")
            n, first = db.array(db.u32(db.inst("ResFile", i) + OBJD_FIELD))
            for k in range(n):
                r = db.u32(db.u32(first + 4 * k) + OBJD_RESDATA)
                if r:
                    ported[(r - rd_data) // rd_size] = (name, games[name])
        self.native_icons = native_icons = {db.u32(db.inst("ObjDefinition::ResData", i) + so.RESDATA_ICON)
                        for i in range(n_rd) if i not in ported}

        self.dtsts = dtsts = {}                                     # ResFile name -> [head, prefix, entries]

        def dtst(name):
            if name not in dtsts:
                dtsts[name] = list(dtst_split(ds.payload(ds.find(name))))
            return dtsts[name]

        def global_body(ic):
            return modl.s2_split(tex.payload(tx[ic]))[2]

        def own(ic, rf):
            if ic in native_icons or ic not in tx:
                return False
            g = tex.payload(tx[ic])
            return any(r == g for s, n, r in dtst(rf)[2] if s == "Textures" and h(n) == ic)
        self.dtst, self.global_body, self.own = dtst, global_body, own

    def plan(self):
        """[(ResData index, key, ResFile, game, icon hash, 'own' | 'copy')]; a copy made by an
        earlier run (<key>_action_queue) counts as a copy, so a new picture can replace it."""
        out = []
        for ri in sorted(self.ported):
            rf, game = self.ported[ri]
            ic = self.db.u32(self.db.inst("ObjDefinition::ResData", ri) + so.RESDATA_ICON)
            key = self.db.key("ObjDefinition::ResData", ri)
            kind = "own" if self.own(ic, rf) and ic != h(f"{key}_action_queue") else "copy"
            out.append((ri, key, rf, game, ic, kind))
        return out


def icon_plan(D):
    """[(ResData key, 'own' | 'copy')] of every ported object's icon."""
    return [(k, kind) for _, k, _, _, _, kind in Scan(D).plan()]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("data")
    p.add_argument("out")
    p.add_argument("--sheet", help="contact sheet PNG of the painted icons")
    p.add_argument("--icons", help="folder of <ResData key>.png pictures (render_icons.py, as seen, "
                                   "no badge) for the copied icons, instead of the shared native one")
    a = p.parse_args()
    D, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    S = Scan(D)
    q, db, tex, shd, ds, tx, sh = S.q, S.db, S.tex, S.shd, S.ds, S.tx, S.sh
    ported, dtst, global_body, own = S.ported, S.dtst, S.global_body, S.own
    dtsts = S.dtsts
    pictures = {f.stem: f for f in Path(a.icons).glob("*.png")} if a.icons else {}

    template = json.loads((HERE / "urbz.json").read_text(encoding="utf-8"))["defaults"]["icon_template"]
    _, _, tbody = modl.s2_split(shd.payload(shd.find(template)))
    trefs = [i for i in range(0, len(tbody) - 3) if struct.unpack_from("<I", tbody, i)[0] in tx]
    if len(trefs) != 1:
        raise SystemExit(f"template {template!r} references {len(trefs)} textures")

    painted, copied, kept, sheet = {}, 0, 0, []
    by_icon = {}
    for ri in sorted(ported):
        rf, game = ported[ri]
        ic = db.u32(db.inst("ObjDefinition::ResData", ri) + so.RESDATA_ICON)
        key = db.key("ObjDefinition::ResData", ri)
        pic = pictures.get(key)
        if own(ic, rf) and not (pic and ic == h(f"{key}_action_queue")):
            by_icon.setdefault(ic, []).append((rf, game))
            continue
        # a copy under the ResData's own name
        name = f"{key}_action_queue"
        again = ic == h(name)                  # an earlier copy, redrawn from a new picture
        if h(name) in tx and not again:
            raise SystemExit(f"{name!r} exists but {key} does not use it")
        if ic in tx:
            src = global_body(ic)
        else:
            s = sh.get(ic)
            alt = h(s.name + "_color_0") if s else None
            if alt not in tx:
                raise SystemExit(f"{key}: icon {ic:#x} has no texture and no colour variant")
            src = global_body(alt)
        body, img = badged_body(src, game, Image.open(pic) if pic else None)
        if body is None:                       # a native icon with this badge? only if painted twice
            body = src
        trec = modl.s2_record("TXFL", name, body)
        sbody = bytearray(tbody)
        struct.pack_into("<I", sbody, trefs[0], h(name))
        srec = modl.s2_record("SHDR", name, bytes(sbody))
        tex.put(name, trec)
        shd.put(name, srec)
        tx[h(name)] = tex.find(name)
        ents = dtst(rf)[2]
        if again:
            ents[:] = [(s_, n_, trec if (s_, n_) == ("Textures", name) else r_) for s_, n_, r_ in ents]
        else:
            at = next((k for k, e in enumerate(ents) if e[0] == "Models"), len(ents))
            ents[at:at] = [("Textures", name, trec), ("Shaders", name, srec)]
        db.set_u32(db.inst("ObjDefinition::ResData", ri) + so.RESDATA_ICON, h(name))
        copied += 1
        sheet.append(img)
        print(f"  copy  {key}: {tx[ic].name if ic in tx else sh[ic].name} -> {name}")

    for ic, users in by_icon.items():
        gs = {g for _, g in users}
        if len(gs) != 1:
            raise SystemExit(f"icon {tx[ic].name!r} shared by objects of two games")
        game = gs.pop()
        e = tx[ic]
        body, img = badged_body(global_body(ic), game)
        if body is None:
            kept += 1
            continue
        rec = modl.s2_record("TXFL", e.name, body)
        tex.put(e.name, rec)
        for rf, _ in users:
            ents = dtst(rf)[2]
            for k, (s, n, r) in enumerate(ents):
                if s == "Textures" and h(n) == ic:
                    ents[k] = (s, n, rec)
        painted[e.name] = game
        sheet.append(img)

    for rf, (head, prefix, ents) in dtsts.items():
        old = ds.find(rf)
        new = dtst_join(head, prefix, ents)
        if new != ds.payload(old):
            ds.put(rf, new)
    q.put("SimsObjects", db.serialize())
    for fname, x in (("quickdat.arc", q), ("textures.arc", tex), ("shaders.arc", shd), ("datasets.arc", ds)):
        (out / fname).write_bytes(x.rebuild())
    idx = (D / "index.ind").read_bytes()
    (out / "index.ind").write_bytes(arc.reindex(idx, str(out), str(D)))
    print(f"ported ResData {len(ported)}: {len(painted)} own icons painted "
          f"(U {sum(g == 'U' for g in painted.values())}, B {sum(g == 'B' for g in painted.values())}), "
          f"{copied} copies, {kept} already badged")
    if a.sheet and sheet:
        cols = 16
        rows = (len(sheet) + cols - 1) // cols
        im = Image.new("RGBA", (cols * ICON, rows * ICON), (90, 120, 160, 255))
        for k, s in enumerate(sheet):
            im.alpha_composite(s, (k % cols * ICON, k // cols * ICON))
        im.save(a.sheet)
        print(f"sheet -> {a.sheet}")


if __name__ == "__main__":
    main()
