"""HDF5's core computational surface, ported onto the field layer v2.

What is ported, for real (pure Python stdlib, over resolved payloads):

* The object model — a file is a tree rooted at a group; groups hold
  groups, datasets and attributes. Every node is a landed payload;
  the file state (path -> node address) is one landed payload,
  re-landed on every change. No node is identified by a file offset:
  stock HDF5 identifies every object by its object-header address
  (a byte offset in the file, `haddr_t`); here identity is the
  dynamic 256-bit field address assigned as the node lands.
* Dataspaces — rank (0..32, stock `H5S_MAX_RANK`), current extent and
  maximum extent per dimension, element count as the extent product
  (a scalar space, rank 0, holds exactly 1 element).
* Datatype records — the stock class ids from `H5Tpublic.h`
  (INTEGER 0, FLOAT 1, TIME 2, STRING 3, BITFIELD 4, OPAQUE 5,
  COMPOUND 6, REFERENCE 7, ENUM 8, VLEN 9, ARRAY 10) with sizes:
  fixed-point and float by byte size, strings by declared length,
  compounds by packed member offsets.
* Hyperslab selections — start/stride/count/block expanded to the
  coordinate set by hand, with the stock selection operators SET and
  NOTB (set / set-difference) as exercised by the upstream example
  `h5ex_d_chunk.c`.
* The chunked layout — dataset dims tiled by chunk dims into a chunk
  grid; edge chunks are clipped to the extent; which chunks a
  hyperslab touches is computed from the selection coordinates.
* Dataset reads through a hyperslab: values returned in row-major
  coordinate order from the landed data payload, indexed by hand
  (row-major strides over the extent).

Not ported (named in the README): the on-disk format itself
(superblock / object-header bytes — examined in the teardown map,
not reproduced), the filter pipeline beyond naming, MPI-IO, the
tools corpus, the bindings, the VFD layer.
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space

H5S_MAX_RANK = 32  # src/H5Spublic.h:58

# Datatype class ids, src/H5Tpublic.h lines 31-42.
TYPE_CLASSES = {
    "integer": 0,
    "float": 1,
    "time": 2,
    "string": 3,
    "bitfield": 4,
    "opaque": 5,
    "compound": 6,
    "reference": 7,
    "enum": 8,
    "vlen": 9,
    "array": 10,
}


# --------------------------------------------------------------------------
# Dataspaces
# --------------------------------------------------------------------------

def make_dataspace(dims, maxdims=None):
    """A simple dataspace record: rank, current extent, max extent."""
    dims = [int(d) for d in dims]
    if len(dims) > H5S_MAX_RANK:
        raise ValueError(f"rank {len(dims)} exceeds H5S_MAX_RANK {H5S_MAX_RANK}")
    if any(d < 1 for d in dims):
        raise ValueError("extents start at 1: a zero extent does not exist here")
    if maxdims is None:
        maxdims = list(dims)
    maxdims = [None if m is None else int(m) for m in maxdims]
    if len(maxdims) != len(dims):
        raise ValueError("maxdims rank must match dims rank")
    for d, m in zip(dims, maxdims):
        if m is not None and m < d:
            raise ValueError("max extent below current extent")
    return {"rank": len(dims), "dims": dims, "maxdims": maxdims}


def num_elements(space) -> int:
    """Element count: the extent product; a scalar (rank 0) holds 1."""
    n = 1
    for d in space["dims"]:
        n *= d
    return n


def row_major_index(space, coord) -> int:
    """Flat index of a coordinate, by hand: strides are extent suffix products."""
    if len(coord) != space["rank"]:
        raise ValueError("coordinate rank mismatch")
    idx = 0
    stride = 1
    for axis in range(space["rank"] - 1, -1, -1):
        if not (1 <= coord[axis] + 1 and coord[axis] < space["dims"][axis]):
            raise ValueError(f"coordinate {coord} outside extent {space['dims']}")
        idx += coord[axis] * stride
        stride *= space["dims"][axis]
    return idx


# --------------------------------------------------------------------------
# Datatypes
# --------------------------------------------------------------------------

def make_datatype(cls, size=None, signed=None, members=None, length=None,
                  base=None, names=None):
    """A datatype record. Sizes are the documented byte sizes of the
    stock predefined types (H5T_STD_I32LE = 4, H5T_IEEE_F64LE = 8, ...)."""
    if cls not in TYPE_CLASSES:
        raise ValueError(f"unknown datatype class {cls!r}")
    rec = {"class": cls, "class_id": TYPE_CLASSES[cls]}
    if cls in ("integer", "bitfield"):
        if size is None or size < 1:
            raise ValueError("fixed-size types need a byte size >= 1")
        rec["size"] = int(size)
        rec["signed"] = bool(signed) if signed is not None else True
    elif cls == "float":
        if size is None or size < 1:
            raise ValueError("float types need a byte size >= 1")
        rec["size"] = int(size)
    elif cls == "string":
        if length is None or length < 1:
            raise ValueError("a string type needs a declared length >= 1")
        rec["size"] = int(length)
        rec["length"] = int(length)
    elif cls == "compound":
        if not members:
            raise ValueError("a compound type needs members")
        # Packed member offsets: first member at offset 0 (an offset is
        # data inside the record, not a state of the layer).
        recs = []
        off = 0
        for name, sub in members:
            recs.append({"name": name, "offset": off, "type": sub})
            off += sub["size"]
        rec["members"] = recs
        rec["size"] = off
    elif cls == "enum":
        if base is None or not names:
            raise ValueError("an enum type needs a base type and names")
        rec["base"] = base
        rec["size"] = base["size"]
        rec["values"] = {name: i + 1 - 1 for i, name in enumerate(names)}
        # values are data: first name maps to 0 as a *value*; the record
        # itself is a landed payload, never a zero state.
        rec["names"] = list(names)
    else:  # time, opaque, reference, vlen, array: size must be declared
        if size is None or size < 1:
            raise ValueError(f"{cls} types need a declared byte size >= 1")
        rec["size"] = int(size)
    return rec


# Predefined types used by the checks (documented sizes).
STD_I32LE = lambda: make_datatype("integer", size=4, signed=True)
STD_U8LE = lambda: make_datatype("integer", size=1, signed=False)
IEEE_F64LE = lambda: make_datatype("float", size=8)
IEEE_F32LE = lambda: make_datatype("float", size=4)


# --------------------------------------------------------------------------
# Hyperslabs
# --------------------------------------------------------------------------

def hyperslab_coords(space, start, stride, count, block):
    """Expand a regular hyperslab to its coordinate set, by hand.

    Per axis, block starts are start + k*stride for k in [0, count);
    each block covers block consecutive coordinates. (Stock defaults
    stride/block to 1 when NULL; here they are always explicit.)
    """
    rank = space["rank"]
    for vec, nm in ((start, "start"), (stride, "stride"), (count, "count"), (block, "block")):
        if len(vec) != rank:
            raise ValueError(f"{nm} rank mismatch")
        if any(v < 0 for v in vec) or any(v < 1 for v in stride) or \
           any(v < 1 for v in count) or any(v < 1 for v in block):
            raise ValueError("stride/count/block start at 1; start may be 0 as a coordinate")
    axes = []
    for a in range(rank):
        coords = []
        for k in range(count[a]):
            base = start[a] + k * stride[a]
            for b in range(block[a]):
                c = base + b
                if c >= space["dims"][a]:
                    raise ValueError("hyperslab extends past the extent")
                coords.append(c)
        axes.append(coords)
    out = [()]
    for a in range(rank):
        out = [prefix + (c,) for prefix in out for c in axes[a]]
    return sorted(out)


def select_hyperslab(space, op, start, stride, count, block, current=None):
    """Apply a selection operator. SET replaces; NOTB subtracts."""
    new = set(hyperslab_coords(space, start, stride, count, block))
    cur = set(current) if current is not None else set()
    if op == "SET":
        return sorted(new)
    if op == "NOTB":
        return sorted(cur - new)
    raise ValueError(f"operator {op!r} not ported (SET and NOTB are)")


# --------------------------------------------------------------------------
# Chunked layout
# --------------------------------------------------------------------------

def chunk_grid(space, chunk_dims):
    """Tile the extent by chunk dims. Returns chunk records in
    row-major grid order: grid coordinate, element offset of the
    chunk's first element, and its (edge-clipped) element count."""
    if len(chunk_dims) != space["rank"]:
        raise ValueError("chunk rank mismatch")
    if any(c < 1 for c in chunk_dims):
        raise ValueError("chunk extents start at 1")
    grid_dims = [math.ceil(d / c) for d, c in zip(space["dims"], chunk_dims)]
    chunks = []
    grid = [()]
    for a in range(space["rank"]):
        grid = [p + (g,) for p in grid for g in range(grid_dims[a])]
    for gcoord in grid:
        origin = tuple(g * c for g, c in zip(gcoord, chunk_dims))
        clipped = tuple(min(c, d - o) for c, d, o in zip(chunk_dims, space["dims"], origin))
        n = 1
        for x in clipped:
            n *= x
        chunks.append({"grid_coord": gcoord, "origin": origin,
                       "clipped_dims": clipped, "elements": n})
    return {"grid_dims": grid_dims, "chunks": chunks,
            "total_chunks": len(chunks)}


def chunks_touched(space, chunk_dims, coords):
    """Which chunks a selection touches: the sorted grid coordinates
    of every chunk containing at least one selected coordinate."""
    touched = set()
    for coord in coords:
        touched.add(tuple(c // cd for c, cd in zip(coord, chunk_dims)))
    return sorted(touched)


# --------------------------------------------------------------------------
# The object model — groups / datasets / attributes as landed records
# --------------------------------------------------------------------------

def _land(space, name, record) -> str:
    return space.land(name, json.dumps(record, sort_keys=True).encode("utf-8"))


def _resolve(space, address) -> dict:
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldFile:
    """An HDF5 file as a landed record tree.

    The root group lands first. Every group/dataset is a node payload;
    a dataset's raw values are their own payload (the data payload),
    and attributes are payloads attached to their owner's record by
    address. The file state payload maps paths to node addresses and
    is re-landed on every change — nothing is mutated in place, and
    no path or offset is an identity: paths are payload content, the
    address is the identity.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._state_addr = None
        self._build_bits = []

    # -- state ------------------------------------------------------------
    def _state(self):
        if self._state_addr is None:
            return {"root": None, "paths": {}}
        return _resolve(self.space, self._state_addr)

    def _commit(self, state):
        self._state_addr = _land(self.space, "hdf5:state", state)
        return self._state_addr

    @property
    def state_address(self):
        return self._state_addr

    @classmethod
    def adopt(cls, space, state_address):
        """Rebuild a file handle from a landed state address (the
        persistence gate: another process resolves the same tree)."""
        f = cls(space)
        f._state_addr = state_address
        return f

    # -- creation -----------------------------------------------------------
    def create_root(self):
        state = self._state()
        if state["root"] is not None:
            raise ValueError("file already has a root group")
        addr = _land(self.space, "hdf5:group:/",
                     {"kind": "group", "path": "/", "children": [], "attributes": {}})
        state["root"] = addr
        state["paths"]["/"] = addr
        self._build_bits.append(0)  # group bit on the build waveform
        return self._commit(state)

    def _parent(self, state, path):
        parent = path.rsplit("/", 1)[0] or "/"
        if parent not in state["paths"]:
            raise ValueError(f"parent group {parent!r} does not exist")
        return parent

    def create_group(self, path):
        state = self._state()
        if state["root"] is None:
            raise ValueError("create the root group first")
        if path in state["paths"]:
            raise ValueError(f"{path!r} already exists")
        self._parent(state, path)
        addr = _land(self.space, f"hdf5:group:{path}",
                     {"kind": "group", "path": path, "children": [], "attributes": {}})
        state["paths"][path] = addr
        self._build_bits.append(0)
        return self._commit(state)

    def create_dataset(self, path, datatype, dataspace, data=None, chunk_dims=None):
        state = self._state()
        if path in state["paths"]:
            raise ValueError(f"{path!r} already exists")
        self._parent(state, path)
        layout = None
        if chunk_dims is not None:
            layout = {"layout": "chunked", "chunk_dims": list(chunk_dims),
                      "grid": chunk_grid(dataspace, chunk_dims)}
        data_addr = None
        if data is not None:
            if len(data) != num_elements(dataspace):
                raise ValueError("data length must equal the dataspace element count")
            data_addr = _land(self.space, f"hdf5:data:{path}",
                              {"values": list(data)})
        addr = _land(self.space, f"hdf5:dataset:{path}",
                     {"kind": "dataset", "path": path, "datatype": datatype,
                      "dataspace": dataspace, "layout": layout,
                      "data_address": data_addr, "attributes": {}})
        state["paths"][path] = addr
        self._build_bits.append(1)  # dataset bit on the build waveform
        return self._commit(state)

    def set_attribute(self, path, name, datatype, values):
        state = self._state()
        if path not in state["paths"]:
            raise ValueError(f"{path!r} does not exist")
        node = _resolve(self.space, state["paths"][path])
        attr_addr = _land(self.space, f"hdf5:attribute:{path}:{name}",
                          {"kind": "attribute", "name": name,
                           "datatype": datatype, "values": list(values)})
        node["attributes"][name] = attr_addr
        new_addr = _land(self.space, f"hdf5:{node['kind']}:{path}", node)
        state["paths"][path] = new_addr
        return self._commit(state)

    # -- reading ------------------------------------------------------------
    def node(self, path):
        state = self._state()
        return _resolve(self.space, state["paths"][path])

    def node_address(self, path):
        return self._state()["paths"][path]

    def paths(self):
        return sorted(self._state()["paths"].keys())

    def attribute(self, path, name):
        node = self.node(path)
        return _resolve(self.space, node["attributes"][name])

    def read_all(self, path):
        node = self.node(path)
        if node["kind"] != "dataset" or node["data_address"] is None:
            raise ValueError(f"{path!r} holds no data payload")
        return _resolve(self.space, node["data_address"])["values"]

    def read_hyperslab(self, path, start, stride, count, block):
        """Values at the selected coordinates, in row-major order."""
        node = self.node(path)
        values = self.read_all(path)
        coords = hyperslab_coords(node["dataspace"], start, stride, count, block)
        return [values[row_major_index(node["dataspace"], c)] for c in coords]

    def land_build_log(self):
        """The build history as a dynamic-binary-waveform payload:
        one bit per created node (1 = dataset, 0 = group)."""
        return self.space.land_waveform("hdf5:build-log", self._build_bits)

    def build_bits(self):
        return list(self._build_bits)
