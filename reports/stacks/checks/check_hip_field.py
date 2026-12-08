"""Wave 1 runnable checks — hip-field.

Runs the FIELD package only (hip_field only; never imports or executes
the pristine HIP clone — it is C++ headers, and this build replaces its
surface). Expected values are hand-computed.
Corrections record: first run 28/28 PASS — no library or script
corrections were needed. (One hand-computation was fixed before the
first run, while writing the script: the persistence-gate expectation
for y after two saxpy launches is [14.0, 28.0, 42.0], i.e.
[10,20,30] -> [12,24,36] -> [14,28,42], not a doubling.)
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="hip-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hip-field"))
import hip_field as hip
from hip_field.field_layer import FIELD_UNITS_TOTAL
failures=[]
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. alloc / write / read round-trip via memcpy-named surface
p = hip.hipMalloc(5)
check("malloc returns 256-bit hex address", len(p)==64 and all(c in "0123456789abcdef" for c in p), p[:16]+"…")
check("memcpy HtoD returns same pointer", hip.hipMemcpy(p, b"hello", kind=hip.hipMemcpyHostToDevice)==p)
check("memcpy DtoH round-trip", hip.hipMemcpy(None, p, kind=hip.hipMemcpyDeviceToHost)==b"hello")
q = hip.hipMalloc(5)
hip.hipMemcpy(q, p, kind=hip.hipMemcpyDeviceToDevice)
check("memcpy DtoD round-trip", hip.hipMemcpy(None, q)==b"hello")
check("memcpy kind collapse: HostToHost same result", hip.hipMemcpy(None, p, kind=hip.hipMemcpyHostToHost)==b"hello")
hip.hipMemset(q, 0x41, 3)
check("memset", hip.hipMemcpy(None, q)==b"AAA")
pm = hip.hipMallocManaged(4); hip.hipMemcpy(pm, b"mana")
check("mallocManaged is same space", hip.hipMemcpy(None, pm)==b"mana")
ph = hip.hipMallocHost(3); hip.hipMemcpy(ph, b"hos")
check("mallocHost is same space", hip.hipMemcpy(None, ph)==b"hos")
check("free then resolve raises", (hip.hipFree(q), raises(lambda: hip.hipMemcpy(None, q), ValueError))[1])

# 2. device enumeration against the constitution
check("device count is constitution 356", hip.hipGetDeviceCount()==356==FIELD_UNITS_TOTAL, str(hip.hipGetDeviceCount()))
check("unit 0 is field_gpu", hip.hipGetDeviceProperties(0)["kind"]=="field_gpu")
check("unit 4 is field_core", hip.hipGetDeviceProperties(4)["kind"]=="field_core")
check("unit 99 is field_core", hip.hipGetDeviceProperties(99)["kind"]=="field_core")
check("unit 100 is field_aux", hip.hipGetDeviceProperties(100)["kind"]=="field_aux")
check("unit 355 is field_aux", hip.hipGetDeviceProperties(355)["kind"]=="field_aux")
props = hip.hipGetDeviceProperties(0)
check("properties carry 4+96+256", (props["field_gpu_units"],props["field_core_units"],props["field_aux_units"])==(4,96,256))
check("properties carry no arch name", props["gcnArchName"] is None)
check("device out of range raises", raises(lambda: hip.hipGetDeviceProperties(356), ValueError))
check("set/get device record", (hip.hipSetDevice(7), hip.hipGetDevice())[1]==7)
hip.hipSetDevice(0)

# 3. launched kernel: saxpy y = 2*x + y, hand-computed
# x=[1,2,3], y=[10,20,30] -> [12,24,36]
x = hip.hipMalloc(24, dtype="float64", count=3); hip.hipMemcpy(x, [1.0,2.0,3.0])
y = hip.hipMalloc(24, dtype="float64", count=3); hip.hipMemcpy(y, [10.0,20.0,30.0])
check("numeric memcpy round-trip", hip.hipMemcpy(None, x)==[1.0,2.0,3.0])
def saxpy(xv, yv):
    for i in range(len(yv)): yv[i] = 2.0*xv[i] + yv[i]
hip.register_kernel("saxpy", saxpy)
res = hip.hipLaunchKernel("saxpy", grid=(1,), block=(3,), args=(x,y))
check("saxpy result hand-computed", hip.hipMemcpy(None, y)==[12.0,24.0,36.0], str(hip.hipMemcpy(None, y)))
check("launch dispatch within 356", all(0 <= d["unit"] < 356 and d["of_total"]==356 for d in res["dispatch"]), str(res["dispatch"]))

# 4. stream ordering records
s = hip.hipStreamCreate()
hip.hipMemcpyAsync(q if False else pm, b"mana", stream=s)
hip.hipLaunchKernel("saxpy", args=(x,y), stream=s)
recs = hip.hipStreamSynchronize(s)
check("stream records both ops in order", [r["op"] for r in recs]==["hipMemcpy","hipLaunchKernel"], str(recs))
check("stream records sequenced", [r["seq"] for r in recs]==[1,2])
e1 = hip.hipEventCreate(); hip.hipEventRecord(e1, s)
check("event records stream position", e1.seq==2 and e1.stream==s.id)

# 5. dispatch sanity
d = hip.dispatch_unit(x)
check("dispatch_unit sane", d["of_total"]==356 and 0<=d["unit"]<356 and d["kind"] in ("field_gpu","field_core","field_aux"), str(d))
check("each malloc lands own address", len({p,pm,ph,x,y})==5)

# 6. persistence gate: land here, resolve unchanged in a fresh process
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'hip-field')!r})
import hip_field as hip
print(hip.hipMemcpy(None, {p!r}))
print(hip.hipMemcpy(None, {y!r}))
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same addresses unchanged",
      lines==["b'hello'", "[14.0, 28.0, 42.0]"], child.stdout.strip() or child.stderr.strip())
# note: y was saxpy'd twice (once direct, once on stream): [10,20,30]->[12,24,36]->[14,28,42]

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
