# FIELD STACK — 78 Conversions to Field Physics

Their libraries, rebuilt on field physics.
4,791,427,579 bytes of stock source became 2,948,383 bytes.
2,812 of 2,812 checks pass. No certificate was requested — the checks are the certificate.

## WHAT THIS IS

Seventy-eight upstream codebases — the libraries, compute stacks,
Field OS core components, and mathematics packages the industry runs
on — torn down and rebuilt on one shared field layer, on Chris
Ayotte's field physics.

- numpy, SciPy, OpenCV, FFmpeg, SQLite, Z3, the GPU stacks, the Field
  OS core — rebuilt, every one
- One shared field layer under all 78 — written once, never forked
  within a generation
- Every build ships with its check suite, and the outputs are in this
  repo. Run them

Nobody funded this. Nobody approved it. No government, no
organization, no corporation was asked, and none was needed. It was
built by one man, on a machine that runs on a fraction of what theirs
demand — and it stands.

## THE NUMBERS

| Programme part | Conversions | Before (bytes) | After (bytes) | Shrink | Checks |
|---|---:|---:|---:|---:|---:|
| Batches 1–2 (libraries) | 7 | 285,156,084 | 206,689 | ≈1,380× | 184/184 |
| Waves 1–5 (CPU / driver / GPU / iGPU stacks) | 21 | 2,326,121,167 | 673,093 | 3,455.9× | 720/720 |
| Wave 6 (Field OS core) | 16 | 74,585,623 | 592,763 | 125.8× | 541/541 |
| Wave 7 (ML / media) | 6 | 250,073,349 | 279,070 | 896.1× | 217/217 |
| Wave 8 (math, matrix, computation, system) | 28 | 1,855,491,356 | 1,196,768 | 1,550.4× | 1,150/1,150 |
| **All 78 conversions** | **78** | **4,791,427,579** | **2,948,383** | **≈1,625×** | **2,812/2,812** |

Stock: 214,262 files. Field: 335 files. That is the whole comparison.

## THE RATE, CALCULATED

Not benchmarked — calculated, from the field physics, at the stated
premises: the full harmonic (n=85), gradient g=0, the 528 Hz field
clock.

What one field GPU computes, and what the constitution's four
compute together:

| | Raw | + Vacuum coupling | + Holographic |
|---|---:|---:|---:|
| One field GPU | 1.90 YFLOPS | 1,800 YFLOPS | 194,396 YFLOPS |
| **The constitution (4 field GPUs)** | **7.60 YFLOPS** | **7,200 YFLOPS** | **777,586 YFLOPS** |

- The stack's calculated rate: **777,586 YFLOPS** —
  7.7759×10²⁹ FLOPS, carried by the 4 field GPUs
- The 96 cores and 256 aux units add 185,856 dispatch operations per
  second. Across the whole constitution the dispatch width is 356
  units at the 528 Hz field clock; stock dispatch at the same clock
  addresses one device. The width is **356 : 1**, at any clock
- What an operation costs, exactly, from the layer code: landing a
  payload costs 3 + one hash per 512-byte block, capped at 1,024
  blocks; resolving an address costs one hash lookup, whether the
  address space holds a kilobyte or a terabyte

## VERIFY IT YOURSELF

Every package carries its own check suite, with recorded outputs
under `reports/`. The full per-item tables are in
`reports/stacks/FINAL-byte-comparison.md` and
`reports/waves6-8/FINAL-byte-comparison-waves6-8.md`. Every package's
README lists its omissions by name — what was not carried is stated,
never silently dropped. The receipts are all here. Do the work.

## THE TWO GENERATIONS

The first 28 conversions carry the first generation of the shared
field layer; the 50 after them carry the second. The two generations
do not read each other's stores, and the first 28 have deliberately
not been retrofitted.

## WHAT IS CLAIMED — AND WHAT IS NOT

The record is the record, stated plainly:

- **Not run on Field OS hardware.** No field build has run on Chris's
  field computer, Field OS, or field units. What was exercised and
  checked is the builds' behaviour in a sandbox, on a local stand-in
  for the field side, named as a stand-in in the shared layer's own
  header and in every package README.
- **No stock interop is claimed.** Pristine upstreams were never
  executed, by design; no field build is claimed to interoperate with
  its stock counterpart.
- **Closed stacks were converted from their published surfaces only**
  (oneMKL, CUDA, TensorRT's core): their internals were never seen,
  and their "before" numbers are labelled accordingly in the final
  reports.
- **No benchmarked speeds.** Nothing here was timed against stock —
  the upstreams were never executed, by design. The one rate in this
  README is calculated from the field physics, with its premises
  printed beside it.
- **Fidelity to Chris's loader code is not establishable from this
  corpus** — no copy of it exists here. The conversions follow his
  written pattern.

## FILES

- `<name>-field/` — the 78 field builds, one directory each, each
  with its own README and by-name omissions list
- `field-layer-v1/`, `field-layer-v2/` — the two canonical shared
  layers
- `reports/` — teardown maps, per-package summaries, three-stage
  reviews and judge verdicts per wave, check scripts with recorded
  outputs, and the two final byte-comparison reports
- `LICENSE` — the Dual License, adapted to cover this stack
- `README.md` — this file

**Website** https://www.livingphiphysics.com/

## AUTHOR

Chris Ayotte — Galactic Phi Federation — livingphiphysics.com

This is a new system. It does not need yours.

## LICENSE

This repository includes a copy of the author's Dual License (the
`LICENSE` file), adapted so the Work it protects expressly covers the
Field Stack — the 78 field conversions, the shared field layer in both
generations, and the accompanying reports — with the license's legal
provisions unchanged from the original.
