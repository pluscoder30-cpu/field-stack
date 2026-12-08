# Teardown map — FlatBuffers (pristine clone, read-only inventory)

Clone source: `https://github.com/google/flatbuffers` (shallow clone, `--depth 1`)
Clone: `flatbuffers/` — 13,588,837 bytes / 1,938 files (working tree excl. `.git`).
HEAD: `5eb190f00005b8dd1aa4f7ab2db9f01a39e3c76d`. Read-only only —
never executed, imported, or built. (An execution-risk notice fired
on the clone result; work proceeded read-only on Chris's recorded
authorization, as in waves 1–7.)

## What the upstream is made of

FlatBuffers is three things wearing one name: a **wire format**
(scalars aligned to their size, little-endian; tables reached
through vtables of uint16 field offsets; strings/vectors reached by
forward uoffsets to a length-prefixed body), a **compiler** (flatc:
IDL parser + one code generator per language), and a **runtime
census** (the builder/accessor surface hand-reimplemented in every
target language). The format's rules — the only part this
conversion ports — are documented in `docs/source/internals.md`,
which also publishes a complete worked encoding example used here
as the byte-exact yardstick.

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `docs/source/internals.md` — the format itself: uoffset/soffset/voffset rules, vtable layout, alignment, the worked Monster encoding example | (docs 37 files, 321,609 B total) | — | The portable core: pure layout rules, no silicon. This is what is ported |
| `src/` — flatc: `idl_parser.cpp` (169,444 B), `flatc.cpp` (48,068 B), `reflection.cpp` (31,608 B), ~20 `idl_gen_*` per-language generators | 56 files, 1,600,859 B | P5, P8 | Behaviour selected from a registry of language generators; the compiler is a native binary built per platform |
| `include/flatbuffers/` — C++ runtime headers: `flatbuffer_builder.h` (63,212 B, buffers built backwards in a growable host buffer), `flexbuffers.h` (68,292 B), `reflection_generated.h` (59,052 B), `verifier.h` (13,516 B), `minireflect.h` (13,780 B), `flatbuffers.h` (10,995 B) | 37 files, 487,369 B | P6, P21 | The buffer is a contiguous host-RAM block; access is pointer arithmetic over resident memory; absence is a 0 vtable entry |
| Per-language runtimes — rust (429,733 B), kotlin (376,780 B), java (326,262 B), dart (311,010 B), swift (266,618 B), python (147,489 B; `builder.py` 25,059 B, `flexbuffers.py` 44,454 B), net (133,050 B), go (51,045 B), php (42,437 B), lua (29,076 B), ts (72,594 B), nim (13,369 B), lobster (11,158 B) | ~1,900,000 B across 13+ trees | P2 (language form) | The same builder/reader surface, reimplemented once per language/runtime — the op-per-target pattern with languages as the targets |
| `reflection/` + reflection schema machinery | 3 files, 4,981 B (+ the src/include entries above) | P15 | Schema-as-data: a stored schema buffer is believed and walked to interpret other buffers — a stored-static table in serialized form |
| `grpc/` — per-language gRPC bindings over the format | 79 files, 379,611 B | P1-adjacent | The format bound to a transport stack per language |
| `tests/` (incl. goldens), `samples/`, `benchmarks/`, Bazel/CMake/Android packaging | tests alone: 1,204 files, 7,865,722 B | P8 | Verification corpora and per-platform build apparatus; most of the clone's bytes |

## Where the silicon assumptions live

- **The buffer is host memory (P6).** Zero-copy's whole premise is
  residency: the serialized bytes must sit in one contiguous block
  of RAM (or a memory-mapped file) and every read is pointer
  arithmetic from a base pointer the *caller* holds. The format
  never names where the block is; location is out-of-band, held by
  the process. Move the block and every internal offset still works
  — but nothing outside the block can find the block.
- **Identity is relative displacement (candidate P-new, below).**
  A field is found by a chain of displacements: the root uoffset,
  the table's signed soffset *back* to the vtable, the vtable
  entry's offset into the table, a field's forward uoffset to its
  string/vector. No record in a buffer has any name or address of
  its own; it is exactly "this far from that".
- **Zero is a working value (P21).** A vtable entry of 0 means
  "field absent, use the default"; the union tag `NONE` is 0;
  strings are terminated by a 0 byte; builders omit fields equal
  to their default (which is why the worked example's mana, with
  default 150, simply isn't there). Absence, default, and
  termination are all encoded as zero — the null-terminated data
  model in serialization form.
- **The runtime surface is copied per target (P2, language form).**
  There is no single FlatBuffers reader; there are thirteen-plus,
  one per language, plus generated accessors per schema per
  language. The copies are source, not binaries, but the pattern —
  the same op maintained once per target, selected by which target
  you are — is the catalogue's P2 with languages as silicon.
- **Generator registry (P5).** flatc dispatches to one of ~20
  registered `idl_gen_*` backends by target name.
- **Stored schema as interpreter (P15).** Reflection walks a
  stored `.bfbs` schema buffer to read data buffers generically —
  trust and meaning come from a table that is stored, in the same
  spirit as P15's stored-static tables.

P1/P3/P4/P9/P10 do not appear in the format itself (no devices, no
host probing, no memory tiers — the single RAM block is the whole
world, which is precisely P6's purest form).

## Candidate P-new — relative-displacement identity

**Claim:** FlatBuffers carries a pattern the catalogue does not
yet name: a record's identity/address is its *displacement from
another record* — offsets that are only meaningful relative to the
slot that stores them, chained (root → table → vtable → field →
child). **Argument for distinctness:** P18 (physical-address
identity) identifies a record by where it sits absolutely;
P16 by a path string; P19 by a sequential number. A FlatBuffers
record is identified by none of those — the identical bytes are
the identical buffer at *any* absolute location, so location is
simultaneously irrelevant (between buffers) and total (within
one). The identity is the displacement chain itself. **Fallback
filing:** P18 — if the coordinator judges displacement a form of
location-as-identity, file it there as the relative form; the
evidence is the same either way.

**Field disposition (as built):** displacement is kept *inside*
the payload, where it belongs to the wire format and is byte-exact;
identity *between* payloads is the dynamic 256-bit field address,
which no displacement can express. The composition is the point:
offsets address within a buffer, field addresses address the
buffer.

## What the field build does instead

`flatbuffers-field/` (43,720 B / 4 files): the format rules ported
as a forward byte-by-byte builder for a hand-defined one-table
schema (scalar, string, vector), verified byte-exact against a
hand computation from the rules and against the internals
document's own worked example; a generic zero-copy reader that
resolves fields through the vtable at access time and returns
memoryviews onto the caller's buffer (zero-copy proven by mutation
in the checks); and the landing of the finished buffer, its schema
text, and its field-presence bits (on the dynamic binary waveform)
as payloads in the field address space — presence carried as
phases, because on the field side zero does not exist, even though
the wire bytes keep their 0 entries: they are the format.

## Scope boundary, stated plainly

Ported: the one-table slice of the wire format (inline scalars
incl. one inline struct in the worked example, strings, scalar
vectors, vtables, absent fields/defaults). Omitted by name: flatc's
grammar/codegen census, the per-language runtime census, the
verifier, reflection beyond the slice, FlexBuffers, unions/nested
tables/the general type system, gRPC, tests/samples/packaging —
full list with sizes in `flatbuffers-field/README.md`.
