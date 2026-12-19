#!/usr/bin/env python3
"""Проверки translate.py без настоящего ИИ: подменный «переводчик» и подменный OpenAI-совместимый сервер."""
import json, os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import translate as T

ICONS = T.icons()
assert "🥛" in ICONS and "🛒" in ICONS and len(ICONS) > 30, ICONS
print("OK icons from categories.js:", len(ICONS))


def fake_reply(user, drop=None, bad_icon=False):
    """Отвечает как модель: для каждой строки «i. название» — переводы и значок."""
    rows = []
    for line in user.split("\n"):
        head, _, name = line.partition(". ")
        if not head.isdigit():
            continue
        i = int(head)
        if i == drop:
            continue
        rows.append({"i": i, "ru": "РУ " + name, "en": "EN " + name, "ar": "AR " + name,
                     "c": "🦄" if bad_icon else ("🥛" if "חלב" in name else "🛒")})
    return json.dumps({"items": rows}, ensure_ascii=False)


# 1. пачки, пропущенная строка, неизвестный значок, ошибка в одной пачке
names = ["חלב %d" % i for i in range(T.BATCH + 5)] + ["חלבה"]
calls = []


def call(system, user, schema):
    calls.append(user)
    assert schema["properties"]["items"]["items"]["properties"]["c"]["enum"] == ICONS
    if len(calls) == 2:
        return "```json\n" + fake_reply(user, drop=0) + "\n```"   # обёртка ``` и одна пропущенная строка
    return fake_reply(user)


done, failed = T.translate(names, call, icon_list=ICONS, workers=1, log=lambda *_: None)
assert len(calls) == 2 and failed == 0, (len(calls), failed)
assert len(done) == len(names) - 1, len(done)
assert done["חלב 3"] == {"ru": "РУ חלב 3", "en": "EN חלב 3", "ar": "AR חלב 3", "c": "🥛"}
missing = [n for n in names if n not in done]
assert missing == [names[T.BATCH]], missing          # пропущенную строку переведём в следующий запуск
print("OK batches, fenced JSON, skipped row")

got = T.parse(fake_reply("0. אורז", bad_icon=True), ["אורז"], T.LANGS, ICONS)
assert got["אורז"]["c"] == "🛒"
print("OK unknown icon -> 🛒")


def flaky(system, user, schema):
    if "חלב 0" in user:
        raise RuntimeError("429 rate limit")
    return fake_reply(user)


done, failed = T.translate(names, flaky, icon_list=ICONS, workers=2, log=lambda *_: None)
assert failed == 1 and len(done) == 6, (failed, len(done))
print("OK one failed batch does not stop the rest")

# 2. файлы переводов по регионам и ссылки в index.json
with tempfile.TemporaryDirectory() as site:
    os.makedirs(os.path.join(site, "regions"))
    items = [{"b": "1", "n": "חלב 3", "p": {}}, {"b": "2", "n": "חלבה", "p": {}}, {"b": "3", "n": "לא תורגם", "p": {}}]
    json.dump({"items": items}, open(os.path.join(site, "regions", "tlv.json"), "w"))
    json.dump({"regions": [{"id": "tlv", "file": "regions/tlv.json"}, {"id": "jer", "file": "regions/jer.json"}]},
              open(os.path.join(site, "index.json"), "w"))
    cache = {"חלב 3": {"ru": "Молоко 3%", "en": "Milk 3%", "ar": "حليب 3%", "c": "🥛"},
             "חלבה": {"ru": "Халва", "en": "Halva", "ar": "حلاوة", "c": "🛒"}}
    index, n = T.write_region_files(site, cache)
    assert n == 3, n
    ru = json.load(open(os.path.join(site, "regions", "tlv.ru.json"), encoding="utf-8"))
    assert ru == {"lang": "ru", "t": {"1": "Молоко 3%", "2": "Халва"}, "c": {"1": "🥛"}}, ru
    reg = index["regions"][0]
    assert reg["tr"]["ru"]["file"] == "regions/tlv.ru.json" and reg["tr"]["ru"]["n"] == 2
    assert reg["translated"] == round(2 / 3, 3)
    assert "tr" not in index["regions"][1]           # региона нет на диске — не трогаем
print("OK region translation files + index")

# 3. выбор поставщика по переменным окружения
keep = dict(os.environ)
for k in ["ZOLGO_AI", "ZOLGO_AI_MODEL", "ZOLGO_AI_URL", "ZOLGO_AI_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"]:
    os.environ.pop(k, None)
assert T.make_caller() == (None, "нет ANTHROPIC_API_KEY")
os.environ["ZOLGO_AI"] = "openai"
assert T.make_caller()[0] is None and "ZOLGO_AI_MODEL" in T.make_caller()[1]
os.environ["ZOLGO_AI_MODEL"] = "gpt-x"
assert T.make_caller() == (None, "нет ZOLGO_AI_KEY")
os.environ["ZOLGO_AI"] = "gemini"
assert "неизвестный" in T.make_caller()[1]
print("OK provider selection")

# 4. OpenAI-совместимый сервис (как Ollama на localhost: без ключа)
seen = {}


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.setdefault("fmts", []).append(body["response_format"]["type"])
        if body["response_format"]["type"] == "json_schema":     # как сервис, не знающий схем: 400
            self.send_response(400); self.end_headers(); self.wfile.write(b"unsupported"); return
        seen.update(path=self.path, model=body["model"], fmt=body["response_format"], auth=self.headers.get("Authorization"))
        content = fake_reply(body["messages"][1]["content"])
        out = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(ZOLGO_AI="openai", ZOLGO_AI_MODEL="llama-local", ZOLGO_AI_URL="http://127.0.0.1:%d/v1" % srv.server_port)
call, what = T.make_caller()
assert call, what
done, failed = T.translate(["חלב 1", "אורז"], call, icon_list=ICONS, log=lambda *_: None)
srv.shutdown()
assert failed == 0 and done["חלב 1"]["en"] == "EN חלב 1", done
assert seen["fmts"][:2] == ["json_schema", "json_object"], seen      # схема не понята — повтор с «просто JSON»
assert {k: seen[k] for k in ("path", "model", "fmt", "auth")} == {"path": "/v1/chat/completions", "model": "llama-local", "fmt": {"type": "json_object"}, "auth": None}, seen
os.environ.clear(); os.environ.update(keep)
print("OK openai-compatible endpoint (local, no key)")
# срок вышел: ни одной пачки не начинаем, ничего не теряем
import time as _t
calls = []
done, failed = T.translate(["א", "ב"], lambda *a: calls.append(1) or "{}", icon_list=ICONS, workers=1,
                           log=lambda *_: None, deadline=_t.time() - 1)
assert done == {} and failed == 0 and calls == [], (done, failed, calls)
print("OK deadline")
# лимит исчерпан: после QUOTA_STOP пачек подряд с 429 остальные не трогаем
calls, logs = [], []
def over(*a):
    calls.append(1)
    raise T.QuotaError("HTTP 429: quota")
names = ["n%d" % i for i in range(T.BATCH * 10)]
done, failed = T.translate(names, over, icon_list=ICONS, workers=1, log=logs.append)
assert done == {} and failed == T.QUOTA_STOP and len(calls) == T.QUOTA_STOP, (failed, len(calls))
assert any("лимит ИИ исчерпан: 7" in l for l in logs), logs
print("OK quota stop")
print("OK all translate tests")
