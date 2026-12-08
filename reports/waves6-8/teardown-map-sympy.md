# Teardown map — SymPy (pristine clone, read-only inventory)

Clone source: `https://github.com/sympy/sympy` (shallow clone, `--depth 1`)
Clone: `sympy/` — 34,289,774 bytes / 2,097 files (working tree excl. `.git`).
HEAD: `18a7d317165ca1cd42e5175b6db796b0c5598d4b` (read from
`.git/HEAD` → `refs/heads/master` and its ref file; no git commands
run inside the tree). Read-only only — never executed, imported, or
built.

## What the upstream is made of (census)

47 top-level subpackages under `sympy/`. The load-bearing ones for
this conversion, measured:

| Part | Size | Files | What it is |
|---|---|---|---|
| `sympy/core/` | 2,078,229 B | 87 | The expression substrate: `basic.py` (81,909 B), `expr.py` (145,573 B), `numbers.py` (141,617 B), `function.py` (124,402 B), `add.py` (44,591 B), `mul.py` (80,053 B), `power.py` (73,882 B), `evalf.py` (65,252 B), `cache.py` (6,446 B), `sorting.py` (10,862 B) |
| `sympy/polys/` | 4,324,770 B | 201 | The polynomial system (domains, Groebner, factorisation) |
| `sympy/physics/` | 3,869,867 B | 225 | All physics packages |
| `sympy/printing/` | 1,814,952 B | 79 | Every printer (pretty, LaTeX, MathML, code) |
| `sympy/solvers/` | 1,794,734 B | 44 | The solvers' full census |
| `sympy/functions/` | 1,584,498 B | 61 | Elementary + special functions |
| `sympy/matrices/` | 1,494,379 B | 94 | Dense/sparse/expression matrices |
| `sympy/utilities/` | 1,177,557 B | 51 | Lambdify, iterables, testing, misc |
| `sympy/integrals/` | 1,166,428 B | 38 | Risch (`risch.py` 72,746 B), manualintegrate (155,412 B), Meijer G (80,754 B), heurisch, transforms (51,817 B) |
| `sympy/parsing/` | 1,119,215 B | 87 | SymPy/Mathematica/LaTeX parsers |
| `sympy/simplify/` | 683,272 B | 33 | Full simplification (trigsimp 50,135 B, simplify.py 76,467 B) |
| `sympy/plotting/` | 560,915 B | 52 | Plotting (matplotlib/pyglet backends) |
| `sympy/series/` | 388,325 B | 34 | Limits/Gruntz, formal series, Order |
| `sympy/assumptions/` | 469,779 B | 39 | Assumption systems and handler registries |
| remainder (combinatorics, tensor, stats, geometry, ntheory, sets, logic, vector, concrete, codegen, external, and 15 more subpackages) | ~5.9 MB | ~600 | Named in full in the field README's omitted list |

## Where the silicon assumptions live

SymPy is pure Python, so the classic compiled-silicon patterns
(P1-P4, P8-P10) are essentially absent — there are no devices, no
per-ISA copies, no build-time arch matrix. The binding is in the
**identity and residence model** of the expression tree:

| Part | Evidence | Patterns | What binds it |
|---|---|---|---|
| `sympy/core/cache.py` — `cacheit` = `functools.lru_cache` over constructors, plus the global `CACHE` registry list of cached functions | whole file, 6,446 B | candidate P-new (fallback P15) | The canonical constructors' results are believed — and *identified* — because a stored in-memory table holds them |
| `@cacheit` on the canonical constructors — `Add.flatten` and friends (add.py:464, 539, 583, 994), `Mul.flatten` (mul.py:806, 837), and throughout core | grep `cacheit` in add.py/mul.py/power.py | candidate P-new | `x + 1` and `1 + x` are the *same object* because the second construction hits the cache; identity is cache residence in practice |
| `sympy/core/basic.py` — `Basic.__new__` stores `_args` and `_mhash = None` (line ~300); `__hash__` computes `hash((type name,) + _hashable_content())` once and caches it in the object (lines 346-355); `__eq__` compares `_hashable_content()` (lines 521-552); `copy()` docstring: `expr.copy() is expr` False, `expr.copy().args[0] is expr.args[0]` True | basic.py | candidate P-new | The stated identity is structural, but sameness through the tree is tracked by object identity (`is` = memory address) and each object carries a stored hash field |
| `sympy/core/basic.py:60` — `ordering_of_classes` with `'Zero'` first among the singleton numbers; `S.Zero` is a singleton object | basic.py:60-96 | — (contrast, no number) | Zero is a working resting state value in stock; the field layer has no zero state. Noted as a contrast, not filed as a pattern — it is a value in a symbolic system, and the field build carries symbolic 0 as payload content while keeping it out of the layer's states |
| `sympy/core/sorting.py` + `expr.py:187-220` + class keys (numbers.py:485 (1,0), basic.py:2433 Atom (2,0), mul.py:772 (3,0), add.py:445 (3,1), power.py:253 (3,2), function.py:554 (4, index, name)) | as cited | — (portable math, ported) | Canonical ordering is pure structure — the part of the substrate that ports unchanged, and did |
| `sympy/external/` + `numbers.py` ground types — gmpy/flint/pythonmpq selected at import by probing what is installed | external/ 129,933 B | P3 (minor instance) | The one runtime host probe of consequence: exact arithmetic's backing library is chosen by interrogating the host's installed packages |
| Dispatch registries — `sympy/multipledispatch/`, assumptions handler registries, printers' dispatch, `_eval_*` method tables across functions/ | multipledispatch/ 32,197 B + throughout | P5 | Behaviour selected from registries keyed by class/name — the mechanism is portable Python here, not compiled loops, so it is noted, not replaced en bloc; the ported slice uses direct structural dispatch instead |

## Patterns carried (catalogue numbers)

- **Candidate P-new — cache-resident identity.** Argument: in stock
  SymPy, an expression's identity is *stated* to be its structure
  (`_hashable_content`), but the working mechanism that makes two
  constructions one expression is a stored cache table
  (`@cacheit`/`lru_cache` over every canonical constructor) plus
  per-object stored hash state (`_mhash`) plus object identity
  (`is`) used to track sameness through the tree. Clear the cache
  and identity must be rebuilt from scratch; the table is not an
  optimisation on top of identity, it is where identity lives in
  practice. This is distinct from P19/P16 (identity *assigned* as a
  number/path) and from P15's stored trust tables in one respect —
  what the table holds is not trust or lookup data but the objects
  themselves — **fallback filing: P15** (a stored-static table
  believed because it is stored; the cache is exactly that, holding
  expressions). Reported as a candidate; the coordinator numbers.
- **P15 — stored-static trust tables, minor instance.** The `CACHE`
  registry in cache.py is a stored list of cached functions whose
  contents are the system's record of what has been computed.
- **P5 — registries.** multipledispatch, assumption handlers,
  printer dispatch: behaviour selected from class/name-keyed
  registries (portable-Python form; see table).
- **P3 — runtime host probing, minor instance.** Ground-type
  selection (gmpy/flint) at import.

P1, P2, P4, P6-P14, P16-P27 do not appear in any load-bearing form:
no devices, no compiled copies, no memory tiers, no type promotion
(sympification is a *conversion to symbolic form*, not a silicon
type unification — noted to keep P7 honestly unclaimed), no
allocators, no topology binding.

## What the field build does instead

Identity is the structural key (nested tuple of class + child keys,
the `_hashable_content` analogue) and, in the space, the sha256 of
the canonical structural encoding. The intern cache survives only
as a convenience, and the checks prove identity survives its
clearing. Expressions land as phase-space records — canonical
encoding as payload, node-kind trace on the dynamic binary
waveform — and resolve by dynamic 256-bit address, with live
agreement recomputed (`verify_address`) instead of any stored
`_mhash` believed. The ported kernel (construction + the stock
sort_key ordering, differentiation, the termwise integration
slice, Taylor series by differentiation, the expand/simplify
slice, exact `Fraction` rationals) runs over resolved payloads.
Scope boundary, plainly: this is a kernel slice of a 34 MB
computer-algebra system; the omitted majority is named in the
field README.

## Disposition

Ported slice, replaced pieces, and every omitted piece by name:
the tables in `sympy-field/README.md`.
