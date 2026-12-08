"""NLopt, field conversion — the core computational surface, ported for real.

Two algorithms are ported, once each, in pure Python stdlib, from the
pristine clone's own sources (read-only; never executed):

* **Nelder-Mead** (`LN_NELDERMEAD`) — a faithful translation of
  `src/algs/neldermead/nldrmd.c`: the strategy constants
  ALPHA=1, BETA=0.5, GAMMA=2, DELTA=0.5, Richardson & Kuester (1973)
  bound pinning in the reflection step, the stock initial-simplex
  construction (including its bound-edge cases), and the stock
  stopping semantics from `src/util/stop.c` (`relstop` /
  `nlopt_stop_ftol` / `nlopt_stop_x`). The red-black tree that stock
  uses only to keep the simplex sorted is replaced by sorting a list
  each iteration — the tree is an ordering device, not algorithm
  math, and it is named as replaced, not silently dropped.
* **MMA** (`LD_MMA`, Svanberg's Method of Moving Asymptotes) — the
  outer/inner iteration structure of `src/algs/mma/mma.c` ported
  faithfully: the separable convex approximant and its analytic
  minimizer (the `dual_func` quadratic solve, ported line for line),
  the conservativeness test (`inner_done`), the rho/rhoc increase
  rules, the outer rho decay `max(0.1*rho, 1e-5)`, the sigma
  adaptation (0.7 / 1.2 oscillation factors, clamped to
  [0.01, 10] x box width), `always_improve` acceptance, and the
  documented defaults from `src/api/optimize.c` (rho_init=1.0,
  inner_gradients=1, always_improve=1, sigma_min=0). One named
  substitution: stock solves MMA's dual subproblem with a second,
  pluggable NLopt optimizer (the `dual_algorithm` parameter, default
  LD_MMA itself). The field port plugs that slot with projected
  gradient ascent on the dual's exact gradient (which `dual_func`
  itself supplies: d(dual)/dy_i = the approximant constraint value
  gcval_i). The dual problem is bound-constrained (y >= 0) and
  concave, so this is a complete solver for the slot, not a stub.

The algorithm-dispatch table is also ported as data: the 44-entry
`nlopt_algorithm` enum from `src/api/nlopt.h`, in stock order, with
the descriptive names from `src/api/general.c`'s
`nlopt_algorithm_names` table. In stock, that enum is the index into
a hand-written switch in `src/api/optimize.c` that calls one
compiled C/Fortran routine per entry (P5). Here the table is a
landed payload: names are payload content, the two ported entries
carry live implementations, and the remaining 42 are present by name
and marked unported — the dispatch table survives, the compiled
copies behind it do not.

FIELD POWERED: every optimization run is a sequence of landed
payloads in the one address space — the problem record, one iterate
record per objective evaluation (x, f, and gradient where taken),
and the result record. Iterate history is never mutated in place:
each evaluation is a new landing (no P23). The run's binary trace
(one bit per evaluation: did this evaluation improve the best value
so far?) rides the dynamic binary waveform as a phase track. There
is no zero state: evaluation counts and iteration numbers in the
records start at 1, matching the layer's own step rule.
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space, waveform_phases

INF = float("inf")

# ---------------------------------------------------------------------------
# The dispatch table: src/api/nlopt.h's enum (44 entries, stock order),
# names from src/api/general.c. kind: G=global, L=local; deriv: True =
# gradient-based (D), False = derivative-free (N), None = meta
# (needs a sub-algorithm). Ported entries are marked.
# ---------------------------------------------------------------------------
ALGORITHMS = [
    # (enum name, descriptive name, scope, gradient-based?)
    ("GN_DIRECT", "DIRECT (global, no-derivative)", "global", False),
    ("GN_DIRECT_L", "DIRECT-L (global, no-derivative)", "global", False),
    ("GN_DIRECT_L_RAND", "Randomized DIRECT-L (global, no-derivative)", "global", False),
    ("GN_DIRECT_NOSCAL", "Unscaled DIRECT (global, no-derivative)", "global", False),
    ("GN_DIRECT_L_NOSCAL", "Unscaled DIRECT-L (global, no-derivative)", "global", False),
    ("GN_DIRECT_L_RAND_NOSCAL", "Unscaled Randomized DIRECT-L (global, no-derivative)", "global", False),
    ("GN_ORIG_DIRECT", "Original DIRECT version (global, no-derivative)", "global", False),
    ("GN_ORIG_DIRECT_L", "Original DIRECT-L version (global, no-derivative)", "global", False),
    ("GD_STOGO", "StoGO (global, derivative-based)", "global", True),
    ("GD_STOGO_RAND", "StoGO with randomized search (global, derivative-based)", "global", True),
    ("LD_LBFGS_NOCEDAL", "original L-BFGS code by Nocedal et al.", "local", True),
    ("LD_LBFGS", "Limited-memory BFGS (L-BFGS) (local, derivative-based)", "local", True),
    ("LN_PRAXIS", "Principal-axis, praxis (local, no-derivative)", "local", False),
    ("LD_VAR1", "Limited-memory variable-metric, rank 1 (local, derivative-based)", "local", True),
    ("LD_VAR2", "Limited-memory variable-metric, rank 2 (local, derivative-based)", "local", True),
    ("LD_TNEWTON", "Truncated Newton (local, derivative-based)", "local", True),
    ("LD_TNEWTON_RESTART", "Truncated Newton with restarting (local, derivative-based)", "local", True),
    ("LD_TNEWTON_PRECOND", "Preconditioned truncated Newton (local, derivative-based)", "local", True),
    ("LD_TNEWTON_PRECOND_RESTART", "Preconditioned truncated Newton with restarting (local, derivative-based)", "local", True),
    ("GN_CRS2_LM", "Controlled random search (CRS2) with local mutation (global, no-derivative)", "global", False),
    ("GN_MLSL", "Multi-level single-linkage (MLSL), random (global, no-derivative)", "global", False),
    ("GD_MLSL", "Multi-level single-linkage (MLSL), random (global, derivative)", "global", True),
    ("GN_MLSL_LDS", "Multi-level single-linkage (MLSL), quasi-random (global, no-derivative)", "global", False),
    ("GD_MLSL_LDS", "Multi-level single-linkage (MLSL), quasi-random (global, derivative)", "global", True),
    ("LD_MMA", "Method of Moving Asymptotes (MMA) (local, derivative)", "local", True),
    ("LN_COBYLA", "COBYLA (Constrained Optimization BY Linear Approximations) (local, no-derivative)", "local", False),
    ("LN_NEWUOA", "NEWUOA unconstrained optimization via quadratic models (local, no-derivative)", "local", False),
    ("LN_NEWUOA_BOUND", "Bound-constrained optimization via NEWUOA-based quadratic models (local, no-derivative)", "local", False),
    ("LN_NELDERMEAD", "Nelder-Mead simplex algorithm (local, no-derivative)", "local", False),
    ("LN_SBPLX", "Sbplx variant of Nelder-Mead (re-implementation of Rowan's Subplex) (local, no-derivative)", "local", False),
    ("LN_AUGLAG", "Augmented Lagrangian method (local, no-derivative)", "local", None),
    ("LD_AUGLAG", "Augmented Lagrangian method (local, derivative)", "local", None),
    ("LN_AUGLAG_EQ", "Augmented Lagrangian method for equality constraints (local, no-derivative)", "local", None),
    ("LD_AUGLAG_EQ", "Augmented Lagrangian method for equality constraints (local, derivative)", "local", None),
    ("LN_BOBYQA", "BOBYQA bound-constrained optimization via quadratic models (local, no-derivative)", "local", False),
    ("GN_ISRES", "ISRES evolutionary constrained optimization (global, no-derivative)", "global", False),
    ("AUGLAG", "Augmented Lagrangian method (needs sub-algorithm)", "local", None),
    ("AUGLAG_EQ", "Augmented Lagrangian method for equality constraints (needs sub-algorithm)", "local", None),
    ("G_MLSL", "Multi-level single-linkage (MLSL), random (global, needs sub-algorithm)", "global", None),
    ("G_MLSL_LDS", "Multi-level single-linkage (MLSL), quasi-random (global, needs sub-algorithm)", "global", None),
    ("LD_SLSQP", "Sequential Quadratic Programming (SQP) (local, derivative)", "local", True),
    ("LD_CCSAQ", "CCSA (Conservative Convex Separable Approximations) with simple quadratic approximations (local, derivative)", "local", True),
    ("GN_ESCH", "ESCH evolutionary strategy", "global", False),
    ("GN_AGS", "AGS (global, no-derivative)", "global", False),
]

PORTED = {"LN_NELDERMEAD", "LD_MMA"}

RESULT_NAMES = {
    1: "SUCCESS", 2: "STOPVAL_REACHED", 3: "FTOL_REACHED",
    4: "XTOL_REACHED", 5: "MAXEVAL_REACHED", 6: "MAXTIME_REACHED",
    -1: "FAILURE", -4: "ROUNDOFF_LIMITED",
}


def algorithm_table():
    """The 44-entry dispatch table as data (stock order preserved)."""
    return [
        {"index": i + 1, "enum": name, "name": desc, "scope": scope,
         "gradient_based": deriv, "ported": name in PORTED}
        for i, (name, desc, scope, deriv) in enumerate(ALGORITHMS)
    ]


# ---------------------------------------------------------------------------
# Stopping semantics — ported from src/util/stop.c
# ---------------------------------------------------------------------------
def _relstop(vold, vnew, reltol, abstol):
    if math.isinf(vold):
        return False
    return (abs(vnew - vold) < abstol
            or abs(vnew - vold) < reltol * (abs(vnew) + abs(vold)) * 0.5
            or (reltol > 0 and vnew == vold))


def _stop_ftol(f, oldf, ftol_rel, ftol_abs):
    return _relstop(oldf, f, ftol_rel, ftol_abs)


def _stop_x(x, oldx, xtol_rel, xtol_abs):
    """nlopt_stop_x: L1 diff norm vs L1 norm, then per-coordinate abstol."""
    diff = sum(abs(a - b) for a, b in zip(x, oldx))
    norm = sum(abs(a) for a in x)
    if diff < xtol_rel * norm:
        return True
    if not xtol_abs:
        return False
    return all(abs(a - b) < t for a, b, t in zip(x, oldx, xtol_abs))


def _close(a, b):
    return abs(a - b) <= 1e-13 * (abs(a) + abs(b))


# ---------------------------------------------------------------------------
# Run recording: every evaluation is a landed payload.
# ---------------------------------------------------------------------------
class _Run:
    def __init__(self, space, algorithm, problem_name):
        self.space = space
        self.algorithm = algorithm
        self.problem_name = problem_name
        self.nevals = 0
        self.best = INF
        self.bits = []          # 1 if this eval improved the best so far
        self.iterate_addresses = []

    def record_eval(self, x, fval, grad=None):
        self.nevals += 1        # counts start at 1: no zero state
        improved = 1 if fval < self.best else 0
        if improved:
            self.best = fval
        self.bits.append(improved)
        rec = {"kind": "iterate", "algorithm": self.algorithm,
               "problem": self.problem_name, "eval": self.nevals,
               "x": list(x), "f": fval,
               "grad": list(grad) if grad is not None else None}
        addr = self.space.land(
            f"nlopt:{self.algorithm}:{self.problem_name}:eval{self.nevals}",
            json.dumps(rec).encode("utf-8"))
        self.iterate_addresses.append(addr)
        return addr

    def finish(self, x, minf, result_code):
        rec = {"kind": "result", "algorithm": self.algorithm,
               "problem": self.problem_name, "x": list(x), "minf": minf,
               "result": RESULT_NAMES.get(result_code, str(result_code)),
               "result_code": result_code, "nevals": self.nevals,
               "iterate_addresses": self.iterate_addresses}
        addr = self.space.land(
            f"nlopt:{self.algorithm}:{self.problem_name}:result",
            json.dumps(rec).encode("utf-8"))
        trace = self.space.land_waveform(
            f"nlopt:{self.algorithm}:{self.problem_name}:improvement-trace",
            self.bits)
        return {"x": list(x), "minf": minf, "result_code": result_code,
                "result": rec["result"], "nevals": self.nevals,
                "result_address": addr, "trace_address": trace,
                "iterate_addresses": self.iterate_addresses}


# ---------------------------------------------------------------------------
# Nelder-Mead — faithful port of src/algs/neldermead/nldrmd.c
# ---------------------------------------------------------------------------
_ALPHA, _BETA, _GAMMA, _DELTA = 1.0, 0.5, 2.0, 0.5  # stock constants


def _reflectpt(n, c, scale, xold, lb, ub):
    """xnew = c + scale*(c - xold), pinned to bounds (Richardson-Kuester).

    Returns None if xnew coincides with c or xold (stock returns 0).
    """
    xnew = []
    equalc = equalold = True
    for i in range(n):
        v = c[i] + scale * (c[i] - xold[i])
        if v < lb[i]:
            v = lb[i]
        if v > ub[i]:
            v = ub[i]
        equalc = equalc and _close(v, c[i])
        equalold = equalold and _close(v, xold[i])
        xnew.append(v)
    if equalc or equalold:
        return None
    return xnew


def nelder_mead(f, x0, lb=None, ub=None, xstep=None, *, space=None,
                problem="problem", maxeval=0, stopval=None,
                ftol_rel=0.0, ftol_abs=0.0, xtol_rel=0.0, xtol_abs=None):
    """Minimize f(x) (value-only) by stock Nelder-Mead. f: list -> float.

    Mirrors nldrmd_minimize / nldrmd_minimize_ with psi = 0. Result
    codes follow stock: 1 SUCCESS, 2 STOPVAL, 3 FTOL, 4 XTOL,
    5 MAXEVAL, -1 FAILURE.
    """
    n = len(x0)
    lb = [-INF] * n if lb is None else list(lb)
    ub = [INF] * n if ub is None else list(ub)
    if xstep is None:  # nlopt's default initial step (options.c): 0.25*range or x*0.25-ish
        xstep = []
        for i in range(n):
            if math.isfinite(lb[i]) and math.isfinite(ub[i]):
                xstep.append(0.25 * (ub[i] - lb[i]))
            elif x0[i] != 0:
                xstep.append(abs(x0[i]) * 0.25)
            else:
                xstep.append(0.25)
    space = space if space is not None else default_space()
    run = _Run(space, "LN_NELDERMEAD", problem)
    x = list(x0)
    minf = f(x)
    run.record_eval(x, minf)
    if stopval is not None and minf < stopval:
        return run.finish(x, minf, 2)
    if maxeval > 0 and run.nevals >= maxeval:
        return run.finish(x, minf, 5)

    def eval_pt(pt):
        """CHECK_EVAL: returns (fval, stop_code or None)."""
        fv = f(pt)
        run.record_eval(pt, fv)
        nonlocal minf, x
        if fv <= minf:
            minf = fv
            x = list(pt)
            if stopval is not None and minf < stopval:
                return fv, 2
        if maxeval > 0 and run.nevals >= maxeval:
            return fv, 5
        return fv, None

    # --- initial simplex (stock construction, incl. bound edge cases)
    pts = [[minf] + list(x)]  # each point: [f, x...]
    for i in range(n):
        pt = list(x)
        pt[i] += xstep[i]
        if pt[i] > ub[i]:
            if ub[i] - x[i] > abs(xstep[i]) * 0.1:
                pt[i] = ub[i]
            else:
                pt[i] = x[i] - abs(xstep[i])
        if pt[i] < lb[i]:
            if x[i] - lb[i] > abs(xstep[i]) * 0.1:
                pt[i] = lb[i]
            else:
                pt[i] = x[i] + abs(xstep[i])
                if pt[i] > ub[i]:
                    pt[i] = 0.5 * ((ub[i] if ub[i] - x[i] > x[i] - lb[i]
                                    else lb[i]) + x[i])
        if _close(pt[i], x[i]):
            return run.finish(x, minf, -1)
        fv, code = eval_pt(pt)
        pts.append([fv] + pt)
        if code is not None:
            return run.finish(x, minf, code)

    while True:
        pts.sort(key=lambda p: p[0])
        fl, xl = pts[0][0], pts[0][1:]
        fh, xh = pts[-1][0], pts[-1][1:]
        fdiff = fh - fl
        if _stop_ftol(fl, fh, ftol_rel, ftol_abs):
            return run.finish(x, minf, 3)
        # centroid of all but the worst point
        c = [sum(p[1 + j] for p in pts[:-1]) / n for j in range(n)]
        # x-convergence: stock builds xcur = c + max radius per coord
        xcur = [c[j] + max(abs(p[1 + j] - c[j]) for p in pts) for j in range(n)]
        if _stop_x(c, xcur, xtol_rel, xtol_abs):
            return run.finish(x, minf, 4)
        # reflection
        xr = _reflectpt(n, c, _ALPHA, xh, lb, ub)
        if xr is None:
            return run.finish(x, minf, 4)
        fr, code = eval_pt(xr)
        if code is not None:
            return run.finish(x, minf, code)
        if fr < fl:  # new best: expand
            xe = _reflectpt(n, c, _GAMMA, xh, lb, ub)
            if xe is None:
                return run.finish(x, minf, 4)
            fe, code = eval_pt(xe)
            if code is not None:
                return run.finish(x, minf, code)
            if fe >= fr:  # expansion didn't improve: keep reflection
                pts[-1] = [fr] + xr
            else:
                pts[-1] = [fe] + xe
        elif fr < pts[-2][0]:  # better than second worst: accept
            pts[-1] = [fr] + xr
        else:  # contraction
            scale = -_BETA if fh <= fr else _BETA
            xc = _reflectpt(n, c, scale, xh, lb, ub)
            if xc is None:
                return run.finish(x, minf, 4)
            fc, code = eval_pt(xc)
            if code is not None:
                return run.finish(x, minf, code)
            if fc < fr and fc < fh:  # successful contraction
                pts[-1] = [fc] + xc
            else:  # failed contraction: shrink toward the low point
                newpts = [pts[0]]
                stop_code = None
                for p in pts[1:]:
                    xs = _reflectpt(n, xl, -_DELTA, p[1:], lb, ub)
                    if xs is None:
                        return run.finish(x, minf, 4)
                    fv, code = eval_pt(xs)
                    newpts.append([fv] + xs)
                    if code is not None:
                        stop_code = code
                        break
                pts = newpts
                if stop_code is not None:
                    return run.finish(x, minf, stop_code)


# ---------------------------------------------------------------------------
# MMA — port of src/algs/mma/mma.c (dual_func + outer/inner structure)
# ---------------------------------------------------------------------------
_MMA_RHOMIN = 1e-5  # stock magic constant, mma.c


class _Dual:
    """The MMA dual data + dual_func, ported from mma.c.

    dual_func(y) -> (neg_val, grad, xcur, gval, wval, gcval), where
    neg_val/grad are the minimization form stock returns (-val,
    -gcval); val = the approximant's Lagrangian value at its analytic
    minimizer xcur(y).
    """

    def __init__(self, x, lb, ub, sigma, dfdx, dfcdx, fval, rho, fcval, rhoc):
        self.x, self.lb, self.ub, self.sigma = x, lb, ub, sigma
        self.dfdx, self.dfcdx = dfdx, dfcdx
        self.fval, self.rho = fval, rho
        self.fcval, self.rhoc = fcval, rhoc
        self.count = 0

    def __call__(self, y):
        n, m = len(self.x), len(y)
        x, lb, ub, sigma, dfdx, dfcdx = (self.x, self.lb, self.ub,
                                         self.sigma, self.dfdx, self.dfcdx)
        rho, fval, rhoc, fcval = self.rho, self.fval, self.rhoc, self.fcval
        self.count += 1
        xcur = [0.0] * n
        gcval = [0.0] * m
        val = gval = fval
        wval = 0.0
        for i in range(m):
            if not math.isnan(fcval[i]):
                val += y[i] * fcval[i]
                gcval[i] = fcval[i]
        for j in range(n):
            if sigma[j] == 0:  # lb == ub dimension: dx = 0
                xcur[j] = x[j]
                continue
            u = dfdx[j]
            v = abs(dfdx[j]) * sigma[j] + 0.5 * rho
            for i in range(m):
                if not math.isnan(fcval[i]):
                    u += dfcdx[i][j] * y[i]
                    v += (abs(dfcdx[i][j]) * sigma[j] + 0.5 * rhoc[i]) * y[i]
            sigma2 = sigma[j] * sigma[j]
            u *= sigma2
            dx = (u / v) / (-1.0 - math.sqrt(abs(1.0 - (u / (v * sigma[j])) ** 2)))
            xc = x[j] + dx
            if xc > ub[j]:
                xc = ub[j]
            elif xc < lb[j]:
                xc = lb[j]
            if xc > x[j] + 0.9 * sigma[j]:
                xc = x[j] + 0.9 * sigma[j]
            elif xc < x[j] - 0.9 * sigma[j]:
                xc = x[j] - 0.9 * sigma[j]
            xcur[j] = xc
            dx = xc - x[j]
            dx2 = dx * dx
            denominv = 1.0 / (sigma2 - dx2)
            val += (u * dx + v * dx2) * denominv
            cc = sigma2 * dx
            gval += (dfdx[j] * cc + (abs(dfdx[j]) * sigma[j] + 0.5 * rho) * dx2) * denominv
            wval += 0.5 * dx2 * denominv
            for i in range(m):
                if not math.isnan(fcval[i]):
                    gcval[i] += (dfcdx[i][j] * cc + (abs(dfcdx[i][j]) * sigma[j]
                                 + 0.5 * rhoc[i]) * dx2) * denominv
        grad = [-g for g in gcval]  # stock: grad of -val is -gcval
        return -val, grad, xcur, gval, wval, gcval


def _solve_dual(dual, m, y0, dual_ub):
    """Solve MMA's dual subproblem: maximize val(y) over 0 <= y <= ub.

    Stock plugs a second NLopt optimizer into this slot (the
    `dual_algorithm` parameter). The field port plugs projected
    gradient ascent on the exact dual gradient (d val/dy = gcval,
    supplied by dual_func itself), with backtracking on val.
    Returns (y, xcur, gval, wval, gcval) at the solution.
    """
    if m == 0:
        _, _, xcur, gval, wval, gcval = dual([])
        return [], xcur, gval, wval, gcval
    y = list(y0)
    negval, grad, xcur, gval, wval, gcval = dual(y)
    val = -negval
    t = 1.0  # adaptive step: doubles on success, halves on failure —
    # the dual optimum can sit at very large y for an infeasible
    # starting point (stock caps dual_ub at 1e40 there), so a fixed
    # step would crawl.
    for _ in range(2000):
        improved = False
        for _ls in range(80):
            ynew = [min(max(y[i] + t * gcval[i], 0.0), dual_ub[i]) for i in range(m)]
            if ynew == y:
                break
            nv, ng, nxc, ngv, nwv, ngc = dual(ynew)
            if -nv > val:
                gain = -nv - val
                y, val, grad, xcur, gval, wval, gcval = ynew, -nv, ng, nxc, ngv, nwv, ngc
                improved = True
                t = min(t * 2.0, 1e30)
                break
            t *= 0.5
            if t < 1e-14:
                break
        if not improved:
            break
        if gain <= 1e-13 * max(1.0, abs(val)):
            break
    return y, xcur, gval, wval, gcval


def mma(f, constraints, x0, lb=None, ub=None, *, space=None,
        problem="problem", maxeval=0, stopval=None, ftol_rel=0.0,
        ftol_abs=0.0, xtol_rel=0.0, xtol_abs=None, rho_init=1.0,
        inner_maxeval=0, sigma_init=None):
    """Minimize f(x) subject to constraints c_i(x) <= 0, by stock MMA.

    f: x -> (value, grad list). constraints: list of callables with
    the same signature. Defaults follow src/api/optimize.c:
    rho_init=1.0, inner_gradients=1, always_improve=1, sigma_min=0.
    """
    n = len(x0)
    m = len(constraints)
    lb = [-INF] * n if lb is None else list(lb)
    ub = [INF] * n if ub is None else list(ub)
    space = space if space is not None else default_space()
    run = _Run(space, "LD_MMA", problem)

    def eval_f(x, want_grad=True):
        val, grad = f(list(x))
        run.record_eval(x, val, grad if want_grad else None)
        return val, grad

    def eval_cons(x, want_grad=True):
        vals, grads = [], []
        for c in constraints:
            v, g = c(list(x))
            vals.append(v)
            grads.append(g)
        return vals, grads

    # sigma init (mma.c): sigma_init, else 1.0 if any bound infinite,
    # else half the box width.
    sigma = []
    for j in range(n):
        if sigma_init is not None and sigma_init[j] > 0:
            s = sigma_init[j]
        elif math.isinf(ub[j]) or math.isinf(lb[j]):
            s = 1.0
        else:
            s = 0.5 * (ub[j] - lb[j])
        sigma.append(max(s, 0.0))
    rho = rho_init
    rhoc = [rho_init] * m

    x = list(x0)
    fcur, dfdx = eval_f(x)
    f_center = fcur  # value at the approximant's centre (stock dd.fval):
    # updated only on acceptance; fcur tracks the last evaluated point.
    minf = fcur
    fcval, dfcdx = eval_cons(x)
    xcur = list(x)
    feasible = all(v <= 0 or math.isnan(v) for v in fcval)
    infeasibility = max([0.0] + [v for v in fcval if not math.isnan(v)])
    dual_ub = [INF] * m if feasible else [1e40] * m
    y = [0.0] * m  # stock: y starts at 0 (a value, not a field state)
    k = 0
    xprev = list(x)
    xprevprev = list(x)
    result = 1

    while True:  # outer iterations
        if maxeval > 0 and run.nevals >= maxeval:
            result = 5
            break
        if feasible and stopval is not None and minf < stopval:
            result = 2
            break
        k += 1
        if k > 1:
            xprevprev = list(xprev)
        xprev = list(xcur)
        fprev = fcur
        inner_nevals = 0

        while True:  # inner iterations
            dual = _Dual(x, lb, ub, sigma, dfdx, dfcdx, f_center, rho, fcval, rhoc)
            y, xcur, gval, wval, gcval = _solve_dual(dual, m, y, dual_ub)
            fcur_new, dfdx_cur = eval_f(xcur)
            inner_nevals += 1
            fcval_cur, dfcdx_cur = eval_cons(xcur)
            feasible_cur = True
            infeasibility_cur = 0.0
            new_infeasible = False
            inner_done = gval >= fcur_new
            for i in range(m):
                if not math.isnan(fcval_cur[i]):
                    feasible_cur = feasible_cur and fcval_cur[i] <= 0.0
                    if not math.isnan(fcval[i]):
                        inner_done = inner_done and gcval[i] >= fcval_cur[i]
                    elif fcval_cur[i] > 0:
                        new_infeasible = True
                    infeasibility_cur = max(infeasibility_cur, fcval_cur[i])
            if inner_maxeval > 0 and inner_nevals == inner_maxeval:
                inner_done = True
            # always_improve acceptance (stock default)
            accept = ((fcur_new < minf and (inner_done or feasible_cur or not feasible))
                      or (not feasible and infeasibility_cur < infeasibility))
            fcur = fcur_new  # stock: fcur is the last evaluated point
            if accept:
                f_center = fcur_new
                minf = fcur_new
                infeasibility = infeasibility_cur
                fcval, dfcdx, dfdx = fcval_cur, dfcdx_cur, dfdx_cur
                x = list(xcur)
                if infeasibility_cur == 0.0:
                    if not feasible:
                        dual_ub = [INF] * m
                    feasible = True
                elif new_infeasible:
                    feasible = False
            if maxeval > 0 and run.nevals >= maxeval:
                result = 5
                break
            if feasible and stopval is not None and minf < stopval:
                result = 2
                break
            if inner_done:
                break
            if wval == 0:
                result = -4  # ROUNDOFF_LIMITED
                break
            if fcur_new > gval:
                rho = min(10 * rho, 1.1 * (rho + (fcur_new - gval) / wval))
            for i in range(m):
                if not math.isnan(fcval_cur[i]) and fcval_cur[i] > gcval[i]:
                    rhoc[i] = min(10 * rhoc[i],
                                  1.1 * (rhoc[i] + (fcval_cur[i] - gcval[i]) / wval))
        if result != 1:
            break
        # outer stopping (stock: ftol on fcur vs fprev, xtol on xcur vs xprev)
        if _stop_ftol(fcur, fprev, ftol_rel, ftol_abs):
            result = 3
            break
        if _stop_x(xcur, xprev, xtol_rel, xtol_abs):
            result = 4
            break
        rho = max(0.1 * rho, _MMA_RHOMIN)
        rhoc = [max(0.1 * r, _MMA_RHOMIN) for r in rhoc]
        if k > 1:
            for j in range(n):
                dx2 = (xcur[j] - xprev[j]) * (xprev[j] - xprevprev[j])
                gam = 0.7 if dx2 < 0 else (1.2 if dx2 > 0 else 1.0)
                sigma[j] *= gam
                if math.isfinite(ub[j]) and math.isfinite(lb[j]):
                    sigma[j] = min(sigma[j], 10 * (ub[j] - lb[j]))
                    sigma[j] = max(sigma[j], 0.01 * (ub[j] - lb[j]))
                sigma[j] = max(sigma[j], 0.0)
    return run.finish(x, minf, result)
