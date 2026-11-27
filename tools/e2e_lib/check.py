"""Small assertion/reporting helper."""

from __future__ import annotations

from .constants import PASS
from .constants import FAIL

class Check:
    def __init__(self) -> None:
        self.failures = 0
        self.total = 0

    def that(self, condition: bool, label: str, detail: str = "") -> bool:
        self.total += 1
        if condition:
            print(f"  {PASS}  {label}")
        else:
            self.failures += 1
            print(f"  {FAIL}  {label}" + (f" -- {detail}" if detail else ""))
        return condition
