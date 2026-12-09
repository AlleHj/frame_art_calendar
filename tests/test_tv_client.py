# Version: 2026-12-09 - Enhetstester för Samsung The Frame Art Mode-klienten (tv_client.py)
"""Enhetstester för Task 3: Art Mode-vakt, atomisk bildstädning, host-byte och multi-TV."""

from __future__ import annotations

import pathlib

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant

from custom_components.frame_art_calendar.const import (
    STATUS_ERROR,
    STATUS_SYNCED,
    STATUS_TV_OFFLINE,
    STATUS_TV_WATCHING_SKIPPED,
)
from custom_components.frame_art_calendar.tv_client import (
    FrameArtCannotConnectError,
    FrameArtNotSupportedError,
    FrameArtPairingRejectedError,
    FrameArtTVClient,
    async_validate_tv_connection,
)


class FakeArtClient:
    """Fristående asynkron testdubbel för SamsungTVAsyncArt."""

    def __init__(
        self,
        host: str,
        port: int,
        token: str | None,
        *,
        supported_flag: bool = True,
        power_on: bool = True,
        art_mode: str = "on",
        new_token: str | None = "PAIRED_TOKEN_123",
        upload_ids: list[str | None] | None = None,
        set_artmode_ok: bool = True,
        fail_on_open: Exception | None = None,
        fail_on_pair: Exception | None = None,
        fail_on_delete: Exception | None = None,
    ) -> None:
        """Initierar testdubbeln med konfigurerbart TV-beteende."""
        self.host = host
        self.port = port
        self.token = token or new_token
        self.received_token = token
        self.supported_flag = supported_flag
        self.power_on = power_on
        self.art_mode = art_mode
        self.upload_ids = list(upload_ids) if upload_ids is not None else ["MY_F0001"]
        self.set_artmode_ok = set_artmode_ok
        self.fail_on_open = fail_on_open
        self.fail_on_pair = fail_on_pair
        self.fail_on_delete = fail_on_delete

        self.paired = False
        self.started = False
        self.closed = False
        self.uploaded_payloads: list[tuple[bytes | str, str, str]] = []
        self.selected_ids: list[tuple[str, bool]] = []
        self.changed_mattes: list[tuple[str, str | None]] = []
        self.deleted_batches: list[list[str]] = []
        self.set_artmode_calls: list[str | bool] = []

    async def pair(
        self,
        timeout: float = 60.0,
        force: bool = False,
    ) -> str | None:
        """Simulerar parning över samsung.remote.control som fungerar även utanför Art Mode."""
        del timeout, force
        if self.fail_on_pair is not None:
            raise self.fail_on_pair
        if self.fail_on_open is not None:
            raise self.fail_on_open
        self.paired = True
        return self.token

    async def on(self) -> bool:
        """Simulerar REST-kontroll av om TV:n är påslagen."""
        return self.power_on

    async def start_listening(self) -> bool:
        """Simulerar uppkoppling mot wss://<host>:8002."""
        if self.fail_on_open is not None:
            raise self.fail_on_open
        self.started = True
        return True

    async def close(self) -> None:
        """Markerar att WebSocket-sessionen stängts korrekt."""
        self.closed = True

    async def supported(self) -> bool:
        """Returnerar konfigurerat Art Mode-stöd."""
        return self.supported_flag

    async def get_artmode(self) -> str:
        """Returnerar aktuellt simulerat Art Mode-läge."""
        return self.art_mode

    async def set_artmode(self, mode: str | bool) -> bool:
        """Simulerar växling till eller från Art Mode."""
        self.set_artmode_calls.append(mode)
        if self.set_artmode_ok:
            self.art_mode = "on" if mode in ("on", True) else "off"
            return True
        return False

    async def upload(
        self,
        file: bytes | str,
        matte: str = "none",
        portrait_matte: str = "none",
        file_type: str = "jpg",
    ) -> str | None:
        """Simulerar uppladdning av JPEG-data och returnerar nästa content_id."""
        del portrait_matte
        self.uploaded_payloads.append((file, matte, file_type))
        if self.upload_ids:
            return self.upload_ids.pop(0)
        return "MY_F9999"

    async def select_image(
        self,
        content_id: str,
        category: str | None = None,
        show: bool = True,
    ) -> None:
        """Registrerar vilken bild som aktiverats på skärmen."""
        del category
        self.selected_ids.append((content_id, show))

    async def change_matte(
        self,
        content_id: str,
        matte_id: str | None = None,
        portrait_matte: str | None = None,
    ) -> None:
        """Registrerar byte av digital passepartout."""
        del portrait_matte
        self.changed_mattes.append((content_id, matte_id))

    async def delete_list(self, content_ids: list[str]) -> None:
        """Simulerar borttagning av gamla uppladdade bilder från TV-minnet."""
        if self.fail_on_delete is not None:
            raise self.fail_on_delete
        self.deleted_batches.append(list(content_ids))


class UnauthorizedError(Exception):
    """Simulerar nekad parning på Samsung-TV:n."""


async def test_pairing_validation_and_token_adoption(hass: HomeAssistant) -> None:
    """Verifierar parningskontroll, felklassificering och adoption av pending-token."""
    created: list[FakeArtClient] = []

    def ok_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        inst = FakeArtClient(host, port, token, new_token="TOKEN_KITCHEN_32")
        created.append(inst)
        return inst

    token = await async_validate_tv_connection(
        hass,
        "192.168.1.124",
        8002,
        client_factory=ok_factory,
    )
    assert token == "TOKEN_KITCHEN_32"
    assert created[0].closed is True

    # När FrameArtTVClient sedan startar med riktigt entry_id ska pending-token adopteras
    adopted_clients: list[FakeArtClient] = []

    def runtime_factory(host: str, port: int, tok: str | None) -> FakeArtClient:
        inst = FakeArtClient(host, port, tok, new_token="TOKEN_KITCHEN_32")
        adopted_clients.append(inst)
        return inst

    tv_client = FrameArtTVClient(
        hass,
        "entry_kitchen",
        "192.168.1.124",
        8002,
        client_factory=runtime_factory,
    )
    res = await tv_client.async_push_image(b"jpegdata", "hash_a")
    assert res.status == STATUS_SYNCED
    assert adopted_clients[0].received_token == "TOKEN_KITCHEN_32"

    # Verifiera felnycklar vid nekad parning, ej stödd TV och nätverksavbrott
    with pytest.raises(FrameArtPairingRejectedError):
        await async_validate_tv_connection(
            hass,
            "192.168.1.125",
            8002,
            client_factory=lambda h, p, t: FakeArtClient(
                h, p, t, fail_on_open=UnauthorizedError("denied")
            ),
        )

    with pytest.raises(FrameArtNotSupportedError):
        await async_validate_tv_connection(
            hass,
            "192.168.1.126",
            8002,
            client_factory=lambda h, p, t: FakeArtClient(h, p, t, supported_flag=False),
        )

    with pytest.raises(FrameArtCannotConnectError):
        await async_validate_tv_connection(
            hass,
            "192.168.1.127",
            8002,
            client_factory=lambda h, p, t: FakeArtClient(
                h, p, t, fail_on_open=OSError("unreachable")
            ),
        )


async def test_strict_art_mode_guard_never_interrupts_tv_watching(
    hass: HomeAssistant,
) -> None:
    """Verifierar att bilduppladdning aldrig sker vid TV-tittande eller avstängd media_player."""
    instances: list[FakeArtClient] = []

    def watching_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        inst = FakeArtClient(host, port, token, art_mode="off")
        instances.append(inst)
        return inst

    tv = FrameArtTVClient(
        hass,
        "entry_1",
        "192.168.1.124",
        8002,
        client_factory=watching_factory,
    )

    # 1. Om media_player är 'off' öppnas inte ens en WebSocket-anslutning
    hass.states.async_set("media_player.koket_the_frame", STATE_OFF)
    off_res = await tv.async_push_image(
        b"img",
        "hash1",
        tv_media_player_entity="media_player.koket_the_frame",
    )
    assert off_res.status == STATUS_TV_OFFLINE
    assert off_res.pending_push is True
    assert len(instances) == 0

    # 2. Om TV:n är påslagen men visar HDMI / streamingapp (art_mode == 'off'): avbryt direkt!
    hass.states.async_set("media_player.koket_the_frame", STATE_ON)
    watch_res = await tv.async_push_image(
        b"img",
        "hash1",
        tv_media_player_entity="media_player.koket_the_frame",
    )
    assert watch_res.status == STATUS_TV_WATCHING_SKIPPED
    assert watch_res.pending_push is True
    assert len(instances) == 1
    assert instances[0].uploaded_payloads == []
    assert instances[0].selected_ids == []
    assert instances[0].closed is True

    # 3. Om force_art_mode=True begärs explicit växlas TV:n till Art Mode och bilden visas
    forced_res = await tv.async_push_image(
        b"img",
        "hash1",
        tv_media_player_entity="media_player.koket_the_frame",
        force_art_mode=True,
    )
    assert forced_res.status == STATUS_SYNCED
    assert forced_res.content_id == "MY_F0001"
    assert instances[1].set_artmode_calls == ["on"]


async def test_atomic_upload_cleanup_and_host_switch_isolation(
    hass: HomeAssistant,
) -> None:
    """Verifierar atomisk städning av föregående content_id och säker isolering vid byte av TV."""
    per_host_queues: dict[str, list[str | None]] = {
        "192.168.1.124": ["MY_F0010", "MY_F0011"],
        "192.168.1.150": ["MY_F0900"],
    }
    calls_by_host: dict[str, list[FakeArtClient]] = {
        "192.168.1.124": [],
        "192.168.1.150": [],
    }

    def multi_host_factory(host: str, port: int, token: str | None) -> FakeArtClient:
        next_id = per_host_queues[host].pop(0)
        inst = FakeArtClient(host, port, token, upload_ids=[next_id])
        calls_by_host[host].append(inst)
        return inst

    tv = FrameArtTVClient(
        hass,
        "entry_movable",
        "192.168.1.124",
        8002,
        client_factory=multi_host_factory,
    )

    # Första uppladdningen till köks-TV:n (192.168.1.124): inget gammalt ID att radera
    r1 = await tv.async_push_image(b"img1", "hash_v1", matte="none")
    assert r1.status == STATUS_SYNCED
    assert r1.content_id == "MY_F0010"
    assert calls_by_host["192.168.1.124"][0].deleted_batches == []

    # Andra uppladdningen till köks-TV:n: laddar upp MY_F0011, aktiverar den och raderar MY_F0010
    r2 = await tv.async_push_image(b"img2", "hash_v2", matte="modern_warm")
    assert r2.status == STATUS_SYNCED
    assert r2.content_id == "MY_F0011"
    assert tv.last_pushed_hash == "hash_v2"
    assert calls_by_host["192.168.1.124"][1].selected_ids == [("MY_F0011", True)]
    assert calls_by_host["192.168.1.124"][1].deleted_batches == [["MY_F0010"]]

    # Användaren byter mål-TV i OptionsFlow till vardagsrums-TV:n (192.168.1.150)!
    tv.update_target("192.168.1.150", 8002)
    assert tv.host == "192.168.1.150"
    assert tv.port == 8002
    assert tv.active_content_id is None
    assert tv.last_pushed_hash is None

    # Första uppladdningen till nya TV:n får ALDRIG försöka radera MY_F0011 från köks-TV:n!
    r3 = await tv.async_push_image(b"img3_4k", "hash_v3")
    assert r3.status == STATUS_SYNCED
    assert r3.content_id == "MY_F0900"
    assert calls_by_host["192.168.1.150"][0].deleted_batches == []

    # Verifiera persistent .storage-inläsning i en nystartad klient för samma entry_id
    reloaded = FrameArtTVClient(
        hass,
        "entry_movable",
        "192.168.1.124",
        8002,
        client_factory=multi_host_factory,
    )
    await reloaded.async_load()
    assert reloaded.active_content_id == "MY_F0011"
    assert reloaded.last_pushed_hash == "hash_v2"


async def test_parallel_tv_instances_and_silent_night_offline(
    hass: HomeAssistant,
) -> None:
    """Verifierar två parallella TV-instanser, tyst natt-timeout, Art Mode-switch och städning."""
    tv_kitchen = FrameArtTVClient(
        hass,
        "entry_a",
        "192.168.1.124",
        8002,
        client_factory=lambda h, p, t: FakeArtClient(
            h,
            p,
            t,
            upload_ids=["MY_FA1"],
            fail_on_delete=RuntimeError("ignore delete failure"),
        ),
    )
    tv_living = FrameArtTVClient(
        hass,
        "entry_b",
        "192.168.1.150",
        8002,
        client_factory=lambda h, p, t: FakeArtClient(
            h, p, t, fail_on_open=TimeoutError("TV sleeping at night")
        ),
    )

    res_a = await tv_kitchen.async_push_image(b"a", "ha")
    res_b = await tv_living.async_push_image(b"b", "hb")

    assert res_a.status == STATUS_SYNCED
    assert res_a.content_id == "MY_FA1"
    # Även om andra pushen får delete-fel ska visningen rapporteras som STATUS_SYNCED
    res_a2 = await tv_kitchen.async_push_image(b"a2", "ha2")
    assert res_a2.status == STATUS_SYNCED

    # Avstängd TV på natten hanteras tyst utan ERROR-logg (kontrolleras av autouse-fixturen)
    assert res_b.status == STATUS_TV_OFFLINE
    assert res_b.pending_push is True
    assert await tv_living.async_get_art_mode() is None
    assert await tv_living.async_set_art_mode(True) is False

    # Kontrollera Art Mode-läsning/styrning på aktiv TV samt felvägar
    assert await tv_kitchen.async_get_art_mode() is True
    assert await tv_kitchen.async_set_art_mode(False) is True

    hass.states.async_set("media_player.kitchen", STATE_OFF)
    assert await tv_kitchen.async_get_art_mode("media_player.kitchen") is False

    tv_unsupported = FrameArtTVClient(
        hass,
        "entry_c",
        "192.168.1.160",
        8002,
        client_factory=lambda h, p, t: FakeArtClient(h, p, t, supported_flag=False),
    )
    res_unsup = await tv_unsupported.async_push_image(b"c", "hc")
    assert res_unsup.status == STATUS_ERROR
    assert res_unsup.error_reason == "TV:n saknar stöd för konstläge"

    tv_empty_upload = FrameArtTVClient(
        hass,
        "entry_d",
        "192.168.1.161",
        8002,
        client_factory=lambda h, p, t: FakeArtClient(h, p, t, upload_ids=[None]),
    )
    res_empty = await tv_empty_upload.async_push_image(b"d", "hd")
    assert res_empty.status == STATUS_ERROR
    assert res_empty.error_reason == "TV:n returnerade inget bild-ID vid uppladdning"

    # Städning av .storage och tokenfiler vid avinstallation
    await tv_kitchen.async_remove_storage()
    storage_dir = pathlib.Path(hass.config.path(".storage"))
    assert list(storage_dir.glob("frame_art_calendar_entry_a_*_token.txt")) == []


async def test_qe32ls03t_pairing_outside_art_mode_and_ready_timeout_classification(
    hass: HomeAssistant,
) -> None:
    """Verifierar att QE32LS03T kan paras utanför Art Mode och klassar utebliven ms.channel.ready rätt."""

    class QE32WatchingTVClient(FakeArtClient):
        """Simulerar QE32LS03T påslagen i TV-läge där bara com.samsung.art-app saknar ms.channel.ready."""

        async def pair(self, timeout: float = 60.0, force: bool = False) -> str | None:
            """Lyckas med parning via samsung.remote.control även när TV:n är utanför Art Mode."""
            del timeout, force
            self.paired = True
            return self.token

    # 1. Parning under ConfigFlow/OptionsFlow lyckas trots att TV:n står på hemskärmen (ej Art Mode)
    paired_tok = await async_validate_tv_connection(
        hass,
        "192.168.1.124",
        8002,
        client_factory=lambda h, p, t: QE32WatchingTVClient(
            h,
            p,
            t,
            power_on=True,
            new_token="QE32_PAIRED_OK",
            fail_on_open=RuntimeError(
                "192.168.1.124 art channel did not send ms.channel.ready"
            ),
        ),
    )
    assert paired_tok == "QE32_PAIRED_OK"

    # 2. Vid bilduppladdning när QE32LS03T är påslagen i vanligt TV-läge (power_on=True)
    # ska utebliven ms.channel.ready klassificeras som tv_watching_skipped (ej tv_offline!).
    tv_watching = FrameArtTVClient(
        hass,
        "entry_qe32",
        "192.168.1.124",
        8002,
        client_factory=lambda h, p, t: QE32WatchingTVClient(
            h,
            p,
            t,
            power_on=True,
            fail_on_open=RuntimeError(
                "192.168.1.124 art channel did not send ms.channel.ready"
            ),
        ),
    )
    res_watch = await tv_watching.async_push_image(b"jpeg", "hash_qe32")
    assert res_watch.status == STATUS_TV_WATCHING_SKIPPED
    assert res_watch.pending_push is True
    assert res_watch.art_mode_active is False
