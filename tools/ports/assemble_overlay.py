#!/usr/bin/env python3
"""A full data folder from an earlier one plus an objport run made on top of it:
OUT = BASE_FULL (hardlinks) with every file of OVERLAY copied over.
For a quick test batch: objport.py out/buildN-full BO_DATA bo.json -o out/objport-X
(the taxi patch and every earlier port are already in buildN-full), then
python tools/ports/assemble_overlay.py out/buildN-full out/objport-X out/buildX-full
"""
import os, shutil, sys
from pathlib import Path

base, over, out = map(Path, sys.argv[1:4])
assert base.is_dir() and over.is_dir() and not out.exists()
out.mkdir()
for f in base.iterdir():
    if f.is_file():
        if (over / f.name).exists():
            shutil.copy2(over / f.name, out / f.name)
        else:
            os.link(f, out / f.name)
print("copied:", sorted(p.name for p in over.iterdir()))
