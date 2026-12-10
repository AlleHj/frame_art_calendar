![Version](https://img.shields.io/badge/version-0.1.0-blue.svg)
![Home Assistant](https://img.shields.io/badge/home%20assistant-component-orange.svg)

# Väggkalender (`frame_art_calendar`)

**Väggkalender** är en skräddarsydd Home Assistant-integration som dynamiskt formger en **7-dagars rullande familjekalender** som ett knivskarpt skandinaviskt konsttryck (*Editorial Fine Art Print*) och publicerar verket lokalt till valfri **Samsung The Frame-TV** via dess **Art Mode WebSocket API** (`wss://<host>:8002`).

Integrationen visar familjemedlemmarna **horisontellt i svensk bokstavsordning (`A–Ö`)** ute till vänster med **7 rullande dagar utåt höger** för varje person, kombinerat med valbara informationsfält i sidhuvudet – **namnsdagsbarn** (på både dagens rubrik och i samtliga 7 dagshuvuden via en prenumererad namnsdagskalender i Home Assistant), **utetemperatur** (med diskret väderikon), **innetemperatur**, **husets effektförbrukning nu (`kW`)** och **elspotpris**.

---

## Huvudfunktioner

- **Skandinavisk Tavelestetik ("Nordic Fine Art Print"):**
  - **4x Supersampling (Anti-Aliasing):** Alla rundade kort, kapslar, färgprickar, segmenterade familjelinjer och vektorikoner supersamplas i 4x upplösning med `LANCZOS`-nedskalning för silkeslena kurvor utan pixeltrappor.
  - **Subtil pappersstruktur (*Paper Grain*):** Deterministiskt monokromt pappersbrus på ljusa pappersnyanser (`Nordiskt linne` och `Varm sand`) som tar bort den platta skärmkänslan på The Frames matta panel.
  - **Medföljande OFL-typografi:** Paketerar *Instrument Serif* för huvudrubrik/namnsdagar och *Plus Jakarta Sans* med tabulära siffror för klockslag och händelsekort (fullt stöd för `åäöÅÄÖ`).
  - **Fyra konstteman:** `Nordiskt linne` (`#F6F3EC`, standard), `Gallerivitt` (`#FAFAFA`), `Varm sand` (`#EFEAE1`) och `Kolgrå duk` (`#1C1D21`).
- **Stöd för alla Samsung The Frame-storlekar & Multi-TV:**
  - Native rendering i både **Full HD (`1920x1080`, `1.0x`)** för 32"-modeller (t.ex. `QE32LS03T`) och **4K UHD (`3840x2160`, `2.0x`)** för 43"–85"-modeller med 100 % identiska proportioner.
  - Lägg till flera The Frame-TV-apparater parallellt i samma hem, eller byt mål-TV (IP-adress och upplösning) direkt i inställningarna utan att förlora kalender- och färgval.
- **Horisontell Familjematris & Namnsdagslogik:**
  - **Rader i svensk bokstavsordning (`A–Ö`):** Valda kalendrar sorteras automatiskt i bokstavsordning på sitt visningsnamn (t.ex. *Alexander* → *Elvira* → *Lina*) som namnkort ute till vänster, med respektive persons aktiviteter utritade horisontellt över 7 dagar utåt höger.
  - **Helgdagar i dagshuvudet:** Hjälpkalendrar som t.ex. *Svenska helgdagar* kan avmarkeras från att ta en egen rad – då färgas datumnumret rött och helgdagen visas som en diskret terrakottabricka högst upp i dagshuvudet.
  - **7-dagars Namnsdagsbarn (`calendar.*`):** Kopplas till valfri namnsdagskalender i Home Assistant (t.ex. en prenumererad ICS-kalender via *Remote Calendar* som `calendar.namnsdagar`) och tvättar automatiskt händelsetitlar som `Namnsdag: Malin, Malena` till `Malin, Malena` i både huvudrubriken och samtliga 7 dagshuvuden.
  - **Husets effekt & Arkitektonisk Elöversikt:** Övre raden visar realtidsmätare (**Ute**, **Inne**, **Husets effekt nu i `kW`** och **Elspotpris**), medan undre raden samlar **Köpt el idag (`kWh`)**, **Kostnad köpt el idag (`kr`)** och **Köpt el denna månad (`kWh`)** i en stilren sammanhållen elöversiktspanel med vertikala hårlinjeavdelare.
  - **Säsongsdetalj – Smygande skandinavisk hustomte:** I december (eller året runt om man vill) vandrar en liten 4x-supersamplad hustomte med varmt lysande smideslykta och träkälke med julklappar diskret längs sidhuvudets horisontlinje från vänster på morgonen till höger på kvällen – helt utan extra skärmblinkningar.
  - **Overflow-skydd:** Inga kort klipps av på mitten – om fler aktiviteter finns i en ruta än vad som ryms visas `+X till`.
- **Säker TV-livscykel utan störningar eller minnesläckage:**
  - **Strikt Art Mode-vakt:** Integrationen avbryter omedelbart utan att röra skärmen om familjen tittar på vanlig TV/streaming/HDMI (`get_artmode() != "on"`) eller om TV:n är avstängd, och synkar automatiskt bilden när TV:n återgår till Art Mode.
  - **Atomisk minnesstädning per TV:** Laddar upp ny `JPEG 4:4:4` (`quality=95, subsampling=0`) -> aktiverar bilden -> sparar nytt `content_id` per TV-host i `.storage` -> raderar föregående `MY_Fxxxx`-bild som integrationen laddat upp till samma TV. Rör aldrig användarens egna foton.
  - **Noll onödigt skärmblinkande:** Ett SHA-256-avtryck beräknas på allt visuellt innehåll (exklusive sidfotens klockslag `Uppdaterad HH:MM`). Ingen ny WebSocket-uppladdning sker om innehållet är oförändrat.

---

## Så fungerar arkitekturen under huven

1. **Icke-blockerande asynkron körning:** All bildrendering i Pillow och all token-filhantering mot `.storage` exekveras i trådpool via `hass.async_add_executor_job`.
2. **Smarta uppdateringstriggers:**
   - Periodiskt intervall (standard var 15:e minut, valbart `1–120` min).
   - Exakt dygnsskifte vid **midnatt (`00:00:05` lokal tid)** så att kolumnen `IDAG` och dagens namnsdagsbarn slår om direkt.
   - Händelsestyrd lyssnare på valda kalendrar, namnsdagsentitet och sensorer med **45 sekunders debounce**, samt automatisk synk när TV:n vaknar från standby.
3. **Isolerad parning per TV:** Varje TV-instans har eget `asyncio.Lock()`, egen parningstoken i `.storage/frame_art_calendar_<entry_id>_<host>_token.txt` och per-host `content_id`-historik i Home Assistants `Store`.

---

## Installation

### Via HACS (rekommenderas)
1. Öppna **HACS** i Home Assistant -> klicka på menyn uppe till höger -> **Anpassade arkiv (Custom repositories)**.
2. Ange repository-URL `https://github.com/AlleHj/frame_art_calendar` och välj kategori **Integration**.
3. Ladda ner **Väggkalender** och starta om Home Assistant.

### Manuell installation
1. Kopiera mappen `custom_components/frame_art_calendar` (inklusive undermappen `fonts/`) till `<config>/custom_components/frame_art_calendar/`.
2. Starta om Home Assistant.

---

## Konfiguration i Home Assistants gränssnitt

### 1. Lägg till en Samsung The Frame-TV
1. Se till att din Samsung The Frame-TV är påslagen (helst i Art Mode) så att du kan godkänna parningsfrågan med fjärrkontrollen vid första anslutningen.
2. Gå till **Inställningar -> Enheter och tjänster -> Lägg till integration** och sök efter **Väggkalender**.
3. Fyll i:
   - **Visningsnamn:** t.ex. `Väggkalender Köket`
   - **TV:ns IP-adress:** t.ex. `192.168.1.124`
   - **WebSocket-port:** `8002` (standard för Tizen Art Mode over SSL/WSS)
   - **Skärmupplösning:** `1920x1080` för 32" The Frame eller `3840x2160` för 43"–85" The Frame
   - **Konsttema:** `Nordiskt linne`, `Gallerivitt`, `Varm sand` eller `Kolgrå duk`
   - **Mediaspelarentitet för TV:n (valfri):** t.ex. `media_player.samsung_the_frame_32` för snabb detektering av när TV:n är helt avstängd.

### 2. Anpassa innehåll och utseende (Kugghjulet / Options Flow)
Klicka på **Konfigurera** på din `Väggkalender`-instans för att öppna inställningsmenyn:

1. **TV-anslutning & skärmupplösning:** Byt mål-TV (IP-adress), upplösning (`1920x1080` / `3840x2160`), digital passepartout (`Ingen` som standard för full skärmyta) eller kopplad `media_player`.
2. **Kalendrar & färgsättning:** Välj familjens `calendar.*`-entiteter och ange i nästa steg visningsnamn (t.ex. *Alexander*, *Elvira*, *Lina* – sorteras automatiskt `A–Ö`), skandinavisk accentfärg samt om kalendern ska visas som egen horisontell rad eller som helgdagsmarkering i dagshuvudet.
3. **Klimat, väder & namnsdagar:** Välj namnsdagskalender (föreslår automatiskt t.ex. `calendar.namnsdagar`), utetemperatur, väderentitet och innetemperatur med egna visningsnamn.
4. **Elförbrukning, elpris & kostnad:** Välj sensorer och egna visningsnamn för **husets effekt nu (`kW`)**, **elspotpris**, **köpt el idag (`kWh`)**, **kostnad köpt el idag (`kr`)** och **köpt el denna månad (`kWh`)**.
5. **Grafisk stil & uppdateringsintervall:** Byt konsttema, textstorlek (`Kompakt`, `Normal`, `Stor`), ISO-veckonummer, max antal synliga händelser per ruta, **smygande hustomte** (`Automatiskt i december`, `Alltid synlig`, `Avstängd`) och uppdateringsintervall.

---

## Exponerade Entiteter & Tjänster

För varje konfigurerad TV skapas en enhet med fem entiteter:

| Entitet | Typ | Beskrivning |
| :--- | :--- | :--- |
| `button.<namn>_uppdatera` | `button` | Renderar om kalendern direkt och laddar upp till TV:n (kringgår SHA-256-hashen, respekterar Art Mode-vakten). |
| `switch.<namn>_autosynk` | `switch` | Slår på eller pausar automatiska bakgrundsuppdateringar till TV:n (återställer sitt läge vid omstart). |
| `switch.<namn>_art_mode` | `switch` | Visar och styr Art Mode på TV:n. När den slås `on` aktiveras Art Mode och väntande kalenderbild synkas direkt. |
| `sensor.<namn>_status` | `sensor` (`enum`) | Diagnostikstatus: `synced`, `tv_watching_skipped`, `tv_offline`, `paused` eller `error`. |
| `image.<namn>_forhandsgranskning` | `image` | Direkt förhandsgranskning i full upplösning av den senast renderade kalenderbilden i minnet. |

### Attribut på `sensor.<namn>_status`
- `target_host`: Aktuell mål-TV:s IP-adress
- `resolution`: Aktiv upplösningsprofil (`1920x1080` eller `3840x2160`)
- `theme`: Vald konstpappersstil (`nordic_linen`, `gallery_white`, `warm_sand`, `charcoal_canvas`)
- `matte`: Vald digital passepartout (`none`, `modern_warm`, m.fl.)
- `nameday_today`: Dagens utlästa namnsdagsbarn (om konfigurerat)
- `last_pushed_at`: ISO-tidsstämpel för senaste lyckade bilduppladdning till TV:n
- `active_content_id`: Aktivt uppladdat `MY_Fxxxx`-ID på aktuell TV
- `event_count`: Antal sammanslagna kalenderhändelser i det aktuella 7-dagarsfönstret
- `pending_push`: `true` om en ny bild väntar på att TV:n ska återgå till Art Mode

### Tjänst: `frame_art_calendar.refresh`
Kan anropas mot valfri enhet/entitet i Väggkalender eller globalt för alla instanser:
- `entry_id` *(valfri)*: Specifikt `ConfigEntry`-ID.
- `force` *(boolean, standard `true`)*: Tvingar ny uppladdning även om innehållshashen är oförändrad.
- `force_art_mode` *(boolean, standard `false`)*: Växlar en påslagen TV till Art Mode innan bilden visas.

---

## Exempel på Lovelace-kort och Automationer

### Förhandsgranska väggkalendern i en Lovelace-vy
```yaml
type: picture-entity
entity: image.vaggkalender_koket_forhandsgranskning
show_name: false
show_state: false
tap_action:
  action: perform-action
  perform_action: button.press
  target:
    entity_id: button.vaggkalender_koket_uppdatera
```

### Morgonautomation: Aktivera Art Mode med färsk väggkalender kl. 06:30
```yaml
alias: "Köket – Väggkalender i Art Mode på morgonen"
triggers:
  - trigger: time
    at: "06:30:00"
conditions:
  - condition: state
    entity_id: media_player.samsung_the_frame_32
    state: "on"
actions:
  - action: frame_art_calendar.refresh
    target:
      entity_id: sensor.vaggkalender_koket_status
    data:
      force: true
      force_art_mode: true
```

---

## Pixel-exakt TV-förhandsgranskning i HTML (`preview/tv_preview.html`)

I repot finns en fristående förhandsgranskning i `preview/tv_preview.html` som bäddar in den **exakta `1920×1080` JPEG-bilden** direkt från produktionsmotorn `custom_components/frame_art_calendar/renderer.py` i alla 4 konstteman (*Varm sand*, *Nordiskt linne*, *Gallerivit* och *Mörk kolduk*) – inramad i en valbar Samsung The Frame-ram eller i 1:1 helskärmsläge.

Filen hålls automatiskt synkroniserad med koden när testsviten (`pytest`) körs, och kan även genereras om manuellt när som helst:

```bash
./.venv/bin/python preview/generate_tv_preview.py
```

---

## Licens

Detta projekt licensieras under **MIT License** – se [LICENSE](LICENSE). Medföljande typsnitt (*Instrument Serif* och *Plus Jakarta Sans*) distribueras under **SIL Open Font License 1.1** (`custom_components/frame_art_calendar/fonts/OFL.txt`).
