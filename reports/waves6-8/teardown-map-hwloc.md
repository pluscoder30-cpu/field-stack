# Teardown map — hwloc (wave 8)

Upstream: https://github.com/open-mpi/hwloc — shallow clone,
HEAD `560beb35f5a5bda36d6e2de383ce8d750fc3f071`, API version 3.0.0
(`HWLOC_API_VERSION 0x00030000`, `include/hwloc.h:118`).
Pristine tree (excl. `.git`): **9,802,792 bytes, 785 files**.
Read-only inventory and text reads only; never built or executed.

## What the upstream is made of

| Part | Files | Bytes | What it is |
|---|---|---|---|
| `hwloc/` (core lib) | 39 | 1,420,580 | topology core + one discovery backend per OS + XML + bitmap + bind |
| `include/` | 38 | 511,847 | public headers: `hwloc.h` (the object model), `bitmap.h`, per-device headers (cuda/nvml/rsmi/levelzero/opencl/gl) |
| `utils/` | 70 | 1,030,964 | `lstopo/` (335,245 B drawing/GUI) + `hwloc/` CLI tools (695,501 B) |
| `tests/` | 448 | 5,287,171 | mostly XML topology fixtures from real machines |
| `doc/` | 35 | 591,860 | doxygen manual (`hwloc.doxy`) — source of the synthetic-string examples |
| `contrib/` + `config/` + top level | 155 | ~1,552,302 | packaging, systemd/udev bits, autotools build (P8) |

Core files that matter: `hwloc/topology.c` (177,546 B, tree
assembly), `hwloc/bitmap.c` (46,202 B), `hwloc/traversal.c`,
`hwloc/topology-synthetic.c` (48,374 B, spec-string builder),
`hwloc/topology-xml.c` (120,345 B).

## Where the silicon assumptions live

- **P3 — Runtime host probing, the purest instance in the whole
  programme.** hwloc *is* a probe: `topology-linux.c` (242,516 B)
  reads sysfs/procfs/cgroup; `topology-windows.c` (50,081 B)
  SetupAPI; `topology-darwin.c` (39,803 B) sysctl/host APIs;
  `topology-solaris.c`, `topology-aix.c`, `topology-freebsd.c`,
  `topology-netbsd.c`; `topology-x86.c` (79,305 B) decodes cpuid
  leaves to infer cache/core geometry. The backend census
  (`topology-*.c` + `bind.c`) is ~890 KB — over 60% of the core
  library — and exists only because the machine's shape is not
  known until silicon is interrogated.
- **P10 — Thread/process topology binding.** The tree's purpose is
  binding: `hwloc/bind.c` (29,667 B) turns cpusets into
  `sched_setaffinity` / membind calls. The topology is a control
  surface for the OS scheduler.
- **P1 — Device dispatch/placement, in OS-device form.** GPU and
  coprocessor objects exist as driver handles (`cuda0`, `ze0.0`,
  `rsmi1` — `HWLOC_OBJ_OSDEV_GPU/COPROC` docs in `hwloc.h`), each
  discovered through its vendor stack (`topology-nvml.c`,
  `topology-cuda.c`, `topology-rsmi.c`, `topology-levelzero.c`).
- **P6 — Local-memory residency.** The tree lives in the caller's
  RAM (`hwloc_topology_t`), optionally exported to shared memory
  (`hwloc/shmem.c`) or XML to survive the process; there is no
  persistent identity for an object beyond the loaded topology.
- **P19 — Sequential-number identity.** `logical_index` is a
  traversal counter; `gp_index` is a generated sequential number
  (`hwloc.h:690`: "unique across the topology… and persistent
  across topology changes" — persistent only by construction
  rules, not by content). Filed under P19; the field build keeps
  both as record *data* (the arithmetic is the model) while
  identity is the landing address.
- **P21-adjacent — sentinel absence.** "No OS index" is
  `(unsigned)-1`; empty-bitmap `hwloc_bitmap_first` returns -1.
  Absence encoded as a magic number inside the value space. The
  field build uses host `None` at the API edge and never lands a
  sentinel.
- **P2/P9 — per-target copies.** The x86 backend's cpuid geometry
  inference duplicates what the OS backends report, selected by
  component priority (`hwloc/components.c`); device backends are
  vendor HALs by another name.
- **P8 — Build-time interrogation.** autotools `configure.ac` +
  `config/` probe the build host for each backend's availability;
  the artifact differs per OS by construction.

**Candidate P-new: none.** hwloc's distinctive weight — the probe
census — is P3 at its limit, not a new shape: the library's whole
core is host interrogation, but the *pattern* (interrogate host,
load matching code) is exactly P3 as catalogued from numpy/
accelerate. Its fallback-distinct claim would be "discovery as the
product itself"; the coordinator may judge otherwise, but the
evidence files under P3/P10/P19 without remainder.

## What the field build does instead

`hwloc-field/` (30,577 B, 3 files; factor **320.6×**):

- **Declared, not discovered.** The constitution topology is built
  from the shared layer's own numbers: a machine with 356
  `os_device` children numbered as `dispatch_unit` numbers them
  (0–3 GPU, 4–99 core, 100–355 aux). The tree a dispatcher reads
  and the table it dispatches across are the same landed records —
  hwloc's reason to exist (learn the shape, then bind to it)
  collapses to one step, because the shape is the constitution.
- **Trees as landed payloads.** `Topology.build` takes a nested
  spec (hwloc's synthetic form), assigns gp/logical/os indexes by
  the upstream's own arithmetic, computes each object's cpuset as
  its descendant PUs' os_indexes, and lands one record per object
  plus an index payload. Queries resolve; nothing is a RAM tree.
- **Bitmap algebra ported exactly** (set/clr/isset/and/or/xor/
  weight/first/last/singlify), checked by hand on named sets and
  across the hand machine's tree (disjoint package cpusets whose
  union is the machine's).
- **The hand machine as the worked example**: 2 packages, L3 per
  package, 2 cores each with L2, 2 PUs per core, PU os_indexes
  socket-interleaved `[0,4,1,5,2,6,3,7]` — the interleaving is the
  entire reason hwloc keeps os_index and logical_index apart, and
  every entry of the resulting table is asserted in the checks.

## Scope boundary, plainly

Ported: the object model, index arithmetic, cpuset bitmap algebra,
tree queries, and the constitution tree. Not ported, by name:
discovery backends (all OSes), XML import/export and DTDs, lstopo
and all drawing backends, the CLI utils, binding/policy calls,
distances/memattrs/cpukinds/diff/shmem, NUMA page-type tables.
No stock interop is claimed — no hwloc XML is read or written.
