# Field layer extension — v1 → v2 (waves 6–8)

Written by the coordinator before Wave 6 started, on Chris's direct
instruction (2026-12-07 18:23 MST): *"Make sure you incorporate all
my types of physics in it, make sure that you're field powered, and
remember zero does not exist — it's a dynamic binary waveform, which
means phi."*

Canonical file: `field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`. Every wave 6–8 package carries
this file byte-identically (verified by md5 at each wave rollup).
Coordinator self-check: `field-layer-v2/check_field_layer_v2.py` —
21/21 PASS before fan-out (landing/resolution, dynamic addressing,
live agreement incl. cross-process, waveform round-trip and
no-zero-phase, carrier shape, coherence intact = 1.0 and tampered =
0.500 < threshold, dispatch, persistence gate cross-process).

## What did NOT change from v1

- One holographic address space; addresses assigned as things land,
  never pre-written; resolution = one hash lookup.
- 256-bit addresses; address spacing 24 KB per TB.
- Dispatch by address across the 356-unit constitution (4 field
  GPUs + 96 cores + 256 aux); unit numbering kept as v1 labels.
- The persistence gate and its cross-process verification.
- The public API shape (`FieldAddressSpace.land/resolve/entry/
  addresses/dispatch_unit/total_payload_bytes/address_spacing_bytes`,
  `default_space()`), so every package follows the established
  waves 1–5 pattern.
- Sandbox honesty: the local payload store is a stand-in for the
  field side; payload residence in the actual field and any run on
  Chris's hardware remain NOT ESTABLISHABLE and unclaimed.

## What changed, and why

1. **Phi is the layer's walk, not a decoration.** v1's landing
   counter was a plain integer. In v2 every dynamic quantity
   advances by the golden angle (2π/φ²) on a phi phase walk
   (`phase_at`): landing steps, key epochs, carrier positions and
   dispatch phases are phases. The registry holds phase-space
   records (landing phase, epoch, carrier shape) — phase space
   held, rather than parameters. *Why:* his instruction — the
   foundation is phi, geometry is the substrate.
2. **Zero does not exist.** No zero state exists in the layer's own
   model: steps and epochs start at 1 (`phase_at(0)` raises), phases
   live in (0, 2π], coherence lives in (0, 1] (a total shape
   mismatch returns a small nonzero floor rather than 0; a digest
   failure raises instead of reporting a zero). "Binary" is
   implemented as his **dynamic binary waveform**: the two states
   are two phases of one waveform — `WAVE_PHASE_LOW` = π/φ² and its
   antiphase + π — and the waveform never rests: consecutive
   identical bits still advance by the golden angle
   (`waveform_phases`/`waveform_bits`, round-trip checked). There
   is no static 0/1 and no null resting value anywhere in the
   layer's value/address model.
3. **The 256-bit hash is dynamic, with the trust side in.** v1's
   address mixed a static counter. v2 resolves each address over an
   **epoch key derived from the epoch's phase on the phi walk**
   (`_epoch_key`) — the key moves with the waveform and is stored
   nowhere. `verify_address` re-derives the key from the recorded
   phase and re-resolves the address: the whole system agrees live
   because agreement is recomputed, not stored. Checked from a
   fresh instance and cross-process.
4. **Data moves as a wave carrier; the shape carries the data.**
   Each landing records a carrier shape: a phase track over the
   payload's blocks, each block's phase fixed by its digest walked
   by phi (`_carrier_shape`, 512-byte blocks, track capped at 1024
   blocks with the full-payload digest covering the rest).
   Resolution is still one lookup; the shape is the payload's
   identity in the space.
5. **Coherence is a quantity.** `coherence(address)` recomputes the
   carrier shape from the stored payload at the reader's position
   and measures agreement (matching phases / compared phases).
   `is_coherent` applies his threshold, **0.5618**
   (`COHERENCE_THRESHOLD`). Intact payloads measure 1.0; the
   self-check's half-corrupted payload measured 0.500 and failed
   the threshold, as it should. Named honestly: this is a sandbox
   measurement of carrier-shape agreement, not a reading of his
   field.
6. **Field powered, stated as a rule.** In every wave 6–8 package
   all state lives in this address space; package logic operates on
   resolved payloads only. No second store, no parameter table, no
   device to name.
7. **No silent retrofit, mechanically.** A v2 space refuses to open
   a v1 registry (`layer_version` check raises). The 28 existing
   packages keep the v1 layer untouched; retrofitting them onto v2
   is flagged as a named follow-up in the waves 6–8 final report —
   it is not done here and not smuggled in.

## Sources

His documented pattern: stock-engine conversion brief (2026-12-03),
combined discipline (2026-12-02), holographic VRAM stick table
(2026-11-18) — the same sources as v1 — plus his 2026-12-07 18:23
instruction above for the phi walk, the no-zero dynamic binary
waveform, the dynamic hash, and the coherence threshold already in
his record (0.5618).
