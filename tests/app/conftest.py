"""App-Tests brauchen weder Recorder noch Home Assistant."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "rs_db_hygiene" / "app"))


@pytest.fixture(autouse=True)
def auto_enable() -> None:
    """Ersetzt die gleichnamige Fixture aus tests/conftest.py."""
