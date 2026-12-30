#!/usr/bin/env bash
# Reruns the whole thing: generate data, check both ports agree, then benchmark.
#
#   ./run.sh              everything
#   ./run.sh check        the match check only
#   ./run.sh bench        the benchmark only (needs a previous check)
#
# Expects to be run inside WSL2 Ubuntu from the directory that holds it.
set -euo pipefail

export PATH="$HOME/.blood/bin:$HOME/.local/bin:$PATH"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here"

runs="${RUNS:-15}"
what="${1:-all}"
out="$here/results"
mkdir -p "$out" "$here/data"

step() { printf '\n== %s\n' "$1"; }

step "versions"
clang --version | head -1
blood --version
uv run --quiet python --version
printf 'cpu: %s\n' "$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
printf 'os: %s  kernel %s\n' "$(lsb_release -ds 2>/dev/null || echo unknown)" "$(uname -r)"

step "test data"
uv run --quiet python python/gen_data.py data

step "blood tests"
(cd bloodsearch && blood test)

step "blood build (release)"
(cd bloodsearch && blood build -o "$here/bloodsearch_bin")

if [ "$what" = "all" ] || [ "$what" = "check" ]; then
  step "rounding check"
  uv run --quiet python python/check_round.py data

  for variant in original bbox; do
    step "match check: $variant"
    ./bloodsearch_bin dump data/stations.json data/searches.json "$variant" \
      > "$out/dump_$variant.txt"
    uv run --quiet python python/compare.py data/stations.json data/searches.json \
      "$variant" "$out/dump_$variant.txt"
  done
fi

if [ "$what" = "all" ] || [ "$what" = "bench" ]; then
  step "benchmark ($runs runs each, alternating)"
  uv run --quiet python python/bench.py \
    --data data \
    --binary ./bloodsearch_bin \
    --runs "$runs" \
    --out "$out/bench.json"

  step "side measurement: how much of the gap is the data layout"
  uv run --quiet python python/layout_probe.py data "$runs"
fi
