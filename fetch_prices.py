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
from datetime import datetime, timedelta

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
# полный справочник кодов населённых пунктов (data.gov.il, ЦСБ); выше — короткие имена для крупных городов
try:
    _cc = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "city_codes.json"), encoding="utf-8"))
    CITY_CODES = dict(_cc, **CITY_CODES)
except (OSError, ValueError):
    pass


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


STORES_CACHE = os.environ.get("ZOLGO_STORES_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "zolgo", "stores")


def stores_cache_save(slug, stores):
    """Последний удачный список магазинов сети: сети иногда день-два не выкладывают файл магазинов, а цены выкладывают."""
    if not stores:
        return
    try:
        os.makedirs(STORES_CACHE, exist_ok=True)
        json.dump(stores, open(os.path.join(STORES_CACHE, slug + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    except OSError:
        pass


def stores_cache_load(slug):
    try:
        return json.load(open(os.path.join(STORES_CACHE, slug + ".json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def collect_cerberus(slug, a):
    import cerberus
    name, chain_id, user, pw = cerberus.CHAINS[slug]
    print("   %s: вход на Cerberus…" % name)
    cb = cerberus.Cerberus(user, pw)
    rows = cb.list_dir("/")
    print("   файлов в папке: %d" % len(rows))
    fn = cerberus.newest(rows, chain_id, "Stores")
    if not fn and stores_cache_load(slug):
        stores = stores_cache_load(slug)
        print("   %s: файла магазинов сегодня нет — беру последний известный список (%d магазинов)" % (name, len(stores)))
    elif not fn:
        locked = sum(1 for r in rows if cerberus.is_locked(r.get("fname", "")))
        if locked and locked == sum(1 for r in rows if r.get("type") == "file"):
            print("   %s: все %d файлов на сервере зашифрованы (.locked), читать нечего. "
                  "Это проблема на стороне сети, пропускаю." % (name, locked))
        else:
            print("   %s: не нашёл файл магазинов" % name)
        return [], None
    else:
        print("   файл магазинов:", fn)
        stores = parse_stores(decode_xml_bytes(cb.download(fn)))
        print("   магазинов в файле:", len(stores))
        stores_cache_save(slug, stores)

    def get_rows(s):
        f = cerberus.newest(rows, chain_id, "PriceFull", s["num"])
        if not f:
            return None, ""
        t = cerberus.parse_filename(f)[2]
        return parse_prices(decode_xml_bytes(cb.download(f))), (t.strftime("%Y%m%d%H%M") if t else "")
    return stores, get_rows


HH_BASE = "https://shop.hazi-hinam.co.il/Prices"
HH_LINK_RE = re.compile(r'href="(https://[^"]+/regulatories/([A-Za-z]+)(\d{13})-\d{3}-?(\d+)?-?(\d{8})-(\d{6})\.gz)"')


def hh_links(ftype, day=""):
    """Файлы Хеци Хинам за день (по умолчанию — свежие), все страницы: [(url, вид, магазин, 'ГГГГММДДЧЧММСС')]."""
    out, seen = [], set()
    for page in range(1, 30):
        html = http_get("%s?p=%d&s=&f=&t=%d&d=%s" % (HH_BASE, page, ftype, day))
        found = [m for m in HH_LINK_RE.findall(html) if m[0] not in seen]
        if not found:
            break
        for url, kind, _chain, store, d, t in found:
            seen.add(url)
            out.append((url, kind, (store or "").lstrip("0") or "0", d + t))
    return out


def collect_hazihinam(a, cache_unused=None):
    """Хеци Хинам выкладывает файлы на своём сайте (shop.hazi-hinam.co.il/Prices), ссылки ведут в Azure Blob."""
    print("   список магазинов Hatzi Hinam…")
    sl = [x for x in hh_links(3) if x[1].startswith("Stores")]
    if not sl:
        print("   Hatzi Hinam: не нашёл файл магазинов (сайт мог измениться)")
        return [], None
    url = sorted(sl, key=lambda x: x[3])[-1][0]
    print("   файл магазинов:", url.rsplit("/", 1)[-1])
    stores = [s for s in parse_stores(decode_xml_bytes(http_get(url, binary=True)))
              if not s["address"].startswith("http")]          # интернет-магазин (доставка) — не точка на карте
    print("   магазинов в файле:", len(stores))
    newest = {}
    today = datetime.now()
    for back in range(3):                                      # сегодня, вчера, позавчера — PriceFull бывает не каждый день
        day = (today - timedelta(days=back)).strftime("%Y-%m-%d")
        for u, kind, store, stamp in hh_links(1, day):
            if kind == "PriceFull" and (store not in newest or stamp > newest[store][1]):
                newest[store] = (u, stamp)
        if all(s["num"] in newest for s in stores):
            break

    def get_rows(s):
        f = newest.get(s["num"])
        if not f:
            return None, ""
        return parse_prices(decode_xml_bytes(http_get(f[0], binary=True))), f[1][:12]
    return stores, get_rows


LAIB_API = "https://laibcatalog.co.il/webapi"
LAIB_CHAINS = {"victory": "7290696200003", "mahsanei-hashuk": "7290661400001", "h-cohen": "7290455000004"}


def collect_laib(slug, a=None):
    """Victory, Mahsanei HaShuk, H. Cohen: laibcatalog.co.il/<сеть>/index.html, JSON-API /webapi/api/getfiles и getbranches.
    Файла магазинов нет — только номер и название (обычно город или район), поэтому координаты приблизительные."""
    edi = LAIB_CHAINS[slug]
    print("   %s: список филиалов и файлов…" % CHAIN_TITLES.get(slug, slug))
    branches = json.loads(http_get("%s/api/getbranches?edi=%s" % (LAIB_API, edi)))
    files = json.loads(http_get("%s/api/getfiles?edi=%s" % (LAIB_API, edi)))
    newest = {}
    for f in files:
        if f.get("fileType") != "pricefull":
            continue
        n = str(int(f.get("branchNumber") or 0))
        if n not in newest or f["fileDate"] > newest[n]["fileDate"]:
            newest[n] = f
    stores = []
    for b in branches:
        n = str(int(b.get("number") or 0))
        name = (b.get("name") or "").strip()
        if not name or "אינטרנט" in name or "משלוח" in name:
            continue                                            # интернет-магазин — не точка на карте
        name = re.sub(r"^\s*\d+\s*", "", name)                   # «1 ב"ש-בית אשל» -> «ב"ש-בית אשל»
        city = name.replace("סניף", "").replace('ב"ש', "באר שבע").replace('ת"א', "תל אביב").replace('פ"ת', "פתח תקווה").strip(" -")
        stores.append({"num": n, "name": name, "address": "", "city": city})
    print("   филиалов: %d, с файлом цен: %d" % (len(stores), sum(1 for s in stores if s["num"] in newest)))

    def get_rows(s):
        f = newest.get(s["num"])
        if not f:
            return None, ""
        url = "%s/%s/%s" % (LAIB_API, edi, urllib.parse.quote(f["fileName"]))
        return parse_prices(decode_xml_bytes(http_get(url, binary=True))), re.sub(r"\D", "", f["fileDate"])[:12]
    return stores, get_rows


# Площадка binaprojects.com: у каждой сети свой поддомен, API одинаковый
BINA_CHAINS = {"shefa-birkat-hashem": ("Shefa Birkat Hashem", "shefabirkathashem"), "mishnat-yosef": ("Mishnat Yosef", "ktshivuk"),
               "super-sapir": ("Super Sapir", "supersapir"), "king-store": ("King Store", "kingstore"),
               "maayan-2000": ("Maayan 2000", "maayan2000"), "zol-vebegadol": ("Zol VeBegadol", "zolvebegadol"),
               "shuk-hayir": ("Shuk HaIr", "shuk-hayir"), "super-bareket": ("Super Bareket", "superbareket"),
               "city-market-kg": ("City Market Kiryat Gat", "citymarketkiryatgat")}


def _bina_post(base, path, data=None):
    body = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(base + path, data=body, headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8-sig"))


def _bina_stamp(fn):
    m = re.search(r"-(\d{8})-?(\d{4,6})\.", fn)
    return (m.group(1) + m.group(2))[:12] if m else ""


def collect_bina(slug, a=None):
    """Сети на binaprojects.com: MainIO_Hok.aspx (список файлов, тип 1 — магазины, 4 — PriceFull), файлы в /Download/<имя>."""
    title, host = BINA_CHAINS[slug]
    base = "https://%s.binaprojects.com/" % host
    print("   %s: список файлов…" % title)
    sfiles = [f["FileNm"] for f in _bina_post(base, "MainIO_Hok.aspx", {"WStore": 0, "WDate": "", "WFileType": 1})]
    if not sfiles:
        print("   %s: нет файла магазинов" % title)
        return [], None
    raw = None
    for sfn in sorted(sfiles, key=_bina_stamp, reverse=True)[:3]:   # самый свежий не скачался — берём предыдущий
        try:
            raw = http_get(base + "Download/" + sfn, binary=True)
            break
        except Exception as e:  # noqa: BLE001
            print("   %s: %s не скачался (%s), пробую предыдущий" % (title, sfn, e))
    if raw is None:
        return [], None
    stores = [s for s in parse_stores(decode_xml_bytes(raw))
              if "אינטרנט" not in s["name"] and "אונליין" not in s["name"] and not s["address"].startswith("http")
              and s["address"].strip().lower() not in ("", "unknown")]
    newest = {}
    for f in _bina_post(base, "MainIO_Hok.aspx", {"WStore": 0, "WDate": "", "WFileType": 4}):
        m = re.match(r"PriceFull\d{13}-\d{3}-(\d+)-", f["FileNm"], re.I)
        if not m:
            continue
        n = m.group(1).lstrip("0") or "0"
        if n not in newest or _bina_stamp(f["FileNm"]) > _bina_stamp(newest[n]):
            newest[n] = f["FileNm"]
    print("   магазинов: %d, с файлом цен: %d" % (len(stores), sum(1 for s in stores if s["num"] in newest)))

    def get_rows(s):
        fn = newest.get(s["num"])
        if not fn:
            return None, ""
        return parse_prices(decode_xml_bytes(http_get(base + "Download/" + fn, binary=True))), _bina_stamp(fn)
    return stores, get_rows


CARREFOUR = "https://prices.carrefour.co.il/"


def collect_carrefour(a=None):
    """Carrefour (бывшие Yenot Bitan и Mega): страница со списком файлов за день прямо в JS (const path, const files);
    файлы лежат в /<ГГГГММДД>/<имя>. Если сегодня ещё пусто — берём вчера."""
    files, path = [], ""
    for back in range(3):
        day = (datetime.now() - timedelta(days=back)).strftime("%d/%m/%Y")
        page = http_get(CARREFOUR + ("?date=%s" % urllib.parse.quote(day) if back else ""))
        mp, mf = re.search(r"const path = '(\d{8})'", page), re.search(r"const files = (\[.*?\]);", page, re.S)
        if mp and mf:
            path, files = mp.group(1), json.loads(mf.group(1))
            if any(f["name"].startswith("PriceFull") for f in files):
                break
    sfn = next((f["name"] for f in files if f["name"].startswith("Stores")), None)
    if not sfn:
        print("   Carrefour: не нашёл файл магазинов")
        return [], None
    stores = [s for s in parse_stores(decode_xml_bytes(http_get(CARREFOUR + path + "/" + sfn, binary=True)))
              if "אונליין" not in s["name"] and "אינטרנט" not in s["name"]]
    newest = {}
    for f in files:
        m = re.match(r"PriceFull\d{13}-\d{3}-(\d+)-(\d{8})-(\d{6})", f["name"])
        if m:
            n = m.group(1).lstrip("0") or "0"
            if n not in newest or m.group(2) + m.group(3) > newest[n][1]:
                newest[n] = (f["name"], m.group(2) + m.group(3))
    print("   Carrefour: магазинов %d, с файлом цен %d (файлы за %s)" % (len(stores), sum(1 for s in stores if s["num"] in newest), path))

    def get_rows(s):
        f = newest.get(s["num"])
        if not f:
            return None, ""
        return parse_prices(decode_xml_bytes(http_get(CARREFOUR + path + "/" + f[0], binary=True))), f[1][:12]
    return stores, get_rows


def collect(slug, a=None):
    """Сеть -> (stores, get_rows): по сайту, где она выкладывает файлы."""
    if slug == "shufersal":
        return collect_shufersal(a)
    if slug == "hazi-hinam":
        return collect_hazihinam(a)
    if slug in LAIB_CHAINS:
        return collect_laib(slug, a)
    if slug in BINA_CHAINS:
        return collect_bina(slug, a)
    if slug == "carrefour":
        return collect_carrefour(a)
    return collect_cerberus(slug, a)


CHAIN_TITLES = {"shufersal": "Shufersal", "rami-levy": "Rami Levy", "yochananof": "Yochananof", "hazi-hinam": "Hatzi Hinam", "victory": "Victory", "mahsanei-hashuk": "Mahsanei HaShuk", "h-cohen": "H. Cohen",
                "osher-ad": "Osher Ad", "tiv-taam": "Tiv Taam", "carrefour": "Carrefour"}
CHAIN_TITLES.update({k: v[0] for k, v in BINA_CHAINS.items()})
CHAIN_TITLES.update({"keshet": "Keshet Teamim", "salach-dabach": "Salach Dabach", "freshmarket": "Freshmarket", "politzer": "Politzer"})
# все сети, что собираем каждую ночь; сеть с недоступными файлами (зашифрованы, сайт сломан) просто пропускается
DEFAULT_CHAINS = ["shufersal", "rami-levy", "hazi-hinam", "victory", "mahsanei-hashuk", "h-cohen", "carrefour"] + list(BINA_CHAINS) + \
                 ["yochananof", "osher-ad", "politzer", "freshmarket", "tiv-taam", "keshet", "salach-dabach"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="", help="часть названия города или адреса магазина (иврит), например: תל אביב")
    ap.add_argument("--chains", default=",".join(DEFAULT_CHAINS),
                    help="какие сети брать, через запятую (по умолчанию все из DEFAULT_CHAINS)")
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
            stores, get_rows = collect(slug, a)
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
