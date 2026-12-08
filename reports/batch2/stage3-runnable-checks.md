# Batch 2 — Stage 3 — Runnable checks

**Category: VERIFIED** for everything listed as run; boundaries stated
at the end. Scripts and full outputs: `checks/check_<name>_field.py` /
`.output.txt` for each of the five. The checks import **only the field
packages** — never the pristine clones — plus numpy as the arithmetic
stand-in where the library under test is not numpy itself.
numpy-field's checks are pure Python stdlib. Torch is not installed in
this sandbox and nothing was installed to change that. Coordinator
re-verified at rollup: all five output files end `RESULT: ALL PASS`.

**Batch total: 142/142 checks PASS.**

## accelerate-field — 18/18 PASS

Hand-computed payload sizes; save/load round-trips through landing and
digest-checked resolution; the placement map's units and class
boundaries (field_gpu / field_core / field_aux) recomputed
independently in the check; tied-payload grouping by digest; an
assertion that no `device` parameter exists anywhere in the API;
64-hex addresses; the cross-process persistence gate. No expectation
corrections. (One build-time fix on record: a token-scan false
positive — `mps` inside `json.dumps` — was rewritten away and the
checks re-run green on the final code.)

## numpy-field — 50/50 PASS

Pure stdlib. Hand-computed expectations throughout, including the
2×3 @ 3×2 matmul = [[58, 64], [139, 154]], axis-0/1 reductions,
scalar broadcast, shape-mismatch raising, reshape/transpose, indexing;
every FieldArray carries a 64-hex address with dispatch inside the
356; the cross-process persistence gate.

One failure on the first run, on the record: a path-depth bug in the
**check script itself** (batch 2 nests one level deeper than batch 1;
the script's sys.path inserts needed three `..`, in both the main and
child processes). The library code was right and unchanged; the script
was corrected and re-run — 50/50 PASS. Recorded in the script header,
the output header, and the summary.

## bitsandbytes-field — 31/31 PASS

Hand-computed expectations: dynamic-map indices (0/53/127/219/255) and
8-bit codes ([127, 219, 53, 255]) from the stock 256-entry codebook,
ported line for line; the round-trip error bound stated and justified
(absmax × 0.00703125 — half the map's widest spacing, 0.9/64); NF4
codes [7, 12, 0, 10] packing to bytes 0x7C 0x0A; FP4 exact round-trip
packing to 0x35 0xF0; quantized state intact after resolution by
64-hex address; dispatch within the 356; the cross-process
persistence gate.

One failure on the first run, on the record — this one was the
**code**: odd-length 4-bit quantization padded to whole blocks,
producing non-stock padding codes. Fixed to code per real block slice
in both the 8-bit and 4-bit paths; re-run — 31/31 PASS. Recorded in
the output header and the summary.

## diffusers-field — 21/21 PASS

Expected values hand-computed in the check from the schedulers'
documented equations, independently of the ported code: linear beta
schedule endpoints and midpoint; DDPM steps at t=0 and t=1 with
supplied variance noise; DDPM `add_noise`; DDIM steps at eta=0 and
eta=1 with supplied variance noise; FieldTensor landing/resolution
round-trip; the placement module landing and resolving named payloads
with no device parameter; 64-hex addresses; dispatch within the 356;
the persistence gate via a fresh subprocess. No corrections — all
expectations passed on the first run, recorded in the output header.

## opencv-field — 22/22 PASS

Hand-computed: BGR→grayscale blue/green/red = 29/150/76 and
white/black = 255/0 under the stock fixed-point formula
Y = (4899·R + 9617·G + 1868·B + 8192) >> 14; nearest-neighbour 2×
block structure; bilinear midpoint 138.75 → 139; threshold boundary
(== thresh → 0, thresh+1 → 255); Sobel Gx on a step edge =
[0, 1020, 1020, 0] per row, Gy = 0; add saturating at 255 and
subtract at 0; blur of a constant image returning the constant (3×3
and 5×5 fixed binomial kernels — the stated choice); blur impulse
response [[1,2,1],[2,4,2],[1,2,1]]; payload round-trip by address;
64-hex addresses; dispatch within the 356; the persistence gate via
subprocess. No corrections.

## Boundaries — NOT ESTABLISHABLE in this sandbox

- **Execution on Chris's field hardware / field computer**: no access
  exists from here. Nothing in these checks ran on his machine, his
  Field OS, or his field units. Arithmetic inside the ported ops was
  executed by numpy on this sandbox's CPU as a stand-in (pure Python
  stdlib for numpy-field), and the field address space's payload store
  is a local file standing in for field residence. The checks verify
  behaviour, addressing, dispatch assignment, and persistence — not
  field residence or field execution.
- **Interop with the real stock libraries**: not run — the pristine
  clones were never executed or imported, by design. Fidelity of the
  ported behaviour rests on hand-computed expectations from the stock
  documentation and formulas, as itemised above.
- The omitted pieces (README lists) are unrun by definition; nothing
  about them is claimed.
