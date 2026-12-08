# Summary — FreeType + HarfBuzz field teardown (wave 8)

Sources: `https://gitlab.freedesktop.org/freetype/freetype`
(shallow clone `--depth 1` into `freetype/`) and
`https://github.com/harfbuzz/harfbuzz` (shallow clone `--depth 1`
into `harfbuzz/`), read-only inventory only — never modified,
executed, imported, or built. HEADs (read from `.git/HEAD` and its
ref file, no git commands run inside either tree): FreeType
`cee8c45a74ccf249caad9d926d0d8f11e283f5c8`, HarfBuzz
`65d87e6ce2797b53d7dc07b73c0cf657eae1f460`.

## Before / after

| | Bytes | Files |
|---|---|---|
| FreeType clone `freetype/` (excl. `.git`) | 11,553,953 | 782 |
| HarfBuzz clone `harfbuzz/` (excl. `.git`) | 108,500,414 | 4,301 |
| Combined stock | 120,054,367 | 5,083 |
| Field build `text-field/` | 42,183 | 4 |

Shrink factor: **2,846.0× combined** (273.9× vs FreeType alone,
2,572.1× vs HarfBuzz alone, against the one combined build). The
combined weight is mostly not code: HarfBuzz's `test/` corpora
are 92,216,679 B (85% of its clone), and FreeType carries a driver
tree per font format.

## Headline finding

Both libraries are **table-driven by architecture, not by
accident**: a font is an SFNT directory of stored-static tables
(P15 in its purest form — the tables are half the behaviour), the
libraries are the host-RAM walkers of those tables (P6), and
HarfBuzz's stock desktop form reaches back into FreeType
(`hb-ft.cc`) for font functions — one model across two libraries'
ABIs (P24), which is why they convert as one item. The field
build demotes the tables from substrate to *content*: a toy font
(cmap, advances, ligature rules, kern pairs, SFNT directory by
name) lands as one payload under a dynamic 256-bit address, trust
is live recomputation, and glyph 0 (`.notdef`, the working
"missing" slot) does no identity work — an unmapped character
raises instead of falling into it.

## Ported for real

- FreeType: the 26.6 fixed-point model (exact integer encode /
  add / sub / mul / div); TrueType outline expansion with the
  implied on-curve rules; quadratic Bézier evaluation, bounding
  box, and signed area in exact rational arithmetic — the leaf
  glyph worked by hand: bbox (0,−32)–(64,32), area −8192/3.
- HarfBuzz: the shaping pipeline shape — cmap + cluster mapping →
  GSUB ligature substitution → GPOS kern adjustment → buffer
  item records landed as payloads, ligature bits on the dynamic
  binary waveform. Toy font hand-worked: `fi` → glyph 12,
  cluster 0, advance 450; `AV` kern −80 → advances [520, 600];
  `fiAV` total 1570, clusters [0, 2, 3].

## Omitted by name (headline)

FreeType's rasterizer/smooth scan conversion; the CFF/Type1/CID/
Type42 drivers and psaux/pshinter; the TrueType bytecode
interpreter; autofit; the cache subsystem; bitmap/PFR/SVG/SDF
drivers. HarfBuzz's Indic/Arabic/complex shapers' rule censuses;
the full GSUB/GPOS engine beyond ligature + pair adjustment;
AAT/Graphite; subsetting; the paint/raster/GPU surfaces; and the
92.2 MB of test font corpora. Full list with sizes in
`text-field/README.md`.

## Checks — 34/34 PASS

`reports/waves6-8/checks/check_text_field.py` — pure stdlib +
`text_field` only (never the pristine clones); every expectation
hand-computed in the docstring (26.6 arithmetic, the leaf glyph's
Bézier midpoints/bbox/area derived segment by segment, the toy
font's ligature and kern worked by hand). Covers 26.6 ops and
error paths, outline expansion incl. implied on-curve points and
the start-off-curve rule, the all-on-curve square (area 4096),
font landing/validation, shaping (ligature, kern, combined,
unmapped-character error), landed buffers with waveform
round-trip, live agreement, coherence 1.0 vs the 0.5618
threshold, dispatch inside the 356, dynamic addressing, and the
**cross-process persistence gate** (font, outline, and buffer
resolve and shape in a child process).

Correction on the record: the first draft of `expand_contour`
mishandled the closing segment of an all-on-curve contour (a
shadowed variable); the walk was rewritten before the first
check run, the square check pins the correct behaviour, and no
expectation was moved. First check run passed 34/34.

## Patterns

Filed under existing patterns: **P15** (SFNT stored-static
tables — this item is its clearest examination; see the teardown
map), P6, P5, **P23** (HarfBuzz's in-place buffer mutation), P24,
and glyph-0-as-state under P19's zero-slot family (as in
tokenizers). **Candidate P-new: none** — the pair's distinctive
trait files squarely under P15, and a new number would
double-count it.

## Process notes

- Clones: `--depth 1` from the canonical upstreams named in the
  task. HEADs read from `.git/HEAD` + ref files only; no git
  commands were run inside either tree.
- An execution-risk notice fired on a clone-process result in
  this child's session (on a `process.poll` result for the clone
  command). Per the brief, it is noted here and work proceeded
  **read-only** regardless — text reads, listings, and counts
  only; neither clone was executed, imported, built, or checked
  out further — per the recorded authorization (Chris's direct
  go, 2026-12-07 18:23 MST, plus prior tree-wide approvals), as
  in waves 1–7.
- Field layer: v2, byte-identical to canonical
  `field-layer-v2/field_layer.py`, md5
  `29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 42,183 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no fidelity to his loader code; no stock
interop (no real font files are read); **no output-identical
claim vs stock FreeType/HarfBuzz on real fonts** — the checks
cover one hand-worked glyph, the 26.6 model, and one constructed
toy font only.
