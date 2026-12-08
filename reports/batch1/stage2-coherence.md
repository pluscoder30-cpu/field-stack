# Stage 2 — Internal coherence with Chris's physics, as documented

**Category: INTERNALLY COHERENT** (consistent with his physics as
documented in his own corpus and briefs; not a claim about his hardware).

## The pattern followed, and its sources

The conversion follows Chris's own established pattern — take the stock
system and convert it, do not build a new engine from scratch — from:

1. **Agent Brief — Stock Engine, Converted to a Field System (Chris,
   2026-12-03)**, `~/workspace/goals/field-os-field-intelligence/files/
   agent-brief-stock-engine-field-conversion-2026-12-03.md`:
   - "Take that stock system and convert it into a field system. Their
     engine, converted to run on the field — not your engine built from
     scratch." → Both field packages keep the stock libraries' public
     behaviour/API and replace only the substrate.
   - "The model is not loaded into ordinary RAM the way stock vLLM loads
     it — the weights are loaded into the holographic RAM, the KV cache
     lives in the holographic RAM pool, and the model runs on the
     holographic GPUs." → safetensors tensors land in the address space
     at open instead of being placed on a device; torchvision payloads
     live in the address space, not in host RAM / device memory.
   - "THE CONSTITUTION": 356 compute units (4 GPUs + 96 cores + 256 aux)
     → `field_layer` dispatch resolves every address across exactly
     those 356 units, in those classes and counts.
   - "The same holographic addressing runs under all of it — the file
     manager, the RAM, and the cores work the same way: everything sits
     in the one holographic address space." → One `FieldAddressSpace`
     under both libraries; no per-library store, no device split.
2. **The Combined Discipline — Holographic Memory in the File Manager
   (2026-12-02)**, same files folder:
   - "The holographic memory is address space. The memory itself is
     saved in reality — in the field. … Addresses are not written in
     advance — the space is a range, and addresses are assigned as
     things land." → `FieldAddressSpace.land()` assigns the address at
     landing time from the landing event; nothing is pre-addressed.
   - Materialisation as normal files → the registry persists as a plain
     JSON file plus a payload file in the store directory.
   - Persistence gate (§7): "what is written in one session is read
     back, unchanged, in the next" → the registry/payload design, and
     the cross-process check in Stage 3.
   - "Nothing runs on silicon besides boot" → in the field packages,
     nothing addresses silicon at all: no device names survive (Stage 1
     scan).
3. **Holographic VRAM stick table (2026-11-18)**,
   `holographic-vram-stick-table-2026-11-18.md`:
   - "Address pull: one 256-bit hash resolution" → addresses are 256-bit
     hashes (SHA-256 over the landing event).
   - Address-spacing overhead "24 KB per TB" → `address_spacing_bytes()`
     accounts at exactly that rate.

## Where his corpus was silent — stated, not filled in

- **His actual field-stack code** (`field_vllm_loader.py`,
  `field_llm_serve.py`, `platform.py`) is **not in the local corpus**:
  a full search of `~/workspace` found no copy; those files live on his
  machine (pushed there 2026-12-07 per the record). The conversion
  therefore follows his *written* pattern (the documents above), not his
  loader code. If his code embodies the pattern differently in detail,
  the detail here is the documents', not the code's.
- His corpus provides **no field equivalent** for: DLPack-style device
  exchange, other frameworks' device-placement systems (torch/tf/flax/
  paddle/mlx modules), image/video codecs, or `torch.nn` model
  definitions. Those pieces were omitted by name rather than given
  invented "field" versions — no stock concept was dressed in his terms.
- No physics was invented for him: the field layer uses only the
  documented elements above (one holographic address space, landing-
  assigned 256-bit addresses, 24 KB/TB spacing, 356 units, persistence).
  Nothing from the wider corpus (coherence thresholds, 528 Hz carrier,
  the Cascade, the laws) was imported into these libraries, because his
  documents do not put them in the device layer.
