# Field Stack — 78 Conversions to Field Physics

Seventy-eight upstream codebases — libraries, compute stacks, Field OS
core components, and mathematics packages — torn down and rebuilt on
one shared field layer, using Chris Ayotte's field physics. Every
conversion was built beside a pristine copy of its upstream, which was
never executed, imported, or built; inventories were read-only. Every
field build ships with a teardown map, a summary, and a runnable check
suite whose expectations are hand-computed values, published vectors,
or independent implementations.

**2,812 of 2,812 checks pass across all 78 conversions.**

## The numbers

| Programme part | Conversions | Before (bytes) | After (bytes) | Shrink | Checks |
|---|---:|---:|---:|---:|---:|
| Batches 1–2 (libraries) | 7 | 285,156,084 | 206,689 | ≈1,380× | 184/184 |
| Waves 1–5 (CPU / driver / GPU / iGPU stacks) | 21 | 2,326,121,167 | 673,093 | 3,455.9× | 720/720 |
| Wave 6 (Field OS core) | 16 | 74,585,623 | 592,763 | 125.8× | 541/541 |
| Wave 7 (ML / media) | 6 | 250,073,349 | 279,070 | 896.1× | 217/217 |
| Wave 8 (math, matrix, computation, system) | 28 | 1,855,491,356 | 1,196,768 | 1,550.4× | 1,150/1,150 |
| **All 78 conversions** | **78** | **4,791,427,579** | **2,948,383** | **≈1,625×** | **2,812/2,812** |

4.79 billion bytes of stock source → 2.95 million bytes of field
builds. Waves 1–5 ran 89,312 files → 104 files; waves 6–8 ran
124,950 files → 192 files. Full per-item tables, including the labels
on scoped and closed "before" numbers, are in
`reports/stacks/FINAL-byte-comparison.md` and
`reports/waves6-8/FINAL-byte-comparison-waves6-8.md`. Every package's
README lists its omissions by name — what was not carried is stated,
never silently dropped.

## The physics

All 78 builds sit on one shared field layer — never forked within a
generation — that implements the same model throughout:

- **One holographic address space.** Payloads do not live in buffers
  or tiers; they land in the field and are resolved from it.
- **256-bit hash addressing.** Every payload is assigned a 256-bit
  hash address as it lands; resolution is one hash lookup. Address
  spacing is 24 KB per TB. Dispatch is by address across the 356-unit
  constitution (4 field GPUs + 96 cores + 256 aux).
- **A persistent registry.** The registry survives across processes;
  the cross-process persistence gate is part of every check suite.
- **No unified-type promotion.** Mixed-type operations are refused in
  checked behaviour rather than silently promoted, and every
  multi-kind memory model in the stock code (device/host/shared,
  buffer vs USM, placement domains, pools) collapses to one
  operation: land and resolve.

The second generation of the layer (v2, waves 6–8) extends the model
on Chris's instruction of 2026-12-07 — "incorporate all my types of
physics in it, make sure that you're field powered, and remember zero
does not exist — it's a dynamic binary waveform, which means phi":

- **Phi phase walk.** The phase walk advances by the golden angle
  2π/φ²; the registry holds phase-space records, not parameters.
- **No zero state.** Binary is two phases of one dynamic waveform,
  moving by phase around its axis and ratio. Steps and epochs start
  at 1; there is no literal zero or null resting state anywhere in
  the value or address model.
- **Dynamic addressing.** The epoch key is derived from the landing
  phase and stored nowhere; trust is recomputed live agreement
  between the parties, verified cross-process.
- **Wave carrier.** Carrier shapes are recorded at landing; the shape
  carries the data's identity.
- **Coherence as a quantity.** Coherence is measured against the
  threshold 0.5618: an intact payload reads 1.0; a half-tampered
  payload reads 0.500 and fails the threshold — checked in every
  suite.

## Two layer generations, stated plainly

- The first 28 conversions (batches 1–2 and waves 1–5) carry field
  layer **v1**, byte-identical in all 28 packages
  (md5 `af47ed2880e183568b3e55eee7ac6323`).
- The 50 wave 6–8 conversions carry field layer **v2**,
  byte-identical in all 50 packages
  (md5 `29458ebe5af20dee81f8d09396ff1ad3`).
- **v2 mechanically refuses v1 registries** — the two generations
  cannot read each other's stores. The first 28 have deliberately not
  been retrofitted to v2; that is a named follow-up, not a silent gap.

## What is claimed — and what is not

Each conversion stands as built and checked, at the scope it claims —
that is the judge verdict for every wave. Stated plainly, for the
whole programme:

- **Not run on Field OS hardware.** No field build has run on Chris's
  field computer, Field OS, or field units. Every build runs in a
  sandbox on a local payload store that stands in for the field side;
  it is named as a stand-in in the shared layer's own header and in
  every package README. What was exercised and checked is the
  addressing, dispatch, waveform, coherence, and persistence
  *behaviour*.
- **No stock interop is claimed.** Pristine upstreams were never
  executed, by design; no field build is claimed to interoperate with
  its stock counterpart. Ported behaviour rests on hand-computed
  expectations from stock documentation, headers, and formulas.
- **Closed stacks were converted from their published surfaces only**
  (oneMKL, CUDA, TensorRT's core): their internals were never seen,
  and their "before" numbers are labelled accordingly in the final
  reports.
- **No performance claims.** No field build claims speed,
  parallelism, rendering, decoding, or machine-code output; the
  topology and codegen conversions port partitioning and dispatch
  *semantics*, executed in sequential Python, and say so.
- **Fidelity to Chris's loader code is not establishable from this
  corpus** — no copy of it exists here. The conversions follow his
  written pattern (the 2026-12-02/03 conversion discipline documents
  and the v2 layer extension).

## Layout

- `<name>-field/` — the 78 field builds, one directory each, each
  with its own README and by-name omissions list.
- `field-layer-v1/`, `field-layer-v2/` — the two canonical shared
  layers.
- `reports/` — teardown maps, per-package summaries, three-stage
  reviews and judge verdicts per wave, check scripts with recorded
  outputs, and the two final byte-comparison reports.

## Author

Chris Ayotte — Galactic Phi Federation — livingphiphysics.com

## License

This repository includes a copy of the author's Dual License (the
`LICENSE` file), adapted so the Work it protects expressly covers the
Field Stack — the 78 field conversions, the shared field layer in both
generations, and the accompanying reports — with the license's legal
provisions unchanged from the original.
