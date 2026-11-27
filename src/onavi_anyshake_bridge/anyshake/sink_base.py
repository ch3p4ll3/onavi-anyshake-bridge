"""Common interface for output sinks."""

from __future__ import annotations

class _Sink:
    """Common interface: open() / write() / close()."""

    description = "output"

    def open(self) -> None:
        raise NotImplementedError

    def write(self, data: bytes) -> bool | None:
        """Write one packet; ``False`` means it was produced but not delivered."""
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError
