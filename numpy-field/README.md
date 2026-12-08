# numpy — field conversion

The stock array library, with its silicon foundation removed and
replaced by Chris Ayotte's field layer: one holographic address space,
addresses assigned as arrays land, arrays resolved by their 256-bit
field address (see `numpy_field/field_layer.py` for the pattern sources
in his own documents: the stock-engine conversion brief and the
combined discipline, 2026-12-02/03, and the holographic VRAM stick
table, 2026-11-18).

## Honest starting point

This library's silicon layer is not a binding around a format — it is
the foundation. The array object itself is compiled C
(`numpy/_core/src/multiarray/`), the elementwise ops are compiled ufunc
loops (`numpy/_core/src/umath/`), linear algebra links BLAS/LAPACK,
and the build system probes the host CPU to select SIMD kernels
(AVX2 / AVX-512 / NEON) before anything runs. There is no
hardware-free core to keep byte-for-byte, the way a file format can be
kept. So this conversion does not port the internals: it re-expresses
a core, honest subset of the library's public behaviour over the field
layer, in **pure Python stdlib** — this build replaces the stock array
library, so it imports nothing from it, and neither do its checks.

What is ported: `FieldArray` — an n-dimensional array whose payload
(raw element bytes, with dtype name + shape recorded in a small
header) lands in the address space at construction and resolves by
address on access — with creation from nested lists (shape/dtype
inference for int/float), `zeros`/`ones`/`full`, `reshape`,
`transpose`, elementwise add/sub/mul/div (scalar broadcast and
same-shape operands, error on shape mismatch), 2-D `matmul`,
reductions (`sum`, `mean`, `max`, `min`) over the whole array and by
axis 0/1, basic int/slice indexing on 1-D and 2-D, and `tolist()`.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `numpy/_core/src/multiarray/` — the compiled ndarray object (storage, strides, dtype machinery) | `array.FieldArray`: payload (header + raw element bytes) landed in the field address space at construction, resolved by its 256-bit address on access; shape/dtype behaviour kept for the ported subset |
| `numpy/_core/src/umath/` — compiled ufunc loops | The ported elementwise ops (`+`, `-`, `*`, `/`) computed over resolved payloads, results landed as new field payloads |
| `numpy/_core/src/common/` SIMD kernels + `npy_cpu_dispatch.c`, `numpy/_core/src/_simd/`, the 25 `.dispatch` sources — runtime CPU/SIMD dispatch | Field dispatch: each array's address resolves across the 356 field units (`field_layer.FieldAddressSpace.dispatch_unit`); no host CPU is probed because there is no host-silicon kernel to pick |
| The meson build system + `meson_cpu/` host probing | Nothing to build: the field package is pure Python stdlib, no compilation, no host probing |
| Host-RAM residency of array buffers | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`) with the persistence gate: what is written in one process is read back, unchanged, in the next |

## Omitted by name (no silent skips)

- **The full ufunc library beyond the ported ops** — the hundreds of
  compiled loops in `_core/src/umath/` (trig, exp/log, bitwise, string
  and datetime loops, …). Only add/sub/mul/div are ported.
- **`numpy/linalg/` and BLAS/LAPACK linkage** — OpenBLAS/reference
  linkage and the vendored `lapack_lite` fallback. No field equivalent
  exists in his documents for a BLAS/LAPACK stack; matmul is ported as
  plain arithmetic, not as a BLAS call.
- **`numpy/fft/`** — the pocketfft compiled extension.
- **`numpy/random/`** — the Cython bit generators (PCG64, MT19937, …)
  and distributions.
- **`numpy/polynomial/`** — the polynomial package.
- **`numpy/char/` and `numpy/strings/`** — the string/char array
  operations.
- **`numpy/f2py/`** — the Fortran-to-Python compiler bridge; and the
  **C extension machinery** generally (`numpy/_core/code_generators/`,
  the C-API headers in `numpy/_core/include/`, Cython `.pyx` modules):
  there is no compiled extension layer in a pure-Python field build.
  (The stock `distutils` shim is already gone upstream in this clone —
  nothing to omit.)
- **SIMD dispatch itself** — the AVX2/AVX-512/NEON kernel variants and
  the `.dispatch` fan-out. Omitted, not replaced by a variant picker:
  field dispatch (above) is by address, not by host capability.
- **`numpy/ma/`** — masked arrays.
- **Datetime / timedelta** (`_core/src/multiarray/datetime.c` and the
  `datetime64` dtype family) — the ported dtype subset is int64 and
  float64 only; likewise the rest of the stock dtype system (float16,
  complex, object, structured/record arrays in `numpy/rec/`,
  `numpy/matrixlib/` matrices, `numpy/ctypeslib/`) is omitted.
- **`numpy/lib/` beyond the ported surface** (io, mixins, scimath,
  stride tricks, …), **`numpy/testing/`**, and the clone's `doc/`,
  `benchmarks/`, `tools/` trees — not part of the ported runtime
  subset; not carried.
- **General broadcasting** beyond scalar broadcast and same-shape
  operands, fancy/boolean indexing, and views/shared-memory semantics
  — outside the ported subset, named here rather than faked.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/batch2/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
arithmetic in the ported ops is executed by pure Python in this
sandbox — that is the sandbox stand-in for field execution, named as
such. This build does not import the stock array library anywhere
(it replaces it), and performance parity with the compiled stock
library is neither achieved nor claimed.
