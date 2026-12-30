# Notes on the port

Blood 0.0.26, first time writing it. 488 lines of Blood across four files — `geo.blood` 48,
`search.blood` 193, `main.blood` 144, `geo_tests.blood` 103.

## How many attempts

Two compiler rejections and two failing tests, all fixed in one edit each. No attempt was
abandoned and nothing had to be redesigned around a missing feature.

| # | What happened | Fix |
|---|---|---|
| 1 | `check` rejected `fn order(hits: mut Vec<Hit>)`: *mutability goes before the parameter name* | `fn order(mut hits: Vec<Hit>)` |
| 2 | `check` rejected `for x in [0.0, 12.5, ...]`: *the float literal has no type from its slot* | Bind the list first: `let lats: Vec<f64> = [...]` |
| 3 | A test of mine failed, asserting the wrong property | My bug, not the compiler's — see below |
| 4 | Same test, 1 ULP short | Padded the bounding box — see below |

Both rejections were on the first `check` of a file, and only #1 was in the port itself.
`geo.blood` and `main.blood` (the driver, with the JSON decode, the CLI and the timing loop)
both passed `blood check` first time. That was the surprise of the exercise — I expected to
spend the afternoon arguing with a pre-alpha compiler about ownership and never did.

## What was easy

* **`blood map --sig` and `blood show --docs` are the whole game.** Three commands —
  `blood map --sig 'std.f64.*'`, `blood show --docs std.Vec.sort_by`,
  `blood show --docs std.json.Attrs` — answered every question I had without guessing.
  `blood show --docs std.Vec.sort_by` saying "keeping equal items in order" settled the
  tie-break question outright, which would otherwise have needed an experiment.
* **`sort_by` is stable.** Python's sort is stable, so full ties keep input order. Blood's
  does too, and says so in its own docs, so the two agree without an index tiebreak. There
  are 784 full sort-key ties in the test data, so this is actually exercised.
* **`std.json` with `@derive(std.Json)` and `@std.Json(rename: "E10")`** decoded the shared
  data file with no hand-written parsing. A missing price becoming `Option.None` is the
  derive's default behaviour for an `Option` field, which is exactly Python's
  `prices.get(fuel)` returning `None`. The enum variant renames let the fuel code decode
  straight from `"B7_STANDARD"` into a `Fuel` variant.
* **`std.f64.round_ties_even`** existed, which is what `round()` needs, and
  `std.f64.{sin,cos,asin,sqrt,abs,min}` were all where `blood map --sig` said they were.
* **`let .Some(price) = ... else { continue }`** maps one-for-one onto Python's
  `if price is None: continue`, so the loop body reads like the original.
* **Build times.** `blood build` on this package is 1.7 s cold. `blood test` on a fully cached tree is 0.14 s.
* **The error messages name the fix.** Rejection #1 printed the corrected syntax verbatim.
  That is the difference between a 20-second fix and a trip to the reference.

## What was painful

Honestly, very little — but these cost real time:

* **Untyped float literals in a list.** `for radius in [1.0, 5.0, 12.0, 25.0]` is refused:
  a list literal gets its element type from the slot it lands in, and a `for` header is not
  one. The message tells you to suffix or annotate, which works, but it is the one place
  the inference felt thinner than Rust's.
* **No `Ord` for `f64`.** Expected — NaN makes a total order a lie — but it means the sort
  comparator is a five-branch `if` chain rather than a `.cmp()` pair. The Python is one
  tuple key. This is the only place where the Blood is meaningfully longer than the Python.
* **`std.sys.Clock.now()` is the only clock.** Fine here, but there is no `Instant` you can
  get from the live clock, so the benchmark does `u64` nanosecond subtraction by hand.
* **Shell quoting, not Blood.** Writing `.blood` files through nested `bash -lc '...'`
  heredocs mangled the backticks in doc comments. Not the language's fault, but it ate a
  cycle, and the fix — keep the source on the Windows side and copy it in — is also what
  makes the repo readable.

## Two things I got wrong, and what they say about the method

**The bounding-box test was wrong before the bounding box was.** My first version asserted
that the box's corner is at least `radius` miles from the centre, measured along a parallel.
That is not the property that matters. The property is that every point within `radius`
miles of the centre is inside the box, and the box's east-west half-width has to be sized
on `asin(sin(r/R) / cos(lat))`, whose maximum is reached north or south of the centre, not
due east of it. The test failed at 24.99999 miles and I nearly "fixed" working code.
Rewriting the test against the closed form was the fix.

**Then it failed by one bit.** `box.1 - lat` and `radius * KM_PER_MILE / EARTH_RADIUS_KM`
compute the same quantity two ways and land 1 ULP apart. Rather than add a tolerance to the
test — which would have hidden a box that is genuinely one bit too small — both ports now
grow the box by a relative `1e-12`. A box that is too big only sends extra stations to the
haversine, which rejects them on distance; a box that is too small drops a station that
belongs in the answer. The cost is nothing and the property is now provable.

## The rounding, which is not identical

`round(x, 2)` in CPython rounds the double's exact decimal expansion. Blood's `round2`
multiplies by 100, rounds ties to even, divides by 100. **These are not the same function.**
`2.675` is the classic case: CPython says `2.67`, the scaled version says `2.68`.

This matters because the rounded distance is the second sort key. So rather than assume,
`python/check_round.py` re-derives all 164,037 distances the benchmark produces and compares
both rules on every one. They agree on all of them, on every run. `geo_tests.blood` has a
test pinning the agreement and a second test pinning the `2.675` disagreement, so the code
says what is true rather than what would be tidy.

It cannot move the benchmark either way: `round2` is called once per *hit* (about 164 per
search) against 8,141 haversines per search.

## On the fairness of the comparison

The Python keeps Brimful's shape — a list of dicts, a nested `prices` dict, a dict per
result row. The Blood uses a struct with four `Option<f64>` fields and a struct per result
row, because that is what idiomatic Blood looks like. That is a real difference that is not
the language, so `python/layout_probe.py` measures it: rewriting the Python with Blood's
layout buys **1.12x** of the 16.5x. The rest is the interpreter.

Two things deliberately kept the same, where it would have been easy to let Blood cheat:

* The fuel-to-price lookup happens **inside** the loop in both, once per station. Hoisting
  the `match fuel` out of the Blood loop would have been free and Python cannot hoist its
  dict lookup.
* The result row is built and pushed in both, including the station ID. Blood's `str` is
  inline up to 23 bytes so `"ST00000"` costs no allocation, where CPython allocates a dict
  per row — but that is a genuine property of the two languages, not a thumb on the scale.

## Would it matter to a real Brimful user

Probably not, and the honest answer is in what this benchmark does not measure. A real
request spends its time on the Fuel Finder fetch and the OSRM drive-time matrix — network
round trips measured in tens or hundreds of milliseconds. The search itself goes from about
2.0 ms to 0.04 ms per request. Saving 2 ms inside a 200 ms request is not something a driver
with a phone at a petrol station will ever feel.

What would be felt is the redesign, and only at scale: the bounding box alone takes Python
from 2.0 ms to 0.5 ms, for about fifteen lines, in the language the site is already written
in. That is the change worth making. Blood's extra 11.6x on top is real, reproducible, and
would matter if Brimful ever served enough concurrent searches for CPU to be the constraint
— which, for a UK fuel price map, it will not.

The port was worth doing to find that out. Putting it in the live site would not be.
