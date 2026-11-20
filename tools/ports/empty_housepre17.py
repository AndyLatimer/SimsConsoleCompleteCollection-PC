#!/usr/bin/env python3
"""Replace housepre17/17b/17c in a datasets.arc with EMPTY DTSTs (0 nested objects),
so lot 17 loads with no furniture/buildings -> an empty lot. Rebuilds index.ind.

Usage: python -I tools/ports/empty_housepre17.py <datasets.arc in assets/DATA> <levels_dir> <out_dir>
"""
import importlib.util, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arcmod", HERE.parent / "arc.py")
arc = importlib.util.module_from_spec(spec); spec.loader.exec_module(arc)

ds_path = Path(sys.argv[1]); levels_dir = Path(sys.argv[2]); out = Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)

def empty_dtst(name):
    nm = name.encode() + b"\x00"
    payload = name.encode().ljust(0x40, b"\x00") + struct.pack("<I", 0)  # [name 0x40][u32 n=0]
    return (struct.pack("<I", 10) + b"TSTD" + struct.pack("<i", -1)
            + struct.pack("<I", len(nm)) + nm + struct.pack("<I", len(payload)) + payload)

ds = arc.load(ds_path)
for name in ("housepre17", "housepre17b", "housepre17c"):
    rec = empty_dtst(name)
    ds.put(name, rec)            # replaces the existing clone
    print(f"  emptied {name}: {len(rec)} bytes")
(out / "datasets.arc").write_bytes(ds.rebuild())
print(f"datasets.arc -> {out/'datasets.arc'}")

# reindex: datasets from out, everything else (incl. levels.arc with lot_17) from levels_dir
idx = (levels_dir / "index.ind").read_bytes()
new_idx = arc.reindex(idx, str(out), str(levels_dir))
(out / "index.ind").write_bytes(new_idx)
print(f"index.ind -> {out/'index.ind'}  (changed: {new_idx != idx})")
