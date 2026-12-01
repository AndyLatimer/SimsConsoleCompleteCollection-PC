#!/usr/bin/env python3
"""Paint an Urbz top or lower body onto a Maxis torso / sleeve / pants mesh.

Used by casport.py for the upper_body and lower_body categories. The Urbz
part's own mesh is not used in the game: the item reuses a Maxis model
(same skeleton, same pose) and gets new colour-list textures, made here by
projection. For every texel of the Maxis model's UV layout we take its
3D point and normal, cast a ray along the normal (from INNER inside to OUTER
outside) through the Urbz mesh, keep the outermost Urbz triangle it hits
(facing the same way) and sample that triangle's texture at the hit. Urbz
skin prims and misses become transparent: the CAS composites the Sim's
skin there, like on Maxis's own clothes.

Model vertex data (modl.py layout): batches are triangle strips (no
indices on these parts); positions are f32 x,y,z,w (or i16*4 * scale when
flag 0x10), uv f32 (i16/4096 when 0x10), normals i8 x,y,z (+0x7F in v58).
Needs numpy, scipy and Pillow.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

import modl

INNER, OUTER = 0.05, 0.12     # ray span along the Maxis normal (model units ~ metres)
STEP = 0.006                  # spacing of the kd-tree probes along the ray
SPACING = 0.004               # spacing of the sample points on the Urbz triangles
DILATE = 2                    # texels of colour bled into the unused texture area
SOURCE_BLEED = 4              # texels the Urbz textures are grown past their UV islands
CLOSE = 2                     # no-hit gaps up to 2*CLOSE texels wide inside the cloth are filled
SHARPEN = 0.6                 # unsharp-mask amount on the opaque cloth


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


def read_mesh(body, version):
    """[{'flags', 'shader', 'batches': [{'nv', 'pos', 'uv', 'nrm'}]}] of a model body."""
    ns = 4 if version >= 0x3A else 3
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
            weights, batches = False, []
            while True:
                op = r.u8()
                if op == 0:
                    nv = r.u32()
                    b = {"nv": nv}
                    if fl & 0x10:
                        b["pos"] = np.frombuffer(body, "<i2", nv * 4, r.p).reshape(nv, 4)[:, :3] * scale
                        r.p += nv * 8
                    else:
                        b["pos"] = np.frombuffer(body, "<f4", nv * 4, r.p).reshape(nv, 4)[:, :3].astype(float)
                        r.p += nv * 16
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
                    if fl & 8:
                        b["nrm"] = np.frombuffer(body, "i1", nv * ns, r.p).reshape(nv, ns)[:, :3] / 127.0
                        r.p += nv * ns
                    if weights:
                        r.p += nv * 4
                    if fl & 0x20:
                        n = r.u32()
                        r.u8()
                        r.p += 2 * n
                        raise modl.ModelError("indexed batches are not handled")
                    batches.append(b)
                elif op == 1:
                    r.skip(3)
                elif op in (2, 4):
                    weights = True
                elif op in (3, 5):
                    weights = False
                elif op == 6:
                    break
                else:
                    raise modl.ModelError(f"bad opcode {op}")
            prims.append({"flags": fl, "shader": sh, "batches": batches})
    return prims


def triangles(prims, keyf=None):
    """Triangles of the strips: pos (m,3,3), uv (m,3,2), normals (m,3,3), [key]."""
    P, U, N, K = [], [], [], []
    for p in prims:
        k = keyf(p["shader"]) if keyf else None
        for b in p["batches"]:
            if "uv" not in b or b["nv"] < 3:
                continue
            i = np.arange(b["nv"] - 2)
            t = np.stack([i, i + 1, i + 2], 1)
            t[1::2] = t[1::2][:, [1, 0, 2]]
            pos = b["pos"][t]
            area = np.linalg.norm(np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0]), axis=1)
            t = t[area > 1e-9]
            P.append(b["pos"][t])
            U.append(b["uv"][t])
            N.append(b["nrm"][t] if "nrm" in b else np.zeros((len(t), 3, 3)))
            K += [k] * len(t)
    return np.concatenate(P), np.concatenate(U), np.concatenate(N), K


def raster(pos, uv, nrm, W, H):
    """Per-texel 3D point, normal and coverage mask of a mesh in its UV layout."""
    P3 = np.zeros((H, W, 3))
    N3 = np.zeros((H, W, 3))
    M = np.zeros((H, W), bool)
    for tp, tu, tn in zip(pos, uv, nrm):
        px = tu * [W, H] - 0.5
        x0, y0 = np.maximum(np.floor(px.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(px.max(0)).astype(int), [W - 1, H - 1])
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        q = np.stack([xs.ravel(), ys.ravel()], 1).astype(float)
        a, b, c = px
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        l0 = ((b[1] - c[1]) * (q[:, 0] - c[0]) + (c[0] - b[0]) * (q[:, 1] - c[1])) / den
        l1 = ((c[1] - a[1]) * (q[:, 0] - c[0]) + (a[0] - c[0]) * (q[:, 1] - c[1])) / den
        L = np.stack([l0, l1, 1 - l0 - l1], 1)
        ins = (L > -0.02).all(1)
        if not ins.any():
            continue
        L, qi = L[ins], q[ins].astype(int)
        P3[qi[:, 1], qi[:, 0]] = L @ tp
        N3[qi[:, 1], qi[:, 0]] = L @ tn
        M[qi[:, 1], qi[:, 0]] = True
    n = np.linalg.norm(N3, axis=-1, keepdims=True)
    return P3, N3 / np.maximum(n, 1e-9), M


class Source:
    """An Urbz part mesh ready for ray queries. keyf(shader hash) -> texture
    key or None (skin and placeholders: transparent)."""

    def __init__(self, prims, keyf):
        self.pos, self.uv, nrm, keys = triangles(prims, keyf)
        self.keys = sorted({k for k in keys if k}, key=str)
        kid = {k: i for i, k in enumerate(self.keys)}
        self.kid = np.array([kid[k] if k else -1 for k in keys])
        fn = np.cross(self.pos[:, 1] - self.pos[:, 0], self.pos[:, 2] - self.pos[:, 0])
        area = np.linalg.norm(fn, axis=1) / 2
        self.fn = fn / np.linalg.norm(fn, axis=1, keepdims=True)
        self.fn[(self.fn * nrm.mean(1)).sum(1) < 0] *= -1     # face normals as the vertex normals
        S, T = [], []
        for ti, (tp, ar) in enumerate(zip(self.pos, area)):
            k = max(1, int(np.ceil(np.sqrt(ar) / SPACING)))
            ii, jj = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
            m = ii + jj <= k
            l1, l2 = ii[m] / k, jj[m] / k
            S.append(np.stack([1 - l1 - l2, l1, l2], 1) @ tp)
            T.append(np.full(m.sum(), ti))
        self.T = np.concatenate(T)
        self.tree = cKDTree(np.concatenate(S))

    def project(self, p, n, K=6):
        """For points p with normals n: (hit mask, triangle, uv at the hit)."""
        tris, vals = [], []
        for t in np.arange(-INNER, OUTER + 1e-9, STEP):
            d, idx = self.tree.query(p + t * n, k=K, distance_upper_bound=STEP * 1.5)
            ok = np.isfinite(d)
            vals.append(ok)
            tris.append(self.T[np.where(ok, idx, 0)])
        valid = np.concatenate(vals, 1)
        tri = np.concatenate(tris, 1)
        tp, fn = self.pos[tri], self.fn[tri]
        nn = n[:, None]
        den = (fn * nn).sum(-1)
        facing = den > 0.2
        den = np.where(np.abs(den) < 1e-6, 1e-6, den)
        tt = ((tp[:, :, 0] - p[:, None]) * fn).sum(-1) / den
        x = p[:, None] + tt[..., None] * nn
        v0, v1, v2 = tp[:, :, 1] - tp[:, :, 0], tp[:, :, 2] - tp[:, :, 0], x - tp[:, :, 0]
        d00, d01, d11 = (v0 * v0).sum(-1), (v0 * v1).sum(-1), (v1 * v1).sum(-1)
        d20, d21 = (v2 * v0).sum(-1), (v2 * v1).sum(-1)
        dn = d00 * d11 - d01 * d01
        dn = np.where(np.abs(dn) < 1e-18, 1e-18, dn)
        b1 = (d11 * d20 - d01 * d21) / dn
        b2 = (d00 * d21 - d01 * d20) / dn
        L = np.stack([1 - b1 - b2, b1, b2], -1)
        ok = valid & facing & (L > -1e-3).all(-1) & (tt > -INNER) & (tt < OUTER)
        best = np.where(ok, tt, -np.inf).argmax(1)          # outermost layer
        r = np.arange(len(p))
        Lb = np.clip(L[r, best], 0, 1)
        Lb /= Lb.sum(1, keepdims=True)
        ch = tri[r, best]
        return ok[r, best], ch, (Lb[:, :, None] * self.uv[ch]).sum(1)


def sample(img, uv):
    """Bilinear, wrapping sample of an (H,W,4) float image."""
    H, W = img.shape[:2]
    x = (uv[:, 0] % 1) * W - 0.5
    y = (uv[:, 1] % 1) * H - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]

    def at(xx, yy):
        return img[yy % H, xx % W]
    return (at(x0, y0) * (1 - fx) * (1 - fy) + at(x0 + 1, y0) * fx * (1 - fy)
            + at(x0, y0 + 1) * (1 - fx) * fy + at(x0 + 1, y0 + 1) * fx * fy)


class Target:
    """A Maxis model's UV layout at W x H, rasterised once."""

    def __init__(self, prims, W, H):
        pos, uv, nrm, _ = triangles(prims)
        self.W, self.H = W, H
        P3, N3, self.mask = raster(pos, uv, nrm, W, H)
        self.yy, self.xx = np.nonzero(self.mask)
        self.p, self.n = P3[self.yy, self.xx], N3[self.yy, self.xx]


def coverage(src, i, W, H):
    """Texels of a W x H texture that key i's triangles use (UVs taken
    modulo 1; a triangle crossing the edge is drawn on both sides)."""
    uv = src.uv[src.kid == i]
    if not len(uv):
        return np.zeros((H, W), bool)
    uv = uv - np.floor(uv.min(1, keepdims=True))
    tris = np.concatenate([uv - [du, dv] for du in (0, 1) for dv in (0, 1)])
    z = np.zeros(tris.shape[:2] + (3,))
    return raster(z, tris, z, W, H)[2]


def bleed_source(img, cov):
    """An Urbz texture (H,W,4 float) with the colours at its UV islands' edges
    grown SOURCE_BLEED texels outward, so a bilinear sample at an island edge
    (a seam of the Urbz mesh) doesn't pull in the unused area (white or black
    dots along the shoulders)."""
    img = img.copy()
    filled = cov.copy()
    for _ in range(SOURCE_BLEED):
        acc = np.zeros(img.shape)
        cnt = np.zeros(img.shape[:2])
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.roll(filled, (dy, dx), (0, 1))
            acc += np.roll(img, (dy, dx), (0, 1)) * sh[..., None]
            cnt += sh
        new = ~filled & (cnt > 0)
        img[new] = acc[new] / cnt[new, None]
        filled |= new
    return img


def _grow(m, n):
    for _ in range(n):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m


def _close_gaps(out, hit, mask):
    """Fill texels the rays missed (they'd show skin) when cloth surrounds
    them: the morphological closing of the hit area, inside the layout."""
    closed = ~_grow(~_grow(hit, CLOSE), CLOSE)
    gap = closed & ~hit & mask
    have = hit.copy()
    for _ in range(2 * CLOSE + 1):
        if not (gap & ~have).any():
            break
        acc = np.zeros(out.shape)
        cnt = np.zeros(out.shape[:2])
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.roll(have, (dy, dx), (0, 1))
            acc += np.roll(out, (dy, dx), (0, 1)) * sh[..., None]
            cnt += sh
        new = gap & ~have & (cnt > 0)
        out[new] = acc[new] / cnt[new, None]
        have |= new
    return out


def _sharpen(out):
    """Unsharp mask on the colour of opaque texels, blurring only over opaque
    neighbours (no halo from the transparent skin area)."""
    a = (out[..., 3] >= 0.5).astype(float)
    k = (1, 2, 1)
    acc = np.zeros(out.shape[:2] + (3,))
    wsum = np.zeros(out.shape[:2])
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            w = k[dy + 1] * k[dx + 1]
            sa = np.roll(a, (dy, dx), (0, 1)) * w
            acc += np.roll(out[..., :3], (dy, dx), (0, 1)) * sa[..., None]
            wsum += sa
    blur = acc / np.maximum(wsum, 1e-9)[..., None]
    sharp = np.clip(out[..., :3] + SHARPEN * (out[..., :3] - blur), 0, 1)
    out[..., :3] = np.where(a[..., None] > 0, sharp, out[..., :3])
    return out


def bake(src, target, images, opaque, binary=True):
    """RGBA uint8 arrays, one per entry of images ([{key: (H,W,4) float}]):
    the Urbz part seen from the target's texels. opaque: keys whose alpha is
    not transparency (forced to 1). binary: colour textures (alpha 0/1, gaps
    closed, sharpened); False keeps the alpha as it is (reflection masks)."""
    if getattr(src, "_proj", (None,))[0] is not target:     # colours, then _rfl: rays once
        src._proj = (target, src.project(target.p, target.n))
    has, ch, uvs = src._proj[1]
    kid = src.kid[ch]
    hit = np.zeros((target.H, target.W), bool)
    hit[target.yy[has], target.xx[has]] = True
    outs = []
    for imgs in images:
        out = np.zeros((target.H, target.W, 4))
        for i, k in enumerate(src.keys):
            sel = has & (kid == i)
            if not sel.any():
                continue
            c = sample(imgs[k], uvs[sel])
            if k in opaque:
                c[:, 3] = 1
            out[target.yy[sel], target.xx[sel]] = c
        if binary:
            out = _close_gaps(out, hit, target.mask)
            out[..., 3] = out[..., 3] >= 0.5
            out = _sharpen(out)
        outs.append(_bleed((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), target.mask))
    return outs


def _bleed(img, mask):
    """Spread the opaque colours DILATE texels into the area no triangle
    uses (left transparent), so mip levels don't pull in black."""
    img = img.copy()
    filled = img[..., 3] > 0
    for _ in range(DILATE):
        acc = np.zeros(img.shape[:2] + (3,))
        cnt = np.zeros(img.shape[:2])
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            s = np.roll(filled, (dy, dx), (0, 1))
            acc += np.roll(img[..., :3], (dy, dx), (0, 1)) * s[..., None]
            cnt += s
        new = ~filled & ~mask & (cnt > 0)
        img[new, :3] = (acc[new] / cnt[new, None]).astype(np.uint8)
        filled = filled | new
    return img
