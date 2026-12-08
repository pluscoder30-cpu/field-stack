"""Wave 5 runnable checks — llvm-field (scoped codegen surface).

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed. Corrections record: the first
run passed 24/24 with no corrections — no failures to record.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="llvm-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "llvm-field"))

from llvm_field import (
    Module, execute, get_target, land_values, list_targets, lower,
    resolve_values,
)
from llvm_field.field_layer import (
    FIELD_AUX_UNITS, FIELD_CORE_UNITS, FIELD_GPU_UNITS, FIELD_UNITS_TOTAL,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


def kind_of(unit):
    if unit < 4:
        return "field_gpu"
    if unit < 100:
        return "field_core"
    return "field_aux"


# --- 1. the target registry: exactly one declared target ------------------------
check("registry contains exactly one target", list_targets() == ["field-constitution"],
      str(list_targets()))
t = get_target()
check("target triple-like name", t["triple"] == "field356-holographic-field", t["triple"])
check("target unit counts are the constitution 4/96/256",
      (t["field_gpu_units"], t["field_core_units"], t["field_aux_units"]) == (4, 96, 256)
      and t["units_total"] == 356 == FIELD_UNITS_TOTAL
      and (FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS) == (4, 96, 256))
check("target pointer is a 256-bit field address",
      t["pointer"] == "field-address-256" and t["address_bits"] == 256)
check("a per-vendor target name is refused (no X86/AArch64/...)",
      raises(lambda: get_target("x86_64-unknown-linux-gnu"), KeyError)
      and raises(lambda: get_target("AArch64"), KeyError))

# --- 2. module computing (a+b)*c over landed payloads, by hand ------------------
# hand: a=7, b=5, c=3 -> (7+5)*3 = 36
addr_a = land_values([7], name="a")
addr_b = land_values([5], name="b")
addr_c = land_values([3], name="c")
check("payloads land with distinct 256-bit addresses",
      len({addr_a, addr_b, addr_c}) == 3
      and all(len(a) == 64 for a in (addr_a, addr_b, addr_c)))

m1 = Module("mul_add")
m1.load("x", addr_a)
m1.load("y", addr_b)
m1.load("z", addr_c)
m1.add("t", "x", "y")
m1.mul("r", "t", "z")
m1.store("intermediate", "r")
ex1 = execute(m1)
check("(a+b)*c = (7+5)*3 = 36 by hand", ex1.values["r"] == 36, str(ex1.values))
check("intermediate addend t = 12 by hand", ex1.values["t"] == 12)
check("loaded values match the payloads",
      (ex1.values["x"], ex1.values["y"], ex1.values["z"]) == (7, 5, 3))

# --- 3. load/store round-trip through payloads ----------------------------------
check("store landed a payload that resolves to [36]",
      resolve_values(ex1.stores["intermediate"]) == [36])
rt = Module("roundtrip")
rt.load("v", ex1.stores["intermediate"])
ex_rt = execute(rt)
check("load/store round-trip: stored 36 loads back as 36", ex_rt.values["v"] == 36)
m_idx = Module("idx2")
addr_list = land_values([10, 20, 30], name="list")
m_idx.load("second", addr_list, index=1)
check("load with index=1 of [10,20,30] = 20", execute(m_idx).values["second"] == 20)

# --- 4. dispatch plan: every op assigned a unit inside the 356 -------------------
plan = lower(m1)
check("plan covers every op exactly once", len(plan) == len(m1.ops) == 6,
      str(len(plan)))
check("module record landed with a 256-bit address",
      m1.address is not None and len(m1.address) == 64)
base = int(m1.address[:8], 16) % 356
check("plan units are (base+i)%356 by address dispatch",
      [e.unit for e in plan] == [(base + i) % 356 for i in range(6)],
      str([e.unit for e in plan]))
check("every plan unit inside the 356", all(0 <= e.unit < 356 for e in plan))
check("plan kinds follow the hand-stated boundaries",
      all(e.kind == kind_of(e.unit) for e in plan))
check("plan ops in module order",
      [e.op for e in plan] == ["load", "load", "load", "add", "mul", "store"])

# --- 5. second module: a chain reusing the stored intermediate -------------------
# hand: w = 36 (stored above); k = 4; s = w - k = 32; then s * k = 128
m2 = Module("chain")
m2.load("w", ex1.stores["intermediate"])
m2.const("k", 4)
m2.sub("s", "w", "k")
m2.mul("out", "s", "k")
m2.store("final", "out")
ex2 = execute(m2)
check("chain: 36 - 4 = 32 by hand", ex2.values["s"] == 32)
check("chain: 32 * 4 = 128 by hand", ex2.values["out"] == 128, str(ex2.values))
check("chain final store resolves to [128]",
      resolve_values(ex2.stores["final"]) == [128])
check("unknown target/op surfaces stay refused",
      raises(lambda: Module("bad")._add(type(m1.ops[0])("jit", "r")), ValueError))

# --- 6. persistence gate: module record + payloads in a fresh process ------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'llvm-field')!r})
from llvm_field import Module, execute, resolve_values
mod = Module.from_address({m1.address!r})
ex = execute(mod)
print(ex.values["r"], resolve_values({ex1.stores['intermediate']!r}))
print([o.op for o in mod.ops])
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process reads the module record back unchanged",
      len(lines) == 2 and lines[1] == "['load', 'load', 'load', 'add', 'mul', 'store']",
      child.stdout.strip() or child.stderr.strip())
check("persistence gate: fresh process re-executes to 36 and resolves [36]",
      len(lines) == 2 and lines[0] == "36 [36]",
      lines[0] if lines else child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
