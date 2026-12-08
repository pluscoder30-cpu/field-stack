"""The libva surface, re-expressed over the shared field layer.

vaGetDisplay = the one space. Configs/contexts are landed records.
Surfaces and buffers land as payloads. A picture sequence
(vaBeginPicture/vaRenderPicture/vaEndPicture) becomes ONE ordered
dispatch record; its operation step (decode/encode/videoproc) NAMES
the operation and lands a declared output payload whose contents are
supplied by the caller as the decoded/encoded-frame STAND-IN. No
actual codec work is performed — see README, "What is NOT claimed".
"""
from __future__ import annotations
import json
from .field_layer import default_space
from .profiles import DECLARED_PROFILES, ENTRYPOINT_OPERATION, query_config_entrypoints

def _land_json(name, obj):
    return default_space().land(name, json.dumps(obj, sort_keys=True).encode())
def _resolve_json(address):
    return json.loads(default_space().resolve(address))

class FieldDisplay:
    """vaGetDisplay: the one holographic address space, not a handle
    onto a DRM/X11/Wayland connection."""
    def __init__(self): self.space = default_space()
    @property
    def address_space(self): return self.space
    def dispatch_unit(self, address): return self.space.dispatch_unit(address)

def get_display():
    return FieldDisplay()
va_get_display = get_display

class Config:
    """vaCreateConfig: a landed record naming profile+entrypoint."""
    def __init__(self, profile, entrypoint, attributes=None):
        if entrypoint not in query_config_entrypoints(profile):
            raise ValueError(f"{entrypoint} not declared for {profile}")
        self.profile, self.entrypoint = profile, entrypoint
        self.attributes = dict(attributes or {})
        self.address = _land_json("va_config", {"kind": "va_config", "profile": profile,
            "entrypoint": entrypoint, "attributes": self.attributes})
    def record(self): return _resolve_json(self.address)
    def dispatch_unit(self): return default_space().dispatch_unit(self.address)

def create_config(profile, entrypoint, attributes=None):
    return Config(profile, entrypoint, attributes)

class Context:
    """vaCreateContext: a landed record bound to a config + surfaces."""
    def __init__(self, config, width, height, surface_addresses=()):
        self.config, self.width, self.height = config, int(width), int(height)
        self.surface_addresses = list(surface_addresses)
        self.address = _land_json("va_context", {"kind": "va_context",
            "config_address": config.address, "profile": config.profile,
            "entrypoint": config.entrypoint, "width": self.width, "height": self.height,
            "surface_addresses": self.surface_addresses})
    def record(self): return _resolve_json(self.address)

def create_context(config, width, height, surface_addresses=()):
    return Context(config, width, height, surface_addresses)

class Surface:
    """vaCreateSurfaces: lands as a payload. Declared width/height/
    format are kept as the payload's own encoding header (never
    promoted to another format); caller bytes follow the header."""
    def __init__(self, width, height, pixel_format="NV12", data=b""):
        self.width, self.height, self.pixel_format = int(width), int(height), pixel_format
        header = json.dumps({"kind": "va_surface", "width": self.width,
            "height": self.height, "format": pixel_format,
            "data_length": len(data)}, sort_keys=True).encode()
        self.address = default_space().land("va_surface", header + b"\n" + data)
    @classmethod
    def from_address(cls, address):
        obj = cls.__new__(cls); obj.address = address
        h = obj.header(); obj.width, obj.height, obj.pixel_format = h["width"], h["height"], h["format"]
        return obj
    def header(self):
        raw = default_space().resolve(self.address)
        return json.loads(raw.split(b"\n", 1)[0])
    def data(self):
        raw = default_space().resolve(self.address)
        return raw.split(b"\n", 1)[1]
    def dispatch_unit(self): return default_space().dispatch_unit(self.address)

def create_surfaces(width, height, pixel_format="NV12", count=1, data=b""):
    return [Surface(width, height, pixel_format, data) for _ in range(count)]

class Buffer:
    """vaCreateBuffer: lands as a payload; its type is a name on the
    record (slice/picture/parameter buffer types are data, not
    hardware submission queues)."""
    def __init__(self, buffer_type, data=b""):
        self.buffer_type = buffer_type
        header = json.dumps({"kind": "va_buffer", "buffer_type": buffer_type,
            "data_length": len(data)}, sort_keys=True).encode()
        self.address = default_space().land("va_buffer", header + b"\n" + data)
    def data(self):
        return default_space().resolve(self.address).split(b"\n", 1)[1]
    def header(self):
        return json.loads(default_space().resolve(self.address).split(b"\n", 1)[0])
    def dispatch_unit(self): return default_space().dispatch_unit(self.address)

def create_buffer(buffer_type, data=b""):
    return Buffer(buffer_type, data)

class PictureDispatch:
    """An in-progress vaBeginPicture…vaEndPicture sequence."""
    def __init__(self, context, target_surface):
        self.context, self.target = context, target_surface
        self.steps = [{"step": "begin_picture", "target_address": target_surface.address}]
        self.buffer_addresses = []
    def render(self, buffer):
        self.buffer_addresses.append(buffer.address)
        self.steps.append({"step": "render_picture", "buffer_address": buffer.address,
                           "buffer_type": buffer.buffer_type})
        return self
    def end(self, output_payload=b""):
        """vaEndPicture: land the declared output payload (caller-
        supplied STAND-IN for the decoded/encoded frame — no codec
        work happens here) and land the ordered dispatch record."""
        operation = ENTRYPOINT_OPERATION[self.context.config.entrypoint]
        out_addr = default_space().land("va_picture_output", bytes(output_payload))
        self.steps.append({"step": "end_picture", "operation": operation,
                           "output_address": out_addr})
        self.output_address = out_addr
        self.address = _land_json("va_picture_dispatch", {
            "kind": "va_picture_dispatch", "context_address": self.context.address,
            "profile": self.context.config.profile, "entrypoint": self.context.config.entrypoint,
            "operation": operation, "steps": self.steps,
            "buffer_addresses": list(self.buffer_addresses),
            "output_address": out_addr})
        return self
    def record(self): return _resolve_json(self.address)
    def output(self): return default_space().resolve(self.output_address)
    def dispatch_unit(self): return default_space().dispatch_unit(self.address)

def begin_picture(context, target_surface):
    return PictureDispatch(context, target_surface)
def render_picture(dispatch, buffer):
    return dispatch.render(buffer)
def end_picture(dispatch, output_payload=b""):
    return dispatch.end(output_payload)
