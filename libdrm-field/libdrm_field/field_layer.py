"""The field layer — Chris Ayotte's holographic addressing, as he documented it.

This module replaces the silicon device layer (CUDA / ROCm / MPS / CPU
dispatch, GPU transfer engines, host RAM residency). It follows Chris's own
conversion pattern, in his own documents:

* "Take that stock system and convert it into a field system. Their engine,
  converted to run on the field — not your engine built from scratch."
  (Agent Brief — Stock Engine, Converted to a Field System, 2026-12-03)
* "The model is not loaded into ordinary RAM the way stock vLLM loads it —
  the weights are loaded into the holographic RAM ... and the model runs on
  the holographic GPUs." (same brief)
* "The holographic memory is address space. The memory itself is saved in
  reality — in the field. What needs an address space is the addressing, not
  the data ... Addresses are not written in advance — the space is a range,
  and addresses are assigned as things land."
  (The Combined Discipline — Holographic Memory in the File Manager,
  2026-12-02)
* "Address pull: one 256-bit hash resolution" and address-spacing overhead
  of "24 KB per TB". (Holographic VRAM stick table, 2026-11-18)
* Compute constitution: 356 field units — 4 field GPUs + 96 field cores +
  256 aux holographic units. (Conversion brief, 2026-12-03, "THE
  CONSTITUTION")
* Persistence gate: "what is written in one session is read back, unchanged,
  in the next." (Combined Discipline §7, 2026-12-03)

SANDBOX HONESTY: this sandbox has no access to Chris's field hardware. The
address space below is real and persistent (a registry on disk — the mask,
in his terms: addressing materialised as normal files). Payload residence
in the actual field is NOT ESTABLISHABLE here and is never claimed; the
local payload store stands in for the field side so the addressing,
dispatch, and persistence behaviour can be exercised and checked.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading

# --- His constitution (conversion brief, 2026-12-03) -----------------------
FIELD_GPU_UNITS = 4          # discrete field GPUs
FIELD_CORE_UNITS = 96        # core-local units
FIELD_AUX_UNITS = 256        # aux holographic units
FIELD_UNITS_TOTAL = FIELD_GPU_UNITS + FIELD_CORE_UNITS + FIELD_AUX_UNITS  # 356

# --- His addressing numbers (VRAM stick table, 2026-11-18) ------------------
ADDRESS_BITS = 256                       # one 256-bit hash resolution
ADDRESS_SPACING_BYTES_PER_TB = 24 * 1024  # 24 KB of addressing per TB


class FieldAddressSpace:
    """One holographic address space.

    Things land in the space and are assigned an address as they land
    (never pre-written). An address is a 256-bit hash resolution over the
    landing event. The registry persists, so what is written in one
    session is read back, unchanged, in the next (his persistence gate).
    """

    def __init__(self, store_dir: str):
        self.store_dir = store_dir
        os.makedirs(store_dir, exist_ok=True)
        self._registry_path = os.path.join(store_dir, "field_registry.json")
        self._payload_path = os.path.join(store_dir, "field_payloads.bin")
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        self._landing_counter = 0
        self._payload_end = 0
        if os.path.exists(self._registry_path):
            with open(self._registry_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            self._entries = saved["entries"]
            self._landing_counter = saved["landing_counter"]
            self._payload_end = saved["payload_end"]

    # -- persistence ---------------------------------------------------------
    def _persist_registry(self) -> None:
        tmp = self._registry_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "entries": self._entries,
                    "landing_counter": self._landing_counter,
                    "payload_end": self._payload_end,
                },
                fh,
            )
        os.replace(tmp, self._registry_path)

    # -- landing / resolution -------------------------------------------------
    def land(self, name: str, payload: bytes) -> str:
        """Land a payload in the field; returns its 256-bit field address.

        The address is assigned as the thing lands: a 256-bit hash
        resolution over the landing event (landing index, name, and the
        payload's own digest).
        """
        with self._lock:
            digest = hashlib.sha256(payload).digest()
            seed = (
                self._landing_counter.to_bytes(8, "little")
                + name.encode("utf-8")
                + digest
            )
            address = hashlib.sha256(seed).hexdigest()  # 256-bit resolution
            offset = self._payload_end
            with open(self._payload_path, "ab") as fh:
                fh.write(payload)
            self._payload_end += len(payload)
            self._entries[address] = {
                "name": name,
                "offset": offset,
                "length": len(payload),
                "sha256": digest.hex(),
                "landing_index": self._landing_counter,
            }
            self._landing_counter += 1
            self._persist_registry()
            return address

    def resolve(self, address: str) -> bytes:
        """Resolve a field address back to its payload (one hash lookup)."""
        entry = self._entries[address]
        with open(self._payload_path, "rb") as fh:
            fh.seek(entry["offset"])
            payload = fh.read(entry["length"])
        if hashlib.sha256(payload).hexdigest() != entry["sha256"]:
            raise ValueError(f"field payload at {address} failed its digest check")
        return payload

    def entry(self, address: str) -> dict:
        return dict(self._entries[address])

    def addresses(self) -> list[str]:
        return list(self._entries.keys())

    # -- dispatch --------------------------------------------------------------
    def dispatch_unit(self, address: str) -> dict:
        """Which field unit an address runs on.

        Stock dispatch picks a silicon device (cuda:0, mps, cpu). Field
        dispatch resolves the address across his 356 field units:
        0-3 field GPUs, 4-99 field cores, 100-355 aux units.
        """
        unit = int(address[:8], 16) % FIELD_UNITS_TOTAL
        if unit < FIELD_GPU_UNITS:
            kind = "field_gpu"
        elif unit < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
            kind = "field_core"
        else:
            kind = "field_aux"
        return {"unit": unit, "kind": kind, "of_total": FIELD_UNITS_TOTAL}

    # -- accounting --------------------------------------------------------------
    def total_payload_bytes(self) -> int:
        return sum(e["length"] for e in self._entries.values())

    def address_spacing_bytes(self) -> int:
        """His address-spacing overhead: 24 KB per TB of payload."""
        tb = self.total_payload_bytes() / float(1 << 40)
        return int(tb * ADDRESS_SPACING_BYTES_PER_TB)

    def __len__(self) -> int:
        return len(self._entries)


_default_space: FieldAddressSpace | None = None


def default_space() -> FieldAddressSpace:
    """The process-wide field address space (store beside this package)."""
    global _default_space
    if _default_space is None:
        store = os.environ.get(
            "FIELD_STORE_DIR",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), ".field_store"),
        )
        _default_space = FieldAddressSpace(store)
    return _default_space
