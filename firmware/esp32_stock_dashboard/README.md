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
- **Futu SIMULATE trading**: the ESP32 speaks the native Futu OpenD protocol
  (protobuf + 44-byte `FT` framing, SHA-1 body hash) over the CH343 USB serial
  link. A host relay (`tools/futu_usb_proxy.py`) is a dumb byte pipe to
  `127.0.0.1:11111`. No Futu SDK or OpenD runs on the device, and no Futu
  credentials are stored on it.

## Futu SIMULATE trading

The trading client is in `StockSite/futu_client.{h,cpp}` (protocol) and the
weekly rebalance lives in `StockSite.ino` (`trade_*`). It mirrors the host
bridge: equal weight across the weekly picks, whole shares, sell before buy,
2% cash buffer, 0.5% limit-price buffer, DAY limit orders, US market hours.

Start the relay (it also prints the ESP32 log lines):

```bash
python3 tools/futu_usb_proxy.py --port /dev/ttyACM0
```

To keep it running at login, install it as a user service:

```bash
mkdir -p ~/.config/systemd/user
# unit body: ExecStart=<repo>/.venv/bin/python <repo>/firmware/.../tools/futu_usb_proxy.py --port /dev/ttyACM0
systemctl --user daemon-reload
systemctl --user enable --now futu-usb-relay.service
```

Commands are sent over the local serial link, not the network:

```bash
# one-shot status / order-path self-test (BUY 1 AAPL @ $1.00, then cancel)
python3 tools/futu_usb_proxy.py --cmd STATUS --cmd SELFTEST

# turn weekly rebalancing on/off (persisted in NVS)
python3 tools/futu_usb_proxy.py --cmd ENABLE
python3 tools/futu_usb_proxy.py --cmd DISABLE

# force one reconciliation now (dry-run plan when trading is disabled)
python3 tools/futu_usb_proxy.py --cmd RUN
```

Safety properties:

- `TrdEnv` is hard-coded to SIMULATE (0); there is no real-money path.
- The relay only exists while the host runs the script; without its heartbeat
  the firmware marks the link down and stops trading.
- A rebalance does nothing while any earlier order is still live, and marks a
  signal done only when the portfolio matches the equal-weight target.
- Stale signals are refused outside `valid_from`..`valid_until`.
- `/api/status` and `/api/futu` expose link, account, positions and plan.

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
