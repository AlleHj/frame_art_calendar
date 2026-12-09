# Version: 2026-12-09 - Enhetstester för koordinator, SHA-256-hash, namnsdag och livscykel
"""Enhetstester för Task 5: coordinator.py och __init__.py."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.frame_art_calendar.const import (
    ATTR_ENTRY_ID,
    ATTR_FORCE,
    ATTR_FORCE_ART_MODE,
    CONF_CAL_COLOR,
    CONF_CAL_LABEL,
    CONF_CAL_SHOW_IN_LEGEND,
    CONF_CALENDAR_CONFIGS,
    CONF_CALENDARS,
    CONF_COST_TODAY_ENTITY,
    CONF_ENERGY_MONTH_ENTITY,
    CONF_ENERGY_TODAY_ENTITY,
    CONF_HOST,
    CONF_HOUSE_POWER_ENTITY,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_NAME,
    CONF_NAMEDAY_ENTITY,
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_PORT,
    CONF_REFRESH_INTERVAL,
    CONF_RESOLUTION,
    CONF_SPOT_PRICE_ENTITY,
    CONF_TV_MEDIA_PLAYER,
    CONF_WEATHER_ENTITY,
    DOMAIN,
    RESOLUTION_FHD,
    SERVICE_REFRESH,
    STATE_CHANGE_DEBOUNCE_SECONDS,
    STATUS_PAUSED,
    STATUS_SYNCED,
    STATUS_TV_OFFLINE,
)
from tests.test_tv_client import FakeArtClient


def _register_mock_calendar_service(
    hass: HomeAssistant,
    events_by_entity: dict[str, list[dict[str, Any]] | Exception],
) -> None:
    """Registrerar en mockad calendar.get_events-tjänst med return_response-stöd."""

    async def _handle_get_events(call: ServiceCall) -> dict[str, Any]:
        requested = call.data.get("entity_id", [])
        if isinstance(requested, str):
            requested = [requested]
        out: dict[str, Any] = {}
        for ent_id in requested:
            payload = events_by_entity.get(ent_id, [])
            if isinstance(payload, Exception):
                raise payload
            out[ent_id] = {"events": payload}
        return out

    hass.services.async_register(
        "calendar",
        "get_events",
        _handle_get_events,
        supports_response=SupportsResponse.ONLY,
    )


async def test_coordinator_merging_nameday_hash_and_service(
    hass: HomeAssistant,
) -> None:
    """Verifierar dubblettsammanslagning, namnsdagskalender, SHA-256-hash och tjänsten refresh."""
    now = dt_util.now()
    today = dt_util.start_of_local_day(now).date()
    tomorrow = today + timedelta(days=1)

    hass.states.async_set("calendar.alexander", STATE_OFF)
    hass.states.async_set("calendar.lina", STATE_OFF)
    hass.states.async_set("calendar.trasig", STATE_OFF)
    hass.states.async_set("calendar.unavail", STATE_UNAVAILABLE)
    hass.states.async_set("calendar.svenska_helgdagar", STATE_OFF)
    hass.states.async_set("calendar.namnsdagar", STATE_OFF)

    hass.states.async_set(
        "sensor.ute",
        "4.21",
        {"unit_of_measurement": "°C"},
    )
    hass.states.async_set(
        "sensor.inne",
        "21.4",
        {"unit_of_measurement": "°C"},
    )
    hass.states.async_set(
        "sensor.hus_effekt_w",
        "2430",
        {"unit_of_measurement": "W"},
    )
    hass.states.async_set(
        "sensor.elpris",
        "84.2",
        {"unit_of_measurement": "öre/kWh"},
    )
    hass.states.async_set("weather.hem", "partlycloudy")

    shared_start = (
        dt_util.start_of_local_day(now) + timedelta(hours=17, minutes=30)
    ).isoformat()
    shared_end = (dt_util.start_of_local_day(now) + timedelta(hours=19)).isoformat()

    _register_mock_calendar_service(
        hass,
        {
            # Exakt samma aktivitet på både Alexander och Lina -> ska slås ihop!
            "calendar.alexander": [
                {
                    "summary": "Fotbollsträning",
                    "start": shared_start,
                    "end": shared_end,
                    "location": "Björkhallen",
                }
            ],
            "calendar.lina": [
                {
                    "summary": "  fotbollsträning ",
                    "start": shared_start,
                    "end": shared_end,
                }
            ],
            # Trasig kalender kastar HomeAssistantError -> övriga ska ändå fungera!
            "calendar.trasig": HomeAssistantError("Tillfälligt API-fel"),
            "calendar.svenska_helgdagar": [
                {
                    "summary": "Helgdag",
                    "start": tomorrow.isoformat(),
                    "end": (tomorrow + timedelta(days=1)).isoformat(),
                }
            ],
            "calendar.namnsdagar": [
                {
                    "summary": "Anna",
                    "start": today.isoformat(),
                    "end": tomorrow.isoformat(),
                },
                {
                    "summary": "Malin, Malena",
                    "start": tomorrow.isoformat(),
                    "end": (tomorrow + timedelta(days=1)).isoformat(),
                },
            ],
        },
    )

    tv_clients: list[FakeArtClient] = []
    id_counter = 0

    def fake_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        nonlocal id_counter
        id_counter += 1
        inst = FakeArtClient(
            host,
            port,
            token,
            upload_ids=[f"MY_F00{id_counter:02d}"],
        )
        tv_clients.append(inst)
        return inst

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_124",
        title="Väggkalender Köket",
        data={
            CONF_NAME: "Väggkalender Köket",
            CONF_HOST: "192.168.1.124",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={
            CONF_CALENDARS: [
                "calendar.alexander",
                "calendar.lina",
                "calendar.trasig",
                "calendar.unavail",
                "calendar.svenska_helgdagar",
            ],
            CONF_CALENDAR_CONFIGS: {
                "calendar.alexander": {
                    CONF_CAL_LABEL: "Alexander",
                    CONF_CAL_COLOR: "#C86D51",
                    CONF_CAL_SHOW_IN_LEGEND: True,
                },
                "calendar.lina": {
                    CONF_CAL_LABEL: "Lina",
                    CONF_CAL_COLOR: "#5F8575",
                    CONF_CAL_SHOW_IN_LEGEND: True,
                },
                "calendar.svenska_helgdagar": {
                    CONF_CAL_LABEL: "Helgdagar",
                    CONF_CAL_COLOR: "#B84A39",
                    CONF_CAL_SHOW_IN_LEGEND: False,
                },
            },
            CONF_NAMEDAY_ENTITY: "calendar.namnsdagar",
            CONF_OUTDOOR_TEMP_ENTITY: "sensor.ute",
            CONF_INDOOR_TEMP_ENTITY: "sensor.inne",
            CONF_HOUSE_POWER_ENTITY: "sensor.hus_effekt_w",
            CONF_SPOT_PRICE_ENTITY: "sensor.elpris",
            CONF_WEATHER_ENTITY: "weather.hem",
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=fake_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        coordinator = entry.runtime_data.coordinator
        snap1 = coordinator.data
        assert snap1.status == STATUS_SYNCED
        assert snap1.nameday_today == "Anna"
        # Horisontell matris: 1 kort på Alexanders rad + 1 kort på Linas rad + 1 helgdag i dagshuvudet = 3
        assert snap1.event_count == 3
        assert snap1.active_content_id == "MY_F0001"
        assert len(tv_clients) == 1

        # Litet sensorbrus (inkl. +-20 W som rundas till samma 2,4 kW) ger SAMMA HASH (0 nya uploads!)
        hass.states.async_set("sensor.ute", "4.24", {"unit_of_measurement": "°C"})
        hass.states.async_set(
            "sensor.hus_effekt_w",
            "2410",
            {"unit_of_measurement": "W"},
        )
        hass.states.async_set(
            "sensor.elpris",
            "84.4",
            {"unit_of_measurement": "öre/kWh"},
        )
        await coordinator.async_refresh()
        assert coordinator.data.content_hash == snap1.content_hash
        assert len(tv_clients) == 1

        # Verklig temperaturändring ändrar hashen och triggar uppladdning + städning av MY_F0001
        hass.states.async_set("sensor.ute", "5.8", {"unit_of_measurement": "°C"})
        await coordinator.async_refresh()
        assert coordinator.data.content_hash != snap1.content_hash
        assert coordinator.data.active_content_id == "MY_F0002"
        assert len(tv_clients) == 2
        assert tv_clients[1].deleted_batches == [["MY_F0001"]]

        # Tjänsten frame_art_calendar.refresh med force=True kringgår hashen
        await hass.services.async_call(
            DOMAIN,
            SERVICE_REFRESH,
            {
                ATTR_ENTRY_ID: entry.entry_id,
                ATTR_FORCE: True,
                ATTR_FORCE_ART_MODE: False,
            },
            blocking=True,
        )
        assert coordinator.data.active_content_id == "MY_F0003"
        assert len(tv_clients) == 3

        # Pausa autosynk -> status blir paused och bakgrundsändring skickas ej till TV:n
        await coordinator.async_set_auto_sync(False)
        assert coordinator.data.status == STATUS_PAUSED
        hass.states.async_set("sensor.ute", "6.9", {"unit_of_measurement": "°C"})
        await coordinator.async_refresh()
        assert coordinator.data.status == STATUS_PAUSED
        assert coordinator.data.pending_push is True
        assert len(tv_clients) == 3

        # Återaktivera autosynk -> synkar direkt!
        await coordinator.async_set_auto_sync(True)
        await hass.async_block_till_done()
        assert coordinator.data.status == STATUS_SYNCED
        assert len(tv_clients) == 4

        # Avlasta och verifiera att tjänsten tas bort när sista entryn avlastas
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert not hass.services.has_service(DOMAIN, SERVICE_REFRESH)
        await hass.config_entries.async_remove(entry.entry_id)


async def test_subscribed_nameday_calendar_debounce_and_tv_wake(
    hass: HomeAssistant,
) -> None:
    """Verifierar prenumererad namnsdagskalender ('Namnsdag: ...'), SEK/kWh, 45s debounce och TV-väckning."""
    now = dt_util.now()
    today = dt_util.start_of_local_day(now).date()

    nameday_summaries = [
        "Namnsdag: Anna",
        "Namnsdag: Malin, Malena",
        "Namnsdag: Daniel, Daniela",
        "Namnsdag: Alexander, Alexis",
        "Namnsdag: Lucia",
        "(ingen namnsdag)",
        "Namnsdag: Gottfrid",
    ]

    async def handle_get_events(call: ServiceCall) -> dict[str, Any]:
        """Simulerar en ICS-prenumererad namnsdagskalender i Home Assistant."""
        events = []
        for idx, summary in enumerate(nameday_summaries):
            d_start = today + timedelta(days=idx)
            d_end = d_start + timedelta(days=1)
            events.append(
                {
                    "start": d_start.isoformat(),
                    "end": d_end.isoformat(),
                    "summary": summary,
                }
            )
        return {ent_id: {"events": events} for ent_id in call.data["entity_id"]}

    hass.services.async_register(
        "calendar",
        "get_events",
        handle_get_events,
        supports_response=SupportsResponse.ONLY,
    )
    hass.states.async_set("calendar.namnsdagar", "on", {"message": "Namnsdag: Anna"})
    hass.states.async_set(
        "sensor.spot_kr",
        "1.45",
        {"unit_of_measurement": "SEK/kWh"},
    )
    hass.states.async_set(
        "sensor.liten_effekt",
        "650",
        {"unit_of_measurement": "W"},
    )
    hass.states.async_set("sensor.ute", "unavailable")
    hass.states.async_set("media_player.koket_tv", STATE_OFF)

    push_calls: list[FakeArtClient] = []

    def fake_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        inst = FakeArtClient(host, port, token, upload_ids=["MY_F0100", "MY_F0101"])
        push_calls.append(inst)
        return inst

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_124",
        title="Väggkalender Köket",
        data={
            CONF_NAME: "Väggkalender Köket",
            CONF_HOST: "192.168.1.124",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
            CONF_TV_MEDIA_PLAYER: "media_player.koket_tv",
        },
        options={
            # Även om användaren av misstag kryssat i calendar.namnsdagar i båda listorna
            # ska den enbart användas för namnsdagar och aldrig bli en egen personrad!
            CONF_CALENDARS: ["calendar.namnsdagar"],
            CONF_NAMEDAY_ENTITY: "calendar.namnsdagar",
            CONF_OUTDOOR_TEMP_ENTITY: "sensor.ute",
            CONF_HOUSE_POWER_ENTITY: "sensor.liten_effekt",
            CONF_SPOT_PRICE_ENTITY: "sensor.spot_kr",
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=fake_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        coordinator = entry.runtime_data.coordinator
        # TV:ns media_player är off -> bilden renderas i minnet men markeras tv_offline + pending_push
        assert coordinator.data.status == STATUS_TV_OFFLINE
        assert coordinator.data.pending_push is True
        # Prefixet 'Namnsdag: ' har tvättats bort till 'Anna' och event_count från personrader är 0
        assert coordinator.data.nameday_today == "Anna"
        assert coordinator.data.event_count == 0
        assert len(coordinator.data.image_bytes) > 20_000
        assert len(push_calls) == 0

        # När TV:n vaknar (media_player går från off -> on) synkas väntande bild efter 3s!
        hass.states.async_set("media_player.koket_tv", STATE_ON)
        await hass.async_block_till_done()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=4))
        await hass.async_block_till_done()

        assert coordinator.data.status == STATUS_SYNCED
        assert coordinator.data.pending_push is False
        assert len(push_calls) == 1

        # Testa 45s debounce vid snabb följd av sensor-/kalenderuppdateringar
        nameday_summaries[0] = "Namnsdag: Anna, Annie"
        hass.states.async_set("sensor.ute", "-1.2", {"unit_of_measurement": "°C"})
        hass.states.async_set("sensor.ute", "-2.5", {"unit_of_measurement": "°C"})
        await hass.async_block_till_done()
        # Innan 45s har passerat ska ingen ny push ha skett
        assert len(push_calls) == 1

        async_fire_time_changed(
            hass,
            dt_util.utcnow() + timedelta(seconds=STATE_CHANGE_DEBOUNCE_SECONDS + 5),
        )
        await hass.async_block_till_done()
        assert coordinator.data.nameday_today == "Anna, Annie"
        assert len(push_calls) == 2

        # Verifiera även Art Mode-styrning via koordinatorn
        await coordinator.async_set_tv_art_mode(False)
        assert coordinator.art_mode_active is False
        await coordinator.async_set_tv_art_mode(True)
        assert coordinator.art_mode_active is True

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_change_immediately_forces_tv_push_and_rebinds_new_entity(
    hass: HomeAssistant,
) -> None:
    """Verifierar att varje ändring i inställningarna direkt tvingar en TV-push och binder nya entiteter."""
    hass.states.async_set("sensor.hus_effekt_nu", "1800", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.kopt_idag_wh", "750", {"unit_of_measurement": "Wh"})
    hass.states.async_set("sensor.kostnad_sek", "34.5", {"unit_of_measurement": "SEK"})
    hass.states.async_set(
        "sensor.kopt_manad_kwh", "1248.4", {"unit_of_measurement": "kWh"}
    )

    push_calls: list[FakeArtClient] = []
    seq = 0

    def fake_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        nonlocal seq
        seq += 1
        inst = FakeArtClient(host, port, token, upload_ids=[f"MY_OPT{seq:02d}"])
        push_calls.append(inst)
        return inst

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_124",
        title="Väggkalender Köket",
        data={
            CONF_NAME: "Väggkalender Köket",
            CONF_HOST: "192.168.1.124",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={},
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.frame_art_calendar.tv_client._create_art_client",
        side_effect=fake_factory,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert len(push_calls) == 1

        # 1. Även en inställningsändring med oförändrat bildinnehåll (t.ex. intervall) tvingar direkt push!
        hass.config_entries.async_update_entry(
            entry,
            options={CONF_REFRESH_INTERVAL: 5},
        )
        await hass.async_block_till_done()
        assert len(push_calls) == 2
        assert entry.runtime_data.coordinator.update_interval == timedelta(minutes=5)

        # 2. Lägg till nya elsensorer i inställningarna -> skickar bild direkt OCH lyssnar direkt
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_REFRESH_INTERVAL: 5,
                CONF_HOUSE_POWER_ENTITY: "sensor.hus_effekt_nu",
                CONF_ENERGY_TODAY_ENTITY: "sensor.kopt_idag_wh",
                CONF_COST_TODAY_ENTITY: "sensor.kostnad_sek",
                CONF_ENERGY_MONTH_ENTITY: "sensor.kopt_manad_kwh",
            },
        )
        await hass.async_block_till_done()
        assert len(push_calls) == 3

        # När den nytillagda sensorn ändrar värde ska lyssnaren fånga ändringen automatiskt
        hass.states.async_set(
            "sensor.hus_effekt_nu", "3400", {"unit_of_measurement": "W"}
        )
        await hass.async_block_till_done()
        async_fire_time_changed(
            hass,
            dt_util.utcnow() + timedelta(seconds=STATE_CHANGE_DEBOUNCE_SECONDS + 5),
        )
        await hass.async_block_till_done()
        assert len(push_calls) == 4

        assert await hass.config_entries.async_unload(entry.entry_id)
