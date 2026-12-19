#!/usr/bin/env python3
"""Проверки images.py без сети: подменный Open Food Facts."""
import io, json, os, sys, tempfile, urllib.error
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import images as I

TODAY = date(2026, 12, 19)

# 1. что проверять: новое — да; с фото — нет; без фото — раз в 30 дней
assert I.due(None, TODAY)
assert not I.due({"u": "http://x", "d": "2020-01-01"}, TODAY)
assert not I.due({"u": "", "d": "2026-12-01"}, TODAY)
assert I.due({"u": "", "d": "2026-11-01"}, TODAY)
print("OK recheck rules")


def err(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))


# 2. обход: найдено / нет / 404 / 429 с паузой / ошибка сети
answers = {"7290000000001": "http://img/1.200.jpg", "7290000000002": "", "7290000000004": "http://img/4.200.jpg"}
calls, slept = [], []
limited = {"n": 0}


def fake(code):
    calls.append(code)
    if code == "7290000000003":
        raise OSError("network down")
    if code == "7290000000004" and limited["n"] < 2:
        limited["n"] += 1
        raise err(429)
    if code == "7290000000005":
        return I.fetch_off(code, opener=lambda *a, **k: (_ for _ in ()).throw(err(404)))
    return answers[code]


cache = {}
codes = ["7290000000001", "7290000000002", "7290000000003", "7290000000004", "7290000000005"]
n, found = I.check(codes, cache, fetch=fake, log=lambda *_: None, today=TODAY, sleep=slept.append)
assert found == 2 and n == 5, (n, found)
assert cache["7290000000001"] == {"u": "http://img/1.200.jpg", "d": "2026-12-19"}
assert cache["7290000000002"]["u"] == "" and cache["7290000000005"]["u"] == ""   # 404 = нет в базе
assert "7290000000003" not in cache                                             # сеть упала — спросим завтра
assert [s for s in slept if s >= 60] == [60, 120], slept                        # 429: пауза и повтор того же
print("OK check: found / missing / 404 / 429 backoff / network error")

stop = {"n": 0}


def always_429(code):
    raise err(429)


n, found = I.check(["7290000000009"], {}, fetch=always_429, log=lambda *_: None, today=TODAY, sleep=lambda s: None)
assert n == 0
print("OK gives up after repeated 429")

# 3. порядок (ходовые первыми), файлы по регионам, ссылки в index.json
with tempfile.TemporaryDirectory() as site:
    os.makedirs(os.path.join(site, "regions"))
    items = [{"b": "7290000000001", "n": "a", "p": {"s1": 1}}, {"b": "7290000000002", "n": "b", "p": {"s1": 1, "s2": 1}},
             {"b": "123", "n": "внутренний код", "p": {"s1": 1}}]
    json.dump({"items": items}, open(os.path.join(site, "regions", "bsh.json"), "w"))
    json.dump({"t": {}}, open(os.path.join(site, "regions", "bsh.ru.json"), "w"))          # файл перевода не трогаем
    json.dump({"regions": [{"id": "bsh", "file": "regions/bsh.json", "items": 3}]}, open(os.path.join(site, "index.json"), "w"))
    assert I.wanted(site) == ["7290000000002", "7290000000001"], I.wanted(site)
    index = I.write_region_files(site, {"7290000000001": {"u": "http://img/1.200.jpg", "d": "x"}, "7290000000002": {"u": "", "d": "x"}})
    d = json.load(open(os.path.join(site, "regions", "bsh.img.json")))
    assert d["img"] == {"7290000000001": "http://img/1.200.jpg"} and "CC BY-SA" in d["src"]
    assert index["regions"][0]["img"]["n"] == 1 and index["regions"][0]["img"]["file"] == "regions/bsh.img.json"
print("OK region photo files + index")
# 4. общая выгрузка: потоком из gzip, ведущие нули, «нет фото» для отсутствующих, отметка даты
import gzip
tsv = "code\tproduct_name\timage_url\timage_small_url\textra\n" \
      "7290000000001\tmilk\thttp://img/1.jpg\thttp://img/1.200.jpg\tx\n" \
      "0729000000007\tno photo\t\t\tx\n" \
      "0012345678905\tpadded\thttp://img/p.jpg\thttp://img/p.200.jpg\tx\n" \
      "9999999999999\tforeign\thttp://img/f.jpg\thttp://img/f.200.jpg\tx\n"
blob = gzip.compress(tsv.encode())


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


cache = {"7290000000002": {"u": "http://old", "d": "2026-01-01"}}
rows, found = I.bulk(["7290000000001", "729000000007", "12345678905", "7290000000002", "7290000000099"], cache,
                     opener=lambda *a, **k: Resp(blob), today=TODAY, log=lambda *_: None)
assert (rows, found) == (4, 2), (rows, found)
assert cache["7290000000001"]["u"] == "http://img/1.200.jpg"
assert cache["12345678905"]["u"] == "http://img/p.200.jpg"          # у них с ведущими нулями, у нас без
assert cache["729000000007"]["u"] == "" and cache["7290000000099"]["u"] == ""
assert cache["7290000000002"]["u"] == "http://old"                  # найденное раньше не затираем
assert "9999999999999" not in cache and not I.bulk_due(cache, TODAY) and I.bulk_due({}, TODAY)
print("OK bulk export")
print("OK all images tests")
