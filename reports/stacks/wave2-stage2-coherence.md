# Wave 2 — Stage 2 — Coherence review

**Category: INTERNALLY COHERENT** (the replacement is Chris's
documented model and nothing else — 2026-12-03 conversion brief,
2026-12-02 combined discipline, 2026-11-18 stick table).

## The physics, held in all six

- One address space, shared across the wave's builds in fact, not
  just in pattern: BLIS's lifecycle records land in the same default
  space the wave-1 OpenBLAS build uses, and oneMKL dispatches through
  each operand's own space — the one correction this wave needed
  (below) was precisely a coherence fix, aligning a second in-memory
  space object with the persisted registry.
- **No unified-type promotion, actively refused in checked
  behaviour:** BLIS's typed names check the prefix against the
  payload-header dtype and raise on mismatch; oneMKL's checks cover
  mixed-dtype raising; XNNPACK errors on any non-fp32 request rather
  than converting; FFTW's encoding gate refuses cross-encoding
  payloads (complex128 DFT vs float64 r2c kept distinct).
- The two topology stacks (oneTBB, OpenMP) port partitioning and
  dispatch *semantics* only, and both READMEs state in plain words
  that execution is sequential Python and no parallelism or speedup
  is claimed. `omp_get_num_threads()` and the arena's max concurrency
  return the declared 356 — the constitution, never a probed host.
  OpenMP's checks prove partition coverage exact across all 356
  units on a 720-item payload; oneTBB's prove chunk coverage exact
  with no overlap.
- FFTW honours the stock conventions exactly (FORWARD=−1,
  BACKWARD=+1, unnormalized — backward∘forward = n·x), because the
  convention is mathematics, not silicon. Its map names the planner
  for what it is: a signature benchmark-and-cache form of P3 — the
  library times the host and caches the verdict as "wisdom."

## Honest compositions, stated in the maps themselves

- oneMKL's shrink factor (421.6×) is computed against a specification
  document tree, and its summary says so in the same breath; against
  the oneMKL element subtree alone (2,460,813 B — renamed **oneMath**
  in the current public spec, a find recorded in map and summary) it
  is 106.4×. No claim is made anywhere about oneMKL's proprietary
  internals, which were never seen.
- BLIS's small field size is stated plainly as a consequence of
  riding wave 1 — the total field BLAS surface is blis-field *plus*
  openblas-field.
- FFTW's 90.6× *understates* the stock build: the clone ships codelet
  lists (`codlist.mk`); genfft emits the actual codelet C files at
  build time. The summary records the direction of the distortion
  instead of quietly taking the smaller factor.

## The loader-code gap stands

Unchanged from waves and batches before: his written pattern, not his
loader code, which is not in the corpus.
