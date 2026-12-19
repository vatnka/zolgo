"""Проверка клиента Cerberus на имитации сервера (настоящий сайт отсюда недоступен).
Запуск: python3 tests/test_cerberus.py"""
import gzip, json, os, sys, threading, urllib.parse, http.server, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import cerberus

CID = "7290058140886"
STORES_XML = ('<?xml version="1.0" encoding="utf-8"?><Root><SubChains><SubChain><SubChainId>1</SubChainId><Stores>'
              '<Store><StoreId>43</StoreId><StoreName>רמי לוי תל אביב</StoreName><Address>הברזל 1</Address><City>תל אביב</City></Store>'
              '<Store><StoreId>5</StoreId><StoreName>רמי לוי חיפה</StoreName><Address>הנמל 2</Address><City>חיפה</City></Store>'
              '</Stores></SubChain></SubChains></Root>').encode("utf-8")
def prices(p1):
    return ('<Root><Items><Item><ItemCode>7290000000001</ItemCode><ItemType>1</ItemType><ItemName>חלב תנובה 3%% 1 ליטר</ItemName>'
            '<ManufacturerName>תנובה</ManufacturerName><ItemPrice>%s</ItemPrice><Quantity>1</Quantity><UnitOfMeasure>ליטר</UnitOfMeasure></Item>'
            '<Item><ItemCode>123</ItemCode><ItemType>0</ItemType><ItemName>עגבניות</ItemName><ItemPrice>5.9</ItemPrice></Item>'
            '</Items></Root>' % p1).encode("utf-8")
FILES = {
    "Stores%s-000-202612190200.xml" % CID: STORES_XML,
    "PriceFull%s-001-043-202612190300.gz" % CID: gzip.compress(prices("6.50")),
    "PriceFull%s-001-043-202612180300.gz" % CID: gzip.compress(prices("9.99")),   # старый — брать нельзя
    "PriceFull%s-001-005-202612190300.gz" % CID: gzip.compress(prices("7.00")),
    "NULL": b"",
    "PriceFull7299999999999-001-043-202612190300.gz": gzip.compress(prices("1.00")),   # чужая сеть
}
state = {"expire": True}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype="text/html", extra=None):
        self.send_response(code); self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def authed(self): return "sess=ok" in (self.headers.get("Cookie") or "")
    def do_GET(self):
        if self.path == "/login":
            return self._send(200, b'<meta name="csrftoken" content="T1">', extra={"Set-Cookie": "sess=pre; Path=/"})
        if self.path.startswith("/file/d/"):
            if not self.authed(): return self._send(200, b"<html>login</html>")
            name = urllib.parse.unquote(self.path[len("/file/d/"):])
            return self._send(200, FILES[name], "application/octet-stream") if name in FILES else self._send(404, b"no")
        self._send(404, b"")
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); f = urllib.parse.parse_qs(self.rfile.read(n).decode())
        if self.path == "/login/user":
            if f.get("username") != ["RamiLevi"] or f.get("csrftoken") != ["T1"]:
                return self._send(302, b"", extra={"Location": "/login"})
            return self._send(302, b"", extra={"Location": "/file", "Set-Cookie": "sess=ok; Path=/"})
        if self.path == "/file/json/dir":
            if not self.authed() or f.get("csrftoken") != ["T2"]:
                return self._send(200, b"<html>login</html>")
            rows = [{"fname": k, "type": "file"} for k in FILES]
            return self._send(200, json.dumps({"aaData": rows}).encode(), "application/json")
        self._send(404, b"")
    def do_GET_file(self): pass

# /file страница после входа отдаёт новый csrf
_orig = H.do_GET
def do_GET(self):
    if self.path == "/file":
        return self._send(200, b'<meta name="csrftoken" content="T2">')
    return _orig(self)
H.do_GET = do_GET

srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_port

# --- имена файлов
t, s, w = cerberus.parse_filename("PriceFull%s-001-043-202612190300.gz" % CID)
assert (t, s, str(w)) == ("PriceFull", "043", "2026-12-19 03:00:00"), (t, s, w)
t, s, w = cerberus.parse_filename("PriceFull%s-001-043-20261219-030000.gz" % CID)
assert (t, s, str(w)) == ("PriceFull", "043", "2026-12-19 03:00:00")
t, s, w = cerberus.parse_filename("Stores%s-000-202612190200.xml" % CID)
assert (t, s) == ("Stores", None) and w is not None
assert cerberus.same_store("043", "43") and not cerberus.same_store("43", "5")
print("OK filenames")

# --- вход / список / скачивание
cb = cerberus.Cerberus("RamiLevi", "", base)
rows = cb.list_dir("/")
assert len(rows) == len(FILES) and cb.csrf == "T2"
assert cerberus.newest(rows, CID, "Stores").startswith("Stores")
assert cerberus.newest(rows, CID, "PriceFull", "43") == "PriceFull%s-001-043-202612190300.gz" % CID
assert cerberus.newest(rows, CID, "PriceFull", "5") == "PriceFull%s-001-005-202612190300.gz" % CID
assert cerberus.newest(rows, CID, "PriceFull", "99") is None
assert gzip.decompress(cb.download("PriceFull%s-001-043-202612190300.gz" % CID)) == prices("6.50")
try:
    cerberus.Cerberus("wrong", "", base).login(); raise SystemExit("ожидалась ошибка входа")
except cerberus.CerberusError:
    pass
print("OK login/list/download")

# --- полный прогон fetch_prices.main с имитацией
os.environ["ZOLGO_CERBERUS_BASE"] = base
import importlib; importlib.reload(cerberus)
import fetch_prices as fp
cerberus.BASE = base
fp.geocode = lambda addr, city, cache, path: (32.08, 34.78)
fp.time.sleep = lambda x: None
out = os.path.join(tempfile.mkdtemp(), "prices.json")
sys.argv = ["fetch_prices.py", "--city", "תל אביב", "--chains", "rami-levy", "--out", out]
fp.main()
d = json.load(open(out, encoding="utf-8"))
assert [s["id"] for s in d["stores"]] == ["rami-levy-43"], d["stores"]          # хайфа отфильтрована
assert d["chains"] == {"rami-levy": "Rami Levy"}
by = {i["b"]: i for i in d["items"]}
assert by["7290000000001"]["p"] == {"rami-levy-43": 6.5}, by["7290000000001"]   # свежий файл, не старый
assert "rami-levy:123" in by and by["7290000000001"]["m"] == "תנובה"
assert d["updated"].startswith("2026-12-19T03:00")
print("OK end-to-end (mock Cerberus)")
