#!/usr/bin/env python3
"""Снимки сетей с Mac: упаковка/распаковка без потерь, устаревший снимок не берётся."""
import gzip, json, os, sys, tempfile
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import snapshot

stores = [{"num": "1", "name": "א", "address": "רחוב 1", "city": "3000"}, {"num": "2", "name": "ב", "address": "", "city": "x"},
          {"num": "3", "name": "ג", "address": "", "city": "y"}]
rows = {"1": [{"b": "729000", "t": "1", "n": "חלב", "m": "תנובה", "q": "1 ליטר", "u": "ליטר", "price": 6.9},
              {"b": "55", "t": "0", "n": "לחם", "m": "", "q": "", "u": "", "price": 9.5}],
        "2": [{"b": "729000", "t": "1", "n": "חלב", "m": "תנובה", "q": "1 ליטר", "u": "ליטר", "price": 7.2}]}

def get_rows(s):
    if s["num"] == "3":
        raise RuntimeError("нет файла")
    return rows.get(s["num"]), "202612200500"

d = snapshot.pack("victory", stores, get_rows, log=lambda *a: None)
assert len(d["stores"]) == 2 and len(d["items"]) == 2, d
d = json.loads(json.dumps(d, ensure_ascii=False))          # как после записи в файл
st2, gr2 = snapshot.unpack(d)
assert [s["num"] for s in st2] == ["1", "2"]
for s in st2:
    r, stamp = gr2(s)
    assert r == rows[s["num"]] and stamp == "202612200500", (r, rows[s["num"]])
assert gr2({"num": "9"}) == (None, "")

with tempfile.TemporaryDirectory() as tmp:
    assert snapshot.load(tmp, "victory", log=lambda *a: None) is None
    assert snapshot.load("", "victory", log=lambda *a: None) is None
    with gzip.open(os.path.join(tmp, "victory.json.gz"), "wt", encoding="utf-8") as f:
        json.dump(d, f)
    assert snapshot.load(tmp, "victory", log=lambda *a: None) is not None
    d["made"] = (datetime.now(timezone.utc) - timedelta(hours=snapshot.MAX_AGE_H + 1)).isoformat(timespec="minutes")
    with gzip.open(os.path.join(tmp, "victory.json.gz"), "wt", encoding="utf-8") as f:
        json.dump(d, f)
    assert snapshot.load(tmp, "victory", log=lambda *a: None) is None
print("OK snapshot: pack/unpack, missing, stale")
