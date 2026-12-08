# Teardown map — musl (wave 6, field layer v2)

Pristine source: `musl/` — shallow clone of
`https://github.com/kraj/musl` (public mirror of musl-libc), HEAD
`77eea77896d23fe8fb8455c5057d349267974a4f`, VERSION 1.2.6.
3,507,522 bytes / 2,661 files excluding `.git`. Read-only: never
executed, imported, or built (`git status` clean at the end).
Patterns from `reports/stacks/silicon-pattern-catalogue.md`
(P1–P10 + waves 6–8 addendum).

## Patterns carried

- **Candidate P-new: the null-terminated string model (length by
  terminator scan).** Not covered by P1–P10: it is not dispatch,
  duplication, probing, transfer, registry, allocator, promotion,
  packaging, HAL, or topology — it is the *data model* itself, in
  which a byte sequence has no recorded length and every consumer
  re-derives the length by scanning for a zero byte. File-level
  evidence (all `src/string/`):
  - `strlen.c` — `HASZERO(x) ((x)-ONES & ~(x) & HIGHS)` word-at-a-
    time zero-byte hunt; fallback `for (; *s; s++);`.
  - `strcmp.c` — the whole function is
    `for (; *l==*r && *l; l++, r++);`.
  - `strcpy.c`, `strcat.c`, `strncat.c`, `strchrnul.c`, `strrchr.c`,
    `strstr.c`, `strspn.c`, `strcspn.c` — same scan shape.
  - `strtok.c` — tokenization by *writing the terminator into the
    data*: `if (*p) *p++ = 0;`.
  - `strchr.c` — absence reported as the null pointer:
    `return *(unsigned char *)r == (unsigned char)c ? r : 0;`.
  - `bzero.c`, `explicit_bzero.c`, and `src/malloc/calloc.c`
    (`return memset(p, 0, n);`) — zero as the resting state of
    memory, the same zero in its buffer form.
  **Field disposition:** replaced head-on. Payloads land as wholes
  with the length in a header record (and in the registry entry);
  no function scans for a terminator; a `0x00` byte is data;
  absence is host `None`, never address zero; filled payloads land
  whole and zero-length payloads are refused. See
  `musl-field/README.md` and `musl_field/core.py` docstring.
- **P2 — same op per silicon target.** `src/string/{aarch64,arm,
  i386,x86_64}/` assembly `memcpy`/`memset`/`memmove` copies;
  `src/math/{aarch64,arm,i386,x86_64}/` assembly (`sqrt`, `fma`,
  rounding family per arch); `arch/<arch>/` per-target headers and
  `src/setjmp/<arch>/`, `src/thread/<arch>/`, `src/signal/<arch>/`,
  `src/math/<arch>/` trees throughout. **Disposition:** one
  implementation per ported function, over resolved payloads.
- **P3 / P8 — build-time host interrogation & per-arch packaging.**
  `configure` (shell probe of compiler/arch/libc), the top-level
  `Makefile`'s `ARCH` selection, `tools/` (`mkalltypes.sed`,
  version scripts), `crt/` start files per arch, `arch/generic/`
  fallbacks selected by include order. **Disposition:** no build
  step; pure Python, identical everywhere; constitution declared.
- **P5 — dtype/kernel registries (weak form).** musl is lean here:
  the float/double/long-double families (`fabs.c`/`fabsf.c`/
  `fabsl.c`, and so on for nearly every math function) are a
  per-precision symbol registry in file form, and `src/ctype/
  __ctype_b_loc.c`'s table is a registry keyed by byte value.
  **Disposition:** the math port is double-only and named as such;
  the ctype table — portable data — is ported verbatim
  (`ctype_data.py`, 384 entries, `ctype_b(c) == CTYPE_B[c+128]`).
- **P6 — local-memory allocator & residency.** `src/malloc/`
  (`mallocng/`, `oldmalloc/`, `calloc.c`, `free.c`, `realloc.c`,
  `memalign.c`) plus every string function's raw-pointer contract:
  the caller must already hold resident buffers of the right
  extent. **Disposition:** landing/resolution replaces the need;
  the allocator as a subject is mimalloc's wave-8 item
  (cross-reference, not ported here).
- **P10 — thread topology binding.** `src/thread/` (204 files):
  pthread implementation bound to kernel futexes, per-arch
  `clone`/`__unmapself` assembly, TLS setup in `src/ldso/` and
  `arch/*/tls.h`. **Disposition:** omitted by name; dispatch is by
  address across the 356 units.
- **P1 (weak form) — placement.** No device dispatch in musl, but
  the dynamic linker's `src/ldso/` search paths and the per-arch
  syscall layer (`arch/*/syscall_arch.h`, `src/internal/`) place
  every call on one named kernel ABI. **Disposition:** ldso and
  the syscall layer omitted by name; no kernel under a payload.
- **P4 / P7 / P9 — not carried in any material form.** musl has no
  host↔device transfer engine, no type promotion (its math
  families keep precisions separate — the port keeps double only
  and says so), and no vendor HAL (its per-arch code is P2, direct
  copies, not a swappable layer). Recorded as absent, not forced.

## Ported surface (evidence → field)

| musl source | Field |
|---|---|
| `src/string/{strlen,strnlen,strcmp,strncmp,strcasecmp,strncasecmp,memcmp,strcpy,strdup,strncpy,strndup,strcat,strncat,memcpy,memmove,memset,memchr,memrchr,strchr,strrchr,memmem,strstr,strspn,strcspn,strpbrk,strtok,strsep}.c` semantics | `musl_field/core.py`, over landed wholes, length from the record |
| `src/ctype/is*.c`, `tolower.c`, `toupper.c`, `toascii.c` formulas ("C" locale) | `core.py` ctype section, unsigned-wrap faithful |
| `src/ctype/__ctype_b_loc.c` 384-entry table | `musl_field/ctype_data.py`, verbatim |
| `src/math/{fabs,floor,ceil,trunc,round,rint,nearbyint,lround,llround,copysign,__signbit,__fpclassify,fmax,fmin,fdim,fmod,remainder,frexp,ldexp,modf,sqrt,cbrt,hypot}.c` semantics | `core.py` math section (double only) |

## Omitted by name (headline)

stdio (all), malloc the allocator (wave-8 mimalloc cross-ref),
ldso (all), thread/POSIX/signal/syscall layers, locale/iconv +
wide/multibyte beyond naming, `arch/` (19 arch dirs + `generic`)
and `crt/`, the rest of math beyond the named subset, and every
remaining `src/` directory — full list with sizes in
`musl-field/README.md`.
