"""Wave 6 runnable checks — toybox-field.

Runs the FIELD package only (never imports or executes the pristine
C clone: pure Python stdlib + toybox_field only). Every expected
value is hand-computed in the comments. Corrections record: none yet
— see the summary if a run forces a fix (fixes go in the FIELD code,
never in these expectations).
"""
import hashlib
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="toybox-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "toybox-field"))

from toybox_field import ExitState, Toybox, field_false, field_true
from toybox_field.field_layer import (
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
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


space = default_space()
tb = Toybox()

# --- 0. landing + ls -------------------------------------------------------------
# greeting: "hello field\n" = 12 bytes; nums: "one\ntwo\nthree\n" = 14 bytes
a_greet = tb.put("greeting", b"hello field\n")
tb.put("nums", b"one\ntwo\nthree\n")
tb.put("empty", b"")
check("ls lists names sorted", tb.ls() == ["empty", "greeting", "nums"], str(tb.ls()))
check("ls -l analogue carries sizes",
      tb.ls(long=True) == [("empty", 0), ("greeting", 12), ("nums", 14)],
      str(tb.ls(long=True)))
check("file address is 256-bit hex", len(a_greet) == 64
      and all(c in "0123456789abcdef" for c in a_greet), a_greet[:16] + "…")
unit = space.dispatch_unit(a_greet)
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("read resolves byte-identical", tb.read("greeting") == b"hello field\n")

# --- 1. cat / echo / printf ----------------------------------------------------------
check("cat concatenates in argument order",
      tb.cat("greeting", "nums") == b"hello field\none\ntwo\nthree\n")
check("cat of one file is the file", tb.cat("nums") == b"one\ntwo\nthree\n")
check("echo joins with spaces + newline", tb.echo("a", "b") == b"a b\n")
check("echo -n analogue", tb.echo("x", newline=False) == b"x")
check("echo with no args is a bare newline", tb.echo() == b"\n")
check("echo_e interprets escapes", tb.echo_e(r"a\nb\tc") == b"a\nb\tc\n")
check("printf %s=%d", tb.printf("%s=%d\n", "n", 42) == b"n=42\n")
check("printf %c from codepoint", tb.printf("%c", 65) == b"A")
check("printf %% is a literal percent", tb.printf("100%%") == b"100%")
check("printf format reused until args exhausted",
      tb.printf("%s ", "a", "b") == b"a b ")
check("printf unsupported specifier raises",
      raises(lambda: tb.printf("%x", 255), ValueError))
check("printf missing argument raises",
      raises(lambda: tb.printf("%s %s", "only"), ValueError))

# --- 2. wc / head / tail ---------------------------------------------------------------
# nums: 3 newlines, 3 words, 14 bytes. greeting: 1 newline, 2 words, 12 bytes.
check("wc nums", tb.wc("nums") == {"lines": 3, "words": 3, "bytes": 14}, str(tb.wc("nums")))
check("wc greeting", tb.wc("greeting") == {"lines": 1, "words": 2, "bytes": 12})
check("wc empty payload", tb.wc("empty") == {"lines": 0, "words": 0, "bytes": 0})
check("head 2", tb.head("nums", 2) == b"one\ntwo\n")
check("head default exceeds file -> whole file", tb.head("greeting") == b"hello field\n")
check("tail 1", tb.tail("nums", 1) == b"three\n")
check("tail 2", tb.tail("nums", 2) == b"two\nthree\n")

# --- 3. basename / dirname --------------------------------------------------------------
check("basename", tb.basename("/a/b/c.txt") == "c.txt")
check("basename strips trailing slash", tb.basename("/a/b/") == "b")
check("dirname", tb.dirname("/a/b/c") == "/a/b")
check("dirname of bare name is .", tb.dirname("file") == ".")
check("dirname of root-level file is /", tb.dirname("/file") == "/")

# --- 4. true / false: the state rides the waveform ---------------------------------------
t = tb.true()
f = tb.false()
check("field true succeeds", t.succeeded() is True and bool(t) is True)
check("field false does not succeed", f.succeeded() is False and bool(f) is False)
# The outcome is a phase track, one step of the walk. Low state = the
# walk's phase at step 1; high state = that phase + pi (antiphase).
low = phase_at(1)
high = (low + math.pi) % (2.0 * math.pi) or (2.0 * math.pi)
check("false state is the low phase of the waveform",
      len(f.phases()) == 1 and abs(f.phases()[0] - low) < 1e-9,
      f"phase={f.phases()[0]:.6f} low={low:.6f}")
check("true state is the antiphase (low + pi)",
      len(t.phases()) == 1 and abs(t.phases()[0] - high) < 1e-9,
      f"phase={t.phases()[0]:.6f} high={high:.6f}")
check("no resting value: neither phase is 0 or a stored integer",
      t.phases()[0] != 0 and f.phases()[0] != 0
      and isinstance(t.phases()[0], float))
check("module-level field_true/field_false agree",
      field_true().succeeded() is True and field_false().succeeded() is False)

# --- 5. layer v2 physics gates --------------------------------------------------------------
check("dynamic addressing: verify_address recomputes live",
      space.verify_address(a_greet) is True)
check("phase_at(0) raises — zero does not exist",
      raises(lambda: phase_at(0), ValueError))
import json as _json
waddr = space.land_waveform("toybox:wave-check", [0, 1, 1, 0, 1])
wphases = _json.loads(space.resolve(waddr).decode())
check("waveform round-trip over landed phases",
      waveform_bits(wphases) == [0, 1, 1, 0, 1] and len(set(wphases)) == 5,
      "5 distinct phases for 5 bits — consecutive identical bits still advance")
check("coherence of intact payload is 1.0 and passes 0.5618",
      space.coherence(a_greet) == 1.0 and space.is_coherent(a_greet) is True)

# --- 6. persistence gate: land here, resolve unchanged in a child process ----------------------
dir_addr = tb.dir_address
true_addr = t.address
parent_digest = hashlib.sha256(space.resolve(a_greet)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'toybox-field')!r})
from toybox_field import ExitState, Toybox
from toybox_field.field_layer import default_space
tt = Toybox.from_dir_address({dir_addr!r})
print(tt.ls())
print(tt.cat('greeting', 'nums'))
print(tt.wc('nums'))
print(ExitState(default_space(), {true_addr!r}).succeeded())
print(hashlib.sha256(default_space().resolve(tt.address_of('greeting'))).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same directory unchanged",
      lines == ["['empty', 'greeting', 'nums']",
                "b'hello field\\none\\ntwo\\nthree\\n'",
                "{'lines': 3, 'words': 3, 'bytes': 14}",
                "True",
                parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
