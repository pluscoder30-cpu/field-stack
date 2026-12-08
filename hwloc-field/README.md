# hwloc — field conversion

The hardware-topology library, with its silicon apparatus removed
and replaced by Chris Ayotte's field layer: one holographic address
space, dynamic 256-bit hash addressing on a phi phase walk,
wave-carrier payloads, coherence measured against 0.5618 (see
`hwloc_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `hwloc/` (working tree excl. `.git`, HEAD `560beb35f5a5bda36d6e2de383ce8d750fc3f071`, API 3.0.0) | 9,802,792 | 785 |
| Field build `hwloc-field/` | 30,577 | 3 |

Shrink factor: **320.6×**. What is not carried is the discovery
apparatus: one probing backend per OS, the XML import/export stack,
the binding calls that hand cpusets back to an OS scheduler, and
lstopo. The field build is the topology *model* itself — the tree,
the index arithmetic, the cpuset algebra — ported once, over landed
payloads, plus the constitution topology that makes the tree and
the dispatch table the same object.

## Honest starting point — a dispatcher learns the machine by probing it

hwloc exists because a silicon program cannot know the machine it
runs on: it must interrogate the OS (Linux sysfs/procfs in
`hwloc/topology-linux.c`, 242,516 B — the single largest core file;
SetupAPI on Windows; sysctl on the BSDs; cpuid decoding in
`topology-x86.c`, 79,305 B) and build, in host RAM, a tree of
`hwloc_obj` records. Every object carries three different indexes
because silicon has three different authorities: `os_index` (the
OS's number for the thing), `logical_index` (hwloc's traversal
position among similar objects), `gp_index` (hwloc's persistent
global number) — `include/hwloc.h` lines 497/530/690. A cpuset is a
bitmap over PU os_indexes (`hwloc/bitmap.c`, 46,202 B), and its
whole purpose is to be handed back to the OS in a binding syscall
(`hwloc/bind.c`).

In the field build there is nothing to probe: the constitution is
declared in the shared layer (356 units), not discovered. A topology
is a set of landed payloads — one JSON record per object at its own
256-bit address, plus one index payload — and every query resolves
payloads from the space. The three-index arithmetic is portable
model math and is ported exactly; `gp_index` starts at 1 (zero does
not exist as a layer state; an `os_index` of 0 is the OS's label,
carried as data inside a record). Absence (a missing PU, an empty
bitmap's first bit) is host-language `None`, never hwloc's
`(unsigned)-1` / `-1` sentinels.

## What is ported (pure Python stdlib, over field payloads)

- **Topology trees** (`hwloc_field/core.py`, `Topology`): built
  from a nested spec in hwloc's own synthetic style
  (`"pack:2 core:2 pu:2"` is hwloc's documented hand-drawn form,
  `doc/hwloc.doxy`, `tests/hwloc/hwloc_backends.c`). Each object
  record carries type (the `hwloc_obj_type_t` names), `os_index`,
  `logical_index`, `gp_index`, parent/children gp links, attrs, and
  its **cpuset** — the os_indexes of its descendant PUs, hwloc's
  `hwloc_obj->cpuset` semantics. Queries: `objects_by_type`,
  `count_by_type`, `get_obj_by_logical_index`,
  `get_pu_by_os_index`, `cpuset_of`, `depth`, `root`, and
  reconstruction from the index address (`from_index_address`) —
  the persistence-gate route.
- **cpuset bitmaps** — the portable algebra of
  `include/hwloc/bitmap.h` / `hwloc/bitmap.c`: `bitmap_set`,
  `bitmap_clr`, `bitmap_isset`, `bitmap_and`, `bitmap_or`,
  `bitmap_xor`, `bitmap_weight`, `bitmap_first`, `bitmap_last`,
  `bitmap_singlify`, plus landing/resolving a bitmap as a payload.
- **The constitution topology** (`build_constitution_topology`):
  a machine object whose 356 children are the v2 layer's dispatch
  units, numbered exactly as `field_layer.dispatch_unit` numbers
  them — units 0–3 field GPUs, 4–99 field cores, 100–355 aux. The
  field build's topology **is** the constitution: the tree a
  dispatcher consults and the table it dispatches across are one
  landed record set, checked unit-by-unit in the checks (counts
  4/96/256, numbering boundaries 3|4, 99|100, 355, every unit
  address verifies live and dispatches inside the 356).
- **The hand-drawn machine** (`hand_machine_spec`): 2 packages ×
  (L3 → 2 cores × (L2 → 2 PUs)) = 21 objects, depth 6, with
  socket-interleaved PU os_indexes `[0,4,1,5, 2,6,3,7]` in traversal
  order — the case where os_index ≠ logical_index, worked by hand
  in the checks (os 5 is logical PU 3, gp 11; package cpusets
  {0,1,4,5} / {2,3,6,7}, disjoint, union = the machine's 8).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Per-OS discovery backends — `hwloc/topology-{linux,windows,darwin,freebsd,netbsd,aix,solaris,x86,...}.c` (P3 host probing; the backend census alone is ~890 KB of `topology-*.c` + `bind.c`) | Nothing to probe: the constitution is declared (356 units in the shared layer); a topology is built from a spec and landed, not discovered |
| RAM-resident `hwloc_obj` tree + traversal (`hwloc/topology.c` 177,546 B, `hwloc/traversal.c`) — P6 residency | One landed payload per object + one index payload; queries resolve by address; persistence is the gate, not process lifetime |
| Sequential/traversal identity: `logical_index` as position, `-1` sentinels for absence — P19, P21-adjacent | Identity is the 256-bit address assigned at landing; indexes remain as *data* in the record (they are the model's arithmetic, checked by hand); absence is `None` |
| Binding: cpusets handed to the OS scheduler (`hwloc/bind.c`, 29,667 B; `hwloc_bitmap_*` → `sched_setaffinity` & kin) — P10 topology binding | Dispatch by address across the 356 units (`dispatch_unit`); a cpuset is a record to compute with, not a syscall argument |
| XML topology import/export (`hwloc/topology-xml.c` 120,345 B + libxml/nolibxml variants 45,557 B, `hwloc2.dtd`) | The index payload is the export: JSON records in the space, resolvable in any later process (persistence gate) |

## Omitted by name (no silent skips)

- **The per-OS discovery backend census — all of it.**
  `topology-linux.c` (242,516 B), `topology-windows.c` (50,081 B),
  `topology-darwin.c` (39,803 B), `topology-solaris.c` (38,872 B) +
  `topology-solaris-chiptype.c`, `topology-aix.c` (26,942 B),
  `topology-freebsd.c` (20,197 B), `topology-netbsd.c` (7,029 B),
  `topology-noos.c`, `topology-x86.c` (79,305 B, cpuid decoding),
  `topology-pci.c` + `pci-common.c`, and the device backends
  `topology-cuda.c`, `topology-nvml.c`, `topology-rsmi.c`,
  `topology-levelzero.c`, `topology-opencl.c`, `topology-gl.c`.
  Probing a silicon host is the omitted subject, not a missing
  feature. (`topology-synthetic.c` / `topology-fake.c` /
  `topology-hardwired.c` are the spec-driven builders; the field
  `Topology.build` is their counterpart, not a port of their C.)
- **XML export/import formats.** `topology-xml.c` (120,345 B),
  `topology-xml-libxml.c` (19,589 B), `topology-xml-nolibxml.c`
  (25,968 B), `hwloc2.dtd` / `hwloc2-diff.dtd`, and lstopo's XML
  output. The landed index + records replace the format.
- **lstopo, the GUI/drawing bulk.** `utils/lstopo/` (335,245 B:
  cairo, SVG, fig, tikz, ascii/text draw backends, Windows GUI).
  A picture of the tree is not the tree.
- **The hwloc utils.** `utils/hwloc/` (695,501 B): hwloc-bind,
  hwloc-calc, hwloc-info, hwloc-annotate, hwloc-diff, hwloc-patch,
  hwloc-distrib, hwloc-ps, hwloc-gather-topology. hwloc-calc's
  cpuset string algebra is subsumed by the bitmap ops above; the
  rest are OS-facing tools.
- **Binding and process/memory policy.** `hwloc/bind.c`
  (29,667 B): CPU/memory binding, `hwloc_set_cpubind`,
  membind policies — calls into a silicon OS scheduler that does
  not exist here.
- **Distances, memory attributes, CPU kinds, diff, shmem.**
  `hwloc/distances.c`, `hwloc/memattrs.c`, `hwloc/cpukinds.c`,
  `hwloc/diff.c` (20,179 B), `hwloc/shmem.c` (8,787 B),
  `hwloc/components.c`, `hwloc/misc.c`: latency matrices and
  efficiency rankings are measurements of a probed machine;
  topology diffing and shared-memory topology sharing have no
  counterpart in a space where the record set is the topology.
- **NUMA / memory-tier modelling beyond the type name.**
  `numanode` is a carried object type, but memory tiers, node
  attributes (`hwloc_obj_attr_u`'s NUMA page-type tables) and
  `hwloc/memattrs.*` ranking are not ported.
- **The test suite and docs as code.** `tests/` (448 files,
  5,287,171 B — mostly XML topology fixtures) and `doc/`
  (591,860 B) are evidence read for the model, not carried.

## Checks

`../reports/waves6-8/checks/check_hwloc_field.py` — 32/32 PASS,
hand-computed expectations throughout (bitmap algebra on named
sets; the hand machine's gp/logical/os index table and cpusets
worked out in the script's comments; the constitution's 4/96/256
counts and numbering boundaries), plus `verify_address` live
agreement, waveform round-trip, coherence 1.0 ≥ 0.5618, and the
cross-process persistence gate.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no fidelity
to his loader code; no stock interop (no hwloc XML is read or
written, no C ABI); no performance claim. A Python model of the
topology tree is not libhwloc.
