# Teardown map — precision: GMP + MPFR + MPC (wave 8, field layer v2)

Pristine sources (all read-only — never executed, imported, or built):

- **GMP 6.3.0** — official release tarball
  `https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz` (GMP is
  Mercurial-only officially at gmplib.org; the tarball route and
  version are the honest record), extracted to `gmp/`.
  16,998,222 B / 2,156 files.
- **MPFR 4.3.0-dev** — shallow clone of
  `https://gitlab.inria.fr/mpfr/mpfr`, HEAD
  `3f9bee28e02c0b17bfc43db3a5697f6d69e60b51`. 10,395,840 B / 670 files.
- **MPC 1.4.2dev** — shallow clone of
  `https://gitlab.inria.fr/mpc/mpc`, HEAD
  `d5ef182c460907d5b67e801a5e9c40f051a179d1`. 1,672,889 B / 342 files.

Combined: 29,066,951 B / 3,168 files. Patterns from
`reports/stacks/silicon-pattern-catalogue.md` (P1–P27).

## What the upstream stack is made of

Three layers, each building on the last: GMP's `mpn` limb routines
(raw arrays of machine words) → `mpz`/`mpq`/`mpf` types → MPFR's
correctly rounded floats on `mpn` → MPC's complex pairs of MPFR
values. The computational core is small and portable (schoolbook and
better limb arithmetic; exact-then-round-once float semantics); the
bulk is silicon: 908 per-CPU assembly files in GMP alone, plus three
test suites (4.2 MB of MPFR's 10.4 MB tree is tests) and three
autotools apparatuses.

## Patterns carried

- **Candidate P-new: zero as a working state value, in three
  encodings** — see the headline below. Fallback filing: **P21**
  (the null-terminated data model / zero as a working state value in
  musl) is the nearest existing pattern, and if the coordinator
  judges this the same pattern at a different layer, it files there.
  The argument for distinctness: P21 is about *encoding absence and
  length* with zero (terminator byte, null pointer, zeroed buffer);
  here zero is a *first-class arithmetic value* whose representation
  is a zero count (mpz), a magic exponent (MPFR), or a pair of them
  (MPC) — every arithmetic op must special-case it, signed zeros
  included. It is the data model's zero, not the string model's.
  File-level evidence:
  - `gmp/gmp-h.in` `__mpz_struct`: "abs(_mp_size) is the number of
    limbs… If _mp_size is negative this is a negative number" —
    zero is the count 0, sign and magnitude in one integer.
  - `mpfr/src/mpfr.h`: `__MPFR_EXP_ZERO (0 - __MPFR_EXP_MAX)`,
    `__MPFR_EXP_NAN (1 - __MPFR_EXP_MAX)`, `__MPFR_EXP_INF
    (2 - __MPFR_EXP_MAX)`; `mpfr_zero_p` tests the exponent field;
    `__mpfr_struct` is `{_mpfr_prec, _mpfr_sign, _mpfr_exp,
    *_mpfr_d}` — a signed zero is sign ±1 beside the zero sentinel.
  - `mpc/src/mpc.h.in`: `__mpc_struct` pairs two `mpfr_t` — complex
    zero inherits both encodings.
  **Field disposition:** replaced head-on. Zero (and NaN/Inf) is a
  named `form` in the record header; a zero record lands no limbs
  and carries no count and no exponent value (`exp: None`); +0/−0
  differ only in the sign's waveform phase. Full account in
  `precision-field/README.md` and `precision_field.py`'s docstring.
- **P15 — stored-static layout (the limb array as stored record).**
  mpz *is* a stored-static record: `_mp_alloc` / `_mp_size` / a
  pointer `_mp_d` to a separately allocated array, believed because
  it is stored; MPFR's struct is the same shape with prec/sign/exp
  added. **Disposition:** the portable content (sign, limbs) lands
  inside one payload at a dynamic 256-bit address; identity is the
  address, trust is `verify_address` live agreement — no pointer,
  no separately allocated array, no alloc count.
- **P2 — the same op compiled once per silicon target, in its
  largest form in the whole programme.** `gmp/mpn/`: 1,341 files,
  **908 `.asm`**, one directory tree per CPU family (x86 pentium →
  skylake, k6/k7/k8/k10, zn1/zn2, bd1–bd4; arm, aarch64, powerpc,
  sparc, mips, s390, ia64…), each re-implementing `mpn_add_n`,
  `mpn_mul_1`, the div/mod family, etc. **Disposition:** one
  schoolbook implementation per op in `precision_field.py`; the
  assembly census is omitted by name in the README.
- **P3 / P8 — build-time silicon interrogation & per-arch
  packaging.** GMP's `configure` (942,195 B) + `acinclude.m4`
  probe the CPU and select the mpn path; the "fat" binary carries
  several and switches at runtime by CPUID. MPFR/MPC repeat the
  autotools pattern at smaller scale. **Disposition:** no build
  step; the field build is the same pure-Python bytes everywhere;
  the 356-unit constitution is declared, not probed.
- **P5 — dtype/precision registries (weak form).** MPFR's rounding
  modes and precision are per-value parameters consulted by every
  op; MPC doubles them (a rounding pair per complex op).
  **Disposition:** precision and mode stay explicit per record /
  per call — they are the mathematics, not a kernel registry; no
  compiled loop table sits behind them.
- **P6 — local-memory allocators and residency.** Operands must be
  `mpz_init`'d resident limb arrays; GMP's temporary allocators
  (`tal-reent.c` / `tal-notreent.c` / `tal-debug.c`, `memory.c`)
  manage scratch residency for every big op. **Disposition:**
  landing/resolution replaces the need; no allocator is ported.
- **P1 / P4 / P7 / P9 / P10 — not carried in any material form.**
  No device dispatch, no host↔device transfer, no type promotion
  (MPFR's whole point is keeping precisions distinct), no vendor
  HAL distinct from P2's direct copies, no thread topology.
  Recorded as absent, not forced.

## Ported surface (evidence → field)

| Upstream | Field |
|---|---|
| `gmp/mpz/{add,sub,mul,tdiv_qr,cmp,neg}.c` semantics; `mpn/generic/` schoolbook model | `precision_field.py` mpz section: limb add/sub with carry/borrow, schoolbook limb mul, truncated divmod |
| `gmp/gmp-h.in` `__mpz_struct` content (sign, limbs) | mpz record: sign waveform phases + limbs in one landed payload; zero as named form (above) |
| `mpfr/src/{add,mul}.c` contract: exact result rounded once, ternary return, RNDN/RNDZ/RNDU/RNDD | mpfr section: exact `Fraction`, one rounding pass, guard/sticky/tie-to-even digit logic, ternary |
| `mpfr/src/mpfr.h` signed zeros, Inf/NaN classification | named forms with sign phase; `exp: None`; MPFR's zero-sum and Inf rules |
| `mpc/src/{add,mul}.c` contract: componentwise, paired modes | mpc section: exact Fraction components, rounded once each, ternary pair |

Scope boundary, plainly: this is the **arithmetic model** of the
three libraries — integer limb arithmetic, one correctly rounded
float add/mul, one complex add/mul — not the libraries. The full
function censuses (399 GMP declarations, 412 `mpfr_*` names, 119
`mpc_*` names), the transcendental families, printf/scanf, random,
and the 908 assembly files are omitted by name in
`precision-field/README.md`.

## Candidate pattern

Candidate P-new (above): **zero as a working state value in the
arithmetic data model** — zero count / magic exponent / paired
signed zeros — with P21 named as the fallback filing.
