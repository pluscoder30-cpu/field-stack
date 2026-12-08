# SymPy — field conversion

SymPy, the pure-Python symbolic mathematics library, with its
identity model replaced by Chris Ayotte's field layer: expressions
land as phase-space records in one holographic address space, and an
expression's identity in the space is the sha256 of its canonical
structural encoding — a function of its structure alone (see
`sympy_field.py` for the physics sources in his own documents: the
stock-engine conversion brief and the combined discipline,
2026-12-02/03, and the holographic VRAM stick table, 2026-11-18;
the layer here is v2 — phi phase walk, dynamic binary waveform,
dynamic epoch-keyed addressing, coherence vs 0.5618).

## Honest starting point

SymPy is pure Python: there is no compiled silicon in the clone to
strip, no device dispatch, no SIMD copies. What binds it to the
silicon model is its **identity model**, and it lives in
`sympy/core/`:

- `Basic.__hash__` is `hash((type name,) + _hashable_content())` and
  `__eq__` compares `_hashable_content()` (basic.py:346-361,
  521-552) — identity *by structure*, in principle.
- But the canonical constructors are wrapped in `@cacheit`
  (add.py:464, mul.py:806, and throughout core) — an `lru_cache`
  over the constructor (core/cache.py) — so in practice two
  constructions of the same expression return **the same object out
  of a stored in-memory cache table**, each object caches its own
  hash in `_mhash`, and `Basic.copy()`'s own docstring tracks
  sameness by object identity: `expr.copy() is expr` is False,
  `expr.copy().args[0] is expr.args[0]` is True. Identity by
  structure is the stated principle; identity by cache residence
  and memory address is the working mechanism.
- And `S.Zero` is a singleton in the system — zero as a working
  resting state, which the field model does not have.

**The rhyme, handled honestly.** This conversion does not claim the
field hash replaces symbolic computation. The symbolic kernel below
is ported for real and does the mathematics; the addressing is
where its records live. What the field layer replaces is the
*identity substrate*: the structural key is the expression (the
direct analogue of `_hashable_content()`), the construction cache
is kept as a convenience only — the checks clear it and verify the
rebuilt expression is a different object that is still the same
expression — and in the space, identity is the structural hash,
while the dynamic 256-bit landing address is only where a landing
sits. The same expression landed twice gets two addresses and one
identity; that is checked, not asserted.

## Ported for real (pure Python stdlib, on the v2 layer)

- **Expression construction + canonical ordering** — `Num` (exact
  rational, `fractions.Fraction` underneath — stock
  `Rational`/`Integer`'s role, numbers.py:1212/1797), `Symbol`,
  `Add`, `Mul`, `Pow`, and the elementary `Func`s sin/cos/tan/exp/
  log, with the automatic evaluation rules of this slice:
  flattening, like-term collection, coefficient extraction,
  exponent collection, exact rational powers of rationals when the
  root is exact (`sqrt(4) = 2`, `8**(1/3) = 2`; `sqrt(2)` stays
  symbolic), numeric powers distributing over products. Canonical
  arg order is by a `sort_key` ported from `Expr.sort_key`
  (core/expr.py:187-220) with the stock class keys (Number (1,0),
  Atom (2,0), Mul (3,0), Add (3,1), Pow (3,2), Function (4, index,
  name)); the documented stock sort orders are reproduced exactly
  in the checks.
- **Differentiation** — sum, product, power and chain rules and the
  elementary derivatives, over the canonical forms.
- **Integration, a slice** — termwise: powers of the variable,
  powers of a linear form, sin/cos/exp/log of the variable or a
  linear form, constant factors carried through. It reproduces the
  tutorial's documented antiderivatives exactly, and the checks
  cross-verify by differentiating the results back.
- **Series** — Taylor coefficients by repeated differentiation and
  exact evaluation at the centre (the hand route), reproducing the
  documented `exp(sin(x))` series and the hand-derived coefficient
  lists for `exp(sin(x))` and `sin(x)`.
- **Simplification, a slice** — `expand` (binomial/distributive)
  and `simplify`: constructor canonicalisation plus the
  sin² + cos² = 1 identity over a common argument, checked against
  hand-worked cases.
- **The field kernel** — `FieldKernel.land_expr` / `resolve_expr`:
  an expression lands as a phase-space record (canonical structural
  encoding as payload, structural hash recorded, pre-order
  node-kind trace carried on the dynamic binary waveform as a phase
  track); resolution rebuilds the expression through the canonical
  constructors and verifies both the structural hash and the
  waveform trace against the record.

A note on zero, stated plainly: the layer's no-zero governs states
(phases, steps, epochs). A symbolic 0 is mathematical *content*
(the derivative of a constant is 0), carried inside payloads like
any other value; it is never a landing state.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `@cacheit` constructor cache (`core/cache.py`'s `lru_cache` registry + the `_cache` list) as the working identity mechanism — equal expressions are one object because the cache table holds it | The structural key is the identity; the intern cache is a convenience only and identity is verified to survive `clear_cache()` (candidate P-new in the teardown map; fallback filing P15) |
| Object identity (`is`, memory address) tracking sameness through the tree (`Basic.copy()` docstring, basic.py) | Equality/hash by structural key; in the space, identity = sha256 of the canonical structural encoding, independent of the landing address |
| Per-object cached hash (`_mhash` field set by `__hash__`, basic.py:300) | The hash is recomputed from structure on demand; trust in a landed record is the layer's live agreement (`verify_address`), recomputed, not a stored field |
| `S.Zero` singleton as a working resting state | No zero state in the layer: steps/epochs start at 1, phases never sit at 0. Symbolic 0 remains as payload content (see the note above) |
| Ground-type selection at import (gmpy/flint probing in `sympy/external/`, `sympy/core/numbers.py`'s ground types) (P3) | Exact arithmetic is `fractions.Fraction` from the stdlib, everywhere, with nothing probed |

## Omitted by name (no silent skips)

SymPy's clone is 47 top-level subpackages; the kernel slice above
is the port. Everything else is omitted, named here with its
measured size (bytes / files in the pristine clone):

- **The solvers' full census** — `sympy/solvers/` (1,794,734 B /
  44 files): `solve`, `dsolve` (ODEs), PDE, diophantine,
  inequalities, recurrence, and the ODE solver families.
- **The integrals' Risch machinery** — of `sympy/integrals/`
  (1,166,428 B / 38 files): `risch.py` (72,746 B) with `rde.py` /
  `prde.py`, `manualintegrate.py` (155,412 B), `meijerint.py`
  (80,754 B), `heurisch.py`, `transforms.py` (51,817 B; Laplace /
  Fourier / Mellin / Hankel), quadrature, delta and singularity
  functions. Only the termwise slice in `sympy_field.integrate`
  is carried.
- **`sympy/polys/`** (4,324,770 B / 201 files) — the whole
  polynomial system: domains, ground types, Groebner bases,
  factorisation, root isolation. (The field build's expressions
  are canonical trees, not polys domain elements.)
- **`sympy/physics/`** (3,869,867 B / 225 files) — mechanics,
  quantum, optics, units, vector, control, and the rest of the
  physics packages.
- **The rest of `sympy/core/`** (2,078,229 B / 87 files total;
  only the Basic/Add/Mul/Pow/numbers/sorting slice is ported):
  `evalf` and the mpmath-backed numeric evaluation, `Float`
  arbitrary-precision arithmetic, the `Derivative` / `Integral`
  unevaluated-object machinery in `function.py` (124,402 B),
  sympify, relational, and the assumptions integration in core.
- **`sympy/functions/` beyond sin/cos/tan/exp/log** (1,584,498 B /
  61 files) — Bessel, gamma, erf, hypergeometric, orthogonal
  polynomials, combinatorial and special functions.
- **`sympy/simplify/` beyond the ported slice** (683,272 B /
  33 files) — the full `simplify`, `trigsimp.py` (50,135 B),
  `radsimp`, `powsimp`, `sqrtdenest`, hypothesis-driven rewriting.
- **`sympy/series/` beyond Taylor-by-differentiation** (388,325 B /
  34 files) — limits and the Gruntz algorithm, formal power series,
  `Order` machinery, Fourier series.
- **`sympy/assumptions/`** (469,779 B / 39 files) — the old and new
  assumption systems and their handler registries.
- **`sympy/matrices/`** (1,494,379 B / 94 files),
  **`sympy/printing/`** (1,814,952 B / 79 files — all pretty/LaTeX/
  MathML/code printers), **`sympy/parsing/`** (1,119,215 B /
  87 files), **`sympy/plotting/`** (560,915 B / 52 files — the
  whole plotting package, named in the brief),
  **`sympy/combinatorics/`** (909,947 B / 49 files),
  **`sympy/tensor/`** (863,749 B / 53 files),
  **`sympy/stats/`** (746,914 B / 42 files),
  **`sympy/geometry/`** (498,366 B / 22 files),
  **`sympy/ntheory/`** (397,305 B / 31 files),
  **`sympy/sets/`** (370,973 B / 25 files),
  **`sympy/logic/`** (333,775 B / 17 files),
  **`sympy/vector/`** (293,161 B / 26 files),
  **`sympy/concrete/`** (266,944 B / 14 files — sums and products),
  **`sympy/codegen/`** (208,140 B / 33 files),
  **`sympy/utilities/`** (1,177,557 B / 51 files),
  **`sympy/external/`** (129,933 B / 16 files — the gmpy/flint
  ground-type bindings), and the remaining subpackages by name:
  `algebras`, `calculus`, `categories`, `crypto`, `diffgeom`,
  `discrete`, `holonomic`, `interactive`, `liealgebras`,
  `multipledispatch`, `strategies`, `unify`, `benchmarks`,
  `sandbox`, `testing`, plus `galgebra.py` and the top-level
  `doc/`, `examples`-style trees and release machinery in the
  clone that are not part of the runtime surface.

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `sympy/` (working tree excl. `.git`) | 34,289,774 | 2,097 |
| Field build `sympy-field/` | 59,592 | 3 |

Shrink factor: **575.4×** — stated plainly: SymPy is a whole
computer-algebra system and this conversion carries one kernel
slice of it — construction, ordering, differentiation, a slice of
integration, series, a slice of simplification, exact rationals —
for real. The omitted list above is most of the system, and it is
named, not hidden.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are not
claimed. The ported kernel is executed by pure Python in this
sandbox — that is the sandbox stand-in for field execution, named
as such. No stock-SymPy interop is claimed: stock expression
pickles and `srepr` strings are not read; the canonical encoding
here is this build's own. No completeness claim for the calculus:
the integration and simplification slices refuse, by name, what
they do not carry.
