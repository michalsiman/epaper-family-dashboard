# Firmware desky (fork zivyobraz-fw)

Firmware vychází z [MultiTricker/zivyobraz-fw](https://github.com/MultiTricker/zivyobraz-fw)
(projekt [Živý obraz](https://zivyobraz.eu), licence **CC BY-NC-SA 4.0**).
Tady je jen **patch** se změnami — upstream se neredistribuuje, naklonuješ si ho sám.

## Co patch mění

- **Cíl serveru:** `src/main.cpp` – `host` z `cdn.zivyobraz.eu` na IP tvého HA
  (v patchi příkladová `192.168.1.50` – **změň na svou**).
- **Plain HTTP + port:** `src/http_client.h` – `CONNECTION_PORT` na `8099`;
  v `platformio.ini` (env `sverio_paperboard_epdiy`) přidán `-D USE_CLIENT_HTTP`
  a `upload_speed = 115200`, `upload_port = /dev/ttyUSB0` (CH340 vyšší rychlosti nezvládá).
- **Varování „data nejsou aktuální":** po `STALE_SECONDS` (výchozí 7200 = 2 h)
  bez úspěšného stažení deska vykreslí celoobrazovkové upozornění.
  - `HttpClient::serverReached()` – zda server odpověděl HTTP 200 (rozliší
    „žádná změna" od „nedostupný").
  - `main.cpp` – `rtc_offlineSecs` (RTC paměť) + `handleStaleness()`.
  - `Display::showStaleWarning()` – výstražný trojúhelník + text (ASCII, on-device
    fonty neumí diakritiku).
- **Auto-obnova při neúplném obrázku:** když přenos PNG dorazí useknutý
  (`downloadAndDisplayImage` vrátí neúspěch), deska nejde spát na celou hodinu,
  ale zkusí to znovu za `IMAGE_RETRY_SECONDS` (výchozí 90 s) a sama se opraví.

## Postup

```bash
git clone https://github.com/MultiTricker/zivyobraz-fw.git
cd zivyobraz-fw
git apply ../zivyobraz-fw.patch        # nebo: patch -p1 < ../zivyobraz-fw.patch

# uprav IP svého HA v src/main.cpp (host) – patch dává příklad 192.168.1.50

# build + flash (PlatformIO); deska připojená přes USB:
pio run -e sverio_paperboard_epdiy -t upload
```

Práh varování lze změnit bez editace zdrojáku build-flagem:
`PLATFORMIO_BUILD_FLAGS="-D STALE_SECONDS=1" pio run -e sverio_paperboard_epdiy -t upload`
(pro rychlý test banneru – zastav add-on a resetni desku).

## WiFi

Po prvním nahrání (nebo při změně sítě) deska otevře konfigurační AP
`INK_<MAC>` s heslem `zivyobraz` a na e-inku ukáže návod – připoj se telefonem
a zadej WiFi. (To je původní chování WiFiManageru ze zivyobraz-fw.)

> Výsledný firmware je odvozenina pod **CC BY-NC-SA 4.0** (nekomerční, share-alike).
