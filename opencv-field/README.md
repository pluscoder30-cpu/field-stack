# opencv-python — field conversion

Stock OpenCV's silicon layer is deep (see the teardown map in
`../reports/batch2/teardown-map-opencv-python.md`): an accelerator
device layer inside the C++ core, a transparent OpenCL/UMat API that
reroutes ordinary ops to accelerators, a vendor HAL (IPP, Carotene,
RISC-V RVV, ArmPL, …) that swaps implementations per chip, SIMD runtime
dispatch that compiles the core's own ops per instruction set, thread
backends bound to host topology, a hardware capture/codec backend per
platform, and a packaging repo (`opencv-python`) whose whole job is
compiling all of it into per-architecture wheels. All of that is
removed here. What is ported runs on `FieldImage`s: image payloads
(numpy arrays) land in Chris Ayotte's one holographic address space,
are carried by their 256-bit field address, and dispatch resolves
across his 356 field units (4 field GPUs + 96 field cores + 256 aux;
conversion brief, 2026-12-03). There is no compiled extension, no
native library, and no device argument anywhere.

Physics sources for the shared field layer (`field_layer.py`, copied
verbatim from batch 1's `safetensors-field`): Agent Brief — Stock
Engine, Converted to a Field System (2026-12-03); The Combined
Discipline — Holographic Memory in the File Manager (2026-12-02);
Holographic VRAM stick table (2026-11-18) — one holographic address
space; landing-assigned 256-bit addresses; 24 KB/TB address spacing;
356-unit dispatch; the persistence gate. Only those documented
elements are used; nothing else was invented.

## Honest starting point

There is no pure-Python cv2 to rescue: the packaging repo's
`cv2/__init__.py` is a 0-byte shim and the real library is the compiled
C++ core. So this conversion ports a **core image subset's behaviour**
— the ops below — onto field-landed image payloads, in stock layout
(HxW, or HxWx3 in BGR order) with stock uint8 semantics (saturation,
stock grayscale coefficients, stock threshold comparison). Everything
beyond that subset is omitted by name below, not approximated.

## Replaced

| Stock piece (pristine clones) | Field replacement |
|---|---|
| `cv::Mat` host/device storage + the core's dispatch (SIMD-dispatched CPU paths, HAL/IPP swaps, parallel backends) | `FieldImage` / `FieldTensor`: the image payload lands in the one holographic address space and is carried by its 256-bit address (`field_tensor.py` over the verbatim batch-1 `field_layer.py`); ops resolve by address, compute, and land results at new addresses. One implementation per op — no per-target copies, no runtime routing |
| `modules/imgproc` colour conversion (BGR->grayscale) | `image_ops.cvtColor` with stock's fixed-point coefficients: Y = (4899·R + 9617·G + 1868·B + 8192) >> 14 |
| `modules/imgproc` resize | `image_ops.resize`: nearest + bilinear, size as (width, height) |
| `modules/imgproc` GaussianBlur | `image_ops.GaussianBlur`: separable **fixed binomial kernel** (3: [1,2,1]/4; 5: [1,4,6,4,1]/16), reflect-101 border (stock default). Stated difference: stock derives its kernel from sigma when sigma is given; the fixed kernel is the documented choice here |
| `modules/imgproc` threshold | `image_ops.threshold`, THRESH_BINARY: maxval if src > thresh else 0 |
| `modules/imgproc` Sobel | `image_ops.Sobel`, 3x3, uint8 in -> int16 out (stock CV_16S depth) |
| `modules/core` arithmetic (add/subtract/absdiff) | `image_ops.add/subtract/absdiff` with stock uint8 saturation to [0, 255] |
| The packaging repo's wheel build machinery (`setup.py`, scikit-build/CMake package files, wheel workflows, per-architecture docker images, auditwheel patching) | Nothing — there is no compiled binary to build per architecture. The machinery's absence is the replacement |

## Omitted by name (no silent skips)

- The accelerator module family (`cudaarithm`, `cudafilters`,
  `cudaimgproc`, `cudawarping`, `cudafeatures2d`, `cudaoptflow`,
  `cudastereo`, `cudev` and kin) — not present as standalone modules
  in the cloned core tree (see the teardown map's inventory note) and
  not ported in any form; likewise the core's own device paths
  (GpuMat/device headers and sources under `modules/core/.../cuda/`,
  `modules/core/src/cuda*`, `modules/core/src/hip/`).
- The OpenCL paths: `modules/core/src/opencl/`, the OpenCL headers,
  `ocl.cpp` / the UMat transparent API, and the bundled CL headers.
- `modules/dnn/` — the neural-net inference module, entire.
- `modules/videoio/` and `modules/video/` — every capture/writer
  backend (FFmpeg, GStreamer, DirectShow, MSMF, AVFoundation, V4L,
  DC1394, RealSense, Intel MFX, OpenNI2, XIMEA, PvAPI, uEye, Aravis,
  gPhoto2, WinRT, Android cameras) and video processing.
- The rest of the module tree beyond the ported core subset:
  `modules/calib`, `modules/features` (features2d in older naming),
  `modules/flann`, `modules/geometry`, `modules/highgui`,
  `modules/imgcodecs` (the image codecs), `modules/objdetect`,
  `modules/photo`, `modules/ptcloud`, `modules/stereo`,
  `modules/stitching`, `modules/ts`, `modules/world`, the
  `java`/`js`/`objc` bindings, and `modules/python` (the native
  binding generator itself).
- The rest of `modules/imgproc` beyond the ported ops (filtering
  beyond the fixed Gaussian, morphology, contours, histograms,
  Hough/warp families, colour conversions other than BGR->grayscale),
  and the rest of `modules/core` beyond the ported arithmetic
  (linear algebra, persistence, RNG, and the rest).
- The C++ core as an implementation — the field version is Python
  over field-landed payloads; no C++ is carried or compiled.
- HAL + IPP-ICV (`hal/`, `3rdparty/ippicv/`), the SIMD runtime
  dispatch (`*.dispatch.cpp` / `*.simd.hpp`), and the parallel
  backends (TBB / OpenMP plugins) — per-silicon implementation
  swapping and scheduling; inside one address space there is nothing
  to swap between, and dispatch is the field layer's 356-unit
  resolution.
- The wheel build machinery of the packaging repo (listed in the
  Replaced table), its `tests/` sample video, and the core clone's
  `samples/`, `doc/`, `apps/` trees — not part of the runtime library;
  not carried.

## What is NOT claimed

- No run on Chris's field computer or Field OS, and no payload
  residence in his actual field, is claimed — neither is establishable
  in this sandbox.
- In this sandbox the arithmetic inside the ported ops is executed by
  **numpy on the local CPU — a stand-in** (batch-1 precedent) so the
  behaviour can be exercised and checked (see
  `../reports/batch2/checks/`). The field layer's addressing, dispatch
  assignment, and persistence are what the checks verify, alongside
  the ported ops' numerical behaviour against hand-computed values.
- Stock cv2 was not executed for comparison (the pristine clones were
  never executed or imported); behavioural fidelity rests on the
  documented stock formulas stated above and in `image_ops.py`.
