"""Pseudo-terminal output sink."""

from __future__ import annotations

import errno
import os
import select
import time
import tty
from typing import Any, Callable, Sequence

from ..config import OutputConfig
from .output_error import OutputError
from .sink_base import _Sink

class PtyOutputSink(_Sink):
    """Pseudo-terminal output: writes the master, symlinks the slave.

    ``output.create_pty: true`` creates a pty pair, puts the slave in raw mode,
    symlinks it at ``cfg.port`` and writes packets to the master fd.  A
    consumer (AnyShake Observer, a test, ``cat``) opens ``cfg.port`` exactly
    like a real serial device.
    """

    def __init__(self, cfg: OutputConfig, *, log: Any,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.log = log
        self.clock = clock
        self.description = f"pty -> {cfg.port}"
        self._master: int | None = None
        self._symlink: str | None = None
        self._blocked_since: float | None = None
        self._last_blocked_warn = 0.0

    def open(self) -> None:
        if self._master is not None:
            return
        path = self.cfg.port
        if os.path.islink(path):
            target = os.readlink(path)
            if target.startswith("/dev/pts/"):
                self.log.warning("removing stale pty symlink %s -> %s", path, target)
                try:
                    os.unlink(path)
                except OSError as exc:
                    raise OutputError(f"cannot replace stale symlink {path}: {exc}") from exc
            else:
                raise OutputError(
                    f"{path} is a symlink to {target}, refusing to replace it"
                )
        elif os.path.exists(path):
            raise OutputError(
                f"{path} already exists and is not a symlink; refusing to replace it"
            )

        try:
            master, slave = os.openpty()
        except OSError as exc:
            raise OutputError(f"cannot create pty: {exc}") from exc
        try:
            tty.setraw(slave)          # consumer sees a plain byte stream
            slave_name = os.ttyname(slave)
            os.symlink(slave_name, path)
        except OSError as exc:
            os.close(master)
            os.close(slave)
            raise OutputError(f"cannot set up pty at {path}: {exc}") from exc
        finally:
            try:
                os.close(slave)        # attributes persist; consumer reopens it
            except OSError:
                pass

        self._master = master
        self._symlink = path
        self.log.info("output pty created: consumer end symlinked at %s (%s)",
                      path, slave_name)

    def write(self, data: bytes) -> None:
        master = self._master
        if master is None:
            raise OutputError("pty is not open")
        view = memoryview(data)
        offset = 0
        while offset < len(data):
            if self.clock() - (self._blocked_since or self.clock()) > 1.0:
                self._warn_blocked()
            try:
                _, writable, _ = select.select([], [master], [], 1.0)
            except (OSError, ValueError) as exc:
                raise OutputError(f"pty select failed: {exc}") from exc
            if not writable:
                if self._blocked_since is None:
                    self._blocked_since = self.clock()
                continue
            try:
                written = os.write(master, view[offset:])
            except BlockingIOError:
                continue
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EINTR):
                    continue
                raise OutputError(f"pty write failed: {exc}") from exc
            offset += written
        self._blocked_since = None

    def _warn_blocked(self) -> None:
        now = self.clock()
        if now - self._last_blocked_warn < 5.0:
            return
        self._last_blocked_warn = now
        blocked = now - (self._blocked_since or now)
        self.log.warning(
            "output pty %s has been blocked for %.1fs -- no consumer has it open?",
            self.cfg.port, blocked,
        )

    def close(self) -> None:
        master, self._master = self._master, None
        if master is not None:
            try:
                os.close(master)
            except OSError:
                pass
        symlink, self._symlink = self._symlink, None
        if symlink is not None and os.path.islink(symlink):
            try:
                if os.readlink(symlink).startswith("/dev/pts/"):
                    os.unlink(symlink)
            except OSError:
                pass
