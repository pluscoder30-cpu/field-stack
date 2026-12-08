"""st terminal model, field-converted.

Ports only the terminal model of st (src/st.c): the character
grid, the cursor, and scrollback. A screen is a payload: every
state change lands a NEW screen payload in the one holographic
address space, and the current screen is resolved by its address.
There is no rendering here — no glyph is ever rasterised; a cell
carries a character and named attributes, nothing more.

Ported escape boundary (named, see README): printable text, CR,
LF, BS, TAB, and CSI A/B/C/D (cursor moves), H (cup), J (erase in
display 0/1/2), K (erase in line 0/1/2), and SGR 0/1/4/7
(reset/bold/underline/reverse). Everything else in st's escape
handling is omitted by name in the README.
"""
from __future__ import annotations
import json, re
from .field_layer import default_space

BLANK = {"c": " ", "a": []}
_CSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z@`])")

def _blank_row(cols): return [dict(BLANK) for _ in range(cols)]

class Terminal:
    def __init__(self, cols=80, rows=24, scrollback_limit=200, space=None):
        if cols < 1 or rows < 1: raise ValueError("grid must be at least 1x1")
        self.space = space or default_space()
        self.cols, self.rows, self.scrollback_limit = int(cols), int(rows), int(scrollback_limit)
        scr = {"kind":"screen","cols":self.cols,"rows":self.rows,
               "cells":[_blank_row(self.cols) for _ in range(self.rows)],
               "cursor":[0,0],"attrs":[],"scrollback":[]}
        self.screen_address = self._land(scr)
        self.history = [self.screen_address]
    @classmethod
    def from_screen_address(cls, addr, space=None):
        o = cls.__new__(cls); o.space = space or default_space()
        scr = o._get(addr); o.cols, o.rows = scr["cols"], scr["rows"]
        o.scrollback_limit = 200; o.screen_address = addr; o.history = [addr]; return o
    def _land(self, scr): return self.space.land("st:screen", json.dumps(scr, sort_keys=True).encode())
    def _get(self, addr): return json.loads(self.space.resolve(addr).decode())
    def screen(self): return self._get(self.screen_address)
    def text(self): return ["".join(c["c"] for c in row).rstrip() for row in self.screen()["cells"]]
    def cursor(self): return tuple(self.screen()["cursor"])
    def scrollback(self): return list(self.screen()["scrollback"])
    def cell(self, x, y): return dict(self.screen()["cells"][y][x])

    # -- mutation: resolve current payload, mutate, land new payload -----------
    def _commit(self, scr):
        self.screen_address = self._land(scr); self.history.append(self.screen_address)
        return self.screen_address
    def _scroll_up(self, scr):
        top = "".join(c["c"] for c in scr["cells"][0]).rstrip()
        scr["scrollback"] = (scr["scrollback"] + [top])[-self.scrollback_limit:]
        scr["cells"] = scr["cells"][1:] + [_blank_row(self.cols)]
    def feed(self, data: str):
        scr = self.screen(); x, y = scr["cursor"]; attrs = list(scr["attrs"])
        i = 0
        while i < len(data):
            ch = data[i]
            if ch == "\x1b":
                m = _CSI.match(data, i)
                if not m: raise ValueError("unsupported escape sequence (boundary in README)")
                params, final = m.group(1), m.group(2); i = m.end()
                nums = [int(p) if p else 1 for p in params.split(";")] if params else []
                def p(k, default=1): return nums[k] if k < len(nums) and nums[k] != 0 else default
                if final == "A": y = max(0, y - p(0))
                elif final == "B": y = min(self.rows-1, y + p(0))
                elif final == "C": x = min(self.cols-1, x + p(0))
                elif final == "D": x = max(0, x - p(0))
                elif final == "H":
                    y = min(self.rows-1, p(0)-1); x = min(self.cols-1, p(1)-1 if len(nums)>1 else 0)
                elif final == "J":
                    mode = nums[0] if nums else 0
                    if mode == 2: scr["cells"] = [_blank_row(self.cols) for _ in range(self.rows)]
                    elif mode == 0:
                        for cx in range(x, self.cols): scr["cells"][y][cx] = dict(BLANK)
                        for ry in range(y+1, self.rows): scr["cells"][ry] = _blank_row(self.cols)
                    elif mode == 1:
                        for ry in range(0, y): scr["cells"][ry] = _blank_row(self.cols)
                        for cx in range(0, x+1): scr["cells"][y][cx] = dict(BLANK)
                    else: raise ValueError("unsupported ED mode")
                elif final == "K":
                    mode = nums[0] if nums else 0
                    rng = {0: range(x, self.cols), 1: range(0, x+1), 2: range(0, self.cols)}[mode]
                    for cx in rng: scr["cells"][y][cx] = dict(BLANK)
                elif final == "m":
                    codes = nums if nums else [0]
                    for c in codes:
                        if c == 0: attrs = []
                        elif c == 1: attrs = sorted(set(attrs+["bold"]))
                        elif c == 4: attrs = sorted(set(attrs+["underline"]))
                        elif c == 7: attrs = sorted(set(attrs+["reverse"]))
                        else: raise ValueError(f"unsupported SGR code {c} (boundary in README)")
                else: raise ValueError(f"unsupported CSI final {final!r} (boundary in README)")
                continue
            i += 1
            if ch == "\r": x = 0
            elif ch == "\n":
                y += 1
                if y >= self.rows: self._scroll_up(scr); y = self.rows-1
            elif ch == "\b": x = max(0, x-1)
            elif ch == "\t": x = min(self.cols-1, (x//8+1)*8)
            elif ch >= " ":
                scr["cells"][y][x] = {"c": ch, "a": list(attrs)}
                x += 1
                if x >= self.cols:
                    x = 0; y += 1
                    if y >= self.rows: self._scroll_up(scr); y = self.rows-1
            else: raise ValueError(f"unsupported control char {ord(ch)}")
        scr["cursor"] = [x, y]; scr["attrs"] = attrs
        return self._commit(scr)
