"""The HNSW algorithm, field-converted — a genuine port, at toy scale.

Stock hnswlib is one C++ header library (hnswlib/hnswalg.h, 63,898 B)
wrapped around silicon: the graph lives in one flat malloc'd array
(`data_level0_memory_`, sized for `max_elements` up front) plus
per-element malloc'd upper-layer link lists, elements are identified
by a sequential internal id handed out by an atomic counter, labels
resolve through a stored `std::unordered_map` lookup table
(`label_lookup_`), distances are computed by SIMD specializations
(AVX-512/AVX/SSE/NEON) selected at runtime by CPU probing into a
function pointer, and concurrent builds are coordinated by arrays of
mutexes. See the package README for the full replaced/omitted tables.

This field version ports the algorithm itself — the portable math —
once, in pure Python stdlib, over payloads landed in Chris Ayotte's
field layer v2:

* An **element** is a landed payload (JSON: label, vector, level).
  Its identity is the dynamic 256-bit field address assigned as it
  lands — not a sequential internal id, and not its label. The label
  is payload data, carried inside the element payload.
* A node's **edges live in an adjacency payload**: one landed payload
  per element holding its per-layer neighbour *addresses*. The graph
  is payloads, resolved by address. Connecting or pruning never
  mutates a payload in place: the changed adjacency is a NEW landing,
  and the index state payload names the current one (history is the
  address chain).
* The **index state** (entry point address, max level, element
  addresses in insertion order, label → element address, element →
  adjacency address) is itself one landed payload, re-landed on every
  add. The index object holds only that state payload's address.
* The **build log's binary state rides the dynamic binary waveform**:
  one bit per add — high if that add raised the entry point (a new
  maximum level), low otherwise — landed as a phase track via
  `land_waveform` and decoded with `waveform_bits`. There is no
  stored-static lookup table to believe: label resolution reads the
  state payload, and trust is the layer's live agreement
  (`verify_address`), recomputed, not stored.

THE RHYME, HANDLED HONESTLY: HNSW finds neighbours by walking a
graph; the field layer resolves payloads by hash. This build does
NOT claim the hash replaces the search. The search below is the
ported HNSW algorithm — greedy layer descent, ef-bounded best-first
layer search, and the stock neighbour-selection heuristic — walking
edges between payloads. The addressing is where its data lives:
every node, edge list, and state record is a landed payload resolved
by its 256-bit address. The graph is the payload graph; the walk is
the algorithm's, the residence is the field layer's.

Level assignment is the documented stock rule: with
``mult = 1 / ln(M)``, a level is ``int(-ln(u) * mult)`` for u uniform
in (0, 1) (hnswalg.h: `mult_ = 1 / log(1.0 * M_)`, `getRandomLevel`:
``-log(distribution(level_generator_)) * reverse_size``). The RNG is
seeded (`random.Random(seed)`, the analogue of stock's seeded
`level_generator_`) so checks are deterministic. One stock edge is
handled by the physics: u == 0.0 would make -ln(u) infinite — zero
does not exist, so a zero draw is redrawn, never landed on.

Distances are the documented stock spaces, scalar form:
``l2`` is squared L2 (stock `L2Sqr`), ``ip`` is 1 - inner product
(stock `InnerProductDistance`), and ``cosine`` is 1 - cos(theta),
the Python bindings' documented cosine space (ip over normalised
vectors). The SIMD specializations behind stock's distance function
pointer are omitted by name (see README) — the scalar math is the
same math.
"""

from __future__ import annotations

import heapq
import json
import math
import random

from .field_layer import default_space, waveform_bits

SPACES = ("l2", "ip", "cosine")


# -- the documented distance functions (scalar forms) ---------------------------

def l2_sqr(a, b) -> float:
    """Squared L2 distance — stock space_l2.h's L2Sqr, scalar form."""
    return sum((x - y) ** 2 for x, y in zip(a, b))


def inner_product(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def ip_distance(a, b) -> float:
    """Stock space_ip.h's InnerProductDistance: 1 - inner product."""
    return 1.0 - inner_product(a, b)


def cosine_distance(a, b) -> float:
    """1 - cos(theta). A zero vector has no direction to measure —
    and zero does not exist in this model — so it is refused, where
    the stock code would divide by a zero norm."""
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        raise ValueError("cosine distance is undefined for a zero vector")
    return 1.0 - inner_product(a, b) / (na * nb)


def distance(space_name: str, a, b) -> float:
    if space_name == "l2":
        return l2_sqr(a, b)
    if space_name == "ip":
        return ip_distance(a, b)
    if space_name == "cosine":
        return cosine_distance(a, b)
    raise ValueError(f"unknown space {space_name!r}")


def level_for_uniform(u: float, mult: float) -> int:
    """The documented level rule: int(-ln(u) * mult), u in (0, 1)."""
    if not 0.0 < u < 1.0:
        raise ValueError("level draw must be in (0, 1) — zero does not exist")
    return int(-math.log(u) * mult)


def _land_json(space, name: str, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address: str):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldHNSWIndex:
    """An HNSW index whose entire graph lives in the address space.

    The object holds no graph state — only the address of the current
    index-state payload (and the seeded level RNG, the construction
    apparatus, analogue of stock's `level_generator_`). Every read
    resolves payloads by address; every change lands new payloads.
    """

    def __init__(self, dim: int, space: str = "l2", M: int = 16,
                 ef_construction: int = 200, seed: int = 100, space_obj=None):
        if dim < 1:
            raise ValueError("dim must be >= 1")
        if space not in SPACES:
            raise ValueError(f"space must be one of {SPACES}")
        if M < 2:
            raise ValueError("M must be >= 2 (mult = 1/ln(M) needs ln(M) > 0)")
        self.dim = dim
        self.space_name = space
        self.M = M
        self.maxM = M            # stock maxM_  (layers > 0)
        self.maxM0 = 2 * M       # stock maxM0_ (layer 0)
        self.ef_construction = max(ef_construction, M)  # stock: max(ef_construction, M_)
        self.ef = 10             # stock's initial ef_
        self.mult = 1.0 / math.log(1.0 * M)   # stock mult_
        self._rng = random.Random(seed)
        self.space = space_obj if space_obj is not None else default_space()
        self._state_addr = None  # no state payload exists until the first element lands

    @classmethod
    def adopt(cls, space_obj, state_address: str) -> "FieldHNSWIndex":
        """Re-open an index from its landed state payload (e.g. in a
        fresh process, against the same store). Parameters are read
        from the state payload itself, not re-declared."""
        st = _resolve_json(space_obj, state_address)
        if st.get("type") != "index_state":
            raise ValueError("address does not resolve to an index state")
        idx = cls(st["dim"], st["space"], st["M"], st["ef_construction"],
                  seed=1, space_obj=space_obj)
        idx._state_addr = state_address
        return idx

    # -- state / payload access -------------------------------------------------

    def _state(self):
        if self._state_addr is None:
            return None
        return _resolve_json(self.space, self._state_addr)

    def state_address(self):
        return self._state_addr

    def __len__(self) -> int:
        st = self._state()
        return 0 if st is None else len(st["elements"])

    def _element(self, address: str) -> dict:
        obj = _resolve_json(self.space, address)
        if obj.get("type") != "element":
            raise ValueError("address does not resolve to an element")
        return obj

    def _vector(self, address: str):
        return self._element(address)["vector"]

    def _adjacency(self, state: dict, element_addr: str) -> list:
        """Layers of a landed element, resolved from its adjacency payload."""
        obj = _resolve_json(self.space, state["adjacency"][element_addr])
        if obj.get("type") != "adjacency":
            raise ValueError("address does not resolve to an adjacency")
        return obj["layers"]

    def _land_adjacency(self, element_addr: str, layers) -> str:
        return _land_json(self.space, f"adj:{element_addr[:12]}",
                          {"type": "adjacency", "element": element_addr,
                           "layers": [list(layer) for layer in layers]})

    def _land_state(self, elements, labels, adjacency, entry_point,
                    max_level, bits) -> str:
        wave = self.space.land_waveform("buildlog", bits)
        return _land_json(self.space, "index_state", {
            "type": "index_state", "dim": self.dim, "space": self.space_name,
            "M": self.M, "ef_construction": self.ef_construction,
            "elements": elements, "labels": labels, "adjacency": adjacency,
            "entry_point": entry_point, "max_level": max_level,
            "build_waveform": wave})

    def element_address(self, label) -> str:
        st = self._state()
        if st is None or str(label) not in st["labels"]:
            raise KeyError(f"no element with label {label!r}")
        return st["labels"][str(label)]

    def get_vector(self, label):
        return list(self._vector(self.element_address(label)))

    def get_level(self, label) -> int:
        return self._element(self.element_address(label))["level"]

    def neighbours(self, label, layer: int = 0) -> list:
        """The element's neighbour labels at a layer, resolved by address."""
        st = self._state()
        addr = self.element_address(label)
        layers = self._adjacency(st, addr)
        if layer >= len(layers):
            return []
        return [self._element(a)["label"] for a in layers[layer]]

    def entry_point_label(self):
        st = self._state()
        if st is None:
            return None
        return self._element(st["entry_point"])["label"]

    def max_level(self) -> int:
        st = self._state()
        return -1 if st is None else st["max_level"]

    def build_bits(self) -> list:
        """The build log's binary state, decoded from its waveform track:
        one bit per add, high iff that add raised the entry point."""
        st = self._state()
        if st is None:
            return []
        phases = json.loads(self.space.resolve(st["build_waveform"]).decode("utf-8"))
        return waveform_bits(phases)

    # -- the ported algorithm -----------------------------------------------------
    # The three walkers take `adj_of(element_addr) -> layers` so the same
    # code walks landed payloads (queries, and construction reads) and,
    # during one insertion, the working layer lists that are landed as
    # new payloads before `add` returns. Nothing persists in the
    # working lists; they are the analogue of stock's in-RAM link lists
    # mid-insert, before the locks release.

    def _draw_level(self) -> int:
        u = self._rng.random()
        while u == 0.0:      # zero does not exist: redraw, never land on it
            u = self._rng.random()
        return level_for_uniform(u, self.mult)

    def _search_layer(self, query, entry_addrs, ef: int, layer: int, adj_of):
        """Stock searchBaseLayer, ported: ef-bounded best-first search
        over one layer's edges. Returns [(dist, address)] ascending,
        at most ef of them."""
        visited = set()
        candidates = []   # min-heap by dist
        top = []          # max-heap by dist (negated), bounded by ef
        for ep in entry_addrs:
            if ep in visited:
                continue
            visited.add(ep)
            d = distance(self.space_name, query, self._vector(ep))
            heapq.heappush(candidates, (d, ep))
            heapq.heappush(top, (-d, ep))
        lower_bound = -top[0][0] if top else math.inf
        while candidates:
            d_cur, cur = heapq.heappop(candidates)
            if d_cur > lower_bound and len(top) == ef:
                break
            for nb in adj_of(cur)[layer]:
                if nb in visited:
                    continue
                visited.add(nb)
                d = distance(self.space_name, query, self._vector(nb))
                if len(top) < ef or d < lower_bound:
                    heapq.heappush(candidates, (d, nb))
                    heapq.heappush(top, (-d, nb))
                    if len(top) > ef:
                        heapq.heappop(top)
                    lower_bound = -top[0][0]
        return sorted((-neg_d, addr) for neg_d, addr in top)

    def _greedy_layer(self, query, entry_addr: str, layer: int, adj_of) -> str:
        """Greedy descent within one layer (stock's ef=1 walk)."""
        cur = entry_addr
        cur_d = distance(self.space_name, query, self._vector(cur))
        improved = True
        while improved:
            improved = False
            for nb in adj_of(cur)[layer]:
                d = distance(self.space_name, query, self._vector(nb))
                if d < cur_d:
                    cur, cur_d, improved = nb, d, True
        return cur

    def _heuristic(self, candidates, M: int):
        """Stock getNeighborsByHeuristic2, ported: nearest-first, a
        candidate is kept only if no already-kept neighbour is closer
        to it than it is to the query point. `candidates` is a list of
        (dist_to_query, address); returns kept addresses, nearest-first."""
        if len(candidates) < M:
            return [addr for _, addr in sorted(candidates)]
        kept = []
        for dist_to_query, addr in sorted(candidates):
            if len(kept) >= M:
                break
            vec = self._vector(addr)
            good = True
            for kept_addr in kept:
                if distance(self.space_name, vec, self._vector(kept_addr)) < dist_to_query:
                    good = False
                    break
            if good:
                kept.append(addr)
        return kept

    def _max_for_layer(self, layer: int) -> int:
        return self.maxM0 if layer == 0 else self.maxM

    # -- construction --------------------------------------------------------------

    def add(self, label, vector) -> str:
        """Insert one element (stock addPoint). Returns its field address.

        A duplicate label is refused: stock's add-existing-label path
        is the update/replace apparatus, omitted by name (see README).
        """
        vec = [float(x) for x in vector]
        if len(vec) != self.dim:
            raise ValueError(f"vector has dim {len(vec)}, index dim is {self.dim}")
        if self.space_name == "cosine":
            cosine_distance(vec, vec)  # refuses a zero vector up front
        st = self._state()
        if st is not None and str(label) in st["labels"]:
            raise ValueError(f"label {label!r} already in the index "
                             "(stock's replace/update path is omitted by name)")
        level = self._draw_level()
        elem_addr = _land_json(self.space, f"element:{label}",
                               {"type": "element", "label": label,
                                "vector": vec, "level": level})

        if st is None:
            adj_addr = self._land_adjacency(elem_addr, [[] for _ in range(level + 1)])
            self._state_addr = self._land_state(
                [elem_addr], {str(label): elem_addr}, {elem_addr: adj_addr},
                elem_addr, level, [1])
            return elem_addr

        elements = list(st["elements"])
        labels = dict(st["labels"])
        adjacency = dict(st["adjacency"])
        entry_point = st["entry_point"]
        max_level = st["max_level"]
        bits = self.build_bits()

        # Working view of the graph for this insertion: resolved layers,
        # keyed by element address. Changes land as new payloads below.
        work = {a: [list(l) for l in self._adjacency(st, a)] for a in elements}
        work[elem_addr] = [[] for _ in range(level + 1)]
        adj_of = work.__getitem__
        dirty = {elem_addr}

        # Greedy descent through the layers above the new element's level.
        cur = entry_point
        for layer in range(max_level, level, -1):
            cur = self._greedy_layer(vec, cur, layer, adj_of)
        # Per-layer connection, from the highest shared layer down to 0
        # (stock mutuallyConnectNewElement, per layer).
        for layer in range(min(level, max_level), -1, -1):
            found = self._search_layer(vec, [cur], self.ef_construction, layer, adj_of)
            selected = self._heuristic(found, self._max_for_layer(layer))
            work[elem_addr][layer] = list(selected)
            for nb in selected:
                nb_layers = work[nb]
                if elem_addr not in nb_layers[layer]:
                    nb_layers[layer].append(elem_addr)
                dirty.add(nb)
                cap = self._max_for_layer(layer)
                if len(nb_layers[layer]) > cap:
                    nb_vec = self._vector(nb)
                    cands = [(distance(self.space_name, nb_vec, self._vector(x)), x)
                             for x in nb_layers[layer]]
                    nb_layers[layer] = self._heuristic(cands, cap)
            if found:
                cur = found[0][1]

        raised = 1 if level > max_level else 0
        if raised:
            entry_point, max_level = elem_addr, level
        bits.append(raised)

        for a in dirty:
            adjacency[a] = self._land_adjacency(a, work[a])
        elements.append(elem_addr)
        labels[str(label)] = elem_addr
        self._state_addr = self._land_state(elements, labels, adjacency,
                                            entry_point, max_level, bits)
        return elem_addr

    # -- search -----------------------------------------------------------------------

    def set_ef(self, ef: int) -> None:
        if ef < 1:
            raise ValueError("ef must be >= 1")
        self.ef = ef

    def knn_query(self, vector, k: int):
        """Stock searchKnn, ported: greedy descent from the entry point
        through the upper layers, then an ef-bounded search at layer 0.
        Returns [(label, distance)] ascending, exactly k of them.
        HNSW search is approximate by design; the checks verify it
        against independent brute force at toy scale (see README)."""
        st = self._state()
        if st is None:
            raise ValueError("cannot search an empty index")
        if k < 1 or k > len(st["elements"]):
            raise ValueError(f"k={k} out of range for {len(st['elements'])} elements")
        vec = [float(x) for x in vector]
        if len(vec) != self.dim:
            raise ValueError(f"query has dim {len(vec)}, index dim is {self.dim}")
        adj_of = lambda a: self._adjacency(st, a)  # noqa: E731
        cur = st["entry_point"]
        for layer in range(st["max_level"], 0, -1):
            cur = self._greedy_layer(vec, cur, layer, adj_of)
        ef = max(self.ef, k)
        found = self._search_layer(vec, [cur], ef, 0, adj_of)
        return [(self._element(addr)["label"], d) for d, addr in found[:k]]
