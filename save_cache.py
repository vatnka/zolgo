#!/usr/bin/env python3
"""Сохраняет кэши сборки (координаты, переводы, фото) в main без конфликтов.

Пока шла сборка, в main мог прийти коммит с теми же файлами (например, от другой сборки).
Вместо git-слияния объединяем JSON-словари: всё, что было в main, плюс найденное сейчас
(при совпадении ключа побеждает свежее). Затем коммит и push, при гонке — до 3 попыток.
"""
import json
import os
import subprocess
import sys

FILES = ["data/geocache.json", "data/translations.json", "data/images.json"]


def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, capture_output=True, text=True)


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def in_main(path):
    r = git("show", "origin/main:" + path, check=False)
    try:
        return json.loads(r.stdout) if r.returncode == 0 else {}
    except ValueError:
        return {}


def merge(theirs, ours):
    out = dict(theirs)
    out.update(ours)
    return out


def main():
    ours = {f: load(f) for f in FILES if os.path.exists(f)}
    if not ours:
        print("Кэшей нет — сохранять нечего")
        return 0
    git("config", "user.name", "zolgo-bot")
    git("config", "user.email", "github-actions[bot]@users.noreply.github.com")
    for attempt in range(3):
        git("fetch", "--quiet", "origin", "main")
        git("reset", "--quiet", "--hard", "origin/main")   # только отслеживаемые файлы; site/ не трогаем
        changed = []
        for f, data in ours.items():
            theirs = in_main(f)
            merged = merge(theirs, data)
            if merged != theirs or not os.path.exists(f):
                os.makedirs(os.path.dirname(f), exist_ok=True)
                json.dump(merged, open(f, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                changed.append(f)
        if not changed:
            print("Кэши в main уже актуальны")
            return 0
        git("add", *changed)
        git("commit", "--quiet", "-m", "Обновить координаты, переводы и фото")
        if git("push", "--quiet", "origin", "HEAD:main", check=False).returncode == 0:
            print("Сохранено: %s" % ", ".join("%s (%d)" % (f, len(load(f))) for f in changed))
            return 0
        print("push не прошёл (в main новый коммит), попытка %d" % (attempt + 2))
    print("Не удалось сохранить кэши")
    return 1


if __name__ == "__main__":
    sys.exit(main())
