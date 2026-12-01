#!/usr/bin/env python3
"""Reader/writer for the Maxis console `.arc` containers (The Sims console line).

Covers the four Xbox titles: The Sims and Bustin' Out (v0), The Urbz and
The Sims 2 (v1). Layout, as reverse-engineered from the PAL/USA discs:

    header   v0: [u32 dir_offset]                                   4 bytes
             v1: [u32 dir_offset][u32 0x00010000][u64 FILETIME]    16 bytes
    records  opaque byte ranges between the header and the directory,
             located only through the directory (datasets.arc aligns them
             to 0x1000, most archives pack them tight)
    dir      [u32 count] then per entry:
             [u32 hash][u32 offset][u32 size][name cstr][u64 FILETIME]
             - hash is name_hash(name) for nearly every entry, and the
               directory is sorted by it (the engine looks records up by
               hash, so new entries must be inserted in hash order)
             - audiostr.arc and movies.arc put the directory at the front
               (dir_offset == header end) with the records after it,
               0x800-aligned, and end it with one extra u32 (0)
             - dir_offset == 0 means not a container at all (The Sims
               audiostr/movies/samples): the tool reports and leaves it alone

`extract` writes each record verbatim plus a manifest.json; `repack` rebuilds
from them, keeping original offsets while sizes are unchanged (byte-identical)
and repacking with the archive's observed alignment when they are not.
`put` adds or replaces one record in hash order.
Standard library only. Never commit extracted game bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mmap
import re
import struct
import sys
import zlib
from pathlib import Path

V1_VERSION = 0x00010000
UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ArcError(Exception):
    pass


_NOT_WORD = re.compile(r"[^A-Z0-9_]")


def name_hash(name):
    """The engine's name hash: crc32 of the name in upper case with every character other than
    A-Z, 0-9 and _ as _ ('hydronomic_kitchen_sink-01' is HYDRONOMIC_KITCHEN_SINK_01). It fits
    24171 of the 24261 named records of models/shaders/textures/animatio/characte/datasets/
    edithtre/quickdat in the PAL disc; the other 90 are UI images whose names start with digits.
    Plain crc32(name.upper()) gave a model's shader the wrong hash when its name had a '-', and
    the game crashed loading that model (log 105)."""
    return zlib.crc32(_NOT_WORD.sub("_", name.upper()).encode("latin1")) & 0xFFFFFFFF


class Entry:
    __slots__ = ("hash", "offset", "size", "name", "filetime", "payload")

    def __init__(self, hash, offset, size, name, filetime, payload=None):
        self.hash, self.offset, self.size, self.name = hash, offset, size, name
        self.filetime, self.payload = filetime, payload


class Arc:
    """kind: 'stub' (<=4 byte placeholder), 'raw' (dir_offset 0, not a
    container), 'v0'/'v1'; `front` marks directory-first archives."""

    def __init__(self, data):
        self.data = data
        self.entries = []
        self.filetime = None
        self.front = False
        self.dir_tail = None
        if len(data) <= 4:
            self.kind = "stub"
            return
        (self.dir_offset,) = struct.unpack_from("<I", data, 0)
        if self.dir_offset == 0:
            self.kind = "raw"
            return
        if len(data) >= 16 and struct.unpack_from("<I", data, 4)[0] == V1_VERSION:
            self.kind = "v1"
            self.header_end = 16
            (self.filetime,) = struct.unpack_from("<Q", data, 8)
        else:
            self.kind = "v0"
            self.header_end = 4
        if not self.header_end <= self.dir_offset <= len(data) - 4:
            raise ArcError(f"directory offset {self.dir_offset:#x} out of range")
        self.front = self.dir_offset == self.header_end
        self._parse_dir()

    def _parse_dir(self):
        data, pos = self.data, self.dir_offset
        (count,) = struct.unpack_from("<I", data, pos)
        pos += 4
        for _ in range(count):
            if pos + 12 > len(data):
                raise ArcError(f"truncated directory at {pos:#x}")
            h, offset, size = struct.unpack_from("<III", data, pos)
            end = data.find(b"\0", pos + 12, pos + 12 + 0x400)
            if end < 0:
                raise ArcError(f"unterminated name in directory at {pos:#x}")
            name = bytes(data[pos + 12:end]).decode("latin1")
            pos = end + 1
            if pos + 8 > len(data):
                raise ArcError(f"truncated entry {name!r}")
            (filetime,) = struct.unpack_from("<Q", data, pos)
            pos += 8
            if not self.front and offset + size > self.dir_offset:
                raise ArcError(f"entry {name!r} overruns directory")
            self.entries.append(Entry(h, offset, size, name, filetime))
        if self.front:
            (self.dir_tail,) = struct.unpack_from("<I", data, pos)
            pos += 4
        self.dir_end = pos
        if not self.front and pos != len(data):
            raise ArcError(f"directory ends at {pos:#x}, file at {len(data):#x}")

    def payload(self, e):
        if e.payload is not None:
            return e.payload
        return bytes(self.data[e.offset:e.offset + e.size])

    def find(self, name):
        for e in self.entries:
            if e.name == name:
                return e
        return None

    def put(self, name, payload, hash=None, filetime=None):
        """Replace a record's bytes, or insert a new record in hash order."""
        e = self.find(name)
        if e is not None:
            e.payload = bytes(payload)
            return e
        h = name_hash(name) if hash is None else hash
        if any(x.hash == h for x in self.entries):
            raise ArcError(f"hash {h:#x} of {name!r} already in the directory")
        if filetime is None:
            filetime = max((x.filetime for x in self.entries), default=self.filetime or 0)
        e = Entry(h, 0, len(payload), name, filetime, bytes(payload))
        i = 0
        while i < len(self.entries) and self.entries[i].hash <= h:
            i += 1
        self.entries.insert(i, e)
        return e

    def remove(self, name):
        e = self.find(name)
        if e is None:
            raise ArcError(f"no entry {name!r}")
        self.entries.remove(e)
        self._removed = True

    def check_layout(self):
        """Entries must tile the data region with only zero padding."""
        if self.kind in ("stub", "raw"):
            return
        pos = self.dir_end if self.front else self.header_end
        for e in sorted(self.entries, key=lambda e: e.offset):
            if e.offset < pos:
                raise ArcError(f"entry {e.name!r} overlaps previous at {e.offset:#x}")
            if bytes(self.data[pos:e.offset]).strip(b"\0"):
                raise ArcError(f"nonzero padding before {e.name!r} at {pos:#x}")
            pos = e.offset + e.size
        end = len(self.data) if self.front else self.dir_offset
        if bytes(self.data[pos:end]).strip(b"\0"):
            raise ArcError(f"nonzero padding after last entry at {pos:#x}")

    def alignment(self):
        if self.front:
            return 0x800
        if self.entries and all(e.offset % 0x1000 == 0 for e in self.entries if e.payload is None):
            return 0x1000
        return 1

    def rebuild(self):
        """Archive bytes from entries. While no record was added, removed or
        resized the original offsets are kept (lossless)."""
        if self.kind == "stub":
            return bytes(self.data)
        if self.kind == "raw":
            raise ArcError("not a container (dir_offset 0)")
        payloads = [self.payload(e) for e in self.entries]
        added = [e.payload is not None and e.offset == 0 for e in self.entries]
        moved = any(e.payload is not None and len(e.payload) != e.size and not a
                    for e, a in zip(self.entries, added)) or getattr(self, "_removed", False)
        align = self.alignment()
        if any(added) and self.front:
            moved = True  # the directory sits before the records and grows
        if any(added) and not moved and not self.front:
            # Only additions: every existing record keeps its offset (so
            # anything that cached them stays valid); new ones go at the end.
            pos = max(e.offset + e.size for e, a in zip(self.entries, added) if not a)
            for e, a in zip(self.entries, added):
                if a:
                    pos += -pos % align
                    e.offset, e.size = pos, len(e.payload)
                    pos += e.size
            added = [False] * len(added)

        def dir_blob(offsets):
            d = bytearray(struct.pack("<I", len(self.entries)))
            for e, offset, p in zip(self.entries, offsets, payloads):
                d += struct.pack("<III", e.hash, offset, len(p))
                d += e.name.encode("latin1") + b"\0"
                d += struct.pack("<Q", e.filetime)
            if self.front:
                d += struct.pack("<I", self.dir_tail or 0)
            return d

        def layout(start):
            offsets, pos = [], start
            for e, p in zip(self.entries, payloads):
                if moved:
                    pos += -pos % align
                else:
                    pos = e.offset
                offsets.append(pos)
                pos += len(p)
            return offsets, pos

        def place(blob, offsets):
            for offset, p in zip(offsets, payloads):
                if len(blob) < offset + len(p):
                    blob += b"\0" * (offset + len(p) - len(blob))
                blob[offset:offset + len(p)] = p

        blob = bytearray(b"\0" * self.header_end)
        if self.front:
            data_start = self.header_end + len(dir_blob([0] * len(self.entries)))
            offsets, end = layout(data_start if moved else self.dir_end)
            blob += dir_blob(offsets)
            place(blob, offsets)
            if not moved and hasattr(self, "data") and len(self.data) > len(blob):
                blob += b"\0" * (len(self.data) - len(blob))
            struct.pack_into("<I", blob, 0, self.header_end)
        else:
            offsets, pos = layout(self.header_end)
            place(blob, offsets)
            if moved:
                end = pos + (-pos % align)
            else:
                end = max([self.dir_offset] + [o + len(p) for o, p in zip(offsets, payloads)])
            blob += b"\0" * (end - len(blob))
            struct.pack_into("<I", blob, 0, len(blob))
            blob += dir_blob(offsets)
        if self.kind == "v1":
            struct.pack_into("<IQ", blob, 4, V1_VERSION, self.filetime)
        return bytes(blob)


def parse_index(data):
    """index.ind / index1.ind: [u32 n][n u32: name ofs, data ofs per section]
    [u32 file size], then per section a 4-aligned name cstr and
    [u32 k][k hashes][k x (offset, size)], a copy of that archive's
    directory. The game reads record offsets and sizes from here (at least
    for quickdat.arc), so it must be rebuilt whenever an archive changes."""
    (n,) = struct.unpack_from("<I", data, 0)
    offs = struct.unpack_from(f"<{n}I", data, 4)
    (total,) = struct.unpack_from("<I", data, 4 + 4 * n)
    if total != len(data):
        raise ArcError("index size field does not match")
    sections = []
    for s in range(n // 2):
        no, do = offs[2 * s], offs[2 * s + 1]
        name = bytes(data[no:data.index(b"\0", no)]).decode("latin1")
        (k,) = struct.unpack_from("<I", data, do)
        hs = struct.unpack_from(f"<{k}I", data, do + 4)
        pr = struct.unpack_from(f"<{2 * k}I", data, do + 4 + 4 * k)
        sections.append((name, [(hs[i], pr[2 * i], pr[2 * i + 1]) for i in range(k)]))
    return sections


def build_index(sections):
    n = 2 * len(sections)
    head = 4 + 4 * n + 4
    body = bytearray()
    offs = []
    for name, entries in sections:
        nb = name.encode("latin1") + b"\0"
        nb += b"\0" * (-len(nb) % 4)
        offs.append(head + len(body))
        body += nb
        offs.append(head + len(body))
        body += struct.pack("<I", len(entries))
        body += struct.pack(f"<{len(entries)}I", *(h for h, _, _ in entries))
        for _, o, s in entries:
            body += struct.pack("<II", o, s)
    total = head + len(body)
    return struct.pack(f"<I{n}II", n, *offs, total) + bytes(body)


def index_archive_name(section):
    """The game derives the file from the section name: first 8 chars."""
    return section[:8].lower() + ".arc"


def reindex(index_bytes, *data_dirs):
    """Rebuild an index (same sections) from the archives found in data_dirs,
    the first folder holding a given archive winning."""
    out = []
    for name, old in parse_index(index_bytes):
        fn = index_archive_name(name)
        path = next((Path(d) / fn for d in data_dirs if (Path(d) / fn).exists()), None)
        if path is None:
            raise ArcError(f"{fn} missing for index section {name!r}")
        a = load(path)
        out.append((name, [(e.hash, e.offset, e.size) for e in a.entries]))
    return build_index(out)


def load(path):
    f = open(path, "rb")
    try:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except ValueError:  # empty file
        data = f.read()
    return Arc(data)


def unique_names(entries):
    """Map entry names to distinct, filesystem-safe file names."""
    seen = {}
    out = []
    for e in entries:
        name = UNSAFE_CHARS.sub("_", e.name).strip(". ")
        if not name:
            name = "unnamed"
        n = seen.get(name.lower(), 0)
        seen[name.lower()] = n + 1
        out.append(name if n == 0 else f"{name}~{n}")
    return out


def cmd_list(args):
    arc = load(args.arc)
    print(f"{arc.kind}" + ("" if arc.kind in ("stub", "raw") else
          f"{' front' if arc.front else ''} dir@{arc.dir_offset:#x} entries={len(arc.entries)}"))
    for e in arc.entries:
        print(f"{e.offset:#10x} {e.size:#10x} {e.hash:08x}  {e.name}")


def cmd_verify(args):
    failures = 0
    for path in args.arc:
        try:
            arc = load(path)
            arc.check_layout()
            hs = [e.hash for e in arc.entries]
            order = "sorted" if hs == sorted(hs) else "UNSORTED"
            print(f"OK   {path}  {arc.kind}  {len(arc.entries)} entries, hashes {order}")
        except ArcError as err:
            failures += 1
            print(f"FAIL {path}  {err}")
    if failures:
        sys.exit(1)


def cmd_extract(args):
    arc = load(args.arc)
    if arc.kind == "raw":
        raise ArcError("not a container (dir_offset 0); nothing to extract")
    arc.check_layout()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": Path(args.arc).name,
        "kind": arc.kind,
        "front": arc.front,
        "filetime": arc.filetime,
        "dir_tail": arc.dir_tail,
        "stub": bytes(arc.data).hex() if arc.kind == "stub" else None,
        "entries": [],
    }
    files = unique_names(arc.entries)
    for e, fname in zip(arc.entries, files):
        (out / (fname + ".bin")).write_bytes(arc.data[e.offset:e.offset + e.size])
        manifest["entries"].append({
            "name": e.name, "file": fname + ".bin", "hash": e.hash,
            "offset": e.offset, "size": e.size, "filetime": e.filetime,
        })
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{len(files)} entries -> {out}")


def from_manifest(src):
    src = Path(src)
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    arc = Arc.__new__(Arc)
    arc.kind = manifest["kind"]
    if arc.kind == "stub":
        arc.data = bytes.fromhex(manifest["stub"])
        return arc
    arc.front = manifest.get("front", False)
    arc.dir_tail = manifest.get("dir_tail")
    arc.header_end = 16 if arc.kind == "v1" else 4
    arc.filetime = manifest["filetime"]
    arc.entries = []
    for m in manifest["entries"]:
        p = (src / m["file"]).read_bytes()
        e = Entry(m["hash"], m["offset"], m["size"], m["name"], m["filetime"], p)
        arc.entries.append(e)
    arc.dir_offset = arc.header_end if arc.front else max(
        (e.offset + e.size for e in arc.entries), default=arc.header_end)
    arc.dir_end = arc.header_end + 4 + sum(20 + len(e.name) + 1 for e in arc.entries) + (4 if arc.front else 0)
    # Unchanged sizes keep the recorded offsets; anything else repacks.
    for e in arc.entries:
        if len(e.payload) == e.size:
            e.payload = None
    arc.data = bytearray()
    for m, e in zip(manifest["entries"], arc.entries):
        if e.payload is None:
            p = (src / m["file"]).read_bytes()
            if len(arc.data) < e.offset + e.size:
                arc.data += b"\0" * (e.offset + e.size - len(arc.data))
            arc.data[e.offset:e.offset + e.size] = p
    return arc


def cmd_repack(args):
    arc = from_manifest(args.src)
    data = arc.rebuild()
    Path(args.out).write_bytes(data)
    print(f"{len(data)} bytes -> {args.out}")


def cmd_put(args):
    arc = load(args.arc)
    payload = Path(args.file).read_bytes()
    existed = arc.find(args.name) is not None
    arc.put(args.name, payload)
    data = arc.rebuild()
    Path(args.out).write_bytes(data)
    print(f"{'replaced' if existed else 'added'} {args.name!r}: {len(data)} bytes -> {args.out}")


def cmd_index(args):
    data = reindex(Path(args.index).read_bytes(), args.data_dir)
    Path(args.out).write_bytes(data)
    same = data == Path(args.index).read_bytes()
    print(f"{len(data)} bytes -> {args.out}" + (" (unchanged)" if same else ""))


def cmd_roundtrip(args):
    failures = 0
    for path in args.arc:
        original = Path(path).read_bytes()
        try:
            arc = Arc(original)
            arc.check_layout()
            if arc.kind == "raw":
                print(f"SKIP {path}  raw (dir_offset 0, not a container)")
                continue
            rebuilt = arc.rebuild()
        except ArcError as err:
            print(f"FAIL {path}  {err}")
            failures += 1
            continue
        if rebuilt == original:
            print(f"OK   {path}  {arc.kind} byte-identical ({len(original)} bytes)")
        else:
            a = hashlib.sha1(original).hexdigest()[:12]
            b = hashlib.sha1(rebuilt).hexdigest()[:12]
            print(f"FAIL {path}  rebuilt {len(rebuilt)} vs {len(original)} bytes ({b} vs {a})")
            failures += 1
    if failures:
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list", help="list directory entries")
    s.add_argument("arc")
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("verify", help="parse + layout check")
    s.add_argument("arc", nargs="+")
    s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("extract", help="extract records + manifest.json")
    s.add_argument("arc")
    s.add_argument("out")
    s.set_defaults(fn=cmd_extract)
    s = sub.add_parser("repack", help="rebuild an archive from an extract dir")
    s.add_argument("src")
    s.add_argument("out")
    s.set_defaults(fn=cmd_repack)
    s = sub.add_parser("put", help="add or replace one record (hash order)")
    s.add_argument("arc")
    s.add_argument("name")
    s.add_argument("file")
    s.add_argument("-o", "--out", required=True)
    s.set_defaults(fn=cmd_put)
    s = sub.add_parser("index", help="rebuild index.ind/index1.ind from the archives in a folder")
    s.add_argument("index", help="the original index (gives the section list)")
    s.add_argument("data_dir")
    s.add_argument("-o", "--out", required=True)
    s.set_defaults(fn=cmd_index)
    s = sub.add_parser("roundtrip", help="prove parse+rebuild is byte-identical")
    s.add_argument("arc", nargs="+")
    s.set_defaults(fn=cmd_roundtrip)
    args = p.parse_args()
    try:
        args.fn(args)
    except ArcError as err:
        print(f"error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
