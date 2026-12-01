import struct
KIND = {0x90: bytes.fromhex("8f000800"), 0x8e: bytes.fromhex("8e000400"), 0x8d: bytes.fromhex("8d020820"), 0x8c: bytes.fromhex("8c002000")}
def to_s2(b):
    """BO TXFL v7 body (20-byte header) -> Sims 2 v9 body (32-byte header). Prototype."""
    kind, bpp, w, h, z0, z1, flags, z2, levels = struct.unpack_from("<BBHHHHHHB", b, 0)
    hdr = bytearray(32)
    struct.pack_into("<I", hdr, 8, flags - 0x10)
    struct.pack_into("<HH", hdr, 0x10, w, h)
    hdr[0x15] = 1 if kind == 0x8d else 0
    hdr[0x16] = levels
    hdr[0x18:0x1c] = KIND[kind]
    return bytes(hdr) + b[20:]
