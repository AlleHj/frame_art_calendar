# Version: 2026-12-09 - Gemensamma pytest-fixturer, miljödetektering och deprecationsvakt
"""Gemensam pytest-konfiguration och kvalitetsvakter för Väggkalender."""

from __future__ import annotations

import importlib.util
import logging
from collections.abc import Generator

import pytest

# Stöd både HA Core Dev Container (pytest_homeassistant) och CI (pytest_homeassistant_custom_component)
if importlib.util.find_spec("pytest_homeassistant_custom_component") is not None:
    pytest_plugins = ["pytest_homeassistant_custom_component"]
elif importlib.util.find_spec("pytest_homeassistant") is not None:
    pytest_plugins = ["pytest_homeassistant"]


def pytest_configure(config: pytest.Config) -> None:
    """Registrerar riktade varningsfilter för externa tredjepartspaket och markörer."""
    config.addinivalue_line(
        "markers",
        "allow_error_logs: Tillåter förväntade ERROR-loggar i specifika felvägstester.",
    )
    # Riktade filter mot känt brus internt i tredjepartsbibliotek i site-packages
    config.addinivalue_line(
        "filterwarnings",
        "ignore::DeprecationWarning:homeassistant\\..*",
    )
    config.addinivalue_line(
        "filterwarnings",
        "ignore::DeprecationWarning:pytest_homeassistant_custom_component\\..*",
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request: pytest.FixtureRequest) -> Generator[None]:
    """Aktiverar custom_components automatiskt när Home Assistant-fixturen används."""
    if "hass" in request.fixturenames:
        with pytest.MonkeyPatch.context():
            try:
                request.getfixturevalue("enable_custom_integrations")
            except pytest.FixtureLookupError:
                pass
    yield


@pytest.fixture(autouse=True)
def fail_on_deprecations_and_unexpected_errors(
    request: pytest.FixtureRequest,
    caplog: pytest.LogCaptureFixture,
) -> Generator[None]:
    """Underkänner testet om Home Assistant loggar utfasningsvarningar eller oväntade fel."""
    yield

    allow_errors = request.node.get_closest_marker("allow_error_logs") is not None

    for phase in ("setup", "call", "teardown"):
        for record in caplog.get_records(phase):
            message = record.getMessage()
            lowered = message.lower()

            if "detected that custom integration" in lowered:
                pytest.fail(
                    f"Home Assistant detekterade otillåtet anrop i custom integration: {message}"
                )
            if "frame_art_calendar" in lowered and "deprecated" in lowered:
                pytest.fail(
                    f"Utfasningsvarning kopplad till frame_art_calendar loggades: {message}"
                )
            if (
                not allow_errors
                and record.levelno >= logging.ERROR
                and record.name.startswith("custom_components.frame_art_calendar")
            ):
                pytest.fail(
                    f"Oväntad ERROR-logg från komponenten: {record.name}: {message}"
                )
