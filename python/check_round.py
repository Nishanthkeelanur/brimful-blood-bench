"""Check that Blood's round2 agrees with CPython's round(x, 2) on this data.

Blood rounds by scaling by 100 and rounding ties to even; CPython rounds the
double's exact decimal expansion. They are not the same function (2.675 is the
classic split), so rather than assume, this re-derives every distance the
benchmark produces and compares the two rules on all of them.
"""

import json
import math
import sys
from pathlib import Path

from search import search_original


def scaled_ties_even(x: float) -> float:
    """What geo.blood's round2 computes."""
    y = x * 100.0
    floor = math.floor(y)
    frac = y - floor
    if frac > 0.5:
        unit = floor + 1
    elif frac < 0.5:
        unit = floor
    else:
        unit = floor if floor % 2 == 0 else floor + 1
    return unit / 100.0


def main() -> int:
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    stations = json.loads((data / "stations.json").read_text())["stations"]
    searches = json.loads((data / "searches.json").read_text())["searches"]

    checked = 0
    differing = []
    for spec in searches:
        for row in search_original(
            stations, spec["lat"], spec["lng"], spec["fuel"], spec["radius"]
        ):
            checked += 1
            if scaled_ties_even(row["exact_miles"]) != row["distance_miles"]:
                differing.append(row["exact_miles"])

    if differing:
        print(f"FAIL: {len(differing)} of {checked} distances round differently")
        for x in differing[:5]:
            print(f"  {x!r}: CPython {round(x, 2)!r}, scaled {scaled_ties_even(x)!r}")
        return 1

    print(f"ROUNDING OK: all {checked} distances round the same both ways")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
