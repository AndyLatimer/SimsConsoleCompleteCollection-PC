"""Scan a Sims 2 .guest dump for the Buy catalog: where ObjDefinitions live and
which arrays point to them. usage: guestscan.py DUMP.guest QUICKDAT.arc"""
import sys, struct, collections
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import simsobjects as so
import numpy as np

dump, qd = sys.argv[1], sys.argv[2]
raw = open(dump, "rb").read()
runs, o = [], 0
while o < len(raw):
    va, n = struct.unpack_from("<II", raw, o); o += 8
    runs.append((va, o, n)); o += n
def words(va0, off, n):
    return np.frombuffer(raw, "<u4", n // 4, off)

db = so.SimsObjects(so.load_record(qd))
od_data, _, od_n, od_size = db.tinfo("ObjDefinition")
rf_n = db.tinfo("ResFile")[2]
owner = {}
for i in range(rf_n):
    name = db.key("ResFile", i)
    rf = db.inst("ResFile", i)
    n, first = db.array(db.u32(rf + so.OBJD_FIELD))
    for k in range(n):
        owner[(db.u32(first + 4 * k) - od_data) // od_size] = name
guid = {}
for j in range(od_n):
    a = od_data + j * od_size
    guid[db.u32(a + so.GUID_OFS)] = j
print(f"{od_n} ObjDefinitions, {len(guid)} distinct GUIDs")

# 1. where is each GUID (aligned u32) in RAM
gset = np.array(sorted(guid), dtype="<u4")
hits = collections.defaultdict(list)
for va, off, n in runs:
    w = words(va, off, n)
    idx = np.nonzero(np.isin(w, gset))[0]
    for i in idx:
        hits[int(w[i])].append(va + 4 * int(i))
cnt = collections.Counter(len(v) for v in hits.values())
print("GUIDs found:", len(hits), "occurrences per GUID:", sorted(cnt.items())[:10])
# the ObjDefinition table in RAM: GUID at +0x1C of a 0xC4 stride
base_votes = collections.Counter()
for g, vas in hits.items():
    j = guid[g]
    for v in vas:
        base_votes[v - so.GUID_OFS - j * od_size] += 1
(tbl, votes), = base_votes.most_common(1)
print(f"ObjDefinition table at {tbl:#x} ({votes} of {od_n} GUIDs agree)")
od_addr = {tbl + j * od_size: j for j in range(od_n)}

# 2. other places holding GUIDs (outside the table): clusters by 4 KB page
blk = tbl - od_data
print(f"SimsObjects block 0 at {blk:#x}..{blk + len(db.b0):#x}")
def outside(v): return not (blk <= v < blk + len(db.b0))
pages = collections.defaultdict(set)
for g, vas in hits.items():
    for v in vas:
        if outside(v): pages[v >> 12].add(guid[g])
print("pages with >=20 distinct GUIDs outside the table:")
for p, s in sorted(pages.items(), key=lambda x: -len(x[1]))[:12]:
    if len(s) < 20: break
    print(f"  {p << 12:#010x}: {len(s)} GUIDs, max ObjDefinition idx {max(s)}")

# 3. arrays of pointers to ObjDefinitions
oset = np.array(sorted(od_addr), dtype="<u4")
pp = collections.defaultdict(set)
for va, off, n in runs:
    w = words(va, off, n)
    idx = np.nonzero(np.isin(w, oset))[0]
    for i in idx:
        v = va + 4 * int(i)
        if outside(v): pp[v >> 12].add(od_addr[int(w[i])])
print("pages with >=20 distinct ObjDefinition pointers:")
for p, s in sorted(pp.items(), key=lambda x: -len(x[1]))[:12]:
    if len(s) < 20: break
    print(f"  {p << 12:#010x}: {len(s)} ptrs, max idx {max(s)} ({owner.get(max(s))})")

# 4. arrays of pointers to ResFiles, and runs: consecutive words pointing at ObjDefinitions
rf_data, _, _, rf_size = db.tinfo("ResFile")
rf_addr = {blk + rf_data + i * rf_size: i for i in range(rf_n)}
rset = np.array(sorted(rf_addr), dtype="<u4")
rp = collections.defaultdict(set)
for va, off, n in runs:
    w = words(va, off, n)
    for i in np.nonzero(np.isin(w, rset))[0]:
        v = va + 4 * int(i)
        if outside(v): rp[v >> 12].add(rf_addr[int(w[i])])
print("pages with >=10 distinct ResFile pointers:")
for p, s_ in sorted(rp.items(), key=lambda x: -len(x[1]))[:12]:
    if len(s_) < 10: break
    print(f"  {p << 12:#010x}: {len(s_)} ResFiles, max idx {max(s_)} ({db.key('ResFile', max(s_))})")

# 5. coverage: ObjDefinition indices that something outside the block points at
cov = set()
where = collections.defaultdict(list)
for va, off, n in runs:
    w = words(va, off, n)
    for i in np.nonzero(np.isin(w, oset))[0]:
        v = va + 4 * int(i)
        if outside(v):
            cov.add(od_addr[int(w[i])]); where[od_addr[int(w[i])]].append(v)
present = sorted(set(guid[g] for g in hits))
miss = [j for j in present if j not in cov]
print(f"ObjDefinitions pointed at from outside: {len(cov)} of {len(present)} present; max {max(cov)}")
# ranges of missing indices
rng, start = [], None
for j in present:
    if j not in cov:
        start = j if start is None else start
    elif start is not None:
        rng.append((start, j - 1)); start = None
if start is not None: rng.append((start, present[-1]))
print("missing ranges:", rng[:30], "..." if len(rng) > 30 else "")
import json
json.dump({str(k): v for k, v in where.items()}, open(dump + ".where.json", "w"))
