#!/bin/sh
# Собирает ZolGo и ставит на iPhone одной командой.
# Платная подпись живёт год, бесплатная — 7 дней. Запускайте после изменений в коде.
#
#   ./ios/reinstall.sh            — первый подключённый iPhone
#   ./ios/reinstall.sh <UDID>     — конкретный телефон
#
# Телефон: подключён кабелем или в той же Wi-Fi сети, разблокирован, «Доверять этому компьютеру».
set -e
cd "$(dirname "$0")"
BUILD="$HOME/Library/Caches/ZolGo/DerivedData"   # не в scratch/tmp — переживает перезагрузку, сборка быстрее

DEVICE="$1"
if [ -z "$DEVICE" ]; then
    JSON="$(mktemp)"
    xcrun devicectl list devices --json-output "$JSON" >/dev/null 2>&1 || true
    DEVICE="$(python3 - "$JSON" <<'EOF'
import json, sys
try:
    devs = json.load(open(sys.argv[1]))["result"]["devices"]
except Exception:
    devs = []
for d in devs:
    hw, conn = d.get("hardwareProperties", {}), d.get("connectionProperties", {})
    if hw.get("reality") == "physical" and hw.get("platform") == "iOS" and conn.get("pairingState") == "paired":
        print(hw.get("udid")); break
EOF
)"
    rm -f "$JSON"
fi
if [ -z "$DEVICE" ]; then
    echo "Не нашёл iPhone. Подключите телефон, разблокируйте его и нажмите «Доверять», потом запустите снова." >&2
    exit 1
fi
echo "Телефон: $DEVICE"

echo "1/3 Копирую общую логику из веб-версии…"
./sync_web.sh >/dev/null

echo "2/3 Собираю (первый раз — пара минут)…"
LOG="$(mktemp)"
if ! xcodebuild -project ZolGo.xcodeproj -scheme ZolGo -configuration Debug \
        -destination "id=$DEVICE" -derivedDataPath "$BUILD" \
        -allowProvisioningUpdates build >"$LOG" 2>&1; then
    grep -E "error:|BUILD FAILED" "$LOG" | head -20 >&2
    echo "Сборка не удалась. Полный лог: $LOG" >&2
    exit 1
fi
rm -f "$LOG"

echo "3/3 Ставлю на телефон…"
xcrun devicectl device install app --device "$DEVICE" "$BUILD/Build/Products/Debug-iphoneos/ZolGo.app" >/dev/null
xcrun devicectl device process launch --device "$DEVICE" app.zolgo.ios >/dev/null 2>&1 \
    || echo "Установлено. Откройте ZolGo на телефоне (если он заблокирован — разблокируйте)."
UNTIL="$(security cms -D -i "$BUILD/Build/Products/Debug-iphoneos/ZolGo.app/embedded.mobileprovision" 2>/dev/null \
    | plutil -extract ExpirationDate raw -o - - 2>/dev/null | cut -c1-10)"
echo "Готово: ZolGo установлен, подпись действует до ${UNTIL:-?}."
