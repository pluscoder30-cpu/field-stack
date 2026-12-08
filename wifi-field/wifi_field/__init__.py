"""Linux Wi-Fi stack (mac80211 + cfg80211) — field conversion.

The 802.11 MAC + cfg80211 configuration surface — wiphy
registration, virtual interfaces, stations, keys, per-AC frame
queues — re-expressed over the field layer v2: every record is a
landed payload addressed by its dynamic 256-bit hash address, and
binary state rides the dynamic binary waveform (zero does not
exist). See ../README.md for what is replaced and what is omitted
by name.
"""

from .wifi import (
    ACCESS_CATEGORIES,
    CIPHERS,
    IFTYPES,
    WifiField,
)

__all__ = [
    "ACCESS_CATEGORIES",
    "CIPHERS",
    "IFTYPES",
    "WifiField",
]
