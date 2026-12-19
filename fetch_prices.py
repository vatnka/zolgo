#!/usr/bin/env python3
"""ZolGo: скачивает публичные файлы цен Shufersal, Rami Levy, Yochananof (закон о прозрачности цен)
и собирает data/prices.json для приложения.

Запуск (в папке ZolGo):
    python3 fetch_prices.py --city "תל אביב" --max-stores 6
    python3 fetch_prices.py --city "תל אביב" --chains rami-levy      # только одна сеть

Требуется только Python 3.8+, больше ничего устанавливать не нужно.
Адреса магазинов превращаются в координаты через OpenStreetMap Nominatim
(не чаще 1 запроса в секунду, результат сохраняется в data/geocache.json).
"""
import argparse, gzip, html, io, json, os, re, sys, time, zipfile
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

BASE = "https://prices.shufersal.co.il/FileObject/UpdateCategory"
UA = "ZolGo-price-fetcher/0.1 (personal project)"
CAT_PRICES_FULL, CAT_STORES = 2, 5
HERE = os.path.dirname(os.path.abspath(__file__))
DEBUG = False
# В файле Shufersal город часто записан кодом (например 5000), а не названием.
CITY_CODES = {"5000": "תל אביב", "3000": "ירושלים", "4000": "חיפה", "9000": "באר שבע", "8300": "ראשון לציון",
              "7900": "פתח תקווה", "7400": "נתניה", "70": "אשדוד", "6600": "חולון", "8600": "רמת גן", "6100": "בני ברק",
              "6200": "בת ים", "6400": "הרצליה", "8700": "רעננה", "6900": "כפר סבא", "8400": "רחובות", "2600": "אילת",
              "7100": "אשקלון", "1200": "מודיעין"}


def city_name(raw, fallback=""):
    raw = (raw or "").strip()
    if raw.isdigit():
        return CITY_CODES.get(raw.lstrip("0") or raw, fallback)
    return raw or fallback


def http_get(url, binary=False, retries=3, pause=2.0):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "he,en"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(pause * (i + 1))
    raise RuntimeError("не удалось загрузить %s: %s" % (url, last))


# ---------- разбор файлов (без сети; проверяется тестами) ----------
def decode_xml_bytes(raw):
    """gz / zip / «голый» XML -> текст. Учитывает UTF-16 и UTF-8 (с BOM или без)."""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    elif raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            raw = z.read(z.namelist()[0])
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", "replace")
    if len(raw) > 3 and raw[1:2] == b"\x00":   # UTF-16 LE без BOM
        return raw.decode("utf-16-le", "replace")
    return raw.decode("utf-8", "replace")


def _local(tag):
    return tag.split("}")[-1].upper()


def _children_map(el):
    return {_local(c.tag): (c.text or "").strip() for c in el}


def _root_of(text):
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)   # декларация кодировки мешает после перекодирования
    return ET.fromstring(text)


def parse_stores(text):
    out = []
    for el in _root_of(text).iter():
        m = _children_map(el)
        if "STOREID" in m and ("STORENAME" in m or "ADDRESS" in m):
            sid = m.get("STOREID", "").lstrip("0") or "0"
            out.append({"num": sid, "name": m.get("STORENAME", ""), "address": m.get("ADDRESS", ""), "city": m.get("CITY", "")})
    return out


def parse_prices(text):
    out = []
    for el in _root_of(text).iter():
        m = _children_map(el)
        if "ITEMCODE" not in m or "ITEMPRICE" not in m:
            continue
        try:
            price = float(m["ITEMPRICE"])
        except ValueError:
            continue
        if price <= 0:
            continue
        qty = m.get("QUANTITY", "")
        uom = m.get("UNITOFMEASURE", "")
        out.append({"b": m["ITEMCODE"], "n": m.get("ITEMNAME", ""), "m": m.get("MANUFACTURERNAME", ""),
                    "q": (qty + " " + uom).strip(), "u": uom, "t": m.get("ITEMTYPE", ""), "price": price})
    return out


def file_list(cat, store_id=0):
    url = "%s?catID=%d&storeId=%d&sort=Time&order=Desc&page=1" % (BASE, cat, store_id)
    page = http_get(url)
    if DEBUG:
        os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
        open(os.path.join(HERE, "data", "debug_cat%d_store%d.html" % (cat, store_id)), "w", encoding="utf-8").write(page)
    links = [html.unescape(h) for h in re.findall(r'href=["\']([^"\']+)["\']', page)]
    links = [l for l in links if re.search(r"\.(gz|zip|xml)", l, re.I)]
    return links


def link_time(l):
    """Время файла как строка ГГГГММДДЧЧММ. Имена бывают такие:
    PriceFull7290027600007-001-117-20261219-030000.gz (сеть-подсеть-магазин-дата-время)
    Stores7290027600007-000-20261219-020.gz"""
    m = re.search(r"-(\d{8})-(\d{3,6})(?=\D)", l)
    if m:
        return m.group(1) + m.group(2).ljust(4, "0")[:4]
    m = re.search(r"-(\d{12})(?=\D)", l)
    return m.group(1) if m else ""


def link_store(l):
    m = re.search(r"\d{13}-\d{1,3}-(\d{1,4})-\d{8}-\d{3,6}", l)         # новый формат: сеть-подсеть-магазин-дата-время
    if not m:
        m = re.search(r"\d{13}-(\d{1,4})-\d{8,12}", l)                      # старый: сеть-магазин-датавремя
    return (m.group(1).lstrip("0") or "0") if m else None


# ---------- геокодирование ----------
# Частые опечатки в названиях улиц в файлах сетей: «как записано» -> «как на карте».
SPELLING = {"ארלוזרוב": "ארלוזורוב"}


def addr_variants(addr):
    """Варианты записи адреса: в файлах он бывает обрезан, без пробела перед номером, с кавычками в названии."""
    a = (addr or "").split(",")[0].strip()
    a = re.sub(r"(?<=[^\d\s])(?=\d)", " ", a)      # «גבירול157» -> «גבירול 157»
    a = re.sub(r"\s+", " ", a)
    for bad, good in SPELLING.items():
        a = a.replace(bad, good)
    out = []
    for v in (a, a.replace('"', "״"), a.replace('"', ""), re.sub(r"\s*\d+[א-ת]?\s*$", "", a).strip()):   # последний: без номера дома
        if v and v not in out:
            out.append(v)
    return out


def geocode(addr, city, cache, path):
    """Координаты по адресу. Сначала «улица + город» строго, потом только город (приблизительно)."""
    key = (addr + "|" + city).strip()
    if key in cache:
        return cache[key]
    tries = []
    if city:
        for v in addr_variants(addr):
            tries.append({"street": v, "city": city, "country": "Israel"})
    if city:
        tries.append({"city": city, "country": "Israel"})
    tries.append({"q": ", ".join(x for x in (addr, city, "Israel") if x)})
    result = None
    for params in tries:
        params = dict(params, format="json", limit="1", countrycodes="il")
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
        try:
            data = json.loads(http_get(url, retries=2))
        except Exception:  # noqa: BLE001
            data = []
        time.sleep(1.1)
        if data:
            result = [float(data[0]["lat"]), float(data[0]["lon"])]
            if "street" not in params:
                result.append("approx")
            break
    cache[key] = result
    json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return result


def collect_shufersal(a, cache_unused=None):
    """-> (stores, get_rows). stores: [{num,name,address,city}], get_rows(store)->(rows, stamp)."""
    print("   список магазинов Shufersal…")
    links = file_list(CAT_STORES, 0)
    if not links:
        print("   Shufersal: не нашёл файл магазинов (сайт мог измениться)")
        return [], None
    newest_l = sorted(links, key=link_time)[-1]
    print("   файлов магазинов: %d, беру: %s" % (len(links), newest_l[:110]))
    stores = parse_stores(decode_xml_bytes(http_get(newest_l, binary=True)))
    print("   магазинов в файле:", len(stores))

    def get_rows(s):
        allls = file_list(CAT_PRICES_FULL, int(s["num"]))
        ls = [l for l in allls if link_store(l) == s["num"]] or allls
        if not ls:
            return None, ""
        best = sorted(ls, key=link_time)[-1]
        return parse_prices(decode_xml_bytes(http_get(best, binary=True))), link_time(best)
    return stores, get_rows


def collect_cerberus(slug, a):
    import cerberus
    name, chain_id, user, pw = cerberus.CHAINS[slug]
    print("   %s: вход на Cerberus…" % name)
    cb = cerberus.Cerberus(user, pw)
    rows = cb.list_dir("/")
    print("   файлов в папке: %d" % len(rows))
    fn = cerberus.newest(rows, chain_id, "Stores")
    if not fn:
        locked = sum(1 for r in rows if cerberus.is_locked(r.get("fname", "")))
        if locked and locked == sum(1 for r in rows if r.get("type") == "file"):
            print("   %s: все %d файлов на сервере зашифрованы (.locked), читать нечего. "
                  "Это проблема на стороне сети, пропускаю." % (name, locked))
        else:
            print("   %s: не нашёл файл магазинов" % name)
        return [], None
    print("   файл магазинов:", fn)
    stores = parse_stores(decode_xml_bytes(cb.download(fn)))
    print("   магазинов в файле:", len(stores))

    def get_rows(s):
        f = cerberus.newest(rows, chain_id, "PriceFull", s["num"])
        if not f:
            return None, ""
        t = cerberus.parse_filename(f)[2]
        return parse_prices(decode_xml_bytes(cb.download(f))), (t.strftime("%Y%m%d%H%M") if t else "")
    return stores, get_rows


CHAIN_TITLES = {"shufersal": "Shufersal", "rami-levy": "Rami Levy", "yochananof": "Yochananof",
                "osher-ad": "Osher Ad", "tiv-taam": "Tiv Taam"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="", help="часть названия города или адреса магазина (иврит), например: תל אביב")
    ap.add_argument("--chains", default="shufersal,rami-levy,yochananof",
                    help="какие сети брать, через запятую (по умолчанию: shufersal,rami-levy,yochananof)")
    ap.add_argument("--max-stores", type=int, default=6, help="сколько магазинов брать от КАЖДОЙ сети (по умолчанию 6)")
    ap.add_argument("--min-stores", type=int, default=1, help="оставить товары, которые есть минимум в N магазинах")
    ap.add_argument("--out", default=os.path.join(HERE, "data", "prices.json"))
    ap.add_argument("--debug", action="store_true", help="печатать подробности")
    a = ap.parse_args()
    global DEBUG
    DEBUG = a.debug
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    cpath = os.path.join(os.path.dirname(a.out), "geocache.json")
    cache = json.load(open(cpath, encoding="utf-8")) if os.path.exists(cpath) else {}
    cache = {k: v for k, v in cache.items() if v and len(v) == 2}   # неточные результаты пробуем заново

    items, out_stores, stamp = {}, [], ""
    chains_used = [c.strip() for c in a.chains.split(",") if c.strip()]
    for ci, slug in enumerate(chains_used, 1):
        print("\n[%d/%d] сеть %s" % (ci, len(chains_used), CHAIN_TITLES.get(slug, slug)))
        try:
            stores, get_rows = collect_shufersal(a) if slug == "shufersal" else collect_cerberus(slug, a)
        except Exception as e:  # noqa: BLE001
            print("   !! сеть %s пропущена: %s" % (slug, e))
            continue
        if a.city:
            stores = [s for s in stores if a.city in city_name(s["city"]) or a.city in s["city"] or a.city in s["address"] or a.city in s["name"]]
            print("   подходит под «%s»: %d" % (a.city, len(stores)))
        if not stores:
            print("   нет магазинов под фильтр — сеть пропущена")
            continue
        for s in stores[: a.max_stores]:
            try:
                rows, st = get_rows(s)
            except Exception as e:  # noqa: BLE001
                print("   магазин", s["num"], "пропущен:", e); continue
            if not rows:
                print("   магазин", s["num"], s["name"], "— нет файла цен"); continue
            sid = slug + "-" + s["num"]
            print("   %-28s %6d товаров" % (s["name"][:28], len(rows)))
            stamp = max(stamp, st or "")
            for r in rows:
                code = r["b"] if r.get("t") != "0" else slug + ":" + r["b"]    # внутренние коды сети не склеиваем между сетями
                it = items.setdefault(code, {"b": code, "n": r["n"], "m": r["m"], "q": r["q"], "u": r["u"], "p": {}})
                it["p"][sid] = round(r["price"], 2)
            s["id"], s["chain"] = sid, slug
            out_stores.append(s)

    print("\nкоординаты магазинов (OpenStreetMap, ~1 секунда на магазин)…")
    final = []
    for s in out_stores:
        cname = city_name(s["city"], a.city)
        ll = geocode(s["address"], cname, cache, cpath)
        if not ll:
            print("   не нашёл координаты:", s["name"], s["address"], cname); continue
        if len(ll) > 2:
            print("   %s: точный адрес не найден, поставил центр города %s" % (s["name"], cname))
        final.append({"id": s["id"], "chain": s["chain"], "name": s["name"], "city": cname, "address": s["address"], "lat": ll[0], "lon": ll[1], "approx": len(ll) > 2})

    if not final:
        sys.exit("\nНичего не получилось собрать (0 магазинов с ценами и координатами). Файл %s не изменён.\n"
                 "Запустите ещё раз с --debug и пришлите мне весь текст из Терминала." % a.out)
    print("сохраняю…")
    ok = {s["id"] for s in final}
    keep = []
    for it in items.values():
        it["p"] = {k: v for k, v in it["p"].items() if k in ok}
        if it["p"] and len(it["p"]) >= a.min_stores:
            keep.append(it)
    upd = datetime.strptime(stamp, "%Y%m%d%H%M").isoformat() if stamp else datetime.now().isoformat(timespec="minutes")
    used = sorted({s["chain"] for s in final})
    json.dump({"demo": False, "updated": upd, "chains": {c: CHAIN_TITLES.get(c, c) for c in used}, "stores": final, "items": keep},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    multi = sum(1 for it in keep if len({k.rsplit("-", 1)[0] for k in it["p"]}) > 1)
    print("Готово: %d магазинов (%s), %d товаров, из них в нескольких сетях: %d -> %s (%.1f МБ)"
          % (len(final), ", ".join(used), len(keep), multi, a.out, os.path.getsize(a.out) / 1e6))


if __name__ == "__main__":
    main()
