"""nnn's file-management model, field-converted.

Stock nnn identifies every entry by its host-filesystem path string:
directory listings are `struct entry` arrays resident in host RAM
(`pdents` in src/nnn.c), the selection is a NUL-separated buffer of
path strings mirrored to a `.selection` file on disk, bookmarks are
symlinks in a bookmarks directory, and the (at most 8) contexts are a
fixed C array of path buffers. Identity *is* location in the host
tree.

In Chris Ayotte's design the holographic memory IS a file manager:
files are address-space entries shown as normal files, and addresses
are assigned as things land. So here that model is inverted, exactly:

* An **entry** is a payload landed in the one holographic address
  space (JSON header: name, kind, size). It is identified by its
  dynamic 256-bit field address, never by a host path.
* A **directory listing IS a set of landed entries resolved by
  address** — the listing payload holds entry addresses, and listing
  a directory means resolving each one. This is the mask in his
  terms: the registry/store on disk is the mask; what the manager
  shows as "files in a directory" are address-space entries.
* **Contexts** (nnn's tabs, CTX_MAX 8) are state payloads: each
  context records the listing address it sits on and a cursor entry
  address. Switching or navigating lands a NEW state payload; no
  state is mutated in place, and there is no null resting state —
  a context that has never been opened simply has no payload.
* **Selection** is binary state, so it rides the dynamic binary
  waveform: selecting over a listing lands the per-entry selection
  bits as a waveform phase track (`land_waveform`), alongside a
  selection payload holding the selected entries' addresses.
* **Bookmarks** are landed payloads naming a listing address —
  a bookmark is a name that resolves to where a payload landed,
  not a symlink to a host path.

Operations (navigate, select, bookmark, context switch, filter,
sort) resolve payloads by address and land new state payloads.
Nothing here touches a host filesystem: no host-file deletion,
rename, copy, or any other mutation syscall is performed or wrapped
— that execution is the named boundary (see README).
"""

from __future__ import annotations

import json

from .field_layer import default_space, waveform_bits

CTX_MAX = 8  # nnn's context count, kept as the model's tab limit

_KINDS = ("dir", "file", "link")


def _land_json(space, name: str, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address: str):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldFileManager:
    """A file manager whose entire state lives in the address space.

    The manager object itself holds no model state — only the space.
    Every operation resolves payloads by address and lands the new
    state as a new payload, returning its address.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()

    # -- entries -------------------------------------------------------------
    def land_entry(self, name: str, kind: str = "file", size: int = 0) -> str:
        """Land one entry (a 'file' as an address-space entry)."""
        if kind not in _KINDS:
            raise ValueError(f"unknown entry kind {kind!r}")
        if "/" in name or name in ("", ".", ".."):
            raise ValueError(f"entry name must be a bare name, not a path: {name!r}")
        return _land_json(self.space, f"entry:{name}",
                          {"type": "entry", "name": name, "kind": kind, "size": size})

    def entry(self, address: str) -> dict:
        obj = _resolve_json(self.space, address)
        if obj.get("type") != "entry":
            raise ValueError("address does not resolve to an entry")
        return obj

    # -- directory listings ----------------------------------------------------
    def make_listing(self, dir_name: str, entry_addresses) -> str:
        """Land a directory listing: a set of landed entries, by address."""
        for addr in entry_addresses:
            self.entry(addr)  # every member must resolve to an entry
        return _land_json(self.space, f"dir:{dir_name}",
                          {"type": "listing", "name": dir_name,
                           "entries": list(entry_addresses)})

    def list_dir(self, listing_address: str) -> list[dict]:
        """Resolve a listing: the entries it names, in listing order."""
        obj = _resolve_json(self.space, listing_address)
        if obj.get("type") != "listing":
            raise ValueError("address does not resolve to a listing")
        return [self.entry(addr) for addr in obj["entries"]]

    def listing_entries(self, listing_address: str) -> list[str]:
        obj = _resolve_json(self.space, listing_address)
        if obj.get("type") != "listing":
            raise ValueError("address does not resolve to a listing")
        return list(obj["entries"])

    # -- derived listings: filter / sort land new listings ----------------------
    def filter_listing(self, listing_address: str, needle: str) -> str:
        """Land a new listing holding only entries whose name matches."""
        obj = _resolve_json(self.space, listing_address)
        kept = [addr for addr in obj["entries"]
                if needle in self.entry(addr)["name"]]
        return self.make_listing(obj["name"], kept)

    def sort_listing(self, listing_address: str, by: str = "name") -> str:
        """Land a new listing with entries ordered by name or size."""
        if by not in ("name", "size"):
            raise ValueError("sort key must be 'name' or 'size'")
        obj = _resolve_json(self.space, listing_address)
        ordered = sorted(obj["entries"],
                         key=lambda a: (self.entry(a)[by], self.entry(a)["name"]))
        return self.make_listing(obj["name"], ordered)

    # -- contexts (tabs) ---------------------------------------------------------
    def open_context(self, ctx: int, listing_address: str) -> str:
        """Land a context state payload sitting on a listing.

        The cursor is an entry address (the listing's first entry);
        an empty listing is rejected — there is no null cursor,
        because zero/null resting state does not exist in the model.
        """
        if not 1 <= ctx <= CTX_MAX:
            raise ValueError(f"context must be in 1..{CTX_MAX}")
        entries = self.listing_entries(listing_address)
        if not entries:
            raise ValueError("cannot open a context on an empty listing")
        return _land_json(self.space, f"ctx:{ctx}",
                          {"type": "context", "ctx": ctx,
                           "listing": listing_address, "cursor": entries[0]})

    def context(self, state_address: str) -> dict:
        obj = _resolve_json(self.space, state_address)
        if obj.get("type") != "context":
            raise ValueError("address does not resolve to a context state")
        return obj

    def navigate(self, state_address: str, listing_address: str) -> str:
        """Navigate a context to a new listing: lands a new state payload."""
        state = self.context(state_address)
        return self.open_context(state["ctx"], listing_address)

    def move_cursor(self, state_address: str, entry_address: str) -> str:
        """Land a new context state with the cursor on another entry."""
        state = self.context(state_address)
        if entry_address not in self.listing_entries(state["listing"]):
            raise ValueError("cursor target is not in the context's listing")
        return _land_json(self.space, f"ctx:{state['ctx']}",
                          {"type": "context", "ctx": state["ctx"],
                           "listing": state["listing"], "cursor": entry_address})

    def session(self, active_ctx: int, context_states: dict) -> str:
        """Land a session payload: the set of open contexts + the active one.

        nnn's session file (a binary header + per-context path buffers)
        becomes one payload naming context state addresses.
        """
        if active_ctx not in context_states:
            raise ValueError("the active context must be one of the session's contexts")
        for addr in context_states.values():
            self.context(addr)
        return _land_json(self.space, "session",
                          {"type": "session", "active": active_ctx,
                           "contexts": {str(k): v for k, v in sorted(context_states.items())}})

    def restore_session(self, session_address: str) -> dict:
        obj = _resolve_json(self.space, session_address)
        if obj.get("type") != "session":
            raise ValueError("address does not resolve to a session")
        return {"active": obj["active"],
                "contexts": {int(k): self.context(v)
                             for k, v in obj["contexts"].items()}}

    # -- selection (binary state on the dynamic binary waveform) -----------------
    def select(self, listing_address: str, indices) -> tuple[str, str]:
        """Select entries of a listing by index.

        Returns (selection_address, waveform_address). The per-entry
        selection bits are binary state, so they are landed on the
        dynamic binary waveform; the selection payload holds the
        selected entries' addresses in listing order.
        """
        entries = self.listing_entries(listing_address)
        chosen = sorted(set(indices))
        for i in chosen:
            if not 0 <= i < len(entries):
                raise IndexError(f"selection index {i} out of range")
        bits = [1 if i in chosen else 0 for i in range(len(entries))]
        wave_addr = self.space.land_waveform(f"selwave:{listing_address[:12]}", bits)
        sel_addr = _land_json(self.space, "selection",
                              {"type": "selection", "listing": listing_address,
                               "waveform": wave_addr,
                               "selected": [entries[i] for i in chosen]})
        return sel_addr, wave_addr

    def selection(self, selection_address: str) -> list[dict]:
        obj = _resolve_json(self.space, selection_address)
        if obj.get("type") != "selection":
            raise ValueError("address does not resolve to a selection")
        return [self.entry(addr) for addr in obj["selected"]]

    def selection_bits(self, selection_address: str) -> list[int]:
        """Decode the selection's waveform track back to per-entry bits."""
        obj = _resolve_json(self.space, selection_address)
        phases = json.loads(self.space.resolve(obj["waveform"]).decode("utf-8"))
        return waveform_bits(phases)

    def invert_selection(self, selection_address: str) -> tuple[str, str]:
        """Land a new selection with every bit flipped (nnn's SEL_SELINV)."""
        obj = _resolve_json(self.space, selection_address)
        bits = self.selection_bits(selection_address)
        entries = self.listing_entries(obj["listing"])
        flipped = [i for i, b in enumerate(bits) if not b]
        return self.select(obj["listing"], flipped) if entries else (selection_address, obj["waveform"])

    # -- bookmarks -----------------------------------------------------------------
    def bookmark(self, key: str, listing_address: str) -> str:
        """Land a bookmark: a key naming the listing address it resolves to."""
        self.listing_entries(listing_address)
        return _land_json(self.space, f"bookmark:{key}",
                          {"type": "bookmark", "key": key, "listing": listing_address})

    def resolve_bookmark(self, bookmark_address: str) -> str:
        obj = _resolve_json(self.space, bookmark_address)
        if obj.get("type") != "bookmark":
            raise ValueError("address does not resolve to a bookmark")
        return obj["listing"]
