# Teardown map — safetensors (pristine clone, read-only inventory)

Clone: `safetensors/` — 1,692,655 bytes / 125 files (working tree excl.
`.git`; 2.6 MB incl. `.git`). Untouched: 0 files modified after placement.

## Silicon-bound parts, inventoried

| Part | What binds it to silicon |
|---|---|
| `bindings/python/src/engine/cuda.rs` (470 lines), `engine/cuda_memory.rs` (200) | CUDA transfer engine: dlopens the CUDA runtime, moves tensor bytes host↔GPU, CUDA streams/events |
| `bindings/python/src/metal.rs` (115) | Apple Metal allocator: MTLBuffer shared CPU/GPU buffers on Apple silicon |
| `bindings/python/src/dlpack.rs` (274) | DLPack device exchange: exports buffers as device tensors for other frameworks |
| `bindings/python/src/engine/{transfer,pool,memory,file,loader,windows}.rs`, `view.rs`, `lib.rs` (3,537) | The loading engine: its load paths terminate in the CUDA/Metal engines above; device-aware tensor views |
| `bindings/python/py_src/safetensors/torch.py` (552) | `device=` placement onto torch devices (cpu/cuda/mps/xpu…), shared-tensor handling per device |
| `.../tensorflow.py` (141), `flax.py` (140), `paddle.py` (306), `mlx.py` (142) | Same device-placement job for those frameworks |
| `.../numpy.py` (174) | Framework surface over host RAM arrays — the least silicon-bound module; ported |

## Not silicon-bound

- `safetensors/src/{lib,tensor,slice}.rs` — the format core. The format
  (8-byte LE header length, JSON header with dtype/shape/data_offsets,
  raw payload) names no hardware. **Honest note, as tasked: safetensors'
  silicon layer is thin** — it is a file format with device-transfer
  bindings around it, not a device library. The dtype set (incl. BF16,
  FP8, microscaling formats) is a set of byte encodings, not hardware.

## Disposition

Every part above is either replaced in `safetensors-field/` or omitted
by name there — full table in `safetensors-field/README.md`.
