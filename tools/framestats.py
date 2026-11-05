"""Frame-time statistics from a URBZ_FRAMELOG CSV (src/common/framelog.cpp).

    python tools/framestats.py run.csv [--from SECONDS] [--to SECONDS] [--json out.json]

Average fps, 1% and 0.1% low fps (the average of the slowest 1% / 0.1% of frames, as frame-time
tools report it), frame-time percentiles, and the count of hitches over 1.5x and 2x the median.
Only the window between --from and --to is counted, so loading and menus can be left out.
"""

import argparse
import csv
import json
import statistics
import sys


def load(path, t0, t1):
    out = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            t, dt = float(row["t_ms"]) / 1000.0, float(row["frame_ms"])
            if t >= t0 and (t1 is None or t <= t1):
                out.append(dt)
    return out


def pct(sorted_ms, p):
    if not sorted_ms:
        return float("nan")
    k = (len(sorted_ms) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(sorted_ms) - 1)
    return sorted_ms[lo] + (sorted_ms[hi] - sorted_ms[lo]) * (k - lo)


def low(sorted_ms, fraction):
    n = max(1, int(round(len(sorted_ms) * fraction)))
    worst = sorted_ms[-n:]
    return 1000.0 / (sum(worst) / len(worst))


def stats(ms):
    s = sorted(ms)
    total = sum(ms)
    med = statistics.median(s)
    return {
        "frames": len(ms),
        "seconds": round(total / 1000.0, 2),
        "avg_fps": round(len(ms) * 1000.0 / total, 2),
        "low_1pct_fps": round(low(s, 0.01), 2),
        "low_0_1pct_fps": round(low(s, 0.001), 2),
        "min_fps": round(1000.0 / s[-1], 2),
        "frame_ms_avg": round(total / len(ms), 3),
        "frame_ms_p50": round(pct(s, 50), 3),
        "frame_ms_p95": round(pct(s, 95), 3),
        "frame_ms_p99": round(pct(s, 99), 3),
        "frame_ms_max": round(s[-1], 3),
        "frame_ms_stdev": round(statistics.pstdev(ms), 3),
        "hitches_over_1_5x_median": sum(1 for v in ms if v > 1.5 * med),
        "hitches_over_2x_median": sum(1 for v in ms if v > 2.0 * med),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float, default=None)
    ap.add_argument("--json")
    a = ap.parse_args()
    ms = load(a.csv, a.t0, a.t1)
    if len(ms) < 10:
        sys.exit(f"{a.csv}: only {len(ms)} frames in the window")
    r = stats(ms)
    for k, v in r.items():
        print(f"{k:28} {v}")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(r, f, indent=2)


if __name__ == "__main__":
    main()
