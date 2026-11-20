#!/usr/bin/env python3
"""Read The Sims 2 (Xbox) SaveGame sections (docs/estudio-solar-nuevo.md).

Layout seen in the PAL save (1.2 MB): magic 0x12345678, then sections at 4-aligned offsets, each
[u32 type][u32 0x1C][u32 unpacked size][u32 packed size][u32 x0][u32 x1][u32 x2] + packed data.
type 1 = global/neighbourhood (one), type 2 = one per Sim (x2 = the Sim id, as in datasets'
sim_XXXXXXXX), type 3 = one per lot (16, lot 1 at 0x24004 ... lot 16 at 0x114004).
Packing: classic LZSS (4 KiB ring zero-filled, start 0xFEE, 18-byte max match, flag byte LSB
first), sub_001F1F10. Section x0 = CRC32 of the 28-byte header with x0 zeroed + the packed data
(checked on load at 0xA7EE0). File signature = HMAC-SHA1(key 16 zero bytes, file[:-20]) in the
last 20 bytes (XboxSignatureKey is all zero in this port); Config is signed the same way.

Usage: python -I tools/ports/savegame.py <SaveGame> list
       python -I tools/ports/savegame.py <SaveGame> dump <offset> <out file>
       python -I tools/ports/savegame.py <SaveGame> verify          (CRCs + signature)
       python -I tools/ports/savegame.py <SaveGame> copylot <src lot> <dst lot> <out SaveGame>
           copies lot <src>'s whole section (header + packed data, so its CRC stays valid) into
           lot <dst>'s slot and re-signs the file. Test helper, see docs/estudio-solar-nuevo.md.
Library: lzss_pack (greedy compressor), put_section / slot_end (rewrite one section in place),
signature. tools/ports/lotstate.py edits the lot payloads themselves.
"""
import hashlib
import hmac
import struct
import sys
import zlib
from pathlib import Path

N, F, THRESHOLD = 4096, 18, 2


def lzss_unpack(src, out_size, fill=0x00):  # the game zero-fills the ring (sub_001F1F10)
    ring = bytearray([fill]) * N
    r = N - F
    out = bytearray()
    i = 0
    flags = 0
    while len(out) < out_size and i < len(src):
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xFF00
            i += 1
            if i >= len(src):
                break
        if flags & 1:
            c = src[i]
            i += 1
            out.append(c)
            ring[r] = c
            r = (r + 1) & (N - 1)
        else:
            if i + 1 >= len(src):
                break
            a, b = src[i], src[i + 1]
            i += 2
            pos = a | ((b & 0xF0) << 4)
            length = (b & 0x0F) + THRESHOLD + 1
            for k in range(length):
                c = ring[(pos + k) & (N - 1)]
                out.append(c)
                ring[r] = c
                r = (r + 1) & (N - 1)
    return bytes(out), i


def lzss_pack(src):
    """Greedy LZSS the native decoder (and lzss_unpack) reads back: literals flagged 1, pairs
    [pos lo][pos hi << 4 | len - 3] with pos the ring index (start N - F), matches 3..18."""
    src = bytes(src)
    out = bytearray()
    heads = {}                                        # 3-byte prefix -> recent stream positions
    i = 0
    n = len(src)
    while i < n:
        flag_at = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if i >= n:
                break
            best_len, best_pos = 0, 0
            if i + THRESHOLD < n:
                for j in reversed(heads.get(src[i:i + 3], ())):
                    if i - j > N - F:                 # keep to the ring's settled history
                        break
                    k = 0
                    while k < F and i + k < n and src[j + k] == src[i + k]:
                        k += 1
                    if k > best_len:
                        best_len, best_pos = k, j
                        if k == F:
                            break
            if best_len > THRESHOLD:
                ring = (best_pos + N - F) & (N - 1)  # stream position -> ring index
                out.append(ring & 0xFF)
                out.append(((ring >> 4) & 0xF0) | (best_len - THRESHOLD - 1))
                step = best_len
            else:
                flags |= 1 << bit
                out.append(src[i])
                step = 1
            for m in range(i, i + step):
                if m + 3 <= n:
                    lst = heads.setdefault(src[m:m + 3], [])
                    lst.append(m)
                    if len(lst) > 64:
                        del lst[:32]
            i += step
        out[flag_at] = flags
    return bytes(out)


def put_section(d, o, payload, slot_end):
    """Rewrite the section at o with a new unpacked payload (same type/x1/x2), zero the rest
    of its slot up to slot_end, fix its CRC; the caller re-signs the file."""
    t, h, us, cs, crc, x1, x2 = struct.unpack_from("<7I", d, o)
    packed = lzss_pack(payload)
    raw, _ = lzss_unpack(packed, len(payload))
    if raw != bytes(payload):
        raise SystemExit("LZSS round trip failed")
    if o + 28 + len(packed) > slot_end:
        raise SystemExit(f"section ({28 + len(packed)} bytes) does not fit its slot")
    d[o:slot_end] = bytes(slot_end - o)
    struct.pack_into("<7I", d, o, t, h, len(payload), len(packed), 0, x1, x2)
    d[o + 28:o + 28 + len(packed)] = packed
    struct.pack_into("<I", d, o + 16, section_crc(d, o))
    return len(packed)


def slot_end(d, o):
    """End of the free area after the section at o: next section, or the next non-zero byte
    (lot 16's slot is followed by a trailer at 0x125004)."""
    cs = struct.unpack_from("<I", d, o + 12)[0]
    nxt = min([s for s, *_ in sections(d) if s > o] + [len(d) - 20])
    k = o + 28 + cs
    while k < nxt and not d[k]:
        k += 1
    return min(k & ~3 if k < nxt else nxt, o + 0x10000)   # sections sit in 64 KiB slots


def sections(d):
    out = []
    for o in range(0, len(d) - 28, 4):
        t, h, us, cs = struct.unpack_from("<4I", d, o)
        if h == 0x1C and t in (1, 2, 3) and 0 < cs <= 0x40000 and o + 28 + cs <= len(d) and cs <= us < 0x200000:
            out.append((o, t, us, cs, struct.unpack_from("<3I", d, o + 16)))
    return out


def section_crc(d, o):
    t, h, us, cs = struct.unpack_from("<4I", d, o)
    blob = bytearray(d[o:o + 28 + cs])
    struct.pack_into("<I", blob, 16, 0)
    return zlib.crc32(bytes(blob)) & 0xFFFFFFFF


def signature(d):
    return hmac.new(bytes(16), bytes(d[:-20]), hashlib.sha1).digest()


def lot_offsets(d):
    lots = [o for o, t, *_ in sections(d) if t == 3]
    if len(lots) != 16:
        raise SystemExit(f"expected 16 lot sections, found {len(lots)}")
    return lots                                    # index 0 = lot 1


def main():
    d = Path(sys.argv[1]).read_bytes()
    cmd = sys.argv[2] if len(sys.argv) > 2 else "list"
    if cmd == "list":
        for o, t, us, cs, x in sections(d):
            for fill in (0x00,):
                raw, used = lzss_unpack(d[o + 28:o + 28 + cs], us, fill)
                if len(raw) == us:
                    break
            print(f"{o:#08x} t{t} us={us:6} cs={cs:6} -> {len(raw):6} (used {used}/{cs}, fill {fill:#x}) x0={x[0]:#010x}")
    elif cmd == "dump":
        o = int(sys.argv[3], 0)
        t, h, us, cs = struct.unpack_from("<4I", d, o)
        raw, used = lzss_unpack(d[o + 28:o + 28 + cs], us)
        Path(sys.argv[4]).write_bytes(raw)
        print(f"{len(raw)} bytes -> {sys.argv[4]} (used {used}/{cs})")
    elif cmd == "verify":
        bad = [hex(o) for o, t, us, cs, x in sections(d) if section_crc(d, o) != x[0]]
        print(f"CRC: {'all ok' if not bad else 'BAD ' + ', '.join(bad)}; "
              f"signature: {'ok' if signature(d) == d[-20:] else 'BAD'}")
    elif cmd == "copylot":
        src, dst, out = int(sys.argv[3]), int(sys.argv[4]), Path(sys.argv[5])
        lots = lot_offsets(d)
        so, do = lots[src - 1], lots[dst - 1]
        s_len = 28 + struct.unpack_from("<I", d, so + 12)[0]
        d_len = 28 + struct.unpack_from("<I", d, do + 12)[0]
        limit = min([o for o, *_ in sections(d) if o > do] + [len(d) - 20])
        # the next thing after the slot (0x125004 trailer for lot 16) must stay intact
        nxt = [o for o in range(do + d_len, len(d) - 20) if d[o]]
        end = nxt[0] if nxt else len(d) - 20
        if do + s_len > end:
            raise SystemExit(f"lot {src} section ({s_len} bytes) does not fit in lot {dst}'s slot")
        w = bytearray(d)
        w[do:do + max(s_len, d_len)] = bytes(max(s_len, d_len))
        w[do:do + s_len] = d[so:so + s_len]
        w[-20:] = signature(w)
        out.write_bytes(bytes(w))
        print(f"lot {src} ({s_len} bytes @{so:#x}) -> lot {dst} slot @{do:#x} (was {d_len}); re-signed -> {out}")


if __name__ == "__main__":
    main()
