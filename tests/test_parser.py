"""Запуск: python3 tests/test_parser.py
Проверяет разбор файлов на искусственных примерах (UTF-8, UTF-16, gzip, zip).
Живые файлы Shufersal этот тест не проверяет."""
import gzip, io, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch_prices as fp

PRICES = """<?xml version="1.0" encoding="utf-8"?>
<root><ChainId>7290027600007</ChainId><StoreId>001</StoreId><Items Count="3">
<Item><ItemCode>7290000000011</ItemCode><ItemName>חלב 3% תנובה</ItemName><ManufacturerName>תנובה</ManufacturerName>
<UnitQty>ליטר</UnitQty><Quantity>1.00</Quantity><UnitOfMeasure>ליטר</UnitOfMeasure><ItemPrice>6.90</ItemPrice></Item>
<Item><ItemCode>7290000000028</ItemCode><ItemName>עגבניות</ItemName><ManufacturerName></ManufacturerName>
<Quantity>1.00</Quantity><UnitOfMeasure>ק"ג</UnitOfMeasure><ItemPrice>6.50</ItemPrice></Item>
<Item><ItemCode>7290000000035</ItemCode><ItemName>פריט בלי מחיר</ItemName><ItemPrice>0.00</ItemPrice></Item>
</Items></root>"""

STORES = """<?xml version="1.0" encoding="utf-16"?>
<asx:abap xmlns:asx="http://www.sap.com/abapxml"><asx:values><STORES>
<STORE><STOREID>001</STOREID><STORENAME>שופרסל דיל דיזנגוף</STORENAME><ADDRESS>דיזנגוף 50</ADDRESS><CITY>תל אביב</CITY></STORE>
<STORE><STOREID>12</STOREID><STORENAME>שופרסל שלי</STORENAME><ADDRESS>הרצל 5</ADDRESS><CITY>רמת גן</CITY></STORE>
</STORES></asx:values></asx:abap>"""


def check_prices(raw, label):
    rows = fp.parse_prices(fp.decode_xml_bytes(raw))
    assert len(rows) == 2, (label, rows)          # товар с ценой 0 отброшен
    assert rows[0]["b"] == "7290000000011" and rows[0]["price"] == 6.9 and rows[0]["q"] == "1.00 ליטר", rows[0]
    assert rows[1]["n"] == "עגבניות" and rows[1]["u"] == 'ק"ג'
    print("OK prices:", label)


check_prices(PRICES.encode("utf-8"), "utf-8")
check_prices(gzip.compress(PRICES.encode("utf-8")), "gzip")
check_prices(gzip.compress(("\ufeff" + PRICES).encode("utf-16")), "gzip+utf-16")
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("p.xml", PRICES.encode("utf-8"))
check_prices(buf.getvalue(), "zip")

st = fp.parse_stores(fp.decode_xml_bytes(gzip.compress(STORES.encode("utf-16"))))
assert [s["num"] for s in st] == ["1", "12"], st
assert st[0]["city"] == "תל אביב" and st[1]["address"] == "הרצל 5"
print("OK stores")

links = ["https://x/PriceFull7290027600007-001-202612190300.gz", "https://x/PriceFull7290027600007-001-202612181500.gz",
         "https://x/PriceFull7290027600007-012-202612190300.gz"]
assert sorted([l for l in links if fp.link_store(l) == "1"], key=fp.link_time)[-1].endswith("202612190300.gz")
assert fp.link_store(links[2]) == "12"
print("OK links")
print("Все проверки разбора пройдены")

assert fp.city_name("5000") == "תל אביב" and fp.city_name("רמת גן") == "רמת גן" and fp.city_name("99999", "חולון") == "חולון"
print("OK city codes")

v = fp.addr_variants('צה"ל 71, מרכ')
assert v[0] == 'צה"ל 71' and 'צהל 71' in v and 'צה"ל' in v, v
assert fp.addr_variants("אבן גבירול157")[0] == "אבן גבירול 157"
assert fp.addr_variants("ויצמן 6")[0] == "ויצמן 6"
print("OK address variants")
assert fp.addr_variants("ארלוזרוב 53")[0] == "ארלוזורוב 53"
print("OK spelling")

real = ["https://x.net/pricefull/PriceFull7290027600007-001-117-20261219-030000.gz?sv=2014-02-14",
        "https://x.net/pricefull/PriceFull7290027600007-001-117-20261218-150000.gz?sv=2014-02-14",
        "https://x.net/pricefull/PriceFull7290027600007-001-069-20261219-030000.gz?sv=2014-02-14"]
assert fp.link_store(real[0]) == "117" and fp.link_store(real[2]) == "69", (fp.link_store(real[0]), fp.link_store(real[2]))
assert fp.link_time(real[0]) == "202612190300" and fp.link_time(real[1]) == "202612181500"
assert sorted([l for l in real if fp.link_store(l) == "117"], key=fp.link_time)[-1] == real[0], "самый свежий файл магазина"
st = "https://x.net/stores/Stores7290027600007-000-20261219-020.gz?sv=2014-02-14"
assert fp.link_time(st) == "202612190200"
print("OK real file names")

# новые сайты сетей: имена файлов и ссылки
assert fp._bina_stamp("PriceFull7290058134977-000-042-20261219-051056.GZ") == "202612190510"
hh = 'href="https://hazihinamprod01.blob.core.windows.net/regulatories/PriceFull7290700100008-000-219-20261220-052706.gz"'
m = fp.HH_LINK_RE.findall(hh)[0]
assert m[1] == "PriceFull" and m[3] == "219" and m[4] + m[5] == "20261220052706", m
st = fp.HH_LINK_RE.findall('href="https://x.net/regulatories/StoresFull7290700100008-000-20261220-010718.gz"')[0]
assert st[1] == "StoresFull" and st[4] == "20261220", st
assert "laibcatalog" in fp.LAIB_API and fp.collect.__doc__
print("OK new chain sites")
