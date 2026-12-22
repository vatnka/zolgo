// Запуск: node tests/engine.test.js
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const E = require("../engine.js");
const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "demo.json"), "utf8"));
const ALIASES = { milk: "חלב", молоко: "חלב", حليب: "حليب", eggs: "ביצים", яйца: "ביצים", tomatoes: "עגבניות", помидоры: "עגבניות", chicken: "עוף", курица: "עוף" };
const home = { lat: 32.0853, lon: 34.7818 };

// 1. поиск на разных языках находит одно и то же
assert(E.search(data.items, "milk", ALIASES, 10).length >= 3, "milk");
assert.strictEqual(E.search(data.items, "молоко", ALIASES, 10).length, E.search(data.items, "milk", ALIASES, 10).length);
assert.strictEqual(E.search(data.items, "DEMO000", ALIASES, 10).length, 0, "поиск по коду только цифры");
assert.strictEqual(E.search(data.items, "123456789", ALIASES, 10).length, 0);

// 2. режим «любой» берёт самый дешёвый среди одинаковых по размеру
const milk = E.search(data.items, "milk", ALIASES, 10)[0];
const lineAny = { query: "milk", item: milk, mode: "any", qty: 1 };
const lineExact = { query: "milk", item: milk, mode: "exact", qty: 1 };
const cAny = E.candidates(lineAny, data.items, ALIASES), cEx = E.candidates(lineExact, data.items, ALIASES);
assert(cAny.length >= 3 && cEx.length === 1);

// 3. расчёт
function mk(cartLines, over) {
  return E.solve(Object.assign({ cart: cartLines, items: data.items, stores: data.stores, aliases: ALIASES, home: home,
    settings: { radiusKm: 15, car: "petrol", ti: 1 } }, over || {}));
}
const cart = ["milk", "eggs", "tomatoes", "chicken"].map(q => ({ query: q, item: E.search(data.items, q, ALIASES, 1)[0], mode: "any", qty: 1 }));
const r = mk(cart);
assert(r.rec && r.rec.stores.length >= 1);
assert(r.rec.total <= r.base.total + 1e-9, "рекомендация не хуже ближайшего магазина");
assert(r.savings >= 0);
const items = r.rec.stores.reduce((n, s) => n + s.lines.length, 0);
assert.strictEqual(items + r.rec.missing.length, cart.length, "каждая позиция либо куплена, либо в списке недостающих");

// 4. маленький радиус -> меньше магазинов; нулевой охват -> empty
assert.strictEqual(mk(cart, { settings: { radiusKm: 0.1, car: "ev", ti: 0 } }).empty, true);
const rNear = mk(cart, { settings: { radiusKm: 3, car: "petrol", ti: 1 } });
assert(rNear.nStores <= r.nStores);

// 4б. товар есть только в 12-м по удалённости магазине (в радиусе) — он должен найтись, а не уйти в «не найдено»
(function () {
  const st = [], it = { b: "W1", n: "אגוז מלך 200 גרם", m: "", q: "200 גרם", u: "גרם", p: {} };
  for (let i = 0; i < 12; i++) st.push({ id: "s" + i, chain: "c", name: "S" + i, lat: home.lat + 0.001 * (i + 1), lon: home.lon });
  it.p["s11"] = 20;
  const rr = E.solve({ cart: [{ query: "", item: it, mode: "exact", qty: 1, key: "W1" }], items: [it], stores: st, aliases: ALIASES, home: home,
    settings: { radiusKm: 15, car: "petrol", ti: 1 } });
  assert.strictEqual(rr.rec.missing.length, 0, "дальний магазин в радиусе тоже учитывается");
  assert.strictEqual(rr.rec.stores[0].store.id, "s11");
})();

// 5. дорогое время -> не больше магазинов, чем при дешёвом
const cheapTime = mk(cart, { settings: { radiusKm: 15, car: "ev", ti: 0 } });
const dearTime = mk(cart, { settings: { radiusKm: 15, car: "petrol", ti: 2 } });
assert(dearTime.rec.stores.length <= cheapTime.rec.stores.length);

// 6. порог второго магазина: если выигрыш < MIN_GAIN, рекомендуется один магазин
const tiny = mk([cart[0]]);
assert.strictEqual(tiny.rec.stores.length, 1, "для одной позиции второй магазин не нужен");

// 7. недостающие позиции: позиция без цен нигде
const ghost = { query: "x", item: { b: "X", n: "ghost", m: "", q: "1", u: "1", p: {} }, mode: "exact", qty: 1 };
const rg = mk(cart.concat([ghost]));
assert(rg.rec.missing.length === 1 && rg.rec.missing[0] === ghost);

// 8. ни одной позиции нет рядом: план без магазинов, всё в «не найдено», без падения
const none = mk([ghost]);
assert(none.rec && none.rec.stores.length === 0 && none.rec.missing.length === 1 && none.savings === null, "пустой план");

console.log("OK: все проверки движка пройдены");
console.log("пример: рекомендация", r.rec.stores.map(s => s.store.name + " (" + s.lines.length + ")").join(" + "),
  "| корзина", r.rec.basket.toFixed(1), "| дорога", r.rec.travel.toFixed(1), "| экономия", r.savings.toFixed(1));

// значок по названию: френа — хлеб, даже с чесноком; «פרנהייט» (духи) — не хлеб
const C = require("../categories.js");
assert.strictEqual(C.iconOf("פרנה שום"), "🍞", "פרנה שום");
assert.strictEqual(C.iconOf("לחם פרנה 400 ג"), "🍞", "לחם פרנה");
assert.notStrictEqual(C.iconOf("פרנהייט אדט לגבר 200מ\"ל"), "🍞", "פרנהייט");
assert.strictEqual(C.iconOf("שום טרי"), "🥦", "שום טרי");
assert.strictEqual(C.iconOf("תפוח אדמה לבן ארוז"), "🥦", "תפוח אדמה");
assert.strictEqual(C.iconOf("תפוח עץ גאלה"), "🍎", "תפוח עץ");
assert.strictEqual(C.iconOf("חטיף תפוחי אדמה"), "🍿", "חטיף");
assert.strictEqual(E.fixName('תפו"א  למיקרו )ק('), 'תפו"א  למיקרו (ק)');
assert.strictEqual(E.fixName("קורנית )טימין( )ק("), "קורנית (טימין) (ק)");
assert.strictEqual(E.fixName("חלב (3%) 1 ל"), "חלב (3%) 1 ל");
console.log("OK: значки категорий");
