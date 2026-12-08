"""KMS core objects as declared records.

Stock kernel DRM: connectors, encoders, CRTCs and planes are hardware
state machines (drm_connector.c, drm_crtc.c, drm_plane.c,
drm_encoder.c, drm_bridge.c, drm_probe_helper.c, drm_edid.c), probed
from real display hardware and driven by modeset ioctls.

Field version: a KMS configuration is declared, lands as one field
payload, and enumerates back from its address. Records only — no
hardware probing, no EDID, no display output is claimed.
"""
from __future__ import annotations
import json
from .field_layer import default_space

DEFAULT_KMS = {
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

class KmsRecord:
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
    def get_plane(self, pid):
        for p in self.planes():
            if p["plane_id"] == pid: return p
        raise KeyError(pid)
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def declare_kms(config=None, name="field-kms", space=None):
    sp = space or default_space()
    cfg = json.loads(json.dumps(config or DEFAULT_KMS))
    addr = sp.land(name, json.dumps(cfg).encode())
    return KmsRecord(addr, cfg, space=sp)
