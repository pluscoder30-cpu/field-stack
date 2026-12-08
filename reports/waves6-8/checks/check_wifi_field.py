"""Wave-6 runnable checks — wifi-field (Linux mac80211 + cfg80211).

Runs the FIELD package only (never imports the pristine clone).
Every expected value below is hand-computed from the 802.11 /
cfg80211 model as documented by the headers in scope:

* 2.4 GHz channels 1/6/11 centre at 2412/2437/2462 MHz; 5 GHz
  channels 36/149 at 5180/5745 MHz. Sorted union by hand:
  [2412, 2437, 2462, 5180, 5745].
* AID range 1..2007 (802.11 association ID; 0 is not an AID).
* Frame queues are FIFO: frames land and drain head-first in
  enqueue order.
* The dynamic binary waveform: phases live in (0, 2*pi], identical
  consecutive bits still advance by the golden angle, and
  waveform_bits(waveform_phases(bits)) == bits by construction of
  the layer (its own self-check, re-verified here at package level).

Corrections record: none — 41/41 PASS on the first run, no expected
value and no field code changed.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="wifi-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "wifi-field"))

from wifi_field import WifiField
from wifi_field.field_layer import (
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


wf = WifiField()
space = default_space()

BANDS = [
    {"band": "2.4ghz",
     "channels": [{"freq_mhz": 2412, "max_power_dbm": 20},
                  {"freq_mhz": 2437, "max_power_dbm": 20},
                  {"freq_mhz": 2462, "max_power_dbm": 20}],
     "iftypes": ["station", "ap", "monitor"]},
    {"band": "5ghz",
     "channels": [{"freq_mhz": 5180, "max_power_dbm": 23},
                  {"freq_mhz": 5745, "max_power_dbm": 23}],
     "iftypes": ["station", "ap"]},
]

# --- 1. wiphy registration -------------------------------------------------------
wiphy_addr = wf.register_wiphy("fieldradio0", BANDS)
check("wiphy address is 256-bit hex",
      len(wiphy_addr) == 64 and all(c in "0123456789abcdef" for c in wiphy_addr),
      wiphy_addr[:16] + "…")
check("wiphy record resolves with its name and 2 bands",
      wf.wiphy(wiphy_addr)["name"] == "fieldradio0"
      and len(wf.wiphy(wiphy_addr)["bands"]) == 2)
check("channel freqs = hand-sorted union of both bands",
      wf.channel_freqs(wiphy_addr) == [2412, 2437, 2462, 5180, 5745],
      str(wf.channel_freqs(wiphy_addr)))

# --- 2. dynamic addressing ---------------------------------------------------------
wiphy_addr2 = wf.register_wiphy("fieldradio0", BANDS)
check("dynamic addressing: identical record lands a different address",
      wiphy_addr2 != wiphy_addr)
check("verify_address: live agreement re-derives both addresses",
      space.verify_address(wiphy_addr) and space.verify_address(wiphy_addr2))
check("dispatch resolves within the 356 units",
      wf.dispatch_unit(wiphy_addr)["of_total"] == FIELD_UNITS_TOTAL == 356
      and 0 <= wf.dispatch_unit(wiphy_addr)["unit"] < 356)

# --- 3. virtual interfaces ------------------------------------------------------------
iface = wf.add_interface(wiphy_addr, "station", "wlan0", "02:AA:BB:CC:DD:EE")
rec = wf.interface(iface)
check("interface record references wiphy by address, keeps iftype/mac",
      rec["wiphy"] == wiphy_addr and rec["iftype"] == "station"
      and rec["mac"] == "02:aa:bb:cc:dd:ee")
check("interface lands down (stock behaviour), flag decodes False",
      wf.interface_is_up(iface) is False)
check("up/down state is a waveform phase track, not a static 0/1",
      isinstance(rec["up_phases"], list) and len(rec["up_phases"]) == 1
      and isinstance(rec["up_phases"][0], float)
      and 0.0 < rec["up_phases"][0] <= 2.0 * 3.141592653589793
      and rec["up_phases"][0] not in (0.0, 1.0), str(rec["up_phases"]))
iface_up = wf.set_interface_up(iface, True)
check("set_interface_up lands a new address; flag now decodes True",
      iface_up != iface and wf.interface_is_up(iface_up) is True)
check("bad iftype refused", raises(lambda: wf.add_interface(wiphy_addr, "bogus", "x", "02:00:00:00:00:01"), ValueError))
check("iftype the wiphy does not offer refused (mesh_point)",
      raises(lambda: wf.add_interface(wiphy_addr, "mesh_point", "x", "02:00:00:00:00:01"), ValueError))
check("bad MAC refused", raises(lambda: wf.add_interface(wiphy_addr, "station", "x", "02:AA:BB"), ValueError))

# --- 4. channel / tx-power configuration ------------------------------------------------
check("tx power before a channel is refused",
      raises(lambda: wf.set_tx_power(iface_up, 10), ValueError))
check("off-band channel 3000 MHz refused",
      raises(lambda: wf.set_channel(iface_up, 3000), ValueError))
iface_ch = wf.set_channel(iface_up, 2437)
check("channel set lands new record at 2437 MHz",
      wf.interface(iface_ch)["channel_freq_mhz"] == 2437)
check("tx power above the 2.4 GHz band limit (20 dBm) refused",
      raises(lambda: wf.set_tx_power(iface_ch, 30), ValueError))
iface_tx = wf.set_tx_power(iface_ch, 17)
check("tx power 17 dBm recorded",
      wf.interface(iface_tx)["tx_power_dbm"] == 17)

# --- 5. stations ----------------------------------------------------------------------------
sta, iface_s1 = wf.add_station(iface_tx, "02:11:22:33:44:55", 7, 10, [10, 20, 55, 110])
srec = wf.station(sta)
check("station record: mac/aid/listen/rates as handed in",
      srec["mac"] == "02:11:22:33:44:55" and srec["aid"] == 7
      and srec["listen_interval"] == 10
      and srec["supported_rates_mbps_x10"] == [10, 20, 55, 110])
check("station lands unauthorized; flag rides the waveform",
      wf.station_is_authorized(sta) is False
      and isinstance(srec["authorized_phases"][0], float))
sta_auth = wf.set_station_authorized(sta, True)
check("authorization flips by waveform decode at the new address",
      sta_auth != sta and wf.station_is_authorized(sta_auth) is True)
check("AID 0 refused (zero does not exist as an AID)",
      raises(lambda: wf.add_station(iface_s1, "02:00:00:00:00:09", 0, 10, [10]), ValueError))
sta2, iface_s2 = wf.add_station(iface_s1, "02:66:77:88:99:AA", 8, 5, [10, 60])
check("dump_stations returns both stations in add order",
      [s["aid"] for s in wf.dump_stations(iface_s2)] == [7, 8],
      str([s["aid"] for s in wf.dump_stations(iface_s2)]))
iface_s3 = wf.del_station(iface_s2, sta2)
check("del_station: dump now holds only AID 7; station payload still resolves",
      [s["aid"] for s in wf.dump_stations(iface_s3)] == [7]
      and wf.station(sta2)["aid"] == 8)

# --- 6. keys -----------------------------------------------------------------------------------
key_addr, iface_k1 = wf.add_key(iface_s3, 0, "ccmp", bytes(range(16)))
check("key record: index/cipher/key bytes as handed in",
      wf.key(key_addr)["key_index"] == 0 and wf.key(key_addr)["cipher"] == "ccmp"
      and wf.key(key_addr)["key_hex"] == "000102030405060708090a0b0c0d0e0f")
check("interface references the key by address",
      wf.interface(iface_k1)["keys"] == [key_addr])
check("unknown cipher refused",
      raises(lambda: wf.add_key(iface_k1, 1, "bogus", b"1234"), ValueError))
iface_k2 = wf.del_key(iface_k1, 0)
check("del_key: interface key list empty; key payload still resolves",
      wf.interface(iface_k2)["keys"] == [] and wf.key(key_addr)["cipher"] == "ccmp")

# --- 7. frame queues (FIFO, hand-tracked) ---------------------------------------------------------
q_addr, iface_q = wf.create_queue(iface_k2, "be")
q1, f1 = wf.enqueue(q_addr, b"frame-one")
q2, f2 = wf.enqueue(q1, b"frame-two")
q3, f3 = wf.enqueue(q2, b"frame-three")
check("queue holds 3 frames after 3 enqueues", wf.queue_len(q3) == 3)
check("each frame landed its own address", len({f1, f2, f3}) == 3)
q4, out1 = wf.dequeue(q3)
q5, out2 = wf.dequeue(q4)
q6, out3 = wf.dequeue(q5)
check("FIFO drain returns the exact frames in enqueue order",
      (out1, out2, out3) == (b"frame-one", b"frame-two", b"frame-three"))
check("queue empty after drain; further dequeue refused",
      wf.queue_len(q6) == 0 and raises(lambda: wf.dequeue(q6), ValueError))
check("unknown access category refused",
      raises(lambda: wf.create_queue(iface_q, "xx"), ValueError))

# --- 8. the waveform itself --------------------------------------------------------------------------
bits = [1, 0, 1, 1, 0, 0, 1]
phases = waveform_phases(bits)
check("waveform round-trip: bits -> phases -> bits is the identity",
      waveform_bits(phases) == bits)
check("no zero phase and no resting phase: all in (0, 2*pi], all distinct steps",
      all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases)
      and phases[2] != phases[3],  # identical consecutive bits (1,1) still advance
      str([round(p, 4) for p in phases]))
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))
w_addr = space.land_waveform("wifi:check:waveform", bits)
check("landed waveform payload decodes back to the same bits",
      waveform_bits(__import__("json").loads(space.resolve(w_addr).decode())) == bits)

# --- 9. coherence ---------------------------------------------------------------------------------------
check("coherence threshold is his 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact station payload measures coherence 1.0 and is coherent",
      wf.coherence(sta) == 1.0 and wf.is_coherent(sta) is True)
check("carrier shape recorded at landing is non-empty",
      len(space.carrier_shape(sta)) >= 1)

# --- 10. persistence gate: fresh process resolves landed payloads unchanged ------------------------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'wifi-field')!r})
from wifi_field import WifiField
wf = WifiField()
s = wf.station({sta!r})
print(s['mac'], s['aid'], s['listen_interval'], s['supported_rates_mbps_x10'])
print(wf.interface_is_up({iface_up!r}))
print(wf.channel_freqs({wiphy_addr!r}))
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves station/interface/wiphy unchanged",
      lines == ["02:11:22:33:44:55 7 10 [10, 20, 55, 110]",
                "True",
                "[2412, 2437, 2462, 5180, 5745]"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
