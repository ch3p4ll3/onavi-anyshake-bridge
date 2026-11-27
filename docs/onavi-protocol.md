# ONAVI-B ↔ AnyShake Explorer Protocol v1 (legacy) — protocol notes

Everything below was read from the sources listed in §0. Every claim carries the
file + line it came from. Where sources conflict, the conflict and its
resolution is spelled out (§3.2, §4.3). Nothing here is guessed without saying
so.

## 0. Sources

| # | Source | Role |
|---|--------|------|
| S1 | `qcn/doc/onavi_prog.txt` from <https://github.com/ch3p4ll3/qcn> | Designated datasheet / source of truth for the ONAVI serial protocol |
| S2 | `qcn/client/sensor/csensor_mac_usb_onavi.cpp` (and the Linux/Windows twins) from the same repo | The QCN C driver for the ONAVI, containing the *firmware author's own format description* for the 16-bit (`##`) frame (a block comment copied verbatim into `csensor_linux_usb_onavi.cpp` too) |
| S3 | `qcn/client/sensor/csensor.cpp` | Sensor-type naming: `ONavi A 12-bit`, `ONavi B 16-bit`, `ONavi C 24-bit` |
| S4 | <https://github.com/ch3p4ll3/onavi-sensor> (`onavi_sensor/onavi_sensor.py`) | Reference Python parser (working but minimal; no validation) |
| S5 | <https://anyshake.org/docs/anyshake-explorer/Data%20Protocol/protocol-v1-legacy> | AnyShake Explorer Protocol v1 (legacy) specification |
| S6 | <https://github.com/anyshake/observer>, `internal/hardware/explorer/proto_v1.go`, `proto_v1_test.go`, `proto_v1_stream.go` | The actual receiver; used to confirm endianness, packet geometry and rate handling |

> Note: `qcn/doc/JW24F8_Datasheet_01.pdf` and `qcn/doc/smd380-jw24f8-datasheet.pdf`
> (Code Mercenaries JoyWarrior24F8, Bosch SMB380) are datasheets for *other*
> sensors used by the QCN project — S1 line 1 explicitly contrasts ONAVI with
> "codemercs.com … JoyWarrior sensors". They are **not** the ONAVI-B and are not
> used as a source here.

## 1. Serial link layer

From S1 line 9:

> once you've found & opened the COM port, set the communication settng if
> needed, ie 115.2K baud, 8 bytes, no parity, 1 sto bt, dtr control enable, rts
> control enable, flow control disable

* 115200 baud, 8 data bits, no parity, 1 stop bit (**8N1**)
* DTR **enabled**, RTS **enabled** (these are *line states*, not flow control)
* hardware/software flow control **disabled** (no RTS/CTS, no XON/XOFF)

The reference library does exactly this: `serial.Serial(port, baudrate=115200)`,
then `ser.rts = True; ser.dtr = True` (S4 `onavi_sensor.py` lines 22–25).

## 2. Polling model

S1 lines 11–13:

> to read a value you send/write the ONavi comport a \* (asterisk) character;
> the subsequent read from the COM port should yield the ONavi data as a string
> formatted \*\*XXYYZZC

* The link is **request/response**: one `*` (0x2A) byte → one sample frame.
  The sensor does *not* stream spontaneously (S4 polls per sample too, and the
  QCN driver issues one `write("*")` per `read_xyz()` call — S2 lines 171–183).
* There is **no documented command to change the sample rate** in any source;
  the firmware's internal sampling rate is fixed (§4.4).
* Consequence for this bridge: to emit *R* samples/s it must poll at *R*
  polls/s. Polling faster than the firmware's internal update rate yields
  duplicate frames (identical data bytes) — measured at startup, §"Rate probe".

## 3. Frame format

### 3.1 Layout — 9 bytes, tightly packed

S1 line 13 + line 17:

> formatted \*\*XXYYZZC … it sends two bytes following the leading 2 chars for
> the X/Y/Z components, and a single-byte at the end for a checksum

S2 lines 135–143 (firmware author's description of the `##` frame):

> The data looks like: `##xxyyzzs`
> Two ASCII '#' (x23) followed by the X value upper byte, X value lower byte,
> Y value upper byte, Y value lower byte, Z value upper byte, Z value lower byte
> and an eight bit checksum. The bytes are tightly packed and there is nothing
> between the data values except for the sentence start `##`.

| Offset | Size | Field | Notes |
|--------|------|-------|-------|
| 0 | 2 | prefix | `**` (0x2A 0x2A) = 12-bit, `##` (0x23 0x23) = 16-bit, `$$` (0x24 0x24) = 24-bit |
| 2 | 2 | X | big-endian unsigned, per §3.2 |
| 4 | 2 | Y | big-endian unsigned |
| 6 | 2 | Z | big-endian unsigned |
| 8 | 1 | checksum | see §4.3 |

Prefix → resolution (S1 line 15, mirrored in S2 lines 196–203 and S3 lines 83–90):

| Prefix | Resolution | QCN sensor type |
|--------|-----------|-----------------|
| `**` | 12-bit | `ONavi A 12-bit USB` |
| `##` | 16-bit | `ONavi B 16-bit USB` ← **this project's target** |
| `$$` | 24-bit | `ONavi C 24-bit USB`, S1 line 15: "*not-yet-ready* 24-bit sensor" |

### 3.2 Byte order: **big-endian** (source conflict resolved)

* S1 line 21 shows the decode as `x = (bytesIn[2] * 255) + bytesIn[3]` (**×255**).
* S2 lines 207–209 / S2-linux lines 205–207 show `x = (bytesIn[2] * 256) + bytesIn[3]` (**×256** = big-endian).
* S4 copies S1's ×255 verbatim (S4 `onavi_sensor.py` lines 37–39).

Arithmetic settles it — the ×255 form in S1 is a typo:

1. S2 line 141 (firmware author): "*The X and Y axis will have a 0g offset at
   32768d (**x8000**) and the Z axis offset at +1g 45874d (**xB332**)…*".
   `0x8000 = 32768` and `0xB332 = 45874` are exact. With ×256 the wire bytes
   `80 00` decode to exactly 32768 and `B3 32` to exactly 45874. With ×255 the
   wire bytes `80 00` would decode to 32640 ≠ 32768, i.e. a resting X/Y would
   read −0.019 g instead of 0 g.
2. S2 line 149: "*x is the data value 0 – 65536 (x0000 to xFFFF)*". With ×255
   the maximum reachable value is `255*255+255 = 65280 = 0xFF00`; `0xFFFF`
   would be unreachable. With ×256 the full `0x0000…0xFFFF` range is reachable.
3. S2's own calibration constants and the whole conversion formula (S1 lines 27–31,
   S2 lines 223–225) are built around a symmetric midscale of 32768, i.e. plain
   16-bit big-endian raw counts.

**Decision:** decode each axis as big-endian (`raw = b_hi << 8 | b_lo`),
equivalently `b_hi * 256 + b_lo`. The ×255 in `onavi_prog.txt` and in the
reference Python library is treated as a bug and is *not* reproduced.

### 3.3 Signedness / physical scaling

S1 lines 27–31:

```
x1 = ((float) x - 32768.0f) * FLOAT_ONAVI_FACTOR * EARTH_G;
FLOAT_ONAVI_FACTOR = 7.629394531250e-05f
EARTH_G = 9.78033f
```

S2 line 147–151:

> g = x - 32768 * (5 / 65536) … Values >32768 are positive g and <32768 are
> negative g. The sampling rate is set to 200Hz, and the analog low-pass filters
> are set to 50Hz. The data is oversampled 2X over Nyquist.

* The raw value is **offset binary** (bipolar): signed count = `raw − 2^(bits−1)`.
  For 16-bit: `signed = raw − 32768`, range −32768…+32767 (matches S1's
  `raw − 32768.0` exactly).
* `FLOAT_ONAVI_FACTOR = 7.629394531250e-05 = 5/65536` g per count **exactly**
  (`5/65536 = 7.629394531250e-5`). So the 16-bit full-scale span is **5 g**,
  i.e. **range = ±2.5 g**, i.e. 65536/5 = **13107.2 counts per g**
  (S2 line 141's `0xB332 − 0x8000 = 13106` counts/g for Z at 1 g agrees to
  rounding).
* Sensitivity: `2^15 / (2.5 g × 9.80665 m/s²/g) = 1336.55… counts per m/s²`
  (= 13107.2 counts/g ÷ 9.80665).
* 12-bit (`**`): the datasheet gives **no** dedicated scaling for it. What is
  certain: the same 2-bytes-per-axis frame is used (S1 line 17 applies
  generically; S2 parses 9 bytes for all three prefixes, lines 190–209), so the
  value occupies 0…4095. The midscale-offset conversion `signed = raw − 2048`
  used by this bridge is an **inference by analogy** with the documented
  16-bit rule — flagged as such, not a datasheet statement.

### 3.4 Checksum

* S1 line 17: "*a single-byte at the end for a checksum **(which isn't used)***"
  — i.e. the datasheet says the example code ignores it and never validates it.
* S2 line 141–143 (firmware notes): "*The `s` value is a one byte checksum.
  **It is a sum of all of the bytes, truncated to the lower byte.**"*
  The QCN driver computes `iCS += bytesIn[i]` for `i = 2..7` (data bytes only —
  S2 line 211) but never compares it to `cs`, so no source pins down the exact
  coverage.

Two candidate interpretations exist, and they are *distinguishable* because no
valid prefix sums to 0 mod 256 (`**`=0x54, `##`=0x46, `$$`=0x48):

| Mode | Formula | Source hint |
|------|---------|-------------|
| `sum8_data` | `sum(bytes[2:8]) & 0xFF` (the six data bytes) | QCN driver's own accumulation (S2 line 211) |
| `sum8_frame` | `sum(bytes[0:8]) & 0xFF` | literal reading of "sum of all of the bytes" |
| `none` | not checked | S1 line 17 ("isn't used") |

**Decision:** checksum algorithm coverage is *ambiguous in every available
source*, so the bridge does **not** hardcode a guess. It supports
`sum8_data | sum8_frame | none` and defaults to `auto`, which probes the real
hardware at startup: it adopts the candidate that matches every probe frame,
falls back to `none` (with a WARN) if neither matches. Length and prefix are
always validated regardless.

### 3.5 24-bit (`$$`) — unsupported

S1 line 15 calls `$$` the "not-yet-ready 24-bit sensor", and **no source defines
a 24-bit frame layout** (2 data bytes per axis cannot hold 24 bits; S2's fixed
9-byte read would be wrong for any longer layout). The bridge therefore refuses
to start if 24-bit is selected or detected, with an error citing S1 line 15.
It does not invent a layout.

### 3.6 Frame cadence / resync

* Request/response: one poll → one 9-byte frame (§2).
* On the wire there is no inter-frame marker other than the doubled prefix, so
  parsing is: scan for `b[0]==b[1] ∈ {0x2A,0x23,0x24}`, need 9 bytes, verify
  prefix + checksum, otherwise drop 1 byte and rescan (resync on garbage).
* A poll that returns fewer than 9 bytes (or none) within the poll deadline is
  counted as a *bad length* frame; the partial buffer is flushed so the next
  poll starts clean.

## 4. What the bridge emits — AnyShake Explorer Protocol v1 (legacy)

Source: S5 (spec), cross-checked against the receiver S6.

### 4.1 Packet geometry — 66 bytes

S5's table (bit ranges counted from the *end* of the packet):

| Spec bit range | Name | Byte range (wire order) | Size |
|---|---|---|---|
| `[1:0]` | HEADER = `FC 1B` | `[0:2]` | 2 |
| `[21:2]` | CHANNEL_Z (5 × int32) | `[2:22]` | 20 |
| `[41:22]` | CHANNEL_E (5 × int32) | `[22:42]` | 20 |
| `[61:42]` | CHANNEL_N (5 × int32) | `[42:62]` | 20 |
| `[64:62]` | CHECKSUM (3 × uint8) | `[62:65]` | 3 |
| `[65]` | PADDING = `0x00` | `[65]` | 1 |

Confirms S6 `proto_v1.go:54–61` (`getPacketSize(2,5) = 2 + 3·5·4 + 3 + 1 = 66`,
unit-tested at `proto_v1_test.go` `TestV1PacketLayout`) and the header
`DATA_PACKET_HEADER := []byte{0xFC, 0x1B}` (`proto_v1.go:233`).

Checksum per S5's C example: byte-wise XOR of all 20 bytes of CHANNEL_Z →
byte[62], CHANNEL_E → byte[63], CHANNEL_N → byte[64]. Confirmed in S6
`proto_v1.go:109–124` (recv at `len-4 … len-2`, three independent XOR loops).

Send interval per S5: `5 · 1000 / sample_rate` ms (100 Hz → 50 ms).

### 4.2 int32 byte order: **little-endian** (confirmed in Observer source)

The spec does not state an order. Checked against the receiver S6:

* `proto_v1.go:126,129,132` — `binary.Read(..., binary.LittleEndian, &zAxisData)`
  for all three channels.
* `proto_v1_test.go:75–77` — the test helper `putInt32Samples` writes
  `binary.LittleEndian.PutUint32`.
* `proto_v1_stream.go:54` — the *timestamp* is `binary.BigEndian`, so the
  author is deliberate about order; channels really are LE.

**Result: LITTLE-ENDIAN**, fixed as `INT32_BYTE_ORDER = "<"` in
`onavi_anyshake_bridge/anyshake/constants.py`.

Note: `getChannelData` uses `zOffset = headerSize + sizeof(int64) = 10` — that
`+8` is *not* part of the wire format; `proto_v1_stream.go:77–79` inserts an
8-byte receive timestamp immediately after the header before buffering. On the
wire (what this bridge writes) the channels start at byte 2.

Also note: XOR is byte-order-independent for the spec's own example arrays
(Z=10..50, E=60..100, N=110..150 — all values < 256 have zero high bytes), so
the spec example validates the checksum but **cannot** discriminate endianness;
Observer's source (above) is what settles it.

Expected checksums for the spec example arrays: Z = `0x1A` (26),
E = `0x14` (20), N = `0x8E` (142) — asserted in `tests/test_anyshake.py`.

### 4.3 Sample-rate handling on the receiver

S6 `proto_v1.go:63–85` (`fixSampleRate`): Observer measures the wall time
between consecutive packets, computes `5·1000/Δt`, rounds to a multiple of 5 and
snaps to one of
`{50, 100, 125, 200, 250, 500, 1000, 1250, 2500, 5000}` Hz.

Implications for this bridge:

* Packet cadence must be accurate — Observer *derives the sample rate from the
  inter-packet time*. Scheduling is therefore done against absolute monotonic
  deadlines `t0 + n·interval` (drift-free), not `sleep(interval)` per packet.
* A dropped packet doubles one gap → Observer would snap the rate to *half*.
  Hence the configurable underrun policy: `drop_packet` (default, spec-honest:
  never fabricate samples) vs `repeat_last` (keeps cadence at the cost of
  repeating a sample). Both are documented in the README.
* Reasonable output rates for ONAVI-B are therefore
  `{50, 100, 125, 200}` Hz (Observer-recognized *and* ≤ the sensor's 200 Hz
  native rate, §4.4). Others are accepted with a warning.

## 5. Sensor rate, range and bandwidth (inputs to `tools/gen_pz.py`)

| Parameter | Value | Source | Confidence |
|---|---|---|---|
| Native sample rate | **200 Hz** | S2 line 151: "The sampling rate is set to 200Hz … oversampled 2X over Nyquist" | Documented; the bridge additionally *measures* the deliverable rate at startup and fails if it can't sustain the configured `sample_rate` |
| Anti-alias LP bandwidth `fc` | **50 Hz** | S2 line 151: "the analog low-pass filters are set to 50Hz" | Documented in the ONAVI-B firmware notes. Ambiguity noted: `csensor_linux_usb_onavi.cpp:109` comments "Onavi does the 50Hz rate" and `csensor_mac_usb_onavi.cpp:100` "onavi samples itself" — the explicit "sampling rate 200Hz / LP 50Hz" sentence is taken as authoritative. `onavi_prog.txt` itself states neither; `config.example.yml` carries these with source comments, and `response.bandwidth_hz: null` is supported (gen_pz then prints TODO instead of inventing values). |
| g-range (16-bit) | **±2.5 g** (5 g span) | S1 line 31: `FLOAT_ONAVI_FACTOR = 7.629394531250e-05 = 5/65536` g/count × 2¹⁶ counts, corroborated by S2 line 147 `g = x − 32768 · (5/65536)` | Derived arithmetically from the datasheet constant itself (no invention) |
| Sensitivity (16-bit) | `2^15/(2.5·9.80665) = 1336.55… counts per m/s²` | formula given by the task, inputs above | — |
| Filter order | `2` (default) | Task-specified default model (Butterworth). No source states the ONAVI LPF order; S2 line 151 only gives the corner frequency. | Default, configurable via `response.lp_order` |
| 12-bit range | unknown | not stated in any source | → `response.range_g` applies to 16-bit; for `**` frames set `response.resolution_bits`/`range_g` explicitly if known |

## 6. Axis mapping

The datasheet axes are X, Y, Z (S1 lines 21–23, S2 lines 207–209). AnyShake v1
channels are Z, E, N (S5). Default mapping (from the task spec):
`E ← X`, `N ← Y`, `Z ← Z`, each optionally sign-inverted
(`invert`), configurable per channel.

## 7. What could **not** be verified from the sources

1. **Exact checksum coverage** (`sum8_data` vs `sum8_frame`) — every source is
   ambiguous or ignores the checksum (§3.4); resolved at runtime by `auto` probe,
   not by guessing.
2. **Whether the sensor free-runs at 200 Hz and returns "latest sample" on poll,
   or latches a fresh sample per `*`** (the comments in S2 disagree in wording).
   Resolved at runtime by the startup rate probe: it measures the *distinct*
   sample rate (identical data bytes ⇒ duplicate) and fails startup if it can't
   sustain `sample_rate`.
3. **24-bit (`$$`) frame layout** — undefined everywhere (§3.5); refused, not guessed.
4. **12-bit (`**`) midscale constant and range** — inferred (`raw − 2048`),
   flagged in code and docs (§3.3).
5. **Everything electrical** (true LPF order, passband ripple, group delay,
   cross-axis response, temperature drift) — needs real hardware / the
   ONAVI module's own datasheet, which is not public in the repos above.
6. **Real-hardware round trip** against AnyShake Observer — verified only
   against Observer's *source code* and a pty-based simulator (see
   `tools/e2e_check.py`), never against a physical sensor + Observer GUI.
