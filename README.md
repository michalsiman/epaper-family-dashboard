# E-paper rodinný kalendář pro Home Assistant

Samostatně hostovaný **rodinný kalendář + počasí** na 9,7" e-ink displeji,
napájený z Home Assistanta. Displej si každou hodinu stáhne hotový obrázek
z malého Home Assistant **add-onu**, který ho vykreslí z kalendářů a senzorů
v HA — **bez cloudu**.

![náhled displeje](docs/screenshot.png)

> Jména, kalendáře a entity na screenshotu i v configu jsou **smyšlené ukázky**.

## Hardware

- **Deska / displej:** [SVERIO PaperBoard 9.7" set (Pájeníčko)](https://pajenicko.cz/chytry-epaper-set-pro-zivy-obraz-sverio-paperboard-9.7-s-bilym-rameckem)
  - MCU **ESP32-S3** (8 MB PSRAM, 16 MB flash), WiFi
  - e-paper panel **ED097TC2**, **1200×825 px**, 8 odstínů šedi (`8G`), 16bit paralelní rozhraní
  - ovladač **[EPDIY](https://github.com/Pajenicko/epdiy)**, baterie 5000 mAh, deep-sleep
  - USB-serial převodník **CH340** (`/dev/ttyUSB0`), spolehlivý flash jen na 115200 Bd
- Home Assistant (OS) jako server pro add-on

## Vychází ze „Živého obrazu"

Firmware desky je **fork [MultiTricker/zivyobraz-fw](https://github.com/MultiTricker/zivyobraz-fw)**
(projekt [Živý obraz / zivyobraz.eu](https://zivyobraz.eu), licence CC BY-NC-SA 4.0).
Deska sama nic nerenderuje — jen stáhne hotové PNG přes HTTP a zobrazí ho.
Tenhle projekt využívá přesně tohle chování, jen:

1. **přesměruje firmware** z `cdn.zivyobraz.eu` na vlastní add-on v domácí síti
   (plain HTTP, vlastní port), a
2. nahradí cloudový renderer **vlastním add-onem**, který obrázek složí
   z Home Assistanta, Open-Meteo a tabulky českých svátků.

Konkrétní zásahy do firmwaru jsou v [`firmware/zivyobraz-fw.patch`](firmware/zivyobraz-fw.patch),
viz [`firmware/README.md`](firmware/README.md).

## Jak to funguje

```
 e-paper (ESP32-S3, upravený zivyobraz-fw)
    │  každou hodinu: probuzení → WiFi → POST /index.php
    ▼
 HA add-on „epaper-render" (Docker v HA OS)
    • kalendáře z Home Assistanta (přes Supervisor token)
    • počasí z Open-Meteo (bez API klíče)
    • aktuální teploty z HA entit
    • české svátky (offline tabulka)
    • vykreslí PNG 1200×825 (8 šedí, Pillow)
    ◀──── PNG + hlavička „spi 60 min" ────
```

- `POST /index.php?timestampCheck=1` → hlavičky `Timestamp` (mění se jen při
  změně obsahu → deska zbytečně nepřekresluje) a `PreciseSleep` (sekundy spánku).
  SVERIO (single-page EPDIY) čte obrázek **ze stejného spojení** hned za hlavičkami,
  proto server vrací hlavičky **i PNG** v jedné odpovědi.
- `GET /` → tentýž obrázek pro náhled v prohlížeči (`http://<HA>:8099/`, `…/?refresh`).

## Funkce

- Moderní full-bleed vzhled (Open Sans), **4 dny** (dnes/zítra/pozítří/+den)
- Řádky osob s **emoji avatary**, počasí, aktuální teploty, **svátek dnes i zítra**
- **Více zdrojů na osobu** — HA kalendářová entita a/nebo externí **iCalendar (.ics)**
  URL (např. sdílený Outlook/Office365), sloučené do jednoho řádku
- **Adaptivní hustota** — den s hodně událostmi se vysází menším písmem a těsněji,
  ať se vejdou (jinak „+N dalších"); den s málo událostmi zůstane velký
- **Varování „data nejsou aktuální"** přímo na displeji, když se deska 2 h
  nepřipojí k serveru (aby nikdo nekoukal na stará data)
- **Telemetrie do HA** — add-on z toho, co deska posílá, vytvoří senzory
  baterie / napětí / signál / teplota / čas poslední aktualizace
- Diagnostika: `GET /status` (JSON s posledním requestem desky)

## Instalace

### 1) HA add-on

1. Zkopíruj složku `addon/epaper-render` do `/addons` v Home Assistantu
   (přes Samba / SSH / File editor), ať vznikne `/addons/epaper-render/config.yaml`.
2. Nastavení → Add-ony → ⋮ → *Reload* (nebo `ha store reload` v terminálu).
3. V *Local add-ons* nainstaluj **E-paper Render**, uprav *Configuration*
   (poloha, kalendáře, entity) a spusť. Detaily v [`addon/epaper-render/DOCS.md`](addon/epaper-render/DOCS.md).
4. Ověř: `http://<IP_HA>:8099/` zobrazí vykreslený obrázek.

### 2) Firmware desky

Viz [`firmware/README.md`](firmware/README.md): naklonovat upstream, aplikovat
patch, nastavit IP svého HA a port, přeložit prostředí `sverio_paperboard_epdiy`
(PlatformIO) a nahrát přes USB. Novou WiFi deska řeší vlastním portálem
(AP `INK_<MAC>`, heslo `zivyobraz`).

## HA senzory (telemetrie)

`sensor.epaper_battery` (%), `…_battery_voltage` (V), `…_signal` (dBm),
`…_temperature` (°C), `…_last_update` (čas). Obnovují se při každém probuzení desky.
Pozn.: stavy vytvořené přes REST API nepřežijí restart HA, ale obnoví se dalším pollem.

## Nástroje

- `tools/serialcap.py` — reset desky + čtení sériové konzole (`/dev/ttyUSB0 @115200`).
- `tools/watch_device.py` — sleduje `/status` add-onu, jestli se deska ozvala.
- `docs/gen_screenshot.py` — vygeneruje náhled z ukázkových (smyšlených) dat.

## Fonty a data (atribuce)

- **Open Sans** — Apache License 2.0
- **Noto Emoji** (monochromní) — SIL Open Font License 1.1
- Tabulka svátků `namedays_cz.json` — [OzzyCzech/namedays-cs](https://github.com/OzzyCzech/namedays-cs) (MIT, data z české Wikipedie)
- Počasí — [Open-Meteo](https://open-meteo.com) (zdarma, bez klíče)

## Licence

Vlastní kód tohoto repozitáře (add-on, nástroje) je pod **MIT** (viz [LICENSE](LICENSE)).
Firmware patch je odvozenina od `zivyobraz-fw` pod **CC BY-NC-SA 4.0** —
výsledný firmware tím pádem dědí nekomerční licenci, viz `firmware/README.md`.
