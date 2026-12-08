"""mimalloc — field build.

Ports the allocator's *arithmetic* for real on the shared v2 field
layer, and replaces the allocator itself with a landing: in the
field model there is no local memory to manage residency in (P6 —
this item is that pattern's ground zero), so "allocation" is a
payload landing at a 256-bit dynamic address, and the allocator-
shaped API below is an accounting shell over landed payloads whose
numbers are exactly upstream's numbers.

Ported verbatim (portable math, from the pristine sources):
  * `mi_bin` — the size-class computation from
    `src/alloc/page-queue.c:mi_bin` (64-bit word, plain 1-word
    minimum-alignment branch; the MI_ALIGN2W/MI_ALIGN4W platform
    variants are named as omissions in the README).
  * The bin -> block-size table — the `QNULL(...)` word sizes in
    `src/heap/process.c:MI_PAGE_QUEUES_EMPTY`, bins 1..72, x8 bytes.
  * Page geometry — `include/mimalloc/config.h` + `types.h`:
    small page 64 KiB, medium 512 KiB, large 4 MiB; small-object
    max 10,240 B, medium-object max 81,920 B, large-object max
    524,288 B (large pages); arena slice 64 KiB, arena chunk
    512 slices = 32 MiB.
  * Arena slice arithmetic (`_mi_slice_count_of_size`'s shape:
    slices are 64 KiB units, counted up).

NOT ported: any actual memory management. No segment, page, free
list, or abandoned-page machinery exists here — see README's
omissions-by-name. The FieldAllocator's "free list" is an
accounting count of released slots per bin, kept so the reuse
arithmetic can be checked; the released payload itself is never
deleted (no null-as-deletion, P20) — a release is a new landing
that supersedes.
"""

from __future__ import annotations

import json

from field_layer import default_space

WORD = 8                      # sizeof(size_t) on the 64-bit configuration read
MI_BIN_HUGE = 73              # config.h: MI_BIN_HUGE == 73
MI_BIN_FULL = 74
MI_BIN_COUNT = 75

# Bin -> block size in machine words, verbatim from the QNULL list in
# src/heap/process.c (MI_PAGE_QUEUES_EMPTY). Index 0 is upstream's
# empty-queue placeholder (word size 1); bins 1..72 are real classes;
# bin 73 is HUGE (no fixed block size).
_BIN_WSIZES = [
    1,  # 0 placeholder
    1, 2, 3, 4, 5, 6, 7, 8,                                     # 1..8
    10, 12, 14, 16, 20, 24, 28, 32,                             # 9..16
    40, 48, 56, 64, 80, 96, 112, 128,                           # 17..24
    160, 192, 224, 256, 320, 384, 448, 512,                     # 25..32
    640, 768, 896, 1024, 1280, 1536, 1792, 2048,                # 33..40
    2560, 3072, 3584, 4096, 5120, 6144, 7168, 8192,             # 41..48
    10240, 12288, 14336, 16384, 20480, 24576, 28672, 32768,     # 49..56
    40960, 49152, 57344, 65536, 81920, 98304, 114688, 131072,   # 57..64
    163840, 196608, 229376, 262144, 327680, 393216, 458752, 524288,  # 65..72
]

# Geometry (config.h / types.h, 64-bit).
SMALL_PAGE_SIZE = 64 * 1024        # MI_SMALL_PAGE_SIZE = arena slice
MEDIUM_PAGE_SIZE = 512 * 1024      # 8 * small
LARGE_PAGE_SIZE = 4 * 1024 * 1024  # MI_SIZE_SIZE * medium
SMALL_MAX_OBJ_SIZE = 10240         # (65536 - 4096) / 6
MEDIUM_MAX_OBJ_SIZE = 81920        # 5 * (524288 / 32)
LARGE_MAX_OBJ_SIZE = 524288        # large page / 8
# Default build (MI_ENABLE_LARGE_PAGES == 0, config.h:139): the bin
# threshold is the medium max; the large-page geometry above is
# upstream's documented geometry with large pages enabled.
LARGE_MAX_OBJ_WSIZE = MEDIUM_MAX_OBJ_SIZE // WORD   # 10240, default config
ARENA_SLICE_SIZE = 64 * 1024
ARENA_CHUNK_SLICES = 512           # MI_BCHUNK_BITS on 64-bit
ARENA_CHUNK_SIZE = ARENA_CHUNK_SLICES * ARENA_SLICE_SIZE  # 32 MiB


def _wsize_from_size(size: int) -> int:
    return (size + WORD - 1) // WORD


def bin_of(size: int) -> int:
    """Upstream `mi_bin(size)` (page-queue.c), plain-alignment branch.

    Returns the bin (size class) a request of `size` bytes lands in;
    MI_BIN_HUGE (73) above the default-config large threshold.
    """
    if size < 0:
        raise ValueError("size must be >= 0")
    wsize = _wsize_from_size(size)
    if wsize <= 8:
        return 1 if wsize == 0 else wsize
    if wsize > LARGE_MAX_OBJ_WSIZE:
        return MI_BIN_HUGE
    wsize -= 1
    b = wsize.bit_length() - 1          # highest set bit (mi_clz form)
    return ((b << 2) + ((wsize >> (b - 2)) & 0x03)) - 3


def bin_size(bin_: int) -> int | None:
    """Block size in bytes for a bin, from upstream's own table.

    None for HUGE (73): huge blocks are sized to the request, there
    is no class size. Raises for the FULL queue bin (74), which is
    a queue state, not a size class.
    """
    if bin_ == MI_BIN_HUGE:
        return None
    if not 1 <= bin_ <= 72:
        raise ValueError(f"bin {bin_} is not a size class")
    return _BIN_WSIZES[bin_] * WORD


def usable_size(size: int) -> int:
    """The block size an allocation of `size` bytes occupies."""
    b = bin_of(size)
    return size if b == MI_BIN_HUGE else bin_size(b)


def page_kind(block_size: int) -> str:
    """Which page kind holds blocks of this size (types.h:291-294)."""
    if block_size <= SMALL_MAX_OBJ_SIZE:
        return "small"
    if block_size <= MEDIUM_MAX_OBJ_SIZE:
        return "medium"
    if block_size <= LARGE_MAX_OBJ_SIZE:
        return "large"
    return "singleton"


def page_size_for(block_size: int) -> int:
    kind = page_kind(block_size)
    if kind == "singleton":
        return block_size           # one block, its own page area
    return {"small": SMALL_PAGE_SIZE, "medium": MEDIUM_PAGE_SIZE,
            "large": LARGE_PAGE_SIZE}[kind]


def blocks_per_page(block_size: int) -> int:
    """Whole blocks of this size in one page of its kind.

    The hand geometry from upstream's documented page sizes; the
    upstream runtime capacity can be lower by its first-block cache
    offset / page-meta placement (named in the README), never higher.
    """
    if block_size <= 0:
        raise ValueError("block size must be positive")
    return page_size_for(block_size) // block_size


def page_waste(block_size: int) -> int:
    """Bytes of a page no whole block fits in."""
    return page_size_for(block_size) % block_size


def slices_of(size: int) -> int:
    """Arena slices (64 KiB units) needed for `size` bytes, counted up."""
    if size <= 0:
        raise ValueError("zero does not exist: slice counts start at 1")
    return (size + ARENA_SLICE_SIZE - 1) // ARENA_SLICE_SIZE


# ---------------------------------------------------------------------------
# The field contrast: an allocator-shaped API over landed payloads.
# ---------------------------------------------------------------------------

class FieldAllocator:
    """Accounting shell: alloc lands, free lands a release record.

    The ledger mirrors upstream's accounting identities (types.h:
    used - thread_free + free + local_free == capacity, in spirit):
    here live + released_slots == landed, per bin, and every number
    in `stats()` is recomputed from the ledger, not stored totals.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._live: dict[str, dict] = {}        # address -> record
        self._free_slots: dict[int, int] = {}   # bin -> released slots

    def alloc(self, name: str, payload: bytes) -> str:
        if len(payload) == 0:
            raise ValueError("zero does not exist: no zero-length allocation")
        b = bin_of(len(payload))
        block = usable_size(len(payload))
        reused = self._free_slots.get(b, 0) > 0
        if reused:
            self._free_slots[b] -= 1
        header = {
            "kind": "allocation", "bin": b, "block_size": block,
            "requested": len(payload), "page_kind": page_kind(block),
            "blocks_per_page": blocks_per_page(block),
            "reused_slot": reused,
        }
        blob = json.dumps(header).encode() + b"\n" + payload
        addr = self.space.land(f"mimalloc:{name}", blob)
        self._live[addr] = header
        return addr

    def free(self, address: str) -> str:
        """Release: a new landing superseding the allocation record.

        Nothing is deleted and no pointer is nulled; the slot count
        for the bin rises by one, as a free list's length would.
        """
        header = self._live.pop(address)   # KeyError if not live: double free
        rel = {"kind": "release", "of": address, "bin": header["bin"]}
        addr = self.space.land("mimalloc:release",
                               json.dumps(rel).encode())
        self._free_slots[header["bin"]] = \
            self._free_slots.get(header["bin"], 0) + 1
        return addr

    def resolve_payload(self, address: str) -> bytes:
        blob = self.space.resolve(address)
        return blob.split(b"\n", 1)[1]

    def header_of(self, address: str) -> dict:
        blob = self.space.resolve(address)
        return json.loads(blob.split(b"\n", 1)[0].decode())

    def stats(self) -> dict:
        live = list(self._live.values())
        per_bin: dict[int, int] = {}
        for h in live:
            per_bin[h["bin"]] = per_bin.get(h["bin"], 0) + 1
        pages = 0
        for b, count in per_bin.items():
            if b == MI_BIN_HUGE:
                pages += count      # singleton pages: one block each
            else:
                bpp = blocks_per_page(bin_size(b))
                pages += (count + bpp - 1) // bpp
        requested = sum(h["requested"] for h in live)
        blocked = sum(h["block_size"] for h in live)
        return {
            "live": len(live),
            "requested_bytes": requested,
            "block_bytes": blocked,
            "internal_waste_bytes": blocked - requested,
            "pages_implied": pages,
            "free_slots": dict(self._free_slots),
            "per_bin": per_bin,
        }
