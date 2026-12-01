"""GUID -> ResFile name for a game's DATA folder (quickdat.arc SimsObjects)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import arc  # noqa: E402
import simsobjects as so  # noqa: E402


def guid_names(data):
    q = arc.load(Path(data) / "quickdat.arc")
    db = so.SimsObjects(q.payload(q.find("SimsObjects")))
    out = {}
    for i in range(db.tinfo("ResFile")[2]):
        rf = db.inst("ResFile", i)
        n, first = db.array(db.u32(rf + so.OBJD_FIELD))
        for k in range(n):
            out.setdefault(db.u32(db.u32(first + 4 * k) + so.GUID_OFS), db.key("ResFile", i))
    return out
