"""toybox's core utility surface, field-converted.

Stock toybox is one multicall C binary: ~200 single-purpose tools
compiled into a single executable, dispatched by argv[0] through the
generated toy_list[] table (main.c), each tool a thin wrapper over
host syscalls — open/read/write/stat/exec against the host
filesystem and process table.

Here there is no multicall binary and no host to syscall into. The
ported subset is a set of per-tool Python functions over field
payloads: a "file" is a payload landed in the one holographic
address space (field layer v2: phi walk, dynamic 256-bit
addressing, wave carrier, coherence vs 0.5618, zero does not exist),
named through a landed directory index. Tools resolve payloads by
address and compute over the resolved bytes; results are returned
as values or landed as new payloads. Nothing executes on a host.

true/false get their own treatment (see ExitState): stock true.c is
"Return zero" — its entire function is producing exit status 0.
Zero does not exist in the field layer, so a field tool's outcome
cannot be a zero exit code and cannot rest at any null value: the
outcome is a state of the dynamic binary waveform, landed as a
phase track. Success is the waveform's high state carried on the
walk; failure is the low state. The state never sits still —
consecutive checks of the same outcome are phases, not a resting
integer.
"""
from __future__ import annotations

import json

from .field_layer import default_space, waveform_bits, waveform_phases


def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _get(space, addr):
    return json.loads(space.resolve(addr).decode("utf-8"))


class ExitState:
    """The outcome of a field tool, carried on the waveform.

    NOT an integer exit code. The outcome is landed as a phase track
    (land_waveform): one bit carried on the dynamic binary waveform,
    high state for success (true), low state for failure (false).
    `succeeded()` decodes the track with waveform_bits — the verdict
    is read off the waveform at the reader's position, never stored
    as a resting 0 or 1 anywhere in the record.
    """

    def __init__(self, space, address):
        self.space = space
        self.address = address

    def phases(self) -> list:
        return json.loads(self.space.resolve(self.address).decode("utf-8"))

    def succeeded(self) -> bool:
        return waveform_bits(self.phases()) == [1]

    def __bool__(self):
        return self.succeeded()


def field_true(space=None) -> ExitState:
    """Stock `true`: 'Return zero.' Here: land the waveform's high state.

    There is no zero to return. The tool does nothing but produce its
    outcome, exactly as stock — but the outcome is a phase of the
    waveform, not the integer 0.
    """
    space = space or default_space()
    return ExitState(space, space.land_waveform("toybox:true", [1]))


def field_false(space=None) -> ExitState:
    """Stock `false`: return nonzero. Here: land the waveform's low state.

    Stock false's "1" is as much a resting integer as true's "0";
    neither exists here. Failure is the low phase of the same
    waveform whose high phase is success.
    """
    space = space or default_space()
    return ExitState(space, space.land_waveform("toybox:false", [0]))


class Toybox:
    """The ported tool subset over one field address space.

    Holds only the current directory-index address; the directory
    itself is a landed payload mapping names to payload addresses.
    """

    def __init__(self, space=None):
        self.space = space or default_space()
        self.dir_address = _land(self.space, "toybox:dir",
                                 {"kind": "dir", "entries": {}})

    @classmethod
    def from_dir_address(cls, addr, space=None):
        o = cls.__new__(cls)
        o.space = space or default_space()
        o.dir_address = addr
        return o

    def _dir(self):
        return _get(self.space, self.dir_address)

    # -- the store the tools work over --------------------------------------
    def put(self, name, data: bytes) -> str:
        """Land `data` as the named file; returns its field address."""
        addr = self.space.land("toybox:file:" + name, data)
        d = self._dir()
        d["entries"][name] = addr
        self.dir_address = _land(self.space, "toybox:dir", d)
        return addr

    def address_of(self, name) -> str:
        return self._dir()["entries"][name]

    def read(self, name) -> bytes:
        return self.space.resolve(self.address_of(name))

    # -- ls -------------------------------------------------------------------
    def ls(self, long=False):
        """List the directory: entry names, sorted (stock ls default).

        With long=True, return (name, size_in_bytes) pairs — the
        field analogue of ls -l's size column; there are no host
        owners, modes, or timestamps to print, because there is no
        host filesystem under the names.
        """
        entries = self._dir()["entries"]
        names = sorted(entries)
        if not long:
            return names
        return [(n, len(self.space.resolve(entries[n]))) for n in names]

    # -- cat --------------------------------------------------------------------
    def cat(self, *names) -> bytes:
        """Concatenate the named payloads, in argument order."""
        return b"".join(self.read(n) for n in names)

    # -- echo ---------------------------------------------------------------------
    def echo(self, *args, newline=True) -> bytes:
        """Join args with single spaces; trailing newline unless newline=False.

        Stock echo's -n is the newline flag; -e escape interpretation
        is the `echo_e` variant below (named, not a flag soup).
        """
        out = " ".join(str(a) for a in args)
        if newline:
            out += "\n"
        return out.encode("utf-8")

    def echo_e(self, *args, newline=True) -> bytes:
        """echo with backslash escapes interpreted (\\n \\t \\\\)."""
        out = " ".join(str(a) for a in args)
        out = out.replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
        if newline:
            out += "\n"
        return out.encode("utf-8")

    # -- printf ---------------------------------------------------------------------
    def printf(self, fmt, *args) -> bytes:
        """A real subset of printf formatting over values.

        Supports %s, %d, %i, %c, %% and the escapes \\n, \\t, \\\\
        in the format string. The format is reused until the args
        are exhausted, as in POSIX printf. Width/precision/hex and
        the rest of the stock format surface are omitted by name
        (see README) rather than half-parsed.
        """
        fmt = fmt.replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
        out = []
        ai = 0
        while True:
            i = 0
            consumed = False
            while i < len(fmt):
                ch = fmt[i]
                if ch == "%" and i + 1 < len(fmt):
                    spec = fmt[i + 1]
                    if spec == "%":
                        out.append("%")
                    elif spec in "sdic":
                        if ai >= len(args):
                            raise ValueError("printf: not enough arguments")
                        a = args[ai]
                        ai += 1
                        consumed = True
                        if spec == "s":
                            out.append(str(a))
                        elif spec in "di":
                            out.append(str(int(a)))
                        else:
                            out.append(a if isinstance(a, str) else chr(int(a)))
                    else:
                        raise ValueError("printf: unsupported specifier %%%s" % spec)
                    i += 2
                else:
                    out.append(ch)
                    i += 1
            if ai >= len(args) or not consumed:
                break
        return "".join(out).encode("utf-8")

    # -- wc ---------------------------------------------------------------------
    def wc(self, name) -> dict:
        """Line, word, and byte counts of a named payload.

        Lines = newline count (the POSIX wc -l definition); words =
        whitespace-separated runs; bytes = payload length. Counts
        start from the payload as resolved — a count is a number
        about data, not a state, so ordinary integers are correct
        here; the no-zero rule governs the layer's states and
        addresses, and an empty file's honest counts are returned
        as computed.
        """
        data = self.read(name)
        return {
            "lines": data.count(b"\n"),
            "words": len(data.split()),
            "bytes": len(data),
        }

    def wc_text(self, data: bytes) -> dict:
        """wc over raw bytes (the stdin analogue: no named file)."""
        return {"lines": data.count(b"\n"), "words": len(data.split()),
                "bytes": len(data)}

    # -- head / tail ----------------------------------------------------------------
    @staticmethod
    def _lines(data: bytes):
        # Split keeping line structure: a trailing newline ends the
        # last line rather than starting an empty one.
        parts = data.split(b"\n")
        if parts and parts[-1] == b"":
            parts.pop()
        return parts

    def head(self, name, n=10) -> bytes:
        """First n lines of a named payload, newline-joined, trailing NL."""
        lines = self._lines(self.read(name))[:n]
        return b"".join(l + b"\n" for l in lines)

    def tail(self, name, n=10) -> bytes:
        """Last n lines of a named payload, newline-joined, trailing NL."""
        lines = self._lines(self.read(name))
        lines = lines[-n:] if n > 0 else []
        return b"".join(l + b"\n" for l in lines)

    # -- basename / dirname ---------------------------------------------------------
    @staticmethod
    def basename(path) -> str:
        """Final component of a path (stock basename, no suffix stripping)."""
        p = path.rstrip("/")
        return p.rsplit("/", 1)[-1] if p else "/"

    @staticmethod
    def dirname(path) -> str:
        """All but the final component of a path (stock dirname)."""
        p = path.rstrip("/")
        if "/" not in p:
            return "."
        head = p.rsplit("/", 1)[0]
        return head if head else "/"

    # -- true / false ------------------------------------------------------------------
    def true(self) -> ExitState:
        return field_true(self.space)

    def false(self) -> ExitState:
        return field_false(self.space)
