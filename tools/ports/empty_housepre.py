#!/usr/bin/env python3
"""Replace a lot's house presets (housepreNN, NNb, NNc) in datasets.arc with EMPTY DTSTs
(0 nested records), so a lot with no saved state loads with nothing on it. Rebuilds index.ind.
See docs/estudio-solar-nuevo.md.

Usage: python -I tools/ports/empty_housepre.py <datasets.arc> <index dir> <out dir> <lot> [<lot> ...]
<index dir> holds the index.ind to rebuild and every other archive it covers.
"""
import importlib.util
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arcmod", HERE.parent / "arc.py")
arc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arc)


def empty_dtst(name):
    nm = name.encode() + b"\x00"
    payload = name.encode().ljust(0x40, b"\x00") + struct.pack("<I", 0)  # [name 0x40][u32 n=0]
    return (struct.pack("<I", 10) + b"TSTD" + struct.pack("<i", -1)
            + struct.pack("<I", len(nm)) + nm + struct.pack("<I", len(payload)) + payload)


def main():
    ds_path, index_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    lots = [int(x) for x in sys.argv[4:]]
    out.mkdir(parents=True, exist_ok=True)
    ds = arc.load(ds_path)
    for lot in lots:
        for suffix in ("", "b", "c"):
            name = f"housepre{lot:02d}{suffix}"
            e = ds.find(name)
            if e is None:
                raise SystemExit(f"{name} not in {ds_path}")
            rec = empty_dtst(name)
            print(f"  {name}: {e.size} -> {len(rec)} bytes")
            ds.put(name, rec)
    (out / "datasets.arc").write_bytes(ds.rebuild())
    idx = (index_dir / "index.ind").read_bytes()
    new_idx = arc.reindex(idx, str(out), str(index_dir))
    (out / "index.ind").write_bytes(new_idx)
    print(f"datasets.arc + index.ind -> {out} (index changed: {new_idx != idx})")


if __name__ == "__main__":
    main()
