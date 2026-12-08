"""libusb's descriptor model, field-converted — a genuine port of the parsing.

Stock libusb (descriptor.c, 65,484 B) parses raw USB descriptor bytes
into malloc'd C structs: device (18 B), configuration (9 B),
interface (9 B), endpoint (7 B, 9 B audio form), walking the byte
stream by each descriptor's own bLength, skipping class/vendor
descriptors into `extra` storage, and decoding little-endian fields
by hand (ReadLittleEndian16/32). Devices are then known to callers
by bus_number / device_address — numbers the host assigned at
enumeration — on top of the VID:PID carried in the device descriptor
itself.

This field version ports that descriptor model — the portable,
spec-defined byte layout — once, in pure Python stdlib, over payloads
landed in Chris Ayotte's field layer v2:

* A parsed device is a landed payload (JSON: the device descriptor,
  the configuration tree, and the enumeration numbers as *data*).
  Its identity is the dynamic 256-bit field address assigned as it
  lands — not its VID:PID, and not its bus/address. VID:PID and
  bus/address are payload content, examined, never identity.
* The raw descriptor bytes land as their own payload, so the parse
  can be re-run from the resolved bytes in any process.
* Endpoint direction bits ride the dynamic binary waveform: one bit
  per endpoint (IN = high, OUT = low), landed as a phase track via
  `land_waveform` and decoded with `waveform_bits`.

THE P18 PARALLEL, DRAWN PRECISELY: stock libusb's bus_number /
device_address are a *physical-address identity* in the catalogue's
P18 sense, with one difference worth stating exactly. P18's Limine
case was a memory address — where the record sits. A USB device
address is where the device sits *on a bus topology*, assigned by
the host during enumeration (SET_ADDRESS), sequential per bus
(1, 2, 3, … as devices enumerate; 0 is the default address every
device starts at before assignment — a working zero in the stock
model). It is not a property of the device: replug the same device
into another port, or reboot, and it can hold a different address,
while its descriptor — VID:PID included — is byte-identical. Two
identical devices (same VID:PID, same serial-less descriptors) are
distinguishable to stock libusb *only* by bus/address. So stock
identity = an intrinsic-but-shared label (VID:PID) plus an
assigned, sequential, topological locator (bus.address, cf. P19 for
the sequential assignment). In the field build neither is identity:
identity is the hash resolution at landing; VID:PID and bus/address
live inside the payload, where they can be read without being
believed as names.

All parsing arithmetic is the spec's, done by hand as stock does it:
little-endian assembly, endpoint number = bEndpointAddress & 0x0f,
direction = bEndpointAddress & 0x80, transfer type =
bmAttributes & 0x03, wMaxPacketSize size = raw & 0x07ff with
additional transactions = ((raw >> 11) & 0x03) + 1 multiplier,
MaxPower in 2 mA units (USB 2.0 high-speed configuration).
"""

from __future__ import annotations

import json

from .field_layer import default_space, waveform_bits

# Descriptor types (libusb.h enum libusb_descriptor_type) and sizes.
DT_DEVICE = 0x01
DT_CONFIG = 0x02
DT_STRING = 0x03
DT_INTERFACE = 0x04
DT_ENDPOINT = 0x05
DT_INTERFACE_ASSOCIATION = 0x0B
DT_BOS = 0x0F
DT_DEVICE_CAPABILITY = 0x10
DT_SS_ENDPOINT_COMPANION = 0x30

DT_DEVICE_SIZE = 18
DT_CONFIG_SIZE = 9
DT_INTERFACE_SIZE = 9
DT_ENDPOINT_SIZE = 7
DT_ENDPOINT_AUDIO_SIZE = 9

ENDPOINT_ADDRESS_MASK = 0x0F   # libusb.h LIBUSB_ENDPOINT_ADDRESS_MASK
ENDPOINT_DIR_MASK = 0x80       # libusb.h LIBUSB_ENDPOINT_DIR_MASK
ENDPOINT_IN = 0x80             # libusb.h LIBUSB_ENDPOINT_IN
ENDPOINT_OUT = 0x00            # libusb.h LIBUSB_ENDPOINT_OUT
TRANSFER_TYPE_MASK = 0x03      # libusb.h LIBUSB_TRANSFER_TYPE_MASK

TRANSFER_TYPES = {0: "control", 1: "isochronous", 2: "bulk", 3: "interrupt"}
ISO_SYNC_TYPES = {0: "none", 1: "async", 2: "adaptive", 3: "sync"}
ISO_USAGE_TYPES = {0: "data", 1: "feedback", 2: "implicit", 3: "reserved"}


def le16(p: bytes) -> int:
    """Stock ReadLittleEndian16: p[1] << 8 | p[0]."""
    return (p[1] << 8) | p[0]


def le32(p: bytes) -> int:
    """Stock ReadLittleEndian32."""
    return (p[3] << 24) | (p[2] << 16) | (p[1] << 8) | p[0]


def bcd_to_string(bcd: int) -> str:
    """Binary-coded decimal release number: 0x0200 -> '2.00', 0x0110 -> '1.10'.

    The high byte is the integer part in BCD, the low byte the
    fractional part in BCD, so each nibble is a decimal digit.
    """
    return f"{bcd >> 8:x}.{bcd & 0xFF:02x}"


def vid_pid_string(id_vendor: int, id_product: int) -> str:
    """The catalogue label, as payload data: '1234:5678' form."""
    return f"{id_vendor:04x}:{id_product:04x}"


# -- endpoint arithmetic, by hand ---------------------------------------------

def endpoint_number(b_endpoint_address: int) -> int:
    return b_endpoint_address & ENDPOINT_ADDRESS_MASK


def endpoint_direction(b_endpoint_address: int) -> str:
    return "IN" if (b_endpoint_address & ENDPOINT_DIR_MASK) == ENDPOINT_IN else "OUT"


def decode_endpoint_address(b_endpoint_address: int) -> dict:
    return {
        "raw": b_endpoint_address,
        "number": endpoint_number(b_endpoint_address),
        "direction": endpoint_direction(b_endpoint_address),
        "reserved_bits_4_6": (b_endpoint_address >> 4) & 0x07,
    }


def transfer_type(bm_attributes: int) -> str:
    return TRANSFER_TYPES[bm_attributes & TRANSFER_TYPE_MASK]


def decode_endpoint_attributes(bm_attributes: int) -> dict:
    out = {"raw": bm_attributes, "transfer_type": transfer_type(bm_attributes)}
    if out["transfer_type"] == "isochronous":
        out["iso_sync_type"] = ISO_SYNC_TYPES[(bm_attributes >> 2) & 0x03]
        out["iso_usage_type"] = ISO_USAGE_TYPES[(bm_attributes >> 4) & 0x03]
    return out


def decode_max_packet_size(w_max_packet_size: int) -> dict:
    """wMaxPacketSize: bits 0:10 packet size, bits 11:12 additional
    transactions per microframe (stored value + 1 = multiplier)."""
    size = w_max_packet_size & 0x07FF
    additional = (w_max_packet_size >> 11) & 0x03
    return {
        "raw": w_max_packet_size,
        "packet_size": size,
        "additional_transactions": additional,
        "multiplier": additional + 1,
        "effective_per_microframe": size * (additional + 1),
    }


def config_power_ma(max_power: int, unit_ma: int = 2) -> int:
    """Configuration MaxPower, in units of 2 mA (USB 2.0 / high-speed)."""
    return max_power * unit_ma


# -- descriptor parsing (stock descriptor.c, ported) ----------------------------

def _header(buf: bytes, off: int):
    if len(buf) - off < 2:
        raise ValueError("short descriptor: no header")
    return buf[off], buf[off + 1]  # bLength, bDescriptorType


def parse_device_descriptor(data: bytes) -> dict:
    """The 18-byte device descriptor (USB spec 9.6.1 / libusb.h struct)."""
    if len(data) < DT_DEVICE_SIZE:
        raise ValueError(f"short device descriptor read {len(data)}/{DT_DEVICE_SIZE}")
    b_length, b_type = data[0], data[1]
    if b_type != DT_DEVICE:
        raise ValueError(f"unexpected descriptor 0x{b_type:x} (expected 0x1)")
    if b_length < DT_DEVICE_SIZE:
        raise ValueError(f"invalid device bLength ({b_length})")
    desc = {
        "bLength": b_length,
        "bDescriptorType": b_type,
        "bcdUSB": le16(data[2:4]),
        "bcdUSB_string": bcd_to_string(le16(data[2:4])),
        "bDeviceClass": data[4],
        "bDeviceSubClass": data[5],
        "bDeviceProtocol": data[6],
        "bMaxPacketSize0": data[7],
        "idVendor": le16(data[8:10]),
        "idProduct": le16(data[10:12]),
        "bcdDevice": le16(data[12:14]),
        "bcdDevice_string": bcd_to_string(le16(data[12:14])),
        "iManufacturer": data[14],
        "iProduct": data[15],
        "iSerialNumber": data[16],
        "bNumConfigurations": data[17],
    }
    desc["vid_pid"] = vid_pid_string(desc["idVendor"], desc["idProduct"])
    return desc


def _parse_endpoint(buf: bytes, off: int):
    """One endpoint descriptor at off; returns (dict, consumed incl. extras)."""
    b_length, b_type = _header(buf, off)
    if b_type != DT_ENDPOINT:
        raise ValueError(f"unexpected descriptor 0x{b_type:x} (expected 0x5)")
    if b_length < DT_ENDPOINT_SIZE:
        raise ValueError(f"invalid endpoint bLength ({b_length})")
    if off + b_length > len(buf):
        raise ValueError("short endpoint descriptor read")
    ep = {
        "bLength": b_length,
        "bDescriptorType": b_type,
        "bEndpointAddress": buf[off + 2],
        "bmAttributes": buf[off + 3],
        "wMaxPacketSize": le16(buf[off + 4:off + 6]),
        "bInterval": buf[off + 6],
    }
    ep["endpoint"] = decode_endpoint_address(ep["bEndpointAddress"])
    ep["attributes"] = decode_endpoint_attributes(ep["bmAttributes"])
    ep["max_packet"] = decode_max_packet_size(ep["wMaxPacketSize"])
    if b_length >= DT_ENDPOINT_AUDIO_SIZE:
        ep["bRefresh"] = buf[off + 7]
        ep["bSynchAddress"] = buf[off + 8]
    # Skip class/vendor descriptors after the endpoint into extra (stock).
    pos = off + b_length
    begin = pos
    while len(buf) - pos >= 2:
        xl, xt = _header(buf, pos)
        if xl < 2:
            raise ValueError(f"invalid extra ep desc len ({xl})")
        if pos + xl > len(buf):
            break
        if xt in (DT_ENDPOINT, DT_INTERFACE, DT_CONFIG, DT_DEVICE):
            break
        pos += xl
    ep["extra"] = buf[begin:pos].hex()
    ep["extra_length"] = pos - begin
    return ep, pos - off


def _parse_interface(buf: bytes, off: int):
    """One interface (all its altsettings) at off; returns (dict, consumed)."""
    start = off
    altsettings = []
    interface_number = None
    while len(buf) - off >= DT_INTERFACE_SIZE:
        b_length, b_type = buf[off], buf[off + 1]
        if b_type != DT_INTERFACE:
            break
        if b_length < DT_INTERFACE_SIZE:
            raise ValueError(f"invalid interface bLength ({b_length})")
        if off + b_length > len(buf):
            raise ValueError("short interface descriptor read")
        alt = {
            "bLength": b_length,
            "bDescriptorType": b_type,
            "bInterfaceNumber": buf[off + 2],
            "bAlternateSetting": buf[off + 3],
            "bNumEndpoints": buf[off + 4],
            "bInterfaceClass": buf[off + 5],
            "bInterfaceSubClass": buf[off + 6],
            "bInterfaceProtocol": buf[off + 7],
            "iInterface": buf[off + 8],
            "endpoints": [],
        }
        if interface_number is None:
            interface_number = alt["bInterfaceNumber"]
        elif alt["bInterfaceNumber"] != interface_number:
            break
        off += b_length
        # Class/vendor extras before the endpoints (stock: into extra).
        begin = off
        while len(buf) - off >= 2:
            xl, xt = _header(buf, off)
            if xl < 2:
                raise ValueError(f"invalid extra intf desc len ({xl})")
            if off + xl > len(buf):
                break
            if xt in (DT_INTERFACE, DT_ENDPOINT, DT_CONFIG, DT_DEVICE):
                break
            off += xl
        alt["extra"] = buf[begin:off].hex()
        alt["extra_length"] = off - begin
        for _ in range(alt["bNumEndpoints"]):
            ep, consumed = _parse_endpoint(buf, off)
            alt["endpoints"].append(ep)
            off += consumed
        altsettings.append(alt)
        # Continue only if the next descriptor is an altsetting of this interface.
        if len(buf) - off < DT_INTERFACE_SIZE or buf[off + 1] != DT_INTERFACE \
                or buf[off + 2] != interface_number:
            break
    if not altsettings:
        raise ValueError("expected interface descriptor")
    return {"bInterfaceNumber": interface_number, "altsettings": altsettings}, off - start


def parse_config_descriptor(data: bytes) -> dict:
    """The configuration descriptor tree (USB spec 9.6.3, stock parse_configuration).

    Layout: the 9-byte config header, then per interface its
    descriptors; unknown class/vendor descriptors are skipped into
    `extra`, exactly as stock collects them.
    """
    if len(data) < DT_CONFIG_SIZE:
        raise ValueError(f"short config descriptor read {len(data)}/{DT_CONFIG_SIZE}")
    b_length, b_type = data[0], data[1]
    if b_type != DT_CONFIG:
        raise ValueError(f"unexpected descriptor 0x{b_type:x} (expected 0x2)")
    if b_length < DT_CONFIG_SIZE:
        raise ValueError(f"invalid config bLength ({b_length})")
    config = {
        "bLength": b_length,
        "bDescriptorType": b_type,
        "wTotalLength": le16(data[2:4]),
        "bNumInterfaces": data[4],
        "bConfigurationValue": data[5],
        "iConfiguration": data[6],
        "bmAttributes": data[7],
        "self_powered": bool(data[7] & 0x40),
        "remote_wakeup": bool(data[7] & 0x20),
        "MaxPower": data[8],
        "max_power_ma": config_power_ma(data[8]),
        "interfaces": [],
    }
    if config["wTotalLength"] > len(data):
        raise ValueError(
            f"wTotalLength {config['wTotalLength']} exceeds supplied {len(data)} bytes")
    off = b_length
    extra = bytearray()
    for _ in range(config["bNumInterfaces"]):
        # Skip/collect class/vendor descriptors before the interface (stock).
        begin = off
        while len(data) - off >= 2:
            xl, xt = _header(data, off)
            if xl < 2:
                raise ValueError(f"invalid extra config desc len ({xl})")
            if off + xl > len(data):
                break
            if xt in (DT_ENDPOINT, DT_INTERFACE, DT_CONFIG, DT_DEVICE):
                break
            off += xl
        extra += data[begin:off]
        iface, consumed = _parse_interface(data, off)
        config["interfaces"].append(iface)
        off += consumed
    config["extra"] = bytes(extra).hex()
    config["extra_length"] = len(extra)
    config["parsed_length"] = off
    return config


def all_endpoints(config: dict) -> list:
    """Every endpoint dict in the tree, in descriptor order."""
    out = []
    for iface in config["interfaces"]:
        for alt in iface["altsettings"]:
            out.extend(alt["endpoints"])
    return out


# -- the catalogue --------------------------------------------------------------

def _land_json(space, name, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldUSBCatalogue:
    """A device catalogue whose records are landed payloads.

    The object holds only the address of the current catalogue-state
    payload. A device record (device + config parse, raw-descriptor
    address, endpoint-direction waveform address, and the
    enumeration numbers bus/usb_address as payload data) is one
    landed payload; the state payload lists device addresses and is
    re-landed on every add — nothing is mutated in place.
    """

    def __init__(self, space_obj=None):
        self.space = space_obj if space_obj is not None else default_space()
        self._state_addr = None

    @classmethod
    def adopt(cls, space_obj, state_address: str) -> "FieldUSBCatalogue":
        st = _resolve_json(space_obj, state_address)
        if st.get("type") != "catalogue_state":
            raise ValueError("address does not resolve to a catalogue state")
        cat = cls(space_obj)
        cat._state_addr = state_address
        return cat

    def state_address(self):
        return self._state_addr

    def _state(self):
        return None if self._state_addr is None else _resolve_json(self.space, self._state_addr)

    def __len__(self) -> int:
        st = self._state()
        return 0 if st is None else len(st["devices"])

    def add_device(self, device_bytes: bytes, config_bytes: bytes,
                   bus_number: int, usb_address: int) -> str:
        """Parse and land one device. bus_number/usb_address are the
        host's enumeration assignments — recorded as data, never used
        as identity (see the module docstring's P18 parallel)."""
        device = parse_device_descriptor(device_bytes)
        config = parse_config_descriptor(config_bytes)
        raw_addr = self.space.land(
            "usb-raw-descriptors",
            bytes(device_bytes) + bytes(config_bytes))
        eps = all_endpoints(config)
        bits = [1 if ep["endpoint"]["direction"] == "IN" else 0 for ep in eps]
        waveform_addr = self.space.land_waveform("usb-endpoint-directions", bits)
        record = {
            "type": "device",
            "vid_pid": device["vid_pid"],
            "idVendor": device["idVendor"],
            "idProduct": device["idProduct"],
            "bus_number": bus_number,
            "usb_address": usb_address,
            "enumeration_label": f"{bus_number}.{usb_address}",
            "device_descriptor": device,
            "config_descriptor": config,
            "raw_descriptors_address": raw_addr,
            "directions_waveform_address": waveform_addr,
        }
        addr = _land_json(self.space, "usb-device", record)
        devices = [] if self._state() is None else list(self._state()["devices"])
        devices.append(addr)
        self._state_addr = _land_json(
            self.space, "usb-catalogue-state",
            {"type": "catalogue_state", "devices": devices})
        return addr

    def get_device(self, address: str) -> dict:
        rec = _resolve_json(self.space, address)
        if rec.get("type") != "device":
            raise ValueError("address does not resolve to a device record")
        return rec

    def list_devices(self) -> list:
        st = self._state()
        return [] if st is None else [self.get_device(a) for a in st["devices"]]

    def find_by_vid_pid(self, vid_pid: str) -> list:
        """Lookup by the shared label — returns every match; the label
        does not identify, so duplicates are a normal result."""
        return [d for d in self.list_devices() if d["vid_pid"] == vid_pid]

    def direction_bits(self, address: str) -> list:
        rec = self.get_device(address)
        payload = self.space.resolve(rec["directions_waveform_address"])
        return waveform_bits(json.loads(payload.decode("utf-8")))

    def reparse_from_raw(self, address: str) -> dict:
        """Re-run the parse from the landed raw bytes (any process)."""
        rec = self.get_device(address)
        raw = self.space.resolve(rec["raw_descriptors_address"])
        return {
            "device_descriptor": parse_device_descriptor(raw[:DT_DEVICE_SIZE]),
            "config_descriptor": parse_config_descriptor(raw[DT_DEVICE_SIZE:]),
        }
