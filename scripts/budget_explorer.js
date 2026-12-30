// ======================================================================
// «📊 Төсвийн өгөгдөл» — Power BI маягийн төсвийн өгөгдөл судлагч (scripts/budget_explorer.js)
// Томьёо: Харах = Шүүлтүүр (он, тал, ангилал, төрөл, аймаг, хайлт) → Бүх график нэг дор шинэчлэгдэнэ → Татах (Excel/CSV + эх сурвалж)
// Өгөгдөл: AN.state.ftree (ҮСХ-ны төсвийн мод), AN.state.subs_rcp (татаас, хүлээн авагч), data/bx.json (аймаг, сан — scripts/bx_build.py)
// CDN-гүй, офлайн ажиллана; build_dashboard.py энэ файлыг /*BUDGET_EXPLORER_JS*/-ийн оронд суулгана
// ======================================================================
(function () {                                                                // бусад кодтой нэр давхцахгүй хаалттай хүрээ
  "use strict";                                                               // хатуу горим
  const host = document.getElementById("pane-bx");                            // энэ табын цонх
  if (!host) return;                                                          // цонх байхгүй бол юу ч хийхгүй
  const A = typeof AN !== "undefined" ? AN : null;                            // үндсэн өгөгдөл (analysis.json)
  const FT = A?.state ? (A.state.ftree ||= {}) : {};                         // төсвийн бүрэн мод: хугацаа → {rev, exp} (7.perf: AN-тэй нэг объект — data/ftree.json үүн рүү нийлнэ)
  let SR = A?.state?.subs_rcp || {years: {}};                                 // татаасын задаргаа он бүрээр (хөнгөн хувилбарт data/ftree.json ирсний дараа дахин заана)
  const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));   // аюулгүй текст
  const F = (v, d = 1) => v == null || !isFinite(v) ? "—" : v.toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d}).replace(/^-/, "−");   // тоо: 1,234.5, хасахыг «−»
  const TN = v => v == null ? "—" : F(v, Math.abs(v) >= 100 ? 0 : 1) + " тэрбум ₮";   // тэрбум төгрөгөөр
  const PC = v => v == null || !isFinite(v) ? "—" : F(v, 1) + "%";            // хувь
  const URLS = s => (String(s || "").match(/https?:\/\/[^\s;)»]+/g) || []);   // эх сурвалжийн текстээс холбоос салгана
  const NSO = "https://data.1212.mn";                                         // ҮСХ-ны өгөгдлийн сан (модны эх)
  const COL = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)", "var(--c7)"];   // ангиллын өнгө: тогтмол дараалал
  const OTH = "var(--vz-base)";                                               // «Бусад» = саарал

  // ---------- 1. Он, хугацаа ----------
  const Y2P = {};                                                             // он → модны хугацааны түлхүүр («2025» → «2025-12»)
  Object.keys(FT).forEach(p => { const y = p.slice(0, 4); if (!Y2P[y] || p > Y2P[y]) Y2P[y] = p; });   // он бүрийн хамгийн сүүлийн хугацаа
  let YEARS = Object.keys(Y2P).sort();                                        // боломжит онууд (2013…2026); 7.perf: бүрэн мод ирэхэд дахин бодно
  const FULL = y => !!FT[Y2P[y]]?.full;                                       // бүтэн жил үү (2026 = 1–11 сар)
  const YL = y => FULL(y) ? y : y + "*";                                      // шошго: дутуу онд «*»
  let LASTFULL = YEARS.filter(FULL).at(-1) || YEARS.at(-1);                   // хамгийн сүүлийн бүтэн жил (7.perf: дахин бодогдоно)
  const MON = y => (String(FT[Y2P[y]]?.label || "").match(/\(([^)]*сар)\)/) || [])[1] || "";   // R12-7: шошгоос сарын хүрээ («1–11 сар»)
  const YH = y => FULL(y) || !MON(y) ? YL(y) : `${YL(y)} (${MON(y)})`;          // R12-7: хүснэгтийн толгой — дутуу онд сарын хүрээтэй
  let PNOTE = YEARS.filter(y => !FULL(y)).map(y => `${YL(y)} = ${FT[Y2P[y]]?.label || y}`).join("; ");   // R12-7: «2026* = 2026 он (1–11 сар)» (өгөгдлийн шошгоор)
  const reidx = () => {                                                       // 7.perf: data/ftree.json-оос бүрэн мод нийлүүлэгдсэний дараа он, хугацааг дахин бодно
    Object.keys(FT).forEach(p => { const y = p.slice(0, 4); if (!Y2P[y] || p > Y2P[y]) Y2P[y] = p; });   // шинэ онууд нэмэгдэнэ
    YEARS = Object.keys(Y2P).sort(); LASTFULL = YEARS.filter(FULL).at(-1) || YEARS.at(-1);   // онууд ба сүүлийн бүтэн жил
    PNOTE = YEARS.filter(y => !FULL(y)).map(y => `${YL(y)} = ${FT[Y2P[y]]?.label || y}`).join("; ");   // дутуу оны тайлбар
    SR = A?.state?.subs_rcp || {years: {}};                                   // татаасын задаргаа (years нэмэгдсэн)
    SUBROWS = subRows();                                                      // татаасын мөрүүдийг дахин бэлдэнэ
    S.years = new Set(YEARS); S.fy = LASTFULL;                                // анхдагч сонголт = бүтэн хувилбартай ижил
  };
  const starNote = yrs => yrs.some(y => !FULL(y)) && PNOTE ? ` · ${PNOTE}, оны эхнээс өссөн дүн (дутуу жил)` : "";   // R12-7: дутуу он сонгогдсон бол тайлбар
  const BALK = "Total equilibrated revenue and grants";                       // R12-1: тэнцвэржүүлсэн (зарцуулж болох) орлогын ҮСХ-ны мөр
  const balOf = y => (root(y, "rev")?.c || []).find(c => c.key === BALK) || null;   // R12-1: тухайн оны тэнцвэржүүлсэн орлого

  // ---------- 2. Төлөв (шүүлтүүр) ----------
  const S = {                                                                 // нэг л төлөв: бүх график эндээс уншина
    view: "exp",                                                              // exp=зарлага, rev=орлого, sub=татаас, aim=аймаг, fund=сангууд
    years: new Set(YEARS),                                                    // сонгосон онууд (анх бүгд)
    fy: LASTFULL,                                                             // гол он (KPI, treemap энэ оноор)
    path: [],                                                                 // модны зам (нэрсээр): [] = үндэс
    q: "",                                                                    // хайлт (нэр, РД)
    type: "", lvl: "", cat: "", payer: "",                                    // татаасын шүүлтүүр: төрөл, түвшин, ангилал, төлөгч
    aimag: "", metric: "exp",                                                 // аймгийн шүүлтүүр ба хэмжүүр
    sort: {k: "v", d: -1}, page: 0,                                           // хүснэгтийн эрэмбэ, хуудас
    tyAll: false,                                                             // R32-1: «Хүлээн авагчид» хүснэгт — false = зөвхөн гол он, true = сонгосон бүх он
  };
  const PER = 15;                                                             // хүснэгтийн нэг хуудасны мөр
  let BX = null, BXP = null;                                                  // data/bx.json (аймаг, сан) — хэрэгтэй үед л татна
  const loadBX = () => BXP || (BXP = fetch("data/bx.json").then(r => r.ok ? r.json() : null).catch(() => null).then(d => (BX = d)));   // нэг л удаа татна

  // ---------- 3. Хуудасны загвар (CSS) — зөвхөн токен, тусдаа анги ----------
  const css = document.createElement("style");                                // энэ табын хэв маяг
  css.id = "bx-css";                                                          // нэр (давхар нэмэхгүй)
  css.textContent = [
    "#bx .bx-lay{display:grid;gap:var(--s3)}",                                // үндсэн тор: утсанд 1 багана
    "@media(min-width:1000px){#bx .bx-lay{grid-template-columns:270px minmax(0,1fr);align-items:start}#bx .bx-f{position:sticky;top:var(--s2)}}",   // компьютерт: зүүн талд шүүлтүүр наалттай
    "#bx .bx-f{margin:0}#bx .bx-f summary{cursor:pointer;font-weight:650}",   // шүүлтүүрийн карт
    "#bx .bx-fl{display:block;font-size:var(--f12);color:var(--mut);margin:var(--s3) 0 var(--s1)}",   // шүүлтүүрийн шошго
    "#bx .bx-f select,#bx .bx-f input{width:100%}",                           // оролт бүтэн өргөн
    "#bx .bx-yr{display:flex;flex-wrap:wrap;gap:var(--s1)}",                  // оны чипүүд
    "#bx .bx-yr .chip{min-width:52px;justify-content:center}",                // оны чип ижил өргөн
    "#bx .bx-act{display:flex;flex-wrap:wrap;gap:var(--s1);margin:var(--s2) 0}",   // идэвхтэй шүүлтүүрийн мөр
    "#bx .bx-vis{display:grid;gap:var(--s3);min-width:0}",                    // графикийн тор
    "@media(min-width:1000px){#bx .bx-2{display:grid;grid-template-columns:1fr 1fr;gap:var(--s3)}#bx .bx-2>.card{margin:0}}",   // компьютерт 2 график зэрэгцэнэ
    "#bx .bx-vis>.card,#bx .bx-2>.card{margin:0;min-width:0}",                // картын зай тор өөрөө өгнө
    "#bx .bx-bc{font-size:var(--f13);display:flex;flex-wrap:wrap;gap:var(--s1);align-items:center;margin:0 0 var(--s2)}",   // замын мөр (breadcrumb)
    "#bx .bx-bc button{font:inherit;border:0;background:none;color:var(--acc);cursor:pointer;padding:var(--s1) 0;text-decoration:underline}",   // замын холбоос
    "#bx .bx-bc b{color:var(--ink)}",                                         // одоогийн шат
    "#bx svg .bx-hit{cursor:pointer}",                                        // дарах боломжтой дүрс
    "#bx svg .bx-hit:hover,#bx svg .bx-hit:focus-visible{outline:none;stroke:var(--ink);stroke-width:2px}",   // очсон дүрс
    "#bx svg .bx-on{stroke:var(--ink);stroke-width:2px}",                     // сонгосон дүрс
    "#bx svg .bx-t{font-size:11.5px;fill:var(--ink);pointer-events:none}",    // график доторх бичиг
    "#bx svg .bx-tb{font-size:var(--f12);font-weight:650;fill:var(--ink);pointer-events:none}",   // тод бичиг
    "#bx svg .bx-tm{font-size:11.5px;fill:var(--mut);pointer-events:none}",   // саарал бичиг
    "#bx svg .bx-th{font-size:11.5px;font-weight:650;fill:var(--card);pointer-events:none}",   // бараан нүдэн дээрх цайвар бичиг
    "#bx svg .bx-yl{cursor:pointer}#bx svg .bx-yl.on{font-weight:700;fill:var(--ink)}",   // оны шошго (дарвал гол он болно)
    "#bx table{width:100%}#bx td.bx-nm{min-width:160px}",                     // хүснэгт
    "#bx tr.bx-go{cursor:pointer}#bx tr.bx-go:hover td{background:var(--soft)}",   // дарах мөр
    "#bx th.bx-s{cursor:pointer;white-space:nowrap}",                         // эрэмблэх багана
    "#bx .bx-lnk{font:inherit;border:0;background:none;color:var(--acc);cursor:pointer;padding:0;text-align:left;text-decoration:underline}",   // компанийн нэр (coDetail)
    "#bx .bx-pg{display:flex;gap:var(--s2);align-items:center;flex-wrap:wrap;margin-top:var(--s2)}",   // хуудаслалт
    "#bx .bx-dl{display:flex;gap:var(--s2);flex-wrap:wrap;margin:var(--s2) 0 0}",   // татах товчнууд
    "#bx .bx-lg{display:flex;flex-wrap:wrap;gap:var(--s1) var(--s3);font-size:var(--f12);color:var(--mut);margin-top:var(--s2)}",   // тайлбар (legend)
    "#bx .bx-lg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:var(--s1);vertical-align:-1px}",   // тайлбарын өнгөт дөрвөлжин
    "#bx .bx-lg span{cursor:pointer}",                                        // тайлбар дээр дарж шүүнэ
    "#bx .bx-c1{background:var(--c1)}#bx .bx-c2{background:var(--c2)}#bx .bx-c3{background:var(--c3)}#bx .bx-c4{background:var(--c4)}#bx .bx-c5{background:var(--c5)}#bx .bx-c6{background:var(--c6)}#bx .bx-c7{background:var(--c7)}#bx .bx-c0{background:var(--vz-base)}",   // тайлбарын өнгө (ангиар — inline өнгөгүй)
    "#bx .bx-warn{border-left:2px solid var(--warn)}",                        // ⚠ хайрцаг
    "#bx .bx-views{flex-wrap:wrap;overflow:visible}",                         // хэсгийн товч утсанд 2 мөр болж бүгд харагдана
    "#bx .kpis{margin:0}",                                                    // KPI тор
    "#bx .kpi .n{overflow-wrap:anywhere}",                                    // урт тайлбар ороно
  ].join("\n");                                                               // нэг мөр нэг дүрэм
  if (!document.getElementById("bx-css")) document.head.appendChild(css);     // нэг л удаа нэмнэ

  // ---------- 4. Модны туслахууд ----------
  const root = (y, side) => FT[Y2P[y]]?.[side] || null;                       // тухайн оны орлого/зарлагын үндэс
  function nodeAt(y, side, path) {                                            // замаар (нэрсээр) зангилаа олно
    let n = root(y, side);                                                    // үндэснээс эхэлнэ
    for (const nm of path) { if (!n) return null; n = (n.c || []).find(c => c.n === nm) || null; }   // нэр бүрээр доош
    return n;                                                                 // олдсон зангилаа (эсвэл null)
  }
  const kidsOf = n => (n?.c || []);                                           // хүүхдүүд
  function colorMap(side, path) {                                             // хүүхэд бүрт тогтмол өнгө: сүүлийн бүтэн жилийн дүнгийн дарааллаар
    const ref = nodeAt(LASTFULL, side, path) || nodeAt(S.fy, side, path);     // жишиг он (өнгө он сонгохоор солигдохгүй)
    const names = kidsOf(ref).filter(c => c.v > 0).sort((a, b) => b.v - a.v).map(c => c.n);   // эерэг дүнтэйг томоос нь
    const m = {}; names.slice(0, COL.length).forEach((nm, i) => m[nm] = i + 1);   // эхний 7 = өнгөтэй (1..7)
    return nm => m[nm] || 0;                                                  // бусад = 0 (саарал)
  }
  const colOf = i => i ? COL[i - 1] : OTH;                                    // өнгөний дугаар → токен
  function walk(n, path, out, d = 0) {                                        // бүх зангилааг жагсаалт болгоно (хайлт, татахад)
    out.push({n, path, d});                                                   // энэ зангилаа
    kidsOf(n).forEach(c => walk(c, path.concat(n.n), out, d + 1));            // хүүхдүүд
    return out;                                                               // жагсаалт
  }
  const flag = n => n?.est ? " ≈ тооцоо" : n?.res ? " (задлаагүй үлдэгдэл)" : "";   // тооцоо/үлдэгдлийн тэмдэг
  const srcOf = (n, y) => n?.src || FT[Y2P[y]]?.src || "ҮСХ";                 // зангилааны эх сурвалж (байхгүй бол модных)
  const noteOf = n => String(n?.note || BX?.notes?.[n?.key] || BX?.notes?.[n?.n] || "").trim();   // R37-2: зангилааны тайлбар (модны note, эсвэл bx.json-ийн notes{түлхүүр/нэр})
  const isX = n => !!n?.vs_subs || noteOf(n).includes("≠");                  // R37-2: өөр харагдацын тоотой зөрдөг мөр (тайлбарыг шууд харуулна)

  // ---------- 5. Татаасын мөрүүд ----------
  const CAT = {heat_power: "Эрчим хүч, дулаан", public_transport: "Нийтийн тээвэр", interest: "Зээлийн хүүгийн хөнгөлөлт", communications: "Харилцаа холбоо", education_health: "Боловсрол, эрүүл мэнд", agriculture: "Хөдөө аж ахуй", social: "Нийгмийн хөтөлбөр", social_insurance: "Нийгмийн даатгалын сан", media: "Хэвлэл мэдээлэл", housing: "Орон сууц", transport: "Тээвэр", tourism: "Аялал жуулчлал", fuel: "Түлш", other: "Бусад"};   // ангиллын монгол нэр
  const TYP = {state: "Төрийн өмчит", private: "Хувийн хэвшил", fund: "Сан (НДС)"};   // хүлээн авагчийн төрөл
  const LVL = {nat: "Улсын төсөв", loc: "Орон нутгийн төсөв"};                // төсвийн түвшин
  const PAY2REG = {"Нийслэл": "Ulaanbaatar"};                                 // төлөгчийн нэр → аймгийн ID (бусдыг bx.json-оос)
  function subRows() {                                                        // бүх оны татаасын мөрүүд (хөтөлбөр + хүлээн авагч)
    const out = [];                                                           // үр дүн
    Object.entries(SR.years || {}).forEach(([y, Y]) => {                      // он бүр
      (Y.items || []).forEach(it => {                                         // улсын төсвийн татаасын мөр (албан дүн)
        out.push({y, lvl: "nat", kind: "Хөтөлбөр (албан дүн)", n: it.n, reg: it.reg || "", type: it.type || "", cat: it.cat || "other", payer: it.ministry || "", v: it.v, plan: it.plan, src: Y.src, note: it.note || ""});   // хөтөлбөр
        (it.sub || []).forEach(r => out.push({y, lvl: "nat", kind: "Хүлээн авагч (Шилэн данс)", n: r.n, reg: r.reg || "", type: it.type || "", cat: it.cat || "other", payer: it.ministry || "", v: r.v, plan: null, src: "Шилэн данс (shilendans.gov.mn), маягт 1116 — 5 сая ₮-өөс дээш гүйлгээ", note: "«" + it.n + "» дотор; " + (it.recipients_note || ""), sub: 1}));   // хүлээн авагч
      });
      (Y.local?.items || []).forEach(it => out.push({y, lvl: "loc", kind: "Хүлээн авагч (Шилэн данс)", n: it.n, reg: it.reg || "", type: it.type || "", cat: it.cat || "other", payer: it.payer || "", v: it.v, plan: null, src: it.src || Y.local.src, note: Y.local.items_note || ""}));   // орон нутгийн татаас
    });
    return out;                                                               // бүх мөр
  }
  let SUBROWS = subRows();                                                    // нэг л удаа бэлдэнэ (7.perf: бүрэн өгөгдөл ирэхэд дахин)
  // R32-1: албан нийт = нэрлэгдсэн мөрүүд + нэрлэгдээгүй үлдэгдэл + тайлбаргүй зөрүү (тоо зохиохгүй — бүгд SR-ээс)
  function subRest(fy, lvl = "") {                                            // fy оны нэрлэгдээгүй хэсгүүд ба нийт (lvl: nat/loc/бүгд)
    const Q = SR.years?.[fy]; if (!Q) return null;                            // он алга бол хоосон
    const rr = SUBROWS.filter(r => r.y === fy && !r.sub);                     // гол оны нэрлэгдсэн мөрүүд
    const sm = f => rr.filter(f).reduce((a, r) => a + (r.v || 0), 0);         // нөхцөлтэй нийлбэр
    const rest = []; let tot = 0, has = false;                                // үлдэгдэл мөрүүд, нийт
    if (lvl !== "loc" && Q.total != null) {                                   // улсын төсөв
      tot += Q.total; has = true;                                             // улсын албан нийт
      const left = Q.total - sm(r => r.lvl === "nat"); let shown = 0;         // нэрлэгдээгүй нийт ба харуулсан хэсэг
      if (Q.unitemized_state > .05) { rest.push({k: "_us", n: "Нэргүй (төр)", full: "Нэрлээгүй — улсын төсвөөс төрийн өмчит байгууллагад", v: Q.unitemized_state}); shown += Q.unitemized_state; }   // төрийн өмчит үлдэгдэл
      if (Q.unitemized_private > .05) { rest.push({k: "_up", n: "Нэргүй (хувийн)", full: "Нэрлээгүй — улсын төсвөөс хувийн хэвшилд", v: Q.unitemized_private}); shown += Q.unitemized_private; }   // хувийн үлдэгдэл
      if (Q.unitemized_state == null && Q.unitemized_private == null && left > .05) { rest.push({k: "_nat", n: "Нэргүй (улсын)", full: "Нэрлээгүй — улсын төсөв (төр/хувь задлаагүй)", v: left}); shown += left; }   // төр/хувь задлаагүй он
      const gap = left - shown;                                               // үлдсэн нь = мөрүүд нийтээс их (хасах) хэсэг
      if (Math.abs(gap) > .05) rest.gapN = {k: "_gap", n: "Тайлбаргүй зөрүү ⚠", full: "Тайлбаргүй зөрүү ⚠ (улсын төсөв)", v: gap, gap: 1};   // зөрүүг нуухгүй (хамгийн сүүлд нэмнэ)
    }
    if (lvl !== "nat" && Q.local?.total != null) {                            // орон нутгийн төсөв
      tot += Q.local.total; has = true;                                       // орон нутгийн албан нийт
      const left = Q.local.total - sm(r => r.lvl === "loc");                  // нэрлэгдээгүй
      if (left > .05) rest.push({k: "_loc", n: "Нэргүй (орон нутаг)", full: "Нэрлээгүй — орон нутгийн төсвийн татаас", v: left});   // үлдэгдэл
      else if (left < -.05) rest.push({k: "_gapl", n: "Зөрүү (орон нутаг) ⚠", full: "Тайлбаргүй зөрүү ⚠ (орон нутгийн төсөв)", v: left, gap: 1});   // мөрүүд нийтээс их
    }
    if (rest.gapN) rest.push(rest.gapN);                                      // тайлбаргүй зөрүүг жагсаалтын төгсгөлд
    return has ? {rest, tot, nat: lvl !== "loc" ? Q.total : null, loc: lvl !== "nat" ? Q.local?.total ?? null : null, note: Q.gap_note || ""} : null;   // үр дүн
  }
  function sumLine(parts, R) {                                                // «A + B + … = Нийт» мөр (.formula)
    const s = parts.reduce((a, p) => a + Math.round(p.v * 10) / 10, 0);       // харуулсан (бөөрөнхийлсөн) тоонуудын нийлбэр
    const tx = parts.map((p, i) => `${i ? (p.v < 0 ? " − " : " + ") : (p.v < 0 ? "−" : "")}${E(p.n)} ${F(Math.abs(p.v), 1)}`).join("");   // гишүүд
    const by = [R.nat != null && `улсын ${F(R.nat, 1)}`, R.loc != null && `орон нутгийн ${F(R.loc, 1)}`].filter(Boolean).join(" + ");   // нийтийн бүрэлдэхүүн
    const rd = Math.abs(s - R.tot) >= .05 ? ` (бөөрөнхийлөлтөөс ${F(s - R.tot, 1)} зөрнө)` : "";   // бөөрөнхийлөлтийн зөрүү
    return `<p class="formula">${tx} = <b>Нийт ${F(R.tot, 1)}</b>${by.includes("+") ? ` (${by})` : ""}${rd}</p>` +   // томьёо
      (parts.some(p => p.gap) && R.note ? `<p class="fnote">⚠ ${E(R.note)}</p>` : "");   // зөрүү байвал тайлбар
  }
  const restBar = (r, o = {}) => ({...r, lab: F(r.v, Math.abs(r.v) >= 100 ? 0 : 1), c: r.gap ? "var(--warn)" : OTH, tip: `<b>${E(r.full || r.n)}</b><br>${TN(r.v)}<br>${r.gap ? "Албан нийт дүнгээс нэрлэгдсэн мөрүүд их гарсан хэсэг — эх сурвалж тайлбарлаагүй" : "Эх сурвалж хүлээн авагчаар нэрлээгүй хэсэг (албан нийт − нэрлэгдсэн)"}`, ...o});   // саарал/шар мөр (o = tooltip г.м. солих)
  const regOfPayer = p => PAY2REG[p] || (BX?.regions || []).find(r => r.n === p)?.id || "";   // төлөгч → аймгийн ID
  const regName = id => id === "Total" ? "Улсын дүн" : (BX?.regions || []).find(r => r.id === id)?.n || id;   // аймгийн ID → монгол нэр

  // ---------- 6. SVG график ----------
  function ticks(mx, n = 4) {                                                 // тэнхлэгийн «гоё» тоо (0-оос)
    if (!(mx > 0)) return [0, 1];                                             // хоосон бол
    const raw = mx / n, p = 10 ** Math.floor(Math.log10(raw)), st = [1, 2, 2.5, 5, 10].map(k => k * p).find(s => s >= raw);   // алхам
    const t = []; for (let v = 0; v <= mx + st * .999; v += st) t.push(+v.toFixed(6));   // 0, алхам, 2×алхам…
    return t;                                                                 // тэмдгүүд
  }
  const tfmt = v => v >= 1000 ? F(v / 1000, v % 1000 ? 1 : 0) + "k" : F(v, v < 10 && v % 1 ? 1 : 0);   // тэнхлэгийн товч тоо
  function tip(ev, html) { if (typeof VZ !== "undefined") VZ.show(html, ev.clientX, ev.clientY); }   // нийтлэг tooltip
  function untip() { if (typeof VZ !== "undefined") VZ.hide(); }              // tooltip нуух
  function bindHits(svg, data, onClick) {                                     // SVG-ийн дүрс бүрт hover + дарах
    svg.querySelectorAll("[data-h]").forEach(el => {                          // data-h = data массивын индекс
      const d = data[+el.dataset.h];                                          // тухайн дүрсийн өгөгдөл
      el.addEventListener("mousemove", ev => tip(ev, d.tip));                 // заагчийн хажууд tooltip
      el.addEventListener("mouseleave", untip);                               // гарахад нууна
      el.addEventListener("click", ev => { untip(); onClick && onClick(d, ev); });   // дарах → шүүлтүүр
      el.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onClick && onClick(d, ev); } });   // гараар
    });
  }
  // Он бүрийн давхарласан багана: cols = [{y, segs:[{k, v, c, tip}], tot, tip}]
  function stackBars(el, cols, onSeg, onYear) {
    const W = Math.max(300, el.clientWidth || 600), H = 220, L = 40, R = 6, T = 10, B = 26;   // хэмжээ, зай
    const mx = Math.max(1e-9, ...cols.map(c => c.segs.reduce((a, s) => a + Math.max(0, s.v || 0), 0)));   // хамгийн өндөр багана
    const TK = ticks(mx), hi = TK.at(-1), n = cols.length || 1, bw = (W - L - R) / n;   // тэнхлэг, баганын өргөн
    const Yp = v => T + (H - T - B) * (1 - v / hi);                            // утга → y пиксель
    const gw = Math.max(4, Math.min(44, bw * .72)), data = [];                 // баганын бодит өргөн, hover өгөгдөл
    let s = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Он бүрийн багана">`;   // SVG эхлэл
    TK.forEach(v => s += `<line class="axis" x1="${L}" x2="${W - R}" y1="${Yp(v)}" y2="${Yp(v)}"/><text class="tick" x="${L - 4}" y="${Yp(v) + 4}" text-anchor="end">${tfmt(v)}</text>`);   // хэвтээ шугам, тоо
    const step = Math.max(1, Math.ceil(40 / bw));                             // оны шошго давхцахгүй алхам (сүүлийн оноос тоолно)
    cols.forEach((c, i) => {                                                  // он бүр
      const x = L + i * bw + (bw - gw) / 2; let acc = 0;                      // баганын зүүн ирмэг, хуримтлал
      data.push({tip: c.tip, y: c.y, kind: "year"});                          // бүтэн баганын hover (оны нийт)
      s += `<rect class="bx-hit" data-h="${data.length - 1}" x="${L + i * bw}" y="${T}" width="${bw}" height="${H - T - B}" fill="transparent" tabindex="0" aria-label="${E(c.y)}"/>`;   // том дарах талбай (он сонгоно)
      c.segs.forEach(g => {                                                   // хэсэг бүр доороос дээш
        const v = Math.max(0, g.v || 0); if (!v) return;                      // сөрөг/хоосныг зурахгүй
        const y0 = Yp(acc), y1 = Yp(acc + v); acc += v;                       // хэсгийн доод, дээд
        data.push({tip: g.tip, y: c.y, k: g.k, kind: "seg"});                 // хэсгийн hover
        s += `<rect class="bx-hit${g.on ? " bx-on" : ""}" data-h="${data.length - 1}" x="${x}" y="${y1}" width="${gw}" height="${Math.max(.5, y0 - y1 - (y0 - y1 > 3 ? 1 : 0))}" style="fill:${g.c}" tabindex="-1"/>`;   // хэсэг (1px зай)
      });
      if ((n - 1 - i) % step === 0) s += `<text class="tick bx-yl${c.y === S.fy ? " on" : ""}" x="${L + i * bw + bw / 2}" y="${H - 8}" text-anchor="middle">${E(YL(c.y))}</text>`;   // оны шошго
    });
    el.innerHTML = s + "</svg>";                                              // зурна
    bindHits(el.querySelector("svg"), data, d => d.kind === "seg" && onSeg ? onSeg(d) : onYear && onYear(d.y));   // дарах: хэсэг → шүүлт, багана → он
  }
  // Хэвтээ эрэмбэлсэн багана: rows = [{k, n, v, c, tip, on}]
  function rankBars(el, rows, onClick, unit = "") {
    const W = Math.max(300, el.clientWidth || 600), lw = Math.min(150, W * .38), vw = 62, rh = 26, H = Math.max(rh, rows.length * rh) + 4;   // хэмжээ: шошго, тоо, мөр
    const mx = Math.max(1e-9, ...rows.map(r => Math.abs(r.v || 0))), bwMax = W - lw - vw - 8, data = [];   // хамгийн их утга, баганын дээд урт
    const cut = (t, w) => { const m = Math.floor(w / 6.6); return t.length > m ? t.slice(0, m - 1) + "…" : t; };   // урт нэрийг таслах
    let s = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Эрэмбэлсэн багана">`;   // SVG эхлэл
    rows.forEach((r, i) => {                                                  // мөр бүр
      const y = i * rh + 2, bw = Math.max(1.5, bwMax * Math.abs(r.v || 0) / mx);   // мөрийн дээд, баганын урт
      data.push(r);                                                           // hover өгөгдөл
      s += `<rect class="bx-hit" data-h="${i}" x="0" y="${y}" width="${W}" height="${rh}" fill="transparent" tabindex="0" aria-label="${E(r.n)}"/>`;   // бүтэн мөрийн дарах талбай
      s += `<text class="${r.on ? "bx-tb" : "bx-t"}" x="0" y="${y + 17}">${E(cut(r.n, lw))}</text>`;   // нэр
      s += `<rect x="${lw}" y="${y + 6}" width="${bw}" height="14" rx="3" style="fill:${r.c || "var(--c1)"}" class="${r.on ? "bx-on" : ""}" pointer-events="none"/>`;   // багана
      s += `<text class="bx-t" x="${lw + bw + 4}" y="${y + 17}">${E(r.lab ?? F(r.v, 1))}</text>`;   // тоо
    });
    el.innerHTML = s + "</svg>";                                              // зурна
    bindHits(el.querySelector("svg"), data, onClick);                         // hover, дарах
  }
  // Squarified treemap: items = [{n, v, c, tip}] → тэгш өнцөгтүүд
  function squarify(items, x, y, w, h) {
    const out = [], tot = items.reduce((a, b) => a + b.v, 0); if (!tot) return out;   // нийт талбай
    const sc = w * h / tot, it = items.map(d => ({d, a: d.v * sc}));          // талбай руу хувиргана
    let row = [], rx = x, ry = y, rw = w, rh = h;                             // одоогийн мөр, үлдсэн тэгш өнцөгт
    const worst = (r, s) => { const sum = r.reduce((a, b) => a + b.a, 0), mx = Math.max(...r.map(q => q.a)), mn = Math.min(...r.map(q => q.a)); return Math.max(s * s * mx / (sum * sum), sum * sum / (s * s * mn)); };   // хамгийн муу харьцаа
    const lay = r => {                                                        // мөрийг байрлуулна
      const sum = r.reduce((a, b) => a + b.a, 0);                             // мөрийн талбай
      if (rw >= rh) { const cw = sum / rh; let yy = ry; r.forEach(q => { const hh = q.a / cw; out.push({...q.d, x: rx, y: yy, w: cw, h: hh}); yy += hh; }); rx += cw; rw -= cw; }   // босоо зурвас
      else { const ch = sum / rw; let xx = rx; r.forEach(q => { const ww = q.a / ch; out.push({...q.d, x: xx, y: ry, w: ww, h: ch}); xx += ww; }); ry += ch; rh -= ch; }   // хэвтээ зурвас
    };
    it.forEach(q => {                                                         // элемент бүр
      const s = Math.min(rw, rh);                                             // богино тал
      if (!row.length || worst(row.concat(q), s) <= worst(row, s)) row.push(q);   // харьцаа сайжирвал мөрөнд нэмнэ
      else { lay(row); row = [q]; }                                           // эс бөгөөс мөрийг дуусгана
    });
    if (row.length) lay(row);                                                 // үлдсэн мөр
    return out;                                                               // тэгш өнцөгтүүд
  }
  function treemap(el, items, onClick) {
    const W = Math.max(300, el.clientWidth || 600), H = W < 600 ? 260 : 320;  // хэмжээ (утсанд намхан)
    const pos = items.filter(d => d.v > 0).sort((a, b) => b.v - a.v);         // зөвхөн эерэг дүн, томоос нь
    const R = squarify(pos, 0, 0, W, H);                                      // байрлал
    let s = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Ангиллын талбайн график">`;   // SVG эхлэл
    R.forEach((r, i) => {                                                     // нүд бүр
      const pad = 1, ww = Math.max(0, r.w - 2 * pad), hh = Math.max(0, r.h - 2 * pad);   // 2px зай (картын өнгө)
      s += `<g><rect class="bx-hit" data-h="${i}" x="${r.x + pad}" y="${r.y + pad}" width="${ww}" height="${hh}" rx="3" style="fill:color-mix(in srgb,${r.c} 26%,var(--card))" tabindex="0" aria-label="${E(r.n)}"/>`;   // зөөлөн өнгөт нүд
      s += `<rect x="${r.x + pad}" y="${r.y + pad}" width="${Math.min(4, ww)}" height="${hh}" style="fill:${r.c}" pointer-events="none"/>`;   // зүүн талын тод зураас = ангиллын өнгө
      if (ww > 54 && hh > 30) {                                               // багтах бол шошго
        const m = Math.floor((ww - 12) / 6.4), nm = r.n.length > m ? r.n.slice(0, m - 1) + "…" : r.n;   // нэрийг таслах
        s += `<text class="bx-tb" x="${r.x + 10}" y="${r.y + 18}">${E(nm)}</text><text class="bx-t" x="${r.x + 10}" y="${r.y + 33}">${E(r.lab)}</text>`;   // нэр, дүн
      }
      s += "</g>";                                                            // бүлгийн төгсгөл
    });
    el.innerHTML = s + "</svg>";                                              // зурна
    bindHits(el.querySelector("svg"), R, onClick);                            // hover, дарах
  }
  // Бүдүүвч аймгийн газрын зураг: 9×4 нүд, өнгө = утгын хувь
  function tileMap(el, vals, sel, onClick, fm = TN) {
    const regs = BX?.regions || [], W = Math.max(300, el.clientWidth || 600), cw = W / 9, ch = Math.min(64, cw * .8), H = ch * 4 + 4;   // хэмжээ
    const mx = Math.max(1e-9, ...regs.map(r => vals[r.id] ?? 0)), data = [];   // хамгийн их утга
    let s = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Аймгийн бүдүүвч зураг">`;   // SVG эхлэл
    regs.forEach((r, i) => {                                                  // аймаг бүр
      const v = vals[r.id], p = v == null ? null : Math.round(12 + 88 * v / mx);   // өнгөний эрч 12–100%
      const fill = p == null ? "var(--soft)" : `color-mix(in srgb,var(--vz-seq1) ${p}%,var(--vz-seq0))`;   // хоосон бол саарал
      data.push({id: r.id, n: r.n, tip: `<b>${E(r.n)}</b><br>${v == null ? "өгөгдөл алга" : E(fm(v))}`});   // hover
      s += `<rect class="bx-hit${sel === r.id ? " bx-on" : ""}" data-h="${i}" x="${r.x * cw + 1}" y="${r.y * ch + 1}" width="${cw - 2}" height="${ch - 2}" rx="4" style="fill:${fill}" tabindex="0" aria-label="${E(r.n)}"/>`;   // нүд
      s += `<text class="${p != null && p > 55 ? "bx-th" : "bx-t"}" x="${r.x * cw + cw / 2}" y="${r.y * ch + ch / 2 + 4}" text-anchor="middle">${E(r.ab)}</text>`;   // товчлол (тод нүдэнд цайвар)
    });
    el.innerHTML = s + "</svg>";                                              // зурна
    bindHits(el.querySelector("svg"), data, onClick);                         // hover, дарах
  }
  const fmtM = v => { const m = BX?.metrics?.[S.metric]; return m?.unit === "хүүхэд" ? F(v, 0) + " хүүхэд" : TN(v); };   // аймгийн хэмжүүрийн формат

  // ---------- 7. Хүснэгт (эрэмбэ, хуудаслалт) ----------
  // tbl = {cols:[{k, t, n(тоон), f(формат)}], rows:[{...}], go(row), link(row)}
  function table(el, tbl) {
    const {cols, rows} = tbl, k = S.sort.k, d = S.sort.d;                     // багана, мөр, эрэмбэ
    const sorted = rows.slice().sort((a, b) => { const x = a[k], y = b[k]; if (x == null) return 1; if (y == null) return -1; return (typeof x === "number" ? x - y : String(x).localeCompare(String(y), "mn")) * d; });   // эрэмбэлнэ (хоосон нь доор)
    const pages = Math.max(1, Math.ceil(sorted.length / PER)); if (S.page >= pages) S.page = pages - 1;   // хуудасны тоо
    const vis = sorted.slice(S.page * PER, S.page * PER + PER);               // энэ хуудасны мөр
    const th = cols.map(c => `<th class="bx-s${c.n ? " n" : ""}" data-k="${c.k}" aria-sort="${k === c.k ? (d > 0 ? "ascending" : "descending") : "none"}">${E(c.t)}${k === c.k ? (d > 0 ? " ▲" : " ▼") : ""}</th>`).join("");   // толгой (дарж эрэмблэнэ)
    const td = r => cols.map(c => { const v = r[c.k]; const t = c.f ? c.f(v, r) : E(v ?? ""); return `<td class="${c.n ? "n" : ""}${c.k === "n" ? " bx-nm" : ""}">${t}</td>`; }).join("");   // нүднүүд
    el.innerHTML = `<div class="tscroll"><table data-cx="1"><thead><tr>${th}</tr></thead><tbody>${vis.map((r, i) => `<tr class="${tbl.go ? "bx-go" : ""}" data-i="${i}" ${tbl.go ? 'tabindex="0"' : ""}>${td(r)}</tr>`).join("") || `<tr><td colspan="${cols.length}" class="sub">Шүүлтүүрт тохирох мөр алга.</td></tr>`}</tbody></table></div>` +
      `<div class="bx-pg sub"><span>${sorted.length.toLocaleString("en-US")} мөр · ${S.page + 1}/${pages} хуудас</span>${pages > 1 ? `<button class="btn" data-pg="-1" ${S.page ? "" : "disabled"}>‹ Өмнөх</button><button class="btn" data-pg="1" ${S.page < pages - 1 ? "" : "disabled"}>Дараах ›</button>` : ""}</div>`;   // хүснэгт + хуудаслалт
    el.querySelectorAll("th[data-k]").forEach(h => h.onclick = () => { const kk = h.dataset.k; S.sort = {k: kk, d: S.sort.k === kk ? -S.sort.d : (cols.find(c => c.k === kk)?.n ? -1 : 1)}; S.page = 0; table(el, tbl); });   // эрэмбэ солих
    el.querySelectorAll("[data-pg]").forEach(b => b.onclick = () => { S.page += +b.dataset.pg; table(el, tbl); });   // хуудас солих
    el.querySelectorAll("tr[data-i]").forEach(tr => {                         // мөр дээр дарах
      const r = vis[+tr.dataset.i]; if (!r || !tbl.go) return;                // мөр
      tr.onclick = ev => { if (ev.target.closest(".bx-lnk")) return; tbl.go(r); };   // компанийн холбоос биш бол → шүүлт
      tr.onkeydown = ev => { if (ev.key === "Enter") tbl.go(r); };            // гараар
    });
    el.querySelectorAll(".bx-lnk").forEach(b => b.onclick = ev => { ev.stopPropagation(); if (typeof coDetail === "function") coDetail(b.dataset.reg, b.dataset.nm); });   // компанийн төлбөрийн задаргаа
    CUR = {title: tbl.title, cols, rows: sorted};                             // одоогийн хүснэгт (татахад)
  }
  let CUR = {title: "", cols: [], rows: []};                                  // сүүлд зурсан хүснэгт
  const coLnk = (n, reg) => reg && /^\d{7}$/.test(reg) ? `<button class="bx-lnk" data-reg="${E(reg)}" data-nm="${E(n)}">${E(n)}</button>` : E(n);   // РД-тэй бол дарж задаргааг нээнэ

  // ---------- 8. Шүүлтүүрийн самбар ----------
  const VIEWS = [["exp", "📤 Зарлага"], ["rev", "📥 Орлого"], ["sub", "💸 Татаас"], ["aim", "🗺 Аймгаар"], ["fund", "🏦 Сангууд"]];   // харах хэсгүүд
  function filtersHTML() {
    const yrs = YEARS.map(y => `<button class="chip${S.years.has(y) ? " on" : ""}" aria-pressed="${S.years.has(y)}" data-yr="${y}">${YL(y)}</button>`).join("");   // оны чипүүд
    const subF = S.view === "sub" ? `
      <label class="bx-fl" for="bx-lvl">Төсвийн түвшин</label><select id="bx-lvl"><option value="">Бүгд</option>${Object.entries(LVL).map(([k, t]) => `<option value="${k}"${S.lvl === k ? " selected" : ""}>${t}</option>`).join("")}</select>
      <label class="bx-fl" for="bx-type">Хүлээн авагчийн төрөл (төр / хувь)</label><select id="bx-type"><option value="">Бүгд</option>${Object.entries(TYP).map(([k, t]) => `<option value="${k}"${S.type === k ? " selected" : ""}>${t}</option>`).join("")}</select>
      <label class="bx-fl" for="bx-cat">Ангилал</label><select id="bx-cat"><option value="">Бүгд</option>${[...new Set(SUBROWS.map(r => r.cat))].sort((a, b) => (CAT[a] || a).localeCompare(CAT[b] || b, "mn")).map(k => `<option value="${k}"${S.cat === k ? " selected" : ""}>${E(CAT[k] || k)}</option>`).join("")}</select>
      <label class="bx-fl" for="bx-pay">Төлсөн (яам / аймаг)</label><select id="bx-pay"><option value="">Бүгд</option>${[...new Set(SUBROWS.map(r => r.payer).filter(Boolean))].sort((a, b) => a.localeCompare(b, "mn")).map(k => `<option${S.payer === k ? " selected" : ""}>${E(k)}</option>`).join("")}</select>` : "";   // татаасын шүүлтүүр
    const aimF = (S.view === "aim" || S.view === "sub") && BX ? `
      <label class="bx-fl" for="bx-aim">Аймаг, нийслэл</label><select id="bx-aim"><option value="">Бүгд</option>${BX.regions.slice().sort((a, b) => a.n.localeCompare(b.n, "mn")).map(r => `<option value="${r.id}"${S.aimag === r.id ? " selected" : ""}>${E(r.n)}</option>`).join("")}</select>` : "";   // аймгийн шүүлтүүр
    const metF = S.view === "aim" && BX ? `<label class="bx-fl" for="bx-met">Хэмжүүр</label><select id="bx-met">${Object.values(BX.metrics).map(m => `<option value="${m.key}"${S.metric === m.key ? " selected" : ""}>${E(m.title)}</option>`).join("")}</select>` : "";   // аймгийн хэмжүүр
    const treeF = S.view === "exp" || S.view === "rev" ? (() => {             // модны ангилал (одоогийн түвшний хүүхдүүд)
      const n = nodeAt(S.fy, S.view, S.path), ks = kidsOf(n);                 // одоогийн зангилаа
      return `<label class="bx-fl" for="bx-cat2">ЭЗА ангилал (${S.path.length + 1}-р түвшин)</label><select id="bx-cat2"><option value="">${S.path.length ? "↑ " + E(S.path.at(-1)) : "Бүх ангилал"}</option>${ks.map(c => `<option>${E(c.n)}</option>`).join("")}</select>`;   // доош орох сонголт
    })() : "";
    const q = S.view !== "fund" ? `<label class="bx-fl" for="bx-q">Хайх: нэр эсвэл РД</label><input id="bx-q" type="search" value="${E(S.q)}" placeholder="жишээ: тээвэр, 2643472">` : "";   // хайлт
    return `<details class="card bx-f" id="bx-fd" ${innerWidth >= 1000 ? "open" : ""}><summary>⚙ Шүүлтүүр${actCount() ? ` · ${actCount()} идэвхтэй` : ""}</summary>
      <span class="bx-fl">Он (олныг сонгож болно${PNOTE ? "; " + E(PNOTE) : ""})</span><div class="bx-yr">${yrs}</div>
      <div class="btns"><button class="btn" data-ya="all">Бүх он</button><button class="btn" data-ya="5">Сүүлийн 5</button><button class="btn" data-ya="1">Зөвхөн ${S.fy}</button></div>
      ${treeF}${subF}${aimF}${metF}${q}
      <div class="btns"><button class="btn" id="bx-clr">✕ Шүүлтүүр цэвэрлэх</button></div>
      <p class="fnote">Гол он (KPI, талбайн график): <b>${YL(S.fy)}</b> — баганан график дээрх оныг дарж солино.</p></details>`;   // самбар
  }
  const actCount = () => [S.q, S.type, S.lvl, S.cat, S.payer, S.aimag].filter(Boolean).length + (S.years.size < YEARS.length ? 1 : 0) + (S.path.length ? 1 : 0);   // идэвхтэй шүүлтүүрийн тоо
  function actHTML() {                                                        // идэвхтэй шүүлтүүрийн чипүүд (✕ дарж арилгана)
    const a = [];                                                             // чипүүд
    if (S.years.size < YEARS.length) a.push(["years", "Он: " + [...S.years].sort().map(YL).join(", ")]);   // он
    if (S.path.length && (S.view === "exp" || S.view === "rev")) a.push(["path", "Ангилал: " + S.path.at(-1)]);   // ангилал
    if (S.lvl) a.push(["lvl", LVL[S.lvl]]); if (S.type) a.push(["type", TYP[S.type]]);   // түвшин, төрөл
    if (S.cat) a.push(["cat", CAT[S.cat] || S.cat]); if (S.payer) a.push(["payer", S.payer]);   // ангилал, төлөгч
    if (S.aimag) a.push(["aimag", regName(S.aimag)]); if (S.q) a.push(["q", "«" + S.q + "»"]);   // аймаг, хайлт
    return a.length ? `<div class="bx-act">${a.map(([k, t]) => `<button class="chip on" data-rm="${k}" aria-label="Шүүлтүүр арилгах">${E(t)} ✕</button>`).join("")}</div>` : "";   // мөр
  }
  const activeTxt = () => [`Хэсэг: ${VIEWS.find(v => v[0] === S.view)[1]}`, `Он: ${[...S.years].sort().join(", ")}`, `Гол он: ${S.fy}`, S.path.length && (S.view === "exp" || S.view === "rev") && `Ангилал: ${S.path.join(" › ")}`, S.lvl && `Түвшин: ${LVL[S.lvl]}`, S.type && `Төрөл: ${TYP[S.type]}`, S.cat && `Ангилал: ${CAT[S.cat] || S.cat}`, S.payer && `Төлөгч: ${S.payer}`, S.aimag && `Аймаг: ${regName(S.aimag)}`, S.q && `Хайлт: ${S.q}`].filter(Boolean);   // идэвхтэй шүүлтүүр (файлд бичнэ)

  // ---------- 9. Үндсэн зураг ----------
  function render() {
    const yrsSel = [...S.years].sort();                                       // сонгосон онууд
    if (!yrsSel.includes(S.fy)) S.fy = yrsSel.filter(FULL).at(-1) || yrsSel.at(-1) || LASTFULL;   // гол он сонгогдоогүй бол сүүлийнх
    host.innerHTML = `<main id="bx">
      <h2>📊 Төсвийн өгөгдөл — шүүж, задалж, татаж ав</h2>
      <p class="sub">Улсын орлого, зарлага, татаас, аймаг, сангуудыг нэг дор. График дээр дарахад бусад нь хамт шүүгдэнэ. Тоо бүр эх сурвалж, хугацаатай; ⚠ = албан задаргаа нийтлэгдээгүй.</p>
      <div class="btns bx-views" role="tablist">${VIEWS.map(([k, t]) => `<button class="btn${S.view === k ? " on" : ""}" aria-pressed="${S.view === k}" data-view="${k}">${t}</button>`).join("")}</div>
      <div class="bx-lay"><div>${filtersHTML()}</div><div class="bx-vis" id="bx-vis">${actHTML()}<p class="sub">Ачаалж байна…</p></div></div>
    </main>`;                                                                 // бүтэц
    wire();                                                                   // шүүлтүүрийн үйлдэл
    const v = $v();                                                           // графикийн сав
    v.innerHTML = actHTML();                                                  // идэвхтэй шүүлтүүрийн мөр
    v.querySelectorAll("[data-rm]").forEach(b => b.onclick = () => { const k = b.dataset.rm; if (k === "years") S.years = new Set(YEARS); else if (k === "path") S.path = []; else S[k] = ""; S.page = 0; render(); });   // чип арилгах
    try {                                                                     // хэсэг бүрийн зураг
      if (S.view === "exp" || S.view === "rev") viewTree(v);                  // мод
      else if (S.view === "sub") viewSub(v);                                  // татаас
      else if (S.view === "aim") { if (BX) viewAim(v); else loadBX().then(() => BX ? render() : v.insertAdjacentHTML("beforeend", `<div class="box bx-warn">⚠ data/bx.json ачаалагдсангүй.</div>`)); }   // аймаг (өгөгдөл хүлээнэ)
      else if (S.view === "fund") { if (BX) viewFund(v); else loadBX().then(() => BX ? render() : viewFund(v)); }   // сан
    } catch (e) { console.error(e); v.insertAdjacentHTML("beforeend", `<div class="box bx-warn">⚠ Зурахад алдаа гарлаа: ${E(e.message)}</div>`); }   // алдааг харуулна
  }
  const $v = () => document.getElementById("bx-vis");                         // графикийн сав
  function wire() {                                                           // шүүлтүүрийн үйлдлүүд
    host.querySelectorAll("[data-view]").forEach(b => b.onclick = () => { S.view = b.dataset.view; S.page = 0; S.sort = S.view === "fund" ? {k: "y", d: -1} : {k: "v", d: -1}; if (S.view === "rev" || S.view === "exp") S.path = []; render(); });   // хэсэг солих
    host.querySelectorAll("[data-yr]").forEach(b => b.onclick = () => { const y = b.dataset.yr; if (S.years.has(y) && S.years.size > 1) S.years.delete(y); else S.years.add(y); S.page = 0; render(); });   // он нэмэх/хасах
    host.querySelectorAll("[data-ya]").forEach(b => b.onclick = () => { const a = b.dataset.ya; S.years = new Set(a === "all" ? YEARS : a === "5" ? YEARS.slice(-5) : [S.fy]); render(); });   // оны товчлол
    const on = (id, f) => { const e = document.getElementById(id); if (e) e.onchange = () => { f(e.value); S.page = 0; render(); }; };   // сонголт өөрчлөгдөхөд
    on("bx-lvl", x => S.lvl = x); on("bx-type", x => S.type = x); on("bx-cat", x => S.cat = x); on("bx-pay", x => S.payer = x);   // татаас
    on("bx-aim", x => S.aimag = x); on("bx-met", x => S.metric = x);          // аймаг
    on("bx-cat2", x => { if (x) S.path = S.path.concat(x); else S.path = S.path.slice(0, -1); });   // мод: доош/дээш
    const q = document.getElementById("bx-q"); let t;                         // хайлт
    if (q) q.oninput = () => { clearTimeout(t); t = setTimeout(() => { S.q = q.value.trim(); S.page = 0; const pos = q.selectionStart; render(); const q2 = document.getElementById("bx-q"); if (q2) { q2.focus(); q2.setSelectionRange(pos, pos); } }, 300); };   // бичиж дуусахад шүүнэ, курсор хадгална
    const c = document.getElementById("bx-clr"); if (c) c.onclick = () => { Object.assign(S, {years: new Set(YEARS), fy: LASTFULL, path: [], q: "", type: "", lvl: "", cat: "", payer: "", aimag: "", page: 0, tyAll: false}); render(); };   // бүгдийг цэвэрлэх (R32-1: хүснэгт гол он руу)
  }
  const card = (id, h, sub = "") => `<div class="card"><h3>${h}</h3>${sub ? `<p class="sub">${sub}</p>` : ""}<div id="${id}"></div></div>`;   // графикийн карт
  const dlBtns = () => `<div class="bx-dl"><button class="btn" data-dl="xlsx">⬇ Excel (энэ хүснэгт)</button><button class="btn" data-dl="csv">⬇ CSV (энэ хүснэгт)</button><button class="btn" data-dl="full-xlsx">⬇ Excel (бүх өгөгдөл)</button><button class="btn" data-dl="full-csv">⬇ CSV (бүх өгөгдөл)</button></div>`;   // татах товчнууд
  function wireDl(v) { v.querySelectorAll("[data-dl]").forEach(b => b.onclick = () => doExport(b.dataset.dl)); }   // татах үйлдэл
  const kpi = (k, val, n) => `<div class="kpi"><div class="k">${k}</div><div class="v">${val}</div><div class="n">${n}</div></div>`;   // нэг KPI хавтан
  const yoyTxt = (yy, lbl) => yy == null || !isFinite(yy) ? "өмнөх онтой харьцуулах тоо алга" : `<span class="${yy >= 0 ? "up" : "dn"}">${yy >= 0 ? "▲" : "▼"} ${F(Math.abs(yy), 1)}%</span> ${lbl}`;   // жилийн өөрчлөлт

  // ---------- 10. Орлого / Зарлагын мод ----------
  function viewTree(v) {
    const side = S.view, yrs = [...S.years].sort(), fy = S.fy;                // тал, онууд, гол он
    const n = nodeAt(fy, side, S.path), rt = root(fy, side), par = S.path.length ? nodeAt(fy, side, S.path.slice(0, -1)) : null;   // одоогийн, үндэс, эцэг зангилаа
    const cm = colorMap(side, S.path), per = FT[Y2P[fy]];                     // өнгө, тухайн хугацаа
    const bc = [side === "exp" ? "Нийт зарлага" : "Нийт орлого", ...S.path];  // замын нэрс
    if (!BX) loadBX().then(() => { if ((S.view === "exp" || S.view === "rev") && BX?.notes) render(); });   // R37-2: bx.json-д мөрийн тайлбар (notes) байвал дахин зурна
    v.insertAdjacentHTML("beforeend", `<div class="card"><div class="bx-bc" aria-label="Зам">${bc.map((t, i) => i < bc.length - 1 ? `<button data-bc="${i}">${E(t)}</button> ›` : `<b>${E(t)}</b>`).join(" ")}</div>
      <div class="kpis" id="bx-kpi"></div><p class="fnote" id="bx-ksrc"></p></div>
      <div class="bx-2">${card("bx-tm", "🧩 Юунаас бүрдэх вэ — " + E(YL(fy)), "Нүд дээр дарвал доош задарна. Талбай = дүн.")}${card("bx-st", "📅 Он бүрээр", "Баганын хэсэг дээр дарвал тэр ангилал руу орно; оныг дарвал гол он болно.")}</div>
      <div class="card"><h3 id="bx-tth">📋 Хүснэгт</h3><p class="sub" id="bx-tsub"></p><div id="bx-tb"></div>${dlBtns()}</div>`);   // бүтэц
    v.querySelectorAll("[data-bc]").forEach(b => b.onclick = () => { S.path = S.path.slice(0, +b.dataset.bc); S.page = 0; render(); });   // замаар буцах
    wireDl(v);                                                                // татах
    // KPI
    const k = document.getElementById("bx-kpi");                              // KPI сав
    if (!n) { k.innerHTML = `<div class="box bx-warn">⚠ ${E(YL(fy))} онд «${E(S.path.at(-1))}» ангилал энэ модонд алга (ангилал жил бүр өөр байж болно). Өөр он сонгох эсвэл дээш буцна уу.</div>`; }   // зангилаа алга
    else k.innerHTML = kpi(`${E(n.n)} · ${E(per?.label || fy)}`, TN(n.v), yoyTxt(n.yoy, `өмнөх оны мөн үеэс (${TN(n.pv)})`)) +   // дүн + өсөлт
      kpi("Эцэг ангилалд эзлэх хувь", par && par.v ? PC(100 * n.v / par.v) : "100%", par ? `«${E(par.n)}» ${TN(par.v)}-ийн` : "хамгийн дээд түвшин") +   // эцэгт эзлэх
      kpi(`Нийт ${side === "exp" ? "зарлагад" : "орлогод"} эзлэх хувь`, rt?.v ? PC(100 * n.v / rt.v) : "—", `нийт ${TN(rt?.v)}`) +   // нийтэд эзлэх
      kpi("Дэд ангилал", String(kidsOf(n).length || "—"), kidsOf(n).length ? "доош задарна ↓" : "⚠ цааш задлаагүй");   // хүүхдийн тоо
    const bal = side === "rev" ? balOf(fy) : null, ex = side === "rev" ? root(fy, "exp") : null;   // R12-1: зарцуулж болох орлого ба нийт зарлага (гол он)
    const dv = bal && ex && isFinite(bal.v) && isFinite(ex.v) ? bal.v - ex.v : null;   // R12-1: тэнцэл = зарцуулж болох орлого − зарлага
    if (n && side === "rev") k.insertAdjacentHTML("beforeend", kpi(`Төсвийн тэнцэл · ${E(per?.label || fy)}`, dv == null ? "—" : `<span class="${dv < 0 ? "neg" : "pos"}">${TN(dv)}</span>`,   // R12-1: 5 дахь карт — алдагдал/ашиг
      dv == null ? "⚠ энэ онд зарцуулж болох орлого эсвэл зарлагын тоо алга" : `Зарцуулж болох (тэнцвэржүүлсэн) орлого ${F(bal.v, 0)} − Зарлага ${F(ex.v, 0)} = Тэнцэл ${F(dv, 0)} тэрбум ₮`));   // R12-1: томьёо ижил өгөгдлөөс
    document.getElementById("bx-ksrc").innerHTML = `Эх сурвалж: ${E(srcOf(n, fy))} · ${E(per?.label || fy)}${flag(n)}` + (noteOf(n) ? `<br>ⓘ ${E(noteOf(n))}` : "") +   // KPI-ийн эх сурвалж; R37-2: сонгосон зангилааны тайлбар
      (side === "rev" ? `<br>«Тэнцвэржүүлсэн орлого» = сангууд (Ирээдүйн өв сан, Тогтворжуулалтын сан, Хуримтлалын сан) руу хуулиар заавал хийх мөнгийг хассан, зарцуулж болох орлого.${bal && rt?.v ? ` Нийт орлого ${F(rt.v, 0)} − сангууд руу ${F(rt.v - bal.v, 0)} = ${F(bal.v, 0)} тэрбум ₮. Төсвийн тэнцлийг (алдагдал) энэ орлогоос тооцдог.` : ""}` : "");   // R12-1: тайлбар + хасалт
    // Treemap
    const tm = document.getElementById("bx-tm"), ks = kidsOf(n);              // талбайн графикийн сав, хүүхдүүд
    if (n && ks.length) {                                                     // задаргаатай бол
      treemap(tm, ks.map(c => ({n: c.n, v: c.v, c: colOf(cm(c.n)), lab: TN(c.v), tip: `<b>${E(c.n)}</b><br>${TN(c.v)} · ${n.v ? PC(100 * c.v / n.v) : ""}${flag(c)}${c.key === BALK ? "<br>сангууд руу хуулиар заавал хийх мөнгийг хассан, зарцуулж болох орлого" : ""}${c.stop ? "<br>⚠ цааш задлаагүй" : ""}`})), d => { S.path = S.path.concat(d.n); S.page = 0; render(); });   // дарвал доош (задаргаагүй бол ⚠ шалтгаан харагдана)
      const neg = ks.filter(c => c.v < 0);                                    // хасах дүнтэй хүүхэд
      if (neg.length) tm.insertAdjacentHTML("beforeend", `<p class="fnote">Хасах дүн (талбайд ороогүй): ${neg.map(c => `${E(c.n)} ${TN(c.v)}`).join("; ")}</p>`);   // хасах дүнг бичнэ
      const sum = ks.reduce((a, c) => a + c.v, 0);                            // хүүхдийн нийлбэр
      if (n.v && Math.abs(sum - n.v) / Math.abs(n.v) > .02) tm.insertAdjacentHTML("beforeend", `<p class="fnote">⚠ Дэд дүнгийн нийлбэр ${TN(sum)} нь ${TN(n.v)}-тэй тэнцэхгүй: зарим мөр өөр эх сурвалжаас (жишээ нь улсын/орон нутгийн төсвийн тайлан), эсвэл нэгтгэхэд хасагддаг дотоод шилжүүлэг.</p>`);   // зөрүүг тайлбарлана
    } else tm.innerHTML = `<div class="box bx-warn">⚠ <b>Цааш задаргаа алга.</b> ${E(n?.stop || "Эх сурвалж энэ мөрийг дэд ангилалд задлаагүй.")}</div>`;   // зогсох шалтгаан
    // Он бүрийн багана
    const top = Object.entries(Object.fromEntries(yrs.flatMap(y => kidsOf(nodeAt(y, side, S.path)).map(c => [c.n, cm(c.n)])))).filter(([, i]) => i);   // өнгөтэй хүүхдүүд
    const cols = yrs.map(y => {                                               // он бүрийн багана
      const nn = nodeAt(y, side, S.path), kk = kidsOf(nn);                    // тухайн оны зангилаа
      const segs = kk.length ? COL.map((_, i) => { const c = kk.find(q => cm(q.n) === i + 1); return c ? {k: c.n, v: c.v, c: COL[i], tip: `<b>${E(c.n)}</b> · ${YL(y)}<br>${TN(c.v)}${flag(c)}`} : null; }).filter(Boolean) : [];   // өнгөтэй хэсгүүд
      const oth = kk.filter(q => !cm(q.n) && q.v > 0).reduce((a, q) => a + q.v, 0);   // бусад
      if (oth > 0) segs.push({k: "", v: oth, c: OTH, tip: `<b>Бусад</b> · ${YL(y)}<br>${TN(oth)}`});   // бусад хэсэг
      if (!kk.length && nn) segs.push({k: "", v: nn.v, c: OTH, tip: `<b>${E(nn.n)}</b> · ${YL(y)}<br>${TN(nn.v)} (задаргаагүй)`});   // задаргаагүй бол бүтэн
      return {y, segs, tip: `<b>${YL(y)}</b>: ${nn ? TN(nn.v) : "энэ ангилал алга"}${nn?.yoy != null ? ` · ${nn.yoy >= 0 ? "▲" : "▼"}${F(Math.abs(nn.yoy), 1)}%` : ""}<br><span class="sub">${E(FT[Y2P[y]]?.label || y)}</span>`};   // баганын tooltip
    });
    const st = document.getElementById("bx-st");                              // сав
    stackBars(st, cols, d => { if (d.k) { S.path = S.path.concat(d.k); S.page = 0; render(); } else { S.fy = d.y; render(); } }, y => { S.fy = y; render(); });   // зурна
    st.insertAdjacentHTML("beforeend", `<div class="bx-lg">${top.map(([nm, i]) => `<span data-lg="${E(nm)}"><i class="bx-c${i}"></i>${E(nm)}</span>`).join("")}${cols.some(c => c.segs.some(s => !s.k)) ? `<span><i class="bx-c0"></i>Бусад / задаргаагүй</span>` : ""}</div><p class="fnote">Тэрбум ₮ · Эх сурвалж: ${E(FT[Y2P[fy]]?.src || "ҮСХ")}${E(starNote(yrs))}</p>`);   // тайлбар + эх (R12-7: дутуу оны сарын хүрээ)
    st.querySelectorAll("[data-lg]").forEach(s => s.onclick = () => { S.path = S.path.concat(s.dataset.lg); S.page = 0; render(); });   // тайлбар дээр дарвал доош
    // Хүснэгт: хайлттай бол бүх модноос, эс бөгөөс одоогийн түвшний хүүхдүүд
    const tb = document.getElementById("bx-tb"), yc = yrs.slice(-8);          // хүснэгтийн сав, харуулах онууд (дэлгэцэнд ≤8; файлд бүгд)
    if (S.q) {                                                                // хайлт
      const ql = S.q.toLowerCase(), hits = walk(rt, [], []).filter(o => o.n.n.toLowerCase().includes(ql) || (o.n.reg || "") === S.q);   // нэр/РД тохирсон зангилаа
      document.getElementById("bx-tth").textContent = `🔎 «${S.q}» — ${YL(fy)} оны модноос ${hits.length} мөр`;   // гарчиг
      document.getElementById("bx-tsub").textContent = "Мөр дээр дарвал тэр ангилал руу шууд очно.";   // тайлбар
      table(tb, {title: `Хайлт «${S.q}» ${fy}`, cols: [{k: "n", t: "Нэр", f: (x, r) => coLnk(x, r.reg)}, {k: "path", t: "Зам (ангилал)"}, {k: "v", t: `${YL(fy)}, тэрбум ₮`, n: 1, f: x => F(x)}, {k: "src", t: "Эх сурвалж"}],
        rows: hits.map(o => ({n: o.n.n, reg: o.n.reg || "", path: o.path.join(" › "), _p: o.path.slice(1), v: o.n.v, src: srcOf(o.n, fy) + flag(o.n)})), go: r => { S.path = r._p.concat(r.n); S.q = ""; S.page = 0; render(); }});   // хайлтын хүснэгт
    } else {                                                                  // энгийн хүснэгт
      const names = [...new Set(yrs.flatMap(y => kidsOf(nodeAt(y, side, S.path)).map(c => c.n)))];   // бүх онд гарсан хүүхдүүд
      const rowsT = (names.length ? names : [n?.n].filter(Boolean)).map(nm => {   // мөр бүр
        const r = {n: nm, reg: ""};                                           // нэр
        yrs.forEach(y => { const c = names.length ? nodeAt(y, side, S.path.concat(nm)) : nodeAt(y, side, S.path); r["y" + y] = c ? c.v : null; if (c?.reg) r.reg = c.reg; });   // он бүрийн дүн
        const cf = names.length ? nodeAt(fy, side, S.path.concat(nm)) : n;   // гол оны зангилаа
        r.v = cf?.v ?? null; r.sh = cf && n?.v ? 100 * cf.v / n.v : null; r.w = cf?.stop ? "⚠ " + cf.stop : cf ? (kidsOf(cf).length ? "↓ задарна" : "") : "энэ онд алга"; r.fl = flag(cf).trim();   // гол он, хувь, тэмдэглэл
        return r;                                                             // мөр
      });
      document.getElementById("bx-tth").textContent = `📋 ${n?.n || bc.at(-1)} — дэд ангилал, тэрбум ₮`;   // гарчиг
      document.getElementById("bx-tsub").textContent = `Мөр дээр дарвал доош задарна. Дэлгэцэнд сүүлийн ${yc.length} он; Excel/CSV файлд сонгосон бүх он. Эх сурвалж: ${FT[Y2P[fy]]?.src || "ҮСХ"}.`;   // тайлбар
      table(tb, {title: `${side === "exp" ? "Зарлага" : "Орлого"} — ${bc.join(" › ")}`,
        cols: [{k: "n", t: "Ангилал", f: (x, r) => coLnk(x, r.reg)}, ...yc.map(y => ({k: "y" + y, t: YH(y), n: 1, f: x => F(x)})), {k: "sh", t: `Хувь ${YL(fy)}`, n: 1, f: x => PC(x)}, {k: "fl", t: "Төрөл"}, {k: "w", t: "Задаргаа / ⚠ шалтгаан", f: x => `<span class="sub">${E(x)}</span>`}],
        rows: rowsT, go: names.length ? r => { S.path = S.path.concat(r.n); S.page = 0; render(); } : null});   // хүснэгт
      const nts = names.map(nm => nodeAt(fy, side, S.path.concat(nm))).filter(c => c && noteOf(c)), hot = nts.filter(isX), cold = nts.filter(c => !isX(c));   // R37-2: тайлбартай дэд мөрүүд (гол он): зөрүүтэй нь шууд, бусад нь эвхмэл
      const ntP = c => `<p class="fnote">ⓘ <b>${E(c.n)}</b>: ${E(noteOf(c))}</p>`;   // R37-2: нэг мөрийн тайлбар
      if (nts.length) tb.insertAdjacentHTML("afterend", hot.map(ntP).join("") + (hot.length ? `<p class="fnote"><button class="chip" data-bxsub="1">💸 Татаас харагдац руу →</button></p>` : "") + (cold.length ? `<details class="fnote"><summary>ⓘ Мөрүүдийн тайлбар (${cold.length})</summary>${cold.map(ntP).join("")}</details>` : ""));   // R37-2: хүснэгтийн доор (хуудас/эрэмбэ солиход арилахгүй)
      v.querySelectorAll("[data-bxsub]").forEach(b => b.onclick = () => { S.view = "sub"; S.page = 0; render(); });   // R37-2: 💸 Татаас руу шилжинэ
      CUR.allCols = [{k: "n", t: "Ангилал"}, {k: "reg", t: "РД"}, ...yrs.map(y => ({k: "y" + y, t: YL(y) + " (тэрбум ₮)", n: 1})), {k: "sh", t: `Хувь ${fy} (%)`, n: 1}, {k: "fl", t: "Төрөл"}, {k: "w", t: "Задаргаа / шалтгаан"}];   // файлд бүх он
    }
  }

  // ---------- 11. Татаас ----------
  function subFilt(r, skip = "") {                                            // татаасын мөр шүүлтүүрт тохирох уу (skip = энэ шүүлтүүрийг алгасна — cross-filter)
    if (!S.years.has(r.y)) return false;                                      // он
    if (skip !== "lvl" && S.lvl && r.lvl !== S.lvl) return false;             // түвшин
    if (skip !== "type" && S.type && r.type !== S.type && !(S.type === "state" && r.type === "fund")) return false;   // төрөл (R32-1: «Төрийн өмчит» = ЭЗА 2121 тул НДС-ийг багтаана)
    if (skip !== "cat" && S.cat && r.cat !== S.cat) return false;             // ангилал
    if (skip !== "payer" && S.payer && r.payer !== S.payer) return false;     // төлөгч
    if (skip !== "aimag" && S.aimag && (r.lvl !== "loc" || regOfPayer(r.payer) !== S.aimag)) return false;   // аймаг (зөвхөн орон нутгийн төлөгч)
    if (S.q) { const q = S.q.toLowerCase(); if (!(r.n.toLowerCase().includes(q) || r.reg === S.q || (r.payer || "").toLowerCase().includes(q))) return false; }   // хайлт
    return true;                                                              // тохирно
  }
  function viewSub(v) {
    if (!BX) loadBX().then(() => { if (S.view === "sub" && BX) render(); });  // аймгийн нэрс (шүүлтүүр) — дараа нь дахин зурна
    const yrs = [...S.years].sort(), fy = S.fy, Y = SR.years?.[fy];           // онууд, гол он, тухайн оны өгөгдөл
    const anyF = S.type || S.lvl || S.cat || S.payer || S.aimag || S.q;       // нарийн шүүлтүүр байна уу
    const catSum = !anyF && Y?.total != null && Y.local?.total != null ? ` · улсын ${F(Y.total, 0)} + орон нутгийн ${F(Y.local.total, 0)} = <b>${F(Y.total + Y.local.total, 0)} тэрбум ₮</b>` : "";   // 55: ангиллын мөрүүд улсын ба орон нутгийн татаасыг хамтад нь харуулдгийг тоогоор (шүүлтгүй үед)
    const catLvl = {nat: "улсын төсвийн татаас", loc: "орон нутгийн төсвийн татаас"}[S.lvl] || "улсын + орон нутгийн төсвийн татаас";   // 55: гарчиг түвшний шүүлтүүрт тохирно
    v.insertAdjacentHTML("beforeend", `<div class="card"><div class="kpis" id="bx-kpi"></div><p class="fnote" id="bx-ksrc"></p></div>
      <div class="bx-2">${card("bx-st", "📅 Татаас он бүрээр (албан дүн)", "Хэсэг дээр дарвал тэр төрлөөр шүүнэ; оныг дарвал гол он болно.")}${card("bx-catc", "🏷 Ангиллаар — " + catLvl + " · " + YL(fy), "Тэрбум ₮" + catSum + ". Саарал «Нэргүй» мөр = эх сурвалж хүлээн авагчаар нэрлээгүй хэсэг; шар = тайлбаргүй зөрүү. Өнгөт мөр дээр дарвал шүүнэ.")}</div>
      <div class="bx-2">${card("bx-payc", "🏛 Хэн олгосон (яам / аймаг) — " + YL(fy), "Тэрбум ₮ · дарвал шүүнэ.")}${card("bx-aimc", "🗺 Орон нутгийн татаас аймгаар — " + YL(fy), "Шилэн дансны 5 сая ₮+ гүйлгээ. Дарвал шүүнэ.")}</div>
      <div class="card"><h3>📋 Хүлээн авагчид</h3><p class="sub">«Хөтөлбөр» = Сангийн яамны тайлангийн албан дүн; «Хүлээн авагч» = Шилэн дансаар хэнд очсон. Нэр дээр дарвал тэр байгууллагын төрөөс авсан бүх төлбөр нээгдэнэ.</p><div class="bx-yr" id="bx-tby"><button class="chip${S.tyAll ? "" : " on"}" aria-pressed="${!S.tyAll}" data-tya="0">Зөвхөн ${YL(fy)}</button><button class="chip${S.tyAll ? " on" : ""}" aria-pressed="${!!S.tyAll}" data-tya="1">Сонгосон бүх он (${yrs.length})</button></div><div id="bx-tb"></div>${dlBtns()}</div>`);   // бүтэц
    wireDl(v);                                                                // татах
    // KPI: албан дүн (шүүлтүүргүй) эсвэл нэрлэгдсэн мөрийн нийлбэр (шүүлттэй)
    const k = document.getElementById("bx-kpi"), py = String(+fy - 1), P = SR.years?.[py];   // KPI сав, өмнөх он
    const named = SUBROWS.filter(r => r.y === fy && !r.sub && subFilt(r));    // гол оны нэрлэгдсэн мөр (хөтөлбөр + орон нутаг)
    const natR = SUBROWS.filter(r => r.y === fy && !r.sub && r.lvl === "nat"), vs = f => natR.filter(f).reduce((a, r) => a + (r.v || 0), 0);   // R32-1: улсын мөрүүд, нөхцөлтэй нийлбэр
    const fundV = vs(r => r.type === "fund");                                 // R32-1: Нийгмийн даатгалын санд (НДС)
    if (!Y) k.innerHTML = `<div class="box bx-warn">⚠ ${E(fy)} оны татаасын задаргаа: ${E(SR.missing?.[fy] || "олдоогүй")}</div>`;   // он алга
    else if (!anyF) k.innerHTML = kpi(`Улсын төсвийн татаас · ${YL(fy)}`, TN(Y.total), P?.total ? yoyTxt(100 * (Y.total / P.total - 1), `${py} оноос (${TN(P.total)})`) : "өмнөх оны тоо алга") +   // нийт
      kpi("Төрийн өмчит байгууллагад", TN(Y.state), (Y.state != null && Y.total ? PC(100 * Y.state / Y.total) + " · ЭЗА 2121" : "задаргаа алга") + (fundV ? ` · үүнээс НДС ${TN(fundV)}` : "")) +   // төр (R32-1: үүнээс Нийгмийн даатгалын сан)
      kpi("Хувийн хэвшилд", TN(Y.private), Y.private != null && Y.total ? PC(100 * Y.private / Y.total) + " · ЭЗА 2122" : "задаргаа алга") +   // хувь
      kpi("Орон нутгийн төсвийн татаас", TN(Y.local?.total), "аймаг, нийслэлийн өөрийн төсвөөс (тусдаа)");   // орон нутаг
    else { const sm = named.reduce((a, r) => a + (r.v || 0), 0); k.innerHTML = kpi(`Шүүлтэд тохирох · ${YL(fy)}`, TN(sm), `${named.length} нэрлэгдсэн мөрийн нийлбэр`) + kpi("Улсын төсвийн нийт татаас", TN(Y.total), "шүүлтгүй албан дүн") + kpi("Эзлэх хувь", Y.total ? PC(100 * sm / (Y.total + (Y.local?.total || 0))) : "—", "улсын + орон нутгийн нийт татаасад"); }   // шүүлттэй
    const RN = !anyF && subRest(fy, "nat");                                   // R32-1: улсын нийтийн бүрэлдэхүүн (шүүлтгүй үед)
    const kParts = RN ? [{n: "Нийгмийн даатгалын сан", v: fundV}, {n: "бусад төрийн өмчит (нэрлэгдсэн)", v: vs(r => r.type === "state")}, {n: "хувийн хэвшил (нэрлэгдсэн)", v: vs(r => r.type === "private")}, ...RN.rest.map(r => ({n: {_us: "нэрлээгүй төрийн өмчит", _up: "нэрлээгүй хувийн хэвшил", _nat: "нэрлээгүй", _gap: "тайлбаргүй зөрүү ⚠"}[r.k] || r.n, v: r.v, gap: r.gap}))].filter(p => Math.abs(p.v) > .05) : [];   // гишүүд (0-ийг хасна)
    const cons = !anyF && Y ? walk(root(fy, "exp"), [], []).find(o => o.n.key === "Subsidies to public enterprises") : null;   // R37-2: нэгдсэн төсвийн (Зарлага харагдац) «Төрийн өмчит компанид олгох татаас» зангилаа
    if (cons && isFinite(cons.n.v)) {                                         // R37-2: тэр зангилаа байвал KPI-ийн доор 1 мөр
      const vq = cons.n.vs_subs || {}, nat = vq.nat ?? Y.total, loc = vq.loc ?? Y.local?.total;   // улсын ба орон нутгийн татаас (analysis-ийн тооцоо, эс бол энэ оны албан дүн)
      const out = vq.net_out ?? (nat != null && loc != null ? nat + loc - cons.n.v : null);   // нэгдсэн төсөвт хасагдсан дотоод шилжүүлэг (ихэвчлэн НДС)
      k.insertAdjacentHTML("afterend", `<p class="fnote">ⓘ Нэгдсэн төсвөөр (📊 Зарлага харагдац) «${E(cons.n.n)}» <b>${F(cons.n.v, 1)}</b>${out != null ? ` = улсын ${F(nat, 1)} + орон нутгийн ${F(loc, 1)} − ${F(out, 1)}: ялгаа нь улсаас Нийгмийн даатгалын санд өгсөн татаас${fundV && Math.abs(fundV - out) >= .05 ? ` (НДС-ийн мөр ${F(fundV, 1)})` : ""} — төрийн дотоод шилжүүлэг тул нэгдсэн төсөвт хасагддаг` : ""}. <button class="chip" data-bxcons="1">Зарлага руу →</button></p>`);   // R37-2: 2 харагдацын тоог холбоно
      v.querySelector("[data-bxcons]").onclick = () => { S.view = "exp"; S.path = cons.path.slice(1).concat(cons.n.n); S.page = 0; render(); };   // R37-2: тэр мөр рүү шууд очно
    }
    if (kParts.length > 1) k.insertAdjacentHTML("afterend", sumLine(kParts, RN));   // R32-1: «НДС + … = Нийт» мөр KPI доор (ганц гишүүнтэй бол утгагүй)
    document.getElementById("bx-ksrc").innerHTML = Y ? `Эх сурвалж: ${E(Y.src)}${Y.note ? `<br>⚠ ${E(Y.note)}` : ""}` : "";   // эх сурвалж, анхааруулга
    // Он бүрийн багана: төрийн өмчит / хувийн / орон нутаг
    const segC = {state: COL[0], private: COL[1], loc: COL[2]};               // хэсгийн өнгө
    const cols = yrs.map(y => { const Q = SR.years?.[y]; if (!Q) return {y, segs: [], tip: `<b>${y}</b>: ⚠ ${E(SR.missing?.[y] || "задаргаа олдоогүй")}`};   // он алга
      const segs = [];                                                        // хэсгүүд
      if (Q.state != null) segs.push({k: "state", v: Q.state, c: segC.state, on: S.type === "state", tip: `<b>Төрийн өмчит</b> · ${y}<br>${TN(Q.state)}`});   // төр
      if (Q.private != null) segs.push({k: "private", v: Q.private, c: segC.private, on: S.type === "private", tip: `<b>Хувийн хэвшил</b> · ${y}<br>${TN(Q.private)}`});   // хувь
      if (Q.state == null && Q.total != null) segs.push({k: "", v: Q.total, c: OTH, tip: `<b>Улсын төсөв (төр/хувь задлаагүй)</b> · ${y}<br>${TN(Q.total)}`});   // задаргаагүй
      if (Q.local?.total != null) segs.push({k: "loc", v: Q.local.total, c: segC.loc, on: S.lvl === "loc", tip: `<b>Орон нутгийн төсөв</b> · ${y}<br>${TN(Q.local.total)}`});   // орон нутаг
      return {y, segs, tip: `<b>${YL(y)}</b>: улсын ${TN(Q.total)} + орон нутгийн ${TN(Q.local?.total)}`}; });   // баганын tooltip
    const st = document.getElementById("bx-st");                              // сав
    stackBars(st, cols, d => { if (d.k === "loc") { S.lvl = S.lvl === "loc" ? "" : "loc"; S.type = ""; } else if (d.k) { S.type = S.type === d.k ? "" : d.k; S.lvl = S.type ? "nat" : ""; } S.fy = d.y; S.page = 0; render(); }, y => { S.fy = y; render(); });   // дарвал шүүнэ
    st.insertAdjacentHTML("beforeend", `<div class="bx-lg"><span data-t="state"><i class="bx-c1"></i>Төрийн өмчит (улсын)</span><span data-t="private"><i class="bx-c2"></i>Хувийн хэвшил (улсын)</span><span data-t="loc"><i class="bx-c3"></i>Орон нутгийн төсөв</span><span><i class="bx-c0"></i>Задаргаагүй</span></div><p class="fnote">Тэрбум ₮. Нэгдсэн төсөвт Нийгмийн даатгалын санд өгсөн татаас хасагддаг тул ҮСХ-ны «татаас» мөр эндээс бага. 2013–2016: ⚠ задаргаа олдоогүй.${starNote(yrs) ? " " + E(starNote(yrs).slice(3)) + "." : ""}</p>`);   // тайлбар (R12-7: дутуу оны сарын хүрээ)
    st.querySelectorAll("[data-t]").forEach(s => s.onclick = () => { const t = s.dataset.t; if (t === "loc") { S.lvl = S.lvl === "loc" ? "" : "loc"; S.type = ""; } else { S.type = S.type === t ? "" : t; } S.page = 0; render(); });   // тайлбараар шүүнэ
    // Ангиллаар (cat шүүлтүүрийг алгасаж бусдыг хэрэглэнэ → cross-filter)
    const byCat = {}; SUBROWS.filter(r => r.y === fy && !r.sub && subFilt(r, "cat")).forEach(r => byCat[r.cat] = (byCat[r.cat] || 0) + (r.v || 0));   // ангилал → нийлбэр
    const catRows = Object.entries(byCat).sort((a, b) => b[1] - a[1]).map(([c, s]) => ({k: c, n: CAT[c] || c, v: s, lab: F(s, s >= 100 ? 0 : 1), c: S.cat === c ? "var(--c1)" : "color-mix(in srgb,var(--c1) 55%,var(--card))", on: S.cat === c, tip: `<b>${E(CAT[c] || c)}</b><br>${TN(s)}`}));   // мөрүүд
    const RC = !(S.type || S.payer || S.aimag || S.q) && subRest(fy, S.lvl);  // R32-1: шүүлтгүй үед албан нийт хүртэл нөхнө (түвшинг хүндэтгэнэ)
    if (RC) catRows.push(...RC.rest.map(restBar));                           // R32-1: нэрлэгдээгүй ба тайлбаргүй зөрүүний мөрүүд (доор нь)
    const ce = document.getElementById("bx-catc"); if (catRows.length) rankBars(ce, catRows, d => { if (d.k.startsWith("_")) return; S.cat = S.cat === d.k ? "" : d.k; S.page = 0; render(); }); else ce.innerHTML = `<p class="sub">⚠ Энэ онд нэрлэгдсэн мөр алга.</p>`;   // зурна (саарал мөр шүүхгүй)
    if (RC && catRows.length) ce.insertAdjacentHTML("beforeend", sumLine(catRows, RC));   // R32-1: «A + B + … = Нийт» мөр
    // Хэн олгосон
    const byP = {}; SUBROWS.filter(r => r.y === fy && !r.sub && subFilt(r, "payer")).forEach(r => byP[r.payer || "—"] = (byP[r.payer || "—"] || 0) + (r.v || 0));   // төлөгч → нийлбэр
    const pAll = Object.entries(byP).sort((a, b) => b[1] - a[1]);            // бүх олгогч (их → бага)
    const pRows = pAll.slice(0, 12).map(([p, s]) => ({k: p, n: p, v: s, lab: F(s, s >= 100 ? 0 : 1), c: S.payer === p ? "var(--c2)" : "color-mix(in srgb,var(--c2) 55%,var(--card))", on: S.payer === p, tip: `<b>${E(p)}</b><br>${TN(s)}`}));   // эхний 12
    if (pAll.length > 12) pRows.push(restBar({k: "_oth", n: `Бусад ${pAll.length - 12} олгогч`, v: pAll.slice(12).reduce((a, p) => a + p[1], 0)}, {tip: `<b>Бусад ${pAll.length - 12} олгогч</b><br>${pAll.slice(12).map(p => `${E(p[0])} ${TN(p[1])}`).join("<br>")}`}));   // R32-1: 12-оос доош олгогчдыг нэгтгэнэ
    const RP = !(S.type || S.cat || S.aimag || S.q) && subRest(fy, S.lvl);   // R32-1: шүүлтгүй үед албан нийт хүртэл нөхнө
    if (RP) pRows.push(...RP.rest.map(restBar));                            // R32-1: нэрлэгдээгүй ба зөрүү
    const pe = document.getElementById("bx-payc"); if (pRows.length) rankBars(pe, pRows, d => { if (d.k.startsWith("_")) return; S.payer = S.payer === d.k ? "" : d.k; S.page = 0; render(); }); else pe.innerHTML = `<p class="sub">⚠ Энэ онд нэрлэгдсэн мөр алга.</p>`;   // зурна (саарал мөр шүүхгүй)
    if (RP && pRows.length) pe.insertAdjacentHTML("beforeend", sumLine(pRows, RP));   // R32-1: нийлбэрийн мөр
    // Аймгаар (орон нутгийн төлөгч)
    const byA = {}; SUBROWS.filter(r => r.y === fy && r.lvl === "loc" && subFilt(r, "aimag")).forEach(r => { const id = regOfPayer(r.payer); if (id) byA[id] = (byA[id] || 0) + (r.v || 0); });   // аймаг → нийлбэр
    const ae = document.getElementById("bx-aimc");                            // сав
    if (BX && Object.keys(byA).length) { tileMap(ae, byA, S.aimag, d => { S.aimag = S.aimag === d.id ? "" : d.id; S.page = 0; render(); }); ae.insertAdjacentHTML("beforeend", `<p class="fnote">${Object.entries(byA).sort((a, b) => b[1] - a[1]).map(([id, s]) => `${E(regName(id))} ${TN(s)}`).join(" · ")}. Саарал = энэ онд 5 сая ₮+ татаасын гүйлгээ олдоогүй.</p>`); }   // зураг + жагсаалт
    else ae.innerHTML = `<p class="sub">${BX ? "⚠ Энэ онд орон нутгийн татаасын нэрлэгдсэн гүйлгээ алга (зөвхөн 2023, 2025 он Шилэн дансаар задлагдсан)." : "Ачаалж байна…"}</p>`;   // хоосон
    // Хүснэгт
    const rows = SUBROWS.filter(r => subFilt(r) && (S.tyAll || !r.y || r.y === fy)).map(r => ({...r, lvlT: LVL[r.lvl], typeT: TYP[r.type] || r.type, catT: CAT[r.cat] || r.cat}))   // R32-1: анх зөвхөн гол он (R27-8)
      .sort((a, b) => (!a.y) - (!b.y) || String(b.y).localeCompare(String(a.y)));   // он тодорхойгүйг сүүлд, шинэ он эхэнд (тэнцүү дүнд)
    v.querySelectorAll("[data-tya]").forEach(b => b.onclick = () => { S.tyAll = b.dataset.tya === "1"; S.page = 0; render(); });   // хүснэгтийн он: гол он / бүх он
    table(document.getElementById("bx-tb"), {title: "Татаас — хүлээн авагчид" + (S.tyAll ? "" : " · " + YL(fy)),   // гарчиг (R32-1: гол он)
      cols: [{k: "n", t: "Нэр", f: (x, r) => coLnk(x, r.reg) + (r.sub ? ` <span class="tag">Шилэн данс</span>` : "")}, {k: "v", t: "Тэрбум ₮", n: 1, f: x => F(x, 2)}, {k: "y", t: "Он", f: x => x ? E(x) : "он тодорхойгүй"}, {k: "typeT", t: "Төрөл"}, {k: "catT", t: "Ангилал"}, {k: "payer", t: "Олгосон"}, {k: "lvlT", t: "Түвшин"}, {k: "kind", t: "Мөрийн төрөл"}],   // баганууд (R32-1: он алга бол «он тодорхойгүй»)
      rows, go: r => { if (r.lvl === "loc" && regOfPayer(r.payer)) S.aimag = regOfPayer(r.payer); else S.cat = r.cat; S.page = 0; render(); }});   // хүснэгт
    CUR.allCols = [{k: "y", t: "Он"}, {k: "n", t: "Нэр"}, {k: "reg", t: "РД"}, {k: "v", t: "Дүн (тэрбум ₮)", n: 1}, {k: "plan", t: "Төлөвлөгөө (тэрбум ₮)", n: 1}, {k: "typeT", t: "Төрөл"}, {k: "catT", t: "Ангилал"}, {k: "payer", t: "Олгосон"}, {k: "lvlT", t: "Түвшин"}, {k: "kind", t: "Мөрийн төрөл"}, {k: "src", t: "Эх сурвалж"}, {k: "note", t: "Тайлбар"}];   // файлд бүх багана
  }

  // ---------- 12. Аймгаар ----------
  function viewAim(v) {
    const M = BX.metrics[S.metric] || Object.values(BX.metrics)[0], yrs = [...S.years].sort().filter(y => M.times.includes(y));   // хэмжүүр, тохирох онууд
    const fy = M.times.includes(S.fy) ? S.fy : M.times.at(-1), fi = M.times.indexOf(fy);   // гол он (хэмжүүрт байгаа)
    const val = id => M.v[id]?.[fi] ?? null, regs = BX.regions;               // тухайн оны утга
    v.insertAdjacentHTML("beforeend", `<div class="card"><div class="kpis" id="bx-kpi"></div><p class="fnote">${E(M.note)} Эх сурвалж: ${E(M.src)} (${E(M.src_unit)}) · <a href="${M.url}" target="_blank" rel="noopener">data.1212.mn</a></p></div>
      <div class="bx-2">${card("bx-map", "🗺 " + E(M.title) + " — " + fy, "Бүдүүвч зураг (жинхэнэ хил биш). Аймаг дээр дарвал бусад график тэр аймгаар шүүгдэнэ.")}${card("bx-rk", "📊 Эрэмбэ — " + fy, "Дарвал сонгоно.")}</div>
      ${card("bx-st", "📅 " + E(S.aimag ? regName(S.aimag) : "Улсын дүн") + " — он бүрээр", "Оныг дарвал гол он болно.")}
      <div class="card"><h3>📋 Аймаг × он</h3><p class="sub">Мөр дээр дарвал тэр аймгийг сонгоно.</p><div id="bx-tb"></div>${dlBtns()}</div>`);   // бүтэц
    wireDl(v);                                                                // татах
    const sel = S.aimag || "Total", sv = M.v[sel]?.[fi] ?? null, pv = M.v[sel]?.[fi - 1] ?? null, tot = M.v.Total?.[fi] ?? null;   // сонгосон аймгийн утга
    const rk = regs.map(r => [r.id, val(r.id)]).filter(x => x[1] != null).sort((a, b) => b[1] - a[1]);   // эрэмбэ
    document.getElementById("bx-kpi").innerHTML = kpi(`${E(regName(sel))} · ${fy}`, fmtM(sv), pv ? yoyTxt(100 * (sv / pv - 1), `${M.times[fi - 1]} оноос (${fmtM(pv)})`) : "өмнөх оны тоо алга") +   // утга, өсөлт
      kpi("Улсын дүнд эзлэх", S.aimag && tot ? PC(100 * sv / tot) : "100%", `улсын дүн ${fmtM(tot)}`) +   // хувь
      kpi("Эрэмбэ", S.aimag ? (rk.findIndex(x => x[0] === S.aimag) + 1 || "—") + " / " + rk.length : "—", "22 аймаг, нийслэлээс (ихээс нь)");   // байр
    tileMap(document.getElementById("bx-map"), Object.fromEntries(regs.map(r => [r.id, val(r.id)])), S.aimag, d => { S.aimag = S.aimag === d.id ? "" : d.id; S.page = 0; render(); }, fmtM);   // зураг
    rankBars(document.getElementById("bx-rk"), rk.map(([id, x]) => ({k: id, n: regName(id), v: x, lab: M.unit === "хүүхэд" ? F(x, 0) : F(x, 1), on: S.aimag === id, c: S.aimag === id ? "var(--c1)" : "color-mix(in srgb,var(--c1) 50%,var(--card))", tip: `<b>${E(regName(id))}</b><br>${fmtM(x)}`})), d => { S.aimag = S.aimag === d.k ? "" : d.k; S.page = 0; render(); });   // эрэмбэ
    stackBars(document.getElementById("bx-st"), yrs.map(y => { const i = M.times.indexOf(y), x = M.v[sel]?.[i]; return {y, segs: x != null ? [{k: "", v: x, c: y === fy ? "var(--c1)" : "color-mix(in srgb,var(--c1) 50%,var(--card))", tip: `<b>${E(regName(sel))}</b> · ${y}<br>${fmtM(x)}`}] : [], tip: `<b>${y}</b>: ${fmtM(x)}`}; }), d => { S.fy = d.y; render(); }, y => { S.fy = y; render(); });   // он бүрээр
    const rows = [...regs.map(r => r.id), "Total"].map(id => { const r = {k: id, n: regName(id)}; yrs.forEach(y => r["y" + y] = M.v[id]?.[M.times.indexOf(y)] ?? null); r.v = M.v[id]?.[fi] ?? null; return r; });   // аймаг × он
    const fmtC = x => M.unit === "хүүхэд" ? F(x, 0) : F(x, 1);                // нүдний формат
    table(document.getElementById("bx-tb"), {title: `${M.title} (${M.unit})`, cols: [{k: "n", t: "Аймаг"}, ...yrs.slice(-8).map(y => ({k: "y" + y, t: y, n: 1, f: fmtC}))], rows, go: r => { if (r.k !== "Total") { S.aimag = r.k; S.page = 0; render(); } }});   // хүснэгт
    CUR.allCols = [{k: "n", t: "Аймаг"}, ...yrs.map(y => ({k: "y" + y, t: `${y} (${M.unit})`, n: 1}))];   // файлд бүх он
    CUR.src = [[M.src, M.url, M.times[0] + "–" + M.times.at(-1), M.note]];    // энэ хүснэгтийн эх
  }

  // ---------- 13. Сангууд ----------
  const FUNDS = [["fhf", "Ирээдүйн өв сан", "Future heritage fund", "var(--c1)", 1], ["stab", "Төсвийн тогтворжуулалтын сан", "Stabilization fund", "var(--c2)", 2], ["acc", "Хуримтлалын сан", "Accumulation fund", "var(--c3)", 3]];   // гурван сан: түлхүүр, нэр, ҮСХ мөр, өнгө
  const inflow = (y, key) => (root(y, "rev")?.c || []).find(c => c.key === key) || null;   // тухайн оны санд орсон урсгал (ҮСХ-ны орлогын модноос)
  function viewFund(v) {
    const yrs = [...S.years].sort(), fy = S.fy, FB = BX?.fund_bal || [], FF = BX?.fund_facts || {};   // онууд, үлдэгдлийн цэг, баримт
    v.insertAdjacentHTML("beforeend", `<div class="card"><h3>🏦 Гурван сан: юу вэ, мөнгө нь хаана байдаг вэ?</h3>
      <div class="formula"><b>Урсгал</b> (жилд орсон мөнгө) ≠ <b>Үлдэгдэл</b> (тухайн өдөр санд байгаа мөнгө). Үлдэгдэл = өмнөх үлдэгдэл + орсон урсгал + хүү, өгөөж − зарцуулсан/шилжүүлсэн.</div>
      <div class="box">🏠 <b>Айлын жишээ:</b> сар бүр цалингаасаа 100 мянгыг хадгаламждаа хийвэл энэ нь <b>урсгал</b>. Харин банкны апп дээр харагдах «одоо 1.2 сая байна» гэдэг нь <b>үлдэгдэл</b>. Хэрэв дундуур нь 300 мянгаар байрны урьдчилгаа төлсөн бол урсгалын нийлбэр үлдэгдэлтэй тэнцэхгүй.</div>
      <div class="kpis" id="bx-kpi"></div></div>
      ${card("bx-st", "📥 Санд орсон урсгал он бүрээр (тэрбум ₮)", "ҮСХ-ны нэгдсэн төсвийн орлогын модноос. Хэсэг дээр дарвал тайлбар; оныг дарвал гол он.")}
      <div class="card"><h3>📌 Албан баримтад бичигдсэн үлдэгдэл</h3><p class="sub">Зөвхөн хууль, гүйцэтгэлийн тайланд огноотой бичигдсэн тоо. Бусад он/сангийн үлдэгдлийг албан эх сурвалжаас олоогүй тул тавиагүй — урсгалыг нэмж «үлдэгдэл» гэж зохиохгүй.</p><div id="bx-bal"></div></div>
      <div class="card"><h3>📋 Урсгалын хүснэгт</h3><div id="bx-tb"></div>${dlBtns()}</div>
      <div class="card"><h3>🔍 2025 онд юу болсон бэ (гүйцэтгэлийн тайлангаас)</h3><div id="bx-ff"></div></div>
      <div class="card"><h3>✅ Иргэн өөрөө яаж шалгах вэ?</h3>
        <div class="box"><b>1. Жил бүрийн гүйцэтгэлийн тайлан</b> — Сангийн яам УИХ-д өргөн барьдаг «нэгдсэн төсвийн гүйцэтгэлийн танилцуулга»-д сан бүрт орсон, гарсан мөнгө, Ирээдүйн өв сангийн хуримтлал бичигддэг (<a href="https://lawforum.parliament.mn/files/17571" target="_blank" rel="noopener">2025 оных</a>).</div>
        <div class="box"><b>2. Төсвийн хууль</b> — жил бүрийн төсвийн тухай хуульд Тогтворжуулалтын сангийн тухайн өдрийн үлдэгдэл, дараа жил хуримтлуулах дүн заагддаг (<a href="https://lawforum.parliament.mn/files/18773/?d=1" target="_blank" rel="noopener">2027 оны хууль, 9-р зүйл</a>).</div>
        <div class="box"><b>3. Үндэсний аудитын газар</b> — сангуудын санхүүгийн тайланд жил бүр аудит хийж, дүгнэлтээ нийтэлдэг (<a href="https://audit.gov.mn" target="_blank" rel="noopener">audit.gov.mn</a>). Үлдэгдэл бодит эсэхийг баталгаажуулдаг нь энэ.</div>
        <div class="box"><b>4. Монголбанкны баланс</b> — Засгийн газрын мөнгө Монголбанкин дахь дансанд байршдаг; сарын балансын тайланд «Засгийн газрын хадгаламж» мөр бий (<a href="https://www.mongolbank.mn" target="_blank" rel="noopener">mongolbank.mn</a>). Энэ мөр бүх ЗГ-ын дансны нийлбэр тул ганц сангийн үлдэгдэлтэй шууд тэнцэхгүй.</div>
        <p class="fnote">Энэ хэсэг таамаг, дүгнэлт хийхгүй: сангаас мөнгө зарцуулах эсэх, хэрхэн байршуулахыг хууль ба УИХ-ын шийдвэр заадаг; бид зөвхөн албан баримтад бичигдсэн тоог харуулна.</p></div>`);   // бүтэц
    wireDl(v);                                                                // татах
    // KPI: гол оны урсгал
    document.getElementById("bx-kpi").innerHTML = FUNDS.map(([k, nm, key]) => { const n = inflow(fy, key); return kpi(`${nm} · ${YL(fy)} урсгал`, n ? TN(n.v) : "—", n ? yoyTxt(n.yoy, `өмнөх оны мөн үеэс (${TN(n.pv)})`) : "⚠ энэ онд ҮСХ-ны мөр алга"); }).join("");   // гурван хавтан
    // Он бүрийн урсгал
    const cols = yrs.map(y => ({y, segs: FUNDS.map(([k, nm, key, c]) => { const n = inflow(y, key); return n ? {k, v: n.v, c, tip: `<b>${nm}</b> · ${YL(y)}<br>${TN(n.v)} орсон`} : null; }).filter(Boolean), tip: `<b>${YL(y)}</b>: ${FUNDS.map(([, nm, key]) => `${nm} ${TN(inflow(y, key)?.v)}`).join("<br>")}`}));   // багана
    const st = document.getElementById("bx-st");                              // сав
    stackBars(st, cols, d => { S.fy = d.y; render(); }, y => { S.fy = y; render(); });   // зурна
    st.insertAdjacentHTML("beforeend", `<div class="bx-lg">${FUNDS.map(f => `<span><i class="bx-c${f[4]}"></i>${f[1]}</span>`).join("")}</div><p class="fnote">Эх сурвалж: ${E(FT[Y2P[fy]]?.src || "ҮСХ")}. «—» = тухайн онд ҮСХ-ны хүснэгтэд мөр алга (сан байгуулагдаагүй эсвэл тусад нь бүртгээгүй). Хуримтлалын сан 2024 оноос ялгарч харагдана.${starNote(yrs) ? " " + E(starNote(yrs).slice(3)) + "." : ""}</p>`);   // тайлбар (R12-7: дутуу оны сарын хүрээ)
    // Үлдэгдлийн цэгүүд
    const nmOf = k => FUNDS.find(f => f[0] === k)?.[1] || k;                  // түлхүүр → нэр
    document.getElementById("bx-bal").innerHTML = FB.length ? `<div class="tscroll"><table data-cx="1"><thead><tr><th>Сан</th><th class="n">Үлдэгдэл, тэрбум ₮</th><th>Огноо</th><th>Баримтын үг</th><th>Эх сурвалж</th></tr></thead><tbody>${FB.map(b => `<tr><td>${E(nmOf(b.fund))}</td><td class="n">${F(b.v, 1)}</td><td>${E(b.asof)}</td><td class="sub">«${E(b.text)}»</td><td><a href="${E(b.url)}" target="_blank" rel="noopener">${E(b.src)}</a></td></tr>`).join("")}</tbody></table></div><p class="fnote">Хуримтлалын сангийн үлдэгдэл албан баримтад огноотой бичигдсэнийг олоогүй (⚠).</p>` : `<p class="sub">${BX ? "⚠ Албан үлдэгдлийн цэг алга." : "Ачаалж байна…"}</p>`;   // хүснэгт
    // Баримтууд
    document.getElementById("bx-ff").innerHTML = FF.src ? FUNDS.map(([k, nm]) => (FF[k] || []).length ? `<div class="box"><b>${nm}</b><ul>${FF[k].map(t => `<li>${E(t)}</li>`).join("")}</ul></div>` : "").join("") + `<p class="fnote">Эх сурвалж: <a href="${E(FF.url)}" target="_blank" rel="noopener">${E(FF.src)}</a> · шалгасан ${E(FF.checked)}</p>` : `<p class="sub">Ачаалж байна…</p>`;   // жагсаалт
    // Урсгалын хүснэгт
    const rows = yrs.map(y => { const r = {y, n: YL(y)}; FUNDS.forEach(([k, , key]) => r[k] = inflow(y, key)?.v ?? null); r.v = FUNDS.some(([k]) => r[k] != null) ? FUNDS.reduce((a, [k]) => a + (r[k] || 0), 0) : null; r.src = FT[Y2P[y]]?.src || ""; r.per = FT[Y2P[y]]?.label || y; return r; });   // он бүр
    table(document.getElementById("bx-tb"), {title: "Сангуудад орсон урсгал (тэрбум ₮)", cols: [{k: "n", t: "Он"}, ...FUNDS.map(([k, nm]) => ({k, t: nm, n: 1, f: x => F(x)})), {k: "v", t: "Нийт", n: 1, f: x => F(x)}], rows, go: r => { S.fy = r.y; render(); }});   // хүснэгт
    CUR.allCols = [{k: "y", t: "Он"}, {k: "per", t: "Хугацаа"}, ...FUNDS.map(([k, nm]) => ({k, t: nm + " (тэрбум ₮)", n: 1})), {k: "v", t: "Нийт (тэрбум ₮)", n: 1}, {k: "src", t: "Эх сурвалж"}];   // файлд
  }

  // ---------- 14. Татах: CSV (UTF-8 BOM) ба XLSX (өөрөө бичсэн zip) ----------
  const today = () => new Date().toISOString().slice(0, 10);                  // өнөөдрийн огноо
  function sources(kind) {                                                    // эх сурвалжийн жагсаалт: [нэр, URL, хугацаа, тайлбар]
    const out = [], seen = new Set();                                         // давхардалгүй
    const add = (n, u, p, t) => { const key = n + "|" + u; if (seen.has(key)) return; seen.add(key); out.push([n, u || "", p || "", t || ""]); };   // нэмэх
    if (kind === "tree" || kind === "full") YEARS.forEach(y => add(FT[Y2P[y]]?.src || "ҮСХ", NSO, FT[Y2P[y]]?.label || y, "Нэгдсэн төсвийн орлого/зарлагын мод, сая ₮ → тэрбум ₮"));   // мод
    if (kind === "sub" || kind === "full") Object.entries(SR.years || {}).forEach(([y, Y]) => { add(String(Y.src).replace(/https?:\/\/\S+/g, "").trim(), URLS(Y.src)[0], y, "Татаас (албан дүн)"); if (Y.local?.items) add("Шилэн данс (маягт 1116)", "https://shilendans.gov.mn", y, "Хүлээн авагч, 5 сая ₮-өөс дээш гүйлгээ"); });   // татаас
    if ((kind === "aim" || kind === "full") && BX) Object.values(BX.metrics).forEach(m => add(m.src, m.url, m.times[0] + "–" + m.times.at(-1), m.title + " (" + m.src_unit + ")"));   // аймаг
    if ((kind === "fund" || kind === "full") && BX) { BX.fund_bal.forEach(b => add(b.src, b.url, b.asof, "Үлдэгдэл: " + b.text + " · шалгасан " + b.checked)); add(BX.fund_facts.src, BX.fund_facts.url, "2025", "Сангийн 2025 оны орлогын бүрэлдэхүүн"); }   // сан
    if (kind === "fund" || kind === "full") add("ҮСХ — нэгдсэн төсвийн орлого (сангууд руу)", NSO, "2013–2026", "Санд орсон урсгал");   // сангийн урсгал
    return out;                                                               // жагсаалт
  }
  const kindOf = () => ({exp: "tree", rev: "tree", sub: "sub", aim: "aim", fund: "fund"})[S.view];   // хэсэг → эх сурвалжийн төрөл
  function srcSheet(kind) {                                                   // «Эх сурвалж» хуудасны мөрүүд
    return [["Эх сурвалж", "Холбоос (URL)", "Хугацаа / огноо", "Тайлбар"], ...sources(kind),
      [], ["Идэвхтэй шүүлтүүр", activeTxt().join(" · ")], ["Татсан огноо", today()], ["Сайтын өгөгдөл шинэчлэгдсэн", A?.updated || ""], ["Нэгж", "Тэрбум ₮ (өөрөөр заагаагүй бол). «—»/хоосон = эх сурвалжид тоо алга. «≈ тооцоо» = албан бус тооцоо."], ["Сайт", "Макро шинжээч — албан эх сурвалжаас (Монголбанк, ҮСХ, Сангийн яам, Шилэн данс, УИХ)"]];   // мета
  }
  function fullData() {                                                       // бүх өгөгдөл: хуудас бүрээр
    const tree = [["Он", "Хугацаа", "Тал", "Түвшин", "Зам", "Нэр", "РД", "Дүн (тэрбум ₮)", "Өмнөх оны мөн үе (тэрбум ₮)", "Өсөлт (%)", "Төрөл", "Задаргааны тэмдэглэл (⚠)", "Эх сурвалж"]];   // модны толгой
    YEARS.forEach(y => ["rev", "exp"].forEach(sd => { const r = root(y, sd); if (r) walk(r, [], []).forEach(o => tree.push([y, FT[Y2P[y]].label, sd === "rev" ? "Орлого" : "Зарлага", o.d, o.path.join(" › "), o.n.n, o.n.reg || "", o.n.v, o.n.pv ?? null, o.n.yoy ?? null, flag(o.n).trim(), o.n.stop || "", srcOf(o.n, y)])); }));   // бүх зангилаа
    const sub = [["Он", "Түвшин", "Мөрийн төрөл", "Нэр", "РД", "Дүн (тэрбум ₮)", "Төлөвлөгөө (тэрбум ₮)", "Төрөл", "Ангилал", "Олгосон", "Эх сурвалж", "Тайлбар"], ...SUBROWS.map(r => [r.y, LVL[r.lvl], r.kind, r.n, r.reg, r.v, r.plan ?? null, TYP[r.type] || r.type, CAT[r.cat] || r.cat, r.payer, r.src, r.note])];   // татаас
    const subT = [["Он", "Улсын төсвийн татаас", "Төрийн өмчит", "Хувийн", "Орон нутгийн төсвийн татаас", "Нэрлэгдээгүй (төр)", "Нэрлэгдээгүй (хувь)", "Эх сурвалж", "Анхааруулга"], ...YEARS.map(y => { const Q = SR.years?.[y]; return Q ? [y, Q.total, Q.state, Q.private, Q.local?.total ?? null, Q.unitemized_state ?? null, Q.unitemized_private ?? null, Q.src, Q.note || ""] : [y, null, null, null, null, null, null, "", SR.missing?.[y] || "задаргаа олдоогүй"]; })];   // жилийн нийт
    const aim = [["Хэмжүүр", "Нэгж", "Аймаг", ...((BX && Object.values(BX.metrics)[0]?.times) || [])]];   // аймгийн толгой
    if (BX) Object.values(BX.metrics).forEach(m => [...BX.regions.map(r => r.id), "Total"].forEach(id => { const row = [m.title, m.unit, regName(id)]; aim[0].slice(3).forEach(y => row.push(m.v[id]?.[m.times.indexOf(y)] ?? null)); aim.push(row); }));   // аймаг × он
    const fund = [["Он", "Хугацаа", ...FUNDS.map(f => f[1] + " — урсгал (тэрбум ₮)"), "Эх сурвалж"], ...YEARS.map(y => [y, FT[Y2P[y]]?.label, ...FUNDS.map(f => inflow(y, f[2])?.v ?? null), FT[Y2P[y]]?.src])];   // сангийн урсгал
    if (BX) { fund.push([], ["Сан", "Үлдэгдэл (тэрбум ₮)", "Огноо", "Баримтын үг", "Эх сурвалж", "URL"]); BX.fund_bal.forEach(b => fund.push([FUNDS.find(f => f[0] === b.fund)?.[1], b.v, b.asof, b.text, b.src, b.url])); }   // үлдэгдэл
    return [["Төсвийн мод", tree], ["Татаас (жилээр)", subT], ["Татаас (мөрүүд)", sub], ["Аймаг", aim], ["Сангууд", fund], ["Эх сурвалж", srcSheet("full")]];   // хуудсууд
  }
  function curData() {                                                        // одоогийн хүснэгт (шүүсэн бүх мөр, бүх он)
    const cols = CUR.allCols || CUR.cols;                                     // файлд гарах баганууд
    const body = CUR.rows.map(r => cols.map(c => { const x = r[c.k]; return x === undefined ? "" : x; }));   // мөрүүд
    return [[(CUR.title || "Хүснэгт").slice(0, 28), [cols.map(c => c.t), ...body]], ["Эх сурвалж", srcSheet(kindOf())]];   // хоёр хуудас
  }
  const csvCell = x => x == null ? "" : typeof x === "number" ? String(+x.toFixed(6)) : /[",\n;]/.test(String(x)) ? `"${String(x).replace(/"/g, '""')}"` : String(x);   // CSV нүд (таслал, хашилтыг хамгаална)
  function toCSV(sheets) {                                                    // хуудсуудыг нэг CSV болгоно (хэсэг бүр «# нэр» мөрөөр эхэлнэ)
    return "\uFEFF" + sheets.map(([nm, rows], i) => (sheets.length > 1 ? `# ${nm}\n` : "") + rows.map(r => r.map(csvCell).join(",")).join("\n")).join("\n\n") + "\n";   // UTF-8 BOM → Excel монгол үсгийг зөв уншина
  }
  // --- XLSX: Office Open XML-ийг өөрсдөө үүсгэж, шахалтгүй (STORE) zip болгоно ---
  const xe = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c])).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "");   // XML-д аюулгүй
  const colL = i => { let s = ""; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; };   // багана: 0 → A, 26 → AA
  function sheetXML(rows) {                                                   // нэг хуудасны XML
    const w = []; rows.forEach(r => r.forEach((x, j) => { const l = x == null ? 0 : Math.min(60, String(typeof x === "number" ? F(x, 2) : x).length); w[j] = Math.max(w[j] || 8, l + 2); }));   // баганын өргөн
    const cols = `<cols>${w.map((x, j) => `<col min="${j + 1}" max="${j + 1}" width="${x}" customWidth="1"/>`).join("")}</cols>`;   // өргөн
    const data = rows.map((r, i) => `<row r="${i + 1}">${r.map((x, j) => { const ref = colL(j) + (i + 1); if (x == null || x === "") return ""; if (typeof x === "number" && isFinite(x)) return `<c r="${ref}"${i === 0 ? ' s="1"' : ' s="2"'}><v>${x}</v></c>`; return `<c r="${ref}" t="inlineStr"${i === 0 ? ' s="1"' : ""}><is><t xml:space="preserve">${xe(x)}</t></is></c>`; }).join("")}</row>`).join("");   // мөр бүр: тоо эсвэл бичвэр
    return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>${cols}<sheetData>${data}</sheetData></worksheet>`;   // толгой мөр царцаасан
  }
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();   // CRC32 хүснэгт
  const crc32 = b => { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };   // CRC32 тооцоо
  function zip(files) {                                                       // [{name, data:Uint8Array}] → zip (STORE)
    const enc = new TextEncoder(), parts = [], cen = []; let off = 0;         // хэсгүүд, төв каталог, байрлал
    files.forEach(f => {                                                      // файл бүр
      const nm = enc.encode(f.name), d = f.data, c = crc32(d);                // нэр, өгөгдөл, CRC
      const h = new DataView(new ArrayBuffer(30));                            // локал толгой
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true);   // тэмдэг, хувилбар, UTF-8 туг, STORE
      h.setUint32(14, c, true); h.setUint32(18, d.length, true); h.setUint32(22, d.length, true); h.setUint16(26, nm.length, true);   // CRC, хэмжээ, нэрийн урт
      parts.push(new Uint8Array(h.buffer), nm, d);                            // толгой + нэр + өгөгдөл
      const z = new DataView(new ArrayBuffer(46));                            // төв каталогийн мөр
      z.setUint32(0, 0x02014b50, true); z.setUint16(4, 20, true); z.setUint16(6, 20, true); z.setUint16(8, 0x0800, true);   // тэмдэг, хувилбар, UTF-8
      z.setUint32(16, c, true); z.setUint32(20, d.length, true); z.setUint32(24, d.length, true); z.setUint16(28, nm.length, true); z.setUint32(42, off, true);   // CRC, хэмжээ, нэр, байрлал
      cen.push(new Uint8Array(z.buffer), nm); off += 30 + nm.length + d.length;   // каталогт нэмнэ
    });
    const cs = cen.reduce((a, b) => a + b.length, 0), e = new DataView(new ArrayBuffer(22));   // каталогийн хэмжээ, төгсгөл
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, cs, true); e.setUint32(16, off, true);   // төгсгөлийн бичлэг
    return new Blob([...parts, ...cen, new Uint8Array(e.buffer)], {type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});   // xlsx файл
  }
  function toXLSX(sheets) {                                                   // хуудсууд → .xlsx
    const enc = new TextEncoder(), used = new Set();                          // кодлогч, давхардсан нэр
    const nm = sheets.map(([n]) => { let s = String(n).replace(/[\[\]:*?\/\\]/g, " ").slice(0, 31) || "Хуудас"; while (used.has(s)) s = s.slice(0, 28) + "_" + used.size; used.add(s); return s; });   // Excel-ийн хуудасны нэрийн дүрэм
    const f = (name, s) => ({name, data: enc.encode(s)});                     // файл үүсгэх
    const X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';      // XML толгой
    return zip([
      f("[Content_Types].xml", `${X}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${nm.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("")}</Types>`),   // агуулгын төрөл
      f("_rels/.rels", `${X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`),   // үндсэн холбоос
      f("xl/workbook.xml", `${X}<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${nm.map((n, i) => `<sheet name="${xe(n)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`),   // хуудсуудын жагсаалт
      f("xl/_rels/workbook.xml.rels", `${X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${nm.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("")}<Relationship Id="rId${nm.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`),   // хуудас ↔ файл
      f("xl/styles.xml", `${X}<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.0##"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`),   // хэв: тод толгой, тооны формат
      ...sheets.map(([, rows], i) => f(`xl/worksheets/sheet${i + 1}.xml`, sheetXML(rows))),   // хуудсууд
    ]);
  }
  function doExport(kind) {                                                   // товч → файл
    const full = kind.startsWith("full"), sheets = full ? fullData() : curData();   // бүх эсвэл одоогийн
    const base = full ? `makro_tosov_buh_${today()}` : `makro_tosov_${S.view}_${S.fy}_${today()}`;   // файлын нэр (латин, зайгүй)
    const x = kind.endsWith("xlsx");                                          // Excel уу
    const blob = x ? toXLSX(sheets) : new Blob([toCSV(sheets)], {type: "text/csv;charset=utf-8"});   // файл
    const name = base + (x ? ".xlsx" : ".csv");                               // нэр
    if (typeof download === "function") download(name, blob);                 // сайтын нийтлэг татах функц (Claude/хөтөч)
    else { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); }   // нөөц арга
  }
  window.BX_EXPORT = {toXLSX, toCSV, fullData, curData};                      // шалгалтад (Playwright) зориулсан

  // ---------- 15. Эхлүүлэх ----------
  let inited = false, rz, lastW = innerWidth;                                 // анх нээсэн эсэх, resize хүлээлт, сүүлийн өргөн
  let ftDone = !A?.state?.ftree_lazy;                                         // 7.perf: бүрэн төсвийн мод бэлэн эсэх (dashboard.html-д анхнаасаа бэлэн)
  const start = () => { if (!inited) { inited = true; loadBX(); }             // табыг нээхэд зурна
    if (ftDone || typeof loadFtree !== "function") return render();           // мод бэлэн бол шууд
    host.innerHTML = `<main id="bx"><h2>📊 Төсвийн өгөгдөл</h2><p class="sub">⏳ ачаалж байна…</p></main>`;   // 7.perf: data/ftree.json ирэхийг хүлээнэ
    loadFtree().then(ok => { if (ok && !ftDone) { ftDone = true; reidx(); }   // нэг л удаа он, хугацааг дахин бодно
      render();                                                               // байгаа өгөгдлөөр зурна
      if (!ok) host.querySelector("#bx h2")?.insertAdjacentHTML("afterend", `<div class="box-w">⚠ өгөгдөл ачаалж чадсангүй — зөвхөн сүүлийн үеийн задаргааг харуулав. Хуудсаа дахин ачаалж үзнэ үү.</div>`); });   // алдаа бол ⚠
  };
  document.querySelector('.tab[data-p="bx"]')?.addEventListener("click", () => setTimeout(start, 0));   // таб дээр дарахад (цонх харагдсаны дараа)
  addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (inited && ftDone && host.classList.contains("on") && innerWidth !== lastW) { lastW = innerWidth; render(); } }, 250); });   // зөвхөн өргөн өөрчлөгдвөл дахин зурна (утсанд гүйлгэхэд биш; 7.perf: мод ирээгүй бол зурахгүй)
  if (host.classList.contains("on")) start();                                 // шууд нээлттэй бол
})();
