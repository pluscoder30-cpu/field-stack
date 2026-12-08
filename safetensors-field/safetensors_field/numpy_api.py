"""Framework surface, field version — the numpy module's public behaviour.

Mirrors the stock `safetensors.numpy` API (bindings/python/py_src/
safetensors/numpy.py in the pristine clone): save, save_file, load,
load_file — plus a framework-free `safe_open`, the equivalent of the
stock `safe_open(..., framework="np")` with the device argument removed:
there is no silicon device to place tensors on; tensors land in the
field address space and materialise from it.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .core import SafeTensors, deserialize, serialize, serialize_to_file


def save(tensor_dict: Dict[str, np.ndarray], metadata: Optional[Dict[str, str]] = None) -> bytes:
    return serialize(tensor_dict, metadata=metadata)


def save_file(
    tensor_dict: Dict[str, np.ndarray],
    filename: str,
    metadata: Optional[Dict[str, str]] = None,
) -> None:
    serialize_to_file(tensor_dict, filename, metadata=metadata)


def load(data: bytes) -> Dict[str, np.ndarray]:
    parsed = deserialize(data)
    return {name: parsed.get_tensor(name) for name in parsed.names()}


def load_file(filename: str) -> Dict[str, np.ndarray]:
    with open(filename, "rb") as fh:
        return load(fh.read())


class safe_open:
    """Context manager over a safetensors file, tensors field-resident."""

    def __init__(self, filename: str):
        self._filename = filename
        self._parsed: Optional[SafeTensors] = None

    def __enter__(self) -> "safe_open":
        with open(self._filename, "rb") as fh:
            self._parsed = deserialize(fh.read())
        return self

    def __exit__(self, *exc) -> None:
        self._parsed = None

    def keys(self):
        return self._parsed.names()

    def metadata(self) -> Dict[str, str]:
        return self._parsed.metadata()

    def get_tensor(self, name: str) -> np.ndarray:
        return self._parsed.get_tensor(name)

    def get_slice(self, name: str):
        parsed = self._parsed
        tensor = parsed.get_tensor(name)

        class _Slice:
            def get_shape(self):
                return list(tensor.shape)

            def __getitem__(self, slicing):
                return tensor[slicing]

        return _Slice()

    def field_address(self, name: str) -> str:
        return self._parsed.field_address(name)
