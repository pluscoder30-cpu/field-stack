# precision — field conversion (GMP + MPFR + MPC)

The precision floor of the stack — arbitrary-precision integers,
correctly rounded arbitrary-precision binary floats, and correctly
rounded complex arithmetic — with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, dynamic 256-bit hash addressing on a phi phase walk,
wave-carrier payloads, coherence measured against 0.5618 (see
`field_layer.py`, byte-identical to `field-layer-v2/field_layer.py`,
md5 `29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

## Before → after

| Tree | Bytes | Files |
|---|---|---|
| GMP 6.3.0 (official release tarball, see below) | 16,998,222 | 2,156 |
| MPFR 4.3.0-dev (gitlab.inria.fr/mpfr/mpfr, HEAD `3f9bee28e02c0b17bfc43db3a5697f6d69e60b51`) | 10,395,840 | 670 |
| MPC 1.4.2dev (gitlab.inria.fr/mpc/mpc, HEAD `d5ef182c460907d5b67e801a5e9c40f051a179d1`) | 1,672,889 | 342 |
| **Combined pristine** | **29,066,951** | **3,168** |
| Field build `precision-field/` | 45,664 | 3 |

Shrink factor: **636.5×** combined. GMP's route is recorded
honestly: GMP is Mercurial-only officially (gmplib.org), so the
pristine tree is the official release tarball
`https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz` (2,094,196 B,
extracted with `--strip-components=1`), not a repository clone.
MPFR and MPC are shallow git clones of their canonical GitLab
upstreams. All three trees were read only — never built, imported,
or executed.

## The headline: the no-zero collision

Zero is a working state in all three libraries, in three costumes —
and the field model has no zero state. Exactly how each is
represented here:

- **GMP mpz zero** is `_mp_size == 0`: the limb *count itself* is
  zero, and the sign rides in that same count's sign (`gmp-h.in`,
  `__mpz_struct`: `_mp_alloc`, `_mp_size`, `mp_limb_t *_mp_d`).
  **Field form:** a record with header `form: "zero"`, **no limbs
  landed at all, and no size/count/alloc field anywhere in the
  record**. The value is the named form plus the sign phase (mpz
  zero is positive — GMP mpz has no negative zero, and neither does
  this record). A limb *digit* 0 inside a multi-limb magnitude
  (e.g. 2⁶⁴ = limbs `[0, 1]`) is ordinary data, like the 0 digits
  in decimal 100 — it is not the zero value.
- **MPFR signed zeros +0 / −0** are `_mpfr_exp == __MPFR_EXP_ZERO`
  (= `0 - __MPFR_EXP_MAX`, `mpfr.h`), a magic exponent, with
  `_mpfr_sign = ±1` beside it; NaN and Inf are the neighbouring
  sentinels `1 - MAX` and `2 - MAX`. **Field form:** `form: "zero"`
  (resp. `"nan"`, `"inf"`), the exponent field is `None` — *no
  exponent value exists* for these forms — no limbs are landed, and
  +0 vs −0 differ **only in the sign's waveform phase**: low phase
  for positive, antiphase for negative, carried by
  `waveform_phases`/`sign_phases` in the record. The sign is a phase
  of the dynamic binary waveform, not an integer sitting beside a
  zero count.
- **MPC complex zero** is two MPFR signed zeros paired. **Field
  form:** an mpc record whose two component addresses resolve to
  mpfr zero-form records, each with its own sign phase — so
  (0, −0)-style distinctions survive componentwise, as in MPC.

The limb array itself (cf. catalogue **P15**, stored-static layout):
stock mpz is a stored-static record — a pointer to a separately
allocated limb array, believed because it is stored. The field
record keeps the portable content (sign phase, little-endian limbs,
base 2⁶⁴ as on 64-bit GMP) inside **one landed payload** whose
identity is its dynamic 256-bit address; trust is recomputed live
agreement (`verify_address`), not the stored pointer.

## What is ported (pure Python stdlib, over field payloads)

`precision_field.py` — the arithmetic model for real, in Python
integers/`fractions.Fraction` underneath the field records:

- **GMP mpz model:** `land_mpz` / `land_mpz_limbs`, `limbs_of`,
  `mpz_to_int`, `mpz_add` / `mpz_sub` (limb-by-limb carry and
  borrow), `mpz_mul` (**schoolbook, limb by limb**, carry propagated
  per limb — the portable model of what `mpn/`'s assembly
  implements), `mpz_divmod` (truncated, `mpz_tdiv_qr` shape: q
  toward zero, r with the dividend's sign; division by zero raises,
  landing no value), `mpz_neg`, `mpz_cmp`. Hand-worked limb cases
  in the checks: (2⁶⁴−1)+1 → limbs `[0, 1]`; (2⁶⁴−1)² =
  B²−2B+1 → limbs `[1, B−2]`; ((2⁶⁴−1)² + 12345) divmod (2⁶⁴−1)
  → q = 2⁶⁴−1, r = 12345; −7 tdiv 2 → q = −3, r = −1 (where
  Python's floor division would give −4 / +1).
- **MPFR model:** a regular value is sign × sig × 2^(exp−prec+1),
  sig a normalized `prec`-bit integer carried as limbs.
  `land_mpfr`, `mpfr_add`, `mpfr_mul`: the exact result is computed
  as a `Fraction` and rounded **once** to the target precision —
  correct rounding, MPFR's contract — returning MPFR's **ternary**
  value (0 exact; +1/−1: rounded value above/below the exact).
  Modes RNDN (nearest, ties to even), RNDZ, RNDU, RNDD. The check
  case that actually exercises rounding, at prec 4, digit by digit:
  9/8 (`1.001`) + 1/16 (`1.000×2⁻⁴`) = 19/16 = `1.0011` — kept bits
  `1001`, guard bit 1, sticky 0: an **exact tie**, resolved to even
  → `1.010` = 5/4, ternary +1; the sticky variant 77/64 (`1.001101`,
  guard 1, sticky 1) also rounds up, the guard-0 variant 75/64
  rounds down to 9/8, ternary −1; and 31/16 at prec 4 rounds through
  a significand carry-out to exactly 2. Signed zeros, Inf, NaN as
  named forms (above), with MPFR's rules −0 + −0 = −0,
  −0 + +0 = +0 (RNDN), +Inf + −Inf = NaN.
- **MPC model:** `land_mpc`, `mpc_add`, `mpc_mul` — components are
  MPFR records; products/sums are computed exactly as Fractions and
  each component is rounded once with its own precision and mode,
  returning the ternary pair. Hand case: (3+2i)(1−4i) = 11−10i
  exact; the MPFR tie case is also exercised living in an mpc real
  part, with the imaginary part cancelling to the +0 form.

## Omitted by name (no silent skips)

- **GMP's assembly census — the biggest single omission.**
  `gmp/mpn/` is 6,079,799 B / 1,341 files, of which **908 `.asm`
  files** (923 `.asm`/`.S` in the whole tree) are per-CPU limb
  routines — x86 (pentium through skylake, k6/k7/k8/k10, zn1/zn2,
  bd1–bd4, atom, geode…), plus arm, aarch64, powerpc, sparc, mips,
  s390, ia64 and more under `mpn/<arch>/` — the same mpn ops
  compiled once per microarchitecture (P2), selected by
  build-time host probing and the "fat" binary machinery (P3/P8).
  The portable C they accelerate, `mpn/generic/` (188 `.c` files),
  is the model the field `mpz_mul` follows; the assembly itself is
  omitted entire. One implementation per op, over resolved payloads.
- **The rest of GMP's function census.** `gmp-h.in` declares 399
  `__GMP_DECLSPEC` items; 182 unique `mpz_*` and 81 unique `mpn_*`
  names. Ported: the add/sub/mul/divmod/cmp core above. Omitted by
  name: the rest of `mpz/` (166 files, 491,264 B — gcd/gcdext,
  lcm, invert, roots (`sqrt`/`root`), factorial/binomial/Fibonacci/
  Lucas generators, `nextprime`/probabilistic primality
  (`probab_prime_p`), bit ops (`and`/`ior`/`xor`/`com`, shifts,
  `hamdist`, `scan0/1`), number-theoretic helpers (`jacobi`,
  `legendre`, `kronecker`), import/export and string conversion
  beyond the record model), all of `mpq/` (rationals, 34 files,
  90,349 B — the field build uses Python `Fraction` underneath
  rather than porting mpq), all of `mpf/` (the legacy float type,
  71 files, 190,994 B — superseded upstream by MPFR itself), the
  **printf family** (`printf/`, 23 files, 94,956 B: `gmp_printf`,
  `gmp_sprintf`, `gmp_vfprintf`, …) and the **scanf family**
  (`scanf/`, 11 files, 53,396 B), the random-state machinery
  (`rand/`, 16 files, 68,080 B: Mersenne Twister / LC generators),
  the C++ surface (`gmpxx.h`, `cxx/`), `mini-gmp/` (45 files — a
  second, smaller GMP inside GMP, omitted as a duplicate surface),
  `tune/` (61 files of speed-tuning), `demos/`, `tests/`
  (251 files, 2,828,586 B), `doc/` (1,461,015 B), and the whole
  autotools build apparatus (`configure` alone is 942,195 B).
- **MPFR beyond add/mul.** `mpfr/src/` is 296 files / 2,607,104 B
  with 412 unique `mpfr_*` names in `mpfr.h`. Omitted by name: the
  transcendental census (exp/log/pow, trig and inverse trig,
  hyperbolic, `erf`, `tgamma`/`lgamma`, Bessel, `zeta`, `agm`,
  `ai`, `beta`, `digamma`, …), the constants (`const_pi`,
  `const_log2`, `const_euler`, `const_catalan` caches), `mpfr`'s
  own printf/scanf family (`fprintf`/`snprintf`/`scanf` in
  `src/`), string conversion beyond Fraction input, the
  subnormal/exponent-range machinery and global flags
  (`__gmpfr_flags`, under/overflow handling in `exceptions.c`),
  random (`urandom`/`nrandom`/`grandom`), integer/float conversion
  helpers beyond the ported model, `mpfr/tests/` (266 files,
  4,194,017 B), `tools/` (49 files), `doc/` (1,604,132 B), `tune/`.
- **MPC beyond add/mul.** `mpc/src/` is 94 files / 422,596 B with
  119 unique `mpc_*` names in `mpc.h.in`. Omitted by name: the
  transcendental census (exp, log, pow, trig/hyperbolic and
  inverses, `sin_cos`, `agm`), complex balls (`balls.c`, `mpcb_*`
  — interval/ball arithmetic is a second model, not ported),
  `rootofunity`, string conversion (`mpc_set_str`/`strtoc`,
  `inp_str`/`out_str`), random (`urandom`), `mpc/tests/`
  (206 files, 846,896 B), `tools/`, `doc/` (284,173 B).
- **The allocator/residency substrate (P6).** GMP's operands must
  be resident limb arrays managed by `mpz_init`/`mpz_clear` and
  GMP's reentrant/non-reentrant temporary allocators
  (`tal-*.c`, `memory.c`). Replaced by landing/resolution: an
  address resolves or it does not, with the persistence gate.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no stock
interop — this build is **not** ABI-compatible with
libgmp/libmpfr/libmpc (no C structs, no `mpz_t`/`mpfr_t`/`mpc_t`
binary layout, no symbols), and no performance claim: the
schoolbook limb model is the arithmetic *model*, not a competitor
to 908 tuned assembly files. Checks:
`../reports/waves6-8/checks/check_precision_field.py` (32/32 PASS).
