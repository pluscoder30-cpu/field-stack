"""Buffer objects re-expressed over the field layer.

Stock libdrm: a GEM handle is a small integer naming a buffer resident
in kernel-managed VRAM, created/mapped/destroyed by ioctls on an open
device-node fd (DRM_IOCTL_GEM_CREATE / GEM_MMAP / GEM_CLOSE, prime
fd-passing via DRM_IOCTL_PRIME_HANDLE_TO_FD / FD_TO_HANDLE).

Field version: a buffer object lands as a field payload and its handle
IS its 256-bit field address. Map/unmap = resolve. Prime export/import
= sharing that address between records in the one space — no fd.
"""
from __future__ import annotations
import json, struct
from .field_layer import default_space

def _encode(name, size, data):
    if len(data) > size: raise ValueError("data larger than buffer size")
    padded = bytes(data) + b"\x00" * (size - len(data))
    header = json.dumps({"name": name, "size": size, "kind": "buffer"}).encode()
    return struct.pack("<I", len(header)) + header + padded

def _decode(payload):
    (hl,) = struct.unpack("<I", payload[:4])
    meta = json.loads(payload[4:4+hl])
    return meta, payload[4+hl:4+hl+meta["size"]]

class BufferObject:
    def __init__(self, address, space=None):
        self._space = space or default_space()
        self.address = address
        self.handle = address  # handle IS the field address
        meta, _ = _decode(self._space.resolve(address))
        self.name = meta["name"]; self.size = meta["size"]
    @classmethod
    def from_address(cls, address, space=None): return cls(address, space=space)
    def read(self, offset=0, length=None):
        _, data = _decode(self._space.resolve(self.address))
        if offset < 0 or offset > self.size: raise IndexError("read offset out of bounds")
        return data[offset:] if length is None else data[offset:offset+length]
    def write(self, data, offset=0):
        """Write lands a new payload; returns a new BufferObject (new handle/address)."""
        _, cur = _decode(self._space.resolve(self.address))
        if offset < 0 or offset + len(data) > self.size: raise ValueError("write out of bounds")
        new = cur[:offset] + bytes(data) + cur[offset+len(data):]
        addr = self._space.land(self.name, _encode(self.name, self.size, new))
        return BufferObject(addr, space=self._space)
    def map(self): return self.read()
    def unmap(self): return None
    def export_prime(self): return {"prime_token": self.address, "name": self.name, "size": self.size}
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def create_buffer(name, size, data=b"", space=None):
    sp = space or default_space()
    addr = sp.land(name, _encode(name, size, bytes(data)))
    return BufferObject(addr, space=sp)

def import_prime(token, space=None):
    """Import a prime-shared buffer: same address, second record, no fd passing."""
    if isinstance(token, dict): token = token["prime_token"]
    return BufferObject.from_address(token, space=space)
