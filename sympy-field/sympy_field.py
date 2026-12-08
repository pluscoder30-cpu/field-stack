"""SymPy's symbolic kernel, field-converted — a working slice, for real.

Stock SymPy is pure Python, so there is almost no compiled silicon
in the clone to strip. What binds it to the silicon model is subtler,
and it lives in `sympy/core/`:

* **Identity is cache residence.** A `Basic` object's identity is its
  structure in principle — `Basic.__hash__` is
  `hash((type name,) + _hashable_content())` and `__eq__` compares
  `_hashable_content()` (basic.py lines 346-361, 521-552) — but in
  practice the canonical constructors (`Add.flatten`, `Mul.flatten`,
  `Pow.__new__`, ...) are wrapped in `@cacheit` (add.py:464, mul.py:806,
  ...), an `lru_cache` over the constructor (core/cache.py), so two
  constructions of the same expression return the *same object from a
  stored in-memory cache table*. Equal expressions are one object
  because the cache table says so; clear the cache and the identity
  has to be rebuilt. The cache is a stored-static table (catalogue
  P15's shape) doing identity work.
* **The expression lives at a memory address.** `copy()` docstring in
  basic.py: `expr.copy() is expr` is False while
  `expr.copy().args[0] is expr.args[0]` is True — sameness is tracked
  by object identity (`is`, i.e. memory address) through the tree.
* **Zero is a working state value.** `S.Zero` is a singleton object
  in the ordering_of_classes (basic.py:60) — the exact resting state
  the field model does not have.

This field version keeps SymPy's own stated principle — *an
expression's identity is its structure* — and removes the cache
table and the memory address from the identity:

* Every expression is an immutable node whose **structural key** is a
  nested tuple of its class and its children's keys (the direct
  analogue of `_hashable_content()`). Equality and hashing are by
  that key, full stop. A construction cache (the analogue of
  `cacheit`) is kept, but it is a convenience only: after
  `clear_cache()`, a rebuilt expression is a different Python object
  that is still *the same expression* — equal, same hash, same
  structural hash — because identity never lived in the cache.
* In the field kernel, an expression lands as a **phase-space
  record**: the payload is its canonical structural encoding, the
  record carries its wave-carrier shape, and its pre-order node-kind
  trace rides the dynamic binary waveform. The expression's identity
  in the space is the sha256 of its canonical encoding — a function
  of its structure alone. The dynamic 256-bit landing address is
  where that landing sits, never what the expression *is*: the same
  expression landed twice gets two addresses and one identity.
* Exact rational arithmetic underneath everything: coefficients are
  `fractions.Fraction`, never floats (stock `Rational`/`Integer`,
  numbers.py:1212/1797, over its ground types).

Ported for real (the kernel slice named in the brief):

* **Expression construction + canonical ordering** — `Num` (exact
  rational), `Symbol`, `Add`, `Mul`, `Pow`, elementary `Func`
  (sin/cos/tan/exp/log), with SymPy's automatic evaluation rules for
  this slice: flattening, like-term collection, coefficient
  extraction, exponent collection, exact rational powers of
  rationals when the root is exact, distribution of numeric powers
  over products. Canonical arg order is by a `sort_key` ported from
  `Expr.sort_key` (core/expr.py:187-220) with the stock class keys
  (Number (1,0), Atom (2,0), Mul (3,0), Add (3,1), Pow (3,2),
  Function (4, index, name) — numbers.py:485, basic.py:2433,
  mul.py:772, add.py:445, power.py:253, function.py:554).
* **Differentiation** — sum/product/power/chain rules and the
  elementary derivatives, over the canonical forms.
* **Integration (a slice)** — termwise: powers of the variable,
  powers of a linear form, sin/cos/exp/log of the variable or a
  linear form, constant factors carried through. (The full Risch
  machinery is omitted by name — see README.)
* **Series** — Taylor coefficients by repeated differentiation and
  exact evaluation at the centre.
* **Simplification (a slice)** — `expand` (binomial/distributive)
  and `simplify`: constructor canonicalisation plus the
  sin^2 + cos^2 = 1 identity over a common argument.

A note on zero, stated plainly: the field layer's no-zero governs
*states* — phases, steps, epochs. A symbolic 0 is mathematical
*content* (the derivative of a constant is 0), carried inside
payloads like any other value; it is never a landing state.

Everything else in SymPy — the solvers' full census, the Risch
integrator, polys, matrices, plotting, the physics packages, and
the rest of the 47 top-level subpackages — is omitted BY NAME in
the README, with sizes.
"""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction

from field_layer import default_space, waveform_bits

# ---------------------------------------------------------------------------
# Structural identity: the key IS the expression (cf. _hashable_content)
# ---------------------------------------------------------------------------

_INTERN: dict = {}


def clear_cache() -> None:
    """Drop the construction cache (the analogue of SymPy's
    `clear_cache`). Identity survives this: it is structural, not
    cache residence."""
    _INTERN.clear()


def _intern(key, obj):
    hit = _INTERN.get(key)
    if hit is not None:
        return hit
    _INTERN[key] = obj
    return obj


class Expr:
    """An immutable symbolic node. Equality and hash are by the
    structural key alone — never by memory address."""

    __slots__ = ("_key",)

    def _set_key(self, key):
        object.__setattr__(self, "_key", key)

    def __setattr__(self, name, value):
        raise AttributeError("expressions are immutable")

    @property
    def key(self):
        return self._key

    def __eq__(self, other):
        return isinstance(other, Expr) and self._key == other._key

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash(self._key)

    # operator sugar, routed through the canonical constructors
    def __add__(self, other):
        return add(self, sympify(other))

    def __radd__(self, other):
        return add(sympify(other), self)

    def __sub__(self, other):
        return add(self, mul(NEG_ONE, sympify(other)))

    def __rsub__(self, other):
        return add(sympify(other), mul(NEG_ONE, self))

    def __mul__(self, other):
        return mul(self, sympify(other))

    def __rmul__(self, other):
        return mul(sympify(other), self)

    def __truediv__(self, other):
        return mul(self, pow_(sympify(other), NEG_ONE))

    def __rtruediv__(self, other):
        return mul(sympify(other), pow_(self, NEG_ONE))

    def __pow__(self, other):
        return pow_(self, sympify(other))

    def __rpow__(self, other):
        return pow_(sympify(other), self)

    def __neg__(self):
        return mul(NEG_ONE, self)

    def args(self):
        raise NotImplementedError


class Num(Expr):
    """An exact rational number (stock Integer/Rational over Fraction)."""

    __slots__ = ("value",)

    def __init__(self, value):
        v = Fraction(value)
        object.__setattr__(self, "value", v)
        self._set_key(("Num", v.numerator, v.denominator))

    def args(self):
        return ()

    def __repr__(self):
        v = self.value
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"


class Symbol(Expr):
    __slots__ = ("name",)

    def __init__(self, name):
        object.__setattr__(self, "name", str(name))
        self._set_key(("Symbol", self.name))

    def args(self):
        return ()

    def __repr__(self):
        return self.name


class Add(Expr):
    """Canonical sum: args are the terms, ascending by sort_key,
    like terms already combined, no zero terms, at most one Num."""

    __slots__ = ("terms",)

    def __init__(self, terms):
        object.__setattr__(self, "terms", tuple(terms))
        self._set_key(("Add", tuple(t.key for t in self.terms)))

    def args(self):
        return self.terms

    def __repr__(self):
        # SymPy prints Add terms in reverse canonical order.
        return " + ".join(repr(t) for t in reversed(self.terms)).replace("+ -", "- ")


class Mul(Expr):
    """Canonical product: args are (Num coefficient if != 1, factors
    ascending by sort_key), exponents already collected."""

    __slots__ = ("factors",)

    def __init__(self, factors):
        object.__setattr__(self, "factors", tuple(factors))
        self._set_key(("Mul", tuple(f.key for f in self.factors)))

    def args(self):
        return self.factors

    def __repr__(self):
        return "*".join(repr(f) for f in self.factors)


class Pow(Expr):
    __slots__ = ("base", "exp")

    def __init__(self, base, exp):
        object.__setattr__(self, "base", base)
        object.__setattr__(self, "exp", exp)
        self._set_key(("Pow", base.key, exp.key))

    def args(self):
        return (self.base, self.exp)

    def __repr__(self):
        return f"({self.base!r})**({self.exp!r})"


_FUNC_INDEX = {"exp": 10, "log": 11, "sin": 20, "cos": 21, "tan": 22}


class Func(Expr):
    """An elementary function application: sin/cos/tan/exp/log."""

    __slots__ = ("name", "arg")

    def __init__(self, name, arg):
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "arg", arg)
        self._set_key(("Func", name, arg.key))

    def args(self):
        return (self.arg,)

    def __repr__(self):
        return f"{self.name}({self.arg!r})"


ZERO = Num(0)
ONE = Num(1)
NEG_ONE = Num(-1)
HALF = Num(Fraction(1, 2))


def sympify(v):
    if isinstance(v, Expr):
        return v
    if isinstance(v, (int, Fraction)):
        return Num(v)
    raise TypeError(f"cannot sympify {v!r}")


def symbol(name):
    return _intern(("Symbol", str(name)), Symbol(name))


# ---------------------------------------------------------------------------
# Canonical ordering — Expr.sort_key, ported (core/expr.py:187-220)
# ---------------------------------------------------------------------------

def _class_key(e):
    if isinstance(e, Num):
        return (1, 0, "Number")
    if isinstance(e, Symbol):
        return (2, 0, "Symbol")
    if isinstance(e, Mul):
        return (3, 0, "Mul")
    if isinstance(e, Add):
        return (3, 1, "Add")
    if isinstance(e, Pow):
        return (3, 2, "Pow")
    if isinstance(e, Func):
        return (4, _FUNC_INDEX.get(e.name, 10000), e.name)
    return (5, 0, type(e).__name__)


def coeff_rest(e):
    """(Fraction coefficient, rest) — stock as_coeff_Mul, sliced."""
    if isinstance(e, Num):
        return e.value, None
    if isinstance(e, Mul):
        coeff = Fraction(1)
        rest = []
        for f in e.factors:
            if isinstance(f, Num):
                coeff *= f.value
            else:
                rest.append(f)
        if not rest:
            return coeff, None
        return coeff, (rest[0] if len(rest) == 1 else Mul(rest))
    return Fraction(1), e


def sort_key(e):
    """Port of Expr.sort_key: (class_key of the core, (len, arg keys),
    exponent sort_key, coefficient). For a Pow the core is its base —
    that is why sqrt(x) sorts before x in stock SymPy."""
    if isinstance(e, Num):
        return ((1, 0, "Number"), (0, ()), (), e.value)
    coeff, rest = coeff_rest(e)
    if isinstance(rest, Pow):
        core, exp_e = rest.base, rest.exp
    else:
        core, exp_e = rest, ONE
    if isinstance(core, (Num, Symbol)):
        args_key = (1, (str(core.value if isinstance(core, Num) else core.name),))
    else:
        a = core.args()
        args_key = (len(a), tuple(sort_key(x) for x in a))
    return (_class_key(core), args_key, sort_key(exp_e), coeff)


# ---------------------------------------------------------------------------
# Canonical constructors (the cacheit-wrapped flatten layer, ported)
# ---------------------------------------------------------------------------

def add(*es):
    const = Fraction(0)
    by_rest: dict = {}
    order: list = []

    def feed(e):
        nonlocal const
        if isinstance(e, Num):
            const += e.value
            return
        if isinstance(e, Add):
            for t in e.terms:
                feed(t)
            return
        c, rest = coeff_rest(e)
        if rest is None:
            const += c
            return
        if rest.key not in by_rest:
            by_rest[rest.key] = [Fraction(0), rest]
            order.append(rest.key)
        by_rest[rest.key][0] += c

    for e in es:
        feed(sympify(e))
    terms = []
    for k in order:
        c, rest = by_rest[k]
        if c == 0:
            continue
        terms.append(rest if c == 1 else _mul_raw(Num(c), rest))
    if const != 0:
        terms.append(Num(const))
    if not terms:
        return ZERO
    if len(terms) == 1:
        return terms[0]
    terms.sort(key=sort_key)
    return _intern(("Add", tuple(t.key for t in terms)), Add(terms))


def _mul_raw(coeff_num, rest):
    """Mul with an explicit Num coefficient, no re-flattening."""
    if isinstance(rest, Mul):
        factors = [coeff_num] + [f for f in rest.factors if not isinstance(f, Num)]
    else:
        factors = [coeff_num, rest]
    factors.sort(key=sort_key)
    return _intern(("Mul", tuple(f.key for f in factors)), Mul(factors))


def mul(*es):
    coeff = Fraction(1)
    exp_by_base: dict = {}
    order: list = []

    def feed(e):
        nonlocal coeff
        if isinstance(e, Num):
            coeff *= e.value
            return
        if isinstance(e, Mul):
            for f in e.factors:
                feed(f)
            return
        if isinstance(e, Pow):
            base, ex = e.base, e.exp
        else:
            base, ex = e, ONE
        if base.key not in exp_by_base:
            exp_by_base[base.key] = [ZERO, base]
            order.append(base.key)
        cur = exp_by_base[base.key][0]
        exp_by_base[base.key][0] = add(cur, ex) if not (cur is ZERO) else ex

    for e in es:
        feed(sympify(e))
    if coeff == 0:
        return ZERO
    factors = []
    for k in order:
        ex, base = exp_by_base[k]
        if isinstance(ex, Num) and ex.value == 0:
            continue
        factors.append(base if (isinstance(ex, Num) and ex.value == 1) else pow_(base, ex))
    if not factors:
        return Num(coeff)
    if coeff == 1 and len(factors) == 1:
        return factors[0]
    allf = ([Num(coeff)] if coeff != 1 else []) + factors
    allf.sort(key=sort_key)
    return _intern(("Mul", tuple(f.key for f in allf)), Mul(allf))


def _int_nth_root(n: int, q: int):
    """Exact q-th root of integer n, or None."""
    if n < 0:
        if q % 2 == 0:
            return None
        r = _int_nth_root(-n, q)
        return -r if r is not None else None
    if n in (0, 1):
        return n
    r = round(n ** (1.0 / q))
    for cand in (r - 1, r, r + 1):
        if cand >= 0 and cand ** q == n:
            return cand
    return None


def pow_(base, ex):
    base, ex = sympify(base), sympify(ex)
    if isinstance(ex, Num):
        if ex.value == 0:
            return ONE
        if ex.value == 1:
            return base
        if isinstance(base, Num):
            if base.value == 1:
                return ONE
            if base.value == 0:
                return ZERO if ex.value > 0 else _pow_raw(base, ex)
            if ex.value.denominator == 1:
                return Num(base.value ** ex.value.numerator)
            p, q = ex.value.numerator, ex.value.denominator
            rn = _int_nth_root(base.value.numerator, q)
            rd = _int_nth_root(base.value.denominator, q)
            if rn is not None and rd is not None:
                return Num(Fraction(rn, rd) ** p)
            return _pow_raw(base, ex)
        if isinstance(base, Pow) and isinstance(base.exp, Num):
            return pow_(base.base, mul(base.exp, ex))
        if isinstance(base, Mul):
            return mul(*[pow_(f, ex) for f in base.factors])
    if isinstance(base, Num) and base.value == 1:
        return ONE
    return _pow_raw(base, ex)


def _pow_raw(base, ex):
    return _intern(("Pow", base.key, ex.key), Pow(base, ex))


def func(name, arg):
    arg = sympify(arg)
    if name not in _FUNC_INDEX:
        raise ValueError(f"function {name!r} is outside the ported slice")
    if isinstance(arg, Num):
        if name == "sin" and arg.value == 0:
            return ZERO
        if name == "cos" and arg.value == 0:
            return ONE
        if name == "exp" and arg.value == 0:
            return ONE
        if name == "log" and arg.value == 1:
            return ZERO
        if name == "tan" and arg.value == 0:
            return ZERO
    return _intern(("Func", name, arg.key), Func(name, arg))


def sin(a):
    return func("sin", a)


def cos(a):
    return func("cos", a)


def tan(a):
    return func("tan", a)


def exp(a):
    return func("exp", a)


def log(a):
    return func("log", a)


def sqrt(a):
    return pow_(sympify(a), HALF)


# ---------------------------------------------------------------------------
# Substitution and exact evaluation at a point
# ---------------------------------------------------------------------------

def subs(e, var, value):
    value = sympify(value)
    if e is var or (isinstance(e, Symbol) and isinstance(var, Symbol) and e.name == var.name):
        return value
    if isinstance(e, (Num, Symbol)):
        return e
    if isinstance(e, Add):
        return add(*[subs(t, var, value) for t in e.terms])
    if isinstance(e, Mul):
        return mul(*[subs(f, var, value) for f in e.factors])
    if isinstance(e, Pow):
        return pow_(subs(e.base, var, value), subs(e.exp, var, value))
    if isinstance(e, Func):
        return func(e.name, subs(e.arg, var, value))
    raise TypeError(f"subs: unknown node {e!r}")


# ---------------------------------------------------------------------------
# Differentiation — the rules, over the canonical forms
# ---------------------------------------------------------------------------

def diff(e, var):
    if isinstance(e, Num):
        return ZERO
    if isinstance(e, Symbol):
        return ONE if e.name == var.name else ZERO
    if isinstance(e, Add):
        return add(*[diff(t, var) for t in e.terms])
    if isinstance(e, Mul):
        terms = []
        fs = e.factors
        for i, f in enumerate(fs):
            d = diff(f, var)
            if isinstance(d, Num) and d.value == 0:
                continue
            terms.append(mul(*[d] + [g for j, g in enumerate(fs) if j != i]))
        return add(*terms)
    if isinstance(e, Pow):
        b, ex = e.base, e.exp
        if isinstance(ex, Num):
            return mul(ex, pow_(b, add(ex, NEG_ONE)), diff(b, var))
        if isinstance(b, Num):
            return mul(e, log(b), diff(ex, var))
        return mul(e, diff(mul(ex, log(b)), var))
    if isinstance(e, Func):
        u, du = e.arg, diff(e.arg, var)
        if e.name == "sin":
            return mul(cos(u), du)
        if e.name == "cos":
            return mul(NEG_ONE, sin(u), du)
        if e.name == "tan":
            return mul(add(ONE, pow_(tan(u), Num(2))), du)
        if e.name == "exp":
            return mul(exp(u), du)
        if e.name == "log":
            return mul(du, pow_(u, NEG_ONE))
    raise TypeError(f"diff: unknown node {e!r}")


# ---------------------------------------------------------------------------
# Integration — the ported slice (termwise; Risch omitted by name)
# ---------------------------------------------------------------------------

def _linear(e, var):
    """(a, b) if e == a*var + b with a, b free of var, else None."""
    c, rest = coeff_rest(e)
    if rest is not None and isinstance(rest, Symbol) and rest.name == var.name:
        return c, Fraction(0)
    if isinstance(e, Add):
        a = b = None
        for t in e.terms:
            tc, trest = coeff_rest(t)
            if trest is not None and isinstance(trest, Symbol) and trest.name == var.name:
                a = tc
            elif not _depends(t, var):
                b = tc if trest is None else None
                if trest is not None:
                    # a var-free non-numeric term: b is the term itself
                    b = ("expr", t)
            else:
                return None
        if a is None:
            return None
        if b is None:
            b = Fraction(0)
        return a, b
    return None


def _depends(e, var):
    if isinstance(e, Num):
        return False
    if isinstance(e, Symbol):
        return e.name == var.name
    return any(_depends(a, var) for a in e.args())


def integrate(e, var):
    if isinstance(e, Num):
        return mul(e, var)
    if isinstance(e, Symbol):
        if e.name == var.name:
            return mul(HALF, pow_(var, Num(2)))
        return mul(e, var)
    if isinstance(e, Add):
        return add(*[integrate(t, var) for t in e.terms])
    if isinstance(e, Mul):
        coeff, rest = coeff_rest(e)
        if rest is None:
            return mul(e, var)
        # split factors into var-free (constant) and var-dependent parts
        const_factors, dep_factors = [], []
        for f in e.factors:
            if isinstance(f, Num):
                continue
            (dep_factors if _depends(f, var) else const_factors).append(f)
        if len(dep_factors) == 1 and len(e.factors) - (1 if any(isinstance(f, Num) for f in e.factors) else 0) == len(const_factors) + 1:
            inner = integrate(dep_factors[0], var)
            return mul(Num(coeff), *const_factors, inner)
        raise ValueError(f"integrate: product outside the ported slice: {e!r}")
    if isinstance(e, Pow):
        lin = _linear(e.base, var)
        if lin is not None and isinstance(e.exp, Num):
            a, b = lin
            if e.exp.value == -1:
                return mul(Num(Fraction(1, 1) / a), log(e.base))
            newexp = add(e.exp, ONE)
            return mul(Num(Fraction(1, 1) / (a * newexp.value)), pow_(e.base, newexp))
        raise ValueError(f"integrate: power outside the ported slice: {e!r}")
    if isinstance(e, Func):
        lin = _linear(e.arg, var)
        if lin is None:
            raise ValueError(f"integrate: function argument outside the ported slice: {e!r}")
        a, _b = lin
        inv_a = Num(Fraction(1, 1) / a)
        if e.name == "sin":
            return mul(NEG_ONE, inv_a, cos(e.arg))
        if e.name == "cos":
            return mul(inv_a, sin(e.arg))
        if e.name == "exp":
            return mul(inv_a, exp(e.arg))
        if e.name == "log" and isinstance(e.arg, Symbol):
            return add(mul(e.arg, log(e.arg)), mul(NEG_ONE, e.arg))
        raise ValueError(f"integrate: function outside the ported slice: {e!r}")
    raise TypeError(f"integrate: unknown node {e!r}")


# ---------------------------------------------------------------------------
# Series — Taylor coefficients by repeated differentiation (hand route)
# ---------------------------------------------------------------------------

def series_coeffs(e, var, n, centre=ZERO):
    """[c_0, ..., c_{n-1}] with e = sum c_k (var-centre)^k + O((var-centre)^n),
    each c_k = e^{(k)}(centre) / k! evaluated exactly."""
    coeffs = []
    cur = e
    fact = 1
    for k in range(n):
        if k > 0:
            cur = diff(cur, var)
            fact *= k
        val = subs(cur, var, centre)
        if not isinstance(val, Num):
            raise ValueError(f"series: term {k} does not evaluate exactly: {val!r}")
        coeffs.append(val.value / fact)
    return coeffs


def series(e, var, n, centre=ZERO):
    coeffs = series_coeffs(e, var, n, centre)
    h = var if (isinstance(centre, Num) and centre.value == 0) else add(var, mul(NEG_ONE, centre))
    return add(*[mul(Num(c), pow_(h, Num(k))) for k, c in enumerate(coeffs) if c != 0])


def coeff_of(e, var, k):
    """The exact coefficient of var**k in a polynomial-form expression."""
    target = pow_(var, Num(k)) if k > 0 else None
    total = Fraction(0)
    terms = e.terms if isinstance(e, Add) else (e,)
    for t in terms:
        c, rest = coeff_rest(t)
        if k == 0 and rest is None:
            total += c
        elif k > 0 and rest is not None and rest == target:
            total += c
        elif k == 1 and rest is not None and isinstance(rest, Symbol) and rest.name == var.name:
            total += c
    return total


# ---------------------------------------------------------------------------
# expand / simplify — the ported slice
# ---------------------------------------------------------------------------

def expand(e):
    if isinstance(e, Pow) and isinstance(e.exp, Num) and e.exp.value.denominator == 1 and e.exp.value > 0:
        n = e.exp.value.numerator
        if isinstance(e.base, Add):
            # Distribute term-by-term. (Multiplying whole Add factors
            # would re-canonicalise to the same Pow — mul((x+1),(x+1))
            # IS (x+1)**2 — and expand would loop on its own output.)
            result_terms = [ONE]
            for _ in range(n):
                result_terms = [expand(mul(t, term))
                                  for t in result_terms for term in e.base.terms]
            return add(*result_terms)
        return pow_(expand(e.base), e.exp)
    if isinstance(e, Mul):
        # distribute over any Add factor
        for i, f in enumerate(e.factors):
            if isinstance(f, Add):
                others = [g for j, g in enumerate(e.factors) if j != i]
                return expand(add(*[mul(*others, t) for t in f.terms]))
        return mul(*[expand(f) for f in e.factors])
    if isinstance(e, Add):
        return add(*[expand(t) for t in e.terms])
    if isinstance(e, Func):
        return func(e.name, expand(e.arg))
    return e


def simplify(e):
    """The slice: expand, then the sin^2+cos^2 identity over a common
    argument, then constructor canonicalisation (which folds exact
    rationals and collects like terms)."""
    e = expand(e)
    if isinstance(e, Add):
        terms = list(e.terms)
        used = [False] * len(terms)
        out_const = Fraction(0)
        for i, t in enumerate(terms):
            if used[i]:
                continue
            ci, ri = coeff_rest(t)
            if isinstance(ri, Pow) and isinstance(ri.exp, Num) and ri.exp.value == 2 \
                    and isinstance(ri.base, Func) and ri.base.name == "sin":
                for j, u in enumerate(terms):
                    if used[j] or j == i:
                        continue
                    cj, rj = coeff_rest(u)
                    if cj == ci and isinstance(rj, Pow) and isinstance(rj.exp, Num) \
                            and rj.exp.value == 2 and isinstance(rj.base, Func) \
                            and rj.base.name == "cos" and rj.base.arg == ri.base.arg:
                        used[i] = used[j] = True
                        out_const += ci
                        break
        rest_terms = [t for i, t in enumerate(terms) if not used[i]]
        if out_const:
            rest_terms.append(Num(out_const))
        if len(rest_terms) != len(terms):
            return add(*rest_terms)
    return e


# ---------------------------------------------------------------------------
# Canonical structural encoding (the phase-space record's payload)
# ---------------------------------------------------------------------------

def to_json_obj(e):
    if isinstance(e, Num):
        return {"t": "num", "v": f"{e.value.numerator}/{e.value.denominator}"}
    if isinstance(e, Symbol):
        return {"t": "sym", "name": e.name}
    if isinstance(e, Add):
        return {"t": "add", "args": [to_json_obj(t) for t in e.terms]}
    if isinstance(e, Mul):
        return {"t": "mul", "args": [to_json_obj(f) for f in e.factors]}
    if isinstance(e, Pow):
        return {"t": "pow", "args": [to_json_obj(e.base), to_json_obj(e.exp)]}
    if isinstance(e, Func):
        return {"t": "func", "name": e.name, "args": [to_json_obj(e.arg)]}
    raise TypeError(f"encode: unknown node {e!r}")


def from_json_obj(o):
    t = o["t"]
    if t == "num":
        n, d = o["v"].split("/")
        return Num(Fraction(int(n), int(d)))
    if t == "sym":
        return symbol(o["name"])
    if t == "add":
        return add(*[from_json_obj(a) for a in o["args"]])
    if t == "mul":
        return mul(*[from_json_obj(a) for a in o["args"]])
    if t == "pow":
        return pow_(from_json_obj(o["args"][0]), from_json_obj(o["args"][1]))
    if t == "func":
        return func(o["name"], from_json_obj(o["args"][0]))
    raise ValueError(f"decode: unknown tag {t!r}")


def canonical_bytes(e) -> bytes:
    return json.dumps(to_json_obj(e), sort_keys=True, separators=(",", ":")).encode("utf-8")


def structural_hash(e) -> str:
    """The expression's identity in the space: sha256 of its canonical
    structural encoding. A function of structure alone — not of any
    landing, cache, or memory address."""
    return hashlib.sha256(canonical_bytes(e)).hexdigest()


def trace_bits(e):
    """Pre-order node-kind trace: 1 for Func/Pow nodes, 0 otherwise.
    This binary state rides the dynamic binary waveform in the record."""
    bits = [1 if isinstance(e, (Func, Pow)) else 0]
    for a in e.args():
        bits.extend(trace_bits(a))
    return bits


# ---------------------------------------------------------------------------
# The field kernel: expressions as phase-space records
# ---------------------------------------------------------------------------

class FieldKernel:
    """Lands expressions in the field address space as phase-space
    records and resolves them back. The kernel object holds only
    addresses; every expression it returns is rebuilt from the
    resolved payload through the canonical constructors."""

    def __init__(self, space_obj=None):
        self.space = space_obj if space_obj is not None else default_space()

    def land_expr(self, e, name="expr"):
        wave = self.space.land_waveform(f"{name}:trace", trace_bits(e))
        record = {"type": "expr_record", "expr": to_json_obj(e),
                  "structural_hash": structural_hash(e), "trace_waveform": wave}
        return self.space.land(name, json.dumps(record, sort_keys=True).encode("utf-8"))

    def resolve_expr(self, address):
        record = json.loads(self.space.resolve(address).decode("utf-8"))
        if record.get("type") != "expr_record":
            raise ValueError("address does not resolve to an expression record")
        e = from_json_obj(record["expr"])
        if structural_hash(e) != record["structural_hash"]:
            raise ValueError("resolved expression's structure disagrees with its record")
        phases = json.loads(self.space.resolve(record["trace_waveform"]).decode("utf-8"))
        if waveform_bits(phases) != trace_bits(e):
            raise ValueError("resolved expression's waveform trace disagrees with its record")
        return e

    def trace_address(self, address):
        record = json.loads(self.space.resolve(address).decode("utf-8"))
        return record["trace_waveform"]
