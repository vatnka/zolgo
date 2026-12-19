#!/bin/sh
# Копирует общую логику и данные из веб-версии в приложение iOS.
# Запускать после изменений в engine.js / i18n.js и после загрузки новых цен (fetch_prices.py).
set -e
cd "$(dirname "$0")"
cp ../engine.js ../i18n.js ../categories.js ZolGo/Web/
if [ -f ../data/prices.json ]; then cp ../data/prices.json ZolGo/Web/prices.json; else cp ../data/demo.json ZolGo/Web/prices.json; fi
echo "Скопировано в ios/ZolGo/Web: engine.js, i18n.js, categories.js, prices.json"
