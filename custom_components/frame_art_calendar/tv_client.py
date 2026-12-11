# Version: 2026-12-11 - Stöd för snabbt bildval av befintligt content_id vid omstart (async_select_existing_image)
"""Asynkron klientwrapper runt SamsungTVAsyncArt för Samsung The Frame."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import pathlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Final, Protocol

import aiohttp
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    DEFAULT_MATTE,
    DEFAULT_PORT,
    STATUS_ERROR,
    STATUS_GUEST_MODE,
    STATUS_SYNCED,
    STATUS_TV_OFFLINE,
    STATUS_TV_WATCHING_SKIPPED,
    STORAGE_KEY_PREFIX,
    STORAGE_VERSION,
    TV_ART_OPEN_TIMEOUT_SECONDS,
    TV_NETWORK_TIMEOUT_SECONDS,
    TV_PAIRING_TIMEOUT_SECONDS,
    slugify_host,
)

_LOGGER = logging.getLogger(__name__)

_CLIENT_APP_NAME: Final[str] = "HomeAssistantWallCalendar"
_PAIRING_REJECTED_CLASS_NAMES: Final[frozenset[str]] = frozenset(
    {"UnauthorizedError", "ChannelTimeoutError", "AccessDeniedError"}
)


class FrameArtClientError(Exception):
    """Basundantag för fel vid kommunikation med Samsung The Frame."""


class FrameArtCannotConnectError(FrameArtClientError):
    """Kastas när TV:n inte kan nås över Art Mode WebSocket."""


class FrameArtPairingRejectedError(FrameArtClientError):
    """Kastas när parningen nekas eller löper ut på TV-skärmen."""


class FrameArtNotSupportedError(FrameArtClientError):
    """Kastas när ansluten Samsung-TV saknar stöd för The Frame Art Mode."""


@lru_cache(maxsize=1)
def _recoverable_tv_errors() -> tuple[type[Exception], ...]:
    """Returnerar tupel av alla återhämtningsbara nätverks- och Samsung-TV-undantag."""
    err_types: list[type[Exception]] = [
        OSError,
        TimeoutError,
        RuntimeError,
        ValueError,
        AssertionError,
        aiohttp.ClientError,
        FrameArtClientError,
    ]
    with contextlib.suppress(ImportError):
        from websockets.exceptions import WebSocketException

        err_types.append(WebSocketException)
    with contextlib.suppress(ImportError):
        from samsungframetv import exceptions as stv_exc

        err_types.extend(
            [
                stv_exc.ConnectionFailure,
                stv_exc.ResponseError,
                stv_exc.HttpApiError,
                stv_exc.MessageError,
                stv_exc.TimeoutError,
            ]
        )
    return tuple(err_types)


class SamsungArtClientProtocol(Protocol):
    """Typprotokoll för asynkron Samsung The Frame Art Mode-klient."""

    token: str | None

    async def pair(
        self,
        timeout: float = TV_PAIRING_TIMEOUT_SECONDS,
        force: bool = False,
    ) -> str | None:
        """Öppnar samsung.remote.control för att visa Tillåt-parning på TV:n och hämta token."""

    async def on(self) -> bool:
        """Returnerar True via REST-API om TV:n är påslagen (PowerState == 'on')."""

    async def start_listening(self) -> bool:
        """Öppnar WebSocket-anslutningen och startar händelselyssnaren."""

    async def close(self) -> None:
        """Stänger WebSocket-anslutningen och underliggande HTTP-sessioner."""

    async def supported(self) -> bool:
        """Returnerar True om TV:n stödjer Samsung The Frame Art Mode."""

    async def get_artmode(self) -> str:
        """Returnerar aktuellt Art Mode-läge ('on' eller 'off')."""

    async def set_artmode(self, mode: str | bool) -> bool:
        """Slår på eller stänger av Art Mode på TV:n."""

    async def upload(
        self,
        file: bytes | str,
        matte: str = "none",
        portrait_matte: str = "none",
        file_type: str = "jpg",
    ) -> str | None:
        """Laddar upp bilddata till TV:n och returnerar dess nya content_id."""

    async def select_image(
        self,
        content_id: str,
        category: str | None = None,
        show: bool = True,
    ) -> None:
        """Väljer och visar angivet content_id på skärmen i Art Mode."""

    async def change_matte(
        self,
        content_id: str,
        matte_id: str | None = None,
        portrait_matte: str | None = None,
    ) -> None:
        """Ändrar digital passepartout på ett uppladdat konstverk."""

    async def available(self, category: str | None = None) -> list[dict[str, Any]]:
        """Returnerar tillgängliga konstverk lagrade på Samsung The Frame."""

    async def delete_list(self, content_ids: list[str]) -> None:
        """Raderar angivna content_id från TV:ns interna lagring."""


type ArtClientFactory = Callable[[str, int, str | None], SamsungArtClientProtocol]


@dataclass(frozen=True, slots=True)
class TVPushResult:
    """Resultat från ett försök att skicka och aktivera en kalenderbild på TV:n."""

    status: str
    content_id: str | None
    pending_push: bool
    art_mode_active: bool | None = None
    error_reason: str | None = None


def _create_art_client(
    host: str,
    port: int,
    token: str | None,
) -> SamsungArtClientProtocol:
    """Skapar en SamsungTVAsyncArt-instans utan synkron fil-I/O i händelseloopen.

    Genom att skicka in token som minnessträng istället för token_file undviks
    att tredjepartsbiblioteket gör blockerande open()-anrop på eventloopen.
    """
    from samsungframetv.async_art import SamsungTVAsyncArt

    client: SamsungArtClientProtocol = SamsungTVAsyncArt(
        host=host,
        port=port,
        token=token,
        token_file=None,
        timeout=TV_ART_OPEN_TIMEOUT_SECONDS,
        name=_CLIENT_APP_NAME,
    )
    return client


def _classify_tv_exception(err: BaseException) -> FrameArtClientError:
    """Översätter nätverks- och biblioteksfel till tydliga domänundantag."""
    if isinstance(err, FrameArtClientError):
        return err

    cls_name = type(err).__name__
    msg_lower = str(err).lower()
    if (
        cls_name in _PAIRING_REJECTED_CLASS_NAMES
        or "ms.channel.unauthorized" in msg_lower
        or "ms.channel.timeout" in msg_lower
    ):
        return FrameArtPairingRejectedError(str(err))
    return FrameArtCannotConnectError(str(err))


def _token_file_path(hass: HomeAssistant, scope_id: str, host: str) -> pathlib.Path:
    """Bygger isolerad sökväg i .storage för parningstoken per instans och TV-host."""
    host_slug = slugify_host(host)
    filename = f"{STORAGE_KEY_PREFIX}_{scope_id}_{host_slug}_token.txt"
    return pathlib.Path(hass.config.path(".storage", filename))


def _pending_token_file_path(hass: HomeAssistant, host: str) -> pathlib.Path:
    """Bygger temporär tokensökväg under pågående ConfigFlow innan entry_id finns."""
    return _token_file_path(hass, "pending", host)


def _read_or_adopt_token_sync(
    target_path: pathlib.Path,
    pending_path: pathlib.Path | None = None,
) -> str | None:
    """Läser parningstoken från disk (och adopterar ev. nyparad token från ConfigFlow)."""
    if (
        not target_path.is_file()
        and pending_path is not None
        and pending_path.is_file()
    ):
        target_path.parent.mkdir(parents=True, exist_ok=True)
        token_data = pending_path.read_text(encoding="utf-8").strip()
        if token_data:
            target_path.write_text(token_data, encoding="utf-8")
        with contextlib.suppress(OSError):
            pending_path.unlink()
        return token_data or None

    if not target_path.is_file():
        return None
    content = target_path.read_text(encoding="utf-8").strip()
    return content or None


def _write_token_sync(target_path: pathlib.Path, token: str) -> None:
    """Skriver en ny eller uppdaterad parningstoken säkert till .storage på disk."""
    cleaned = token.strip()
    if not cleaned:
        return
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(cleaned, encoding="utf-8")


def _delete_entry_tokens_sync(storage_dir: pathlib.Path, entry_id: str) -> None:
    """Raderar samtliga tokenfiler som tillhör en borttagen ConfigEntry."""
    if not storage_dir.is_dir():
        return
    pattern = f"{STORAGE_KEY_PREFIX}_{entry_id}_*_token.txt"
    for token_file in storage_dir.glob(pattern):
        with contextlib.suppress(OSError):
            token_file.unlink()


async def async_validate_tv_connection(
    hass: HomeAssistant,
    host: str,
    port: int = DEFAULT_PORT,
    *,
    entry_id: str | None = None,
    client_factory: ArtClientFactory | None = None,
) -> str | None:
    """Testar anslutning, parning och Art Mode-stöd mot en Samsung The Frame-TV.

    Används i både ConfigFlow (nyinstallation) och OptionsFlow (vid byte av IP-adress).
    Sparar erhållen parningstoken isolerat i .storage och stänger alltid sessionen.
    """
    normalized_host = host.strip()
    scope = entry_id if entry_id else "pending"
    token_path = _token_file_path(hass, scope, normalized_host)
    stored_token = await hass.async_add_executor_job(
        _read_or_adopt_token_sync,
        token_path,
        None,
    )

    factory = client_factory or _create_art_client
    client: SamsungArtClientProtocol | None = None
    try:
        # Ge användaren hela parningsfönstret (60 s + marginal) att trycka Tillåt på TV:n
        async with asyncio.timeout(TV_PAIRING_TIMEOUT_SECONDS + 8):
            client = await hass.async_add_executor_job(
                factory,
                normalized_host,
                port,
                stored_token,
            )

            # 1. Para över samsung.remote.control på SSL-port (8002). Denna kanal visar
            # alltid Tillåt-rutan på samtliga Tizen-modeller både på hemskärmen, vid
            # vanligt TV-tittande och i Art Mode (till skillnad från com.samsung.art-app
            # som på t.ex. QE32LS03T inte skickar ms.channel.ready utanför Art Mode).
            paired_token = stored_token
            if port == DEFAULT_PORT:
                paired_token = await client.pair(timeout=TV_PAIRING_TIMEOUT_SECONDS)

            final_token = paired_token or getattr(client, "token", None)
            if isinstance(final_token, str) and final_token.strip():
                await hass.async_add_executor_job(
                    _write_token_sync,
                    token_path,
                    final_token,
                )

            # 2. Kontrollera via REST (/api/v2/) att den nåbara TV:n stödjer The Frame Art Mode.
            is_supported = await client.supported()
            if not is_supported:
                raise FrameArtNotSupportedError(
                    f"TV på {normalized_host}:{port} rapporterar inget Art Mode-stöd"
                )

            return final_token or stored_token
    except FrameArtClientError:
        raise
    except BaseException as err:
        if isinstance(err, asyncio.CancelledError):
            raise
        raise _classify_tv_exception(err) from err
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                await client.close()


class FrameArtTVClient:
    """Hanterar säker Art Mode-kommunikation och atomisk bildlivscykel för en TV-instans."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        store: Store[dict[str, Any]] | None = None,
        client_factory: ArtClientFactory | None = None,
    ) -> None:
        """Initierar TV-klienten med eget asynkront lås och per-host lagring."""
        self._hass = hass
        self._entry_id = entry_id
        self._host = host.strip()
        self._port = int(port)
        self._lock = asyncio.Lock()
        self._client_factory: ArtClientFactory = client_factory or _create_art_client
        self._store: Store[dict[str, Any]] = store or Store(
            hass,
            STORAGE_VERSION,
            f"{STORAGE_KEY_PREFIX}.{entry_id}",
        )
        self._content_ids_by_host: dict[str, str] = {}
        self._hashes_by_host: dict[str, str] = {}
        self._loaded = False

    @property
    def host(self) -> str:
        """Returnerar aktuell mål-TV:s IP-adress eller värdnamn."""
        return self._host

    @property
    def port(self) -> int:
        """Returnerar konfigurerad Art Mode WebSocket-port."""
        return self._port

    @property
    def active_content_id(self) -> str | None:
        """Returnerar senast uppladdade content_id för aktuell TV-host."""
        return self._content_ids_by_host.get(self._host)

    @property
    def last_pushed_hash(self) -> str | None:
        """Returnerar SHA-256-innehållshash för senaste lyckade push till aktuell host."""
        return self._hashes_by_host.get(self._host)

    def update_target(self, host: str, port: int) -> None:
        """Uppdaterar mål-TV:ns adress och port (t.ex. efter ändring i OptionsFlow)."""
        self._host = host.strip()
        self._port = int(port)

    async def async_load(self) -> None:
        """Läser in sparade content_id och innehållshashar per host från .storage."""
        if self._loaded:
            return
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            raw_ids = stored.get("content_ids_by_host")
            if isinstance(raw_ids, dict):
                self._content_ids_by_host = {
                    str(k): str(v) for k, v in raw_ids.items() if k and v
                }
            raw_hashes = stored.get("hashes_by_host")
            if isinstance(raw_hashes, dict):
                self._hashes_by_host = {
                    str(k): str(v) for k, v in raw_hashes.items() if k and v
                }
        self._loaded = True

    async def _async_save_store(self) -> None:
        """Sparar per-host content_id och hashar atomiskt till Home Assistants .storage."""
        await self._store.async_save(
            {
                "content_ids_by_host": dict(self._content_ids_by_host),
                "hashes_by_host": dict(self._hashes_by_host),
            }
        )

    async def _async_create_client(
        self,
    ) -> tuple[SamsungArtClientProtocol, pathlib.Path, str | None]:
        """Skapar klientinstansen i trådpool och läser/adopterar dess isolerade tokenfil."""
        token_path = _token_file_path(self._hass, self._entry_id, self._host)
        pending_path = _pending_token_file_path(self._hass, self._host)
        stored_token = await self._hass.async_add_executor_job(
            _read_or_adopt_token_sync,
            token_path,
            pending_path,
        )

        client = await self._hass.async_add_executor_job(
            self._client_factory,
            self._host,
            self._port,
            stored_token,
        )
        return client, token_path, stored_token

    async def _async_connect_client(
        self,
        client: SamsungArtClientProtocol,
        token_path: pathlib.Path,
        stored_token: str | None,
    ) -> None:
        """Öppnar Art Mode-kanalen och synkroniserar eventuell uppdaterad parningstoken."""
        await client.start_listening()

        new_token = getattr(client, "token", None)
        if (
            isinstance(new_token, str)
            and new_token.strip()
            and new_token.strip() != stored_token
        ):
            await self._hass.async_add_executor_job(
                _write_token_sync,
                token_path,
                new_token,
            )

    def _is_media_player_off(self, media_player_entity_id: str | None) -> bool:
        """Returnerar True om konfigurerad sekundär media_player rapporterar 'off'."""
        if not media_player_entity_id:
            return False
        state = self._hass.states.get(media_player_entity_id)
        if state is None:
            return False
        return state.state == STATE_OFF

    async def async_push_image(
        self,
        image_bytes: bytes,
        content_hash: str,
        *,
        matte: str = DEFAULT_MATTE,
        tv_media_player_entity: str | None = None,
        force_art_mode: bool = False,
    ) -> TVPushResult:
        """Laddar upp, aktiverar och städar föregående bild under strikt Art Mode-vakt.

        Avbryter omedelbart utan skärmpåverkan om TV:n är avstängd eller visar
        vanligt TV-innehåll (såvida inte force_art_mode=True begärts explicit).
        """
        await self.async_load()

        if not force_art_mode and self._is_media_player_off(tv_media_player_entity):
            _LOGGER.debug(
                "Hoppar över bilduppladdning till %s eftersom %s är off",
                self._host,
                tv_media_player_entity,
            )
            return TVPushResult(
                status=STATUS_TV_OFFLINE,
                content_id=self.active_content_id,
                pending_push=True,
                art_mode_active=False,
            )

        async with self._lock:
            client: SamsungArtClientProtocol | None = None
            try:
                async with asyncio.timeout(TV_NETWORK_TIMEOUT_SECONDS):
                    client, token_path, stored_token = await self._async_create_client()
                    await self._async_connect_client(client, token_path, stored_token)

                    if not await client.supported():
                        _LOGGER.warning(
                            "Mål-TV %s:%s rapporterar inget stöd för Art Mode",
                            self._host,
                            self._port,
                        )
                        return TVPushResult(
                            status=STATUS_ERROR,
                            content_id=self.active_content_id,
                            pending_push=False,
                            art_mode_active=False,
                            error_reason="TV:n saknar stöd för konstläge",
                        )

                    art_state = str(await client.get_artmode()).strip().lower()
                    is_art_on = art_state == "on"

                    if not is_art_on:
                        if force_art_mode:
                            switched = await client.set_artmode("on")
                            if not switched:
                                _LOGGER.debug(
                                    "Kunde inte växla %s till Art Mode, behåller pending",
                                    self._host,
                                )
                                return TVPushResult(
                                    status=STATUS_TV_WATCHING_SKIPPED,
                                    content_id=self.active_content_id,
                                    pending_push=True,
                                    art_mode_active=False,
                                )
                            is_art_on = True
                        else:
                            # Familjen tittar på TV/HDMI – rör aldrig skärmen!
                            _LOGGER.debug(
                                "TV %s är aktiv utanför Art Mode (%s); skjuter upp push",
                                self._host,
                                art_state,
                            )
                            return TVPushResult(
                                status=STATUS_TV_WATCHING_SKIPPED,
                                content_id=self.active_content_id,
                                pending_push=True,
                                art_mode_active=False,
                            )

                    effective_matte = matte.strip() if matte else DEFAULT_MATTE
                    new_content_id = await client.upload(
                        image_bytes,
                        matte=effective_matte,
                        portrait_matte=effective_matte,
                        file_type="JPEG",
                    )
                    if not new_content_id:
                        return TVPushResult(
                            status=STATUS_ERROR,
                            content_id=self.active_content_id,
                            pending_push=True,
                            art_mode_active=is_art_on,
                            error_reason="TV:n returnerade inget bild-ID vid uppladdning",
                        )

                    # Vissa Tizen-firmwares kräver explicit change_matte efter upload
                    with contextlib.suppress(Exception):
                        await client.change_matte(
                            new_content_id,
                            effective_matte,
                            portrait_matte=effective_matte,
                        )

                    await client.select_image(new_content_id, show=True)

                    previous_id = self._content_ids_by_host.get(self._host)
                    self._content_ids_by_host[self._host] = new_content_id
                    self._hashes_by_host[self._host] = content_hash
                    await self._async_save_store()

                    # Atomisk städning: radera endast föregående bild uppladdad till samma TV
                    if previous_id and previous_id != new_content_id:
                        try:
                            await client.delete_list([previous_id])
                        except _recoverable_tv_errors() as del_err:
                            _LOGGER.debug(
                                "Kunde inte radera föregående bild %s på %s: %s",
                                previous_id,
                                self._host,
                                del_err,
                            )

                    return TVPushResult(
                        status=STATUS_SYNCED,
                        content_id=new_content_id,
                        pending_push=False,
                        art_mode_active=True,
                    )

            except asyncio.CancelledError:
                raise
            except _recoverable_tv_errors() as err:
                # På 2020 The Frame (t.ex. QE32LS03T) skickar com.samsung.art-app inte
                # ms.channel.ready när familjen tittar på vanlig TV/hemskärm trots att TV:n är på.
                if (
                    client is not None
                    and "did not send ms.channel.ready" in str(err).lower()
                ):
                    with contextlib.suppress(*_recoverable_tv_errors()):
                        if await client.on():
                            _LOGGER.debug(
                                "TV %s är påslagen utanför Art Mode (ingen ms.channel.ready); hoppar över push",
                                self._host,
                            )
                            return TVPushResult(
                                status=STATUS_TV_WATCHING_SKIPPED,
                                content_id=self.active_content_id,
                                pending_push=True,
                                art_mode_active=False,
                            )

                _LOGGER.debug(
                    "TV %s:%s är inte nåbar i Art Mode just nu (%s)",
                    self._host,
                    self._port,
                    err,
                )
                return TVPushResult(
                    status=STATUS_TV_OFFLINE,
                    content_id=self.active_content_id,
                    pending_push=True,
                    art_mode_active=False,
                )
            finally:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await client.close()

    async def async_select_existing_image(
        self,
        *,
        tv_media_player_entity: str | None = None,
        force_art_mode: bool = False,
    ) -> TVPushResult:
        """Väljer befintligt uppladdat content_id på TV:n utan att ladda upp bilden på nytt.

        Används t.ex. vid omstart av Home Assistant när innehållshashen är oförändrad
        men vi vill säkerställa att kalendern visas direkt på The Frame.
        """
        await self.async_load()
        existing_id = self.active_content_id
        if not existing_id:
            return TVPushResult(
                status=STATUS_ERROR,
                content_id=None,
                pending_push=True,
                art_mode_active=None,
                error_reason="Inget sparat bild-ID finns lagrat för denna TV",
            )

        if not force_art_mode and self._is_media_player_off(tv_media_player_entity):
            _LOGGER.debug(
                "Hoppar över bildval på %s eftersom %s är off",
                self._host,
                tv_media_player_entity,
            )
            return TVPushResult(
                status=STATUS_TV_OFFLINE,
                content_id=existing_id,
                pending_push=True,
                art_mode_active=False,
            )

        async with self._lock:
            client: SamsungArtClientProtocol | None = None
            try:
                async with asyncio.timeout(TV_NETWORK_TIMEOUT_SECONDS):
                    client, token_path, stored_token = await self._async_create_client()
                    await self._async_connect_client(client, token_path, stored_token)

                    if not await client.supported():
                        return TVPushResult(
                            status=STATUS_ERROR,
                            content_id=existing_id,
                            pending_push=False,
                            art_mode_active=False,
                            error_reason="TV:n saknar stöd för konstläge",
                        )

                    art_state = str(await client.get_artmode()).strip().lower()
                    is_art_on = art_state == "on"

                    if not is_art_on:
                        if force_art_mode:
                            switched = await client.set_artmode("on")
                            if not switched:
                                return TVPushResult(
                                    status=STATUS_TV_WATCHING_SKIPPED,
                                    content_id=existing_id,
                                    pending_push=True,
                                    art_mode_active=False,
                                )
                            is_art_on = True
                        else:
                            return TVPushResult(
                                status=STATUS_TV_WATCHING_SKIPPED,
                                content_id=existing_id,
                                pending_push=True,
                                art_mode_active=False,
                            )

                    await client.select_image(existing_id, show=True)
                    return TVPushResult(
                        status=STATUS_SYNCED,
                        content_id=existing_id,
                        pending_push=False,
                        art_mode_active=True,
                    )

            except asyncio.CancelledError:
                raise
            except _recoverable_tv_errors() as err:
                if (
                    client is not None
                    and "did not send ms.channel.ready" in str(err).lower()
                ):
                    with contextlib.suppress(*_recoverable_tv_errors()):
                        if await client.on():
                            return TVPushResult(
                                status=STATUS_TV_WATCHING_SKIPPED,
                                content_id=existing_id,
                                pending_push=True,
                                art_mode_active=False,
                            )

                _LOGGER.debug(
                    "Kunde inte välja befintlig bild %s på %s:%s (%s)",
                    existing_id,
                    self._host,
                    self._port,
                    err,
                )
                return TVPushResult(
                    status=STATUS_TV_OFFLINE,
                    content_id=existing_id,
                    pending_push=True,
                    art_mode_active=False,
                )
            finally:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await client.close()

    async def async_select_guest_artwork(
        self,
        *,
        preferred_content_id: str | None = None,
        tv_media_player_entity: str | None = None,
    ) -> TVPushResult:
        """Växlar TV:n till ett befintligt konstverk i Gästläge utan att radera någon bild."""
        await self.async_load()
        cleaned_pref = (
            preferred_content_id.strip()
            if isinstance(preferred_content_id, str) and preferred_content_id.strip()
            else None
        )

        if self._is_media_player_off(tv_media_player_entity):
            return TVPushResult(
                status=STATUS_GUEST_MODE,
                content_id=cleaned_pref or self.active_content_id,
                pending_push=False,
                art_mode_active=False,
            )

        async with self._lock:
            client: SamsungArtClientProtocol | None = None
            try:
                async with asyncio.timeout(TV_NETWORK_TIMEOUT_SECONDS):
                    client, token_path, stored_token = await self._async_create_client()
                    await self._async_connect_client(client, token_path, stored_token)

                    target_id = cleaned_pref
                    if target_id is None and hasattr(client, "available"):
                        try:
                            artworks = await client.available()
                        except _recoverable_tv_errors():
                            artworks = []
                        if isinstance(artworks, list):
                            for item in artworks:
                                if not isinstance(item, dict):
                                    continue
                                cid = str(item.get("content_id") or "").strip()
                                if cid and cid != self.active_content_id:
                                    target_id = cid
                                    break

                    if target_id:
                        await client.select_image(target_id, show=True)
                    return TVPushResult(
                        status=STATUS_GUEST_MODE,
                        content_id=target_id or self.active_content_id,
                        pending_push=False,
                        art_mode_active=True,
                    )
            except asyncio.CancelledError:
                raise
            except _recoverable_tv_errors() as err:
                _LOGGER.debug(
                    "Kunde inte visa gästkonstverk på %s:%s (%s)",
                    self._host,
                    self._port,
                    err,
                )
                return TVPushResult(
                    status=STATUS_GUEST_MODE,
                    content_id=cleaned_pref or self.active_content_id,
                    pending_push=False,
                    art_mode_active=None,
                )
            finally:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await client.close()

    async def async_get_art_mode(
        self,
        tv_media_player_entity: str | None = None,
    ) -> bool | None:
        """Frågar TV:n om Art Mode är aktivt (returnerar None om TV:n är avstängd)."""
        if self._is_media_player_off(tv_media_player_entity):
            return False

        async with self._lock:
            client: SamsungArtClientProtocol | None = None
            try:
                async with asyncio.timeout(TV_NETWORK_TIMEOUT_SECONDS):
                    client, token_path, stored_token = await self._async_create_client()
                    await self._async_connect_client(client, token_path, stored_token)
                    state = str(await client.get_artmode()).strip().lower()
                    return state == "on"
            except asyncio.CancelledError:
                raise
            except _recoverable_tv_errors() as err:
                _LOGGER.debug("Kunde inte läsa Art Mode från %s: %s", self._host, err)
                return None
            finally:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await client.close()

    async def async_set_art_mode(self, enabled: bool) -> bool:
        """Slår på eller stänger av Art Mode på mål-TV:n."""
        desired = "on" if enabled else "off"
        async with self._lock:
            client: SamsungArtClientProtocol | None = None
            try:
                async with asyncio.timeout(TV_NETWORK_TIMEOUT_SECONDS):
                    client, token_path, stored_token = await self._async_create_client()
                    await self._async_connect_client(client, token_path, stored_token)
                    return bool(await client.set_artmode(desired))
            except asyncio.CancelledError:
                raise
            except _recoverable_tv_errors() as err:
                _LOGGER.debug(
                    "Kunde inte sätta Art Mode=%s på %s: %s",
                    desired,
                    self._host,
                    err,
                )
                return False
            finally:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await client.close()

    async def async_remove_storage(self) -> None:
        """Städar bort instansens .storage-data och isolerade tokenfiler vid avinstallation."""
        with contextlib.suppress(Exception):
            await self._store.async_remove()
        storage_dir = pathlib.Path(self._hass.config.path(".storage"))
        await self._hass.async_add_executor_job(
            _delete_entry_tokens_sync,
            storage_dir,
            self._entry_id,
        )
