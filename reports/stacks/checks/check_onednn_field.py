"""Wave 5 runnable checks — onednn-field.

Runs the FIELD package only (never imports the pristine clone, never
imports stock oneDNN: pure Python stdlib + onednn_field only).
Every expected value is hand-computed in the comments.
Corrections record: none — 52/52 PASS on the first run, library and
script unchanged (see .output.txt).
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="onednn-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "onednn-field"))

from onednn_field import (
    Engine,
    FieldTensor,
    PrimitiveDescriptor,
    Stream,
    avg_pooling,
    convolution,
    eltwise,
    inner_product,
    load_descriptor,
    load_reorder_record,
    load_stream_log,
    matmul,
    max_pooling,
    reduction_sum,
    relu,
    reorder,
    sigmoid,
    softmax,
    sum_tensors,
    tanh,
    tensor,
)
from onednn_field.field_layer import FIELD_UNITS_TOTAL, default_space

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


# --- 0. landing, engine, stream ---------------------------------------------------
a = tensor([[1.0, 2.0], [3.0, 4.0]], layout="ab")
check("tensor shape/dtype/layout", a.shape == (2, 2) and a.dtype == "float32" and a.layout == "ab")
check("tensor tolist", a.tolist() == [[1.0, 2.0], [3.0, 4.0]])
check("tensor address is 256-bit hex",
      len(a.address) == 64 and all(c in "0123456789abcdef" for c in a.address),
      a.address[:16] + "…")
unit = a.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
eng = Engine()
check("engine is the field space record", eng.kind == "field" and eng.space is default_space())
st = Stream(eng)
b = tensor([[5.0, 6.0], [7.0, 8.0]], layout="ab")
entry = st.record("matmul", [a, b], matmul(a, b))
check("stream ordering record", entry["seq"] == 0 and entry["op"] == "matmul"
      and entry["inputs"] == [a.address, b.address])
log_addr = st.land_log()
check("stream log landed and resolves", load_stream_log(log_addr)["stream_log"][0]["op"] == "matmul")
check("unsupported dtype refused (no promotion)",
      raises(lambda: tensor([1.0], dtype="float16"), ValueError))
check("ragged raises", raises(lambda: tensor([[1.0, 2.0], [3.0]]), ValueError))

# --- 1. matmul ----------------------------------------------------------------------
# [[1,2],[3,4]] @ [[5,6],[7,8]] = [[1*5+2*7, 1*6+2*8], [3*5+4*7, 3*6+4*8]] = [[19,22],[43,50]]
mm = matmul(a, b)
check("matmul 2-D", mm.tolist() == [[19.0, 22.0], [43.0, 50.0]], str(mm.tolist()))
check("matmul result lands new address", mm.address not in (a.address, b.address))
check("matmul inner mismatch raises",
      raises(lambda: matmul(a, tensor([[1.0, 2.0, 3.0]])), ValueError))
# batched: batch0 identity @ [[1,2],[3,4]] = [[1,2],[3,4]]; batch1 2*I @ same = [[2,4],[6,8]]
batched = matmul(tensor([[[1.0, 0.0], [0.0, 1.0]], [[2.0, 0.0], [0.0, 2.0]]]),
                 tensor([[[1.0, 2.0], [3.0, 4.0]], [[1.0, 2.0], [3.0, 4.0]]]))
check("matmul batched 3-D",
      batched.tolist() == [[[1.0, 2.0], [3.0, 4.0]], [[2.0, 4.0], [6.0, 8.0]]])

# --- 2. inner_product ------------------------------------------------------------------
w = tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])  # (out=2, in=3)
bias = tensor([10.0, 20.0])
# input [[1,2,3]]: out0 = 1+4+9+10 = 24 ; out1 = 4+10+18+20 = 52
ip = inner_product(tensor([[1.0, 2.0, 3.0]]), w, bias)
check("inner_product with bias", ip.tolist() == [[24.0, 52.0]], str(ip.tolist()))
check("inner_product no bias",
      inner_product(tensor([[1.0, 0.0, 0.0]]), w).tolist() == [[1.0, 4.0]])
check("inner_product mismatch raises",
      raises(lambda: inner_product(tensor([[1.0, 2.0]]), w), ValueError))

# --- 3. eltwise -------------------------------------------------------------------------
check("relu", relu(tensor([-1.0, 0.5, 2.0])).tolist() == [0.0, 0.5, 2.0])
check("eltwise generic relu", eltwise(tensor([-3.0, 3.0]), "relu").tolist() == [0.0, 3.0])
# sigmoid(0)=0.5 ; sigmoid(1)=0.7310585786300049
check("sigmoid", nest_close(sigmoid(tensor([0.0, 1.0])).tolist(), [0.5, 0.7310585786300049]))
# tanh(0)=0 ; tanh(1)=0.7615941559557649
check("tanh", nest_close(tanh(tensor([0.0, 1.0])).tolist(), [0.0, 0.7615941559557649]))
check("eltwise unknown alg raises", raises(lambda: eltwise(a, "gelu"), ValueError))

# --- 4. convolution (direct, NCHW) --------------------------------------------------------
img = tensor([[[[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]]]])  # (1,1,3,3)
kern = tensor([[[[1.0, 0.0], [0.0, 1.0]]]])  # diagonal 2x2
# out[i][j] = in[i][j] + in[i+1][j+1]: [[1+5, 2+6], [4+8, 5+9]] = [[6,8],[12,14]]
conv = convolution(img, kern)
check("convolution diagonal kernel", conv.tolist() == [[[[6.0, 8.0], [12.0, 14.0]]]], str(conv.tolist()))
check("convolution output shape", conv.shape == (1, 1, 2, 2))
check("convolution with bias +10",
      convolution(img, kern, tensor([10.0])).tolist() == [[[[16.0, 18.0], [22.0, 24.0]]]])
# stride 2, kernel picks top-left of each 2x2 block of 1..16: [[1,3],[9,11]]
big = tensor([[[[float(r * 4 + c + 1) for c in range(4)] for r in range(4)]]])
pick = tensor([[[[1.0, 0.0], [0.0, 0.0]]]])
check("convolution stride 2",
      convolution(big, pick, strides=(2, 2)).tolist() == [[[[1.0, 3.0], [9.0, 11.0]]]])
# padding 1, 1x1 input [[5]], 1x1 kernel [[2]] -> [[10]] (pad adds zeros around, centre only)
check("convolution padding",
      convolution(tensor([[[[5.0]]]]), tensor([[[[2.0]]]]), padding=(1, 1)).tolist()
      == [[[[0.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 0.0]]]])
check("convolution channel mismatch raises",
      raises(lambda: convolution(img, tensor([[[[1.0]], [[1.0]]]])), ValueError))

# --- 5. pooling (NCHW) ---------------------------------------------------------------------
sq = tensor([[[[1.0, 2.0], [3.0, 4.0]]]])  # (1,1,2,2): max 4, avg 2.5
check("max_pooling 2x2", max_pooling(sq, 2).tolist() == [[[[4.0]]]])
check("avg_pooling 2x2", avg_pooling(sq, 2).tolist() == [[[[2.5]]]])
# 4x4 1..16, 2x2 stride 2: max [[6,8],[14,16]], avg [[3.5,5.5],[11.5,13.5]]
check("max_pooling stride 2",
      max_pooling(big, 2, 2).tolist() == [[[[6.0, 8.0], [14.0, 16.0]]]])
check("avg_pooling stride 2",
      avg_pooling(big, 2, 2).tolist() == [[[[3.5, 5.5], [11.5, 13.5]]]])
check("pooling kernel too large raises", raises(lambda: max_pooling(sq, 3), ValueError))

# --- 6. softmax -----------------------------------------------------------------------------
# softmax([0,0]) = [0.5, 0.5]; softmax([1,0]) = [e/(e+1), 1/(e+1)]
check("softmax uniform", nest_close(softmax(tensor([0.0, 0.0])).tolist(), [0.5, 0.5]))
check("softmax known values",
      nest_close(softmax(tensor([1.0, 0.0])).tolist(), [0.7310585786300049, 0.2689414213699951]))
sm2 = softmax(tensor([[1.0, 0.0], [0.0, 0.0]]), axis=-1)
check("softmax 2-D rows sum to 1",
      nest_close(sm2.tolist(), [[0.7310585786300049, 0.2689414213699951], [0.5, 0.5]]))
check("softmax axis 0",
      nest_close(softmax(tensor([[1.0, 0.0], [0.0, 0.0]]), axis=0).tolist(),
                 [[0.7310585786300049, 0.5], [0.2689414213699951, 0.5]]))
check("softmax bad axis raises", raises(lambda: softmax(a, axis=5), ValueError))

# --- 7. sum / reduction ----------------------------------------------------------------------
x = tensor([1.0, 2.0], layout="a")
y = tensor([3.0, 4.0], layout="a")
# 2*[1,2] + 0.5*[3,4] = [3.5, 6]
check("sum_tensors scaled", sum_tensors(x, y, 2.0, 0.5).tolist() == [3.5, 6.0])
check("sum_tensors layout mismatch raises (no silent reorder)",
      raises(lambda: sum_tensors(x, tensor([3.0, 4.0], layout="b")), ValueError))
m = tensor([[1.0, 2.0], [3.0, 4.0]])
check("reduction_sum all", reduction_sum(m).tolist() == [10.0])
check("reduction_sum axis 0", reduction_sum(m, axis=0).tolist() == [4.0, 6.0])
check("reduction_sum axis 1", reduction_sum(m, axis=1).tolist() == [3.0, 7.0])
check("reduction_sum bad axis raises", raises(lambda: reduction_sum(m, axis=3), ValueError))

# --- 8. descriptor + reorder records -----------------------------------------------------------
desc = PrimitiveDescriptor("convolution",
                           shapes={"src": (1, 1, 3, 3), "weights": (1, 1, 2, 2), "dst": (1, 1, 2, 2)},
                           dtypes={"src": "float32", "weights": "float32", "dst": "float32"},
                           params={"strides": [1, 1], "padding": [0, 0]})
check("descriptor landed at 256-bit address",
      len(desc.address) == 64 and all(c in "0123456789abcdef" for c in desc.address))
rec = load_descriptor(desc.address)
check("descriptor record round-trip",
      rec["op"] == "convolution" and rec["implementation"] == "field-single"
      and rec["shapes"]["dst"] == [1, 1, 2, 2] and rec["params"]["strides"] == [1, 1],
      str(rec)[:80])
src = tensor([[1.0, 2.0], [3.0, 4.0]], layout="ab")
dst = reorder(src, "ba")
check("reorder values unchanged", dst.tolist() == src.tolist() == [[1.0, 2.0], [3.0, 4.0]])
check("reorder carries new layout header", dst.layout == "ba" and src.layout == "ab")
check("reorder lands new address", dst.address != src.address)
rrec = load_reorder_record(dst.reorder_record_address)
check("reorder record round-trip",
      rrec["op"] == "reorder" and rrec["src"] == src.address and rrec["dst"] == dst.address
      and rrec["from_layout"] == "ab" and rrec["to_layout"] == "ba"
      and rrec["values_unchanged"] is True, str(rrec)[:80])
# dtype separation: int32 tensor keeps its encoding; mixing dtypes is an error, not a promotion
i32 = tensor([1, 2], dtype="int32", layout="a")
check("int32 payload keeps its encoding", i32.dtype == "int32" and i32.tolist() == [1, 2])
check("mixed dtype sum raises (no promotion)",
      raises(lambda: sum_tensors(x, i32), ValueError))

# --- 9. persistence gate -------------------------------------------------------------------------
addr = a.address
parent_digest = hashlib.sha256(default_space().resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'onednn-field')!r})
from onednn_field import FieldTensor
from onednn_field.field_layer import default_space
t = FieldTensor.from_address({addr!r})
print(t.tolist())
print(t.dtype, t.shape, t.layout)
print(hashlib.sha256(default_space().resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[[1.0, 2.0], [3.0, 4.0]]", "float32 (2, 2) ab", parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
