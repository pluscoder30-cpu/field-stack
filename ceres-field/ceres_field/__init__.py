"""Ceres Solver, field-converted — the Levenberg-Marquardt core over landed records.

Stock Ceres is a large C++ nonlinear least-squares library whose
Problem is an in-memory object graph of residual blocks and parameter
pointers, whose linear algebra rides Eigen / SuiteSparse / CUDA
behind solver-type registries, and whose state lives in host RAM.
This field version ports the LM core — residual blocks as landed
records, analytic residuals + Jacobians, the upstream Huber/Cauchy
loss formulas, the damped normal-equation step, and a Schur
complement solve — once, in pure Python stdlib, over Chris Ayotte's
field layer v2. See field_layer.py for the physics and the package
README for what is replaced and what is omitted by name (the full
solver census, the manifold/autodiff machinery beyond this slice,
the sparse/CUDA linear solvers, covariance, and more).
"""

from .core import (
    MODELS,
    FieldProblem,
    cost_of,
    decode_history,
    loss_evaluate,
    normal_equations,
    residual_and_jacobian,
    schur_solve,
    solve_dense,
    solve_lm,
)
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "MODELS",
    "FieldProblem",
    "solve_lm",
    "residual_and_jacobian",
    "loss_evaluate",
    "cost_of",
    "normal_equations",
    "solve_dense",
    "schur_solve",
    "decode_history",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
