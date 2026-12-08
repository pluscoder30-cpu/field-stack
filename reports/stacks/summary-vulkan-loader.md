# Summary — Vulkan-Loader field teardown (wave 1)

Source: `https://github.com/KhronosGroup/Vulkan-Loader` (shallow clone
`--depth 1` into `vulkan-loader/`, read-only inventory only — never
modified, executed, imported, or built; inventory by plain reading).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `vulkan-loader/` (working tree excl. `.git`) | 9,750,581 | 300 |
| Field build `vulkan-loader-field/` | 25,476 | 4 |

Shrink factor: **382.7×** — stated plainly: the loader is a routing
layer with no payload-carrying core, so almost all of the stock tree
(ICD discovery and driver loading, generated trampoline/terminator
tables, layer interception, WSI, the vk.xml codegen, and the
mock-driver test tree) is not carried at all; the field build is the
loader's surface contract re-expressed over the field layer, not the
loader's internals in smaller form.

## Replaced

- ICD manifest discovery + driver loading (`loader.c`, `loader_json.c`,
  `loader_environment.c`, platform `dlopen` code; P3) → nothing to
  discover: `vkCreateInstance` binds the one declared field space.
- Trampoline/terminator dispatch chain + generated dispatch tables
  (P1) → `DISPATCH_TABLE`: function name → field operation; work
  itself dispatches by address across the 356 units.
- Physical-device enumeration / property queries (P3, P10) → the
  declared constitution: 356 units in the 4 field GPU / 96 field core
  / 256 aux split, properties declared, never probed.
- Device/queue creation → a dispatch context bound to the space, one
  `field` queue family (no hardware-engine families, P10);
  `vkQueueSubmit` lands a submission and returns its address dispatch.
- Buffer creation → the payload lands and `vkGetBufferDeviceAddress`
  returns its 256-bit field address: the device address IS the field
  address; resolution is one hash lookup through the surface.
- Layer interception machinery → named registry hooks
  (`register_layer_hook` / `enable_layer`) invoked on landing events.
- vk.xml code generation (P8) → the ported entry points hand-written
  once in `loader.py`; no codegen, no build step, pure Python stdlib.
- Shared layer copied byte-identical: md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

ICD/driver loading itself (manifest scanning, driver env vars,
`dlopen`/`LoadLibrary` plumbing); WSI platform surfaces and swapchains
(Win32/XCB/Xlib/Wayland/Metal/Fuchsia/QNX); layer manifest machinery
(only registry-hook behaviour ported); the `vk.xml` code generation
(`scripts/generate_source.py`, `loader_genvk.py`, all of
`scripts/generators/`, and their outputs under `loader/generated/` and
`tests/framework/generated/`); debug utils / messenger plumbing
(`debug_utils.c/.h`); the extension surface beyond the 13 ported entry
points (incl. unknown-extension asm chain handling — an unported name
resolves to `None`, forwarded nowhere); loader settings/environment
and logging machinery; the CMake/GN/QNX build trees and export files;
and the clone's `tests/` tree (mock ICDs/layers/shims). Full list with
reasons in `vulkan-loader-field/README.md`.

## Checks — 31/31 PASS

`reports/stacks/checks/check_vulkan_loader_field.py` / `.output.txt` —
imports `vulkan_loader_field` only (+ stdlib), expected values
hand-computed/declared. Covers constitution numbers, instance
creation, physical-device enumeration = 356 units in the 4/96/256
split with declared properties, device/queue creation (hardware-engine
family raises), buffer land/resolve round-trip with device address =
field address, dispatch-table resolution of exactly the 13 ported
entry points (unported names → `None`), queue-submit dispatch sanity,
layer registry hooks firing on landing, destroy semantics, and the
cross-process persistence gate.

Correction on the record: the first run failed 1 of 31 — the check
script hand-counted the payload `b"vulkan-loader field buffer
payload"` as 38 bytes; it is 34. The library was right; the expected
line was corrected and re-run to 31/31. Recorded in the script header.

## Pristine verification

`find vulkan-loader -newer reports/stacks/.clone-marker-vulkan-loader
-type f -not -path '*/.git/*'` returns **nothing** — the clone is
untouched. (A security notice flagged the clone's exec result during
the run; all inventory after the clone itself was plain file reading,
and no clone content was ever executed, built, imported, or copied.)

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in the
actual field; **no stock Vulkan interop** — no ICD is loaded, no real
GPU is spoken to, and no actual GPU work is claimed anywhere. The
Vulkan names survive only as the loader's surface contract.
