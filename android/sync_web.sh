#!/bin/sh
# Копирует общую логику (engine.js, i18n.js, categories.js, bridge.js из iOS) и встроенные цены в приложение Android.
set -e
cd "$(dirname "$0")"
W=app/src/main/assets/web
mkdir -p $W
cp ../engine.js ../i18n.js ../categories.js ../ios/ZolGo/Web/bridge.js $W/
if [ -f ../data/prices.json ]; then cp ../data/prices.json $W/prices.json; else cp ../data/demo.json $W/prices.json; fi
echo "Скопировано в $W: engine.js, i18n.js, categories.js, bridge.js, prices.json"
