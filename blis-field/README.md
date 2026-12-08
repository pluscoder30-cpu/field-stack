# BLIS — field conversion (wave 2 delta over OpenBLAS)

BLIS rides the wave-1 OpenBLAS conversion. This is a map + delta,
not a fresh BLAS conversion: the BLAS mathematics, operand payloads
and routines are wave 1's (`../openblas-field/`), and this build
adds only what is BLIS's own — its surface names, its flag
vocabulary, and its library lifecycle — over Chris Ayotte's field
layer: one holographic address space, addresses assigned as
operands land, resolution by 256-bit field address (see
`blis_field/field_layer.py`, byte-identical to the shared layer,
for the pattern sources in his own documents).

## Honest starting point

Stock BLIS (38,488,633 bytes / 2,354 files in the pristine clone)
is a framework for reaching a per-family micro-kernel: kernel sets
per CPU family (`kernels/zen/` 4,438,122 B, `kernels/haswell/`
3,149,204 B, …), one `config/` directory per family, a runtime
CPUID arch query, a `cntx_t` context registry, packing machinery
that copies operands into cache-blocked pool buffers, and a thread
layer bound to host topology. Its own `frame/compat/` layer
(1,692,481 B) implements classic BLAS/CBLAS names over that frame —
in-clone proof that the underlying surface is the same BLAS surface
wave 1 ported. So no BLAS math is written here: `blis_field`
imports `openblas_field` (sibling path added the way the check
scripts add package paths) and re-exports its routines under
BLIS's names.

What the delta adds:

- **Object API** (`bli_gemm`, `bli_gemv`, `bli_ger`, `bli_symv`,
  `bli_trmv`, `bli_syrk`, `bli_trsm`, `bli_axpyv`, `bli_dotv`,
  `bli_scalv`, `bli_copyv`, `bli_swapv`, `bli_amaxv`) over field
  operands — the field form of BLIS's `obj_t` record (wave 1's
  `FieldOperand`, aliased `BliObj`: dtype+shape in the payload
  header, payload at a field address instead of a host buffer
  pointer).
- **Typed API** (`bli_dgemm`/`bli_sgemm`, `bli_daxpyv`/`bli_saxpyv`,
  `bli_ddotv`/`bli_sdotv`, and the rest of the ported set in both
  prefixes): the prefix names the dtype, and a typed call checks
  every operand's header against it — mismatch is an error,
  never a promotion.
- **Flag vocabulary**: `BLIS_NO_TRANSPOSE`, `BLIS_TRANSPOSE`,
  `BLIS_UPPER`, `BLIS_LOWER`, `BLIS_NONUNIT_DIAG`,
  `BLIS_UNIT_DIAG`, `BLIS_NO_CONJUGATE`/`BLIS_CONJUGATE` as named
  constants (the long spellings are also accepted as arguments),
  mapped onto the flag semantics wave 1 already honours.
- **Lifecycle as registry records**: `bli_init()` /
  `bli_finalize()` land a small record payload in the one field
  address space (the same space, via wave 1's default space — one
  registry, not two); `bli_is_initialized()` reports this
  process's state and `bli_lifecycle_records()` resolves all
  recorded events in landing order, across processes.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The BLAS mathematics under the frame (`frame/1,2,3/`, `ref_kernels/`) | **Rides wave 1**: `openblas_field`'s routines, re-exported under BLIS names in `blis_field/blis.py` — no math re-implemented |
| `kernels/<family>/` — per-family kernel sets (zen, haswell, skx, armv8a, armsve, power*, knl, …) (P2, P9) | One implementation per routine (wave 1's), computed over resolved payloads; dispatch by address across the 356 field units |
| `config/<family>/` + `config_registry` + `configure` per-family build selection, `frame/base/bli_cpuid.c` + `bli_arch.c` runtime arch query (`bli_arch_query_id`) (P3, P8) | Nothing to probe or select: the constitution is declared (356 units) in the shared field layer; the field build is pure Python and loads identically everywhere |
| `frame/base/bli_cntx.c` — the `cntx_t` context registry binding ops to per-arch kernels + block sizes (P5) | No context object: routines read dtype from the payload header; the typed-API prefix check replaces the registry's dtype binding |
| `frame/include/` macro fan-out generating the s/d/c/z typed API (`bli_tapi_*`, `INSERT_GENTPROT_BASIC`) (P5) | The two naming layers written once in `blis.py`: object names + typed wrappers that check the header dtype against the prefix |
| `obj_t` (`frame/include/bli_type_defs.h`) — C struct with dtype, dims, strides, host buffer pointer | `BliObj` = wave 1's `FieldOperand`: dtype+shape in the payload header, payload at a 256-bit field address; no strides, no host pointer |
| Packing machinery — `frame/1m/packm/`, `frame/1/other/packv/`, `bli_l3_sup_packm`, `bli_packm_*`/`bli_unpackm_*`, plus `bli_malloc.c`/`bli_apool.c` allocation pools (P4, P6) | Nothing to pack into: operands land once in the one address space and resolve by address; transpose flags are honoured by index arithmetic (wave 1), not by packed copies |
| `frame/thread/` + `frame/3/bli_thrcomm_*` (pthreads/OpenMP/HPX), `bli_thread_set_num_threads` (P10) | Field dispatch by address across the 356 units; no thread pool, no topology |
| `frame/base/bli_init.c` — `bli_init()`/`bli_finalize()` initialising context, arch and thread infrastructure | Lifecycle *records* landed in the field registry (`blis.py`); there is no infrastructure to initialise, and the records persist across processes |

## Omitted by name (no silent skips)

- **The per-family kernel sets** — `kernels/zen`, `kernels/haswell`,
  `kernels/skx`, `kernels/armv8a`, `kernels/armsve`,
  `kernels/sifive_rvv`, `kernels/knl`, `kernels/knc`,
  `kernels/penryn`, `kernels/sandybridge`, `kernels/bulldozer`,
  `kernels/piledriver`, `kernels/power7/9/10`, `kernels/armv7a`,
  `kernels/bgq`, `kernels/z15`, `kernels/rvi/rviv`,
  `kernels/generic`, `kernels/old` — and the per-family
  `config/<family>/` directories and `config_registry` that select
  among them.
- **The context and arch machinery** — `cntx_t` (`bli_cntx.*`),
  `bli_arch_query_id` / `bli_cpuid_query_id` / `bli_cpuid_is_*`,
  `bli_gks.*` global kernel structures, and the block-size tuning
  (`bli_blksz.*`) that exists to fit cache hierarchies.
- **Packing and pool allocation** — `packm`/`packv`/`unpackm`/
  `unpackv` in all their variants, the small-matrix/sup packing
  paths (`bli_l3_sup*`), `bli_malloc.*`, `bli_apool.*`.
- **The threading layer** — `frame/thread/`, `bli_thrcomm_pthreads/
  openmp/hpx/single`, `bli_thrinfo.*`, `bli_thread_range*`,
  `bli_thread_set_num_threads` / `bli_thread_get_num_threads`.
- **The induced-method machinery** — `frame/3/bli_l3_ind*` and
  `ref_kernels/ind/` (methods that induce a complex op from real
  kernels, or 3m/4m variants): silicon-kernel economy tricks with
  no field counterpart.
- **The C++-style object API beyond records** — the `bli_obj_*`
  manipulation family (views, offsets, row/col strides, diag/offset
  setters, `bli_obj_create` over user buffers), the expert APIs
  (`*_ex` with explicit `cntx_t*`/`rntm_t*` parameters), and BLIS's
  level-0/level-1f/level-1d fused families beyond the ported set
  (`axpyf`, `dotxf`, `axpbyv`, `dotaxpyv`, `setv/setm`, `randv/
  randm`, …). A field operand is a landed record, not a view into
  a user buffer; what is not a BLAS routine on the wave-1 surface
  is not faked here.
- **Complex dtypes and their families** — the `c`/`z` typed
  prefixes and every complex routine (`hemm`, `her`, `her2`,
  `herk`, `her2k`, complex `gemm3m`): wave 1 ported float64/
  float32 only, and the delta inherits that boundary honestly.
- **BLAS routines beyond the wave-1 ported subset** — `hemm`,
  `symm`, `syr2k`, `trmm`, banded/packed forms, and the rest named
  in `../openblas-field/README.md`: not in wave 1, not smuggled
  in under BLIS names in wave 2.
- **`frame/compat/`** — BLIS's own BLAS/CBLAS compatibility layer:
  it is a second naming skin over the same surface, superseded by
  riding wave 1 directly; classic `dgemm_`/`cblas_dgemm` symbols
  are not provided.
- **`ref_kernels/` as a separate tier** — the portable reference
  kernels are not carried as a fallback tier: in the field build
  there is one implementation per routine (wave 1's), not a
  reference set plus per-family replacements.
- **The clone's test/doc/example trees** — `blastest/`, `test/`,
  `testsuite/`, `docs/` (13,974,306 B), `examples/`, `sandbox/`,
  `addon/`, `vendor/` — not runtime surface; the field build
  carries its own checks (see
  `../reports/stacks/checks/check_blis_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/stacks/`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are not
claimed. The arithmetic is executed by wave 1's pure-Python
routines in this sandbox — the sandbox stand-in for field
execution, named as such. This build does not import, link, or
execute stock BLIS anywhere, is not ABI-compatible with it (no
`libblis`, no C `obj_t` layout, no `bli_*` C symbols), and
performance parity with BLIS's per-family micro-kernels is
neither achieved nor claimed. No stock-BLIS interop is claimed:
a stock BLIS program cannot call this build and vice versa.
