"""Booster's initramfs image model, field-converted.

Stock booster (generator/image.go) assembles the early-userspace
image as a cpio "newc" blob streamed through a compressor by a Go
program that interrogates the host: it walks /lib/modules for the
running kernel, resolves module dependencies from modules.dep /
modules.alias, embeds the /init binary and a generated
/etc/booster.init.yaml, and writes one archive file.

Here the image is a phase-space record, not a blob: every entry of
the early-userspace file set — regular files, directories, symlinks,
the module LIST (names + dependency edges + force-load flags; the
.ko binaries themselves are omitted by name, see README), and the
boot config — lands as its own payload in the one holographic
address space (field layer v2: phi walk, dynamic 256-bit addressing,
wave carrier, coherence vs 0.5618, zero does not exist). The image
manifest is a landed index payload; an image IS the set of its
landed entries, resolved by address.

The one piece of stock format mathematics that is genuinely
portable — the cpio "newc" archive format itself — is ported for
real below (newc_encode / newc_decode), so a manifest can be
serialised to and parsed from the exact byte format the kernel
unpacks. That is format math, not booting: nothing here boots.
"""
from __future__ import annotations

import json

from .field_layer import default_space

# --- cpio "newc" format (portable format math, ported for real) --------------
#
# Layout per entry (all numeric fields are 8 ASCII hex digits):
#   magic "070701" | ino | mode | uid | gid | nlink | mtime |
#   filesize | devmajor | devminor | rdevmajor | rdevminor |
#   namesize | check                                  (110 bytes total)
# then the name (namesize bytes, NUL-terminated), header+name padded
# to a 4-byte boundary, then filesize bytes of data, data padded to a
# 4-byte boundary. The archive ends with a "TRAILER!!!" entry and is
# padded to a 512-byte block.

NEWC_MAGIC = b"070701"
NEWC_TRAILER = "TRAILER!!!"

TYPE_REG = 0o100000
TYPE_DIR = 0o040000
TYPE_SYMLINK = 0o120000
TYPE_FIFO = 0o010000
TYPE_CHAR = 0o020000
TYPE_BLOCK = 0o060000
TYPE_SOCK = 0o140000
_TYPE_MASK = 0o170000


def _hex8(value: int) -> bytes:
    return ("%08x" % (value & 0xFFFFFFFF)).encode("ascii")


def _pad4(n: int) -> int:
    return (4 - (n % 4)) % 4


def newc_encode(entries) -> bytes:
    """Serialise entry dicts to a newc archive.

    Each entry: {"name": str, "mode": int (type bits | permission
    bits), "data": bytes}. ino is assigned sequentially from 1
    (zero does not exist — the first inode is 1, as on a real fs);
    uid/gid/mtime/dev/rdev/check are 0 in the header fields, which is
    the format's own encoding, not a field-layer value.
    """
    out = bytearray()
    ino = 1
    for e in entries:
        name = e["name"].encode("utf-8")
        data = e.get("data", b"")
        namesize = len(name) + 1
        fields = [
            ino, e["mode"], 0, 0, 1, 0, len(data), 0, 0, 0, 0, namesize, 0,
        ]
        out += NEWC_MAGIC
        for f in fields:
            out += _hex8(f)
        out += name + b"\x00"
        out += b"\x00" * _pad4(110 + namesize)
        out += data
        out += b"\x00" * _pad4(len(data))
        ino += 1
    # trailer
    name = NEWC_TRAILER.encode("ascii")
    namesize = len(name) + 1
    fields = [ino, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, namesize, 0]
    out += NEWC_MAGIC
    for f in fields:
        out += _hex8(f)
    out += name + b"\x00"
    out += b"\x00" * _pad4(110 + namesize)
    out += b"\x00" * ((512 - (len(out) % 512)) % 512)
    return bytes(out)


def newc_decode(blob: bytes) -> list:
    """Parse a newc archive back into entry dicts (trailer excluded)."""
    entries = []
    pos = 0
    while True:
        if blob[pos:pos + 6] != NEWC_MAGIC:
            raise ValueError("bad newc magic at offset %d" % pos)
        vals = [
            int(blob[pos + 6 + 8 * i: pos + 14 + 8 * i], 16) for i in range(13)
        ]
        (_ino, mode, _uid, _gid, _nlink, _mtime, filesize,
         _dmaj, _dmin, _rmaj, _rmin, namesize, _check) = vals
        name = blob[pos + 110: pos + 110 + namesize - 1].decode("utf-8")
        data_start = pos + 110 + namesize + _pad4(110 + namesize)
        data = blob[data_start: data_start + filesize]
        if name == NEWC_TRAILER:
            break
        entries.append({"name": name, "mode": mode, "data": data})
        pos = data_start + filesize + _pad4(filesize)
    return entries


# --- the field image model -----------------------------------------------------

def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _get(space, addr):
    return json.loads(space.resolve(addr).decode("utf-8"))


class ImageManifest:
    """An initramfs image as a set of landed entries.

    The manifest index is itself a landed payload; this object holds
    only the current index address. Every mutation lands a new index
    (nothing is edited in place, nothing is deleted — superseded
    indexes remain in the space, as landed history).
    """

    def __init__(self, space=None):
        self.space = space or default_space()
        self.index_address = _land(
            self.space, "booster:manifest",
            {"kind": "manifest", "entries": {}, "config": None, "modules": {}})

    @classmethod
    def from_index_address(cls, addr, space=None):
        o = cls.__new__(cls)
        o.space = space or default_space()
        o.index_address = addr
        return o

    def _index(self):
        return _get(self.space, self.index_address)

    def _save(self, idx):
        self.index_address = _land(self.space, "booster:manifest", idx)

    # -- file set ------------------------------------------------------------
    def _add_entry(self, path, kind, mode, data=None, target=None):
        rec = {"kind": kind, "path": path, "mode": mode}
        if kind == "file":
            rec["size"] = len(data)
        if kind == "symlink":
            rec["target"] = target
        addr = _land(self.space, "booster:entry:" + path, rec)
        payload_addr = None
        if kind == "file":
            payload_addr = self.space.land("booster:payload:" + path, data)
        idx = self._index()
        idx["entries"][path] = {"record": addr, "payload": payload_addr}
        self._save(idx)
        return addr

    def add_file(self, path, content: bytes, mode=0o644):
        """Land one regular file of the early-userspace set."""
        return self._add_entry(path, "file", TYPE_REG | mode, data=content)

    def add_dir(self, path, mode=0o755):
        return self._add_entry(path, "dir", TYPE_DIR | mode)

    def add_symlink(self, path, target):
        return self._add_entry(path, "symlink", TYPE_SYMLINK | 0o777, target=target)

    def file_bytes(self, path) -> bytes:
        """Resolve a landed file entry back to its content bytes."""
        idx = self._index()
        slot = idx["entries"][path]
        return self.space.resolve(slot["payload"])

    def entry(self, path) -> dict:
        idx = self._index()
        return _get(self.space, idx["entries"][path]["record"])

    def entry_address(self, path) -> str:
        return self._index()["entries"][path]["record"]

    def paths(self) -> list:
        return sorted(self._index()["entries"].keys())

    # -- module list -----------------------------------------------------------
    def add_module(self, name, deps=(), force_load=False):
        """Land one module-list record: name + dependency edges.

        This is booster's module LIST (what generator/kmod.go
        resolves out of modules.dep/modules.softdep) as a landed
        record. The .ko binary itself is NOT landed — kernel module
        binaries are omitted by name (see README).
        """
        rec = {"kind": "module", "name": name,
               "deps": list(deps), "force_load": bool(force_load)}
        addr = _land(self.space, "booster:module:" + name, rec)
        idx = self._index()
        idx["modules"][name] = addr
        self._save(idx)
        return addr

    def module(self, name) -> dict:
        idx = self._index()
        return _get(self.space, idx["modules"][name])

    def module_closure(self, names) -> list:
        """Dependency closure of `names`, dependencies first.

        The same resolution generator/kmod.go performs over
        modules.dep (resolveDependencies), done over landed module
        records instead of a host /lib/modules tree. Order is a
        deterministic topological order: depth-first, deps before
        dependents, each module once.
        """
        order, seen, visiting = [], set(), set()

        def visit(n):
            if n in seen:
                return
            if n in visiting:
                raise ValueError("module dependency cycle at %r" % n)
            visiting.add(n)
            for d in self.module(n)["deps"]:
                visit(d)
            visiting.discard(n)
            seen.add(n)
            order.append(n)

        for n in names:
            visit(n)
        return order

    def force_load_list(self) -> list:
        idx = self._index()
        return sorted(n for n, a in idx["modules"].items()
                      if _get(self.space, a)["force_load"])

    # -- boot config -------------------------------------------------------------
    def set_config(self, config: dict):
        """Land the boot config (the /etc/booster.init.yaml analogue).

        The config is data — a dict of the generator's config surface
        (modules_force_load, compression, mount_timeout, feature
        flags) — landed as one payload and referenced by address from
        the manifest. No YAML library: JSON is the payload encoding,
        the config content is what is ported.
        """
        addr = _land(self.space, "booster:config", {"kind": "config", **config})
        idx = self._index()
        idx["config"] = addr
        self._save(idx)
        return addr

    def config(self):
        idx = self._index()
        if idx["config"] is None:
            return None
        return _get(self.space, idx["config"])

    # -- whole-manifest views ------------------------------------------------------
    def manifest(self) -> list:
        """All file-set entries, sorted by path, records resolved."""
        idx = self._index()
        return [_get(self.space, idx["entries"][p]["record"])
                for p in sorted(idx["entries"])]

    def __len__(self):
        return len(self._index()["entries"])

    # -- cpio serialisation ----------------------------------------------------------
    def to_cpio(self) -> bytes:
        """Serialise the landed file set to a newc archive.

        Entries are resolved by address and emitted in path order;
        symlinks carry their target as the entry data, as in stock
        booster (image.go AppendEntry with the target as content).
        Module records and the config are image metadata in the field
        model; the config is emitted as /etc/booster.init.yaml's JSON
        analogue at etc/booster.init.json when set. Module BINARIES
        are not emitted — they were never landed (omitted by name).
        """
        idx = self._index()
        entries = []
        for path in sorted(idx["entries"]):
            slot = idx["entries"][path]
            rec = _get(self.space, slot["record"])
            if rec["kind"] == "file":
                data = self.space.resolve(slot["payload"])
            elif rec["kind"] == "symlink":
                data = rec["target"].encode("utf-8")
            else:
                data = b""
            entries.append({"name": path.lstrip("/"), "mode": rec["mode"],
                            "data": data})
        if idx["config"] is not None:
            cfg = _get(self.space, idx["config"])
            entries.append({
                "name": "etc/booster.init.json", "mode": TYPE_REG | 0o644,
                "data": json.dumps(cfg, sort_keys=True).encode("utf-8")})
        return newc_encode(entries)

    @classmethod
    def from_cpio(cls, blob: bytes, space=None):
        """Land a newc archive's file set as a field manifest."""
        m = cls(space=space)
        for e in newc_decode(blob):
            path = "/" + e["name"]
            typ = e["mode"] & _TYPE_MASK
            perm = e["mode"] & 0o7777
            if typ == TYPE_DIR:
                m.add_dir(path, perm)
            elif typ == TYPE_SYMLINK:
                m.add_symlink(path, e["data"].decode("utf-8"))
            elif typ == TYPE_REG:
                m.add_file(path, e["data"], perm)
            else:
                raise ValueError(
                    "entry type %o at %s is a device/fifo/socket node — "
                    "host device nodes are omitted by name (see README)"
                    % (typ, path))
        return m
