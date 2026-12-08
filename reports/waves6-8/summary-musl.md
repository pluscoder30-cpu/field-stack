# Summary — musl field teardown (wave 6)

Source: `https://github.com/kraj/musl` (public mirror of musl-libc;
the `git.musl-libc.org` fallback was not needed), shallow clone
`--depth 1` into `musl/`, HEAD
`77eea77896d23fe8fb8455c5057d349267974a4f`, VERSION 1.2.6.
Read-only inventory only — never executed, imported, or built;
`git status` in the clone is clean at the end.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `musl/` (working tree excl. `.git`) | 3,507,522 | 2,661 |
| Field build `musl-field/` | 46,716 | 5 |

Shrink factor: **75.1×** — stated plainly: musl is already lean
portable C, so the factor is small next to the waves 1–5 stacks.
What is not carried is the apparatus around the core surface: the
per-arch trees (`arch/` 571,029 B, plus per-arch assembly inside
`src/string/`, `src/math/`, `src/thread/`, …), stdio, the thread/
POSIX/syscall machinery, locale/iconv (459,817 B), ldso, and the
rest of math beyond the named subset. The field build is the core
surface itself, ported once, over field payloads.

## The headline replacement — silicon's deepest zero

This item is where the null pointer, the zeroed buffer and the
`'\0'` terminator live. The field build addresses all three
head-on (README §"Honest starting point", teardown map):

- **Null-terminated strings** (candidate **P-new: the
  null-terminated string model** — length by terminator scan, not
  covered by P1–P10; evidence: `strlen.c`'s HASZERO scan,
  `strcmp.c`'s `for (; *l==*r && *l; …)`, `strtok.c` writing
  `'\0'` over delimiters) → payloads land as wholes; **length is
  in the header record** (and the registry entry), never scanned
  for. A `0x00` byte is data: field `strlen(b"a\x00bc") == 4`,
  stock would say 1 — checked.
- **Null pointer** (`strchr.c` → `0` on absence) → absence is host
  `None`; no address is fabricated for nothing.
- **Zeroed buffer** (`calloc.c` → `memset(p, 0, n)`, `bzero.c`) →
  filled payloads of stated length; zero-length payloads refused.

## Ported surface

- String/memory family over resolved payloads (length from the
  record): `strlen`, `strnlen`, `strcmp`, `strncmp`, `strcasecmp`,
  `strncasecmp`, `memcmp`, `strcpy`/`strdup`, `strncpy`/`strndup`,
  `strcat`, `strncat`, `memcpy`/`memmove`, `memset`, `memchr`,
  `memrchr`, `strchr`, `strrchr`, `memmem`, `strstr`, `strspn`,
  `strcspn`, `strpbrk`, `tokenize` (strtok's form, no in-place
  writes).
- ctype: musl's "C"-locale formulas from `src/ctype/is*.c` et al.
  (unsigned-wrap faithful) + the `__ctype_b_loc` table **verbatim**
  (384 entries, `ctype_data.py`).
- Math, named subset only: `fabs`, `floor`, `ceil`, `trunc`,
  `round` (half away), `rint`/`nearbyint` (ties to even),
  `lround`/`llround`, `copysign`, `signbit`, `fpclassify`,
  `isnan`/`isinf`/`isfinite`, `fmax`, `fmin`, `fdim`, `fmod`,
  `remainder`, `frexp`, `ldexp`, `modf`, `sqrt`, `cbrt`, `hypot`.

## Omitted by name (headline)

stdio (all of it); **malloc the allocator** (`src/malloc/` —
allocation as a subject is mimalloc's wave-8 item, cross-referenced,
not duplicated); **ldso, the dynamic linker — all of it**;
thread/POSIX/signal/syscall layers; locale/iconv and the
wide/multibyte surface beyond naming; the per-arch trees
(`arch/`: aarch64, arm, generic, i386, loongarch64, m68k,
microblaze, mips, mips64, mipsn32, or1k, powerpc, powerpc64,
riscv32, riscv64, s390x, sh, x32, x86_64 — plus `crt/`); math
beyond the named subset. Full list in `musl-field/README.md`.

## Checks — 53/53 PASS

`reports/waves6-8/checks/check_musl_field.py` (+ `.output.txt`) —
pure stdlib + `musl_field` only, hand-computed expectations.
Covers the payload model (recorded length, embedded-zero cases
where the field semantics deliberately differ from stock and says
so), the full ported string family, ctype formulas + verbatim
table spot values read off the source rows, the math subset
(incl. musl's rounding and NaN/signed-zero rules), dynamic
addressing (`verify_address`), dispatch in the 356, waveform
round-trip with no zero phase, coherence 1.0 ≥ 0.5618, and the
cross-process persistence gate.

Correction on the record: first run 52/53 — one FIELD-code bug,
fixed in the field code, expectations untouched: the ctype
formulas used Python subtraction, which does not wrap like musl's
`(unsigned)c - base < n` idiom (so `isalpha(33)` leaked True).
`core.py` now wraps at 32 bits (`_range`); re-run 53/53, recorded
in the check script's docstring.

## Process notes

- Clone used the GitHub mirror named in the task on the first try;
  no execution-risk notice fired on the clone results in this
  session, so the recorded-authorization read-only fallback was
  not needed. Work proceeded read-only on the pristine tree
  regardless (inventory, text reads, one text parse of the ctype
  table — no build, no execution, no import of pristine code).
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `musl-field/musl_field/field_layer.py`.
- `__pycache__` from the check runs was removed; the field build
  as measured is the 5 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop; **no ABI compatibility — a
Python package is not a libc**, it cannot run a C program, and the
README says so in those words.
