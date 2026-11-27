"""Parsing of ``output.transport: tcp`` listen addresses."""

from __future__ import annotations

from urllib.parse import urlsplit

from .config_error import ConfigError


def parse_tcp_address(value: str, *, key: str = "output.port") -> tuple[str, int]:
    """Return ``(host, port)`` from ``tcp://host:port`` or ``host:port``.

    An empty host means "listen on all interfaces". IPv6 literals are rejected
    with a clear message: the sink uses an IPv4/AF_INET listener, and silently
    accepting an IPv6 address would fail much later at bind time.
    """
    raw = value.strip()
    if not raw:
        raise ConfigError(f"{key}: expected a TCP address such as 0.0.0.0:4001")

    if "://" in raw:
        parts = urlsplit(raw)
        if parts.scheme.lower() != "tcp":
            raise ConfigError(
                f"{key}: expected a tcp:// address, got {value!r}"
            )
        if parts.username or parts.password or parts.path or parts.query or parts.fragment:
            raise ConfigError(
                f"{key}: expected tcp://host:port, got {value!r}"
            )
        try:
            port = parts.port
        except ValueError as exc:
            raise ConfigError(f"{key}: invalid TCP port in {value!r}: {exc}") from exc
        if port is None:
            raise ConfigError(f"{key}: missing TCP port in {value!r}")
        host = parts.hostname or ""
    else:
        host, sep, port_text = raw.rpartition(":")
        if not sep or not port_text.isdigit():
            raise ConfigError(
                f"{key}: expected host:port (e.g. 0.0.0.0:4001), got {value!r}"
            )
        port = int(port_text)

    if not 1 <= port <= 65535:
        raise ConfigError(f"{key}: TCP port must be 1..65535, got {port}")
    if ":" in host:  # IPv6 literal: urlsplit removes the brackets
        raise ConfigError(
            f"{key}: IPv6 listen addresses are not supported; use an IPv4 "
            f"address or hostname, got {value!r}"
        )
    return host, port
