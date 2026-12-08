# Teardown map — Vulkan-Loader (pristine clone, read-only inventory)

Clone source: `https://github.com/KhronosGroup/Vulkan-Loader` (shallow
clone, `--depth 1`)
Clone: `vulkan-loader/` — 9,750,581 bytes / 300 files (working tree
excl. `.git`). Untouched: verified at the end of the wave (see summary).
Inventory by plain reading only — never executed, imported, built, or
modified.

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `loader/` (whole loader core) | 2,509,174 B | The routing layer itself: instance creation, ICD scanning/loading, trampoline + terminator dispatch, layer insertion, WSI — every part exists to stand between an application and vendor driver binaries |
| ICD manifest discovery + driver loading: `loader/loader.c`, `loader_json.c` (manifest JSON parsing via bundled `cJSON.c`), `loader_environment.c` (driver/layer env vars and search paths), `loader_windows.c` / `loader_linux.c` / `dlopen_fuchsia.c` (platform library loading) | in `loader/` above | Scans manifest directories, parses ICD JSON, `dlopen`s the vendor binary each manifest names, and negotiates the loader↔ICD interface version — **P3** (runtime probing/discovery of what silicon drivers exist) and **P1** (everything downstream is placement of calls onto those drivers) |
| Trampoline/terminator dispatch chain: `loader/trampoline.c`, `terminator.c`, `dev_ext_trampoline.c`, `generated/vk_loader_core_trampolines.c`, `generated/vk_loader_extensions.c/.h`, `gpa_helper.c` (`vkGetInstanceProcAddr`/`vkGetDeviceProcAddr`), `unknown_function_handling.c` + `unknown_ext_chain_gas_*.S` / `unknown_ext_chain_masm*.asm` | in `loader/` above | Every Vulkan call enters a generated trampoline, walks the instance/device dispatch table, and terminates in a vendor ICD entry point; unknown extensions are forwarded down an assembly chain stub per architecture — **P1** (device dispatch), **P8** (per-arch asm/build variants) |
| Layer interception machinery: `generated/vk_layer_dispatch_table.h`, `vk_loader_layer.h`, layer handling in `loader.c` / `loader_json.c` / `settings.c` | in `loader/` above | Layer binaries discovered from their own manifests are inserted into the dispatch chain between application and ICD, intercepting and optionally wrapping every call — **P1** (another routing hop to another binary) |
| Physical-device enumeration and property queries: `loader/physical_device_enumeration.c` (~1,800 lines), `phys_dev_ext.c`, `physical_device_enumeration.h` | in `loader/` above | `vkEnumeratePhysicalDevices` asks each loaded ICD what GPUs it has, wraps each silicon device in trampoline/terminator handle pairs, merges and (on Linux) sorts the list; property queries are forwarded to the owning driver — **P3** (enumeration *is* host probing), **P10** (the reported queue families are the drivers' hardware-engine families: graphics/compute/transfer) |
| Code generation from `vk.xml`: `scripts/generate_source.py`, `scripts/loader_genvk.py`, `scripts/common_codegen.py`, `scripts/generators/` (`loader_core_generator.py`, `dispatch_table_helper_generator.py`, `loader_extension_generator.py`, `loader_wsi_generator.py`, `helper_file_generator.py`, `get_proc_addr_validator_generator.py`, …) → outputs in `loader/generated/` and `tests/framework/generated/` | 235,977 B (`scripts/`) | The dispatch tables, trampolines, WSI code and layer tables are not hand-written: they are generated from the Vulkan XML registry so the routing layer can be regenerated per spec version and per platform — **P8** (build-time generation/packaging per target) |
| WSI: `loader/wsi.c`, `generated/vk_loader_wsi.c/.h` | in `loader/` above | Window-system integration per platform (Win32, XCB, Xlib, Wayland, Metal, Fuchsia, QNX…): surfaces and swapchains bound to OS display servers and to a specific ICD's presentation engine — **P1/P10** |
| Debug utils: `loader/debug_utils.c/.h` | in `loader/` above | Debug messenger/report plumbing layered over the dispatch chain so validation layers can intercept object creation/destruction |
| Platform/build substrate: top-level `CMakeLists.txt`, `BUILD.gn`, `scripts/gn/`, `scripts/qnx/`, `loader/vulkan-1.def`, `loader/asm_offset.c` + asm test stubs | remainder of clone | One loader binary built per OS/architecture, with assembly offsets extracted per ABI — **P8** |
| `tests/` | 4,738,082 B | The test framework is built around mock ICDs, mock layers and platform shims (`tests/framework/icd/`, `layer/`, `shim/`) — fixtures whose entire purpose is simulating silicon drivers for the router to route to |
| `docs/`, `.github/`, `LICENSES/`, top-level docs | remainder (~2.27 MB with build files) | Loader-interface architecture documentation and project machinery |

Patterns carried, by catalogue number: **P1** (the dispatch tables and
the whole routing purpose), **P3** (ICD discovery and physical-device
enumeration are runtime probing of the host's drivers/GPUs), **P8**
(vk.xml codegen + per-platform/per-arch build and asm variants),
**P10** (queue families reported by drivers and bound to hardware
engines). Notably absent: P2/P5/P7 — the loader compiles no GPU ops
and promotes no types; it never touches payload data at all, which is
exactly what the thickness note below turns on.

## Honest thickness note

**The loader is a routing layer — there is no payload-carrying core
under the silicon binding.** A format library (safetensors) keeps its
format when the device layer goes; even numpy keeps portable
arithmetic. The Vulkan Loader keeps *nothing* underneath: remove ICD
discovery, driver loading, dispatch-to-vendor-binary, and layer
interception, and no computation remains, because the loader never
performed any — it only ever forwarded calls to silicon drivers that
did. The conversion therefore cannot shrink the loader; it can only
re-express its **surface contract** (instance → enumerated devices →
device/queues → buffers and their device addresses → functions
resolved by name) over the field layer, where the things the surface
names are field things: the one address space, the declared 356
units, and payloads whose device address is their field address.
Everything that made the stock loader thick — manifests, generated
tables, platform WSI, mock-driver tests — is omitted by name, and no
actual GPU work is claimed anywhere in the field build.

## Disposition

Surface re-expressed, replaced pieces, and every omitted piece by
name: the tables in `vulkan-loader-field/README.md`.
