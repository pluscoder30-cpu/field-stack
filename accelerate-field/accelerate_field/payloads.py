"""Payload serialisation — tensors as bytes that can land in the field.

Stock accelerate moves torch tensors between silicon devices. Torch is
not available in this sandbox and is not imported here; a tensor is
represented by a numpy array (the arithmetic/serialisation stand-in,
named as a stand-in — batch-1 precedent) and serialised to a payload:
a small JSON header (dtype, shape) followed by the array's raw bytes.
The payload is what lands in the holographic address space.
"""

from __future__ import annotations

import json
import struct

import numpy as np

_MAGIC = b"FLDP"  # field payload
_HEADER_LEN = struct.Struct("<I")


def array_to_payload(array: np.ndarray) -> bytes:
    """Serialise a numpy array (stand-in tensor) to payload bytes."""
    arr = np.ascontiguousarray(array)
    header = json.JSONEncoder().encode(
        {"dtype": arr.dtype.str, "shape": list(arr.shape)}
    ).encode("utf-8")
    return _MAGIC + _HEADER_LEN.pack(len(header)) + header + arr.tobytes()


def payload_to_array(payload: bytes) -> np.ndarray:
    """Deserialise payload bytes back to the array that landed."""
    if payload[:4] != _MAGIC:
        raise ValueError("not a field payload")
    (n,) = _HEADER_LEN.unpack(payload[4:8])
    header = json.loads(payload[8 : 8 + n])
    arr = np.frombuffer(payload[8 + n :], dtype=np.dtype(header["dtype"]))
    return arr.reshape(header["shape"]).copy()


def payload_nbytes(array: np.ndarray) -> int:
    """The tensor's own byte size (stock: parameter/buffer sizes)."""
    return int(np.ascontiguousarray(array).nbytes)
