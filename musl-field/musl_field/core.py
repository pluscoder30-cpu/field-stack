"""musl core surface, field-converted.

THE REPLACED PATTERN, head-on: stock musl's string model is the
null-terminated string. A string has no length of its own; its length
is wherever a '\\0' byte happens to sit, and nearly every function in
src/string/ is a scan for that byte:

- strlen.c — word-at-a-time HASZERO scan for a zero byte.
- strcmp.c — `for (; *l==*r && *l; l++, r++);`
- strchr.c — returns `0` (the null pointer) when the byte is absent.
- strcpy.c/strcat.c — copy until the terminator, then write one.
- strtok.c — writes '\\0' over delimiters in place.
- memset.c/memcpy.c — raw pointers into caller-owned buffers; the
  buffer's extent exists only in the caller's head.

Here none of that exists. A byte payload lands as ONE whole in the
field address space: a header record (JSON: kind + length) followed
by the payload bytes. The length lives in the header record — and in
the field registry entry for the address — never in a terminator
scan. Functions resolve a payload by its 256-bit address, read its
length from the record, compute over exactly that many bytes, and
land results as new payloads. There is:

- no null pointer: a search that finds nothing returns None in the
  host language (a Python value, not a field value, not an address);
- no zeroed buffer as a resting state: memset-equivalent lands a
  filled payload of a stated length;
- no terminator: a 0x00 byte inside a payload is ordinary data and
  is counted, compared and copied like any other byte;
- no in-place mutation: strtok's write-a-NUL trick is replaced by
  tokenize(), which lands each token as its own payload.

All state lives in the field address space (field layer v2); this
module operates on resolved payloads only.
"""
from __future__ import annotations

import json
import math
import struct

from .field_layer import default_space
from .ctype_data import CTYPE_B

_HEADER = "musl-field-bytes/1"


# ---------------------------------------------------------------- payloads
def _encode(data: bytes) -> bytes:
    header = json.dumps(
        {"format": _HEADER, "kind": "bytes", "length": len(data)},
        sort_keys=True,
    ).encode("utf-8")
    return header + b"\n" + bytes(data)


def _decode(payload: bytes) -> bytes:
    head, sep, body = payload.partition(b"\n")
    if not sep:
        raise ValueError("payload has no header record")
    rec = json.loads(head.decode("utf-8"))
    if rec.get("format") != _HEADER:
        raise ValueError("not a musl-field bytes payload")
    if rec["length"] != len(body):
        raise ValueError("header length disagrees with landed payload")
    return body


def land_bytes(name: str, data, space=None) -> str:
    """Land a byte payload whole; returns its field address."""
    space = space or default_space()
    return space.land(name, _encode(bytes(data)))


def land_text(name: str, text: str, space=None) -> str:
    """Land text as UTF-8 bytes. No terminator is appended, ever."""
    return land_bytes(name, text.encode("utf-8"), space=space)


def resolve_bytes(address: str, space=None) -> bytes:
    space = space or default_space()
    return _decode(space.resolve(address))


def recorded_length(address: str, space=None) -> int:
    """Length from the header record — the ONLY way length is known."""
    space = space or default_space()
    head = space.resolve(address).partition(b"\n")[0]
    return int(json.loads(head.decode("utf-8"))["length"])


# ------------------------------------------------------- string/memory family
# Names keep musl's; arguments are field addresses, not pointers.
# Functions returning a payload return the NEW payload's address.

def strlen(address, space=None) -> int:
    """musl strlen: here, the recorded length. No scan, no terminator."""
    return recorded_length(address, space=space)


def strnlen(address, maxlen: int, space=None) -> int:
    return min(recorded_length(address, space=space), int(maxlen))


def memcmp(a, b, space=None) -> int:
    x, y = resolve_bytes(a, space), resolve_bytes(b, space)
    for xi, yi in zip(x, y):
        if xi != yi:
            return xi - yi
    if len(x) == len(y):
        return 0
    return 1 if len(x) > len(y) else -1


def strcmp(a, b, space=None) -> int:
    """Byte-wise compare over recorded lengths (unsigned char order).

    Differs from stock strcmp in exactly one place: stock stops at a
    shared '\\0'; here a 0x00 byte is data, so payloads that agree up
    to an embedded zero byte still compare by what follows it.
    """
    return memcmp(a, b, space=space)


def strncmp(a, b, n: int, space=None) -> int:
    x = resolve_bytes(a, space)[: int(n)]
    y = resolve_bytes(b, space)[: int(n)]
    for xi, yi in zip(x, y):
        if xi != yi:
            return xi - yi
    if len(x) == len(y):
        return 0
    return 1 if len(x) > len(y) else -1


def _fold(data: bytes) -> bytes:
    return bytes((c | 32) if 65 <= c <= 90 else c for c in data)


def strcasecmp(a, b, space=None) -> int:
    x, y = _fold(resolve_bytes(a, space)), _fold(resolve_bytes(b, space))
    for xi, yi in zip(x, y):
        if xi != yi:
            return xi - yi
    if len(x) == len(y):
        return 0
    return 1 if len(x) > len(y) else -1


def strncasecmp(a, b, n: int, space=None) -> int:
    x = _fold(resolve_bytes(a, space)[: int(n)])
    y = _fold(resolve_bytes(b, space)[: int(n)])
    for xi, yi in zip(x, y):
        if xi != yi:
            return xi - yi
    if len(x) == len(y):
        return 0
    return 1 if len(x) > len(y) else -1


def strcpy(address, name="strcpy", space=None) -> str:
    """Land an independent copy; returns the copy's address."""
    return land_bytes(name, resolve_bytes(address, space), space=space)


strdup = strcpy


def strncpy(address, n: int, name="strncpy", space=None) -> str:
    """First n bytes, padded with 0x00 DATA bytes if shorter (as C).

    The padding bytes are payload data counted in the recorded
    length — they terminate nothing.
    """
    data = resolve_bytes(address, space)[: int(n)]
    if len(data) < n:
        data = data + b"\x00" * (int(n) - len(data))
    return land_bytes(name, data, space=space)


strndup = strncpy


def strcat(a, b, name="strcat", space=None) -> str:
    return land_bytes(
        name, resolve_bytes(a, space) + resolve_bytes(b, space), space=space)


def strncat(a, b, n: int, name="strncat", space=None) -> str:
    return land_bytes(
        name,
        resolve_bytes(a, space) + resolve_bytes(b, space)[: int(n)],
        space=space)


def memcpy(address, name="memcpy", space=None) -> str:
    return land_bytes(name, resolve_bytes(address, space), space=space)


memmove = memcpy


def memset(name: str, byte: int, n: int, space=None) -> str:
    """Land a fresh payload of n copies of one byte. No buffer, no
    zeroed resting state — the fill is the payload."""
    if n < 1:
        raise ValueError("a payload has a length of at least 1")
    return land_bytes(name, bytes([int(byte) & 0xFF]) * int(n), space=space)


def memchr(address, byte: int, space=None):
    """Offset of the first matching byte, or None. Stock returns the
    null pointer on failure; there is no null pointer here."""
    data = resolve_bytes(address, space)
    i = data.find(bytes([int(byte) & 0xFF]))
    return i if i >= 0 else None


def memrchr(address, byte: int, space=None):
    data = resolve_bytes(address, space)
    i = data.rfind(bytes([int(byte) & 0xFF]))
    return i if i >= 0 else None


def strchr(address, byte: int, space=None):
    return memchr(address, byte, space=space)


def strrchr(address, byte: int, space=None):
    return memrchr(address, byte, space=space)


def memmem(haystack, needle, space=None):
    h, n = resolve_bytes(haystack, space), resolve_bytes(needle, space)
    if not n:
        return 0
    i = h.find(n)
    return i if i >= 0 else None


def strstr(haystack, needle, space=None):
    return memmem(haystack, needle, space=space)


strcasestr = strstr  # byte payloads: case folding is strcasecmp's job; see README


def strspn(address, accept: bytes, space=None) -> int:
    data, acc = resolve_bytes(address, space), set(bytes(accept))
    i = 0
    while i < len(data) and data[i] in acc:
        i += 1
    return i


def strcspn(address, reject: bytes, space=None) -> int:
    data, rej = resolve_bytes(address, space), set(bytes(reject))
    i = 0
    while i < len(data) and data[i] not in rej:
        i += 1
    return i


def strpbrk(address, accept: bytes, space=None):
    data, acc = resolve_bytes(address, space), set(bytes(accept))
    for i, c in enumerate(data):
        if c in acc:
            return i
    return None


def tokenize(address, delimiters: bytes, name="token", space=None) -> list:
    """strtok/strsep without the in-place '\\0' writes: each token
    lands as its own payload; returns the token addresses in order.
    Empty tokens (runs of delimiters) are skipped, as strtok does."""
    data = resolve_bytes(address, space)
    delim = set(bytes(delimiters))
    out, cur = [], bytearray()
    for c in data:
        if c in delim:
            if cur:
                out.append(land_bytes(name, bytes(cur), space=space))
                cur = bytearray()
        else:
            cur.append(c)
    if cur:
        out.append(land_bytes(name, bytes(cur), space=space))
    return out


# --------------------------------------------------------------------- ctype
# Portable classification, from musl's own src/ctype/*.c formulas
# (the "C" locale surface musl implements without tables), plus the
# __ctype_b_loc table ported verbatim in ctype_data.py.

def ctype_b(c: int) -> int:
    """The verbatim table: CTYPE_B[c+128] for -128 <= c <= 255."""
    if not -128 <= int(c) <= 255:
        raise ValueError("ctype_b index out of the table's range")
    return CTYPE_B[int(c) + 128]


def _u(c: int) -> int:
    return int(c) & 0xFFFFFFFF


def _range(c: int, base: int, n: int) -> bool:
    """musl's `(unsigned)c - base < n` idiom, with C's unsigned wrap:
    a c below base wraps to a huge unsigned value, not a negative."""
    return ((_u(c) - base) & 0xFFFFFFFF) < n


def isupper(c): return _range(c, 0x41, 26)
def islower(c): return _range(c, 0x61, 26)
def isalpha(c): return _range(_u(c) | 32, 0x61, 26)
def isdigit(c): return _range(c, 0x30, 10)
def isxdigit(c): return isdigit(c) or _range(_u(c) | 32, 0x61, 6)
def isalnum(c): return isalpha(c) or isdigit(c)
def isblank(c): return c == 0x20 or c == 0x09
def iscntrl(c): return _u(c) < 0x20 or c == 0x7F
def isgraph(c): return _range(c, 0x21, 0x5E)
def isprint(c): return _range(c, 0x20, 0x5F)
def ispunct(c): return isgraph(c) and not isalnum(c)
def isspace(c): return c == 0x20 or _range(c, 0x09, 5)
def isascii(c): return not (int(c) & ~0x7F)
def toascii(c): return int(c) & 0x7F
def tolower(c): return (int(c) | 32) if isupper(c) else int(c)
def toupper(c): return (int(c) & 0x5F) if islower(c) else int(c)


def classify(data: bytes) -> list:
    """Classify every byte of a resolved payload with the formulas."""
    names = ("upper", "lower", "alpha", "digit", "xdigit", "alnum",
             "blank", "cntrl", "graph", "print", "punct", "space")
    fns = (isupper, islower, isalpha, isdigit, isxdigit, isalnum,
           isblank, iscntrl, isgraph, isprint, ispunct, isspace)
    return [{n: bool(f(c)) for n, f in zip(names, fns)} for c in data]


# ----------------------------------------------------------------------- math
# Portable scalar math, double precision. The rounding family follows
# musl's src/math/*.c semantics exactly (floor/ceil via the toint
# trick is an evaluation-order device; the SEMANTICS ported are:
# floor/ceil/trunc/round-half-away/rint-half-even, signed-zero rules
# included). Remaining functions are the pure-math definitions musl
# implements in src/math/{fabs,copysign,fmax,fmin,fdim,fmod,remainder,
# frexp,ldexp,modf,sqrt,cbrt,hypot}.c.

def fabs(x): return abs(float(x))


def signbit(x) -> bool:
    return math.copysign(1.0, float(x)) < 0.0


def copysign(x, y): return math.copysign(float(x), float(y))


def isnan(x): return math.isnan(float(x))
def isinf(x): return math.isinf(float(x))
def isfinite(x): return math.isfinite(float(x))


def fpclassify(x) -> str:
    x = float(x)
    if math.isnan(x):
        return "FP_NAN"
    if math.isinf(x):
        return "FP_INFINITE"
    if x == 0.0:
        return "FP_ZERO"  # C's classification name; the field model has
    # no zero STATE — a payload holding 0.0 is data, classified as C does.
    if struct.unpack("<Q", struct.pack("<d", x))[0] & 0x7FF0000000000000 == 0:
        return "FP_SUBNORMAL"
    return "FP_NORMAL"


def floor(x):
    x = float(x)
    if not math.isfinite(x) or x == 0.0:
        return x
    return float(math.floor(x))


def ceil(x):
    x = float(x)
    if not math.isfinite(x) or x == 0.0:
        return x
    return float(math.ceil(x))


def trunc(x):
    x = float(x)
    if not math.isfinite(x) or x == 0.0:
        return x
    return float(math.trunc(x))


def round_half_away(x):
    """musl round(): halfway cases away from zero."""
    x = float(x)
    if not math.isfinite(x) or x == 0.0:
        return x
    return math.copysign(math.floor(abs(x) + 0.5), x)


round = round_half_away  # musl's name; shadows the builtin in this module only


def rint(x):
    """Round to nearest, ties to even (musl rint/nearbyint semantics
    under the default rounding mode)."""
    x = float(x)
    if not math.isfinite(x) or x == 0.0:
        return x
    return float(round_half_even(x))


def round_half_even(x):
    f = math.floor(x)
    diff = x - f
    if diff < 0.5:
        return float(f)
    if diff > 0.5:
        return float(f + 1)
    return float(f if f % 2 == 0 else f + 1)


nearbyint = rint


def lround(x) -> int:
    return int(round_half_away(x))


llround = lround


def fmax(x, y):
    x, y = float(x), float(y)
    if math.isnan(x):
        return y
    if math.isnan(y):
        return x
    if signbit(x) != signbit(y):
        return y if signbit(x) else x
    return x if x >= y else y


def fmin(x, y):
    x, y = float(x), float(y)
    if math.isnan(x):
        return y
    if math.isnan(y):
        return x
    if signbit(x) != signbit(y):
        return x if signbit(x) else y
    return x if x <= y else y


def fdim(x, y):
    x, y = float(x), float(y)
    if math.isnan(x) or math.isnan(y):
        return float("nan")
    return x - y if x > y else 0.0


def fmod(x, y): return math.fmod(float(x), float(y))
def remainder(x, y): return math.remainder(float(x), float(y))
def frexp(x): return math.frexp(float(x))
def ldexp(x, i): return math.ldexp(float(x), int(i))
def modf(x): return math.modf(float(x))
def sqrt(x): return math.sqrt(float(x))
def hypot(x, y): return math.hypot(float(x), float(y))


def cbrt(x):
    x = float(x)
    if x == 0.0 or not math.isfinite(x):
        return x
    return math.copysign(abs(x) ** (1.0 / 3.0), x)
