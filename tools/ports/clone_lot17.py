#!/usr/bin/env python3
"""Clone HMS Amore (lot_03 + housepre03/b/c) to lot_17 + housepre17/b/c, to test the
new-lot-by-number pipeline (docs: empty buildable taxi lot). Same-length name swap, so
record bytes are untouched except the embedded name. Rebuilds index.ind too.

Usage: python -I tools/ports/clone_lot17.py <pal_DATA_dir> <out_dir>
Then install out_dir's levels.arc + datasets.arc + index.ind into assets/DATA.
"""
import importlib.util, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arcmod", HERE.parent / "arc.py")
arc = importlib.util.module_from_spec(spec); spec.loader.exec_module(arc)

pal = Path(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)

def clone_records(arc_name, pairs, old_sub, new_sub):
    a = arc.load(pal / arc_name)
    for src, dst in pairs:
        e = a.find(src)
        if e is None:
            raise SystemExit(f"{src!r} not found in {arc_name}")
        payload = a.payload(e).replace(old_sub.encode(), new_sub.encode())
        if a.find(dst) is not None:
            raise SystemExit(f"{dst!r} already exists in {arc_name}")
        ne = a.put(dst, payload)
        print(f"  + {dst}  size {len(payload)}  hash {ne.hash:08x}")
    data = a.rebuild()
    (out / arc_name).write_bytes(data)
    print(f"{arc_name}: {len(data)} bytes -> {out/arc_name}")

print("== levels.arc ==")
clone_records("levels.arc", [("lot_03", "lot_17")], "lot_03", "lot_17")
print("== datasets.arc ==")
clone_records("datasets.arc",
              [("housepre03", "housepre17"), ("housepre03b", "housepre17b"), ("housepre03c", "housepre17c")],
              "housepre03", "housepre17")

print("== index.ind ==")
idx = (pal / "index.ind").read_bytes()
# first dir wins: our modified levels.arc + datasets.arc, everything else from PAL
new_idx = arc.reindex(idx, str(out), str(pal))
(out / "index.ind").write_bytes(new_idx)
print(f"index.ind: {len(new_idx)} bytes -> {out/'index.ind'}  (changed: {new_idx != idx})")
