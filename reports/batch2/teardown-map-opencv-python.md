# Teardown map — opencv-python (pristine clones, read-only inventory)

Sources (both cloned shallow, `--depth 1`, read-only — never modified,
executed, or imported):

- Packaging repo: `https://github.com/opencv/opencv-python` →
  `opencv-python/` — **1,390,321 bytes / 43 files** (working tree excl.
  `.git`). Its `opencv/`, `opencv_contrib/`, `opencv_extra/` and
  `multibuild/` submodule directories are empty placeholders in this
  clone (submodules not initialised); its `.gitmodules` names
  `https://github.com/opencv/opencv.git` as the `opencv` submodule.
- Core source (the packaging repo's `opencv` submodule source):
  `https://github.com/opencv/opencv` → `opencv-python-core/` —
  **161,638,381 bytes / 7,480 files** (working tree excl. `.git`).
- Combined before size: **163,028,702 bytes / 7,523 files**.

## Silicon-bound parts, inventoried

### From the core (`opencv-python-core/`)

| Part | Size | What binds it to silicon |
|---|---|---|
| Core accelerator paths: `modules/core/include/opencv2/core/cuda/` (device headers: warp/reduce/scan/transform kernels) + `modules/core/src/cuda/` + `modules/core/src/cuda_{gpu_mat,gpu_mat_nd,host_mem,info,stream,umat}.cpp` (GpuMat / device-memory types) + `modules/core/src/hip/` | 585,690 B / 31 files (headers) + 33,900 B / 3 files (`src/cuda/`) + ~90,263 B (the `cuda_*.cpp` set) | Device-memory image types and device kernels: an image in these paths lives on a silicon accelerator, not in host memory, and every op on it is a device kernel launch |
| All paths with the accelerator name in them, tree-wide (incl. `cmake/OpenCVDetectCUDA*.cmake`, `cmake/checks/OpenCVDetectCudaArch.cu`) | 2,181,170 B / 232 files | Build-time architecture detection and device compilation for the accelerator stack |
| OpenCL paths: `modules/core/src/opencl/` + `modules/core/include/opencv2/core/opencl/` + `modules/core/src/ocl.cpp`, `ocl.hpp` (UMat transparent-API) | 473,098 B / 53 files + 164,938 B / 18 files | The transparent API that silently reroutes core ops to whatever accelerator the runtime finds; tree-wide OpenCL-named paths total 3,296,071 B / 282 files (incl. bundled CL headers in `3rdparty/include/opencl/`) |
| HAL + vendor acceleration: `hal/` — `hal/ipp/` (Intel IPP), `hal/carotene/` (NVIDIA Tegra NEON HAL), `hal/riscv-rvv/`, `hal/armpl/`, `hal/fastcv/`, `hal/ndsrvp/`, `hal/kleidicv/`; plus `3rdparty/ippicv/` | 3,360,454 B / 181 files (`ipp` 215,496; `carotene` 1,631,078; `riscv-rvv` 1,184,276; `armpl` 128,306; `fastcv` 94,470; `ndsrvp` 105,180) | A hardware-abstraction layer whose whole job is swapping core ops for vendor- / instruction-set-specific implementations per chip |
| SIMD runtime dispatch in the core itself: `modules/core/src/*.dispatch.cpp` + `*.simd.hpp` (arithm, convert, math, matmul, minmax, norm, reduce, split, stat, …) | 982,341 B / 41 files | Each op is compiled multiple times (baseline / SSE / AVX / NEON universal-intrinsics variants) and routed at runtime by CPU feature detection — the same triple-build pattern as batch 1's torchvision, inside the core library itself |
| Parallel backends: `modules/core/src/parallel/` + TBB and OpenMP backend plugins (`modules/core/misc/plugins/parallel_{tbb,openmp}/`, `parallel_tbb.cpp`, `parallel_openmp.cpp`) + bundled `3rdparty/tbb/` | 33,352 B / 9 files (`src/parallel/`) + plugins | Thread-pool backends bound to host CPU topology; op execution is scheduled across silicon cores by these backends |
| `modules/videoio/` hardware backends: `cap_ffmpeg`, `cap_gstreamer`, `cap_dshow`, `cap_msmf`, `cap_avfoundation`, `cap_v4l`, `cap_dc1394_v2`, `cap_librealsense`, `cap_mfx` (Intel Media SDK), `cap_openni2`, `cap_ximea`, `cap_pvapi`, `cap_ueye`, `cap_aravis`, `cap_gphoto2`, `cap_winrt`, `cap_android_*` | 2,010,645 B / 151 files | Camera / capture / codec backends, one per OS media stack or capture device family, several with hardware-accelerated encode/decode |
| `modules/dnn/` | 10,724,804 B / 623 files | Neural-net inference engine with its own accelerator backends layered on the core paths above |
| `3rdparty/` (bundled codecs and libs, incl. SIMD jpeg-turbo sources) | 30,616,261 B / 1,543 files | Vendored native libraries compiled per architecture into every wheel |

**Inventory correction to the tasking expectation, stated plainly:**
this core tree contains **no standalone `modules/cuda*` directories**
(no `cudaarithm`, `cudafilters`, `cudaimgproc`, etc.). In this tree the
accelerator support lives inside `modules/core` (the GpuMat/device
paths above); the separate accelerator module family is not part of
this repository clone. It is dispositioned as omitted-by-name in the
field README regardless — nothing of it is ported — but the map
records where the silicon actually sits in the tree that was cloned,
not where it was expected to sit.

### From the packaging repo (`opencv-python/`)

| Part | Size | What binds it to silicon |
|---|---|---|
| `setup.py` + `pyproject.toml` + `_build_backend/` + `cmake/package/` | 11,662 B + 618 B + 943 B + 3,746 B | The wheel build machinery: drives CMake/scikit-build to compile the entire C++ core into per-architecture binary wheels (`opencv`, `opencv_contrib` submodules compiled in) |
| `.github/workflows/build_wheels_{manylinux,macos,windows}.yml` | 30,667 B / 3 files | The per-platform / per-architecture wheel build matrix (manylinux x86_64/i686/aarch64, musllinux, macOS, Windows) |
| `docker/` (manylinux/musllinux build images per architecture) | 54,247 B / 10 files | The architecture-specific build containers the wheels are compiled in |
| `patches/`, `scripts/`, `patch_auditwheel_whitelist.py`, `travis_*.sh` | ~20,000 B | Per-platform patching and wheel-repair (auditwheel) machinery that keeps the compiled binaries portable across silicon targets |
| `cv2/__init__.py` | 0 B | An empty shim in the repo — the real `cv2` package is the compiled extension produced by the machinery above; there is no pure-Python cv2 to port |

## Honest thickness note

OpenCV's silicon is **deep** — deeper than either batch-1 library.
safetensors had a thin device-transfer shell around a format;
torchvision had one compiled op library built three times. OpenCV has
(a) an accelerator module/device layer inside its core, (b) a second
transparent accelerator API (OpenCL/UMat) that reroutes ordinary ops,
(c) a vendor HAL that swaps implementations per chip, (d) SIMD runtime
dispatch multiplying the core's own ops per instruction set, (e)
thread backends bound to host topology, (f) a hardware capture/codec
backend per platform, and (g) a packaging repo whose entire purpose is
compiling all of it per architecture. The C++ core *is* the silicon
layer's home; the ported subset is correspondingly a core subset, and
everything else is omitted by name.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
`opencv-field/README.md`.
