"""NLopt — field conversion (wave 8).

Ports NLopt's core computational surface onto the v2 field layer:
the 44-entry algorithm dispatch table as data, Nelder-Mead
(derivative-free) and MMA (gradient-based, constrained) ported for
real from the pristine clone's C sources, with every evaluation
landed as a payload in the one holographic address space.
"""

from .core import ALGORITHMS, PORTED, algorithm_table, mma, nelder_mead

__all__ = ["ALGORITHMS", "PORTED", "algorithm_table", "mma", "nelder_mead"]
