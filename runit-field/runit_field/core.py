"""runit supervision model, field-converted.

Ports only the supervision state machine of runsv/runsvdir:
services as landed payloads, and run/finish/restart intent as
phase-state records in the address space. Every transition lands a
NEW record; the full history of a service is its chain of record
addresses. States are named (down / run / finish) and wants are
named (up / down / exit) — stock runsv encodes S_DOWN as 0; the
field model carries no zero state, so no numeric state exists here.

This is not an init. A Python package cannot be PID 1, hold
signals, or reap children, and none of that is ported or claimed.
"""
from __future__ import annotations
import json
from .field_layer import default_space

STATES = ("down", "run", "finish")
WANTS = ("up", "down", "exit")

def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode())
def _get(space, addr):
    return json.loads(space.resolve(addr).decode())

class Supervisor:
    """runsvdir analogue: a set of services, each supervised.
    The directory itself is a landed index payload; this object
    holds only the current index address."""
    def __init__(self, space=None):
        self.space = space or default_space()
        self.index_address = _land(self.space, "runit:index", {"kind":"svdir","services":{}})
    @classmethod
    def from_index_address(cls, addr, space=None):
        o = cls.__new__(cls); o.space = space or default_space(); o.index_address = addr; return o
    def _index(self): return _get(self.space, self.index_address)
    def _save(self, idx): self.index_address = _land(self.space, "runit:index", idx)
    def _record(self, idx, name, state, want, restarts, has_finish):
        rec = {"kind":"service","name":name,"state":state,"want":want,
               "restarts":int(restarts),"has_finish":bool(has_finish)}
        addr = _land(self.space, f"service:{name}", rec)
        svc = idx["services"][name]; svc["current"] = addr; svc["history"].append(addr)
        return rec
    # -- registration -------------------------------------------------------
    def define(self, name, has_finish=False, autostart=True):
        idx = self._index()
        if name in idx["services"]: raise ValueError(f"service {name!r} already defined")
        idx["services"][name] = {"current": None, "history": []}
        rec = self._record(idx, name, "down", "up" if autostart else "down", 0, has_finish)
        if autostart: rec = self._record(idx, name, "run", "up", 0, has_finish)
        self._save(idx); return rec
    # -- reads ----------------------------------------------------------------
    def status(self, name):
        idx = self._index(); return _get(self.space, idx["services"][name]["current"])
    def history(self, name):
        idx = self._index()
        return [_get(self.space, a) for a in idx["services"][name]["history"]]
    def history_addresses(self, name):
        return list(self._index()["services"][name]["history"])
    def names(self): return sorted(self._index()["services"])
    # -- transitions ------------------------------------------------------------
    def _transition(self, name, fn):
        idx = self._index(); cur = self.status(name)
        state, want, restarts = fn(cur)
        rec = self._record(idx, name, state, want, restarts, cur["has_finish"])
        self._save(idx); return rec
    def command(self, name, cmd):
        """sv-style intent: 'u' up, 'd' down, 'x' exit, 'o' once."""
        def fn(cur):
            if cmd == "u": return ("run" if cur["state"]=="down" else cur["state"], "up", cur["restarts"])
            if cmd == "d": return ("finish" if (cur["state"]=="run" and cur["has_finish"]) else ("down" if cur["state"]=="run" else cur["state"]), "down", cur["restarts"])
            if cmd == "x": return ("finish" if (cur["state"]=="run" and cur["has_finish"]) else ("down" if cur["state"]=="run" else cur["state"]), "exit", cur["restarts"])
            if cmd == "o": return ("run" if cur["state"]=="down" else cur["state"], "down", cur["restarts"])
            raise ValueError(f"unknown command {cmd!r}")
        return self._transition(name, fn)
    def child_exited(self, name):
        """The supervised process ended. runsv: run -> finish (if a
        finish script exists) else restart-or-down by want."""
        def fn(cur):
            if cur["state"] != "run": raise ValueError("child_exited from non-run state")
            if cur["has_finish"]: return ("finish", cur["want"], cur["restarts"])
            if cur["want"] == "up": return ("run", "up", cur["restarts"]+1)
            return ("down", cur["want"], cur["restarts"])
        return self._transition(name, fn)
    def finish_done(self, name):
        """Finish script completed: restart if want is up, else down."""
        def fn(cur):
            if cur["state"] != "finish": raise ValueError("finish_done from non-finish state")
            if cur["want"] == "up": return ("run", "up", cur["restarts"]+1)
            return ("down", cur["want"], cur["restarts"])
        return self._transition(name, fn)
    def is_exited(self, name):
        s = self.status(name); return s["state"]=="down" and s["want"]=="exit"
