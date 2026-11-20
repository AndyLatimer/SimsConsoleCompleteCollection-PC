#!/usr/bin/env python3
"""Copy object datasets from one lot preset DTST into another (docs/estudio-solar-nuevo.md).

A lot's housepreNNb DTST lists the object datasets (model, textures, trees) loaded with the
lot, whatever its saved state. The free-play lots lack the taxi (portal_taxi) the story lots
carry, so e.g. `housepre16b housepre09b portal_taxi` gives lot 16 the taxi's data.
The target is rebuilt with objport's writer (no alignment padding, as objport's floortiles).

Usage: python -I tools/ports/lot_add_dataset.py <datasets.arc> <index dir> <out dir>
                                                <target> <source> <name> [<name> ...]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import arc  # noqa: E402
import modl  # noqa: E402
import objport  # noqa: E402


def entries(ds, name):
    return objport.Porter._dtst_entries(modl.s2_split(ds.payload(ds.find(name)))[2])


def main():
    ds_path, index_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    target, source, names = sys.argv[4], sys.argv[5], sys.argv[6:]
    out.mkdir(parents=True, exist_ok=True)
    ds = arc.load(ds_path)
    tgt, src = entries(ds, target), entries(ds, source)
    have = {(s, n.lower()) for s, n, _ in tgt}
    for name in names:
        found = [e for e in src if e[1].lower() == name.lower()]
        if not found:
            raise SystemExit(f"{name} not in {source}")
        for e in found:
            if (e[0], e[1].lower()) in have:
                print(f"  {target} already has {e[0]}/{e[1]}")
                continue
            tgt.append(e)
            have.add((e[0], e[1].lower()))
            print(f"  + {e[0]}/{e[1]} ({len(e[2])} bytes) from {source}")
    old = ds.find(target)
    ds.put(target, objport.dtst_record(target, objport.dtst_payload(target, tgt)), filetime=old.filetime)
    print(f"{target}: {old.size} -> {ds.find(target).size if ds.find(target).payload is None else len(ds.find(target).payload)} bytes, {len(tgt)} entries")
    (out / "datasets.arc").write_bytes(ds.rebuild())
    idx = (index_dir / "index.ind").read_bytes()
    new_idx = arc.reindex(idx, str(out), str(index_dir))
    (out / "index.ind").write_bytes(new_idx)
    print(f"datasets.arc + index.ind -> {out} (index changed: {new_idx != idx})")


if __name__ == "__main__":
    main()
