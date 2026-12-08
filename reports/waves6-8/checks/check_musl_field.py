"""Wave 6 runnable checks — musl-field.

Runs the FIELD package only (never imports, executes or builds the
pristine musl clone; pure Python stdlib + musl_field only). Every
expected value is hand-computed in the comments.

Corrections record: first run 52/53 — one failure, in the FIELD
code, fixed there (expectations untouched): the ctype formulas used
Python subtraction, which does not wrap like musl's `(unsigned)c -
base < n` idiom, so isalpha(33) leaked True and ispunct('!') failed.
core.py now wraps at 32 bits (_range). Re-run: 53/53 PASS.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="musl-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "musl-field"))

import musl_field as m
from musl_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    default_space, waveform_bits,
)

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


sp = default_space()

# --- payload model: length from the record, never a terminator scan ----------
a = m.land_text("s:hello", "hello")
check("strlen reads recorded length", m.strlen(a) == 5)  # h e l l o
z = m.land_bytes("s:embedded-zero", b"a\x00bc")
# Stock strlen would stop at the 0x00 and report 1. The record says 4.
check("embedded zero byte is data, strlen==4", m.strlen(z) == 4)
check("resolve round-trips embedded zero", m.resolve_bytes(z) == b"a\x00bc")
check("strnlen caps at n", m.strnlen(a, 3) == 3 and m.strnlen(a, 99) == 5)
check("no terminator appended", m.resolve_bytes(a) == b"hello")

# --- compare -------------------------------------------------------------------
b1 = m.land_bytes("s:cmp1", b"a\x00b")
b2 = m.land_bytes("s:cmp2", b"a\x00c")
# Stock strcmp stops at the shared NUL and reports equal (0).
# Here the byte after the zero decides: 'b'(98) - 'c'(99) = -1.
check("strcmp continues past embedded zero", m.strcmp(b1, b2) == -1)
c1, c2 = m.land_text("s:abc", "abc"), m.land_text("s:abd", "abd")
check("strcmp abc<abd == -1", m.strcmp(c1, c2) == -1)
check("strcmp equal == 0", m.strcmp(c1, m.land_text("s:abc2", "abc")) == 0)
check("strcmp prefix shorter == -1",
      m.strcmp(m.land_text("s:ab", "ab"), c1) == -1)
check("strncmp n=2 equal", m.strncmp(c1, c2, 2) == 0)
check("memcmp first diff", m.memcmp(c1, c2) == -1)  # 'c'-'d'
check("strcasecmp folds", m.strcasecmp(m.land_text("s:AbC", "AbC"),
                                       m.land_text("s:aBc", "aBc")) == 0)
check("strncasecmp folds + caps",
      m.strncasecmp(m.land_text("s:ABx", "ABx"),
                    m.land_text("s:abY", "abY"), 2) == 0)

# --- copy / concat / fill --------------------------------------------------------
cp = m.strcpy(a)
check("strcpy lands an independent equal copy",
      cp != a and m.resolve_bytes(cp) == b"hello")
nc = m.strncpy(m.land_text("s:hi", "hi"), 5)
# C strncpy pads to n with NUL bytes; here they are counted data.
check("strncpy pads as data, recorded length 5",
      m.resolve_bytes(nc) == b"hi\x00\x00\x00" and m.strlen(nc) == 5)
cat = m.strcat(m.land_text("s:foo", "foo"), m.land_text("s:bar", "bar"))
check("strcat foo+bar", m.resolve_bytes(cat) == b"foobar")
ncat = m.strncat(m.land_text("s:foo2", "foo"), m.land_text("s:bar2", "bar"), 2)
check("strncat takes 2 of bar", m.resolve_bytes(ncat) == b"fooba")
fill = m.memset("s:fill", 0x41, 4)
check("memset lands filled payload", m.resolve_bytes(fill) == b"AAAA")
check("memset of length 0 refused (no zero-length resting state)",
      raises(lambda: m.memset("s:fill0", 0x41, 0), ValueError))

# --- search: absence is None, never a null pointer --------------------------------
h = m.land_text("s:hello-world", "hello world")
check("memchr first 'l' at 2", m.memchr(h, ord("l")) == 2)
check("memrchr last 'l' at 9", m.memrchr(h, ord("l")) == 9)
check("memchr absent is None (no null pointer)", m.memchr(h, ord("z")) is None)
check("strstr 'world' at 6", m.strstr(h, m.land_text("s:world", "world")) == 6)
check("strstr absent is None",
      m.strstr(h, m.land_text("s:mars", "mars")) is None)
check("strspn aabbc over {a,b} == 4",
      m.strspn(m.land_text("s:aabbc", "aabbc"), b"ab") == 4)
check("strcspn aabbc before c == 4",
      m.strcspn(m.land_text("s:aabbc2", "aabbc"), b"c") == 4)
check("strpbrk first of {o,l} in hello is l at 2", m.strpbrk(h, b"ol") == 2)
toks = m.tokenize(m.land_text("s:toks", "a,b,,c"), b",")
check("tokenize skips empty tokens (no in-place NUL writes)",
      [m.resolve_bytes(t) for t in toks] == [b"a", b"b", b"c"])

# --- ctype: formulas + verbatim table ----------------------------------------------
check("isalpha/isdigit/isalnum",
      m.isalpha(ord("A")) and m.isdigit(ord("5")) and m.isalnum(ord("q")))
check("isspace tab, iscntrl DEL, ispunct '!'",
      m.isspace(9) and m.iscntrl(0x7F) and m.ispunct(ord("!")))
check("isxdigit 'f', not 'g'", m.isxdigit(ord("f")) and not m.isxdigit(ord("g")))
check("tolower A->a, toupper a->A",
      m.tolower(ord("A")) == 97 and m.toupper(ord("a")) == 65)
# Verbatim __ctype_b_loc table values, read off the source rows:
# 'A'->0x8d5, 'a'->0x8d6, '0'->0x8d8, ' '->0x160, '\n'->0x220, 0x7f->0x200.
check("ctype_b verbatim table",
      m.ctype_b(ord("A")) == 0x8D5 and m.ctype_b(ord("a")) == 0x8D6
      and m.ctype_b(ord("0")) == 0x8D8 and m.ctype_b(ord(" ")) == 0x160
      and m.ctype_b(10) == 0x220 and m.ctype_b(0x7F) == 0x200)
cls = m.classify(b"A1 ")
check("classify payload bytes",
      cls[0]["alpha"] and cls[0]["upper"] and cls[1]["digit"]
      and cls[2]["space"] and cls[2]["blank"])

# --- math subset (musl semantics, hand-computed) -------------------------------------
check("fabs/copysign/signbit",
      m.fabs(-3.0) == 3.0 and m.copysign(3.0, -1.0) == -3.0
      and m.signbit(-0.0) and not m.signbit(0.0))
check("floor/ceil/trunc on -1.5",
      m.floor(-1.5) == -2.0 and m.ceil(-1.5) == -1.0 and m.trunc(-1.5) == -1.0)
check("round half away from zero",
      m.round(2.5) == 3.0 and m.round(-2.5) == -3.0 and m.round(2.4) == 2.0)
check("rint half to even",
      m.rint(2.5) == 2.0 and m.rint(3.5) == 4.0 and m.rint(-2.5) == -2.0)
check("lround", m.lround(2.5) == 3 and m.llround(-2.5) == -3)
check("fmax/fmin NaN rules",
      m.fmax(float("nan"), 2.0) == 2.0 and m.fmin(2.0, float("nan")) == 2.0)
check("fmax signed zero", m.signbit(m.fmin(-0.0, 0.0)))
check("fdim", m.fdim(5.0, 3.0) == 2.0 and m.fdim(3.0, 5.0) == 0.0)
check("fmod/remainder",
      m.fmod(5.5, 2.0) == 1.5 and m.remainder(5.5, 2.0) == -0.5)
check("frexp/ldexp/modf",
      m.frexp(8.0) == (0.5, 4) and m.ldexp(0.5, 4) == 8.0
      and m.modf(3.25) == (0.25, 3.0))
check("sqrt/hypot/cbrt",
      m.sqrt(9.0) == 3.0 and m.hypot(3.0, 4.0) == 5.0
      and abs(m.cbrt(27.0) - 3.0) < 1e-9)
check("fpclassify",
      m.fpclassify(0.0) == "FP_ZERO" and m.fpclassify(1.5) == "FP_NORMAL"
      and m.fpclassify(float("inf")) == "FP_INFINITE"
      and m.fpclassify(float("nan")) == "FP_NAN")

# --- field layer gates ------------------------------------------------------------------
check("address is 256-bit hex", len(a) == 64 and all(c in "0123456789abcdef" for c in a))
check("dynamic addressing: verify_address recomputes live", sp.verify_address(a))
check("dispatch inside the 356", 0 <= sp.dispatch_unit(a)["unit"] < FIELD_UNITS_TOTAL == 356)
w = sp.land_waveform("s:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(w).decode())
check("waveform round-trip", waveform_bits(phases) == [1, 0, 1, 1, 0])
check("waveform never rests at zero phase", all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(a) == 1.0 and sp.is_coherent(a)
      and COHERENCE_THRESHOLD == 0.5618)

# cross-process persistence gate: a payload landed here resolves,
# byte-identical and length-from-record, in a fresh process.
child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import musl_field as m;"
     "print(m.resolve_bytes(%r).decode()); print(m.strlen(%r))" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "musl-field"),
         h, h)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0 and child.stdout.splitlines() == ["hello world", "11"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
