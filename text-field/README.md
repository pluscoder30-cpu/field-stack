# FreeType + HarfBuzz — field conversion (the desktop's text)

Font rendering (FreeType) and text shaping (HarfBuzz) with their
silicon apparatus removed and replaced by Chris Ayotte's field
layer v2: one holographic address space, payloads identified by
dynamic 256-bit field addresses (see
`text_field/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`,
byte-identical to canonical `field-layer-v2/field_layer.py`, and
`../reports/waves6-8/field-layer-extension.md` for the physics:
phi phase walk, zero does not exist — binary state rides the
dynamic binary waveform — wave carrier, coherence vs 0.5618).

## Before → after

| | Bytes | Files |
|---|---|---|
| FreeType clone `freetype/` (excl. `.git`) | 11,553,953 | 782 |
| HarfBuzz clone `harfbuzz/` (excl. `.git`) | 108,500,414 | 4,301 |
| **Combined stock** | **120,054,367** | **5,083** |
| Field build `text-field/` | 42,183 | 4 |

Shrink factor (combined): **2,846.0×**. Per-tree factors
against this one combined build: FreeType 273.9×, HarfBuzz
2,572.1×. Most of the combined weight is not code: HarfBuzz's
`test/` tree alone is 92,216,679 B (85% of its clone — subset and
fuzzing font corpora), and FreeType carries per-driver trees for
every font format ever shipped.

## Honest starting point

Both libraries are **table-driven by design**. A font is an SFNT
file: a directory of stored tables (`head`, `maxp`, `cmap`,
`glyf`/`loca`, `hmtx`, GSUB, GPOS, …), and FreeType + HarfBuzz are
the machinery that keeps a face resident in host RAM and walks
those tables (P6, and P15 — stored-static tables — in its purest
form: the tables *are* the program's data and half its behaviour).
HarfBuzz in its stock desktop form even reaches back into FreeType
(`hb-ft.cc`, 58,412 B) for font functions, which is why these two
convert as one item.

The field conversion keeps the tables as **content** and removes
the residency and the trust-by-storage: a toy font — cmap,
advances, ligature rules, kern pairs, and its SFNT table directory
listed by name — lands as ONE payload, identified by its dynamic
256-bit address; agreement is recomputed live (`verify_address`),
never believed because a table sits somewhere. Glyph ids are
record content. And glyph 0 gets the head-on note: in a real font
glyph 0 is `.notdef`, the working "missing character" slot; here
an unmapped character **raises** — nothing falls into glyph 0,
because the field model has no zero slot doing identity work.

## What is ported, genuinely (each hand-checked in the checks)

FreeType side:

- **26.6 fixed-point arithmetic** — the `FT_F26Dot6` model of
  `src/base/ftcalc.c` in portable form: raw count = value × 64;
  encode/decode/add/subtract/multiply (`(a·b) >> 6`)/divide
  (`(a << 6) // b`) as integer operations. Non-1/64-exact encodes
  raise instead of rounding.
- **TrueType glyph outline handling** — the `glyf` contour model:
  on-curve/off-curve points, implied on-curve points at the
  midpoint of two consecutive off-curve points, and the
  start-off-curve rules (start at the last on-curve point, or at
  the implied midpoint when both ends are off-curve). Expansion
  to line/quadratic-Bézier segments.
- **Quadratic Bézier evaluation, bounding box, signed area** in
  exact rational arithmetic: Bernstein evaluation; per-axis
  extremum at t = (P0−Q)/(P0−2Q+P1); signed area by
  ½∫(x dy − y dx) — (cross(P0,Q)+cross(Q,P1))/3 per quad segment,
  cross(P0,P1)/2 per line. The checks work one glyph outline by
  hand: a leaf contour (0,0) on, (32,64) off, (64,0) on,
  (32,−64) off → bbox (0,−32)–(64,32), signed area −8192/3.

HarfBuzz side:

- **The shaping pipeline shape** — cmap mapping with cluster =
  input character index, then GSUB ligature substitution, then
  GPOS kern-pair adjustment, producing buffer item records
  {glyph, cluster, x_advance, x_offset, y_offset}. A ligature
  item carries its first component's cluster (the monotonic
  cluster rule). The checks use a toy font constructed and
  documented in the check script: the `fi` ligature
  ([10,11] → 12, advance 450) and the `AV` kern pair (−80 on A's
  600 advance → 520), combined in `fiAV` (total advance 1570).
- **Shaped buffers land as payloads**, with each item's
  ligature-produced bit riding the dynamic binary waveform.

## Replaced

| Stock piece | Field replacement |
|---|---|
| Font face resident in host RAM, SFNT tables walked in place (P6, P15) | The whole toy font as one landed payload; outlines and shaping operate on the resolved payload only |
| FreeType's driver registry selecting a driver per font format (P5) | One outline/shaping surface over the landed record; format drivers omitted by name |
| HarfBuzz's FreeType font-functions bridge `hb-ft.cc` (P24-adjacent: the same font model in two libraries' ABIs) | One field API: the font record both sides read is the same payload |
| Glyph 0 `.notdef` as the working missing-character state | Explicit error on an unmapped character; glyph ids are content, identity is the address |
| Buffer item arrays as mutable host structs, patched in place by GSUB/GPOS passes (P23) | A shaped buffer is a new landing; the font payload is never mutated |

## Omitted by name (no silent skips)

FreeType:

- **The rasterizer's full scan conversion** — `src/raster/`
  (86,823 B: `ftraster.c`, 72,683 B) and `src/smooth/` (87,391 B,
  the anti-aliased renderer incl. its LCD modes): turning outlines
  into pixels is not ported; the field build stops at exact
  outline geometry.
- **CFF / Type 1 / CID / Type 42 drivers** — `src/cff/` (255,275 B),
  `src/type1/` (191,407 B), `src/cid/` (96,739 B), `src/type42/`
  (75,988 B), plus `src/psaux/` (593,424 B) and `src/pshinter/`
  (132,045 B): the cubic-CharStrings outline model and the
  PostScript hinting machinery are a different outline surface,
  not carried.
- **The TrueType bytecode interpreter** — `src/truetype/ttinterp.c`
  (187,596 B) and the rest of `src/truetype/` beyond the outline
  model (677,371 B total): hinting programs are not executed.
- **Autofit** (`src/autofit/`, 768,247 B), **gxvalid/otvalid**
  (323,271 B / 148,033 B), **the cache subsystem** (`src/cache/`,
  136,471 B, P6 apparatus), **bitmap-only drivers** (BDF 100,558 B,
  PCF 94,920 B, winfonts 42,853 B), **PFR** (121,308 B), **SVG**
  (13,938 B), **SDF rendering** (`src/sdf/`, 185,094 B), the
  compression helpers (gzip 899,588 B, lzw, bzip2), `src/base/`
  beyond the arithmetic model (617,523 B), `src/sfnt/` beyond the
  table-directory concept (585,949 B), docs (2,192,467 B), builds
  (920,336 B) and tests (104,313 B).

HarfBuzz:

- **The Indic / Arabic / complex shapers' rule census** —
  `hb-ot-shaper-indic.cc` (52,207 B) + its generated machine and
  table (45,006 B + more), `hb-ot-shaper-arabic.cc` (26,333 B),
  USE (15,279 B + its 56,836 B table), Thai, Hangul, Hebrew,
  Khmer, Myanmar and the rest of the `hb-ot-shaper-*` family: only
  the pipeline shape and the Latin ligature/kern surface are
  ported; no script's reordering/joining rule census is carried.
- **The full GSUB/GPOS engine** — `hb-ot-layout*.cc/hh`
  (~550,000 B incl. `hb-ot-layout-gsubgpos.hh`, 242,054 B):
  contextual/chaining lookups, mark attachment, cursive, JSTF —
  only single ligature substitution and pair adjustment are
  ported, as named.
- **AAT shaping** (`hb-aat-*`, incl. morx/kerx tables), **Graphite**,
  and the other shaping backends beside OT.
- **Subsetting** — the whole `hb-subset*` surface (several hundred
  KB) and `src/graph/`: the field build shapes with the font it
  was given; it does not cut fonts down.
- **The test font corpora and test trees** — `test/` is
  92,216,679 B of the clone: `test/subset/` 47,188,470 B,
  `test/fuzzing/` 29,792,868 B, `test/api/` 7,691,646 B,
  `test/shape/` 7,157,436 B. None carried; the field build's
  checks use one hand-worked glyph and one toy font, stated as
  such.
- **The generated Unicode tables as silicon data** —
  `hb-ucd-table.hh` (437,281 B), `hb-ot-tag-table.hh`
  (171,252 B), `hb-ot-shaper-use-table.hh` (56,836 B): stored
  tables whose lookups the ported subset does not need.
- **Paint / color / raster / GPU surfaces** — `hb-paint*`,
  `hb-raster-*`, `hb-gpu-*`, `hb-vector-paint-*` (COLRv1 painting
  and its renderers), the Cairo/CoreText/DirectWrite/Uniscribe/
  GDI font backends (`hb-cairo.cc`, `hb-ft.cc` 58,412 B and kin),
  `util/` (979,119 B of hb-shape/hb-view tools), `perf/`
  (6,096,408 B), the Rust and WASM bindings in `src/`.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock interop — this build does
not read real font files, and **no claim of identical output vs
stock FreeType/HarfBuzz on real fonts**: the checks cover one
hand-worked glyph outline, the 26.6 model, and one constructed toy
font, exactly as documented in the check script.
