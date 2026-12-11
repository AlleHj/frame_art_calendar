# Framtida förbättringar & idébank – Väggkalender (`frame_art_calendar`)

Detta dokument samlar planerade idéer och framtida vidareutveckling för **Väggkalender** på Samsung The Frame. Alla förslag är utformade för att passa den skandinaviska **Editorial Fine Art Print**-estetiken utan att göra tavlan rörig, och med bibehållen SHA-256-hashning så att TV:n bara uppdateras när det visuella innehållet faktiskt ändras.

---

## 1. ✅ LÖST – 7-dagars väderprognos direkt i varje dagkolumn
- **Idé:** Eftersom en `weather.*`-entitet redan kan väljas i inställningarna kan veckoprognosen hämtas via Home Assistants tjänst `weather.get_forecasts` (`type: daily`).
- **Visuell design:** I varje dagkolumns sidhuvud (bredvid datum/veckodag för alla 7 dagar framåt) ritas en liten, 4x-supersamplad handritad väderikon tillsammans med förväntad dagstemperatur (t.ex. `3°` eller `14° / 7°`).
- **Värde i vardagen:** Man ser direkt vid frukostbordet vad det blir för väder på t.ex. barnens utomhusträning på måndag eller utflykten på lördag.
- **Berörda moduler:** `coordinator.py` (`weather.get_forecasts` + medtagande i SHA-256-fingeravtrycket per dag), `renderer.py` (kompakt väderbricka i dagshuvudet).

---

## 2. ✅ LÖST – Elpris-kvartarna i snygg graf längst ner i kalendern
- **Idé:** Om den valda elprissensorn exponerar dagens tim- eller kvartspriser i sina attribut (t.ex. `elpris_kvart`, Nordpool eller liknande elprisintegrationer) läses hela dygnets priskurva in.
- **Visuell design:** Inuti eller precis under *Elpris*-kapseln i sidhuvudet ritas en liten, silkeslen 4x-supersamplad linjegraf (*sparkline*) över dygnets prisprofil, med en tydlig markörprick för **aktuell timme/kvart** samt diskret färgskiftning vid dygnets pristopp respektive lägsta nivå.
- **Värde i vardagen:** Familjen ser på en sekund från köket om elen är billig just nu eller om en pristopp väntar till middagen.
- **Berörda moduler:** `coordinator.py` (parsning av prislistor i sensorattribut + normalisering till 24 eller 96 punkter), `renderer.py` (`_draw_spot_price_sparkline`).

---

## 3. Automatiskt Dag- & Kvällstema (följer solen)
- **Idé:** Ett nytt valbart temaläge i **Grafisk stil & uppdateringsintervall**, t.ex. *Automatiskt (Dag / Kväll enligt solen)* med val av dagtema respektive kvällstema.
- **Funktion:** Lyssnar på `sun.sun` (`above_horizon` / `below_horizon`) eller fasta klockslag:
  - **Dagtid:** Visar ett ljust konstpapperstema som *Nordiskt linne* eller *Varm sand*.
  - **Efter solnedgång:** Växlar mjukt till *Varm sand* eller *Mörk kolduk* så att TV-skärmen aldrig bländar i ett dämpat vardagsrum/kök på kvällen, och växlar tillbaka på morgonen.
- **Berörda moduler:** `const.py`, `config_flow.py` (`appearance`), `coordinator.py` (tillståndslyssnare på `sun.sun` så att skiftet sker direkt vid soluppgång/solnedgång).

---

## 4. Levande årstider & svenska högtider längs horisontlinjen
- **Idé:** Bygga vidare på den smygande skandinaviska hustomten längs sidhuvudets fria horisontlinje (`header_divider_y`) så att kalendern kan fira hela det svenska året med samma subtila, handtecknade konsttryckskänsla.
- **Exempel på automatiska säsongsvinjetter:**
  - **December:** Den vandrande skandinaviska hustomten med lykta och träkälke *(redan implementerad!)*.
  - **Allmänna svenska flaggdagar & familjens födelsedagar:** En liten stilren bordsflagga / svensk vimpel på horisontlinjen.
  - **Påskveckan:** En diskret skandinavisk påskhare eller björkris med fjädrar.
  - **Midsommarveckan:** En liten klassisk midsommarstång med lövkransar.
  - **Halloween (slutet av oktober):** En liten varmt lysande pumpalykta.
  - **Årstidsväder:** Ett par virvlande höstlöv i oktober, eller ett par pyttesmå snöflingor när utetemperatursensorn visar under `0 °C`.
- **Styrning:** Utöka rullgardinslistan i `OptionsFlow` (*Säsongsdetaljer längs horisonten: Automatiskt efter årstid & högtid / Endast hustomte i december / Avstängd*).
- **Berörda moduler:** `const.py`, `config_flow.py`, `coordinator.py`, `renderer.py`.

---

## 5. Smarta handritade mikroikoner på händelsekorten
- **Idé:** Analysera händelsetiteln på svenska och rita en pytteliten, tunn 4x-supersamplad linjeikon (i samma accentfärg som familjemedlemmens rad) precis framför händelsens titel eller tidsrad.
- **Exempel på kategorier och nyckelord:**
  - **Sport & träning** (*Fotboll, Träning, Gymnastik, Dackegymnastik, Innebandy, Match, Gym*): liten rörelse-/bollikon.
  - **Simning & bad** (*Simskola, Badhus, Simhall*): liten mjuk vågikon.
  - **Vård & hälsa** (*Tandläkare, Vårdcentral, Logoped, BVC, Läkare, Frisör*): litet kors/hjärta.
  - **Firande** (*Kalas, Födelsedag, Fest, Middag*): liten stjärna/tårta (utöver redan befintlig födelsedagsmarkering på heldagar).
  - **Hem & vardag** (*Sophämtning, Återvinning, Städ, Tvätt*): litet blad/kärl.
  - **Resa & utflykt** (*Resa, Tåg, Flyg, Semester, Hotell*): liten resväska.
- **Berörda moduler:** `renderer.py` (ren visuell nyckelordsmappning + små vektorikoner i Pillow utan externa ikonfiler).

---

## 6. Nedräkningsbricka till något familjen längtar efter
- **Idé:** En valfri liten galleribricka i sidhuvudet eller sidfoten som räknar ner dagar till en kommande höjdpunkt.
- **Två lägen:**
  1. **Automatiska höjdpunkter** (visas t.ex. när det är ≤ 21 dagar kvar till *Julafton*, *Nyårsafton*, *Midsommarafton* eller *Sommarlov*).
  2. **Eget måldatum + valfri text i inställningarna** (t.ex. `2027-06-15` + `"Spanienresan"` → visar `✦ 18 dagar till Spanienresan`, och på själva dagen `✦ Idag: Spanienresan!`).
- **Berörda moduler:** `const.py`, `config_flow.py`, `coordinator.py`, `renderer.py`.

---

## 7. "Kom ihåg / Veckans notis" från en `todo.*`-lista i Home Assistant
- **Idé:** Möjlighet att koppla en valfri `todo.*`-entitet i Home Assistant (t.ex. *Familjens kom-ihåg*, *Att ta med till skolan* eller *Veckans fokus*).
- **Visuell design:** Hämtar de 3–5 översta ej avklarade punkterna via `todo.get_items` och presenterar dem som en luftig, horisontell kom-ihåg-rad längst ner ovanför sidfoten (med små diskreta kryssrutor `☐`).
- **Värde i vardagen:** Lägger någon till *"Ta med matsäck på torsdag"* i Home Assistant-appen på mobilen dyker det upp på väggtavlan efter 45 sekunders debounce.
- **Berörda moduler:** `const.py`, `config_flow.py`, `coordinator.py` (`todo.get_items` + state-lyssnare på `todo.*`-entiteten), `renderer.py`.

---

## 8. Direktstyrning av Samsung The Frames Konstläge, Ljusstyrka & Sovschema från Home Assistant
- **Bakgrund:** Samsung The Frames lokala Art Mode WebSocket-API (`SamsungTVAsyncArt` på port `8002`) stödjer direktstyrning av tavlans inbyggda sensorer och bildinställningar.
- **Möjliga funktioner att bygga in i `tv_client.py` och som Home Assistant-entiteter / inställningar:**
  1. **Styra Nattläge (`set_brightness_sensor_setting`):** Switch eller inställning i Home Assistant för att hålla TV:ns inbyggda *Nattläge* avstängt så att skärmen inte släcks i förtid när mysbelysningen tänds på kvällen.
  2. **Styra Viloläge efter / Rörelsetimer (`set_motion_timer`):** Väljare (`select`-entitet) i Home Assistant med valen `Av`, `5 min`, `15 min`, `30 min`, `1 tim`, `2 tim`, `4 tim`.
  3. **Styra tavlans ljusstyrka & färgtemperatur (`set_brightness` `0–10`, `set_color_temperature` `-5..5`):** Exponera som `number`-entiteter i Home Assistant – perfekt för att automatiskt sänka tavlans ljusstyrka på kvällen så den ser ut som ett äkta, varmt belyst konsttryck på väggen!
  4. **Automatiskt bildspelslås (`set_auto_rotation_status(0)` / `set_slideshow_status(0)`):** Säkerställa vid bildpush att TV:ns inbyggda bildspel/autorotation är avstängd så att TV:n aldrig roterar bort från kalenderbilden.
  5. **Inbyggt Natt-/Sovschema (t.ex. `23:00–06:00`):** Möjlighet att låta integrationen själv släcka skärmen på natten och väcka TV:n via Wake-on-LAN (`CONF_MAC`) + växla till Konstläge med färsk kalenderbild på morgonen.
- **Berörda moduler:** `tv_client.py`, `select.py` / `number.py` / `switch.py`, `config_flow.py`, `coordinator.py`.

---

## 9. ✅ LÖST – Sammanhängande flerdagarsband ("Spanning bars") för lov, resor & läger
- **Idé:** När en händelse i en familjemedlems kalender sträcker sig över flera sammanhängande dagar (t.ex. *Sportlov mån–fre*, *Konferens ons–tors* eller *Fotbollsläger lör–sön*) kopplas dagarna ihop istället för att upprepas som fristående kapslar i varje dagruta.
- **Visuell design:** Ett obruten, horisontellt 4x-supersamplat band spänner sammanhängande från startkolumn till slutkolumn i personens rad (med rundade hörn i start-/slutändan och raka avslut om händelsen fortsätter utanför 7-dagarsfönstret).
- **Värde i vardagen:** Ger betydligt lugnare layout på 2–3 meters avstånd och frigör höjdutrymme för övriga tider under veckan.
- **Berörda moduler:** `coordinator.py` (spårning av flerdagarsintervall `span_start` / `span_end` per rad), `renderer.py` (horisontell bandrendering över kolumngränserna).

---

## 10. "Hela familjen"-sammanslagning (slipp upprepade kopior av samma händelse)
- **Idé:** Om exakt samma bokning (matchande normaliserad titel + start-/sluttid, t.ex. *"Mormors kalas 14:00"*) finns inlagd i tre eller fler familjemedlemmars kalendrar samma dag slås de samman automatiskt.
- **Visuell design:** Visas som ett gemensamt, tydligt **"Hela familjen"-kort** (t.ex. i en översta gemensam familjerad eller med samtliga deltagares skandinaviska färgprickar på rad) istället för att samma text dupliceras i varje persons rad nedåt i samma dagkolumn.
- **Styrning:** Valbar switch/tröskel i `OptionsFlow` (t.ex. *Slå ihop gemensamma familjehändelser när ≥ 3 personer delar samma bokning*).
- **Berörda moduler:** `const.py`, `config_flow.py`, `coordinator.py` (korsradig dubblettdetektering), `renderer.py`.

---

## 11. ✅ LÖST – Levande tidsfokus under dagen i *IDAG*-kolumnen
- **Idé:** Låta dagens kolumn (`IDAG`) spegla var på dygnet familjen befinner sig just nu i takt med naturliga uppdateringar.
- **Visuell design:**
  - Tidsatta händelser idag vars sluttid **redan har passerat** får en mjukt nedtonad textkontrast och en diskret liten bock (`✓`).
  - **Pågående eller nästkommande händelse idag** lyfts fram med skarp kontrast och en liten varm accentprick.
- **Hash-hänsyn:** Innehållshashen ändras endast när en tidsatt händelse på dagens datum faktiskt passerar sin start- eller sluttid (inga onödiga bilduppladdningar mellan händelser).
- **Berörda moduler:** `coordinator.py` (beräkning av tidsstatus `past` / `active` / `upcoming` för dagens händelser + exakt timer vid händelseslut), `renderer.py`.

---

## 12. Direktmeddelande / "Post-it" på väggtavlan (`text.*`-entitet & tjänst i Home Assistant)
- **Idé:** Exponera en `text.*`-entitet i Home Assistant (samt en tjänst `frame_art_calendar.set_message`) där vem som helst i familjen – via mobilen, en dashboard eller röststyrning – kan skriva ett kort meddelande till väggtavlan.
- **Visuell design:** Om texten inte är tom (t.ex. *"Glöm inte gympapåsen imorgon!"*) ritas en stilren liten gallerinotis i kursiv serif (*Instrument Serif Italic*) med varm inramning i sidhuvudet eller nederkanten. Är fältet tomt syns ingen ruta alls.
- **Livscykel:** Stöd för `RestoreEntity` samt valfri automatisk rensning vid midnatt (*Rensa dagens notis kl. 00:00*).
- **Berörda moduler:** `text.py` (ny plattform), `const.py`, `config_flow.py`, `coordinator.py`, `renderer.py`, `services.yaml`.

---

## 13. ✅ LÖST – "Gäst- / Konstrepris-läge" med en switch
- **Idé:** En dedikerad `switch.*`-entitet i Home Assistant (*Gästläge / Visa konstverk*). När ni får middagsgäster och vill dölja familjens tider och elförbrukning för kvällen slår man på switchen.
- **Funktion:**
  - När *Gästläge* aktiveras pausas kalenderuppladdningarna och `tv_client.py` växlar The Frame till ett valt befintligt konstverk/favoritfoto på TV:n (utan att radera konstverket!).
  - När *Gästläge* slås av – eller automatiskt vid midnatt / kl. `06:00` nästa morgon – återtar Väggkalendern skärmen och visar den uppdaterade kalendern.
- **Berörda moduler:** `switch.py`, `tv_client.py` (`available` / `select_image` för sparat konstverks-ID), `coordinator.py`, `config_flow.py`.

---

## 14. Automatisk åldersuträkning & festmarkering på födelsedagar
- **Idé:** Om en födelsedagshändelse innehåller födelseår i titel eller beskrivning (t.ex. *"Vera (2018)"* eller `"Född: 2018"`) räknar komponenten automatiskt ut hur många år personen fyller det aktuella datumet.
- **Visuell design:**
  - Skriver ut åldern stilrent direkt på födelsedagskapseln, t.ex. **`Vera 8 år`**.
  - Om namnet matchar en av familjemedlemmarnas egna rader får personens namnetikett i vänsterkolumnen dessutom en liten diskret feststjärna/flaggdetalj under hela födelsedagsdygnet.
- **Berörda moduler:** `coordinator.py` (årtalsparsning från `summary`/`description`), `renderer.py`.

---

## 15. ✅ LÖST – Valbar tidshorisont (5, 7 eller 14 dagar)
- **Idé:** Gör antalet visade dagar valbart under **Grafisk stil & uppdateringsintervall** i `OptionsFlow`.
- **Alternativ:**
  - **5 dagar:** Extra breda kolumner och större text för mindre skärmar (t.ex. 32" på längre avstånd).
  - **7 dagar (standard):** Nuvarande rullande sjudagarsvy.
  - **14 dagar (tvåveckorsvy):** Kompakt översikt (t.ex. två rader/sektioner eller smala 4K-kolumner på 55"–85" The Frame) för familjer som vill se även nästa vecka i förväg.
- **Berörda moduler:** `const.py`, `config_flow.py`, `coordinator.py` (dynamisk `window_days`), `renderer.py` (dynamisk kolumnbreddsberäkning).

---

## 16. ✅ LÖST – Valfri sorteringsordning för familjeraderna (Bokstavsordning A–Ö eller egen ordning)
- **Idé:** En inställning (switch eller rullgardinsval) under **Kalendrar & färgsättning** i `OptionsFlow`: *Sortera kalendrar i bokstavsordning (A–Ö)* (`True` som standard).
- **Funktion:**
  - **På (standard):** Raderna till vänster sorteras automatiskt enligt svensk alfabetisk ordning (`A–Z, Å, Ä, Ö`).
  - **Av (egen ordning):** Raderna visas uppifrån och ned i exakt den ordning användaren själv har valt/lagt till kalendrarna i `CONF_CALENDARS` (perfekt om man t.ex. vill ha *föräldrarna överst och barnen i åldersordning*).
- **Teknisk notis:** Home Assistants `EntitySelector(multiple=True)` bevarar listordningen i `CONF_CALENDARS`. Både `coordinator.py` och `_normalize_and_sort_person_rows(...)` i `renderer.py` behöver respektera flaggan `sort_alphabetically: bool = True` (samt inkludera den faktiska radordningen i SHA-256-hashen).
- **Berörda moduler:** `const.py`, `config_flow.py` (`calendars`), `coordinator.py`, `renderer.py`, `strings.json` / `translations/`.

---

## 17. ✅ LÖST – Raden "Gemensam" – familjens neutrala rad för schema, läxor \& annat
- **Idé:** En egen, färglös rad **längst ner** (alltid sist, oberoende av A–Ö-sorteringen) som matas från **exakt en** valfri kalender – t.ex. en *Local Calendar* i Home Assistant som heter *Gemensam*. Där kan man lägga in skoltider (som veckovis återkommande händelser), läxor, saker att ta med eller vad som helst – även för personer som inte har någon egen kalender kopplad.
- **Synlighet:** Är ingen kalender kopplad till *Gemensam* visas raden inte alls.
- **Inställningar** (nytt avsnitt *Gemensam* i `OptionsFlow`):
  - `EntitySelector(domain="calendar")` – en (1) kalender, valfri.
  - **Radnamn** – standard `Gemensam`, kan ändras fritt.
  - **Max antal händelser per dag** för raden (se punkt 18).
  - **Dölj schema på röda dagar \& lov** (`True` som standard).
- **Visuell design (helt utan personfärger):**
  - Ritas i papperstemats bläckfärg med en mjukt tonad bakgrund och en tunn **dubbel hårlinje** ovanför, så att raden upplevs som en egen sektion.
  - Vänsterkolumnens namnkort visar radnamnet med en liten handritad 4x-supersamplad ikon (hus / samlade prickar).
  - **Automatiska underrubriker i varje dagruta** (små versaler + tunn linjeikon), styrda av nyckelord i titeln. En rubrik visas bara om den har innehåll:
    | Rubrik | Ikon | Nyckelord (exempel) |
    |---|---|---|
    | **SCHEMA** | Skolhus | skola, fritids, förskola |
    | **LÄXOR** | Penna | läxa, prov, glosor, läsläxa |
    | **TA MED** | Ryggsäck | matsäck, gympakläder, ombyte, utflykt |
    | **ÖVRIGT** | Liten ring | allt annat |
  - **Namnkonvention `Namn: text`:** Börjar titeln med ett namn följt av kolon (t.ex. `Vera: Skola`) skrivs namnet i fetstil med kapitäler (`VERA`) följt av texten. Titlar utan kolon visas oförändrade.
  - **Smart ihopslagning:** Samma aktivitet med samma tid för flera namn slås ihop till en rad, t.ex. `Vera, Olle · 08:10–14:30`.
  - Heldagshändelser (t.ex. läxor) listas utan tid, tidsatta med kompakta tabellsiffror (`08:10–14:30`).
- **Lov \& röda dagar:** Händelser i kategorin *SCHEMA* döljs automatiskt på röda dagar samt dagar med heldagshändelse innehållande *lov*, *studiedag* eller *ledig* (i Gemensam-kalendern eller helgdagskalendern) – man slipper ta bort varje lovdag ur den återkommande serien.
- **Exempel på en dagruta:**
  ```
  🏫 SCHEMA
     VERA, OLLE   08:10–14:30
     ELSA         08:30–13:40
  ✎ LÄXOR
     VERA  Glosor kap. 3
  ◦ ÖVRIGT
     Matsäck till utflykten
  ```
- **Hash:** Radnamn, kategoriserade/sammanslagna poster och dolda lovdagar ingår i SHA-256-fingeravtrycket.
- **Berörda moduler:** `const.py` (`CONF_SHARED_CALENDAR`, `CONF_SHARED_LABEL`, `CONF_SHARED_MAX_EVENTS`, `CONF_SHARED_HIDE_ON_HOLIDAYS`, nyckelordstabeller), `config_flow.py` (nytt steg `shared`), `coordinator.py` (hämtning, `Namn:`-parsning, kategorisering, sammanslagning, lovfilter, hash), `renderer.py` (`_render_shared_day_cell` + ikoner), `strings.json` / `translations/`, `preview/generate_tv_preview.py`.

---

## 18. ✅ LÖST – Max antal händelser per dag – inställbart per kalender (inkl. Gemensam)
- **Bakgrund:** Idag styrs antalet synliga händelser per personruta och dag av en global inställning (`max_events_per_day`, standard `8`, under *Grafisk stil*) i kombination med tillgänglig radhöjd – i praktiken är det radhöjden som begränsar, och alla personrader får exakt lika hög höjd.
- **Idé:** Flytta gränsen till varje kalender. I `async_step_calendar_detail` (per kalender) samt i *Gemensam*-steget läggs fältet **Max antal händelser per dag** till (`NumberSelector` `1–8`, box). Gränsen kan alltså skilja sig mellan kalendrarna.
- **Standardvärde:** **2** händelser per dag för personkalendrar och **4** för *Gemensam* (som har mer innehåll under sina underrubriker). Kalendrar utan sparat värde använder standardvärdet.
- **Smart radhöjd (viktad fördelning):** Radhöjden fördelas proportionellt mot varje rads inställda max (och om möjligt faktiskt behov under veckan) istället för lika delning. En kalender med max `1` får en låg rad och frigör höjd åt t.ex. en förälder med max `4` – inget tomt utrymme slösas.
- **Overflow:** Döljs händelser visas som idag den diskreta texten `+N till` längst ner i rutan.
- **Den globala inställningen** `max_events_per_day` under *Grafisk stil* tas bort (används endast som migreringsvärde).
- **Berörda moduler:** `const.py` (`CONF_CAL_MAX_EVENTS`), `config_flow.py` (`calendar_detail`, `shared`, borttag i `appearance`, migrering), `coordinator.py` (max per `RenderPersonRow` + hash), `renderer.py` (viktad `row_h` + max per cell i `_render_person_day_cell`), `strings.json` / `translations/`.

---

## 19. ✅ LÖST – Omedelbar bild till TV:n efter omstart av Home Assistant
- **Problem idag:** Första uppdateringen körs under uppstarten innan kalendrar och sensorer är laddade. När entiteterna sedan blir tillgängliga startar varje tillståndsändring om **45 sekunders debounce**, vilket gör att bilden dröjer efter omstart.
- **Lösning:**
  - Använd `homeassistant.helpers.start.async_at_started` för att köra en **tvingad uppdatering direkt** när Home Assistant är helt startat (alla kalendrar och sensorer finns).
  - Tillståndsändringar som sker innan HA är startat ska **inte** starta debounce-timern.
  - **Oförändrad bild:** Om innehållshashen är densamma som senast skickad och bilden redan finns på TV:n görs bara ett snabbt `select_image` på befintligt `content_id` istället för ny uppladdning (sparar tid och TV:ns lagring).
  - **TV avstängd:** Bilden markeras som väntande (`pending_push`) och skickas automatiskt när TV:n vaknar, som idag.
- **Berörda moduler:** `__init__.py` / `coordinator.py` (`async_at_started`, uppstartsflagga för debounce), `tv_client.py` (`async_select_existing_image`).

---

## Tekniska principer att behålla vid implementation
- **100 % svenska** i både renderad grafik, entitetsnamn, attribut och `strings.json` / `translations/`.
- **4x supersampling (`LANCZOS`)** på alla nya vektorikoner, grafer, kapslar och vinjetter, samt JPEG 4:4:4 (`quality=95, subsampling=0`).
- **SHA-256-innehållshash** i `coordinator.py`: all ny visuell data ska ingå i `compute_content_hash(...)` (avrundad till visningsprecision) så att onödiga WebSocket-uppladdningar undviks.
- **Pixel-exakt HTML-förhandsgranskning (`preview/tv_preview.html`):** Varje ny visuell funktion som byggs in i `renderer.py` ska inkluderas i visningsunderlaget i `preview/generate_tv_preview.py` (som även körs automatiskt via `tests/test_tv_preview.py` vid `pytest`) så att `preview/tv_preview.html` alltid visar exakt hur TV-skärmen ser ut.
- **Full CI-kompatibilitet** enligt `AGENTS.md`: `hassfest`, `ruff`, `mypy` och `pytest` med 0 varningar och orörd `.github/`.
