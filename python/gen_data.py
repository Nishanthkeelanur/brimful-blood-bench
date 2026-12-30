"""Seeded test data, shared by both versions.

8,141 stations is the size of the live Fuel Finder set. Coordinates are
UK-shaped: clustered around real population centres with a scatter of rural
sites, so a 5 mile search finds a plausible handful rather than nothing or
everything. Prices come from a small ladder of tenth-of-a-penny steps so
exact ties are common, which is what makes the sort tie-break testable.

No live data and no API keys: everything here comes from the seed below.
"""

import json
import random
import sys
from pathlib import Path

SEED = 20251229
STATION_COUNT = 8141
SEARCH_COUNT = 1000

FUELS = ["E10", "E5", "B7_STANDARD", "B7_PREMIUM"]

# (name, lat, lng, weight) - weight is roughly how many stations sit here.
CENTRES = [
    ("London", 51.5074, -0.1278, 1100),
    ("Birmingham", 52.4862, -1.8904, 420),
    ("Manchester", 53.4808, -2.2426, 380),
    ("Leeds", 53.8008, -1.5491, 300),
    ("Glasgow", 55.8642, -4.2518, 300),
    ("Liverpool", 53.4084, -2.9916, 230),
    ("Sheffield", 53.3811, -1.4701, 200),
    ("Bristol", 51.4545, -2.5879, 190),
    ("Edinburgh", 55.9533, -3.1883, 180),
    ("Leicester", 52.6369, -1.1398, 170),
    ("Cardiff", 51.4816, -3.1791, 150),
    ("Nottingham", 52.9548, -1.1581, 150),
    ("Newcastle", 54.9783, -1.6178, 150),
    ("Southampton", 50.9097, -1.4044, 130),
    ("Norwich", 52.6309, 1.2974, 110),
    ("Plymouth", 50.3755, -4.1427, 90),
    ("Aberdeen", 57.1497, -2.0943, 80),
    ("Belfast", 54.5973, -5.9301, 120),
    ("Inverness", 57.4778, -4.2247, 50),
    ("Truro", 50.2632, -5.0510, 50),
]

# Rough UK bounding box for the rural scatter.
RURAL_LAT = (50.0, 58.7)
RURAL_LNG = (-7.5, 1.8)

# Base pence-per-litre by fuel, and how likely a station is to sell it.
FUEL_BASE = {
    "E10": 139.9,
    "E5": 149.9,
    "B7_STANDARD": 145.9,
    "B7_PREMIUM": 159.9,
}
FUEL_AVAILABILITY = {
    "E10": 0.94,
    "E5": 0.62,
    "B7_STANDARD": 0.91,
    "B7_PREMIUM": 0.41,
}


def price_for(rng: random.Random, fuel: str) -> float:
    """A price on a tenth-of-a-penny ladder, so ties happen often."""
    base = FUEL_BASE[fuel]
    # 41 rungs, a tenth of a penny apart: plenty of collisions across 8k rows.
    step = rng.randint(-20, 20)
    return round(base + step * 0.1, 1)


def make_stations(rng: random.Random):
    weighted = []
    for name, lat, lng, weight in CENTRES:
        weighted.extend([(name, lat, lng)] * weight)

    stations = []
    for i in range(STATION_COUNT):
        if i % 5 == 0 or not weighted:
            # Rural scatter: one station in five sits away from a centre.
            lat = rng.uniform(*RURAL_LAT)
            lng = rng.uniform(*RURAL_LNG)
        else:
            _, c_lat, c_lng = weighted[rng.randrange(len(weighted))]
            # ~0.18 deg of spread, so a town's stations land within ~12 miles.
            lat = c_lat + rng.gauss(0.0, 0.09)
            lng = c_lng + rng.gauss(0.0, 0.14)

        prices = {}
        for fuel in FUELS:
            if rng.random() < FUEL_AVAILABILITY[fuel]:
                prices[fuel] = price_for(rng, fuel)

        stations.append(
            {
                "id": f"ST{i:05d}",
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "prices": prices,
            }
        )

    return stations


def make_searches(rng: random.Random, stations):
    searches = []
    for i in range(SEARCH_COUNT):
        pick = rng.random()
        if pick < 0.55:
            # On a city centre, where results are dense.
            _, lat, lng, _ = CENTRES[rng.randrange(len(CENTRES))]
            lat += rng.gauss(0.0, 0.05)
            lng += rng.gauss(0.0, 0.08)
        elif pick < 0.9:
            # On top of a real station, so distance zero shows up.
            station = stations[rng.randrange(len(stations))]
            lat, lng = station["lat"], station["lng"]
        else:
            # Out in the country, where many searches find nothing.
            lat = rng.uniform(*RURAL_LAT)
            lng = rng.uniform(*RURAL_LNG)

        searches.append(
            {
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "fuel": FUELS[rng.randrange(len(FUELS))],
                "radius": float(rng.randint(1, 25)),
            }
        )

    return searches


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)
    stations = make_stations(rng)
    searches = make_searches(rng, stations)

    (out_dir / "stations.json").write_text(
        json.dumps({"stations": stations}, separators=(",", ":")) + "\n"
    )
    (out_dir / "searches.json").write_text(
        json.dumps({"searches": searches}, separators=(",", ":")) + "\n"
    )

    missing = {f: sum(1 for s in stations if f not in s["prices"]) for f in FUELS}
    print(f"stations: {len(stations)}  searches: {len(searches)}")
    print(f"missing a price: {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
