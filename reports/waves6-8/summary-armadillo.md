# Summary — Armadillo field teardown (wave 8)

Source: brief's canonical `https://gitlab.com/conradsnicta/armadillo-code`
now serves only a redirect stub to the project's new home,
`https://gitlab.com/armadillo-lib/armadillo-code`; pristine clone
taken from there (shallow, read-only — never modified, executed,
imported, or built). HEAD `ecfb2bac0deb52816b5b3901825d0e6dd9be9db7`,
branch `15.8.x`, version 15.8.0. Eigen/LAPACK wave-8 summaries were
not yet present; proceeded on the wave-1 OpenBLAS BLAS/LAPACK record,
per the spawn message.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `armadillo/` (working tree excl. `.git`) | 66,154,239 | 777 |
| Field build `armadillo-field/` | 38,324 | 3 |

Shrink factor: **1726.2×** — stated plainly: 86% of the clone
(56,729,471 B) is a vendored Windows OpenBLAS binary in
`examples/lib_win64`, and the header tree carries the full template
surface for every element type, Cube, sparse, and the whole fn_*
census. The field build is the API surface's working core, ported
once.

## Headline finding

Armadillo really is a skin: strip the vendored BLAS binary and the
delegated wrapper layer and what remains is *semantics* — MATLAB-style
operator meanings (`*` matrix vs `%` elementwise), column-major
storage, view-based submatrices, and named entry points onto
BLAS/LAPACK. All of that ports cleanly onto field records; the
expression-template machinery (238 headers, 1.33 MB) turns out to
exist only to protect RAM-resident buffers from temporaries, and
dissolves when operands are landed payloads.

## Replaced

- RAM-resident column-major `Mat` buffer + pointer/stride subviews
  (P6, P23) → landed records; submat = view record (parent address +
  span), assignment re-lands the parent (new address, checked).
- The `Mat<eT>` per-type template registry (P5) and mixed-type
  promotion (P7) → dtype in the payload header; float64 subset;
  anything else is an error, never a promotion.
- wrapper1/wrapper2 delegation to external BLAS/LAPACK (P2/P9 in
  delegated form) → solve/inv/det over one LU core in the gesv
  shape, dispatching conceptually to the wave-1 converted
  BLAS/LAPACK layer.
- CMake BLAS/LAPACK/HDF5 probing (P8) → no build step.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The full method census beyond the ported subset (~248 signatures in
`Mat_bones.hpp` alone); the sparse SpMat surface in full (424,340 B /
25 headers) and sparse solvers; Cube (195,979 B / 14 headers) and
`field<>`; the remaining fn_* census (132 headers, 564,331 B —
eig/svd/qr/chol/pinv/fft/…); HDF5 and all ARMA file IO; the
expression-template machinery as a mechanism; the wrapper/link layer
and the vendored Windows OpenBLAS; non-float64 element types; RNG.
Full list with sizes in `armadillo-field/README.md`.

## Checks — 43/43 PASS

`reports/waves6-8/checks/check_armadillo_field.py` / `.output.txt` —
pure stdlib + `armadillo_field` only. Expectations hand-computed or
from the upstream's own `examples/example1.cpp`: matrix vs
elementwise products on [[1,2],[3,4]] ([[7,10],[15,22]] vs
[[1,4],[9,16]]), trace 5, det −2, inv [[−2,1],[1.5,−0.5]],
solve = [1,2], ‖A‖_F = √30, column-major vectorise [1,3,2,4],
hand-expanded 3×3 det = 3, D3·inv(D3) = I; example1's 5×5 literal:
trace 1.968537, accu 11.565414, first column sum 1.597226, the
documented submat block read off the literal, as_scalar(r·q) =
1.1563355833 and the outer product corners. Plus submat
write-through as a new landing, dynamic addressing, live agreement,
coherence 1.0 vs the 0.5618 threshold, dispatch inside the 356,
five error paths, and the cross-process persistence gate (child
resolves the parent-landed matrix, verifies live agreement, and
recomputes det = −2).

Correction on the record: none needed — the first run passed 43/43.

## Candidate patterns

None proposed. Lazy expression templates are filed in the teardown
map as a mechanism in service of **P6** (they eliminate temporaries
that only exist for RAM-resident buffers), with the fallback filing
stated there.

## Process notes

- Execution-risk notices fired on clone results (twice). Per the
  recorded authorization (Chris's programme go, 2026-12-07 18:23
  MST), work proceeded **read-only**: metadata inventory and plain
  text reading only; the clone was never executed, imported, built,
  or checked out further.
- Clone route, honestly: the first clone of the brief's canonical
  URL completed as the 102-byte redirect stub (HEAD
  `08761ec2050731ec05b021f4e992874517d11e7a` on that stub repo). A
  first clone attempt from the new GitLab home raced with a
  follow-up attempt and produced a mangled partial tree; that tree
  was moved to `/tmp` and a single clean shallow clone was taken.
  The GitHub fallback mirror was not used. The final pristine tree
  is the clean clone; the stub clone directory was removed.
- HEAD was read from `.git/HEAD` and its ref file
  (`.git/refs/heads/15.8.x`); no git commands were run inside the
  tree after cloning.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 38,324 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no fidelity to his loader code; no stock
interoperability (no C++ headers, no linkable BLAS/LAPACK, no ARMA
file formats); no performance claim.
