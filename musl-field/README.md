# musl — field conversion

The C library, with its silicon apparatus removed and replaced by
Chris Ayotte's field layer: one holographic address space, dynamic
256-bit hash addressing on a phi phase walk, wave-carrier payloads,
coherence measured against 0.5618 (see
`musl_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point — and the deepest zero

musl is small for a libc (3,507,522 bytes, 2,661 files in the
pristine clone), because it is mostly portable C. But it is built on
the silicon machine's deepest zero, and that zero is not a component
you can omit — it is the string model itself:

- **The null terminator.** A musl string carries no length. Its
  length is wherever a `'\0'` byte sits, and `src/string/` is a
  library of terminator scans: `strlen.c` hunts the zero byte a word
  at a time with its `HASZERO` macro; `strcmp.c` is
  `for (; *l==*r && *l; l++, r++);`; `strcpy.c`/`strcat.c` copy
  until the terminator and then write one; `strtok.c` tokenizes by
  *writing* `'\0'` over delimiters in the caller's buffer
  (`if (*p) *p++ = 0;`).
- **The null pointer.** Absence is reported as address zero:
  `strchr.c` returns `__strchrnul(...)`'s result or `0`;
  `strtok.c` returns `p = 0` at the end of the string.
- **The zeroed buffer.** Memory arrives zeroed or is zeroed as a
  resting state: `calloc.c` ends in `memset(p, 0, n)`, and
  `bzero.c` / `explicit_bzero.c` exist to do nothing else.

In the field build none of the three exists. A byte payload lands as
**one whole**: a header record (JSON: format, kind, **length**)
followed by the payload bytes, at one 256-bit field address. Length
is read from the record — and is equally the `length` in the field
registry entry for the address — **never from a terminator scan**. A
`0x00` byte inside a payload is ordinary data: `strlen` of
`b"a\x00bc"` is 4 here (stock musl says 1), and `strcmp` compares
past it. A search that finds nothing returns Python `None` — a host
value, not an address, not a field value; there is no null pointer.
There is no zeroed resting buffer: the `memset` equivalent lands a
*filled* payload of a stated length, and a length of 0 is refused.
`strtok`'s in-place NUL writes are replaced by `tokenize()`, which
lands each token as its own payload.

## What is ported (pure Python stdlib, over field payloads)

- **String/memory family** (`musl_field/core.py`), musl semantics
  over resolved payloads, length always from the record:
  `strlen`, `strnlen`, `strcmp`, `strncmp`, `strcasecmp`,
  `strncasecmp`, `memcmp`, `strcpy`/`strdup`, `strncpy`/`strndup`
  (padding bytes are counted data), `strcat`, `strncat`,
  `memcpy`/`memmove` (land an independent copy), `memset` (land a
  filled payload), `memchr`, `memrchr`, `strchr`, `strrchr`,
  `memmem`, `strstr`, `strspn`, `strcspn`, `strpbrk`, `tokenize`
  (strtok/strsep's field form). One named semantic difference:
  `strcmp` & family compare over the full recorded length, so
  payloads differing only after an embedded `0x00` are not "equal".
  (`strcasestr` is provided as `strstr`: byte payloads carry no
  locale case table; case folding lives in `strcasecmp`.)
- **ctype** — the "C"-locale classification formulas from
  `src/ctype/is*.c` / `tolower.c` / `toupper.c` ported line-for-line
  (including C's unsigned-wrap idiom), plus the classification
  **table ported verbatim as portable data**: the 384-entry
  `unsigned short` table from `src/ctype/__ctype_b_loc.c`
  (`musl_field/ctype_data.py`, `ctype_b(c) == CTYPE_B[c+128]`), and
  `classify()` over a payload's bytes. The wide-char tables
  (`alpha.h`, `punct.h`, `casemap.h`, …) belong to the locale/wide
  surface and are omitted with it, below.
- **Math, portable scalar subset** — named, and only these:
  `fabs`, `floor`, `ceil`, `trunc`, `round` (half away from zero,
  musl's semantics), `rint`/`nearbyint` (ties to even),
  `lround`/`llround`, `copysign`, `signbit`, `fpclassify`,
  `isnan`/`isinf`/`isfinite`, `fmax`, `fmin` (musl's NaN and
  signed-zero rules), `fdim`, `fmod`, `remainder`, `frexp`,
  `ldexp`, `modf`, `sqrt`, `cbrt`, `hypot`. The rounding family
  follows `src/math/{floor,ceil,round,rint}.c` semantics; the rest
  are the pure-math definitions of their `src/math/*.c` namesakes,
  evaluated by Python's stdlib `math` in this sandbox.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Null-terminated strings: length by `'\0'` scan (`src/string/strlen.c` HASZERO scan, `strcmp.c`, `strcpy.c`, `strcat.c`, `strchrnul.c`) — candidate P-new, see teardown map | Landed wholes: length in the header record + registry entry; functions resolve by address and compute over exactly the recorded length |
| Null pointer returns (`strchr.c` → `0`, `strtok.c` → `p = 0`, `memchr.c` family) — candidate P-new | Absence is host-language `None`; no address is ever fabricated for "nothing" |
| Zeroed buffers / zero as a resting state (`calloc.c` → `memset(p, 0, n)`, `bzero.c`, `explicit_bzero.c`) | Filled payloads of stated length land whole; zero-length payloads are refused — zero does not exist in the layer's model |
| `strtok.c` in-place `'\0'` writes over delimiters | `tokenize()`: tokens land as separate payloads; the source payload is never mutated |
| Per-arch assembly string routines (`src/string/{aarch64,arm,i386,x86_64}/` memcpy/memset `.S`/`.s` copies — P2, P9) | One implementation per function in `core.py`, over resolved payloads |
| `src/malloc/` allocator + `memalign`/`realloc` residency machinery (P6) | Field landing/resolution; an address resolves or it does not, with the persistence gate. (The allocator as a *subject* is mimalloc's wave-8 item — cross-reference, not duplicated here.) |
| Build-time arch interrogation: `configure`, per-arch `arch/*/`, `crt/` start files, the Makefile's arch selection (P3, P8) | Nothing to probe or build: source-only pure Python; the 356-unit constitution is declared in the shared field layer |

## Omitted by name (no silent skips)

- **stdio — all of it.** `src/stdio/` (118 files, 91,871 B): FILE
  streams, `fgets`/`vfprintf`/the `__lockfile` machinery, the
  `stdin`/`stdout`/`stderr` objects. Streams are a silicon-IO
  surface; nothing here pretends to be one.
- **malloc — the allocator itself.** `src/malloc/` (21 files,
  45,665 B: `mallocng/`, `oldmalloc/`, `calloc.c`, `free.c`,
  `realloc.c`, `memalign.c`, `posix_memalign.c`, …). Allocation as
  a subject is **mimalloc's wave-8 item**; this conversion replaces
  the *need* (landing/resolution, P6) and does not port an
  allocator. `calloc`'s zeroed-buffer semantics are addressed above
  as a replaced pattern, not ported.
- **The dynamic linker (ldso) — all of it.** `src/ldso/` (43 files)
  plus `src/ldso/<arch>/` relocation code: `dlopen`/`dlsym`/
  `dlclose`, TLS descriptors, `dl_iterate_phdr`. A Python package
  has no shared objects to link.
- **Thread / POSIX machinery.** `src/thread/` (204 files,
  114,614 B: pthreads, futexes, TLS, `__lock`, per-arch clone/vfork
  assembly), `src/process/`, `src/sched/`, `src/signal/` (71
  files), `src/mman/`, `src/unistd/`, `src/fcntl/`, `src/stat/`,
  `src/select/`, `src/setjmp/` + `arch/*/setjmp/`, `src/aio/`,
  `src/ipc/`, `src/mq/`, `src/time/` (41 files), `src/network/`
  (79 files), `src/dirent/`, `src/passwd/`, `src/misc/`'s syscall
  wrappers. These are interfaces to a silicon OS kernel; there is
  no kernel under a field payload.
- **Locale / iconv beyond naming.** `src/locale/` (36 files,
  459,817 B — the largest single tree after math: `iconv.c`, the
  `*_l` locale objects, `langinfo`, collation), and with it the
  wide/multibyte surface: `src/multibyte/`, the `wcs*`/`wmem*`
  half of `src/string/`, `src/ctype/`'s wide tables and `isw*` /
  `tow*` functions. The "C"-locale byte ctype surface above is
  what is ported; no locale is faked.
- **The per-arch assembly trees.** `arch/` (434 files, 571,029 B)
  in full — `aarch64`, `arm`, `generic`, `i386`, `loongarch64`,
  `m68k`, `microblaze`, `mips`, `mips64`, `mipsn32`, `or1k`,
  `powerpc`, `powerpc64`, `riscv32`, `riscv64`, `s390x`, `sh`,
  `x32`, `x86_64` — plus `crt/` (33 files: `crt1.o`/`Scrt1.o`/
  `rcrt1.o` start files and per-arch `crt_arch.h`), and the
  per-arch string/math assembly named in Replaced. Omitted, not
  replaced by a variant picker: field dispatch is by address.
- **The rest of the surface, by directory:** `src/stdlib/` beyond
  nothing (the `strto*`/`atoi` parsers ride on null-terminated
  input and are superseded by the payload model — parse from a
  resolved payload with Python), `src/complex/`, `src/crypt/`,
  `src/regex/`, `src/search/`, `src/env/`, `src/errno/` +
  `strerror`, `src/exit/`, `src/fenv/` (the floating-point
  *environment* is host state; the pure functions are ported
  above), `src/legacy/`, `src/linux/`, `src/prng/` (host-entropy
  interfaces), `src/temp/`, `src/termios/`, `src/conf/`,
  `src/internal/` (the libc's own plumbing: `libc.h`, lock and
  atomics headers, `syscall` numbers per arch).
- **Math beyond the named subset.** The rest of `src/math/`
  (550,416 B tree incl. per-arch `aarch64/`/`arm/`/`i386/`/
  `x86_64/` assembly and the `*f`/`*l` float/long-double families):
  the transcendental families (`exp`/`log`/`pow`, trig and inverse
  trig, hyperbolic, `erf`, `tgamma`/`lgamma`, Bessel), `fma`,
  `scalbn`/`ilogb`/`logb`, `nextafter` family, `remquo`,
  `exp2`/`log2`/`pow` and kin. Not faked with look-alikes; the
  ported subset is the list above and no other.
- **The clone's build/test apparatus** — `configure`, `Makefile`,
  `tools/`, `ldso/` linker scripts at the top level, `VERSION` /
  `WHATSNEW` release machinery. The field build has no build step.

## What is NOT claimed

The field layer's addressing, dispatch, waveform, coherence and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/checks/check_musl_field.py`). Payload residence
in Chris's actual field, and any run on his field computer or Field
OS, are not establishable here and are not claimed. **A Python
package is not a libc**: this build is not ABI-compatible with musl
(no `libc.so`, no C symbols, no syscalls, no dynamic linking), it
cannot run a C program, and it does not interoperate with stock
musl anywhere. The pure-Python computation here is the sandbox
stand-in for field execution, named as such.
