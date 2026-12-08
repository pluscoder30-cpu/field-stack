# Summary — arpack field teardown (wave 8)

Source: `https://github.com/opencollab/arpack-ng` (shallow clone
`--depth 1` into `arpack/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`315a4ac48aa8cc775548358776bd3fd87f73fb75`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `arpack/` (working tree excl. `.git`) | 6,036,386 | 492 |
| Field build `arpack-field/` | 46,251 | 4 |

Shrink factor: **130.5×** — stated plainly: most of the clone is
not the sequential library at all (PARPACK is 2,726,212 B and the
examples corpus 1,513,249 B), and the library itself is the same
algorithm copied four ways by precision (s/d/c/z name-mangled
copies, ~1.14 MB of SRC's 1,176,132 B). The field build is the
Arnoldi/Lanczos core and the reverse-communication driver, ported
once onto the field layer.

## Headline finding

ARPACK never sees its operator: the library is a **coroutine
written by hand in Fortran77** — the driver returns to the caller
with an integer status flag (IDO) naming the operation it needs,
the caller performs it, and the iteration's continuation lives
between calls in the caller's own flat WORKD/WORKL arrays,
addressed by an IPNTR offset table. That control inversion is the
portability mechanism that let one Fortran77 core serve every
language and operator representation for three decades, and it
ports cleanly: `FieldDsaupd` is the same caller-driven state
machine (documented IDO trace [-1, 1, 1, 1, 99] on the check
fixture), with the continuation held as a landed state payload
instead of a flat array. Second finding, stated in the build: **it
rides LAPACK/BLAS** — dsaitr's externals are dgemv/daxpy/dcopy/
dscal/dnrm2/ddot/dlamch and the tridiagonal eigenproblem is
LAPACK's dstqrb/dseigt; ARPACK carries almost no linear algebra
below the Arnoldi recurrence.

## Replaced

- Caller-owned flat WORKD (3·N) / WORKL (NCV² + 8·NCV) arrays with
  IPNTR integer offsets as vector identity (P6, P18-form) → the
  iteration state is a landed state payload, re-landed on every
  consumed matvec; basis vectors are payloads resolved by their
  dynamic 256-bit addresses.
- Four precision/type copies of every routine (P2 per-target
  copying with dtype as target; P5 fallback) → one implementation.
- BLAS/LAPACK calls inside the iteration → scalar stdlib
  equivalents in the port (`dot`, `norm`, `matvec`, cyclic-Jacobi
  `symmetric_eig`); the dependency is named, not hidden.
- `dlamch` runtime machine probing (P3) → named tolerance
  constants of the port (1e-12 breakdown, 1e-14 Jacobi).
- COMMON-block build/debug state (`stat.h`, `debug.h`) → no global
  state; the driver holds only its state payload's address; trust
  is live agreement (`verify_address`), P15 disposition.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

PARPACK (184 files, 2,726,212 B, MPI); the implicit QR restart
(dnapps/dsapps — an explicit Ritz-vector restart stands in its
place, named as the explicit variant); the full mode census
(modes 2–5: generalized, shift-invert, buckling, Cayley; banded
and SVD drivers; IDO = 2/3 never occur in the ported mode 1);
nonsymmetric and complex extraction (dneigh/dneupd, the c/z
trees); the examples corpus (129 files, 1,513,249 B, incl.
arpackmm); the ICB C/C++ binding surface; TESTS/ and UTIL/;
both build systems. Full list with reasons in
`arpack-field/README.md`.

## Checks — 38/38 PASS

`reports/waves6-8/checks/check_arpack_field.py` — pure stdlib +
`arpack_field` only (never the pristine clone). Expectations are
hand-computed or closed-form: Lanczos on [[2,1,0],[1,2,1],[0,1,2]]
from e₁ gives basis e₁,e₂,e₃ and H = A exactly, Ritz values
2+√2, 2, 2−√2 (closed form 2 + 2cos(kπ/4)) and the top Ritz vector
(1,√2,1)/2; the m=2 truncation's Ritz values are 3 and 1 with
ARPACK's bound and the true residual both exactly 1/√2; the
nonsymmetric hand case A = [[1,2],[0,3]] from (0,1) gives basis
[(0,1),(1,0)] and H = [[3,0],[2,1]] with A·V − V·H = 0 computed by
the check's own loops; the RCI driver reproduces the documented
IDO trace [-1, 1, 1, 1, 99] with 4 caller matvecs, alpha₁ = 2.8
and beta₁ = √0.56 by hand from v₁ = (2,1,0)/√5, and an
eigenvector start converges in one step with trace [-1, 1, 99].
Also: `symmetric_eig` against [[2,1],[1,2]] → {3, 1}; waveform
round-trip of the build bits [1,1,0] (no zero phase, `phase_at(0)`
raises); dynamic addressing (identical run, new state address);
live agreement; dispatch inside the 356; coherence 1.0 vs the
0.5618 threshold; error paths (zero start, nonsymmetric H refused,
NEV ≥ NCV refused, Ritz before IDO = 99 refused, m = 0 refused);
and the **cross-process persistence gate** (a child process adopts
the factorization from its state-payload address and reproduces
H, the closed-form Ritz values, the build bits, and live
agreement).

Correction on the record: none needed — the first full run passed
38/38.

## Candidate pattern

**Candidate P-new — control inverted through a status code
(reverse communication / coroutine-by-hand):** the library returns
an integer flag naming the operation it needs and keeps its
continuation in caller-owned arrays between re-entries; no
callback is ever registered. Distinct from P1–P27, which concern
where data lives, how it is compiled, or how it is identified —
this one concerns who holds control. Fallback filing stated in the
map: the state-residency half files under **P6**. Numbering is the
coordinator's.

Existing patterns filed: P6 (WORKD/WORKL residency), P18-form
(IPNTR offset identity), P2/P5 (per-precision copies), P3
(dlamch probing), P10 (PARPACK MPI), P24 (ICB twin ABI), P8
(build-time BLAS/ILP64 interrogation).

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7. HEAD was read from `.git/HEAD` and its ref file; no
  git commands were run inside the tree after the clone.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 46,251 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-ARPACK interop (no Fortran ABI, no
symbol-for-symbol dsaupd replacement — the RCI pattern and its
documented IDO codes are ported, in Python, over field payloads);
**no scale or performance claim** — ARPACK's reason to exist is
extracting a few eigenpairs from operators of order 10⁵–10⁷
without forming them, and this port is checked at order 2–3 where
every number is hand-verifiable, and says so.
