"""GEM objects, kernel side, re-expressed over the field layer.

Stock kernel DRM: DRM_IOCTL_GEM_CREATE allocates a buffer object
resident under TTM placement domains (VRAM / GTT / system), names it
with a small-integer handle per open file, and maps/frees it by ioctl
(drm_gem.c, drm_prime.c, drm_vma_manager.c, drm_mm.c).

Field version: there is no kernel and no userspace — one space. A GEM
object lands as a field payload and its handle IS its 256-bit field
address, exactly the handle wave 1's libdrm-field established from
the userspace side. TTM placement survives only as a record naming
the address: placement has no tiers in the field.
"""
from __future__ import annotations
import json, struct
from .field_layer import default_space

def _encode(name, size, data):
    if len(data) > size: raise ValueError("data larger than GEM object size")
    padded = bytes(data) + b"\x00" * (size - len(data))
    header = json.dumps({"name": name, "size": size, "kind": "gem_object"}).encode()
    return struct.pack("<I", len(header)) + header + padded

def _decode(payload):
    (hl,) = struct.unpack("<I", payload[:4])
    meta = json.loads(payload[4:4+hl])
    return meta, payload[4+hl:4+hl+meta["size"]]

class GemObject:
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
        """Write lands a new payload; returns a new GemObject (new handle/address)."""
        _, cur = _decode(self._space.resolve(self.address))
        if offset < 0 or offset + len(data) > self.size: raise ValueError("write out of bounds")
        new = cur[:offset] + bytes(data) + cur[offset+len(data):]
        addr = self._space.land(self.name, _encode(self.name, self.size, new))
        return GemObject(addr, space=self._space)
    def placement(self):
        """TTM placement, as a record only: it names the address.

        Stock TTM chooses a placement domain (VRAM/GTT/system) and
        migrates/evicts between them. In the field there is one space
        and no tiers, so the record carries the address and no domain.
        """
        return {"kind": "ttm_placement_record", "address": self.address,
                "handle": self.handle, "placement": "field_space", "domains": []}
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def create_gem_object(name, size, data=b"", space=None):
    sp = space or default_space()
    addr = sp.land(name, _encode(name, size, bytes(data)))
    return GemObject(addr, space=sp)

def placement_record(gem):
    return gem.placement()
