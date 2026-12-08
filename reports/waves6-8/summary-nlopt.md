# Summary — NLopt field teardown (wave 8)

Source: `https://github.com/stevengj/nlopt` (shallow clone
`--depth 1` into `nlopt/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`846cfa555641872cfaa8050334abe7ed068e53c6`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `nlopt/` (working tree excl. `.git`) | 4,125,352 | 285 |
| Field build `nlopt-field/` | 54,361 | 4 |

Shrink factor: **75.9×** — stated plainly: much of the clone is not
algorithm code (a 1,027,517 B PDF user guide inside `direct/`,
343,208 B of docs, ~210 KB of language bindings), but the factor is
still earned the same way as the other waves: 42 of the 44 enum
entries' compiled implementations are not carried (the two largest
algorithm directories, `direct/` and `luksan/`, are 2.1 MB of
translated Fortran between them), the options-struct API machinery
is gone, and what remains is the dispatch table as data plus the
two ported algorithms, once each, on the shared layer.

## Headline finding

NLopt is the silicon-pattern catalogue's limiting case of **P5**:
the library *is* a registry — one 44-value enum indexing a switch
of compiled routines, with a second string-keyed registry inside
every options object, and recursion through the registry as a
feature (meta-algorithms create sub-optimizers from the same table;
MMA creates its dual optimizer from it too). The field build keeps
the table and drops the substrate: the table lands as data, two
entries resolve to live implementations, and the other 42 stand by
name, marked unported — including the rows stock's own name table
marks "(NOT COMPILED)".

The ported pair covers the brief's two shapes, both verified
against NLopt's own documented values:

- **Nelder-Mead** (derivative-free), faithful to `nldrmd.c`
  including its mid-construction incumbent update — on a quadratic
  bowl with hand minimum (1,−2), f=0.
- **MMA** (gradient-based, constrained), faithful to `mma.c` —
  on NLopt's tutorial problem it reaches the documented optimum
  sqrt(8/27) = 0.5443310539518… at (1/3, 8/27), and under the
  tutorial's documented stopval (sqrt(8/27)+1e-3) it stops in
  **10 evaluations — the exact count the tutorial doc records for
  stock MMA** (the full xtol_rel=1e-4 run takes 11).

## Replaced

- Enum → compiled switch (P5) → the table as a landed payload;
  names are payload content, the two ported entries carry the one
  implementation each.
- The mutable `nlopt_opt_s` options struct (P23/P6) → the run as a
  chain of landed records: one iterate payload per evaluation, a
  result payload, no in-place edits.
- The red-black simplex ordering tree → sorting a list (an ordering
  device, not math; named in the README).
- MMA's pluggable dual optimizer slot → projected gradient ascent
  on `dual_func`'s own exact gradient (named substitution; the
  dual is bound-constrained and concave, so the slot has a complete
  solver).

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The remaining 42 algorithms (DIRECT family 1,173,962 B, Luksan
suite 948,882 B, StoGO, BOBYQA, SLSQP, NEWUOA, COBYLA, Subplex,
CCSAQ, AGS, Praxis, CQuad, MLSL, ESCH, ISRES, AUGLAG, CRS — each
sized in the README); the SWIG/Octave/Fortran/C++ bindings
(~210 KB); the rest of the C API (options setters/getters,
deprecated entry points, man pages); the Sobol/MT19937/red-black
utilities; equality and vector-valued constraints; docs and tests.
Full list with sizes in `nlopt-field/README.md`.

## Checks — 44/44 PASS

`reports/waves6-8/checks/check_nlopt_field.py` — pure stdlib +
`nlopt_field` only (never the pristine clone). Covers the dispatch
table against hand counts from `nlopt.h` (44 entries; LD_MMA at
index 24, LN_NELDERMEAD at 28; 15 gradient / 21 derivative-free /
8 meta), Nelder-Mead against hand-computed values (bowl minimum
(1,−2)/0; the first three landed simplex iterates (0,0)/9,
(1,0)/8, (1,1)/18 — the third derived through stock's
mid-construction incumbent update; the bounded 1-D minimum at the
bound x=2, f=1; maxeval honoured exactly), the MMA dual against
hand algebra (dx = −2/(3+√5), gval and wval closed forms), MMA on
an unconstrained quadratic (hand minimum), **the documented
tutorial problem** (both constraints exactly 0 at the hand optimum
(1/3, 8/27); the port's minf within 2e-6 of sqrt(8/27), x within
1e-5, constraints satisfied; the documented stopval threshold
reached with STOPVAL_REACHED), live agreement, coherence 1.0 vs
the 0.5618 threshold, dispatch inside the 356 units, dynamic
addressing (identical problem, new address), the improvement
trace on the waveform (first bit 1, one bit per evaluation, no
zero phase, `phase_at(0)` refuses), and the **cross-process
persistence gate** (a child process resolves the tutorial result
and re-derives agreement and coherence).

Correction on the record: one, in the check script — the first run
failed check 16 because the check's hand derivation of the third
simplex point missed CHECK_EVAL updating the incumbent during
simplex construction in `nldrmd.c`; re-deriving from the C source
gives (1,1) with f=18, which is what the port produced. The
expectation was corrected to the properly hand-derived value and
the correction is recorded in the check docstring; no port code
changed and no other expectation moved.

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7.
- No new pattern: the dispatch table is filed as **P5** in its
  limiting form, the options struct as **P23/P6**, the Sobol
  direction-number table as **P15** — reported as instances with
  the argument in the teardown map, not inventions. The registry
  recursion (MMA's dual slot) is recorded there as an observation
  about P5's use, not a candidate.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 54,361 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-NLopt interop (no C library, no
`nlopt_opt` compatibility); no performance claim — checks run on
2-D problems whose optima are known exactly. Eval counts are
reported, not guaranteed: the tutorial stopval count matches
stock's documented 10, but the dual solver is a named substitution,
so counts can differ on other problems.
