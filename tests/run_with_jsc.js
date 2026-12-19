// Запуск JS-тестов без Node.js, встроенным в macOS движком JavaScriptCore (из папки ZolGo):
//   /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc tests/run_with_jsc.js -- tests/engine.test.js
// По одному файлу за запуск. Подставляет минимальные require("assert"/"fs"/"path") и module.
var console = { log: function () { print(Array.prototype.join.call(arguments, " ")); } };
var __dirname = "tests";
var module = { exports: {} };
var require = (function () {
  function A(c, m) { if (!c) throw new Error("ASSERT: " + (m || "условие не выполнено")); }
  A.ok = A;
  A.strictEqual = function (a, b, m) { if (a !== b) throw new Error("ASSERT: " + (m || "") + " ожидалось " + b + ", получено " + a); };
  A.notStrictEqual = function (a, b, m) { if (a === b) throw new Error("ASSERT: " + (m || "") + " не должно быть " + b); };
  var P = { join: function () { return Array.prototype.join.call(arguments, "/"); } };
  var F = { readFileSync: function (p) { return readFile(p); } };
  return function (name) {
    if (name === "assert") return A;
    if (name === "fs") return F;
    if (name === "path") return P;
    var m = /([\w-]+\.js)$/.exec(name);   // ../engine.js, ../categories.js — файлы из корня проекта
    if (m) { module = { exports: {} }; load(m[1]); return module.exports; }
    throw new Error("require не поддержан: " + name);
  };
})();
var _args = typeof scriptArgs !== "undefined" ? scriptArgs : (typeof arguments !== "undefined" ? arguments : []);
load(_args.length ? _args[0] : "tests/engine.test.js");
