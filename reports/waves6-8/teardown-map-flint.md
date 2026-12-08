# Teardown map — FLINT (pristine clone, read-only inventory)

Clone source: `https://github.com/flintlib/flint` (shallow clone, `--depth 1`)
Clone: `flint/` — 69,660,175 bytes / 11,449 files (working tree excl. `.git`).
HEAD: `5b0b5bef3f04e624da914704a287c7279e526773` (branch `main`; `VERSION` reads `3.7.0-dev`). Read-only only —
never executed, imported, or built. (An execution-risk notice fired
on a clone-result listing; work proceeded read-only on Chris's
recorded authorization, as in waves 1–7. The clone also took
~2 minutes wall-clock because many sibling wave-8 clones were
unpacking concurrently; the first "completed" notice was the
shell pipe's exit, and the tree was only inventoried once git's
own index-pack had finished and `src/` was fully present.)

## What FLINT is made of (census, `src/` = 59,014,069 B of the clone)

| Family | Size (src/) | What it is |
|---|---|---|
| Ball arithmetic group (arb, acb, arf, mag, acf + arb/acb poly/mat/hypgeom/calc/dirichlet/theta/elliptic/modular/mzeta/dft/fpwrap) | 9,801,350 B / 2,210 files | Rigorous enclosures over MPFR — the bulk, named as such |
| New float stack group (mp_real 4,876,661 B alone; dfloat, nfloat, decimal, mpn_mod, fft, fft_small) | 10,896,390 B / 707 files | FLINT's own limb-float replacement stack |
| Multivariate `*mpoly*` families | 9,454,597 B / 1,404 files | Multivariate polys over every coefficient ring |
| fmpz family group (fmpz, fmpz_poly 1,486,837 B, fmpz_poly_factor 3,334,244 B, fmpz_mat, fmpz_vec, fmpz_factor, fmpz_mod*) | 7,905,873 B / 1,447 files | Arbitrary-precision integers and everything built on them |
| Generic rings `gr*` | 5,314,506 B / 820 files | Runtime ring abstraction; behaviour dispatched through ring method tables |
| Finite fields `fq*` | 3,918,159 B / 1,376 files | fq / fq_nmod / fq_zech / fq_default + poly/mat/factor |
| nmod family group (nmod, nmod_poly 1,732,838 B, nmod_mat, nmod_vec, nmod_poly_factor) | 3,256,890 B / 506 files | Single-limb modular arithmetic |
| p-adic group (padic, qadic, radix…) | 1,652,838 B / 325 files | p-adic and q-adic numbers |
| Calcium group (ca, qqbar, nf, nf_elem) | 1,577,054 B / 586 files | Exact algebraic numbers |
| fmpq family group | 1,188,729 B / 434 files | Rationals and rational polys/mats |
| ulong_extras group | 1,383,952 B / 202 files | Machine-word number theory: factor drivers (trial/Lehman/Pollard-Brent/SQUFOF/ECM/p−1), prime tables, euler_phi, prime_pi |
| Hard proving/factoring (qsieve, aprcl, ecpp, dlog; fmpz_factor's ECM inside the fmpz group) | 941,021 B / 177 files (excl. fmpz_factor) | MPQS, APRCL, ECPP, discrete logs |
| arith + bernoulli + partitions | 285,735 B / 81 files | Special sequences |
| Everything else (fmpzi, qfb, bool_mat, thread_pool, profiler, headers, …) | remainder | Gaussian integers, binary quadratic forms, threading, … |

## Silicon/host-bound parts, inventoried

| Part | Evidence | Patterns |
|---|---|---|
| `fmpz` integers: a small value lives inline in one machine word; past one limb the value *promotes* to a heap-allocated GMP `mpz` (`src/fmpz.h`: `_fmpz_promote`, `_fmpz_new_mpz`, readonly-mpz interop) | fmpz.h lines 30–45 | P6 (residency: the value's form depends on which tier of memory it fits), P4 (two tiers, a promotion engine between them) |
| `fmpz_poly_struct { fmpz *coeffs; slong length; slong alloc; }` (`src/fmpz_types.h` lines 57–69): a preallocated coefficient vector; `fmpz_poly_init2`/`realloc` size it; operations write results into the caller's struct in place | fmpz_poly.h lines 65–67 | P6, P23 (in-place mutation as the API's normal mode) |
| Multiplication exists as an algorithm family per operand-size band: `src/fmpz_poly/mul.c` + `mul_classical.c`, `mul_KS.c` (Kronecker–Schönhage), `mul_SS.c` (Schönhage–Strassen), `mul_toom_karatsuba.c`, plus mulhigh/mullow/mulmid variants of each; `src/nmod_poly/` repeats the pattern (`mul_KS.c`, `mul_KS2.c`, `mul_KS4.c`, …). GCD likewise: `gcd.c`, `gcd_heuristic.c`, `gcd_modular.c`, `gcd_subresultant.c` | directory listings, this inventory | **candidate P-new** (below), fallback P5/P2 |
| Stored prime/factor tables: `ulong_extras/primes_arr_readonly.c`, `is_prime_tables.h`, `factor_tables.h` — precomputed arrays shipped as source, believed because they are compiled in | ulong_extras listing | P15 |
| `thread_pool/` (with `set_affinity.c` / `restore_affinity.c`) + `thread_support/`: parallelism bound to host CPU affinity and thread counts | thread_pool listing | P10, P3 |
| Zero as a working state: `fmpz` value 0 is the distinguished small value; a polynomial *is* zero iff `length == 0`; coefficient vectors are zeroed to mean empty | fmpz_types.h struct + FLINT conventions | P21 (instance: zero/length-0 as the resting state of every type) |
| Build system probes the host (autoconf `configure.ac`, CMake) for GMP/MPFR, word size, and CPU features, and generates `flint.h`/`flint-config.h` per machine | top-level listing | P3, P8 |
| `gr` generic rings: operations dispatched through per-ring method tables (a registry keyed by ring object) | gr group, 5,314,506 B | P5 |

P1 does not appear in the ported slice (no device naming — FLINT is
CPU-only); P7 does not appear (FLINT never promotes types to a
unified type — if anything it proliferates them, which is P5's
registry grown to a whole type zoo, recorded in the census).

## Candidate P-new — threshold-dispatched algorithm families

**Claim:** FLINT's core operations do not exist once. Each exists
as a family of *mathematically equivalent but structurally
different algorithms* (classical / Karatsuba / Toom / KS / SS
multiplication; heuristic / modular / subresultant gcd; trial /
Lehman / Pollard / ECM / MPQS factorisation), and a dispatch layer
selects among them by **operand size in limbs** against tuned
threshold constants. This is not P2 (the copies there are per
silicon target — same algorithm, recompiled per ISA) and not
exactly P5 (the registry there is keyed by dtype/backend name):
here the key is a *magnitude*, the variants are different
algorithms, and the thresholds are empirical constants tuned per
machine at the project's build/benchmark stage, so the same input
takes a different code path on a different build.

**Fallback filing:** if the coordinator judges this a sub-case,
file under **P5** (behaviour selected from a registry — here the
registry is indexed by size band) with P2 noted (the same op,
many implementations, one selected at runtime).

**Field disposition (either filing):** one implementation per
operation — the classical one, which is FLINT's own below-threshold
path — over resolved payloads. The family and its thresholds go
together.

## What the field build does instead

`flint-field/flint_field.py` (one module, pure stdlib) ports the
checkable core: `fmpz_poly` add/mul over Z, `nmod_poly` add/mul,
monic poly gcd over Q in exact rationals, `fmpz_factor`-surface
trial-division factorisation, and the `ulong_extras` prime/pi/
totient surface. Python ints stand in for GMP limbs (named as a
stand-in; GMP/MPFR are this wave's precision item, referenced, not
re-converted). Operands and results are landed payloads resolved
by 256-bit dynamic address; results are new landings, never
in-place writes (against P23); the op log rides the dynamic binary
waveform. The zero polynomial is returned at the API edge as the
empty coefficient list (FLINT's length-0 form) but is never landed
as a state — see the README's honest note.

## Scope boundary, plainly

Ported: univariate polynomial add/mul over Z and Z/nZ, monic poly
gcd, small-scale exact integer factorisation, prime enumeration /
pi(x) / totient. Everything else in the 69.7 MB clone — ball
arithmetic first of all — is omitted **by name with sizes** in
`flint-field/README.md`. No performance claim: FLINT is a speed
library and this port is the mathematics at hand-checkable scale.
