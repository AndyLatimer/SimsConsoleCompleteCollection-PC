#!/usr/bin/env python3
"""Draw a ported object's model into a 64x64 Buy-catalog icon, for the objects whose icon is a
copy of another object's (Urbz has no icon of its own for 49 of them; the dishwasher had none).

    python -I tools/ports/render_icons.py <full data dir> <png dir> [--keys KEY ...] [--sheet PNG]

Writes <png dir>/<ObjDefinition::ResData key>.png as the catalog shows it (upright, no badge);
badge_icons.py --icons <png dir> turns them into the icons. Default keys: every ported ResData
whose icon is not its own (badge_icons.icon_plan).

Software renderer, numpy only:
- MODL v58 (modl.py layout): prims of batches; a batch is a triangle strip, through its u16
  indices when flag 0x20 (index type always 1 = strip). Opcode 1 [joint, slot, ?] binds the
  following batches to a joint (slot 0); weighted batches (opcodes 2/4 .. 3/5) use the joint of
  their first weight's slot.
- Joints: CHRC v9 body = u32 n, then per joint {i32 parent, u32 m, m x u32 children, f32 t[3],
  f32 q[4] (x,y,z,w), u8, 2 x 4x4 f32, name cstr} (joint 0's parent is -1). The rest pose is in
  t/q; the object's first graphic-state animation (ResData models[2]) overrides it at frame 0:
  ANIM track i (32 bytes, 8 u32 indices into the key floats, 0 = none) of joint i has the
  rotation at [0] (4 floats, x,y,z,w) and the translation at [2]. A Maxis fridge's case is
  modelled around its joint and lifted 1.07 by the "off" animation.
- Each prim's shader names its texture (the u32 of the shader body that is a texture hash, not a
  reflection map). Alpha cuts out on shaders named *alpha*, *fence*, *leaf*/*leaves*, *plant*,
  *chain*, or when the texture's alpha is nearly 1-bit with holes (a cowhide rug); otherwise it
  is a shine mask (a smooth ramp) and is ignored.
- Orthographic camera at the angle of the Sims 2 icons (YAW, PITCH, calibrated against native
  objects' icons), soft light from the upper left, 4x supersampling, fitted to the icon with
  MARGIN pixels.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import arc  # noqa: E402
import modl  # noqa: E402
import simsobjects as so  # noqa: E402
import txfl  # noqa: E402

ICON = 64
SS = 4
YAW, PITCH = 220.0, 35.0       # degrees: best silhouette match with 7 native icons (mean IoU 0.86)
MARGIN = 4.0                    # the longer side gets 56 px, like most native icons (50-62)
LIGHT = np.array([-0.45, -0.55, 0.70])
CUTOUT_WORDS = ("alpha", "fence", "leaf", "leaves", "plant", "chain")


def h(name):
    return arc.name_hash(name)


# -- model -----------------------------------------------------------------------

def _lattice_end(body):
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
    return r


def read_model(body):
    """[{'shader', 'batches': [{'pos', 'uv', 'nrm', 'tris', 'joints', 'w'}]}] of a v58 model body:
    joints = the joint of each of the 4 slots, w = (nv,4) slot weights or None (all on slot 0)."""
    r = _lattice_end(body)
    for per in (80, 96):
        for _ in range(r.u32()):
            if r.u32() == 0:
                r.skip(64)
                r.u32()
                r.skip(r.u32() * per)
    r.skip(r.u32() * 28)
    r.u8()
    scale = r.f32()
    prims = []
    for _ in range(r.u32()):
        r.u32()
        for _ in range(r.u32()):
            fl, sh = r.u32(), r.u32()
            r.skip(r.u32())
            r.u32()
            weights, slots, batches = False, {0: 0, 1: 1, 2: 2, 3: 3}, []
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    b = {}
                    if fl & 0x10:
                        b["pos"] = np.frombuffer(body, "<i2", nv * 4, r.p).reshape(nv, 4)[:, :3] * scale
                        r.p += nv * 8
                    else:
                        b["pos"] = np.frombuffer(body, "<f4", nv * 4, r.p).reshape(nv, 4)[:, :3].astype(float)
                        r.p += nv * 16
                    b["uv"] = None
                    if fl & 2:
                        k = 4 if fl & 0x40 else 2
                        if fl & 0x10:
                            b["uv"] = np.frombuffer(body, "<i2", nv * k, r.p).reshape(nv, k)[:, :2] / 4096.0
                            r.p += nv * k * 2
                        else:
                            b["uv"] = np.frombuffer(body, "<f4", nv * k, r.p).reshape(nv, k)[:, :2].astype(float)
                            r.p += nv * k * 4
                    if fl & 4:
                        r.p += nv * 4
                    b["nrm"] = None
                    if fl & 8:
                        b["nrm"] = np.frombuffer(body, "i1", nv * 4, r.p).reshape(nv, 4)[:, :3] / 127.0
                        r.p += nv * 4
                    b["joints"] = [slots[k] for k in range(4)]
                    b["w"] = None
                    if weights:
                        b["w"] = np.frombuffer(body, "u1", nv * 4, r.p).reshape(nv, 4) / 255.0
                        r.p += nv * 4
                    if fl & 0x20:
                        n = r.u32()
                        r.u8()
                        idx = np.frombuffer(body, "<u2", n, r.p).astype(int)
                        r.p += 2 * n
                    else:
                        idx = np.arange(nv)
                    if len(idx) >= 3:
                        i = np.arange(len(idx) - 2)
                        t = np.stack([idx[i], idx[i + 1], idx[i + 2]], 1)
                        t[1::2] = t[1::2][:, [1, 0, 2]]
                        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
                        b["tris"] = t
                        batches.append(b)
                elif op == 1:
                    j, slot = r.b[r.p], r.b[r.p + 1]
                    slots[slot] = j
                    r.skip(3)
                elif op in (2, 4):
                    weights = True
                elif op in (3, 5):
                    weights = False
                elif op == 6:
                    break
                else:
                    raise modl.ModelError(f"bad opcode {op}")
            prims.append({"shader": sh, "batches": batches})
    return prims


# -- skeleton --------------------------------------------------------------------

def read_chrc(body):
    """[(name, parent, t (3,), q (x,y,z,w), 2 x 4x4 matrices)] of a CHRC v9 body."""
    n = struct.unpack_from("<I", body, 0)[0]
    p, out = 4, []
    for _ in range(n):
        par, m = struct.unpack_from("<iI", body, p)
        p += 8 + 4 * m
        t = np.array(struct.unpack_from("<3f", body, p))
        q = np.array(struct.unpack_from("<4f", body, p + 12))
        mats = np.frombuffer(body, "<f4", 32, p + 29).reshape(2, 4, 4).astype(float)
        p += 28 + 1 + 128
        e = body.index(b"\0", p)
        out.append((body[p:e].decode("latin1"), par, t, q, mats))
        p = e + 1
    return out


def anim_rest(body, n):
    """[(t or None, q (x,y,z,w) or None)] for n joints at frame 0 of an ANIM v18 body."""
    nt = struct.unpack_from("<I", body, 28)[0]
    p = 32 + 32 * nt
    nk = struct.unpack_from("<I", body, p + 4)[0]
    keys = np.frombuffer(body, "<f4", nk, p + 8).astype(float)
    out = []
    for i in range(n):
        if i >= nt:
            out.append((None, None))
            continue
        w = struct.unpack_from("<8I", body, 32 + 32 * i)
        q = None
        if w[0] and w[0] + 4 <= nk:
            q = keys[w[0]:w[0] + 4].copy()
        t = keys[w[2]:w[2] + 3].copy() if w[2] and w[2] + 3 <= nk else None
        out.append((t, q))
    return out


def quat_m(q):
    x, y, z, w = q / max(np.linalg.norm(q), 1e-9)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def joint_worlds(chrc, anim=None):
    """(R (n,3,3), T (n,3)) object-space transform of every joint."""
    over = anim_rest(anim, len(chrc)) if anim is not None else [(None, None)] * len(chrc)
    R, T = [None] * len(chrc), [None] * len(chrc)

    def get(j):
        if R[j] is None:
            _, par, t, q, _ = chrc[j]
            at, aq = over[j]
            lr = quat_m(aq if aq is not None else q)
            lt = at if at is not None else t
            if par < 0:
                R[j], T[j] = lr, lt
            else:
                pr, pt = get(par)
                R[j], T[j] = pr @ lr, pr @ lt + pt
        return R[j], T[j]
    for j in range(len(chrc)):
        get(j)
    return np.array(R), np.array(T)


def skin_matrices(chrc, anim=None):
    """(R, T) per joint that move a vertex from the rest pose to the animation's frame 0:
    pose(anim) @ pose(rest)^-1. Vertices are stored in the rest pose (a bed's blanket bones,
    rest-rotated 180 degrees, are not in bone space); a Maxis fridge's rest pose is all identity,
    so its doors come out in joint space as the "off" animation places them."""
    Ra, Ta = joint_worlds(chrc, anim)
    Rr, Tr = joint_worlds(chrc, None)
    R = np.einsum("jab,jcb->jac", Ra, Rr)
    return R, Ta - np.einsum("jab,jb->ja", R, Tr)


# -- scene -----------------------------------------------------------------------

class Data:
    def __init__(self, d):
        d = Path(d)
        self.d = d
        q = arc.load(d / "quickdat.arc")
        self.db = so.SimsObjects(q.payload(q.find("SimsObjects")))
        self.arcs = {k: arc.load(d / f"{k}.arc") for k in ("models", "shaders", "textures", "characte", "animatio")}
        self.by = {k: {e.hash: e for e in a.entries} for k, a in self.arcs.items()}
        self._tex = {}

    def body(self, kind, hsh):
        e = self.by[kind].get(hsh)
        return None if e is None else modl.s2_split(self.arcs[kind].payload(e))[2]

    def name(self, kind, hsh):
        e = self.by[kind].get(hsh)
        return e.name if e else f"{hsh:#x}"

    def resdata(self, key):
        i = self.db.index("ObjDefinition::ResData", key)
        return self.db.inst("ObjDefinition::ResData", i)

    def states(self, key):
        """[(model hash, animation hash)] of a ResData's graphic states."""
        rd = self.resdata(key)
        n, a = self.db.array(self.db.u32(rd + so.RESDATA_MODELS))
        return [struct.unpack_from("<8I", self.db.b0, a + 32 * g)[:3:2] for g in range(n)]

    def texture(self, shader_hash):
        """(RGBA float image (H,W,4) or None, cutout) for a shader."""
        if shader_hash in self._tex:
            return self._tex[shader_hash]
        sb = self.body("shaders", shader_hash)
        sname = self.name("shaders", shader_hash).lower()
        img, cut = None, any(w in sname for w in CUTOUT_WORDS)
        if sb is not None:
            for i in range(0, len(sb) - 3):
                v = struct.unpack_from("<I", sb, i)[0]
                e = self.by["textures"].get(v)
                if e is not None and not e.name.lower().startswith(("reflection", "global_reflection")):
                    tb = modl.s2_split(self.arcs["textures"].payload(e))[2]
                    try:
                        im = txfl.decode(tb)
                    except ValueError:
                        continue
                    img = np.array(im, np.float32) / 255
                    a = img[:, :, 3]
                    if ((a < 0.1) | (a > 0.9)).mean() > 0.9 and (a < 0.1).mean() > 0.03:
                        cut = True                      # near 1-bit alpha with holes: a cutout
                    break
        self._tex[shader_hash] = (img, cut)
        return img, cut

    def mesh(self, key, state=0):
        """Triangles in object space: pos (m,3,3), uv (m,3,2), nrm (m,3,3), prim id (m,), shaders."""
        model, anim = self.states(key)[state]
        body = self.body("models", model)
        if body is None:
            raise SystemExit(f"{key}: model {model:#x} not found")
        prims = read_model(body)
        ch = self.db.u32(self.resdata(key) + so.RESDATA_CHARACTER)
        cb = self.body("characte", ch) if ch else None
        if cb is None:
            return assemble(prims, None, None)
        chrc = read_chrc(cb)
        posed = assemble(prims, *skin_matrices(chrc, self.body("animatio", anim)))
        rest = assemble(prims, *skin_matrices(chrc, None))
        # rigid parts keep their area in any pose; a pose that stretches the mesh (by more than
        # 2 %: 1.14-1.46 on the Urbz futons, whose blanket bones tear; 1.000 on every rigid
        # object) is wrong, and the rest pose is drawn instead
        return rest if area(posed[0]) > 1.02 * area(rest[0]) else posed


def area(P):
    return float(np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() / 2)


def assemble(prims, R, T):
    """Triangles in object space: pos (m,3,3), uv (m,3,2), nrm (m,3,3), prim id (m,), shaders."""
    P, U, N, K, shaders = [], [], [], [], []
    for pi, p in enumerate(prims):
        shaders.append(p["shader"])
        for b in p["batches"]:
            pos, nrm = b["pos"], b["nrm"] if b["nrm"] is not None else np.zeros_like(b["pos"])
            if R is not None:
                w = b["w"] if b["w"] is not None else np.eye(4)[[0] * len(pos)]
                wp, wn = np.zeros_like(pos), np.zeros_like(nrm)
                for k, j in enumerate(b["joints"]):
                    if w[:, k].any() and j < len(R):
                        wp += w[:, k:k + 1] * (pos @ R[j].T + T[j])
                        wn += w[:, k:k + 1] * (nrm @ R[j].T)
                pos, nrm = wp, wn
            uv = b["uv"] if b["uv"] is not None else np.zeros((len(pos), 2))
            t = b["tris"]
            t = t[(t < len(pos)).all(1)]
            P.append(pos[t])
            U.append(uv[t])
            N.append(nrm[t])
            K.append(np.full(len(t), pi))
    return np.concatenate(P), np.concatenate(U), np.concatenate(N), np.concatenate(K), shaders


# -- renderer --------------------------------------------------------------------

def view(yaw, pitch):
    """Rows: screen right, screen up, towards the viewer (object z is up)."""
    y, p = np.radians(yaw), np.radians(pitch)
    fwd = np.array([np.sin(y) * np.cos(p), -np.cos(y) * np.cos(p), -np.sin(p)])   # camera looks along fwd
    right = np.array([np.cos(y), np.sin(y), 0.0])
    up = np.cross(fwd, right)
    return np.stack([right, up, -fwd])


def sample(img, uv):
    H, W = img.shape[:2]
    x = (uv[:, 0] % 1) * W - 0.5
    y = (uv[:, 1] % 1) * H - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]

    def at(xx, yy):
        return img[yy % H, xx % W]
    return (at(x0, y0) * (1 - fx) * (1 - fy) + at(x0 + 1, y0) * fx * (1 - fy)
            + at(x0, y0 + 1) * (1 - fx) * fy + at(x0 + 1, y0 + 1) * fx * fy)


def render(data, P, U, N, K, shaders, yaw=None, pitch=None, size=ICON, margin=MARGIN, fit=None):
    """RGBA uint8 image (size x size) as seen. fit: (scale, cx, cy) instead of fitting the bounds."""
    yaw = YAW if yaw is None else yaw
    pitch = PITCH if pitch is None else pitch
    V = view(yaw, pitch)
    S = size * SS
    q = P @ V.T                                     # (m,3,3): x right, y up, z towards viewer
    if fit is None:
        pts = q.reshape(-1, 3)
        lo, hi = pts[:, :2].min(0), pts[:, :2].max(0)
        scale = (size - 2 * margin) / max((hi - lo).max(), 1e-6)
        cx, cy = (lo + hi) / 2
    else:
        scale, cx, cy = fit
    sx = (q[:, :, 0] - cx) * scale * SS + S / 2
    sy = S / 2 - (q[:, :, 1] - cy) * scale * SS
    depth = q[:, :, 2]
    zbuf = np.full((S, S), -np.inf)
    col = np.zeros((S, S, 3), np.float32)
    cov = np.zeros((S, S), bool)
    light = LIGHT / np.linalg.norm(LIGHT)
    for ti in range(len(P)):
        xs, ys, zs = sx[ti], sy[ti], depth[ti]
        x0, x1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), S - 1)
        y0, y1 = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), S - 1)
        if x1 < x0 or y1 < y0:
            continue
        den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
        l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
        l2 = 1 - l0 - l1
        ins = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
        if not ins.any():
            continue
        z = l0 * zs[0] + l1 * zs[1] + l2 * zs[2]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        win = ins & (z > sub)
        if not win.any():
            continue
        L = np.stack([l0[win], l1[win], l2[win]], 1)
        img, cut = data.texture(shaders[K[ti]])
        if img is not None:
            c = sample(img, L @ U[ti])
            if cut:
                keep = c[:, 3] > 0.5
                if not keep.all():
                    wy, wx = np.nonzero(win)
                    win[wy[~keep], wx[~keep]] = False
                    c, L = c[keep], L[keep]
                    if not len(c):
                        continue
            rgb = c[:, :3]
        else:
            rgb = np.full((len(L), 3), 0.7, np.float32)
        n = L @ N[ti]
        nn = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.where(nn > 1e-6, n / np.maximum(nn, 1e-6), 0)
        if (nn < 1e-6).all():
            fn = np.cross(P[ti][1] - P[ti][0], P[ti][2] - P[ti][0])
            n = np.broadcast_to(fn / max(np.linalg.norm(fn), 1e-9), n.shape)
        d = np.abs(n @ light)                       # two-sided
        shade = 0.55 + 0.55 * d
        sub[win] = z[win]
        col[y0:y1 + 1, x0:x1 + 1][win] = np.clip(rgb * shade[:, None], 0, 1)
        cov[y0:y1 + 1, x0:x1 + 1][win] = True
    a = cov.astype(np.float32)
    rgba = np.concatenate([col * a[:, :, None], a[:, :, None]], 2).reshape(size, SS, size, SS, 4).mean((1, 3))
    rgb = rgba[:, :, :3] / np.maximum(rgba[:, :, 3:], 1e-6)
    out = np.concatenate([rgb, rgba[:, :, 3:]], 2)
    return Image.fromarray(np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8), "RGBA")


def icon(data, key, **kw):
    P, U, N, K, shaders = data.mesh(key)
    return render(data, P, U, N, K, shaders, **kw)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("data")
    p.add_argument("out")
    p.add_argument("--keys", nargs="+")
    p.add_argument("--sheet")
    a = p.parse_args()
    data = Data(a.data)
    if a.keys:
        keys = a.keys
    else:
        import badge_icons
        keys = [k for k, kind in badge_icons.icon_plan(a.data) if kind == "copy"]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    imgs = []
    for k in keys:
        im = icon(data, k)
        im.save(out / f"{k}.png")
        imgs.append(im)
        print(f"  {k}")
    print(f"{len(keys)} icons -> {out}")
    if a.sheet:
        cols = 12
        rows = (len(imgs) + cols - 1) // cols
        sh = Image.new("RGBA", (cols * ICON, rows * ICON), (90, 120, 160, 255))
        for i, im in enumerate(imgs):
            sh.alpha_composite(im, (i % cols * ICON, i // cols * ICON))
        sh.save(a.sheet)


if __name__ == "__main__":
    main()
