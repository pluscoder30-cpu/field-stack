# Summary — precision field teardown (wave 8: GMP + MPFR + MPC)

Sources: GMP 6.3.0 official release tarball
`https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz` (GMP is
Mercurial-only officially — tarball route and version recorded
honestly, extracted `--strip-components=1`); MPFR shallow clone of
`https://gitlab.inria.fr/mpfr/mpfr`, HEAD
`3f9bee28e02c0b17bfc43db3a5697f6d69e60b51` (4.3.0-dev); MPC shallow
clone of `https://gitlab.inria.fr/mpc/mpc`, HEAD
`d5ef182c460907d5b67e801a5e9c40f051a179d1` (1.4.2dev). Read-only
inventory only — never executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| GMP 6.3.0 `gmp/` | 16,998,222 | 2,156 |
| MPFR `mpfr/` (excl. `.git`) | 10,395,840 | 670 |
| MPC `mpc/` (excl. `.git`) | 1,672,889 | 342 |
| **Combined pristine** | **29,066,951** | **3,168** |
| Field build `precision-field/` | 45,664 | 3 |

Shrink factor: **636.5×** combined (per tree vs the one combined
field build: GMP 372.2×, MPFR 227.6×, MPC 36.6×). What is not
carried is mostly silicon and census: GMP's 908-file assembly tree,
three test suites and docs (~7.5 MB combined), three autotools
apparatuses, and the ~930 declared functions beyond the ported core.

## Headline finding — the no-zero collision

Zero is a working state in all three libraries, in three costumes:
GMP mpz zero is `_mp_size == 0` (the limb count itself is zero, sign
riding in the same integer); MPFR's signed zeros are a magic
exponent `_mpfr_exp == __MPFR_EXP_ZERO` (0 − MAX) with `_mpfr_sign`
±1 beside it (NaN/Inf at 1−MAX / 2−MAX); MPC pairs two of them.
The field build represents all of these **without a zero state**:
zero is a named `form` in the record header; a zero record lands no
magnitude limbs, carries no count field and no exponent value
(`exp: None`); +0 and −0 differ only in the sign's waveform phase
(low vs antiphase). A limb digit 0 inside a multi-limb magnitude
(2⁶⁴ = `[0, 1]`) is ordinary data, not the zero value. Checked
directly in the check script.

## Ported surface

- **mpz:** from int/limbs, add/sub (limb carry/borrow), schoolbook
  limb mul, truncated divmod (`mpz_tdiv` shape), neg, cmp.
  Hand-worked: (2⁶⁴−1)² → limbs `[1, 2⁶⁴−2]`; divmod hand case
  q = 2⁶⁴−1, r = 12345; −7 tdiv 2 → (−3, −1), separating GMP
  truncation from Python floor division.
- **mpfr:** add/mul, exact `Fraction` rounded once, ternary return,
  RNDN/RNDZ/RNDU/RNDD. The rounding case digit by digit (prec 4):
  19/16 = `1.0011` — guard 1, sticky 0, exact tie → to-even → 5/4;
  sticky (77/64) up, guard-0 (75/64) down, carry-out (31/16 → 2).
  Signed zeros / Inf / NaN as named forms with MPFR's sum rules.
- **mpc:** add/mul, exact components rounded once each, ternary
  pair. Hand case (3+2i)(1−4i) = 11−10i; the MPFR tie exercised
  inside a complex real part.

## Omitted by name (headline)

GMP's assembly census (`mpn/`: 6,079,799 B / 1,341 files, 908
`.asm` per-CPU routines); the rest of GMP's 399 declarations
(gcd/roots/primes/bit-ops in `mpz/`, all of `mpq/`, all of legacy
`mpf/`, **printf family** 94,956 B, **scanf family** 53,396 B,
`rand/`, C++, mini-gmp, tune/demos/tests/doc, autotools); MPFR
beyond add/mul (the transcendental census, constants, its
printf/scanf, flags/subnormals, tests 4,194,017 B, tools, doc);
MPC beyond add/mul (transcendentals, complex balls `mpcb_*`,
string conversion, tests 846,896 B, doc). Full list in
`precision-field/README.md`.

## Checks — 32/32 PASS

`reports/waves6-8/checks/check_precision_field.py`
(+ `.output.txt`) — first run 32/32, no correction needed.
Hand-computed expectations throughout (limb cases, the tie/sticky/
guard rounding trilogy, tdiv truncation, complex hand product),
cross-checked against Python's independent bigint and exact
Fraction arithmetic; plus dynamic addressing (`verify_address`),
356-unit dispatch, waveform sign round-trip, coherence 1.0 ≥
0.5618, and the cross-process persistence gate.

## Candidate pattern

**Candidate P-new: zero as a working state value in the arithmetic
data model** — zero limb count (mpz), magic zero exponent with a
sign field (MPFR signed zeros), paired in MPC; distinct from P21
(string-model zero: terminator/null/zeroed buffer) in that here zero
is a first-class arithmetic value every op must special-case.
Fallback filing stated in the teardown map: P21, if the coordinator
judges it the same pattern at a different layer.

## Process notes

- GMP tarball extraction printed ownership warnings (`tar: Cannot
  change ownership to uid 1001`) and exited 2; the tree extracted
  completely (2,156 files, verified against the tarball listing
  count by directory inventory) and was used read-only.
- No execution-risk notice fired on the clone/download results in
  this session; the read-only discipline was followed regardless.
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `precision-field/field_layer.py`.
- `__pycache__` / `.field_store` from the check runs were removed;
  the field build as measured is the 3 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop or ABI compatibility with
libgmp/libmpfr/libmpc; no performance claim — the schoolbook limb
model is the arithmetic model, not a rival to the tuned assembly.
