"""Time the four versions, alternating between them.

One "run" is all 1,000 searches over all 8,141 stations. Loading and parsing
the data happens once, before timing, and is reported separately. Each run
consumes its results into a checksum, and the checksum is compared across runs
and across languages, so neither side can skip the work.

Blood runs are a separate process (the release binary times itself with the
same monotonic clock and prints its own per-run nanoseconds).
"""

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

from search import search_bbox, search_original


def python_checksum(stations, searches, search):
    hits = 0
    price_sum = 0.0
    distance_sum = 0.0
    for spec in searches:
        found = search(stations, spec["lat"], spec["lng"], spec["fuel"], spec["radius"])
        hits += len(found)
        for row in found:
            price_sum += row["price"]
            distance_sum += row["distance_miles"]
    return hits, price_sum, distance_sum


def time_blood(binary, data, variant, runs):
    proc = subprocess.run(
        [
            str(binary.resolve()),
            "bench",
            str(data / "stations.json"),
            str(data / "searches.json"),
            variant,
            str(runs),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    report = json.loads(proc.stdout)
    return report["runs"], (report["hits"], report["price_sum"], report["distance_sum"]), report["load_ns"]


def summarise(name, timings, searches):
    per_search_us = sorted(t / 1000.0 / searches for t in timings)
    return {
        "name": name,
        "runs": len(timings),
        "median_us": statistics.median(per_search_us),
        "min_us": per_search_us[0],
        "max_us": per_search_us[-1],
        "run_ns": timings,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--binary", type=Path, default=Path("./bloodsearch_bin"))
    ap.add_argument("--runs", type=int, default=15)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    load_start = time.perf_counter_ns()
    stations = json.loads((args.data / "stations.json").read_text())["stations"]
    searches = json.loads((args.data / "searches.json").read_text())["searches"]
    python_load_ns = time.perf_counter_ns() - load_start

    results = {}
    checksums = {}
    blood_load = {}

    # Alternate: one run of each version in turn, so a thermal or scheduler
    # drift partway through hits every version rather than just the last one.
    py_timings = {"python-original": [], "python-bbox": []}
    py_warm = {}
    for key, search in (
        ("python-original", search_original),
        ("python-bbox", search_bbox),
    ):
        py_warm[key] = python_checksum(stations, searches, search)

    for _ in range(args.runs):
        for key, search in (
            ("python-original", search_original),
            ("python-bbox", search_bbox),
        ):
            start = time.perf_counter_ns()
            got = python_checksum(stations, searches, search)
            py_timings[key].append(time.perf_counter_ns() - start)
            if got != py_warm[key]:
                raise SystemExit(f"{key} checksum changed between runs")

    for key in py_timings:
        results[key] = summarise(key, py_timings[key], len(searches))
        checksums[key] = py_warm[key]

    for variant in ("original", "bbox"):
        key = f"blood-{variant}"
        timings, checksum, load_ns = time_blood(
            args.binary, args.data, variant, args.runs
        )
        results[key] = summarise(key, timings, len(searches))
        checksums[key] = checksum
        blood_load[key] = load_ns

    # Every version must have done the same work.
    hits = {k: v[0] for k, v in checksums.items()}
    if len(set(hits.values())) != 1:
        print("FAIL: versions disagree on how many results they found:")
        for k, v in hits.items():
            print(f"  {k}: {v}")
        return 1

    for key in ("python-bbox", "blood-original", "blood-bbox"):
        base = checksums["python-original"]
        got = checksums[key]
        if abs(got[1] - base[1]) > 1e-6 or abs(got[2] - base[2]) > 1e-6:
            print(f"FAIL: {key} checksum differs from python-original:")
            print(f"  {base} vs {got}")
            return 1

    base_median = results["python-original"]["median_us"]

    print()
    print(f"{'version':<24}{'median us/search':>18}{'range us':>24}{'vs python':>12}")
    for key in ("python-original", "python-bbox", "blood-original", "blood-bbox"):
        r = results[key]
        speedup = base_median / r["median_us"]
        print(
            f"{key:<24}{r['median_us']:>18.2f}"
            f"{r['min_us']:>12.2f} - {r['max_us']:<10.2f}"
            f"{speedup:>11.1f}x"
        )

    print()
    print(f"load+parse: python {python_load_ns / 1e6:.1f} ms, "
          f"blood {blood_load['blood-original'] / 1e6:.1f} ms")
    print(f"checksum: {checksums['python-original'][0]} hits, "
          f"price sum {checksums['python-original'][1]:.4f}, "
          f"rounded distance sum {checksums['python-original'][2]:.4f}")
    print(f"runs per version: {args.runs}  searches per run: {len(searches)}  "
          f"stations: {len(stations)}")

    if args.out:
        args.out.write_text(
            json.dumps(
                {
                    "results": results,
                    "checksums": {k: list(v) for k, v in checksums.items()},
                    "python_load_ns": python_load_ns,
                    "blood_load_ns": blood_load,
                    "searches": len(searches),
                    "stations": len(stations),
                    "runs": args.runs,
                },
                indent=2,
            )
            + "\n"
        )
        print(f"wrote {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
