"""Wave 7 runnable checks — piper-field.

Runs the FIELD package only (never imports the pristine clone).
Hand-computed expectations, worked here:

Config defaults (config.py from_dict): with no "inference" key,
noise_scale=0.667, length_scale=1.0, noise_w=0.8; phoneme_type
defaults to "espeak".

phonemes_to_ids (voice.py) on the small map
{"_":[0], "^":[1], "$":[2], "h":[20], "i":[21]}:
["h","i"] -> BOS 1, h 20, PAD 0, i 21, PAD 0, EOS 2 = [1,20,0,21,0,2].
A phoneme missing from the map is skipped: ["h","Z","i"] is the same.

Shipped test-voice map (etc/test_voice.onnx.json): 130 entries;
" "->[3], "æ"->[39], "ʒ"->[108]; its config: sample_rate 16000,
noise_scale 0.667, length_scale 1, noise_w 0.8, num_symbols 130,
num_speakers 1, espeak voice "en-us".

Duration arithmetic: silence int(0.25 * 16000) = 4000 samples,
x2 bytes (16-bit mono) = 8000. phoneme_samples: 10 frames x 1.0
x 256 hop = 2560; x length_scale 2.0 = 5120. Sentence [10, 20]
frames at length_scale 1.0: (10+20) x 256 = 7680 samples;
7680 / 16000 = 0.48 s.

Speaker rule (voice.py): num_speakers <= 1 -> no speaker carried;
num_speakers > 1 with none given -> speaker 0.
"""
import json, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="piper-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "piper-field"))
from piper_field import (
    TEST_VOICE_PHONEME_ID_MAP, TtsPipeline, VoiceConfig, phoneme_samples,
    phonemes_to_ids, samples_to_seconds, silence_samples, utterance_samples,
)
from piper_field.field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at, waveform_bits, waveform_phases
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

SMALL_MAP = {"_": [0], "^": [1], "$": [2], "h": [20], "i": [21]}
def small_cfg(**over):
    d = {"num_symbols": 22, "num_speakers": 1, "audio": {"sample_rate": 16000},
         "espeak": {"voice": "en-us"}, "phoneme_id_map": dict(SMALL_MAP)}
    d.update(over)
    return VoiceConfig.from_dict(d)

cfg = small_cfg()
check("config defaults from source", (cfg.noise_scale, cfg.length_scale, cfg.noise_w, cfg.phoneme_type) == (0.667, 1.0, 0.8, "espeak"))
check("config fields", (cfg.num_symbols, cfg.num_speakers, cfg.sample_rate, cfg.espeak_voice) == (22, 1, 16000, "en-us"))
check("phoneme_type text accepted", small_cfg(phoneme_type="text").phoneme_type == "text")
check("bad phoneme_type raises", raises(lambda: small_cfg(phoneme_type="bogus"), ValueError))
check("missing required key raises", raises(lambda: VoiceConfig.from_dict({"num_speakers": 1}), KeyError))
check("phonemes_to_ids hand-computed", phonemes_to_ids(cfg, ["h", "i"]) == [1, 20, 0, 21, 0, 2])
check("missing phoneme skipped", phonemes_to_ids(cfg, ["h", "Z", "i"]) == [1, 20, 0, 21, 0, 2])
m = TEST_VOICE_PHONEME_ID_MAP
check("shipped map ported as data: 130 entries", len(m) == 130 and m["_"] == [0] and m["^"] == [1] and m["$"] == [2])
check("shipped map spot values", m[" "] == [3] and m["æ"] == [39] and m["ʒ"] == [108] and m["ʔ"] == [109])
test_cfg = VoiceConfig.from_dict({"num_symbols": 130, "num_speakers": 1,
    "audio": {"sample_rate": 16000}, "espeak": {"voice": "en-us"},
    "inference": {"noise_scale": 0.667, "length_scale": 1, "noise_w": 0.8},
    "phoneme_id_map": m})
check("test-voice config values", (test_cfg.sample_rate, test_cfg.noise_scale, test_cfg.length_scale, test_cfg.noise_w) == (16000, 0.667, 1, 0.8))
check("silence samples hand-computed", silence_samples(0.25, 16000) == 4000)
check("phoneme samples hand-computed", phoneme_samples(10, 1.0) == 2560 and phoneme_samples(10, 2.0) == 5120)
check("utterance samples + seconds", utterance_samples([10, 20], 1.0) == 7680 and samples_to_seconds(7680, 16000) == 0.48)

sp = default_space()
p = TtsPipeline(space=sp)
ca = p.land_config({"num_symbols": 22, "num_speakers": 2, "audio": {"sample_rate": 16000},
                    "espeak": {"voice": "en-us"},
                    "inference": {"noise_scale": 0.5, "length_scale": 2.0, "noise_w": 0.25},
                    "phoneme_id_map": dict(SMALL_MAP)})
ta = p.land_text("hi")
pa = p.land_phonemes(ca, [["h", "i"]])
ua = p.land_utterance(ca, pa, sentence_silence=0.25, frame_durations=[[10, 20]])
check("four stages, four distinct addresses", len({ca, ta, pa, ua}) == 4 and p.history == [ca, ta, pa, ua])
check("text round-trips by address", p.text(ta) == "hi" and p.phonemes(pa) == [["h", "i"]])
u = p.utterance(ua)
s0 = u["sentences"][0]
check("utterance ids + scales order [noise, length, noise_w]", s0["phoneme_ids"] == [1, 20, 0, 21, 0, 2] and s0["scales"] == [0.5, 2.0, 0.25])
check("multi-speaker default speaker 0", s0["speaker_id"] == 0)
check("utterance silence arithmetic", s0["silence_samples_after"] == 4000 and s0["silence_bytes_after"] == 8000)
check("utterance estimated duration", s0["estimated_samples"] == 15360 and s0["estimated_seconds"] == 0.96, str(s0.get("estimated_samples")))
ua2 = p.land_utterance(ca, pa, speaker_id=1, length_scale=1.0)
check("explicit speaker + length override", p.utterance(ua2)["sentences"][0]["speaker_id"] == 1 and p.utterance(ua2)["sentences"][0]["scales"] == [0.5, 1.0, 0.25])
ca1 = p.land_config({"num_symbols": 22, "num_speakers": 1, "audio": {"sample_rate": 16000},
                     "espeak": {"voice": "en-us"}, "phoneme_id_map": dict(SMALL_MAP)})
ua1 = p.land_utterance(ca1, p.land_phonemes(ca1, [["h"]]), speaker_id=0)
check("single-speaker carries no speaker", p.utterance(ua1)["sentences"][0]["speaker_id"] is None)
check("wrong-kind address rejected", raises(lambda: p.config(ta), ValueError))

u_addr = sp.dispatch_unit(ua)
check("dispatch within 356", u_addr["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= u_addr["unit"] < 356)
check("dynamic addressing: verify_address recomputes", all(sp.verify_address(a) for a in p.history))
check("coherence intact = 1.0 and >= 0.5618", all(sp.coherence(a) == 1.0 and sp.is_coherent(a) for a in p.history) and COHERENCE_THRESHOLD == 0.5618)
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
bits = [1, 1, 0, 1, 0]
wa = sp.land_waveform("piper:flags", bits)
check("waveform round-trip via landed payload", waveform_bits(json.loads(sp.resolve(wa).decode())) == bits and all(x > 0 for x in waveform_phases(bits)))

child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..','..','..','piper-field')!r})
from piper_field import TtsPipeline
p = TtsPipeline()
print(p.config({ca!r}).sample_rate)
print(p.utterance({ua!r})["sentences"][0]["phoneme_ids"])
print(p.utterance({ua!r})["sentences"][0]["estimated_seconds"])
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: child resolves config + utterance unchanged",
      lines == ["16000", "[1, 20, 0, 21, 0, 2]", "0.96"], child.stdout.strip() or child.stderr.strip())
print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
