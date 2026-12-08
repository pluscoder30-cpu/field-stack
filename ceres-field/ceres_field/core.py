"""Ceres Solver's Levenberg-Marquardt core, field-converted — a real port of the slice.

Stock Ceres is a large C++ nonlinear least-squares library: a Problem
holds residual blocks (cost functions over parameter blocks) with
optional loss functions, and a trust-region minimizer (the
Levenberg-Marquardt strategy is the default) repeatedly builds the
Jacobian, forms the normal equations, solves the damped system with a
dense / sparse / Schur-complement linear solver riding Eigen and
(optionally) SuiteSparse / CUDA, and accepts or rejects the step by
the actual-vs-predicted reduction. See the package README for the
full replaced / omitted tables.

This field version ports that core computational surface — for real,
once, in pure Python stdlib, over payloads landed in Chris Ayotte's
field layer v2:

* A **residual block is a landed record**: one payload per
  observation holding the model name, the observation (x, y), and the
  loss spec. Its identity is the dynamic 256-bit field address
  assigned as it lands — not a pointer into a Problem's block array.
* A **problem record** is one landed payload naming its residual
  block addresses and its parameter names. The solver resolves
  blocks by address; nothing is a stored C++ object graph.
* **Residuals and Jacobians are evaluated from the landed records**
  by the analytic models ported here (the upstream curve-fitting
  example's exponential, and a line). The Jacobian is a value the
  solver computes per iteration, never a stored table.
* **Every LM iteration is a landed phase-space record** (step number
  starting at 1 — zero does not exist — parameters, cost, lambda,
  accepted flag). The accept/reject history also rides the dynamic
  binary waveform as a phase track. The solution is a landed payload
  naming the final parameters and the iteration-record addresses.
* The **linear algebra is dense and scalar**: normal equations
  H = JᵀWJ, g = JᵀWr, damped solve (H + λ·diag(H)) δ = −g by Gaussian
  elimination with partial pivoting, plus a genuine **Schur
  complement** path (eliminate a named parameter block, solve the
  reduced system, back-substitute) — the structure Ceres's
  SCHUR_COMPLEMENT solver is built on for bundle adjustment, where
  point parameters are eliminated and only camera parameters are
  solved directly. Ceres rides Eigen / sparse linear algebra
  conceptually; that substrate was converted separately this wave
  (the Eigen / SuiteSparse field builds) and is NOT re-ported here —
  the dense scalar solve is this slice's stand-in, named as such.
* **Robust losses are the upstream's own formulas**
  (`include/ceres/loss_function.h`, `internal/ceres/loss_function.cc`):
  Trivial ρ(s)=s; Huber ρ(s)=s for s≤a², 2a√s−a² beyond; Cauchy
  ρ(s)=a²·log(1+s/a²) — each returning the upstream triple
  (ρ, ρ′, ρ″) in s = ‖r‖². In the solver they enter as IRLS weights
  w = ρ′(s) in the normal equations, the standard weighted form of
  the same correction Ceres applies through its loss Corrector.

LM step rule (the ported strategy, stated plainly): λ starts at
1e-3; a step that lowers the (loss-weighted) cost is accepted and
λ ← λ/3; a step that does not is rejected and λ ← 2λ, and the step
is retried from the same parameters. Iteration stops when the
parameter step and the gradient both fall below tolerance, or at
max_iterations. This is the classic Marquardt adaptation of the
strategy in `levenberg_marquardt_strategy.cc` (which stock frames
through a trust-region radius; the damping is the same object).

SANDBOX HONESTY: the field layer's local store is a stand-in for the
field side; no run on Chris's field computer is claimed. Checks run
at toy scale (2-parameter fits) and say so.
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space, waveform_bits

MODELS = ("exp_mc", "line_ab", "exp_ab")


# -- models: residuals + analytic Jacobians, from landed records ----------------
# exp_mc is the upstream example's model verbatim (examples/curve_fitting.cc):
#   residual = y - exp(m*x + c),  params (m, c)
# line_ab: residual = y - (a*x + b), params (a, b)
# exp_ab:  residual = y - a*exp(b*x), params (a, b)

def residual_and_jacobian(model: str, params, x: float, y: float):
    """Return (residual, [d residual / d param_j, ...]) for one observation."""
    if model == "exp_mc":
        m, c = params
        e = math.exp(m * x + c)
        return y - e, [-x * e, -e]
    if model == "line_ab":
        a, b = params
        return y - (a * x + b), [-x, -1.0]
    if model == "exp_ab":
        a, b = params
        e = math.exp(b * x)
        return y - a * e, [-e, -a * x * e]
    raise ValueError(f"unknown model {model!r}")


def num_params(model: str) -> int:
    if model in MODELS:
        return 2
    raise ValueError(f"unknown model {model!r}")


# -- robust losses: the upstream's own formulas (loss_function.h/.cc) -----------

def loss_evaluate(loss, s: float):
    """Upstream LossFunction::Evaluate: given s = ||r||^2, return (rho, rho', rho'').

    `loss` is None (Trivial) or ("huber", a) or ("cauchy", a).
    Formulas copied from internal/ceres/loss_function.cc:
      Huber,  s > a^2: rho = 2a*sqrt(s) - a^2, rho' = a/sqrt(s), rho'' = -rho'/(2s)
              else:    rho = s, rho' = 1, rho'' = 0
      Cauchy: rho = a^2*log(1 + s/a^2), rho' = 1/(1 + s/a^2),
              rho'' = -(1/a^2) * rho'^2
    """
    if s < 0.0:
        raise ValueError("s = ||r||^2 cannot be negative")
    if loss is None:
        return (s, 1.0, 0.0)
    kind, a = loss
    if a <= 0.0:
        raise ValueError("loss scale a must be positive (zero does not exist)")
    b = a * a
    if kind == "huber":
        if s > b:
            r = math.sqrt(s)
            rho1 = a / r
            return (2.0 * a * r - b, rho1, -rho1 / (2.0 * s))
        return (s, 1.0, 0.0)
    if kind == "cauchy":
        c = 1.0 / b
        inv = 1.0 / (1.0 + s * c)
        return (b * math.log(1.0 + s * c), inv, -c * inv * inv)
    raise ValueError(f"unknown loss {kind!r}")


def cost_of(loss, residuals) -> float:
    """Ceres cost: 0.5 * sum_i rho_i(||r_i||^2)."""
    return 0.5 * sum(loss_evaluate(loss, r * r)[0] for r in residuals)


# -- dense linear algebra (scalar; the Eigen/sparse substrate is another build) --

def solve_dense(A, b):
    """Solve A x = b by Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) == 0.0:
            raise ValueError("singular system")
        M[col], M[piv] = M[piv], M[col]
        for r in range(col + 1, n):
            f = M[r][col] / M[col][col]
            for cc in range(col, n + 1):
                M[r][cc] -= f * M[col][cc]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def schur_solve(H, g, elim):
    """Solve H x = g by Schur-complement elimination of the `elim` indices.

    Partition into eliminated block a and kept block b:
      S = H_bb - H_ba H_aa^{-1} H_ab,   t = g_b - H_ba H_aa^{-1} g_a
      solve S x_b = t, then H_aa x_a = g_a - H_ab x_b.
    This is the structure of Ceres's Schur-complement solver
    (schur_complement_solver.cc / schur_eliminator): in bundle
    adjustment the point block is eliminated and the reduced camera
    system is what is actually solved.
    Returns the full x.
    """
    n = len(g)
    elim = sorted(elim)
    keep = [i for i in range(n) if i not in set(elim)]
    if not elim or not keep:
        return solve_dense(H, g)
    Haa = [[H[i][j] for j in elim] for i in elim]
    Hab = [[H[i][j] for j in keep] for i in elim]
    Hba = [[H[i][j] for j in elim] for i in keep]
    Hbb = [[H[i][j] for j in keep] for i in keep]
    # Haa^{-1} applied to Hab and to g_a, column by column.
    inv_Hab = [[solve_dense(Haa, [Hab[i][k] for i in range(len(elim))])[r]
                for k in range(len(keep))] for r in range(len(elim))]
    inv_ga = solve_dense(Haa, [g[i] for i in elim])
    S = [[Hbb[i][j] - sum(Hba[i][k] * inv_Hab[k][j] for k in range(len(elim)))
          for j in range(len(keep))] for i in range(len(keep))]
    t = [g[keep[i]] - sum(Hba[i][k] * inv_ga[k] for k in range(len(elim)))
         for i in range(len(keep))]
    xb = solve_dense(S, t)
    rhs_a = [g[elim[i]] - sum(Hab[i][j] * xb[j] for j in range(len(keep)))
             for i in range(len(elim))]
    xa = solve_dense(Haa, rhs_a)
    x = [0.0] * n
    for i, idx in enumerate(keep):
        x[idx] = xb[i]
    for i, idx in enumerate(elim):
        x[idx] = xa[i]
    return x


def normal_equations(blocks, params, loss):
    """Build (H, g, residuals) = (JᵀWJ, JᵀWr, r) from landed block records.

    W is diagonal with w_i = rho'(||r_i||^2) — the robust weight.
    `blocks` is a list of resolved block dicts.
    """
    n = num_params(blocks[0]["model"])
    H = [[0.0] * n for _ in range(n)]
    g = [0.0] * n
    residuals = []
    for blk in blocks:
        r, J = residual_and_jacobian(blk["model"], params, blk["x"], blk["y"])
        residuals.append(r)
        w = loss_evaluate(loss, r * r)[1]
        for i in range(n):
            g[i] += w * J[i] * r
            for j in range(n):
                H[i][j] += w * J[i] * J[j]
    return H, g, residuals


# -- the problem: residual blocks as landed records ------------------------------

class FieldProblem:
    """A Ceres Problem, field form: blocks and problem record are payloads."""

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self.block_addresses: list[str] = []
        self.model = None

    def add_residual_block(self, model: str, x: float, y: float) -> str:
        if self.model is None:
            self.model = model
        elif self.model != model:
            raise ValueError("one problem, one model in this slice")
        payload = json.dumps(
            {"kind": "residual_block", "model": model, "x": x, "y": y},
            sort_keys=True,
        ).encode("utf-8")
        addr = self.space.land(f"ceres:residual_block:{model}", payload)
        self.block_addresses.append(addr)
        return addr

    def land_problem_record(self, param_names) -> str:
        payload = json.dumps(
            {"kind": "problem", "model": self.model,
             "param_names": list(param_names),
             "block_addresses": list(self.block_addresses)},
            sort_keys=True,
        ).encode("utf-8")
        return self.space.land("ceres:problem", payload)

    def blocks(self):
        return [json.loads(self.space.resolve(a)) for a in self.block_addresses]


# -- the Levenberg-Marquardt solver ----------------------------------------------

def solve_lm(problem: FieldProblem, initial_params, loss=None,
             max_iterations: int = 100, tol: float = 1e-12,
             schur_elim=None):
    """Run LM over the problem's landed blocks. Returns a result dict.

    Every iteration lands a phase-space record; the accept/reject
    history lands as a waveform phase track; the solution lands as a
    payload naming the final parameters and the record addresses.
    `schur_elim`, if given, is the list of parameter indices the
    damped step eliminates via the Schur complement.
    """
    space = problem.space
    blocks = problem.blocks()
    params = [float(p) for p in initial_params]
    lam = 1e-3
    H, g, residuals = normal_equations(blocks, params, loss)
    cost = cost_of(loss, residuals)
    record_addresses = []
    accept_bits = []
    step = 0
    converged = False
    while step < max_iterations:
        step += 1  # steps start at 1; zero does not exist
        damped = [[H[i][j] + (lam * H[i][i] if i == j else 0.0)
                   for j in range(len(params))] for i in range(len(params))]
        rhs = [-v for v in g]
        if schur_elim:
            delta = schur_solve(damped, rhs, schur_elim)
        else:
            delta = solve_dense(damped, rhs)
        trial = [p + d for p, d in zip(params, delta)]
        Ht, gt, rt = normal_equations(blocks, trial, loss)
        trial_cost = cost_of(loss, rt)
        accepted = trial_cost < cost
        accept_bits.append(1 if accepted else 0)
        rec = {"kind": "lm_iteration", "step": step, "params": list(params),
               "cost": cost, "lambda": lam, "accepted": accepted,
               "trial_cost": trial_cost}
        addr = space.land("ceres:lm_iteration",
                          json.dumps(rec, sort_keys=True).encode("utf-8"))
        record_addresses.append(addr)
        if accepted:
            step_norm = max(abs(d) for d in delta)
            grad_norm = max(abs(v) for v in gt)
            params, H, g, cost = trial, Ht, gt, trial_cost
            lam = max(lam / 3.0, 1e-15)
            if step_norm < tol and grad_norm < 1e-8:
                converged = True
                break
        else:
            lam *= 2.0
            if lam > 1e13:
                break
    history_addr = space.land_waveform("ceres:lm_accept_history", accept_bits)
    solution = {"kind": "solution", "model": problem.model,
                "params": list(params), "cost": cost,
                "iterations": step, "converged": converged,
                "record_addresses": record_addresses,
                "history_address": history_addr,
                "loss": list(loss) if loss else None}
    solution_addr = space.land("ceres:solution",
                               json.dumps(solution, sort_keys=True).encode("utf-8"))
    return {"params": params, "cost": cost, "iterations": step,
            "converged": converged, "solution_address": solution_addr,
            "record_addresses": record_addresses,
            "history_address": history_addr, "accept_bits": accept_bits}


def decode_history(space, history_address):
    """Decode the accept/reject waveform phase track back to bits."""
    payload = space.resolve(history_address)
    phases = json.loads(payload)
    return waveform_bits(phases)
