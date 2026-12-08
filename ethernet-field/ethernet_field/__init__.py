"""Linux Ethernet (net core + phylib), field-converted.

Devices, queues, frames and PHY link state as payloads landing in
the one holographic address space (field layer v2: phi walk, dynamic
256-bit addressing, dynamic binary waveform, coherence vs 0.5618).
The sk_buff buffer-chain model is replaced by a frame payload with a
header that lands and resolves by address. See README for replaced /
omitted-by-name lists and what is NOT claimed.
"""
from .ethernet import NetDevice, Queue, fcs, land_frame, land_phy, register_device, resolve_frame, resolve_phy, transmit
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space, waveform_bits, waveform_phases
__all__ = ["NetDevice","Queue","fcs","land_frame","land_phy","register_device","resolve_frame","resolve_phy","transmit",
"COHERENCE_THRESHOLD","FIELD_UNITS_TOTAL","FieldAddressSpace","default_space","waveform_bits","waveform_phases"]
