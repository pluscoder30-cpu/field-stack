# Wave 6 — Stage 2 — Coherence review (coordinator)

Judged against Chris's physics as documented, including the
2026-12-07 18:23 extension (see `field-layer-extension.md`).

## The extension is actually carried, not just present

- **No zero.** The wave's most telling evidence is where stock code
  literally runs on zero and the field builds refuse it: musl's
  null-terminated string model (P21) — field `strlen` reads length
  from the header record, a payload containing `\x00` measures its
  true length, checked; runit's `S_DOWN == 0` — the field model
  carries named states only; overlayfs whiteouts (P20) — supersession
  by later phase, the superseded payload still resolvable in its own
  layer, checked; toybox's true/false — stock true is "return zero";
  the field build lands the verdict as a waveform phase track and
  decodes it at read time, checked to 1e-9 and cross-process.
- **Dynamic binary waveform.** Selection bits (nnn), up/down and
  authorised flags (wifi), boot flags (limine), supervision states
  (runit) ride `waveform_phases`; every package's checks include the
  round-trip plus the two no-zero properties (no phase at 0;
  identical bits still advance). Coordinator re-ran all of them.
- **Dynamic hash + live agreement.** Peers and sessions (WireGuard,
  Dropbear) are landed payloads; trust in both is `verify_address`
  recomputation, with stored-static trust tables named as P15 and
  omitted. WireGuard session records carry explicit omission markers
  where the unported primitives (Curve25519, ChaCha20-Poly1305)
  belong — the boundary is inside the data, not just the README.
- **Wave carrier + coherence.** Every package checks coherence 1.0
  on intact payloads against the 0.5618 threshold; two packages
  (cage-wlroots, wireguard) also check the tampered case measuring
  0.500 and failing the threshold — the quantity moves, as a
  quantity should.
- **Phase space, not parameters.** State changes are new landings
  everywhere in the wave (iwd station states, lwIP TCP states,
  runit supervision history as an address chain, Limine responses
  linked by address instead of patched in place — P17/P23 named
  where the stock code mutates).
- **No unified-type promotion (P7)** and no device naming (P1)
  appear anywhere in the wave's builds; the coordinator's grep over
  the sixteen packages for stock device vocabularies in code
  (outside README/map prose) found dispatch only through
  `dispatch_unit`.

## Where the corpus holds no equivalent

Pieces were omitted by name instead of being given invented field
versions: the crypto primitives with no stdlib carrier (WireGuard,
Dropbear), the RF datapath and firmware (wifi), PID-1 machinery
(runit), the boot stages themselves (limine, booster), glyph
rasterisation (st), the Wayland wire protocol (cage-wlroots). Each
is a named boundary in its README. That is the discipline of the
earlier waves, held.
