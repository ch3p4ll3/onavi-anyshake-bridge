"""Pytest fixtures."""

from __future__ import annotations

import pytest

from helpers import FakeClock, make_frame  # noqa: F401  (re-exported for tests)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_frame_fixture():
    return make_frame
