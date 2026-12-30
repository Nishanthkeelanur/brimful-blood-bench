"""Prove the two ports give the same answers.

Reads the Blood dump on stdin (or from a path) and checks it against the
Python search over the same data, for every one of the 1,000 searches:

  * the same station IDs, in the same order,
  * the same prices, exactly,
  * the same distance before rounding, to within 1e-9 miles,
  * the same distance after rounding, exactly, because that is the sort key.

Exits non-zero and prints the first few mismatches if anything differs.
"""

import json
import sys
from pathlib import Path

from search import search_bbox, search_original

DISTANCE_TOLERANCE = 1e-9
MAX_REPORTED = 10


def parse_dump(text):
    """The dump, as a list of lists of (id, price, rounded, exact)."""
    searches = []
    current = None
    expected = 0
    for line in text.splitlines():
        if not line:
            continue
        # Station ids start with "ST", so match the header's space.
        if line.startswith("S "):
            _, _index, count, _fuel = line.split()
            if current is not None and len(current) != expected:
                raise SystemExit(f"dump: search has {len(current)} rows, header said {expected}")
            current = []
            expected = int(count)
            searches.append(current)
        else:
            sid, price, rounded, exact = line.split()
            current.append((sid, float(price), float(rounded), float(exact)))
    if current is not None and len(current) != expected:
        raise SystemExit(f"dump: search has {len(current)} rows, header said {expected}")
    return searches


def main() -> int:
    if len(sys.argv) < 4:
        print("usage: compare.py <stations.json> <searches.json> <original|bbox> [dump]")
        return 2

    stations = json.loads(Path(sys.argv[1]).read_text())["stations"]
    searches = json.loads(Path(sys.argv[2]).read_text())["searches"]
    variant = sys.argv[3]
    search = search_bbox if variant == "bbox" else search_original

    dump_text = Path(sys.argv[4]).read_text() if len(sys.argv) > 4 else sys.stdin.read()
    blood = parse_dump(dump_text)

    if len(blood) != len(searches):
        print(f"FAIL: dump has {len(blood)} searches, expected {len(searches)}")
        return 1

    problems = []
    rows = 0
    worst_distance = 0.0

    for i, spec in enumerate(searches):
        mine = search(stations, spec["lat"], spec["lng"], spec["fuel"], spec["radius"])
        theirs = blood[i]

        if len(mine) != len(theirs):
            problems.append(f"search {i}: Python found {len(mine)}, Blood found {len(theirs)}")
            continue

        for j, (want, got) in enumerate(zip(mine, theirs)):
            rows += 1
            sid, price, rounded, exact = got
            if want["id"] != sid:
                problems.append(f"search {i} row {j}: id {want['id']!r} vs {sid!r}")
            if want["price"] != price:
                problems.append(f"search {i} row {j}: price {want['price']!r} vs {price!r}")
            if want["distance_miles"] != rounded:
                problems.append(
                    f"search {i} row {j}: rounded {want['distance_miles']!r} vs {rounded!r}"
                )
            gap = abs(want["exact_miles"] - exact)
            worst_distance = max(worst_distance, gap)
            if gap > DISTANCE_TOLERANCE:
                problems.append(
                    f"search {i} row {j}: distance {want['exact_miles']!r} vs {exact!r}"
                    f" (off by {gap:g})"
                )
            if len(problems) > MAX_REPORTED:
                break
        if len(problems) > MAX_REPORTED:
            break

    if problems:
        print(f"FAIL ({variant}): {len(problems)} mismatch(es), first few:")
        for p in problems[:MAX_REPORTED]:
            print("  " + p)
        return 1

    print(
        f"MATCH ({variant}): {len(searches)} searches, {rows} result rows, "
        f"ids/order/prices/rounded distances identical, "
        f"worst unrounded distance gap {worst_distance:.3g} miles"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
