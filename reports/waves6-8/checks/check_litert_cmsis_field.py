"""Wave 7 runnable checks — litert-cmsis-field (LiteRT Micro + CMSIS-NN).

Runs the FIELD package only (never imports, executes or builds the
pristine tflite-micro / cmsis-nn clones; pure Python stdlib +
litert_cmsis_field only). Every expected value is hand-computed in
the comments, digit by digit for the requantization example.

Corrections record: first run passed all 22 checks reached, then
the script itself crashed in the model-address check — it fed the
sequencing token "prev" to verify_address as if it were an address.
Fixed in the CHECK script (skip the "prev" token; every real
address in the record is still verified). No expectation changed,
no field code changed. Re-run: see .output.txt.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="litert-cmsis-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "litert-cmsis-field"))

import litert_cmsis_field as f
from litert_cmsis_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, waveform_bits,
)

failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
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


sp = default_space()
M = 1610612736  # the worked example's quantized multiplier, derived below

# --- QuantizeMultiplier: the multiplier/shift decomposition -------------------
# Real multiplier 0.375 = 3/8. frexp(0.375) = (0.75, -1): the
# significand 0.75 lies in [0.5, 1) as the source requires.
# q_fixed = round(0.75 * 2^31) = round(1610612736.0) = 1610612736
# (= 3 * 2^29 = 0x60000000). shift = -1. So 0.375 is carried as
# 1610612736 * 2^(-1 - 31) = 0.75 * 2^-1 = 0.375 exactly.
check("quantize_multiplier(0.375) == (1610612736, -1)",
      f.quantize_multiplier(0.375) == (1610612736, -1))
# frexp(0.5) = (0.5, 0); 0.5 * 2^31 = 1073741824.
check("quantize_multiplier(0.5) == (1073741824, 0)",
      f.quantize_multiplier(0.5) == (1073741824, 0))
# frexp(1.5) = (0.75, +1) — the greater-than-one form keeps shift >= 0.
check("quantize_multiplier(1.5) == (1610612736, +1)",
      f.quantize_multiplier(1.5) == (1610612736, 1))
# Stock's flush: a zero real multiplier decomposes to (0, 0). That is
# a payload VALUE the source defines, not a field-layer state.
check("quantize_multiplier(0.0) == (0, 0) (stock flush, as a value)",
      f.quantize_multiplier(0.0) == (0, 0))
check("smaller-than-one-exp(0.375) left_shift == -1",
      f.quantize_multiplier_smaller_than_one_exp(0.375) == (1610612736, -1))
check("smaller-than-one-exp rejects 1.5",
      raises(lambda: f.quantize_multiplier_smaller_than_one_exp(1.5), ValueError))

# --- The doubling-high multiply, digit by digit --------------------------------
# 100 * 1610612736 = 161,061,273,600. Add the rounding offset 2^30 =
# 1,073,741,824 -> 162,135,015,424. Arithmetic shift right 31:
# 162,135,015,424 / 2^31 = 75.5 -> 75. (Sanity: 100 * 0.75 = 75.)
check("doubling_high_mul_no_sat(100, M) == 75",
      f.doubling_high_mul_no_sat(100, M) == 75)
check("doubling_high_mul(100, M) == 75 (saturating twin agrees)",
      f.doubling_high_mul(100, M) == 75)
# Negative: CMSIS no-sat adds 2^30 unconditionally:
# -161,061,273,600 + 1,073,741,824 = -159,987,531,776; >> 31 is the
# floor of -74.5 -> -75. TFLM's sign-aware nudge (1 - 2^30) with
# truncating division: (-161,061,273,600 - 1,073,741,823) / 2^31 =
# -75.4999... -> truncates to -75. Both forms land on -75.
check("doubling_high_mul(-100, M) == -75, both forms",
      f.doubling_high_mul(-100, M) == -75
      and f.doubling_high_mul_no_sat(-100, M) == -75)
# The one corner the saturating form handles and the no-sat form
# disclaims: INT32_MIN x INT32_MIN saturates to INT32_MAX.
check("doubling_high_mul(INT32_MIN, INT32_MIN) == INT32_MAX",
      f.doubling_high_mul(f.INT32_MIN, f.INT32_MIN) == f.INT32_MAX)

# --- Rounding divide by power of two --------------------------------------------
# 75 / 2: mask 1, remainder 75 & 1 = 1, result 75 >> 1 = 37,
# threshold 0, remainder 1 > 0 -> 38. (75/2 = 37.5, midpoint away
# from zero -> 38.)
check("rounding_divide_by_power_of_two(75, 1) == 38",
      f.rounding_divide_by_power_of_two(75, 1) == 38)
# -75 / 2: remainder = -75 & 1 = 1, result = -75 >> 1 = -38,
# threshold 0 + 1 (negative result) = 1, remainder 1 > 1 false -> -38.
check("rounding_divide_by_power_of_two(-75, 1) == -38",
      f.rounding_divide_by_power_of_two(-75, 1) == -38)
check("rounding_divide_by_power_of_two(x, 0) == x",
      f.rounding_divide_by_power_of_two(-7, 0) == -7)

# --- Requantize: THE worked example, digit by digit ------------------------------
# acc = 100 (an int32 accumulator value), real scale 0.375 carried
# as (M, shift -1) above. CMSIS arm_nn_requantize(100, M, -1):
# LEFT_SHIFT = 0, RIGHT_SHIFT = 1; stage 1 doubling-high = 75
# (above); stage 2 rounding-divide 75 by 2 = 38 (above).
# Real-number check: 100 * 0.375 = 37.5 -> 38. The shipped double
# rounding lands exactly on it.
check("requantize(100, M, -1) == 38", f.requantize(100, M, -1) == 38)
# -100 * 0.375 = -37.5 -> -38 (stages: -75, then -38, above).
check("requantize(-100, M, -1) == -38", f.requantize(-100, M, -1) == -38)
# The TFLite signature computes the same digits:
# MultiplyByQuantizedMultiplierSmallerThanOneExp(100, M, -1) =
# RoundingDivideByPOT(SaturatingRoundingDoublingHighMul(100, M), 1)
# = RoundingDivideByPOT(75, 1) = 38.
check("TFLM and CMSIS signatures agree on 100 and on -13",
      f.multiply_by_quantized_multiplier_smaller_than_one_exp(100, M, -1) == 38
      and f.multiply_by_quantized_multiplier_smaller_than_one_exp(-13, M, -1)
      == f.requantize(-13, M, -1) == -5)

# --- Tensors land as payloads; there is no arena ----------------------------------
inp = f.land_tensor("t:in", [10, -20, 30], [3], zero_point=-5,
                    multiplier=M, shift=-1)
ker = f.land_tensor("t:ker", [2, 1, -1, 1, 3, 2], [2, 3])
bias = f.land_bias("t:bias", [7, -3])
rt = f.resolve_tensor(inp)
check("tensor round-trips by address (values, shape, quant record)",
      rt["values"] == [10, -20, 30] and rt["shape"] == [3]
      and rt["zero_point"] == -5 and rt["multiplier"] == M
      and rt["shift"] == -1)
zero_t = f.land_tensor("t:zeros-as-data", [0, -1, 1], [3])
check("0 inside a tensor is data and round-trips",
      f.resolve_tensor(zero_t)["values"] == [0, -1, 1])
check("tensor header carries no arena offset",
      "offset" not in rt and "arena" not in json.dumps(rt).lower())

# --- The ported kernel: fully-connected, hand-computed ----------------------------
# Effective inputs: [10+5, -20+5, 30+5] = [15, -15, 35].
# Row 0: acc = 7 + 15*2 + (-15)*1 + 35*(-1) = 7 + 30 - 15 - 35 = -13.
#   requantize(-13, M, -1): stage 1: -13*M = -20,937,965,568;
#   + 2^30 -> -19,864,223,744; >> 31 = floor(-9.25) = -10.
#   stage 2: -10 & 1 = 0; -10 >> 1 = -5; threshold 1; 0 > 1 false
#   -> -5. (Real: -13 * 0.375 = -4.875 -> -5.) + output_offset 10 = 5.
# Row 1: acc = -3 + 15*1 + (-15)*3 + 35*2 = -3 + 15 - 45 + 70 = 37.
#   requantize(37, M, -1): stage 1: 37*M = 59,592,671,232; + 2^30
#   -> 60,666,413,056; >> 31 = 28 (28.25 floored). stage 2: 28 >> 1
#   = 14, remainder 0 -> 14. (Real: 37 * 0.375 = 13.875 -> 14.)
#   + 10 = 24.
fc_out = f.fully_connected(inp, ker, bias, input_offset=5,
                           output_offset=10, multiplier=M, shift=-1)
check("fully_connected_s8 outputs == [5, 24]",
      f.resolve_tensor(fc_out)["values"] == [5, 24])
# Clamp: acc = 100 * 100 = 10000; requantize: stage 1: 10000*M =
# 16,106,127,360,000; + 2^30 -> >> 31 = 7500 (7500.5 floored);
# stage 2: 7500 >> 1 = 3750; + 0 -> clamp to int8 max 127.
big_in = f.land_tensor("t:big-in", [100], [1])
big_ker = f.land_tensor("t:big-ker", [100], [1, 1])
big_bias = f.land_bias("t:big-bias", [0])
big_out = f.fully_connected(big_in, big_ker, big_bias, multiplier=M, shift=-1)
check("fully_connected clamps to activation max 127",
      f.resolve_tensor(big_out)["values"] == [127])

# --- A model record: ops over addresses, no AllocateTensors -----------------------
model = f.land_model("t:model", [
    {"op": "fully_connected", "input": inp, "kernel": ker, "bias": bias,
     "input_offset": 5, "output_offset": 10, "multiplier": M, "shift": -1},
    {"op": "requantize", "input": "prev",
     "multiplier": 1073741824, "shift": 0, "output_offset": 0},
])
# Op 2 requantizes [5, 24] by (2^30, 0), i.e. real scale 0.5:
# 5: stage 1: 5 * 2^30 = 5,368,709,120; + 2^30 = 6,442,450,944;
# >> 31 = 3 exactly. Stage 2 shift 0 passes 3 through. (Real 2.5:
# the shipped double rounding rounds the half up at stage 1 — the
# ported math as it ships, digit for digit, not the real-number
# ideal.) 24: stage 1: 24 * 2^30 + 2^30 = 26,843,545,600; >> 31 =
# 12 (12.5 floored); stage 2 -> 12. (Real: 12 exactly.)
final = f.run_model(model)
check("model record runs over addresses to [3, 12]",
      f.resolve_tensor(final)["values"] == [3, 12])
hdr = json.loads(sp.resolve(model).split(b"\n", 1)[0].decode())
check("model ops name addresses, and every one verifies live",
      all(sp.verify_address(op[k]) for op in hdr["ops"]
          for k in ("input", "kernel", "bias")
          if k in op and op[k] != "prev"))

# --- Field layer gates --------------------------------------------------------------
check("address is 256-bit hex", len(inp) == 64
      and all(c in "0123456789abcdef" for c in inp))
check("dynamic addressing: verify_address recomputes live",
      sp.verify_address(inp))
check("dispatch inside the 356", 0 <= sp.dispatch_unit(inp)["unit"]
      < FIELD_UNITS_TOTAL == 356)
w = sp.land_waveform("t:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(w).decode())
check("waveform round-trip", waveform_bits(phases) == [1, 0, 1, 1, 0])
check("waveform never rests at zero phase",
      all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(inp) == 1.0 and sp.is_coherent(inp)
      and COHERENCE_THRESHOLD == 0.5618)

# Cross-process persistence gate: tensors landed here resolve, and
# the ported arithmetic recomputes, in a fresh process.
child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import litert_cmsis_field as f;"
     "print(f.resolve_tensor(%r)['values']);"
     "print(f.requantize(100, 1610612736, -1))" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "litert-cmsis-field"),
         fc_out)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0 and child.stdout.splitlines() == ["[5, 24]", "38"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
