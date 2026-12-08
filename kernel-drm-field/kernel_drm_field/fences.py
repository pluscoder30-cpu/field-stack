"""Syncobj / dma-fence as ordering records resolvable by address.

Stock kernel DRM: syncobjs (drm_syncobj.c) and dma-fences
(drivers/dma-buf/dma-fence*, adjacent to this scope — see teardown
map) are bound to hardware timelines: a fence signals when GPU work
reaches a point on a hardware queue, and waits block on it.

Field version: a fence/syncobj is an ordering record landed in the
space — what it orders after, and whether it is recorded signalled.
Resolving its address returns the record. No hardware timeline, no
blocking wait: `wait` is resolution.
"""
from __future__ import annotations
import json
from .field_layer import default_space

class FenceRecord:
    def __init__(self, address, record, space=None):
        self.address = address; self.handle = address; self._record = record
        self._space = space or default_space()
    @classmethod
    def from_address(cls, address, space=None):
        sp = space or default_space()
        return cls(address, json.loads(sp.resolve(address)), space=sp)
    def record(self): return json.loads(json.dumps(self._record))
    def seqno(self): return self.record()["seqno"]
    def after(self): return self.record()["after"]
    def signalled(self): return self.record()["signalled"]
    def wait(self): return self.record()  # resolution, not a hardware wait
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def create_fence(seqno, after=None, signalled=False, name="fence", space=None):
    sp = space or default_space()
    record = {"kind": "fence", "seqno": int(seqno),
              "after": after.address if hasattr(after, "address") else after,
              "signalled": bool(signalled)}
    addr = sp.land(name, json.dumps(record).encode())
    return FenceRecord(addr, record, space=sp)

def create_syncobj(seqno=0, after=None, signalled=False, name="syncobj", space=None):
    f = create_fence(seqno, after=after, signalled=signalled, name=name, space=space)
    return f

def signal_fence(fence, space=None):
    """Land a new record for the same ordering point, signalled.

    The original record is unchanged (landed payloads are immutable);
    signalling is a new landed record, as a GEM write is.
    """
    sp = space or (fence._space if isinstance(fence, FenceRecord) else default_space())
    rec = fence.record() if isinstance(fence, FenceRecord) else dict(fence)
    rec["signalled"] = True
    addr = sp.land("fence", json.dumps(rec).encode())
    return FenceRecord(addr, rec, space=sp)

def resolve_fence(address, space=None):
    return FenceRecord.from_address(address, space=space)
