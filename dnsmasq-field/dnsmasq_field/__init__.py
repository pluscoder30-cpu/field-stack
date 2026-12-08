"""dnsmasq, field-converted — DNS cache + DHCP lease state model only.

Stock dnsmasq is a DNS forwarder and DHCP server built around
sockets, a poll/event loop, and per-protocol wire machinery. This
field version ports its state model only: cached answers and leases
land as payloads in one holographic address space (field layer v2:
phi walk, dynamic 256-bit addressing, wave carrier, coherence vs
0.5618, zero does not exist) and are resolved by address.
"""
from .core import DnsCache, LeasePool, land_flags, read_flags
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
__all__ = ["DnsCache","LeasePool","land_flags","read_flags","FieldAddressSpace","FIELD_UNITS_TOTAL","COHERENCE_THRESHOLD","default_space"]
