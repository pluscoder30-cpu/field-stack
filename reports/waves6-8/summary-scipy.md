# Summary — SciPy (wave 8)

- **Before → after:** 94,941,146 bytes / 3,537 files (pristine clone
  excl. `.git`, HEAD `133009c5234df21fe5865ee918284647161bca36`) →
  39,871 bytes / 4 files (field build). **Factor ≈ 2,381×.**
- **Checks:** 32/32 PASS, first run, no corrections —
  `checks/check_scipy_field.py` / `.output.txt`. Expectations are
  hand-computed or published values: golden-section on (x−2)²+1,
  x², cos; the documented `convolve([1,2,3],[0,1,0.5])` example;
  normal-table Φ(1), Φ(−1.96), φ(0), φ(1); the textbook
  [2,4,4,4,5,5,7,9] describe dataset; CSR arrays hand-read off the
  dense form; plus the v2 cross-process persistence gate.
- **Headline finding:** SciPy is a stacking problem, not a library:
  a Python surface over vendored Fortran/C substrates (SuperLU
  1.82 MB, ARPACK, PROPACK, QUADPACK, FITPACK, MINPACK…) over
  NumPy over BLAS/LAPACK. The field build mirrors the stacking
  honestly — it rides the numpy-field payload convention
  conceptually (as LAPACK rides BLAS) and ports only SciPy's own
  surface. Fittingly, the one ported optimizer, golden-section,
  already walks by 1/phi in the stock code.
- **Omissions headline:** everything except the four ported slices —
  all of special (18.6 MB), linalg, spatial, interpolate, integrate,
  io, ndimage, cluster, fft/fftpack, and the unported bulk of
  optimize/signal/stats/sparse, every item named with its measured
  size in the field README; git submodules (xsf, boost_math,
  unuran, array_api_*) named as absent from the clone.
- **Candidate patterns:** none. Findings file under P1/P2/P3/P5/P6/
  P7/P8/P10, with P15 in lookup form (stored distribution/coefficient
  tables). The vendored-substrate stacking is a structure, not a
  silicon assumption — handled by porting the defining mathematics
  and omitting substrates by name.
- **Field layer:** copied verbatim, md5
  `29458ebe5af20dee81f8d09396ff1ad3` confirmed.
- **Process notes:** an execution-risk notice fired on the clone
  command's output; per the brief's standing authorization the work
  proceeded read-only (listings, counts, text reads only — nothing
  executed, imported, or built from the pristine tree; HEAD read
  from `.git/HEAD` + ref file, no git commands inside the tree).
  Clone was `--depth 1`; the five git submodules are uninitialised
  (0 B) and are named as absent in README and map rather than
  counted or silently skipped. NOT ESTABLISHABLE per the brief:
  field-computer/Field OS run, actual field residence, loader
  fidelity, stock interop, performance — none claimed.
- **Blockers:** none.
