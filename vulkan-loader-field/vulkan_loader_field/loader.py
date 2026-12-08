"""The Vulkan Loader's surface, re-expressed over the field layer.

Stock loader: discovers ICD manifests on disk, dlopens vendor driver
binaries, enumerates the physical devices those drivers report, and
routes every Vulkan call through trampoline/terminator dispatch tables
into a vendor binary, optionally intercepted by layer binaries.

Field conversion: there are no vendor drivers to find and no binaries
to route to. `vkCreateInstance` returns the one holographic address
space; `vkEnumeratePhysicalDevices` returns its declared 356-unit
constitution (4 field GPUs + 96 field cores + 256 aux — declared, never
probed); device/queue creation returns a dispatch context bound to the
space; a buffer lands a payload and its "device address" IS its field
address; the dispatch table resolves a function name to a field
operation, not to a vendor entry point. Layers become named registry
hooks — callables registered by name, invoked on landing events — not
intercepted binaries.

Pure Python stdlib only. No stock Vulkan, no ICD, no driver is loaded.
"""
from __future__ import annotations

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

VK_SUCCESS = 0


def _unit_kind(index: int) -> str:
    if index < FIELD_GPU_UNITS:
        return "field_gpu"
    if index < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
        return "field_core"
    return "field_aux"


class FieldPhysicalDevice:
    """One declared field unit. Not a probed silicon GPU."""

    def __init__(self, index: int):
        self.index = index
        self.kind = _unit_kind(index)

    @property
    def properties(self) -> dict:
        return {
            "device_name": f"field-unit-{self.index}",
            "device_type": self.kind,
            "unit": self.index,
            "of_total": FIELD_UNITS_TOTAL,
            "api": "field",
        }

    def __repr__(self):
        return f"FieldPhysicalDevice({self.index}, {self.kind})"


class FieldQueue:
    """A queue bound to the space, not to a hardware engine.

    Work is dispatched by address across the 356 units; there are no
    queue families bound to graphics/compute/transfer engines (P10).
    """

    def __init__(self, device: "FieldDevice"):
        self.device = device
        self.family = "field"  # the one family: address dispatch

    def submit(self, payload: bytes, name: str = "submission") -> dict:
        """Land a submission payload; returns its address + dispatch."""
        address = self.device.instance.space.land(name, payload)
        self.device.instance._fire_hooks("queue_submit", name, address)
        return {"address": address,
                "dispatch": self.device.instance.space.dispatch_unit(address)}


class FieldBuffer:
    """A buffer whose device address IS its 256-bit field address."""

    def __init__(self, device: "FieldDevice", name: str, address: str, size: int):
        self.device = device
        self.name = name
        self.address = address
        self.device_address = address  # vkGetBufferDeviceAddress, field form
        self.size = size
        self._destroyed = False

    def read(self) -> bytes:
        if self._destroyed:
            raise ValueError(f"buffer {self.name!r} has been destroyed")
        return self.device.instance.space.resolve(self.address)

    def dispatch_unit(self) -> dict:
        return self.device.instance.space.dispatch_unit(self.address)

    @classmethod
    def from_address(cls, device: "FieldDevice", address: str) -> "FieldBuffer":
        entry = device.instance.space.entry(address)
        return cls(device, entry["name"], address, entry["length"])


class FieldDevice:
    """A dispatch context bound to the one field space."""

    def __init__(self, instance: "FieldInstance", physical_device: FieldPhysicalDevice):
        self.instance = instance
        self.physical_device = physical_device
        self._queue = FieldQueue(self)
        self._buffers: dict[str, FieldBuffer] = {}

    def get_queue(self, family: str = "field") -> FieldQueue:
        if family != "field":
            raise ValueError("the field device has one queue family: 'field' "
                             "(no hardware-engine queue families)")
        return self._queue

    def create_buffer(self, name: str, payload: bytes = b"", size: int | None = None) -> FieldBuffer:
        if size is not None:
            if payload and len(payload) != size:
                raise ValueError("payload length does not match declared buffer size")
            payload = payload or bytes(size)
        address = self.instance.space.land(name, payload)
        buf = FieldBuffer(self, name, address, len(payload))
        self._buffers[address] = buf
        self.instance._fire_hooks("buffer_land", name, address)
        return buf

    def resolve_buffer(self, address: str) -> bytes:
        return self.instance.space.resolve(address)


class FieldInstance:
    """vkCreateInstance's field form: a handle on the one space."""

    def __init__(self, application_name: str = "field-application",
                 space: FieldAddressSpace | None = None):
        self.application_name = application_name
        self.space = space if space is not None else default_space()
        self._hooks: dict[str, object] = {}
        self._enabled_layers: list[str] = []

    # -- physical devices: the declared constitution, never probed ------
    def enumerate_physical_devices(self) -> list[FieldPhysicalDevice]:
        return [FieldPhysicalDevice(i) for i in range(FIELD_UNITS_TOTAL)]

    def get_physical_device_properties(self, device: FieldPhysicalDevice) -> dict:
        return device.properties

    def create_device(self, physical_device: FieldPhysicalDevice) -> FieldDevice:
        if not (0 <= physical_device.index < FIELD_UNITS_TOTAL):
            raise ValueError("physical device is not one of the declared 356 field units")
        return FieldDevice(self, physical_device)

    # -- layers as named registry hooks, not intercepted binaries -------
    def register_layer_hook(self, name: str, hook) -> None:
        """Register a named hook (the field form of a Vulkan layer)."""
        self._hooks[name] = hook

    def enable_layer(self, name: str) -> None:
        if name not in self._hooks:
            raise KeyError(f"no layer hook registered under {name!r}")
        if name not in self._enabled_layers:
            self._enabled_layers.append(name)

    @property
    def enabled_layers(self) -> list[str]:
        return list(self._enabled_layers)

    def _fire_hooks(self, event: str, name: str, address: str) -> None:
        for layer in self._enabled_layers:
            self._hooks[layer](event, name, address)

    # -- dispatch table: name -> field operation -------------------------
    def get_instance_proc_addr(self, name: str):
        return DISPATCH_TABLE.get(name)

    def get_device_proc_addr(self, name: str):
        return DISPATCH_TABLE.get(name)


# --- Vulkan-named entry points (the ported dispatch table) ----------------

def vkCreateInstance(application_name: str = "field-application",
                     space: FieldAddressSpace | None = None) -> FieldInstance:
    return FieldInstance(application_name, space)


def vkEnumeratePhysicalDevices(instance: FieldInstance) -> list[FieldPhysicalDevice]:
    return instance.enumerate_physical_devices()


def vkGetPhysicalDeviceProperties(instance: FieldInstance, device: FieldPhysicalDevice) -> dict:
    return instance.get_physical_device_properties(device)


def vkCreateDevice(instance: FieldInstance, device: FieldPhysicalDevice) -> FieldDevice:
    return instance.create_device(device)


def vkGetDeviceQueue(device: FieldDevice, family: str = "field") -> FieldQueue:
    return device.get_queue(family)


def vkCreateBuffer(device: FieldDevice, name: str, payload: bytes = b"",
                   size: int | None = None) -> FieldBuffer:
    return device.create_buffer(name, payload, size)


def vkGetBufferDeviceAddress(buffer: FieldBuffer) -> str:
    return buffer.device_address


def vkQueueSubmit(queue: FieldQueue, payload: bytes, name: str = "submission") -> dict:
    return queue.submit(payload, name)


def vkDestroyBuffer(buffer: FieldBuffer) -> None:
    buffer._destroyed = True
    buffer.device._buffers.pop(buffer.address, None)


def vkDestroyDevice(device: FieldDevice) -> None:
    device._buffers.clear()


def vkDestroyInstance(instance: FieldInstance) -> None:
    instance._enabled_layers.clear()


def vkGetInstanceProcAddr(instance: FieldInstance | None, name: str):
    return DISPATCH_TABLE.get(name)


def vkGetDeviceProcAddr(device: FieldDevice | None, name: str):
    return DISPATCH_TABLE.get(name)


def resolve_buffer_address(address: str, space: FieldAddressSpace | None = None) -> bytes:
    """Resolve a field address through the surface (persistence gate)."""
    return (space if space is not None else default_space()).resolve(address)


DISPATCH_TABLE = {
    "vkCreateInstance": vkCreateInstance,
    "vkEnumeratePhysicalDevices": vkEnumeratePhysicalDevices,
    "vkGetPhysicalDeviceProperties": vkGetPhysicalDeviceProperties,
    "vkCreateDevice": vkCreateDevice,
    "vkGetDeviceQueue": vkGetDeviceQueue,
    "vkCreateBuffer": vkCreateBuffer,
    "vkGetBufferDeviceAddress": vkGetBufferDeviceAddress,
    "vkQueueSubmit": vkQueueSubmit,
    "vkDestroyBuffer": vkDestroyBuffer,
    "vkDestroyDevice": vkDestroyDevice,
    "vkDestroyInstance": vkDestroyInstance,
    "vkGetInstanceProcAddr": vkGetInstanceProcAddr,
    "vkGetDeviceProcAddr": vkGetDeviceProcAddr,
}
