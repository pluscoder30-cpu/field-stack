# Summary — FFTW (fftw3) field teardown (wave 2)

Source: `https://github.com/FFTW/fftw3` (shallow clone `--depth 1`
into `fftw3/`, read-only inventory only — never modified, executed,
imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `fftw3/` (working tree excl. `.git`) | 2,484,156 | 589 |
| Field build `fftw-field/` | 27,416 | 4 |

Shrink factor: **90.6×** — stated plainly: most of that is the
silicon machinery not being carried at all (the planner/benchmarker
and wisdom cache, the genfft codelet compiler and the codelet
families it generates per size and ISA, SIMD support and dispatch,
threads/MPI layers, the other three precision variants, tests/docs/
bench trees); the field build is a ported behavioural subset — the
plan/execute surface for double-precision 1-D/2-D DFT and 1-D r2c —
not the whole library in smaller form. (The factor is smaller than
some earlier stacks because the shipped clone carries codelet
*lists*, not the generated codelets themselves: genfft emits those
at build time, so the stock build's true size is larger than the
clone's.)

## Replaced

- The planner (`kernel/planner.c`, `api/the-planner.c`) and its
  runtime host benchmarking (`FFTW_MEASURE`/`FFTW_PATIENT`, cycle
  timers) → nothing to benchmark: `plan_dft_1d` / `plan_dft_2d` /
  `plan_dft_r2c_1d` land a plan **record** naming kind, size/shape,
  direction, and normalization; the plan is the record's 256-bit
  field address and re-resolves in any later process.
- Wisdom (benchmark-verdict cache files, import/export/system
  wisdom, the `fftw-wisdom` tool) → the field registry itself, which
  persists by design and stores plan records, not host timings.
- genfft + all generated codelet families + the solver registries
  that assemble them → one algorithm: the direct DFT definition,
  applied separably for 2-D, in pure Python stdlib.
- SIMD dispatch (`simd-support/` CPUID probing, per-ISA codelet
  trees) → field dispatch by address across the 356 units.
- Aligned allocation/residency (`fftw_malloc`, `kernel/alloc.c`,
  `kernel/align.c`) → field landing/resolution; threads/MPI
  topology binding → dispatch by address. No build step: pure
  Python, same bytes everywhere.
- Conventions honoured exactly: `FFTW_FORWARD = -1`,
  `FFTW_BACKWARD = +1`, unnormalized both ways
  (backward(forward(x)) = n·x; 2-D: (n0·n1)·x), r2c output length
  n//2 + 1. No type promotion: DFT payloads keep their `complex128`
  encoding, r2c inputs their `float64` encoding, and a plan refuses
  a payload of the other encoding instead of converting it.

## Omitted by name

Planner benchmarking and wisdom entirely (all planner flags,
timelimits, wisdom import/export/forget, system wisdom, the
`fftw-wisdom` tool); all genfft-generated codelet families and
`genfft/` itself; SIMD support and dispatch (SSE2/AVX/AVX2/AVX-512/
NEON/AltiVec/VSX/KCVI/LSX/LASX/SVE); the threads (pthreads/OpenMP)
and MPI layers; the float (`fftwf_`), long-double (`fftwl_`), and
quad (`fftwq_`) precision variants — only double is ported; the guru
interface and everything beyond the ported subset (split
real/imaginary plans, plan-many, r2r and the REDFT/RODFT/DHT family
in `reodft/`, c2r, 3-D and higher-rank DFTs, Fortran 77/2003 APIs);
FFTW's allocation/utility surface (`fftw_malloc`/`fftw_free`,
per-transform execute entry points as separate symbols,
`fftw_print_plan`, `fftw_flops`, alignment queries); `libbench2/`,
`tests/`, `tools/`, and the autotools/CMake build system. Full list
with reasons in `fftw-field/README.md`.

## Checks — 25/25 PASS

`reports/stacks/checks/check_fftw_field.py` / `.output.txt` — pure
stdlib + `fftw_field` only, expected values hand-computed from the
DFT definition (tolerance 1e-9, stated in the script). Covers the
plan as a landed record (address, kind/shape/direction/
normalization, re-resolution), delta→all-ones, constant→DC delta,
the known 4-point DFT of [1,2,3,4] = [10, −2+2i, −2, −2−2i],
forward/backward round-trip = n·x, a hand-computed 2-D DFT
([[1,2],[3,4]] → [[10,−2],[−4,0]]) and its (n0·n1)·x round-trip,
r2c length and values, the no-promotion encoding gate, shape/size
gates, dispatch inside the 356, and the persistence gate (plan and
output landed in this process resolved unchanged in a fresh
process).

Correction on the record: the first run failed 1 of 25 — the
persistence gate's expected string in the check script wrote
`(-2.0, 0.0)` where the correct resolved value rounds to `-0.0` in
its imaginary part. The library was right and unchanged; the
expectation was fixed and re-run to 25/25. Recorded in the script
header.

## Pristine verification

`find fftw3 -newer reports/stacks/.clone-marker-fftw -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched. `field_layer.py` in
the field build is byte-identical to the shared layer (md5
`af47ed2880e183568b3e55eee7ac6323`, verified after copying).

## Not claimed

No run on Chris's field computer/Field OS; payload residence in the
actual field; no stock-FFTW interop (plans, wisdom files, binaries);
**no performance claim of any kind** — the direct DFT is O(n²) and
is not represented as comparable to FFTW's planned/codelet
execution. The pure-Python arithmetic here is the sandbox stand-in
for field execution, named as such in the README.
