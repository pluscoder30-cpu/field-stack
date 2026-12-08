"""Batch-2 runnable checks — opencv-field.

Runs the FIELD package only (never imports the pristine clones).
Expected values are hand-computed from the stock cv2 formulas stated
in opencv_field/image_ops.py, independently of the ported code.
numpy is the named arithmetic stand-in (batch-1 precedent).

Corrections on the record: none — see the output file header.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "opencv-field"))

import numpy as np

import opencv_field as cvf
from opencv_field import FieldImage
from opencv_field.field_layer import FieldAddressSpace

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def arr(x):
    return np.asarray(x)


# --- cvtColor: BGR -> grayscale -------------------------------------------------
# Formula (stock fixed-point): Y = (4899*R + 9617*G + 1868*B + 8192) >> 14.
# Pure blue  (BGR 255,0,0): (1868*255 + 8192) >> 14 = 484532 >> 14 = 29
# Pure green (BGR 0,255,0): (9617*255 + 8192) >> 14 = 2460527 >> 14 = 150
# Pure red   (BGR 0,0,255): (4899*255 + 8192) >> 14 = 1257437 >> 14 = 76
bgr = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255], [0, 0, 0]]], dtype=np.uint8)
gray = cvf.cvtColor(bgr, cvf.COLOR_BGR2GRAY)
check("cvtColor shape/dtype", gray.shape == (1, 5) and gray.dtype == np.uint8, str(gray.shape))
check("grayscale blue/green/red = 29/150/76", list(arr(gray)[0, :3]) == [29, 150, 76], str(arr(gray)[0]))
check("grayscale white/black = 255/0", list(arr(gray)[0, 3:]) == [255, 0], str(arr(gray)[0]))

# --- resize ---------------------------------------------------------------------
img22 = np.array([[1, 2], [3, 4]], dtype=np.uint8)
up = cvf.resize(img22, (4, 4), interpolation=cvf.INTER_NEAREST)
check("resize nearest 2x blocks",
      np.array_equal(arr(up), [[1, 1, 2, 2], [1, 1, 2, 2], [3, 3, 4, 4], [3, 3, 4, 4]]), str(arr(up).tolist()))
# Bilinear: [[0,100],[200,255]] -> 3x3; centre maps to src (0.5, 0.5),
# the mean of the four corners: (0+100+200+255)/4 = 138.75 -> rounds to 139.
mid = cvf.resize(np.array([[0, 100], [200, 255]], dtype=np.uint8), (3, 3), interpolation=cvf.INTER_LINEAR)
check("resize bilinear midpoint = 139", int(arr(mid)[1, 1]) == 139, str(arr(mid).tolist()))
check("resize bilinear corner = 0", int(arr(mid)[0, 0]) == 0, str(arr(mid).tolist()))

# --- threshold: THRESH_BINARY is strictly greater --------------------------------
_, thr = cvf.threshold(np.array([[99, 100, 101]], dtype=np.uint8), 100, 255, cvf.THRESH_BINARY)
check("threshold boundary: ==thresh -> 0, thresh+1 -> maxval",
      list(arr(thr)[0]) == [0, 0, 255], str(arr(thr)[0]))

# --- Sobel on a step edge ----------------------------------------------------------
step = np.zeros((4, 4), dtype=np.uint8)
step[:, 2:] = 255
gx = cvf.Sobel(step, 1, 0)
check("sobel dtype int16 for uint8 input", gx.dtype == np.int16, str(gx.dtype))
check("sobel Gx step edge = [0, 1020, 1020, 0] per row",
      np.array_equal(arr(gx), np.tile([0, 1020, 1020, 0], (4, 1))), str(arr(gx).tolist()))
gy = cvf.Sobel(step, 0, 1)
check("sobel Gy on vertical step = 0", np.array_equal(arr(gy), np.zeros((4, 4), dtype=np.int16)))

# --- arithmetic with saturation ------------------------------------------------------
a = np.array([[200, 10, 60]], dtype=np.uint8)
b = np.array([[100, 50, 60]], dtype=np.uint8)
check("add saturates at 255", list(arr(cvf.add(a, b))[0]) == [255, 60, 120], str(arr(cvf.add(a, b))[0]))
check("subtract saturates at 0", list(arr(cvf.subtract(a, b))[0]) == [100, 0, 0], str(arr(cvf.subtract(a, b))[0]))
check("absdiff", list(arr(cvf.absdiff(a, b))[0]) == [100, 40, 0], str(arr(cvf.absdiff(a, b))[0]))

# --- GaussianBlur ----------------------------------------------------------------------
const = np.full((5, 5), 77, dtype=np.uint8)
check("blur of constant image (3x3) returns the constant",
      np.array_equal(arr(cvf.GaussianBlur(const, (3, 3))), const))
check("blur of constant image (5x5) returns the constant",
      np.array_equal(arr(cvf.GaussianBlur(const, (5, 5))), const))
imp = np.zeros((5, 5), dtype=np.uint8)
imp[2, 2] = 16
blurred = arr(cvf.GaussianBlur(imp, (3, 3)))
check("blur impulse centre block = [[1,2,1],[2,4,2],[1,2,1]]",
      np.array_equal(blurred[1:4, 1:4], [[1, 2, 1], [2, 4, 2], [1, 2, 1]]), str(blurred.tolist()))

# --- field identity: payload round-trip by address --------------------------------------
src = np.arange(12, dtype=np.uint8).reshape(2, 2, 3)
fi = FieldImage.from_array(src, name="roundtrip")
check("image payload round-trip by address", np.array_equal(fi.numpy(), src))
raw = fi._space.resolve(fi.address)
check("resolve(address) returns the exact payload bytes", raw == src.tobytes())
check("address is 64-hex (256-bit)", len(fi.address) == 64 and all(c in "0123456789abcdef" for c in fi.address), fi.address[:16] + "…")
d = fi.dispatch()
check("dispatch within 356 field units", d["of_total"] == 356 and 0 <= d["unit"] < 356, str(d))
check("op results are FieldImages with addresses",
      isinstance(gray, FieldImage) and len(gray.address) == 64)

# --- persistence gate: land here, resolve in a fresh process ------------------------------
with tempfile.TemporaryDirectory() as td:
    space = FieldAddressSpace(td)
    addr = space.land("img-payload", b"field-persistence-check")
    child_code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from opencv_field.field_layer import FieldAddressSpace;"
        "s = FieldAddressSpace(sys.argv[2]);"
        "print(s.resolve(sys.argv[3]).decode());"
        "print(s.entry(sys.argv[3])['name'])"
    )
    pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "opencv-field")
    child = subprocess.run([sys.executable, "-c", child_code, pkg_dir, td, addr],
                           capture_output=True, text=True)
    lines = child.stdout.strip().splitlines()
    check("persistence gate: second process resolves same address",
          lines == ["field-persistence-check", "img-payload"], child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
