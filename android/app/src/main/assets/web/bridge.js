/* Мост между приложением iOS и общей логикой ZolGo (engine.js, i18n.js).
   Данные цен живут внутри JavaScriptCore; наружу (в Swift) уходят только небольшие JSON-строки.
   Порядок загрузки в Engine.swift: prelude (var window = this) -> i18n.js -> engine.js -> bridge.js. */
var ZB = (function () {
  var E = window.ZolEngine, L = window.ZOL_L, AL = window.ZOL_ALIASES;
  var DATA = { items: [], stores: [], demo: true }, IDX = {};
  var TR = {}, TRC = {}, TRLOW = [];   // перевод названий на язык интерфейса: штрихкод -> текст / значок от ИИ
  var C = window.ZolCategories;
  var IMG = {}, SIM = null;
  var KOS = false, OK = null;          // выбор «только кашерные сети»; OK — магазины, которые сейчас разрешены (null — все)            // фото по штрихкоду (Open Food Facts) и «похожие» по виду товара

  /* Фото товара: своё по штрихкоду; нет — фото такого же товара другого бренда (тот же вид и размер,
     см. keyOf в engine.js); нет и такого — того же вида любого размера. sim = true, если фото не его. */
  function buildSim() {
    SIM = { full: {}, kind: {}, head: {} };
    var best = {};
    DATA.items.forEach(function (it) {
      var u = IMG[it.b]; if (!u) return;
      var k = E.keyOf(it), w = k.split("|")[0], kind = w + "|" + k.split("|")[1], n = Object.keys(it.p).length;
      if (!w) return;
      if (!SIM.full[k] || n > best[k]) { SIM.full[k] = u; best[k] = n; }
      if (!SIM.kind[kind] || n > best["~" + kind]) { SIM.kind[kind] = u; best["~" + kind] = n; }
      var h = head(it) + "|" + icon(it);      // то же главное слово и та же категория (помада ≠ кофе L'Or)
      if (h && (!SIM.head[h] || n > best["^" + h])) { SIM.head[h] = u; best["^" + h] = n; }
    });
  }
  /* Главное слово названия (первое значимое слово ключа в порядке названия): «שמפו», «שעועית». */
  var FRESH = { "🥦": 1, "🍎": 1 };
  function head(it) {
    var w = E.keyOf(it).split("|")[0].split(" ");
    if (!w[0]) return "";
    var n = it.n.replace(/["״׳']/g, ""), best = "", pos = 1e9;
    w.forEach(function (x) { var i = n.indexOf(x); if (i >= 0 && i < pos && x.length > 2) { pos = i; best = x; } });
    return best;
  }
  function photo(it) {
    if (IMG[it.b]) return { img: IMG[it.b], sim: false };
    if (!SIM) buildSim();
    var k = E.keyOf(it), w = k.split("|")[0];
    if (!w) return { img: null, sim: false };
    var ic = icon(it);       // овощи и фрукты по главному слову не подбираем: «картофель» находит чипсы
    var u = SIM.full[k] || SIM.kind[w + "|" + k.split("|")[1]] || (FRESH[ic] ? "" : SIM.head[head(it) + "|" + ic]);
    return { img: u || null, sim: !!u };
  }
  function loadImg(text) {
    IMG = text ? (JSON.parse(text).img || {}) : {};
    SIM = null;
    return String(Object.keys(IMG).length);
  }

  /* Значок: сначала выбранный ИИ при переводе (он видит название целиком: мармелад «арбуз» — 🍬, а не 🍎),
     потом правила по словам из categories.js. */
  function icon(it) {
    var ai = TRC[it.b];
    if (ai && ai !== "🛒") return ai;
    return C ? C.iconOf(it.n) : "🛒";
  }

  /* Размер упаковки для показа: «439.00 100 גרם» -> «439 г» (единица на языке интерфейса, 1000 г -> 1 кг).
     Пусто, если размер ничего не говорит («1 יחידות», «לא ידוע») или уже есть в названии («Молоко 1 л»). */
  var UNITS = { "גרם": "uG", "מיליליטר": "uMl", "קילוגרם": "uKg", "ליטר": "uL", "מטרים": "uM", "ס\"מ": "uCm" };
  var U = {};          // тексты текущего языка (ставит strings())
  function fq(q, title) {
    var m = /^([\d.]+)\s+\d*\s*(.+)$/.exec(q || ""); if (!m) return "";
    var a = parseFloat(m[1]), key = UNITS[m[2].trim()];
    if (!key || !(a > 0)) return "";
    if (key === "uG" && a >= 1000) { a /= 1000; key = "uKg"; }
    if (key === "uMl" && a >= 1000) { a /= 1000; key = "uL"; }
    var num = String(Math.round(a * 100) / 100);
    // в названии уже есть это число рядом с единицей: «1L», «439 גרם», «1.5 л»
    if (title && new RegExp("(^|[^\\d.,])" + num.replace(".", "[.,]") + "\\s?[^\\s\\d.,%]").test(title)) return "";
    return num + " " + (U[key] || m[2].trim());
  }
  function allowedStores() {
    OK = null;
    if (!KOS || !DATA.kosher) return;    // старые данные без списка кашерных сетей — не фильтруем, чтобы не скрыть всё
    var kos = {}; (DATA.kosher || []).forEach(function (c) { kos[c] = 1; });
    OK = {}; DATA.stores.forEach(function (st) { if (kos[st.chain]) OK[st.id] = 1; });
  }
  function sold(it) { if (!OK) return true; for (var k in it.p) if (OK[k]) return true; return false; }
  function setKosher(on) { KOS = !!on; allowedStores(); return String(KOS); }
  function minPrice(it) { var m = 0; for (var k in it.p) if (it.p[k] > 0 && (!OK || OK[k]) && (!m || it.p[k] < m)) m = it.p[k]; return m; }
  function hit(it) {
    var ph = photo(it);
    return { b: it.b, n: it.n, q: fq(it.q, TR[it.b] || it.n), min: minPrice(it), t: TR[it.b] || null, i: icon(it), img: ph.img, sim: ph.sim };
  }

  /* Файл переводов региона: {"lang", "t": {b: текст}, "c": {b: значок}}. Пустая строка — ничего.
     iconsOnly — только значки (интерфейс на иврите: названия и так на иврите, а значки ИИ нужны). */
  function loadTr(text, iconsOnly) {
    var d = text ? JSON.parse(text) : { t: {}, c: {} };
    TR = iconsOnly ? {} : (d.t || {}); TRC = d.c || {};
    TRLOW = Object.keys(TR).map(function (b) { return [b, TR[b].toLowerCase()]; });
    return String(TRLOW.length);
  }

  function load(text) {
    DATA = JSON.parse(text); IDX = {}; SIM = null;
    DATA.items.forEach(function (x) { x.n0 = x.n; x.n = E.fixName(x.n); IDX[x.b] = x; });
    allowedStores();
    return info();
  }
  function info() {
    return JSON.stringify({ demo: !!DATA.demo, updated: String(DATA.updated || "").slice(0, 16).replace("T", " "),
      chains: Object.keys(DATA.chains || {}).map(function (k) { return DATA.chains[k]; }),
      nItems: DATA.items.length, nStores: DATA.stores.length });
  }
  /* Поиск: по ивриту (и словам-синонимам из i18n.js) движком, плюс по переводу названий — «молоко 3%», «tuna». */
  function searchTr(q, limit) {
    var words = q.toLowerCase().split(/\s+/).filter(Boolean), res = [];
    if (!words.length || !TRLOW.length) return res;
    for (var i = 0; i < TRLOW.length; i++) {
      var t = TRLOW[i][1], ok = true;
      for (var j = 0; j < words.length && ok; j++) ok = t.indexOf(words[j]) >= 0;
      if (ok && IDX[TRLOW[i][0]]) res.push({ it: IDX[TRLOW[i][0]], t: t });
    }
    var w0 = words[0];
    function rank(t) {
      if (t === w0 || t.indexOf(w0 + " ") === 0) return 0;       // первое слово — ровно искомое
      return t.indexOf(w0) === 0 ? 1 : (" " + t).indexOf(" " + w0) >= 0 ? 2 : 3;
    }
    function shops(x) { return Object.keys(x.it.p || {}).length; }
    // в переводе марки и уточнения — лишние слова: «Картофель белый фасованный» выше «Картофель фри хрустящий Tapugan 1.25кг»
    function nWords(t) { return t.split(/\s+/).filter(function (w) { return /^[^\d]{2,}$/.test(w); }).length; }
    res.sort(function (a, b) {
      return rank(a.t) - rank(b.t) || Math.min(nWords(a.t), 5) - Math.min(nWords(b.t), 5) || shops(b) - shops(a) || a.t.length - b.t.length;
    });
    return res.slice(0, limit).map(function (x) { return x.it; });
  }
  function search(q, limit) {
    limit = limit || 15;
    var heb = /[\u0590-\u05FF]/.test(q), seen = {}, out = [];
    var pool = OK ? DATA.items.filter(sold) : DATA.items;      // при «кашерных» — только то, что там продаётся
    var a = heb ? E.search(pool, q, AL, limit) : searchTr(q, limit * 3).filter(sold).slice(0, limit);
    var b = heb ? [] : E.search(pool, q, AL, limit);   // синонимы («молоко» -> חלב), если перевода ещё нет
    a.concat(b).forEach(function (it) { if (!seen[it.b] && out.length < limit) { seen[it.b] = 1; out.push(it); } });
    return JSON.stringify(out.map(hit));
  }
  function item(b) { var it = IDX[b]; return it ? JSON.stringify(hit(it)) : "null"; }

  function plan(o) {
    if (!o) return null;
    return { basket: o.basket, travel: o.travel, km: o.km, min: o.min, total: o.total,
      missing: o.missing.map(function (l) { return l.item ? (TR[l.item.b] || l.item.n) : String(l.key); }),
      stores: o.stores.map(function (x) {
        var s = x.store;
        return { id: s.id, name: s.name, chain: (DATA.chains || {})[s.chain] || s.chain || "", city: /^\d+$/.test(s.city || "") ? "" : (s.city || ""), address: s.address || "",
          lat: s.lat, lon: s.lon, approx: !!s.approx, km: x.r.km, min: x.r.min, sum: x.sum,
          lines: x.lines.map(function (ln) { return { key: ln.line.key, name: ln.item.n, t: TR[ln.item.b] || null, i: icon(ln.item), img: photo(ln.item).img, sim: photo(ln.item).sim, size: fq(ln.item.q, TR[ln.item.b] || ln.item.n), price: ln.price, qty: ln.line.qty, cost: ln.cost }; }) };
      }) };
  }

  /* args: { cart: [{b, mode, qty, query}], home: {lat, lon}, settings: {radiusKm, car, ti}, un: ["storeId|b", ...] }
     un = «нет в наличии»: этот товар в этом магазине не учитывать (как recalcWithout в index.html). */
  function solve(argsText) {
    var a = JSON.parse(argsText), un = a.un || [];
    var items = DATA.items, idx = IDX;
    if (un.length) {
      // «нет в наличии» относится ко всей позиции списка: в режиме «любой бренд» убираем из магазина все подходящие варианты
      var gone = {}, modeOf = {};
      a.cart.forEach(function (l) { modeOf[l.b] = l.mode; });
      un.forEach(function (k) {
        var p = k.split("|"), sid = p[0], b = p[1];
        if (!IDX[b]) return;
        E.candidates({ item: IDX[b], mode: modeOf[b] || "exact" }, DATA.items).forEach(function (c) { (gone[c.b] = gone[c.b] || []).push(sid); });
      });
      items = DATA.items.map(function (it) {
        if (!gone[it.b]) return it;
        var np = {}; for (var sid in it.p) np[sid] = it.p[sid];
        gone[it.b].forEach(function (sid) { delete np[sid]; });
        return { b: it.b, n: it.n, m: it.m, q: it.q, u: it.u, p: np };
      });
      idx = {}; items.forEach(function (x) { idx[x.b] = x; });
    }
    // Товара из списка может не быть в этом регионе (список собран в другом городе). «Любой бренд» — ищем такой же
    // по смыслу среди местных товаров (по названию, как keyOf); «именно этот» — сразу в «не найдено».
    var cart = a.cart.map(function (l) {
      var it = idx[l.b] || { b: l.b, n: l.n || l.b, m: "", q: "", u: "", p: {} };
      return { query: l.query || "", item: it, mode: l.mode, qty: l.qty, key: l.b };
    });
    var stores = OK ? DATA.stores.filter(function (st) { return OK[st.id]; }) : DATA.stores;
    var r = E.solve({ cart: cart, items: items, stores: stores, aliases: AL, home: a.home, settings: a.settings });
    if (r.empty) return JSON.stringify({ empty: true, altLacks: 0 });
    return JSON.stringify({ empty: false, rec: plan(r.rec), alt: plan(r.alt), savings: r.savings, altLacks: r.altLacks || 0 });
  }

  function strings(lang) {
    var o = {}, k, en = L.en, cur = L[lang] || {};
    for (k in en) o[k] = en[k];
    for (k in cur) o[k] = cur[k];
    U = o;
    return JSON.stringify(o);
  }
  function langs() { return JSON.stringify(Object.keys(L).map(function (k) { return { id: k, n: L[k].n, rtl: !!window.ZOL_RTL[k] }; })); }
  function cities() { return JSON.stringify(window.ZOL_CITIES); }

  return { load: load, setKosher: setKosher, loadTr: loadTr, loadImg: loadImg, info: info, search: search, item: item, solve: solve, strings: strings, langs: langs, cities: cities };
})();
