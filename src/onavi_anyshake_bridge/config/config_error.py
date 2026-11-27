"""The single exception type raised for configuration problems."""

from __future__ import annotations

class ConfigError(Exception):
    """Raised for any configuration problem, with a user-facing message.

    Messages name the offending key and state what was expected, e.g.::

        config error: sample_rate: expected an integer, got 'fast' (str)
    """
