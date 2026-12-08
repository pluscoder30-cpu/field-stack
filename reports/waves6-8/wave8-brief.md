# Wave 8 — Shared Child Brief (field-stack teardown programme)

You are one child converting ONE item of Wave 8. Follow this brief exactly; your spawn message names your item, its upstream, and any item-specific scope.

## Standing authorization & method (non-negotiable)

- Chris Ayotte's recorded authorization: 2026-12-07 18:23 MST programme go for waves 6–8 (plus Dec 7 12:27 tree-wide, 16:42 programme go). Work is READ-ONLY on the pristine tree: text reads, listings, counts only. **Never execute, import, or build anything from the pristine clone.** If an execution-risk notice fires on clone results, note it in your summary's process notes and proceed read-only, as waves 1–7 did.
- Clone the canonical upstream into `~/workspace/field-stack-teardown/<slug>/`. Record the HEAD (read `.git/HEAD` and its ref file; do not run git commands inside the tree if avoidable — if you must, say so in process notes). For tarball-route items, record the exact source and version instead.
- Measure BEFORE first: total bytes and file count of the pristine tree **excluding `.git`**. These numbers go in your summary and README.
- Field build goes in `~/workspace/field-stack-teardown/<slug>-field/` and contains:
  1. `field_layer.py` — copied **verbatim** from `~/workspace/field-stack-teardown/field-layer-v2/field_layer.py`; verify md5 `29458ebe5af20dee81f8d09396ff1ad3` and state it.
  2. One field-build module (`<slug>_field.py` or the established naming) that ports the item's core computational surface **for real** on the v2 layer: payloads land at 256-bit dynamic addresses, no zero state, dynamic binary waveform, phase-space records, wave-carrier shapes, coherence quantity vs the 0.5618 threshold, 356-unit dispatch where relevant.
  3. `README.md` — before → after numbers, what was ported, and **omissions BY NAME** (every substantial subsystem not carried, named, with its size where you measured it). Never silently skip.
- Checks: write `~/workspace/field-stack-teardown/reports/waves6-8/checks/check_<slug>_field.py`, run it, save output to the sibling `.output.txt`. Expectations must be **hand-computed from the upstream's own documented values/examples** or cross-checked against an independent route — never self-consistency only. Include the v2 cross-process persistence gate (land in one process, resolve in another). All checks must PASS; if a first run fails, fix the bug (yours or the check script's) and record the correction honestly in the check docstring/summary — never move an expectation to fit a bug.
- Teardown map: `~/workspace/field-stack-teardown/reports/waves6-8/teardown-map-<slug>.md` — what the upstream is made of, where the silicon assumptions live, what the field build does instead, scope boundary stated plainly.
- Summary: `~/workspace/field-stack-teardown/reports/waves6-8/summary-<slug>.md` — before → after bytes/files, factor, checks n/n, headline finding, omissions headline, candidate patterns, process notes.
- Silicon patterns: read `~/workspace/field-stack-teardown/reports/stacks/silicon-pattern-catalogue.md` (P1–P27). File what you find under existing patterns where it fits; propose a **candidate P-new** only where genuinely distinct, with the argument and a fallback filing stated. Do NOT number your own candidate — the coordinator numbers.
- Chris's physics (v2 layer, use as-is): phi foundation ratio; NO ZERO — dynamic binary waveform, two phases of one waveform, steps/epochs start at 1; 256-bit dynamic hash addressing (epoch key derived from landing phase, stored nowhere; trust = recomputed live agreement); holographic address space, 24 KB/TB spacing; dispatch across 356 units (4 GPU + 96 cores + 256 aux); coherence quantity vs threshold 0.5618; phase space held rather than parameters; wave carrier — shape carries the data's identity; persistence gate.
- NOT ESTABLISHABLE — never claim: a run on Chris's field computer/Field OS; payload residence in the actual field (local store is a named stand-in); fidelity to his loader code; stock interop; performance.

## Report back (your final message)

Per item: before → after bytes/files and factor; checks n/n; headline; omissions headline; candidate pattern (if any) with one-line argument; field-layer md5 confirmation; paths to README / teardown map / summary / check script; process notes; blockers (or none).
