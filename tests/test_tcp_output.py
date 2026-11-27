"""TCP output transport: config, factory and real socket delivery."""

from __future__ import annotations

import logging
import socket

import pytest
import yaml

from onavi_anyshake_bridge.anyshake import (
    OutputError,
    TcpOutputSink,
    create_output_sink,
)
from onavi_anyshake_bridge.cli import main
from onavi_anyshake_bridge.config import (
    ConfigError,
    OutputConfig,
    parse_tcp_address,
    validate,
)

PACKET = bytes(range(66))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def recv_exact(sock: socket.socket, size: int) -> bytes:
    data = bytearray()
    sock.settimeout(2.0)
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise AssertionError("TCP peer closed early")
        data.extend(chunk)
    return bytes(data)


def raw_config(output: dict, *, sensor_port: str = "/dev/ttyUSB0") -> dict:
    return {
        "sensor": {"port": sensor_port},
        "sample_rate": 100,
        "output": output,
        "on_underrun": "drop_packet",
    }


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

def test_parse_tcp_address():
    assert parse_tcp_address("0.0.0.0:4001") == ("0.0.0.0", 4001)
    assert parse_tcp_address("tcp://bridge:4001") == ("bridge", 4001)
    assert parse_tcp_address(":4001") == ("", 4001)


@pytest.mark.parametrize("value, message", [
    ("0.0.0.0", "host:port"),
    ("tcp://host:not-a-port", "invalid TCP port"),
    ("http://host:4001", "tcp://"),
    ("host:70000", "1..65535"),
    ("[::1]:4001", "IPv6"),
])
def test_parse_tcp_address_rejects_bad_values(value, message):
    with pytest.raises(ConfigError, match=message):
        parse_tcp_address(value)


def test_tcp_transport_validation_and_autodetect():
    cfg = validate(raw_config({"port": "0.0.0.0:4001", "transport": "tcp"}),
                   check_ports=False)
    assert cfg.output.transport == "tcp"
    assert cfg.output.create_pty is False

    cfg = validate(raw_config({"port": "tcp://observer:4001"}),
                   check_ports=False)
    assert cfg.output.transport == "tcp"  # tcp:// URL selects it on its own


def test_transport_pty_and_conflicts():
    cfg = validate(raw_config({"port": "/tmp/v1", "transport": "pty"}),
                   check_ports=False)
    assert cfg.output.transport == "pty"
    assert cfg.output.create_pty is True

    with pytest.raises(ConfigError, match="transport"):
        validate(raw_config({"port": "/tmp/v1", "transport": "socket"}),
                 check_ports=False)
    with pytest.raises(ConfigError, match="conflicts"):
        validate(raw_config({"port": "0.0.0.0:4001", "transport": "tcp",
                             "create_pty": True}), check_ports=False)


def test_tcp_needs_no_output_device_file(tmp_path):
    sensor = tmp_path / "ttyS0"
    sensor.write_text("")
    cfg = validate(raw_config({"port": "127.0.0.1:4001", "transport": "tcp"},
                              sensor_port=str(sensor)))
    assert cfg.output.transport == "tcp"


def test_factory_selects_tcp_sink():
    cfg = validate(raw_config({"port": "127.0.0.1:4001", "transport": "tcp"}),
                   check_ports=False)
    sink = create_output_sink(cfg.output, log=logging.getLogger("test"))
    assert isinstance(sink, TcpOutputSink)
    assert sink.description == "tcp://127.0.0.1:4001"


def test_init_config_bakes_transport_overrides_into_new_file(tmp_path,
                                                             monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.example.yml").write_text(
        yaml.safe_dump(raw_config({"port": "/dev/ttyUSB1"})), encoding="utf-8"
    )
    target = tmp_path / "config.yml"

    rc = main(["--config", str(target), "--init-config",
               "--set", "output.transport=tcp",
               "--set", "output.port=0.0.0.0:4001"])
    assert rc == 0
    saved = yaml.safe_load(target.read_text(encoding="utf-8"))
    assert saved["output"] == {"port": "0.0.0.0:4001", "transport": "tcp"}

    # A second run never rewrites an existing config.
    saved["output"]["transport"] = "serial"
    target.write_text(yaml.safe_dump(saved), encoding="utf-8")
    assert main(["--config", str(target), "--init-config",
                 "--set", "output.transport=tcp"]) == 0
    assert yaml.safe_load(target.read_text(encoding="utf-8"))["output"]["transport"] == "serial"


def test_cli_check_accepts_tcp_without_output_device(tmp_path):
    sensor = tmp_path / "ttyS0"
    sensor.write_text("")
    config = tmp_path / "config.yml"
    config.write_text(yaml.safe_dump(raw_config({"port": "/dev/ttyUSB1"},
                                                sensor_port=str(sensor))),
                      encoding="utf-8")
    assert main(["--config", str(config), "--check",
                 "--output-transport", "tcp",
                 "--output-port", "127.0.0.1:4001"]) == 0


# --------------------------------------------------------------------------- #
# Live socket behaviour
# --------------------------------------------------------------------------- #

def test_tcp_sink_streams_whole_packets_to_clients():
    port = free_port()
    sink = TcpOutputSink(OutputConfig(port=f"127.0.0.1:{port}", transport="tcp"),
                         log=logging.getLogger("test"))
    clients: list[socket.socket] = []
    try:
        sink.open()
        one = socket.create_connection(("127.0.0.1", port), timeout=2.0)
        two = socket.create_connection(("127.0.0.1", port), timeout=2.0)
        clients.extend((one, two))

        assert sink.write(PACKET) is True
        assert recv_exact(one, 66) == PACKET
        assert recv_exact(two, 66) == PACKET

        second = bytes(reversed(PACKET))
        assert sink.write(second) is True
        assert recv_exact(one, 66) == second
        assert recv_exact(two, 66) == second
    finally:
        for client in clients:
            client.close()
        sink.close()


def test_tcp_sink_drops_without_consumer_and_warns_once(caplog):
    sink = TcpOutputSink(OutputConfig(port=f"127.0.0.1:{free_port()}",
                                      transport="tcp"),
                         log=logging.getLogger("test"), clock=lambda: 6.0)
    try:
        with caplog.at_level(logging.WARNING, logger="test"):
            sink.open()
            assert sink.write(PACKET) is False
            assert sink.write(PACKET) is False
        assert caplog.text.count("no consumer") == 1
    finally:
        sink.close()


def test_tcp_sink_bind_failure_raises_output_error():
    port = free_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", port))
        occupied.listen(1)
        sink = TcpOutputSink(OutputConfig(port=f"127.0.0.1:{port}",
                                          transport="tcp"),
                             log=logging.getLogger("test"))
        with pytest.raises(OutputError, match="cannot listen"):
            sink.open()
        sink.close()


def test_tcp_sink_disconnects_stalled_client(monkeypatch, caplog):
    port = free_port()
    sink = TcpOutputSink(OutputConfig(port=f"127.0.0.1:{port}", transport="tcp"),
                         log=logging.getLogger("test"))
    client: socket.socket | None = None
    try:
        sink.open()
        client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
        assert sink.write(PACKET) is True  # accept + first delivery
        assert recv_exact(client, 66) == PACKET

        # Simulate a consumer whose kernel receive buffer cannot take a packet.
        monkeypatch.setattr(
            "onavi_anyshake_bridge.anyshake.tcp_output_sink.select.select",
            lambda *_args: ([], [], []),
        )
        with caplog.at_level(logging.WARNING, logger="test"):
            assert sink.write(PACKET) is False
        assert "send buffer full" in caplog.text
        assert not sink._clients
    finally:
        if client is not None:
            client.close()
        sink.close()


def test_tcp_sink_can_reopen_listener_after_close():
    port = free_port()
    cfg = OutputConfig(port=f"127.0.0.1:{port}", transport="tcp")
    first = TcpOutputSink(cfg, log=logging.getLogger("test"))
    first.open()
    first.close()

    second = TcpOutputSink(cfg, log=logging.getLogger("test"))
    client: socket.socket | None = None
    try:
        second.open()
        client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
        assert second.write(PACKET) is True
        assert recv_exact(client, 66) == PACKET
    finally:
        if client is not None:
            client.close()
        second.close()
