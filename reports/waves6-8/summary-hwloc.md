# Summary — hwloc field teardown (wave 8)

Source: `https://github.com/open-mpi/hwloc`, shallow clone
`--depth 1` into `hwloc/`, HEAD
`560beb35f5a5bda36d6e2de383ce8d750fc3f071`, API 3.0.0
(`HWLOC_API_VERSION 0x00030000`). Read-only inventory and text
reads only — never executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `hwloc/` (working tree excl. `.git`) | 9,802,792 | 785 |
| Field build `hwloc-field/` | 30,577 | 3 |

Shrink factor: **320.6×** — the mass removed is the discovery
apparatus: ~890 KB of per-OS probing backends in the core library
alone, 120 KB of XML import/export, all of lstopo, and the binding
calls. What remains is the topology model itself.

## Headline finding

hwloc is P3 (host probing) as an entire library: a dispatcher
cannot know the silicon machine's shape, so hwloc interrogates
the OS through one backend per platform and builds a RAM tree
whose cpusets exist to be handed back to the OS scheduler. The
field build inverts both halves. The constitution topology is
built from the shared layer's declared numbers — a machine whose
356 children **are** the dispatch units, numbered exactly as
`dispatch_unit` numbers them (0–3 field GPUs, 4–99 cores,
100–355 aux) — so the tree a dispatcher consults and the table
it dispatches across are one landed record set. And the general
model is ported for real on top of it: topology trees as landed
payloads (one record per object + an index payload), the
os_index/logical_index/gp_index arithmetic worked by hand on a
hand-drawn 2-package machine whose socket-interleaved PU
os_indexes `[0,4,1,5,2,6,3,7]` are precisely the case the
three-index model exists for (os 5 = logical PU 3, gp 11;
package cpusets {0,1,4,5} / {2,3,6,7}, disjoint, union = the
machine's 8), and the cpuset bitmap algebra (set/test/intersect/
union/xor/weight/first/last/singlify) checked by hand on named
sets.

## Ported surface

- `Topology`: build from a nested spec in hwloc's synthetic
  style; per-object records (type, os_index, logical_index,
  gp_index from 1, parent/children, attrs, descendant-PU
  cpuset); queries by type/logical index/PU os_index; depth;
  reconstruction from the index address.
- cpuset bitmap ops + landing/resolving bitmaps as payloads.
- `build_constitution_topology` + `unit_kind` mirroring the
  layer's dispatch numbering; `hand_machine_spec`.

## Omitted by name (headline)

The per-OS discovery backend census (Linux 242,516 B, Windows,
Darwin, Solaris, AIX, FreeBSD, NetBSD, x86 cpuid, PCI, and the
CUDA/NVML/RSMI/LevelZero/OpenCL/GL device backends); XML
import/export (`topology-xml*.c`, 165,902 B combined, + DTDs);
lstopo and all drawing backends (335,245 B); the CLI utils
(695,501 B); binding/policy (`bind.c`); distances, memattrs,
cpukinds, diff, shmem; NUMA page-type tables. Full list in
`hwloc-field/README.md`.

## Checks — 32/32 PASS

`reports/waves6-8/checks/check_hwloc_field.py` (+ `.output.txt`)
— first run all-pass, no corrections. Hand-computed: bitmap
algebra on {0,2,3,7}/{2,3,4}; the hand machine's full index
table (21 objects, depth 6, gp/logical/os per PU) and cpusets;
constitution counts 4/96/256 and numbering boundaries
(3|4, 99|100, 355) with every unit address verifying live;
`verify_address`, waveform round-trip, coherence 1.0 ≥ 0.5618,
and the cross-process persistence gate (fresh process resolves
the same 21-object topology, same digest).

## Candidate patterns

None proposed. hwloc's probe census is P3 at its limit (the
interrogation *is* the product — noted in the teardown map as
the coordinator's possible call, with the fallback filing P3/
P10/P19 stated); sentinel absence (`(unsigned)-1`, bitmap -1)
files under the P21 family; logical/gp indexes under P19.

## Process notes

- An execution-risk notice fired on the clone command's result
  in this session; per the brief's standing rule, work proceeded
  read-only (inventory, text reads only — no git commands inside
  the tree beyond reading `.git/HEAD` and its ref file, no build,
  no execution, no import of pristine code).
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `hwloc-field/hwloc_field/field_layer.py`.
- `__pycache__`/`.field_store` from the check runs were removed;
  the field build as measured is the 3 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no fidelity to his loader code; no stock
interop (no hwloc XML read or written, no C ABI); no
performance claim.
