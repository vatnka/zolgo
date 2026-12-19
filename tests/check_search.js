// Проверка поиска по всем товарам региона: каждый товар должен находиться по первым словам своего названия
// (на иврите) и своего перевода (на языке перевода). Работает и в node, и в jsc из macOS.
//   node tests/check_search.js site/regions/bsh.json site/regions/bsh.ru.json
//   jsc tests/check_search.js -- site/regions/bsh.json site/regions/bsh.ru.json
// Выход с ошибкой, если промахов больше 0.5%.
var isNode = typeof require === "function" && typeof process !== "undefined";
var args = isNode ? process.argv.slice(2) : (typeof scriptArgs !== "undefined" ? scriptArgs : arguments);
var read = isNode ? function (p) { return require("fs").readFileSync(p, "utf8"); } : readFile;
var g = isNode ? global : this;
g.window = g;
var ROOT = isNode ? require("path").join(__dirname, "..") + "/" : "";
["i18n.js", "engine.js", "categories.js", "ios/ZolGo/Web/bridge.js"].forEach(function (f) {
  if (isNode) require("vm").runInThisContext(read(ROOT + f), { filename: f }); else load(f);
});
var say = isNode ? console.log : print;

function firstWords(s) {
  return String(s).replace(/["״׳]/g, "").split(/\s+/)
    .filter(function (x) { return x.length > 1 && !/\d/.test(x); }).slice(0, 2).join(" ");
}
function run(label, items, nameOf) {
  var seen = {}, n = 0, miss = [];
  items.forEach(function (it) {
    var name = nameOf(it); if (!name) return;
    var q = firstWords(name);
    if (!q || seen[q]) return; seen[q] = 1; n++;
    var found = JSON.parse(ZB.search(q, 15));
    if (!found.length) miss.push(q);
  });
  var share = n ? miss.length / n : 0;
  say(label + ": запросов " + n + ", ничего не нашли " + miss.length + " (" + (share * 100).toFixed(2) + "%)");
  if (miss.length) say("   " + miss.slice(0, 15).join(" | "));
  return share;
}

var data = JSON.parse(read(args[0]));
ZB.load(read(args[0]));
var worst = 0;
ZB.loadTr("");
worst = Math.max(worst, run("иврит", data.items, function (it) { return it.n; }));
if (args[1]) {
  var tr = JSON.parse(read(args[1]));
  ZB.loadTr(read(args[1]));
  worst = Math.max(worst, run("перевод (" + (tr.lang || "?") + ")", data.items, function (it) { return tr.t[it.b]; }));
}
if (worst > 0.005) { say("СЛИШКОМ МНОГО ПРОМАХОВ"); if (isNode) process.exit(1); else throw new Error("search check failed"); }
