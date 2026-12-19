#!/usr/bin/env python3
"""ZolGo: фото товаров из Open Food Facts (открытая база, фото по лицензии CC BY-SA) по штрихкоду.

Запускается после build_regions.py (в GitHub Actions каждый день):
    python3 images.py                    # проверяет новые штрихкоды, пишет site/regions/<id>.img.json
    python3 images.py --max-new 300      # быстрая проверка

Фото находится по штрихкоду, то есть это тот же самый товар, что на полке. Если у товара фото нет,
приложение само покажет фото похожего (того же вида и размера, другой бренд) с пометкой «похожее»,
а если и такого нет — значок категории.

Open Food Facts просит не больше 100 запросов в минуту, поэтому за один запуск проверяем до --max-new
штрихкодов (по умолчанию 3000, около 35 минут), начиная с самых ходовых. Результат копится в
data/images.json: найденное не спрашиваем снова, ненайденное перепроверяем раз в 30 дней
(база пополняется: любой может сфотографировать товар в приложении Open Food Facts).
"""
import argparse, glob, json, os, re, sys, time
import urllib.request, urllib.error
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://world.openfoodfacts.org/api/v2/product/%s?fields=image_front_small_url,image_small_url"
UA = "ZolGo/0.1 (grocery price comparison; github.com)"
RECHECK_DAYS = 30


def region_files(site):
    return [p for p in glob.glob(os.path.join(site, "regions", "*.json")) if not re.search(r"\.[a-z]{2,3}\.json$", p)]


def wanted(site):
    """Штрихкоды из всех регионов, самые ходовые (в большем числе магазинов) первыми."""
    pop = {}
    for path in region_files(site):
        for it in json.load(open(path, encoding="utf-8"))["items"]:
            b = it["b"]
            if re.fullmatch(r"\d{8,14}", b):          # внутренние коды сетей короче — в базе их нет
                pop[b] = max(pop.get(b, 0), len(it.get("p", {})))
    return sorted(pop, key=lambda b: (-pop[b], b))


def due(entry, today):
    if entry is None:
        return True
    if entry.get("u"):
        return False
    try:
        return (today - date.fromisoformat(entry.get("d", "2000-01-01"))).days >= RECHECK_DAYS
    except ValueError:
        return True


def fetch_off(code, opener=urllib.request.urlopen):
    """URL маленького фото (200px) или "" если товара/фото нет. Ошибки сети и лимита — исключение."""
    req = urllib.request.Request(API % code, headers={"User-Agent": UA})
    try:
        with opener(req, timeout=20) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise
    p = d.get("product") or {}
    return p.get("image_front_small_url") or p.get("image_small_url") or ""


class RateLimited(Exception):
    pass


def check(codes, cache, fetch=fetch_off, per_min=50, minutes=40, log=print, save=None, today=None, sleep=time.sleep):
    today = today or date.today()
    gap, deadline, n, found, errors, waits = 60.0 / per_min, time.time() + minutes * 60, 0, 0, 0, 0
    for code in codes:
        if time.time() > deadline:
            log("   время вышло, остальное в следующий запуск")
            break
        t0 = time.time()
        url, stop = None, False
        while True:
            try:
                url = fetch(code)
                waits = 0
            except urllib.error.HTTPError as e:
                if e.code == 429:        # «подождите»: ждём всё дольше и спрашиваем тот же товар; пять раз подряд — на сегодня хватит
                    waits += 1
                    if waits > 5:
                        log("   Open Food Facts просит подождать, остальное в следующий запуск")
                        stop = True
                    else:
                        log("   Open Food Facts просит подождать, пауза %d с" % (60 * waits))
                        sleep(60 * waits)
                        continue
                else:
                    errors += 1
            except Exception:  # noqa: BLE001 — сеть: просто попробуем завтра
                errors += 1
            break
        if stop:
            break
        if errors >= 20:
            log("   слишком много ошибок сети, остановка")
            break
        if url is not None:
            cache[code] = {"u": url, "d": today.isoformat()}
            found += bool(url)
        n += 1
        if save and n % 100 == 0:
            save()
            log("   проверено %d, с фото %d" % (n, found))
        sleep(max(0.0, gap - (time.time() - t0)))
    return n, found


def write_region_files(site, cache):
    ipath = os.path.join(site, "index.json")
    index = json.load(open(ipath, encoding="utf-8"))
    for reg in index["regions"]:
        path = os.path.join(site, reg["file"])
        if not os.path.exists(path):
            continue
        items = json.load(open(path, encoding="utf-8"))["items"]
        img = {it["b"]: cache[it["b"]]["u"] for it in items if cache.get(it["b"], {}).get("u")}
        rel = "regions/%s.img.json" % reg["id"]
        json.dump({"src": "Open Food Facts (CC BY-SA)", "img": img}, open(os.path.join(site, rel), "w", encoding="utf-8"),
                  separators=(",", ":"))
        reg["img"] = {"file": rel, "n": len(img), "bytes": os.path.getsize(os.path.join(site, rel))}
    json.dump(index, open(ipath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return index


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default=os.path.join(HERE, "site"))
    ap.add_argument("--cache", default=os.path.join(HERE, "data", "images.json"))
    ap.add_argument("--max-new", type=int, default=3000)
    ap.add_argument("--minutes", type=float, default=40)
    a = ap.parse_args()

    cache = json.load(open(a.cache, encoding="utf-8")) if os.path.exists(a.cache) else {}
    today = date.today()
    codes = wanted(a.site)
    todo = [c for c in codes if due(cache.get(c), today)][:a.max_new]
    print("Штрихкодов: %d, с фото: %d, проверить сейчас: %d" % (len(codes), sum(1 for c in codes if cache.get(c, {}).get("u")), len(todo)))

    def save():
        os.makedirs(os.path.dirname(a.cache), exist_ok=True)
        tmp = a.cache + ".tmp"
        json.dump(cache, open(tmp, "w", encoding="utf-8"), sort_keys=True, separators=(",", ":"))
        os.replace(tmp, a.cache)

    if todo:
        n, found = check(todo, cache, minutes=a.minutes, save=save)
        save()
        print("Проверено %d, найдено фото %d" % (n, found))
    if os.path.exists(os.path.join(a.site, "index.json")):
        index = write_region_files(a.site, cache)
        for r in index["regions"]:
            if "img" in r:
                print("   %-4s фото у %d из %d товаров" % (r["id"], r["img"]["n"], r["items"]))


if __name__ == "__main__":
    main()
