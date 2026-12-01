#!/usr/bin/env python3
"""Add the preload dataset "housepreNN" of new lots to datasets.arc (docs/estudio-urbz-mapas.md).

Travelling to lot N, the lot change state (sub_0007B5B0, step 1, sub_0007A360) asks the resource
manager for the dataset "housepre%02d" % N and step 2 waits until it is loaded. The disc has
housepre01..housepre16 only, so the trip to lot 17 waited forever on the loading screen (log 125).

Steps 7 and 9 of that state load two more sets, "housepre%02db" and "housepre%02dc" (log 126: with
only housepre17 added, the trip waited forever on step 8). All three are copied.

Each new dataset is a copy of an existing lot's, with its own name in the header (it is written
twice, at +0x10 and right after it plus a dword: +0x10+len+5; nothing else in the dataset names it). Until each Urbz district has its
own preload set, lot 17 uses lot 16's (the empty free-play house its save state comes from).

Usage: python -I tools/ports/housepre.py <datasets.arc> <index dir> <out dir> [NEW:FROM ...]
Writes <out>/datasets.arc and <out>/index.ind (rebuilt against <out> first, then <index dir>).
Default pairs: 17:16. Lots already present are replaced by the new copy.
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("arcmod", HERE.parent / "arc.py")
arc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arc)

DEFAULT = [(17, 16)]
SUFFIXES = ("", "b", "c")


def copy_dataset(a, new, src, suffix):
    old_name, new_name = f"housepre{src:02d}{suffix}", f"housepre{new:02d}{suffix}"
    e = a.find(old_name)
    if e is None:
        raise SystemExit(f"no {old_name} in datasets.arc")
    p = bytearray(a.payload(e))
    for at in (0x10, 0x10 + len(old_name) + 5):
        if p[at:at + len(old_name) + 1] != old_name.encode() + b"\0":
            raise SystemExit(f"{old_name}: name not at +{at:#x} (format changed?)")
        p[at:at + len(new_name)] = new_name.encode()
    if old_name.encode() in p:
        raise SystemExit(f"{old_name}: another copy of its name inside, not handled")
    a.put(new_name, p)
    print(f"  {new_name} = {old_name} ({len(p)} bytes)")


def main():
    datasets, index_dir, out = (Path(x) for x in sys.argv[1:4])
    pairs = [tuple(int(v) for v in s.split(":")) for s in sys.argv[4:]] or DEFAULT
    out.mkdir(parents=True, exist_ok=True)
    a = arc.load(datasets)
    for new, src in pairs:
        for suffix in SUFFIXES:
            copy_dataset(a, new, src, suffix)
    (out / "datasets.arc").write_bytes(a.rebuild())
    idx = (index_dir / "index.ind").read_bytes()
    new_idx = arc.reindex(idx, str(out), str(index_dir))
    (out / "index.ind").write_bytes(new_idx)
    print(f"index.ind -> {out / 'index.ind'} (changed: {new_idx != idx})")


if __name__ == "__main__":
    main()
