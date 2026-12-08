"""Scheduler math, field-converted.

The step computations of two stock schedulers, ported onto FieldTensors:

* `DDPMScheduler` — from `diffusers/schedulers/scheduling_ddpm.py`:
  beta schedules (linear / scaled_linear / squaredcos_cap_v2), the
  predicted-x0 computation (formula (15) of the DDPM paper, arXiv
  2006.11239, as cited in the stock code), the previous-sample
  coefficients (formula (7)), and the fixed_small / fixed_large variance
  family (formula (6)/(7) variance).
* `DDIMScheduler` — from `diffusers/schedulers/scheduling_ddim.py`:
  formulas (12) and (16) of the DDIM paper (arXiv 2010.02502, as cited
  in the stock code), including the eta-weighted sigma.

The stock versions compute on torch tensors placed on a silicon device
and draw their step noise with a torch generator on that device. Here
every input and output is a FieldTensor: payloads resolve from the one
holographic address space, the math runs, and the result lands — a new
256-bit address assigned as it lands. Step noise is supplied by the
caller as a FieldTensor/array (or drawn from a numpy generator, the
sandbox stand-in named in field_tensor.py); no device is ever named.

Omitted from the stock schedulers, by name: dynamic thresholding
(`_threshold_sample`), the learned / learned_range variance types
(they consume a model-predicted variance tensor — a model-side output,
and the models are omitted by name in this package's README), the
zero-terminal-SNR beta rescaling, and every other scheduler in
`schedulers/` beyond DDPM and DDIM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .field_tensor import FieldTensor, land_result, to_array


def betas_for_alpha_bar(num_diffusion_timesteps: int, max_beta: float = 0.999) -> np.ndarray:
    """Cosine alpha-bar beta schedule (stock `betas_for_alpha_bar`, cosine branch)."""

    def alpha_bar_fn(t: float) -> float:
        return math.cos((t + 0.008) / 1.008 * math.pi / 2) ** 2

    betas = []
    for i in range(num_diffusion_timesteps):
        t1 = i / num_diffusion_timesteps
        t2 = (i + 1) / num_diffusion_timesteps
        betas.append(min(1 - alpha_bar_fn(t2) / alpha_bar_fn(t1), max_beta))
    return np.array(betas, dtype=np.float64)


def make_betas(num_train_timesteps, beta_start, beta_end, beta_schedule, trained_betas=None):
    if trained_betas is not None:
        return np.asarray(trained_betas, dtype=np.float64)
    if beta_schedule == "linear":
        return np.linspace(beta_start, beta_end, num_train_timesteps, dtype=np.float64)
    if beta_schedule == "scaled_linear":
        return np.linspace(beta_start ** 0.5, beta_end ** 0.5, num_train_timesteps, dtype=np.float64) ** 2
    if beta_schedule == "squaredcos_cap_v2":
        return betas_for_alpha_bar(num_train_timesteps)
    if beta_schedule == "sigmoid":
        return 1.0 / (1.0 + np.exp(-np.linspace(-6, 6, num_train_timesteps))) * (beta_end - beta_start) + beta_start
    raise NotImplementedError(f"{beta_schedule} is not implemented")


@dataclass
class SchedulerOutput:
    prev_sample: FieldTensor
    pred_original_sample: Optional[FieldTensor] = None


class _BaseScheduler:
    def __init__(
        self,
        num_train_timesteps: int = 1000,
        beta_start: float = 0.0001,
        beta_end: float = 0.02,
        beta_schedule: str = "linear",
        trained_betas=None,
        clip_sample: bool = True,
        clip_sample_range: float = 1.0,
        prediction_type: str = "epsilon",
    ):
        self.num_train_timesteps = int(num_train_timesteps)
        self.betas = make_betas(num_train_timesteps, beta_start, beta_end, beta_schedule, trained_betas)
        self.alphas = 1.0 - self.betas
        self.alphas_cumprod = np.cumprod(self.alphas, axis=0)
        self.clip_sample = clip_sample
        self.clip_sample_range = clip_sample_range
        self.prediction_type = prediction_type
        self.num_inference_steps = None
        self.timesteps = np.arange(0, num_train_timesteps)[::-1].copy()
        self.init_noise_sigma = 1.0

    def _pred_original_sample(self, model_output, sample, alpha_prod_t, beta_prod_t):
        if self.prediction_type == "epsilon":
            return (sample - beta_prod_t ** 0.5 * model_output) / alpha_prod_t ** 0.5
        if self.prediction_type == "sample":
            return model_output
        if self.prediction_type == "v_prediction":
            return alpha_prod_t ** 0.5 * sample - beta_prod_t ** 0.5 * model_output
        raise ValueError(f"prediction_type {self.prediction_type!r} must be epsilon, sample or v_prediction")

    def _clip(self, x):
        if self.clip_sample:
            return np.clip(x, -self.clip_sample_range, self.clip_sample_range)
        return x

    def add_noise(self, original_samples, noise, timestep: int):
        """Forward diffusion: sqrt(alpha_prod) * x + sqrt(1 - alpha_prod) * noise."""
        x = to_array(original_samples)
        n = to_array(noise)
        alpha_prod = self.alphas_cumprod[int(timestep)]
        out = alpha_prod ** 0.5 * x + (1 - alpha_prod) ** 0.5 * n
        return land_result(out, like=original_samples if isinstance(original_samples, FieldTensor) else None)


class DDPMScheduler(_BaseScheduler):
    """Stock DDPMScheduler step math (formulas (6), (7), (15) of arXiv 2006.11239)."""

    def __init__(self, *args, variance_type: str = "fixed_small", **kwargs):
        if variance_type in ("learned", "learned_range"):
            raise NotImplementedError(
                "learned variance types are omitted by name in this field conversion"
            )
        super().__init__(*args, **kwargs)
        self.variance_type = variance_type

    def set_timesteps(self, num_inference_steps: int):
        self.num_inference_steps = int(num_inference_steps)
        step = self.num_train_timesteps // self.num_inference_steps
        self.timesteps = (np.arange(0, num_inference_steps) * step)[::-1].copy()

    def previous_timestep(self, timestep: int) -> int:
        if self.num_inference_steps:
            idx = int(np.nonzero(self.timesteps == timestep)[0][0])
            if idx == len(self.timesteps) - 1:
                return -1
            return int(self.timesteps[idx + 1])
        return int(timestep) - 1

    def _get_variance(self, t: int) -> float:
        prev_t = self.previous_timestep(t)
        alpha_prod_t = self.alphas_cumprod[t]
        alpha_prod_t_prev = self.alphas_cumprod[prev_t] if prev_t >= 0 else 1.0
        current_beta_t = 1 - alpha_prod_t / alpha_prod_t_prev
        variance = (1 - alpha_prod_t_prev) / (1 - alpha_prod_t) * current_beta_t
        variance = max(variance, 1e-20)
        if self.variance_type == "fixed_small":
            return variance
        if self.variance_type == "fixed_small_log":
            return math.log(variance)
        if self.variance_type == "fixed_large":
            return float(current_beta_t)
        if self.variance_type == "fixed_large_log":
            return math.log(current_beta_t)
        raise ValueError(f"variance_type {self.variance_type!r} not ported")

    def step(self, model_output, timestep: int, sample, variance_noise=None, rng=None) -> SchedulerOutput:
        eps = to_array(model_output).astype(np.float64)
        x = to_array(sample).astype(np.float64)
        t = int(timestep)
        prev_t = self.previous_timestep(t)

        # 1. compute alphas, betas
        alpha_prod_t = self.alphas_cumprod[t]
        alpha_prod_t_prev = self.alphas_cumprod[prev_t] if prev_t >= 0 else 1.0
        beta_prod_t = 1 - alpha_prod_t
        beta_prod_t_prev = 1 - alpha_prod_t_prev
        current_alpha_t = alpha_prod_t / alpha_prod_t_prev
        current_beta_t = 1 - current_alpha_t

        # 2. predicted x_0, formula (15)
        pred_original_sample = self._clip(self._pred_original_sample(eps, x, alpha_prod_t, beta_prod_t))

        # 3. coefficients, formula (7)
        pred_original_sample_coeff = (alpha_prod_t_prev ** 0.5 * current_beta_t) / beta_prod_t
        current_sample_coeff = current_alpha_t ** 0.5 * beta_prod_t_prev / beta_prod_t

        # 4. predicted previous sample mu_t, formula (7)
        pred_prev_sample = pred_original_sample_coeff * pred_original_sample + current_sample_coeff * x

        # 5. add noise (none at t == 0, as in stock)
        if t > 0:
            if variance_noise is None:
                gen = rng if rng is not None else np.random.default_rng()
                variance_noise = gen.standard_normal(size=x.shape)
            noise = to_array(variance_noise).astype(np.float64)
            if self.variance_type == "fixed_small_log":
                pred_prev_sample = pred_prev_sample + np.exp(0.5 * self._get_variance(t)) * noise
            else:
                pred_prev_sample = pred_prev_sample + self._get_variance(t) ** 0.5 * noise

        like = sample if isinstance(sample, FieldTensor) else None
        return SchedulerOutput(
            prev_sample=land_result(pred_prev_sample, like=like),
            pred_original_sample=land_result(pred_original_sample, like=like),
        )


class DDIMScheduler(_BaseScheduler):
    """Stock DDIMScheduler step math (formulas (12) and (16) of arXiv 2010.02502)."""

    def __init__(self, *args, set_alpha_to_one: bool = True, steps_offset: int = 0, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_alpha_to_one = set_alpha_to_one
        self.steps_offset = int(steps_offset)
        self.final_alpha_cumprod = 1.0 if set_alpha_to_one else float(self.alphas_cumprod[0])

    def set_timesteps(self, num_inference_steps: int):
        self.num_inference_steps = int(num_inference_steps)
        step_ratio = self.num_train_timesteps // self.num_inference_steps
        self.timesteps = (np.arange(0, num_inference_steps) * step_ratio)[::-1].copy() + self.steps_offset

    def _get_variance(self, timestep: int, prev_timestep: int) -> float:
        alpha_prod_t = self.alphas_cumprod[timestep]
        alpha_prod_t_prev = self.alphas_cumprod[prev_timestep] if prev_timestep >= 0 else self.final_alpha_cumprod
        beta_prod_t = 1 - alpha_prod_t
        beta_prod_t_prev = 1 - alpha_prod_t_prev
        return (beta_prod_t_prev / beta_prod_t) * (1 - alpha_prod_t / alpha_prod_t_prev)

    def step(self, model_output, timestep: int, sample, eta: float = 0.0,
             variance_noise=None, rng=None) -> SchedulerOutput:
        if self.num_inference_steps is None:
            raise ValueError("run set_timesteps after creating the scheduler (stock behaviour)")
        eps_in = to_array(model_output).astype(np.float64)
        x = to_array(sample).astype(np.float64)
        t = int(timestep)

        # 1. previous step value
        prev_timestep = t - self.num_train_timesteps // self.num_inference_steps

        # 2. alphas, betas
        alpha_prod_t = self.alphas_cumprod[t]
        alpha_prod_t_prev = self.alphas_cumprod[prev_timestep] if prev_timestep >= 0 else self.final_alpha_cumprod
        beta_prod_t = 1 - alpha_prod_t

        # 3. predicted x_0 and epsilon, formula (12)
        if self.prediction_type == "epsilon":
            pred_original_sample = (x - beta_prod_t ** 0.5 * eps_in) / alpha_prod_t ** 0.5
            pred_epsilon = eps_in
        elif self.prediction_type == "sample":
            pred_original_sample = eps_in
            pred_epsilon = (x - alpha_prod_t ** 0.5 * pred_original_sample) / beta_prod_t ** 0.5
        elif self.prediction_type == "v_prediction":
            pred_original_sample = alpha_prod_t ** 0.5 * x - beta_prod_t ** 0.5 * eps_in
            pred_epsilon = alpha_prod_t ** 0.5 * eps_in + beta_prod_t ** 0.5 * x
        else:
            raise ValueError(f"prediction_type {self.prediction_type!r} must be epsilon, sample or v_prediction")

        # 4. clip predicted x_0
        pred_original_sample = self._clip(pred_original_sample)

        # 5. sigma_t(eta), formula (16)
        variance = self._get_variance(t, prev_timestep)
        std_dev_t = eta * variance ** 0.5

        # 6. direction pointing to x_t, formula (12)
        pred_sample_direction = (1 - alpha_prod_t_prev - std_dev_t ** 2) ** 0.5 * pred_epsilon

        # 7. x_{t-1} without random noise, formula (12)
        prev_sample = alpha_prod_t_prev ** 0.5 * pred_original_sample + pred_sample_direction

        if eta > 0:
            if variance_noise is None:
                gen = rng if rng is not None else np.random.default_rng()
                variance_noise = gen.standard_normal(size=x.shape)
            prev_sample = prev_sample + std_dev_t * to_array(variance_noise).astype(np.float64)

        like = sample if isinstance(sample, FieldTensor) else None
        return SchedulerOutput(
            prev_sample=land_result(prev_sample, like=like),
            pred_original_sample=land_result(pred_original_sample, like=like),
        )
