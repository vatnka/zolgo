/* ZolGo: расчёт чистой выгоды. Чистая логика без интерфейса: работает и в браузере, и в Node (для тестов). */
(function (root) {
  var R = 6371;
  var ROAD = 1.3;       // коэффициент: дорога длиннее прямой линии
  var SPEED = 30;       // средняя скорость в городе, км/ч
  var STORE_MIN = 10;   // минут на покупки в одном магазине
  var COST_KM = { petrol: 0.6, hybrid: 0.35, ev: 0.25 };  // ₪ за км (ориентир)
  var HOUR = [20, 40, 70];                                  // ₪ за час: мало / средне / много
  var MIN_GAIN = 20;    // второй магазин рекомендуем, только если выигрыш не меньше (₪)
  var MAX_PAIR_STORES = 400;  // пары перебираем среди стольких ближайших (400 -> ~80 тыс. пар, доли секунды)

  function hav(a, b) {
    var t = Math.PI / 180;
    var dLat = (b.lat - a.lat) * t, dLon = (b.lon - a.lon) * t;
    var x = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(a.lat * t) * Math.cos(b.lat * t) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(x));
  }
  function road(a, b) { var km = hav(a, b) * ROAD; return { km: km, min: km / SPEED * 60 }; }

  /* Текст для поиска: строчные, без кавычек сокращений (תפו"א = תפוא, ק"ג = קג), точки, дефисы и скобки — пробелы.
     Применяется и к запросу, и к названию, чтобы «XL», «סוכ.שוקולד», «תפו"ע» находились так, как их набирают. */
  function norm(s) {
    return String(s || "").toLowerCase()
      .replace(/[\u0591-\u05c7\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, "")   // огласовки и невидимые знаки направления
      .replace(/\u00a0/g, " ").replace(/[״"'׳`’‘“”]/g, "").replace(/[.\-\/+,()*]+/g, " ").replace(/\s+/g, " ").trim();
  }
  function normName(item) {
    if (item._s === undefined) Object.defineProperty(item, "_s", { value: norm(item.n), enumerable: false });
    return item._s;
  }
  /* Поисковый запрос -> слова на иврите (через словарь алиасов для ru/ar/en). */
  function tokens(q, aliases) {
    var out = [];
    String(q || "").toLowerCase().split(/\s+/).forEach(function (w) {
      if (!w) return;
      var a = aliases && aliases[w];      // значение словаря — слово или список вариантов написания
      // синоним и само слово: «orange» — и תפוז, и марка «CHIC ORANGE»
      if (a) { out.push([].concat(a).map(norm).concat(norm(w))); return; }
      norm(w).split(" ").forEach(function (x) { if (x) out.push(x); });
    });
    return out;
  }
  function matches(item, toks) {
    var n = normName(item);
    for (var i = 0; i < toks.length; i++) if (!has(n, toks[i])) return false;
    return true;
  }
  function has(n, t) {
    if (typeof t === "string") return n.indexOf(t) >= 0;
    for (var j = 0; j < t.length; j++) if (n.indexOf(t[j]) >= 0) return true;
    return false;
  }
  /* Скобки в названиях из файлов сетей часто стоят зеркально: «תפו"א למיקרו )ק(». Если первая скобка
     закрывающая — меняем все местами. Только для показа; ключ перевода — исходное название. */
  function fixName(n) {
    n = String(n || "");
    var c = n.indexOf(")"), o = n.indexOf("(");
    if (c < 0 || (o >= 0 && o < c)) return n;
    return n.replace(/[()]/g, function (ch) { return ch === "(" ? ")" : "("; });
  }
  function nShops(it) { return it.p ? Object.keys(it.p).length : 0; }
  function search(items, q, aliases, limit) {
    var raw = String(q || "").trim();
    if (!raw) return [];
    if (/^\d{6,}$/.test(raw)) return items.filter(function (x) { return x.b === raw; }).slice(0, limit || 20);
    var toks = tokens(raw, aliases), res = [], first = toks[0];
    if (!toks.length) return [];
    for (var i = 0; i < items.length; i++) if (matches(items[i], toks)) res.push(items[i]);
    // сначала первое слово названия равно искомому («חלב 3%», а не «חלבה» = халва),
    // потом искомое отдельным словом где-то в названии, потом название начинается с него, потом остальное; внутри — короче выше
    function rankOf(n) {
      if (typeof first !== "string") {          // несколько вариантов («תפוח אדמה», «תפו"א»): лучший из них
        var r = 3;
        first.forEach(function (f) {
          if (n.indexOf(f) === 0) r = Math.min(r, 0);
          else if (n.indexOf(" " + f) > 0) r = Math.min(r, 1);
        });
        return r;
      }
      var w = n.split(/[\s\d%]+/);
      if (w[0] === first) return 0;
      if (w.indexOf(first) > 0) return 1;
      if (n.indexOf(first) === 0) return 2;
      return 3;
    }
    // внутри одного уровня — что продаётся в большем числе магазинов (обычный картофель, а не редкий сорт), потом короче
    res.sort(function (a, b) { return rankOf(normName(a)) - rankOf(normName(b)) || nShops(b) - nShops(a) || a.n.length - b.n.length; });
    return res.slice(0, limit || 20);
  }
  /* Размер упаковки из названия («1 ל», «12יחידות», «800ג», «1.43קג»), иначе из поля q. */
  var SIZE_RE = /(\d+(?:\.\d+)?)\s*(קילוגרם|ק["״]ג|קג|גרם|ג|מיליליטר|מ["״]ל|מל|ליטר|ל|יחידות|יחידה|יח|י)(?![א-ת])/g;
  function unitKind(u) {
    if (/קילוגרם|ק["״]?ג|קג/.test(u)) return ["g", 1000];
    if (/גרם|^ג$/.test(u)) return ["g", 1];
    if (/מיליליטר|מ["״]ל|מל/.test(u)) return ["ml", 1];
    if (/ליטר|^ל$/.test(u)) return ["ml", 1000];
    if (/יח|^י$/.test(u)) return ["u", 1];
    return null;
  }
  function sizeOf(it) {
    var m; SIZE_RE.lastIndex = 0;
    while ((m = SIZE_RE.exec(it.n))) { var k = unitKind(m[2]); if (k) return Math.round(parseFloat(m[1]) * k[1]) + k[0]; }
    var q = /^([\d.]+)\s+\d*\s*(.+)$/.exec(it.q || "");
    if (q) { var k2 = unitKind(q[2].trim()); if (k2) return Math.round(parseFloat(q[1]) * k2[1]) + k2[0]; }
    return String(it.q || "");
  }
  /* ---- «Тот же товар, любой бренд» ----
     Сети называют одно и то же по-разному: «חלב מועשר3% כד 2ל» и «חלב 3% בקרטון 2 ליטר»,
     «ביצים 18יח גדול L» и «ביצים ארוזות 18יח L». Поэтому сравниваем не начало названия, а «ключ»:
     значимые слова (без брендов, упаковки, единиц) + жирность % + размер яиц + размер упаковки. */
  var UNITS = toSet("ג גר גרם גרמ ק קג קילו קילוגרם ל ליטר ליט מל מ מיליליטר יח יחי יחידות יחידה י");
  var FILLER = toSet(
    // упаковка и общие слова
    "כד בכד קרטון בקרטון בקבוק בבקבוק שקית בשקית ארוז ארוזה ארוזות ארוזים מארז באריזה פחית גודל שומן מועשר טרי טריות " +
    "מהדרין כשר בדץ חדש " +
    // бренды и частные марки (их сравнивать не нужно: режим и так «любой бренд»)
    "תנובה טרה שטראוס יטבתה בעלז גד הרדוף ברמן אנגל אנגיל אנג'ל דוידוביץ סוגת שופרסל רמי לוי יוחננוף עלית אסם תלמה " +
    "ויליפוד מטאו נריה תבור ריזל פריניר מעדנות זוגלובק טיבון יכין פרי הגליל מילוטל");
  var EGG_CLS = { s: "S", m: "M", l: "L", xl: "XL", "בינוני": "M", "בנוני": "M", "בינונית": "M", "בינוניות": "M",
    "גדול": "L", "גדולה": "L", "גדולות": "L", "גדולים": "L", "לארג": "L", "ענק": "XL", "ענקיות": "XL", "קטן": "S", "קטנות": "S" };
  function toSet(s) { var o = {}; s.split(/\s+/).forEach(function (w) { if (w) o[w] = 1; }); return o; }
  function qtyNum(it) { var m = /^([\d.]+)/.exec(it.q || ""); return m ? parseFloat(m[1]) : NaN; }
  function keyOf(it) {
    if (it._k) return it._k;
    var size = sizeOf(it), q = qtyNum(it), sz = parseFloat(size);
    var txt = it.n.toLowerCase()
      .replace(/[״"'׳`]/g, "")                         // קוטג' = קוטג, מ"ל = מל
      .replace(/(\d)\s*%/g, "$1% ")
      .replace(/(\d)(?=[^\d.%\s])/g, "$1 ")            // 3%בקבוק1ל -> 3% בקבוק 1 ל
      .replace(/([^\d.\s])(?=\d)/g, "$1 ");
    var toks = txt.split(/[\s+,\-\/().*:!]+/), words = {}, pct = "", cls = "", clsLatin = "";
    // названия обрезаны по длине: обрубок из 1–2 букв в конце («… רמ» от «רמי לוי», «… ש») не считаем словом
    while (toks.length && toks[toks.length - 1] === "") toks.pop();
    if (toks.length > 1 && /^[א-ת]{1,2}$/.test(toks[toks.length - 1]) && !UNITS[toks[toks.length - 1]]) toks.pop();
    for (var i = 0; i < toks.length; i++) {
      var w = toks[i];
      if (!w) continue;
      if (/^\d+(\.\d+)?%$/.test(w)) { pct = String(parseFloat(w)); continue; }
      if (/^\d+(\.\d+)?$/.test(w)) {
        var v = parseFloat(w);
        if (UNITS[toks[i + 1]]) { i++; continue; }                          // 750 גרם
        if (v === q || v === sz || v * 1000 === sz) continue;               // голое «2» в «חלב ... 2» = размер
        words[w] = 1; continue;                                             // 10 דגנים, אומגה 3
      }
      if (UNITS[w] || FILLER[w]) continue;
      if (/^[a-z]+$/.test(w)) {
        if (EGG_CLS[w]) { clsLatin = EGG_CLS[w]; continue; }
        if (w.length >= 4) continue;                                        // латинские бренды: arno, matteo
      } else if (EGG_CLS[w]) { cls = EGG_CLS[w]; continue; }
      words[w] = 1;
    }
    var sig = Object.keys(words).sort().join(" ");
    return (it._k = sig + "|" + pct + "|" + (clsLatin || cls) + "|" + size);
  }
  function sig(it) { return keyOf(it); }
  /* Кандидаты для строки списка: «любой» = тот же ключ товара (см. keyOf) и тот же размер упаковки. */
  function candidates(line, items) {
    var sel = line.item;
    if (line.mode !== "any") return [sel];
    var g = sig(sel), ref = medianPrice(sel);
    return items.filter(function (x) {
      if (x === sel) return true;
      if (sig(x) !== g) return false;
      // защита от разных упаковок с одинаковым названием (банка и блок, мешок 2 и 10 кг)
      var p = medianPrice(x);
      return !(ref > 0 && p > 0) || (p <= ref * PRICE_SPREAD && p >= ref / PRICE_SPREAD);
    });
  }
  var PRICE_SPREAD = 2.5;
  function medianPrice(it) {
    if (it._mp !== undefined) return it._mp;
    var ps = [];
    for (var k in it.p) if (it.p[k] > 0) ps.push(it.p[k]);
    ps.sort(function (a, b) { return a - b; });
    return (it._mp = ps.length ? ps[ps.length >> 1] : 0);
  }
  function bestIn(cands, storeId) {
    var best = null;
    for (var i = 0; i < cands.length; i++) {
      var p = cands[i].p[storeId];
      if (p > 0 && (!best || p < best.price)) best = { price: p, item: cands[i] };
    }
    return best;
  }

  function solve(o) {
    var s = o.settings, home = o.home;
    var cand = o.stores.map(function (st) { return { s: st, r: road(home, st) }; })
      .filter(function (x) { return x.r.km <= s.radiusKm; })
      .sort(function (a, b) { return a.r.km - b.r.km; });
    // Все магазины в радиусе: раньше брали только 8 ближайших, и товар из магазина в 2 км (9-го по счёту) шёл в «не найдено».
    if (!cand.length) return { empty: true };
    var lines = o.cart.map(function (l) { return { l: l, c: candidates(l, o.items, o.aliases) }; });
    // лучшая цена каждой позиции в каждом магазине — один раз, дальше пары считаются по этой таблице
    var tab = cand.map(function (x) { return lines.map(function (ln) { return bestIn(ln.c, x.s.id); }); });
    var perKm = COST_KM[s.car] || COST_KM.petrol, hour = HOUR[s.ti];

    function evalSet(idx) {
      var set = idx.map(function (i) { return cand[i]; });
      var km, min;
      if (set.length === 1) { km = 2 * set[0].r.km; min = 2 * set[0].r.min + STORE_MIN; }
      else { var ab = road(set[0].s, set[1].s); km = set[0].r.km + ab.km + set[1].r.km; min = set[0].r.min + ab.min + set[1].r.min + 2 * STORE_MIN; }
      var out = set.map(function (x) { return { store: x.s, r: x.r, lines: [], sum: 0 }; });
      var basket = 0, missing = [];
      lines.forEach(function (ln, li) {
        var bi = -1, bb = null;
        set.forEach(function (x, k) {
          var b = tab[idx[k]][li];
          if (b && (!bb || b.price < bb.price)) { bb = b; bi = k; }
        });
        if (!bb) { missing.push(ln.l); return; }
        var cost = bb.price * ln.l.qty;
        out[bi].lines.push({ line: ln.l, price: bb.price, item: bb.item, cost: cost });
        out[bi].sum += cost; basket += cost;
      });
      var travel = km * perKm + min * hour / 60;
      return { stores: out.filter(function (x) { return x.lines.length; }), basket: basket, km: km, min: min, travel: travel, total: basket + travel, missing: missing };
    }

    var singles = cand.map(function (_, i) { return evalSet([i]); });
    function rank(a, b) { return a.missing.length - b.missing.length || a.total - b.total; }
    // ни одной позиции нет ни в одном магазине рядом: возвращаем план без магазинов, всё в «не найдено»
    var found = singles.filter(function (x) { return x.stores.length > 0; });
    if (!found.length) return { rec: singles[0], alt: null, base: null, savings: null, altLacks: 0, nStores: cand.length };
    var bestSingle = singles.slice().sort(rank)[0];
    // Пары: быстрый подсчёт (сколько нет + итог) без сборки плана; план собираем только для лучшей пары.
    // Порядок и правило «строго лучше» — как у прежней сортировки: при равенстве выигрывает одиночный / более ранний.
    var bm = bestSingle.missing.length, bt = bestSingle.total, bi2 = -1, bj2 = -1;
    var np = Math.min(cand.length, MAX_PAIR_STORES), nl = lines.length;
    for (var i = 0; i < np; i++) for (var j = i + 1; j < np; j++) {
      var A = tab[i], B = tab[j], miss = 0, basket = 0, usedA = 0, usedB = 0;
      for (var li = 0; li < nl; li++) {
        var a = A[li], b = B[li];
        if (!a && !b) { miss++; continue; }
        var take = a && (!b || a.price <= b.price) ? a : b;
        if (take === a) usedA = 1; else usedB = 1;
        basket += take.price * lines[li].l.qty;
      }
      if (miss > bm) continue;
      var ab = road(cand[i].s, cand[j].s);
      var km = cand[i].r.km + ab.km + cand[j].r.km, min = cand[i].r.min + ab.min + cand[j].r.min + 2 * STORE_MIN;
      var total = basket + km * perKm + min * hour / 60;
      if (miss < bm || total < bt) { bm = miss; bt = total; bi2 = i; bj2 = j; }
    }
    var best = bi2 >= 0 ? evalSet([bi2, bj2]) : bestSingle;
    var rec = best, alt = null;
    if (best.stores.length > 1) {
      if (bestSingle.missing.length === best.missing.length && bestSingle.total - best.total < MIN_GAIN) rec = bestSingle;
      else alt = bestSingle;
    }
    // Сравниваем только с магазином, где столько же товаров из списка: иначе «экономия» выходит
    // за счёт того, что чего-то просто нет. singles уже отсортированы по расстоянию.
    var base = null;
    for (var k = 0; k < singles.length; k++) if (singles[k].missing.length === rec.missing.length) { base = singles[k]; break; }
    return { rec: rec, alt: alt, base: base, savings: base ? Math.max(0, base.total - rec.total) : null,
      altLacks: alt ? alt.missing.length - rec.missing.length : 0, nStores: cand.length };
  }

  var api = { hav: hav, road: road, search: search, fixName: fixName, tokens: tokens, candidates: candidates, solve: solve, sig: sig, keyOf: keyOf, sizeOf: sizeOf,
    consts: { ROAD: ROAD, SPEED: SPEED, STORE_MIN: STORE_MIN, COST_KM: COST_KM, HOUR: HOUR, MIN_GAIN: MIN_GAIN } };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.ZolEngine = api;
})(typeof window !== "undefined" ? window : this);
