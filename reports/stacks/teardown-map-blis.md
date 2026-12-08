# Teardown map — BLIS (pristine clone, read-only inventory) — WAVE 2 DELTA

Clone source: `https://github.com/flame/blis` (shallow clone, `--depth 1`)
Clone: `blis/` — 38,488,633 bytes / 2,354 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

**This is a delta map, not a fresh BLAS conversion.** BLIS is a second
framework for the same BLAS mathematics OpenBLAS was converted for in
wave 1 (`reports/stacks/teardown-map-openblas.md`,
`openblas-field/`). The BLAS surface itself — Level 1/2/3 routines,
float64/float32, dtype in the payload header, no promotion — is
identical and already converted. This map inventories what BLIS
carries, dispositions its silicon apparatus by pattern, and then
states explicitly (§Delta) what BLIS adds on top of that surface and
what is the same surface under new names.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `kernels/` — per-family kernel sets: `zen/` 4,438,122 B, `haswell/` 3,149,204 B, `armv8a/`, `armsve/`, `sifive_rvv/` 422,819 B, `knl/`, `penryn/`, `power7/9/10/`, `skx/`, `zen2/`, `zen3/` (a 71-byte placeholder), `bulldozer/`, `piledriver/`, `sandybridge/`, `bgq/`, `knc/`, `armv7a/`, `z15/`, `rvi/rviv/`, `generic/` (676 B, 1 file), `old/` | 10,066,250 B / 326 files | P2, P5, P9 | Every kernel (GEMM micro-kernels, pack kernels, level-1 kernels) exists once per named CPU family, in C with intrinsics/asm per family (`bli_kernels_zen.h`, `bli_kernels_haswell.h`, …), keyed also by dtype via the macro-generated typed families |
| `config/` — one directory per family (`zen`, `haswell`, `skx`, `cortexa53`, `a64fx`, `power9`, `sifive_rvv`, `generic`, `template`, … 46 entries) + `config_registry` | 731,823 B / 211 files | P3, P8 | Per-family build selection: each family directory carries its own kernel/config definitions; `configure` + the registry pick the family that matches the target silicon and build only that artifact |
| `frame/base/` — incl. `bli_arch.c`, `bli_cpuid.c` (runtime arch query: `bli_arch_query_id()`, `bli_cpuid_query_id()`, `bli_cpuid_is_haswell/skx/knl/…`), `bli_cntx.c` (the context: per-arch kernel function tables + block sizes), `bli_init.c`, `bli_gks.c`, `bli_malloc.c`/`bli_apool.c` (aligned allocation pools for packed buffers) | 673,216 B / 107 files | P3, P5, P6 | Runtime CPUID interrogation selects the arch; the context object is the registry that binds every op to that arch's kernels and cache block sizes; allocation pools manage residency of packed operands |
| `frame/thread/` + the threading half of `frame/3/` (`bli_thrcomm*.c` — pthreads/OpenMP/HPX/single variants, `bli_thread*.c`, `bli_thrinfo.c`, `bli_thread_range*.c`) | 252,184 B / 36 files (+ thrcomm/thread files inside `frame/3/`) | P10 | Thread pool and thread-communication objects bound to host core topology; `bli_thread_set_num_threads` / `bli_thread_get_num_threads`; work is slab/range-partitioned across host threads |
| Packing machinery — `frame/1m/packm/`, `frame/1/other/packv/`, `frame/3/bli_l3_sup_packm.*`, `bli_packm_*`/`bli_unpackm_*` throughout `frame/1m/` | inside `frame/` totals | P4, P6 | Operands are copied into packed, cache-blocked buffer layouts (with their own allocation from the pools above) before any micro-kernel touches them — BLIS's host-memory transfer engine, the analogue of OpenBLAS's GEMM pack/copy kernels |
| `frame/3/` (GEMM control trees `bli_gemm_cntl.c`, blocked variants `bli_gemm_blk_var1/2/3.c`, kernel variants), `frame/2/`, `frame/1/`, `frame/1d/`, `frame/1f/`, `frame/1m/`, `frame/0/` | 1,242,763 B / 129 files (`frame/3/` alone); `frame/` total 5,658,381 B / 1,012 files | P2, P5, P10 | The operation framework: each op layered as object API → typed API → control tree → blocked variant → per-family micro-kernel, with dtype/family selection at every layer |
| `frame/include/` — `blis.h` and the macro-definition headers (`bli_tapi_*`, `bli_oapi_*`, `bli_gentprot_macro_defs.h`, `bli_arch_config*.h`, `bli_type_defs.h` with `obj_t`) | 519,979 B / 68 files | P5 | The typed/object API surface is *macro-generated*: `INSERT_GENTPROT_BASIC( axpyv )`-style declarations fan one name out into `bli_s/d/c/z…` typed copies — a dtype registry expressed as a preprocessor fan-out |
| `frame/compat/` — the BLAS/CBLAS compatibility layer (`bla_*.c`, `cblas/`, `amd/`) | 1,692,481 B / 370 files | P5 | A whole second surface (classic BLAS + CBLAS names) implemented over the frame — proof the underlying surface is the same BLAS one; not a second mathematics |
| `ref_kernels/` — the portable reference kernels (`1/`, `1f/`, `1m/`, `3/`, `ind/`, `bli_cntx_ref.c`) | 264,596 B / 41 files | — | Portable C reference implementations of the kernels, written against the same cntx/packing machinery — the closest thing in the clone to hardware-free math, and still framed as *kernels to be replaced per family*, not as the surface itself |
| Rest: `docs/` 13,974,306 B / 104 files (over a third of the clone), `blastest/` 2,752,066 B, `test/` + `testsuite/`, `examples/`, `build/`, `sandbox/`, `vendor/`, `addon/` | remainder | P8 | Documentation, test harnesses and per-arch build scaffolding (`configure`, `Makefile`, `common.mk`) — not runtime surface |

## Patterns carried (catalogue numbers)

- **P2** — the same op compiled once per silicon target: the whole
  `kernels/<family>/` tree, plus the blocked-variant layers in
  `frame/3/`.
- **P3** — runtime host probing: `frame/base/bli_cpuid.c` /
  `bli_arch.c` (`bli_arch_query_id`, `bli_cpuid_is_*`), and the
  `configure`-time family selection in `config/`.
- **P5** — dtype/kernel registries: the `cntx_t` context (per-arch
  kernel tables), and the macro fan-out in `frame/include/` that
  generates the s/d/c/z typed API from one declaration.
- **P6** — local-memory allocators: `bli_malloc.c`, `bli_apool.c`
  aligned pools; operands must be packed into pool buffers before
  kernels run.
- **P8** — build-time silicon interrogation: `configure`, the
  `config/<family>/` directories and `config_registry` — one build
  artifact per family.
- **P9** — vendor HAL swapping: the family kernel sets *are* the HAL;
  the arch query swaps the whole set at init.
- **P10** — thread/process topology binding: `frame/thread/`,
  `bli_thrcomm_*` (pthreads/OpenMP/HPX backends),
  `bli_thread_set_num_threads`, thread-range partitioning in
  `frame/3/`.

P1/P4 appear in their CPU forms, as with OpenBLAS: the "device" is
the detected family (P3/P9 selection is the placement decision), and
packing (`packm`/`packv`) is the transfer engine into cache-resident
buffers (counted under `frame/` above). **No P7**: BLIS, like stock
BLAS, never promotes — its typed API is per-dtype by construction
(s/d/c/z are separate functions), which is exactly the field
disposition (dtype in the payload header, mismatch is an error).

## Honest thickness note

BLIS's silicon layer is differently shaped from OpenBLAS's but not
thinner in kind. OpenBLAS hand-writes assembly per microarchitecture;
BLIS writes a *framework* — an object API, a macro-generated typed
API, control trees, blocked variants, a context registry — whose
entire purpose is to reach a per-family micro-kernel efficiently on
whatever silicon it probed. Strip the families, the probing, the
packing, the thread topology and the context, and what remains is
the BLAS mathematics wave 1 already ported, plus a thin BLIS-specific
shell: its names, its object record, and its library lifecycle. That
shell is all this wave builds. The small field size that results is
honest precisely because it rides wave 1 — see the summary's
composition sentence.

## Delta — what BLIS adds over generic BLAS, and what is identical

### Identical BLAS surface (already converted in wave 1 — NOT re-done)

The Level 1/2/3 mathematics and routine set: vector ops
(axpy/dot/scal/copy/swap and kin), matrix-vector ops (gemv/ger/symv/
trmv), matrix-matrix ops (gemm/syrk/trsm), the transpose/uplo/diag
flag semantics, per-dtype (float64/float32 in the ported subset)
behaviour with no promotion. BLIS's own `frame/compat/` layer —
1.69 MB implementing classic BLAS/CBLAS names over the frame — is
in-clone evidence that this surface is one and the same. In the
field build these are **re-exported from `openblas_field`**, not
re-implemented: no BLAS math is written in this wave.

### What BLIS's surface adds (the delta this wave builds)

1. **Its naming, in two layers.** The *object API* — unprefixed
   names taking `obj_t` records (`bli_gemm`, `bli_gemv`,
   `bli_axpyv`, `bli_dotv`, `bli_copyv`, `bli_scalv`, `bli_swapv`,
   `bli_amaxv`, `bli_symv`, `bli_trmv`, `bli_syrk`, `bli_trsm`,
   `bli_ger`) — and the *typed API* — the same names with a dtype
   prefix generated by the `bli_tapi_*` macros (`bli_dgemm`,
   `bli_sgemm`, `bli_daxpyv`, `bli_saxpyv`, `bli_ddotv`, …; verified
   in the clone's own examples, e.g. `examples/tapi/04level3.c`
   calling `bli_dgemm( BLIS_NO_TRANSPOSE, … )`). The field build
   carries both layers: object names take field operands (the field
   form of `obj_t`), typed names additionally check the operand
   dtype against the prefix — a mismatch is an error, never a
   promotion.
2. **Its flag vocabulary.** `BLIS_NO_TRANSPOSE` / `BLIS_TRANSPOSE`
   (and the conjugate/uplo/diag enum names) as named constants,
   mapped onto the same flag semantics wave 1 already honours.
3. **The library lifecycle.** `bli_init()` / `bli_finalize()`
   (`frame/base/bli_init.h`) — in stock BLIS these initialise the
   context, the arch query and the thread infrastructure (and, per
   `docs/BLISObjectAPI.md`, operations now self-initialise if the
   user does not). In the field build they become **registry
   records**: each call lands a lifecycle record in the one field
   address space, resolvable and persistent across processes —
   there is no context, arch or thread infrastructure to initialise.
4. **The `obj_t` record idea.** Stock `obj_t` (`bli_type_defs.h`) is
   a C struct carrying an operand's dtype, dimensions, strides and
   buffer pointer. Its field form already exists: the wave-1
   `FieldOperand` — dtype+shape in the payload header, the payload
   itself at a 256-bit field address instead of a host buffer
   pointer. The delta build aliases it under BLIS's name and adds
   nothing to it.

### What BLIS adds that is NOT surface (silicon apparatus, omitted)

The per-family kernels and `config/` selection, the `cntx_t`
context registry, packing (`packm`/`packv` + allocation pools),
the threading layer (`frame/thread/`, thrcomm backends), the
CPUID arch query, the induced-method machinery (`frame/3/bli_l3_ind*`,
`ref_kernels/ind/`) and the C++-style expert object API beyond
records (views, offsets, `bli_obj_*` manipulation family) — all
dispositioned in `blis-field/README.md`, omitted by name.

## Disposition

Delta build, replaced table, and every omitted piece by name:
`blis-field/README.md`. The BLAS routines themselves: wave 1,
`openblas-field/README.md` — not repeated here.
