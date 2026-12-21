#!/bin/bash
# ZolGo: новая сборка в TestFlight одной командой.
#   1) поднимает номер сборки (CURRENT_PROJECT_VERSION) на 1;
#   2) архивирует и загружает в App Store Connect ключом API (роль Admin) — без связки ключей, можно удалённо;
#   3) вписывает «Что тестировать» из testflight/whats_new.<язык>.txt (перед запуском обновите эти файлы).
# В группу «Друзья» сборку добавляете сами в App Store Connect.
set -euo pipefail
cd "$(dirname "$0")"
./sync_web.sh >/dev/null
P=ZolGo.xcodeproj/project.pbxproj
N=$(( $(grep -m1 -o 'CURRENT_PROJECT_VERSION = [0-9]*' "$P" | grep -o '[0-9]*$') + 1 ))
sed -i '' "s/CURRENT_PROJECT_VERSION = [0-9]*;/CURRENT_PROJECT_VERSION = $N;/g" "$P"
echo "Сборка $N…"
C="$HOME/.appstoreconnect/zolgo.json"
KID=$(python3 -c "import json;print(json.load(open('$C'))['keyId'])")
ISS=$(python3 -c "import json;print(json.load(open('$C'))['issuerId'])")
AUTH=(-allowProvisioningUpdates -authenticationKeyPath "$HOME/.appstoreconnect/private_keys/AuthKey_$KID.p8" -authenticationKeyID "$KID" -authenticationKeyIssuerID "$ISS")
ARCH="$HOME/Library/Caches/ZolGo/ZolGo.xcarchive"; OUT="$HOME/Library/Caches/ZolGo/export"
xcodebuild -project ZolGo.xcodeproj -scheme ZolGo -configuration Release -destination 'generic/platform=iOS' \
  -archivePath "$ARCH" "${AUTH[@]}" archive -quiet
rm -rf "$OUT"
xcodebuild -exportArchive -archivePath "$ARCH" -exportOptionsPlist testflight/export.plist -exportPath "$OUT" "${AUTH[@]}" -quiet
echo "Загружено. Вписываю «Что тестировать» (ждёт, пока Apple обработает сборку)…"
swift testflight_notes.swift "$N"
echo "Сборка $N готова. Не забудьте закоммитить номер сборки."
