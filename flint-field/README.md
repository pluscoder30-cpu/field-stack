# FLINT — field conversion

FLINT (Fast Library for Number Theory), with its limb-and-threshold
apparatus removed and replaced by Chris Ayotte's field layer: one
holographic address space, polynomials and integers as landed
payloads resolved by their dynamic 256-bit field addresses (see
`field_layer.py`: v2 — phi phase walk, dynamic binary waveform,
dynamic epoch-keyed addressing, coherence vs 0.5618).

## Honest starting point

The stock clone is **69,660,175 bytes / 11,449 files** (version
`3.7.0-dev`). What makes it that size is not one algorithm but a
whole civilisation of them, all fused to one substrate: integers as
arrays of machine limbs borrowed from GMP (`fmpz` holds a small
value inline or promotes to an `mpz` pointer), polynomials as
coefficient vectors with an explicit `alloc`/`length` header that
operations realloc and mutate in place, every core operation
existing as a family of algorithm variants (classical / Karatsuba /
Toom / Kronecker–Schönhage / Schönhage–Strassen multiplication;
heuristic / modular / subresultant gcd) selected by limb-size
thresholds, hard factorisation machinery (ECM, MPQS, Lehman,
Pollard), and — the single biggest bloc — rigorous ball arithmetic
(arb/acb and friends, ~9.8 MB of `src/`) carrying MPFR precision
state through every operation.

**FLINT rides GMP/MPFR.** Those are converted in this same wave as
the precision item; this build references that conversion and does
not re-convert them. In this sandbox, Python's arbitrary-precision
ints are the named stand-in for GMP's bignums, and exact rational
arithmetic (`fractions.Fraction`) is the stand-in inside the gcd.

What is portable — and is ported here, for real, in pure Python
stdlib over landed payloads — is the checked core surface:

- **Polynomials over Z** (`fmpz_poly`): add and mul (classical
  convolution, hand-checked, including 10^30-scale coefficients
  carried exactly as decimal strings in the payload).
- **Polynomials over Z/nZ** (`nmod_poly`): add and mul with
  per-coefficient reduction, hand-checked mod 5 and mod 7.
- **GCD** (`fmpz_poly_gcd` surface): monic gcd over Q by the
  Euclidean algorithm in exact rational arithmetic, hand-checked
  against factored forms.
- **Integer factorisation** (`fmpz_factor` surface): exact trial
  division, checked against 360, −12, 97, and the known Fermat
  factorisation of 2^32 − 1.
- **Number-theoretic functions** (`ulong_extras` surface):
  primality, prime enumeration and pi(x) (pi(1000) = 168), and
  Euler's totient table (phi(1..20) as tabulated), cross-checked in
  the checks against independent coprime counting and independent
  trial-division prime counting.

Every operand and result is a landed payload; operations resolve
operands by address and land NEW result payloads (nothing is
mutated in place). The operation log — results in order, plus a
waveform track carrying one bit per operation (high iff the result
was the zero polynomial / empty factorisation) — is itself a landed
payload, re-landed per operation, and adoptable cross-process.

**The zero polynomial, honestly:** mathematics has one, and the
port returns it as the empty coefficient list at the API edge —
FLINT's own length-0 representation. It is never landed *as* a
payload: a zero result is recorded inside a result/op-log payload
that names its operation and operands, and the field layer keeps
no zero phase, epoch, or null record.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `fmpz` two-tier integers: small value inline in a machine word, promotion to a heap `mpz` (GMP) pointer past one limb (`fmpz.h`: `_fmpz_promote`, `COEFF_IS_MPZ` machinery) (P6/P4) | One integer payload, decimal-string carried, exact at any size; no tiers, no promotion |
| `fmpz_poly_struct { fmpz *coeffs; slong length; slong alloc; }` — a preallocated coefficient vector, realloc'd and mutated in place by every operation (P6, P23) | A polynomial is one landed payload; an operation lands a new payload; history is the address chain |
| Algorithm-variant families selected by limb thresholds: `fmpz_poly/mul{,_classical,_KS,_SS,_toom_karatsuba}.c`, `nmod_poly/mul{,_KS,_KS2,_KS4}.c`, gcd heuristic/modular/subresultant (candidate P-new, fallback P5/P2) | One implementation per operation — the classical algorithm, which is also FLINT's own below-threshold path |
| Stored prime tables (`ulong_extras/primes_arr_readonly.c`, `factor_tables.h`, is_prime tables) believed because stored (P15) | Primes are computed (sieve / trial division) from the mathematics each call; trust in payloads is live agreement (`verify_address`) |
| `thread_pool/` + `thread_support/` — work distributed over a host thread pool with CPU affinity save/restore (`restore_affinity.c`, `set_affinity.c`) (P10, P3) | Dispatch by address across the 356 field units |
| In-place result mutation throughout the C API (`res` written into the caller's preallocated struct) (P23) | Results are new landings; operands are never written |

## Omitted by name (no silent skips)

Sizes are the pristine clone's `src/` subtrees, measured read-only.

- **Ball arithmetic — the bulk.** arb (1,138,183 B) + acb
  (520,980 B) + arf (737,170 B) + mag + acf + the arb/acb
  polynomial, matrix, hypgeom, calc, Dirichlet, theta, elliptic,
  modular and zeta families: **9,801,350 B / 2,210 files** in the
  measured group. Rigorous floating-point enclosures are MPFR's
  territory (the precision item, this wave), not this port's.
- **The new float stack** — `mp_real` (4,876,661 B), `dfloat`
  (1,093,276 B), `nfloat` (692,591 B), `decimal` (809,122 B),
  `mpn_mod`, and the FFT engines `fft` (237,526 B) + `fft_small`
  (777,889 B) that the large multiplication variants stand on.
- **Multivariate polynomials** — all `*mpoly*` families:
  9,454,597 B / 1,404 files (`fmpz_mpoly`, `nmod_mpoly`,
  `fq_nmod_mpoly`, factor variants, …). The port is univariate.
- **Generic rings** — `gr*` (5,314,506 B / 820 files): FLINT's
  runtime ring-abstraction layer and every ring registered in it.
- **Finite fields** — `fq*` (3,918,159 B / 1,376 files): fq, fq_nmod,
  fq_zech, fq_default and their polynomial/matrix/factor families.
- **Polynomial factorisation** — `fmpz_poly_factor` (3,334,244 B),
  `nmod_poly_factor` (98,782 B), `fmpz_mod_poly_factor` and the
  mpoly factor families. Integer factorisation and poly gcd are
  ported; polynomial factorisation is not.
- **Hard integer factorisation** — inside `fmpz_factor`
  (156,289 B): ECM (`ecm*.c`), one-line, partial; plus `qsieve`
  (190,896 B, MPQS), `ulong_extras`' Lehman / Pollard-Brent /
  SQUFOF / p−1 / ECM drivers, `aprcl` (287,319 B) and `ecpp`
  (224,804 B) primality proving, and `dlog` (81,713 B). The port's
  trial division is exact at the checked scale and says so.
- **Matrices** — `fmpz_mat` (891,661 B), `nmod_mat` (912,000 B),
  `fmpq_mat`, `arb_mat`, `acb_mat`, `bool_mat`, and all `*_mat`
  families. No matrix surface is ported.
- **Rationals as a type** — `fmpq` (282,627 B), `fmpq_poly`
  (629,023 B), `fmpq_mat`, `fmpq_mpoly` (fmpq family group
  1,188,729 B). Rationals appear in this port only as the gcd's
  exact internal arithmetic, not as a landed type.
- **p-adics** — `padic`, `padic_poly`, `padic_mat`, `qadic`,
  `padic_radix`, `radix`: 1,652,838 B / 325 files.
- **Exact algebraic numbers (Calcium)** — `ca*`, `qqbar`, `nf`,
  `nf_elem`: 1,577,054 B / 586 files.
- **The rest of `ulong_extras`** (1,383,952 B group) beyond the
  ported prime/totient/factor-trial surface: factor tables,
  precomputed prime arrays, sqrtmod, primitive roots, factorial
  machinery.
- **`arith` special sequences** (139,249 B) beyond totient/prime
  counting — Bell numbers, Bernoulli numbers/vectors (also
  `bernoulli`, 127,174 B), Dedekind sums, Landau functions — and
  `partitions` (19,312 B).
- **LLL and lattice reduction** — `fmpz_lll` (451,825 B).
- **The remaining `fmpz`/`fmpz_mod`/`nmod` scalar surface** —
  everything beyond the ported operations: CRT, roots, discrete
  logs, powering variants, modular inverses as a service, the
  `fmpz_mod_*` rings and their polynomial/matrix families
  (fmpz-family group total 7,905,873 B, of which the ported
  fmpz_poly add/mul/gcd and fmpz_factor-trial surface is a small
  named slice).
- **Threading, profiling, and the build system** — `thread_pool`,
  `thread_support`, `profile`, `profiler.h`, the autoconf/CMake
  machinery that probes the host for GMP/MPFR and CPU features
  (P3/P8), the Cython/python directory in `src/` (563,265 B), and
  the doc/example/test trees. A pure-Python field build has no
  build step and nothing to probe.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. This build does not import, link, or call stock FLINT,
GMP, or MPFR anywhere, and offers no C ABI or header compatibility.
**No performance claim is made** — FLINT's reason to exist is speed
at limb scale, and trial division / schoolbook convolution are the
honest small-scale algorithms, checked at hand-verifiable scale
(integers to 2^32 − 1, polynomials of degree ≤ 4, pi to 1000) and
labelled as such. Polynomial gcd is the monic gcd over Q, which
coincides with FLINT's `fmpz_poly_gcd` on the checked (monic-gcd)
cases; FLINT's content/primitive-part conventions over Z are not
reproduced.
