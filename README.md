# onavi-anyshake-bridge

Reads a 3-axis **ONAVI-B** seismic sensor over a serial port and re-emits the
data as **AnyShake Explorer Protocol v1 (legacy)** 66-byte packets on a serial
port, a local pty, or directly over TCP — ready for AnyShake Observer.

```
ONAVI-B ──serial──> bridge ──serial/pty/TCP──> AnyShake Observer (protocol v1)
            9-byte frames          66-byte packets, 5 samples/channel
```

Protocol research, every source citation and the conflicts between them are in
[`docs/onavi-protocol.md`](docs/onavi-protocol.md) — read it before changing
anything in the frame or packet handling.

## Features

- **Polls** the sensor (`*` byte per sample, 115200 8N1) and validates every
  9-byte frame: length, resolution prefix (`**`/`##`), checksum; bad frames are
  counted, dropped and resynced over (rate-limited warnings, no crash-loop).
- **Auto-detects** resolution (12/16-bit) and the checksum convention at
  startup by probing the hardware; both can also be pinned in config.
- **Converts** offset-binary raw values to signed counts
  (`signed = raw − 2^(bits−1)`).
- Emits fixed **66-byte v1 packets**: `FC 1B` header, three 20-byte channels
  (5 × int32 **little-endian**), 3 XOR checksum bytes, zero padding — at
  `5000/sample_rate` ms intervals.
- **Drift-free timing**: both the poll loop and the packet writer schedule
  against absolute monotonic deadlines (`t0 + n·interval`), so a slow call can
  never accumulate scheduling drift. Behind-schedule slots are skipped, never
  burst.
- **Underruns are never papered over**: `on_underrun: drop_packet` (default,
  never fabricates data) or `repeat_last` (keeps cadence). Counted and logged.
- **Rate check at startup**: if the sensor cannot deliver `sample_rate`
  samples/s, the bridge refuses to start (exit 2) instead of silently running
  slow.
- Auto-reconnect with exponential backoff on either port; clean SIGINT/SIGTERM
  shutdown; periodic stats line (packets, bad frames, underruns, effective
  rates).
- **Three output transports**: `output.transport: serial` (second USB
  adapter), `pty` (legacy `create_pty: true`; local symlink), or `tcp` — a
  listener that streams whole 66-byte packets straight to AnyShake Observer's
  native TCP hardware endpoint, with no pty or relay process.

## Install

Python 3.10+; dependencies: `pyserial`, `PyYAML`.

```bash
python3 -m venv .venv
.venv/bin/pip install -e .          # or: pip install pyserial PyYAML
```

## Quick start

```bash
cp config.example.yml config.yml    # edit ports/rates
.venv/bin/onavi-anyshake-bridge --config config.yml --check   # validate only
.venv/bin/onavi-anyshake-bridge --config config.yml           # run
```

Every config key has a CLI override; `--set` reaches any key by dotted path:

```bash
onavi-anyshake-bridge --sensor-port /dev/ttyUSB0 --sample-rate 50 \
    --output-transport tcp --output-port 0.0.0.0:4001
onavi-anyshake-bridge --set sensor.axis_map.N.invert=true \
    --set logging.level=DEBUG
```

With `output.transport: tcp`, Observer reads
`hardware.endpoint: tcp://<host>:4001` with `hardware.protocol: v1`. Packets
produced while no client is connected are dropped (rate-limited warning), so
stale data is never replayed on a late connection; multiple readers each get
whole packets, and a stalled reader is disconnected so it can resynchronize.

See `config.example.yml` for the full schema and the datasheet provenance of
the documented values (`range_g: 2.5`, `bandwidth_hz: 50`).

## Packet format (protocol v1 legacy, 66 bytes)

| Bytes | Field | Content |
|-------|-------|---------|
| `[0:2]` | HEADER | `FC 1B` |
| `[2:22]` | CHANNEL_Z | 5 × int32, **little-endian** |
| `[22:42]` | CHANNEL_E | 5 × int32, little-endian |
| `[42:62]` | CHANNEL_N | 5 × int32, little-endian |
| `[62:65]` | CHECKSUM | XOR of each channel's 20 bytes |
| `[65]` | PADDING | `0x00` |

### Why little-endian?

The specification does not state the int32 byte order (its example values are
all < 256, so the checksums are byte-order-independent and cannot
discriminate). The order was confirmed against the receiving side —
AnyShake Observer's legacy driver
[`internal/hardware/explorer/proto_v1.go`](https://github.com/anyshake/observer)
reads the channels with `binary.LittleEndian` (lines 126–134), and its test
helper `putInt32Samples` also writes little-endian. The bridge therefore uses
one constant, `INT32_BYTE_ORDER = "<"` in
`src/onavi_anyshake_bridge/anyshake/constants.py`, as the single source of
truth; `tests/test_anyshake.py` pins it.

Note Observer's own *stream* reader offsets channel data by 10 bytes (2-byte
header + 8-byte receive timestamp inserted by `readStream`) — on the wire the
channels still start at byte 2.

## ONAVI frame format (sensor side)

9 bytes: 2-char prefix (`**` = 12-bit, `##` = 16-bit, `$$` = 24-bit) +
X/Y/Z as **big-endian** 2-byte values + 1-byte additive checksum.

- The datasheet's `*255` scale factor is a typo; firmware notes and the QCN C
  drivers use ×256 (0 g = 0x8000, +1 g = 0xB332 on the 16-bit sensor) — see
  `docs/onavi-protocol.md` §3.2.
- Checksum coverage is ambiguous in every source; `sensor.checksum: auto`
  probes the hardware at startup and pins the convention that matches
  (`sum8_data` or `sum8_frame`), falling back to `none` with a warning.
- The `$$` 24-bit prefix is documented as "not-yet-ready" with **no defined
  layout** — the bridge refuses to start rather than guess one (§3.5).

## Instrument response and Observer metadata templates

```bash
.venv/bin/python tools/gen_pz.py --config config.yml
.venv/bin/python tools/gen_stationxml.py --config config.yml
```

`gen_pz.py` writes `response.pz` (SAC pole-zero): flat acceleration response
(ZEROS 0), N-pole Butterworth at `bandwidth_hz` (default order 2),
`A0` normalizing DC gain to 1, `S = 2^(bits−1)/(range_g·9.80665)` counts per
m/s², `CONSTANT = A0·S`.

`gen_stationxml.py` writes the three files AnyShake Observer loads from
`hardware.model`, by default `observer/metadata/onavi-b/`:

- `stationxml.tpl` — FDSN StationXML 1.2 with the bridge's response, channel
  orientation, depth and sample-rate/identity placeholders;
- `seiscomp.tpl` — minimal template that declares the three channels;
- `attributes.yaml` — empty attributes map.

Observer owns network/station/location codes, description, coordinates and
start time through Go template placeholders such as `{{.NetworkCode}}` and
`{{.ChannelCode1}}`. Keep **Settings → Station** in Observer aligned with the
bridge's `station:` section (`location: "00"`, `HHZ/HHE/HHN`, coordinates and
sample rate), then restart Observer after regenerating the model or changing
channel codes.

For an external consumer that wants a plain document rather than an Observer
model directory:

```bash
.venv/bin/python tools/gen_stationxml.py --config config.yml \
  --format stationxml --out fdsn_station_xml.xml --created 2026-01-01T00:00:00Z
```

`--summary-only` prints the response and writes nothing. If `station:` metadata
or `range_g` / `bandwidth_hz` / ADC bits are missing, the tool prints a clear
error and **writes nothing** — it never invents values
(`tests/test_gen_pz.py` and `tests/test_gen_stationxml.py` pin this).

## systemd

```bash
sudo cp systemd/onavi-anyshake-bridge.service /etc/systemd/system/
sudo systemctl enable --now onavi-anyshake-bridge
```

Adjust `User`, paths and `ReadWritePaths` in the unit to your installation.

## Docker

`docker-compose.yml` has exactly two services: this bridge and AnyShake
Observer. The bridge streams v1 packets directly over TCP — no pty, no relay,
no helper containers:

```bash
# optional: set your station coordinates in observer/config/config.json
SERIAL_GID="$(getent group dialout | cut -d: -f3)" docker compose up -d --build
docker compose logs -f bridge
```

```
ONAVI-B (/dev/ttyUSB0) -> bridge container -> TCP :4001 -> Observer container
```

`./config/config.yml` and `./observer/config/config.json` are shipped starter
configs; edit them before using the stack. The bridge config already has
`output.transport: tcp` and `port: 0.0.0.0:4001`, so no generation step or
writable bind mount is needed inside the container. (The CLI still generates a
missing config automatically when run outside Docker or with any other path.)

The `observer` service is the official image, configured per
[Installing Observer — Docker](https://anyshake.org/docs/anyshake-observer/installing-observer#docker):
`hardware.endpoint: tcp://bridge:4001`, `hardware.protocol: v1`,
`hardware.model: /metadata/onavi-b` (the generated template directory),
`database.database: /data/observer.db`, `server.listen: 0.0.0.0:8073`,
`logger.path: ""`. Its web UI is at <http://localhost:8073>.

`group_add` uses `SERIAL_GID` (host `dialout` GID) for sensor access, and the
sensor path can be changed with `SENSOR_DEVICE`. Port 4001 is also published
for Observers in other compose projects (`tcp://<docker-host>:4001`).

## Testing

```bash
.venv/bin/python -m pytest          # 122 unit tests
.venv/bin/python tools/e2e_check.py # end-to-end, no hardware needed
```

The end-to-end check runs a fake ONAVI sensor on a pty
(`tools/onavi_sim.py`), starts the real bridge against it and verifies:

1. every output packet parses as a valid v1 packet (header, XOR checksums,
   zero padding) at the configured cadence, with the axis mapping intact
   (X→E, Y→N, Z→Z) and a clean SIGTERM shutdown;
2. the bridge **refuses to start** (exit 2) when the sensor cannot sustain
   `sample_rate`;
3. garbage bytes on the sensor link are resynced without corrupting output,
   and checksum auto-detect pins the right convention;
4. `output.transport: tcp` streams the same valid packets over a real TCP
   socket (no pty) and shuts down cleanly.

## Not verifiable without hardware

- Real ONAVI-B timing (poll latency, firmware sampling jitter) and the actual
  checksum convention of a given unit (probed at startup, logged).
- DTR/RTS behavior and USB re-enumeration on the specific adapters.
- End-to-end with a real AnyShake Observer instance (the packet format is
  validated against Observer's source and the spec example, not a live one).

## Layout

Every class lives in its own module; the package `__init__.py` files re-export
the public API, so existing `from onavi_anyshake_bridge.<name> import ...`
imports keep working.

```
src/onavi_anyshake_bridge/
  config/      YAML schema, validation, CLI override merging (one class/file)
  onavi/       9-byte frame parser, conversion, sensor reader/probe/reconnect
  anyshake/    66-byte packet build/parse, serial + pty output sinks
  bridge/      ring buffer, drift-free packet pacer, underrun policy, stats
  cli.py       argparse entry point (every key overridable)
tools/
  gen_pz.py    thin entry point -> gen_pz_lib/ (SAC pole-zero, TODO-safe)
  gen_stationxml.py -> gen_stationxml_lib/ (Observer model templates + optional XML)
  onavi_sim.py thin entry point -> onavi_sim_lib/ (fake ONAVI sensor on a pty)
  e2e_check.py thin entry point -> e2e_lib/ (end-to-end verification)
tests/         pytest suite (122 tests)
systemd/       unit file
docs/          onavi-protocol.md — protocol findings with source citations
```
