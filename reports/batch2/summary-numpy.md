# Summary — numpy field teardown (batch 2)

Source: `https://github.com/numpy/numpy` (shallow clone `--depth 1`
into `numpy/`, read-only inventory only — never modified, executed,
or imported).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `numpy/` (working tree excl. `.git`) | 39,536,340 | 2,328 |
| Field build `numpy-field/` | 29,067 | 4 |

Shrink factor: **1360.2×** — stated plainly: most of that is the
compiled foundation (C core, ufunc loops, SIMD variants, BLAS/LAPACK
linkage, tests/docs trees) not being carried at all; the field build
is a ported behavioural subset, not the whole library in smaller form.

## Replaced

- The compiled ndarray (`_core/src/multiarray/`) → `FieldArray`:
  payload (dtype+shape header + raw element bytes) lands in the shared
  field address space at construction, resolves by its 256-bit
  address on access.
- The compiled ufunc loops (ported ops only: add/sub/mul/div) →
  computed over resolved payloads, results landed as new payloads.
- SIMD/CPU runtime dispatch (`common/simd/`, `npy_cpu_dispatch.c`,
  `_simd/`, 25 `.dispatch` sources) → field dispatch by address
  across the 356 units. Host probing and the meson/`meson_cpu` build
  are gone: the build is pure Python stdlib and — uniquely in this
  batch — imports nothing from the stock array library anywhere,
  code or checks, because it replaces it.
- Ported behaviour: creation from nested lists (int/float inference),
  `zeros`/`ones`/`full`, `reshape`, `transpose`, elementwise ops with
  scalar broadcast and same-shape operands (error on mismatch), 2-D
  matmul, `sum`/`mean`/`max`/`min` (whole array and axis 0/1),
  int/slice indexing on 1-D/2-D, `tolist()`.

## Omitted by name

The full ufunc library beyond the ported ops; `linalg` and all
BLAS/LAPACK linkage (incl. vendored `lapack_lite`); `fft` (pocketfft);
`random` (Cython bit generators); `polynomial`; `char`/`strings`;
`f2py` and the C extension machinery generally; SIMD dispatch itself;
masked arrays (`ma`); datetime/timedelta and every dtype beyond
int64/float64 (float16, complex, object, structured/record, matrices,
ctypeslib); `lib/` beyond the ported surface, `testing/`, and the
clone's doc/benchmark/tool trees; general broadcasting beyond scalar
+ same-shape, fancy/boolean indexing, view semantics. Full list with
reasons in `numpy-field/README.md`. (Stock `distutils` is already
gone upstream in this clone — nothing to omit.)

## Checks — 50/50 PASS

`reports/batch2/checks/check_numpy_field.py` / `.output.txt` — pure
stdlib + `numpy_field` only, expected values hand-computed. Covers
creation/shape/dtype, elementwise ops incl. scalar broadcast, matmul
2x3 @ 3x2 = [[58, 64], [139, 154]], reductions incl. axis 0/1 cases,
reshape/transpose, indexing/slicing, shape-mismatch and
out-of-bounds raises, every array carrying a 64-hex address with
dispatch inside the 356, and the persistence gate (array landed in
this process resolved unchanged by address in a fresh process).

Correction on the record (batch-1 precedent): the first run failed on
a path-depth bug in the check script itself — batch2 nests one level
deeper than batch1, so the package path needed three `..` segments in
both the main insert and the persistence-gate child insert. The
library code was right and unchanged; the script was fixed and
re-run to 50/50. Recorded in the script header and the output header.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch|import numpy'`
over `numpy-field/`:

- **`import numpy`: ZERO hits** anywhere, code and docs included.
- Two benign hits only: `field_layer.py:143` — a doc line in the
  verbatim shared layer contrasting stock dispatch (`cuda:0, mps,
  cpu`) with field dispatch; and `array.py:50` — the substring `mps`
  inside `json.dumps`, a false positive, not a token.

## Pristine verification

`find numpy -newer reports/batch2/.clone-marker-numpy -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched.

## Not claimed

No run on Chris's field computer/Field OS; payload residence in the
actual field. The pure-Python arithmetic here is the sandbox stand-in
for field execution, named as such in the README.
