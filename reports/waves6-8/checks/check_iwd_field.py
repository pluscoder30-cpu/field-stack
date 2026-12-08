"""Wave 6 runnable checks — iwd-field.

Runs the FIELD package only (iwd_field only; never imports or executes
the pristine iwd clone). Expected values are hand-computed (see the
comments at each section). Corrections record: none — 33/33 PASS on
the first run, no field code changed and no expectation touched.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="iwd-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "iwd-field"))
import iwd_field as iwd
from iwd_field.field_layer import default_space, COHERENCE_THRESHOLD

failures = []
_total = [0]


def check(name, ok, detail=""):
    _total[0] += 1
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


space = default_space()

# 1. known networks. Hand-computed: sha256("correct horse") is whatever
# hashlib.sha256(b"correct horse").hexdigest() is — the check computes
# it independently of the package and compares against the landed record.
addr_home = iwd.add_known_network("HomeNet", "psk", passphrase="correct horse")
check("known network lands at a 256-bit hex address",
      len(addr_home) == 64 and all(c in "0123456789abcdef" for c in addr_home))
rec = iwd.get_known_network(addr_home)
check("known network record fields",
      rec["ssid"] == "HomeNet" and rec["security"] == "psk"
      and rec["hidden"] is False and rec["auto_connect"] is True
      and rec["forgotten"] is False, str(rec))
check("passphrase stored only as its sha256 digest",
      rec["passphrase_sha256"] == hashlib.sha256(b"correct horse").hexdigest()
      and "correct horse" not in str(rec))
check("check_passphrase accepts/rejects by digest",
      iwd.check_passphrase("HomeNet", "psk", "correct horse") is True
      and iwd.check_passphrase("HomeNet", "psk", "wrong") is False)
iwd.add_known_network("Cafe", "none")
check("list_known_networks returns both, insertion order by landing",
      [n["ssid"] for n in iwd.list_known_networks()] == ["HomeNet", "Cafe"],
      str([n["ssid"] for n in iwd.list_known_networks()]))
check("find_known_network by ssid",
      iwd.find_known_network("Cafe")["security"] == "none"
      and iwd.find_known_network("Nope") is None)
check("unknown security type raises",
      raises(lambda: iwd.add_known_network("X", "wpa3"), ValueError))

# update is a new landing; the old landing still resolves unchanged
addr_v2 = iwd.set_known_network_auto_connect("HomeNet", "psk", False)
check("auto_connect update is a new landing, latest wins",
      addr_v2 != addr_home
      and iwd.find_known_network("HomeNet")["auto_connect"] is False
      and iwd.get_known_network(addr_home)["auto_connect"] is True)

# forget is a new landing too; listing excludes it, history resolves
iwd.forget_known_network("Cafe", "none")
check("forgotten network leaves the listing",
      [n["ssid"] for n in iwd.list_known_networks()] == ["HomeNet"])

# 2. station lifecycle. Hand-computed state sequence:
# create -> disconnected; connect -> connecting; complete -> connected;
# disconnect -> disconnected. History states must be exactly that list.
iwd.create_station("wlan0")
check("station starts disconnected",
      iwd.get_station("wlan0")["state"] == "disconnected"
      and iwd.get_station("wlan0")["connected_network"] == "none")
check("duplicate station raises",
      raises(lambda: iwd.create_station("wlan0"), ValueError))
check("connect to unknown network raises",
      raises(lambda: iwd.connect("wlan0", "Nope"), KeyError))
check("complete_connection before connecting raises",
      raises(lambda: iwd.complete_connection("wlan0"), ValueError))
iwd.connect("wlan0", "HomeNet")
check("connect intent moves station to connecting",
      iwd.get_station("wlan0")["state"] == "connecting"
      and iwd.get_station("wlan0")["connected_network"] == "HomeNet")
iwd.complete_connection("wlan0")
check("complete_connection lands connected",
      iwd.get_station("wlan0")["state"] == "connected")
check("connect while connected raises",
      raises(lambda: iwd.connect("wlan0", "HomeNet"), ValueError))
iwd.disconnect("wlan0")
check("disconnect lands disconnected, network cleared",
      iwd.get_station("wlan0")["state"] == "disconnected"
      and iwd.get_station("wlan0")["connected_network"] == "none")
check("station history is the exact landed state sequence",
      [s["state"] for s in iwd.station_history("wlan0")]
      == ["disconnected", "connecting", "connected", "disconnected"],
      str([s["state"] for s in iwd.station_history("wlan0")]))
check("intents recorded in order",
      [(i["action"], i["ssid"]) for i in iwd.list_intents("wlan0")]
      == [("connect", "HomeNet"), ("disconnect", "HomeNet")],
      str(iwd.list_intents("wlan0")))
check("invalid station state raises",
      raises(lambda: iwd.set_station_state("wlan0", "flying"), ValueError))
check("all stock station states are accepted names",
      iwd.STATION_STATES == ("disconnected", "autoconnect_quick",
                             "autoconnect_full", "connecting",
                             "connecting_auto", "connected", "disconnecting",
                             "roaming", "ft_roaming", "fw_roaming",
                             "netconfig"))

# 3. scan records round-trip exactly as given
scan_in = [{"ssid": "HomeNet", "security": "psk", "signal_strength": -42},
           {"ssid": "Cafe", "security": "none", "signal_strength": -70}]
iwd.record_scan("wlan0", scan_in)
check("scan results round-trip exactly", iwd.get_scan_results("wlan0") == scan_in,
      str(iwd.get_scan_results("wlan0")))
check("scan with bad security raises",
      raises(lambda: iwd.record_scan(
          "wlan0", [{"ssid": "X", "security": "wpa9", "signal_strength": -1}]),
          ValueError))

# 4. dynamic addressing (layer v2): same name + payload at a later epoch
# lands at a DIFFERENT address; both resolve; live agreement verifies.
a1 = space.land("probe", b"same payload")
a2 = space.land("probe", b"same payload")
check("dynamic addressing: same payload, new address", a1 != a2)
check("dynamic addressing: both resolve",
      space.resolve(a1) == b"same payload" == space.resolve(a2))
check("verify_address live agreement", space.verify_address(a1)
      and space.verify_address(a2))

# 5. waveform round-trip: station flags on the dynamic binary waveform.
# wlan0 is disconnected, not scanning, current network "none" ->
# hand-computed bits [0, 0, 0]. After reconnecting: [1, 0, 1].
w1 = iwd.land_station_flags_waveform("wlan0")
check("waveform round-trip (disconnected station)",
      iwd.read_station_flags_waveform(w1) == [0, 0, 0],
      str(iwd.read_station_flags_waveform(w1)))
iwd.connect("wlan0", "HomeNet")
iwd.complete_connection("wlan0")
w2 = iwd.land_station_flags_waveform("wlan0")
check("waveform round-trip (connected station)",
      iwd.read_station_flags_waveform(w2) == [1, 0, 1],
      str(iwd.read_station_flags_waveform(w2)))

# 6. coherence: intact payloads measure 1.0 and pass his 0.5618 threshold
check("coherence threshold is his number", COHERENCE_THRESHOLD == 0.5618)
check("coherence intact == 1.0", space.coherence(addr_home) == 1.0)
check("is_coherent intact", space.is_coherent(addr_home))
check("dispatch lands inside the 356-unit constitution",
      space.dispatch_unit(addr_home)["of_total"] == 356
      and 0 <= space.dispatch_unit(addr_home)["unit"] < 356)

# 7. cross-process persistence gate: a fresh process reads the known
# network and the connected station back unchanged.
child_code = """
import sys
sys.path.insert(0, %r)
import iwd_field as iwd
print([n["ssid"] for n in iwd.list_known_networks()])
print(iwd.get_station("wlan0")["state"])
print(iwd.get_station("wlan0")["connected_network"])
print(iwd.get_scan_results("wlan0")[0]["signal_strength"])
""" % os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "..", "..", "iwd-field")
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process reads records unchanged",
      lines == ["['HomeNet']", "connected", "HomeNet", "-42"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
print(f"CHECKS: {_total[0] - len(failures)}/{_total[0]} passed")
sys.exit(1 if failures else 0)
