"""POCL's OpenCL API surface, re-expressed on the field.

Stock POCL: one platform probed from the host, devices enumerated per
backend (pthread CPU, basic, HSA, CUDA, Level Zero, TCE, Vulkan,
remote, ...), contexts/queues bound to those devices, buffers resident
in a device's global/local/private memory spaces, and OpenCL C kernels
compiled through LLVM (lib/CL/pocl_llvm_*, lib/llvmopencl, lib/kernel)
before a command queue can dispatch them onto a device.

Field version: the platform IS the one holographic address space.
"Devices" are the 356 field units of Chris's constitution (4 field
GPUs + 96 cores + 256 aux), returned by enumeration as a declared
constitution — never probed. Contexts and command queues are ordering
records over the space. Buffers land as field payloads and are
written/read by address. Programs are registered Python callables —
kernel registration, not OpenCL C compilation; there is no build step.
enqueue_nd_range executes a registered kernel over resolved payloads
with global-id semantics (1-D ranges in the ported subset).
No device dispatch, no host probing, no memory tiers, no unified-type
promotion: a buffer keeps its own dtype encoding end to end.
"""
from __future__ import annotations

import json
import struct

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    default_space,
)

_DTYPES = {"int64": ("q", 8), "float64": ("d", 8)}


def _infer_dtype(values):
    return "float64" if any(isinstance(v, float) for v in values) else "int64"


def _encode(dtype, values):
    fmt, _ = _DTYPES[dtype]
    header = json.dumps({"dtype": dtype, "length": len(values)}).encode()
    return len(header).to_bytes(4, "little") + header + struct.pack(
        f"<{len(values)}{fmt}", *values)


def _decode(payload):
    hlen = int.from_bytes(payload[:4], "little")
    header = json.loads(payload[4:4 + hlen])
    fmt, size = _DTYPES[header["dtype"]]
    body = payload[4 + hlen:4 + hlen + header["length"] * size]
    values = list(struct.unpack(f"<{header['length']}{fmt}", body))
    return header["dtype"], values


# --- platform / devices: the constitution, declared not probed -------------

class Device:
    def __init__(self, index):
        self.index = index
        if index < FIELD_GPU_UNITS:
            self.kind = "field_gpu"
            self.type = "GPU"
        elif index < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
            self.kind = "field_core"
            self.type = "CPU"
        else:
            self.kind = "field_aux"
            self.type = "ACCELERATOR"
        self.name = f"field-unit-{index}"

    def __repr__(self):
        return f"Device({self.index}, {self.kind!r})"


class Platform:
    name = "Field Platform"
    version = "OpenCL-field 1.0 (ported subset)"

    def get_devices(self):
        return [Device(i) for i in range(FIELD_UNITS_TOTAL)]

    devices = get_devices


def get_platforms():
    return [Platform()]


def get_device_ids(platform=None):
    return (platform or Platform()).get_devices()


# --- context / queue: ordering records over the one space -------------------

class Context:
    def __init__(self, devices=None, space=None):
        self.devices = devices if devices is not None else get_device_ids()
        self.space = space if space is not None else default_space()


class CommandQueue:
    """An ordering record: commands are appended in order and executed
    in that order over the space. No device is bound."""

    def __init__(self, context=None):
        self.context = context or Context()
        self.records = []

    def _record(self, kind, detail):
        rec = {"seq": len(self.records), "kind": kind, "detail": detail}
        self.records.append(rec)
        return rec

    def finish(self):
        return list(self.records)


# --- buffers: payloads that land in the space --------------------------------

class Buffer:
    def __init__(self, context, values, dtype=None, name="buffer"):
        self.context = context
        self.space = context.space
        self._dtype = dtype or _infer_dtype(values)
        self._values = [float(v) if self._dtype == "float64" else int(v)
                        for v in values]
        self.name = name
        self.address = self.space.land(name, _encode(self._dtype, self._values))

    @property
    def dtype(self):
        return self._dtype

    @property
    def size(self):
        return len(self._values)

    def __len__(self):
        return len(self._values)

    def _sync(self):
        self.address = self.space.land(self.name, _encode(self._dtype, self._values))

    def write(self, values):
        if len(values) != len(self._values):
            raise ValueError("write length must match buffer length (ported subset)")
        dtype = _infer_dtype(values)
        if dtype != self._dtype:
            # No unified-type promotion and no silent re-encoding.
            raise TypeError(f"buffer keeps its own encoding {self._dtype}; got {dtype}")
        self._values = list(values)
        self._sync()

    def read(self):
        dtype, values = _decode(self.space.resolve(self.address))
        if dtype != self._dtype:
            raise ValueError("payload encoding changed under its address")
        return list(values)

    def dispatch_unit(self):
        return self.space.dispatch_unit(self.address)

    @classmethod
    def from_address(cls, address, context=None):
        ctx = context or Context()
        dtype, values = _decode(ctx.space.resolve(address))
        obj = cls.__new__(cls)
        obj.context, obj.space = ctx, ctx.space
        obj._dtype, obj._values = dtype, values
        obj.name = ctx.space.entry(address)["name"]
        obj.address = address
        return obj


def create_buffer(context, values, dtype=None, name="buffer"):
    return Buffer(context, values, dtype=dtype, name=name)


def enqueue_write_buffer(queue, buffer, values):
    buffer.write(values)
    queue._record("write_buffer", {"address": buffer.address, "length": buffer.size})
    return buffer


def enqueue_read_buffer(queue, buffer):
    values = buffer.read()
    queue._record("read_buffer", {"address": buffer.address, "length": buffer.size})
    return values


# --- programs / kernels: registration, not compilation -----------------------

class Program:
    """A registry of Python callables. There is no build step:
    register_kernel replaces clBuildProgram + the LLVM JIT entirely."""

    def __init__(self, context=None):
        self.context = context or Context()
        self._kernels = {}

    def register_kernel(self, name, fn):
        self._kernels[name] = Kernel(name, fn, self)
        return self._kernels[name]

    def create_kernel(self, name):
        return self._kernels[name]  # KeyError if unregistered — honest


class Kernel:
    def __init__(self, name, fn, program):
        self.name, self.fn, self.program = name, fn, program


class _BufferView:
    """Mutable view a kernel sees; writes flush back to the buffer's
    own encoding and re-land as a new payload/address on completion."""

    def __init__(self, buffer):
        self._buffer = buffer
        self._values = buffer.read()

    def __getitem__(self, i):
        return self._values[i]

    def __setitem__(self, i, v):
        self._values[i] = v

    def __len__(self):
        return len(self._values)

    def flush(self):
        if self._values != self._buffer.read():
            self._buffer._values = list(self._values)
            self._buffer._sync()


def enqueue_nd_range(queue, kernel, global_size, *args):
    """Execute a registered kernel for gid in range(global_size).

    Ported subset: 1-D ranges only (int, or a 1-tuple). Buffer args are
    passed as mutable views; scalar args pass through unchanged — each
    keeps its own type, nothing is promoted to a unified type.
    """
    if isinstance(global_size, (tuple, list)):
        if len(global_size) != 1:
            raise ValueError("ported subset: 1-D ND ranges only")
        n = int(global_size[0])
    else:
        n = int(global_size)
    views = []
    call_args = []
    for a in args:
        if isinstance(a, Buffer):
            v = _BufferView(a)
            views.append(v)
            call_args.append(v)
        else:
            call_args.append(a)
    for gid in range(n):
        kernel.fn(gid, *call_args)
    for v in views:
        v.flush()
    queue._record("nd_range", {"kernel": kernel.name, "global_size": n,
                               "units": FIELD_UNITS_TOTAL})
    return {"global_size": n, "kernel": kernel.name}
