# Summary — BLIS field teardown (wave 2, delta over OpenBLAS)

Source: `https://github.com/flame/blis` (shallow clone `--depth 1`
into `blis/`, read-only inventory only — never modified, executed,
imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `blis/` (working tree excl. `.git`) | 38,488,633 | 2,354 |
| Field build `blis-field/` | 29,162 | 4 |

Shrink factor: **1319.8×** — stated plainly: the field build is
small *because it rides wave 1*: it carries no BLAS mathematics of
its own (the routines are `openblas_field`'s, re-exported), so its
29,162 bytes are only the BLIS delta (surface names, flag
vocabulary, lifecycle records) plus the shared field layer and
README; and most of the stock clone's size is apparatus not carried
at all — per-family kernels (`kernels/`, 10,066,250 B), the frame
that reaches them (`frame/`, 5,658,381 B, incl. its own 1,692,481 B
BLAS/CBLAS compat skin), `docs/` (13,974,306 B), and the
test/example trees. The delta is a ported surface shell, not the
whole library in smaller form, and the total field BLAS surface is
this build *plus* the wave-1 build it rides.

## Replaced

- The BLAS mathematics under BLIS's frame → rides wave 1:
  `openblas_field` routines re-exported under BLIS names in
  `blis_field/blis.py`; no math re-implemented in this wave.
- Per-family kernel sets (`kernels/<family>/` — P2, P9) and the
  `config/<family>/` + `configure` selection and runtime CPUID
  arch query (`bli_arch_query_id`, `bli_cpuid_*` — P3, P8) →
  nothing to probe: the 356-unit constitution is declared in the
  shared field layer; dispatch is by address.
- The `cntx_t` context registry and the macro-generated dtype
  fan-out (`frame/include/bli_tapi_*` — P5) → routines read dtype
  from the payload header; typed names (`bli_dgemm`, `bli_saxpyv`,
  …) check the header against their prefix — mismatch is an
  error, never a promotion (no P7).
- `obj_t` (dtype/dims/strides/host pointer) → `BliObj`, wave 1's
  `FieldOperand` aliased: dtype+shape in the payload header,
  payload at a 256-bit field address.
- Packing machinery (`packm`/`packv`, allocation pools — P4, P6)
  and the threading layer (`frame/thread/`, thrcomm — P10) →
  landing/resolution in the one address space; no packed copies,
  no thread pool.
- `bli_init()` / `bli_finalize()` (context/arch/thread
  initialisation) → lifecycle *records* landed in the one field
  registry: `bli_init`/`bli_finalize` return their record's field
  address, `bli_lifecycle_records()` resolves all events in
  landing order, persistent across processes.
- BLIS surface carried: object API (`bli_gemm`, `bli_gemv`,
  `bli_ger`, `bli_symv`, `bli_trmv`, `bli_syrk`, `bli_trsm`,
  `bli_axpyv`, `bli_dotv`, `bli_scalv`, `bli_copyv`, `bli_swapv`,
  `bli_amaxv`), typed API in both prefixes for the same set, and
  the flag vocabulary (`BLIS_NO_TRANSPOSE`, `BLIS_TRANSPOSE`,
  `BLIS_UPPER`, `BLIS_LOWER`, `BLIS_NONUNIT_DIAG`,
  `BLIS_UNIT_DIAG`, conjugate constants carried by name).

## Omitted by name

The per-family kernel sets (`kernels/zen`, `haswell`, `skx`,
`armv8a`, `armsve`, `sifive_rvv`, `knl`, `power7/9/10`, …) and
their `config/` selection; the context/arch machinery (`cntx_t`,
`bli_gks`, `bli_blksz` cache tuning, CPUID query); packing and
pool allocation (`packm`/`packv`/`unpackm`/`unpackv`, sup
packing, `bli_malloc`, `bli_apool`); the threading layer
(`frame/thread/`, `bli_thrcomm_*`, `bli_thread_set_num_threads`);
the induced-method machinery (`bli_l3_ind*`, `ref_kernels/ind/`);
the C++-style object API beyond records (the `bli_obj_*` view/
offset/stride manipulation family, expert `*_ex` APIs with
explicit `cntx_t*`/`rntm_t*`, level-0/1f/1d fused families beyond
the ported set); complex (`c`/`z`) families incl. `hemm`/`herk`;
BLAS routines beyond the wave-1 ported subset (`symm`, `syr2k`,
`trmm`, banded/packed forms — named in wave 1's README);
`frame/compat/`'s classic BLAS/CBLAS symbol skin; `ref_kernels/`
as a separate fallback tier; and the clone's
blastest/test/testsuite/docs/examples/sandbox/addon/vendor trees.
Full list with reasons in `blis-field/README.md`.

## Checks — 32/32 PASS

`reports/stacks/checks/check_blis_field.py` / `.output.txt` — pure
stdlib + `blis_field` (and through it `openblas_field`) only,
expected values hand-computed and, where routines overlap wave 1,
the *same* values as `check_openblas_field.py`. Covers the delta
riding wave 1 (operand type identity), lifecycle records
(init → initialized → finalize → records in landing order),
operand landing/256-bit addressing/dispatch inside the 356,
Level 1 (`bli_axpyv`/`bli_daxpyv` = [6,9,12], `bli_ddotv` = 32,
scal/copy/amax), Level 2 (`bli_dgemv` N = [17,39], `bli_gemv`
with `BLIS_TRANSPOSE` = [47,69]), Level 3 (`bli_dgemm`/
`bli_gemm` NN and TN = [[19,22],[43,50]], float32 `bli_sgemm`
with dtype carried), typed-prefix mismatches raising (no
promotion), and the cross-process persistence gate (operand and
lifecycle records resolved unchanged in a fresh process).

Corrections on the record: two check-script bugs, library code
unchanged in both — (1) `BLIS_UNIT_DIAG` used but not imported
(NameError after 30 passes); (2) the persistence-gate child
imported `openblas_field` before `blis_field`, but the sibling
path is added by importing `blis_field` — child import order
fixed. Recorded in the script's docstring; re-run to 32/32 on
the final code.

## Pristine verification

`find blis -newer reports/stacks/.clone-marker-blis -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched. The shared field
layer in the field build is byte-identical to the source
(md5 `af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock-BLIS interop (no `libblis`, no C
`obj_t` layout, no `bli_*` C symbols). The arithmetic is wave 1's
pure-Python arithmetic in this sandbox — the sandbox stand-in
for field execution, named as such in the README.
