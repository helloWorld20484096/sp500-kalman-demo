#!/usr/bin/env bash
# Build the ESP32-S3 firmware.
#
#   ./build_firmware.sh ota   2026121102 2026.12.11.2
#   ./build_firmware.sh local 2026121101 2026.12.11.1
#
# OTA builds use a placeholder credential header: the published binary must
# never contain the real eduroam/HKU secrets. The local provisioning build uses
# eduroam_secret.local.h (gitignored) and writes the credentials to NVS on its
# first boot. Subsequent OTA images read the credentials from NVS.
set -euo pipefail

MODE="${1:-ota}"
FW_BUILD="${2:-$(date +%Y%m%d)01}"
FW_VERSION="${3:-$(date +%Y.%m.%d).1}"

BASE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$BASE/../.." && pwd)"
SKETCH="$BASE/StockSite"
BUILD="$BASE/build"
LOCAL_SECRET="$BASE/eduroam_secret.local.h"
FQBN="esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,PartitionScheme=min_spiffs,UploadSpeed=921600"

ARDUINO_CLI="${ARDUINO_CLI:-arduino-cli}"
if ! command -v "$ARDUINO_CLI" >/dev/null 2>&1; then
  for candidate in /tmp/arduino-cli/arduino-cli "$HOME"/bin/arduino-cli; do
    if [ -x "$candidate" ]; then ARDUINO_CLI="$candidate"; break; fi
  done
fi
: "${ARDUINO_CLI:?set ARDUINO_CLI to the arduino-cli binary}"
export ARDUINO_DIRECTORIES_DATA="${ARDUINO_DIRECTORIES_DATA:-$HOME/.arduino15}"
export ARDUINO_DIRECTORIES_USER="${ARDUINO_DIRECTORIES_USER:-$HOME/Arduino}"
export ARDUINO_DIRECTORIES_DOWNLOADS="${ARDUINO_DIRECTORIES_DOWNLOADS:-$HOME/.arduino15/staging}"

mkdir -p "$BUILD"

# Regenerate the embedded fallback from the repo's site files.
python3 "$BASE/build_site_data.py"

cat > "$SKETCH/version.h" <<EOF
#pragma once
#define FW_VERSION "$FW_VERSION"
#define FW_BUILD $FW_BUILD
EOF

case "$MODE" in
  ota)
    cat > "$SKETCH/eduroam_secret.h" <<'EOF'
// Placeholder credentials for the public OTA image. The device reads the real
// values from NVS, provisioned by a local build.
#define EAP_PROVISIONED 0
#define EAP_IDENTITY "ota"
#define EAP_USERNAME "ota"
#define EAP_PASSWORD "ota"
#define HKU_IDENTITY "ota"
#define HKU_USERNAME "ota"
#define HKU_PASSWORD "ota"
EOF
    ;;
  local)
    if [ ! -f "$LOCAL_SECRET" ]; then
      echo "missing $LOCAL_SECRET (real eduroam/HKU credentials)" >&2
      exit 1
    fi
    cp "$LOCAL_SECRET" "$SKETCH/eduroam_secret.h"
    ;;
  *)
    echo "usage: $0 [ota|local] [build] [version]" >&2
    exit 2
    ;;
esac

rm -rf "$BUILD/arduino"
"$ARDUINO_CLI" compile --fqbn "$FQBN" --build-path "$BUILD/arduino" "$SKETCH"

if [ "$MODE" = "ota" ]; then
  OUT="$BUILD/StockSite.bin"
else
  OUT="$BUILD/StockSite_local.bin"
fi
cp "$BUILD/arduino/StockSite.ino.bin" "$OUT"

if [ "$MODE" = "ota" ]; then
  # Refuse to publish a binary that contains any real local credential.
  python3 - "$OUT" "$LOCAL_SECRET" <<'PY'
import re, sys
from pathlib import Path
binary = Path(sys.argv[1]).read_bytes()
secret = Path(sys.argv[2])
if secret.exists():
    for line in secret.read_text().splitlines():
        m = re.match(r'\s*#define\s+(EAP|HKU)_(PASSWORD|IDENTITY|USERNAME)\s+"([^"]*)"', line)
        if m and m.group(3) not in ("", "REPLACE_ME") and m.group(3).encode() in binary:
            print(f"ERROR: secret {m.group(1)}_{m.group(2)} leaked into {sys.argv[1]}", file=sys.stderr)
            sys.exit(1)
print("OTA binary contains no local credentials")
PY
  MD5="$(md5sum "$OUT" | awk '{print $1}')"
  SIZE="$(stat -c%s "$OUT")"
  URL="https://raw.githubusercontent.com/helloWorld20484096/sp500-kalman-demo/master/firmware/esp32_stock_dashboard/build/StockSite.bin"
  cat > "$BASE/version.json" <<EOF
{
  "build": $FW_BUILD,
  "version": "$FW_VERSION",
  "url": "$URL",
  "md5": "$MD5",
  "size": $SIZE
}
EOF
  echo "OTA binary: $OUT ($SIZE bytes, md5 $MD5)"
  echo "manifest:   $BASE/version.json"
else
  echo "local provisioning binary: $OUT"
fi

rm -f "$SKETCH/eduroam_secret.h"
