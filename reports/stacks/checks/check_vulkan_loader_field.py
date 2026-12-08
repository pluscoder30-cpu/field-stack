"""Wave 1 runnable checks — vulkan-loader-field.

Runs the FIELD package only (imports vulkan_loader_field only, plus
stdlib; never imports, executes, or loads the pristine Vulkan-Loader
clone, any ICD, or any Vulkan binary). Expected values are
hand-computed / declared: the constitution is 356 = 4 + 96 + 256.

Corrections record: the first run failed 1 of 31 checks — the
persistence-gate expectation in THIS script hand-counted the payload
b"vulkan-loader field buffer payload" as 38 bytes; it is 34. The
library was right (the child process printed size 34 and resolved the
payload unchanged); the expected line was corrected to 34 and re-run.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="vulkan-loader-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "vulkan-loader-field"))

from vulkan_loader_field import (
    DISPATCH_TABLE,
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    FieldBuffer,
    vkCreateBuffer,
    vkCreateDevice,
    vkCreateInstance,
    vkEnumeratePhysicalDevices,
    vkGetBufferDeviceAddress,
    vkGetDeviceProcAddr,
    vkGetDeviceQueue,
    vkGetInstanceProcAddr,
    vkGetPhysicalDeviceProperties,
    vkQueueSubmit,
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


# --- 1. constitution numbers, declared ---------------------------------------
check("constitution total", FIELD_UNITS_TOTAL == 356, str(FIELD_UNITS_TOTAL))
check("constitution split", (FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS) == (4, 96, 256))

# --- 2. instance creation ------------------------------------------------------
inst = vkCreateInstance("check-app")
check("instance creation", inst is not None and inst.application_name == "check-app")
check("instance binds one space", inst.space is not None)

# --- 3. physical-device enumeration = the declared 356, in split order ---------
devs = vkEnumeratePhysicalDevices(inst)
check("enumeration count is 356", len(devs) == 356, str(len(devs)))
kinds = [d.kind for d in devs]
check("enumeration split 4/96/256",
      kinds[:4] == ["field_gpu"] * 4
      and kinds[4:100] == ["field_core"] * 96
      and kinds[100:] == ["field_aux"] * 256,
      f"gpu={kinds.count('field_gpu')} core={kinds.count('field_core')} aux={kinds.count('field_aux')}")
check("enumeration indices 0..355", [d.index for d in devs] == list(range(356)))
props = vkGetPhysicalDeviceProperties(inst, devs[0])
check("properties of unit 0",
      props["device_name"] == "field-unit-0" and props["device_type"] == "field_gpu"
      and props["of_total"] == 356, str(props))
props355 = vkGetPhysicalDeviceProperties(inst, devs[355])
check("properties of unit 355",
      props355["device_name"] == "field-unit-355" and props355["device_type"] == "field_aux")

# --- 4. device / queue creation --------------------------------------------------
device = vkCreateDevice(inst, devs[2])
check("device creation binds physical unit", device.physical_device.index == 2)
queue = vkGetDeviceQueue(device)
check("queue family is the one field family", queue.family == "field")
check("hardware-engine queue family raises",
      raises(lambda: device.get_queue("graphics"), ValueError))

# --- 5. buffer land / resolve round-trip through the surface ---------------------
payload = b"vulkan-loader field buffer payload"
buf = vkCreateBuffer(device, "check-buffer", payload)
check("buffer size", buf.size == len(payload), str(buf.size))
addr = vkGetBufferDeviceAddress(buf)
check("device address IS the field address",
      addr == buf.address and len(addr) == 64
      and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
check("buffer resolve round-trip", buf.read() == payload)
check("device resolve by address", device.resolve_buffer(addr) == payload)
empty = vkCreateBuffer(device, "sized-buffer", size=16)
check("size-only buffer lands zeroed", empty.read() == bytes(16) and empty.size == 16)
check("size/payload mismatch raises",
      raises(lambda: vkCreateBuffer(device, "bad", b"abc", size=4), ValueError))
check("each buffer lands its own address", buf.address != empty.address)

# --- 6. dispatch table: name -> field operation ----------------------------------
expected_names = {
    "vkCreateInstance", "vkEnumeratePhysicalDevices", "vkGetPhysicalDeviceProperties",
    "vkCreateDevice", "vkGetDeviceQueue", "vkCreateBuffer", "vkGetBufferDeviceAddress",
    "vkQueueSubmit", "vkDestroyBuffer", "vkDestroyDevice", "vkDestroyInstance",
    "vkGetInstanceProcAddr", "vkGetDeviceProcAddr",
}
check("dispatch table has exactly the ported entry points",
      set(DISPATCH_TABLE) == expected_names, str(sorted(DISPATCH_TABLE)))
check("vkGetInstanceProcAddr resolves ported name",
      vkGetInstanceProcAddr(inst, "vkCreateBuffer") is vkCreateBuffer)
check("vkGetDeviceProcAddr resolves ported name",
      vkGetDeviceProcAddr(device, "vkQueueSubmit") is vkQueueSubmit)
check("unported name resolves to None (not forwarded to any driver)",
      vkGetInstanceProcAddr(inst, "vkCreateSwapchainKHR") is None
      and vkGetInstanceProcAddr(inst, "vkEnumerateInstanceExtensionProperties") is None)
via_table = DISPATCH_TABLE["vkCreateBuffer"](device, "via-table", b"routed-by-name")
check("call through the dispatch table works", via_table.read() == b"routed-by-name")

# --- 7. dispatch sanity -------------------------------------------------------------
disp = buf.dispatch_unit()
check("buffer dispatch within the 356",
      disp["of_total"] == 356 and 0 <= disp["unit"] < 356
      and disp["kind"] in ("field_gpu", "field_core", "field_aux"), str(disp))
sub = vkQueueSubmit(queue, b"submission-payload", name="check-submission")
check("queue submit lands + dispatches",
      len(sub["address"]) == 64 and sub["dispatch"]["of_total"] == 356
      and device.resolve_buffer(sub["address"]) == b"submission-payload", str(sub["dispatch"]))

# --- 8. layers as named registry hooks ------------------------------------------------
events = []
inst.register_layer_hook("check-layer", lambda ev, nm, ad: events.append((ev, nm, ad)))
check("enabling unregistered layer raises",
      raises(lambda: inst.enable_layer("nope"), KeyError))
inst.enable_layer("check-layer")
check("enabled layers list", inst.enabled_layers == ["check-layer"])
hooked = vkCreateBuffer(device, "hooked-buffer", b"hook-me")
check("hook fired on buffer landing",
      events == [("buffer_land", "hooked-buffer", hooked.address)], str(events))

# --- 9. destroy semantics --------------------------------------------------------------
from vulkan_loader_field import vkDestroyBuffer
vkDestroyBuffer(hooked)
check("destroyed buffer read raises", raises(hooked.read, ValueError))

# --- 10. persistence gate: buffer landed here, resolved in a fresh process -------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'vulkan-loader-field')!r})
from vulkan_loader_field import vkCreateInstance, vkEnumeratePhysicalDevices, vkCreateDevice, FieldBuffer
inst = vkCreateInstance('child')
dev = vkCreateDevice(inst, vkEnumeratePhysicalDevices(inst)[0])
buf = FieldBuffer.from_address(dev, {addr!r})
print(buf.read())
print(buf.name, buf.size, buf.device_address == {addr!r})
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["b'vulkan-loader field buffer payload'", "check-buffer 34 True"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
