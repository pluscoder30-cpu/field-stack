"""Wave 6 runnable checks — st-field.

Runs the FIELD package only (never imports the pristine clone).
Hand-computed expectations on a 5x3 grid: 'hello' fills row 0 and
wraps; five lines fed to a 3-row terminal leave the first two in
scrollback. Corrections record: first run 17/20 — three of my
hand-computed expectations were wrong, the field code was right:
(1) CSI 2J does not home the cursor in st, so after the H+write
step the cursor sat at (1,0) and 'ab' landed at cols 1-2, not 0-1;
(2) the SGR-bold cells therefore start at col 3, not col 2;
(3) CSI K erases from the cursor, so the EL test must home first;
(4) the corrected row is ' aZ' with its leading blank, since text()
strips only trailing blanks. Expectations corrected below; no
field code was changed.
"""
import hashlib, json, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="st-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "st-field"))
from st_field import Terminal
from st_field.field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at, waveform_bits, waveform_phases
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
t = Terminal(cols=5, rows=3, space=sp)
a0 = t.screen_address
check("initial screen blank, cursor home", t.text()==["","",""] and t.cursor()==(0,0))
t.feed("hi")
check("printable text lands", t.text()[0]=="hi" and t.cursor()==(2,0))
check("state change lands a new address", t.screen_address != a0 and len(t.history)==2)
t.feed("\r\nbye")
check("CR/LF + text on row 1", t.text()[1]=="bye" and t.cursor()==(3,1))
t2 = Terminal(cols=5, rows=3, space=sp); t2.feed("helloX")
check("wrap at right edge", t2.text()[0]=="hello" and t2.text()[1]=="X" and t2.cursor()==(1,1))
t2.feed("\x1b[1;1H*")
check("CSI H positions then writes", t2.text()[0]=="*ello" and t2.cursor()==(1,0))
t2.feed("\x1b[2J")
check("CSI 2J clears grid", t2.text()==["","",""])
t2.feed("ab\x1b[DZ")
# cursor was (1,0) after 2J (ED does not home): 'a'->col1, 'b'->col2,
# CSI D back to col2, 'Z' overwrites 'b': row is ' aZ', cursor (3,0)
check("CSI D moves left, overwrite", t2.text()[0]==" aZ" and t2.cursor()==(3,0))
t2.feed("\x1b[1mbold")
# SGR does not move the cursor: 'bold' writes at cols 3,4 then wraps
check("SGR bold carried on cells", t2.cell(3,0)["a"]==["bold"] and t2.cell(3,0)["c"]=="b")
check("unsupported SGR raises", raises(lambda: t2.feed("\x1b[31mx"), ValueError))
check("unsupported CSI raises", raises(lambda: t2.feed("\x1b[2r"), ValueError))
t3 = Terminal(cols=8, rows=3, space=sp)
t3.feed("one\r\ntwo\r\nthree\r\nfour\r\nfive")
check("scrollback holds scrolled lines", t3.scrollback()==["one","two"], str(t3.scrollback()))
check("final rows after scroll", t3.text()==["three","four","five"])
check("erase in line K", (lambda tt: (tt.feed("abcd"), tt.feed("\x1b[1;1H\x1b[K"), tt.text()[0])[2])(Terminal(cols=6, rows=2, space=sp))=="")
u = sp.dispatch_unit(a0)
check("dispatch within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356)
check("dynamic addressing: verify_address recomputes", all(sp.verify_address(a) for a in t3.history))
check("coherence intact = 1.0 and >= 0.5618", all(sp.coherence(a)==1.0 and sp.is_coherent(a) for a in t3.history) and COHERENCE_THRESHOLD==0.5618)
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
bits=[1,1,0,1,0]
wa = sp.land_waveform("st:flags", bits)
check("waveform round-trip via landed payload", waveform_bits(json.loads(sp.resolve(wa).decode()))==bits and all(p>0 for p in waveform_phases(bits)))

addr = t3.screen_address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..','..','..','st-field')!r})
from st_field import Terminal
from st_field.field_layer import default_space
t = Terminal.from_screen_address({addr!r}, space=default_space())
print(t.text())
print(t.scrollback())
print(t.cursor())
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: child resolves screen unchanged",
      lines==["['three', 'four', 'five']","['one', 'two']","(4, 2)"], child.stdout.strip() or child.stderr.strip())
print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
