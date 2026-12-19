#!/usr/bin/env python3
"""ZolGo: фото товаров из Open Food Facts (открытая база, фото по лицензии CC BY-SA) по штрихкоду.

Запускается после build_regions.py (в GitHub Actions каждый день):
    python3 images.py                    # проверяет новые штрихкоды, пишет site/regions/<id>.img.json
    python3 images.py --max-new 300      # быстрая проверка

Фото находится по штрихкоду, то есть это тот же самый товар, что на полке. Если у товара фото нет,
приложение само покажет фото похожего (того же вида и размера, другой бренд) с пометкой «похожее»,
а если и такого нет — значок категории.

Два способа, оба копят результат в data/images.json:
  1. Общая выгрузка базы (раз в неделю, или --bulk): сжатый файл ~1.6 ГБ читается потоком, без записи на диск,
     и из него берутся фото всех наших штрихкодов разом. Около 10 минут на серверах GitHub.
  2. Поштучные запросы к API для новых штрихкодов между выгрузками. API пропускает лишь ~15–20 запросов
     в минуту, поэтому за день проверяем немного (--max-new, по умолчанию 300).
Ненайденное перепроверяем раз в 30 дней (база пополняется: любой может сфотографировать товар).
"""
import argparse, glob, json, os, re, sys, time
import urllib.request, urllib.error
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://world.openfoodfacts.org/api/v2/product/%s?fields=image_front_small_url,image_small_url"
UA = "ZolGo/0.1 (grocery price comparison; github.com)"
RECHECK_DAYS = 30
BULK_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
BULK_DAYS = 7


def norm(code):
    """Сети иногда отрезают ведущие нули штрихкода, Open Food Facts иногда добавляет: сравниваем без них."""
    return code.lstrip("0")


def bulk(codes, cache, url=BULK_URL, opener=urllib.request.urlopen, today=None, log=print):
    """Читает общую выгрузку (TSV в gzip) потоком и записывает фото для наших штрихкодов.
    Чего нет в выгрузке — помечаем «нет фото» (перепроверим через 30 дней)."""
    import gzip, io
    today = (today or date.today()).isoformat()
    want = {norm(c): c for c in codes}
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    found, rows = 0, 0
    with opener(req, timeout=120) as resp:
        text = io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding="utf-8", errors="replace", newline="\n")
        head = text.readline().rstrip("\n").split("\t")
        ic, iu = head.index("code"), head.index("image_small_url")
        for line in text:
            rows += 1
            tab = line.find("\t")
            c = want.get(norm(line[:tab]))
            if c is None:
                continue
            f = line.rstrip("\n").split("\t")
            u = f[iu] if len(f) > iu else ""
            if u:
                cache[c] = {"u": u, "d": today}
                found += 1
            if rows % 1000000 == 0:
                log("   прочитано %d строк, найдено фото %d" % (rows, found))
    for c in codes:
        if not cache.get(c, {}).get("u"):
            cache[c] = {"u": "", "d": today}
    cache["_bulk"] = {"u": "", "d": today}
    return rows, found


def bulk_due(cache, today):
    try:
        return (today - date.fromisoformat(cache.get("_bulk", {}).get("d", "2000-01-01"))).days >= BULK_DAYS
    except ValueError:
        return True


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
    ap.add_argument("--max-new", type=int, default=300, help="поштучных запросов к API за запуск")
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--bulk", action="store_true", help="прочитать общую выгрузку сейчас (иначе раз в неделю)")
    ap.add_argument("--no-bulk", action="store_true", help="без общей выгрузки (только API)")
    a = ap.parse_args()

    cache = json.load(open(a.cache, encoding="utf-8")) if os.path.exists(a.cache) else {}
    today = date.today()
    codes = wanted(a.site)

    def save():
        os.makedirs(os.path.dirname(a.cache), exist_ok=True)
        tmp = a.cache + ".tmp"
        json.dump(cache, open(tmp, "w", encoding="utf-8"), sort_keys=True, separators=(",", ":"))
        os.replace(tmp, a.cache)

    if not a.no_bulk and (a.bulk or bulk_due(cache, today)):
        print("Читаю общую выгрузку Open Food Facts…")
        try:
            rows, found = bulk(codes, cache, today=today)
            save()
            print("Выгрузка: %d товаров в базе, фото для наших: %d" % (rows, found))
        except Exception as e:  # noqa: BLE001 — не скачалось: обойдёмся API, попробуем в следующий раз
            print("Выгрузку прочитать не удалось: %s" % str(e)[:200])

    todo = [c for c in codes if due(cache.get(c), today)][:a.max_new]
    print("Штрихкодов: %d, с фото: %d, проверить через API: %d" % (len(codes), sum(1 for c in codes if cache.get(c, {}).get("u")), len(todo)))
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
