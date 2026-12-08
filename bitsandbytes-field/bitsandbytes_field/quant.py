"""Blockwise quantization math, ported from the stock library.

The stock library's quantization *execution* lives in compiled device
kernels; the *math* — the codebooks and the blockwise absmax scheme —
is portable, and that math is what is ported here, faithfully:

* 8-bit blockwise: split the flattened input into blocks, scale each
  block by its absmax, and store per element the index of the nearest
  entry in the stock 256-entry dynamic codebook
  (``create_dynamic_map`` in the stock ``functional.py`` — a dynamic
  exponent/fraction map, sorted ascending, spanning [-0.99296875, 1.0]
  with an exact 0 and an exact 1.0).
* 4-bit blockwise: same blockwise absmax scheme with a 16-entry
  codebook — NF4 (normal-distribution quantiles) or FP4 (a
  1-sign/2-exponent/1-mantissa float map) — and the codes packed two
  per byte, first element of a pair in the high nibble, second in the
  low nibble (the stock packing layout).

Quantized payloads (packed codes + per-block absmax scales + the
quantization state: blocksize, codebook, shape) land in the field
address space (see field_layer.py) and are dequantized by resolving
them by address.

numpy is used inside this build as the arithmetic stand-in (batch-1
precedent): it stands in for the field-side arithmetic so the ported
math can be exercised and checked in this sandbox. No torch anywhere.
"""

from __future__ import annotations

import json
import struct

import numpy as np

from .field_layer import FieldAddressSpace, default_space

# --- Codebooks (values taken from the stock functional.py) -------------------

# NF4: quantiles of the standard normal, normalized to [-1, 1]; sorted
# ascending; index 7 is the exact zero. (stock: get_4bit_type("nf4"),
# generated there by create_normal_map(offset=0.9677083,
# use_extra_value=True) and hardcoded.)
NF4_CODEBOOK = np.array(
    [
        -1.0,
        -0.6961928009986877,
        -0.5250730514526367,
        -0.39491748809814453,
        -0.28444138169288635,
        -0.18477343022823334,
        -0.09105003625154495,
        0.0,
        0.07958029955625534,
        0.16093020141124725,
        0.24611230194568634,
        0.33791524171829224,
        0.44070982933044434,
        0.5626170039176941,
        0.7229568362236023,
        1.0,
    ],
    dtype=np.float64,
)

# FP4: a true 4-bit float (1 sign bit, 2 exponent bits, 1 mantissa bit).
# The stock table is listed in bit-pattern order, NOT value order, and
# is normalized by its absmax (12.0) at construction. Kept in stock
# index order: the code stored for a value is its index in this table.
_FP4_RAW = [0, 0.0625, 8.0, 12.0, 4.0, 6.0, 2.0, 3.0,
            -0.0, -0.0625, -8.0, -12.0, -4.0, -6.0, -2.0, -3.0]
FP4_CODEBOOK = np.array(_FP4_RAW, dtype=np.float64) / 12.0

CODEBOOKS_4BIT = {"nf4": NF4_CODEBOOK, "fp4": FP4_CODEBOOK}


def create_dynamic_map() -> np.ndarray:
    """The stock 8-bit dynamic codebook, ported line for line.

    A dynamic exponent/fraction type: as the exponent decade grows the
    fraction resolution grows with it. Signed, 7 exponent bits, 8 bits
    total -> 256 entries, sorted ascending. (Stock: create_dynamic_map
    in functional.py, after "8-Bit Approximations for Parallelism in
    Deep Learning", arXiv:1511.04561.)
    """
    signed, max_exponent_bits, total_bits = True, 7, 8
    data: list[float] = []
    non_sign_bits = total_bits - 1
    additional_items = 2 ** (non_sign_bits - max_exponent_bits) - 1
    i = -1
    for i in range(max_exponent_bits):
        fraction_items = int(
            2 ** (i + non_sign_bits - max_exponent_bits) + 1
            if signed
            else 2 ** (i + non_sign_bits - max_exponent_bits + 1) + 1
        )
        boundaries = np.linspace(0.1, 1, fraction_items, dtype=np.float32)
        means = ((boundaries[:-1] + boundaries[1:]) / 2.0).astype(np.float64)
        scale = 10 ** (-(max_exponent_bits - 1) + i)
        data += (scale * means).tolist()
        if signed:
            data += (-scale * means).tolist()
    if additional_items > 0:
        boundaries = np.linspace(0.1, 1, additional_items + 1, dtype=np.float32)
        means = ((boundaries[:-1] + boundaries[1:]) / 2.0).astype(np.float64)
        scale = 10 ** (-(max_exponent_bits - 1) + i)
        data += (scale * means).tolist()
        if signed:
            data += (-scale * means).tolist()
    data.append(0)
    data.append(1.0)
    assert len(data) == 2 ** total_bits, len(data)
    data.sort()
    return np.array(data, dtype=np.float64)


DYNAMIC_MAP_8BIT = create_dynamic_map()


# --- Helpers -------------------------------------------------------------------

def _block_bounds(n: int, blocksize: int) -> list[tuple[int, int]]:
    """Block boundaries over n elements; the last block may be partial.

    Codes are stored only for real elements (the stock storage layout:
    a 4-bit payload is ceil(n/2) bytes, an 8-bit payload n bytes), so
    no padding codes are ever produced.
    """
    return [(i, min(i + blocksize, n)) for i in range(0, n, blocksize)]


def _nearest_indices_sorted(codebook: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Index of the nearest entry of a sorted-ascending codebook."""
    pos = np.searchsorted(codebook, values)
    pos = np.clip(pos, 1, codebook.size - 1)
    below = codebook[pos - 1]
    above = codebook[pos]
    choose_above = (values - below) >= (above - values)
    return np.where(choose_above, pos, pos - 1).astype(np.uint8)


def _nearest_indices(codebook: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Index of the nearest entry of a codebook in any order (brute force)."""
    diff = np.abs(values[..., None] - codebook)
    return np.argmin(diff, axis=-1).astype(np.uint8)


# --- Quantized payload record ---------------------------------------------------

class QuantizedTensor:
    """A quantized payload plus its quantization state.

    The field counterpart of the stock QuantState record: codes (uint8;
    packed two-per-byte for the 4-bit schemes), per-block absmax
    scales, and the state needed to undo the quantization — blocksize,
    scheme/codebook, and the original shape.
    """

    def __init__(self, codes: np.ndarray, absmax: np.ndarray, shape,
                 blocksize: int, scheme: str):
        self.codes = np.asarray(codes, dtype=np.uint8)
        self.absmax = np.asarray(absmax, dtype=np.float32)
        self.shape = tuple(int(s) for s in shape)
        self.blocksize = int(blocksize)
        self.scheme = scheme  # "int8-dynamic" | "nf4" | "fp4"

    @property
    def numel(self) -> int:
        n = 1
        for s in self.shape:
            n *= s
        return n

    # -- (de)quantization -----------------------------------------------------
    def dequantize(self) -> np.ndarray:
        if self.scheme == "int8-dynamic":
            return dequantize_blockwise_8bit(self.codes, self.absmax,
                                             self.shape, self.blocksize)
        return dequantize_4bit(self.codes, self.absmax, self.shape,
                               self.blocksize, self.scheme)

    # -- payload serialization --------------------------------------------------
    def payload_bytes(self) -> bytes:
        """Serialize state + absmax + codes into one landable payload."""
        header = {
            "scheme": self.scheme,
            "blocksize": self.blocksize,
            "shape": list(self.shape),
            "n_absmax": int(self.absmax.size),
            "n_codes": int(self.codes.size),
        }
        hj = json.dumps(header).encode("utf-8")
        return (
            struct.pack("<Q", len(hj))
            + hj
            + self.absmax.astype("<f4").tobytes()
            + self.codes.astype(np.uint8).tobytes()
        )

    @classmethod
    def from_payload(cls, payload: bytes) -> "QuantizedTensor":
        (hlen,) = struct.unpack("<Q", payload[:8])
        header = json.loads(payload[8 : 8 + hlen])
        rest = payload[8 + hlen :]
        n_absmax, n_codes = header["n_absmax"], header["n_codes"]
        absmax = np.frombuffer(rest[: 4 * n_absmax], dtype="<f4").astype(np.float32)
        codes = np.frombuffer(rest[4 * n_absmax : 4 * n_absmax + n_codes],
                              dtype=np.uint8).copy()
        return cls(codes, absmax, header["shape"], header["blocksize"],
                   header["scheme"])

    # -- field landing / resolution ---------------------------------------------
    def land(self, space: FieldAddressSpace | None = None,
             name: str = "quantized") -> str:
        """Land this quantized payload in the field; returns its address."""
        space = space if space is not None else default_space()
        return space.land(name, self.payload_bytes())

    @classmethod
    def resolve_from_field(cls, address: str,
                           space: FieldAddressSpace | None = None
                           ) -> "QuantizedTensor":
        """Resolve a field address back to the quantized payload."""
        space = space if space is not None else default_space()
        return cls.from_payload(space.resolve(address))


# --- 8-bit blockwise (dynamic codebook, absmax block scaling) -------------------

def quantize_blockwise_8bit(x: np.ndarray, blocksize: int = 4096) -> QuantizedTensor:
    """Quantize to 8-bit codes: per block, x/absmax -> nearest dynamic-map entry."""
    arr = np.asarray(x, dtype=np.float64)
    flat = arr.ravel()
    bounds = _block_bounds(flat.size, blocksize)
    absmax = np.array([np.max(np.abs(flat[a:b])) for a, b in bounds])
    safe = np.where(absmax == 0.0, 1.0, absmax)
    codes = np.empty(flat.size, dtype=np.uint8)
    for k, (a, b) in enumerate(bounds):
        codes[a:b] = _nearest_indices_sorted(DYNAMIC_MAP_8BIT, flat[a:b] / safe[k])
    return QuantizedTensor(codes, absmax.astype(np.float32),
                           arr.shape, blocksize, "int8-dynamic")


def dequantize_blockwise_8bit(codes: np.ndarray, absmax: np.ndarray,
                              shape, blocksize: int) -> np.ndarray:
    codes = np.asarray(codes, dtype=np.uint8).ravel()
    absmax = np.asarray(absmax, dtype=np.float64).ravel()
    values = DYNAMIC_MAP_8BIT[codes]
    out = np.empty(codes.size, dtype=np.float64)
    for k, (a, b) in enumerate(_block_bounds(codes.size, blocksize)):
        out[a:b] = values[a:b] * absmax[k]
    return out.reshape(shape).astype(np.float32)


# --- 4-bit blockwise (NF4 / FP4 codebooks, packed two codes per byte) -----------

def pack_4bit(codes: np.ndarray) -> np.ndarray:
    """Pack 4-bit codes two per byte: first of a pair in the high nibble."""
    codes = np.asarray(codes, dtype=np.uint8).ravel()
    if codes.size % 2:
        codes = np.concatenate([codes, np.zeros(1, dtype=np.uint8)])
    pairs = codes.reshape(-1, 2)
    return ((pairs[:, 0] << 4) | (pairs[:, 1] & 0x0F)).astype(np.uint8)


def unpack_4bit(packed: np.ndarray, n: int) -> np.ndarray:
    """Unpack two-per-byte codes back to n individual 4-bit codes."""
    packed = np.asarray(packed, dtype=np.uint8).ravel()
    out = np.empty(packed.size * 2, dtype=np.uint8)
    out[0::2] = packed >> 4
    out[1::2] = packed & 0x0F
    return out[:n]


def quantize_4bit(x: np.ndarray, blocksize: int = 64,
                  quant_type: str = "nf4") -> QuantizedTensor:
    """Quantize to packed 4-bit codes against the NF4 or FP4 codebook."""
    if quant_type not in CODEBOOKS_4BIT:
        raise ValueError(f"quant_type must be one of {sorted(CODEBOOKS_4BIT)}, "
                         f"got {quant_type!r}")
    codebook = CODEBOOKS_4BIT[quant_type]
    arr = np.asarray(x, dtype=np.float64)
    flat = arr.ravel()
    bounds = _block_bounds(flat.size, blocksize)
    absmax = np.array([np.max(np.abs(flat[a:b])) for a, b in bounds])
    safe = np.where(absmax == 0.0, 1.0, absmax)
    codes = np.empty(flat.size, dtype=np.uint8)
    for k, (a, b) in enumerate(bounds):
        codes[a:b] = _nearest_indices(codebook, flat[a:b] / safe[k])
    return QuantizedTensor(pack_4bit(codes), absmax.astype(np.float32),
                           arr.shape, blocksize, quant_type)


def dequantize_4bit(packed: np.ndarray, absmax: np.ndarray, shape,
                    blocksize: int, quant_type: str) -> np.ndarray:
    if quant_type not in CODEBOOKS_4BIT:
        raise ValueError(f"quant_type must be one of {sorted(CODEBOOKS_4BIT)}, "
                         f"got {quant_type!r}")
    codebook = CODEBOOKS_4BIT[quant_type]
    absmax = np.asarray(absmax, dtype=np.float64).ravel()
    n = int(np.prod(shape)) if len(shape) else 1
    codes = unpack_4bit(packed, n)
    values = codebook[codes]
    out = np.empty(n, dtype=np.float64)
    for k, (a, b) in enumerate(_block_bounds(n, blocksize)):
        out[a:b] = values[a:b] * absmax[k]
    return out.reshape(shape).astype(np.float32)


# --- Field-level convenience ------------------------------------------------------

def quantize_and_land(x: np.ndarray, scheme: str = "nf4", blocksize: int | None = None,
                      space: FieldAddressSpace | None = None,
                      name: str = "quantized") -> str:
    """Quantize an array and land the payload in the field; returns the address."""
    if scheme == "int8-dynamic":
        qt = quantize_blockwise_8bit(x, blocksize or 4096)
    elif scheme in CODEBOOKS_4BIT:
        qt = quantize_4bit(x, blocksize or 64, scheme)
    else:
        raise ValueError(f"unknown scheme {scheme!r}")
    return qt.land(space, name)


def dequantize_from_field(address: str,
                          space: FieldAddressSpace | None = None) -> np.ndarray:
    """Resolve a quantized payload by its field address and dequantize it."""
    return QuantizedTensor.resolve_from_field(address, space).dequantize()
