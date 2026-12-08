"""Atomic commits as one landed record.

Stock kernel DRM: an atomic commit (drm_atomic.c, drm_atomic_helper.c,
drm_atomic_uapi.c) stages a property set across CRTCs/connectors/
planes, runs check/commit state-machine phases against hardware,
and swaps state at vblank.

Field version: an atomic commit is one landed record of the property
set applied, in the order given. Resolution by address returns
exactly that record. No check/commit phases, no vblank, no hardware.
"""
from __future__ import annotations
import json
from .field_layer import default_space

class AtomicCommit:
    def __init__(self, address, record, space=None):
        self.address = address; self.handle = address; self._record = record
        self._space = space or default_space()
    @classmethod
    def from_address(cls, address, space=None):
        sp = space or default_space()
        return cls(address, json.loads(sp.resolve(address)), space=sp)
    def record(self): return json.loads(json.dumps(self._record))
    def properties(self): return self.record()["properties"]
    def kms_address(self): return self.record()["kms_address"]
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def atomic_commit(kms, properties, name="atomic-commit", space=None):
    """Land one commit record. `properties` is an ordered list of
    {"object_id":…, "property":…, "value":…} dicts, kept in order."""
    sp = space or default_space()
    props = json.loads(json.dumps(list(properties)))
    record = {"kind": "atomic_commit",
              "kms_address": kms.address if hasattr(kms, "address") else kms,
              "properties": props}
    addr = sp.land(name, json.dumps(record).encode())
    return AtomicCommit(addr, record, space=sp)
