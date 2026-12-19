"""save_cache.py: кэш из сборки объединяется с тем, что успело прийти в main, без конфликтов."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "save_cache.py")


def sh(cwd, *a):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, "w"), separators=(",", ":"))


with tempfile.TemporaryDirectory() as t:
    origin, a, b = (os.path.join(t, x) for x in ("origin.git", "a", "b"))
    sh(t, "git", "init", "-q", "--bare", "-b", "main", origin)
    sh(t, "git", "clone", "-q", origin, a)
    for repo in (a,):
        sh(repo, "git", "config", "user.name", "t"); sh(repo, "git", "config", "user.email", "t@t")
    write(os.path.join(a, "data/geocache.json"), {"x": 1})
    sh(a, "git", "add", "."); sh(a, "git", "commit", "-qm", "init"); sh(a, "git", "push", "-q", "origin", "main")
    sh(t, "git", "clone", "-q", origin, b)

    # сборка A и сборка B стартовали с одного коммита; A сохраняет первой
    write(os.path.join(a, "data/geocache.json"), {"x": 1, "a": 2})
    write(os.path.join(a, "data/images.json"), {"111": {"u": "A"}})
    assert subprocess.run([sys.executable, SCRIPT], cwd=a).returncode == 0
    # B: свои координаты, свои фото (с пересечением), переводы — новый файл
    write(os.path.join(b, "data/geocache.json"), {"x": 1, "b": 3})
    write(os.path.join(b, "data/images.json"), {"111": {"u": "B"}, "222": {"u": "B2"}})
    write(os.path.join(b, "data/translations.json"), {"חלב": {"ru": "молоко"}})
    os.makedirs(os.path.join(b, "site"), exist_ok=True)
    open(os.path.join(b, "site/index.json"), "w").write("{}")
    assert subprocess.run([sys.executable, SCRIPT], cwd=b).returncode == 0

    sh(a, "git", "pull", "-q", "origin", "main")
    g = json.load(open(os.path.join(a, "data/geocache.json")))
    im = json.load(open(os.path.join(a, "data/images.json")))
    tr = json.load(open(os.path.join(a, "data/translations.json")))
    assert g == {"x": 1, "a": 2, "b": 3}, g                     # координаты обеих сборок
    assert im == {"111": {"u": "B"}, "222": {"u": "B2"}}, im    # совпадение ключа: побеждает свежее
    assert tr == {"חלב": {"ru": "молоко"}}, tr
    assert os.path.exists(os.path.join(b, "site/index.json"))  # сайт сборки не тронут
    # повторный запуск без изменений — без нового коммита
    n = sh(b, "git", "rev-list", "--count", "HEAD")
    assert subprocess.run([sys.executable, SCRIPT], cwd=b).returncode == 0
    assert sh(b, "git", "rev-list", "--count", "HEAD") == n
print("OK save_cache: merge without conflicts")
