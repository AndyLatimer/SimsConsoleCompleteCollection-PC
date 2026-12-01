#!/usr/bin/env python3
"""Assemble the full game data for one build:
out/buildN-full = out/objport-buildN (copies) + hardlinks to the PAL disc for the rest,
then the taxi patch (tools/ports/taxi_lot14.py) into out/lots15-16-buildM, copied on top.
Usage: python tools/ports/assemble_full.py N M   (e.g. 33 6)
"""
import os, shutil, subprocess, sys
from pathlib import Path

R = Path(r"X:/projects/sims2-pc/sims2-recomp")
PAL = Path(r"X:/projects/sims2-pc/pal/DATA")
n, m = sys.argv[1], sys.argv[2]
build, full, lots = R / f"out/objport-build{n}", R / f"out/build{n}-full", R / f"out/lots15-16-build{m}"
assert build.is_dir() and not full.exists() and not lots.exists()
full.mkdir()
for f in PAL.iterdir():
    if f.is_file():
        if (build / f.name).exists():
            shutil.copy2(build / f.name, full / f.name)
        else:
            os.link(f, full / f.name)
lots.mkdir()
log = subprocess.run([sys.executable, "-I", str(R / "tools/ports/taxi_lot14.py"),
                      str(full / "edithtre.arc"), str(full / "datasets.arc"), str(full), str(lots)],
                     capture_output=True, text=True)
(R / f"out/lots15-16-build{m}.log").write_text(log.stdout + log.stderr)
print(log.stdout + log.stderr)
if log.returncode:
    sys.exit(log.returncode)
for name in ("edithtre.arc", "datasets.arc", "quickdat.arc", "index.ind"):
    (full / name).unlink()
    shutil.copy2(lots / name, full / name)
print("full:", sorted(p.name for p in full.iterdir() if p.stat().st_nlink == 1))
