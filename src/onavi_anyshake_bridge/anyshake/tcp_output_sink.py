"""TCP server output sink: stream v1 packets straight over a TCP listener."""

from __future__ import annotations

import select
import socket
import time
from typing import Any, Callable

from ..config import OutputConfig, parse_tcp_address
from .output_error import OutputError
from .sink_base import _Sink

_WARN_INTERVAL = 5.0


class TcpOutputSink(_Sink):
    """Listen on ``output.port`` and write each 66-byte packet to clients.

    Unlike the pty sink this never blocks the packet pacer:

    * a listener is opened once; clients connect whenever they like;
    * packets produced while no client is connected are dropped (with a
      rate-limited warning) rather than queued, so they can never go stale;
    * a client whose send buffer cannot accept a whole packet is disconnected,
      which lets it reconnect and resynchronize on the next FC 1B header;
    * multiple clients receive identical, whole packets -- no reader can take
      only part of a frame.
    """

    def __init__(self, cfg: OutputConfig, *, log: Any,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.log = log
        self.clock = clock
        self.host, self.port = parse_tcp_address(cfg.port, key="output.port")
        shown_host = self.host or "0.0.0.0"
        self.description = f"tcp://{shown_host}:{self.port}"
        self._listener: socket.socket | None = None
        self._clients: set[socket.socket] = set()
        self._last_no_client_warn = 0.0
        self._last_slow_warn = 0.0

    # -- lifecycle ---------------------------------------------------------- #

    def open(self) -> None:
        if self._listener is not None:
            return
        listener: socket.socket | None = None
        try:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((self.host, self.port))
            listener.listen(16)
            listener.setblocking(False)
        except OSError as exc:
            if listener is not None:
                listener.close()
            raise OutputError(
                f"cannot listen on {self.description}: {exc}"
            ) from exc
        self._listener = listener
        self.log.info("output TCP listener %s ready (waiting for Observer)",
                      self.description)

    def close(self) -> None:
        listener, self._listener = self._listener, None
        clients = tuple(self._clients)
        self._clients.clear()
        for client in clients:
            try:
                client.close()
            except OSError:
                pass
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass

    # -- delivery ----------------------------------------------------------- #

    def write(self, data: bytes) -> bool:
        """Send one packet; return ``True`` if at least one client got it."""
        listener = self._listener
        if listener is None:
            raise OutputError("TCP listener is not open")

        self._accept_pending(listener)
        if not self._clients:
            now = self.clock()
            if now - self._last_no_client_warn >= _WARN_INTERVAL:
                self._last_no_client_warn = now
                self.log.warning(
                    "output TCP %s has no consumer; %d-byte packet dropped "
                    "(Observer not connected?)", self.description, len(data),
                )
            return False

        stuck: list[tuple[socket.socket, str]] = []
        delivered = False
        for client in tuple(self._clients):
            try:
                _, writable, _ = select.select([], [client], [], 0.0)
                if not writable:
                    stuck.append((client, "send buffer full"))
                    continue
                sent = client.send(data)
                if sent != len(data):
                    stuck.append(
                        (client, f"short write {sent}/{len(data)} bytes")
                    )
                    continue
                delivered = True
            except OSError as exc:  # includes BlockingIOError / BrokenPipeError
                stuck.append((client, str(exc)))

        for client, reason in stuck:
            self._drop_client(client, reason)
        if not delivered:
            self._warn_no_delivery(len(data))
        return delivered

    # -- internals ---------------------------------------------------------- #

    def _accept_pending(self, listener: socket.socket) -> None:
        while True:
            try:
                readable, _, _ = select.select([listener], [], [], 0.0)
                if not readable:
                    return
                client, address = listener.accept()
            except BlockingIOError:
                return
            except (OSError, ValueError) as exc:
                raise OutputError(
                    f"TCP accept on {self.description} failed: {exc}"
                ) from exc
            client.setblocking(False)
            try:
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass  # not supported everywhere; harmless
            self._clients.add(client)
            self.log.info("output TCP client %s connected", address)

    def _drop_client(self, client: socket.socket, reason: str) -> None:
        if client not in self._clients:
            return
        self._clients.discard(client)
        try:
            client.close()
        except OSError:
            pass
        now = self.clock()
        if now - self._last_slow_warn >= _WARN_INTERVAL:
            self._last_slow_warn = now
            self.log.warning(
                "output TCP client disconnected (%s); it can reconnect and "
                "resynchronize on the next packet", reason,
            )

    def _warn_no_delivery(self, size: int) -> None:
        now = self.clock()
        if now - self._last_no_client_warn >= _WARN_INTERVAL:
            self._last_no_client_warn = now
            self.log.warning(
                "output TCP %s could not deliver a %d-byte packet; no client "
                "accepted it", self.description, size,
            )

