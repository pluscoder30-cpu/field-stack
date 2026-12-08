# Summary — FlatBuffers field teardown (wave 8)

Source: `https://github.com/google/flatbuffers` (shallow clone
`--depth 1` into `flatbuffers/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`5eb190f00005b8dd1aa4f7ab2db9f01a39e3c76d`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `flatbuffers/` (working tree excl. `.git`) | 13,588,837 | 1,938 |
| Field build `flatbuffers-field/` | 43,720 | 4 |

Shrink factor: **310.8×** — stated plainly: most of the clone is
not the format. The format's rules fit in one internals document;
the rest is flatc (1,600,859 B of parser + per-language code
generators), the same runtime reimplemented in 13+ languages
(~1.9 MB), reflection and gRPC machinery, and 7,865,722 B of tests.
The field build is the format itself — a hand builder and a
zero-copy reader — on the field layer.

## Replaced

- Backwards builder machinery in a growable host buffer
  (`flatbuffer_builder.h`, `python/flatbuffers/builder.py`) → a
  forward byte-by-byte builder computing the documented layout:
  root uoffset, vtable, alignment padding, signed soffset, inline
  scalars, length-prefixed offset children.
- Generated per-schema, per-language accessors → one generic
  `ZeroCopyTable` reader: vtable lookup at access time, in-place
  reads, memoryviews for strings/vectors, documented defaults for
  absent fields. Zero-copy is *proven by mutation* in the checks,
  not asserted.
- The buffer as a contiguous host-RAM block found by a caller-held
  pointer (P6) → the buffer as a landed payload, found by its
  dynamic 256-bit field address from any process.
- Absence encoded as 0 (vtable entry, union NONE, NUL terminator —
  P21) → kept inside the wire bytes (byte-exactness requires it),
  while the field side carries field presence explicitly on the
  dynamic binary waveform, where zero does not exist.
- **The contrast, precisely:** stock zero-copy reads data *where
  it lies* — a chain of relative displacements inside one resident
  block whose location the format never names. The field model
  reads data *where it landed* — the payload's identity is the
  address assigned at landing, resolution is one hash lookup with
  live-agreement verification, and the in-place wire reading then
  runs over the resolved payload. Displacements address within a
  buffer; field addresses address the buffer itself.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

flatc's full grammar and codegen census (`src/`, 1,600,859 B —
IDL parser 169,444 B plus ~20 language generators); the
per-language runtime census (Python, Java, Rust, Swift, Dart,
Kotlin, Go, C#, PHP, Lua, TypeScript, Nim, Lobster, and the C++
headers beyond the format rules); the verifier (13,516 B header
plus counterparts) beyond the reader's documented vtable-size
guard; the reflection machinery beyond the slice (reflection.cpp
31,608 B, reflection_generated.h 59,052 B, minireflect 13,780 B);
FlexBuffers whole (68,292 B header + 44,454 B Python); unions,
nested tables and the general type system beyond the slice; gRPC
bindings (379,611 B); test corpora (7,865,722 B) and samples.
Full list with sizes in `flatbuffers-field/README.md`.

## Checks — 35/35 PASS

`reports/waves6-8/checks/check_flatbuffers_field.py` — pure stdlib
+ `flatbuffers_field` only (never the pristine clone). Covers:
the Sample buffer **byte-exact against a 56-byte literal
hand-computed from the published format rules** (root uoffset 16,
vtable 10/16/[4,8,12], 2 padding bytes, soffset 12, uoffsets 8 and
12, string length+NUL, vector length+elements — each also checked
region by region); the **internals document's own worked encoding
example reproduced byte-exact** (Monster subset: vtable 16/22/
[4,0,20,16,0,0], Vec3 floats, hp 50, "fred") with absent-field
defaults read back (mana 150, color 2, inventory None); zero-copy
proven operationally (string/vector accessors return memoryviews
whose `.obj` is the caller's bytearray; mutating hp, the string,
and a vector element in place changes subsequent reads);
out-of-range vector access raising; the waveform presence
round-trip, no-zero-phase, and `phase_at(0)` raising; dynamic
addressing (identical buffer lands at a new address, both resolve
to the identical bytes), live agreement, dispatch inside the 356,
coherence 1.0 vs the 0.5618 threshold; and the **cross-process
persistence gate** (a child process resolves the buffer address
and reads the sample back, with live agreement and presence bits).

Correction on the record: none needed — the first full run passed
35/35, with both byte-exact literals derived before the builder's
output was compared against them.

## Candidate pattern

**Candidate P-new — relative-displacement identity:** a record's
address is its displacement from another record, chained (root
uoffset → table → soffset back → vtable entry → forward uoffset).
One-line argument: the same bytes are the same buffer at any
absolute location, so identity is neither absolute location (P18),
path (P16), nor number (P19) — it is the displacement chain
itself. Fallback filing stated in the map: P18, as its relative
form. Filed alongside firm instances of P6 (the resident host
block), P21 (zero-as-absent/NONE/NUL), P2 in language form (the
runtime census), P5 (flatc's generator registry), and P15
(reflection's stored schema).

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,720 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no claim that stock flatc/builders emit these
exact bytes for these schemas (the format document itself grants
writers ordering freedom — this builder follows the worked
example's order); no performance claim (stock speed is compiled
generated accessors over resident memory; this port is pure Python
checked at 56-byte scale); no verifier-grade safety for untrusted
buffers beyond the documented vtable-size guard.
