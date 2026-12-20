#!/bin/bash
# ZolGo: ночной сбор цен на этом Mac для сетей, которые не пускают серверы GitHub.
# Копирует сборщик в ~/Library/Application Support/ZolGo/collector (папку «Документы» launchd читать не может)
# и ставит задание launchd: каждый день в 06:15, до ночной сборки на GitHub (07:15 зимой).
# Если Mac в это время спал, задание выполнится, когда он проснётся.
# Запускать заново после изменений в fetch_prices.py / snapshot.py.   Убрать:  ./install_local_collect.sh --remove
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
DST="$HOME/Library/Application Support/ZolGo/collector"
LABEL="app.zolgo.local-collect"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/ZolGo"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "--remove" ]; then rm -f "$PLIST"; echo "Ночной сбор убран."; exit 0; fi

mkdir -p "$DST/data" "$LOG" "$HOME/Library/LaunchAgents"
cp "$SRC/fetch_prices.py" "$SRC/cerberus.py" "$SRC/snapshot.py" "$DST/"
cp "$SRC/data/city_codes.json" "$DST/data/"
GH="$(command -v gh)"

cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>-u</string><string>$DST/snapshot.py</string>
  </array>
  <key>EnvironmentVariables</key><dict><key>GH</key><string>$GH</string></dict>
  <key>WorkingDirectory</key><string>$DST</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>15</integer></dict>
  <key>StandardOutPath</key><string>$LOG/local-collect.log</string>
  <key>StandardErrorPath</key><string>$LOG/local-collect.log</string>
  <key>LowPriorityIO</key><true/>
</dict></plist>
PL
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Готово: сбор каждый день в 06:15. Журнал: $LOG/local-collect.log"
echo "Запустить сейчас:  launchctl kickstart gui/$(id -u)/$LABEL"
