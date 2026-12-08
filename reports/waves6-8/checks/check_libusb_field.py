"""Wave 8 runnable checks — libusb-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + libusb_field only.

The fixture is a hand-constructed descriptor set, built byte by byte
below from the USB spec layout (and cross-checked against an
independent struct.pack construction in this script):

  Device descriptor (18 B, spec 9.6.1):
    bLength=18 bDescriptorType=1 bcdUSB=0x0200 class/sub/proto=0
    bMaxPacketSize0=64 idVendor=0x1234 idProduct=0x5678
    bcdDevice=0x0100 iManufacturer=1 iProduct=2 iSerialNumber=3
    bNumConfigurations=1
  Configuration (wTotalLength=36):
    header 9 B: type=2 wTotalLength=36 bNumInterfaces=1
      bConfigurationValue=1 iConfiguration=0 bmAttributes=0xC0
      MaxPower=50
    one class-specific extra descriptor 4 B: type=0x24
    interface 9 B: type=4 number=0 alt=0 numEndpoints=2 class=0xFF
    endpoint 7 B: addr=0x81 bmAttributes=2 wMaxPacketSize=512 interval=0
    endpoint 7 B: addr=0x02 bmAttributes=3 wMaxPacketSize=64 interval=10

Hand arithmetic:
  0x81 & 0x0f = 1, 0x81 & 0x80 = IN;  0x02 & 0x0f = 2, no dir bit = OUT
  bmAttributes & 0x03: 2 = bulk, 3 = interrupt, 0 = control, 1 = iso
  wMaxPacketSize 512 = 0x0200 -> LE bytes 00 02; size bits = 512,
    additional = 0, effective = 512
  wMaxPacketSize raw 0x1200 = 4608: size = 0x1200 & 0x7ff = 512,
    additional = (0x1200 >> 11) & 3 = 2, multiplier 3, effective 1536
  MaxPower 50 units x 2 mA = 100 mA; bmAttributes 0xC0: bit6 set
    (self-powered), bit5 clear (no remote wakeup)
  bcd 0x0200 -> "2.00", 0x0100 -> "1.00", 0x0110 -> "1.10"
  VID:PID = 0x1234:0x5678 -> "1234:5678" (4660:22136 decimal)

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="libusb-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "libusb-field"))

from libusb_field import (
    FieldUSBCatalogue,
    all_endpoints,
    bcd_to_string,
    config_power_ma,
    decode_endpoint_address,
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
from libusb_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# --- the hand-constructed fixture ---------------------------------------------
DEVICE = bytes([
    18, 1,                # bLength, DT_DEVICE
    0x00, 0x02,           # bcdUSB = 0x0200 (LE)
    0, 0, 0,              # class, subclass, protocol
    64,                   # bMaxPacketSize0
    0x34, 0x12,           # idVendor = 0x1234 (LE)
    0x78, 0x56,           # idProduct = 0x5678 (LE)
    0x00, 0x01,           # bcdDevice = 0x0100 (LE)
    1, 2, 3,              # iManufacturer, iProduct, iSerialNumber
    1,                    # bNumConfigurations
])
CONFIG = bytes([
    9, 2, 36, 0, 1, 1, 0, 0xC0, 50,          # config header
    4, 0x24, 0x01, 0x00,                     # class-specific extra
    9, 4, 0, 0, 2, 0xFF, 0, 0, 0,            # interface
    7, 5, 0x81, 2, 0x00, 0x02, 0,            # endpoint IN 1, bulk, 512
    7, 5, 0x02, 3, 0x40, 0x00, 10,           # endpoint OUT 2, interrupt, 64
])

# Independent construction route: struct.pack from the field values.
DEVICE2 = struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x0200, 0, 0, 0, 64,
                      0x1234, 0x5678, 0x0100, 1, 2, 3, 1)
CONFIG2 = b"".join([
    struct.pack("<BBHBBBBB", 9, 2, 36, 1, 1, 0, 0xC0, 50),
    bytes([4, 0x24, 0x01, 0x00]),
    struct.pack("<BBBBBBBBB", 9, 4, 0, 0, 2, 0xFF, 0, 0, 0),
    struct.pack("<BBBBHB", 7, 5, 0x81, 2, 512, 0),
    struct.pack("<BBBBHB", 7, 5, 0x02, 3, 64, 10),
])
check("fixture: hand byte list == independent struct.pack construction",
      DEVICE == DEVICE2 and CONFIG == CONFIG2 and len(DEVICE) == 18 and len(CONFIG) == 36)

# --- little-endian assembly, hand values ----------------------------------------
check("le16(34 12) == 0x1234 == 4660", le16(bytes([0x34, 0x12])) == 0x1234 == 4660)
check("le32(78 56 34 12) == 0x12345678", le32(bytes([0x78, 0x56, 0x34, 0x12])) == 0x12345678)
check("bcd strings: 0x0200->2.00, 0x0100->1.00, 0x0110->1.10",
      bcd_to_string(0x0200) == "2.00" and bcd_to_string(0x0100) == "1.00"
      and bcd_to_string(0x0110) == "1.10")
check("vid_pid_string(0x1234, 0x5678) == '1234:5678'",
      vid_pid_string(0x1234, 0x5678) == "1234:5678")

# --- device descriptor parse ------------------------------------------------------
dev = parse_device_descriptor(DEVICE)
check("device: bLength/type/bcdUSB", dev["bLength"] == 18 and dev["bDescriptorType"] == 1
      and dev["bcdUSB"] == 0x0200 and dev["bcdUSB_string"] == "2.00")
check("device: class 0, bMaxPacketSize0 64", dev["bDeviceClass"] == 0 and dev["bMaxPacketSize0"] == 64)
check("device: VID 0x1234 / PID 0x5678 / vid_pid label",
      dev["idVendor"] == 0x1234 and dev["idProduct"] == 0x5678 and dev["vid_pid"] == "1234:5678")
check("device: bcdDevice 0x0100, string indices 1/2/3, 1 config",
      dev["bcdDevice"] == 0x0100 and dev["bcdDevice_string"] == "1.00"
      and (dev["iManufacturer"], dev["iProduct"], dev["iSerialNumber"]) == (1, 2, 3)
      and dev["bNumConfigurations"] == 1)

# --- config tree parse --------------------------------------------------------------
cfg = parse_config_descriptor(CONFIG)
check("config: wTotalLength 36 == byte length, 1 interface, value 1",
      cfg["wTotalLength"] == 36 == len(CONFIG) and cfg["bNumInterfaces"] == 1
      and cfg["bConfigurationValue"] == 1)
check("config: bmAttributes 0xC0 self-powered, no remote wakeup, MaxPower 50 -> 100 mA",
      cfg["self_powered"] is True and cfg["remote_wakeup"] is False
      and cfg["MaxPower"] == 50 and cfg["max_power_ma"] == 100
      and config_power_ma(50) == 100 and config_power_ma(50, 8) == 400)
check("config: class-specific extra collected (4 B, type 0x24)",
      cfg["extra_length"] == 4 and cfg["extra"] == "04240100")
check("config: parsed_length consumes all 36 bytes", cfg["parsed_length"] == 36)
iface = cfg["interfaces"][0]
alt = iface["altsettings"][0]
check("interface: number 0, one altsetting, class 0xFF, 2 endpoints",
      iface["bInterfaceNumber"] == 0 and len(iface["altsettings"]) == 1
      and alt["bInterfaceClass"] == 0xFF and alt["bNumEndpoints"] == 2)

eps = all_endpoints(cfg)
check("endpoints: exactly 2, in descriptor order",
      [e["bEndpointAddress"] for e in eps] == [0x81, 0x02])
ep1, ep2 = eps
check("ep1: number 1 IN, bulk, wMaxPacketSize 512, interval 0",
      ep1["endpoint"] == {"raw": 0x81, "number": 1, "direction": "IN", "reserved_bits_4_6": 0}
      and ep1["attributes"]["transfer_type"] == "bulk"
      and ep1["wMaxPacketSize"] == 512 and ep1["bInterval"] == 0)
check("ep1: max-packet decode size 512, additional 0, effective 512",
      ep1["max_packet"] == {"raw": 512, "packet_size": 512,
                            "additional_transactions": 0, "multiplier": 1,
                            "effective_per_microframe": 512})
check("ep2: number 2 OUT, interrupt, wMaxPacketSize 64, interval 10",
      ep2["endpoint"]["number"] == 2 and ep2["endpoint"]["direction"] == "OUT"
      and ep2["attributes"]["transfer_type"] == "interrupt"
      and ep2["wMaxPacketSize"] == 64 and ep2["bInterval"] == 10)

# --- endpoint / transfer arithmetic by hand -------------------------------------------
check("endpoint arithmetic: 0x8f -> 15 IN; 0x00 -> 0 OUT",
      decode_endpoint_address(0x8F)["number"] == 15
      and decode_endpoint_address(0x8F)["direction"] == "IN"
      and endpoint_number(0x00) == 0 and endpoint_direction(0x00) == "OUT")
check("transfer types: 0 control, 1 iso, 2 bulk, 3 interrupt (mask 0x03, 0xFE->bulk)",
      [transfer_type(a) for a in (0, 1, 2, 3)] == ["control", "isochronous", "bulk", "interrupt"]
      and transfer_type(0xFE) == "bulk")
check("max-packet hand case: raw 0x1200 -> size 512, additional 2, x3, effective 1536",
      decode_max_packet_size(0x1200) == {"raw": 0x1200, "packet_size": 512,
                                         "additional_transactions": 2, "multiplier": 3,
                                         "effective_per_microframe": 1536})

# --- error paths -------------------------------------------------------------------------
check("parse errors: wrong device type raises",
      raises(lambda: parse_device_descriptor(bytes([18, 2]) + DEVICE[2:]), ValueError))
check("parse errors: truncated device descriptor raises",
      raises(lambda: parse_device_descriptor(DEVICE[:10]), ValueError))
check("parse errors: wTotalLength beyond supplied bytes raises",
      raises(lambda: parse_config_descriptor(CONFIG[:20]), ValueError))
check("parse errors: wrong config type raises",
      raises(lambda: parse_config_descriptor(bytes([9, 1]) + CONFIG[2:]), ValueError))
check("parse errors: endpoint bLength < 7 raises",
      raises(lambda: parse_config_descriptor(CONFIG[:27] + bytes([3, 5, 0x81]) ), ValueError))

# --- waveform --------------------------------------------------------------------------------
phases = waveform_phases([1, 0])
check("waveform: direction bits [1,0] round-trip, no zero phase",
      waveform_bits(phases) == [1, 0] and all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases))
check("phase_at(0) raises: zero does not exist", raises(lambda: phase_at(0), ValueError))

# --- catalogue: identity is the field address --------------------------------------------------
cat = FieldUSBCatalogue()
addr_a = cat.add_device(DEVICE, CONFIG, bus_number=1, usb_address=2)
addr_b = cat.add_device(DEVICE, CONFIG, bus_number=1, usb_address=3)
space = default_space()
check("catalogue holds 2 devices", len(cat) == 2)
check("identical descriptors land at distinct 256-bit field addresses",
      addr_a != addr_b and len(addr_a) == 64
      and all(c in "0123456789abcdef" for c in addr_a))
rec_a, rec_b = cat.get_device(addr_a), cat.get_device(addr_b)
check("enumeration numbers are payload data: labels 1.2 and 1.3, same vid_pid",
      rec_a["enumeration_label"] == "1.2" and rec_b["enumeration_label"] == "1.3"
      and rec_a["vid_pid"] == rec_b["vid_pid"] == "1234:5678")
check("VID:PID label does not identify: find_by_vid_pid returns both devices",
      len(cat.find_by_vid_pid("1234:5678")) == 2)
check("device record carries the full parsed config tree",
      rec_a["config_descriptor"]["wTotalLength"] == 36
      and len(all_endpoints(rec_a["config_descriptor"])) == 2)
check("direction waveform bits from the record == [1, 0] (IN, OUT)",
      cat.direction_bits(addr_a) == [1, 0])
check("reparse from landed raw bytes reproduces the parse",
      cat.reparse_from_raw(addr_a)["device_descriptor"] == dev
      and cat.reparse_from_raw(addr_a)["config_descriptor"]["parsed_length"] == 36)
check("live agreement: verify_address on device, raw and state payloads",
      space.verify_address(addr_a)
      and space.verify_address(rec_a["raw_descriptors_address"])
      and space.verify_address(cat.state_address()))
check("dispatch inside the 356", 0 <= space.dispatch_unit(addr_a)["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence threshold is 0.5618; intact device payload is coherent",
      COHERENCE_THRESHOLD == 0.5618 and space.coherence(addr_a) == 1.0
      and space.is_coherent(addr_a))

# --- cross-process persistence gate ---------------------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["LIBUSB_FIELD_PKG"])
from libusb_field import FieldUSBCatalogue
from libusb_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
cat = FieldUSBCatalogue.adopt(space, os.environ["LIBUSB_STATE"])
devs = cat.list_devices()
out = {
    "count": len(devs),
    "labels": sorted(d["enumeration_label"] for d in devs),
    "bits": cat.direction_bits(os.environ["LIBUSB_DEV"]),
    "verified": space.verify_address(os.environ["LIBUSB_STATE"]),
    "reparse_total": cat.reparse_from_raw(os.environ["LIBUSB_DEV"])["config_descriptor"]["wTotalLength"],
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["LIBUSB_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "libusb-field")
env["LIBUSB_STATE"] = cat.state_address()
env["LIBUSB_DEV"] = addr_a
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: catalogue adopted, both devices listed",
      got.get("count") == 2 and got.get("labels") == ["1.2", "1.3"], proc.stderr.strip()[:200])
check("cross-process: direction bits and reparse resolve in the child",
      got.get("bits") == [1, 0] and got.get("reparse_total") == 36)
check("cross-process: live agreement holds in the child", got.get("verified") is True)

total = 41
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
