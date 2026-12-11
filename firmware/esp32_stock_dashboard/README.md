# ESP32-S3 stock-site firmware

The ESP32-S3 joins the campus Wi-Fi as a client, broadcasts a local AP, serves
the stock site from data pulled from the **raw GitHub repository**, and can
OTA-update its own firmware from the repository.

## Architecture

- **Uplink**: tries `eduroam` (PEAP/MSCHAPv2), falls back to `HKU`.
- **AP**: `StockSite` / `stocksite2026`; users open `http://192.168.4.1/`.
- **Data**: every 6 hours the firmware fetches, from the raw repository:
  - `site/index.html`
  - `site/picks.json`
  - `site/kalman_union_perf.json`

  It injects the ESP32 status pill into the HTML and serves the result. On a
  failed fetch it keeps the last good copy, then the embedded snapshot.
- **Firmware OTA**: every data-fetch cycle it reads
  `firmware/esp32_stock_dashboard/version.json`; if the remote build is newer
  it downloads and flashes `build/StockSite.bin` from the same raw path.
- **Secrets**: credentials live in NVS (`uplink` namespace). A local
  provisioning build writes them once; the public OTA binary contains only
  placeholders and reads NVS. Never commit the real credentials or a binary
  built with them.

## Endpoints

- `/` — stock site
- `/dashboard` — network/site dashboard
- `/api/status` — JSON status (uplink, AP, device, fetch, OTA, events)
- `/api/scan` — live Wi-Fi scan
- `/picks.json`, `/kalman_union_perf.json`

## Build

Prerequisites: `arduino-cli` with the `esp32:esp32` core, and the Python used
for `build_site_data.py`.

```bash
export ARDUINO_CLI=/path/to/arduino-cli
export ARDUINO_DIRECTORIES_DATA=/path/to/arduino-data
export ARDUINO_DIRECTORIES_USER=/path/to/arduino-user
export ARDUINO_DIRECTORIES_DOWNLOADS=/path/to/arduino-downloads

# Public, credential-free OTA image + version.json
./build_firmware.sh ota 2026121102 2026.12.11.2

# Local provisioning image with real credentials (writes NVS on first boot)
cp eduroam_secret.h.example eduroam_secret.local.h   # fill in real values
./build_firmware.sh local 2026121101 2026.12.11.1
```

The build uses:

```
esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,PartitionScheme=min_spiffs,UploadSpeed=921600
```

`min_spiffs` provides two 1.9 MB OTA app slots; the app is ~1.15 MB. Flash the
local provisioning image once over USB, then OTA updates preserve NVS.

```bash
arduino-cli upload -p /dev/ttyACM0 \
  --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,PartitionScheme=min_spiffs,UploadSpeed=921600' \
  --input-dir build/arduino StockSite
```

After a local build, `build/arduino` contains the local image; the OTA image is
copied to `build/StockSite.bin` and the manifest to `version.json`. Commit the
OTA image and manifest so the device can self-update from the raw repo.

## Data and code update flow

- **Data/content**: the repo's `site/` files are committed by the daily
  pipeline; the ESP32 pulls them from `raw.githubusercontent.com` every 6h.
  This does not depend on GitHub Pages.
- **Code**: firmware source lives here. To publish a new version:
  1. bump the build/version in `build_firmware.sh` arguments;
  2. build `ota` (and `local` if provisioning changes);
  3. commit `build/StockSite.bin`, `version.json`, `StockSite/version.h`, and
     the source changes;
  4. the running ESP32 picks up the new build on its next 6h check.

The public OTA binary is checked by `build_firmware.sh` to ensure it contains
none of the local secret values.

## Security notes

- `eduroam_secret.local.h`, `StockSite/eduroam_secret.h`, and
  `StockSite/site_data.h` are gitignored.
- Do not commit a local provisioning binary: it contains credentials.
- The OTA image uses placeholder credentials and reads NVS.
- The AP password is `stocksite2026`; change it in `StockSite.ino` if needed.
