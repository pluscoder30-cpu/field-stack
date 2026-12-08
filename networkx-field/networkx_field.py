"""NetworkX, field build — the graph model and its core traversals,
ported for real onto the shared field layer v2.

WHAT THE STOCK MODEL IS (classes/graph.py, read-only census): a
Graph is a dict-of-dict-of-dict — ``self._node`` maps a node object
to its attribute dict, ``self._adj`` maps a node object to a dict
mapping neighbour node objects to edge attribute dicts. A node's
identity IS the Python object used as a dict key: identity by object
(P16/P19 family — identity is where the thing sits in the host
process's hash table, and iteration order is insertion order of
that table). DiGraph doubles the apparatus with ``_succ``/``_pred``
pairs kept in sync by hand; every mutation edits those dicts in
place (P23), and the views (coreviews/reportviews/graphviews,
~150 KB of the classes tree) are live windows onto the mutable
dicts.

THE FIELD MODEL, instead:

* A node's identity is its 256-bit field address, assigned as its
  payload lands. The label ("A", "station-3", ...) is payload
  CONTENT inside the node payload, never the identity.
* A node payload is ``{"kind": "node", "label": ..., "attrs": {...}}``
  landed in the one address space. An edge payload is
  ``{"kind": "edge", "u": <address>, "v": <address>, "attrs": {...}}``
  — adjacency is not a dict-of-dicts; it is the set of landed edge
  payloads, resolved by address. Neighbour order is edge landing
  order (the graph-state payload records it), which is the field
  analogue of stock's insertion-ordered adjacency.
* A graph-state payload records the node label -> address map and
  the ordered edge-address list. Every mutation lands the new
  node/edge payloads and a NEW state payload (no in-place mutation,
  P23 disposition); the graph object is just (space, state address).
  Another process adopts the graph from the state address alone —
  that is the persistence gate the checks exercise.
* Algorithms operate on resolved payloads only. BFS/DFS are the
  spider-walk: traversal over landed adjacency. Dijkstra is stock's
  heap algorithm with weights read from edge payload attrs.
  Betweenness is Brandes' algorithm (the stock
  algorithms/centrality/betweenness.py accumulation), unweighted.
  Components are repeated spider-walks over unvisited addresses.

Scope (stated plainly, full census in README/teardown map): the
undirected simple Graph only — no DiGraph/MultiGraph, no views, no
generators, drawing, readwrite, linalg, or the other algorithm
families. Labels must be strings and attrs JSON values: the field
payload is JSON, where stock accepts any hashable object as a node.
"""

from __future__ import annotations

import heapq
import json
from collections import deque

from field_layer import COHERENCE_THRESHOLD, default_space


def _dumps(obj) -> bytes:
    return json.dumps(obj, sort_keys=True).encode("utf-8")


class FieldGraph:
    """An undirected simple graph whose nodes/edges are landed payloads."""

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._nodes: dict[str, str] = {}      # label -> node address (identity)
        self._edges: list[str] = []           # edge addresses, landing order
        self.state_address = self._land_state()

    # -- state payload ------------------------------------------------------
    def _land_state(self) -> str:
        return self.space.land(
            "graph-state",
            _dumps({"kind": "graph_state", "nodes": self._nodes, "edges": self._edges}),
        )

    @classmethod
    def adopt(cls, space, state_address: str) -> "FieldGraph":
        """Rebuild a graph from its state-payload address (any process)."""
        g = cls.__new__(cls)
        g.space = space
        state = json.loads(space.resolve(state_address))
        if state.get("kind") != "graph_state":
            raise ValueError("address does not hold a graph-state payload")
        g._nodes = dict(state["nodes"])
        g._edges = list(state["edges"])
        g.state_address = state_address
        return g

    # -- payload resolution ---------------------------------------------------
    def _node_payload(self, address: str) -> dict:
        return json.loads(self.space.resolve(address))

    def _edge_payload(self, address: str) -> dict:
        return json.loads(self.space.resolve(address))

    def node_address(self, label: str) -> str:
        return self._nodes[label]

    def node_attrs(self, label: str) -> dict:
        return dict(self._node_payload(self._nodes[label])["attrs"])

    def labels(self) -> list[str]:
        return list(self._nodes.keys())

    def __len__(self) -> int:
        return len(self._nodes)

    def __contains__(self, label: str) -> bool:
        return label in self._nodes

    # -- mutation: every change is a new landing ------------------------------
    def add_node(self, label: str, **attrs) -> str:
        if not isinstance(label, str):
            raise TypeError("field node labels are strings (payload content); "
                            "stock's any-hashable node objects are not carried")
        if label in self._nodes:
            # Re-adding updates attrs: a NEW node payload lands and the
            # state re-points the label at it (supersession, not patching).
            pass
        address = self.space.land(
            f"node:{label}", _dumps({"kind": "node", "label": label, "attrs": attrs})
        )
        self._nodes[label] = address
        self.state_address = self._land_state()
        return address

    def add_edge(self, u: str, v: str, **attrs) -> str:
        if u == v:
            raise ValueError("self-loops are not carried in this port")
        for label in (u, v):
            if label not in self._nodes:
                self.add_node(label)
        # An existing u-v edge is superseded by a new landing (stock
        # updates the attr dict in place; the field build re-lands).
        self._edges = [
            a for a in self._edges
            if {self._edge_payload(a)["u"], self._edge_payload(a)["v"]}
            != {self._nodes[u], self._nodes[v]}
        ]
        address = self.space.land(
            f"edge:{u}-{v}",
            _dumps({"kind": "edge", "u": self._nodes[u], "v": self._nodes[v],
                    "attrs": attrs}),
        )
        self._edges.append(address)
        self.state_address = self._land_state()
        return address

    def add_edges_from(self, edges) -> list[str]:
        out = []
        for e in edges:
            if len(e) == 3:
                out.append(self.add_edge(e[0], e[1], **e[2]))
            else:
                out.append(self.add_edge(e[0], e[1]))
        return out

    # -- adjacency, resolved from landed edge payloads -------------------------
    def adjacency(self) -> dict[str, list[tuple[str, dict]]]:
        """label -> [(neighbour label, edge attrs)] in edge landing order."""
        by_addr = {addr: label for label, addr in self._nodes.items()}
        adj: dict[str, list[tuple[str, dict]]] = {label: [] for label in self._nodes}
        for eaddr in self._edges:
            e = self._edge_payload(eaddr)
            u_label, v_label = by_addr[e["u"]], by_addr[e["v"]]
            adj[u_label].append((v_label, dict(e["attrs"])))
            adj[v_label].append((u_label, dict(e["attrs"])))
        return adj

    def neighbors(self, label: str) -> list[str]:
        return [n for n, _ in self.adjacency()[label]]

    def degree(self, label: str) -> int:
        return len(self.adjacency()[label])

    def edge_attrs(self, u: str, v: str) -> dict:
        for n, attrs in self.adjacency()[u]:
            if n == v:
                return attrs
        raise KeyError(f"no edge {u}-{v}")

    def number_of_edges(self) -> int:
        return len(self._edges)


# --- Traversal: the spider-walk over landed adjacency -------------------------

def bfs_order(graph: FieldGraph, source: str) -> list[str]:
    """Breadth-first visit order (stock bfs_edges semantics: neighbours
    are enqueued in adjacency order, each node visited once)."""
    adj = graph.adjacency()
    seen = {source}
    order = [source]
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for nbr, _ in adj[node]:
            if nbr not in seen:
                seen.add(nbr)
                order.append(nbr)
                queue.append(nbr)
    return order


def bfs_edges(graph: FieldGraph, source: str) -> list[tuple[str, str]]:
    adj = graph.adjacency()
    seen = {source}
    edges = []
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for nbr, _ in adj[node]:
            if nbr not in seen:
                seen.add(nbr)
                edges.append((node, nbr))
                queue.append(nbr)
    return edges


def dfs_order(graph: FieldGraph, source: str) -> list[str]:
    """Depth-first preorder (stock dfs_edges semantics: neighbours are
    explored in adjacency order). Iterative, with an iterator stack so
    the order is exactly the recursive walk's."""
    adj = graph.adjacency()
    seen = {source}
    order = [source]
    stack = [iter(adj[source])]
    path = [source]
    while stack:
        advanced = False
        for nbr, _ in stack[-1]:
            if nbr not in seen:
                seen.add(nbr)
                order.append(nbr)
                path.append(nbr)
                stack.append(iter(adj[nbr]))
                advanced = True
                break
        if not advanced:
            stack.pop()
            path.pop()
    return order


# --- Shortest paths ------------------------------------------------------------

def dijkstra(graph: FieldGraph, source: str, weight: str = "weight"):
    """Single-source Dijkstra (stock weighted.py algorithm: heap of
    (distance, counter, node); edge weight from the edge payload's
    attrs, defaulting to 1 when the attribute is absent, as stock
    does via its weight function default).

    Returns (dist, path) dicts keyed by label; unreachable nodes are
    absent (stock raises/NetworkXNoPath per target; the single-source
    form simply never reaches them). Distances are sums over landed
    edge payloads — there is no zero distance except the source's own,
    which is the algorithm's seed value at the API edge, never a
    landed payload.
    """
    adj = graph.adjacency()
    dist = {source: 0.0}
    prev: dict[str, str] = {}
    counter = 1  # steps start at 1: the heap tie-breaker is a phase-like count
    heap = [(0.0, counter, source)]
    settled = set()
    while heap:
        d, _, node = heapq.heappop(heap)
        if node in settled:
            continue
        settled.add(node)
        for nbr, attrs in adj[node]:
            w = float(attrs.get(weight, 1.0))
            if w < 0:
                raise ValueError("Dijkstra requires non-negative weights")
            nd = d + w
            if nbr not in dist or nd < dist[nbr]:
                dist[nbr] = nd
                prev[nbr] = node
                counter += 1
                heapq.heappush(heap, (nd, counter, nbr))
    paths = {}
    for node in dist:
        p = [node]
        while p[-1] != source:
            p.append(prev[p[-1]])
        paths[node] = list(reversed(p))
    return dist, paths


# --- Components ------------------------------------------------------------------

def connected_components(graph: FieldGraph) -> list[list[str]]:
    """Components in label-insertion order, each a spider-walk (BFS)
    over unvisited node addresses."""
    adj = graph.adjacency()
    seen: set[str] = set()
    comps = []
    for start in graph.labels():
        if start in seen:
            continue
        comp = []
        queue = deque([start])
        seen.add(start)
        while queue:
            node = queue.popleft()
            comp.append(node)
            for nbr, _ in adj[node]:
                if nbr not in seen:
                    seen.add(nbr)
                    queue.append(nbr)
        comps.append(comp)
    return comps


def is_connected(graph: FieldGraph) -> bool:
    return len(connected_components(graph)) == 1


def number_connected_components(graph: FieldGraph) -> int:
    return len(connected_components(graph))


# --- Centrality --------------------------------------------------------------------

def betweenness_centrality(graph: FieldGraph, normalized: bool = True) -> dict[str, float]:
    """Brandes' algorithm, unweighted — the stock
    algorithms/centrality/betweenness.py accumulation
    (_single_source_shortest_path_basic + _accumulate_basic),
    run over resolved adjacency. Undirected: the ordered-pair
    accumulation is halved, as stock does. Normalization follows the
    documented definition: divide by (n-1)(n-2)/2, the number of
    unordered node pairs not involving v.
    """
    adj = graph.adjacency()
    nodes = graph.labels()
    bet = {v: 0.0 for v in nodes}
    for s in nodes:
        # Single-source shortest paths (BFS spider-walk).
        stack = []
        pred = {v: [] for v in nodes}
        sigma = {v: 0.0 for v in nodes}
        sigma[s] = 1.0
        dist = {v: -1 for v in nodes}
        dist[s] = 0
        queue = deque([s])
        while queue:
            v = queue.popleft()
            stack.append(v)
            for w, _ in adj[v]:
                if dist[w] < 0:
                    queue.append(w)
                    dist[w] = dist[v] + 1
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)
        # Back-accumulation of dependencies.
        delta = {v: 0.0 for v in nodes}
        while stack:
            w = stack.pop()
            for v in pred[w]:
                delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                bet[w] += delta[w]
    for v in bet:
        bet[v] /= 2.0  # undirected: ordered pairs -> unordered
    n = len(nodes)
    if normalized and n > 2:
        scale = 1.0 / ((n - 1) * (n - 2) / 2.0)
        for v in bet:
            bet[v] *= scale
    return bet


def degree_centrality(graph: FieldGraph) -> dict[str, float]:
    """deg(v) / (n-1) — stock degree_alg definition."""
    n = len(graph)
    if n <= 1:
        return {v: 0.0 for v in graph.labels()}
    adj = graph.adjacency()
    return {v: len(adj[v]) / (n - 1) for v in graph.labels()}
