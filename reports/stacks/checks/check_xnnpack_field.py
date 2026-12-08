"""Wave 2 runnable checks — xnnpack-field.

Runs the FIELD package only (never imports the pristine clone, never
imports stock XNNPACK: pure Python stdlib + xnnpack_field only).
Every expected value is hand-computed in the comments.
Corrections record: the first run failed with a SyntaxError in THIS
check script — a bracket mismatch in the hand-built (1,4,4,1) stride
test tensor. The library code was right and unchanged; the script
was fixed and re-run — 43/43 PASS on the corrected run.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="xnnpack-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "xnnpack-field"))

from xnnpack_field import (
    FieldTensor,
    Subgraph,
    add,
    average_pooling_2d,
    clamp,
    divide,
    fully_connected,
    global_average_pooling,
    load_record,
    max_pooling_2d,
    maximum,
    minimum,
    multiply,
    sigmoid,
    subtract,
    tanh,
    tensor,
)
from xnnpack_field.field_layer import FIELD_UNITS_TOTAL, default_space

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


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def nest_close(a, b, tol=1e-6):
    if isinstance(b, (list, tuple)):
        return isinstance(a, list) and len(a) == len(b) and all(
            nest_close(x, y, tol) for x, y in zip(a, b))
    return close(a, b, tol)


# --- 0. tensor landing -------------------------------------------------------------
a = tensor([[1.0, 2.0], [3.0, 4.0]])
check("tensor shape/dtype", a.shape == (2, 2) and a.dtype == "float32", a.dtype)
check("tensor tolist", a.tolist() == [[1.0, 2.0], [3.0, 4.0]])
check("tensor address is 256-bit hex",
      len(a.address) == 64 and all(c in "0123456789abcdef" for c in a.address),
      a.address[:16] + "…")
unit = a.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
b = tensor([[5.0, 6.0], [7.0, 8.0]])
check("each tensor lands its own address", a.address != b.address)
check("ragged raises", raises(lambda: tensor([[1.0, 2.0], [3.0]]), ValueError))
check("non-fp32 dtype refused (no promotion)",
      raises(lambda: tensor([1.0], dtype="float16"), ValueError))

# --- 1. binary elementwise -----------------------------------------------------------
# a=[[1,2],[3,4]], b=[[5,6],[7,8]]
check("add", add(a, b).tolist() == [[6.0, 8.0], [10.0, 12.0]])
check("subtract", subtract(b, a).tolist() == [[4.0, 4.0], [4.0, 4.0]])
check("multiply", multiply(a, b).tolist() == [[5.0, 12.0], [21.0, 32.0]])
# divide b/a: [[5/1, 6/2], [7/3, 8/4]] = [[5, 3], [2.333..., 2]]
check("divide", nest_close(divide(b, a).tolist(), [[5.0, 3.0], [7.0 / 3.0, 2.0]]))
check("maximum", maximum(a, b).tolist() == [[5.0, 6.0], [7.0, 8.0]])
check("minimum", minimum(a, b).tolist() == [[1.0, 2.0], [3.0, 4.0]])
check("binary shape mismatch raises",
      raises(lambda: add(a, tensor([1.0, 2.0])), ValueError))
check("binary result lands new address", add(a, b).address not in (a.address, b.address))

# --- 2. unary -------------------------------------------------------------------------
check("clamp", clamp(tensor([-1.0, 0.5, 2.0]), 0.0, 1.0).tolist() == [0.0, 0.5, 1.0])
check("clamp bad range raises",
      raises(lambda: clamp(a, 1.0, 0.0), ValueError))
# sigmoid(0) = 0.5 ; sigmoid(1) = 1/(1+e^-1) = 0.7310585786300049
check("sigmoid", nest_close(sigmoid(tensor([0.0, 1.0])).tolist(),
                            [0.5, 0.7310585786300049]))
# tanh(0) = 0 ; tanh(1) = 0.7615941559557649
check("tanh", nest_close(tanh(tensor([0.0, 1.0])).tolist(),
                         [0.0, 0.7615941559557649]))

# --- 3. fully_connected (GEMM over payloads) --------------------------------------------
w = tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])  # (out=2, in=3)
bias = tensor([10.0, 20.0])
# input [[1,2,3]]: out0 = 1+4+9+10 = 24 ; out1 = 4+10+18+20 = 52
fc = fully_connected(tensor([[1.0, 2.0, 3.0]]), w, bias)
check("fully_connected with bias", fc.tolist() == [[24.0, 52.0]], str(fc.tolist()))
check("fully_connected shape", fc.shape == (1, 2))
# batch, no bias: [[1,0,0],[0,1,0]] @ W^T = [[1,4],[2,5]]
check("fully_connected batch no bias",
      fully_connected(tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]), w).tolist()
      == [[1.0, 4.0], [2.0, 5.0]])
check("fully_connected inner mismatch raises",
      raises(lambda: fully_connected(tensor([[1.0, 2.0]]), w), ValueError))
check("fully_connected bias shape raises",
      raises(lambda: fully_connected(tensor([[1.0, 2.0, 3.0]]), w, tensor([1.0])), ValueError))

# --- 4. pooling NHWC ---------------------------------------------------------------------
img = tensor([[[[1.0], [2.0]], [[3.0], [4.0]]]])  # (1,2,2,1)
check("pooling input shape", img.shape == (1, 2, 2, 1))
# avg of 1,2,3,4 = 2.5 ; max = 4
check("average_pooling_2d 2x2", average_pooling_2d(img, 2, 2).tolist() == [[[[2.5]]]])
check("max_pooling_2d 2x2", max_pooling_2d(img, 2, 2).tolist() == [[[[4.0]]]])
# two channels: (1,2,2,2) ch0 = 1,2,3,4 (avg 2.5), ch1 = 10,20,30,40 (avg 25)
img2 = tensor([[[[1.0, 10.0], [2.0, 20.0]], [[3.0, 30.0], [4.0, 40.0]]]])
check("average_pooling_2d channels",
      average_pooling_2d(img2, 2, 2).tolist() == [[[[2.5, 25.0]]]])
check("max_pooling_2d channels",
      max_pooling_2d(img2, 2, 2).tolist() == [[[[4.0, 40.0]]]])
# stride: (1,4,4,1) values 1..16 row-major; 2x2 stride 2 blocks
# max: [1,2,5,6]->6, [3,4,7,8]->8, [9,10,13,14]->14, [11,12,15,16]->16
# avg: 3.5, 5.5, 11.5, 13.5
big = tensor([[[[float(r * 4 + c + 1)] for c in range(4)] for r in range(4)]])
check("max_pooling_2d stride 2",
      max_pooling_2d(big, 2, 2, 2, 2).tolist() == [[[[6.0], [8.0]], [[14.0], [16.0]]]])
check("average_pooling_2d stride 2",
      average_pooling_2d(big, 2, 2, 2, 2).tolist() == [[[[3.5], [5.5]], [[11.5], [13.5]]]])
check("pooling output shape", max_pooling_2d(big, 2, 2, 2, 2).shape == (1, 2, 2, 1))
check("pooling kernel too large raises",
      raises(lambda: max_pooling_2d(img, 3, 3), ValueError))
# global average: img -> 2.5 with shape (1,1,1,1); img2 -> [2.5, 25]
gap = global_average_pooling(img)
check("global_average_pooling", gap.tolist() == [[[[2.5]]]] and gap.shape == (1, 1, 1, 1))
check("global_average_pooling channels",
      global_average_pooling(img2).tolist() == [[[[2.5, 25.0]]]])

# --- 5. subgraph: two nodes executed in order, record landed ------------------------------
sg = Subgraph()
x = tensor([[8.0, 1.0]])
y = tensor([[5.0, 2.0]])
h = sg.binary("add", x, y)          # node 0: [[13, 3]]
out = sg.clamp(h, 0.0, 10.0)        # node 1: [[10, 3]]
check("subgraph end-to-end output", out.tolist() == [[10.0, 3.0]], str(out.tolist()))
check("subgraph node count/order", [n["op"] for n in sg.nodes] == ["add", "clamp"])
check("subgraph node wiring",
      sg.nodes[0]["inputs"] == [x.address, y.address]
      and sg.nodes[0]["output"] == h.address
      and sg.nodes[1]["inputs"] == [h.address]
      and sg.nodes[1]["output"] == out.address)
check("subgraph clamp params recorded",
      sg.nodes[1]["params"] == {"minimum_value": 0.0, "maximum_value": 10.0})
rec_addr = sg.finalize()
check("subgraph record landed at 256-bit address",
      len(rec_addr) == 64 and all(c in "0123456789abcdef" for c in rec_addr))
rec = load_record(rec_addr)
check("subgraph record resolves to same nodes", rec == {"nodes": sg.nodes})
check("subgraph unknown op raises",
      raises(lambda: Subgraph().binary("convolution", x, y), ValueError))

# --- 6. persistence gate: land here, resolve byte-identical in a child process -------------
addr = a.address
parent_digest = hashlib.sha256(default_space().resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'xnnpack-field')!r})
from xnnpack_field import FieldTensor
from xnnpack_field.field_layer import default_space
t = FieldTensor.from_address({addr!r})
print(t.tolist())
print(t.dtype, t.shape)
print(hashlib.sha256(default_space().resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[[1.0, 2.0], [3.0, 4.0]]", "float32 (2, 2)", parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
