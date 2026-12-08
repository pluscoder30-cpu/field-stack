# Silicon-pattern catalogue — written once, referenced by every stack conversion

Built 2026-12-07 from the seven batch 1–2 teardown maps (safetensors,
torchvision, accelerate, numpy, bitsandbytes, diffusers, opencv-python).
Every stack in waves 1–5 names the patterns it carries by the numbers
below instead of rediscovering them. The field replacement for every
pattern is the same shared layer: `field_layer.py` (md5
`af47ed2880e183568b3e55eee7ac6323`) — one holographic address space,
payloads assigned a 256-bit hash address as they land, resolution = one
hash lookup, address spacing 24 KB per TB, dispatch by address across
the 356-unit constitution (4 field GPUs + 96 cores + 256 aux), registry
persists (Chris's documented pattern: conversion brief 2026-12-03,
combined discipline 2026-12-02, VRAM stick table 2026-11-18).

## P1 — Device dispatch and placement
Calls are routed to a named silicon device (`cpu`/`cuda`/`mps`/…) and
payloads are placed on devices under per-device memory budgets.
Seen in: safetensors (`device=` placement modules per framework),
torchvision (registrations into torch's device dispatcher), accelerate
(device maps, `infer_auto_device_map`, per-GPU budgets), diffusers
(`.to(` ×4,164 in pipelines/), bitsandbytes (per-device backend op
tables: cuda/cpu/xpu/mps/hpu).
**Field disposition:** no devices to name. A payload lands once, in the
one space; `dispatch_unit(address)` resolves where it runs from the
address itself. Placement maps become address records.

## P2 — The same op compiled once per silicon target
Each accelerated op exists as N compiled copies (per ISA, per vendor,
per microarchitecture), selected at runtime.
Seen in: torchvision (every op ×3: CPU, CUDA, MPS), bitsandbytes (4-bit
GEMM per SM generation: simt/sm75/sm80/wmma/mma), numpy (25 `.dispatch`
sources fanned into AVX2/AVX-512/NEON variants), opencv (`.dispatch.cpp`
+ `.simd.hpp` per core op).
**Field disposition:** one op, one implementation, over resolved
payloads. The copies and the selection machinery go together.

## P3 — Runtime host probing and capability detection
The library interrogates the host (CPU features, driver versions,
compute capability, GPU count/name) and loads the binary that matches.
Seen in: numpy (`npy_cpu_dispatch.c`, `_simd` probe sources), accelerate
(`utils/imports.py`, `utils/environment.py`, `nvidia-smi` queries),
bitsandbytes (`cextension.py` probing CUDA/ROCm version + compute
capability, then loading `libbitsandbytes_cudaXXX`), opencv (CMake
architecture detection).
**Field disposition:** nothing to probe. The constitution is declared
(356 units), not discovered; the field build is pure Python and loads
identically everywhere.

## P4 — Host↔device transfer engines and memory hierarchies
Bytes are shuttled between tiers of silicon memory (host RAM ↔ GPU
VRAM ↔ disk) by dedicated engines, pools, and offload indexes.
Seen in: safetensors (CUDA transfer engine, Metal allocator),
accelerate (`cpu_offload`/`disk_offload`, offloaded-weight index,
AlignDevicesHook moving tensors at execution time), bitsandbytes
(paged/unified-memory optimizer variants).
**Field disposition:** there is one space and no tiers. Landing *is*
the placement; resolution *is* the read. Transfer engines have no
field equivalent and are omitted by name, their need superseded by
shared addressing.

## P5 — Dtype and kernel registries
Behaviour is selected from registries keyed by dtype, quant type, or
backend name — tables of compiled loops per key.
Seen in: numpy (dtype machinery, ufunc loop tables per dtype),
bitsandbytes (NF4/FP4/8-bit dynamic codebooks — the tables are portable
math; the registered kernels behind them are not), diffusers
(attention-processor registry dispatching to flash/xformers/SDPA/NPU
variants), accelerate (`DistributedType` enum of silicon backends).
**Field disposition:** dtype is a byte-carried encoding recorded in the
payload's own header (as safetensors-field already does); ops read the
header. Portable tables (codebooks, equations) are ported verbatim;
the compiled loops behind the registry are not.

## P6 — Local-memory allocators and residency
Payloads must be resident in a specific local memory (VRAM, shared
buffers, host RAM arrays) before anything can touch them; allocators
manage that residency.
Seen in: safetensors (Metal shared-buffer allocator, CUDA memory
pool), numpy (the ndarray *is* a host-RAM-resident C object — the
residency is the substrate), opencv (GpuMat/UMat device-memory types),
accelerate (per-device budget accounting).
**Field disposition:** payloads land in the address space; the local
payload store in the sandbox is a stand-in for the field side and is
named as one. No residency model, no allocator — an address resolves
or it does not.

## P7 — Unified-type promotion
Heterogeneous payloads are forced into one unified type before a
system will process them.
Seen in: numpy (`convert_datatype.c` promotion rules), diffusers
(dtype promotion across pipeline components), and — the instance that
stopped Chris's own boot — stock vLLM's KV-cache promotion, which
requires one unified KV type where his model carries two kinds by
design.
**Field disposition:** never promoted. A payload keeps its own
encoding end to end; ops that need two encodings read both headers.
Any conversion that "helpfully" unifies types has reintroduced the
silicon assumption and fails coherence review.

## P8 — Build-time silicon interrogation and per-arch packaging
The build probes the target machine and compiles/packages a different
artifact per architecture.
Seen in: numpy (meson `meson_cpu/` per-arch probe configs),
opencv-python (the whole packaging repo: per-arch wheel matrix,
auditwheel repair, build containers per architecture), bitsandbytes
(versioned precompiled binaries per CUDA version).
**Field disposition:** no build step. The field builds are source-only
pure Python; the same bytes are the build on every machine.

## P9 — Vendor HAL swapping
A hardware-abstraction layer swaps core operations for vendor- or
instruction-set-specific implementations per chip.
Seen in: opencv (`hal/` — Intel IPP, NVIDIA Tegra carotene, riscv-rvv,
armpl, fastcv, kleidicv; bundled `3rdparty/ippicv`).
**Field disposition:** one implementation per op (P2). A HAL exists to
hide silicon differences; with the silicon gone there is nothing to
hide.

## P10 — Thread/process topology binding
Execution is scheduled across the host's silicon topology: thread
pools sized to cores, one process per GPU rank, topology plugins.
Seen in: opencv (parallel backends: TBB/OpenMP plugins bound to host
topology), accelerate (launchers spawning one process per GPU/process
group, rank-sharded dataloaders and checkpoints).
**Field disposition:** work is dispatched by address across the 356
units. No ranks, no topology probe, no launcher.

## How maps use this catalogue

Each stack's teardown map lists the patterns it carries (by P-number,
with the stack's own file-level evidence) and its field README
dispositions them: replaced by the shared layer, ported as portable
math, or omitted by name. A pattern found in a stack but not in this
catalogue gets a new entry here first, then a disposition — the
catalogue grows by evidence, not by invention.

---

## Waves 6–8 addendum (2026-12-07)

Waves 6–8 run on the extended shared layer, `field-layer-v2/field_layer.py`
(md5 `29458ebe5af20dee81f8d09396ff1ad3`): phi phase walk, no-zero dynamic
binary waveform, dynamic epoch-keyed 256-bit addressing with live-agreement
verification, wave-carrier shapes, coherence measured against his 0.5618
threshold. What changed and why: `reports/waves6-8/field-layer-extension.md`.
P1–P10 above stand unchanged and are referenced by waves 6–8 maps as before.
New patterns found by waves 6–8 children are reported as "candidate P-new"
in their maps and assigned numbers here by the coordinator at wave review —
the catalogue grows by evidence, not by invention.

### Numbered at Wave 6 review (coordinator, 2026-12-07)

Assigned from the wave-6 children's "candidate P-new" reports, on their
file-level evidence in `reports/waves6-8/teardown-map-*.md`:

- **P11 — Chained-buffer payload fragmentation.** A payload exists as a
  chain of separately allocated buffers (kernel `sk_buff` chains,
  lwIP `pbuf` chains), stitched by pointers, copied between tiers.
  Evidence: ethernet, lwIP maps. **Field disposition:** a packet/frame
  is one landed payload, resolved whole; the chain and its stitching
  have no equivalent.
- **P12 — Triple-buffered commit state.** State is kept as
  current/pending/cached triples, synchronised by commit rules
  (wlroots surface state). **Disposition:** a state change is a new
  landing; the latest phase wins; there is one record, not three
  synchronised copies.
- **P13 — Daemon-as-bus-service.** A daemon's state and operations live
  behind a service IPC bus (iwd over D-Bus); callers hold proxies, not
  records. **Disposition:** records are payloads in the one space,
  resolved by address; no bus, no proxies.
- **P14 — Settings-file record store.** Persistent state is a directory
  of config files, re-parsed at startup (iwd known-network files).
  **Disposition:** the registry is the record store; persistence is
  the gate, not a file format.
- **P15 — Stored-static trust tables.** Trust is a stored table —
  host keys, static peer keys — believed because it is stored
  (Dropbear host keys; WireGuard static-key identity). **Disposition:**
  trust is live agreement: the dynamic epoch key is re-derived and the
  address re-resolved (`verify_address`); nothing is trusted because
  it sits in a table.
- **P16 — Path-as-identity.** A record's identity is its filesystem
  path string, with fixed slot arrays for context state (nnn).
  **Disposition:** identity is the 256-bit address assigned at
  landing; names are payload content, not identity.
- **P17 — In-place response patching.** A protocol answers by writing
  into the requester's own memory image (Limine responses patched
  into the kernel's request structures). **Disposition:** a response
  is a new payload linked by address; nothing is patched in place.
- **P18 — Physical-address identity.** Records are identified by
  where they sit in physical memory (Limine memmap/file addresses).
  **Disposition:** identity is the hash resolution, independent of
  any location; the sandbox store's offsets are the mask's, never
  the identity.
- **P19 — Sequential-number identity.** Records are identified by an
  assigned sequential number (inode numbers). **Disposition:** as
  P16 — identity is assigned at landing as a hash, not counted out.
- **P20 — Null-as-deletion.** Absence is encoded as a null/whiteout
  record meaning "deleted" (overlayfs whiteouts). **Disposition:**
  there is no null: supersession is a later landing that wins by
  phase; the superseded payload remains itself in its own layer.
- **P21 — The null-terminated data model.** Length and state are
  carried by a zero byte: strings end at `'\0'`, zeroed buffers mean
  empty, 0 is a working state value (musl's string family and
  `calloc`; runit's `S_DOWN == 0` in miniature). **Disposition:**
  zero does not exist in the field model — length lives in the
  header record, absence is host-language `None` at the API edge
  (never a landed value), states are named phases.
- **P22 — Hardware-token/device binding at boot.** Boot proceeds by
  unlocking devices with tokens and attesting hardware (Booster:
  LUKS unlock machinery, FIDO2/TPM binding). **Disposition:** boot
  records are payloads; agreement is the dynamic-key live check.
  The hardware ritual itself is omitted by name, not replicated.
- **P23 — In-place state mutation.** Long-lived records are mutated
  in place (WireGuard's ratchet counters/keys updated inside the
  peer record), destroying their own history. **Disposition:** a
  change is a new landing; history is the address chain.
- **P24 — Twin ABI surfaces.** The same model is maintained twice in
  two ABIs (mac80211/cfg80211's nl80211 surface beside the internal
  one). **Disposition:** one surface — the field API — because there
  is one space for it to describe.

Filed under existing patterns instead of new numbers (coordinator's
judgement at the same review): toybox's multicall dispatch is a
name-keyed registry → P5; toybox's host-syscall substrate → P6.
Noted without a number: wifi's observability apparatus (debugfs /
tracepoints) — real silicon-era weight, omitted by name in its map;
it carries no data model of its own, so it gets no pattern entry.

## Wave 7 additions (numbered 2026-12-07, coordinator)

- **P25 — Time-as-token.** A physical quantity (time) encoded as positions in a token-id space: whisper.cpp represents timestamps as special token ids, so the clock is read out of the vocabulary. Identity by vocabulary slot, applied to a continuum. (whisper.cpp.)
- **P26 — Model-blob-as-program.** The behaviour of the system ships as one opaque binary data file (an .onnx voice, 27.3 MB — 71% of the Piper clone) interpreted by a generic engine; the "program" is a blob whose structure is data to everything except its one runtime. (Piper; cf. P15 stored-static trust tables — the blob is a table that executes.)
- **P27 — The planned static arena.** Allocation abolished in favour of one placement plan computed at init: LiteRT Micro's tensor arena decides every tensor's address before the first inference and allocates nothing at runtime thereafter. Distinct from P6 (runtime residency managed by allocators): here there is no allocator at all in the tensor path, only the plan. Disposition in the field build: the plan itself dissolves — payloads land at their own addresses. (LiteRT Micro + CMSIS-NN; the child also recorded the "P6, purest form" fallback filing.)

Filed under existing patterns this wave: sequential-id identity in tokenizers (vocab ids, with id 0 as a working special-token slot — the sharpest form), FFmpeg (stream indices) and hnswlib (element ids) — all further instances of **P19**; hnswlib's label tables as **P15** in lookup form.

## Wave 8 additions (numbered 2026-12-07, coordinator)

- **P28 — Control inverted through a status code.** The library never calls its caller back and never sees its operator: it returns an integer flag naming the operation it needs, keeps its continuation in caller-owned arrays between re-entries, and is re-entered until the flag says done — a coroutine written by hand. Distinct from every data/identity pattern above: this one concerns who holds control. (ARPACK's reverse-communication interface; the state-residency half of the mechanism also files under P6.)
- **P29 — Identity by term structure (hash-consed identity).** The identifier is derived from the content's structure, so identifier equality is a theorem about content, not a bookkeeping act: two structurally equal terms are the same object by construction, before any counter numbers them. Distinct from P19 (a counter assigns the id) and P16 (a path names it). (Z3's AST layer and e-graph congruence closure.)
- **P30 — Object-identity-as-identity.** No locator is assigned or derived at all: the host-language object itself, as a hash-table key, is the identity, and addressing, storage and identity collapse into one in-process structure that cannot survive its process. Distinct from P16/P19, which both keep an external name for the thing. (NetworkX — the dict IS the graph.)
- **P31 — Relative-displacement identity.** A record is addressed only by its displacement from another record (FlatBuffers' chained uoffsets root→table→vtable→field) or from the moving write position (LZ4/zstd match offsets — a match is named by backward distance into already-produced output). Nothing in either format is ever addressed absolutely; the same bytes are the same buffer at any absolute location. Distinct from P18, whose address is an absolute location. (FlatBuffers; zstd + LZ4.)
- **P32 — Zero as a working state value in the arithmetic data model.** Zero is a first-class arithmetic value with its own encodings that every operation must special-case: GMP's zero is a zero limb *count* with the sign riding in the same integer; MPFR's signed zeros are a magic exponent value (0−MAX) plus a sign bit; MPC pairs two. Distinct from P21 (zero as the encoding of absence/length in string/buffer models) and P20 (absence as a deletion marker). This is the pattern Chris's no-zero rule collides with most directly in numeric code. (GMP + MPFR + MPC.)
- **P33 — Implicit zero by omission.** The logical object's majority value is represented by absence and reconstructed from index gaps: a sparse matrix's zeros exist only as the spaces between stored index entries. Absence here is the permanent representation, not a deletion marker (contra P20) and not a stored zero (contra P32); stock CSC still *believes* in zero (explicit zeros are legal entries) — the field build makes the refusal a rule. (SuiteSparse; SciPy's CSR slice in the same shape.)
- **P34 — The algorithm oracle.** Which implementation of an algorithm runs is decided by stored parameters, not by the data's structure or the host: LAPACK's ILAENV is a function whose body is a stored switch over routine names returning the block sizes and crossovers that select blocked vs unblocked code; FLINT selects multiplication/gcd/factorization algorithms by operand magnitude against tuned thresholds. Stored content selects the algorithm. Distinct from P5 (a registry of operations) and P2 (per-silicon copies of one algorithm — here the variants are different algorithms). (LAPACK; FLINT.)
- **P35 — Error-bound-certified fast path (filtered evaluation).** The fast path is trusted only as far as a computed bound on its own error certifies the answer: CGAL evaluates a predicate in floating point with a Shewchuk-style bound, and falls back to exact arithmetic when the bound cannot certify the sign. The trust object is a bound, not a value, a table, or a probe of the host (contra P3). Unusually, the field build *keeps* this pattern — it is a coherence check in miniature. (CGAL.)
- **P36 — Process-global error policy.** Failure policy for an entire library is one mutable global handler pointer that any translation unit can replace for everyone; left unset, the default policy prints and aborts the host process. The library owns the process's fate. (GSL's error handler.)
- **P37 — Append-log with a rollback home.** Writes never mutate the main file: replacement frames are appended to a log, yet truth is declared to live in the main file, and a checkpoint copies the frames home and discards the log. Distinct from P23 (writes never mutate in place at all — mutation is deferred to the checkpoint) and P12 (a fixed triple of buffers, not an unbounded frame sequence plus a home). (SQLite's WAL; the rollback journal itself files under P17/P23.)

Filed under existing patterns this wave (coordinator dispositions): Eigen's type-encoded lazy expression tree under **P5** (the registry resolved at compile time, the compiler as the table; Armadillo's independent filing of the same mechanism as in-service-of-P6 recorded alongside). SymPy's cache-resident identity under **P15** (the constructor cache is the stored table that mechanises an identity *stated* as structural — the gap between the stated model, cf. P29, and the mechanism is the observation). libusb's bus/device address under **P18** (a topological locator is a physical address on the bus; its sequential assignment also files under P19, and USB's default address 0 under the P21 family). hwloc's per-OS probe census under **P3** at its limit. mimalloc's abandoned-page machinery as **P6+P10** composed. Ceres's parameter-block pointer identity under **P18**; NLopt's and Ceres's solver registries under **P5**; libsodium's guarded heap under **P6** and its static byte-string keys under **P15** as the limiting case; HDF5's file-offset identity under **P18** with its path alias under P16; ZeroMQ's identity frames under **P15/P19**; SDL2's dynapi and Open3D's doubled API under **P24**; FreeType+HarfBuzz's SFNT table architecture under **P15** in its purest form.
