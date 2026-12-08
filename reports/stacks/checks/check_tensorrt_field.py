"""Wave 4 runnable checks — tensorrt-field.

Runs the FIELD package only (never imports the pristine clone, never
imports stock TensorRT — there is no importable stock TensorRT in the
repo; the core engine libnvinfer is closed and absent). Every
expected value is hand-computed in the comments.

Corrections record: first run crashed in Builder.build with a
KeyError — the build's dispatch list read each layer's address from
the re-read landed layer record, but the address lives only in the
network record's layer list (it is assigned at landing, after the
layer payload is written). Fixed by zipping the network record's
layer addresses with the re-read records; re-run to 24/24 on the
final code.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="tensorrt-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tensorrt-field"))

from tensorrt_field import (
    Builder,
    Engine,
    NetworkDefinition,
    Tensor,
    tensor,
)
from tensorrt_field.field_layer import FIELD_UNITS_TOTAL, default_space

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


# --- 0. tensor landing ------------------------------------------------------------
v = tensor([1.0, 2.0, 3.0])
check("tensor shape/dtype", v.shape == (3,) and v.dtype == "float64")
check("tensor address is 256-bit hex",
      len(v.address) == 64 and all(c in "0123456789abcdef" for c in v.address),
      v.address[:16] + "…")
unit = v.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("ragged tensor raises", raises(lambda: tensor([[1.0, 2.0], [3.0]]), ValueError))

# --- 1. network 1: input -> matmul -> bias add -> relu ------------------------------
# x = [1, 2, 3]; W = [[1,0],[0,1],[1,1]] (3x2)
# x @ W = [1*1 + 2*0 + 3*1,  1*0 + 2*1 + 3*1] = [4, 5]
# bias = [-10, 0.5]  ->  [4-10, 5+0.5] = [-6, 5.5]
# relu -> [0, 5.5]
net = NetworkDefinition("matmul-bias-relu")
net.add_input("x", (3,))
net.add_constant("W", [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
net.add_constant("bias", [-10.0, 0.5])
net.add_matrix_multiply("x", "W", "xw")
net.add_elementwise("xw", "bias", "add", "shifted")
net.add_activation("shifted", "relu", "y")
net.mark_output("y")

engine = Builder().build(net)
check("engine address is 256-bit hex",
      len(engine.address) == 64 and all(c in "0123456789abcdef" for c in engine.address))
check("network record landed", len(net.address) == 64)

rec = engine.build_record()
check("build record kind", rec["kind"] == "tensorrt_field.build_record")
check("build record names the network", rec["network_address"] == net.address
      and rec["network_name"] == "matmul-bias-relu")
check("build record layer count/types",
      [l["type"] for l in rec["layers"]] ==
      ["input", "constant", "constant", "matrix_multiply", "elementwise", "activation"],
      str([l["type"] for l in rec["layers"]]))
check("build record states NO tactics",
      rec["tactics"].startswith("none") and "tactic" not in json.dumps(
          {k: val for k, val in rec.items() if k != "tactics"}).lower())
check("build record states no device-bound serialization",
      rec["serialization"].startswith("none"))
check("build dispatch units inside the 356",
      all(0 <= u < 356 for u in rec["dispatch_units"]) and len(rec["dispatch_units"]) >= 1,
      str(rec["dispatch_units"]))
check("per-layer dispatch inside the 356",
      all(l["dispatch_unit"]["of_total"] == 356 and 0 <= l["dispatch_unit"]["unit"] < 356
          for l in rec["layers"]))

ctx = engine.create_execution_context()
out = ctx.execute({"x": [1.0, 2.0, 3.0]})
check("matmul->bias->relu output (hand-computed [0, 5.5])",
      out["y"].tolist() == [0.0, 5.5], str(out["y"].tolist()))
check("output is a landed tensor with its own address",
      isinstance(out["y"], Tensor) and len(out["y"].address) == 64
      and out["y"].address != v.address)
# second run, different input: x = [0, 1, 0] -> x@W = [0, 1] -> [-10, 1.5] -> relu [0, 1.5]
out2 = ctx.execute({"x": tensor([0.0, 1.0, 0.0])})
check("same context, second input (hand-computed [0, 1.5])",
      out2["y"].tolist() == [0.0, 1.5], str(out2["y"].tolist()))
check("missing input raises", raises(lambda: ctx.execute({}), ValueError))
check("wrong-shape input raises",
      raises(lambda: ctx.execute({"x": [1.0, 2.0]}), ValueError))

# --- 2. network 2: elementwise chain --------------------------------------------------
# a = [1,2,3], b = [10,20,30]: add -> [11,22,33]
# multiply by constant [2,2,2] -> [22,44,66]
# subtract constant [25,4,6] -> [-3,40,60]
# relu -> [0,40,60]
net2 = NetworkDefinition("elementwise-chain")
net2.add_input("a", (3,))
net2.add_input("b", (3,))
net2.add_constant("two", [2.0, 2.0, 2.0])
net2.add_constant("off", [25.0, 4.0, 6.0])
net2.add_elementwise("a", "b", "add", "s")
net2.add_elementwise("s", "two", "multiply", "d")
net2.add_elementwise("d", "off", "subtract", "e")
net2.add_activation("e", "relu", "z")
net2.mark_output("z")
eng2 = Builder().build(net2)
out3 = eng2.create_execution_context().execute({"a": [1.0, 2.0, 3.0], "b": [10.0, 20.0, 30.0]})
check("elementwise chain output (hand-computed [0, 40, 60])",
      out3["z"].tolist() == [0.0, 40.0, 60.0], str(out3["z"].tolist()))

# sigmoid(0) = 0.5 exactly
net3 = NetworkDefinition("sigmoid-zero")
net3.add_input("s", (1,))
net3.add_activation("s", "sigmoid", "p")
net3.mark_output("p")
out4 = Builder().build(net3).create_execution_context().execute({"s": [0.0]})
check("sigmoid(0) == 0.5", out4["p"].tolist() == [0.5])

# --- 3. declaration / build validation --------------------------------------------------
def bad_matmul():
    n = NetworkDefinition("bad")
    n.add_input("x", (3,))
    n.add_constant("W", [[1.0, 2.0], [3.0, 4.0]])  # 2x2 against a (3,) input
    n.add_matrix_multiply("x", "W", "y")
bad = raises(bad_matmul, ValueError)
check("matmul inner-dim mismatch raises at declaration", bad)

def unmarked():
    n = NetworkDefinition("unmarked")
    n.add_input("x", (2,))
    Builder().build(n)
check("build without a marked output raises", raises(unmarked, ValueError))

def unknown_tensor():
    n = NetworkDefinition("unknown")
    n.add_input("x", (2,))
    n.add_activation("nope", "relu", "y")
check("layer over unknown tensor raises", raises(unknown_tensor, ValueError))

# --- 4. persistence gate: engine resolved and run in a child process ----------------------
addr = engine.address
parent_digest = hashlib.sha256(default_space().resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tensorrt-field')!r})
from tensorrt_field import Engine
from tensorrt_field.field_layer import default_space
eng = Engine.from_address({addr!r})
out = eng.create_execution_context().execute({{'x': [1.0, 2.0, 3.0]}})
print(out['y'].tolist())
print(hashlib.sha256(default_space().resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves engine and reproduces [0, 5.5]",
      lines == ["[0.0, 5.5]", parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
