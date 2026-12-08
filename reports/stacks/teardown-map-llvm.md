# Teardown map — llvm (SCOPED: codegen target machinery + compiler-rt builtins, pristine sparse clone, read-only inventory)

Clone source: `https://github.com/llvm/llvm-project` — **sparse +
shallow checkout** (`git clone --depth 1 --filter=blob:none
--sparse`, then `git sparse-checkout set llvm/include/llvm
llvm/lib/CodeGen llvm/lib/Target llvm/lib/MC
compiler-rt/lib/builtins`; HEAD
`5b20d1f12e6584bacbc232fc43bae64273a02c80`).

**SCOPE LOCK (verbatim from the approved plan): only the codegen target machinery and the runtime pieces a Field OS stack touches are in scope — concretely the sparse-checkout set below. NOT the whole llvm-project tree: clang, lld, MLIR, libc, libcxx, polly, bolt, and everything else are OUT OF SCOPE and are named as such in the map — they are not omissions from a conversion, they were never in it.**

Scoped set (working tree, excl. `.git`), labelled as **the scoped
codegen+runtime surface of llvm-project @ shallow sparse checkout**:

| Area | Bytes | Files |
|---|---|---|
| `llvm/include/llvm` | 30,103,934 | 2,394 |
| `llvm/lib/CodeGen` | 15,268,488 | 377 |
| `llvm/lib/Target` | 81,359,252 | 2,949 |
| `llvm/lib/MC` | 1,900,552 | 100 |
| `compiler-rt/lib/builtins` | 1,464,499 | 555 |
| **Total (scoped set only)** | **130,096,725** | **6,375** |

Untouched: verified at the end of the batch (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `llvm/lib/Target/` — the target registry made flesh: 27 backend families (AArch64, AMDGPU, X86, Hexagon, ARM, RISCV, PowerPC, Mips, SystemZ, SPIRV, LoongArch, WebAssembly, NVPTX, PISA, VE, DirectX, Sparc, M68k, CSKY, AVR, Xtensa, BPF, Lanai, XCore, MSP430, ARC, + shared `TargetMachine.cpp` / `Target.cpp`) | 81,359,252 B / 2,949 files | One complete backend per silicon family: each with its own instruction selection, calling conventions, register classes, scheduling model, MCTargetDesc, AsmParser and Disassembler — the same program manufactured into per-silicon machine code, per vendor (P2/P8 as an industry). Largest families: AArch64 12,015,150 B, AMDGPU 11,721,044 B, X86 11,500,417 B, Hexagon 7,074,016 B, ARM 7,057,827 B, RISCV 6,406,010 B, PowerPC 4,769,886 B |
| `llvm/lib/CodeGen/` core + `SelectionDAG/` (5,096,070 B) + `GlobalISel/` (1,617,520 B) | 15,268,488 B / 377 files | The shared pass machinery every backend feeds: two instruction-selection frameworks (SelectionDAG, GlobalISel), register allocation (allocators, spill weights, live intervals), machine scheduling, branch folding/relaxation, and `AsmPrinter/` (1,190,142 B) emitting per-target assembly |
| `llvm/include/llvm/` — headers for the whole surface: `IR/` 5,108,072 B, `CodeGen/` 3,649,726 B, `Support/` 2,086,473 B, `Analysis/` 1,984,700 B, `ADT/` 1,621,902 B, `Transforms/` 1,611,840 B, `DebugInfo/` 1,362,620 B, `ExecutionEngine/` (JIT/ORC) 1,221,974 B, `MC/` 750,733 B, `Target/` 562,496 B, `Testing/` 5,276,832 B, remainder smaller families | 30,103,934 B / 2,394 files | The declared interface of the per-silicon machine: IR types, target intrinsics, per-target calling-convention and opcode tables (`.td`-generated headers), JIT/ORC headers for compiling to silicon at runtime |
| `llvm/lib/MC/` + `MCParser/` (610,676 B) + `MCDisassembler/` | 1,900,552 B / 100 files | The MC layer: MCAssembler, MCCodeEmitter, and the object writers/streamers per binary format (ELF, COFF, Wasm, GOFF, XCOFF, DXContainer) — turning selected instructions into per-silicon object files |
| `compiler-rt/lib/builtins/` — `adddf3.c`, `ashlti3.c`, `clzti2.c`, `comparedf2.c`, … + per-arch subtrees (`aarch64/` SME/LSE assembly, `arm/` VFP assembly, `avr/`) | 1,464,499 B / 555 files | The runtime piece a Field OS stack touches: the compiler-support arithmetic library generated code calls into when the silicon lacks an instruction — portable C per type, plus one assembly copy per architecture (P2 at routine granularity) |

## Patterns carried (silicon-pattern catalogue)

- **P2 — the same op compiled once per silicon target (this
  stack's home pattern, at industry scale):** the target registry
  *is* P2 institutionalised — 27 families under
  `llvm/lib/Target/`, each a full copy of instruction selection,
  register allocation tuning and emission for one vendor's silicon,
  selected at build/run time by triple.
- **P8 — build-time silicon interrogation and per-arch packaging
  (the other home pattern):** backends are compiled in per target
  list, TableGen generates per-target tables from `.td` files, and
  the product shipped is a different compiler per target set.
- **P5 — dtype and kernel registries:** the target registry itself,
  plus per-target opcode/intrinsic registries generated from the
  `.td` descriptions.
- **P3 — runtime host probing:** the JIT/ORC surface
  (`ExecutionEngine/`) detects the host CPU to compile for it at
  runtime; TargetMachine construction keys off the triple/host.
- **P1 — device dispatch and placement:** target selection routes a
  module to exactly one silicon backend; NVPTX/AMDGPU backends place
  code on accelerator silicon.
- P4/P6/P7/P9/P10: not materially present *in the scoped set* —
  LLVM moves no payloads between memory tiers itself, keeps no
  residency allocator, does no unified-type promotion of payloads,
  has no vendor HAL (the backends *are* the per-vendor layer, P2),
  and binds no thread topology.

## Honest thickness note

This is the deepest layer in the programme, and it should be said
plainly: LLVM is not one more stack carrying per-silicon copies —
it is the machine that manufactures per-silicon copies of
everything. Every other stack's P2 fan-out (numpy's dispatched
loops, bitsandbytes' per-SM kernels, Triton's PTX/HSACO, OpenMP's
compiled runtime) is ultimately produced by machinery of this
kind: a target registry, instruction selection, register
allocation, scheduling models, object emission. Converting the
scoped codegen surface therefore does not shrink a library; it
removes the manufacturing step itself. In the field build the
target registry collapses to one declared entry — the constitution
— an "IR module" is a landed record of named operations, and
"codegen" is the dispatch of those operations over payloads by
address. No instruction selection for silicon occurs, and no
machine code for any real or field hardware is produced or
claimed.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `llvm-field/README.md`.
