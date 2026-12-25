"""App-Tests brauchen weder Recorder noch Home Assistant."""
import pytest


@pytest.fixture(autouse=True)
def auto_enable() -> None:
    """Ersetzt die gleichnamige Fixture aus tests/conftest.py."""
