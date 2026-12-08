"""Pipe resources re-expressed over the field layer.

Stock Mesa: a `pipe_resource` is created by one driver's resource
layer and is, before anything else, a residency handle — the buffer
or texture must be resident in that chip's VRAM/GTT (P6), reached
through that driver's winsys (P4), in a format the driver's format
table translated from the requested pipe_format (P7).
`transfer_map` stages a CPU-visible box copy out of the resource;
`transfer_unmap` stages it back.

Field version: a resource lands once, as a payload in the one space.
Its handle IS its 256-bit field address. The requested format is
recorded in the payload's own header as its encoding and is kept
end to end — never translated, never promoted. There is no winsys
and no residency: an address resolves or it does not.
`transfer_map` = resolve; `transfer_unmap` = land (a modified
transfer lands as a new payload with a new address, the original
unchanged — the same write semantics as the other field builds).
"""
from __future__ import annotations

import json
import struct

from .field_layer import default_space
from .screen import FORMAT_BPP


def _encode(meta, data):
    header = json.dumps(meta, sort_keys=True).encode()
    return struct.pack("<I", len(header)) + header + bytes(data)


def _decode(payload):
    (hl,) = struct.unpack("<I", payload[:4])
    meta = json.loads(payload[4:4 + hl])
    return meta, payload[4 + hl:]


class Resource:
    """A landed buffer or texture. `handle` IS the field address."""

    def __init__(self, address, space=None):
        self._space = space or default_space()
        self.address = address
        self.handle = address
        meta, _ = _decode(self._space.resolve(address))
        self.name = meta["name"]
        self.kind = meta["kind"]            # "buffer" | "texture"
        self.format = meta["format"]        # the payload's own encoding
        self.size = meta["size"]            # payload data bytes
        self.width = meta.get("width", 0)
        self.height = meta.get("height", 0)
        self.depth = meta.get("depth", 0)
        self.usage = meta.get("usage", "")

    @classmethod
    def from_address(cls, address, space=None):
        return cls(address, space=space)

    def read(self):
        _, data = _decode(self._space.resolve(self.address))
        return data

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)


def create_buffer(name, size, fmt="R8_UNORM", data=b"", usage="",
                  space=None):
    """Land a buffer resource of `size` bytes in format `fmt`."""
    if fmt not in FORMAT_BPP:
        raise ValueError(f"format {fmt!r} is not a declared encoding")
    if len(data) > size:
        raise ValueError("data larger than buffer size")
    padded = bytes(data) + b"\x00" * (size - len(data))
    sp = space or default_space()
    meta = {"name": name, "kind": "buffer", "format": fmt, "size": size,
            "usage": usage}
    return Resource(sp.land(name, _encode(meta, padded)), space=sp)


def create_texture(name, width, height, fmt, depth=1, data=b"",
                   usage="", space=None):
    """Land a texture resource; size is width*height*depth*bpp(fmt),
    computed from the recorded format — the format is not converted."""
    if fmt not in FORMAT_BPP:
        raise ValueError(f"format {fmt!r} is not a declared encoding")
    size = width * height * depth * FORMAT_BPP[fmt]
    if data and len(data) != size:
        raise ValueError("texture data does not match declared dimensions")
    payload = bytes(data) if data else b"\x00" * size
    sp = space or default_space()
    meta = {"name": name, "kind": "texture", "format": fmt, "size": size,
            "width": width, "height": height, "depth": depth,
            "usage": usage}
    return Resource(sp.land(name, _encode(meta, payload)), space=sp)


class Transfer:
    """A mapped transfer: the resolved bytes, held for editing.

    Stock transfers stage a box through a driver transfer object;
    here the transfer holds the resolved payload bytes directly.
    """

    def __init__(self, resource, data):
        self.resource = resource
        self.data = bytearray(data)


def transfer_map(resource):
    """Map = resolve the resource's payload by its address."""
    return Transfer(resource, resource.read())


def transfer_unmap(transfer):
    """Unmap = land. A modified transfer lands as a new payload and
    returns the new Resource (new address); the original resource is
    unchanged. An unmodified transfer returns the original resource."""
    res = transfer.resource
    if bytes(transfer.data) == res.read():
        return res
    if len(transfer.data) != res.size:
        raise ValueError("transfer size changed; resources do not resize")
    sp = res._space
    meta = {"name": res.name, "kind": res.kind, "format": res.format,
            "size": res.size, "width": res.width, "height": res.height,
            "depth": res.depth, "usage": res.usage}
    return Resource(sp.land(res.name, _encode(meta, bytes(transfer.data))),
                    space=sp)
