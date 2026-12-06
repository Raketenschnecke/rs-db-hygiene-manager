"""Gemeinsame Fixtures für die Tests der Integration (laufen nur unter Linux)."""
import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable(recorder_mock, enable_custom_integrations):
    """Recorder (Abhängigkeit laut Manifest) und custom_components für jeden Test aktivieren."""
    yield
