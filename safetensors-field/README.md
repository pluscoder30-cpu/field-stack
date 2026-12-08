# safetensors — field conversion

The stock safetensors format, byte for byte, with the silicon device
layer removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as tensors land, tensors
resolved by their 256-bit field address (see
`safetensors_field/field_layer.py` for the pattern sources in his own
documents: the stock-engine conversion brief and the combined discipline,
2026-12-02/03, and the holographic VRAM stick table, 2026-11-18).

## Honest starting point

safetensors' silicon layer is thin. The format itself — 8-byte header
length, JSON header, raw tensor bytes — names no hardware at all. The
silicon lives in the bindings around it: the CUDA and Metal transfer
engines that move tensors onto GPUs, DLPack device exchange, and the
per-framework modules whose whole job is placing tensors on a framework's
devices. That is what was pulled out.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `bindings/python/src/engine/cuda.rs` + `cuda_memory.rs` — CUDA transfer engine (670 lines) | Field landing/resolution: tensors land in the holographic address space and resolve by address (`field_layer.FieldAddressSpace.land/resolve`); no host↔device transfer exists because there is no device |
| `bindings/python/src/metal.rs` — Apple Metal shared-buffer allocator | Same field layer; no UMA buffer, no silicon device to share with |
| `bindings/python/src/engine/{loader,transfer,pool,memory,file,windows}.rs`, `view.rs`, `lib.rs` — the Rust loading engine (lazy load, slicing, mmap) | `core.SafeTensors`: header parse + per-tensor landing at open, `get_tensor`/`get_slice` resolved from the field; behaviour kept, implementation replaced |
| `safetensors/src/{lib,tensor,slice}.rs` — Rust format core | `core.py`: the format ported exactly (same header layout, same dtype set incl. BF16/FP8/microscaling as byte-carried encodings, same offset validation) |
| `bindings/python/py_src/safetensors/numpy.py` | `numpy_api.py`: `save`, `save_file`, `load`, `load_file`, plus a framework-free `safe_open` — the stock `device=` argument is gone; there is no device to name |

## Omitted by name (no silent skips)

- `bindings/python/src/dlpack.rs` — DLPack device exchange. Its job is
  handing a tensor buffer between silicon frameworks/devices; inside one
  holographic address space there is nothing to exchange between, so the
  mechanism is omitted and the need is superseded by shared addressing.
- `bindings/python/py_src/safetensors/torch.py` — torch device placement
  (`device="cpu"/"cuda"/…`). Torch is a separate teardown (Chris's own,
  on his machine); no field equivalent exists in his corpus for another
  framework's device system.
- `.../tensorflow.py`, `.../flax.py`, `.../paddle.py`, `.../mlx.py` —
  the same device-placement bindings for those frameworks. Omitted for
  the same reason as torch.py.
- The Rust crate as an implementation (the field version is Python), and
  the clone's `attacks/`, `benches/`, `tests/`, `docs/` trees — not part
  of the runtime library; not carried.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/`). Payload residence
in Chris's actual field, and any run on his field computer, are not
establishable here and are not claimed.
