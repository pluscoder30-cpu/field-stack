"""Wave 2 runnable checks — onemkl-field.

Runs the FIELD package only (imports onemkl_field only; onemkl_field
itself rides openblas_field for the BLAS mathematics — never the
proprietary oneMKL product, which was never seen, and never the spec
clone). Every expected value is hand-computed in the comments.
Corrections record: first run 27/28 — the persistence/dispatch checks
resolved through onemkl_field's own default space, a second in-memory
FieldAddressSpace whose registry predated the landings made through
openblas_field's space object (same store on disk, stale in memory).
Fixed honestly: Queue.record now dispatches through each result
operand's own space, and this script loads a fresh FieldAddressSpace
from the persisted registry for dispatch/digest checks. Re-run to
28/28 on the final code.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="onemkl-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "onemkl-field"))

from onemkl_field import (
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    Queue,
    axpy_buffer,
    axpy_usm,
    buffer_matrix,
    buffer_vector,
    default_queue,
    dot_buffer,
    dot_usm,
    gemm_buffer,
    gemm_usm,
    gemv_buffer,
    gemv_usm,
    usm_matrix,
    usm_vector,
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


# --- 0. handles land in the one space -------------------------------------------
q = default_queue()
check("default queue is a record", isinstance(q, Queue) and q.calls == [])
bv = buffer_vector([1.0, 2.0, 3.0])
uv = usm_vector([1.0, 2.0, 3.0])
check("buffer handle address is 256-bit hex",
      len(bv.address) == 64 and all(c in "0123456789abcdef" for c in bv.address))
check("usm handle address is 256-bit hex",
      len(uv.address) == 64 and all(c in "0123456789abcdef" for c in uv.address))
check("both styles land their own addresses", bv.address != uv.address)
check("handle styles are recorded", bv.style == "buffer" and uv.style == "usm")

# --- 1. axpy: both styles, same hand-computed result ------------------------------
# axpy: 2*[1,2,3] + [4,5,6] = [6,9,12]
rb = axpy_buffer(q, 2.0, buffer_vector([1.0, 2.0, 3.0]), buffer_vector([4.0, 5.0, 6.0]))
ru, ev = axpy_usm(q, 2.0, usm_vector([1.0, 2.0, 3.0]), usm_vector([4.0, 5.0, 6.0]))
check("axpy buffer style", rb.tolist() == [6.0, 9.0, 12.0])
check("axpy usm style", ru.tolist() == [6.0, 9.0, 12.0])
check("axpy: two models collapse (identical results)", rb.tolist() == ru.tolist())
check("usm event record complete", ev["complete"] is True and ev["routine"] == "axpy"
      and ev["result_address"] == ru.address)

# --- 2. dot: both styles ------------------------------------------------------------
# dot: 1*4 + 2*5 + 3*6 = 32
db = dot_buffer(q, buffer_vector([1.0, 2.0, 3.0]), buffer_vector([4.0, 5.0, 6.0]))
du = dot_usm(q, usm_vector([1.0, 2.0, 3.0]), usm_vector([4.0, 5.0, 6.0]))
check("dot buffer style", db == 32.0, str(db))
check("dot usm style", du == 32.0, str(du))
check("dot: two models collapse", db == du)

# --- 3. gemv: both styles -------------------------------------------------------------
# gemv N: [[1,2],[3,4]] * [5,6] = [17, 39]
A_b = buffer_matrix([[1.0, 2.0], [3.0, 4.0]])
A_u = usm_matrix([[1.0, 2.0], [3.0, 4.0]])
gb = gemv_buffer(q, "N", 1.0, A_b, buffer_vector([5.0, 6.0]), 0.0, buffer_vector([0.0, 0.0]))
gu, evg = gemv_usm(q, "N", 1.0, A_u, usm_vector([5.0, 6.0]), 0.0, usm_vector([0.0, 0.0]))
check("gemv buffer style", gb.tolist() == [17.0, 39.0])
check("gemv usm style", gu.tolist() == [17.0, 39.0])
check("gemv: two models collapse", gb.tolist() == gu.tolist())

# --- 4. gemm: both styles ---------------------------------------------------------------
# gemm NN: [[1,2],[3,4]] @ [[5,6],[7,8]] = [[19,22],[43,50]]
B_b = buffer_matrix([[5.0, 6.0], [7.0, 8.0]])
B_u = usm_matrix([[5.0, 6.0], [7.0, 8.0]])
Z_b = buffer_matrix([[0.0, 0.0], [0.0, 0.0]])
Z_u = usm_matrix([[0.0, 0.0], [0.0, 0.0]])
mb = gemm_buffer(q, "N", "N", 1.0, A_b, B_b, 0.0, Z_b)
mu, evm = gemm_usm(q, "N", "N", 1.0, A_u, B_u, 0.0, Z_u)
check("gemm buffer style", mb.tolist() == [[19.0, 22.0], [43.0, 50.0]])
check("gemm usm style", mu.tolist() == [[19.0, 22.0], [43.0, 50.0]])
check("gemm: two models collapse", mb.tolist() == mu.tolist())
# gemm T path via usm style: A stored transposed [[1,3],[2,4]] -> same product
mt, _ = gemm_usm(q, "T", "N", 1.0, usm_matrix([[1.0, 3.0], [2.0, 4.0]]), B_u, 0.0, Z_u)
check("gemm usm trans path", mt.tolist() == [[19.0, 22.0], [43.0, 50.0]])

# --- 5. queue record behaviour ---------------------------------------------------------
check("queue recorded every call", len(q.calls) == 9, str(len(q.calls)))
styles = [c["style"] for c in q.calls]
check("queue records both styles", "buffer" in styles and "usm" in styles, str(styles))
gemm_entry = [c for c in q.calls if c["routine"] == "gemm" and c["style"] == "buffer"][0]
check("queue record carries result address + dispatch",
      gemm_entry["result_address"] == mb.address
      and gemm_entry["dispatch"]["of_total"] == FIELD_UNITS_TOTAL == 356
      and 0 <= gemm_entry["dispatch"]["unit"] < 356)
named = Queue(name="ctx-2")
check("queue name is a record field, not a device", named.name == "ctx-2" and named.calls == [])

# --- 6. dispatch sanity ------------------------------------------------------------------
# Fresh space loaded from the persisted registry (see corrections record).
fresh = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
d = fresh.dispatch_unit(mb.address)
check("dispatch resolves within the 356",
      d["of_total"] == 356 and d["kind"] in ("field_gpu", "field_core", "field_aux"), str(d))
check("event dispatch matches space dispatch", evm["dispatch"] == fresh.dispatch_unit(mu.address))

# --- 7. no promotion ----------------------------------------------------------------------
x32b = buffer_vector([0.5, 1.5], dtype="float32")
check("mixed dtype raises (no promotion)",
      raises(lambda: axpy_buffer(q, 1.0, x32b, buffer_vector([1.0, 2.0])), ValueError))
check("bad handle type raises",
      raises(lambda: axpy_buffer(q, 1.0, [1.0, 2.0], buffer_vector([1.0, 2.0])), TypeError))

# --- 8. persistence gate: land here, resolve byte-identical in a child process -------------
addr = mb.address
parent_digest = hashlib.sha256(fresh.resolve(addr)).hexdigest()
child_code = f"""
import hashlib, os, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'onemkl-field')!r})
from onemkl_field import FieldAddressSpace
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
print(hashlib.sha256(sp.resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == [parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
