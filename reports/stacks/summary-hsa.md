# Summary — HSA / ROCR field teardown (wave 4)

Source: `https://github.com/ROCm/ROCR-Runtime` (shallow clone
`--depth 1` into `rocr-runtime/`, read-only inventory only — never
modified, executed, imported, or built).

Pairing: HIP (wave 1) is the surface above this stack — its map
omitted ROCr/HSA by name because HSA is this wave's own conversion;
this build converts the layer itself (pairing table in
`reports/stacks/teardown-map-hsa.md`).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `rocr-runtime/` (working tree excl. `.git`) | 13,491,010 | 664 |
| Field build `hsa-field/` | 28,180 | 4 |

Shrink factor: **478.7×** — stated plainly: the clone carries the
full implementation beneath the headers (1.87 MB core runtime,
4.48 MB libhsakmt thunk to the KFD kernel driver, 2.96 MB
image/addrlib, 2.82 MB test tree), none of which is carried; the
field build re-expresses the declared `hsa_*` surface — agents,
pools, queues, signals, dispatch — as records over the one field
address space, in pure Python.

## Replaced

- Agent enumeration from the machine (`hsa_iterate_agents` over
  KFD-topology CPU/GPU/DSP/AIE devices) → the declared constitution:
  `hsa_iterate_agents` returns gpu (0–3) + core (4–99) + aux
  (100–355) = 356 agents; `hsa_agent_get_info` answers from declared
  records, no ISA, nothing probed.
- Memory pools bound to agents with fine/coarse-grained coherence
  domains → pool records naming the address; allocation from any pool
  (`hsa_amd_memory_pool_allocate` / `hsa_memory_allocate`) lands in
  the one space and returns the 256-bit field address — pool collapse
  checked with identical round-trip bytes from two differently-named
  pools.
- Queues writing AQL packets to a hardware doorbell → ordering
  records; `hsa_queue_dispatch` builds an AQL-shaped record (fields
  mirroring `hsa_kernel_dispatch_packet_t`) that applies a registered
  Python kernel over resolved payloads.
- Signals as hardware fence values → ordering records with
  store/load/exchange and wait-over-recorded-value semantics;
  dispatch completion records the signal at 0.
- Shared layer copied byte-identical: md5
  `af47ed2880e183568b3e55eee7ac6323`, verified.

## Omitted by name

The thunk interface and KFD kernel channel (`libhsakmt`, core driver
layer); per-arch code objects and the executable loader (`loader/`,
`libamdhsacode/`, ELF/BRIG); doorbell hardware mechanics and the
write/read-index atomic family; SVM/fine-grained coherence machinery
as machinery; blit/SDMA engines and the image/addrlib tree;
profiling/tracing (API trace, AQL profile, PC sampling);
interrupt/IPC signal hardware paths and trap handlers; AIE/XDNA/
virtio agent drivers; the test, docs and packaging trees. Full list
in `hsa-field/README.md`.

## Checks — 29/29 PASS

`reports/stacks/checks/check_hsa_field.py` / `.output.txt` — imports
only `hsa_field`, expected values hand-computed. Covers agent
enumeration against the 4+96+256 constitution, pool collapse (two
differently-named pools, identical round-trip bytes), an AQL-shaped
queue dispatch record applying saxpy (y = 2x + y: [10,20,30] →
[12,24,36]) with its completion signal recorded at 0, signal
set/wait record semantics incl. history, dispatch sanity within the
356, and the cross-process persistence gate. First run 28/29: the
dispatch write-back was not persisted (missing `_save` in
`runtime.py`); fixed, second run 29/29, no expectation changed
(recorded in the check script's docstring).

## Pristine verification

No file in `rocr-runtime/` (excl. `.git`) has a modification time
after the clone completed (checked against the clone window):
**0 files** — the clone is untouched. All inventory work was
read-only (`ls`/`du`/`find`/`grep`/header reads); nothing in the
clone was executed, imported, or built.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock HSA/ROCm interop (a field address is not
a real device pointer). Pure-Python kernel execution here is the
sandbox stand-in for field execution, named as such in the README.
