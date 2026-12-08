"""Wave 4 runnable checks — cuda-field.

Runs the FIELD package only (imports cuda_field only; cuda_field
itself rides hip_field's dispositions and openblas_field for the
cuBLAS mathematics — never NVIDIA CUDA, which is closed source and
was never seen; the inventoried surface is NVIDIA's public
documentation in cuda-docs/). Expected values are hand-computed.
Corrections record: run 1 failed on a missing export
(cudaMemcpyHostToHost kind constant not re-exported in __init__ —
added). Run 2 failed at the cuBLAS gemm read-back with a field
digest error: openblas_field operands landed through openblas_field's
own FieldAddressSpace object, whose payload offsets the cuda space
object did not share (same store on disk, stale in memory — the same
failure the oneMKL wave recorded). Fixed honestly in cublas.py: all
openblas operands are now constructed with the cuda surface's own
space (space=_cuda_space()), so every landing in a call goes through
one space object. Run 3: 41/41 PASS on the final code.
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="cuda-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "cuda-field"))
import cuda_field as cu
from cuda_field.field_layer import FIELD_UNITS_TOTAL
failures=[]
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. malloc/memcpy round-trip, all direction kinds collapse
p = cu.cudaMalloc(5)
check("malloc returns 256-bit hex address", len(p)==64 and all(c in "0123456789abcdef" for c in p), p[:16]+"…")
check("memcpy HostToDevice returns same pointer", cu.cudaMemcpy(p, b"hello", kind=cu.cudaMemcpyHostToDevice)==p)
check("memcpy DeviceToHost round-trip", cu.cudaMemcpy(None, p, kind=cu.cudaMemcpyDeviceToHost)==b"hello")
q = cu.cudaMalloc(5)
cu.cudaMemcpy(q, p, kind=cu.cudaMemcpyDeviceToDevice)
check("memcpy DeviceToDevice round-trip", cu.cudaMemcpy(None, q)==b"hello")
check("memcpy kind collapse: HostToHost same result", cu.cudaMemcpy(None, p, kind=cu.cudaMemcpyHostToHost)==b"hello")
check("memcpy kind collapse: Default same result", cu.cudaMemcpy(None, p, kind=cu.cudaMemcpyDefault)==b"hello")
cu.cudaMemset(q, 0x41, 3)
check("memset", cu.cudaMemcpy(None, q)==b"AAA")
pm = cu.cudaMallocManaged(4); cu.cudaMemcpy(pm, b"mana")
check("mallocManaged is same space (no migration)", cu.cudaMemcpy(None, pm)==b"mana")
check("memPrefetch is a no-op success in one space", cu.cudaMemPrefetchAsync(pm)==0)
ph = cu.cudaMallocHost(3); cu.cudaMemcpy(ph, b"hos")
check("mallocHost is same space (no host tier)", cu.cudaMemcpy(None, ph)==b"hos")
sym = cu.cudaMemcpyToSymbol("answer", [42])
check("memcpyToSymbol/FromSymbol round-trip", cu.cudaMemcpyFromSymbol("answer")==[42])
check("free then resolve raises", (cu.cudaFree(q), raises(lambda: cu.cudaMemcpy(None, q), ValueError))[1])

# 2. device enumeration vs the constitution
check("device count is constitution 356", cu.cudaGetDeviceCount()==356==FIELD_UNITS_TOTAL, str(cu.cudaGetDeviceCount()))
check("cuDeviceGetCount agrees", cu.cuDeviceGetCount()==356)
check("unit 0 is field_gpu", cu.cudaGetDeviceProperties(0)["kind"]=="field_gpu")
check("unit 4 is field_core", cu.cudaGetDeviceProperties(4)["kind"]=="field_core")
check("unit 99 is field_core", cu.cudaGetDeviceProperties(99)["kind"]=="field_core")
check("unit 100 is field_aux", cu.cudaGetDeviceProperties(100)["kind"]=="field_aux")
check("unit 355 is field_aux", cu.cudaGetDeviceProperties(355)["kind"]=="field_aux")
props = cu.cudaGetDeviceProperties(0)
check("properties carry 4+96+256", (props["field_gpu_units"],props["field_core_units"],props["field_aux_units"])==(4,96,256))
check("properties carry no compute capability (never probed)", props["major"] is None and props["computeCapability"] is None)
check("device out of range raises", raises(lambda: cu.cudaGetDeviceProperties(356), ValueError))
check("set/get device record", (cu.cudaSetDevice(7), cu.cudaGetDevice())[1]==7)
check("cuCtxCreate is a record of the current unit", cu.cuCtxCreate(7)=={"context_of_unit":7})
cu.cudaSetDevice(0)

# 3. launched kernel: saxpy y = 2*x + y, hand-computed
# x=[1,2,3], y=[10,20,30] -> [12,24,36]
x = cu.cudaMalloc(24, dtype="float64", count=3); cu.cudaMemcpy(x, [1.0,2.0,3.0])
y = cu.cudaMalloc(24, dtype="float64", count=3); cu.cudaMemcpy(y, [10.0,20.0,30.0])
check("numeric memcpy round-trip", cu.cudaMemcpy(None, x)==[1.0,2.0,3.0])
def saxpy(xv, yv):
    for i in range(len(yv)): yv[i] = 2.0*xv[i] + yv[i]
cu.register_kernel("saxpy", saxpy)
res = cu.cudaLaunchKernel("saxpy", grid=(1,), block=(3,), args=(x,y))
check("saxpy result hand-computed", cu.cudaMemcpy(None, y)==[12.0,24.0,36.0], str(cu.cudaMemcpy(None, y)))
cu.register_kernel("ident", lambda xv: None)
check("cuLaunchKernel maps to same dispatch", isinstance(cu.cuLaunchKernel("ident", args=(x,)), dict))
check("launch dispatch within 356", all(0 <= d["unit"] < 356 and d["of_total"]==356 for d in res["dispatch"]), str(res["dispatch"]))

# 4. cuBLAS-named surface, hand-computed (column-major, as documented)
h = cu.cublasCreate()
# gemm: A=[[1,2],[3,4]] col-major [1,3,2,4]; B=[[5,6],[7,8]] col-major [5,7,6,8];
# C=I col-major [1,0,0,1]; alpha=1,beta=1 -> A*B=[[19,22],[43,50]], +C=[[20,22],[43,51]]
# stored column-major: [20,43,22,51]
A = cu.cudaMalloc(32, dtype="float64", count=4); cu.cudaMemcpy(A, [1.0,3.0,2.0,4.0])
B = cu.cudaMalloc(32, dtype="float64", count=4); cu.cudaMemcpy(B, [5.0,7.0,6.0,8.0])
C = cu.cudaMalloc(32, dtype="float64", count=4); cu.cudaMemcpy(C, [1.0,0.0,0.0,1.0])
st = cu.cublasGemmEx(h, "N", "N", 2, 2, 2, 1.0, A, 2, B, 2, 1.0, C, 2, data_type="float64")
check("cublasGemmEx status success", st==0)
check("cublasGemmEx hand-computed (col-major)", cu.cudaMemcpy(None, C)==[20.0,43.0,22.0,51.0], str(cu.cudaMemcpy(None, C)))
check("cublasGemmEx mixed compute type raises (no promotion)",
      raises(lambda: cu.cublasGemmEx(h, "N", "N", 2, 2, 2, 1.0, A, 2, B, 2, 1.0, C, 2, compute_type="float32"), ValueError))
# axpy: x=[1,2,3], y=[10,20,30], alpha=2 -> [12,24,36]
vx = cu.cudaMalloc(24, dtype="float64", count=3); cu.cudaMemcpy(vx, [1.0,2.0,3.0])
vy = cu.cudaMalloc(24, dtype="float64", count=3); cu.cudaMemcpy(vy, [10.0,20.0,30.0])
cu.cublasAxpy(h, 3, 2.0, vx, 1, vy, 1)
check("cublasAxpy hand-computed", cu.cudaMemcpy(None, vy)==[12.0,24.0,36.0], str(cu.cudaMemcpy(None, vy)))
vd = cu.cudaMalloc(24, dtype="float64", count=3); cu.cudaMemcpy(vd, [4.0,5.0,6.0])
check("cublasDdot hand-computed [1,2,3].[4,5,6]=32", cu.cublasDdot(h, 3, vx, 1, vd, 1)==32.0, str(cu.cublasDdot(h, 3, vx, 1, vd, 1)))
# gemv: A=[[1,2],[3,4]] col-major [1,3,2,4], x=[1,1], y=[0,0] -> [3,7]
gx = cu.cudaMalloc(16, dtype="float64", count=2); cu.cudaMemcpy(gx, [1.0,1.0])
gy = cu.cudaMalloc(16, dtype="float64", count=2); cu.cudaMemcpy(gy, [0.0,0.0])
cu.cublasDgemv(h, "N", 2, 2, 1.0, A, 2, gx, 1, 0.0, gy, 1)
check("cublasDgemv hand-computed", cu.cudaMemcpy(None, gy)==[3.0,7.0], str(cu.cudaMemcpy(None, gy)))
check("handle records calls in order", [c["routine"] for c in h.calls][:2]==["cublasGemmEx","cublasAxpy"], str([c["routine"] for c in h.calls]))

# 5. stream/event ordering records
s = cu.cudaStreamCreate()
cu.cudaMemcpyAsync(pm, b"mana", stream=s)
cu.cudaLaunchKernel("saxpy", args=(x,y), stream=s)
recs = cu.cudaStreamSynchronize(s)
check("stream records both ops in order", [r["op"] for r in recs]==["cudaMemcpy","cudaLaunchKernel"], str(recs))
check("stream records sequenced", [r["seq"] for r in recs]==[1,2])
e1 = cu.cudaEventCreate(); cu.cudaEventRecord(e1, s)
check("event records stream position", e1.seq==2 and e1.stream==s.id)

# 6. dispatch sanity
d = cu.dispatch_unit(x)
check("dispatch_unit sane", d["of_total"]==356 and 0<=d["unit"]<356 and d["kind"] in ("field_gpu","field_core","field_aux"), str(d))
check("each malloc lands own address", len({p,pm,ph,x,y,A,B,C})==8)

# 7. persistence gate: land here, resolve unchanged in a fresh process
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'cuda-field')!r})
import cuda_field as cu
print(cu.cudaMemcpy(None, {p!r}))
print(cu.cudaMemcpy(None, {y!r}))
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same addresses unchanged",
      lines==["b'hello'", "[14.0, 28.0, 42.0]"], child.stdout.strip() or child.stderr.strip())
# note: y was saxpy'd twice (once direct, once on stream): [10,20,30]->[12,24,36]->[14,28,42]

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
