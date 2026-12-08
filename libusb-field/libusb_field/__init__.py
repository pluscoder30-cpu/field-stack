"""libusb, field-converted — the USB descriptor model over landed payloads.

Stock libusb is a C library whose descriptor parser (descriptor.c)
turns raw USB descriptor bytes into malloc'd structs, whose devices
are known by host-assigned bus/address numbers on top of their
descriptor VID:PID, and whose actual device access is a census of
per-OS backends (linux usbfs/netlink/udev, darwin IOKit, windows
WinUSB/UsbDk, and more). This field version ports the descriptor
model itself — device/config/interface/endpoint parsing byte-exact
against the USB spec layout, endpoint and transfer-type arithmetic —
once, in pure Python stdlib, over Chris Ayotte's field layer v2:
device records are landed payloads identified by their dynamic
256-bit field addresses, with VID:PID and bus/address carried as
payload data, not identity. The per-OS backends, transfer machinery,
and hotplug/event apparatus are omitted by name (see package README).
"""

from .core import (
    DT_CONFIG,
    DT_DEVICE,
    DT_ENDPOINT,
    DT_INTERFACE,
    TRANSFER_TYPES,
    FieldUSBCatalogue,
    all_endpoints,
    bcd_to_string,
    config_power_ma,
    decode_endpoint_address,
    decode_endpoint_attributes,
    decode_max_packet_size,
    endpoint_direction,
    endpoint_number,
    le16,
    le32,
    parse_config_descriptor,
    parse_device_descriptor,
    transfer_type,
    vid_pid_string,
)
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "FieldUSBCatalogue",
    "parse_device_descriptor",
    "parse_config_descriptor",
    "all_endpoints",
    "le16",
    "le32",
    "bcd_to_string",
    "vid_pid_string",
    "endpoint_number",
    "endpoint_direction",
    "decode_endpoint_address",
    "decode_endpoint_attributes",
    "decode_max_packet_size",
    "transfer_type",
    "config_power_ma",
    "TRANSFER_TYPES",
    "DT_DEVICE",
    "DT_CONFIG",
    "DT_INTERFACE",
    "DT_ENDPOINT",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
