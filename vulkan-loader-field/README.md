# Vulkan Loader — field conversion

The Khronos Vulkan Loader, with its silicon routing removed and
replaced by Chris Ayotte's field layer: one holographic address space,
addresses assigned as payloads land, resolved by one 256-bit hash
lookup, dispatch by address across the 356-unit constitution
(4 field GPUs + 96 field cores + 256 aux), registry persisting across
processes (see `vulkan_loader_field/field_layer.py`, byte-identical to
the shared layer, for the pattern sources in his documents).

## Honest starting point — what a loader is

The loader is a **routing layer, and almost nothing else**. It contains
no graphics work of its own: its whole job is to find vendor driver
binaries (ICDs) from JSON manifests on disk, load them, enumerate the
silicon devices they report, and forward every Vulkan call through
generated trampoline/terminator dispatch tables into the right vendor
binary, optionally letting layer binaries intercept calls on the way.
That means the conversion is not "port the internals, drop the
binding" — nearly the entire stock tree *is* the silicon binding. What
survives conversion is the loader's **surface contract**: create an
instance, enumerate devices, create a device and queues, create
buffers and ask their device address, resolve functions by name. That
surface is re-expressed here, in **pure Python stdlib**, over the one
field space. No ICD is discovered (there are no vendor drivers to
find — P3), no physical device is probed, and no dispatch table routes
to a vendor binary (P1).

## What is ported

- `vkCreateInstance` → `FieldInstance`: a handle on the one field
  address space.
- `vkEnumeratePhysicalDevices` → the declared 356 units, in the
  4 / 96 / 256 split (field_gpu / field_core / field_aux), with
  `vkGetPhysicalDeviceProperties` returning each unit's declared
  properties — declared, never probed from drivers.
- `vkCreateDevice` / `vkGetDeviceQueue` → a dispatch context bound to
  the space, with one queue family, `field`: work is dispatched by
  address, not bound to hardware engines (no graphics/compute/transfer
  queue families — P10).
- `vkCreateBuffer` → the payload lands in the space;
  `vkGetBufferDeviceAddress` returns that payload's field address —
  the device address **is** the field address. Resolution is one hash
  lookup back through the surface.
- `vkQueueSubmit` → a submission payload lands and returns its address
  and its address dispatch across the 356 units.
- `vkGetInstanceProcAddr` / `vkGetDeviceProcAddr` → the dispatch table
  as **address dispatch**: a function name resolves to a field
  operation in `DISPATCH_TABLE`, never to a vendor entry point.
- Layers → **named registry hooks**: a callable registered under a
  name and enabled on the instance is invoked on landing events
  (`buffer_land`, `queue_submit`). No binary is intercepted or loaded.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| ICD manifest discovery + driver loading (`loader/loader.c`, `loader_json.c`, `loader_environment.c`, platform `dlopen` code) — scan manifest directories, parse JSON, load vendor binaries | Nothing to discover: `vkCreateInstance` binds the one declared field space directly (P3) |
| Trampoline/terminator dispatch chain (`loader/trampoline.c`, `terminator.c`, `generated/vk_loader_core_trampolines.c`, `dev_ext_trampoline.c`, `unknown_function_handling.c` + asm chain stubs) | `loader.DISPATCH_TABLE`: name → field operation; dispatch of work itself is by address across the 356 units (P1) |
| Physical-device enumeration and property queries (`loader/physical_device_enumeration.c`, `phys_dev_ext.c`) — wrap whatever GPUs the loaded ICDs report | The declared constitution: 356 units in the 4/96/256 split, properties declared in the package |
| Layer interception machinery (`loader/generated/vk_layer_dispatch_table.h`, `vk_loader_layer.h`, layer manifest handling in `loader.c`) | Named registry hooks on the instance (`register_layer_hook` / `enable_layer`), invoked on landing events |
| Code generation from `vk.xml` (`scripts/generate_source.py`, `scripts/loader_genvk.py`, `scripts/generators/*`, producing `loader/generated/*`) | No codegen: the ported entry points are written once, by hand, in `loader.py` (P8) |
| WSI surface code (`loader/wsi.c`, `generated/vk_loader_wsi.*`) | Omitted by name (below) — no platform window system exists in the field surface |
| Queue creation bound to driver-reported queue families | One `field` queue family; `FieldQueue.submit` lands work and dispatches by address (P10) |

## Omitted by name (no silent skips)

- **ICD / driver loading itself** — manifest scanning, `VK_ICD_FILENAMES`
  / driver environment-variable handling, `dlopen`/`LoadLibrary`
  plumbing (`loader_windows.c`, `loader_linux.c`, `dlopen_fuchsia.c`),
  and the scanned-ICD bookkeeping. There are no vendor drivers in a
  field system.
- **WSI platform surfaces** — `wsi.c`, the generated WSI dispatch, and
  every platform surface/swapchain entry point (Win32, XCB, Xlib,
  Wayland, Metal, Fuchsia, QNX, …).
- **Layer manifest machinery** — layer JSON discovery, implicit/explicit
  layer enablement from disk, and layer library loading. Only the
  registry-hook behaviour above is ported.
- **The `vk.xml` code generation** — `scripts/generate_source.py`,
  `loader_genvk.py`, and all of `scripts/generators/` (dispatch-table,
  helper-file, loader-core, loader-extension, WSI, get-proc-addr
  validator generators), plus their outputs under `loader/generated/`
  and `tests/framework/generated/`. Hand-written entry points replace
  the generated tables for the ported surface only.
- **Debug utils / messenger plumbing** — `loader/debug_utils.c/.h` and
  the `VK_EXT_debug_utils` / debug-report callback machinery: not
  ported.
- **The extension surface beyond the ported entry points** —
  `extension_manual.c`, `phys_dev_ext.c` property plumbing for the
  hundreds of Vulkan extensions, and unknown-extension chain handling
  (`unknown_ext_chain_*.S/.asm`, `unknown_function_handling.c`): a name
  not in `DISPATCH_TABLE` resolves to `None`, it is not forwarded
  anywhere.
- **Loader settings and environment machinery** — `settings.c`,
  `loader_environment.c` settings files, and the loader's logging
  (`log.c`) beyond what the surface needs.
- **The platform/build trees** — CMake/GN/QNX build files, per-platform
  loader binaries and export-definition files (`vulkan-1.def`), and
  the clone's `tests/` tree (mock ICDs, mock layers, shim drivers —
  fixtures for testing routing to fake silicon drivers; the field
  build's checks live in `../reports/stacks/checks/`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). No run on
Chris's field computer or Field OS is claimed; no payload residence in
the actual field is claimed — the local payload store is the sandbox
stand-in, named as such in `field_layer.py`. **No stock Vulkan
interop is claimed**: this build loads no ICD, speaks to no real GPU,
and performs no actual GPU work anywhere — the Vulkan names survive
only as the loader's surface contract, re-expressed over field
addressing. Nothing here is a Vulkan implementation.
