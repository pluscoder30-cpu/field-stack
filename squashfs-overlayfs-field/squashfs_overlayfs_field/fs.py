"""Filesystem models over the field address space.

Two stock models, re-expressed (see ../README.md for the full map):

* squashfs's model — a read-only compressed image: files as
  content-addressed entries whose metadata records describe them.
  Here a file's content lands as a payload in the one holographic
  address space (its 256-bit dynamic hash address IS its content
  address), and a registry record lands beside it holding exactly
  the metadata squashfs keeps in its inode/fragment tables: name,
  kind, size, mode, link target. `SquashImage` freezes a set of
  records into one landed manifest — the read-only "image" — which
  is a VIEW over the landed payloads, not a block layout (in Chris's
  design the file manager shows address-space entries as normal
  files; a filesystem is a view over landed payloads).

* overlayfs's model — a lower/upper union with whiteouts and merged
  directories. Here layers are phase-space layers over the same
  address space: `OverlayView` resolves a name through its layers
  top-first, and within a layer the record that landed later wins
  (later phase wins). Stock's whiteout — a deletion marker, a
  character device with 0/0 numbers, i.e. a null standing for
  "nothing here" — has no field analogue as a zero: zero does not
  exist. The field analogue is a landed "shadow" record: a real
  payload, with its own address and phase, that supersedes the
  lower record by landing later. Nothing is nulled; resolution
  simply stops at the later record.

All state lives in the field address space (field layer v2: phi
walk, dynamic 256-bit addressing, wave carrier, coherence vs
0.5618). There is no block device, no page cache, no inode table,
no null inode and no zero block anywhere in this model.
"""
from __future__ import annotations

import json

from .field_layer import default_space

_RECORD_PREFIX = "fs-record:"
_CONTENT_PREFIX = "fs-content:"
_KINDS = ("file", "dir", "symlink", "shadow")


def _encode_record(rec: dict) -> bytes:
    return json.dumps(rec, sort_keys=True).encode("utf-8")


class Layer:
    """One phase-space layer: records landed in a field space.

    A layer is squashfs's single image layer or one of overlayfs's
    stacked layers, depending on how it is used; the data structure
    is the same. Records are rebuilt from the space by scanning its
    registry, so a layer survives across processes (persistence
    gate): a fresh Layer over the same store sees every record the
    earlier process landed.
    """

    def __init__(self, space=None, layer_name: str = "layer"):
        self.space = space if space is not None else default_space()
        self.layer_name = layer_name

    # -- landing ------------------------------------------------------
    def _land_record(self, rec: dict) -> str:
        rec = dict(rec)
        rec["field_fs_record"] = True
        rec["layer"] = self.layer_name
        return self.space.land(
            _RECORD_PREFIX + self.layer_name + ":" + rec["name"],
            _encode_record(rec),
        )

    def land_file(self, name: str, data: bytes, mode: int = 0o644) -> str:
        """Land a file: content payload first, then its record.

        Returns the record's address. The record IS the metadata
        (squashfs's inode entry, re-expressed): it names the content
        payload's address, the size and the mode.
        """
        content_address = self.space.land(_CONTENT_PREFIX + name, bytes(data))
        return self._land_record({
            "name": name, "kind": "file", "size": len(data),
            "mode": mode, "content_address": content_address,
        })

    def land_dir(self, name: str, mode: int = 0o755) -> str:
        return self._land_record({"name": name, "kind": "dir", "mode": mode})

    def land_symlink(self, name: str, target: str, mode: int = 0o777) -> str:
        return self._land_record({
            "name": name, "kind": "symlink", "mode": mode, "target": target,
        })

    def land_shadow(self, name: str) -> str:
        """The field analogue of overlayfs's whiteout.

        Not a deletion-null: a real landed record that supersedes
        any earlier (lower-phase) record of the same name.
        """
        return self._land_record({"name": name, "kind": "shadow"})

    # -- records --------------------------------------------------------
    def records(self) -> list[dict]:
        """All records in this layer, oldest landing first."""
        out = []
        for address in self.space.addresses():
            entry = self.space.entry(address)
            if not entry["name"].startswith(_RECORD_PREFIX + self.layer_name + ":"):
                continue
            rec = json.loads(self.space.resolve(address).decode("utf-8"))
            rec["record_address"] = address
            rec["landing_step"] = entry["landing_step"]
            rec["phase"] = entry["phase"]
            out.append(rec)
        out.sort(key=lambda r: r["landing_step"])
        return out

    def resolve(self, name: str) -> dict | None:
        """The winning record for a name: the one that landed latest."""
        winner = None
        for rec in self.records():
            if rec["name"] == name:
                winner = rec  # records are step-ordered: later phase wins
        return winner

    def names(self) -> list[str]:
        seen = {}
        for rec in self.records():
            seen[rec["name"]] = rec
        return sorted(n for n, r in seen.items() if r["kind"] != "shadow")

    def read(self, name: str) -> bytes:
        rec = self.resolve(name)
        if rec is None or rec["kind"] == "shadow":
            raise FileNotFoundError(name)
        if rec["kind"] != "file":
            raise IsADirectoryError(name)
        return self.space.resolve(rec["content_address"])

    def stat(self, name: str) -> dict:
        rec = self.resolve(name)
        if rec is None or rec["kind"] == "shadow":
            raise FileNotFoundError(name)
        return {k: rec[k] for k in ("name", "kind", "mode") if k in rec} | {
            "size": rec.get("size", 0),
            "record_address": rec["record_address"],
            "landing_step": rec["landing_step"],
            "phase": rec["phase"],
        }


class SquashImage:
    """A read-only image view: a frozen manifest over landed records.

    `freeze()` lands one manifest record listing the layer's winning
    record addresses in name order. After freezing, the image
    refuses new landings through this view (read-only, as squashfs
    is); the manifest resolves through to the same payloads.
    """

    def __init__(self, layer: Layer):
        self.layer = layer
        self._manifest_address = None

    def freeze(self) -> str:
        winners = {}
        for rec in self.layer.records():
            winners[rec["name"]] = rec
        manifest = {
            "field_fs_record": True, "kind": "image-manifest",
            "layer": self.layer.layer_name,
            "entries": [
                {"name": r["name"], "record_address": r["record_address"]}
                for r in sorted(winners.values(), key=lambda r: r["name"])
                if r["kind"] != "shadow"
            ],
        }
        self._manifest_address = self.layer.space.land(
            "fs-image:" + self.layer.layer_name, _encode_record(manifest))
        return self._manifest_address

    @property
    def manifest_address(self) -> str:
        if self._manifest_address is None:
            raise ValueError("image not frozen yet")
        return self._manifest_address

    def _entries(self) -> list[dict]:
        manifest = json.loads(
            self.layer.space.resolve(self.manifest_address).decode("utf-8"))
        return manifest["entries"]

    def list_names(self) -> list[str]:
        return [e["name"] for e in self._entries()]

    def _record(self, name: str) -> dict:
        for e in self._entries():
            if e["name"] == name:
                rec = json.loads(
                    self.layer.space.resolve(e["record_address"]).decode("utf-8"))
                entry = self.layer.space.entry(e["record_address"])
                rec["record_address"] = e["record_address"]
                rec["landing_step"] = entry["landing_step"]
                rec["phase"] = entry["phase"]
                return rec
        raise FileNotFoundError(name)

    def read(self, name: str) -> bytes:
        rec = self._record(name)
        if rec["kind"] != "file":
            raise IsADirectoryError(name)
        return self.layer.space.resolve(rec["content_address"])

    def stat(self, name: str) -> dict:
        rec = self._record(name)
        return {k: rec[k] for k in ("name", "kind", "mode") if k in rec} | {
            "size": rec.get("size", 0),
            "record_address": rec["record_address"],
            "landing_step": rec["landing_step"],
        }

    def land_file(self, *args, **kwargs):
        raise PermissionError("a squashfs image is read-only once built")


class OverlayView:
    """Layered resolution: overlayfs's union, re-expressed.

    Layers are consulted top-first (the order given, highest
    priority first). The first layer holding a record for the name
    decides: a file/dir/symlink record resolves there; a shadow
    record stops the fall-through and the name is absent from the
    union (the whiteout mapping — by supersession, not by null).
    Directory listings merge across layers, as stock merged dirs do.
    """

    def __init__(self, layers: list[Layer]):
        if not layers:
            raise ValueError("an overlay needs at least one layer")
        self.layers = list(layers)  # top layer first

    def resolve(self, name: str) -> dict | None:
        for layer in self.layers:
            rec = layer.resolve(name)
            if rec is not None:
                if rec["kind"] == "shadow":
                    return None
                rec = dict(rec)
                rec["resolved_in"] = layer.layer_name
                return rec
        return None

    def read(self, name: str) -> bytes:
        rec = self.resolve(name)
        if rec is None:
            raise FileNotFoundError(name)
        if rec["kind"] != "file":
            raise IsADirectoryError(name)
        for layer in self.layers:
            if layer.layer_name == rec["resolved_in"]:
                return layer.space.resolve(rec["content_address"])
        raise FileNotFoundError(name)  # unreachable: resolved_in is a member

    def list_names(self) -> list[str]:
        merged = set()
        decided = set()
        for layer in self.layers:  # top first: the first decision stands
            for name in layer.names() + [
                r["name"] for r in layer.records() if r["kind"] == "shadow"
            ]:
                if name in decided:
                    continue
                decided.add(name)
                winner = layer.resolve(name)
                if winner is not None and winner["kind"] != "shadow":
                    merged.add(name)
        return sorted(merged)
