# Version: 2026-12-11 - Enhetstester för ConfigFlow, OptionsFlow och max händelser per kalender
"""Enhetstester för Task 4: nyinstallation, TV-byte, kalenderfärger, namnsdag och teman."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.frame_art_calendar.const import (
    CONF_CAL_COLOR,
    CONF_CAL_LABEL,
    CONF_CAL_MAX_EVENTS,
    CONF_CAL_SHOW_IN_LEGEND,
    CONF_CALENDAR_CONFIGS,
    CONF_CALENDARS,
    CONF_COST_TODAY_ENTITY,
    CONF_COST_TODAY_LABEL,
    CONF_ENERGY_MONTH_ENTITY,
    CONF_ENERGY_MONTH_LABEL,
    CONF_ENERGY_TODAY_ENTITY,
    CONF_ENERGY_TODAY_LABEL,
    CONF_FONT_SCALE,
    CONF_HOST,
    CONF_HOUSE_POWER_ENTITY,
    CONF_HOUSE_POWER_LABEL,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_INDOOR_TEMP_LABEL,
    CONF_MAC_ADDRESS,
    CONF_MATTE,
    CONF_MAX_EVENTS_PER_DAY,
    CONF_NAME,
    CONF_NAMEDAY_ENTITY,
    CONF_OUTDOOR_TEMP_ENTITY,
    CONF_OUTDOOR_TEMP_LABEL,
    CONF_PORT,
    CONF_REFRESH_INTERVAL,
    CONF_RESOLUTION,
    CONF_SEASONAL_SANTA,
    CONF_SHOW_WEEK_NUMBERS,
    CONF_SPOT_PRICE_ENTITY,
    CONF_SPOT_PRICE_LABEL,
    CONF_THEME,
    CONF_TV_MEDIA_PLAYER,
    CONF_WEATHER_ENTITY,
    DOMAIN,
    FONT_SCALE_LARGE,
    RESOLUTION_4K,
    RESOLUTION_FHD,
    SANTA_MODE_ALWAYS,
    SCANDINAVIAN_PALETTE,
    THEME_CHARCOAL_CANVAS,
    THEME_WARM_SAND,
)
from custom_components.frame_art_calendar.tv_client import (
    FrameArtCannotConnectError,
    FrameArtNotSupportedError,
    FrameArtPairingRejectedError,
)


async def test_config_flow_user_success_and_pairing_errors(
    hass: HomeAssistant,
) -> None:
    """Verifierar nyinstallation samt felnycklar vid parning och dubblett-TV."""
    hass.states.async_set("media_player.koket_tv", "on")

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    user_payload = {
        CONF_NAME: "Väggkalender Köket",
        CONF_HOST: "192.168.1.124",
        CONF_PORT: 8002,
        CONF_RESOLUTION: RESOLUTION_FHD,
        CONF_THEME: THEME_WARM_SAND,
        CONF_MAC_ADDRESS: "AA:BB:CC:DD:EE:FF",
        CONF_TV_MEDIA_PLAYER: "media_player.koket_tv",
    }

    # 1. Nätverksfel -> cannot_connect
    with patch(
        "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
        AsyncMock(side_effect=FrameArtCannotConnectError("offline")),
    ):
        res_err1 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_payload,
        )
    assert res_err1["type"] is FlowResultType.FORM
    assert res_err1["errors"] == {"base": "cannot_connect"}

    # 2. Nekad parning -> pairing_rejected
    with patch(
        "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
        AsyncMock(side_effect=FrameArtPairingRejectedError("denied")),
    ):
        res_err2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_payload,
        )
    assert res_err2["type"] is FlowResultType.FORM
    assert res_err2["errors"] == {"base": "pairing_rejected"}

    # 3. Ej The Frame-TV -> art_mode_not_supported
    with patch(
        "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
        AsyncMock(side_effect=FrameArtNotSupportedError("no art")),
    ):
        res_err3 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_payload,
        )
    assert res_err3["type"] is FlowResultType.FORM
    assert res_err3["errors"] == {"base": "art_mode_not_supported"}

    # 4. Lyckad parning -> skapar ConfigEntry (mocka async_setup_entry så ingen riktig socket öppnas)
    with (
        patch(
            "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
            AsyncMock(return_value="TOKEN_OK"),
        ),
        patch(
            "custom_components.frame_art_calendar.async_setup_entry",
            AsyncMock(return_value=True),
        ) as mock_setup,
    ):
        res_ok = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_payload,
        )
        await hass.async_block_till_done()
    assert res_ok["type"] is FlowResultType.CREATE_ENTRY
    assert res_ok["title"] == "Väggkalender Köket"
    assert res_ok["data"][CONF_HOST] == "192.168.1.124"
    assert res_ok["data"][CONF_RESOLUTION] == RESOLUTION_FHD
    assert res_ok["data"][CONF_THEME] == THEME_WARM_SAND
    assert len(mock_setup.mock_calls) == 1

    # 5. Försök lägga till samma IP igen -> already_configured
    dup_init = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    res_dup = await hass.config_entries.flow.async_configure(
        dup_init["flow_id"],
        user_payload,
    )
    assert res_dup["type"] is FlowResultType.FORM
    assert res_dup["errors"] == {"base": "already_configured"}


async def test_options_flow_tv_switch_and_collision_protection(
    hass: HomeAssistant,
) -> None:
    """Verifierar byte av mål-TV och upplösning i tv_settings utan att tappa andra val."""
    entry_kitchen = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_124",
        title="Väggkalender Köket",
        data={
            CONF_NAME: "Väggkalender Köket",
            CONF_HOST: "192.168.1.124",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_FHD,
        },
        options={CONF_THEME: THEME_CHARCOAL_CANVAS},
    )
    entry_kitchen.add_to_hass(hass)

    entry_other = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192_168_1_200",
        title="Väggkalender Sovrum",
        data={
            CONF_NAME: "Väggkalender Sovrum",
            CONF_HOST: "192.168.1.200",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_4K,
        },
    )
    entry_other.add_to_hass(hass)

    menu = await hass.config_entries.options.async_init(entry_kitchen.entry_id)
    assert menu["type"] is FlowResultType.MENU
    assert "tv_settings" in menu["menu_options"]

    tv_form = await hass.config_entries.options.async_configure(
        menu["flow_id"],
        {"next_step_id": "tv_settings"},
    )
    assert tv_form["type"] is FlowResultType.FORM

    # Krock med en annan befintlig TV-instans ska nekas
    collision_res = await hass.config_entries.options.async_configure(
        tv_form["flow_id"],
        {
            CONF_HOST: "192.168.1.200",
            CONF_PORT: 8002,
            CONF_RESOLUTION: RESOLUTION_4K,
            CONF_MATTE: "none",
        },
    )
    assert collision_res["type"] is FlowResultType.FORM
    assert collision_res["errors"] == {"base": "already_configured"}

    # Parningsfel vid byte till ny IP
    with patch(
        "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
        AsyncMock(side_effect=FrameArtCannotConnectError("timeout")),
    ):
        fail_switch = await hass.config_entries.options.async_configure(
            tv_form["flow_id"],
            {
                CONF_HOST: "192.168.1.150",
                CONF_PORT: 8002,
                CONF_RESOLUTION: RESOLUTION_4K,
                CONF_MATTE: "modern_warm",
            },
        )
    assert fail_switch["type"] is FlowResultType.FORM
    assert fail_switch["errors"] == {"base": "cannot_connect"}

    # Lyckat byte till 55" 4K-TV på 192.168.1.150 – tema i options ska bevaras!
    with patch(
        "custom_components.frame_art_calendar.config_flow.async_validate_tv_connection",
        AsyncMock(return_value="NEW_TV_TOKEN"),
    ):
        ok_switch = await hass.config_entries.options.async_configure(
            tv_form["flow_id"],
            {
                CONF_HOST: "192.168.1.150",
                CONF_PORT: 8002,
                CONF_RESOLUTION: RESOLUTION_4K,
                CONF_MATTE: "modern_warm",
            },
        )
    assert ok_switch["type"] is FlowResultType.CREATE_ENTRY
    assert entry_kitchen.unique_id == "192_168_1_150"
    assert entry_kitchen.options[CONF_HOST] == "192.168.1.150"
    assert entry_kitchen.options[CONF_RESOLUTION] == RESOLUTION_4K
    assert entry_kitchen.options[CONF_MATTE] == "modern_warm"
    assert entry_kitchen.options[CONF_THEME] == THEME_CHARCOAL_CANVAS


async def test_options_flow_calendars_sensors_and_appearance(
    hass: HomeAssistant,
) -> None:
    """Verifierar 2-stegs kalenderflöde, namnsdags-/sensorval samt utseendeinställningar."""
    hass.states.async_set(
        "calendar.alexander",
        "off",
        {"friendly_name": "Kalender Alexander"},
    )
    hass.states.async_set(
        "calendar.svenska_helgdagar",
        "off",
        {"friendly_name": "Svenska helgdagar"},
    )
    hass.states.async_set(
        "calendar.namnsdagar",
        "off",
        {"friendly_name": "Namnsdagar"},
    )
    hass.states.async_set("sensor.utetemp", "4.2")
    hass.states.async_set("sensor.innetemp", "21.4")
    hass.states.async_set("sensor.hus_effekt", "2430")
    hass.states.async_set("sensor.elpris", "84")
    hass.states.async_set("sensor.kopt_idag", "18.4")
    hass.states.async_set("sensor.kostnad_idag", "34.50")
    hass.states.async_set("sensor.kopt_manad", "412.6")
    hass.states.async_set("weather.hem", "sunny")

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
    )
    entry.add_to_hass(hass)

    # --- Menyval 2: Kalendrar & Färgsättning ---
    menu1 = await hass.config_entries.options.async_init(entry.entry_id)
    cal_step = await hass.config_entries.options.async_configure(
        menu1["flow_id"],
        {"next_step_id": "calendars"},
    )
    detail1 = await hass.config_entries.options.async_configure(
        cal_step["flow_id"],
        {
            CONF_CALENDARS: [
                "calendar.alexander",
                "calendar.svenska_helgdagar",
            ]
        },
    )
    assert detail1["type"] is FlowResultType.FORM
    assert detail1["step_id"] == "calendar_detail"
    assert detail1["last_step"] is False

    # Kalender 1: Alexander med RGB-lista från ColorRGBSelector
    detail2 = await hass.config_entries.options.async_configure(
        detail1["flow_id"],
        {
            CONF_CAL_LABEL: "Alexander",
            CONF_CAL_COLOR: [95, 133, 117],
            CONF_CAL_SHOW_IN_LEGEND: True,
        },
    )
    assert detail2["type"] is FlowResultType.FORM
    assert detail2["step_id"] == "calendar_detail"
    assert detail2["last_step"] is True

    # Kalender 2: Helgdagar dold från familjeförklaringen
    cal_done = await hass.config_entries.options.async_configure(
        detail2["flow_id"],
        {
            CONF_CAL_LABEL: "Helgdagar",
            CONF_CAL_COLOR: [184, 74, 57],
            CONF_CAL_SHOW_IN_LEGEND: False,
            CONF_CAL_MAX_EVENTS: 5,
        },
    )
    assert cal_done["type"] is FlowResultType.CREATE_ENTRY
    saved_cals = entry.options[CONF_CALENDAR_CONFIGS]
    assert saved_cals["calendar.alexander"] == {
        CONF_CAL_LABEL: "Alexander",
        CONF_CAL_COLOR: "#5F8575",
        CONF_CAL_SHOW_IN_LEGEND: True,
        # Inget eget värde angivet -> standard 2 händelser per dag
        CONF_CAL_MAX_EVENTS: 2,
    }
    assert saved_cals["calendar.svenska_helgdagar"] == {
        CONF_CAL_LABEL: "Helgdagar",
        CONF_CAL_COLOR: SCANDINAVIAN_PALETTE[7],
        CONF_CAL_SHOW_IN_LEGEND: False,
        CONF_CAL_MAX_EVENTS: 5,
    }

    # --- Menyval 3: Klimat, väder & namnsdagar ---
    menu2 = await hass.config_entries.options.async_init(entry.entry_id)
    sens_step = await hass.config_entries.options.async_configure(
        menu2["flow_id"],
        {"next_step_id": "sensors"},
    )
    sens_done = await hass.config_entries.options.async_configure(
        sens_step["flow_id"],
        {
            CONF_NAMEDAY_ENTITY: "calendar.namnsdagar",
            CONF_OUTDOOR_TEMP_ENTITY: "sensor.utetemp",
            CONF_OUTDOOR_TEMP_LABEL: "Ute",
            CONF_WEATHER_ENTITY: "weather.hem",
            CONF_INDOOR_TEMP_ENTITY: "sensor.innetemp",
            CONF_INDOOR_TEMP_LABEL: "Inne",
        },
    )
    assert sens_done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_NAMEDAY_ENTITY] == "calendar.namnsdagar"
    assert entry.options[CONF_OUTDOOR_TEMP_ENTITY] == "sensor.utetemp"

    # Verifiera att fältet för namnsdagskalender även kan rensas (valfritt fält)
    menu2b = await hass.config_entries.options.async_init(entry.entry_id)
    sens_step_b = await hass.config_entries.options.async_configure(
        menu2b["flow_id"],
        {"next_step_id": "sensors"},
    )
    await hass.config_entries.options.async_configure(
        sens_step_b["flow_id"],
        {
            CONF_OUTDOOR_TEMP_LABEL: "Ute",
            CONF_INDOOR_TEMP_LABEL: "Inne",
        },
    )
    assert entry.options[CONF_NAMEDAY_ENTITY] is None

    # Öppna sensors igen med explicit None sparat (verifierar has_explicit_empty-grenen)
    menu2c = await hass.config_entries.options.async_init(entry.entry_id)
    sens_step_c = await hass.config_entries.options.async_configure(
        menu2c["flow_id"],
        {"next_step_id": "sensors"},
    )
    assert sens_step_c["type"] is FlowResultType.FORM

    # --- Menyval 4: Elförbrukning, elpris & kostnad ---
    menu_energy = await hass.config_entries.options.async_init(entry.entry_id)
    energy_step = await hass.config_entries.options.async_configure(
        menu_energy["flow_id"],
        {"next_step_id": "energy"},
    )
    energy_done = await hass.config_entries.options.async_configure(
        energy_step["flow_id"],
        {
            CONF_HOUSE_POWER_ENTITY: "sensor.hus_effekt",
            CONF_HOUSE_POWER_LABEL: "Effekt",
            CONF_SPOT_PRICE_ENTITY: "sensor.elpris",
            CONF_SPOT_PRICE_LABEL: "Spotpris",
            CONF_ENERGY_TODAY_ENTITY: "sensor.kopt_idag",
            CONF_ENERGY_TODAY_LABEL: "Köpt el idag",
            CONF_COST_TODAY_ENTITY: "sensor.kostnad_idag",
            CONF_COST_TODAY_LABEL: "Kostnad idag",
            CONF_ENERGY_MONTH_ENTITY: "sensor.kopt_manad",
            CONF_ENERGY_MONTH_LABEL: "Köpt månad",
        },
    )
    assert energy_done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_HOUSE_POWER_ENTITY] == "sensor.hus_effekt"
    assert entry.options[CONF_SPOT_PRICE_LABEL] == "Spotpris"
    assert entry.options[CONF_ENERGY_TODAY_ENTITY] == "sensor.kopt_idag"
    assert entry.options[CONF_ENERGY_TODAY_LABEL] == "Köpt el idag"
    assert entry.options[CONF_COST_TODAY_ENTITY] == "sensor.kostnad_idag"
    assert entry.options[CONF_COST_TODAY_LABEL] == "Kostnad idag"
    assert entry.options[CONF_ENERGY_MONTH_ENTITY] == "sensor.kopt_manad"
    assert entry.options[CONF_ENERGY_MONTH_LABEL] == "Köpt månad"

    # --- Menyval 4: Grafisk stil & Uppdateringsintervall ---
    # Simulera ett gammalt sparat globalt värde som ska rensas vid nästa sparning
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_MAX_EVENTS_PER_DAY: 6}
    )
    menu3 = await hass.config_entries.options.async_init(entry.entry_id)
    app_step = await hass.config_entries.options.async_configure(
        menu3["flow_id"],
        {"next_step_id": "appearance"},
    )
    app_done = await hass.config_entries.options.async_configure(
        app_step["flow_id"],
        {
            CONF_THEME: THEME_CHARCOAL_CANVAS,
            CONF_FONT_SCALE: FONT_SCALE_LARGE,
            CONF_REFRESH_INTERVAL: 10,
            CONF_SHOW_WEEK_NUMBERS: False,
            CONF_SEASONAL_SANTA: SANTA_MODE_ALWAYS,
        },
    )
    assert app_done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_THEME] == THEME_CHARCOAL_CANVAS
    assert entry.options[CONF_FONT_SCALE] == FONT_SCALE_LARGE
    assert entry.options[CONF_REFRESH_INTERVAL] == 10
    assert entry.options[CONF_SHOW_WEEK_NUMBERS] is False
    # Den utfasade globala nyckeln ska ha rensats bort
    assert CONF_MAX_EVENTS_PER_DAY not in entry.options
    # Appearance-formuläret ska inte längre innehålla det globala fältet
    assert CONF_MAX_EVENTS_PER_DAY not in app_step["data_schema"].schema
    assert entry.options[CONF_SEASONAL_SANTA] == SANTA_MODE_ALWAYS

    # Verifiera även tömning av kalenderlistan
    menu4 = await hass.config_entries.options.async_init(entry.entry_id)
    cal_clear = await hass.config_entries.options.async_configure(
        menu4["flow_id"],
        {"next_step_id": "calendars"},
    )
    clear_done = await hass.config_entries.options.async_configure(
        cal_clear["flow_id"],
        {CONF_CALENDARS: []},
    )
    assert clear_done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_CALENDARS] == []
