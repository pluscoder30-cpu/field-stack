# Summary — llvm (SCOPED) field teardown (wave 5)

Source: `https://github.com/llvm/llvm-project` — **sparse + shallow
checkout** (`git clone --depth 1 --filter=blob:none --sparse`,
`git sparse-checkout set llvm/include/llvm llvm/lib/CodeGen
llvm/lib/Target llvm/lib/MC compiler-rt/lib/builtins`, HEAD
`5b20d1f12e6584bacbc232fc43bae64273a02c80`), read-only inventory
only — never modified, executed, built, or imported.

**Scope lock: only the codegen target machinery and the runtime pieces a Field OS stack touches are in scope — concretely the sparse-checkout set below. NOT the whole llvm-project tree: clang, lld, MLIR, libc, libcxx, polly, bolt, and everything else are OUT OF SCOPE and are named as such in the map — they are not omissions from a conversion, they were never in it.**

All before-numbers below are **the scoped codegen+runtime surface
of llvm-project @ shallow sparse checkout** (excl. `.git`), labelled
as such — never the whole tree.

## Before / after

| Area (scoped set) | Bytes | Files |
|---|---|---|
| `llvm/include/llvm` | 30,103,934 | 2,394 |
| `llvm/lib/CodeGen` | 15,268,488 | 377 |
| `llvm/lib/Target` | 81,359,252 | 2,949 |
| `llvm/lib/MC` | 1,900,552 | 100 |
| `compiler-rt/lib/builtins` | 1,464,499 | 555 |
| **Stock scoped total** | **130,096,725** | **6,375** |
| Field build `llvm-field/` | 26,308 | 4 |

Shrink factor: **4945.1×** — stated plainly: this factor is against
the scoped set only, not llvm-project entire — the whole tree was
never in scope. The composition is that the per-silicon
manufacturing machinery itself is not carried: 27 per-vendor target
backends (81.4 MB of the scoped set — AArch64 12,015,150 B, AMDGPU
11,721,044 B, X86 11,500,417 B the largest), the instruction
selection / register allocation / scheduling pass machinery, and
the MC/object-emission layer are omitted by name, and the field
build is the codegen *surface* re-expressed — one declared target,
landed module records, dispatch plans — not the toolchain in
smaller form. This is the deepest layer in the programme: every
other stack's per-silicon copies are ultimately manufactured by
machinery of this kind.

## Replaced

- Target registry + 27 per-vendor backends (`llvm/lib/Target/`) →
  `TARGET_REGISTRY` with exactly one declared target:
  `field-constitution`, triple `field356-holographic-field`,
  4 + 96 + 256 = 356 units, pointer = a 256-bit field address.
  Declared, not registered per vendor; per-vendor names are refused.
- IR module → `Module`: a landed record of named ops (`const`,
  `add`, `sub`, `mul`, `load`, `store`) over named values, read back
  by address (`Module.from_address`), registry persists.
- CodeGen pass machinery (`llvm/lib/CodeGen/`: SelectionDAG,
  GlobalISel, register allocation, scheduling, AsmPrinter) →
  `lower()` (a dispatch plan: module address's unit is the base,
  op *i* → unit `(base + i) % 356`) and `execute()` (the plan run
  over resolved payloads, results landed).
- compiler-rt builtins' role (compiler-support arithmetic) → the
  Python arithmetic the ops run on, named as the stand-in it is.
- Shared layer copied byte-identical: `field_layer.py` md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

Every per-vendor target backend by family (X86, AArch64, AMDGPU,
ARM, Hexagon, RISCV, PowerPC, Mips, SystemZ, SPIRV, LoongArch,
WebAssembly, NVPTX, PISA, VE, DirectX, Sparc, M68k, CSKY, AVR,
Xtensa, BPF, Lanai, XCore, MSP430, ARC); instruction selection
(SelectionDAG, GlobalISel, FastISel, `.td` pattern tables) and
register allocation / scheduling as machinery; the MC layer and
object emission (`llvm/lib/MC/` entire: assembler, code emitter,
ELF/COFF/Wasm/GOFF/XCOFF/DXContainer writers, parser,
disassembler); JIT/ORC (`ExecutionEngine/`); the IR textual/binary
formats as formats; DebugInfo; the rest of the scoped include tree
beyond the re-expressed surface; and the out-of-scope list from the
scope lock (clang, lld, MLIR, libc, libcxx, polly, bolt, and
everything else in llvm-project). Full list with reasons in
`llvm-field/README.md`.

## Checks — 24/24 PASS

`reports/stacks/checks/check_llvm_field.py` / `.output.txt` —
imports only `llvm_field`, expected values hand-computed. Covers
the registry containing exactly the one declared target with the
constitution numbers (4/96/256, pointer = 256-bit field address,
per-vendor names refused); a module computing (a+b)·c over landed
payloads ((7+5)·3 = 36, worked out by hand); load/store round-trip
through payloads (stored 36 loads back as 36; indexed load);
the dispatch plan assigning every op a unit inside the 356
((base+i)%356, kinds at the hand-stated boundaries); a second
module chaining off the stored intermediate (36−4 = 32, 32·4 = 128);
and the cross-process persistence gate (module record read back
unchanged and re-executed to 36 in a fresh process). First run
passed 24/24 with no corrections; recorded in the script docstring.

## Pristine verification

`find llvm-scoped -newer reports/stacks/.clone-marker-llvm -type f -not -path '*/.git/*'`
returns **nothing** (marker placed at sparse-checkout completion),
and `git -C llvm-scoped status` is clean — the pristine scoped
checkout is untouched.

## Not claimed

**No machine code for any hardware, real or field, is produced or
claimed** — no object file, no assembly, no binary for any target.
No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock LLVM interop (no IR/bitcode
compatibility, no target ABI, no link compatibility); no
performance claim against the compiled stock toolchain.
