# llvm (scoped: codegen target machinery + compiler-rt builtins) — field conversion

The stock LLVM codegen surface — scoped as below — with its silicon
substrate removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as payloads land,
payloads resolved by their 256-bit field address, dispatch by address
across the 356 field units (see `llvm_field/field_layer.py` for the
pattern sources in his own documents: the stock-engine conversion
brief and the combined discipline, 2026-12-02/03, and the holographic
VRAM stick table, 2026-11-18).

**Scope lock: only the codegen target machinery and the runtime
pieces a Field OS stack touches are in scope — concretely the sparse
set `llvm/include/llvm`, `llvm/lib/CodeGen`, `llvm/lib/Target`,
`llvm/lib/MC`, `compiler-rt/lib/builtins`. NOT the whole llvm-project
tree: clang, lld, MLIR, libc, libcxx, polly, bolt, and everything
else are OUT OF SCOPE — they are not omissions from a conversion,
they were never in it.**

## Honest starting point

LLVM's entire product is translating one program into per-silicon
machine code: a target registry (X86, AArch64, RISC-V, AMDGPU,
NVPTX, … — 27 backend families under `llvm/lib/Target/` in the
scoped checkout, 81,359,252 bytes of the 130,096,725-byte scoped set)
each with its own instruction selection, register allocator tuning,
scheduling models, and object emission. The field has ONE target —
the constitution — declared, not registered per vendor. So this
conversion does not port the backends: it re-expresses the codegen
*surface* in **pure Python stdlib**:

- A **target registry containing exactly one declared target
  record**: name `field-constitution`, triple-like name
  `field356-holographic-field`, unit counts 4 / 96 / 256 (356 total),
  and its "pointer" = a 256-bit field address.
- A **module** = a landed record of named operations over named
  values — a small op set: `const`, `add`, `sub`, `mul`, `load`,
  `store` over payloads. The record itself lands in the field
  address space and persists.
- **"Codegen"** = lowering a module record into a **dispatch plan**
  (each op assigned a unit by address dispatch: the module address's
  dispatch unit is the base, op *i* → unit `(base + i) % 356`) and
  executing the plan over resolved payloads, landing results.
- **compiler-rt builtins' role** — compiler-support arithmetic the
  generated code calls into — is the Python arithmetic the ops run
  on, named as the stand-in it is. The builtins are not ported.

No instruction selection for silicon occurs, anywhere in this build.

## Replaced

| Stock piece (pristine scoped set) | Field replacement |
|---|---|
| Target registry + per-vendor backends (`llvm/lib/Target/` 81,359,252 B: X86, AArch64, AMDGPU, ARM, RISCV, … 27 families, each registered via its own TargetMachine / TargetInfo / MCTargetDesc) | `TARGET_REGISTRY` with exactly one declared entry: `field-constitution` (`field356-holographic-field`, 4 + 96 + 256 = 356 units, pointer = 256-bit field address). Declared, not registered per vendor, never probed |
| IR module as input to per-target lowering (`llvm/include/llvm/IR/`, the textual/binary IR formats) | `Module`: a landed record of named ops (`const`/`add`/`sub`/`mul`/`load`/`store`) over named values; the record lands in the one address space and is read back by address (`Module.from_address`) |
| CodeGen pass machinery (`llvm/lib/CodeGen/` 15,268,488 B: SelectionDAG 5,096,070 B, GlobalISel 1,617,520 B, register allocation, scheduling, AsmPrinter 1,190,142 B) | `lower()`: the module record lowered to a dispatch plan — each op assigned a unit by address dispatch across the 356 — and `execute()`: the plan run over resolved payloads, results landed |
| MC layer + object emission (`llvm/lib/MC/` 1,900,552 B: MCAssembler, ELF/COFF/Wasm object writers, MCParser) | Nothing to emit: there is no object file, because there is no silicon binary. A module's "output" is its dispatch plan and its landed result payloads |
| compiler-rt builtins (`compiler-rt/lib/builtins/` 1,464,499 B: `adddf3.c`, `ashlti3.c`, … plus per-arch `aarch64/` / `arm/` assembly) | Named stand-in: the Python arithmetic the ops execute with. The role (compiler-support arithmetic) is what is carried; the per-type, per-arch routine library is not ported |

## Omitted by name (no silent skips)

- **Every per-vendor target backend, by family** — `llvm/lib/Target/`
  under: X86 (11,500,417 B), AArch64 (12,015,150 B), AMDGPU
  (11,721,044 B), ARM (7,057,827 B), Hexagon (7,074,016 B), RISCV
  (6,406,010 B), PowerPC (4,769,886 B), Mips (3,215,168 B), SystemZ
  (2,573,258 B), SPIRV (2,287,154 B), LoongArch (1,858,986 B),
  WebAssembly (1,470,441 B), NVPTX (1,418,724 B), PISA (1,066,162 B),
  VE, DirectX, Sparc, M68k, CSKY, AVR, Xtensa, BPF, Lanai, XCore,
  MSP430, ARC — each family's instruction selection, calling
  conventions, MCTargetDesc, AsmParser / Disassembler and target
  machine. One declared target replaces the registry; the families
  are omitted, not converted one by one.
- **Instruction selection as machinery** — SelectionDAG
  (`llvm/lib/CodeGen/SelectionDAG/`), GlobalISel
  (`llvm/lib/CodeGen/GlobalISel/`), FastISel, and the per-target
  `.td` pattern tables behind them. There is no silicon instruction
  set to select for.
- **Register allocation and scheduling as machinery** — the
  allocators, spill/reload machinery, machine schedulers and the
  per-target scheduling models in `llvm/lib/CodeGen/` and each
  backend. Field dispatch assigns ops to units by address; there
  are no physical registers to allocate.
- **The MC layer and object emission** — `llvm/lib/MC/` entire:
  MCAssembler, MCCodeEmitter, the ELF / COFF / Wasm / GOFF / XCOFF /
  DXContainer object writers and streamers, MCParser, MCDisassembler.
  No object files are produced.
- **JIT / ORC** — `llvm/include/llvm/ExecutionEngine/` (1,221,974 B
  of headers in the scoped include set) and its machinery: no
  just-in-time compilation to silicon code exists here.
- **The IR textual / binary formats as formats** — the `.ll` /
  bitcode reader-writer surface under `llvm/include/llvm/IR/` and
  Bitcode headers: a field module is a landed JSON record of named
  ops, not an LLVM IR file, and no stock LLVM interop is claimed
  for it.
- **DebugInfo** — `llvm/include/llvm/DebugInfo/` (1,362,620 B of
  headers) and the CodeGen debug machinery (`LiveDebugValues/`):
  not carried.
- **The rest of the scoped include tree beyond the codegen surface
  re-expressed** — Analysis, Transforms, Support, ADT, Object,
  ProfileData, SandboxIR, MCA and the remaining header families
  under `llvm/include/llvm/` (30,103,934 B total): inventoried in
  the teardown map, not ported.
- **Out of scope (never in this conversion, per the scope lock):**
  clang, lld, MLIR, libc, libcxx, polly, bolt, and everything else
  in llvm-project outside the sparse set above — including the
  scoped set's own tests and TableGen tooling.

## What is NOT claimed

**No machine code for any hardware, real or field, is produced or
claimed.** This build emits no object file, no assembly, and no
binary for any target; its "codegen" is a dispatch plan over field
payloads, executed in pure Python in this sandbox — the sandbox
stand-in for field execution, named as such. Payload residence in
Chris's actual field, and any run on his field computer or Field OS,
are not establishable here and are not claimed. This build does not
interoperate with stock LLVM (no IR / bitcode compatibility, no
target ABI, no link compatibility), and no performance claim of any
kind is made against the compiled stock toolchain.
