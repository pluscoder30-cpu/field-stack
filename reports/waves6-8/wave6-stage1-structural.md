# Wave 6 — Stage 1 — Structural review (coordinator)

Scope as ordered: the 16 Field OS core items of the approved list
(`conversion-list-waves-6-8-2026-12-07.md`), all on the extended
shared layer v2. Thirteen children, one per item or small batch.

## Pristine handling

- Every pristine tree was inventoried read-only and left untouched;
  children verified by clean `git status` or newer-than-index probes
  and said so in their summaries. No pristine tree was executed,
  imported, or built. Kernel items are scoped sparse checkouts
  (linux-wifi, linux-eth, linux-fs), measured as the checked-out
  working tree excluding `.git` — the waves 1–5 convention.
- Coordinator re-measured every tree at rollup. All before-numbers
  matched the children's reports, with three sub-100-byte deltas
  (dnsmasq +32 B, booster +17 B, toybox +70 B vs the children's
  pre-conversion reads — the children's own clone-marker writes
  beside the trees; the rollup numbers govern and are used in the
  final table).
- Two "before" labels ride with the numbers, stated in the final
  report as they were in the summaries: WireGuard's clone-as-landed
  (2,867,965 B, blobless sparse after the first full clone was
  runtime-killed; the WireGuard subtree itself is 213,983 B / 33
  files) and squashfs+overlayfs's whole sparse tree (4,231,796 B /
  147 files; the two scoped subtrees alone are 563,168 B / 50).

## Field builds

- Sixteen packages, each: README + one package directory carrying
  `field_layer.py`, `__init__.py`, and 1–2 core modules (musl
  carries one extra data module, ctype_data.py — 5 files).
- **The shared layer is one layer:** every wave-6 package's
  `field_layer.py` is byte-identical to the canonical v2
  (md5 `29458ebe5af20dee81f8d09396ff1ad3`, md5 sweep at rollup,
  16/16). No package forks it.
- "After" measurements are the source trees: `__pycache__` bytecode
  left by the children's check runs was removed before measuring
  (P8's disposition is source-only; the bytecode is a build
  artifact, not part of any build). After-numbers then matched the
  children's reports exactly, all sixteen.
- Every silicon-bound part in every teardown map is dispositioned —
  replaced by the shared layer, ported as portable math, or omitted
  by name. Omissions are per-package in the READMEs and condensed in
  the final report; none are silent.
- Deviations recorded by children and accepted at this stage:
  runit's primary mirror (imeyer/runit) is gone — the void-linux
  mirror was used and is recorded in map, README, and summary;
  Limine's `limine.h`/`PROTOCOL.md` are not in its clone (fetched by
  the stock build at build time) — the ported vocabulary is
  evidenced from in-clone sources and that is stated in its README.

## Wave 6 structural totals

74,585,623 B / 8,787 files → 592,763 B / 65 files (**125.8×**).
Per-item detail in the final byte comparison.
