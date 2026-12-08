"""The compositor surface model, re-expressed over field payloads.

Stock wlroots is a library of Wayland compositor building blocks:
a `wlr_surface` commits buffer state, a `wlr_output` carries a mode
(width/height/refresh/scale/transform), a `wlr_seat` routes keyboard/
pointer/touch input to the focused surface, and cage builds a kiosk
on top — one application, maximized, nothing else.

This field version keeps exactly that vocabulary and nothing under
it: every entity is a payload landed in the one holographic address
space (see field_layer.py, v2 — phi walk, no-zero dynamic binary
waveform, dynamic 256-bit addressing, wave carrier, coherence vs
0.5618). A surface is a landed payload; a frame is a landing; output
configuration is a phase-space record; seat routing is a record
naming the seat and surface addresses. Cage's one-app kiosk model is
the top layer: one application surface, resolved by address, filling
its output.

No backend, no renderer, no wire protocol: see the package README
for everything omitted by name.
"""
from __future__ import annotations

import json

from .field_layer import default_space

# Protocol families named (not implemented — the wire protocol itself
# is omitted by name; these are the families wlroots' headers and
# protocol/ XML cover, recorded so the surface model can name what a
# surface/seat/output belongs to).
PROTOCOL_FAMILIES = (
    "core (wl_compositor/wl_surface/wl_output/wl_seat/wl_shm)",
    "xdg-shell (xdg_wm_base/xdg_surface/xdg_toplevel)",
    "layer-shell (zwlr_layer_shell_v1)",
    "output-management (zwlr_output_manager_v1)",
    "gamma-control (zwlr_gamma_control_manager_v1)",
    "screencopy (zwlr_screencopy_manager_v1)",
    "data-control (zwlr_data_control_manager_v1)",
    "foreign-toplevel (zwlr_foreign_toplevel_manager_v1)",
    "idle-inhibit (zwp_idle_inhibit_manager_v1 / cage idle_inhibit_v1)",
    "input-method / virtual-keyboard / virtual-pointer",
    "presentation-time / viewporter / fractional-scale / tearing-control",
)

SURFACE_FORMATS = ("ARGB8888", "XRGB8888", "ABGR8888", "XBGR8888", "RGB565")
_FORMAT_BPP = {"ARGB8888": 4, "XRGB8888": 4, "ABGR8888": 4, "XBGR8888": 4, "RGB565": 2}


def _land_json(kind: str, record: dict) -> str:
    return default_space().land(kind, json.dumps(record, sort_keys=True).encode("utf-8"))


def _resolve_json(address: str) -> dict:
    return json.loads(default_space().resolve(address).decode("utf-8"))


class Output:
    """An output configuration: a phase-space record, not a device."""

    def __init__(self, address: str):
        self.address = address
        rec = _resolve_json(address)
        self.name = rec["name"]
        self.width = rec["width"]
        self.height = rec["height"]
        self.refresh_mhz = rec["refresh_mhz"]
        self.scale = rec["scale"]
        self.transform = rec["transform"]
        self.x = rec["x"]
        self.y = rec["y"]

    @property
    def handle(self) -> str:
        return self.address

    def mode(self) -> dict:
        return {"width": self.width, "height": self.height,
                "refresh_mhz": self.refresh_mhz}

    def dispatch_unit(self) -> dict:
        return default_space().dispatch_unit(self.address)

    @classmethod
    def from_address(cls, address: str) -> "Output":
        return cls(address)


def create_output(name: str, width: int, height: int, refresh_mhz: int = 60000,
                  scale: float = 1.0, transform: str = "normal",
                  x: int = 0, y: int = 0) -> Output:
    if width < 1 or height < 1:
        raise ValueError("output dimensions start at 1 (zero does not exist)")
    addr = _land_json("output", {
        "kind": "output", "name": name, "width": width, "height": height,
        "refresh_mhz": refresh_mhz, "scale": scale, "transform": transform,
        "x": x, "y": y,
    })
    return Output(addr)


class Surface:
    """A surface is a landed payload: header JSON + raw content bytes."""

    def __init__(self, address: str):
        self.address = address
        payload = default_space().resolve(address)
        header, _, data = payload.partition(b"\n")
        rec = json.loads(header.decode("utf-8"))
        self.name = rec["name"]
        self.width = rec["width"]
        self.height = rec["height"]
        self.format = rec["format"]
        self.role = rec["role"]
        self._data = data
        self._frames = 0

    @property
    def handle(self) -> str:
        return self.address

    @property
    def size(self) -> int:
        return self.width * self.height * _FORMAT_BPP[self.format]

    def read(self) -> bytes:
        return self._data

    def dispatch_unit(self) -> dict:
        return default_space().dispatch_unit(self.address)

    @classmethod
    def from_address(cls, address: str) -> "Surface":
        return cls(address)


def create_surface(name: str, width: int, height: int, format: str = "XRGB8888",
                   data: bytes | None = None, role: str = "toplevel") -> Surface:
    if format not in SURFACE_FORMATS:
        raise ValueError(f"undeclared surface format: {format}")
    if width < 1 or height < 1:
        raise ValueError("surface dimensions start at 1 (zero does not exist)")
    size = width * height * _FORMAT_BPP[format]
    if data is None:
        data = bytes(size)
    if len(data) != size:
        raise ValueError(f"surface data {len(data)} B != {size} B for {width}x{height} {format}")
    header = json.dumps({"kind": "surface", "name": name, "width": width,
                         "height": height, "format": format, "role": role},
                        sort_keys=True).encode("utf-8")
    addr = default_space().land("surface", header + b"\n" + data)
    return Surface(addr)


class Frame:
    """A frame is a landing: a record that a surface was presented."""

    def __init__(self, address: str):
        self.address = address
        rec = _resolve_json(address)
        self.surface_address = rec["surface"]
        self.seq = rec["seq"]
        self.output_address = rec["output"]

    @property
    def handle(self) -> str:
        return self.address


def present_frame(surface: Surface, output: Output | None = None) -> Frame:
    surface._frames += 1
    addr = _land_json("frame", {
        "kind": "frame", "surface": surface.address, "seq": surface._frames,
        "output": output.address if output is not None else "",
    })
    return Frame(addr)


class Seat:
    """A seat: an input-routing record (capabilities named, not devices)."""

    def __init__(self, address: str):
        self.address = address
        rec = _resolve_json(address)
        self.name = rec["name"]
        self.capabilities = tuple(rec["capabilities"])
        self.focus_address = rec["focus"]

    @property
    def handle(self) -> str:
        return self.address

    def dispatch_unit(self) -> dict:
        return default_space().dispatch_unit(self.address)

    @classmethod
    def from_address(cls, address: str) -> "Seat":
        return cls(address)


def create_seat(name: str = "seat0", capabilities=("keyboard", "pointer")) -> Seat:
    addr = _land_json("seat", {"kind": "seat", "name": name,
                               "capabilities": list(capabilities), "focus": ""})
    return Seat(addr)


def route_input(seat: Seat, surface: Surface, event: dict) -> dict:
    """Route one input event to a surface: lands a routing record.

    The record names the seat address, the surface address, and the
    event as given. Routing *is* the record; there is no grab/focus
    machinery underneath it in this build.
    """
    addr = _land_json("input", {"kind": "input", "seat": seat.address,
                                "surface": surface.address, "event": event})
    rec = _resolve_json(addr)
    rec["address"] = addr
    return rec


class Kiosk:
    """Cage's model, the top layer: one application, maximized.

    Exactly one application surface may be set; it fills its output
    (effective size = the output's mode). Resolved by address.
    """

    def __init__(self, output: Output):
        self.output = output
        self._app_address = ""

    def set_application(self, surface: Surface) -> None:
        if self._app_address:
            raise ValueError("kiosk already has its one application")
        self._app_address = surface.address

    def application(self) -> Surface:
        if not self._app_address:
            raise ValueError("kiosk has no application yet")
        return Surface.from_address(self._app_address)

    def effective_size(self) -> tuple[int, int]:
        """Maximized: the application fills the output, whatever its own size."""
        return (self.output.width, self.output.height)
