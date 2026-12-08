# Teardown map — numpy (pristine clone, read-only inventory)

Clone source: `https://github.com/numpy/numpy` (shallow clone, `--depth 1`)
Clone: `numpy/` — 39,536,340 bytes / 2,328 files (working tree excl.
`.git`). Untouched: verified at the end of the batch (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `numpy/_core/src/multiarray/` (146 `.c` files across `_core`, plus headers) | 3,513,484 B | The C core: `arrayobject.c`, `convert_datatype.c`, `datetime.c` etc. — the ndarray itself is a C object whose storage, strides and dtype machinery are compiled native code |
| `numpy/_core/src/umath/` | 1,526,632 B | The ufunc engine in C: every elementwise op is a compiled loop over raw buffers, dispatched by dtype and CPU capability |
| `numpy/_core/src/common/` (incl. `simd/`, `npy_cpu_dispatch.c`) | 1,062,874 B | SIMD kernels per ISA (`simd/avx2/`, `simd/avx512/`, `simd/neon/`, …) plus the runtime CPU-dispatch machinery that probes the host and picks a kernel |
| `numpy/_core/src/_simd/` | 115,568 B | SIMD intrinsic modules and per-feature probe sources (`checks/cpu_avx512_*.c`, `cpu_neon*.c`, …) compiled to test what the host CPU supports |
| `.dispatch` sources (25 files, e.g. `_simd.dispatch.c.src`, umath loops) | — | The `.dispatch` machinery: one source fanned out into per-ISA compiled variants (baseline + AVX2 / AVX-512 / NEON …), selected at import/runtime |
| `numpy/linalg/` (incl. `lapack_lite/`, `umath_linalg.cpp`) | 5,497,781 B | Linear algebra bound to BLAS/LAPACK: links OpenBLAS (or a reference/system BLAS) at build time; `lapack_lite` vendors an f2c-translated LAPACK/BLAS fallback (`f2c_blas.c`, `f2c_c_lapack.c`) |
| `numpy/fft/` (`_pocketfft_umath.cpp`, `pocketfft/`) | 166,324 B | FFT as a compiled C++ extension (pocketfft) |
| `numpy/random/` (`.pyx` Cython: `_generator.pyx`, `_pcg64.pyx`, `_mt19937.pyx`, …) | 1,620,288 B | Bit generators and distributions compiled from Cython to native extensions |
| `numpy/f2py/` | 834,325 B | Fortran-to-Python bridge: generates and compiles C extension modules wrapping Fortran code — a compiler toolchain binding |
| Build system: `meson.build` trees, `meson_cpu/` (per-arch probe configs: x86, arm, ppc64, riscv64, s390x, loongarch64), `numpy/_build_utils/` | — | The build probes the host CPU, selects SIMD baselines/targets, and locates/links BLAS/LAPACK before a line of Python runs; `__config__.py` records what silicon it found |
| Everything else in Python (`numpy/lib/`, `numpy/ma/`, `numpy/polynomial/`, the `_core` Python layer, …) | remainder | Written against the compiled ndarray above: the device/CPU assumption is not in any one file, it is the substrate the whole package stands on — every Python-level array is the C object |

## Honest thickness note

Unlike safetensors — a file format with a thin device binding around
it — **numpy's silicon layer is its foundation, not a binding around a
format.** There is no hardware-free core format to keep: the ndarray
*is* the compiled object, the ops *are* the compiled loops, and the
build system's first job is interrogating the host CPU. The field
conversion therefore cannot port numpy's internals; it re-expresses a
core, honest subset of numpy's public behaviour (creation, elementwise
arithmetic, matmul, reductions, indexing) over payloads that land in
the field address space, in pure Python. Everything else is omitted by
name, not quietly dropped.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `numpy-field/README.md`.
