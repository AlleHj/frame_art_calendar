# Version: 2026-12-11 - Stöd för valfri sorteringsordning av familjerader (A–Ö eller egen ordning) i OptionsFlow
"""Konfigurationsflöde (ConfigFlow) och inställningsflöde (OptionsFlow) för Väggkalender."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    ColorRGBSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CAL_MAX_EVENTS_MAX,
    CAL_MAX_EVENTS_MIN,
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
    CONF_GUEST_MODE_CONTENT_ID,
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
    CONF_SHARED_CALENDAR,
    CONF_SHARED_HIDE_ON_HOLIDAYS,
    CONF_SHARED_LABEL,
    CONF_SHARED_MAX_EVENTS,
    CONF_SHOW_WEEK_NUMBERS,
    CONF_SORT_CALENDARS_ALPHABETICALLY,
    CONF_SPOT_PRICE_CHART_ENTITY,
    CONF_SPOT_PRICE_ENTITY,
    CONF_SPOT_PRICE_LABEL,
    CONF_THEME,
    CONF_TV_MEDIA_PLAYER,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_DAYS,
    DEFAULT_CAL_MAX_EVENTS,
    DEFAULT_COST_TODAY_LABEL,
    DEFAULT_ENERGY_MONTH_LABEL,
    DEFAULT_ENERGY_TODAY_LABEL,
    DEFAULT_FONT_SCALE,
    DEFAULT_HOUSE_POWER_LABEL,
    DEFAULT_INDOOR_LABEL,
    DEFAULT_MATTE,
    DEFAULT_OUTDOOR_LABEL,
    DEFAULT_PORT,
    DEFAULT_REFRESH_INTERVAL,
    DEFAULT_RESOLUTION,
    DEFAULT_SEASONAL_SANTA,
    DEFAULT_SHARED_HIDE_ON_HOLIDAYS,
    DEFAULT_SHARED_LABEL,
    DEFAULT_SHARED_MAX_EVENTS,
    DEFAULT_SHOW_WEEK_NUMBERS,
    DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
    DEFAULT_SPOT_PRICE_LABEL,
    DEFAULT_THEME,
    DEFAULT_WINDOW_DAYS,
    DOMAIN,
    FONT_SCALE_COMPACT,
    FONT_SCALE_LARGE,
    FONT_SCALE_NORMAL,
    MATTE_OPTIONS,
    RESOLUTION_4K,
    RESOLUTION_FHD,
    SANTA_MODE_OPTIONS,
    SCANDINAVIAN_PALETTE,
    THEME_OPTIONS,
    WINDOW_DAYS_OPTIONS,
    hex_to_rgb,
    normalize_max_events,
    normalize_window_days,
    rgb_to_hex,
    slugify_host,
)
from .tv_client import (
    FrameArtCannotConnectError,
    FrameArtNotSupportedError,
    FrameArtPairingRejectedError,
    async_validate_tv_connection,
)


def get_effective_option(
    entry: ConfigEntry,
    key: str,
    default: Any = None,
) -> Any:
    """Hämtar ett konfigurationsvärde med prioritet för entry.options framför entry.data."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


def _is_host_used_by_other_entry(
    hass: HomeAssistant,
    host: str,
    *,
    exclude_entry_id: str | None = None,
) -> bool:
    """Kontrollerar om en annan Väggkalender-instans redan är kopplad till samma TV-host."""
    target_slug = slugify_host(host)
    for existing in hass.config_entries.async_entries(DOMAIN):
        if exclude_entry_id and existing.entry_id == exclude_entry_id:
            continue
        existing_host = str(get_effective_option(existing, CONF_HOST, ""))
        if existing_host and slugify_host(existing_host) == target_slug:
            return True
    return False


def _optional_suggested(
    key: str,
    suggested_value: Any,
) -> vol.Optional:
    """Skapar ett valfritt fält med suggested_value så att användaren även kan rensa fältet."""
    if suggested_value not in (None, ""):
        return vol.Optional(key, description={"suggested_value": suggested_value})
    return vol.Optional(key)


def _derive_default_calendar_label(hass: HomeAssistant, entity_id: str) -> str:
    """Härleder ett rent visningsnamn från kalenderentitetens friendly_name eller objekt-ID."""
    state = hass.states.get(entity_id)
    if state is not None and state.name:
        cleaned = state.name.strip()
        for prefix in ("Kalender ", "Calendar "):
            if cleaned.startswith(prefix) and len(cleaned) > len(prefix):
                cleaned = cleaned[len(prefix) :].strip()
        if cleaned:
            return cleaned
    object_id = entity_id.split(".", 1)[-1]
    return object_id.replace("_", " ").strip().title() or entity_id


def _is_holiday_calendar_id(entity_id: str, label: str) -> bool:
    """Identifierar om en kalender troligen är en helgdagskalender för smart förval."""
    combined = f"{entity_id} {label}".lower()
    return any(
        word in combined
        for word in ("helgdag", "holiday", "röda dagar", "svenska helg")
    )


def _discover_default_nameday_calendar(hass: HomeAssistant) -> str | None:
    """Letar upp en namnsdagskalender (t.ex. calendar.namnsdagar) som smart förval."""
    for state in hass.states.async_all("calendar"):
        combined = f"{state.entity_id} {state.name}".lower()
        if "namnsdag" in combined:
            return state.entity_id

    ent_reg = er.async_get(hass)
    for reg_entry in ent_reg.entities.values():
        if reg_entry.disabled_by is not None or reg_entry.domain != "calendar":
            continue
        combined = f"{reg_entry.entity_id} {reg_entry.original_name or ''}".lower()
        if "namnsdag" in combined:
            return reg_entry.entity_id
    return None


async def _async_pair_and_map_errors(
    hass: HomeAssistant,
    host: str,
    port: int,
    *,
    entry_id: str | None = None,
) -> str | None:
    """Kör parningstest mot Samsung The Frame och returnerar eventuell felnyckel för UI:t."""
    try:
        await async_validate_tv_connection(
            hass,
            host,
            port,
            entry_id=entry_id,
        )
    except FrameArtPairingRejectedError:
        return "pairing_rejected"
    except FrameArtNotSupportedError:
        return "art_mode_not_supported"
    except FrameArtCannotConnectError:
        return "cannot_connect"
    return None


class FrameArtCalendarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Hanterar nyinstallation och parning av en Samsung The Frame-TV för Väggkalender."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> FrameArtCalendarOptionsFlow:
        """Returnerar menybaserat OptionsFlow för en befintlig Väggkalender-instans."""
        del config_entry
        return FrameArtCalendarOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Steg 1: Anslut och para en ny Samsung The Frame-TV."""
        errors: dict[str, str] = {}
        defaults: Mapping[str, Any] = user_input or {}

        if user_input is not None:
            name = str(user_input[CONF_NAME]).strip()
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            resolution = str(user_input.get(CONF_RESOLUTION, DEFAULT_RESOLUTION))
            theme = str(user_input.get(CONF_THEME, DEFAULT_THEME))
            mac_address = str(user_input.get(CONF_MAC_ADDRESS, "")).strip()
            media_player = str(user_input.get(CONF_TV_MEDIA_PLAYER, "")).strip()

            if _is_host_used_by_other_entry(self.hass, host):
                errors["base"] = "already_configured"
            else:
                await self.async_set_unique_id(slugify_host(host))
                self._abort_if_unique_id_configured()

                err_key = await _async_pair_and_map_errors(self.hass, host, port)
                if err_key is not None:
                    errors["base"] = err_key
                else:
                    entry_data: dict[str, Any] = {
                        CONF_NAME: name,
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_RESOLUTION: resolution,
                        CONF_THEME: theme,
                        CONF_MAC_ADDRESS: mac_address,
                        CONF_TV_MEDIA_PLAYER: media_player or None,
                    }
                    return self.async_create_entry(title=name, data=entry_data)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_NAME,
                    default=defaults.get(CONF_NAME, "Väggkalender"),
                ): TextSelector(),
                vol.Required(
                    CONF_HOST,
                    default=defaults.get(CONF_HOST, ""),
                ): TextSelector(),
                vol.Required(
                    CONF_PORT,
                    default=int(defaults.get(CONF_PORT, DEFAULT_PORT)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=65535,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_RESOLUTION,
                    default=defaults.get(CONF_RESOLUTION, DEFAULT_RESOLUTION),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[RESOLUTION_FHD, RESOLUTION_4K],
                        translation_key="resolution",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_THEME,
                    default=defaults.get(CONF_THEME, DEFAULT_THEME),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(THEME_OPTIONS),
                        translation_key="theme",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                _optional_suggested(
                    CONF_MAC_ADDRESS,
                    defaults.get(CONF_MAC_ADDRESS),
                ): TextSelector(),
                _optional_suggested(
                    CONF_TV_MEDIA_PLAYER,
                    defaults.get(CONF_TV_MEDIA_PLAYER),
                ): EntitySelector(EntitySelectorConfig(domain="media_player")),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )


class FrameArtCalendarOptionsFlow(OptionsFlow):
    """Menybaserat inställningsflöde för TV-byte, kalendrar, namnsdag, sensorer och tema."""

    def __init__(self) -> None:
        """Initierar mellanstegstillstånd för 2-stegs kalenderkonfigurering."""
        self._selected_calendars: list[str] = []
        self._calendar_index: int = 0
        self._updated_calendar_configs: dict[str, dict[str, Any]] = {}
        self._sort_alphabetically: bool = DEFAULT_SORT_CALENDARS_ALPHABETICALLY

    def _merged_options(self, updates: Mapping[str, Any]) -> dict[str, Any]:
        """Slår samman nya inställningsvärden med befintliga entry.options.

        Den utfasade globala nyckeln ``max_events_per_day`` rensas bort ofarligt vid
        varje sparning eftersom gränsen numera ställs in per kalender.
        """
        merged = dict(self.config_entry.options)
        merged.pop(CONF_MAX_EVENTS_PER_DAY, None)
        merged.update(updates)
        return merged

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Visar huvudmenyn med fem tydliga konfigurationskategorier."""
        del user_input
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "tv_settings",
                "calendars",
                "shared",
                "sensors",
                "energy",
                "appearance",
            ],
        )

    async def async_step_tv_settings(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 1: Ändra mål-TV (IP-adress), port, skärmupplösning och passepartout."""
        errors: dict[str, str] = {}
        current_host = str(
            get_effective_option(self.config_entry, CONF_HOST, "")
        ).strip()
        current_port = int(
            get_effective_option(self.config_entry, CONF_PORT, DEFAULT_PORT)
        )
        current_res = str(
            get_effective_option(self.config_entry, CONF_RESOLUTION, DEFAULT_RESOLUTION)
        )
        current_matte = str(
            get_effective_option(self.config_entry, CONF_MATTE, DEFAULT_MATTE)
        )
        current_mac = str(
            get_effective_option(self.config_entry, CONF_MAC_ADDRESS, "") or ""
        )
        current_mp = get_effective_option(self.config_entry, CONF_TV_MEDIA_PLAYER)
        current_guest_id = str(
            get_effective_option(self.config_entry, CONF_GUEST_MODE_CONTENT_ID, "")
            or ""
        )

        if user_input is not None:
            new_host = str(user_input[CONF_HOST]).strip()
            new_port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            new_res = str(user_input.get(CONF_RESOLUTION, DEFAULT_RESOLUTION))
            new_matte = str(user_input.get(CONF_MATTE, DEFAULT_MATTE))
            new_mac = str(user_input.get(CONF_MAC_ADDRESS, "")).strip()
            new_mp = str(user_input.get(CONF_TV_MEDIA_PLAYER, "")).strip() or None
            new_guest_id = (
                str(user_input.get(CONF_GUEST_MODE_CONTENT_ID, "")).strip() or None
            )

            host_changed = slugify_host(new_host) != slugify_host(current_host)
            port_changed = new_port != current_port

            if host_changed and _is_host_used_by_other_entry(
                self.hass,
                new_host,
                exclude_entry_id=self.config_entry.entry_id,
            ):
                errors["base"] = "already_configured"
            elif host_changed or port_changed:
                err_key = await _async_pair_and_map_errors(
                    self.hass,
                    new_host,
                    new_port,
                    entry_id=self.config_entry.entry_id,
                )
                if err_key is not None:
                    errors["base"] = err_key

            if not errors:
                if host_changed:
                    # Uppdatera unique_id så den gamla TV:ns IP frigörs för nya instanser
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        unique_id=slugify_host(new_host),
                    )
                updated = self._merged_options(
                    {
                        CONF_HOST: new_host,
                        CONF_PORT: new_port,
                        CONF_RESOLUTION: new_res,
                        CONF_MATTE: new_matte,
                        CONF_MAC_ADDRESS: new_mac,
                        CONF_TV_MEDIA_PLAYER: new_mp,
                        CONF_GUEST_MODE_CONTENT_ID: new_guest_id,
                    }
                )
                return self.async_create_entry(title="", data=updated)

        form_defaults: Mapping[str, Any] = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=form_defaults.get(CONF_HOST, current_host),
                ): TextSelector(),
                vol.Required(
                    CONF_PORT,
                    default=int(form_defaults.get(CONF_PORT, current_port)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=65535,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_RESOLUTION,
                    default=form_defaults.get(CONF_RESOLUTION, current_res),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[RESOLUTION_FHD, RESOLUTION_4K],
                        translation_key="resolution",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_MATTE,
                    default=form_defaults.get(CONF_MATTE, current_matte),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(MATTE_OPTIONS),
                        translation_key="matte",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                _optional_suggested(
                    CONF_MAC_ADDRESS,
                    form_defaults.get(CONF_MAC_ADDRESS, current_mac),
                ): TextSelector(),
                _optional_suggested(
                    CONF_TV_MEDIA_PLAYER,
                    form_defaults.get(CONF_TV_MEDIA_PLAYER, current_mp),
                ): EntitySelector(EntitySelectorConfig(domain="media_player")),
                _optional_suggested(
                    CONF_GUEST_MODE_CONTENT_ID,
                    form_defaults.get(CONF_GUEST_MODE_CONTENT_ID, current_guest_id),
                ): TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="tv_settings",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_calendars(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 2 (Steg 1): Välj vilka calendar.*-entiteter som ska visas."""
        current_cals = list(
            get_effective_option(self.config_entry, CONF_CALENDARS, []) or []
        )
        current_sort = bool(
            get_effective_option(
                self.config_entry,
                CONF_SORT_CALENDARS_ALPHABETICALLY,
                DEFAULT_SORT_CALENDARS_ALPHABETICALLY,
            )
        )

        if user_input is not None:
            raw_selected = user_input.get(CONF_CALENDARS) or []
            self._sort_alphabetically = bool(
                user_input.get(
                    CONF_SORT_CALENDARS_ALPHABETICALLY,
                    current_sort,
                )
            )
            # Behåll ordning men ta bort eventuella dubbletter
            deduped: list[str] = []
            for entity_id in raw_selected:
                cleaned = str(entity_id).strip()
                if cleaned and cleaned not in deduped:
                    deduped.append(cleaned)

            self._selected_calendars = deduped
            self._calendar_index = 0
            self._updated_calendar_configs = {}

            if not self._selected_calendars:
                updated = self._merged_options(
                    {
                        CONF_CALENDARS: [],
                        CONF_CALENDAR_CONFIGS: {},
                        CONF_SORT_CALENDARS_ALPHABETICALLY: self._sort_alphabetically,
                    }
                )
                return self.async_create_entry(title="", data=updated)

            return await self.async_step_calendar_detail()

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_CALENDARS,
                    default=current_cals,
                ): EntitySelector(
                    EntitySelectorConfig(domain="calendar", multiple=True)
                ),
                vol.Required(
                    CONF_SORT_CALENDARS_ALPHABETICALLY,
                    default=current_sort,
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="calendars", data_schema=schema)

    async def async_step_calendar_detail(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 2 (Steg 2): Konfigurera etikett, färg, legend och max händelser per kalender."""
        existing_configs: dict[str, Any] = dict(
            get_effective_option(self.config_entry, CONF_CALENDAR_CONFIGS, {}) or {}
        )
        cal_entity = self._selected_calendars[self._calendar_index]
        saved_cfg: Mapping[str, Any] = existing_configs.get(cal_entity) or {}

        derived_label = _derive_default_calendar_label(self.hass, cal_entity)
        is_holiday = _is_holiday_calendar_id(cal_entity, derived_label)

        default_label = str(saved_cfg.get(CONF_CAL_LABEL) or derived_label)
        palette_default = (
            SCANDINAVIAN_PALETTE[7]
            if is_holiday
            else SCANDINAVIAN_PALETTE[self._calendar_index % len(SCANDINAVIAN_PALETTE)]
        )
        default_hex = str(saved_cfg.get(CONF_CAL_COLOR) or palette_default)
        default_show_legend = bool(
            saved_cfg.get(CONF_CAL_SHOW_IN_LEGEND, not is_holiday)
        )
        # Sparat max antal händelser per dag (defensivt tolkat, annars standard 2)
        default_max_events = normalize_max_events(
            saved_cfg.get(CONF_CAL_MAX_EVENTS),
            DEFAULT_CAL_MAX_EVENTS,
        )

        if user_input is not None:
            chosen_label = (
                str(user_input.get(CONF_CAL_LABEL, "")).strip() or default_label
            )
            raw_color = user_input.get(CONF_CAL_COLOR, default_hex)
            if isinstance(raw_color, (list, tuple)):
                chosen_hex = rgb_to_hex([int(c) for c in raw_color[:3]])
            else:
                chosen_hex = rgb_to_hex(list(hex_to_rgb(str(raw_color))))
            chosen_legend = bool(
                user_input.get(CONF_CAL_SHOW_IN_LEGEND, default_show_legend)
            )
            chosen_max_events = normalize_max_events(
                user_input.get(CONF_CAL_MAX_EVENTS),
                default_max_events,
            )

            self._updated_calendar_configs[cal_entity] = {
                CONF_CAL_LABEL: chosen_label,
                CONF_CAL_COLOR: chosen_hex,
                CONF_CAL_SHOW_IN_LEGEND: chosen_legend,
                CONF_CAL_MAX_EVENTS: chosen_max_events,
            }
            self._calendar_index += 1

            if self._calendar_index >= len(self._selected_calendars):
                updated = self._merged_options(
                    {
                        CONF_CALENDARS: list(self._selected_calendars),
                        CONF_CALENDAR_CONFIGS: dict(self._updated_calendar_configs),
                        CONF_SORT_CALENDARS_ALPHABETICALLY: self._sort_alphabetically,
                    }
                )
                return self.async_create_entry(title="", data=updated)

            return await self.async_step_calendar_detail()

        default_rgb = list(hex_to_rgb(default_hex))
        schema = vol.Schema(
            {
                vol.Required(CONF_CAL_LABEL, default=default_label): TextSelector(),
                vol.Required(CONF_CAL_COLOR, default=default_rgb): ColorRGBSelector(),
                vol.Required(
                    CONF_CAL_SHOW_IN_LEGEND,
                    default=default_show_legend,
                ): BooleanSelector(),
                vol.Required(
                    CONF_CAL_MAX_EVENTS,
                    default=default_max_events,
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=CAL_MAX_EVENTS_MIN,
                        max=CAL_MAX_EVENTS_MAX,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="calendar_detail",
            data_schema=schema,
            description_placeholders={
                "calendar_entity": cal_entity,
                "current_index": str(self._calendar_index + 1),
                "total_count": str(len(self._selected_calendars)),
            },
            last_step=(self._calendar_index == len(self._selected_calendars) - 1),
        )

    async def async_step_shared(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval: Konfigurera den neutrala raden 'Gemensam' längst ner i kalendern."""
        current_cal = get_effective_option(self.config_entry, CONF_SHARED_CALENDAR)
        current_label = str(
            get_effective_option(
                self.config_entry,
                CONF_SHARED_LABEL,
                DEFAULT_SHARED_LABEL,
            )
            or DEFAULT_SHARED_LABEL
        )
        current_max = normalize_max_events(
            get_effective_option(
                self.config_entry,
                CONF_SHARED_MAX_EVENTS,
                DEFAULT_SHARED_MAX_EVENTS,
            ),
            DEFAULT_SHARED_MAX_EVENTS,
        )
        current_hide_holidays = bool(
            get_effective_option(
                self.config_entry,
                CONF_SHARED_HIDE_ON_HOLIDAYS,
                DEFAULT_SHARED_HIDE_ON_HOLIDAYS,
            )
        )

        if user_input is not None:
            raw_cal = user_input.get(CONF_SHARED_CALENDAR)
            cleaned_cal = (
                str(raw_cal).strip()
                if isinstance(raw_cal, str) and raw_cal.strip()
                else None
            )
            cleaned_label = (
                str(user_input.get(CONF_SHARED_LABEL, "")).strip()
                or DEFAULT_SHARED_LABEL
            )
            chosen_max = normalize_max_events(
                user_input.get(CONF_SHARED_MAX_EVENTS),
                DEFAULT_SHARED_MAX_EVENTS,
            )
            hide_holidays = bool(
                user_input.get(
                    CONF_SHARED_HIDE_ON_HOLIDAYS,
                    DEFAULT_SHARED_HIDE_ON_HOLIDAYS,
                )
            )
            updated = self._merged_options(
                {
                    CONF_SHARED_CALENDAR: cleaned_cal,
                    CONF_SHARED_LABEL: cleaned_label,
                    CONF_SHARED_MAX_EVENTS: chosen_max,
                    CONF_SHARED_HIDE_ON_HOLIDAYS: hide_holidays,
                }
            )
            return self.async_create_entry(title="", data=updated)

        schema = vol.Schema(
            {
                _optional_suggested(
                    CONF_SHARED_CALENDAR,
                    current_cal,
                ): EntitySelector(EntitySelectorConfig(domain="calendar")),
                vol.Required(
                    CONF_SHARED_LABEL,
                    default=current_label,
                ): TextSelector(),
                vol.Required(
                    CONF_SHARED_MAX_EVENTS,
                    default=current_max,
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=CAL_MAX_EVENTS_MIN,
                        max=CAL_MAX_EVENTS_MAX,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_SHARED_HIDE_ON_HOLIDAYS,
                    default=current_hide_holidays,
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="shared", data_schema=schema)

    async def async_step_sensors(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 3: Konfigurera namnsdagskalender, klimat (ute/inne) och väderentitet."""
        if user_input is not None:
            updated = self._merged_options(
                {
                    CONF_NAMEDAY_ENTITY: (
                        str(user_input.get(CONF_NAMEDAY_ENTITY, "")).strip() or None
                    ),
                    CONF_OUTDOOR_TEMP_ENTITY: (
                        str(user_input.get(CONF_OUTDOOR_TEMP_ENTITY, "")).strip()
                        or None
                    ),
                    CONF_OUTDOOR_TEMP_LABEL: (
                        str(user_input.get(CONF_OUTDOOR_TEMP_LABEL, "")).strip()
                        or DEFAULT_OUTDOOR_LABEL
                    ),
                    CONF_WEATHER_ENTITY: (
                        str(user_input.get(CONF_WEATHER_ENTITY, "")).strip() or None
                    ),
                    CONF_INDOOR_TEMP_ENTITY: (
                        str(user_input.get(CONF_INDOOR_TEMP_ENTITY, "")).strip() or None
                    ),
                    CONF_INDOOR_TEMP_LABEL: (
                        str(user_input.get(CONF_INDOOR_TEMP_LABEL, "")).strip()
                        or DEFAULT_INDOOR_LABEL
                    ),
                }
            )
            return self.async_create_entry(title="", data=updated)

        saved_nameday = get_effective_option(self.config_entry, CONF_NAMEDAY_ENTITY)
        has_explicit_empty = (
            CONF_NAMEDAY_ENTITY in self.config_entry.options
            or CONF_NAMEDAY_ENTITY in self.config_entry.data
        ) and saved_nameday is None
        if isinstance(saved_nameday, str) and saved_nameday.startswith("calendar."):
            suggested_nameday: str | None = saved_nameday
        elif has_explicit_empty:
            suggested_nameday = None
        else:
            suggested_nameday = _discover_default_nameday_calendar(self.hass)

        schema = vol.Schema(
            {
                _optional_suggested(
                    CONF_NAMEDAY_ENTITY,
                    suggested_nameday,
                ): EntitySelector(EntitySelectorConfig(domain="calendar")),
                _optional_suggested(
                    CONF_OUTDOOR_TEMP_ENTITY,
                    get_effective_option(self.config_entry, CONF_OUTDOOR_TEMP_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_OUTDOOR_TEMP_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_OUTDOOR_TEMP_LABEL,
                            DEFAULT_OUTDOOR_LABEL,
                        )
                    ),
                ): TextSelector(),
                _optional_suggested(
                    CONF_WEATHER_ENTITY,
                    get_effective_option(self.config_entry, CONF_WEATHER_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="weather")),
                _optional_suggested(
                    CONF_INDOOR_TEMP_ENTITY,
                    get_effective_option(self.config_entry, CONF_INDOOR_TEMP_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_INDOOR_TEMP_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_INDOOR_TEMP_LABEL,
                            DEFAULT_INDOOR_LABEL,
                        )
                    ),
                ): TextSelector(),
            }
        )
        return self.async_show_form(step_id="sensors", data_schema=schema)

    async def async_step_energy(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 4: Konfigurera husets effekt (kW), elpris samt köpt el & kostnad."""
        if user_input is not None:
            updated = self._merged_options(
                {
                    CONF_HOUSE_POWER_ENTITY: (
                        str(user_input.get(CONF_HOUSE_POWER_ENTITY, "")).strip() or None
                    ),
                    CONF_HOUSE_POWER_LABEL: (
                        str(user_input.get(CONF_HOUSE_POWER_LABEL, "")).strip()
                        or DEFAULT_HOUSE_POWER_LABEL
                    ),
                    CONF_SPOT_PRICE_ENTITY: (
                        str(user_input.get(CONF_SPOT_PRICE_ENTITY, "")).strip() or None
                    ),
                    CONF_SPOT_PRICE_LABEL: (
                        str(user_input.get(CONF_SPOT_PRICE_LABEL, "")).strip()
                        or DEFAULT_SPOT_PRICE_LABEL
                    ),
                    CONF_SPOT_PRICE_CHART_ENTITY: (
                        str(user_input.get(CONF_SPOT_PRICE_CHART_ENTITY, "")).strip()
                        or None
                    ),
                    CONF_ENERGY_TODAY_ENTITY: (
                        str(user_input.get(CONF_ENERGY_TODAY_ENTITY, "")).strip()
                        or None
                    ),
                    CONF_ENERGY_TODAY_LABEL: (
                        str(user_input.get(CONF_ENERGY_TODAY_LABEL, "")).strip()
                        or DEFAULT_ENERGY_TODAY_LABEL
                    ),
                    CONF_COST_TODAY_ENTITY: (
                        str(user_input.get(CONF_COST_TODAY_ENTITY, "")).strip() or None
                    ),
                    CONF_COST_TODAY_LABEL: (
                        str(user_input.get(CONF_COST_TODAY_LABEL, "")).strip()
                        or DEFAULT_COST_TODAY_LABEL
                    ),
                    CONF_ENERGY_MONTH_ENTITY: (
                        str(user_input.get(CONF_ENERGY_MONTH_ENTITY, "")).strip()
                        or None
                    ),
                    CONF_ENERGY_MONTH_LABEL: (
                        str(user_input.get(CONF_ENERGY_MONTH_LABEL, "")).strip()
                        or DEFAULT_ENERGY_MONTH_LABEL
                    ),
                }
            )
            return self.async_create_entry(title="", data=updated)

        schema = vol.Schema(
            {
                _optional_suggested(
                    CONF_HOUSE_POWER_ENTITY,
                    get_effective_option(self.config_entry, CONF_HOUSE_POWER_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_HOUSE_POWER_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_HOUSE_POWER_LABEL,
                            DEFAULT_HOUSE_POWER_LABEL,
                        )
                    ),
                ): TextSelector(),
                _optional_suggested(
                    CONF_SPOT_PRICE_ENTITY,
                    get_effective_option(self.config_entry, CONF_SPOT_PRICE_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_SPOT_PRICE_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_SPOT_PRICE_LABEL,
                            DEFAULT_SPOT_PRICE_LABEL,
                        )
                    ),
                ): TextSelector(),
                _optional_suggested(
                    CONF_SPOT_PRICE_CHART_ENTITY,
                    get_effective_option(
                        self.config_entry, CONF_SPOT_PRICE_CHART_ENTITY
                    ),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                _optional_suggested(
                    CONF_ENERGY_TODAY_ENTITY,
                    get_effective_option(self.config_entry, CONF_ENERGY_TODAY_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_ENERGY_TODAY_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_ENERGY_TODAY_LABEL,
                            DEFAULT_ENERGY_TODAY_LABEL,
                        )
                    ),
                ): TextSelector(),
                _optional_suggested(
                    CONF_COST_TODAY_ENTITY,
                    get_effective_option(self.config_entry, CONF_COST_TODAY_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_COST_TODAY_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_COST_TODAY_LABEL,
                            DEFAULT_COST_TODAY_LABEL,
                        )
                    ),
                ): TextSelector(),
                _optional_suggested(
                    CONF_ENERGY_MONTH_ENTITY,
                    get_effective_option(self.config_entry, CONF_ENERGY_MONTH_ENTITY),
                ): EntitySelector(EntitySelectorConfig(domain="sensor")),
                vol.Required(
                    CONF_ENERGY_MONTH_LABEL,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_ENERGY_MONTH_LABEL,
                            DEFAULT_ENERGY_MONTH_LABEL,
                        )
                    ),
                ): TextSelector(),
            }
        )
        return self.async_show_form(step_id="energy", data_schema=schema)

    async def async_step_appearance(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Menyval 4: Konfigurera konsttema, textskala, veckonummer och intervall."""
        if user_input is not None:
            updated = self._merged_options(
                {
                    CONF_THEME: str(user_input.get(CONF_THEME, DEFAULT_THEME)),
                    CONF_FONT_SCALE: str(
                        user_input.get(CONF_FONT_SCALE, DEFAULT_FONT_SCALE)
                    ),
                    CONF_REFRESH_INTERVAL: int(
                        user_input.get(CONF_REFRESH_INTERVAL, DEFAULT_REFRESH_INTERVAL)
                    ),
                    CONF_SHOW_WEEK_NUMBERS: bool(
                        user_input.get(
                            CONF_SHOW_WEEK_NUMBERS,
                            DEFAULT_SHOW_WEEK_NUMBERS,
                        )
                    ),
                    CONF_WINDOW_DAYS: normalize_window_days(
                        user_input.get(CONF_WINDOW_DAYS, DEFAULT_WINDOW_DAYS)
                    ),
                    CONF_SEASONAL_SANTA: str(
                        user_input.get(
                            CONF_SEASONAL_SANTA,
                            DEFAULT_SEASONAL_SANTA,
                        )
                    ),
                }
            )
            return self.async_create_entry(title="", data=updated)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_THEME,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_THEME,
                            DEFAULT_THEME,
                        )
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(THEME_OPTIONS),
                        translation_key="theme",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_FONT_SCALE,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_FONT_SCALE,
                            DEFAULT_FONT_SCALE,
                        )
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            FONT_SCALE_COMPACT,
                            FONT_SCALE_NORMAL,
                            FONT_SCALE_LARGE,
                        ],
                        translation_key="font_scale",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_WINDOW_DAYS,
                    default=str(
                        normalize_window_days(
                            get_effective_option(
                                self.config_entry,
                                CONF_WINDOW_DAYS,
                                DEFAULT_WINDOW_DAYS,
                            )
                        )
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(WINDOW_DAYS_OPTIONS),
                        translation_key="window_days",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_REFRESH_INTERVAL,
                    default=int(
                        get_effective_option(
                            self.config_entry,
                            CONF_REFRESH_INTERVAL,
                            DEFAULT_REFRESH_INTERVAL,
                        )
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=120,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_SHOW_WEEK_NUMBERS,
                    default=bool(
                        get_effective_option(
                            self.config_entry,
                            CONF_SHOW_WEEK_NUMBERS,
                            DEFAULT_SHOW_WEEK_NUMBERS,
                        )
                    ),
                ): BooleanSelector(),
                vol.Required(
                    CONF_SEASONAL_SANTA,
                    default=str(
                        get_effective_option(
                            self.config_entry,
                            CONF_SEASONAL_SANTA,
                            DEFAULT_SEASONAL_SANTA,
                        )
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(SANTA_MODE_OPTIONS),
                        translation_key="seasonal_santa",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="appearance", data_schema=schema)
