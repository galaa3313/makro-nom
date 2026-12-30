/* FXDraw — ханшийн техник шинжилгээний зурах хэрэгсэл (TradingView маягийн).
   Гадны сан ашиглахгүй, интернэтгүй, sandbox артефакт дотор ч ажиллана.
   Хэрэглээ: FXDraw.mount(элемент, {series:{USD:[["2026-11-01",3604]]}, defaultCur:"USD", onForecast:fn}) */
(function () {                                                                   // тусгаарласан хүрээ (глобал бохирдуулахгүй)
  "use strict";                                                                  // хатуу горим

  // ───────────── 1. Туслах функцууд (огноо, тоо) ─────────────
  var DAY = 864e5;                                                               // нэг өдөр = миллисекунд
  var FUT_M = 18;                                                                // ирээдүйн муж = 18 сар
  var HZ = [1, 3, 6, 12];                                                        // таамгийн хугацаа (сар)
  var KEY = "fxdraw:v1:";                                                        // localStorage түлхүүрийн угтвар
  var MEM = {};                                                                  // storage ажиллахгүй үед санах ойд хадгална

  function parseT(s) {                                                           // "YYYY-MM-DD" эсвэл "YYYY-MM" → UTC миллисекунд
    var p = String(s).split(/[-.\/]/);                                           // тэмдэгтээр хуваана
    return Date.UTC(+p[0], (+p[1] || 1) - 1, +(p[2] || 1));                      // өдөр байхгүй бол 1-ний өдөр
  }
  function addM(t, n) {                                                          // огноон дээр n сар нэмнэ
    var d = new Date(t), y = d.getUTCFullYear(), m = d.getUTCMonth() + n;        // он, сар
    var last = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();                     // тухайн сарын сүүлийн өдөр
    return Date.UTC(y, m, Math.min(d.getUTCDate(), last));                       // өдрийг сарын хэмжээнд багтаана
  }
  function p2(n) { return (n < 10 ? "0" : "") + n; }                             // 2 оронтой болгоно
  function fmtD(t, mon) {                                                        // огноог «2026.03.15» хэлбэрт
    var d = new Date(t);                                                         // Date объект
    var s = d.getUTCFullYear() + "." + p2(d.getUTCMonth() + 1);                  // он.сар
    return mon ? s : s + "." + p2(d.getUTCDate());                               // сарын өгөгдөлд өдөр бичихгүй
  }
  function iso(t) {                                                              // огноог «YYYY-MM-DD» болгоно
    var d = new Date(t);                                                         // Date объект
    return d.getUTCFullYear() + "-" + p2(d.getUTCMonth() + 1) + "-" + p2(d.getUTCDate()); // ISO огноо
  }
  function fmtV(v) {                                                             // тоог «3,604.24» хэлбэрт
    if (v == null || !isFinite(v)) return "–";                                   // хоосон бол зураас
    var dec = Math.abs(v) >= 1000 ? 1 : Math.abs(v) >= 10 ? 2 : 3;               // утгын хэмжээнээс аравтын орон
    var s = v.toFixed(dec).split(".");                                           // бүхэл, бутархай хэсэг
    s[0] = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");                           // мянгатын таслал
    return s.join(".");                                                          // нийлүүлнэ
  }
  function r2(v) { return Math.round(v * 100) / 100; }                           // 2 оронтой бөөрөнхийлнө
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }                  // мужид барина
  function segDist(px, py, ax, ay, bx, by) {                                     // цэгээс хэрчим хүртэлх зай
    var dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy;                       // хэрчмийн вектор
    var u = L ? clamp(((px - ax) * dx + (py - ay) * dy) / L, 0, 1) : 0;          // проекцын параметр
    return Math.hypot(px - ax - u * dx, py - ay - u * dy);                       // зай
  }
  function nice(span, n) {                                                       // тэнхлэгийн «гоё» алхам
    var raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));         // ойролцоо алхам, зэрэг
    var f = raw / mag;                                                           // 1–10 хооронд
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;                     // 1/2/5/10 × зэрэг
  }
  function el(tag, cls, html) {                                                  // DOM элемент үүсгэнэ
    var e = document.createElement(tag);                                         // шинэ элемент
    if (cls) e.className = cls;                                                  // класс
    if (html != null) e.innerHTML = html;                                        // агуулга
    return e;                                                                    // буцаана
  }
  function store(k, v) {                                                         // хадгалах (storage алдаа гарвал санах ойд)
    MEM[k] = v;                                                                  // санах ойд заавал
    try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage хаалттай */ } // боломжтой бол localStorage-д
  }
  function load(k) {                                                             // уншина
    try { var s = localStorage.getItem(k); if (s) return JSON.parse(s); } catch (e) { /* алгасна */ } // localStorage-оос
    return MEM[k] || null;                                                       // эсвэл санах ойгоос
  }

  // ───────────── 2. Загвар (CSS) — нэг удаа нэмнэ ─────────────
  var CSS = ".fxd{font:12px/1.35 var(--font,'Inter Variable',system-ui,sans-serif);color:var(--ink,#1b2430);}" +
    ".fxd *{box-sizing:border-box}" +
    ".fxd-bar{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 6px}" +
    ".fxd-bar button,.fxd-ov button{font:inherit;padding:5px 8px;border:1px solid var(--line,#c9d2dc);border-radius:7px;background:var(--card,#fff);color:inherit;cursor:pointer;white-space:nowrap}" +
    ".fxd-bar button.on{background:var(--acc,#2563eb);border-color:var(--acc,#2563eb);color:var(--on-acc,#fff)}" +   // R3: сонгосон товчны бичиг = --on-acc (бараан горимд бараан бичиг → ≥4.5:1)
    ".fxd-bar button,.fxd-row button{min-height:32px}" +   // R3: товчны өндөр ≥32px
    "@media (pointer:coarse){.fxd-bar button,.fxd-row button{min-height:38px;padding:7px 10px}}" +   // R3: хуруугаар дарах төхөөрөмжид ≥36px
    ".fxd-sep{width:1px;background:var(--line,#c9d2dc);margin:0 2px}" +
    ".fxd-wrap{position:relative;border:1px solid var(--line,#c9d2dc);border-radius:10px;overflow:hidden;background:var(--card,#fff)}" +
    ".fxd-wrap canvas{display:block;width:100%;touch-action:none;cursor:crosshair}" +
    ".fxd-tip{position:absolute;pointer-events:none;background:var(--bg,#f4f6f9);border:1px solid var(--line,#c9d2dc);border-radius:6px;padding:3px 6px;display:none;white-space:nowrap;z-index:2}" +
    ".fxd-txt{position:absolute;z-index:3;display:none;width:160px;font:inherit;padding:3px 5px;border:1px solid var(--acc,#2563eb);border-radius:5px;background:var(--card,#fff);color:inherit}" +
    ".fxd-fin{position:absolute;right:70px;top:8px;z-index:3;display:none;font:inherit;padding:5px 9px;border-radius:7px;border:0;background:var(--acc,#2563eb);color:var(--on-acc,#fff);cursor:pointer;min-height:36px}" +   // R3: зам дуусгах товч — --on-acc бичиг, 36px
    ".fxd-panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:6px;margin-top:6px}" +
    ".fxd-c{border:1px solid var(--line,#c9d2dc);border-radius:8px;padding:6px 8px;background:var(--card,#fff)}" +
    ".fxd-c b{display:block;font-size:14px}.fxd-mut{color:var(--mut,#6b7785)}" +
    ".fxd-up{color:var(--bad)}.fxd-dn{color:var(--good)}" +                   // R45-3: +N сарын картын ▲/▼ — сайтын токеноор (өсөлт = улаан, бууралт = ногоон; бараан горимд ч)
    ".fxd-help{margin-top:4px;color:var(--mut,#6b7785)}" +
    ".fxd-ov{position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.55);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:10px}" +
    ".fxd-box{background:var(--card,#fff);color:var(--ink,#1b2430);border-radius:12px;padding:10px;width:min(1100px,100%);font:12px/1.4 var(--font,'Inter Variable',system-ui,sans-serif)}" +
    ".fxd-box h3{margin:0 0 6px;font-size:14px}.fxd-row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0}" +
    ".fxd-box input{font:inherit;padding:4px 6px;border:1px solid var(--line,#c9d2dc);border-radius:6px;background:var(--bg,#fff);color:inherit}" +
    ".fxd-step{padding:6px 8px;border-radius:8px;background:var(--bg,#f4f6f9);border-left:4px solid var(--acc,#2563eb)}" +
    ".fxd-imgw{overflow:auto;max-height:70vh;border:1px solid var(--line,#c9d2dc);border-radius:8px}" +
    ".fxd-imgw canvas{display:block;cursor:crosshair;touch-action:manipulation}";
  function addCSS() {                                                            // хуудсанд загвар нэмнэ
    if (document.getElementById("fxd-css")) return;                              // аль хэдийн нэмсэн бол алгасна
    var s = el("style"); s.id = "fxd-css"; s.textContent = CSS;                   // style элемент
    document.head.appendChild(s);                                                // head-д залгана
  }

  // ───────────── 3. Үндсэн mount ─────────────
  function mount(root, opts) {
    opts = opts || {};                                                           // тохиргоо
    addCSS();                                                                    // загвар
    var SER = {}, src = opts.series || {};                                       // валют → [[t, v]] эрэмбэлсэн
    if (src.series && typeof src.series === "object") src = src.series;          // {updated, src, series:{…}} бүтэн JSON өгсөн бол
    Object.keys(src).forEach(function (k) {                                      // валют бүрээр
      if (!Array.isArray(src[k])) return;                                        // массив биш талбарыг алгасна
      var raw = src[k].map(function (r) { return Array.isArray(r) ? r : (r && typeof r === "object" ? [r.t || r.date || r.time, r.v != null ? r.v : r.value] : null); }); // [огноо, утга] эсвэл {t, v} хэлбэрийг нэгтгэнэ
      raw = raw.filter(function (r) { return r && r[0] && r[1] != null && r[1] !== "" && isFinite(+r[1]); }); // хоосныг хасна
      var a = raw.map(function (r) { return [parseT(r[0]), +r[1]]; })            // огноог тоо болгоно
        .sort(function (x, y) { return x[0] - y[0]; });                          // хугацаагаар эрэмбэлнэ
      if (a.length > 1) SER[k] = { d: a, mon: raw.every(function (r) { return String(r[0]).length <= 7; }) }; // сарын эсэхийг тэмдэглэнэ
    });
    var CURS = Object.keys(SER);                                                 // боломжтой валютууд
    var cur = SER[opts.defaultCur] ? opts.defaultCur : (SER.USD ? "USD" : CURS[0]); // эхний валют
    root.innerHTML = "";                                                         // хуучин агуулгыг цэвэрлэнэ
    var box = el("div", "fxd");                                                  // үндсэн хайрцаг
    root.appendChild(box);                                                       // залгана
    if (!cur) { box.innerHTML = "<div class='fxd-help'>Ханшийн өгөгдөл алга.</div>"; return null; } // өгөгдөлгүй бол зогсоно

    // 3.1 Хэрэгслийн мөр
    var bar = el("div", "fxd-bar");                                              // товчлуурын мөр
    box.appendChild(bar);                                                        // залгана
    var curBtn = {};                                                             // валютын товчнууд
    CURS.forEach(function (k) {                                                  // валют бүрт товч
      var b = el("button", "", k); b.type = "button"; b.dataset.cur = k;          // товч
      b.onclick = function () { setCur(k); };                                    // дарахад валют солино
      bar.appendChild(b); curBtn[k] = b;                                         // мөрөнд нэмнэ
    });
    bar.appendChild(el("span", "fxd-sep"));                                      // тусгаарлагч
    var TOOLS = [["cursor", "↖ Сонгох"], ["trend", "╱ Чиг шугам"], ["hline", "― Хэвтээ"], // хэрэгслүүд (R44-2: загварын FXL-тэй ижил монгол нэр)
      ["path", "〰 Ирээдүйн зам"], ["fib", "≡ Фибо"], ["text", "T Тэмдэглэл"]];
    var toolBtn = {};                                                            // хэрэгслийн товчнууд
    TOOLS.forEach(function (t) {                                                 // хэрэгсэл бүрт товч
      var b = el("button", "", t[1]); b.type = "button"; b.dataset.tool = t[0];   // товч
      b.onclick = function () { setTool(t[0]); };                                // дарахад хэрэгсэл солино
      bar.appendChild(b); toolBtn[t[0]] = b;                                     // мөрөнд нэмнэ
    });
    bar.appendChild(el("span", "fxd-sep"));                                      // тусгаарлагч
    function act(lbl, fn, name) {                                                // үйлдлийн товч
      var b = el("button", "", lbl); b.type = "button"; b.dataset.act = name;     // товч
      b.onclick = fn; bar.appendChild(b); return b;                              // үйлдэл холбоно
    }
    act("🗑 Устгах", delSel, "del");                                              // сонгосныг устгах
    act("✖ Бүгдийг арилгах", clearAll, "clear");                                  // бүгдийг арилгах
    act("↶ Буцаах", undo, "undo");                                                // буцаах
    act("⤢ Харагдац", function () { fitView(); draw(); }, "fit");                 // харагдацыг анхны байдалд
    act("📷 Зургаас таамаг", function () { openShot(null); }, "shot");            // зургаас таамаг гаргах

    // 3.2 Зураг (canvas) ба давхар элементүүд
    var wrap = el("div", "fxd-wrap");                                            // canvas-ын хүрээ
    box.appendChild(wrap);                                                       // залгана
    var cv = el("canvas");                                                       // зурах талбай
    wrap.appendChild(cv);                                                        // залгана
    var tip = el("div", "fxd-tip"); wrap.appendChild(tip);                       // хулганы дагуух тайлбар
    var txt = el("input", "fxd-txt"); txt.placeholder = "Тэмдэглэл… (Enter)"; wrap.appendChild(txt); // текст оруулах талбар
    var fin = el("button", "fxd-fin", "✓ Замыг дуусгах"); fin.type = "button"; wrap.appendChild(fin); // зам дуусгах товч
    var panel = el("div", "fxd-panel"); box.appendChild(panel);                  // таамгийн самбар
    var help = el("div", "fxd-help"); box.appendChild(help);                     // зааврын мөр
    var ctx = cv.getContext("2d");                                               // 2D контекст

    // 3.3 Төлөв
    var W = 0, H = 0, AX = 62, AY = 22, TOP = 6;                                 // хэмжээ, тэнхлэгийн өргөн
    var PW = 0, PH = 0;                                                          // зургийн талбайн өргөн, өндөр
    var view = { x0: 0, x1: 1, y0: 0, y1: 1, auto: true };                       // харагдах муж
    var D = [], MON = false, lastT = 0, lastV = 0;                               // идэвхтэй цуваа
    var drw = [], sel = -1, tool = "cursor", draft = null, hist = [];            // зурлага, сонголт, буцаах түүх
    var hover = null, drag = null, ptrs = {}, pinch = null, txtAt = null;        // хулгана/хуруу төлөв
    var lastRes = null, destroyed = false;                                       // сүүлийн таамаг

    // 3.4 Өнгө (CSS хувьсагчаас, байхгүй бол харанхуй/цайвар горимоос)
    var C = {};                                                                  // өнгөний сан
    function colors() {                                                          // өнгийг уншина
      var cs = getComputedStyle(box);                                            // тооцоолсон загвар
      var dark = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches; // харанхуй горим уу
      function g(n, f) { var v = cs.getPropertyValue(n).trim(); return v || f; } // хувьсагч эсвэл анхны утга
      C.ink = g("--ink", dark ? "#e6edf3" : "#1b2430");                          // үндсэн текст
      C.card = g("--card", dark ? "#161b22" : "#ffffff");                        // дэвсгэр
      C.bg = g("--bg", dark ? "#0d1117" : "#f4f6f9");                            // хоёрдогч дэвсгэр
      C.line = g("--line", dark ? "#30363d" : "#d5dce4");                        // торны шугам
      C.acc = g("--acc", dark ? "#58a6ff" : "#2563eb");                          // онцлох өнгө
      C.mut = g("--mut", dark ? "#8b949e" : "#6b7785");                          // бүдэг текст
      C.on = g("--on-acc", "#fff");                                              // R3: --acc дэвсгэр дээрх бичгийн өнгө (бараан горимд бараан)
      C.fut = "#f59e0b";                                                         // ирээдүйн зам (улбар шар)
      C.tr = "#8b5cf6";                                                          // тренд шугам (ягаан)
      C.hl = "#10b981";                                                          // хэвтээ шугам (ногоон)
    }

    // 3.5 Координат хувиргалт
    function X(t) { return (t - view.x0) / (view.x1 - view.x0) * PW; }           // огноо → x пиксел
    function Tm(x) { return view.x0 + x / PW * (view.x1 - view.x0); }            // x пиксел → огноо
    function Y(v) { return TOP + (1 - (v - view.y0) / (view.y1 - view.y0)) * PH; } // утга → y пиксел
    function V(y) { return view.y0 + (1 - (y - TOP) / PH) * (view.y1 - view.y0); } // y пиксел → утга
    function futEnd() { return addM(lastT, FUT_M); }                             // ирээдүйн мужийн төгсгөл

    // 3.6 Валют солих, хадгалах
    function setCur(k) {                                                         // идэвхтэй валют солино
      if (draft) commitDraft();                                                  // дуусаагүй зурлагыг хадгална
      cur = k; D = SER[k].d; MON = SER[k].mon;                                   // цуваа
      lastT = D[D.length - 1][0]; lastV = D[D.length - 1][1];                    // сүүлийн утга (суурь)
      drw = load(KEY + k) || []; sel = -1; hist = [];                            // хадгалсан зурлага
      Object.keys(curBtn).forEach(function (c) { curBtn[c].classList.toggle("on", c === k); }); // товчны төлөв
      fitView(); draw(); emit();                                                 // зурж, таамаг гаргана
    }
    function save() { store(KEY + cur, drw); }                                    // зурлагыг хадгална
    function snapshot() { hist.push(JSON.stringify(drw)); if (hist.length > 60) hist.shift(); } // буцаах түүхэнд
    function undo() {                                                            // нэг алхам буцаана
      if (draft) { draft = null; fin.style.display = "none"; draw(); return; }   // эхлээд дуусаагүй зурлагыг цуцална
      if (!hist.length) return;                                                  // түүх хоосон
      drw = JSON.parse(hist.pop()); sel = -1; save(); draw(); emit();            // өмнөх төлөв
    }
    function delSel() {                                                          // сонгосон зурлагыг устгана
      if (sel < 0) { flash("Эхлээд «↖ Сонгох»-оор зурлагаа сонгоно уу"); return; }  // сонголт алга (товчны монгол шошготой ижил нэр)
      snapshot(); drw.splice(sel, 1); sel = -1; save(); draw(); emit();          // устгаж хадгална
    }
    function clearAll() {                                                        // бүгдийг арилгана
      if (!drw.length && !draft) return;                                         // хоосон бол юу ч хийхгүй
      snapshot(); drw = []; draft = null; sel = -1; fin.style.display = "none"; save(); draw(); emit(); // цэвэрлэнэ
    }
    function add(o) {                                                            // шинэ зурлага нэмнэ
      snapshot();                                                                // буцаах түүх
      if (o.type === "path") drw = drw.filter(function (d) { return d.type !== "path"; }); // нэг валютад нэг ирээдүйн зам
      drw.push(o); sel = drw.length - 1; save(); draw(); emit();                 // нэмж, сонгоно
    }
    var HELP = {                                                                 // хэрэгсэл бүрийн заавар
      cursor: "Чирэх = гүйлгэх, хулганы дугуй/хоёр хуруу = томруулах, зурлага дээр дарах = сонгох/зөөх. Үнийн тэнхлэгийг дээш доош чирвэл босоо масштаб, 2 дарвал автомат.",
      trend: "Чиг шугам: 1-р цэг дээр дараад 2-р цэг хүртэл чирнэ (эсвэл 2 удаа дарна). Шугам баруун тийш үргэлжилнэ.",   // «╱ Чиг шугам» товчны нэртэй ижил
      hline: "Хэвтээ шугам: тулгуур/эсэргүүцлийн түвшин дээр нэг дарна.",
      path: "Ирээдүйн зам: суурь ханшаас эхэлнэ. Шаргал «ирээдүй» хэсэгт цэгүүдээ дараалан дарна → «✓ Замыг дуусгах» (эсвэл 2 дарах / Enter).",
      fib: "Фибоначчийн түвшин: оргил ба ёроолын хооронд чирнэ (эсвэл 2 удаа дарна).",   // «≡ Фибоначчийн түвшин» товчны нэртэй ижил
      text: "Тэмдэглэл: байрлал дээр дараад текстээ бичээд Enter."
    };
    function setTool(t) {                                                        // хэрэгсэл солино
      if (draft && t !== tool) commitDraft();                                    // дуусаагүй зурлагыг хадгална
      tool = t;                                                                  // шинэ хэрэгсэл
      Object.keys(toolBtn).forEach(function (k) { toolBtn[k].classList.toggle("on", k === t); }); // товчны төлөв
      help.textContent = HELP[t];                                                // заавар харуулна
      draw();                                                                    // дахин зурна
    }
    var flashT = 0;                                                              // түр мэдэгдлийн таймер
    function flash(s) {                                                          // түр мэдэгдэл
      help.textContent = "⚠ " + s; clearTimeout(flashT);                         // мэдэгдэл
      flashT = setTimeout(function () { help.textContent = HELP[tool]; }, 3000); // 3 сек дараа заавар руу буцна
    }

    // 3.7 Харагдац
    function fitView() {                                                         // анхны харагдац
      var span = MON ? 60 : 30;                                                  // түүх: сарын бол 5 жил, өдрийн бол 2.5 жил (сараар)
      var a = Math.max(D[0][0], addM(lastT, -span));                             // эхлэл
      view.x0 = a; view.x1 = futEnd() + (futEnd() - a) * 0.03;                   // төгсгөл = ирээдүй + жаахан зай
      view.auto = true; autoY();                                                 // босоо масштаб автомат
    }
    function autoY() {                                                           // харагдах мужид таарах босоо масштаб
      if (!view.auto) return;                                                    // гараар тохируулсан бол хөндөхгүй
      var lo = Infinity, hi = -Infinity;                                         // доод, дээд
      function f(v) { if (v < lo) lo = v; if (v > hi) hi = v; }                  // мужийг өргөтгөнө
      D.forEach(function (r) { if (r[0] >= view.x0 && r[0] <= view.x1) f(r[1]); }); // харагдах түүх
      drw.concat(draft ? [draft] : []).forEach(function (d) {                    // зурлагын цэгүүд
        (d.pts || []).concat(d.a ? [d.a, d.b] : []).forEach(function (p) { if (p && p.t >= view.x0 && p.t <= view.x1) f(p.v); }); // харагдах цэг
      });
      if (!isFinite(lo)) { lo = lastV * 0.9; hi = lastV * 1.1; }                 // хоосон бол суурийн ±10%
      var pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.05 || 1;                     // 10% зай
      view.y0 = lo - pad; view.y1 = hi + pad;                                    // муж
    }
    function zoomX(cx, f) {                                                      // x тэнхлэгээр томруулна
      var t = Tm(cx), a = t - (t - view.x0) * f, b = t + (view.x1 - t) * f;      // цэгийн эргэн тойронд
      var minS = (MON ? 120 : 20) * DAY, maxS = (futEnd() - D[0][0]) * 1.2;      // хамгийн бага/их муж
      if (b - a < minS || b - a > maxS) return;                                  // хэт их/бага томруулалт хийхгүй
      view.x0 = a; view.x1 = b; clampX();                                        // шинэ муж
    }
    function clampX() {                                                          // хэт хол гүйлгэхээс сэргийлнэ
      var s = view.x1 - view.x0, lo = D[0][0] - s * 0.5, hi = futEnd() + s * 0.5; // зөвшөөрөх муж
      if (view.x0 < lo) { view.x0 = lo; view.x1 = lo + s; }                      // зүүн хязгаар
      if (view.x1 > hi) { view.x1 = hi; view.x0 = hi - s; }                      // баруун хязгаар
    }

    // 3.8 Наалт (snap): түүх дээр ойрын цэгт наалдана
    function nearest(t) {                                                        // хамгийн ойр өгөгдлийн индекс (хоёртын хайлт)
      var lo = 0, hi = D.length - 1;                                             // хил
      while (hi - lo > 1) { var m = (lo + hi) >> 1; if (D[m][0] < t) lo = m; else hi = m; } // хайлт
      return Math.abs(D[lo][0] - t) <= Math.abs(D[hi][0] - t) ? lo : hi;         // ойр нь
    }
    function snap(x, y) {                                                        // пиксел → наалттай {t, v}
      var t = Tm(x), v = V(y);                                                   // түүхий утга
      if (t <= lastT + DAY / 2) {                                                // түүхийн тал
        var i = nearest(t); t = D[i][0];                                         // огноог цэгт наана
        if (Math.abs(Y(D[i][1]) - y) < 14) v = D[i][1];                          // ойрхон бол утгад нь наана
      } else {                                                                   // ирээдүйн тал
        t = Math.round(t / DAY) * DAY;                                           // өдөрт бөөрөнхийлнө
      }
      return { t: t, v: v };                                                     // цэг
    }

    // 3.9 Зурах
    function resize() {                                                          // хэмжээ өөрчлөгдөхөд
      var w = wrap.clientWidth || 600;                                           // өргөн
      var h = opts.height || (w < 560 ? 330 : 440);                              // өндөр: утсанд бага
      var dpr = window.devicePixelRatio || 1;                                    // дэлгэцийн нягтрал
      if (w === W && h === H) return;                                            // өөрчлөгдөөгүй
      W = w; H = h; PW = W - AX; PH = H - TOP - AY;                              // хэмжээ
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);           // бодит пиксел
      cv.style.height = H + "px";                                                // CSS өндөр
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);                                    // нягтралын масштаб
    }
    function line(x1, y1, x2, y2, col, w, dash) {                                // шугам зурах туслах
      ctx.beginPath(); ctx.strokeStyle = col; ctx.lineWidth = w || 1;            // өнгө, зузаан
      ctx.setLineDash(dash || []); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); // зурна
      ctx.setLineDash([]);                                                       // тасархайг буцаана
    }
    function onCol(bg) {                                                         // R3: өнгөт дэвсгэр дээр уншигдах бичгийн өнгө (WCAG ≥4.5)
      var m = /^#([0-9a-f]{6})$/i.exec(String(bg).trim()); if (!m) return C.on || "#fff";   // hex биш бол --on-acc
      var n = parseInt(m[1], 16), ch = [n >> 16, (n >> 8) & 255, n & 255].map(function (v) { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); });   // шугаман RGB
      var L = .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2];                     // харьцангуй гэрэл
      return (L + .05) / .05 > 1.05 / (L + .05) ? "#0b1220" : "#fff";            // бараан эсвэл цагаан — аль нь илүү ялгаатай
    }
    function label(x, y, s, bg, fg, align) {                                     // тэнхлэгийн шошго (хайрцагтай)
      ctx.font = "11px 'Inter Variable',system-ui,sans-serif";                                    // фонт
      var w = ctx.measureText(s).width + 8;                                      // өргөн
      var lx = align === "c" ? x - w / 2 : x;                                    // байрлал
      lx = Math.max(0, Math.min(lx, W - w - 2));                                 // R3: шошго canvas-ын хүрээнээс (картаас) гарахгүй
      ctx.fillStyle = bg; ctx.fillRect(lx, y - 8, w, 16);                        // хайрцаг
      ctx.fillStyle = fg; ctx.textAlign = "left"; ctx.textBaseline = "middle";   // текстийн тохиргоо
      ctx.fillText(s, lx + 4, y);                                                // текст
    }
    function extLine(a, b) {                                                     // 2 цэгээр дамжсан шугамыг баруун тийш сунгана
      var x1 = X(a.t), y1 = Y(a.v), x2 = X(b.t), y2 = Y(b.v);                    // пиксел
      if (Math.abs(x2 - x1) < 1e-6) return [x1, y1, x2, y2];                     // босоо бол сунгахгүй
      if (x2 < x1) { var tx = x1, ty = y1; x1 = x2; y1 = y2; x2 = tx; y2 = ty; } // зүүнээс баруун болгоно
      var k = (y2 - y1) / (x2 - x1);                                             // налуу
      return [x1, y1, PW, y1 + k * (PW - x1)];                                   // баруун ирмэг хүртэл
    }
    var alab = [];                                                               // тэнхлэгийн шошгоны дараалал
    var FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];                           // Фибоначчийн түвшин
    function drawObj(d, on) {                                                    // нэг зурлага зурна
      var w = on ? 2.5 : 1.6;                                                    // сонгосон бол зузаан
      if (d.type === "trend" && d.a && d.b) {                                    // тренд шугам
        var L = extLine(d.a, d.b); line(L[0], L[1], L[2], L[3], C.tr, w);        // сунгасан шугам
        handles([d.a, d.b], on, C.tr);                                           // бариул
      } else if (d.type === "hline") {                                           // хэвтээ шугам
        var y = Y(d.v); line(0, y, PW, y, C.hl, w, [6, 4]);                      // тасархай шугам
        alab.push([y, fmtV(d.v), C.hl]);                                         // тэнхлэг дээрх утга (таслалтын дараа зурна)
      } else if (d.type === "path" && d.pts) {                                   // ирээдүйн зам
        var P = [{ t: lastT, v: lastV }].concat(d.pts.filter(function (p) { return p.t > lastT; })); // суурьнаас эхэлнэ
        ctx.beginPath(); ctx.strokeStyle = C.fut; ctx.lineWidth = w + 0.6; ctx.setLineDash([]); // өнгө
        P.forEach(function (p, i) { if (i) ctx.lineTo(X(p.t), Y(p.v)); else ctx.moveTo(X(p.t), Y(p.v)); }); // хугарсан шугам
        ctx.stroke();                                                            // зурна
        handles(P.length > 13 ? [P[P.length - 1]] : P.slice(1), true, C.fut);    // цэгүүдийг харуулна (зурагнаас авсан олон цэгтэй бол зөвхөн төгсгөлийг)
        var e = P[P.length - 1]; if (P.length > 1) alab.push([Y(e.v), fmtV(e.v), C.fut]); // төгсгөлийн утга (тэнхлэг дээр)
      } else if (d.type === "fib" && d.a && d.b) {                               // Фибоначчи
        var xa = Math.min(X(d.a.t), X(d.b.t));                                   // зүүн ирмэг
        FIB.forEach(function (f) {                                               // түвшин бүр
          var v = d.b.v + (d.a.v - d.b.v) * f, y = Y(v);                         // утга
          line(xa, y, PW, y, C.acc, on ? 1.6 : 1, f === 0 || f === 1 ? [] : [3, 3]); // шугам
          ctx.fillStyle = C.acc; ctx.font = "11px 'Inter Variable',system-ui,sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "bottom"; // шошго
          ctx.fillText((f * 100).toFixed(1) + "% · " + fmtV(v), xa + 3, y - 1);  // хувь ба утга
        });
        line(X(d.a.t), Y(d.a.v), X(d.b.t), Y(d.b.v), C.acc, 1, [2, 3]);          // диагональ
        handles([d.a, d.b], on, C.acc);                                          // бариул
      } else if (d.type === "text") {                                            // тэмдэглэл
        ctx.font = (on ? "bold " : "") + "12px 'Inter Variable',system-ui,sans-serif"; ctx.fillStyle = C.ink; // фонт
        ctx.textAlign = "left"; ctx.textBaseline = "middle";                     // зэрэгцүүлэлт
        ctx.fillText("✎ " + d.s, X(d.t), Y(d.v));                                // текст
      }
    }
    function handles(P, on, col) {                                               // зурлагын цэг (бариул)
      if (!on) return;                                                           // сонгоогүй бол харуулахгүй
      P.forEach(function (p) {                                                   // цэг бүр
        ctx.beginPath(); ctx.arc(X(p.t), Y(p.v), 4.5, 0, 7);                     // тойрог
        ctx.fillStyle = C.card; ctx.fill(); ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.stroke(); // дүүргэлт, хүрээ
      });
    }
    function draw() {                                                            // бүх зургийг шинэчилнэ
      if (destroyed) return;                                                     // устгасан бол зогсоно
      resize(); colors(); autoY();                                               // хэмжээ, өнгө, масштаб
      ctx.fillStyle = C.card; ctx.fillRect(0, 0, W, H);                          // дэвсгэр
      var xf = X(lastT), xe = X(futEnd());                                       // ирээдүйн муж
      ctx.fillStyle = "rgba(245,158,11,.08)"; ctx.fillRect(xf, TOP, xe - xf, PH); // шаргал сүүдэр
      ctx.fillStyle = C.fut; ctx.font = "11px 'Inter Variable',system-ui,sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "top"; // шошгоны тохиргоо
      if (xe - xf > 50) ctx.fillText("ирээдүй →", Math.max(xf + 5, 4), TOP + 3); // «ирээдүй» гэсэн бичиг
      // Үнийн тор
      var st = nice(view.y1 - view.y0, Math.max(3, Math.round(PH / 55)));        // алхам
      ctx.font = "11px 'Inter Variable',system-ui,sans-serif"; ctx.textBaseline = "middle";                  // фонт
      for (var v = Math.ceil(view.y0 / st) * st; v <= view.y1; v += st) {        // түвшин бүр
        var y = Y(v); line(0, y, PW, y, C.line, 1);                              // хэвтээ тор
        ctx.fillStyle = C.mut; ctx.textAlign = "left"; ctx.fillText(fmtV(v), PW + 5, y); // утга
      }
      // Огнооны тор
      var span = (view.x1 - view.x0) / DAY, stepM = span > 3650 ? 24 : span > 1800 ? 12 : span > 900 ? 6 : span > 400 ? 3 : 1; // сарын алхам
      if (PW < 420 && stepM < 12) stepM *= 2;                                    // нарийн дэлгэцэд цөөн шошго
      var d0 = new Date(view.x0), tm = Date.UTC(d0.getUTCFullYear(), 0, 1);      // оны эхнээс эхэлнэ
      while (tm < view.x0) tm = addM(tm, stepM);                                 // харагдах эхлэл хүртэл
      ctx.textAlign = "center"; ctx.textBaseline = "top";                        // зэрэгцүүлэлт
      for (; tm <= view.x1; tm = addM(tm, stepM)) {                              // шошго бүр
        var x = X(tm); line(x, TOP, x, TOP + PH, C.line, 1);                     // босоо тор
        ctx.fillStyle = C.mut; ctx.fillText(stepM >= 12 ? String(new Date(tm).getUTCFullYear()) : fmtD(tm, true), x, TOP + PH + 5); // огноо
      }
      line(PW, TOP, PW, TOP + PH, C.line, 1); line(0, TOP + PH, PW, TOP + PH, C.line, 1); // тэнхлэгийн хил
      // Ханшийн шугам
      ctx.save(); ctx.beginPath(); ctx.rect(0, TOP, PW, PH); ctx.clip();         // зургийн талбайгаар таслана
      ctx.beginPath(); ctx.strokeStyle = C.ink; ctx.lineWidth = 1.4; var st0 = false; // шугамын тохиргоо
      for (var i = 0; i < D.length; i++) {                                       // цэг бүр
        if (D[i][0] < view.x0 && D[i + 1] && D[i + 1][0] < view.x0) continue;    // харагдахгүй зүүн цэгүүд
        var px = X(D[i][0]), py = Y(D[i][1]);                                    // пиксел
        if (st0) ctx.lineTo(px, py); else { ctx.moveTo(px, py); st0 = true; }    // шугам
        if (D[i][0] > view.x1) break;                                            // баруун талаас гарвал зогсоно
      }
      ctx.stroke();                                                              // зурна
      alab = [];                                                                 // шошгоны дарааллыг хоослоно
      drw.forEach(function (d, k) { drawObj(d, k === sel); });                   // хадгалсан зурлагууд
      if (draft) drawObj(draft, true);                                           // зурж буй зурлага
      ctx.beginPath(); ctx.arc(X(lastT), Y(lastV), 3.5, 0, 7); ctx.fillStyle = C.acc; ctx.fill(); // сүүлийн цэг
      line(X(lastT), Y(lastV), PW, Y(lastV), C.acc, 1, [2, 3]);                  // сүүлийн утгын тасархай шугам
      // Загалмай (crosshair)
      if (hover && hover.x < PW && hover.y > TOP && hover.y < TOP + PH) {        // зургийн талбай дотор бол
        line(hover.x, TOP, hover.x, TOP + PH, C.mut, 1, [3, 3]);                 // босоо
        line(0, hover.y, PW, hover.y, C.mut, 1, [3, 3]);                         // хэвтээ
      }
      ctx.restore();                                                             // таслалтыг буцаана
      alab.forEach(function (a) { label(PW + 1, a[0], a[1], a[2], onCol(a[2])); });  // зурлагын тэнхлэгийн шошго (R3: дэвсгэрийн гэрлээс хамааран бичгийн өнгө)
      label(PW + 1, Y(lastV), fmtV(lastV), C.acc, C.on);                         // сүүлийн утгын шошго (R3: --on-acc бичиг)
      if (hover && hover.x < PW && hover.y > TOP && hover.y < TOP + PH) {        // загалмайн шошго
        label(PW + 1, hover.y, fmtV(V(hover.y)), C.ink, C.card);                 // утга
        label(hover.x, TOP + PH + 11, fmtD(Tm(hover.x), MON), C.ink, C.card, "c"); // огноо
      }
      fin.style.display = draft && draft.type === "path" ? "block" : "none";     // зам дуусгах товч
    }

    // 3.10 Тайлбар (tooltip)
    function showTip(x, y) {                                                     // хулганы дэргэдэх тайлбар
      if (x >= PW || y < TOP || y > TOP + PH) { tip.style.display = "none"; return; } // талбайн гадна
      var t = Tm(x), s;                                                          // огноо
      if (t <= lastT) {                                                          // түүх
        var i = nearest(t);                                                      // ойр цэг
        s = "<b>" + fmtD(D[i][0], MON) + "</b> · " + curNm(cur) + " " + fmtV(D[i][1]);  // огноо, ханш (R44-2: валютын монгол нэр)
      } else {                                                                   // ирээдүй
        var f = valAt(t);                                                        // таамгийн утга
        s = "<b>" + fmtD(t, false) + "</b> · ирээдүй" + (f != null ? " · таамаг " + fmtV(f) + " (" + pct(f) + ")" : ""); // таамаг
      }
      s += "<br><span class='fxd-mut'>курсор: " + fmtV(V(y)) + "</span>";       // курсорын утга
      tip.innerHTML = s; tip.style.display = "block";                            // харуулна
      var tw = tip.offsetWidth;                                                  // өргөн
      tip.style.left = (x + 14 + tw > PW ? x - tw - 10 : x + 14) + "px";         // баруун ирмэгт хүрвэл зүүн тийш
      tip.style.top = Math.max(2, y - 40) + "px";                                // дээр нь
    }
    function pct(v) { var p = (v / lastV - 1) * 100; return (p >= 0 ? "+" : "") + p.toFixed(1) + "%"; } // суурьтай харьцуулсан хувь

    // 3.11 Цохилт (hit test)
    function hit(x, y) {                                                         // ямар зурлага дээр дарсан бэ
      var best = -1, bd = 9, hd = null;                                          // хамгийн ойр
      drw.forEach(function (d, k) {                                              // зурлага бүр
        var dist = 99, hh = null;                                                // зай, бариул
        if (d.a && d.b) {                                                        // 2 цэгтэй зурлага
          [["a", d.a], ["b", d.b]].forEach(function (q) { if (Math.hypot(X(q[1].t) - x, Y(q[1].v) - y) < 9) { hh = q[0]; dist = 0; } }); // бариул
          if (!hh && d.type === "trend") { var L = extLine(d.a, d.b); dist = segDist(x, y, L[0], L[1], L[2], L[3]); } // шугам
          if (!hh && d.type === "fib") FIB.forEach(function (f) { var yy = Y(d.b.v + (d.a.v - d.b.v) * f); if (x >= Math.min(X(d.a.t), X(d.b.t)) - 4) dist = Math.min(dist, Math.abs(yy - y)); }); // түвшингүүд
        } else if (d.type === "hline") dist = Math.abs(Y(d.v) - y);              // хэвтээ
        else if (d.type === "text") dist = (x >= X(d.t) - 4 && x <= X(d.t) + 14 + 7 * d.s.length && Math.abs(y - Y(d.v)) < 9) ? 0 : 99; // текстийн хүрээ
        else if (d.type === "path") {                                            // зам
          var P = [{ t: lastT, v: lastV }].concat(d.pts);                        // суурьтай
          P.forEach(function (p, i) {                                            // цэг ба хэрчим
            if (i && Math.hypot(X(p.t) - x, Y(p.v) - y) < 9) { hh = i - 1; dist = 0; } // цэг (бариул)
            if (i && hh == null) dist = Math.min(dist, segDist(x, y, X(P[i - 1].t), Y(P[i - 1].v), X(p.t), Y(p.v))); // хэрчим
          });
        }
        if (dist < bd) { bd = dist; best = k; hd = hh; }                         // ойрыг сонгоно
      });
      return best < 0 ? null : { k: best, h: hd };                               // үр дүн
    }

    // 3.12 Зурлага эхлүүлэх/дуусгах
    function commitDraft() {                                                     // дуусаагүй зурлагыг хадгална
      var d = draft; draft = null; fin.style.display = "none";                   // цэвэрлэнэ
      if (!d) return;                                                            // байхгүй
      if (d.type === "path") {                                                   // зам
        if (d.pts.length) add(d); else draw();                                   // цэггүй бол хаяна
        setTool("cursor");                                                       // курсор руу буцна
      } else if (d.b && (d.a.t !== d.b.t || d.a.v !== d.b.v)) add(d);            // 2 цэг өөр бол нэмнэ
      else draw();                                                               // үгүй бол хаяна
    }
    function pathPoint(p) {                                                      // замд цэг нэмнэ
      if (p.t <= lastT) { flash("Ирээдүйн замын цэгийг шаргал «ирээдүй» хэсэгт дарна уу"); return; } // түүх дээр болохгүй
      if (p.t > futEnd() + 31 * DAY) { flash("18 сараас цааш таамаг хийхгүй"); return; } // хэт хол
      if (!draft) draft = { type: "path", pts: [] };                             // шинэ зам
      var L = draft.pts[draft.pts.length - 1];                                   // өмнөх цэг
      if (L && Math.abs(X(p.t) - X(L.t)) < 4) return;                           // 2 дарахын давхар цэгийг үл тооно
      if (L && p.t <= L.t) { flash("Цэгүүдийг зүүнээс баруун тийш дарааллаар дарна"); return; } // хугацаа өсөх ёстой
      draft.pts.push(p); draw();                                                 // нэмнэ
    }
    function openText(x, y) {                                                    // тэмдэглэл бичих талбар нээнэ
      txtAt = snap(x, y);                                                        // байрлал
      txt.style.left = Math.min(x, W - 170) + "px"; txt.style.top = Math.max(0, y - 12) + "px"; // байрлуулна
      txt.value = ""; txt.style.display = "block"; setTimeout(function () { txt.focus(); }, 0); // харуулна
    }
    function closeText(ok) {                                                     // тэмдэглэл хадгална/цуцална
      if (txt.style.display === "none") return;                                  // нээгдээгүй
      var s = txt.value.trim(); txt.style.display = "none";                      // утга
      if (ok && s && txtAt) add({ type: "text", t: txtAt.t, v: txtAt.v, s: s.slice(0, 80) }); // нэмнэ
      txtAt = null; setTool("cursor");                                           // курсор руу
    }
    txt.addEventListener("keydown", function (e) {                               // Enter/Esc
      if (e.key === "Enter") closeText(true);                                    // хадгална
      if (e.key === "Escape") closeText(false);                                  // цуцална
      e.stopPropagation();                                                       // бусад товчлолд нөлөөлөхгүй
    });
    txt.addEventListener("blur", function () { closeText(true); });             // гадна дарвал хадгална
    fin.addEventListener("click", function (e) { e.stopPropagation(); commitDraft(); }); // зам дуусгах

    // 3.13 Хулгана/хуруу (Pointer events)
    function loc(e) { var r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; } // локал координат
    cv.addEventListener("pointerdown", function (e) {
      var p = loc(e); ptrs[e.pointerId] = p;                                     // хуруу бүрийг бүртгэнэ
      try { cv.setPointerCapture(e.pointerId); } catch (er) { /* алгасна */ }    // гадагш гарсан ч дагана
      if (Object.keys(ptrs).length === 2) {                                      // 2 хуруу = томруулах
        var q = Object.keys(ptrs).map(function (k) { return ptrs[k]; });         // 2 цэг
        pinch = { d: Math.abs(q[0].x - q[1].x) || 1, x0: view.x0, x1: view.x1, cx: (q[0].x + q[1].x) / 2 }; // эхлэл
        drag = null; return;                                                     // бусад чирэлтийг цуцална
      }
      e.preventDefault();                                                        // хуудсыг гүйлгэхгүй
      if (p.x > PW) { drag = { m: "axis", y: p.y, y0: view.y0, y1: view.y1 }; return; } // үнийн тэнхлэг чирэх
      var s = snap(p.x, p.y);                                                    // наалттай цэг
      if (tool === "cursor") {                                                   // курсор
        var h = hit(p.x, p.y);                                                   // юу дээр дарсан
        if (h) {                                                                 // зурлага дээр
          sel = h.k; snapshot();                                                 // сонгоно (зөөхөөс өмнө түүх)
          drag = { m: "obj", h: h.h, p0: s, orig: JSON.parse(JSON.stringify(drw[h.k])), moved: false }; // зөөх
        } else { sel = -1; drag = { m: "pan", x: p.x, x0: view.x0, x1: view.x1, moved: false }; } // гүйлгэх
        draw(); return;                                                          // зурна
      }
      if (tool === "trend" || tool === "fib") {                                  // 2 цэгтэй хэрэгсэл
        if (draft && draft.wait) { draft.b = s; drag = { m: "draw2" }; }         // 2-р дарах
        else { draft = { type: tool, a: s, b: s }; drag = { m: "draw", x: p.x, y: p.y }; } // 1-р цэг
        draw(); return;                                                          // зурна
      }
      drag = { m: "tap", x: p.x, y: p.y, x0: view.x0, x1: view.x1, moved: false }; // бусад: дарах эсвэл гүйлгэх
    });
    cv.addEventListener("pointermove", function (e) {
      var p = loc(e);                                                            // координат
      if (ptrs[e.pointerId]) ptrs[e.pointerId] = p;                              // хурууны байрлал шинэчилнэ
      if (pinch && Object.keys(ptrs).length === 2) {                             // 2 хуруугаар томруулах
        var q = Object.keys(ptrs).map(function (k) { return ptrs[k]; });         // 2 цэг
        var f = pinch.d / (Math.abs(q[0].x - q[1].x) || 1);                      // харьцаа
        view.x0 = pinch.x0; view.x1 = pinch.x1; zoomX(pinch.cx, f); draw(); return; // томруулна
      }
      hover = p;                                                                 // загалмай
      if (drag) {                                                                // чирж байна
        if (drag.m === "pan" || (drag.m === "tap" && (drag.moved || Math.hypot(p.x - drag.x, p.y - (drag.y || p.y)) > 8))) { // гүйлгэх
          if (drag.m === "tap") { drag.moved = true; }                           // дарах биш чирэлт болсон
          var dt = (p.x - (drag.x)) / PW * (drag.x1 - drag.x0);                  // хугацааны шилжилт
          view.x0 = drag.x0 - dt; view.x1 = drag.x1 - dt; clampX(); drag.moved = true; // шилжүүлнэ
        } else if (drag.m === "axis") {                                          // босоо масштаб
          var k = Math.exp((p.y - drag.y) / 120), mid = (drag.y0 + drag.y1) / 2; // доош = томруулах
          view.auto = false; view.y0 = mid - (mid - drag.y0) * k; view.y1 = mid + (drag.y1 - mid) * k; // шинэ муж
        } else if (drag.m === "obj") {                                           // зурлага зөөх
          var s = snap(p.x, p.y), o = drag.orig, d = drw[sel];                   // шинэ байрлал
          var dT = s.t - drag.p0.t, dV = V(p.y) - V(Y(drag.p0.v));                // шилжилт
          drag.moved = true;                                                     // зөөгдсөн
          if (drag.h === "a" || drag.h === "b") d[drag.h] = s;                   // нэг цэгийг зөөнө
          else if (typeof drag.h === "number") { d.pts[drag.h] = { t: Math.max(lastT + DAY, s.t), v: V(p.y) }; d.pts.sort(function (u, w) { return u.t - w.t; }); } // замын цэг
          else if (d.type === "hline") d.v = o.v + dV;                           // хэвтээ шугам
          else if (d.type === "text") { d.t = o.t + dT; d.v = o.v + dV; }        // тэмдэглэл
          else if (d.a) { d.a = { t: o.a.t + dT, v: o.a.v + dV }; d.b = { t: o.b.t + dT, v: o.b.v + dV }; } // бүтэн шугам
          else if (d.pts) d.pts = o.pts.map(function (q) { return { t: q.t, v: q.v + dV }; }); // замыг босоо зөөнө
        } else if (drag.m === "draw" || drag.m === "draw2") draft.b = snap(p.x, p.y); // 2-р цэгийг дагана
      } else if (draft && draft.wait) draft.b = snap(p.x, p.y);                  // 2 дарах горимд дагана
      draw(); showTip(p.x, p.y);                                                 // зурж, тайлбар харуулна
    });
    function up(e) {
      var p = loc(e); delete ptrs[e.pointerId];                                  // хурууг хасна
      if (pinch) { if (Object.keys(ptrs).length < 2) pinch = null; drag = null; return; } // томруулалт дууслаа
      var d = drag; drag = null;                                                 // чирэлт дууслаа
      if (!d) return;                                                            // юу ч биш
      if (d.m === "obj") {                                                       // зурлага зөөсөн
        if (!d.moved) hist.pop();                                                // зөөгөөгүй бол түүхийг буцаана
        else { save(); emit(); }                                                 // хадгалж, таамаг шинэчилнэ
      } else if (d.m === "draw") {                                               // 1-р цэгээс чирсэн
        if (Math.hypot(p.x - d.x, p.y - d.y) > 8) { commitDraft(); setTool("cursor"); } // чирсэн бол дуусгаад курсор руу
        else draft.wait = true;                                                  // үгүй бол 2-р дарахыг хүлээнэ
      } else if (d.m === "draw2") { delete draft.wait; commitDraft(); setTool("cursor"); } // 2-р цэг
      else if (d.m === "tap" && !d.moved && e.type === "pointerup") {            // жинхэнэ дарах
        var s = snap(p.x, p.y);                                                  // цэг
        if (tool === "hline") { add({ type: "hline", v: s.v }); setTool("cursor"); } // хэвтээ шугам
        else if (tool === "path") pathPoint(s);                                  // замын цэг
        else if (tool === "text") openText(p.x, p.y);                            // тэмдэглэл
      }
      if (d.m === "draw" && draft && !draft.wait) setTool("cursor");             // чирж зурсны дараа курсор
      draw();                                                                    // зурна
    }
    cv.addEventListener("pointerup", up);                                        // хуруу/товч суллах
    cv.addEventListener("pointercancel", up);                                    // цуцлагдах
    cv.addEventListener("pointerleave", function () { hover = null; tip.style.display = "none"; draw(); }); // гарахад загалмай нуух
    cv.addEventListener("dblclick", function (e) {                               // 2 дарах
      var p = loc(e);                                                            // координат
      if (p.x > PW) { view.auto = true; draw(); return; }                        // тэнхлэг дээр → автомат масштаб
      if (draft && draft.type === "path") commitDraft();                         // 2 дарвал зам дуусна
    });
    cv.addEventListener("wheel", function (e) {                                  // хулганы дугуй
      e.preventDefault();                                                        // хуудсыг гүйлгэхгүй
      var p = loc(e);                                                            // координат
      zoomX(Math.min(p.x, PW), Math.pow(1.0015, e.deltaY));                      // томруулна/жижигрүүлнэ
      draw();                                                                    // зурна
    }, { passive: false });
    function onKey(e) {                                                          // гарын товчлол
      if (!box.isConnected || !box.offsetParent || /INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "")) return; // бичиж байхад алгасна
      if (e.key === "Enter" && draft) commitDraft();                             // Enter = дуусгах
      else if (e.key === "Escape") { draft = null; setTool("cursor"); }          // Esc = цуцлах
      else if ((e.key === "Delete" || e.key === "Backspace") && sel >= 0) { e.preventDefault(); delSel(); } // устгах
      else if ((e.ctrlKey || e.metaKey) && e.key === "z") { e.preventDefault(); undo(); } // Ctrl+Z = буцаах
    }
    document.addEventListener("keydown", onKey);                                 // товчлол сонсоно

    // 3.14 Таамаг гаргах
    function source() {                                                          // аль зурлагаас таамаг авах вэ
      var path = null, trend = null;                                             // зам, тренд
      drw.forEach(function (d, k) {                                              // хамгийн сүүлийнхийг авна
        if (d.type === "path" && d.pts.some(function (p) { return p.t > lastT; })) path = d; // ирээдүйд цэгтэй зам
        if (d.type === "trend" && d.a.t !== d.b.t) trend = (sel === k ? d : (trend && trend === drw[sel] ? trend : d)); // сонгосон тренд давуу
      });
      if (path) {                                                                // 1-р сонголт: ирээдүйн зам
        var P = [[lastT, lastV]].concat(path.pts.filter(function (p) { return p.t > lastT; }).map(function (p) { return [p.t, p.v]; })); // суурьтай цэгүүд
        return { src: "path", end: P[P.length - 1][0], f: function (t) {         // шугаман интерполяц
          for (var i = 1; i < P.length; i++) if (t <= P[i][0]) return P[i - 1][1] + (P[i][1] - P[i - 1][1]) * (t - P[i - 1][0]) / (P[i][0] - P[i - 1][0]); // хэрчим дотор
          var a = P[P.length - 2], b = P[P.length - 1];                          // сүүлийн хэрчим
          return b[1] + (b[1] - a[1]) * (t - b[0]) / (b[0] - a[0]);              // цааш нь сүүлийн хурдаар сунгана
        } };
      }
      if (trend) {                                                               // 2-р сонголт: тренд шугам
        var a = trend.a.t < trend.b.t ? trend.a : trend.b, b = a === trend.a ? trend.b : trend.a; // зүүн, баруун цэг
        return { src: "trend", end: Infinity, f: function (t) { return a.v + (b.v - a.v) * (t - a.t) / (b.t - a.t); } }; // шулуун
      }
      return null;                                                               // таамаг алга
    }
    function valAt(t) { var s = source(); return s ? s.f(t) : null; }            // тухайн огнооны таамаг
    function compute() {                                                         // таамгийн үр дүн
      var s = source();                                                          // эх
      if (!s) return null;                                                       // зурлага алга
      var r = { cur: cur, base: r2(lastV), baseDate: iso(lastT), src: s.src, ext: [], path: [] }; // үндсэн талбар
      HZ.forEach(function (n) {                                                  // +1, +3, +6, +12 сар
        var t = addM(lastT, n), v = s.f(t);                                      // утга
        r["h" + n] = r2(v); r["pct" + n] = r2((v / lastV - 1) * 100);           // утга ба хувь
        if (t > s.end + DAY) r.ext.push("h" + n);                                // замын төгсгөлөөс цааш сунгасан
      });
      var nM = s.src === "path" ? clamp(Math.ceil((s.end - lastT) / (30.44 * DAY)), 12, FUT_M) : 12; // сарын тоо
      for (var n = 0; n <= nM; n++) { var t = addM(lastT, n); r.path.push([iso(t), r2(s.f(t))]); } // сар бүрийн зам
      var hmax = 12;                                                             // үндсэн хугацаа = 12 сар
      if (r.ext.indexOf("h12") >= 0) HZ.forEach(function (n) { if (r.ext.indexOf("h" + n) < 0) hmax = n; }); // зам богино бол зурсан хамгийн хол хугацаа
      if (r.ext.length === HZ.length) hmax = 12;                                 // бүгд сунгасан бол 12 сар хэвээр
      r.pct = r["pct" + hmax]; r.value = r["h" + hmax]; r.date = iso(addM(lastT, hmax)).slice(0, 7); r.horizon = hmax; // хураангуй: хувь, утга, сар
      return r;                                                                  // буцаана
    }
    var SRCN = { path: "ирээдүйн замаас", trend: "чиг шугамаас" };               // эх сурвалжийн нэр (R44-2: «тренд» → «чиг шугам», загварын шошготой ижил)
    function curNm(c) { return { USD: "ам.доллар", CNY: "юань", RUB: "рубль", EUR: "евро" }[c] || c; }   // R44-2: валютын кодын монгол нэр (загварын FXC-тэй ижил; hoist-д найдвартай), мэдэгдэхгүй код бол кодоороо
    var BNOTE = opts.baseNote ? String(opts.baseNote).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }) : ""; // R18-1: суурь ханшийн хүчинтэй хугацааны тайлбар (HTML-ээс хамгаалсан)
    var BSET = opts.baseSet || null;                                             // албан ханшийн тогтоосон огноо {cur, v, txt}
    function baseWhen() {                                                        // суурийн огнооны бичвэр
      var ok = BSET && BSET.txt && BSET.cur === cur && Math.abs(lastV - BSET.v) < 0.005; // суурь нь албан ханш мөн эсэх
      return ok ? String(BSET.txt).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }) : fmtD(lastT, MON); // тогтоосон огноо, эс бол сүүлийн цэг
    }
    function emit() {                                                            // самбар шинэчилж, onForecast дуудна
      var r = compute(); lastRes = r;                                            // тооцоолно
      store("fxdraw:fc:" + cur, r);                                              // сайтын бусад хэсэгт зориулж хадгална
      if (!r) {                                                                  // таамаг алга
        panel.innerHTML = "<div class='fxd-c' style='grid-column:1/-1'><span class='fxd-mut'>Таамаг гаргахын тулд «〰 Ирээдүйн зам» зурна уу (эсвэл «╱ Чиг шугам»). Суурь ханш: " + curNm(cur) + " " + fmtV(lastV) + " (" + baseWhen() + ")" + (BNOTE ? " · " + BNOTE : "") + "</span></div>"; // заавар (+ хүчинтэй хугацааны тайлбар); R44-2: монгол үг («Суурь ханш: ам.доллар …» — 28.fxbase-ийн «ханш» түлхүүр үг)
      } else {                                                                   // таамагтай
        var h = "<div class='fxd-c'><span class='fxd-mut'>Суурь ханш (" + curNm(cur) + ") · " + baseWhen() + "</span><b>" + fmtV(r.base) + "</b><span class='fxd-mut'>" + SRCN[r.src] + (BNOTE ? " · " + BNOTE : "") + "</span></div>"; // суурь (+ хүчинтэй хугацааны тайлбар); R44-2: валютын монгол нэр
        HZ.forEach(function (n) {                                                // хугацаа бүр
          var p = r["pct" + n], ex = r.ext.indexOf("h" + n) >= 0;                // хувь, сунгасан эсэх
          h += "<div class='fxd-c' data-h='" + n + "'><span class='fxd-mut'>+" + n + " сар" + (ex ? " *" : "") + "</span><b>" + fmtV(r["h" + n]) + "</b><span class='" + (p >= 0 ? "fxd-up" : "fxd-dn") + "'>" + (p >= 0 ? "▲ +" : "▼ ") + p.toFixed(1) + "%</span></div>"; // карт
        });
        if (r.ext.length) h += "<div class='fxd-mut' style='grid-column:1/-1'>* зам эрт дууссан тул сүүлийн хэрчмийн хурдаар сунгав.</div>"; // тайлбар
        panel.innerHTML = h;                                                     // самбар
      }
      if (typeof opts.onForecast === "function") { try { opts.onForecast(r); } catch (e) { console.warn(e); } } // гадны функц
    }

    // ───────────── 4. Зургаас таамаг (скриншот/snip) ─────────────
    var ov = null;                                                               // давхар цонх
    function openShot(file) {                                                    // цонх нээнэ
      if (ov) { if (file) loadImg(file); return; }                               // аль хэдийн нээлттэй
      ov = el("div", "fxd-ov");                                                  // бүрхүүл
      var bx = el("div", "fxd-box");                                             // цонх
      ov.appendChild(bx); box.appendChild(ov);                                   // залгана
      bx.innerHTML = "<h3>📷 Зургаас таамаг — " + curNm(cur) + "</h3>" +   // R44-2: валютын монгол нэр
        "<div class='fxd-row'><input type='file' accept='image/*' data-k='file'> <span class='fxd-mut'>эсвэл Ctrl+V-ээр дэлгэцийн зургаа буулгана. Зураг зөвхөн таны төхөөрөмж дээр боловсруулагдана, хаашаа ч илгээгдэхгүй.</span></div>" +
        "<div class='fxd-step' data-k='step'></div>" +
        "<div class='fxd-row' data-k='inp' style='display:none'><span data-k='inl'></span><input data-k='val' inputmode='decimal' style='width:120px'><input data-k='date' type='date' style='display:none'><button type='button' data-k='ok'>Дараах ➜</button></div>" +
        "<div class='fxd-row' data-k='trc' style='display:none'><button type='button' data-k='mclick'>👆 Цэг дарж зурах</button><button type='button' data-k='mcolor'>🎨 Өнгөөр автомат мөрдөх</button><label>Өнгөний зөрүү <input type='range' min='10' max='160' value='70' data-k='tol'></label><button type='button' data-k='pop'>↶ Сүүлийн цэг</button><button type='button' data-k='clr'>Цэгүүдийг арилгах</button><label><input type='checkbox' data-k='anc'> Суурь ханштай тааруулах</label></div>" +
        "<div class='fxd-imgw'><canvas data-k='cv'></canvas></div>" +
        "<div class='fxd-row'><button type='button' data-k='add' style='background:var(--acc,#2563eb);color:var(--on-acc,#fff);border:0'>✓ Графикт нэмэх</button><button type='button' data-k='restart'>⟲ Дахин эхлэх</button><button type='button' data-k='close'>✕ Хаах</button><span data-k='msg' class='fxd-mut'></span></div>"; // цонхны бүтэц
      var q = function (k) { return bx.querySelector("[data-k='" + k + "']"); }; // элемент хайх
      var icv = q("cv"), ic = icv.getContext("2d");                              // зургийн canvas
      var S = { img: null, step: "img", p: [], d: [], pts: [], mode: "click", pend: null, data: null }; // цонхны төлөв
      var STEPS = {                                                              // алхам бүрийн заавар
        img: "1️⃣ Өөр график дээр зурсан таамгийнхаа дэлгэцийн зургийг оруулна (файл сонгох эсвэл Ctrl+V).",   // R3: брэндийн нэргүй ерөнхий үг
        p1: "2️⃣ Зургийн <b>үнийн тэнхлэг</b> дээрх нэг тоон шошгон дээр дарна (жишээ нь 3,500) → утгыг бичнэ.",
        p2: "3️⃣ Үнийн тэнхлэгийн <b>өөр</b> (хол зайтай) тоон шошгон дээр дарна (жишээ нь 3,700) → утгыг бичнэ.",
        d1: "4️⃣ Зургийн <b>огнооны тэнхлэг</b> дээрх нэг огноон дээр дарна → огноог сонгоно.",
        d2: "5️⃣ Огнооны тэнхлэгийн <b>өөр</b> (хол зайтай) огноон дээр дарна → огноог сонгоно.",
        line: "6️⃣ Таамгийн шугамаа зааж өгнө: <b>👆</b> шугамын дагуу зүүнээс баруун тийш цэгүүд дарна, эсвэл <b>🎨</b> горимд шугамын өнгөн дээр нэг дарахад автоматаар мөрдөнө. Дараа нь «✓ Графикт нэмэх»."
      };
      function setStep(s) {                                                      // алхам солино
        S.step = s; q("step").innerHTML = STEPS[s];                              // заавар
        q("inp").style.display = "none"; q("trc").style.display = s === "line" ? "flex" : "none"; // оролтын мөр
        q("mclick").classList.toggle("on", S.mode === "click"); q("mcolor").classList.toggle("on", S.mode === "color"); // горимын товч
        paint();                                                                 // зурна
      }
      function loadImg(f) {                                                      // зургийг ачаална
        var u = URL.createObjectURL(f), im = new Image();                        // локал холбоос
        im.onload = function () {                                                // ачаалагдсаны дараа
          S.img = im; icv.width = im.naturalWidth; icv.height = im.naturalHeight; // жинхэнэ хэмжээ
          icv.style.width = Math.min(im.naturalWidth, bx.clientWidth - 24) + "px"; // цонхонд багтаана
          var oc = document.createElement("canvas"); oc.width = im.naturalWidth; oc.height = im.naturalHeight; // пиксел унших canvas
          var o = oc.getContext("2d"); o.drawImage(im, 0, 0);                    // зургийг буулгана
          try { S.data = o.getImageData(0, 0, oc.width, oc.height); } catch (e) { S.data = null; } // пикселийн өгөгдөл
          S.p = []; S.d = []; S.pts = []; setStep("p1"); URL.revokeObjectURL(u); // эхний алхам
        };
        im.src = u;                                                              // ачаална
      }
      function paint() {                                                         // зургийн цонхыг зурна
        if (!S.img) { icv.width = 10; icv.height = 10; return; }                 // зураггүй
        ic.drawImage(S.img, 0, 0);                                               // зураг
        var lw = Math.max(1, icv.width / (icv.clientWidth || icv.width)) * 1.5;  // харагдах зузаан
        ic.lineWidth = lw; ic.font = Math.round(12 * lw / 1.5) + "px 'Inter Variable',system-ui,sans-serif";  // фонт
        S.p.forEach(function (p) { ic.strokeStyle = "#2563eb"; ic.beginPath(); ic.moveTo(0, p.y); ic.lineTo(icv.width, p.y); ic.stroke(); ic.fillStyle = "#2563eb"; ic.fillText(fmtV(p.v), 4, p.y - 4); }); // үнийн лавлах шугам
        S.d.forEach(function (d) { ic.strokeStyle = "#10b981"; ic.beginPath(); ic.moveTo(d.x, 0); ic.lineTo(d.x, icv.height); ic.stroke(); ic.fillStyle = "#10b981"; ic.fillText(fmtD(d.t), d.x + 4, 14 * lw); }); // огнооны лавлах шугам
        ic.fillStyle = "#ef4444";                                                // замын цэгийн өнгө
        S.pts.forEach(function (p) { ic.beginPath(); ic.arc(p[0], p[1], 2.5 * lw, 0, 7); ic.fill(); }); // замын цэгүүд
        if (S.pend) { ic.strokeStyle = "#f59e0b"; ic.beginPath(); ic.arc(S.pend.x, S.pend.y, 6 * lw, 0, 7); ic.stroke(); } // сонгож буй цэг
      }
      function ask(lbl, isDate) {                                                // утга асуух мөр
        q("inp").style.display = "flex"; q("inl").textContent = lbl;             // харуулна
        q("val").style.display = isDate ? "none" : ""; q("date").style.display = isDate ? "" : "none"; // тоо эсвэл огноо
        var f = isDate ? q("date") : q("val"); f.value = ""; setTimeout(function () { f.focus(); }, 0); // хоослоод анхаарал
      }
      function okInput() {                                                       // утгыг батлана
        if (!S.pend) return;                                                     // цэг сонгоогүй
        if (S.step === "p1" || S.step === "p2") {                                // үнэ
          var v = parseFloat(q("val").value.replace(/[,\s]/g, ""));              // таслалгүй тоо
          if (!isFinite(v)) { msg("Тоо бичнэ үү"); return; }                     // буруу
          if (S.step === "p2" && (Math.abs(S.pend.y - S.p[0].y) < 10 || v === S.p[0].v)) { msg("2 дахь цэг эхнийхээс өөр байх ёстой"); return; } // ижил бол болохгүй
          S.p.push({ y: S.pend.y, v: v }); S.pend = null; setStep(S.step === "p1" ? "p2" : "d1"); // дараагийн алхам
        } else {                                                                 // огноо
          var ds = q("date").value; if (!ds) { msg("Огноо сонгоно уу"); return; } // хоосон
          var t = parseT(ds);                                                    // огноо → тоо
          if (S.step === "d2" && (Math.abs(S.pend.x - S.d[0].x) < 10 || t === S.d[0].t)) { msg("2 дахь огноо эхнийхээс өөр байх ёстой"); return; } // ижил бол болохгүй
          S.d.push({ x: S.pend.x, t: t }); S.pend = null; setStep(S.step === "d1" ? "d2" : "line"); // дараагийн алхам
        }
        msg(""); paint();                                                        // мэдэгдэл арилгаж зурна
      }
      function msg(s) { q("msg").textContent = s; }                              // мэдэгдэл
      function px2(x, y) {                                                       // зургийн пиксел → (огноо, утга)
        var a = S.p[0], b = S.p[1], c = S.d[0], d = S.d[1];                      // 2+2 лавлах цэг
        return { t: c.t + (x - c.x) * (d.t - c.t) / (d.x - c.x), v: a.v + (y - a.y) * (b.v - a.v) / (b.y - a.y) }; // шугаман хувиргалт
      }
      function trace(sx, sy) {                                                   // өнгөөр шугам мөрдөх
        if (!S.data) { msg("Зургийн пикселийг уншиж чадсангүй — цэг дарж зурна уу"); return; } // хамгаалалт
        var w = S.data.width, h = S.data.height, px = S.data.data;               // пикселүүд
        var rad = Math.max(4, Math.round(8 * w / (icv.clientWidth || w))), mr = 0, mg = 0, mb = 0, cnt = 0; // хуруугаар дарахад алдаа гардаг тул ойр орчныг хайна
        for (var yy = Math.max(0, sy - rad); yy <= Math.min(h - 1, sy + rad); yy++) for (var xx = Math.max(0, sx - rad); xx <= Math.min(w - 1, sx + rad); xx++) { var j = (yy * w + xx) * 4; mr += px[j]; mg += px[j + 1]; mb += px[j + 2]; cnt++; } // орчны дундаж өнгө (ихэвчлэн дэвсгэр)
        mr /= cnt; mg /= cnt; mb /= cnt;                                         // дундаж
        var bestD = -1, bx0 = sx, by0 = sy;                                      // дэвсгэрээс хамгийн ялгаатай пиксел
        for (yy = Math.max(0, sy - rad); yy <= Math.min(h - 1, sy + rad); yy++) for (xx = Math.max(0, sx - rad); xx <= Math.min(w - 1, sx + rad); xx++) { var k2 = (yy * w + xx) * 4, dd2 = Math.pow(px[k2] - mr, 2) + Math.pow(px[k2 + 1] - mg, 2) + Math.pow(px[k2 + 2] - mb, 2) - (Math.abs(xx - sx) + Math.abs(yy - sy)) * 20; if (dd2 > bestD) { bestD = dd2; bx0 = xx; by0 = yy; } } // шугамын пиксел
        sx = bx0; sy = by0;                                                      // шугам дээрх цэг рүү шилжинэ
        var i0 = (sy * w + sx) * 4, R = px[i0], G = px[i0 + 1], B = px[i0 + 2];  // сонгосон өнгө
        var tol = +q("tol").value, tol2 = tol * tol;                             // зөрүүний босго
        function m(x, y) { var i = (y * w + x) * 4, dr = px[i] - R, dg = px[i + 1] - G, db = px[i + 2] - B; return dr * dr + dg * dg + db * db <= tol2; } // өнгө таарах уу
        var out = [], prev = sy, gap = 0;                                        // үр дүн, өмнөх y
        for (var x = sx; x < w; x++) {                                           // багана бүр (баруун тийш)
          var best = null, bd = 1e9, y = 0;                                      // хамгийн ойр бүлэг
          while (y < h) {                                                        // баганын дагуу
            if (!m(x, y)) { y++; continue; }                                     // таарахгүй пиксел
            var y0 = y; while (y < h && m(x, y)) y++;                            // таарсан бүлэг
            var cy = (y0 + y - 1) / 2, dd = Math.abs(cy - prev);                 // бүлгийн төв
            if (dd < bd) { bd = dd; best = cy; }                                 // ойрыг сонгоно
          }
          if (best != null && bd <= 25 + gap * 3) { out.push([x, best]); prev = best; gap = 0; } // үргэлжилсэн шугам
          else if (++gap > 40) break;                                            // 40 багана тасарвал зогсоно
        }
        if (out.length < 3) { msg("Шугам олдсонгүй — өнгөний зөрүүг ихэсгэж, шугам дээр яг дарна уу"); return; } // олдсонгүй
        var step = Math.max(1, Math.floor(out.length / 60));                     // 60 орчим цэг үлдээнэ
        S.pts = out.filter(function (p, i) { return i % step === 0 || i === out.length - 1; }); // нягтралыг бууруулна
        msg("Мөрдсөн цэг: " + S.pts.length); paint();                            // мэдэгдэл
      }
      function addToChart() {                                                    // графикт ирээдүйн зам болгон нэмнэ
        if (S.p.length < 2 || S.d.length < 2) { msg("Эхлээд 2 үнэ, 2 огноогоор тааруулна уу"); return; } // тааруулаагүй
        var P = S.pts.slice().sort(function (a, b) { return a[0] - b[0]; }).map(function (p) { return px2(p[0], p[1]); }); // хувиргана
        if (q("anc").checked && P.length) {                                      // суурьтай тааруулах
          var k = 0; while (k < P.length - 1 && P[k + 1].t <= lastT) k++;        // суурийн огнооны ойролцоо цэг
          var sh = lastV - P[k].v; P = P.map(function (p) { return { t: p.t, v: p.v + sh }; }); // босоо шилжүүлнэ
        }
        var F = [], lt = lastT;                                                  // ирээдүйн цэгүүд
        P.forEach(function (p) { if (p.t > lt + DAY / 2 && p.t <= futEnd() + 31 * DAY) { F.push({ t: Math.round(p.t / DAY) * DAY, v: p.v }); lt = p.t; } }); // ирээдүйд, өсөх дарааллаар
        if (!F.length) { msg("Ирээдүйд (" + fmtD(lastT) + "-аас хойш) цэг алга — огноогоо шалгана уу"); return; } // ирээдүйд цэг алга
        if (F.length > 40) { var st = F.length / 40; F = F.filter(function (p, i) { return Math.floor(i % st) === 0 || i === F.length - 1; }); } // 40 орчим цэг
        add({ type: "path", pts: F, from: "image" }); closeShot();               // нэмээд хаана
      }
      icv.addEventListener("click", function (e) {                               // зураг дээр дарах
        if (!S.img) return;                                                      // зураггүй
        var r = icv.getBoundingClientRect(), x = Math.round((e.clientX - r.left) * icv.width / r.width), y = Math.round((e.clientY - r.top) * icv.height / r.height); // зургийн пиксел
        if (S.step === "p1" || S.step === "p2") { S.pend = { x: x, y: y }; ask(S.step === "p1" ? "1-р үнэ:" : "2-р үнэ:", false); } // үнэ асууна
        else if (S.step === "d1" || S.step === "d2") { S.pend = { x: x, y: y }; ask(S.step === "d1" ? "1-р огноо:" : "2-р огноо:", true); } // огноо асууна
        else if (S.step === "line") {                                            // шугам
          if (S.mode === "color") trace(x, y);                                   // өнгөөр мөрдөнө
          else { S.pts.push([x, y]); msg("Цэг: " + S.pts.length); }              // цэг нэмнэ
        }
        paint();                                                                 // зурна
      });
      q("file").addEventListener("change", function () { if (this.files[0]) loadImg(this.files[0]); }); // файл сонгох
      q("ok").onclick = okInput;                                                 // батлах товч
      q("val").addEventListener("keydown", function (e) { if (e.key === "Enter") okInput(); }); // Enter
      q("date").addEventListener("keydown", function (e) { if (e.key === "Enter") okInput(); }); // Enter
      q("mclick").onclick = function () { S.mode = "click"; setStep("line"); };  // цэг горим
      q("mcolor").onclick = function () { S.mode = "color"; setStep("line"); msg("Шугамын өнгөн дээр яг дарна уу"); }; // өнгө горим
      q("pop").onclick = function () { S.pts.pop(); paint(); };                  // сүүлийн цэг хасах
      q("clr").onclick = function () { S.pts = []; paint(); };                   // цэг арилгах
      q("add").onclick = addToChart;                                             // графикт нэмэх
      q("restart").onclick = function () { S.p = []; S.d = []; S.pts = []; S.pend = null; setStep(S.img ? "p1" : "img"); }; // дахин эхлэх
      q("close").onclick = closeShot;                                            // хаах
      ov.addEventListener("click", function (e) { if (e.target === ov) closeShot(); }); // гадна дарвал хаана
      ov._load = loadImg;                                                        // буулгах үед ашиглана
      setStep("img");                                                            // эхний алхам
      if (file) loadImg(file);                                                   // файлтай нээсэн бол ачаална
    }
    function closeShot() { if (ov) { ov.remove(); ov = null; } }                 // цонх хаах
    function onPaste(e) {                                                        // Ctrl+V зураг
      if (!box.isConnected || !box.offsetParent && !ov) return;                  // харагдахгүй байвал алгасна
      var it = [].slice.call((e.clipboardData || {}).items || []).filter(function (i) { return i.type.indexOf("image") === 0; })[0]; // зураг
      if (!it) return;                                                           // зураг биш
      e.preventDefault(); openShot(it.getAsFile());                              // цонх нээж ачаална
    }
    document.addEventListener("paste", onPaste);                                 // буулгах сонсоно

    // ───────────── 5. Эхлүүлэх ─────────────
    var ro = window.ResizeObserver ? new ResizeObserver(function () { draw(); }) : null; // хэмжээ өөрчлөлт
    if (ro) ro.observe(wrap); else window.addEventListener("resize", draw);      // сонсоно
    setCur(cur); setTool("cursor");                                              // анхны төлөв

    return {                                                                     // гадаад API
      setCur: setCur,                                                            // валют солих
      getForecast: function () { return lastRes; },                              // сүүлийн таамаг
      getDrawings: function () { return JSON.parse(JSON.stringify(drw)); },      // зурлагууд
      addPath: function (pts) { add({ type: "path", pts: pts.map(function (p) { return { t: parseT(p[0]), v: +p[1] }; }) }); }, // гаднаас зам нэмэх
      openShot: function () { openShot(null); },                                 // зургаас таамаг цонх
      redraw: draw,                                                              // дахин зурах
      destroy: function () {                                                     // устгах
        destroyed = true; document.removeEventListener("keydown", onKey); document.removeEventListener("paste", onPaste); // сонсогч хасна
        if (ro) ro.disconnect(); closeShot(); root.innerHTML = "";               // цэвэрлэнэ
      }
    };
  }

  window.FXDraw = {                                                              // глобал объект
    mount: mount,                                                                // зурах хэрэгсэл суулгах
    saved: function (cur) { return load("fxdraw:fc:" + (cur || "USD")); }       // хадгалсан сүүлийн таамаг (бусад хэсэгт)
  };
})();
