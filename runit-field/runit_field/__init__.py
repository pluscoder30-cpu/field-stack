"""runit, field-converted — the supervision state model only.

Stock runit is a Unix init scheme: runit as PID 1, runsvdir scanning
a service directory, runsv supervising each child with signals and
finish scripts. This field version ports the supervision model
only: services land as payloads in one holographic address space
(field layer v2) and run/finish/restart intent is carried as
phase-state records resolved by address. It is not an init — a
Python package is not PID 1 — and no signal is ever sent.
"""
from .core import STATES, WANTS, Supervisor
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
__all__ = ["Supervisor","STATES","WANTS","FieldAddressSpace","FIELD_UNITS_TOTAL","COHERENCE_THRESHOLD","default_space"]
