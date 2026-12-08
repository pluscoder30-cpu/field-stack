# Teardown map — FreeType + HarfBuzz (pristine clones, read-only inventory)

Clone sources: `https://gitlab.freedesktop.org/freetype/freetype`
(`--depth 1` into `freetype/`) and
`https://github.com/harfbuzz/harfbuzz` (`--depth 1` into
`harfbuzz/`). Read-only only — never executed, imported, or built.
An execution-risk notice fired on a clone-process result in this
child's session; it is noted in the summary's process notes and
the read-only discipline was followed regardless, as in waves 1–7.

| Clone | HEAD (read from `.git/HEAD` + ref file) | Bytes (excl. `.git`) | Files |
|---|---|---|---|
| `freetype/` | `cee8c45a74ccf249caad9d926d0d8f11e283f5c8` (master) | 11,553,953 | 782 |
| `harfbuzz/` | `65d87e6ce2797b53d7dc07b73c0cf657eae1f460` (main) | 108,500,414 | 4,301 |
| Combined | — | 120,054,367 | 5,083 |

## What the upstream pair is made of

FreeType (`src/`, 6,830,116 B of the clone) is a **driver
registry**: one driver per font format — `truetype/` (677,371 B),
`cff/` (255,275 B), `type1/` (191,407 B), `cid/`, `type42/`,
`bdf/`, `pcf/`, `pfr/`, `winfonts/`, `svg/` — over a `base/` layer
(617,523 B) holding the 26.6 arithmetic (`ftcalc.c`, 26,377 B),
object/face machinery (`ftobjs.c`, 162,641 B), plus format-neutral
services: `sfnt/` (585,949 B, the SFNT table loaders), `psaux/`
(593,424 B), `psnames/`, `autofit/` (768,247 B), validators
(`gxvalid/` 323,271 B, `otvalid/` 148,033 B), a glyph cache
(`cache/`, 136,471 B), and two renderers: `raster/` (86,823 B,
monochrome scan conversion) and `smooth/` (87,391 B, anti-aliased).
`include/` is 1,309,009 B of API, `docs/` 2,192,467 B, `builds/`
920,336 B of per-platform build files.

HarfBuzz (`src/`, 8,168,718 B; `test/` 92,216,679 B is corpora)
is a **shaping engine over the same SFNT tables**: `hb-buffer.cc`
(66,650 B) holds the mutable glyph-item buffer; `hb-ot-shape.cc`
(43,010 B) + `hb-ot-layout*` (~550,000 B) run GSUB/GPOS lookups;
a per-script shaper family (`hb-ot-shaper-indic.cc` 52,207 B,
`-arabic.cc` 26,333 B, USE/Thai/Hangul/Hebrew/Khmer/Myanmar…)
carries each complex script's rule census; generated stored
tables (`hb-ucd-table.hh` 437,281 B, `hb-ot-tag-table.hh`
171,252 B, `hb-ot-shaper-use-table.hh` 56,836 B) are compiled
into the binary; font backends bind it to FreeType (`hb-ft.cc`,
58,412 B), CoreText, DirectWrite, Uniscribe, GDI, Cairo; and
newer surfaces (paint/COLRv1, raster, GPU, subsetting, graph
splitting) add several MB more.

## Where the silicon assumptions live

- **P15 — Stored-static trust tables, in its purest form.** The
  SFNT font file *is* a directory of stored tables, and both
  libraries' behaviour is half in the tables (GSUB ligatures,
  GPOS kerns, cmap) and half in the walkers. In the stock model a
  table is believed because it is stored at its offset. The field
  build carries the toy font's tables as payload *content* —
  including its SFNT directory listed by name — while identity
  and trust move to the dynamic address and live recomputation
  (`verify_address`). This item is the catalogue's clearest
  P15 examination: the table-driven design is not an accident of
  these two libraries, it is their architecture, and the field
  disposition is to demote tables from substrate to content.
- **P6 — Local-memory residency.** A face must be loaded and
  resident (`FT_Face`, hb_font_t) before any glyph or shaping
  call touches it; FreeType's `cache/` subsystem exists purely to
  manage that residency. Field: the font lands once; resolution
  is the read.
- **P5 — Dtype/registry dispatch.** FreeType's driver list
  (`modules.cfg`) selects behaviour per format key; HarfBuzz
  selects shapers per script key and backends per platform key.
  Field: one surface over the resolved record.
- **P23 — In-place state mutation.** HarfBuzz's buffer is a
  long-lived mutable struct array that GSUB/GPOS passes rewrite
  in place (glyphs replaced, advances patched, clusters merged —
  the history of the buffer is destroyed by each pass). Field: a
  shaped buffer is a new landing linked to its font by address;
  the font payload is never mutated, and the pre-shape state is
  recoverable by re-shaping the resolved font.
- **P24 — Twin ABI surfaces, doubled.** HarfBuzz presents the
  font model through per-platform font backends, and its main
  backend is *another library* (FreeType) — the pair is one model
  maintained across two libraries' ABIs, which is the structural
  reason they convert together. Field: one API, one payload both
  sides read.
- **P1/P3/P8, weaker:** FreeType's renderer selection and LCD
  modes are device-flavoured (P1-adjacent); both builds probe
  host features (HarfBuzz's meson feature detection, FreeType's
  per-platform `builds/` tree) — P3/P8 in build form.
- **Glyph 0 as a working state value (filed under P19's
  sequential-id family, zero-slot form, as in tokenizers):** glyph
  ids are sequential table indices, and id 0 (`.notdef`) is the
  slot "missing" falls into. The field build makes an unmapped
  character an explicit error instead.

**Candidate P-new: none proposed.** The pair's distinctive trait —
the font as a stored-table program — files squarely under P15,
with P23 covering the buffer mutation; proposing a new number
for it would double-count P15's own evidence.

## What the field build does instead

`text-field/` (see its README for the full ported/omitted lists):
the 26.6 fixed-point model as exact integer arithmetic; TrueType
outline expansion (implied on-curve rules) with exact rational
Bézier evaluation, bounding box, and signed area — one glyph
worked by hand (leaf contour → bbox (0,−32)–(64,32), area
−8192/3); and the shaping pipeline shape (cmap → ligature →
kern → landed buffer item records) over a constructed toy font
(`fi` ligature, `AV` kern, combined `fiAV` total advance 1570),
with ligature bits on the dynamic binary waveform and the
cross-process persistence gate checked.

## Scope boundary, plainly

Outline *geometry* and the shaping *pipeline shape* are ported;
pixels are not (no scan conversion), hinting programs are not
executed, no complex script's rule census is carried, no real
font file is read, and no output-identical claim is made against
either stock library on real fonts. The omissions, by name and
with sizes, are in `text-field/README.md`.
