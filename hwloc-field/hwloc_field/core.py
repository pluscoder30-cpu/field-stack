"""hwloc's topology model, field-converted.

Stock hwloc discovers the silicon machine by probing the OS
(sysfs/procfs on Linux, sysctl on BSD, SetupAPI on Windows, ... —
one backend file per OS in hwloc/topology-*.c), then builds a tree
of hwloc_obj records in host RAM: machine -> package -> cache ->
core -> PU, each object carrying an os_index (the OS's number), a
logical_index (its position among siblings of its type, assigned by
traversal), a gp_index (global persistent index), and a cpuset
bitmap over PU os_indexes. Queries walk the RAM tree; binding calls
hand cpusets back to the OS scheduler.

Here there is nothing to probe and no RAM tree. The constitution is
declared (the shared layer's 356 units), and a topology is a set of
landed payloads: one JSON record per object at its own 256-bit field
address, plus one index payload naming the root and every address.
All queries resolve payloads from the space. Index arithmetic
(os_index / logical_index / gp_index) is the portable math of the
model and is ported exactly; the discovery backends, the binding
calls, XML import/export and lstopo are omitted by name (README).

No zero state: gp_index starts at 1 (hwloc's own gp_index is also
never the identity of "nothing" — here the start-at-1 is explicit),
logical/os indexes are data values inside records (an os_index of 0
is the OS's label for a PU, carried as data, not a layer state).
"""
from __future__ import annotations

import json

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    default_space,
)

# hwloc object types carried here (include/hwloc.h hwloc_obj_type_t).
OBJ_TYPES = (
    "machine", "package", "die", "core", "pu",
    "l1cache", "l2cache", "l3cache", "l4cache", "l5cache",
    "l1icache", "l2icache", "l3icache",
    "group", "numanode", "bridge", "pci_device", "os_device", "misc",
)
CACHE_TYPES = {"l1cache", "l2cache", "l3cache", "l4cache", "l5cache",
               "l1icache", "l2icache", "l3icache"}


# --------------------------------------------------------------------------
# cpuset bitmaps — hwloc/bitmap.c + include/hwloc/bitmap.h, portable math.
# A bitmap is a frozenset of indexes (PU os_indexes for a cpuset).
# hwloc_bitmap_weight/first/last return -1 on an empty bitmap; here an
# empty bitmap's first/last are host-language None (no -1 sentinel,
# no fabricated index) and weight is 0 as a count, which is data.
# --------------------------------------------------------------------------

def bitmap_set(bm, i):
    return frozenset(bm) | {i}


def bitmap_clr(bm, i):
    return frozenset(bm) - {i}


def bitmap_isset(bm, i):
    return i in bm


def bitmap_and(a, b):
    return frozenset(a) & frozenset(b)


def bitmap_or(a, b):
    return frozenset(a) | frozenset(b)


def bitmap_xor(a, b):
    return frozenset(a) ^ frozenset(b)


def bitmap_weight(bm):
    return len(bm)


def bitmap_first(bm):
    return min(bm) if bm else None


def bitmap_last(bm):
    return max(bm) if bm else None


def bitmap_singlify(bm):
    """hwloc_bitmap_singlify: keep only the first set bit."""
    f = bitmap_first(bm)
    return frozenset() if f is None else frozenset({f})


def land_bitmap(space, name, bm):
    payload = json.dumps({"kind": "cpuset", "bits": sorted(bm)}).encode()
    return space.land(name, payload)


def resolve_bitmap(space, address):
    rec = json.loads(space.resolve(address).decode())
    if rec.get("kind") != "cpuset":
        raise ValueError("address does not hold a cpuset bitmap")
    return frozenset(rec["bits"])


# --------------------------------------------------------------------------
# Topology: a tree of landed object records.
#
# Build spec (nested dicts, mirroring hwloc's synthetic description
# "pack:2 core:2 pu:2" — hwloc doc/hwloc.doxy and tests use exactly
# this shape of hand-drawn machine):
#   {"type": "machine", "children": [ ... ]}
# A "pu" spec may carry "os_index"; if absent, PUs take os_indexes in
# traversal order 0,1,2,... exactly as a simple OS enumeration would.
# Non-PU objects may carry "os_index" too (e.g. NUMA nodes); absent
# means None (hwloc uses (unsigned)-1 for "no OS index" on most
# non-PU objects — here absence is None, never a magic number).
# Cache specs may carry "size" (bytes) and "depth_level" in attrs.
# --------------------------------------------------------------------------

class Topology:
    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._objects = {}          # gp_index -> record dict
        self._addresses = {}        # gp_index -> field address
        self.root_gp = None
        self.index_address = None

    # -- construction ------------------------------------------------------
    def build(self, spec):
        counter = {"gp": 0, "pu_os_auto": 0}
        logical_counts = {}

        def walk(node, parent_gp):
            counter["gp"] += 1            # gp_index starts at 1
            gp = counter["gp"]
            otype = node["type"]
            if otype not in OBJ_TYPES:
                raise ValueError(f"unknown hwloc object type {otype!r}")
            logical = logical_counts.get(otype, 0)
            logical_counts[otype] = logical + 1
            os_index = node.get("os_index")
            if otype == "pu" and os_index is None:
                os_index = counter["pu_os_auto"]
            if otype == "pu":
                counter["pu_os_auto"] = max(counter["pu_os_auto"], os_index + 1)
            rec = {
                "kind": "hwloc_obj",
                "type": otype,
                "gp_index": gp,
                "logical_index": logical,
                "os_index": os_index,
                "parent_gp": parent_gp,
                "children_gp": [],
                "cpuset": [],              # filled after the walk
                "attrs": dict(node.get("attrs", {})),
            }
            self._objects[gp] = rec
            for child in node.get("children", []):
                rec["children_gp"].append(walk(child, gp))
            return gp

        self.root_gp = walk(spec, None)
        # cpuset of an object = os_indexes of its descendant PUs
        # (hwloc_obj->cpuset semantics; a PU's cpuset is itself).
        def fill_cpuset(gp):
            rec = self._objects[gp]
            if rec["type"] == "pu":
                rec["cpuset"] = [rec["os_index"]]
            else:
                bits = []
                for c in rec["children_gp"]:
                    bits.extend(fill_cpuset(c))
                rec["cpuset"] = sorted(bits)
            return rec["cpuset"]

        fill_cpuset(self.root_gp)
        # Land every record, then the index.
        for gp in sorted(self._objects):
            rec = self._objects[gp]
            payload = json.dumps(rec, sort_keys=True).encode()
            self._addresses[gp] = self.space.land(
                f"hwloc:obj:{rec['type']}:{gp}", payload)
        index = {
            "kind": "hwloc_topology_index",
            "root_gp": self.root_gp,
            "addresses": {str(gp): self._addresses[gp]
                          for gp in sorted(self._addresses)},
        }
        self.index_address = self.space.land(
            "hwloc:topology-index", json.dumps(index, sort_keys=True).encode())
        return self

    @classmethod
    def from_index_address(cls, address, space=None):
        topo = cls(space=space)
        idx = json.loads(topo.space.resolve(address).decode())
        if idx.get("kind") != "hwloc_topology_index":
            raise ValueError("address does not hold a topology index")
        topo.index_address = address
        topo.root_gp = idx["root_gp"]
        for gp_s, addr in idx["addresses"].items():
            rec = json.loads(topo.space.resolve(addr).decode())
            topo._objects[int(gp_s)] = rec
            topo._addresses[int(gp_s)] = addr
        return topo

    # -- queries (all over resolved records) --------------------------------
    def __len__(self):
        return len(self._objects)

    def object_address(self, gp):
        return self._addresses[gp]

    def get(self, gp):
        return json.loads(self.space.resolve(self._addresses[gp]).decode())

    def objects_by_type(self, otype):
        out = [self.get(gp) for gp in sorted(self._objects)
               if self._objects[gp]["type"] == otype]
        out.sort(key=lambda r: r["logical_index"])
        return out

    def count_by_type(self, otype):
        return sum(1 for r in self._objects.values() if r["type"] == otype)

    def get_obj_by_logical_index(self, otype, logical_index):
        for gp in sorted(self._objects):
            rec = self._objects[gp]
            if rec["type"] == otype and rec["logical_index"] == logical_index:
                return self.get(gp)
        return None

    def get_pu_by_os_index(self, os_index):
        for gp in sorted(self._objects):
            rec = self._objects[gp]
            if rec["type"] == "pu" and rec["os_index"] == os_index:
                return self.get(gp)
        return None

    def cpuset_of(self, gp):
        return frozenset(self.get(gp)["cpuset"])

    def depth(self):
        def d(gp):
            rec = self._objects[gp]
            if not rec["children_gp"]:
                return 1
            return 1 + max(d(c) for c in rec["children_gp"])
        return d(self.root_gp)

    def root(self):
        return self.get(self.root_gp)


# --------------------------------------------------------------------------
# The constitution topology: the field build's topology IS the v2
# layer's dispatch table. One machine object; its 356 children are
# the dispatch units, numbered exactly as field_layer.dispatch_unit
# numbers them: units 0..3 field GPUs, 4..99 field cores,
# 100..355 aux units.
# --------------------------------------------------------------------------

def unit_kind(unit):
    """The layer's own numbering (field_layer.dispatch_unit)."""
    if unit < FIELD_GPU_UNITS:
        return "field_gpu"
    if unit < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
        return "field_core"
    return "field_aux"


def build_constitution_topology(space=None):
    children = []
    for unit in range(FIELD_UNITS_TOTAL):
        children.append({
            "type": "os_device",
            "os_index": unit,
            "attrs": {"unit": unit, "unit_kind": unit_kind(unit)},
        })
    spec = {"type": "machine",
            "attrs": {"constitution_units": FIELD_UNITS_TOTAL},
            "children": children}
    return Topology(space=space).build(spec)


def hand_machine_spec():
    """The hand-drawn machine used by the checks.

    Shape (hwloc synthetic style "pack:2 l3:1 core:2 l2:1 pu:2",
    caches shared per parent as in real hwloc trees):
      machine
      |- package os-                     L3 cache under each package
      |   |- core - L2 - PU, PU
      |   |- core - L2 - PU, PU
      |- package ... (same)
    PU os_indexes are socket-interleaved [0,4,1,5, 2,6,3,7] in
    traversal order — the classic OS enumeration on a 2-socket box,
    and the reason os_index != logical_index matters.
    """
    pu_os = iter([0, 4, 1, 5, 2, 6, 3, 7])

    def core():
        return {"type": "core", "children": [
            {"type": "l2cache", "attrs": {"size": 262144}, "children": [
                {"type": "pu", "os_index": next(pu_os)},
                {"type": "pu", "os_index": next(pu_os)},
            ]},
        ]}

    def package():
        return {"type": "package", "children": [
            {"type": "l3cache", "attrs": {"size": 8388608},
             "children": [core(), core()]},
        ]}

    return {"type": "machine", "children": [package(), package()]}
