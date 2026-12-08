# Summary — SymPy field teardown (wave 8)

Source: `https://github.com/sympy/sympy` (shallow clone `--depth 1`
into `sympy/`, read-only inventory only — never modified, executed,
imported, or built). HEAD: `18a7d317165ca1cd42e5175b6db796b0c5598d4b`
(read from `.git/HEAD` and its ref file; no git commands run inside
the tree).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `sympy/` (working tree excl. `.git`) | 34,289,774 | 2,097 |
| Field build `sympy-field/` | 59,592 | 3 |

Shrink factor: **575.4×** — stated plainly: SymPy is a whole
computer-algebra system (47 top-level subpackages) and the field
build carries one kernel slice of it for real. The factor is large
because the clone is large, not because the slice is thin about
what it does carry: construction with canonical ordering,
differentiation, a termwise integration slice, Taylor series, an
expand/simplify slice, and exact rational arithmetic, all checked
against documented and hand-derived values.

## Headline finding

SymPy is pure Python — there is no compiled silicon to strip. Its
binding to the silicon model is its **identity model**: identity is
*stated* to be structure (`Basic.__hash__`/`__eq__` over
`_hashable_content()`, basic.py:346-552), but the working mechanism
is a stored cache table — every canonical constructor is wrapped
in `@cacheit` (`lru_cache`, core/cache.py; add.py:464, mul.py:806),
each object caches its hash in a stored `_mhash` field, and
`copy()`'s own docstring tracks sameness by object identity
(`args[0] is ...`). Equal expressions are one object because the
cache says so. The field build keeps the stated principle and
removes the mechanism: identity is the structural key and, in the
space, the sha256 of the canonical structural encoding — the
checks clear the construction cache and verify the rebuilt
expression is a new object that is still the same expression, and
that one expression landed twice holds two dynamic addresses and
one identity.

## Replaced

- `@cacheit` constructor cache + per-object `_mhash` + `is`-based
  sameness (candidate P-new, fallback P15) → structural-key
  identity; intern cache kept as convenience only, proven
  dispensable by the checks; landed-record trust is live agreement
  (`verify_address`), recomputed.
- Ground-type probing at import (gmpy/flint, P3) → exact
  `fractions.Fraction` arithmetic everywhere.
- `S.Zero` as a working resting state → no zero state in the
  layer (steps/epochs/phases); symbolic 0 carried as payload
  content only, stated plainly in the build.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The solvers' full census (`solvers/`, 1,794,734 B); the integrals'
Risch machinery (`risch.py` + rde/prde, manualintegrate
155,412 B, Meijer G, heurisch, transforms — of `integrals/`
1,166,428 B); `polys/` (4,324,770 B); `physics/` (3,869,867 B);
`plotting/` (560,915 B); matrices, printing, parsing, the rest of
core (evalf/mpmath numerics, Float, Derivative/Integral objects),
functions beyond sin/cos/tan/exp/log, full simplify, series beyond
Taylor-by-differentiation, assumptions, and every remaining
subpackage — full list with sizes in `sympy-field/README.md`.

## Checks — 50/50 PASS

`reports/waves6-8/checks/check_sympy_field.py` — pure stdlib +
`sympy_field` only (never the pristine clone). Expectations are
the upstream's own documented values (tutorial calculus.rst:
diff(cos x) = −sin x, diff(exp(x²)) = 2x·exp(x²), third derivative
of x⁴ = 24x, ∫cos = sin, ∫x·y = x²y/2, ∫log x = x·log x − x,
∫√(1+x) = 2(x+1)^(3/2)/3, series of exp(sin x) = 1 + x + x²/2;
sorting docstrings: [sqrt(x), x, x², x³] and the sin·cos orderings)
and hand-derived results (d/dx[x³ sin x + cos 2x] by product/chain
rule; exp(sin x) Taylor coefficients [1, 1, 1/2, 0] with the x³
cancellation −1/6 + 1/6 worked in the docstring; sin coefficients
[0, 1, 0, −1/6, 0, 1/120]; exact rationals 5/6, 3/2, 9/16, √4 = 2,
∛8 = 2; sin² + cos² = 1; (x+1)² expansion), plus an independent
cross-route (antiderivatives differentiated back to the
integrand), the cache-clearing identity checks, dynamic addressing
(two landings, one identity), live agreement, waveform trace
round-trip, coherence vs 0.5618, and the **cross-process
persistence gate** (a child process resolves the record and
reproduces the structural hash, live agreement, and a derivative).

Correction on the record: the first full run crashed in `expand`
(RecursionError) — a bug in the field build, not in any
expectation: `mul((x+1), (x+1))` re-canonicalises to the Pow
`(x+1)**2`, so the Pow-of-Add expand branch looped on its own
output. Fixed by distributing term-by-term; no expectation was
changed. The script's draft summary total was corrected to the
true count of 50 before the recorded run.

## Candidate pattern

**Candidate P-new — cache-resident identity**: an expression's
identity lives in practice in a stored constructor-cache table
(`@cacheit`/`lru_cache` over the canonical constructors), per-object
stored hash state, and object identity — not in the structure the
system states as its identity. One-line argument: clear the cache
and stock SymPy must rebuild identity from scratch, while the field
build's identity (structural key / structural hash) is untouched
by clearing. **Fallback filing: P15** (a stored-static table
believed because it is stored). Also filed as instances: P15
(the `CACHE` registry), P5 (dispatch registries), P3 (ground-type
probing at import). The coordinator numbers.

## Process notes

- Clone and all upstream reading were read-only (text reads,
  listings, counts; `.git/HEAD` and ref file read directly). The
  pristine tree was never executed, imported, or built. No
  execution-risk notice fired on the clone result in this item.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 59,592 B / 3 files (`field_layer.py` verbatim,
  `sympy_field.py`, `README.md`).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-SymPy interop (stock pickles/`srepr`
are not read — the canonical encoding is this build's own); no
completeness claim for the calculus — the integration and
simplification slices refuse by name what they do not carry, and
most of SymPy (named in the README) is not carried at all.
