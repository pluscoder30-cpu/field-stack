# Summary — HIP field teardown (wave 1)

Source: `https://github.com/ROCm/HIP` (shallow clone `--depth 1`
into `hip/`, read-only inventory only — never modified, executed,
imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `hip/` (working tree excl. `.git`) | 9,187,554 | 327 |
| Field build `hip-field/` | 22,990 | 4 |

Shrink factor: **399.6×** — stated plainly: most of that is the
clone's documentation tree (8,533,805 B, 93% of the clone) not being
carried at all, plus the header-declared silicon machinery (per-arch
modules, texture/graph/cooperative machinery) being omitted by name;
the field build re-expresses the runtime surface, it is not the whole
ROCm stack in smaller form — the implementation beneath HIP
(ROCclr/ROCr/HSA) was never in this clone.

## Replaced

- `hipMalloc*` (incl. Managed/Host variants — no tiers, no promotion)
  → land a payload; the 256-bit field address is the pointer.
  `hipFree` → persisted registry removal record.
- `hipMemcpy*` (all kinds) → resolve/land; kinds collapse, one space.
  `hipMemset` → land a repeated-byte payload.
- Device enumeration/properties → the declared constitution:
  count 356, units named field_gpu (0–3), field_core (4–99),
  field_aux (100–355); nothing probed, no `gcnArchName`.
- Streams/events → sequenced ordering records over landings,
  persisted in the hip registry.
- `hipLaunchKernel` → dispatch of a registered Python kernel over
  resolved payloads by address, mutated lists re-landed, results landed.
- Shared layer copied byte-identical: md5
  `af47ed2880e183568b3e55eee7ac6323`, verified.

Surface mapping (HIP name → field disposition → CUDA analogue name),
the wave-4 base, is in `reports/stacks/teardown-map-hip.md`.

## Omitted by name

hipcc/HIP-Clang compilation path; per-arch code objects and fat
binaries (`hipModuleLoad*`, `--offload-arch`); ROCr/HSA beneath HIP
(HSA is its own wave-4 conversion) and ROCclr; texture/surface
hardware objects and `hipArray*`; cooperative groups' hardware sync;
graph capture onto device queues (`hipGraph*`); contexts, peer access,
IPC, external memory/semaphores, GL interop; memory pools and VM
management; hiprtc runtime compilation; occupancy/attribute machinery;
the docs tree and CMake packaging. Full list in `hip-field/README.md`.

## Checks — 28/28 PASS

`reports/stacks/checks/check_hip_field.py` / `.output.txt` — imports
only `hip_field`, expected values hand-computed. Covers alloc/write/
read round-trip via the memcpy-named surface (HtoD/D2H/D2D/kind
collapse, memset, managed/host sameness, free-then-resolve raises),
device enumeration against the 4+96+256 constitution, saxpy kernel
(y = 2x + y: [10,20,30] → [12,24,36]), stream ordering records,
event position, dispatch sanity within the 356, and the cross-process
persistence gate. First run: 28/28 PASS, no corrections needed; one
hand-computation was fixed while writing the script (documented in
its docstring).

## Pristine verification

No file in `hip/` (excl. `.git`) has a modification time after the
clone completed (checked against the clone window): **0 files** —
the clone is untouched. All inventory work was read-only
(`ls`/`du`/`find`/`grep`/header reads); nothing in the clone was
executed, imported, or built.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock HIP/ROCm interop (a field address is not
a real device pointer). Pure-Python kernel execution here is the
sandbox stand-in for field execution, named as such in the README.
