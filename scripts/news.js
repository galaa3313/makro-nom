// ======================================================================
// «📰 Мэдээ» — албан байгууллагын шуурхай мэдээ (scripts/news.js)
// Томьёо: Мэдээ = data/news.json (scripts/news_fetch.py, товлосон ажиллагаа; толгой нь sources/updated-аас) → Шүүлтүүр (хүрээ, эх) → Жагсаалт + нүүрт сүүлийн 4
// Нөлөөллийн хүрээ = түлхүүр үгийн автомат ангилал (дүгнэлт биш); дарвал тухайн хүрээний сайтын таб руу очно
// build_dashboard.py энэ файлыг /*NEWS_JS*/-ийн оронд суулгана
// ======================================================================
(function () {                                                                // бусад кодтой нэр давхцахгүй хаалттай хүрээ
  "use strict";                                                               // хатуу горим
  const host = document.getElementById("pane-news");                          // мэдээний таб
  const home = document.getElementById("home-news");                          // нүүрийн жижиг карт
  if (!host && !home) return;                                                 // аль нь ч байхгүй бол юу ч хийхгүй
  const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));   // аюулгүй текст
  const U = u => /^https:\/\//.test(u || "") ? E(u) : "#";                    // зөвхөн https холбоос
  const css = document.createElement("style");                                // энэ хэсгийн хэв маяг (зөвхөн токен)
  css.id = "nw-css";
  css.textContent = [
    "#nw .nw-f{display:flex;flex-wrap:wrap;gap:var(--s1);margin:var(--s2) 0}",   // шүүлтүүрийн чипүүд
    ".nw-it{padding:var(--s3) 0;border-bottom:1px solid var(--line)}",        // нэг мэдээ
    ".nw-it:last-child{border-bottom:0}",                                     // сүүлчийнх шугамгүй
    ".nw-t{font-weight:650;color:var(--ink);text-decoration:none;line-height:1.35}",   // гарчиг
    ".nw-t:hover{text-decoration:underline}",                                 // хулгана очиход
    ".nw-m{font-size:var(--f12);color:var(--mut);margin-top:2px}",             // эх, огноо
    ".nw-a{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}",              // нөлөөллийн шошгууд
    ".nw-a button{font:inherit;font-size:var(--f12);border:1px solid var(--line);background:var(--soft);color:var(--ink);border-radius:999px;padding:1px 8px;cursor:pointer}",   // шошго
    ".nw-h{display:flex;justify-content:space-between;align-items:baseline;gap:var(--s2)}",   // нүүрийн картын толгой
    ".nw-who{font-size:var(--f12);color:var(--mut);margin-top:4px}",          // хэнд хамаатай
    ".nw-tn{font-size:var(--f13);color:var(--mut)}",                          // R44-2: гарчгийн дараах саарал тайлбар (title_note)
  ].join("\n");
  document.head.appendChild(css);
  const st = {area: "", src: ""};                                             // шүүлтүүрийн төлөв
  let D = null;                                                               // news.json
  let OFF = [];
  let MED = [];                                                               // Bloomberg TV Mongolia г.м. хэвлэлийн мэдээ (media: true) — албан жагсаалт, тоо, нүүрт оруулахгүй
  const MNM = () => new Set((Array.isArray(D?.media_sources) ? D.media_sources : []).map(s => sNm(s)).filter(Boolean));   // хэвлэлийн эхийн нэрс (толгойн тоо, чипээс хасахад)
  const offS = () => (Array.isArray(D?.sources) ? D.sources : []).filter(s => sNm(s) && !MNM().has(sNm(s)));   // зөвхөн албан эх сурвалжууд (хэвлэлийг хассан)                                                               // R39: албан бус мэдээ (off: true — гадаад элчин сайдын яам г.м.) — тоонд, нүүрт оруулахгүй
  const ubDay = t => new Date(t + 8 * 36e5).toISOString().slice(0, 10);      // R44-2: Улаанбаатарын (UTC+8) хуанлийн өдөр «YYYY-MM-DD»
  const ago = iso => { const t = new Date(iso).getTime(), m = (Date.now() - t) / 6e4;   // хэдий өмнө (минут)
    const dd = Math.round((Date.parse(ubDay(Date.now())) - Date.parse(ubDay(t))) / 864e5);   // R44-2: хуанлийн өдрийн зөрүү (12-17 → 12-30 = 13), 24 цагаар хуваахгүй
    return m < 60 ? `${Math.max(1, Math.round(m))} минутын` : m < 1440 ? `${Math.round(m / 60)} цагийн` : `${Math.max(1, dd)} өдрийн`; };   // R44-2: 24 цагаас бага бол цаг/минут, бусад нь хуанлийн өдрөөр
  const when = n => { const s = String(n.date || "");                       // R44-2: мэдээний огноо (цаг нь тодорхойгүй бол цаггүй)
    if (n.time_unknown) { const td = ubDay(Date.now()) === s.slice(0, 10);   // R44-2: эх сайт цаг өгөөгүй (00:00) — өнөөдрийнх эсэх
      return `${E(s.slice(0, 10))} (${td ? "өнөөдөр" : ago(s) + " өмнө"})`; }   // R44-2: «2026-12-17 (13 өдрийн өмнө)» — «00:00» бичихгүй
    return `${E(s.slice(0, 16).replace("T", " "))} (${ago(s)} өмнө)`; };     // цагтай мэдээ: «2026-12-30 07:55 (7 цагийн өмнө)»
  const tnote = n => n.title_note ? ` <span class="nw-tn">(${E(n.title_note)})</span>` : "";   // R44-2: гарчгийн тайлбар (жишээ нь «2026 оны 8 дахь хурал») — гарчгийн дараа
  const sNm = s => String(s?.name ?? (typeof s?.n === "string" ? s.n : "") ?? "");   // R37-1: эхийн нэр — шинэ схем {name}, хуучин {n: "нэр"}
  const sCnt = s => typeof s?.n === "number" ? s.n : typeof s?.count === "number" ? s.count : null;   // R37-1: эхээс ирсэн мэдээний тоо — шинэ {n: тоо}, хуучин {count}
  const sOk = s => typeof s?.ok === "boolean" ? s.ok : (sCnt(s) ?? 0) > 0;   // R37-1: энэ удаа мэдээ ирүүлсэн эсэх (ok алга бол тоо > 0)
  const sDel = s => typeof s?.delivered === "boolean" ? s.delivered : typeof s?.n_ok === "number" ? s.n_ok > 0 : sOk(s);   // R39-1: албан мэдээ ирүүлсэн эсэх (delivered → n_ok → хуучин ok)
  const hm = iso => { if (!iso) return ""; const d = new Date(iso); if (isNaN(d)) return ""; const t = String(iso).slice(11, 16), td = new Date().toDateString() === d.toDateString(); return td ? t : `${String(iso).slice(0, 10)} ${t}`; };   // R37-1: «HH:MM», өнөөдөр биш бол огноотой
  function head() {                                                           // R37-1: толгойн мөрийг өгөгдлөөс (тогтмол «2 цаг тутам / 7 эх» гэж бичихгүй)
    const S = offS();                                                         // албан эхийн жагсаалт (нэргүй, хэвлэлийг хасна)
    const t = hm(D?.updated), hrs = t ? (Date.now() - new Date(D.updated)) / 36e5 : NaN;   // сүүлд шинэчилсэн цаг ба хэдэн цагийн өмнө
    const EV = typeof D?.every_h === "number" ? D.every_h : 2;                // R45-1: татах хуваарь (цаг) — news.json-д every_h байвал түүгээр, эс бол .github/workflows/news.yml-ийн cron «23 */2 * * *»
    const sched = `<p class="fnote">🕑 ${E(EV)} цаг тутам татахаар тохируулсан (GitHub-ийн хуваарь хоцорч болно)${t ? ` · сүүлд: ${E(t)} (${ago(D.updated)} өмнө)` : " · сүүлд татсан огноо алга"}</p>`;   // R45-1: амлалт биш, тохиргоо + бодит сүүлийн цаг (news.json updated-аас)
    let txt, miss = "";                                                       // үндсэн өгүүлбэр ба уншигдаагүй эхийн мөр
    if (S.length) {                                                           // news.json-д эхийн төлөв байвал
      const del = S.filter(sDel), bad = S.filter(s => !sOk(s));               // R39-1: албан мэдээ ирүүлсэн / уншигдаагүй эхүүд
      const EN = Array.isArray(D?.sources_empty) ? new Set(D.sources_empty.map(String)) : null;   // R39-1: холбогдсон ч мэдээгүй эхийн нэрс (news.json)
      const emp = S.filter(s => sOk(s) && !sDel(s) || EN?.has(sNm(s)) && !bad.includes(s));   // R39-1: уншигдсан ч албан мэдээ ирүүлээгүй
      const nDel = typeof D?.sources_delivered === "number" ? D.sources_delivered : del.length;   // R39-1: тоо — sources_delivered, алга бол тоолно
      txt = `${S.length} эх сурвалжаас ${nDel} нь мэдээ ирүүлсэн.`;   // хэд нь ажилласныг шударгаар
      if (bad.length) miss = `<p class="fnote">⚠ Энэ удаа уншигдаагүй: ${bad.map(s => E(sNm(s))).join(", ")} — эдгээрийн мэдээ доор дутуу байж болно.</p>`;   // тусдаа мөр (товчлогдож нуугдахгүй)
      if (emp.length) miss += `<p class="fnote">ⓘ Холбогдсон ч энэ удаа албан мэдээ ирүүлээгүй: ${emp.map(s => E(sNm(s))).join(", ")}.</p>`;   // R39-1: уншигдсан ч хоосон эхүүд
    } else {                                                                  // эхийн төлөв алга бол мэдээнээс тоолно
      const n = new Set((D?.items || []).map(x => x.src).filter(Boolean)).size;   // мэдээнд гарсан ялгаатай эхийн тоо
      txt = `${n} эх сурвалжийн мэдээ.`;
    }
    const stale = isFinite(hrs) && hrs > 4 ? `<p class="box wrn tight">⚠ ${Math.floor(hrs)} цагийн өмнө шинэчлэгдсэн — сүүлийн мэдээ ороогүй байж болно.</p>` : "";   // 4 цагаас хуучин бол анхааруулна
    return `<p class="sub">${txt} Шинэ мэдээ Telegram руу шууд холбоостой очно.</p>${sched}${stale}${miss}`;   // толгой + R45-1 хуваарь/сүүлийн цаг + ⚠ хуучирсан + уншигдаагүй эхүүд
  }
  const A = () => Object.fromEntries((D?.areas || []).map(a => [a.k, a]));    // хүрээний толь
  const item = (n, short) => {                                                // нэг мэдээний HTML
    const AA = A(), ar = (n.areas || []).map(k => AA[k]).filter(Boolean);     // энэ мэдээний хүрээ
    return `<div class="nw-it"><a class="nw-t" href="${U(n.link)}" target="_blank" rel="noopener">${E(n.title)}</a>${tnote(n)}<!-- R44-2: гарчгийн тайлбар -->
      <div class="nw-m">🏛 ${E(n.src)} · ${when(n)}</div><!-- R44-2: цаг тодорхойгүй бол огноо л, өдрийг хуанлиар -->
      ${ar.length ? `<div class="nw-a">${ar.map(a => `<button data-go="${E(a.tab)}" title="${E(a.who)} — сайтын холбогдох хэсэг рүү">${E(a.n)}</button>`).join("")}</div>
      ${short ? "" : `<div class="nw-who">Хэнд хамаатай: ${ar.map(a => E(a.who)).join(" · ")}</div>`}` : ""}</div>`;
  };
  const NAMES = () => new Set([...(Array.isArray(D?.sources) ? D.sources.flatMap(s => [sNm(s), s?.dom]) : []), ...(D?.items || []).flatMap(n => [n.src, n.dom])].filter(Boolean).map(x => String(x).toLowerCase().trim()));   // R39-1: мэдэгдэж буй эх сурвалжийн нэр, домэйн
  const core = t => String(t ?? "").trim().replace(/^[-–—|]\s+.*$/, "").replace(/\s+[-–—|]\s+[^-–—|]*$/, "").replace(/[\p{P}\p{S}]+/gu, " ").replace(/\s+/g, " ").trim();   // R39-1: эхэнд «- Сайт» бол бүгдийг, төгсгөлийн « - Сайт» хэсэг ба цэг таслалыг хасна
  const junk = n => { const c = core(n?.title), w = c.split(" ").filter(x => (x.match(/\p{L}/gu) || []).length >= 2);   // R39-1: цэвэр гарчиг ба 2+ үсэгтэй жинхэнэ үгс
    return w.length < 3 || NAMES().has(c.toLowerCase()); };                   // R39-1: 3-аас цөөн үг, эсвэл зөвхөн эхийн нэр бол мэдээ биш
  const go = root => root.querySelectorAll("[data-go]").forEach(b => b.onclick = () => { if (typeof goTab === "function") goTab(b.dataset.go); });   // шошго → таб
  function draw() {                                                           // табыг зурна
    if (!host || !D) return;
    const L = D.items.filter(n => (!st.area || (n.areas || []).includes(st.area)) && (!st.src || n.src === st.src));   // шүүсэн жагсаалт
    const cnt = k => D.items.filter(n => (n.areas || []).includes(k)).length;   // хүрээ бүрийн тоо
    const chip = (on, lab, attr) => `<button class="btn ${on ? "pri" : ""}" ${attr}>${lab}</button>`;   // чип
    host.innerHTML = `<main id="nw"><h2>📰 Шуурхай мэдээ — албан эх сурвалжаас</h2>
      ${head()}
      <div class="formula">Мэдээ → Нөлөөлж болох хүрээ (💲 үнэ, 🏛 төсөв, 🏦 зээл…) → Хэнд хамаатай → дарвал сайтын холбогдох тоо руу</div>
      <div class="nw-f">${chip(!st.area, "Бүгд " + D.items.length, 'data-a=""')}${(D.areas || []).filter(a => cnt(a.k)).map(a => chip(st.area === a.k, `${E(a.n)} ${cnt(a.k)}`, `data-a="${E(a.k)}"`)).join("")}</div>
      <div class="nw-f">${chip(!st.src, "Бүх эх", 'data-s=""')}${offS().filter(s => D.items.some(n => n.src === sNm(s))).map(s => chip(st.src === sNm(s), E(sNm(s)), `data-s="${E(sNm(s))}"`)).join("")}</div>
      <div class="card">${L.length ? L.slice(0, 80).map(n => item(n)).join("") : '<p class="sub">Энэ шүүлтүүрээр мэдээ алга.</p>'}</div>
      ${medBox()}
      ${offBox()}
      <p class="sub u-xs">ⓘ ${E(D.note || "")} Эх сурвалж: ${(offS().length ? offS() : [...new Map(D.items.filter(n => n.src).map(n => [n.src, {name: n.src, dom: n.dom}])).values()]).map(s => `${E(sNm(s))}${s.dom ? ` (${E(s.dom)})` : ""}`).join(", ")}. Мэдээний агуулгыг эх сайтаас уншина уу.</p></main>`;
    host.querySelectorAll("[data-a]").forEach(b => b.onclick = () => { st.area = b.dataset.a; draw(); });   // хүрээгээр шүүх
    host.querySelectorAll("[data-s]").forEach(b => b.onclick = () => { st.src = b.dataset.s; draw(); });   // эхээр шүүх
    go(host);
  }
  function medBox() {                                                         // хэвлэлийн (албан бус) мэдээний тусдаа хэсэг — албан жагсаалтын доор
    const MS = Array.isArray(D?.media_sources) ? D.media_sources : null;      // хэвлэлийн эхийн төлөв (news.json)
    if (!MS && !MED.length) return "";                                        // төлөв ч, мэдээ ч алга бол хэсгийг нууна
    const nm = [...new Set([...(MS || []).map(sNm), ...MED.map(n => n.src)].filter(Boolean))].join(", ") || "Bloomberg TV Mongolia";   // гарчигт гарах хэвлэлийн нэр
    const st1 = s => s?.ok === false ? `уншигдаагүй${s.err ? ` (${E(s.err)})` : ""}` : "Энэ удаа мэдээ ирээгүй";   // нэг эхийн төлөвийн үг
    const last = s => s?.last_ok ? ` · сүүлд амжилттай: ${E(hm(s.last_ok) || String(s.last_ok).slice(0, 16))}` : "";   // сүүлд амжилттай уншсан цаг
    const empty = `<p class="sub">${(MS || []).map(s => `${E(sNm(s))}: ${st1(s)}${last(s)}`).join("; ") || "Энэ удаа мэдээ ирээгүй"}.</p>`;   // 0 мэдээтэй үед нэг саарал мөр
    const mi = n => `<div class="nw-it"><a class="nw-t" href="${U(n.link)}" target="_blank" rel="noopener">${E(n.title)}</a>${tnote(n)}
      <div class="nw-m">📺 ${E(n.src)} · ${when(n)}</div></div>`;   // нэг хэвлэлийн мэдээ: гарчиг, огноо, хэдий өмнө
    return `<h3>📺 Хэвлэлийн мэдээ — албан бус (${E(nm)})</h3>
      <p class="sub">Хувийн хэвлэлийн мэдээ — албан эх сурвалж биш; сайтын тоо, тооцоонд ашиглахгүй.</p>
      ${MED.length ? `<div class="card">${MED.slice(0, 30).map(mi).join("")}</div>` : empty}`;   // ихдээ 30 мэдээ картад, эсвэл картгүй нэг саарал төлөвийн мөр
  }
  function offBox() {                                                         // R39: албан бус мэдээг тусад нь, тодорхой шошготой (дээрх тоонд ороогүй)
    if (!OFF.length) return "";                                               // албан бус мэдээ алга бол юу ч зурахгүй
    const why = [...new Set(OFF.map(n => n.off_why).filter(Boolean))];        // яагаад албан бус гэж тэмдэглэсэн шалтгаан (давхардалгүй)
    return `<details class="fnote"><summary>ⓘ Албан бус мэдээ ${OFF.length} — дээрх жагсаалт, тоонд ороогүй</summary>
      <p class="sub">${why.length ? why.map(E).join("; ") : "Монголын төрийн байгууллагын мэдээ биш"}. Мэдээллийн хэрэгслээр дамжсан тул лавлагаа болгон л харуулав.</p>
      ${OFF.slice(0, 20).map(n => item(n, true)).join("")}</details>`;          // богино хэлбэрээр, ихдээ 20
  }
  function drawHome() {                                                       // нүүрийн карт: сүүлийн 4
    if (!home || !D?.items?.length) { if (home) home.hidden = true; return; }
    home.hidden = false;
    const upd = hm(D.updated) ? `<div class="nw-m">сүүлд татсан: ${E(hm(D.updated))} (${ago(D.updated)} өмнө)</div>` : "";   // R45-1: нүүрийн картад ч бодит сүүлийн цаг (news.json updated)
    home.innerHTML = `<div class="nw-h"><b>📰 Шуурхай мэдээ</b> <a href="#news" data-tabnews="1">бүгд →</a></div>${upd}${D.items.slice(0, 4).map(n => item(n, true)).join("")}`;   // толгой + сүүлийн цаг + 4 мэдээ
    home.querySelector("[data-tabnews]").onclick = e => { e.preventDefault(); if (typeof goTab === "function") goTab("news"); };   // табыг нээнэ
    go(home);
  }
  fetch("data/news.json", {cache: "no-store"}).then(r => r.ok ? r.json() : null).catch(() => null).then(d => {   // мэдээ ачаална
    D = d && d.items ? d : null;
    if (D) D.items = D.items.filter(n => !junk(n));                           // R39-1: гарчиг нь зөвхөн сайтын нэр бол хаяна (таб, нүүр, тоо бүгдээс)
    if (D) { MED = D.items.filter(n => n.media); D.items = D.items.filter(n => !n.media); }   // хэвлэлийн мэдээг албан жагсаалт, тоо, чип, нүүрээс салгана
    if (D) { OFF = D.items.filter(n => n.off); D.items = D.items.filter(n => !n.off); }   // R39: off: true мэдээг албан жагсаалт, тоо, нүүрээс салгана
    if (!D) { if (host) host.innerHTML = '<main><h2>📰 Шуурхай мэдээ</h2><p class="sub">⚠ Мэдээ ачаалж чадсангүй.</p></main>'; if (home) home.hidden = true; return; }
    draw(); drawHome();
    if (location.hash === "#news" && typeof goTab === "function") goTab("news");   // Telegram-ын холбоосоор ирвэл шууд нээнэ
  });
})();
