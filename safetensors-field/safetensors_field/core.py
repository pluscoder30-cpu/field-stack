"""The safetensors format, field-converted.

The format itself is the stock format, byte for byte — a file written here
is a stock safetensors file. What changed is where tensors live and how
they move:

* Stock: a Rust core plus per-framework bindings, with CUDA and Metal
  transfer engines and DLPack device exchange moving tensors between
  silicon devices (bindings/python/src/engine/cuda.rs, cuda_memory.rs,
  src/metal.rs, src/dlpack.rs in the pristine clone).
* Field: tensors land in the one holographic address space
  (field_layer.FieldAddressSpace) and are resolved by their 256-bit field
  address. There is no device argument and no device transfer, because
  there is no silicon device layer left to transfer between.

Format semantics follow the pristine clone's Rust core
(safetensors/src/tensor.rs, src/lib.rs): 8-byte little-endian header
length, UTF-8 JSON header, `__metadata__` string map, per-tensor
`dtype` / `shape` / `data_offsets` relative to the start of the data
buffer, offsets validated against the buffer.
"""

from __future__ import annotations

import json
import struct
from typing import Dict, List, Optional, Tuple

import numpy as np

from .field_layer import FieldAddressSpace, default_space

# Dtype table: the exact dtype set of the Rust core (tensor.rs `enum Dtype`),
# with element sizes. Encodings with no numpy equivalent ride as raw bytes
# viewed through the closest unsigned type of the same width.
DTYPE_SIZES = {
    "BOOL": 1,
    "F4": 1,          # microscaling packed format; byte-carried
    "F6_E2M3": 1,     # microscaling packed format; byte-carried
    "F6_E3M2": 1,     # microscaling packed format; byte-carried
    "U8": 1,
    "I8": 1,
    "F8_E5M2": 1,
    "F8_E4M3": 1,
    "F8_E8M0": 1,
    "F8_E4M3FNUZ": 1,
    "F8_E5M2FNUZ": 1,
    "I16": 2,
    "U16": 2,
    "F16": 2,
    "BF16": 2,
    "I32": 4,
    "U32": 4,
    "F32": 4,
    "C64": 8,
    "F64": 8,
    "I64": 8,
    "U64": 8,
}

_NP_DTYPES = {
    "BOOL": np.bool_,
    "U8": np.uint8,
    "I8": np.int8,
    "U16": np.uint16,
    "I16": np.int16,
    "U32": np.uint32,
    "I32": np.int32,
    "U64": np.uint64,
    "I64": np.int64,
    "F16": np.float16,
    "F32": np.float32,
    "F64": np.float64,
    "C64": np.complex64,
}

_NP_TO_ST = {np.dtype(v).name: k for k, v in _NP_DTYPES.items()}
_NP_TO_ST["bool"] = "BOOL"


class SafeTensorError(Exception):
    """Mirror of the Rust core's SafeTensorError surface."""


def _numel(shape: List[int]) -> int:
    n = 1
    for d in shape:
        n *= d
    return n


def _np_dtype_for(dtype_str: str) -> np.dtype:
    if dtype_str in _NP_DTYPES:
        return np.dtype(_NP_DTYPES[dtype_str])
    # Byte-carried encodings (BF16, FP8 family, microscaling): viewed as
    # unsigned bytes of the element width, exactly as raw storage.
    size = DTYPE_SIZES[dtype_str]
    return np.dtype(f"u{size}") if size > 1 else np.dtype(np.uint8)


def _dtype_str_for(array: np.ndarray) -> str:
    if array.dtype == np.dtype(np.uint16) and array.dtype.byteorder in ("=", "|", "<", ">"):
        pass  # plain uint16 stays U16; BF16 must be requested explicitly
    name = array.dtype.name
    if name in _NP_TO_ST:
        return _NP_TO_ST[name]
    raise SafeTensorError(f"unsupported numpy dtype for safetensors: {array.dtype}")


class TensorInfo:
    __slots__ = ("dtype", "shape", "data_offsets")

    def __init__(self, dtype: str, shape: List[int], data_offsets: Tuple[int, int]):
        self.dtype = dtype
        self.shape = shape
        self.data_offsets = data_offsets


class SafeTensors:
    """A parsed safetensors buffer, with tensors landed in the field.

    Parsing reads the header and lands each tensor's bytes in the field
    address space; tensors are materialised by resolving their address —
    the field equivalent of the stock lazy load, with no device transfer.
    """

    def __init__(self, data: bytes, space: Optional[FieldAddressSpace] = None):
        if len(data) < 8:
            raise SafeTensorError("buffer too small for a safetensors header")
        (header_len,) = struct.unpack("<Q", data[:8])
        if header_len > len(data) - 8:
            raise SafeTensorError("invalid header length")
        header_bytes = data[8 : 8 + header_len]
        try:
            header = json.loads(header_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SafeTensorError(f"invalid header: {exc}") from exc
        self._metadata: Dict[str, str] = dict(header.pop("__metadata__", {}) or {})
        self._buffer = data[8 + header_len :]
        self._space = space if space is not None else default_space()
        self._tensors: Dict[str, TensorInfo] = {}
        self._addresses: Dict[str, str] = {}
        for name, info in header.items():
            dtype = info["dtype"]
            if dtype not in DTYPE_SIZES:
                raise SafeTensorError(f"unknown dtype {dtype!r} for tensor {name!r}")
            shape = list(info["shape"])
            begin, end = info["data_offsets"]
            if begin < 0 or end < begin or end > len(self._buffer):
                raise SafeTensorError(f"data_offsets out of range for tensor {name!r}")
            expected = _numel(shape) * DTYPE_SIZES[dtype]
            if end - begin != expected:
                raise SafeTensorError(
                    f"tensor {name!r}: offsets span {end - begin} bytes, "
                    f"shape/dtype require {expected}"
                )
            self._tensors[name] = TensorInfo(dtype, shape, (begin, end))
            payload = self._buffer[begin:end]
            self._addresses[name] = self._space.land(name, payload)

    # -- stock surface ------------------------------------------------------
    def names(self) -> List[str]:
        return list(self._tensors.keys())

    def metadata(self) -> Dict[str, str]:
        return dict(self._metadata)

    def tensor_info(self, name: str) -> TensorInfo:
        return self._tensors[name]

    def field_address(self, name: str) -> str:
        """The tensor's 256-bit address in the holographic address space."""
        return self._addresses[name]

    def get_tensor(self, name: str) -> np.ndarray:
        info = self._tensors[name]
        payload = self._space.resolve(self._addresses[name])
        arr = np.frombuffer(payload, dtype=_np_dtype_for(info.dtype))
        return arr.reshape(info.shape).copy()

    def get_slice(self, name: str, slicing) -> np.ndarray:
        return self.get_tensor(name)[slicing]


def serialize(tensors: Dict[str, np.ndarray], metadata: Optional[Dict[str, str]] = None) -> bytes:
    """Serialise a name -> array dict into a stock-format safetensors buffer.

    Tensor bytes land in the field address space as they are written and
    are resolved back out for the file image, so a save exercises the same
    land/resolve path as a load.
    """
    space = default_space()
    header: Dict[str, object] = {}
    if metadata:
        header["__metadata__"] = {str(k): str(v) for k, v in metadata.items()}
    offset = 0
    chunks: List[bytes] = []
    for name in sorted(tensors.keys()):
        arr = np.ascontiguousarray(tensors[name])
        dtype_str = _dtype_str_for(arr)
        address = space.land(name, arr.tobytes())
        payload = space.resolve(address)
        header[name] = {
            "dtype": dtype_str,
            "shape": list(arr.shape),
            "data_offsets": [offset, offset + len(payload)],
        }
        chunks.append(payload)
        offset += len(payload)
    header_json = json.dumps(header, separators=(",", ":")).encode("utf-8")
    # Stock writer pads the header to a multiple of 8 with spaces.
    pad = (-len(header_json)) % 8
    if pad:
        header_json += b" " * pad
    return struct.pack("<Q", len(header_json)) + header_json + b"".join(chunks)


def serialize_to_file(
    tensors: Dict[str, np.ndarray], filename: str, metadata: Optional[Dict[str, str]] = None
) -> None:
    with open(filename, "wb") as fh:
        fh.write(serialize(tensors, metadata=metadata))


def deserialize(data: bytes) -> SafeTensors:
    return SafeTensors(data)
