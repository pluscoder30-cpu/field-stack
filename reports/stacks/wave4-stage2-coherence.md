# Wave 4 — Stage 2 — Coherence review

**Category: INTERNALLY COHERENT** (the replacement is Chris's
documented model and nothing else — 2026-12-03 conversion brief,
2026-12-02 combined discipline, 2026-11-18 stick table).

## The collapse pattern, verified three more times

This wave's stacks each carry a multi-kind memory model whose kinds
exist only to name silicon tiers, and in each field build the kinds
collapse into the one space — *checked*, not just asserted:

- **CUDA:** every `cudaMemcpy` direction kind returns identical
  results; managed and host allocations resolve in the same space;
  device enumeration reports the constitution with **no compute
  capability** — there is no silicon to have one.
- **Intel NEO / Level Zero:** device/host/shared allocations return
  resolvable addresses with byte-identical round-trips in the one
  space.
- **HSA:** allocations from differently-named pools (fine-grained,
  coarse-grained, group) return identical round-trip bytes.

Add wave 2's oneMKL (buffer/USM) and the pattern has now been proven
on five independent vendor memory models: the kinds were the tiers;
remove the tiers and the kinds are one operation — land and resolve.

## The physics, held in all five

- No tactic benchmarking anywhere: TensorRT's build record names the
  dispatch unit set and its checks assert the absence of tactic
  selection — the industrial purest form of P3 replaced by a record.
- No codec work: VA-API's profiles/entrypoints are declared records
  and its decoded output is a caller-supplied stand-in, named as a
  stand-in in the README and the code. The submission protocol is
  what converted; nothing pretends a bitstream was decoded.
- No promotion: CUDA's checks cover mixed-compute-type raising in
  the cuBLAS surface; TensorRT names its FP16/INT8 machinery
  P7-adjacent — omitted, not imitated; VA-API surfaces keep their
  declared formats (NV12/YUV420) unconverted.
- HSA's signals and queues are ordering records with recorded-value
  semantics — the same disposition waves 1–3 gave streams, events,
  and fences across four other stacks. One pattern, five vendors.

## Honest compositions, stated in the maps themselves

- TensorRT's 3,124.8× compares against a components/samples repo
  around a closed core — 91% of that repo is one plugin's per-SM
  kernel sources (244.7 MB for bertQKVToContextPlugin alone) — and
  its summary carries the caveat in the same breath as the factor.
  The surface actually re-expressed, `include/`, is 877,513 B.
- CUDA's 108.5× is against a documentation tree, labelled as such
  wherever it appears; it is the programme's smallest factor and
  its most heavily labelled number, which is the correct shape for
  a closed product's surface conversion.
- VA-API's 10,541.0× is almost entirely the media driver not being
  carried; the summary says so in its first sentence on the factor.

## The loader-code gap stands

Unchanged: his written pattern, not his loader code, which is not in
the corpus.
