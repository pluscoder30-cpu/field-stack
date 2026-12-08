"""Batch-2 runnable checks — accelerate-field.

Runs the FIELD package only (never imports the pristine clone, never
imports torch). Expected values are hand-computed independently of the
ported code: byte sizes from dtype x shape arithmetic, dispatch units
recomputed from the documented rule (int(address[:8], 16) % 356, with
0-3 field_gpu, 4-99 field_core, 100-355 field_aux), tied groups from
arrays constructed to be identical or distinct by hand.
"""
import inspect
import os
import subprocess
import sys
import tempfile

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "accelerate-field"
    ),
)

import numpy as np

from accelerate_field import (
    FieldAccelerator,
    FieldPlacement,
    compute_payload_sizes,
    find_tied_payloads,
    infer_field_placement,
)
from accelerate_field.field_layer import FieldAddressSpace

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def expected_unit(address):
    """Hand recomputation from the documented dispatch rule."""
    unit = int(address[:8], 16) % 356
    kind = "field_gpu" if unit < 4 else "field_core" if unit < 100 else "field_aux"
    return unit, kind


# --- fixtures: hand-built state dict -----------------------------------------
weights = {
    "embedding": np.arange(32, dtype=np.float32).reshape(4, 8) * 0.5,
    "ids": np.arange(12, dtype=np.int64).reshape(3, 4),
    "scale": np.array([1.5, -2.25, 3.0], dtype=np.float64),
}

# --- 1. hand-computed payload sizes -------------------------------------------
# float32: 4*8 elements * 4 B = 128; int64: 3*4 * 8 B = 96; float64: 3 * 8 B = 24
sizes = compute_payload_sizes(weights)
check(
    "compute_payload_sizes hand-computed",
    sizes == {"embedding": 128, "ids": 96, "scale": 24},
    str(sizes),
)

# --- 2. landing / resolution round-trip of named payloads ----------------------
with tempfile.TemporaryDirectory() as td:
    space = FieldAddressSpace(os.path.join(td, "store"))
    placement = FieldPlacement(space)
    placement.place_state_dict(weights)
    check("placement holds every payload", placement.names() == list(weights))
    for name, arr in weights.items():
        back = placement.resolve(name)
        check(f"round-trip {name}", np.array_equal(back, arr) and back.dtype == arr.dtype)

    # --- 3. address format + placement map dispatch ----------------------------
    pmap = placement.placement_map()
    check("placement map covers every payload", set(pmap) == set(weights))
    for name, rec in pmap.items():
        addr = rec["address"]
        check(
            f"address format {name}",
            len(addr) == 64 and all(c in "0123456789abcdef" for c in addr),
            addr[:16] + "…",
        )
        unit, kind = expected_unit(addr)
        check(
            f"dispatch {name} within 356 with correct class",
            rec["unit"] == unit and rec["kind"] == kind and 0 <= unit <= 355,
            f"unit={unit} kind={kind}",
        )
    groups = placement.group_by_unit()
    check(
        "group_by_unit partitions all names",
        sorted(n for names in groups.values() for n in names) == sorted(weights),
    )

# --- 4. infer_field_placement (device-map counterpart) --------------------------
with tempfile.TemporaryDirectory() as td:
    space = FieldAddressSpace(os.path.join(td, "store"))
    placement = infer_field_placement(weights, space=space)
    pmap = placement.placement_map()
    ok = all(
        pmap[name]["unit"] == expected_unit(pmap[name]["address"])[0] for name in weights
    )
    check("infer_field_placement map resolves every payload to its unit", ok)
    check(
        "infer_field_placement round-trip",
        all(np.array_equal(placement.resolve(n), a) for n, a in weights.items()),
    )

# --- 5. tied payloads ------------------------------------------------------------
tied = {
    "layer.weight": np.ones((2, 2), dtype=np.float32),
    "layer.weight_tied": np.ones((2, 2), dtype=np.float32),
    "other": np.zeros((2, 2), dtype=np.float32),
}
groups = find_tied_payloads(tied)
check(
    "find_tied_payloads groups identical payloads only",
    groups == [["layer.weight", "layer.weight_tied"]],
    str(groups),
)

# --- 6. no device argument anywhere ----------------------------------------------
sigs = {
    "FieldPlacement.place": inspect.signature(FieldPlacement.place),
    "FieldPlacement.place_state_dict": inspect.signature(FieldPlacement.place_state_dict),
    "FieldAccelerator.prepare": inspect.signature(FieldAccelerator.prepare),
    "infer_field_placement": inspect.signature(infer_field_placement),
}
check(
    "no 'device' parameter in any placement API",
    all("device" not in sig.parameters for sig in sigs.values()),
    ", ".join(sigs),
)

# --- 7. persistence gate: land in one process, resolve in a fresh one -------------
with tempfile.TemporaryDirectory() as td:
    store = os.path.join(td, "store")
    accel = FieldAccelerator(FieldAddressSpace(store))
    addresses = accel.save_state_dict(weights)
    field_pkg = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "accelerate-field"
    )
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            f"""
import sys
sys.path.insert(0, {field_pkg!r})
import numpy as np
from accelerate_field import FieldAccelerator
from accelerate_field.field_layer import FieldAddressSpace
accel = FieldAccelerator(FieldAddressSpace({store!r}))
back = accel.load_state_dict({addresses!r})
print(back['scale'].tolist())
print(back['ids'].sum())
print(back['embedding'].shape)
""",
        ],
        capture_output=True,
        text=True,
    )
    lines = child.stdout.strip().splitlines()
    check(
        "persistence gate: fresh process resolves saved state unchanged",
        lines == ["[1.5, -2.25, 3.0]", "66", "(4, 8)"],
        child.stdout.strip() or child.stderr.strip(),
    )

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
