"""Wave-2 runnable checks — fftw-field.

Runs the FIELD package only (never imports the pristine clone or
stock FFTW). Expected values are hand-computed from the DFT
definition X_k = sum_j x_j * exp(sign * 2*pi*i*j*k/n), with FFTW's
conventions: FFTW_FORWARD=-1, FFTW_BACKWARD=+1, unnormalized in both
directions (backward(forward(x)) = n*x). Float comparisons use
tolerance 1e-9, stated here; the hand-computed values themselves are
exact small integers / simple complex numbers.

Corrections record: the first run failed 1 of 25 — the persistence
gate's expected string in THIS check script wrote (-2.0, 0.0) where
the (correct) resolved value rounds to -0.0 in its imaginary part.
The library was right and unchanged; the expectation was fixed and
re-run — 25/25 PASS on the corrected run.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="fftw-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "fftw-field"))

from fftw_field import (
    FFTW_BACKWARD,
    FFTW_FORWARD,
    Plan,
    execute,
    execute_address,
    fetch,
    land_input,
    plan_dft_1d,
    plan_dft_2d,
    plan_dft_r2c_1d,
)
from fftw_field.field_layer import FIELD_UNITS_TOTAL

TOL = 1e-9
failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b):
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(
            close(x, y) for x, y in zip(a, b))
    return abs(complex(a) - complex(b)) <= TOL


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# --- 1. plan is a landed record -------------------------------------------------
p4f = plan_dft_1d(4, FFTW_FORWARD)
check("plan address is 256-bit hex",
      len(p4f.address) == 64 and all(c in "0123456789abcdef" for c in p4f.address),
      p4f.address[:16] + "…")
check("plan record names kind/shape/direction/normalization",
      p4f.kind == "dft_1d" and p4f.shape == (4,) and p4f.direction == -1
      and p4f.normalization.startswith("none"), p4f.normalization)
check("plan re-resolves from its address",
      Plan.from_address(p4f.address).shape == (4,))
check("direction constants match FFTW", FFTW_FORWARD == -1 and FFTW_BACKWARD == 1)
check("bad direction raises", raises(lambda: plan_dft_1d(4, 0), ValueError))
check("bad size raises", raises(lambda: plan_dft_1d(0), ValueError))

# --- 2. hand-computed 1-D DFTs -----------------------------------------------------
# delta [1,0,0,0] -> all ones (every X_k = 1 * exp(0) = 1)
check("delta -> all-ones", close(execute(p4f, [1, 0, 0, 0]), [1, 1, 1, 1]),
      str(execute(p4f, [1, 0, 0, 0])))
# constant [1,1,1,1] -> delta at DC: X_0 = 4, others sum of roots of unity = 0
check("constant -> DC delta", close(execute(p4f, [1, 1, 1, 1]), [4, 0, 0, 0]))
# [1,2,3,4] forward, by hand:
# X0 = 10
# X1 = 1 + 2e^{-i pi/2} + 3e^{-i pi} + 4e^{-3i pi/2} = 1 -2i -3 +4i = -2+2i
# X2 = 1 - 2 + 3 - 4 = -2
# X3 = conj(X1) = -2-2i
check("known 4-point DFT", close(execute(p4f, [1, 2, 3, 4]),
                                 [10, -2 + 2j, -2, -2 - 2j]),
      str(execute(p4f, [1, 2, 3, 4])))

# --- 3. round trip: FFTW unnormalized, backward(forward(x)) = n*x ------------------
p4b = plan_dft_1d(4, FFTW_BACKWARD)
fwd = execute(p4f, [1, 2, 3, 4])
check("round trip = n*x", close(execute(p4b, fwd), [4, 8, 12, 16]),
      str(execute(p4b, fwd)))
# backward of delta is also all-ones (sign only matters off-delta)
check("backward delta -> all-ones", close(execute(p4b, [1, 0, 0, 0]), [1, 1, 1, 1]))

# --- 4. 2-D case, hand-computed -------------------------------------------------------
# [[1,2],[3,4]]: row DFTs [3,-1] and [7,-1]; column DFTs of [3,7] = [10,-4],
# of [-1,-1] = [-2,0]  ->  [[10,-2],[-4,0]]
p22 = plan_dft_2d(2, 2, FFTW_FORWARD)
check("2-D DFT hand-computed", close(execute(p22, [[1, 2], [3, 4]]),
                                     [[10, -2], [-4, 0]]),
      str(execute(p22, [[1, 2], [3, 4]])))
p22b = plan_dft_2d(2, 2, FFTW_BACKWARD)
check("2-D round trip = (n0*n1)*x",
      close(execute(p22b, execute(p22, [[1, 2], [3, 4]])), [[4, 8], [12, 16]]))
check("2-D delta -> all-ones",
      close(execute(p22, [[1, 0], [0, 0]]), [[1, 1], [1, 1]]))

# --- 5. r2c ----------------------------------------------------------------------------
pr = plan_dft_r2c_1d(4)
out_r = execute(pr, [1.0, 2.0, 3.0, 4.0])
check("r2c output length n//2+1", len(out_r) == 3, str(len(out_r)))
check("r2c values = first half of DFT", close(out_r, [10, -2 + 2j, -2]),
      str(out_r))
check("r2c plan encoding is float64 in / complex128 out",
      pr.encoding_in == "float64" and pr.encoding_out == "complex128")
check("r2c refuses complex input",
      raises(lambda: execute(pr, [1 + 1j, 2, 3, 4]), ValueError))

# --- 6. addresses, encodings, dispatch ---------------------------------------------------
in_addr = land_input(p4f, [1, 2, 3, 4])
out_addr = execute_address(p4f, in_addr)
check("execute by address matches execute by values",
      close(fetch(out_addr), [10, -2 + 2j, -2, -2 - 2j]))
real_addr = land_input(pr, [1.0, 2.0, 3.0, 4.0])
check("encoding gate: DFT plan refuses float64 payload (no promotion)",
      raises(lambda: execute_address(p4f, real_addr), ValueError))
check("shape gate: wrong-size payload refused",
      raises(lambda: execute_address(plan_dft_1d(3), in_addr), ValueError))
check("size gate: wrong number of values refused",
      raises(lambda: execute(p4f, [1, 2, 3]), ValueError))
unit = p4f.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("each plan/input/output lands its own address",
      len({p4f.address, in_addr, out_addr}) == 3)

# --- 7. persistence gate: land here, resolve unchanged in a fresh process ------------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fftw-field')!r})
from fftw_field import Plan, fetch
plan = Plan.from_address({p4f.address!r})
print(plan.kind, plan.shape, plan.direction)
vals = fetch({out_addr!r})
print([(round(z.real, 9), round(z.imag, 9)) for z in vals])
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves plan + output unchanged",
      lines == ["dft_1d (4,) -1",
                "[(10.0, 0.0), (-2.0, 2.0), (-2.0, -0.0), (-2.0, -2.0)]"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
