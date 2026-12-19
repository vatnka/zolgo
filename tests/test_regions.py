"""Запуск: python3 tests/test_regions.py
Проверяет сборку цен по регионам на выдуманных магазинах, без сети."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import build_regions as br

# магазины: Тель-Авив, Рамат-Ган (на границе tlv и pta), Беэр-Шева, Эйлат (вне регионов), без координат
STORES = {
    "shufersal": [
        {"num": "1", "name": "TLV", "address": "a", "city": "5000", "ll": [32.08, 34.78]},
        {"num": "2", "name": "RG", "address": "b", "city": "8600", "ll": [32.08, 34.83]},
        {"num": "3", "name": "BSH", "address": "c", "city": "9000", "ll": [31.25, 34.79]},
        {"num": "4", "name": "EILAT", "address": "d", "city": "2600", "ll": [29.55, 34.95]},
        {"num": "5", "name": "NOWHERE", "address": "e", "city": "", "ll": None},
    ],
    "rami-levy": [
        {"num": "10", "name": "RL-TLV", "address": "f", "city": "תל אביב", "ll": [32.07, 34.79, "approx"]},
    ],
}
ROWS = {
    "1": [{"b": "729001", "n": "milk", "m": "", "q": "1", "u": "", "t": "1", "price": 6.9},
          {"b": "55", "n": "tomato", "m": "", "q": "1", "u": "", "t": "0", "price": 5.0}],
    "2": [{"b": "729001", "n": "milk", "m": "", "q": "1", "u": "", "t": "1", "price": 7.1}],
    "3": [{"b": "729002", "n": "bread", "m": "", "q": "1", "u": "", "t": "1", "price": 9.0}],
    "4": [{"b": "729001", "n": "milk", "m": "", "q": "1", "u": "", "t": "1", "price": 8.0}],
    "10": [{"b": "729001", "n": "milk", "m": "", "q": "1", "u": "", "t": "1", "price": 6.5},
           {"b": "55", "n": "tomato rl", "m": "", "q": "1", "u": "", "t": "0", "price": 4.0}],
}
calls = []


def collect(slug):
    if slug == "yochananof":
        raise RuntimeError("encrypted")
    def get_rows(s):
        calls.append(s["num"])
        return ROWS.get(s["num"]), "202612190300"
    return [dict(s) for s in STORES[slug]], get_rows


def locate(s):
    return next(x["ll"] for ch in STORES.values() for x in ch if x["num"] == s["num"])


index, data = br.build(["shufersal", "rami-levy", "yochananof"], collect, locate, br.REGIONS, log=lambda *a: None)

# 1. регионы: tlv, pta (Рамат-Ган на границе), bsh; Эйлат никуда не попал, его цены не скачивали
ids = [r["id"] for r in index["regions"]]
assert ids == ["tlv", "pta", "ris", "bsh"], ids   # Рамат-Ган и ТА-магазины в радиусе трёх регионов
assert "4" not in calls and "5" not in calls, calls
tlv = {s["id"] for s in data["tlv"]["stores"]}
assert tlv >= {"shufersal-1", "shufersal-2", "rami-levy-10"}, tlv
assert "shufersal-2" in {s["id"] for s in data["pta"]["stores"]}, "магазин на границе попадает в оба региона"
assert {s["id"] for s in data["bsh"]["stores"]} == {"shufersal-3"}
print("OK regions")

# 2. цены в регионе только своих магазинов; внутренние коды сетей не склеены
milk = next(i for i in data["tlv"]["items"] if i["b"] == "729001")
assert set(milk["p"]) == tlv and "shufersal-4" not in milk["p"], milk
codes = {i["b"] for i in data["tlv"]["items"]}
assert {"shufersal:55", "rami-levy:55"} <= codes, codes
assert not any(i["b"] == "729002" for i in data["tlv"]["items"]), "хлеб есть только в Беэр-Шеве"
print("OK items")

# 3. оглавление: сеть с ошибкой пропущена, приблизительные координаты помечены, дата из файлов
assert set(index["chains"]) == {"shufersal", "rami-levy"}, index["chains"]
assert next(s for s in data["tlv"]["stores"] if s["id"] == "rami-levy-10")["approx"] is True
assert index["updated"] == "2026-12-19T03:00:00" and data["tlv"]["updated"] == index["updated"]
r = next(r for r in index["regions"] if r["id"] == "bsh")
assert r["file"] == "regions/bsh.json" and r["stores"] == 1 and r["items"] == 1 and r["chains"] == ["shufersal"]
print("OK index")

# 4. быстрая проверка: --max-per-region ограничивает и прекращает обход, когда регионы заполнены
calls.clear()
index2, data2 = br.build(["shufersal"], collect, locate, [r for r in br.REGIONS if r["id"] == "tlv"], max_per_region=1, log=lambda *a: None)
assert len(data2["tlv"]["stores"]) == 1 and calls == ["1"], calls
print("OK max-per-region")
