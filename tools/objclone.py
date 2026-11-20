#!/usr/bin/env python3
"""Clone a Sims 2 (Xbox) object into a new, separately listed object.

An object is three records sharing one name:
    quickdat.arc / SimsObjects   ResFile entry, ObjDefinitions, catalog text
    edithtre.arc / <name>        behaviour (IFF 2.5 with BHAV chunks)
    datasets.arc / <name>        model data and embedded textures

The clone gets its own ResFile, ObjDefinitions (new GUIDs) and catalog
strings; its behaviour and model records are byte copies renamed to the new
name. The new name must sort after every existing object ("zzz_..."), so no
existing ResFile or ObjDefinition is renumbered.

    objclone.py DATA_DIR SRC DST --guid 0x5A5A0001 [--name-es ...] -o OUT_DIR

Writes the three archives and the matching index.ind to OUT_DIR (the game
takes record offsets and sizes from index.ind); DATA_DIR is only read.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import arc  # noqa: E402
import simsobjects as so  # noqa: E402

HEADERS = {"edithtre.arc": (3, b"HTDE"), "datasets.arc": (10, b"TSTD")}
DTST_NAME_FIELD = 0x40


def rename_record(blob, old, new, kind):
    """Sims 2 record: [u32 type][fourCC][u32 -1][u32 len][name\\0][u32 size][payload]."""
    t, cc, m1, nl = struct.unpack_from("<I4sII", blob, 0)
    if (t, cc) != HEADERS[kind] or m1 != 0xFFFFFFFF:
        raise so.DBError(f"{kind}: unexpected record header")
    if blob[16:16 + nl] != old.encode("latin1") + b"\0":
        raise so.DBError(f"{kind}: record is not named {old!r}")
    (size,) = struct.unpack_from("<I", blob, 16 + nl)
    payload = bytearray(blob[20 + nl:])
    if size != len(payload):
        raise so.DBError(f"{kind}: size field {size:#x} != {len(payload):#x}")
    if kind == "datasets.arc":
        field = payload[:DTST_NAME_FIELD]
        if field.split(b"\0")[0] != old.encode("latin1"):
            raise so.DBError("datasets: inner name field does not match")
        if len(new) >= DTST_NAME_FIELD:
            raise so.DBError(f"name longer than {DTST_NAME_FIELD - 1} characters")
        payload[:DTST_NAME_FIELD] = new.encode("latin1").ljust(DTST_NAME_FIELD, b"\0")
    nb = new.encode("latin1") + b"\0"
    return struct.pack("<I4sII", t, cc, m1, len(nb)) + nb + struct.pack("<I", len(payload)) + payload


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("data")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--guid", required=True)
    p.add_argument("--name-es")
    p.add_argument("--desc-es")
    p.add_argument("-o", "--out", required=True)
    args = p.parse_args()
    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        q = arc.load(data / "quickdat.arc")
        db = so.SimsObjects(q.payload(q.find("SimsObjects")))
        es = so.LANGS.index("es")
        rfi, objds = so.clone_object(
            db, args.src, args.dst, int(args.guid, 0),
            {es: args.name_es} if args.name_es else None,
            {es: args.desc_es} if args.desc_es else None)
        q.put("SimsObjects", db.serialize())
        (out / "quickdat.arc").write_bytes(q.rebuild())
        print(f"quickdat.arc: ResFile[{rfi}] {args.dst}, ObjDefinition {objds}")
        for kind in HEADERS:
            a = arc.load(data / kind)
            e = a.find(args.src)
            if e is None:
                raise so.DBError(f"{kind} has no {args.src!r}")
            if a.find(args.dst) is not None:
                raise so.DBError(f"{kind} already has {args.dst!r}")
            a.put(args.dst, rename_record(a.payload(e), args.src, args.dst, kind),
                  filetime=e.filetime)
            (out / kind).write_bytes(a.rebuild())
            i = [x.name for x in a.entries].index(args.dst)
            print(f"{kind}: {args.dst} at directory index {i} of {len(a.entries)}")
        # The game takes record offsets/sizes from index.ind, not the archives.
        (out / "index.ind").write_bytes(arc.reindex((data / "index.ind").read_bytes(), out, data))
        print("index.ind: rebuilt")
    except (so.DBError, arc.ArcError) as err:
        print(f"error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
