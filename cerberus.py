"""Клиент площадки Cerberus (url.publishedprices.co.il): Rami Levy, Yochananof, Osher Ad и др.
Только стандартная библиотека Python. Логины сетей публичные (список на сайте gov.il).
Протокол: GET /login -> csrf в <meta name="csrftoken">; POST /login/user; список файлов: POST /file/json/dir;
скачивание: GET /file/d/<имя>. Сессия живёт ~30 минут (при истечении приходит HTML вместо JSON)."""
import http.cookiejar, json, os, re, urllib.parse, urllib.request
from datetime import datetime

BASE = os.environ.get("ZOLGO_CERBERUS_BASE", "https://url.publishedprices.co.il")   # переменная нужна только для тестов
UA = "ZolGo-price-fetcher/0.1 (personal project)"
CSRF_RE = re.compile(r'<meta\s+name="csrftoken"\s+content="([^"]+)"', re.I)

# slug -> (название, номер сети (ChainId), логин, пароль)
CHAINS = {
    "rami-levy": ("Rami Levy", "7290058140886", "RamiLevi", ""),
    "yochananof": ("Yochananof", "7290803800003", "yohananof", ""),
    "osher-ad": ("Osher Ad", "7290103152017", "osherad", ""),
    "tiv-taam": ("Tiv Taam", "7290873255550", "TivTaam", ""),
    "keshet": ("Keshet Teamim", "7290785400000", "Keshet", ""),
    "salach-dabach": ("Salach Dabach", "7290526500006", "SalachD", "12345"),
    "freshmarket": ("Freshmarket", "7290876100000", "freshmarket", ""),
    "politzer": ("Politzer", "7291059100008", "politzer", ""),
}


class CerberusError(RuntimeError):
    pass


class Cerberus:
    def __init__(self, username, password="", base=BASE):
        self.user, self.pw, self.base = username, password, base.rstrip("/")
        self.csrf = None
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def _req(self, url, data=None):
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
        with self.op.open(req, timeout=90) as r:
            return r.read(), r.geturl(), r.headers.get("Content-Type", "")

    def login(self):
        raw, _, _ = self._req(self.base + "/login")
        m = CSRF_RE.search(raw.decode("utf-8", "replace"))
        if not m:
            raise CerberusError("на странице входа нет csrf-токена (сайт мог измениться)")
        raw, url, _ = self._req(self.base + "/login/user", {
            "r": "", "username": self.user, "password": self.pw, "Submit": "Sign in", "csrftoken": m.group(1)})
        if urllib.parse.urlparse(url).path.startswith("/login"):
            raise CerberusError("вход отклонён для пользователя %r" % self.user)
        m = CSRF_RE.search(raw.decode("utf-8", "replace"))
        if not m:
            raise CerberusError("после входа нет csrf-токена")
        self.csrf = m.group(1)

    def list_dir(self, folder="/", search=""):
        if not self.csrf:
            self.login()
        for _ in range(2):
            raw, _, ctype = self._req(self.base + "/file/json/dir", {
                "iDisplayLength": 100000, "sSearch": search, "cd": folder, "csrftoken": self.csrf})
            # настоящий сервер отдаёт JSON с Content-Type text/plain, поэтому смотрим на содержимое
            text = raw.decode("utf-8", "replace").lstrip("\ufeff \r\n\t")
            if text.startswith("{"):
                try:
                    data = json.loads(text)
                except ValueError:
                    data = None
                if isinstance(data, dict) and "aaData" in data:
                    return data["aaData"]
            self.login()        # сессия истекла (пришла HTML-страница)
        raise CerberusError("список файлов так и не пришёл в виде JSON")

    def download(self, name, folder="/"):
        if not self.csrf:
            self.login()
        prefix = "" if folder == "/" else folder.strip("/") + "/"
        url = "%s/file/d/%s%s" % (self.base, prefix, urllib.parse.quote(name))
        raw, _, ctype = self._req(url)
        if "text/html" in ctype:
            self.login()
            raw, _, ctype = self._req(url)
            if "text/html" in ctype:
                raise CerberusError("вместо файла пришла HTML-страница: " + name)
        return raw


FILE_RE = re.compile(r"^([A-Za-z]+)(\d{13})-(.+?)\.(?:gz|xml|zip)$", re.I)
PREFIXES = (("pricefull", "PriceFull"), ("promofull", "PromoFull"), ("storesfull", "Stores"),
            ("price", "Price"), ("promo", "Promo"), ("stores", "Stores"))


def parse_filename(name):
    """-> (тип, номер магазина|None, время datetime|None).
    PriceFull7290058140886-001-043-202612190300.gz  /  PriceFull...-001-043-20261219-030000.gz"""
    low = name.lower()
    ftype = next((t for p, t in PREFIXES if low.startswith(p)), None)
    m = FILE_RE.match(name)
    if not m:
        return ftype, None, None
    seg = m.group(3).split("-")
    di = next((i for i, s in enumerate(seg) if len(s) in (8, 12) and s.isdigit()), None)
    store = when = None
    if di is not None:
        if di >= 2:
            store = seg[di - 1]
        elif di == 1 and ftype not in ("Stores", None):
            store = seg[0]
        try:
            if len(seg[di]) == 12:
                when = datetime.strptime(seg[di], "%Y%m%d%H%M")
            else:
                nxt = seg[di + 1] if di + 1 < len(seg) else ""
                when = datetime.strptime(seg[di] + (nxt if len(nxt) == 6 and nxt.isdigit() else ""),
                                         "%Y%m%d%H%M%S" if len(nxt) == 6 and nxt.isdigit() else "%Y%m%d")
        except ValueError:
            when = None
    return ftype, store, when


def is_locked(name):
    """Файлы с окончанием .locked (в 12.2026 так у всей папки Yochananof) внутри зашифрованы
    (метка RNSMWARE в начале), это не XML."""
    return name.lower().endswith(".locked")


def same_store(a, b):
    if a is None or b is None:
        return False
    return int(a) == int(b) if a.isdigit() and b.isdigit() else a == b


def newest(rows, chain_id, ftype, store=None):
    """Самый свежий файл нужного типа (и магазина) из ответа list_dir."""
    best = None
    for r in rows:
        name = r.get("fname", "")
        if r.get("type") != "file" or not name or name.lower().startswith("null") or chain_id not in name:
            continue
        if is_locked(name):     # зашифрованные/недоступные файлы, прочитать нельзя
            continue
        t, s, w = parse_filename(name)
        if t != ftype or (store is not None and not same_store(s, store)):
            continue
        key = (w or datetime.min, name)
        if best is None or key > best[0]:
            best = (key, name)
    return best[1] if best else None
