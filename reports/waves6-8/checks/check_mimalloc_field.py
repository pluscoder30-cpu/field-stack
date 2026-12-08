"""Wave 8 runnable checks — mimalloc-field.

Runs the FIELD build only (never imports, executes or builds the
pristine mimalloc clone; pure stdlib + mimalloc_field only).

Every expectation is hand-computed from the upstream's own sources:
  * bin sizes: the QNULL word-size table in
    src/heap/process.c (MI_PAGE_QUEUES_EMPTY), x8 bytes/word;
  * bin indices: worked by hand through src/alloc/page-queue.c's
    mi_bin formula (wsize = ceil(size/8); wsize<=8 exact; else
    wsize--, b = highest bit, bin = ((b<<2)+((wsize>>(b-2))&3))-3);
  * geometry: include/mimalloc/config.h — small page 64 KiB,
    medium 512 KiB, large 4 MiB, small max 10240, medium max 81920
    ("largest bin with 6 blocks/medium page"), large max 524288
    (= large page / 8), default MI_ENABLE_LARGE_PAGES == 0 so the
    bin threshold is the medium max 81920 (wsize 10240);
  * arena: slice 64 KiB, chunk 512 slices = 32 MiB (config.h).
No corrections: first run is the run recorded in the output file
(see the summary if that changes).
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="mimalloc-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "mimalloc-field"))

import mimalloc_field as f
from field_layer import (COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL,
                         default_space, waveform_bits)

failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# --- mi_bin, worked by hand ---------------------------------------------------
check("bin_of(0)==1, bin_of(1)==1, bin_of(8)==1",
      f.bin_of(0) == 1 and f.bin_of(1) == 1 and f.bin_of(8) == 1)
check("bin_of(9)==2 (16B), bin_of(64)==8 (64B)",
      f.bin_of(9) == 2 and f.bin_of(64) == 8)
check("bin_of(65)==9, block 80", f.bin_of(65) == 9 and f.bin_size(9) == 80)
# 100B: wsize 13 -> 12, b=3, (12>>1)&3=2 -> bin 11, table wsize 14 = 112B
check("bin_of(100)==11, usable 112",
      f.bin_of(100) == 11 and f.usable_size(100) == 112)
# 128B: wsize 16 -> 15, b=3, (15>>1)&3=3 -> bin 12, table wsize 16 = 128B
check("bin_of(128)==12, usable 128",
      f.bin_of(128) == 12 and f.usable_size(128) == 128)
# 129B: wsize 17 -> 16, b=4, (16>>2)&3=0 -> bin 13, table wsize 20 = 160B
check("bin_of(129)==13, usable 160",
      f.bin_of(129) == 13 and f.usable_size(129) == 160)
# 1024B: wsize 128 -> 127, b=6, (127>>4)&3=3 -> bin 24, table 1024B
check("bin_of(1024)==24, usable 1024",
      f.bin_of(1024) == 24 and f.usable_size(1024) == 1024)
# 1025B: wsize 129 -> 128, b=7, (128>>5)&3=0 -> bin 25, table wsize 160 = 1280B
check("bin_of(1025)==25, usable 1280",
      f.bin_of(1025) == 25 and f.usable_size(1025) == 1280)
# 81920B: wsize 10240 -> 10239, b=13, (10239>>11)&3=0 -> bin 49, table 81920B
check("bin_of(81920)==49, usable 81920",
      f.bin_of(81920) == 49 and f.usable_size(81920) == 81920)
check("bin_of(81921)==MI_BIN_HUGE (default config threshold)",
      f.bin_of(81921) == f.MI_BIN_HUGE == 73)
check("huge has no class size, usable == request",
      f.bin_size(73) is None and f.usable_size(100000) == 100000)
check("bin FULL (74) is not a size class",
      raises(lambda: f.bin_size(74), ValueError))

# Table cross-check: the formula must reproduce upstream's QNULL table
# for every bin reachable under the default config (1..49): each bin's
# own size lands in that bin, and one byte less lands in it too.
ok = all(f.bin_of(f.bin_size(b)) == b for b in range(1, 50))
ok = ok and all(f.bin_of(f.bin_size(b) - 1) == b for b in range(2, 50))
check("formula reproduces QNULL table for bins 1..49", ok)

# --- page / arena geometry ------------------------------------------------------
check("page kinds at the config boundaries",
      f.page_kind(10240) == "small" and f.page_kind(10241) == "medium"
      and f.page_kind(81920) == "medium" and f.page_kind(81921) == "large"
      and f.page_kind(524288) == "large" and f.page_kind(524289) == "singleton")
check("blocks per small page: 8B -> 8192, 1024B -> 64",
      f.blocks_per_page(8) == 8192 and f.blocks_per_page(1024) == 64)
# 65536 // 112 = 585 (585*112 = 65520), waste 16
check("blocks per page 112B == 585, waste 16",
      f.blocks_per_page(112) == 585 and f.page_waste(112) == 16)
# config.h's own words: medium max is "largest bin with 6 blocks/medium page"
check("blocks per medium page: 16384B -> 32, 81920B -> 6",
      f.blocks_per_page(16384) == 32 and f.blocks_per_page(81920) == 6)
# large max = large page / 8, so exactly 8 blocks
check("blocks per large page at 524288B == 8", f.blocks_per_page(524288) == 8)
check("singleton page holds exactly 1 block", f.blocks_per_page(524289) == 1)
check("arena slices counted up, chunk = 512 slices = 32 MiB",
      f.slices_of(1) == 1 and f.slices_of(65536) == 1
      and f.slices_of(65537) == 2 and f.slices_of(33554432) == 512
      and f.ARENA_CHUNK_SIZE == 33554432)
check("zero slice count refused", raises(lambda: f.slices_of(0), ValueError))

# --- the field allocator: accounting by hand -------------------------------------
al = f.FieldAllocator()
a = al.alloc("a", b"A" * 100)     # bin 11, block 112
baddr = al.alloc("b", b"B" * 100)  # bin 11, block 112
c = al.alloc("c", b"C" * 1000)    # bin 24, block 1024
check("alloc headers carry upstream arithmetic",
      al.header_of(a)["bin"] == 11 and al.header_of(a)["block_size"] == 112
      and al.header_of(c)["bin"] == 24 and al.header_of(c)["block_size"] == 1024
      and al.header_of(c)["blocks_per_page"] == 64)
check("payload resolves byte-identical", al.resolve_payload(c) == b"C" * 1000)
rel = al.free(baddr)
check("free lands a release record, nothing deleted",
      al.space.resolve(rel) is not None and al.resolve_payload(a) == b"A" * 100)
d = al.alloc("d", b"D" * 100)     # bin 11 again: reuses the released slot
check("released slot reused for the same bin",
      al.header_of(d)["reused_slot"] is True)
st = al.stats()
# live: a(100/112), c(1000/1024), d(100/112) -> requested 1200, blocks 1248,
# waste 48; pages: bin11 2 blocks / 585 per page = 1, bin24 1 / 64 = 1 -> 2
check("stats accounting by hand",
      st["live"] == 3 and st["requested_bytes"] == 1200
      and st["block_bytes"] == 1248 and st["internal_waste_bytes"] == 48
      and st["pages_implied"] == 2 and st["free_slots"].get(11, 0) == 0,
      str(st))
check("double free raises (no silent null)",
      raises(lambda: al.free(baddr), KeyError))
check("zero-length allocation refused",
      raises(lambda: al.alloc("z", b""), ValueError))

# --- field layer gates -------------------------------------------------------------
sp = default_space()
check("address is 256-bit hex", len(a) == 64
      and all(ch in "0123456789abcdef" for ch in a))
check("dynamic addressing: verify_address recomputes live", sp.verify_address(a))
check("dispatch inside the 356",
      0 <= sp.dispatch_unit(a)["unit"] < FIELD_UNITS_TOTAL == 356)
w = sp.land_waveform("mm:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(w).decode())
check("waveform round-trip, never zero phase",
      waveform_bits(phases) == [1, 0, 1, 1, 0]
      and all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(a) == 1.0 and sp.is_coherent(a)
      and COHERENCE_THRESHOLD == 0.5618)

child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import mimalloc_field as f;"
     "al=f.FieldAllocator(); print(al.resolve_payload(%r).decode());"
     "print(al.header_of(%r)['bin'])" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "mimalloc-field"),
         c, c)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0
      and child.stdout.splitlines() == ["C" * 1000, "24"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
