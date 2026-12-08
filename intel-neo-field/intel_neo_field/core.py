"""Intel NEO + Level Zero surface, re-expressed on the field.

Stock stack: the Level Zero spec/loader (oneapi-src/level-zero)
defines zeDriverGet / zeDeviceGet enumeration of actual Intel GPUs,
contexts, command queues bound to hardware command-queue groups
(copy / compute / link engines), zeMemAllocDevice / Host / Shared
allocations in distinct device / host / shared (SVM/USM) memories
with residency and coherency machinery, modules built from SPIR-V
and compiled by NEO (intel/compute-runtime) to per-generation ISA
(Gen12LP, Xe-HPG, Xe-HPC, Xe2, Xe3, ...), and command lists of
kernel launches submitted to those queues. NEO implements all of
that against real silicon.

Field version: enumeration returns the declared constitution, not
probed hardware — one driver, and "devices" are the 356 field units
grouped as dispatch kinds (4 gpu / 96 core / 256 aux). A context is
a record landed in the one holographic address space. Command
queues and command lists are ordering records; their "engines" are
dispatch kinds (gpu / core / aux), not hardware queues. All three
allocation kinds — device, host, shared — land in the ONE space and
return a field address: the three kinds collapsing into one space
is the point. Kernels are registered Python callables applied over
resolved payloads by a command list executed in order; there is no
SPIR-V, no per-generation compilation, and no build step.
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

# Dispatch kinds: the constitution grouped, gpu / core / aux.
DISPATCH_KINDS = [
    ("gpu", FIELD_GPU_UNITS),
    ("core", FIELD_CORE_UNITS),
    ("aux", FIELD_AUX_UNITS),
]
_KIND_BY_UNIT_KIND = {"field_gpu": "gpu", "field_core": "core", "field_aux": "aux"}

_DTYPES = {"int64": ("q", 8), "float64": ("d", 8)}


def _encode(dtype, data):
    """Header (dtype + length) + body. The header never names the
    allocation kind: device/host/shared payloads encode identically,
    because they are the same space."""
    if dtype == "bytes":
        body = bytes(data)
        header = {"dtype": "bytes", "length": len(body)}
    else:
        fmt, _ = _DTYPES[dtype]
        header = {"dtype": dtype, "length": len(data)}
        body = struct.pack(f"<{len(data)}{fmt}", *data)
    h = json.dumps(header).encode()
    return len(h).to_bytes(4, "little") + h + body


def _decode(payload):
    hlen = int.from_bytes(payload[:4], "little")
    header = json.loads(payload[4:4 + hlen])
    body = payload[4 + hlen:]
    if header["dtype"] == "bytes":
        return "bytes", body[:header["length"]]
    fmt, size = _DTYPES[header["dtype"]]
    values = list(struct.unpack(f"<{header['length']}{fmt}",
                                body[:header["length"] * size]))
    return header["dtype"], values


def _infer_dtype(values):
    return "float64" if any(isinstance(v, float) for v in values) else "int64"


# --- drivers / devices: the constitution, declared not probed ----------------

class Device:
    """One field unit, returned by enumeration. Its kind is a
    dispatch kind (gpu / core / aux), not a silicon GPU."""

    def __init__(self, index):
        self.index = index
        if index < FIELD_GPU_UNITS:
            unit_kind = "field_gpu"
        elif index < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
            unit_kind = "field_core"
        else:
            unit_kind = "field_aux"
        self.unit_kind = unit_kind
        self.kind = _KIND_BY_UNIT_KIND[unit_kind]  # gpu / core / aux
        self.name = f"field-unit-{index}"

    def __repr__(self):
        return f"Device({self.index}, {self.kind!r})"


class Driver:
    name = "Field Driver"
    version = "Level-Zero-field 1.0 (ported subset)"

    def get_devices(self):
        return [Device(i) for i in range(FIELD_UNITS_TOTAL)]

    def device_kinds(self):
        """The constitution as dispatch kinds with their counts."""
        return [{"kind": kind, "count": count} for kind, count in DISPATCH_KINDS]


def ze_driver_get():
    return [Driver()]


def ze_device_get(driver=None):
    return (driver or Driver()).get_devices()


def ze_device_get_dispatch_kinds(driver=None):
    return (driver or Driver()).device_kinds()


def ze_command_queue_group_properties(device=None):
    """Command-queue groups re-expressed: the groups are dispatch
    kinds (gpu / core / aux), not hardware copy/compute/link engines."""
    return [
        {"ordinal": i, "dispatch_kind": kind, "count": count,
         "flags": ["compute", "copy", "link"][i:i + 1]}
        for i, (kind, count) in enumerate(DISPATCH_KINDS)
    ]


# --- context: a space record ---------------------------------------------------

class Context:
    """A context is a record landed in the one space; it binds no
    device and owns no separate memory."""

    def __init__(self, driver=None, space=None):
        self.driver = driver or Driver()
        self.space = space if space is not None else default_space()
        record = json.dumps({
            "record": "context",
            "driver": self.driver.name,
            "units_total": FIELD_UNITS_TOTAL,
        }).encode()
        self.address = self.space.land("context", _encode("bytes", record))

    def record(self):
        dtype, data = _decode(self.space.resolve(self.address))
        return json.loads(data)


def ze_context_create(driver=None, space=None):
    return Context(driver=driver, space=space)


# --- memory: device / host / shared ALL land in the one space ------------------

class Allocation:
    """A landed payload. `kind` records which zeMemAlloc* entry point
    was called (device / host / shared) — as a label only. All three
    land in the same space, encode identically, and resolve the same
    way; there is no residency, no SVM coherency, no tier."""

    def __init__(self, context, data, kind, name="allocation"):
        self.context = context
        self.space = context.space
        self.kind = kind
        self.name = name
        if isinstance(data, (bytes, bytearray)):
            self._dtype = "bytes"
            self._data = bytes(data)
        elif isinstance(data, (list, tuple)):
            self._dtype = _infer_dtype(list(data))
            self._data = [float(v) if self._dtype == "float64" else int(v)
                          for v in data]
        elif isinstance(data, int):
            self._dtype = "bytes"
            self._data = bytes(data)  # size-only allocation: zero-filled
        else:
            raise TypeError("allocation data must be bytes, a list, or an int size")
        self.address = self.space.land(name, _encode(self._dtype, self._data))

    @property
    def dtype(self):
        return self._dtype

    @property
    def size(self):
        return len(self._data)

    def __len__(self):
        return len(self._data)

    def read(self):
        """Round-trip: resolve the address and decode. Bytes
        allocations return bytes; value allocations return a list."""
        dtype, data = _decode(self.space.resolve(self.address))
        if dtype != self._dtype:
            raise ValueError("payload encoding changed under its address")
        return data

    def raw_payload(self):
        """The exact landed payload bytes at this address."""
        return self.space.resolve(self.address)

    def _sync(self):
        self.address = self.space.land(self.name, _encode(self._dtype, self._data))

    def write_values(self, values):
        if self._dtype == "bytes":
            raise TypeError("bytes allocation: write bytes via a new allocation")
        if len(values) != len(self._data):
            raise ValueError("write length must match allocation length")
        if _infer_dtype(list(values)) != self._dtype:
            raise TypeError(f"allocation keeps its own encoding {self._dtype}; "
                            "no unified-type promotion")
        self._data = list(values)
        self._sync()

    def dispatch_unit(self):
        return self.space.dispatch_unit(self.address)

    @classmethod
    def from_address(cls, address, context=None, kind="device"):
        ctx = context or Context()
        dtype, data = _decode(ctx.space.resolve(address))
        obj = cls.__new__(cls)
        obj.context, obj.space = ctx, ctx.space
        obj.kind = kind
        obj.name = ctx.space.entry(address)["name"]
        obj._dtype, obj._data = dtype, data
        obj.address = address
        return obj


def _alloc(context, data, kind, name):
    return Allocation(context or Context(), data, kind, name=name)


def ze_mem_alloc_device(context, data, name="device-alloc"):
    return _alloc(context, data, "device", name)


def ze_mem_alloc_host(context, data, name="host-alloc"):
    return _alloc(context, data, "host", name)


def ze_mem_alloc_shared(context, data, name="shared-alloc"):
    return _alloc(context, data, "shared", name)


def ze_mem_free(allocation):
    """No allocator to free into: a record that the caller dropped
    its reference. The landed payload and its address remain in the
    registry (the registry persists)."""
    return {"freed_label": allocation.kind, "address": allocation.address,
            "still_resolvable": True}


# --- modules / kernels: registration, not SPIR-V compilation -------------------

class Kernel:
    def __init__(self, name, fn, module):
        self.name, self.fn, self.module = name, fn, module


class Module:
    """A registry of Python callables. register_kernel replaces
    zeModuleCreate (SPIR-V) + NEO's per-generation compilation."""

    def __init__(self, context=None):
        self.context = context or Context()
        self._kernels = {}

    def register_kernel(self, name, fn):
        self._kernels[name] = Kernel(name, fn, self)
        return self._kernels[name]

    def create_kernel(self, name):
        return self._kernels[name]  # KeyError if unregistered — honest


def ze_module_create(context=None):
    return Module(context)


def ze_kernel_create(module, name):
    return module.create_kernel(name)


# --- command lists / queues: ordering records ----------------------------------

class _ValueView:
    """Mutable view a kernel sees over a value allocation; writes
    flush back in the allocation's own encoding and re-land."""

    def __init__(self, allocation):
        self._allocation = allocation
        self._values = list(allocation.read())

    def __getitem__(self, i):
        return self._values[i]

    def __setitem__(self, i, v):
        self._values[i] = v

    def __len__(self):
        return len(self._values)

    def flush(self):
        if self._values != list(self._allocation.read()):
            self._allocation.write_values(self._values)


class CommandList:
    """An ordering record: appended commands execute in append order
    when the list is executed. No hardware queue is bound."""

    def __init__(self, context=None, dispatch_kind="gpu"):
        if dispatch_kind not in dict(DISPATCH_KINDS):
            raise ValueError(f"dispatch kind must be one of "
                             f"{[k for k, _ in DISPATCH_KINDS]}")
        self.context = context or Context()
        self.dispatch_kind = dispatch_kind
        self.records = []
        self.closed = False

    def append_launch_kernel(self, kernel, global_size, *args):
        if self.closed:
            raise ValueError("cannot append to a closed command list")
        rec = {"seq": len(self.records), "kind": "launch_kernel",
               "kernel": kernel.name, "global_size": int(global_size),
               "dispatch_kind": self.dispatch_kind}
        self.records.append((rec, (kernel, int(global_size), args)))
        return rec

    def append_memory_copy(self, dst, src):
        """A copy is a record + a re-landing in the one space — there
        is no device to copy to or from."""
        if self.closed:
            raise ValueError("cannot append to a closed command list")
        rec = {"seq": len(self.records), "kind": "memory_copy",
               "dispatch_kind": self.dispatch_kind}
        self.records.append((rec, ("copy", dst, src)))
        return rec

    def close(self):
        self.closed = True
        return [rec for rec, _ in self.records]

    def execute(self):
        results = []
        for rec, payload in self.records:
            if rec["kind"] == "launch_kernel":
                kernel, n, args = payload
                views, flushables = [], []
                for a in args:
                    if isinstance(a, Allocation):
                        if a.dtype == "bytes":
                            views.append(a.read())
                        else:
                            view = _ValueView(a)
                            views.append(view)
                            flushables.append(view)
                    else:
                        views.append(a)  # scalar: passes through unchanged
                for gid in range(n):
                    kernel.fn(gid, *views)
                for view in flushables:
                    view.flush()
                results.append({"kernel": kernel.name, "global_size": n,
                                "dispatch_kind": self.dispatch_kind})
            elif rec["kind"] == "memory_copy":
                _, dst, src = payload
                data = src.read()
                if dst.dtype == "bytes":
                    results.append({"copy_bytes": len(data)})
                else:
                    dst.write_values(list(data))
                    results.append({"copy_values": len(data)})
        return results


class CommandQueue:
    """An ordering record over command lists. Its group is a dispatch
    kind (gpu / core / aux), not a hardware engine queue."""

    def __init__(self, context=None, dispatch_kind="gpu"):
        self.context = context or Context()
        self.dispatch_kind = dispatch_kind
        self.records = []

    def execute_command_lists(self, command_lists):
        out = []
        for lst in command_lists:
            results = lst.execute()
            self.records.append({
                "seq": len(self.records),
                "kind": "execute_command_list",
                "dispatch_kind": self.dispatch_kind,
                "commands": [rec for rec, _ in lst.records],
                "results": results,
            })
            out.extend(results)
        return out

    def finish(self):
        return list(self.records)


def ze_command_list_create(context=None, dispatch_kind="gpu"):
    return CommandList(context, dispatch_kind=dispatch_kind)


def ze_command_queue_create(context=None, dispatch_kind="gpu"):
    return CommandQueue(context, dispatch_kind=dispatch_kind)


def ze_command_list_append_launch_kernel(command_list, kernel, global_size, *args):
    return command_list.append_launch_kernel(kernel, global_size, *args)


def ze_command_list_close(command_list):
    return command_list.close()


def ze_command_queue_execute_command_lists(queue, command_lists):
    return queue.execute_command_lists(command_lists)
