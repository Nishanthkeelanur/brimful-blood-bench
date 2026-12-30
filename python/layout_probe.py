"""How much of Blood's lead is the language, and how much is the data layout?

The faithful Python port keeps Brimful's shape: a list of dicts, a nested
`prices` dict, and a dict per result row. The Blood port uses a struct with
four `Option<f64>` fields and a struct per result row, because that is what
idiomatic Blood looks like. Some of the gap between them is therefore layout,
not language.

This times a Python version with Blood's layout - flat tuples, prices in a
fixed slot, an integer fuel index - over the same data. The difference between
it and the faithful version is the part of the gap that porting to Blood would
have given a Python programmer for free.

It is a side measurement, not part of the headline table.
"""

import json
import statistics
import sys
import time
from pathlib import Path

from search import haversine_miles, search_original

FUELS = ["E10", "E5", "B7_STANDARD", "B7_PREMIUM"]


def flatten(stations):
    """(id, lat, lng, e10, e5, b7_standard, b7_premium), None for no price."""
    out = []
    for s in stations:
        prices = s["prices"]
        out.append(
            (
                s["id"],
                s["lat"],
                s["lng"],
                prices.get("E10"),
                prices.get("E5"),
                prices.get("B7_STANDARD"),
                prices.get("B7_PREMIUM"),
            )
        )
    return out


def search_flat(stations, lat, lng, fuel_index, radius):
    slot = 3 + fuel_index
    found = []

    for station in stations:
        price = station[slot]
        if price is None:
            continue

        distance = haversine_miles(lat, lng, station[1], station[2])
        if distance > radius:
            continue

        found.append((price, round(distance, 2), station[0], distance))

    found.sort(key=lambda row: (row[0], row[1]))
    return found


def checksum_dicts(stations, searches):
    hits = 0
    price_sum = 0.0
    for spec in searches:
        found = search_original(
            stations, spec["lat"], spec["lng"], spec["fuel"], spec["radius"]
        )
        hits += len(found)
        for row in found:
            price_sum += row["price"]
    return hits, price_sum


def checksum_flat(flat, searches):
    hits = 0
    price_sum = 0.0
    for spec in searches:
        found = search_flat(
            flat, spec["lat"], spec["lng"], FUELS.index(spec["fuel"]), spec["radius"]
        )
        hits += len(found)
        for row in found:
            price_sum += row[0]
    return hits, price_sum


def time_it(fn, runs):
    fn()
    timings = []
    for _ in range(runs):
        start = time.perf_counter_ns()
        fn()
        timings.append(time.perf_counter_ns() - start)
    return timings


def main() -> int:
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 10

    stations = json.loads((data / "stations.json").read_text())["stations"]
    searches = json.loads((data / "searches.json").read_text())["searches"]
    flat = flatten(stations)

    # Same answers, or the comparison means nothing.
    for spec in searches[:200]:
        want = search_original(
            stations, spec["lat"], spec["lng"], spec["fuel"], spec["radius"]
        )
        got = search_flat(
            flat, spec["lat"], spec["lng"], FUELS.index(spec["fuel"]), spec["radius"]
        )
        if [r["id"] for r in want] != [r[2] for r in got]:
            print("FAIL: the flat layout gives different answers")
            return 1

    dict_timings = time_it(lambda: checksum_dicts(stations, searches), runs)
    flat_timings = time_it(lambda: checksum_flat(flat, searches), runs)

    n = len(searches)
    dict_us = statistics.median(t / 1000.0 / n for t in dict_timings)
    flat_us = statistics.median(t / 1000.0 / n for t in flat_timings)

    print(f"python, dicts (the faithful port): {dict_us:8.2f} us/search")
    print(f"python, Blood's flat layout:       {flat_us:8.2f} us/search")
    print(f"layout alone buys Python:          {dict_us / flat_us:8.2f}x")
    print(f"({runs} runs each, median; same answers checked on 200 searches)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
