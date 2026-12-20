#!/usr/bin/env python3
"""ZolGo: собирает цены по регионам для приложения (запускается каждый день в GitHub Actions).

Результат в папке site/ (её публикует GitHub Pages):
    site/index.json            оглавление: дата, сети, список регионов с размерами
    site/regions/<id>.json     магазины региона и цены (тот же формат, что data/prices.json)

Запуск вручную (в папке ZolGo):
    python3 build_regions.py                          # все регионы, все магазины в них
    python3 build_regions.py --regions tlv --max-per-region 3    # быстрая проверка

Магазин попадает в каждый регион, в радиус которого входит: на границе — сразу в оба.
Координаты магазинов кэшируются в data/geocache.json (его надо хранить в репозитории,
тогда в OpenStreetMap ходим только за новыми магазинами).
"""
import argparse, json, math, os, sys
from datetime import datetime, timezone

import fetch_prices as fp
import snapshot

HERE = os.path.dirname(os.path.abspath(__file__))

# id совпадают с городами в i18n.js (ZOL_CITIES), чтобы приложение сразу знало регион выбранного города.
REGIONS = [
    {"id": "tlv", "lat": 32.0853, "lon": 34.7818, "r": 12, "n": {"he": "תל אביב וגוש דן", "ru": "Тель-Авив и Гуш-Дан", "ar": "تل أبيب وغوش دان", "en": "Tel Aviv & Gush Dan"}},
    {"id": "pta", "lat": 32.0840, "lon": 34.8878, "r": 10, "n": {"he": "פתח תקווה והסביבה", "ru": "Петах-Тиква и окрестности", "ar": "بيتح تكفا والمنطقة", "en": "Petah Tikva area"}},
    {"id": "ris", "lat": 31.9730, "lon": 34.7925, "r": 12, "n": {"he": "ראשון לציון ורחובות", "ru": "Ришон-ле-Цион и Реховот", "ar": "ريشون لتسيون ورحوفوت", "en": "Rishon LeZion & Rehovot"}},
    {"id": "jer", "lat": 31.7683, "lon": 35.2137, "r": 15, "n": {"he": "ירושלים והסביבה", "ru": "Иерусалим и окрестности", "ar": "القدس والمنطقة", "en": "Jerusalem area"}},
    {"id": "hai", "lat": 32.7940, "lon": 34.9896, "r": 18, "n": {"he": "חיפה והקריות", "ru": "Хайфа и Крайот", "ar": "حيفا والكريوت", "en": "Haifa & Krayot"}},
    {"id": "net", "lat": 32.3215, "lon": 34.8532, "r": 15, "n": {"he": "נתניה והשרון", "ru": "Нетания и Шарон", "ar": "نتانيا والشارون", "en": "Netanya & Sharon"}},
    {"id": "hdr", "lat": 32.4340, "lon": 34.9196, "r": 15, "n": {"he": "חדרה והסביבה", "ru": "Хадера и окрестности", "ar": "الخضيرة والمنطقة", "en": "Hadera area"}},
    {"id": "asd", "lat": 31.8044, "lon": 34.6553, "r": 18, "n": {"he": "אשדוד ואשקלון", "ru": "Ашдод и Ашкелон", "ar": "أشدود وأشكلون", "en": "Ashdod & Ashkelon"}},
    {"id": "bsh", "lat": 31.2530, "lon": 34.7915, "r": 15, "n": {"he": "באר שבע והסביבה", "ru": "Беэр-Шева и окрестности", "ar": "بئر السبع والمنطقة", "en": "Beer Sheva area"}},
]



# кашерные сети (выбор «Кашерные» в приложении) — список в data/kosher.json
try:
    KOSHER = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "kosher.json"), encoding="utf-8"))["kosher"])
except (OSError, ValueError, KeyError):
    KOSHER = set()

def km(a_lat, a_lon, b_lat, b_lon):
    t = math.pi / 180
    d_lat, d_lon = (b_lat - a_lat) * t, (b_lon - a_lon) * t
    x = math.sin(d_lat / 2) ** 2 + math.cos(a_lat * t) * math.cos(b_lat * t) * math.sin(d_lon / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def regions_of(lat, lon, regions):
    return [r["id"] for r in regions if km(r["lat"], r["lon"], lat, lon) <= r["r"]]


def build(chains, collect, locate, regions, max_per_region=0, log=print, only_city=""):
    """Чистая сборка без записи на диск (её проверяет tests/test_regions.py).
    collect(slug) -> (stores, get_rows) как у fetch_prices; locate(store) -> [lat, lon] или [lat, lon, "approx"] или None.
    Возвращает (index, {region_id: data})."""
    items, placed, stamp, used_chains = {}, [], "", set()
    per_region = {r["id"]: 0 for r in regions}
    for slug in chains:
        log("\n[сеть] %s" % fp.CHAIN_TITLES.get(slug, slug))
        try:
            stores, get_rows = collect(slug)
        except Exception as e:  # noqa: BLE001
            log("   !! сеть %s пропущена: %s" % (slug, e))
            continue
        for s in stores:
            if max_per_region and all(per_region[r["id"]] >= max_per_region for r in regions):
                break      # быстрая проверка: регионы уже заполнены, остальные магазины этой сети не трогаем
            if only_city and only_city not in " ".join([fp.city_name(s.get("city", "")), s.get("city", ""), s["name"], s["address"]]):
                continue   # быстрая проверка одного города: не определяем координаты остальных магазинов
            ll = locate(s)
            if not ll:
                continue
            regs = [r for r in regions_of(ll[0], ll[1], regions) if not max_per_region or per_region[r] < max_per_region]
            if not regs:
                continue
            try:
                rows, st = get_rows(s)
            except Exception as e:  # noqa: BLE001
                log("   магазин %s пропущен: %s" % (s["num"], e))
                continue
            if not rows:
                continue
            sid = slug + "-" + s["num"]
            stamp = max(stamp, st or "")
            for r in rows:
                code = r["b"] if r.get("t") != "0" else slug + ":" + r["b"]   # внутренние коды сети не склеиваем между сетями
                it = items.setdefault(code, {"b": code, "n": r["n"], "m": r["m"], "q": r["q"], "u": r["u"], "p": {}})
                it["p"][sid] = round(r["price"], 2)
            for rid in regs:
                per_region[rid] += 1
            used_chains.add(slug)
            placed.append(({"id": sid, "chain": slug, "name": s["name"], "city": s.get("cityName", ""), "address": s["address"],
                            "lat": ll[0], "lon": ll[1], "approx": len(ll) > 2}, regs))
            log("   %-28s %6d товаров -> %s" % (s["name"][:28], len(rows), ",".join(regs)))

    updated = datetime.strptime(stamp, "%Y%m%d%H%M").isoformat() if stamp else datetime.now().isoformat(timespec="minutes")
    chains_out = {c: fp.CHAIN_TITLES.get(c, c) for c in sorted(used_chains)}
    out, index_regions = {}, []
    for reg in regions:
        stores = [st for st, regs in placed if reg["id"] in regs]
        if not stores:
            continue
        ids = {st["id"] for st in stores}
        reg_items = []
        for it in items.values():
            p = {k: v for k, v in it["p"].items() if k in ids}
            if p:
                reg_items.append(dict(it, p=p))
        region_chains = sorted({st["chain"] for st in stores})
        out[reg["id"]] = {"demo": False, "updated": updated, "region": reg["id"],
                          "chains": {c: chains_out[c] for c in region_chains}, "kosher": [c for c in region_chains if c in KOSHER],
                          "stores": stores, "items": reg_items}
        index_regions.append({"id": reg["id"], "n": reg["n"], "lat": reg["lat"], "lon": reg["lon"], "radiusKm": reg["r"],
                              "file": "regions/%s.json" % reg["id"], "stores": len(stores), "items": len(reg_items),
                              "chains": region_chains})
    index = {"version": 1, "updated": updated, "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
             "chains": chains_out, "kosher": sorted(c for c in chains_out if c in KOSHER), "regions": index_regions}
    return index, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chains", default=",".join(fp.DEFAULT_CHAINS))
    ap.add_argument("--regions", default="", help="только эти регионы, через запятую (по умолчанию все)")
    ap.add_argument("--max-per-region", type=int, default=0, help="не больше N магазинов в регионе (для быстрой проверки)")
    ap.add_argument("--only-city", default="", help="только магазины, где в городе/названии/адресе есть это слово (для быстрой проверки)")
    ap.add_argument("--out", default=os.path.join(HERE, "site"))
    ap.add_argument("--snapshots", default="", help="папка со снимками сетей с Mac (snapshot.py); такие сети берутся из снимка")
    a = ap.parse_args()

    regions = [r for r in REGIONS if not a.regions or r["id"] in a.regions.split(",")]
    cpath = os.path.join(HERE, "data", "geocache.json")
    os.makedirs(os.path.dirname(cpath), exist_ok=True)
    cache = json.load(open(cpath, encoding="utf-8")) if os.path.exists(cpath) else {}
    cache = {k: v for k, v in cache.items() if v and len(v) >= 2}

    def collect(slug):
        d = snapshot.load(a.snapshots, slug)
        return snapshot.unpack(d) if d else fp.collect(slug, None)

    def locate(s):
        s["cityName"] = fp.city_name(s.get("city", ""))
        return fp.geocode(s["address"], s["cityName"], cache, cpath)

    index, data = build([c.strip() for c in a.chains.split(",") if c.strip()], collect, locate, regions, a.max_per_region, only_city=a.only_city)
    if not data:
        sys.exit("\nНи одного региона не собрано. site/ не изменён.")
    os.makedirs(os.path.join(a.out, "regions"), exist_ok=True)
    for rid, d in data.items():
        path = os.path.join(a.out, "regions", rid + ".json")
        json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        idx = next(r for r in index["regions"] if r["id"] == rid)
        idx["bytes"] = os.path.getsize(path)
    json.dump(index, open(os.path.join(a.out, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(a.out, ".nojekyll"), "w").close()
    print("\nГотово: %d регионов -> %s" % (len(data), a.out))
    for r in index["regions"]:
        print("   %-4s %3d магазинов %6d товаров %5.1f МБ  (%s)" % (r["id"], r["stores"], r["items"], r["bytes"] / 1e6, ", ".join(r["chains"])))


if __name__ == "__main__":
    main()
