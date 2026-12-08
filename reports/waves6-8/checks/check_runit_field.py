"""Wave 6 runnable checks — runit-field.

Runs the FIELD package only (never imports the pristine clone).
Hand-computed expectations: a service with a finish script goes
run -> finish -> run with restarts=1 after one exit cycle; a
once-service (want down) goes run -> down with restarts=0.
Corrections record: none needed — first run passed 23/23.
"""
import hashlib, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="runit-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "runit-field"))
from runit_field import Supervisor
from runit_field.field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at, waveform_bits, waveform_phases
failures=[]
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

sp = default_space()
sv = Supervisor(space=sp)
s = sv.define("web", has_finish=True)
check("autostart service runs", s["state"]=="run" and s["want"]=="up")
check("history starts down->run", [h["state"] for h in sv.history("web")]==["down","run"])
s = sv.child_exited("web")
check("exit with finish script -> finish", s["state"]=="finish" and s["restarts"]==0)
s = sv.finish_done("web")
check("finish done + want up -> restart counted", s["state"]=="run" and s["restarts"]==1)
s = sv.command("web","d")
check("command d -> finish (has finish)", s["state"]=="finish" and s["want"]=="down")
s = sv.finish_done("web")
check("finish done + want down -> down, no restart", s["state"]=="down" and s["restarts"]==1)
s = sv.command("web","u")
check("command u from down -> run", s["state"]=="run" and s["want"]=="up")
s = sv.command("web","x")
check("command x -> finish, want exit", s["state"]=="finish" and s["want"]=="exit" and not sv.is_exited("web"))
s = sv.finish_done("web")
check("after exit finish -> down+exit = exited", s["state"]=="down" and sv.is_exited("web"))

sv.define("once-svc", has_finish=False, autostart=False)
check("no-autostart stays down/want down", sv.status("once-svc")["state"]=="down" and sv.status("once-svc")["want"]=="down")
s = sv.command("once-svc","o")
check("once: run with want down", s["state"]=="run" and s["want"]=="down")
s = sv.child_exited("once-svc")
check("once exit -> down, restarts stay 0", s["state"]=="down" and s["restarts"]==0)
check("child_exited from down raises", raises(lambda: sv.child_exited("once-svc"), ValueError))
check("duplicate define raises", raises(lambda: sv.define("web"), ValueError))
check("unknown command raises", raises(lambda: sv.command("web","z"), ValueError))
check("names sorted", sv.names()==["once-svc","web"])
addrs = sv.history_addresses("web")
check("every transition its own 256-bit address", len(set(addrs))==len(addrs) and all(len(a)==64 for a in addrs))
u = sp.dispatch_unit(addrs[0])
check("dispatch within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356)
check("dynamic addressing: verify_address recomputes", all(sp.verify_address(a) for a in addrs))
check("coherence intact = 1.0 and >= 0.5618", all(sp.coherence(a)==1.0 and sp.is_coherent(a) for a in addrs) and COHERENCE_THRESHOLD==0.5618)
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
bits=[0,1,0,0,1]
check("waveform round-trip", waveform_bits(waveform_phases(bits))==bits and all(p>0 for p in waveform_phases(bits)))
wa = sp.land_waveform("runit:flags", bits)
check("waveform landed + decoded", waveform_bits(__import__("json").loads(sp.resolve(wa).decode()))==bits)

idx = sv.index_address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..','..','..','runit-field')!r})
from runit_field import Supervisor
from runit_field.field_layer import default_space
sv = Supervisor.from_index_address({idx!r}, space=default_space())
print(sv.status('web')['state'], sv.status('web')['want'], sv.status('web')['restarts'])
print([h['state'] for h in sv.history('web')])
print(sv.status('once-svc')['restarts'])
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: child reads supervisor unchanged",
      lines==["down exit 1","['down', 'run', 'finish', 'run', 'finish', 'down', 'run', 'finish', 'down']","0"],
      child.stdout.strip() or child.stderr.strip())
print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
