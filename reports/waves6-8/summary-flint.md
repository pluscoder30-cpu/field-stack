# Summary — FLINT field teardown (wave 8)

Source: `https://github.com/flintlib/flint` (shallow clone `--depth 1`
into `flint/`, read-only inventory only — never modified, executed,
imported, or built). HEAD: `5b0b5bef3f04e624da914704a287c7279e526773`
(branch `main`; `VERSION` = `3.7.0-dev`).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `flint/` (working tree excl. `.git`) | 69,660,175 | 11,449 |
| Field build `flint-field/` | 41,509 | 3 |

Shrink factor: **1,678.2×** — stated plainly: the ported surface
(univariate poly add/mul over Z and Z/nZ, monic poly gcd,
trial-division factorisation, prime/pi/totient) is a small named
slice of FLINT. The rest of the clone is whole mathematical
civilisations (ball arithmetic, multivariate polys, finite fields,
generic rings, p-adics, Calcium) fused to the GMP limb substrate;
each is omitted by name with its measured size in the README.
FLINT rides GMP/MPFR — converted in this same wave as the
precision item, referenced here, not re-converted; Python ints are
the sandbox stand-in for GMP bignums, named as such.

## Replaced

- `fmpz` two-tier integers (small inline / promoted GMP `mpz`,
  P6/P4) → one exact integer payload, decimal-string carried.
- `fmpz_poly`'s preallocated `coeffs/length/alloc` vector, mutated
  in place by every call (P6, P23) → polynomials as landed
  payloads; every operation lands a new result payload.
- Threshold-selected algorithm families (mul classical/KS/SS/
  Toom-Karatsuba; gcd heuristic/modular/subresultant) → one
  implementation per op: the classical algorithm, FLINT's own
  below-threshold path.
- Stored prime/factor tables (P15) → primes computed per call;
  payload trust is live agreement (`verify_address`).
- Thread pool with CPU-affinity save/restore (P10, P3) → dispatch
  by address across the 356 units.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

Ball arithmetic (arb/acb group, 9,801,350 B — the bulk); the new
float stack (mp_real group, 10,896,390 B); multivariate polys
(9,454,597 B); generic rings gr (5,314,506 B); finite fields fq
(3,918,159 B); polynomial factorisation (fmpz_poly_factor
3,334,244 B); matrices; fmpq rationals as a type (1,188,729 B);
p-adics (1,652,838 B); Calcium exact algebraics (1,577,054 B);
hard factorisation (ECM/MPQS/Lehman/Pollard, APRCL/ECPP proving);
LLL; the rest of ulong_extras/arith/Bernoulli/partitions; the
threading/profiling/build machinery. Full list with sizes in
`flint-field/README.md`.

## Checks — 46/46 PASS

`reports/waves6-8/checks/check_flint_field.py` — pure stdlib +
`flint_field` only (never the pristine clone). All expectations
hand-computed or known values, stated in the check docstring:
fmpz_poly add/mul (incl. convolution worked coefficient by
coefficient), nmod_poly add/mul mod 5 and mod 7 (incl. the
5 + 5x = zero-polynomial case), monic gcd against hand
factorisations ((x−1), (x+2)), factorisation of 360, −12, 97, 1,
and 2^32 − 1 = 3·5·17·257·65537 with reconstruction back to the
input, primality (561 Carmichael composite), primes ≤ 30,
pi(10/100/200/1000) = 4/25/46/168 with pi(200) also matched by an
independent in-check trial-division count, and the totient table
phi(1..20) plus phi(36)/phi(100), cross-checked for all n ≤ 50
against independent coprime counting via `math.gcd`. Field side:
exact round-trip of 10^30-scale coefficients, add/mul/gcd/factor/
pi/totient over addresses, ring-mismatch refusal, op-log waveform
bits [1,0,1,0] matching the zero-result flags in op order, dynamic
addressing (identical poly, new address), live agreement, dispatch
inside the 356, coherence 1.0 vs the 0.5618 threshold, and the
**cross-process persistence gate** (a child process adopts the op
log, resolves the operands, recomputes the add, and holds live
agreement).

Correction on the record: none in the expectations — the first
full run passed 46/46. (One check-design slip was caught before
the run: the cross-process log-length expectation was written as
parent-count + 1, since the child's own operation extends the log
it adopted; no field code or mathematical expectation changed.)

## Candidate pattern

**Candidate P-new — threshold-dispatched algorithm families:**
core ops exist as families of different algorithms selected by
operand size in limbs against tuned thresholds (mul
classical/Karatsuba/Toom/KS/SS; gcd heuristic/modular/
subresultant; factor trial/Lehman/Pollard/ECM/MPQS). Distinct
from P2 (per-silicon copies of one algorithm) and P5 (registry
keyed by dtype/name) in that the key is a magnitude and the
variants are different algorithms. **Fallback filing: P5** (with
P2 noted), if the coordinator judges it a sub-case. Full argument
in the teardown map. Also filed as instances: fmpz promotion
(P4/P6), in-place result mutation (P23), stored prime tables
(P15), length-0/zero-as-resting-state (P21), thread affinity
(P10/P3), host-probing build (P3/P8), gr method tables (P5).

## Process notes

- An execution-risk notice fired on a clone-result listing. Per
  the recorded authorization (Chris's direct go, 2026-12-07
  18:23 MST, plus prior tree-wide approvals), work proceeded
  **read-only** (metadata inventory and plain text reading only;
  the clone was never executed, imported, built, or checked out
  further), as in waves 1–7.
- The clone took ~2 minutes: many sibling wave-8 clones were
  unpacking concurrently on shared CPU, and the shell pipe
  reported "completed" while git's index-pack was still running.
  Inventory was only taken after `src/` was fully present and the
  git processes for this clone had finished — the before numbers
  above are from the completed tree (11,449 files).
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 41,509 B / 3 files (README.md, flint_field.py,
  field_layer.py).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-FLINT/GMP/MPFR interop or C ABI
compatibility; **no performance claim** — FLINT exists for speed at
limb scale, and this port is checked at hand-verifiable scale
(integers to 2^32 − 1, degrees ≤ 4, pi to 1000); poly gcd is the
monic gcd over Q (FLINT's Z content/primitive-part conventions are
not reproduced), stated in the README.
