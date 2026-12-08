"""Wave 6 runnable checks — nnn-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + nnn_field only. Every expected value is
hand-computed from the fixture below. Corrections record: none yet —
see the summary if a run forces one.
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="nnn-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "nnn-field"))

from nnn_field import CTX_MAX, FieldFileManager
from nnn_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)

failures = []


def check(name, ok, detail=""):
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


mgr = FieldFileManager()
space = default_space()

# Fixture (hand-computed): three entries, one listing "home".
a_alpha = mgr.land_entry("alpha.txt", "file", 10)
a_beta = mgr.land_entry("beta", "dir", 0)
a_gamma = mgr.land_entry("gamma.log", "file", 30)
home = mgr.make_listing("home", [a_alpha, a_beta, a_gamma])

check("address is 256-bit hex", len(a_alpha) == 64
      and all(c in "0123456789abcdef" for c in a_alpha))
check("entry round-trip", mgr.entry(a_alpha)
      == {"type": "entry", "name": "alpha.txt", "kind": "file", "size": 10})
check("listing resolves by address, in order",
      [e["name"] for e in mgr.list_dir(home)] == ["alpha.txt", "beta", "gamma.log"])
check("listing sizes hand-computed",
      [e["size"] for e in mgr.list_dir(home)] == [10, 0, 30])

# Dynamic addressing: same name+payload lands again at a NEW address.
a_alpha2 = mgr.land_entry("alpha.txt", "file", 10)
check("dynamic: identical entry lands at a new address", a_alpha2 != a_alpha)
check("dynamic: both addresses resolve identically",
      mgr.entry(a_alpha2) == mgr.entry(a_alpha))
check("live agreement: verify_address", space.verify_address(a_alpha)
      and space.verify_address(home))
check("dispatch inside the 356", 0 <= space.dispatch_unit(home)["unit"] < FIELD_UNITS_TOTAL == 356)

# Derived listings land new payloads; the original is untouched.
only_log = mgr.filter_listing(home, ".log")
check("filter '.log' keeps exactly gamma.log",
      [e["name"] for e in mgr.list_dir(only_log)] == ["gamma.log"])
by_size = mgr.sort_listing(home, "size")
check("sort by size: beta(0) < alpha.txt(10) < gamma.log(30)",
      [e["name"] for e in mgr.list_dir(by_size)] == ["beta", "alpha.txt", "gamma.log"])
check("original listing unchanged after filter/sort",
      [e["name"] for e in mgr.list_dir(home)] == ["alpha.txt", "beta", "gamma.log"])

# Contexts: cursor starts on the first entry; navigation lands new state.
ctx1 = mgr.open_context(1, home)
check("context opens with cursor on first entry",
      mgr.context(ctx1)["cursor"] == a_alpha and mgr.context(ctx1)["ctx"] == 1)
ctx1_moved = mgr.move_cursor(ctx1, a_gamma)
check("move_cursor lands new state, old state unchanged",
      mgr.context(ctx1_moved)["cursor"] == a_gamma
      and mgr.context(ctx1)["cursor"] == a_alpha)
ctx1_nav = mgr.navigate(ctx1_moved, only_log)
check("navigate lands context on the new listing",
      mgr.context(ctx1_nav)["listing"] == only_log
      and mgr.context(ctx1_nav)["cursor"] == a_gamma)
check("context bound is nnn's CTX_MAX = 8", CTX_MAX == 8
      and raises(lambda: mgr.open_context(9, home), ValueError))
empty = mgr.make_listing("empty", [])
check("no null cursor: context on empty listing raises",
      raises(lambda: mgr.open_context(2, empty), ValueError))

# Selection: binary state on the dynamic binary waveform.
sel, wave = mgr.select(home, [0, 2])
check("selection holds exactly alpha.txt + gamma.log",
      [e["name"] for e in mgr.selection(sel)] == ["alpha.txt", "gamma.log"])
check("waveform round-trip: selection bits decode to [1, 0, 1]",
      mgr.selection_bits(sel) == [1, 0, 1])
phases = waveform_phases([0, 0, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases)
      and phases[0] != phases[1] and waveform_bits(phases) == [0, 0, 1])
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))
inv, _ = mgr.invert_selection(sel)
check("invert selection: bits [0, 1, 0], only beta selected",
      mgr.selection_bits(inv) == [0, 1, 0]
      and [e["name"] for e in mgr.selection(inv)] == ["beta"])

# Bookmarks resolve to landed listings, not host paths.
bm = mgr.bookmark("h", home)
check("bookmark resolves to the home listing", mgr.resolve_bookmark(bm) == home)
check("listing via bookmark equals the original listing",
      [e["name"] for e in mgr.list_dir(mgr.resolve_bookmark(bm))]
      == ["alpha.txt", "beta", "gamma.log"])

# Sessions: a landed payload naming context state addresses.
ctx2 = mgr.open_context(2, by_size)
sess = mgr.session(2, {1: ctx1_nav, 2: ctx2})
restored = mgr.restore_session(sess)
check("session restore: active ctx 2, both contexts present",
      restored["active"] == 2 and sorted(restored["contexts"]) == [1, 2])
check("session restore: ctx2 cursor is beta (first of size-sorted listing)",
      restored["contexts"][2]["cursor"] == a_beta)

# Coherence vs his threshold.
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact listing measures coherence 1.0 and is coherent",
      space.coherence(home) == 1.0 and space.is_coherent(home))

# Error paths.
check("entry name that is a path is rejected",
      raises(lambda: mgr.land_entry("a/b", "file", 1), ValueError))
check("entry() on a listing address raises",
      raises(lambda: mgr.entry(home), ValueError))
check("selection index out of range raises",
      raises(lambda: mgr.select(home, [3]), IndexError))

# Cross-process persistence gate: a child process resolves the listing,
# the selection waveform, and the bookmark from the same store.
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["NNN_FIELD_PKG"])
from nnn_field import FieldFileManager
from nnn_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
mgr = FieldFileManager(space)
out = {
    "names": [e["name"] for e in mgr.list_dir(os.environ["NNN_HOME"])],
    "bits": mgr.selection_bits(os.environ["NNN_SEL"]),
    "bm_ok": mgr.resolve_bookmark(os.environ["NNN_BM"]) == os.environ["NNN_HOME"],
    "verified": space.verify_address(os.environ["NNN_HOME"]),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["NNN_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "nnn-field")
env["NNN_HOME"], env["NNN_SEL"], env["NNN_BM"] = home, sel, bm
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: listing resolves byte-identical in a child process",
      got.get("names") == ["alpha.txt", "beta", "gamma.log"], proc.stderr.strip()[:200])
check("cross-process: selection waveform decodes in the child",
      got.get("bits") == [1, 0, 1])
check("cross-process: bookmark + live agreement hold in the child",
      got.get("bm_ok") is True and got.get("verified") is True)

total = 33
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
