"""Batch-2 runnable checks — diffusers-field.

Runs the FIELD package only. Expected values are hand-computed in this
script from the schedulers' documented update equations (DDPM formulas
(6)/(7)/(15), arXiv 2006.11239; DDIM formulas (12)/(16), arXiv
2010.02502 — both as cited in the stock scheduler sources), independently
of the ported code: the check rebuilds betas / alphas_cumprod itself with
plain numpy and applies the formulas directly.
"""
import inspect
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "diffusers-field"))

import numpy as np

from diffusers_field import DDIMScheduler, DDPMScheduler, FieldPlacement, FieldTensor
from diffusers_field.field_layer import FieldAddressSpace

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b, tol=1e-9):
    return np.allclose(np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64), atol=tol)


# Isolated store so checks never touch the package's default store.
_tmp = tempfile.mkdtemp()
os.environ["FIELD_STORE_DIR"] = os.path.join(_tmp, "store")

# --- hand-built schedule (documented linear schedule, stock defaults) --------
N = 10
betas = np.linspace(0.0001, 0.02, N)          # beta_start=0.0001, beta_end=0.02
alphas_cumprod = np.cumprod(1.0 - betas)

ddpm = DDPMScheduler(num_train_timesteps=N)
check("linear beta schedule endpoints", close([ddpm.betas[0], ddpm.betas[-1]], [0.0001, 0.02]),
      f"{ddpm.betas[0]} .. {ddpm.betas[-1]}")
check("linear beta schedule midpoint", close(ddpm.betas[4], 0.0001 + 4 * (0.02 - 0.0001) / 9))
check("alphas_cumprod matches hand cumprod", close(ddpm.alphas_cumprod, alphas_cumprod))

# --- DDPM step at t=0 (no noise term at t=0 in stock) -------------------------
x = np.array([[0.5, -0.25]])
eps = np.array([[0.1, 0.2]])
out = ddpm.step(FieldTensor.from_numpy(eps.copy()), 0, FieldTensor.from_numpy(x.copy()))
apt = alphas_cumprod[0]                        # alpha_prod_t
pred_x0 = np.clip((x - (1 - apt) ** 0.5 * eps) / apt ** 0.5, -1.0, 1.0)   # formula (15)
# formula (7) with alpha_prod_t_prev = 1: coeff_x0 = 1, coeff_xt = 0
check("DDPM t=0 prev_sample = predicted x0 (hand-computed)",
      close(out.prev_sample, pred_x0), str(np.asarray(out.prev_sample)))
check("DDPM t=0 pred_original_sample (hand-computed)", close(out.pred_original_sample, pred_x0))
check("DDPM outputs are FieldTensors with 64-hex addresses",
      isinstance(out.prev_sample, FieldTensor) and len(out.prev_sample.address) == 64)

# --- DDPM step at t=1 with supplied variance noise ----------------------------
noise = np.array([[0.3, -0.7]])
out1 = ddpm.step(eps, 1, x, variance_noise=noise)
apt, apt_prev = alphas_cumprod[1], alphas_cumprod[0]
bpt, bpt_prev = 1 - apt, 1 - apt_prev
cur_alpha = apt / apt_prev
cur_beta = 1 - cur_alpha
pred_x0_1 = np.clip((x - bpt ** 0.5 * eps) / apt ** 0.5, -1.0, 1.0)
mu = (apt_prev ** 0.5 * cur_beta) / bpt * pred_x0_1 + (cur_alpha ** 0.5 * bpt_prev) / bpt * x   # formula (7)
var = max((1 - apt_prev) / (1 - apt) * cur_beta, 1e-20)                                       # fixed_small
expected1 = mu + var ** 0.5 * noise
check("DDPM t=1 prev_sample with noise (hand-computed)", close(out1.prev_sample, expected1),
      str(np.asarray(out1.prev_sample)))

# --- DDPM add_noise -------------------------------------------------------------
noisy = ddpm.add_noise(x, eps, 2)
check("DDPM add_noise (hand-computed)",
      close(noisy, alphas_cumprod[2] ** 0.5 * x + (1 - alphas_cumprod[2]) ** 0.5 * eps))

# --- DDIM step, eta=0 (deterministic) -------------------------------------------
ddim = DDIMScheduler(num_train_timesteps=N)
ddim.set_timesteps(5)                            # step ratio = 10 // 5 = 2
outd = ddim.step(eps, 8, x, eta=0.0)
apt, apt_prev = alphas_cumprod[8], alphas_cumprod[6]   # prev_timestep = 8 - 2 = 6
pred_x0_d = np.clip((x - (1 - apt) ** 0.5 * eps) / apt ** 0.5, -1.0, 1.0)  # formula (12)
expected_d = apt_prev ** 0.5 * pred_x0_d + (1 - apt_prev) ** 0.5 * eps
check("DDIM eta=0 prev_sample (hand-computed)", close(outd.prev_sample, expected_d),
      str(np.asarray(outd.prev_sample)))
check("DDIM pred_original_sample (hand-computed)", close(outd.pred_original_sample, pred_x0_d))

# --- DDIM step, eta=1 with supplied variance noise -------------------------------
outd1 = ddim.step(eps, 8, x, eta=1.0, variance_noise=noise)
variance_d = ((1 - apt_prev) / (1 - apt)) * (1 - apt / apt_prev)           # formula (16) variance
std = variance_d ** 0.5
direction = (1 - apt_prev - std ** 2) ** 0.5 * eps
expected_d1 = apt_prev ** 0.5 * pred_x0_d + direction + std * noise
check("DDIM eta=1 prev_sample with noise (hand-computed)", close(outd1.prev_sample, expected_d1),
      str(np.asarray(outd1.prev_sample)))

# --- FieldTensor landing / resolution round-trip ----------------------------------
t = FieldTensor.from_numpy(np.array([[1.5, 2.5], [3.5, 4.5]], dtype=np.float32), name="probe")
check("FieldTensor round-trip", close(t.numpy(), [[1.5, 2.5], [3.5, 4.5]]))
check("FieldTensor address is 64-hex", len(t.address) == 64 and all(c in "0123456789abcdef" for c in t.address),
      t.address[:16] + "…")
d = t.dispatch()
check("dispatch within 356 units", d["of_total"] == 356 and 0 <= d["unit"] < 356, str(d))

# --- placement: lands and resolves named payloads, no device argument --------------
space = FieldAddressSpace(os.path.join(_tmp, "placement"))
pl = FieldPlacement(space=space)
addr_a = pl.land_payload("unet", b"fake-unet-payload")
addr_b = pl.land_tensor("vae", np.array([1.0, 2.0], dtype=np.float32))
check("placement resolves named payload", pl.resolve_named("unet") == b"fake-unet-payload")
check("placement resolves by address", pl.resolve_payload(addr_b) == np.array([1.0, 2.0], dtype=np.float32).tobytes())
check("placement addresses are 64-hex", len(addr_a) == 64 and len(addr_b) == 64)
check("placement dispatch within 356", pl.dispatch("unet")["of_total"] == 356)
sig_params = set()
for fn in (pl.land_payload, pl.land_tensor, pl.resolve_payload, pl.resolve_named):
    sig_params |= set(inspect.signature(fn).parameters)
check("placement API has no device parameter", "device" not in sig_params, str(sorted(sig_params)))

# --- persistence gate: land here, resolve in a fresh process -----------------------
store = os.path.join(_tmp, "gate")
space2 = FieldAddressSpace(store)
addr = space2.land("scheduler-state", b"field-persistence-check")
pkg_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "diffusers-field")
child = subprocess.run(
    [sys.executable, "-c", f"""
import sys
sys.path.insert(0, {pkg_root!r})
from diffusers_field.field_layer import FieldAddressSpace
s = FieldAddressSpace({store!r})
print(s.resolve({addr!r}).decode())
print(s.entry({addr!r})['name'])
"""],
    capture_output=True, text=True,
)
lines = child.stdout.strip().splitlines()
check("persistence gate: second process resolves same address",
      lines == ["field-persistence-check", "scheduler-state"], child.stdout.strip() or child.stderr.strip())
check("address spacing accounting runs", space2.address_spacing_bytes() >= 0)

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
