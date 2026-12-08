"""Wave 8 runnable checks — scipy-field.

Runs the FIELD package only (never imports, executes or builds the
pristine SciPy clone; pure Python stdlib + scipy_field only).
Every expected value is hand-computed in the comments, or is a
published/documented check value cited where used.

Corrections record: none yet — see summary-scipy.md for the run record.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="scipy-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scipy-field"))

import scipy_field as s
from scipy_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, waveform_bits,
)

failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


sp = default_space()

# --- optimize: golden-section minimization, hand-checkable -------------------
# f(x) = (x-2)^2 + 1 has its minimum at x=2, f=1 exactly (vertex form).
x, fx = s.minimize_scalar_golden(lambda t: (t - 2.0) ** 2 + 1.0, (0.0, 4.0), tol=1e-10)
check("golden: min of (x-2)^2+1 at x=2", close(x, 2.0, 1e-6), f"x={x}")
check("golden: f(min) == 1", close(fx, 1.0, 1e-9), f"fx={fx}")
res_addr = s.minimize_scalar_golden.last_result_address
check("golden: result payload resolves to [x, fx]",
      close(s.fetch(res_addr)[0], x) and close(s.fetch(res_addr)[1], fx))
# f(x) = x^2 on [-1, 2]: minimum at 0, value 0.
x2, fx2 = s.minimize_scalar_golden(lambda t: t * t, (-1.0, 2.0), tol=1e-10)
check("golden: min of x^2 at 0", close(x2, 0.0, 1e-6) and close(fx2, 0.0, 1e-9))
# f(x) = cos(x) on [0, 6]: minimum at pi, value -1.
x3, fx3 = s.minimize_scalar_golden(math.cos, (0.0, 6.0), tol=1e-10)
check("golden: min of cos at pi, -1", close(x3, math.pi, 1e-6) and close(fx3, -1.0, 1e-9))
check("golden: reversed bracket refused",
      raises(lambda: s.minimize_scalar_golden(lambda t: t, (4.0, 0.0)), ValueError))
# The section ratio is phi's conjugate: 1/PHI == PHI - 1.
check("golden ratio re-export is phi", close(s.GOLDEN_RATIO, (1 + math.sqrt(5)) / 2))

# --- signal: convolution + FIR, hand-worked -----------------------------------
# scipy.signal.convolve([1,2,3],[0,1,0.5]) — the documented example:
# out0=0; out1=1; out2=0.5+2=2.5; out3=1+3=4 (2*0.5+3*1); out4=1.5.
conv = s.convolve([1, 2, 3], [0, 1, 0.5])
check("convolve doc example == [0,1,2.5,4,1.5]", conv == [0.0, 1.0, 2.5, 4.0, 1.5],
      f"{conv}")
# Delta identity: convolve([5,-2],[1,0,0]) == [5,-2,0,0].
check("convolve with delta", s.convolve([5, -2], [1, 0, 0]) == [5.0, -2.0, 0.0, 0.0])
caddr = s.convolve_address([1, 1], [1, 1])
check("convolve_address payload resolves", s.fetch(caddr) == [1.0, 2.0, 1.0])
# FIR moving average: b=[0.5,0.5] over [1,2,3,4]:
# y0=0.5; y1=0.5+1=1.5; y2=1+1.5=2.5; y3=1.5+2=3.5.
check("lfilter_fir moving average", s.lfilter_fir([0.5, 0.5], [1, 2, 3, 4])
      == [0.5, 1.5, 2.5, 3.5])
check("convolve empty refused", raises(lambda: s.convolve([], [1]), ValueError))

# --- stats: normal CDF/PDF published values + descriptive ----------------------
# Standard normal table values: Phi(0)=0.5; Phi(1)=0.8413447460685429;
# Phi(-1.96)=0.024997895148220428 (the two-sided 5% point).
check("norm_cdf(0) == 0.5", s.norm_cdf(0.0) == 0.5)
check("norm_cdf(1) table value", close(s.norm_cdf(1.0), 0.8413447460685429, 1e-15))
check("norm_cdf(-1.96) table value", close(s.norm_cdf(-1.96), 0.024997895148220428, 1e-15))
# phi(0) = 1/sqrt(2*pi) = 0.3989422804014327; phi(1) = 0.24197072451914337.
check("norm_pdf(0) == 1/sqrt(2pi)", close(s.norm_pdf(0.0), 0.3989422804014327, 1e-15))
check("norm_pdf(1) table value", close(s.norm_pdf(1.0), 0.24197072451914337, 1e-15))
cdf_addr = s.norm_cdf_address([0.0, 1.0])
check("norm_cdf payload resolves",
      s.fetch(cdf_addr)[0] == 0.5 and close(s.fetch(cdf_addr)[1], 0.8413447460685429, 1e-15))
# Classic textbook dataset [2,4,4,4,5,5,7,9]: mean 5, sum of squared
# deviations 9+1+1+1+0+0+4+16=32 -> var_pop 32/8=4, std_pop 2, var_sample 32/7.
d = s.describe([2, 4, 4, 4, 5, 5, 7, 9])
check("describe textbook dataset",
      d["n"] == 8 and d["mean"] == 5.0 and d["var_population_ddof0"] == 4.0
      and d["std_population_ddof0"] == 2.0
      and close(d["var_sample_ddof1"], 32.0 / 7.0, 1e-15), f"{d}")

# --- sparse: CSR in the SuiteSparse shape --------------------------------------
# A = [[1,0,2],[0,3,0],[4,0,5]] -> data [1,2,3,4,5], indices [0,2,1,0,2],
# indptr [0,2,3,5], nnz 5 (hand-read off the dense form).
A = s.CSRMatrix.from_dense([[1, 0, 2], [0, 3, 0], [4, 0, 5]])
data, indices, indptr = A.arrays()
check("csr arrays hand-read", data == [1.0, 2.0, 3.0, 4.0, 5.0]
      and indices == [0, 2, 1, 0, 2] and indptr == [0, 2, 3, 5] and A.nnz == 5,
      f"{data} {indices} {indptr}")
check("csr todense round-trip", A.todense() == [[1.0, 0.0, 2.0], [0.0, 3.0, 0.0], [4.0, 0.0, 5.0]])
# A @ [1,1,1] = row sums [3,3,9]; A @ [1,2,3] = [1+6, 6, 4+15] = [7,6,19].
check("csr matvec ones", A.matvec([1, 1, 1]) == [3.0, 3.0, 9.0])
check("csr matvec [1,2,3]", A.matvec([1, 2, 3]) == [7.0, 6.0, 19.0])
check("csr matvec wrong length refused",
      raises(lambda: A.matvec([1, 2]), ValueError))
check("csr ragged dense refused",
      raises(lambda: s.CSRMatrix.from_dense([[1, 2], [3]]), ValueError))

# --- field layer gates ------------------------------------------------------------
check("address is 256-bit hex", len(A.address) == 64
      and all(c in "0123456789abcdef" for c in A.address))
check("dynamic addressing: verify_address recomputes live", sp.verify_address(A.address))
check("dispatch inside the 356", 0 <= A.dispatch_unit()["unit"] < FIELD_UNITS_TOTAL == 356)
w = sp.land_waveform("scipy:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(w).decode())
check("waveform round-trip", waveform_bits(phases) == [1, 0, 1, 1, 0])
check("waveform never rests at zero phase", all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(A.address) == 1.0 and sp.is_coherent(A.address)
      and COHERENCE_THRESHOLD == 0.5618)

# Cross-process persistence gate: the CSR matrix landed here resolves in a
# fresh process, and its matvec there gives the hand value [3,3,9].
child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import scipy_field as s;"
     "A = s.CSRMatrix(%r); print(A.arrays()); print(A.matvec([1,1,1]))" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scipy-field"),
         A.address)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0
      and child.stdout.splitlines() == ["([1.0, 2.0, 3.0, 4.0, 5.0], [0, 2, 1, 0, 2], [0, 2, 3, 5])",
                                        "[3.0, 3.0, 9.0]"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
