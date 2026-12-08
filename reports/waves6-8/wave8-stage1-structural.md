# Wave 8 — Stage 1 Review: Structural Verification (coordinator rollup)

Coordinator re-measured every tree after delivery. Rollup numbers govern; deltas vs children are recorded below the table.

| Item | Before (bytes / files) | After (bytes / files) | Factor | Checks |
|---|---|---|---|---|
| Eigen | 26,598,136 / 2,396 | 34,234 / 3 | 777.0× | 35/35 |
| LAPACK | 70,275,856 / 6,946 | 52,373 / 5 | 1,341.8× | 52/52 |
| Armadillo | 66,154,239 / 777 | 38,324 / 3 | 1,726.2× | 43/43 |
| SuiteSparse | 268,739,346 / 13,359 | 35,479 / 3 | 7,574.6× | 27/27 |
| SciPy | 94,941,146 / 3,537 | 39,887 / 4 | 2,380.3× | 32/32 |
| GSL | 37,552,456 / 3,006 | 38,020 / 4 | 987.7× | 43/43 |
| GMP+MPFR+MPC | 29,066,951 / 3,168 | 45,664 / 3 | 636.5× | 32/32 |
| FLINT | 69,660,175 / 11,449 | 41,509 / 3 | 1,678.2× | 46/46 |
| SymPy | 34,289,774 / 2,097 | 59,592 / 3 | 575.4× | 50/50 |
| NLopt | 4,125,352 / 285 | 54,361 / 4 | 75.9× | 44/44 |
| Z3 | 55,376,674 / 3,934 | 43,951 / 3 | 1,260.0× | 39/39 |
| Ceres | 12,047,187 / 795 | 41,413 / 4 | 290.9× | 36/36 |
| ARPACK | 6,036,386 / 492 | 46,251 / 4 | 130.5× | 38/38 |
| CGAL | 368,141,743 / 17,662 | 43,183 / 3 | 8,525.2× | 56/56 |
| libigl | 7,633,384 / 1,746 | 37,068 / 3 | 205.9× | 39/39 |
| Open3D | 85,989,176 / 2,438 | 42,198 / 4 | 2,037.8× | 33/33 |
| SQLite | 114,429,277 / 2,332 | 43,369 / 4 | 2,638.5× | 36/36 |
| HDF5 | 236,980,680 / 5,060 | 43,369 / 4 | 5,464.3× | 49/49 |
| libsodium | 7,544,142 / 768 | 41,142 / 4 | 183.4× | 44/44 |
| zstd+LZ4 | 11,538,351 / 951 | 43,576 / 3 | 264.8× | 47/47 |
| mimalloc | 8,768,656 / 686 | 36,047 / 3 | 243.3× | 34/34 |
| hwloc | 9,802,792 / 785 | 40,009 / 4 | 245.0× | 32/32 |
| FreeType+HarfBuzz | 120,054,367 / 5,083 | 42,157 / 4 | 2,847.8× | 34/34 |
| NetworkX | 10,472,398 / 978 | 36,847 / 3 | 284.2× | 32/32 |
| FlatBuffers | 13,589,092 / 1,938 | 43,720 / 4 | 310.8× | 35/35 |
| ZeroMQ | 4,563,184 / 824 | 44,904 / 4 | 101.6× | 70/70 |
| libusb | 2,112,879 / 187 | 46,055 / 4 | 45.9× | 41/41 |
| SDL2 | 79,007,557 / 1,759 | 42,066 / 4 | 1,878.2× | 51/51 |
| **Wave 8 total** | **1,855,491,356 / 95,438** | **1,196,768 / 101** | **1,550.4×** | **1,150/1,150** |

- Shared field layer: md5 `29458ebe5af20dee81f8d09396ff1ad3` (v2) verified byte-identical in all 28 packages by coordinator sweep (LAPACK carries its copy inside its package directory; same md5).
- Rollup deltas vs children, all small and explained: nested `__pycache__` inside the LAPACK/SciPy package layouts removed before after-measurement (afters then matched children to within 16 B); hwloc's child measured its 3 code files and did not count its own README — rollup counts it like every other package (40,009/4; factor 245.0× on the consistent basis); GSL restated (see below); sub-300 B counting deltas (compression +332 B/+2 files, flatbuffers +255 B, libusb +6 B, sdl2 −3,979 B/−1 file — symlink accounting between the child's and the coordinator's measures). Rollup numbers govern in every case.
- **GSL restated:** the child's clone timed out during checkout (index never written; 1,810 of 3,006 files on disk; its before-numbers were the partial tree, flagged in all its documents). The coordinator completed the checkout from the clone's own local object store (`git reset --hard HEAD` — no network, nothing executed; the tree is the pristine HEAD `29df815e4217883903329ab14cbbc8e309f29e2e`, status clean). Full-tree before: 37,552,456 B / 3,006 files; factor restated to 987.7×. The child's check expectations for the then-absent `specfunc/` and `rng/` sources rest on published tabulated values and GSL's documented recurrence — an independent route, unaffected by the restatement.
- Scoped labels carried: Armadillo's clone is 86% a vendored Windows OpenBLAS binary (56,729,471 B); SuiteSparse's and CGAL's factors mostly measure their collections (GraphBLAS 66.8 MB; CGAL's 162 packages); SQLite's clone is 77% test corpus; SDL2's is two-thirds test corpus; HDF5's is mostly tools/examples/tests (core `src/` 21,487,662 B); libsodium's honest library-subtree factor is 44.8× vs the clone-basis 183.4×; libigl's ported surface (89,928 B) is carried whole. All stated in the items' own documents.

**Stage 1 verdict: verified.**
