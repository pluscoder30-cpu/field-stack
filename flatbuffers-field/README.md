# FlatBuffers — field conversion

Google's zero-copy serialization format, with its compiler and its
per-language runtime census removed, and the wire format itself
ported by hand onto Chris Ayotte's field layer: the buffer is built
byte-by-byte per the published format and read back in place,
zero-copy, and the finished buffer lands as a payload in one
holographic address space, resolved by its dynamic 256-bit field
address (see `flatbuffers_field/field_layer.py` for the pattern
sources in his own documents: the stock-engine conversion brief and
the combined discipline, 2026-12-02/03, and the holographic VRAM
stick table, 2026-11-18; the layer here is v2 — phi phase walk,
dynamic binary waveform, dynamic epoch-keyed addressing, coherence
vs 0.5618).

## Honest starting point

FlatBuffers' core is a *format*, not a library: scalars aligned to
their own size, little-endian; a table that starts with a signed
offset back to its vtable; a vtable of uint16 field offsets (0 =
absent); strings and vectors held by forward unsigned offsets to a
uint32 length plus data (strings NUL-terminated). Everything else
in the 13,588,837-byte clone exists to produce or consume that
format at scale: `flatc` (an IDL parser — `src/idl_parser.cpp`
alone is 169,444 B — plus one code generator per target language),
a hand-written runtime reimplemented per language (C++, Python,
Java, Go, Rust, Swift, Dart, Kotlin, C#, PHP, Lua, TypeScript, Nim,
Lobster…), a verifier, a reflection system whose schema is itself a
FlatBuffer, gRPC bindings, and 7,865,722 B of tests. The format
rules fit in one internals document — including a complete worked
encoding example, which this conversion reproduces byte-for-byte.

## What is ported (for real)

- **A byte-by-byte builder** (`build_table_buffer`) for one-table
  buffers, computing the layout from the format rules: root
  uoffset, vtable (size, object size, per-field offsets, 0 for
  absent), alignment padding, the table's signed soffset, inline
  scalars, and offset children (strings with NUL termination and
  padding, vectors with length prefix). Two fixtures:
  - the hand schema `table Sample { hp: int (id: 0); name: string
    (id: 1); scores: [int] (id: 2); }` with values hp=300,
    name="Phi", scores=[10,20,30] — a 56-byte buffer whose every
    byte is hand-computed in the check script from the rules;
  - the internals document's own worked example (Monster subset
    { pos:{1,2,3}, name:"fred", hp:50 }) — the builder's output is
    byte-exact against the document's published layout, including
    its vtable (16, 22, entries 4, 0, 20, 16, 0, 0) and its absent
    fields.
- **A zero-copy reader** (`ZeroCopyTable`): fields are resolved
  through the vtable at access time and read in place from a
  memoryview of the caller's buffer — no unpacking pass, no object
  graph. String and vector accessors return memoryviews onto the
  same buffer. The checks prove this operationally: mutate the
  underlying bytearray and the next read returns the mutated value.
- **The field landing**: a finished buffer is one landed payload;
  the schema text is a second payload; the field-presence bits ride
  the dynamic binary waveform as a phase track. Reading resolves
  the payload by address (live agreement re-derived, not trusted
  from storage) and runs the zero-copy reader over the resolved
  bytes.

## The contrast, stated precisely

Stock zero-copy reads data **where it lies**: identity inside the
system is a chain of relative displacements — root uoffset →
table → soffset back to the vtable → vtable entry → forward
uoffset to the string/vector — and the whole chain only means
anything inside one contiguous block of host memory, resident at
some address the format itself never names. The block's location
is the entire addressing story, and it is told by the caller's
pointer, outside the format.

The field model reads data **where it landed**: the buffer as a
whole has an identity — the dynamic 256-bit address assigned at
landing, over an epoch key derived from the landing phase — and
any process resolves it by that address, with trust recomputed
live (`verify_address`) rather than read from a stored table.
Relative offsets still address *inside* the buffer (the wire
format is the wire format, and it is kept byte-exact); field
addresses address *the buffer itself*, in the one space. The two
addressing stories compose instead of competing: displacement
within a payload, hash resolution between payloads.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `flatc` + builder APIs constructing buffers backwards in a growable host buffer (`include/flatbuffers/flatbuffer_builder.h`, 63,212 B; `python/flatbuffers/builder.py`, 25,059 B) | `build_table_buffer`: the same layout rules computed forward, byte-by-byte, in pure Python — the format, without the compiler or a builder object resident in host memory |
| Generated table accessors (per language, per schema) reading via `GetField`/`GetPointer` over a raw pointer | `ZeroCopyTable`: one generic vtable reader — field id in, in-place read out; defaults returned for absent (0 or out-of-range) vtable entries, the documented rule |
| The buffer as a contiguous host-RAM block whose address is a caller-held pointer (P6) | The buffer as a landed payload: identity is the 256-bit address assigned at landing; resolution is one hash lookup; the sandbox's local payload store is the named stand-in for the field side |
| Absence/defaults encoded as a 0 vtable entry, union `NONE` = 0, strings terminated by a 0 byte (P21) | Kept *inside the wire bytes* (byte-exactness requires them — they are the format), but the field side carries presence explicitly: the presence bits ride the dynamic binary waveform as phases, where zero does not exist |
| The same builder/reader surface reimplemented once per language (P2 in language form) | One implementation, pure Python stdlib, over resolved payloads |

## Omitted by name (no silent skips)

- **flatc's full grammar and codegen census** — `src/` (56 files,
  1,600,859 B): the IDL parser (`idl_parser.cpp`, 169,444 B), the
  flatc driver (`flatc.cpp`, 48,068 B), and the per-language
  generators (C++, C#, Dart, Go, Java, Kotlin/KMP, Lobster, Lua,
  Nim, PHP, Python, Rust, Swift, TypeScript, gRPC, JSON-schema,
  binary and text emitters). The hand schema here is defined in
  code, not parsed; no code is generated — the reader is generic.
- **The per-language runtime census** — Python (28 files,
  147,489 B), Java (39 files, 326,262 B), Rust (42 files,
  429,733 B), Swift (70 files, 266,618 B), Dart (29 files,
  311,010 B), Kotlin (39 files, 376,780 B), Go (9 files,
  51,045 B), C#/.NET (12 files, 133,050 B), PHP (5 files,
  42,437 B), Lua (9 files, 29,076 B), TypeScript (19 files,
  72,594 B), Nim (6 files, 13,369 B), Lobster (1 file, 11,158 B),
  and the C++ headers in `include/` (37 files, 487,369 B) beyond
  the format rules they document. One runtime — this one — is
  ported; the census is not.
- **The verifier** — `include/flatbuffers/verifier.h` (13,516 B)
  and its per-language counterparts: bounds/depth verification of
  untrusted buffers beyond this slice. The reader here applies the
  documented vtable-size guard for absent fields; full verification
  of hostile buffers is not carried.
- **The reflection machinery beyond the slice** —
  `reflection/` (3 files, 4,981 B), `src/reflection.cpp`
  (31,608 B), `include/flatbuffers/reflection_generated.h`
  (59,052 B), `minireflect.h` (13,780 B): schema-as-data,
  runtime introspection, JSON conversion via reflection, the
  binary annotator. Not carried; the schema here travels as a
  plain text payload beside the buffer.
- **FlexBuffers** — the schema-less sibling format
  (`include/flatbuffers/flexbuffers.h`, 68,292 B;
  `python/flatbuffers/flexbuffers.py`, 44,454 B): a different
  encoding (built front-to-back, root at the end), not a subset of
  this slice. Omitted whole.
- **Structs as a general mechanism, unions, nested tables,
  64-bit/vector-of-tables types, defaults beyond the documented
  worked example's** — the slice is one table with a scalar, a
  string, and a scalar vector, plus the document's inline Vec3
  struct in the worked example. The general type system is named
  here, not silently skipped.
- **gRPC bindings** (`grpc/`, 79 files, 379,611 B), **the test
  corpora** (`tests/`, 1,204 files, 7,865,722 B — including the
  goldens), **samples** (42 files, 182,805 B), **benchmarks**,
  and the Bazel/CMake/Android packaging apparatus (P8): none of it
  is part of the ported surface; the field build carries its own
  checks (see `../reports/waves6-8/checks/check_flatbuffers_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. Byte-exactness is claimed against two things only, both
stated: the hand computation from the published format rules for
the Sample fixture, and the internals document's worked encoding
example for the Monster fixture. No claim is made that stock
`flatc`/builders emit these exact bytes for these schemas — the
format document itself notes that field/child ordering is a
writer's freedom and different valid encodings exist; this
builder's order follows the document's worked example. No
performance claim is made: stock FlatBuffers' speed comes from
compiled generated accessors over resident memory, and this port
is pure Python checked at 56-byte scale.
