# E-paper Render (rodinný kalendář)

Malý server, který pro 9.7" e-paper (**SVERIO PaperBoard**, ED097TC2, 1200×825, 8 odstínů šedi) renderuje obrázek s **rodinným kalendářem a počasím** a vydává ho přes protokol kompatibilní s Živým obrazem. Firmware desky (`zivyobraz-fw`) se jen přesměruje na tento add-on místo `cdn.zivyobraz.eu`.

## Jak to funguje

```
e-paper (ESP32-S3)  --POST /index.php-->  tento add-on
                                             • kalendáře z Home Assistanta
                                             • počasí z Open-Meteo (bez klíče)
                                             • svátek z vestavěné tabulky
                                             • vykreslí PNG 1200×825 (8 šedí)
                    <---- PNG + "spi 60 min" ----
```

- `POST /index.php?timestampCheck=1` → hlavičky `Timestamp` (mění se jen při změně obsahu → deska zbytečně nepřekresluje) a `PreciseSleep` (sekundy spánku).
- `POST /index.php?timestampCheck=0` → tělo = PNG v přesném rozlišení panelu.
- `GET /` → tentýž obrázek pro náhled v prohlížeči (`http://<HA>:8099/`, `…/?refresh` vynutí překreslení).

Kalendáře se čtou z HA přes Supervisor (není potřeba žádný ruční token).

## Nastavení (Configuration)

| Volba | Výchozí | Popis |
|---|---|---|
| `lat`, `lon` | 49.627, 13.159 | poloha pro počasí (Open-Meteo) |
| `forecast_entity` | prázdné | předpověď z HA pro horní lištu a pro každý den (max. přes den / min. v noci): entita `weather.*`, nebo senzor s atributy `daily` a `current`; prázdné = Open-Meteo jen pro dnešek |
| `days` | 3 | kolik dní zobrazit (dnes/zítra/pozítří) |
| `refresh_minutes` | 60 | jak často se deska probouzí přes den |
| `night_from`, `night_to` | 23, 6 | v noci deska spí až do `night_to` |
| `calendars` | viz níže | mapování osoba → HA kalendář |

```yaml
calendars:
  - key: me
    entity: calendar.me
  - key: ema
    entity: calendar.ema
  - key: tobias
    entity: calendar.tobias
  - key: klara
    entity: ""          # zatím bez kalendáře; řádek zůstane prázdný
```

`key` je interní označení osoby (pořadí řádků: `me`, `ema`, `tobias`, `klara`).
Až Klára dostane kalendář, stačí doplnit jeho `entity`.

Každá osoba může mít kromě `entity` i volitelné pole **`ics`** — URL externího
iCalendar feedu (např. sdílený Outlook/Office365). Události z entity i z ICS se
sloučí do jednoho řádku. (Tajnou ICS URL dej do *Configuration*, ne do souboru.)


## Firmware desky

V `zivyobraz-fw` (prostředí `sverio_paperboard_epdiy`):
- `src/main.cpp`: `host` → IP tvého HA (např. `192.168.1.50`),
- přepnout na HTTP (build flag `USE_CLIENT_HTTP`) a port `8099`,
- zkompilovat a nahrát přes USB.

Před nahráním se doporučuje zálohovat stávající firmware (`esptool read_flash`).
