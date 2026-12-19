#!/usr/bin/env python3
"""ZolGo: переводит названия товаров (сети публикуют их только на иврите) на русский, английский и арабский.

Запускается после build_regions.py (в GitHub Actions каждый день):
    python3 translate.py                 # переводит новые названия, пишет site/regions/<id>.<lang>.json
    python3 translate.py --max-new 500   # не больше 500 новых названий за запуск (ограничить расходы)
    python3 translate.py --dry-run       # только посчитать, сколько новых, без обращения к ИИ

Переводы хранятся в data/translations.json (его держим в репозитории), поэтому каждый день
переводятся только товары, которых раньше не было. Заодно ИИ выбирает значок категории из того же
списка, что в categories.js: он нужен для товаров, которые categories.js по словам не распознал.

Каким ИИ переводить, задаётся переменными окружения (в GitHub: Settings → Secrets and variables → Actions):
    ZOLGO_AI        anthropic (по умолчанию) или openai — любой сервис с API, совместимым с OpenAI:
                    OpenAI (GPT), Google Gemini, Mistral, OpenRouter, Groq, DeepSeek, локальный Ollama и т. д.
    ZOLGO_AI_MODEL  модель; по умолчанию claude-opus-5-5 для anthropic, обязательно для openai
    ZOLGO_AI_URL    адрес API для openai, например
                        https://api.openai.com/v1                                   (по умолчанию)
                        https://generativelanguage.googleapis.com/v1beta/openai     (Gemini)
                        https://api.mistral.ai/v1                                   (Mistral)
                        https://openrouter.ai/api/v1                                (OpenRouter: сотни моделей)
                        http://localhost:11434/v1                                   (Ollama на своём компьютере)
    ANTHROPIC_API_KEY  ключ для anthropic
    ZOLGO_AI_KEY       ключ для openai-совместимого сервиса (для Ollama не нужен)
    ZOLGO_AI_WORKERS   сколько пачек переводить одновременно (по умолчанию 4; для бесплатных тарифов 1)
    ZOLGO_AI_PAUSE     пауза в секундах после каждой пачки (для бесплатных тарифов, например 10)
Нет ключа — шаг не падает: файлы переводов собираются из того, что уже есть в кэше.
"""
import argparse, glob, json, os, re, sys, time
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
LANGS = ["ru", "en", "ar"]
BATCH = 100


def icons():
    """Список значков из categories.js (единый для приложения и для ИИ)."""
    src = open(os.path.join(HERE, "categories.js"), encoding="utf-8").read()
    out = []
    for m in re.finditer(r'^\s*\["([^"]+)", "', src, re.M):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out + ["🛒"]


def prompt(names, langs, icon_list):
    system = (
        "You translate product names from Israeli supermarket price files (Hebrew) for shoppers who do not read Hebrew. "
        "For each name write a short, natural shop-shelf name in each requested language: what the product is, the brand "
        "(transliterated, e.g. תנובה → Tnuva / Тнува), and the size or fat %% exactly as given. Common abbreviations: "
        "ל/ליטר liter, מ\"ל ml, ג/גרם g, ק\"ג kg, יח' units, ב' / בקבוק bottle, מארז pack. Names may be truncated; "
        "never invent details that are not there. Also pick one icon for the product category from this list only: %s "
        "(🛒 if none fits). Return every input index exactly once."
    ) % " ".join(icon_list)
    user = "Languages: %s\n\n%s" % (", ".join(langs), "\n".join("%d. %s" % (i, n) for i, n in enumerate(names)))
    props = {"i": {"type": "integer"}, "c": {"type": "string", "enum": icon_list}}
    props.update({l: {"type": "string"} for l in langs})
    schema = {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {
            "type": "object", "properties": props, "required": ["i", "c"] + langs, "additionalProperties": False}}},
        "required": ["items"], "additionalProperties": False,
    }
    return system, user, schema


# ---------- поставщики ИИ: каждый получает (system, user, schema) и возвращает текст JSON ----------

def call_anthropic(system, user, schema, model):
    import anthropic  # pip install anthropic
    client = anthropic.Anthropic()
    r = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",   # если модель откажется (ложное срабатывание фильтров), запрос повторит запасная модель
    )
    if r.stop_reason == "refusal":
        raise RuntimeError("модель отказалась переводить эту пачку")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("ответ не поместился (max_tokens)")
    return next(b.text for b in r.content if b.type == "text")


def call_openai_compatible(system, user, schema, model, url, key):
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system + "\nAnswer with JSON only, matching this schema: " + json.dumps(schema, ensure_ascii=False)},
            {"role": "user", "content": user},
        ],
        # схема ответа (OpenAI, Gemini, Ollama и др. её понимают); кто не понимает — запасной вариант «просто JSON»
        "response_format": {"type": "json_schema", "json_schema": {"name": "translations", "strict": True, "schema": schema}},
    }
    headers = {"Content-Type": "application/json", "User-Agent": "zolgo-translate"}
    if key:
        headers["Authorization"] = "Bearer " + key

    def request():
        return urllib.request.Request(url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode("utf-8"), headers=headers)

    req = request()
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.load(resp)
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code == 400 and body["response_format"]["type"] == "json_schema":
                body["response_format"] = {"type": "json_object"}
                req = request()
                continue
            if e.code in (429, 500, 502, 503, 529) and attempt < 4:
                time.sleep(5 * (attempt + 1) ** 2)
                continue
            msg = "HTTP %d: %s" % (e.code, e.read()[:300].decode("utf-8", "replace"))
            raise (QuotaError if e.code == 429 else RuntimeError)(msg)


class QuotaError(RuntimeError):
    """ИИ упорно отвечает 429 (лимит исчерпан) даже после повторов."""


QUOTA_STOP = 3   # столько пачек подряд упёрлись в лимит — дальше в этой сборке не пробуем


def make_caller():
    """Возвращает (функция перевода, описание) или (None, причина)."""
    kind = os.environ.get("ZOLGO_AI", "anthropic").strip().lower() or "anthropic"
    model = os.environ.get("ZOLGO_AI_MODEL", "").strip()
    if kind == "anthropic":
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_PROFILE")):
            return None, "нет ANTHROPIC_API_KEY"
        model = model or "claude-opus-5-5"
        return (lambda s, u, sc: call_anthropic(s, u, sc, model)), "Claude (%s)" % model
    if kind in ("openai", "openai-compatible", "compatible"):
        url = os.environ.get("ZOLGO_AI_URL", "https://api.openai.com/v1").strip()
        key = os.environ.get("ZOLGO_AI_KEY", "").strip() or os.environ.get("OPENAI_API_KEY", "").strip()
        if not model:
            return None, "для ZOLGO_AI=openai нужно указать ZOLGO_AI_MODEL"
        local = re.match(r"https?://(localhost|127\.0\.0\.1|\[::1\])", url)
        if not key and not local:
            return None, "нет ZOLGO_AI_KEY"
        return (lambda s, u, sc: call_openai_compatible(s, u, sc, model, url, key)), "%s (%s)" % (model, url)
    return None, "неизвестный ZOLGO_AI=%s (нужно anthropic или openai)" % kind


# ---------- перевод ----------

def parse(text, names, langs, icon_list):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)   # некоторые модели оборачивают JSON в ```
    data = json.loads(t)
    rows = data["items"] if isinstance(data, dict) else data
    out = {}
    for r in rows:
        i = r.get("i")
        if not isinstance(i, int) or not 0 <= i < len(names):
            continue
        tr = {l: str(r.get(l, "")).strip() for l in langs}
        if not all(tr.values()):
            continue
        c = r.get("c", "🛒")
        tr["c"] = c if c in icon_list else "🛒"
        out[names[i]] = tr
    return out


def translate(names, call, langs=LANGS, icon_list=None, workers=4, log=print, on_batch=None, deadline=None):
    """Переводит names пачками по BATCH. Ошибка в одной пачке не останавливает остальные.
    deadline (time.time()): после него новые пачки не начинаем — остальное переведём в следующий раз."""
    icon_list = icon_list or icons()
    batches = [names[i:i + BATCH] for i in range(0, len(names), BATCH)]
    done, failed, skipped = {}, 0, 0
    quota = {"row": 0, "stop": False}   # пачки подряд с исчерпанным лимитом

    pause = float(os.environ.get("ZOLGO_AI_PAUSE") or "0")   # секунд между пачками (бесплатные тарифы с лимитом в минуту)

    def one(batch):
        if quota["stop"] or (deadline and time.time() > deadline):
            return None
        system, user, schema = prompt(batch, langs, icon_list)
        try:
            text = call(system, user, schema)
        except QuotaError:
            quota["row"] += 1
            if quota["row"] >= QUOTA_STOP:
                quota["stop"] = True
            raise
        quota["row"] = 0
        out = parse(text, batch, langs, icon_list)
        if pause:
            time.sleep(pause)
        return out

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(one, b) for b in batches]
        for n, f in enumerate(futures, 1):
            try:
                got = f.result()
                if got is None:
                    skipped += 1
                    continue
                done.update(got)
                if on_batch:
                    on_batch(got)
            except Exception as e:  # noqa: BLE001 — сеть, лимиты, кривой JSON: пачку переведём завтра
                failed += 1
                log("   пачка %d: %s" % (n, str(e)[:200]))
            if n % 10 == 0 or n == len(batches):
                log("   %d/%d пачек, переведено %d" % (n, len(batches), len(done)))
    if skipped and quota["stop"]:
        log("   лимит ИИ исчерпан: %d пачек отложено до следующей сборки" % skipped)
    elif skipped:
        log("   время вышло: %d пачек отложено до следующей сборки" % skipped)
    return done, failed


def write_region_files(site, cache, langs=LANGS):
    """site/regions/<id>.<lang>.json = {"t": {штрихкод: перевод}, "c": {штрихкод: значок}}; ссылки — в index.json."""
    ipath = os.path.join(site, "index.json")
    index = json.load(open(ipath, encoding="utf-8"))
    total = 0
    for reg in index["regions"]:
        path = os.path.join(site, reg["file"])
        if not os.path.exists(path):
            continue
        items = json.load(open(path, encoding="utf-8"))["items"]
        reg["tr"] = {}
        for l in langs:
            t, c = {}, {}
            for it in items:
                hit = cache.get(it["n"])
                if hit and hit.get(l):
                    t[it["b"]] = hit[l]
                    if hit.get("c") and hit["c"] != "🛒":
                        c[it["b"]] = hit["c"]
            if not t:
                continue
            rel = "regions/%s.%s.json" % (reg["id"], l)
            json.dump({"lang": l, "t": t, "c": c}, open(os.path.join(site, rel), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            reg["tr"][l] = {"file": rel, "n": len(t), "bytes": os.path.getsize(os.path.join(site, rel))}
            total += 1
        reg["translated"] = round(max([v["n"] for v in reg["tr"].values()] or [0]) / max(len(items), 1), 3)
    json.dump(index, open(ipath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return index, total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default=os.path.join(HERE, "site"))
    ap.add_argument("--cache", default=os.path.join(HERE, "data", "translations.json"))
    ap.add_argument("--max-new", type=int, default=int(os.environ.get("ZOLGO_AI_MAX_NEW") or "20000"),
                    help="не больше N новых названий за запуск (по умолчанию 20000)")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("ZOLGO_AI_WORKERS") or "4"))
    ap.add_argument("--minutes", type=float, default=float(os.environ.get("ZOLGO_AI_MINUTES") or "45"),
                    help="сколько минут переводить; потом сохранить сделанное и собрать файлы")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    cache = json.load(open(a.cache, encoding="utf-8")) if os.path.exists(a.cache) else {}
    names = set()
    for path in glob.glob(os.path.join(a.site, "regions", "*.json")):
        if re.search(r"\.[a-z]{2}\.json$", path):
            continue
        names.update(it["n"] for it in json.load(open(path, encoding="utf-8"))["items"])
    # сначала самые короткие названия: это обычно ходовые базовые товары
    new = sorted((n for n in names if n not in cache), key=lambda n: (len(n), n))
    print("Названий в регионах: %d, уже переведено: %d, новых: %d" % (len(names), len(names) - len(new), len(new)))
    new = new[:a.max_new] if a.max_new > 0 else new

    if new and not a.dry_run:
        call, what = make_caller()
        if not call:
            print("Перевод пропущен: %s. Файлы соберу из уже переведённого." % what)
        else:
            print("Перевожу %d названий: %s" % (len(new), what))
            os.makedirs(os.path.dirname(a.cache), exist_ok=True)

            def save(got):  # сохраняем после каждой пачки: если шаг оборвётся, сделанное не пропадёт
                cache.update(got)
                tmp = a.cache + ".tmp"
                json.dump(cache, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                os.replace(tmp, a.cache)

            done, failed = translate(new, call, workers=a.workers, on_batch=save, deadline=time.time() + 60 * a.minutes)
            print("Переведено %d, пачек с ошибкой: %d" % (len(done), failed))

    if os.path.exists(os.path.join(a.site, "index.json")):
        index, n = write_region_files(a.site, cache)
        print("Файлов переводов: %d" % n)
        for r in index["regions"]:
            print("   %-4s переведено %3.0f%%" % (r["id"], 100 * r.get("translated", 0)))


if __name__ == "__main__":
    main()
