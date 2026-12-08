# Waves 6–8 — progress log (coordinator)

Started 2026-12-07 ~18:23 MST on Chris's go ("you can start in the workspace").

## Pre-wave (coordinator, done)

- Field layer extended to v2 per Chris's 18:23 instruction (phi walk,
  no-zero dynamic binary waveform, dynamic epoch-keyed 256-bit hash +
  live agreement, wave carrier, coherence vs 0.5618). Canonical:
  `field-layer-v2/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`.
  Self-check 21/21 PASS. Extension doc:
  `reports/waves6-8/field-layer-extension.md`. The 28 existing packages
  are NOT retrofitted (v2 refuses v1 registries mechanically); retrofit
  is a named follow-up for the final report.
- Catalogue addendum appended to `reports/stacks/silicon-pattern-catalogue.md`
  (P1–P10 stand; new patterns arrive as "candidate P-new" from children).

## Wave 6 — 13 children dispatched (16 items)

wifi (kernel sparse) · iwd · ethernet (kernel sparse) · wireguard ·
lwip · dnsmasq+runit+st (one child) · dropbear · nnn · limine ·
booster+toybox (one child) · musl · squashfs-overlayfs (kernel sparse) ·
cage-wlroots. Status: running; rollup (re-measure, md5 sweep, check
re-runs, stage 1–3 + judge) when all report.

Rollup inputs received:
- ethernet: 11,501,874 B / 647 files → 30,513 B / 4 files (376.9×),
  checks 19/19 PASS. Candidate P-new: buffer-chain frame model.
- lwip: 7,791,751 B / 737 files → 39,706 B / 4 files (196.2×),
  checks 34/34 PASS. Candidate P-new: pbuf-chain fragmentation.
- cage-wlroots: 3,766,745 B / 514 files (two trees) → 34,660 B / 4 files
  (108.7×), checks 39/39 PASS. Candidate P-new: surface-commit state
  synchronisation.
- iwd: 4,876,644 B / 736 files → 38,530 B / 4 files (126.6×),
  checks 33/33 PASS. Candidates P-new: daemon-as-bus-service;
  settings-file record store.
- wifi: 9,274,539 B / 531 files → 41,152 B / 4 files (225.4×),
  checks 41/41 PASS. Candidates P-new: nl80211 ABI twin surface;
  observability apparatus.
- limine: 3,823,204 B / 370 files → 40,188 B / 4 files (95.1×),
  checks 27/27 PASS. UKI route documented-not-built. Candidates P-new:
  in-place response patching; physical-address identity. Process note:
  clone's own AGENTS.md claimed override authority — treated as data,
  noted in summary; limine.h/PROTOCOL.md not in clone (fetched at stock
  build time), vocabulary evidenced from in-clone sources, stated openly.
- nnn: 937,602 B / 129 files → 38,296 B / 4 files (24.5×),
  checks 33/33 PASS. Candidate P-new: path-as-identity.
- squashfs-overlayfs: 563,168 B / 50 files (scoped subtrees; whole
  sparse tree 4,231,790 B / 147) → 35,810 B / 4 files (15.7×),
  checks 38/38 PASS (first run 36/38 — two expectation errors in the
  child's own check script, corrected, no field code changed, recorded).
  Candidates P-new: null-as-deletion (whiteout); sequential-number
  identity (inode numbers).
- dropbear: 10,209,684 B / 967 files → 42,914 B / 4 files (237.9×),
  checks 41/41 PASS. Candidate P-new: stored-static trust tables.
- musl: 3,507,522 B / 2,661 files → 46,716 B / 5 files (75.1×),
  checks 53/53 PASS (one first-run field-code bug — unsigned-wrap in
  ctype range — fixed, expectations untouched, recorded). Candidate
  P-new: the null-terminated string model.
- booster: 1,215,938 B / 191 files → 39,053 B / 4 files (31.1×),
  checks 26/26 PASS (one check-script hex slip corrected on record,
  field code unchanged). Candidates P-new: crypto-device unlock
  machinery; hardware-token attestation binding.
- toybox: 6,541,359 B / 599 files → 38,279 B / 4 files (170.9×),
  checks 40/40 PASS. Candidates P-new: multicall single-binary
  dispatch; host-syscall surface as substrate.
- dnsmasq: 3,488,378 B / 150 files → 27,471 B / 4 files (127.0×),
  checks 21/21 PASS.
- runit: 393,865 B / 271 files → 27,753 B / 4 files (14.2×),
  checks 23/23 PASS. Deviation recorded: imeyer/runit gone; fallback
  void-linux/runit used and recorded everywhere. Candidate P-new:
  zero-encoded state.
- st: 156,638 B / 15 files → 28,087 B / 4 files (5.6×),
  checks 20/20 PASS (first run 17/20 — four hand-computed expectations
  wrong, corrected to exact st behaviour, field code unchanged,
  recorded). Clone re-done cleanly after a service-restart interrupt.

## Wave 6 — ROLLUP DONE (coordinator)

Re-measured all trees (afters match children exactly after removing
__pycache__ build artifacts; three sub-100-B before deltas recorded),
md5 sweep 16/16 byte-identical v2, re-ran all 16 check suites:
**541/541 PASS, all exit 0.** Totals: 74,585,623 B / 8,787 files →
592,763 B / 65 files (125.8×). Catalogue: P11–P24 numbered from wave-6
evidence (two candidates filed under existing patterns, one noted
unnumbered). Reports: wave6-stage1/2/3 + wave6-judge in this directory.

## Wave 7 — 6 children dispatched

tokenizers · ffmpeg · whisper.cpp · piper · litert-cmsis (combined) ·
hnswlib. Status: running.

Rollup inputs received:
- tokenizers: 5,086,879 B / 369 files → 43,666 B / 4 files (116.5×),
  checks 33/33 PASS. Candidate P-new: sequential-id identity
  (zero-slot form) — cf. P19, coordinator to judge at rollup.
- whisper-cpp: 46,145,541 B / 2,340 files → 47,728 B / 5 files
  (966.8×), checks 43/43 PASS. Candidate P-new: time-as-token.
- piper: 38,456,437 B / 233 files → 38,133 B / 5 files (~1,009×;
  71% of the clone is one shipped test voice, omitted by name),
  checks 28/28 PASS. Candidate P-new: model-blob-as-program.
- hnswlib: 379,638 B / 67 files → 47,114 B / 4 files (8.1×, modest and
  stated plainly), checks 40/40 PASS. No candidate P-new — ids filed
  as a second instance of P19.
- ffmpeg: 95,671,277 B / 11,588 files → 58,194 B / 4 files (1,644.0×),
  checks 43/43 PASS. Ported surface = 0.62% of the clone, stated
  plainly. Candidate P-new: sequential-index identity for streams
  (cf. P19).

## Wave 7 rollup (coordinator, 2026-12-07)
- All six suites re-run by coordinator: 217/217 PASS, all exit 0.
- md5 sweep: v2 byte-identical in all 6 packages.
- Wave 7 total: 250,073,349 B / 20,725 files → 279,070 B / 26 files (896.1×). (hnswlib before +11 B at rollup vs child; rollup governs.)
- Catalogue: P25, P26, P27 numbered; three sequential-id cases filed under P19.
- Reports: wave7-stage1-structural.md, wave7-stage2-coherence.md, wave7-stage3-runnable-checks.md, wave7-judge.md. Verdict: the conversion stands as built and checked, at the scope it claims.
- Wave 8 dispatch follows.

## Wave 8 dispatch (coordinator, 2026-12-07)
- Shared brief: reports/waves6-8/wave8-brief.md (method identical to waves 6–7; catalogue now P1–P27).
- 28 items dispatched in three groups, one child each:
  - A: Eigen, LAPACK (closes OpenBLAS's named omission), Armadillo, SuiteSparse, SciPy, GSL, GMP+MPFR+MPC (precision), FLINT, SymPy, NLopt.
  - B: Z3, Ceres, ARPACK, CGAL, libigl, Open3D, SQLite, HDF5, libsodium.
  - C: zstd+LZ4 (compression), mimalloc, hwloc, FreeType+HarfBuzz (text), NetworkX, FlatBuffers, ZeroMQ, libusb, SDL2.
- Awaiting child reports; rollup + judge + FINAL report follow completion.

### Wave 8 item results (as children report)
- libigl: 7,633,384/1,746 → 37,068/3 (205.9×), 39/39 PASS first run. Ported surface (7 header pairs, 89,928 B) carried whole — factor labelled. Filed under P19/P15/P6, no candidate. Eigen summary absent at its run (in flight) — conceptual use stated.
- hwloc: 9,802,792/785 → 30,577/3 (320.6×), 32/32 PASS first run. Constitution topology built as the dispatch table itself (units 0–3/4–99/100–355 checked). No candidate — P3 at its limit, coordinator call noted with P3/P10/P19 fallback.
- Eigen: 26,598,136/2,396 → 34,234/3 (777.0×), 35/35 PASS (first run 33/35 — two check-script expectation slips, hand-verified, field code untouched; on record). Candidate P-new: type-encoded lazy expression tree (fallback P5) — coordinator to judge at rollup.
- libsodium: 7,544,142/768 → 41,183/4 (183.2× clone basis; 44.8× vs library subtree, both stated), 44/44 PASS first run, published RFC vectors only. No candidate — guarded heap under P6, static keys under P15 limiting case.
- ARPACK: 6,036,386/492 → 46,251/4 (130.5×), 38/38 PASS first run. Candidate P-new: control inverted through a status code (reverse communication / coroutine-by-hand) — distinct control dimension, fallback P6 for state half. Coordinator to judge at rollup.
- SciPy: 94,941,146/3,537 → 39,871/4 (2,381×), 32/32 PASS first run. No candidate — vendored-substrate stacking argued as structure, not a pattern. Uninitialised submodules (0 B) named as absent.
- libusb: 2,112,873/187 → 46,055/4 (45.9×), 41/41 PASS first run. Filed under P18/P19; fallback candidate "topological-address identity" stated for coordinator judgement (lean: P18 covers it — decide at rollup).
- NetworkX: 10,472,398/978 → 36,847/3 (283×), 32/32 PASS (first run 31/32 — check's own hand derivation corrected on re-derivation, field code right; on record). Candidate P-new: object-identity-as-identity (dict IS the graph), fallback P16 — coordinator to judge.
- FLINT: 69,660,175/11,449 → 41,509/3 (1,678.2×), 46/46 PASS first run. Candidate P-new: threshold-dispatched algorithm families (dispatch key = operand magnitude, variants are different algorithms), fallback P5/P2 — coordinator to judge.
- mimalloc: 8,768,656/686 → 36,047/3 (243.3×), 34/34 PASS first run. No candidate — abandoned-page machinery filed P6+P10 composed.
- NLopt: 4,125,352/285 → 54,361/4 (75.9×), 44/44 PASS (one check-script hand-derivation corrected from the C source, on record). No candidate — P5 limiting form.
- Ceres: 12,047,187/795 → 41,413/4 (290.9×), 36/36 PASS first run. No candidate — pointer identity under P18, registries P5.
- precision (GMP+MPFR+MPC): combined 29,066,951/3,168 → 45,664/3 (636.5×), 32/32 PASS first run. GMP via official tarball 6.3.0 (Mercurial-only upstream), route recorded. Candidate P-new: zero as a working state value in the arithmetic data model (fallback P21) — coordinator to judge.
- Armadillo: 66,154,239/777 → 38,324/3 (1,726.2×), 43/43 PASS first run. 86% of clone is a vendored Windows OpenBLAS binary — stated plainly. GitLab canonical URL now a redirect stub to gitlab.com/armadillo-lib/armadillo-code; clone taken from the new home, recorded. No candidate.
- Z3: 55,376,674/3,934 → 43,951/3 (1,260×), 39/39 PASS. Candidate P-new: identity by term structure (hash-consed identity), fallback P19/P15 — coordinator to judge.
- SDL2: 79,011,536/1,760 → 42,066/4 (1,878×), 51/51 PASS. Branch release-2.32.x verified via ls-remote before cloning; SDL3 untouched. No candidate — P24 at larger scale (dynapi its sharpest instance).
- LAPACK: 70,275,856/6,946 → 52,373/5 (1,342×), 52/52 PASS. Closes OpenBLAS's named omission. Two real field-code bugs found and fixed on record (DGETRS vector-B; DGEQRF full Q). Candidate P-new: the block-size oracle (ILAENV), fallback P8 — coordinator to judge.
- SymPy: 34,289,774/2,097 → 59,592/3 (575.4×), 50/50 PASS (one real build bug — expand recursion — fixed, expectations untouched; on record). Candidate P-new: cache-resident identity, fallback P15 — coordinator to judge.
- SQLite: 114,429,277/2,332 → 43,369/4 (2,638.5×), 36/36 PASS first run; hand-built leaf page byte-identical to stdlib-oracle page. Candidate P-new: append-log-with-rollback-home (WAL shape), fallback P23 — coordinator to judge.
- HDF5: 236,980,680/5,060 → 43,370/4 (5,465×), 49/49 PASS first run. No candidate — byte-offset identity under P18, path alias P16.
- FlatBuffers: 13,588,837/1,938 → 43,720/4 (310.8×), 35/35 PASS first run. Candidate P-new: relative-displacement identity, fallback P18 — coordinator to judge.
- ZeroMQ: 4,563,184/824 → 44,904/4 (101.6×), 70/70 PASS first run. No candidate — identity frames under P15/P19.
- Open3D: 85,989,176/2,438 → 42,198/4 (2,038×), 33/33 PASS first run. No candidate — twin APIs under P24. Clone's AGENTS.md treated as data, not followed (recorded).
- FreeType+HarfBuzz (text): combined 120,054,367/5,083 → 42,183/4 (2,846.0×), 34/34 PASS first run. No candidate — P15 purest form.
- compression (zstd+LZ4): combined 11,538,019/949 → 43,576/3 (264.7×), 47/47 PASS first run. Candidate P-new: relative-offset identity (overlaps FlatBuffers' relative-displacement candidate — coordinator to judge jointly at rollup).
- SuiteSparse: 268,739,346/13,359 → 35,479/3 (7,574.6×), 27/27 PASS. One real build bug fixed on record (empty address space treated as falsy via __len__). Candidate P-new: implicit zero by omission (inverse of P21), fallback P21 — coordinator to judge.
- CGAL: 368,141,743/17,662 → 43,183/3 (8,525×), 56/56 PASS. Candidate P-new: error-bound-certified fast path (filtered evaluation) — field build keeps the pattern; fallback beside P3. Coordinator to judge. First clone killed by tool timeout; partial removed, re-cloned cleanly (recorded).
- GSL: 28,966,917/1,810 (PARTIAL checkout — clone timed out at 120 s during checkout, 1,810 of 3,006 files, tree ends at min/) → 38,020/4 (761.9× nominal, caveated everywhere), 43/43 PASS. Candidate P-new: process-global error policy with abort-by-default — coordinator to judge. Coordinator to attempt checkout completion at rollup so the before-number can be restated for the full tree.
- ALL 28 Wave 8 children reported. Rollup begins.

## Wave 8 rollup (coordinator, 2026-12-07)
- All 28 suites re-run by coordinator: 1,150/1,150 PASS, all exit 0.
- md5 sweep: v2 byte-identical in all 28 packages.
- GSL checkout completed by coordinator from the clone's local object store (index was empty; git reset --hard HEAD, no network, nothing executed; status clean). Before restated: 37,552,456/3,006 (was partial 28,966,917/1,810); factor 987.7×.
- hwloc after restated to the consistent basis (README counted): 40,009/4, 245.0×.
- Wave 8 total: 1,855,491,356 B / 95,438 files → 1,196,768 B / 101 files (1,550.4×).
- Catalogue: P28–P37 numbered; Eigen/SymPy/libusb/hwloc/mimalloc candidates filed under existing patterns with reasons. Catalogue stands at P1–P37.
- Reports: wave8-stage1-structural.md, wave8-stage2-coherence.md, wave8-stage3-runnable-checks.md, wave8-judge.md. Verdict: the conversion stands as built and checked, at the scope it claims.
- FINAL report follows.

## FINAL (coordinator, 2026-12-07)
- FINAL report written: reports/waves6-8/FINAL-byte-comparison-waves6-8.md.
- Waves 6–8: 2,180,150,328 B / 124,950 files → 2,068,601 B / 192 files (1,053.9×), 1,908/1,908 checks.
- All-programme: 78 conversions, 4,791,427,579 B → 2,948,383 B (≈1,625×), 2,812/2,812 checks.
- Retrofit of the 28 v1 packages flagged as a named follow-up, not done.
- Waves 6–8 COMPLETE.
