"""Display-plane surface as declared records only.

Stock xf86drmMode enumerates real hardware (connectors/encoders/CRTCs/
planes) by DRM_IOCTL_MODE_GETRESOURCES etc. and modesets it.
Field version: a display configuration is declared, lands as a field
payload, and enumerates back from its address. Records only — no
hardware modesetting is claimed.
"""
from __future__ import annotations
import json
from .field_layer import default_space

DEFAULT_DISPLAY = {
    "connectors": [
        {"connector_id": 1, "type": "HDMI-A", "type_id": 1, "status": "connected",
         "encoder_id": 10, "modes": [{"name": "1920x1080", "hdisplay": 1920, "vdisplay": 1080, "vrefresh": 60},
                                     {"name": "1280x720", "hdisplay": 1280, "vdisplay": 720, "vrefresh": 60}]},
        {"connector_id": 2, "type": "DisplayPort", "type_id": 1, "status": "connected",
         "encoder_id": 11, "modes": [{"name": "2560x1440", "hdisplay": 2560, "vdisplay": 1440, "vrefresh": 60}]},
        {"connector_id": 3, "type": "Virtual", "type_id": 1, "status": "disconnected",
         "encoder_id": 0, "modes": []},
    ],
    "encoders": [
        {"encoder_id": 10, "type": "TMDS", "crtc_id": 20, "possible_crtcs": 1},
        {"encoder_id": 11, "type": "DisplayPort", "crtc_id": 21, "possible_crtcs": 2},
    ],
    "crtcs": [
        {"crtc_id": 20, "x": 0, "y": 0, "width": 1920, "height": 1080, "mode_valid": True},
        {"crtc_id": 21, "x": 0, "y": 0, "width": 2560, "height": 1440, "mode_valid": True},
    ],
    "planes": [
        {"plane_id": 30, "crtc_id": 20, "possible_crtcs": 1, "type": "primary"},
        {"plane_id": 31, "crtc_id": 20, "possible_crtcs": 1, "type": "overlay"},
        {"plane_id": 32, "crtc_id": 21, "possible_crtcs": 2, "type": "primary"},
    ],
}

class DisplayRecord:
    def __init__(self, address, config, space=None):
        self.address = address; self.handle = address; self._config = config
        self._space = space or default_space()
    @classmethod
    def from_address(cls, address, space=None):
        sp = space or default_space()
        return cls(address, json.loads(sp.resolve(address)), space=sp)
    def resources(self): return json.loads(json.dumps(self._config))
    def connectors(self): return self.resources()["connectors"]
    def encoders(self): return self.resources()["encoders"]
    def crtcs(self): return self.resources()["crtcs"]
    def planes(self): return self.resources()["planes"]
    def get_connector(self, cid):
        for c in self.connectors():
            if c["connector_id"] == cid: return c
        raise KeyError(cid)
    def get_crtc(self, cid):
        for c in self.crtcs():
            if c["crtc_id"] == cid: return c
        raise KeyError(cid)
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def declare_display(config=None, name="field-display", space=None):
    sp = space or default_space()
    cfg = json.loads(json.dumps(config or DEFAULT_DISPLAY))
    addr = sp.land(name, json.dumps(cfg).encode())
    return DisplayRecord(addr, cfg, space=sp)
