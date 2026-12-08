"""@jit registration and grid launch — the runtime, field-converted.

Stock Triton's runtime (`python/triton/runtime/jit.py`, 46,964 B)
does three silicon-bound things around a kernel function: it
specializes the arguments (dtype / alignment / divisibility of each
pointer, per target), builds a cache key from the specialization +
the target's arch + `num_warps`/`num_stages`, and on a miss runs the
whole MLIR→PTX/HSACO pipeline and hands the cubin/HSACO to a driver
that dlopens libcuda/libamdhip64 and launches it on an SM grid.

The field runtime keeps only the portable contract:

* `@jit` registers a Python kernel function in a kernel registry.
* `kernel[grid](*args, **constexprs)` executes the function once per
  program id in the grid, in pure Python, over field payloads — the
  sandbox stand-in for field execution, named as such in the README.
* There is no specialization, no arch in any key, and no compiled
  artifact to cache: the same Python function is the kernel on every
  program. Dispatch is by payload address across the 356 field units
  (the shared layer), not by SM/warp topology (P10).
* `autotune` becomes a registry note, not arch probing: the configs
  are recorded, landed in the field address space as a note payload,
  and the first config supplies the constexprs. No timing runs, no
  host interrogation (P3) — the constitution is declared, not probed.
"""

from __future__ import annotations

import itertools
import json

from .field_layer import default_space
from .language import _set_context

KERNEL_REGISTRY: dict[str, "Kernel"] = {}


def _normalize_grid(grid):
    if callable(grid):
        grid = grid({})
    if isinstance(grid, int):
        grid = (grid,)
    grid = tuple(int(d) for d in grid)
    if not 1 <= len(grid) <= 3:
        raise ValueError(f"grid must have 1 to 3 dimensions, got {grid!r}")
    if any(d <= 0 for d in grid):
        raise ValueError(f"grid dimensions must be positive, got {grid!r}")
    return grid


class Kernel:
    """A registered kernel: a Python function plus its launch machinery."""

    def __init__(self, fn):
        self.fn = fn
        self.__name__ = fn.__name__
        self.__doc__ = fn.__doc__
        KERNEL_REGISTRY[fn.__name__] = self

    def __getitem__(self, grid):
        grid = _normalize_grid(grid)

        def launcher(*args, **kwargs):
            return self._launch(grid, args, kwargs)

        return launcher

    def _launch(self, grid, args, kwargs):
        pids = list(itertools.product(*[range(d) for d in grid]))
        for pid in pids:
            _set_context(pid, grid)
            self.fn(*args, **kwargs)
        _set_context((0, 0, 0), (1, 1, 1))
        return {"grid": grid, "programs": len(pids)}

    def __call__(self, *args, **kwargs):
        raise TypeError(
            "a @jit kernel is launched with kernel[grid](...), not called directly"
        )

    def dispatch_units(self, *payloads):
        """Field dispatch of the kernel's payload arguments, by address."""
        return [p.dispatch_unit() for p in payloads]


def jit(fn=None, **_options):
    """Register a Python function as a field kernel (stock: @triton.jit)."""
    if fn is None:
        return lambda f: Kernel(f)
    return Kernel(fn)


class AutotunedKernel:
    """Stock autotuning, converted: a registry note, not arch probing.

    Stock `triton.autotune` benchmarks every config on the actual GPU
    (timing runs per SM generation, keyed re-benchmarks when a `key`
    argument changes) and caches the winner per target. Here the
    configs are recorded once, landed as a note payload in the field
    address space, and the first config's constexprs are used for
    every launch. The note address is kept on the kernel so the
    record persists across processes like every other landing.
    """

    def __init__(self, fn, configs, key=None):
        if not configs:
            raise ValueError("autotune needs at least one config")
        self.configs = [dict(c) for c in configs]
        self.key = list(key) if key else []
        self.kernel = fn if isinstance(fn, Kernel) else Kernel(fn)
        self.__name__ = self.kernel.__name__
        note = json.dumps(
            {
                "kernel": self.__name__,
                "configs": self.configs,
                "key": self.key,
                "chosen": 0,
                "note": "registry note, not arch probing: first config supplies "
                        "the constexprs; no timing runs were made",
            },
            sort_keys=True,
        ).encode("utf-8")
        self.registry_note_address = default_space().land(
            f"autotune-note:{self.__name__}", note
        )

    def __getitem__(self, grid):
        chosen = self.configs[0]

        def launcher(*args, **kwargs):
            merged = dict(chosen)
            merged.update(kwargs)
            return self.kernel[grid](*args, **merged)

        return launcher


def autotune(configs, key=None):
    """Decorator factory mirroring triton.autotune's spelling."""

    def wrap(fn):
        return AutotunedKernel(fn, configs, key=key)

    return wrap


def registry_note(address, space=None):
    """Resolve an autotune registry note back from the field space."""
    sp = space if space is not None else default_space()
    return json.loads(sp.resolve(address).decode("utf-8"))
