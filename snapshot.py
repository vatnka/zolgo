#!/usr/bin/env python3
"""ZolGo: сбор сетей, чьи сайты не пускают серверы GitHub (зарубежные адреса), на домашнем Mac.

Каждую ночь Mac (израильский адрес) скачивает цены этих сетей и кладёт их в GitHub Release
«local-prices» — по файлу на сеть (<сеть>.json.gz). Ночная сборка на GitHub скачивает эти файлы
и берёт сети из них, а не с сайта (см. build_regions.py, --snapshots).

Запуск на Mac (обычно его делает launchd, см. mac/install_local_collect.sh):
    python3 snapshot.py                  # все сети из LOCAL_CHAINS, затем загрузка в Release
    python3 snapshot.py --chains victory --no-upload
"""
import argparse, gzip, json, os, subprocess, sys, time
from datetime import datetime, timezone

import fetch_prices as fp

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_CHAINS = ["hazi-hinam", "victory", "mahsanei-hashuk", "h-cohen", "carrefour",
                "rami-levy", "yochananof", "osher-ad", "politzer", "freshmarket", "tiv-taam", "keshet", "salach-dabach"]   # Cerberus тоже бывает недоступен с GitHub
RELEASE = "local-prices"
REPO = "vatnka/zolgo"
MAX_AGE_H = 72          # старее — не используем (лучше без сети, чем с ценами недельной давности)


def pack(slug, stores, get_rows, log=print):
    """Сеть -> компактный словарь: товары один раз, у магазина только [номер товара, цена]."""
    items, keys, out_stores = [], {}, []
    for s in stores:
        try:
            rows, st = get_rows(s)
        except Exception as e:  # noqa: BLE001
            log("   магазин %s пропущен: %s" % (s.get("num"), e))
            continue
        if not rows:
            continue
        prices = []
        for r in rows:
            k = (r["b"], r.get("t", ""), r["n"], r["m"], r["q"], r["u"])
            i = keys.get(k)
            if i is None:
                i = keys[k] = len(items)
                items.append(list(k))
            prices.append([i, r["price"]])
        out_stores.append({"s": s, "st": st or "", "p": prices})
        log("   %-28s %6d товаров" % (s.get("name", "")[:28], len(rows)))
    return {"chain": slug, "made": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "items": items, "stores": out_stores}


def unpack(d):
    """Обратно в (stores, get_rows), как у fetch_prices.collect."""
    items = d["items"]
    by_num = {x["s"]["num"]: x for x in d["stores"]}

    def get_rows(s):
        x = by_num.get(s["num"])
        if not x:
            return None, ""
        rows = []
        for i, price in x["p"]:
            b, t, n, m, q, u = items[i]
            rows.append({"b": b, "t": t, "n": n, "m": m, "q": q, "u": u, "price": price})
        return rows, x["st"]
    return [dict(x["s"]) for x in d["stores"]], get_rows


def age_hours(d, now=None):
    made = datetime.fromisoformat(d["made"])
    return ((now or datetime.now(timezone.utc)) - made).total_seconds() / 3600


def load(folder, slug, log=print):
    """Снимок сети из папки или None, если его нет или он устарел."""
    path = os.path.join(folder or "", slug + ".json.gz")
    if not folder or not os.path.exists(path):
        return None
    d = json.load(gzip.open(path, "rt", encoding="utf-8"))
    h = age_hours(d)
    if h > MAX_AGE_H:
        log("   снимок с Mac устарел (%.0f ч) — не беру" % h)
        return None
    log("   беру снимок с Mac от %s (%.0f ч назад), магазинов: %d" % (d["made"], h, len(d["stores"])))
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chains", default=",".join(LOCAL_CHAINS))
    ap.add_argument("--out", default=os.path.join(os.path.expanduser("~"), "Library", "Caches", "ZolGo", "snapshots"))
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    made = []
    for slug in [c.strip() for c in a.chains.split(",") if c.strip()]:
        print("\n[сеть] %s" % fp.CHAIN_TITLES.get(slug, slug), flush=True)
        t0 = time.time()
        try:
            stores, get_rows = fp.collect(slug, None)
            d = pack(slug, stores, get_rows)
        except Exception as e:  # noqa: BLE001
            print("   !! сеть %s пропущена: %s" % (slug, e))
            continue
        if not d["stores"]:
            print("   !! ни одного магазина с ценами — снимок не сохраняю")
            continue
        path = os.path.join(a.out, slug + ".json.gz")
        with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(path + ".tmp", path)
        made.append(path)
        print("   готово: %d магазинов, %d товаров, %.1f МБ, %.0f с" % (len(d["stores"]), len(d["items"]), os.path.getsize(path) / 1e6, time.time() - t0))
    if not made:
        sys.exit("\nНи одной сети не собрано.")
    if a.no_upload:
        return
    gh = os.environ.get("GH", "gh")
    if subprocess.run([gh, "release", "view", RELEASE, "--repo", REPO], capture_output=True).returncode != 0:
        subprocess.run([gh, "release", "create", RELEASE, "--title", "Цены сетей с Mac",
                        "--notes", "Снимки цен сетей, которые не пускают серверы GitHub. Обновляются каждую ночь с Mac (snapshot.py).",
                        "--latest=false", "--repo", REPO], check=True)
    subprocess.run([gh, "release", "upload", RELEASE, "--clobber", "--repo", REPO] + made, check=True)
    print("\nЗагружено в Release %s: %s" % (RELEASE, ", ".join(os.path.basename(p) for p in made)))


if __name__ == "__main__":
    main()
