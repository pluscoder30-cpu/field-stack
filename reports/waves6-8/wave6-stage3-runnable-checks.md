# Wave 6 — Stage 3 — Runnable checks (coordinator's own re-run)

Every check script imports only its field package, uses
hand-computed expected values, includes the cross-process
persistence gate, and was re-run by the coordinator at rollup
(`PYTHONDONTWRITEBYTECODE=1`, so the re-run left no artifacts in
the measured trees). Result: **all sixteen suites exit 0, zero
[FAIL] lines — 541/541 on the children's own counts.**

| Item | Checks (child count) | Coordinator re-run |
|---|---:|---|
| wifi | 41/41 | exit 0, 41 PASS, 0 FAIL |
| iwd | 33/33 | exit 0, 33 PASS, 0 FAIL |
| ethernet | 19/19 | exit 0, 19 PASS, 0 FAIL |
| wireguard | 53/53 | exit 0, 53 PASS, 0 FAIL |
| lwip | 34/34 | exit 0, 34 PASS, 0 FAIL |
| dnsmasq | 21/21 | exit 0, 21 PASS, 0 FAIL |
| runit | 23/23 | exit 0, 24 PASS lines (incl. result line), 0 FAIL |
| st | 20/20 | exit 0, 20 PASS, 0 FAIL |
| dropbear | 41/41 | exit 0, 41 PASS, 0 FAIL |
| nnn | 33/33 | exit 0, 33 PASS, 0 FAIL |
| limine | 27/27 | exit 0, 27 PASS, 0 FAIL |
| booster | 26/26 | exit 0, 26 PASS, 0 FAIL |
| toybox | 40/40 | exit 0, 40 PASS, 0 FAIL |
| musl | 53/53 | exit 0, 53 PASS, 0 FAIL |
| squashfs-overlayfs | 38/38 | exit 0, 38 PASS, 0 FAIL |
| cage-wlroots | 39/39 | exit 0, 39 PASS, 0 FAIL |
| **Total** | **541/541** | **16/16 suites green** |

Corrections on the record this wave (all documented in the check
docstrings and summaries; in every case the expectations or the
field code were fixed openly, never an expectation weakened to
pass):
- musl: one real field-code bug — Python subtraction doesn't wrap
  like musl's unsigned range test, so `isalpha(33)` leaked; fixed
  with a 32-bit wrap in the range helper. 52/53 → 53/53.
- squashfs-overlayfs: two listing expectations in the child's own
  script omitted a file the script itself lands earlier; corrected,
  no field code changed. 36/38 → 38/38.
- st: four hand-computed expectations were wrong about exact st
  behaviour (2J does not home the cursor; K erases from cursor);
  corrected to the stock behaviour, field code unchanged. 17/20 →
  20/20.
- booster: one hex literal slip in the script's own hand computation
  (0o100755 = 0x81ED, not 0x81AD); field code confirmed by the same
  run's decode round-trip. 25/26 → 26/26.
- wireguard: one expectation miscomputed (an address inside the
  peer's own prefixes); corrected to the discriminating case,
  documented. 53/53 on the final code.

Hand-verified anchors across the wave: RFC 1071 checksum example
(0x220d) and a textbook IPv4 header (0xb861) in lwIP; CRC-32 check
value 0xCBF43926 in ethernet; RFC 7693 BLAKE2s vectors in
WireGuard; RFC 4231 HMAC-SHA256 TC1 in Dropbear; byte-exact cpio
newc header in booster; the ctype 384-entry table verbatim in musl.
