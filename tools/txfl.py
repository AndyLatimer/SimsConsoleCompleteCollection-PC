#!/usr/bin/env python3
"""TXFL texture bodies (Urbz v8 / Sims 2 v9, identical bodies): decode to RGBA
and encode the P8 kind every Sims 2 Create-a-Sim colour texture uses.

Body: 32-byte header, then the levels, then (P8) a 256-entry palette.
    +0x08 u32 flags (0x4E3 on P8, 0x423 on DXT)
    +0x10 u16 width, +0x12 u16 height
    +0x15 u8  1 = palette follows the levels
    +0x16 u8  level count
    +0x18 4 bytes kind: 8D 02 08 20 P8 (Xbox-swizzled indices, palette R,G,B,A),
          8E 00 04 00 DXT1, 8F 00 08 00 DXT3 (blocks in linear order),
          8C 00 20 00 32-bit (swizzled B,G,R,A)
Needs Pillow and numpy.
"""
from __future__ import annotations

import struct

import numpy as np
from PIL import Image

P8 = bytes.fromhex("8d020820")
DXT1 = bytes.fromhex("8e000400")
DXT3 = bytes.fromhex("8f000800")
ARGB = bytes.fromhex("8c002000")
P8_HEADER = bytes.fromhex("0000000000000000e30400000000000080008000000105008d02082000000000")


def _swizzle(w, h):
    """Linear pixel index -> offset in Xbox swizzled order."""
    x = np.arange(w)[None, :].repeat(h, 0)
    y = np.arange(h)[:, None].repeat(w, 1)
    off = np.zeros((h, w), np.int64)
    bit, ww, hh, xx, yy = 0, w, h, x.copy(), y.copy()
    while ww > 1 or hh > 1:
        if ww > 1:
            off |= (xx & 1) << bit
            bit += 1
            xx >>= 1
            ww >>= 1
        if hh > 1:
            off |= (yy & 1) << bit
            bit += 1
            yy >>= 1
            hh >>= 1
    return off.reshape(-1)


def _565(c):
    r = ((c >> 11) & 31) * 255 // 31
    g = ((c >> 5) & 63) * 255 // 63
    b = (c & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.int32)


def _dxt(data, w, h, alpha):
    bs = 16 if alpha else 8
    bw, bh = max(w // 4, 1), max(h // 4, 1)
    blk = np.frombuffer(data[:bw * bh * bs], np.uint8).reshape(bw * bh, bs)
    col = blk[:, 8:] if alpha else blk
    c0 = col[:, 0].astype(np.int32) | col[:, 1].astype(np.int32) << 8
    c1 = col[:, 2].astype(np.int32) | col[:, 3].astype(np.int32) << 8
    p0, p1 = _565(c0), _565(c1)
    four = alpha | (c0 > c1)
    p2 = np.where(four[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    p3 = np.where(four[:, None], (p0 + 2 * p1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], 1)                          # n,4,3
    a3 = np.where(four, 255, 0) if not alpha else None
    bits = col[:, 4:8].astype(np.uint32)
    idx = (bits[:, 0] | bits[:, 1] << 8 | bits[:, 2] << 16 | bits[:, 3] << 24)
    idx = (idx[:, None] >> (2 * np.arange(16))) & 3              # n,16
    rgb = np.take_along_axis(pal, idx[:, :, None].astype(np.int64).repeat(3, 2), 1)
    if alpha:
        ab = blk[:, :8].astype(np.uint64)
        aw = np.zeros(len(blk), np.uint64)
        for i in range(8):
            aw |= ab[:, i] << np.uint64(8 * i)
        a = ((aw[:, None] >> (4 * np.arange(16, dtype=np.uint64))) & np.uint64(15)).astype(np.int32) * 17
    else:
        a = np.where(idx == 3, a3[:, None], 255)
    px = np.concatenate([rgb, a[:, :, None]], 2).astype(np.uint8)  # n,16,4
    px = px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return Image.fromarray(px[:h, :w], "RGBA")


def size(body):
    return struct.unpack_from("<HH", body, 0x10)


def kind(body):
    return bytes(body[0x18:0x1C])


def decode(body):
    """Level 0 as a PIL RGBA image."""
    w, h = size(body)
    k = kind(body)
    data = body[0x20:]
    if k == P8:
        pal = np.frombuffer(body[-1024:], np.uint8).reshape(256, 4)
        idx = np.frombuffer(data[:w * h], np.uint8)[_swizzle(w, h)]
        return Image.fromarray(pal[idx].reshape(h, w, 4), "RGBA")
    if k == DXT1:
        return _dxt(data, w, h, False)
    if k == DXT3:
        return _dxt(data, w, h, True)
    if k == ARGB:
        px = np.frombuffer(data[:w * h * 4], np.uint8).reshape(-1, 4)[_swizzle(w, h)]
        return Image.fromarray(px[:, [2, 1, 0, 3]].reshape(h, w, 4), "RGBA")
    raise ValueError(f"texture kind {k.hex()}")


def recolour(img, target):
    """Hair recolour: low-saturation pixels (hair) take the target colour,
    keeping their shading (luminance relative to the hair's mean); strongly
    coloured ones (hats, bands, beads) stay."""
    a = np.array(img.convert("RGBA"), np.float32)
    rgb = a[:, :, :3]
    mx, mn = rgb.max(2), rgb.min(2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    wgt = np.clip((0.75 - sat) / 0.2, 0, 1) * (a[:, :, 3] > 0)
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    mean = (lum * wgt).sum() / max(wgt.sum(), 1)
    t = np.array(target, np.float32)
    tl = float(t @ np.array([0.299, 0.587, 0.114], np.float32))
    shade = (lum / max(mean, 1)) ** 0.6
    if tl > 128:                      # light colours: keep highlights below white
        shade = shade / max(float(np.percentile(shade[wgt > 0.5], 98)) if (wgt > 0.5).any() else 1, 1) * (255 / tl) ** 0.5
    new = np.clip(t[None, None] * shade[:, :, None], 0, 255)
    rgb[:] = rgb * (1 - wgt[:, :, None]) + new * wgt[:, :, None]
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def _encode_binary(img, w, h, levels):
    """P8 with alpha either 0 or 255: entry 255 is the transparent one, the
    opaque pixels share the other 255 (so an opaque black never lands on the
    transparent entry, as RGBA quantization did on Urbz black clothes)."""
    out = bytearray()
    lw, lh = w, h
    pal = None
    for lv in range(levels):
        im = img.resize((lw, lh), Image.LANCZOS)
        a = np.array(im, np.uint8)
        clear = a[:, :, 3] < 128
        if pal is None:
            rgb = a[:, :, :3].copy()
            if (~clear).any():
                rgb[clear] = rgb[~clear].mean(0).astype(np.uint8)
            q = Image.fromarray(rgb, "RGB").quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            p = np.array(q.getpalette()[:765], np.uint8).reshape(-1, 3)
            pal = np.zeros((256, 4), np.uint8)
            pal[:len(p), :3] = p
            pal[:255, 3] = 255
            palf = pal[:255, :3].astype(np.int32)
            idx = np.array(q, np.uint8).reshape(-1)
        else:
            px = a[:, :, :3].reshape(-1, 1, 3).astype(np.int32)
            idx = ((px - palf[None]) ** 2).sum(2).argmin(1).astype(np.uint8)
        idx = np.where(clear.reshape(-1), 255, idx).astype(np.uint8)
        sw = np.empty(lw * lh, np.uint8)
        sw[_swizzle(lw, lh)] = idx
        out += sw.tobytes()
        lw, lh = max(lw // 2, 1), max(lh // 2, 1)
    return out, pal


def encode_p8(img, w, h, levels, binary_alpha=False):
    """P8 body of img resized to w x h with `levels` levels (one palette)."""
    img = img.convert("RGBA")
    if binary_alpha:
        out, pal = _encode_binary(img, w, h, levels)
        hdr = bytearray(P8_HEADER)
        struct.pack_into("<HH", hdr, 0x10, w, h)
        hdr[0x16] = levels
        return bytes(hdr) + bytes(out) + pal.tobytes()
    base = img.resize((w, h), Image.LANCZOS)
    q = base.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    pal = np.array(q.getpalette(rawmode="RGBA")[:1024], np.uint8).reshape(-1, 4)
    if len(pal) < 256:
        pal = np.vstack([pal, np.zeros((256 - len(pal), 4), np.uint8)])
    palf = pal.astype(np.int32)
    out = bytearray()
    lw, lh = w, h
    for lv in range(levels):
        im = base if lv == 0 else img.resize((lw, lh), Image.LANCZOS)
        if lv == 0:
            idx = np.array(q, np.uint8).reshape(-1)
        else:
            px = np.array(im, np.int32).reshape(-1, 1, 4)
            idx = ((px - palf[None]) ** 2).sum(2).argmin(1).astype(np.uint8)
        sw = np.empty(lw * lh, np.uint8)
        sw[_swizzle(lw, lh)] = idx
        out += sw.tobytes()
        lw, lh = max(lw // 2, 1), max(lh // 2, 1)
    hdr = bytearray(P8_HEADER)
    struct.pack_into("<HH", hdr, 0x10, w, h)
    hdr[0x16] = levels
    return bytes(hdr) + bytes(out) + pal.tobytes()


def tint(img, argb):
    """Urbz _tint: the texture's colour multiplied by an ARGB tint."""
    a = np.array(img.convert("RGBA"), np.float32)
    c = np.array([(argb >> 16) & 255, (argb >> 8) & 255, argb & 255], np.float32) / 255
    a[:, :, :3] *= c
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
