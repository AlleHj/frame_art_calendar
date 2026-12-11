![Version](https://img.shields.io/badge/version-0.2.0-blue.svg)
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
  - **Valbar tidshorisont (5, 7 eller 14 dagar):** Välj 5 dagar för extra breda kolumner på mindre skärmar, 7 dagar (standard) eller 14 dagar för en kompakt tvåveckorsöversikt.
  - **Valfri radsortering (`A–Ö` eller egen ordning):** Sortera familjeraderna automatiskt i svensk bokstavsordning (`A–Ö`, standard) eller behåll exakt den ordning du själv valt kalendrarna i.
  - **Daglig väderprognos i varje dagkolumn:** Hämtar automatiskt veckoprognos via `weather.get_forecasts` (`type: daily`) och ritar en liten 4x-supersamplad väderikon + temperatur i varje dagshuvud.
  - **Sammanhängande flerdagarsband ("Spanning bars"):** Lov, resor och läger över 2 eller fler dagar kopplas ihop till ett obrutet, 4x-supersamplat horisontellt band över kolumngränserna.
  - **Levande tidsfokus i *IDAG*-kolumnen:** Passerade tidsatta händelser idag tonas ned mjukt med en diskret bock (`✓`), medan pågående eller nästkommande händelse lyfts fram med varm accentprick och exakt övergångstimer.
  - **Raden "Gemensam" (schema, läxor, ta med & övrigt):** En färglös, neutral sektion allra längst ner (avskild med dubbel hårlinje) som matas från en valfri kalender med automatiska underrubriker (`SCHEMA`, `LÄXOR`, `TA MED`, `ÖVRIGT`), `Namn: text`-formatering, smart ihopslagning (`VERA, OLLE · 08:10–14:30`) och automatiskt lov-/helgdagsfilter för `SCHEMA`.
  - **Elpris-kvartsgraf längst ner i kalendern:** När elprissensorn exponerar dagens kvartspriser (96 punkter) eller timpriser (24 punkter) trycks matrisen ihop lagom mycket och en 4x-supersamplad elprisgraf ritas i full bredd längst ner ovanför sidfoten med färgkodade prisnivåer och tydlig markör för aktuell kvart/timme.
  - **Max antal händelser per dag – per kalender:** Varje kalender (inklusive *Gemensam*) har en egen gräns (`1–8`, standard `2` för personkalendrar och `4` för *Gemensam*) med smart viktad radhöjd.
  - **Omedelbar bild efter omstart av Home Assistant:** Kör direkt uppstartssynk via `async_at_started` (utan 45 s debounce-dröjsmål) och väljer befintlig bild på TV:n direkt om innehållshashen är oförändrad.
  - **Gäst- / Konstrepris-läge (`switch.<namn>_gastlage`):** Pausar kalenderuppladdningar och växlar The Frame till ett befintligt konstverk på TV:n (utan att radera det) när ni har gäster, och återtar kalendern automatiskt när switchen slås av eller kl. `06:00` nästa morgon.
  - **Smart viktad radhöjd:** Radhöjden fördelas proportionellt mot varje rads vikt = `max(1, min(radens max, flest händelser någon dag i veckan))`. En kalender med max `1` (eller en lugn vecka) får en låg rad och frigör höjd åt t.ex. en förälder med max `4`, med en rimlig minsta radhöjd och utan att någonsin överskrida tillgänglig yta.
  - **Overflow-skydd:** Inga kort klipps av på mitten – om fler aktiviteter finns i en ruta än vad som ryms eller än kalenderns max visas `+X till`.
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

1. **TV-anslutning & skärmupplösning:** Byt mål-TV (IP-adress), upplösning (`1920x1080` / `3840x2160`), digital passepartout (`Ingen` som standard för full skärmyta), kopplad `media_player` eller valfritt konstverks-ID för **Gästläge**.
2. **Kalendrar & färgsättning:** Välj familjens `calendar.*`-entiteter, välj om raderna ska sorteras **A–Ö** eller behålla egen ordning, och ange i nästa steg visningsnamn, skandinavisk accentfärg, egen rad/helgdagsmarkering samt **Max antal händelser per dag** (`1–8`, standard `2`) för just den kalendern.
3. **Gemensam (schema, läxor & övrigt):** Koppla en valfri kalender för familjens neutrala rad längst ner, ange radnamn (`Gemensam`), max antal rader per dag (`1–8`, standard `4`) och om `SCHEMA` ska döljas automatiskt på röda dagar & lov.
4. **Klimat, väder & namnsdagar:** Välj namnsdagskalender (föreslår automatiskt t.ex. `calendar.namnsdagar`), utetemperatur, väderentitet (ger även daglig väderprognos i dagkolumnerna) och innetemperatur med egna visningsnamn.
5. **Elförbrukning, elpris & kostnad:** Välj sensorer och egna visningsnamn för **husets effekt nu (`kW`)**, **elspotpris** (ger även 96-kvarts/24-timmars elprisgraf längst ner om sensorn har prisattribut), **köpt el idag (`kWh`)**, **kostnad köpt el idag (`kr`)** och **köpt el denna månad (`kWh`)**.
6. **Grafisk stil & uppdateringsintervall:** Byt konsttema, textstorlek (`Kompakt`, `Normal`, `Stor`), **tidshorisont (`5`, `7` eller `14` dagar)**, ISO-veckonummer, **smygande hustomte** (`Automatiskt i december`, `Alltid synlig`, `Avstängd`) och uppdateringsintervall.

---

## Exponerade Entiteter & Tjänster

För varje konfigurerad TV skapas en enhet med sex entiteter:

| Entitet | Typ | Beskrivning |
| :--- | :--- | :--- |
| `button.<namn>_uppdatera` | `button` | Renderar om kalendern direkt och laddar upp till TV:n (kringgår SHA-256-hashen, respekterar Art Mode-vakten). |
| `switch.<namn>_autosynk` | `switch` | Slår på eller pausar automatiska bakgrundsuppdateringar till TV:n (återställer sitt läge vid omstart). |
| `switch.<namn>_art_mode` | `switch` | Visar och styr Art Mode på TV:n. När den slås `on` aktiveras Art Mode och väntande kalenderbild synkas direkt. |
| `switch.<namn>_gastlage` | `switch` | Gäst- / Konstrepris-läge: pausar kalendern och visar ett befintligt konstverk på The Frame (återgår automatiskt kl. 06:00 eller när switchen slås av). |
| `sensor.<namn>_status` | `sensor` (`enum`) | Diagnostikstatus: `synced`, `tv_watching_skipped`, `tv_offline`, `paused`, `guest_mode` eller `error`. |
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
