# Brimful search: Python vs Blood

One small piece of [Brimful](https://github.com/Nishanthkeelanur/brimful) — the station
search inside `get_stations()`, plus `haversine_miles()` — ported from Python to
[Blood](https://github.com/anomalyco/blood), proved to give the same answers, then timed
against the original.

Nothing here touches FastAPI, the Fuel Finder API, OSRM or the live site. No API keys, no
live data: the 8,141 stations and 1,000 searches are generated from a seed.

## Results

1,000 searches over 8,141 stations, single-threaded, 15 runs of each version, alternating.
Times are microseconds per search, median of 15, loading and parsing excluded.

| Version | Median per search | Range | vs original Python |
|---|---|---|---|
| Python, original | 2020.69 µs | 1971.03 – 2058.15 µs | 1x |
| Python, bounding box | 491.83 µs | 474.97 – 510.21 µs | 4.1x |
| Blood, original | 122.24 µs | 120.66 – 123.89 µs | 16.5x |
| Blood, bounding box | 42.37 µs | 41.81 – 43.64 µs | 47.7x |

Loading and parsing the 844 KB station file, once per process: Python 7.0 ms, Blood 1.2 ms.

Each run folds every result into a checksum (164,037 hits, price sum 24107155.5000,
rounded-distance sum 1379296.9300) and the benchmark refuses to report unless all four
versions produce the same one, so neither compiler can drop the work.

### Where the speed comes from

* The language, on the original algorithm: **16.5x**.
* The better design, within Python: **4.1x**. Within Blood: **2.9x**.
* The language, after both are redesigned: **11.6x**.

A side measurement (`python/layout_probe.py`) rewrites the Python with Blood's data
layout — flat tuples, prices in a fixed slot, an integer fuel index instead of nested
dicts — and gets only **1.12x**. So the gap really is the language, not the shape of the
data.

### Machine and versions

| | |
|---|---|
| CPU | Intel Core i9-14900K |
| OS | Ubuntu 26.04 LTS on WSL2, kernel 6.6.114.1-microsoft-standard-WSL2 |
| Python | CPython 3.14.4 (no JIT) |
| Blood | 0.0.26 (`#9278c48e`, store vintage `#33f2e756`), release build |
| Clang | Ubuntu clang 21.1.8 |

## Proving they match

Before any timing, all 1,000 searches run through both ports and the results are compared
row by row:

* the same station IDs, in the same order;
* the same prices, exactly;
* the same distance rounded to 2 decimals, exactly, because that is the sort key;
* the same distance before rounding, to within 1e-9 miles.

Both the original and the bounding-box versions pass on all 164,037 result rows. The worst
disagreement on an unrounded distance is **1.07e-14 miles** — about 17 nanometres — which is
`sin`, `cos` and `asin` differing in the last bit or two between Blood's `std.f64` and
glibc's libm.

Brimful's `tests/test_geo.py` is ported case for case in `bloodsearch/geo_tests.blood`.

## Running it

Blood on Linux needs glibc 2.27+ and Clang 16+. On Windows, work inside WSL2 and keep the
checkout in the Linux home folder: WSL reads `/mnt/*` slowly enough to skew the timings.

```sh
# in WSL2 Ubuntu
sudo apt-get update && sudo apt-get install -y clang   # if clang is missing
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh --version 0.0.26
export PATH="$HOME/.blood/bin:$PATH"

git clone https://github.com/Nishanthkeelanur/brimful-blood-bench.git ~/blood-bench
cd ~/blood-bench && ./run.sh
```

`./run.sh` is the one command: it prints the versions, regenerates the data, runs the Blood
tests, builds the release binary, re-checks that the two ports agree, then benchmarks.

```sh
./run.sh check     # the match check only
./run.sh bench     # the benchmark only
RUNS=30 ./run.sh   # more runs
```

## Layout

| Path | What |
|---|---|
| `python/search.py` | The port target: `haversine_miles` and both search loops |
| `python/gen_data.py` | Seeded generator, 8,141 stations and 1,000 searches |
| `python/compare.py` | The match check |
| `python/check_round.py` | Checks Blood's `round2` against CPython's `round(x, 2)` on this data |
| `python/bench.py` | The benchmark, alternating between the four versions |
| `python/layout_probe.py` | Side measurement: dicts vs flat tuples in Python |
| `bloodsearch/geo.blood` | Haversine and the 2-decimal rounding |
| `bloodsearch/search.blood` | Both search loops |
| `bloodsearch/geo_tests.blood` | Brimful's `test_geo.py`, ported |
| `bloodsearch/main.blood` | `dump` and `bench` modes |
| `run.sh` | Rerun everything |
| `results/bench.json` | Every raw timing from the run in the table above |

`NOTES.md` has what was easy and what was painful in Blood.
