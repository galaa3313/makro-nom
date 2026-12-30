#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
# site_check.py — Макро шинжээч самбарын АВТОМАТ шалгагч (regression checker)
#
# Зорилго: "бүгдийг шалга" гэхэд гараар үзэхийн оронд ~1 минутад
#          бүх таб, бүх задаргаа (drill), томьёо, бараан горим, утасны
#          өргөнийг зэрэг (параллель) шалгаж PASS / WARN / FAIL тайлан гаргана.
#
# Ажиллуулах:
#   cd /home/claude/app && (pgrep -f "http.server 8765" >/dev/null || nohup python3 -m http.server 8765 >/dev/null 2>&1 &)
#   python3 /home/claude/makro-nom/scripts/site_check.py            # бүх шалгалт
#   python3 /home/claude/makro-nom/scripts/site_check.py --no-shots # зураггүй (арай хурдан)
#   python3 /home/claude/makro-nom/scripts/site_check.py -v         # WARN-ийг бүрэн жагсаана
#   python3 /home/claude/makro-nom/scripts/site_check.py --no-visual # 18: зургийн регрессгүй
#
# Гарах код: аль нэг FAIL байвал 1, үгүй бол 0.
# Дүрэм:  FAIL = эвдрэл (алдаа, NaN, хэтэрсэн өргөн, томьёоны нийлбэр буруу)
#         WARN = анхаарах зүйл (зөрүүтэй тоо, бараан горимд цагаан дэвсгэр, удаан ачаалал)
# =====================================================================

from pathlib import Path                                                     # файлын зам (15b)
import asyncio                      # олон хуудсыг зэрэг ажиллуулах
import gzip                         # 7.perf: index.html-ийн gzip хэмжээ
import datetime                     # 82: үйл явдлын огноо (сүүлийн 60 хоног)
import json                         # тайланг JSON-оор хадгалах
import os                           # файлын хэмжээ, хавтас
import re                           # текстээс тоо, үг хайх
import sys                          # гарах код, аргумент
import time                         # хугацаа хэмжих
from playwright.async_api import async_playwright   # хөтөч удирдах сан
from playwright.async_api import TimeoutError as PWTimeout   # goto-гийн хугацаа хэтрэлтийн алдаа (дахин оролдоход)

# ---------- Тохиргоо ----------
URL = os.environ.get("SITE_URL", "http://localhost:8765/index.html")       # шалгах хуудасны хаяг (орчноор сольж болно)
HTML_PATH = os.environ.get("SITE_HTML", "/home/claude/app/index.html")     # бүтээгдсэн файл (хэмжээг нь шалгана)
if "SITE_HTML" not in os.environ and not os.path.exists(HTML_PATH):          # орчны хувьсагчгүй, анхдагч зам байхгүй бол
    HTML_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html")   # репогийн үндсэн index.html-ийг ашиглана
SHOT_DIR = "/tmp/sc"                               # дэлгэцийн зургийн хавтас
PHONE = {"width": 390, "height": 844}              # утасны дэлгэцийн хэмжээ
DESK = {"width": 1300, "height": 950}              # компьютерийн дэлгэцийн хэмжээ
TAB_WAIT_MS = 250                                  # таб солиход зурагдах хүлээлт (мс)
STEP_TIMEOUT_MS = 15000                            # нэг алхмын дээд хугацаа (мс)
NAV_TIMEOUT_MS = int(os.environ.get("NAV_TIMEOUT_MS", "45000"))   # page.goto-гийн дээд хугацаа (мс; 2 CPU дээр зэрэг ачаалалд урт)
NAV_CONC = int(os.environ.get("NAV_CONC", "6"))                  # зэрэг ачаалах хуудасны дээд тоо (goto-г дараалуулна)
WORKER_BUDGET_S = int(os.environ.get("WORKER_BUDGET_S", "150"))  # нэг ажилчны нийт хугацаа (с; goto хүлээлтийг багтаана)
_NAV_SEM = None                                                  # goto-гийн семафор (event loop дотор үүсгэнэ)
MAX_DRILL_OPENS = 300                              # задаргааны нийт нээлтийн дээд хязгаар (DOM дотор хурдан тул 300)
MAX_DRILL_DEPTH = 4                                # задаргааны гүний хязгаар
PER_TILE = 60                                      # нэг хавтангийн нээлтийн хязгаар (нэг хавтан бүгдийг идэхгүй)
MAX_NAV = 6                                        # нэг табд шалгах "↗ хэсэг рүү очих" мөрийн тоо
REL_TOL_BIG = 0.01                                 # $ / их наяд дүнтэй томьёоны харьцангуй зөвшөөрөл (1%)
MIN_GLOSSARY = 20                                  # тайлбар толь (abbr.g)-ийн доод тоо
CODE_PANES = {"code", "docs"}                      # "null" үгийг шалгахгүй табууд (код агуулдаг)
ARGS = set(sys.argv[1:])                           # командын мөрийн тугнууд
VERBOSE = "-v" in ARGS                             # бүрэн жагсаалт харуулах эсэх
SHOTS = "--no-shots" not in ARGS                   # зураг авах эсэх
# 10-р шалгалт: хориотой/албан бус эх сурвалж. Түлхүүр = regex (том/жижиг үсэг хамаарахгүй), утга = түвшин.
# Шинэ домэйн нэмэхдээ ЗӨВХӨН энд нэм: "FAIL" = огт нэрлэж/холбоос тавьж болохгүй, "WARN" = албан бус, солих хэрэгтэй.
SOURCE_RULES = {
    r"iltod[\s._-]?medee": "FAIL",                 # хуулбар сайт — багийн дүрэм 3: хэзээ ч нэрлэхгүй, холбоос тавихгүй
    r"beehiiv\.com": "WARN",                       # мэдээллийн товхимол (жишээ нь miraeasset) — албан эх сурвалж биш
}
# 10 + 72: хэвлэлийн (албан бус) домэйныг зөвхөн мэдээний хэсэгт зөвшөөрнө (дүрэм 3-ын үл хамаарах, Galaa 2026-12-29 «тэгээ»)
SOURCE_NEWS_ONLY_FILES = {"data/news.json"}        # хэвлэлийн домэйн зөвшөөрөгдөх файл (бусад газар хэвээр шалгана)
MEDIA_DOM_FALLBACK = ()                            # media_sources[].dom алга үед ашиглах домэйн (хоосон = зөвхөн news.json-оос уншина)

# ---------- Тайлангийн сав ----------
RESULTS = []                                       # (түвшин, шалгалт, мессеж) жагсаалт


def add(level, check, msg):
    """Тайланд нэг мөр нэмнэ: level = PASS / WARN / FAIL."""
    RESULTS.append((level, check, msg))           # жагсаалтад хадгална


def ignorable(text):
    """Энэ орчинд хаагдсан фонтын (cdn.jsdelivr.net) хүсэлтийн алдааг үл тооно."""
    t = text or ""                                 # хоосон бол хоосон мөр
    return ("jsdelivr" in t) or ("Failed to load resource" in t and "net::ERR" in t)  # сүлжээний фонтын алдаа


# ---------- Хуудас бэлдэх ----------
async def new_page(browser, viewport, theme):
    """Шинэ context + хуудас нээж, сэдэв (theme) тохируулж, алдаа барих сонсогч залгана."""
    ctx = await browser.new_context(viewport=viewport,                       # дэлгэцийн хэмжээ
                                    color_scheme="dark" if theme == "dark" else "light",  # системийн горим
                                    is_mobile=viewport["width"] < 500,       # утас бол mobile горим
                                    has_touch=viewport["width"] < 500)       # утас бол хүрэлттэй
    await ctx.add_init_script(f"try{{localStorage.setItem('theme','{theme}')}}catch(e){{}}")  # сэдвийг урьдчилан хадгална
    await ctx.route("**/cdn.jsdelivr.net/**", lambda r: r.abort())           # фонтын CDN-г шууд хаана (хурдан)
    page = await ctx.new_page()                                              # шинэ таб
    page.set_default_timeout(STEP_TIMEOUT_MS)                                # алхам бүрийн хугацааны хязгаар
    page._errs = []                                                          # энэ хуудасны алдааны жагсаалт
    page._cur = "load"                                                       # одоо аль таб дээр байгааг тэмдэглэнэ
    page.on("pageerror", lambda e: page._errs.append((page._cur, "pageerror", str(e)[:200])))   # JS алдаа
    page.on("console", lambda m: (m.type == "error" and not ignorable(m.text + str(m.location)))
            and page._errs.append((page._cur, "console", (m.text[:160] + (" ← " + m.location.get("url", "")[-70:] if "Failed to load" in m.text else "")))))  # консолын алдаа (+ ямар файл)
    global _NAV_SEM                                                          # дундын семафор
    if _NAV_SEM is None:                                                     # анх удаа бол
        _NAV_SEM = asyncio.Semaphore(NAV_CONC)                               # одоогийн loop дотор үүсгэнэ
    async with _NAV_SEM:                                                     # зэрэг ачаалалтыг NAV_CONC-оор хязгаарлана
        for k in range(2):                                                   # TimeoutError бол 1 удаа дахин оролдоно
            try:
                await page.goto(URL, wait_until="load", timeout=NAV_TIMEOUT_MS)   # хуудсыг ачаална (урт хугацаатай)
                break                                                        # амжилттай → гарна
            except PWTimeout:                                                # хугацаа хэтэрсэн (дэд бүтэц, сайтын алдаа биш)
                if k:                                                        # 2 дахь удаа ч бүтсэнгүй
                    raise                                                    # ажилчинд дамжуулна
    return ctx, page                                                         # буцаана


async def tab_list(page):
    """Хуудаснаас бүх табын (data-p, data-g) жагсаалтыг уншина."""
    return await page.evaluate(
        "()=>[...document.querySelectorAll('.tab[data-p]')].map(t=>[t.dataset.p,t.dataset.g])")  # [таб, бүлэг]


async def goto_tab(page, p, g):
    """Дээд бүлгийн товч, дараа нь доод табыг дарж, тухайн pane-г нээнэ."""
    page._cur = p                                                            # алдааг энэ табд хамааруулна
    await page.evaluate("""([p,g])=>{
        const s=document.querySelector('.sec[data-g="'+g+'"]'); if(s) s.click();   // бүлгийн товч
        const t=document.querySelector('.tab[data-p="'+p+'"][data-g="'+g+'"]')||document.querySelector('.tab[data-p="'+p+'"]');
        if(t) t.click(); window.scrollTo(0,0);                                       // табын товч, дээш гүйлгэнэ
    }""", [p, g])
    await page.wait_for_timeout(TAB_WAIT_MS)                                 # график зурагдахыг хүлээнэ
    if p in LAZY_PANES:                                                      # 7.perf/90: Төр, Төсвийн өгөгдөл — data/ftree.json-оос хожуу ачаалдаг
        await lazy_wait(page, p)                                             # бүрэн мод ирж, «⏳» алга болтол хүлээнэ
    return await page.evaluate("p=>{const e=document.getElementById('pane-'+p);return !!(e&&e.classList.contains('on'))}", p)  # нээгдсэн эсэх


# ---------- 7.perf / 90: хожуу ачаалдаг (lazy) pane-ийг хүлээх ----------
LAZY_PANES = ("state", "bx")                                                 # data/ftree.json-оос хамаарах pane-ууд
LAZY_WAIT_MS = int(os.environ.get("LAZY_WAIT_MS", "20000"))                  # бүрэн мод ирэхийг хүлээх дээд хугацаа (мс)
LAZY_ISSUES = []                                                             # хүлээгээд ч дуусаагүй/алдсан тохиолдлууд (90.lazy-д WARN/FAIL)
LAZY_JS = r"""async (ms) => {                                                // loadFtree() амлалтыг (template) хугацаатай хүлээнэ
  if (typeof AN === 'undefined' || !AN?.state?.ftree_lazy) return 'full';   // бүтэн хувилбар (dashboard.html) — хүлээх зүйлгүй
  if (typeof loadFtree !== 'function') return 'nofn';                        // template-д функц алга
  const to = new Promise(r => setTimeout(() => r('timeout'), ms));           // хугацааны хязгаар
  try { const ok = await Promise.race([loadFtree(), to]); return ok === 'timeout' ? 'timeout' : (ok ? 'ok' : 'err'); }   // true → ok, false → алдаа
  catch (e) { return 'err'; } }"""   # JS төгсгөл
LAZY_PEND_JS = "p=>{const e=document.getElementById('pane-'+p);return !!e&&!/⏳\\s*ачаалж байна/.test(e.textContent||'')}"   # pane-д «⏳ ачаалж байна» үлдээгүй эсэх


async def lazy_wait(page, p):                                                # 7.perf: Төр/Төсвийн өгөгдөл pane-ийн хожуу агуулгыг хүлээнэ
    """state/bx pane нээсний дараа loadFtree() амлалт шийдэгдэж, pane-д «⏳ ачаалж байна» текст үлдээгүй болтол хүлээнэ (хагас ачаалсан хуудсыг уншихгүй)."""
    try:                                                                     # хүлээлтийн алдаа шалгагчийг зогсоохгүй
        st = await page.evaluate(LAZY_JS, LAZY_WAIT_MS)                      # амлалтыг хүлээнэ
    except Exception as e:                                                   # evaluate алдсан
        st = f"js:{type(e).__name__}"                                        # төлөвийг тэмдэглэнэ
    page._lazy = st                                                          # 90.lazy-д ашиглана
    if st in ("timeout", "err") or st.startswith("js:"):                     # ирсэнгүй эсвэл алдсан
        LAZY_ISSUES.append((p, st))                                          # дараа нь 90.lazy мэдээлнэ
    try:                                                                     # дахин зурагдах (renderStruct, bx render) хүлээнэ
        await page.wait_for_function(LAZY_PEND_JS, arg=p, timeout=8000)      # «⏳» алга болтол
    except Exception:                                                        # хугацаа хэтэрсэн
        LAZY_ISSUES.append((p, "⏳ үлдсэн"))                                 # дараа нь 90.lazy WARN
    await page.wait_for_timeout(TAB_WAIT_MS)                                 # шинэ агуулга зурагдах завсар


# ---------- Текстийн муу тэмдэгт ----------
BAD_RE = re.compile(r"\bNaN\b|\bundefined\b|\bInfinity\b|\[object")        # хэзээ ч харагдах ёсгүй үгс
NULL_RE = re.compile(r"(?<![\w.\"'])null(?![\w\"'])")                       # бие даасан "null" үг


def bad_tokens(text, pane):
    """Текстэд байх ёсгүй үгсийг (контексттой нь) олж буцаана."""
    out = []                                                                 # олдсон жагсаалт
    regs = [BAD_RE] + ([] if pane in CODE_PANES else [NULL_RE])              # код табд null-г алгасна
    for rg in regs:                                                          # хэв маяг бүрээр
        for m in rg.finditer(text):                                          # тохирол бүрээр
            s = re.sub(r"\s+", " ", text[max(0, m.start() - 30):m.end() + 20])  # эргэн тойрны текст (зай нэгтгэсэн)
            out.append(s)                                                    # нэмнэ
    return out[:5]                                                           # хамгийн ихдээ 5-г


# ---------- Томьёо задлах (A = B + C) ----------
NUM = r"[+\-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[+\-−]?\d+(?:\.\d+)?"          # 1,234.5 / -3.1 / +0.8 хэлбэрийн тоо
NUM_RE = re.compile(NUM)                                                     # хөрвүүлсэн хэв маяг
TERM_SPLIT = re.compile(r"\s+([+−\-])\s+")                                   # " + " эсвэл " − " -ээр хуваана
SKIP_CHARS = set("×÷*/^Φ√≈<>≥≤")                                            # үржих, хуваах, ойролцоо → нийлбэр биш


def to_num(s):
    """'1,234.5' / '−3.1' текстийг float болгоно."""
    return float(s.replace(",", "").replace("−", "-").replace("+", ""))     # таслал, тэмдгийг цэвэрлэнэ


def decimals(s):
    """Тоо хэдэн аравтын оронтойг тоолно (дэлгэцийн бөөрөнхийлөлт)."""
    return len(s.split(".")[1]) if "." in s else 0                           # цэгийн дараах цифр


def seg_terms(seg):
    """Нэг хэсгийг (='-ийн хоорондох) нэр+тоо гишүүдэд хувааж [(тэмдэг, тоо_текст)] буцаана; боломжгүй бол None."""
    seg = re.sub(r"\([^()]*\)", " ", seg)                                    # хаалтан доторх (хувь г.м.) тайлбарыг хасна
    seg = re.sub(r"/[^/\d]{1,20}/", " ", seg)                                 # "/төгрөг/" маягийн тэмдэглэгээг хасна
    if any(c in SKIP_CHARS for c in seg):                                    # үржих/хуваах бол нийлбэр биш
        return None
    if "%" in seg and "пп" not in seg and seg.count("%") > 1:               # олон хувь нэмэх нь ихэвчлэн утгагүй
        return None
    parts = TERM_SPLIT.split(seg)                                            # [гишүүн, тэмдэг, гишүүн, ...]
    terms, sign = [], "+"                                                    # эхний гишүүн нэмэх тэмдэгтэй
    for i, p in enumerate(parts):                                            # хэсэг бүрээр
        if i % 2 == 1:                                                       # сондгой индекс = тэмдэг
            sign = p                                                         # дараагийн гишүүний тэмдэг
            continue
        nums = NUM_RE.findall(p)                                             # гишүүн доторх тоонууд
        if not nums:                                                         # тоогүй гишүүн → тайлбар
            return None
        terms.append((sign, nums[-1]))                                       # сүүлийн тоо = утга
    return terms                                                             # жагсаалт


def check_formula(text):
    """Нэг томьёоны мөрийг шалгана. Буцаах: None (шалгах боломжгүй) эсвэл (ok, total, sum, tol, мөр)."""
    for line in re.split(r"\n|→|;|\.\s", text):                              # мөр, сум, өгүүлбэрээр хуваана
        if "=" not in line:                                                  # тэнцүүгүй мөр алгасна
            continue
        segs = line.split("=")                                               # тэнцүүгээр хэсэглэнэ
        if len(segs) > 2 and segs[0].strip() and not NUM_RE.search(segs[0]):  # "Нэр = A − B = C" → нэрийг хасна
            segs = segs[1:]
        parsed = [seg_terms(s) for s in segs]                                # хэсэг бүрийг задлана
        for a, b in zip(parsed, parsed[1:]):                                 # хөрш хос хэсгүүд
            if not a or not b:                                               # задлагдаагүй бол алгасна
                continue
            one, many = (a, b) if len(a) == 1 and len(b) >= 2 else (b, a) if len(b) == 1 and len(a) >= 2 else (None, None)
            if not one:                                                      # "1 = олон" хэлбэр биш
                continue
            total = to_num(one[0][1]) * (-1 if one[0][0] in "−-" else 1)      # нийт дүн
            s = sum(to_num(n) * (-1 if sg in "−-" else 1) for sg, n in many)  # гишүүдийн нийлбэр
            dec = min(decimals(n) for _, n in one + many)                    # хамгийн бага аравтын орон
            tol = 0.6 * (10 ** -dec) * len(many)                             # бөөрөнхийлөлтийн зөвшөөрөл (0.06 × тоо)
            if "$" in line or "трлн" in line or "их наяд" in line:          # $ / их наяд → харьцангуй зөвшөөрөл
                tol = max(tol, REL_TOL_BIG * abs(total))
            return (abs(total - s) <= tol + 1e-9, total, s, tol, line.strip()[:160])  # үр дүн
    return None                                                              # шалгах зүйлгүй


# ---------- Задаргаа (drill) хайх JS — хуудсан дотор хурдан ажиллана ----------
# Алгоритм: хавтан бүрийг нээж, ".dr-row.go" мөр бүрийг дарж гүн рүү (≤ maxDepth) орно, "←"-ээр буцна.
#   Ижил түвшинг (breadcrumb ижил) 2 дахь удаа задлахгүй. "↗ хэсэг рүү очих" мөрийг тусад нь шалгана:
#   дарахад цонх хаагдаж өөр таб нээгдэх ёстой, дараа нь анхны таб руу буцна.
DRILL_JS = r"""
async ([pid, gid, budget, maxDepth, perTile, maxNav]) => {
  const pane = document.getElementById('pane-' + pid);             // шалгах pane
  const tiles = [...pane.querySelectorAll('[data-dt]')];          // задаргааны хавтангууд
  const items = [], errs = [], navs = [], seen = new Set();        // үр дүн, алдаа, шилжих мөр, давхцал
  let opens = 0;                                                   // нийт нээлт
  const tick = () => new Promise(r => setTimeout(r, 0));           // DOM шинэчлэгдэх завсар
  const $ = id => document.getElementById(id);
  const rows = () => [...$('dr-body').querySelectorAll('.dr-row.go')];   // дарж болох мөрүүд
  const bc = () => ($('dr-bc').innerText || '').trim();            // зам (breadcrumb)
  const isNav = r => /↗/.test(r.innerText) && !/задлах/.test(r.innerText);  // өөр таб руу шилжих мөр
  const close = async () => { const x = $('dr-x'); if (x) x.click(); await tick(); };
  const backToTab = async () => {                                  // анхны таб руу буцах
    const s = document.querySelector('.sec[data-g="' + gid + '"]'); if (s) s.click();
    const t = document.querySelector('.tab[data-p="' + pid + '"]'); if (t) t.click(); await tick(); };
  const open = async (ti, kp) => {                                 // хавтан + замаар дахин нээх
    tiles[ti].click(); await tick();
    for (const k of kp) { const r = rows()[k]; if (!r) return false; r.click(); await tick(); }
    return $('drill').classList.contains('on'); };
  let tileOpens = 0;
  const visit = async (ti, kp, depth) => {                         // рекурсив зочлол
    const key = bc(); if (seen.has(key)) return; seen.add(key);   // давхардсан түвшин
    const b = $('dr-body');
    items.push({path: key.replace(/\s+/g, ' '), formulas: [...b.querySelectorAll('.formula')].map(f => f.innerText), text: b.innerText});
    opens++; tileOpens++;
    if (depth >= maxDepth || opens >= budget || tileOpens >= perTile) return;
    const n = rows().length;
    for (let k = 0; k < n && opens < budget && tileOpens < perTile; k++) {
      const r = rows()[k]; if (!r) break;
      if (isNav(r)) { navs.push([ti, kp.slice(), k, (r.innerText || '').split('\n')[0].trim()]); continue; }  // дараа шалгана
      r.click(); await tick();
      await visit(ti, kp.concat(k), depth + 1);
      const back = $('dr-back'); if (back) { back.click(); await tick(); }
    }
  };
  for (let ti = 0; ti < tiles.length && opens < budget; ti++) {    // хавтан бүрээр
    try {
      tileOpens = 0;
      if (!(await open(ti, []))) { errs.push('нээгдсэнгүй: data-dt=' + tiles[ti].dataset.dt); continue; }
      await visit(ti, [], 1);
    } catch (e) { errs.push('data-dt=' + tiles[ti].dataset.dt + ': ' + e); }
    await close();
  }
  let navOk = 0;                                                   // шилжих мөрүүдийг шалгах
  for (const [ti, kp, k, label] of navs.slice(0, maxNav)) {
    try {
      if (!(await open(ti, kp))) { errs.push('↗ замаар дахин нээж чадсангүй: ' + label); await close(); continue; }
      const r = rows()[k]; if (!r) { errs.push('↗ мөр олдсонгүй: ' + label); await close(); continue; }
      r.click(); await tick(); await tick();
      const on = document.querySelector('.pane.on');
      if ($('drill').classList.contains('on')) errs.push('↗ дарахад цонх хаагдсангүй: ' + label);
      else if (!on) errs.push('↗ дарахад ямар ч таб нээгдсэнгүй: ' + label);
      else navOk++;
    } catch (e) { errs.push('↗ ' + label + ': ' + e); }
    await close(); await backToTab();
  }
  return {opens, tiles: tiles.length, items, errs, navTotal: navs.length, navOk};
}
"""

# ---------- Бараан горимд цагаан дэвсгэр хайх JS ----------
WHITE_JS = r"""
() => {
  const pane = document.querySelector('.pane.on'); if (!pane) return [];
  const out = [], seen = new Set();
  const path = el => { const a = []; let e = el;                   // сонгогчийн зам (4 түвшин)
    while (e && e !== pane && a.length < 4) {
      let s = e.tagName.toLowerCase();
      if (e.id) s += '#' + e.id; else if (e.classList.length) s += '.' + [...e.classList].slice(0,2).join('.');
      a.unshift(s); e = e.parentElement; }
    return '#' + pane.id + ' ' + a.join('>'); };
  const frameBg = f => { try {                                      // iframe-ийн ДОТООД хуудасны дэвсгэр (эцэг хуудаснаас загварчилсан ч)
      const d = f.contentDocument, w = f.contentWindow;            // ижил эх (same-origin) бол л хандана
      if (!d || !w) return null;                                     // хандах боломжгүй → iframe-ийн өөрийн өнгө
      for (const n of [d.body, d.documentElement]) {                 // эхлээд body, дараа нь html
        if (!n) continue;                                            // ачаалагдаагүй бол алгасна
        const b = w.getComputedStyle(n).backgroundColor;             // дотоод цонхны тооцоолсон өнгө
        const mm = b.match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
        if (mm && (mm[4] === undefined || +mm[4] >= 0.5)) return b;  // тунгалаг биш эхний өнгийг авна
      }
      return null;                                                   // бүгд тунгалаг → iframe-ийн өөрийн өнгө
    } catch (e) { return null; } };                                  // cross-origin/алдаа → унахгүй
  for (const el of pane.querySelectorAll('*')) {
    const cs = getComputedStyle(el);
    let bg = cs.backgroundColor, inner = '';                         // шалгах өнгө, iframe-ийн тэмдэглэгээ
    if (el.tagName === 'IFRAME') { const ib = frameBg(el); if (ib) { bg = ib; inner = ' [iframe дотор]'; } }  // харагдах нь дотоод хуудас
    const m = bg.match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
    if (!m) continue; const al = m[4] === undefined ? 1 : +m[4];
    if (al < 0.5) continue;                                        // тунгалаг бол алгасна
    const lin = c => { c /= 255; return c <= 0.03928 ? c/12.92 : Math.pow((c+0.055)/1.055, 2.4); };
    const L = 0.2126*lin(+m[1]) + 0.7152*lin(+m[2]) + 0.0722*lin(+m[3]);   // гэрлийн хүч
    if (L <= 0.9) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 40 || r.height < 20 || cs.visibility === 'hidden' || cs.display === 'none') continue;
    const p = path(el); if (seen.has(p)) continue; seen.add(p);
    out.push(p + inner + ' (' + Math.round(r.width) + '×' + Math.round(r.height) + ', ' + bg + ')');   // зам + бодит харагдах өнгө
  }
  return out.slice(0, 8);
}
"""


# ---------- Ажилчид (worker): context бүр нэг ажилчин ----------
async def worker_tabs(browser, tabs, viewport, theme, tag, store):
    """Тухайн дэлгэц+сэдвээр бүх табыг шалгана: алдаа, муу текст, өргөн, цагаан дэвсгэр, зураг."""
    ctx, page = await new_page(browser, viewport, theme)                    # хуудас нээнэ
    phone = viewport["width"] < 500                                          # утас эсэх
    try:
        for p, g in tabs:                                                    # таб бүрээр
            try:
                ok = await goto_tab(page, p, g)                              # табыг нээнэ
                if not ok:                                                   # нээгдээгүй бол FAIL
                    add("FAIL", "1.tab", f"[{tag}] {p}: pane-{p} нээгдсэнгүй"); continue
                text = await page.evaluate("()=>document.querySelector('.pane.on').innerText")  # харагдах текст
                if theme == "light" and not phone:                           # компьютер+цайвар → дараагийн шалгалтад хадгална
                    store.setdefault("text", {})[p] = text
                    if p not in CODE_PANES:                                  # 19: иргэнд харагдах табын popup + товчны текст
                        store.setdefault("devx", {})[p] = await page.evaluate(DEVX_JS)   # {why: [...], btn: [...]}
                for s in bad_tokens(text, p):                                # муу үгс
                    add("FAIL", "1.text", f"[{tag}] {p}: «…{s}…»")
                if phone:                                                    # утасны өргөн
                    sw = await page.evaluate("()=>document.documentElement.scrollWidth")
                    if sw > PHONE["width"] + 2:
                        wide = await page.evaluate("""()=>{const W=390,o=[];             // хэтэрсэн элементүүд (утасны 390px-ээс)
                          for(const e of document.querySelectorAll('.pane.on *')){const r=e.getBoundingClientRect();
                            if(r.right>W+2&&r.width>0){o.push(e.tagName.toLowerCase()+(e.id?'#'+e.id:e.className&&typeof e.className=='string'?'.'+e.className.split(' ')[0]:'')+'→'+Math.round(r.right));if(o.length>3)break}}return o}""")
                        add("FAIL", "2.phone", f"{p}: scrollWidth={sw}px > 392 ({', '.join(wide)})")
                    else:
                        store.setdefault("phone_ok", []).append(p)
                if theme == "dark":                                          # бараан горимд цагаан дэвсгэр
                    try:                                                     # iframe/DOM өөрчлөлтөөс болж унахгүй
                        whites = await page.evaluate(WHITE_JS)               # цагаан дэвсгэртэй элементүүд
                    except Exception as e:                                   # алдаа → WARN (худал FAIL биш)
                        whites = [f"шалгагч алдаа {type(e).__name__}: {str(e)[:100]}"]
                    for w in whites:
                        add("WARN", "6.dark", f"[{tag}] {w}")
                if SHOTS and theme == "light":                               # дэлгэцийн зураг (цайвар)
                    await page.screenshot(path=f"{SHOT_DIR}/{p}_{'m' if phone else 'd'}.png", timeout=STEP_TIMEOUT_MS)
            except Exception as e:                                           # нэг табын алдаа бусдыг зогсоохгүй
                add("FAIL", "script", f"[{tag}] {p}: шалгагч алдаа {type(e).__name__}: {str(e)[:120]}")
        if not phone and theme == "light":                                   # гүйцэтгэл (зөвхөн нэг удаа)
            store["perf"] = await page.evaluate("""()=>{const n=performance.getEntriesByType('navigation')[0];
               return n?{load:n.loadEventEnd-n.startTime,dcl:n.domContentLoadedEventEnd-n.startTime}:null}""")
    finally:
        for where, kind, msg in page._errs:                                  # цуглуулсан JS алдаанууд
            add("FAIL", "1.errors", f"[{tag}] {where}: {kind}: {msg}")
        await ctx.close()                                                    # context хаана


TAX_FIND_JS = """()=>{                                                        // «Миний татвар» гарчигтай хамгийн жижиг элемент → карт, pane
  const hs=[...document.querySelectorAll('.pane *')].filter(e=>e.children.length<3&&/Миний татвар/.test(e.textContent||''));  // гарчиг байж болох элементүүд
  if(!hs.length) return null;                                                // карт алга
  const h=hs.sort((a,b)=>(a.textContent||'').length-(b.textContent||'').length)[0];  // хамгийн богино тексттэй нь гарчиг
  const card=h.closest('.card,.tile,section,article,details,[data-dt]')||h.parentElement;  // картын сав
  const pane=h.closest('.pane'); card.setAttribute('data-qa-tax','1');      // дараагийн алхамд олохоор тэмдэглэнэ
  return {pane:pane?pane.id.replace(/^pane-/,''):null};                      // аль табд байгааг буцаана
}"""   # JS төгсгөл
TAX_POKE_JS = """()=>{                                                        // картын оролтуудад утга оруулж үйл явдал өдөөнө
  const c=document.querySelector('[data-qa-tax]'); if(!c) return null;       // карт алга
  let n=0;                                                                   // хөдөлгөсөн оролтын тоо
  for(const el of c.querySelectorAll('input,select')){                       // оролт бүр
    if(el.type==='checkbox'||el.type==='radio'){el.click();}                 // сонголтыг дарна
    else if(el.tagName==='SELECT'){if(el.options.length>1)el.selectedIndex=1;} // 2-р сонголт
    else {el.value=el.type==='range'?(el.max||'100'):'2500000';}             // цалин шиг тоо (2.5 сая)
    el.dispatchEvent(new Event('input',{bubbles:true}));                     // input үйл явдал
    el.dispatchEvent(new Event('change',{bubbles:true})); n++;               // change үйл явдал
  }   // давталт төгсөв
  return {n, text:c.innerText};                                              // тоо + картын текст
}"""   # JS төгсгөл


async def tax_card_check(page, tabs, store):
    """12. «Миний татвар» карт байвал: табыг нээж, оролтод утга оруулаад JS алдаа / NaN гарсан эсэхийг шалгана."""
    chk = "12.taxcard"                                                       # шалгалтын нэр
    try:                                                                     # алдаанаас хамгаална
        info = await page.evaluate(TAX_FIND_JS)                              # картыг хайна (бүх pane DOM-д байна)
        if not info or not info.get("pane"):                                 # алга → алгасна (PASS мэдээлэл)
            add("PASS", chk, "«Миний татвар» карт хуудсанд алга — алгасав"); return# карт алга → PASS
        p = info["pane"]                                                     # картын таб
        g = next((gg for pp, gg in tabs if pp == p), "")                     # тухайн табын бүлэг
        await goto_tab(page, p, g)                                           # табыг нээнэ
        page._cur = f"{p}/Миний татвар"                                      # алдааг картад хамааруулна
        n0 = len(page._errs)                                                 # өмнөх алдааны тоо
        await page.evaluate(TAX_FIND_JS)                                     # таб солиход дахин зурагдсан бол дахин тэмдэглэнэ
        r = await page.evaluate(TAX_POKE_JS) or {}                           # оролтуудыг хөдөлгөнө
        await page.wait_for_timeout(TAB_WAIT_MS)                             # тооцоо хийгдэхийг хүлээнэ
        new = page._errs[n0:]                                                # шинээр гарсан алдаа (1.errors FAIL болно)
        bad = bad_tokens(r.get("text", ""), p)                               # NaN/undefined картад
        for s in bad:                                                        # муу текст → FAIL
            add("FAIL", chk, f"{p}: «Миний татвар» оролтын дараа «…{s}…»")   # NaN/undefined → FAIL
        if new:                                                              # JS алдаа (1.errors-д FAIL гарсан) → энд лавлагаа
            add("WARN", chk, f"{p}: «Миний татвар» картад {len(new)} JS алдаа — 1.errors-ийг хар: {new[0][2][:120]}")# лавлагаа (FAIL нь 1.errors-д)
        elif not bad:                                                        # бүгд цэвэр → PASS
            add("PASS", chk, f"{p}: «Миний татвар» карт — {r.get('n', 0)} оролт хөдөлгөөд JS алдаа 0, NaN 0")# цэвэр → PASS
    except Exception as e:                                                   # шалгагчийн алдаа → WARN (худал FAIL биш)
        add("WARN", chk, f"шалгагч алдаа {type(e).__name__}: {str(e)[:120]}")# шалгагчийн алдаа → WARN


async def worker_prices(browser, tabs, store):
    """17. «Үнэ» хүснэгт: мөр бүрт «12 сарын дараа» ÷ «Одоо» − 1 = «Таамаг %» (±1 пп) байх ёстой — нэг суурь."""
    chk = "17.prices-base"                                                   # шалгалтын нэр
    ctx, page = await new_page(browser, DESK, "light")                      # тусдаа хуудас
    try:
        g = next((g for p, g in tabs if p == "prices"), None)                # «Үнэ» табын бүлэг
        await goto_tab(page, "prices", g)                                    # табыг нээнэ
        await page.wait_for_timeout(400)                                     # хүснэгт зурагдахыг хүлээнэ
        rows = await page.evaluate("""()=>[...document.querySelectorAll('#pr-tab tr')].slice(1).map(tr=>{
            const td=tr.querySelectorAll('td'); if(td.length<6) return null;            // толгой/дутуу мөр
            const num=s=>{const m=String(s||'').replace(/−/g,'-').match(/-?[\\d,]+(\\.\\d+)?/); return m?parseFloat(m[0].replace(/,/g,'')):null;};   // эхний тоо
            const now=num(td[1].querySelector('b')?.textContent ?? td[1].textContent);   // «Одоо» гол үнэ
            return {n:td[0].textContent.trim().slice(0,40), now, fc:num(td[4].textContent), pct:num(td[5].textContent)};   // нэр, одоо, 12 сар, %
        }).filter(Boolean)""")                                               # мөрүүд
        bad, n = [], 0                                                       # зөрсөн мөрүүд, шалгасан тоо
        for r in rows:
            if r["now"] and r["fc"] is not None and r["pct"] is not None:    # гурвуулаа тоотой мөр
                n += 1                                                       # тоолно
                imp = (r["fc"] / r["now"] - 1) * 100                         # харагдах хоёр тооноос гарах %
                if abs(imp - r["pct"]) > 1:                                  # 1 пп-ээс их зөрвөл
                    bad.append(f"{r['n']}: {r['now']:,.0f}→{r['fc']:,.0f} = {imp:+.1f}% ≠ {r['pct']:+.1f}%")   # тайлбар
        if bad:
            add("FAIL", chk, f"{len(bad)}/{n} мөрөнд суурь зөрүүтэй: " + " | ".join(bad[:5]))   # FAIL
        elif n:
            add("PASS", chk, f"{n} мөр: «12 сарын дараа» ÷ «Одоо» = «Таамаг %» (±1 пп)")   # PASS
        else:
            add("WARN", chk, "«Үнэ» хүснэгтээс шалгах мөр олдсонгүй")       # хоосон
        # 17.fuel-gap: шатахууны «Одоо» (долоо хоног) ба сарын дундаж 12%-иас их зөрвөл тайлбар (m_vs_w.explained) заавал байх
        chk2 = "17.fuel-gap"                                                 # шалгалтын нэр
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                 # analysis.json
        gx = await page.evaluate("()=>[...document.querySelectorAll('#pr-tab [data-gapx]')].map(e=>e.dataset.gapx)")   # хуудсан дээрх зөрүүний тэмдэг
        warn, okn = [], 0                                                    # тайлбаргүй мөр, тайлбартай мөрийн тоо
        for g in A.get("goods", []):                                         # бараа бүр
            if g.get("group") != "fuel" or g.get("weekly_only"):            # зөвхөн сарын дундажтай шатахуун
                continue
            show = g.get("now") if g.get("now") is not None else g.get("week")   # «Одоо» баганын үнэ
            if not show or not g.get("last"):                                # хоёр тоо байхгүй бол алгасна
                continue
            gap = (show / g["last"] - 1) * 100                               # зөрүү %
            if abs(gap) <= 12:                                               # 12%-иас бага бол хэвийн
                continue
            if (g.get("m_vs_w") or {}).get("explained"):                     # долоо хоногийн өөрчлөлтөөр тайлбарласан
                okn += 1                                                     # тоолно
            else:
                warn.append(f"{g['name']}: {show:,.0f}₮ ÷ {g['last']:,.0f}₮ ({g['period']}) = {gap:+.1f}%")   # тайлбаргүй
        if okn and gx.count("1") < okn:                                      # өгөгдөлд тайлбар бий ч хуудсанд харагдахгүй
            warn.append(f"хуудсанд зөрүүний тэмдэг {gx.count('1')}/{okn}")   # тэмдэг дутуу
        if warn:
            add("WARN", chk2, "сар ↔ долоо хоногийн үнэ >12% зөрүүтэй, тайлбаргүй: " + " | ".join(warn[:4]))   # WARN
        else:
            add("PASS", chk2, f"шатахууны сар ↔ долоо хоногийн зөрүү: {okn} мөр >12%, бүгд тайлбартай")   # PASS
        store["ai92cost"] = await page.evaluate("()=>{const e=document.querySelector('#pane-prices #ai92-cost'); return e?e.textContent:null;}")   # 81: өртгийн АИ-92 элементийн текст (алга бол null)
    except Exception as e:
        add("WARN", chk, f"шалгагч алдаа: {type(e).__name__}: {str(e)[:120]}")   # шалгагчийн алдаа → WARN
    finally:
        await ctx.close()                                                    # хуудсыг хаана


# 23-р шалгалт: Өгөгдөл судлаачийн жишээ цуваа (өгөгдлийн түлхүүр; шүүлтүүр нь сайтын анхдагч утга)
EX_SAMPLES = ["prices",                                                      # анхдагч цуваа (Улаанбаатар · бензин)
              "budget_bal",                                                  # «Төсвийн тэнцэл» — сөрөг утгатай сарын цуваа
              "local_exp",                                                   # «Аймгийн төсвийн зарлага» — жилийн цуваа
              "cpi_groups"]                                                  # инфляц барааны бүлгээр — сарын CPI цуваа
EX_FC_PCT = 60                                                               # «Таамаг (1 жил)» %-ийн хязгаар (±)
EX_IDX_MULT = 5                                                              # индекс горимд таамаг ≤ 5 × индексийн дээд утга


async def ex_read(page):
    """#ex-stats-ийн эхний мөр + цувааны сөрөг утга + pane-ex текстийг уншина."""
    return await page.evaluate("""()=>{
        const num=s=>{const m=String(s||'').replace(/−/g,'-').match(/-?[\\d,]+(\\.\\d+)?/); return m?parseFloat(m[0].replace(/,/g,'')):null;};   // эхний тоо
        const tr=document.querySelectorAll('#ex-stats tr')[1], td=tr?tr.querySelectorAll('td'):[];   // эхний өгөгдлийн мөр
        const fct=td[4]?td[4].textContent.trim():'';                                  // «Таамаг (1 жил)» нүд
        const pm=fct.replace(/−/g,'-').match(/\\(([+-]?[\\d,.]+)%\\)/);               // хаалтан дахь %
        let neg=null; try{ neg=EX.sel[0].v.some(x=>x!=null&&x<0); }catch(e){}          // цуваанд сөрөг утга байгаа эсэх
        return {ok:td.length>=5, name:td[0]?td[0].firstChild.textContent.trim().slice(0,60):'',   // мөр бий эсэх, нэр
                last:td[1]?num(td[1].querySelector('b')?.textContent):null,              // «Сүүлийн» утга
                y1:td[2]?td[2].textContent.trim():'', c5:td[3]?td[3].textContent.trim():'',   // «1 жилд», «5 жилд/жил»
                fct, fc:num(fct.replace(/^≈/,'')), pct:pm?parseFloat(pm[1].replace(/,/g,'')):null,   // таамгийн утга, %
                neg, text:(document.getElementById('pane-ex')||{}).innerText||''};       // pane-ex-ийн бүх текст
    }""")


async def ex_idx_ratio(page):
    """Индекс горимыг асааж, exChart-д очсон цуваанаас (таамгийн дээд) ÷ (индексийн дээд)-ийг бодоод буцааж унтраана."""
    r = await page.evaluate("""async ()=>{
        const cb=document.getElementById('ex-idx'); if(!cb||typeof exChart!=='function') return null;   // хяналт байхгүй
        const orig=exChart; let got=null;                                              // жинхэнэ функцийг хадгална
        exChart=function(el,xs,ser,band){ got=ser; return orig.apply(this,arguments); };   // түр барьж авагч
        try{ cb.checked=true; cb.dispatchEvent(new Event('change')); }                 // индекс горим асаана
        finally{ exChart=orig; }                                                       // жинхэнэ функцийг сэргээнэ
        const txt=(document.getElementById('pane-ex')||{}).innerText||'';              // индекс горимын текст
        cb.checked=false; cb.dispatchEvent(new Event('change'));                       // буцааж унтраана
        if(!got) return {txt};                                                         // график зурагдаагүй
        const mx=a=>Math.max(...a.filter(v=>v!=null&&isFinite(v)), -Infinity);         // дээд утга
        const fc=got.find(s=>s.name==='Таамаг'), base=got.filter(s=>s.name!=='Таамаг');   // таамаг ба бусад цуваа
        return {txt, idx:mx(base.flatMap(s=>s.y)), fc:fc?mx(fc.y):null};               // индексийн ба таамгийн дээд
    }""")
    return r                                                                 # буцаана


async def worker_explorer(browser, tabs, store):
    """23. Өгөгдөл судлаач: «Таамаг (1 жил)» ±60%, сөрөг цувааны тэмдэг солигдох, NaN, индекс горимын таамгийн хэмжээ."""
    chk = "23.explorer"                                                      # шалгалтын нэр
    ctx, page = await new_page(browser, DESK, "light")                      # тусдаа хуудас
    try:
        g = next((g for p, g in tabs if p == "ex"), None)                    # судлаач табын бүлэг
        if g is None or not await goto_tab(page, "ex", g):                   # таб олдоогүй/нээгдээгүй
            add("WARN", chk, "«🔎 Өгөгдөл судлаач» (pane-ex) таб олдсонгүй/нээгдсэнгүй — алгасав")   # WARN
            return
        try:
            await page.wait_for_selector("#ex-stats tr:nth-child(2)", timeout=6000)   # анхдагч хүснэгт зурагдахыг хүлээнэ
        except Exception:
            add("WARN", chk, "#ex-stats хүснэгт 6 с-д зурагдсангүй — алгасав")   # хүснэгт алга
            return
        warns, n, clean = [], 0, []                                          # анхааруулга, шалгасан цуваа, хэвийн цуваа
        for ds in EX_SAMPLES:                                                # жишээ цуваа бүр
            if ds != "prices":                                               # анхдагчаас бусдыг сонгоно
                has = await page.evaluate("d=>{const s=document.getElementById('ex-ds');if(!s||![...s.options].some(o=>o.value===d))return false;s.value=d;s.dispatchEvent(new Event('change'));return true}", ds)   # сонголт солино
                if not has:                                                  # жагсаалтад байхгүй
                    warns.append(f"{ds}: сонголтод алга")                    # тэмдэглэнэ
                    continue
                try:
                    await page.wait_for_function("d=>{try{return EX.ds&&EX.cache[d]===EX.ds&&document.querySelectorAll('#ex-stats tr').length>1}catch(e){return false}}", arg=ds, timeout=5000)   # шинэ цуваа зурагдахыг хүлээнэ
                except Exception:
                    warns.append(f"{ds}: 5 с-д ачаалагдсангүй")              # хугацаа хэтэрсэн
                    continue
            r = await ex_read(page)                                          # хүснэгтийг уншина
            if not r["ok"]:                                                  # мөр алга
                warns.append(f"{ds}: #ex-stats мөргүй")                     # тэмдэглэнэ
                continue
            n += 1                                                           # тоолно
            lbl = f"{ds} «{r['name']}»"                                      # тайланд харагдах нэр
            for m in re.finditer(r"\bNaN\b|\bInfinity\b|\bundefined\b", r["text"]):   # хориотой үг
                add("FAIL", chk, f"{lbl}: «{r['text'][max(0, m.start()-40):m.end()+20]!r}» pane-ex-д харагдаж байна")   # FAIL
                break
            w0 = len(warns)                                                  # энэ цувааны өмнөх анхааруулгын тоо
            flip = bool(r["neg"] and r["last"] is not None and r["fc"] is not None and r["last"] * r["fc"] < 0)   # сөрөг цуваанд тэмдэг солигдсон
            if flip:
                lv = f"{r['last']:,.1f}".replace("-", "−")                    # сүүлийн утгыг сайттай ижил «−» тэмдэгтэй
                warns.append(f"{lbl}: сүүлийн {lv} → таамаг {r['fct']} — тэмдэг эсрэг (алдагдал → ашиг? сөрөг утгыг алгассан, R13-4)")   # WARN
            elif r["pct"] is not None and abs(r["pct"]) > EX_FC_PCT:         # 1 жилийн таамаг хэт их (тэмдэг солигдоогүй үед)
                warns.append(f"{lbl}: «Таамаг (1 жил)» {r['fct']} — ±{EX_FC_PCT}%-иас их (олон алхмын хугацааны алдаа? R13-2)")   # WARN
            q = await ex_idx_ratio(page)                                     # индекс горим
            if q is None:                                                    # «Индекс» хяналт алга
                warns.append(f"{lbl}: «Индекс (эхлэл=100)» хяналт/exChart олдсонгүй")   # тэмдэглэнэ
                continue
            for m in re.finditer(r"\bNaN\b|\bInfinity\b|\bundefined\b", q.get("txt", "")):   # индекс горимын хориотой үг
                add("FAIL", chk, f"{lbl} (индекс горим): «{q['txt'][max(0, m.start()-40):m.end()+20]!r}»")   # FAIL
                break
            if q.get("fc") is not None and q.get("idx") and q["idx"] > 0 and q["fc"] > EX_IDX_MULT * q["idx"]:   # таамаг индексээс хэт өндөр
                warns.append(f"{lbl}: индекс горимд таамаг {q['fc']:,.0f} > {EX_IDX_MULT}× индексийн дээд {q['idx']:,.0f} (таамгийг индексжүүлээгүй)")   # WARN
            if len(warns) == w0:                                             # энэ цуваа бүх шалгуурыг давсан
                clean.append(f"{ds} ({r['fct'] or '—'})")                    # хэвийн цувааны жагсаалтад нэмнэ
        for w in warns:                                                      # анхааруулга бүрийг гаргана
            add("WARN", chk, w)                                              # WARN
        if clean:                                                            # хэвийн цуваа байвал
            add("PASS", chk, f"{len(clean)}/{n} цуваа хэвийн (таамаг ±{EX_FC_PCT}% дотор, тэмдэг зөв, NaN алга, индекс горимд ≤{EX_IDX_MULT}×): " + ", ".join(clean))   # PASS
        if not n:                                                          # нэг ч цуваа уншаагүй
            add("WARN", chk, "нэг ч цуваа уншиж чадсангүй")                 # WARN
    except Exception as e:
        add("WARN", chk, f"шалгагч алдаа: {type(e).__name__}: {str(e)[:120]}")   # шалгагчийн алдаа → WARN (унахгүй)
    finally:
        await ctx.close()                                                    # хуудсыг хаана


async def worker_drill(browser, tabs, store):
    """Компьютер дээр: задаргаа бүрийг рекурсив нээж, томьёо шалгана; pane-ийн томьёо, тайлбар толь."""
    ctx, page = await new_page(browser, DESK, "light")                      # тусдаа хуудас
    opens_total, nform, nbadsum = 0, 0, 0                                    # тоолуурууд
    try:
        for p, g in tabs:                                                    # таб бүрээр
            try:
                if not await goto_tab(page, p, g):                           # нээгдээгүй бол алгасна (1-р шалгалт мэдээлнэ)
                    continue
                store.setdefault("pane_formulas", {})[p] = await page.evaluate(f"()=>[...document.querySelectorAll('#pane-{p} .formula')].map(f=>f.textContent)")   # 86: нуугдсан хэсэг орсон бүх .formula текст
                # --- pane доторх томьёо ---
                for f in await page.evaluate("()=>[...document.querySelectorAll('.pane.on .formula')].map(f=>f.innerText)"):
                    r = check_formula(f)                                     # шалгана
                    if r:
                        nform += 1
                        if not r[0]:
                            nbadsum += 1
                            add("FAIL", "3.formula", f"{p}: нийт {r[1]:,.2f} ≠ нийлбэр {r[2]:,.2f} (зөвшөөрөл ±{r[3]:.2f}) «{r[4]}»")
                # --- задаргаа ---
                budget = MAX_DRILL_OPENS - opens_total                       # үлдсэн нээлтийн тоо
                if budget <= 0 or not await page.evaluate("()=>!!document.querySelector('.pane.on [data-dt]')"):
                    continue
                res = await asyncio.wait_for(page.evaluate(DRILL_JS, [p, g, budget, MAX_DRILL_DEPTH, PER_TILE, MAX_NAV]), 40)
                opens_total += res["opens"]                                  # нийт нээлт
                store.setdefault("drill", []).append(f"{p}:{res['tiles']}хавтан/{res['opens']}нээлт/↗{res['navOk']}of{res['navTotal']}")
                await goto_tab(page, p, g)                                   # ↗ шалгасны дараа таб зөв байгаа эсэхийг баталгаажуулна
                for e in res["errs"]:
                    add("FAIL", "3.drill", f"{p}: {e}")
                seen_bad = {}                                                # ижил алдааг нэг л удаа (хэдэн газар гэдгийг тоолно)
                for it in res["items"]:                                      # түвшин бүрийн мэдээлэл
                    for s in bad_tokens(it["text"], p):
                        seen_bad.setdefault(s, [it["path"], 0])[1] += 1
                for s, (path, cnt) in seen_bad.items():
                    add("FAIL", "3.drill-text", f"{p}: «…{s}…» — {cnt} түвшинд, жишээ: {path[:90]}")
                for it in res["items"]:                                      # 86: задаргааны томьёо, текстийг хадгална
                    store.setdefault("drill_items", []).append((p, it["path"], it["formulas"], it["text"]))   # 86: (таб, зам, томьёонууд, текст)
                for it in res["items"]:                                      # задаргааны томьёонууд
                    for f in it["formulas"]:
                        r = check_formula(f)
                        if r:
                            nform += 1
                            if not r[0]:
                                nbadsum += 1
                                add("FAIL", "3.formula", f"{p} {it['path']}: нийт {r[1]:,.2f} ≠ нийлбэр {r[2]:,.2f} (±{r[3]:.2f}) «{r[4]}»")
            except Exception as e:
                add("FAIL", "script", f"[drill] {p}: {type(e).__name__}: {str(e)[:120]}")
        store["formulas"] = (nform, nbadsum, opens_total)                    # нийт тоо
        try:                                                                 # 15.links: бүх таб нээгдсэний дараах холбоосууд
            store["links"] = await page.evaluate(LINKS_JS)                   # [(pane, href)] — бүх pane DOM-д
        except Exception as e:                                               # уншиж чадсангүй → links_check WARN өгнө
            store["links_err"] = f"{type(e).__name__}: {str(e)[:120]}"       # алдааг хадгална
        try:                                                                 # 85: экспортын задаргааны элемент
            store["expmix"] = await page.evaluate("()=>{const e=document.querySelector('#pane-dash #fx-exp-mix'); return e?e.textContent:null;}")   # 85: #fx-exp-mix текст (алга бол null)
            store["dash_full"] = await page.evaluate("()=>{const e=document.querySelector('#pane-dash'); return e?e.textContent:null;}")   # 85: Ханш табын бүх текст (нуугдсан хэсэг орно)
        except Exception as e:                                               # уншиж чадсангүй
            store["expmix_err"] = f"{type(e).__name__}: {str(e)[:120]}"      # 85: алдааг хадгална
        await tax_card_check(page, tabs, store)                            # 12-р шалгалт: «Миний татвар» карт (байвал)
        # --- 5. тайлбар толь ---
        try:
            g = await page.evaluate("""()=>{const a=[...document.querySelectorAll('abbr.g')];
               const terms=[...new Set(a.map(x=>x.dataset.g))];
               const miss=typeof TIPS==='undefined'?['TIPS байхгүй']:terms.filter(t=>!TIPS[t]);
               return {n:a.length, terms:terms.length, miss}}""")            # бүх тайлбартай үг, TIPS-д байгаа эсэх
            vis = page.locator(".pane.on abbr.g").first                     # идэвхтэй pane-ийн эхний үг
            if await vis.count() == 0:                                       # байхгүй бол дурын табаас олно
                for p, gg in tabs:
                    await goto_tab(page, p, gg)
                    if await page.locator(".pane.on abbr.g").count():
                        vis = page.locator(".pane.on abbr.g").first; break
            await vis.scroll_into_view_if_needed(timeout=5000)
            await vis.click(timeout=5000)                                    # дарна
            pop = await page.evaluate("()=>{const P=document.getElementById('gpop');return P?{d:getComputedStyle(P).display,t:P.innerText.trim()}:null}")
            if g["n"] < MIN_GLOSSARY:
                add("FAIL", "5.glossary", f"abbr.g зөвхөн {g['n']} (< {MIN_GLOSSARY})")
            if g["miss"]:
                add("FAIL", "5.glossary", f"TIPS-д тайлбаргүй үг: {', '.join(g['miss'][:10])}")
            if not pop or pop["d"] == "none" or len(pop["t"]) < 5 or "undefined" in pop["t"]:
                add("FAIL", "5.glossary", f"#gpop гарсангүй/хоосон: {pop}")
            else:
                add("PASS", "5.glossary", f"{g['n']} abbr.g, {g['terms']} өвөрмөц үг, popup OK")
        except Exception as e:
            add("FAIL", "5.glossary", f"шалгагч алдаа: {type(e).__name__}: {str(e)[:120]}")
        # --- үнэн утгууд (embedded globals) ---
        store["truth"] = await page.evaluate("""()=>{const T={};const q=f=>{try{return f()}catch(e){return null}};
          T.usd=q(()=>MACRO.fx.usd); T.fc=q(()=>MODEL.forecast_usd); T.cpi=q(()=>MACRO.cpi_yoy.value);
          T.rate=q(()=>MACRO.policy_rate.value); T.loans=q(()=>AN.finance.loan_tree.tree.v);
          T.debt=q(()=>AN.finance.debt.gov.Total); T.pop=q(()=>AN.demo.pop);
          T.debt_q=q(()=>AN.finance.debt.period);                              // өрийн үнэн утгын хугацаа (жнь 2026-3)
          T.wage=q(()=>(AN.regions||[]).find(r=>r.region==='Total').wage);
          T.wage_ods=q(()=>ODS.wage.national);
          T.wage_q=q(()=>(AN.regions||[]).find(r=>r.region==='Total').wq);   // AN цалингийн хугацаа (жнь 2026-3)
          T.wage_ods_q=q(()=>ODS.wage.q);                                       // ODS цалингийн хугацаа (жнь 2025-2)
          T.spot=q(()=>AN.fx_spot.usd); T.spot_date=q(()=>AN.fx_spot.date);   // сайтын үндсэн «өнөөдрийн» ханш (fx_spot)
          T.an_rate=q(()=>AN.policy.current);                                  // хуудсанд суусан AN.policy.current (9-р шалгалтад)
          T.cpi_p=q(()=>MACRO.cpi_yoy.period);                                // үнэн инфляцын сар (жнь 2026-11)
          T.cpi_hist=q(()=>{const o={};(AN.hist.times||[]).forEach((t,i)=>{if(AN.hist.cpi[i]!=null)o[t]=AN.hist.cpi[i]});return o});   // сар → ҮСХ-ны жилийн инфляц (өөр сарын шошготой тоог шалгахад)
          T.debt_gdp=q(()=>{const r=(AN.state.rows||[]).filter(x=>x.debt_gdp!=null);return r.length?r[r.length-1].debt_gdp:null});
          return T}""")
    finally:
        for where, kind, msg in page._errs:
            add("FAIL", "1.errors", f"[drill] {where}: {kind}: {msg}")
        await ctx.close()


# ---------- 4. Табуудын хоорондын тоон уялдаа ----------
N = r"(?P<v>[+\-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[+\-−]?\d+(?:\.\d+)?)"      # нэрлэсэн бүлэгтэй тоо
SEP = r"[ \t:=—\-]{0,3}\n?[ \t≈~]*"                                         # шошго ба тоон хоорондох зай (дараагийн мөр ч болно)
UNIT_MULT = {"их наяд": 1000, "тэрбум": 1, "сая": 1e6, "мянган": 1}        # нэгжийн үржүүлэгч (үнэн утгын нэгжид)


def rounding_match(vtxt, mult, truth, rel=0.002):
    """Дэлгэц дээрх тоо (бөөрөнхийлсөн) үнэн утгатай таарч байгаа эсэх: бөөрөнхийлөлт + 0.2% зөрүү зөвшөөрнө."""
    v = to_num(vtxt) * mult                                                  # үнэн утгын нэгж рүү
    tol = 0.5 * 10 ** -decimals(vtxt) * mult + rel * abs(truth) + 1e-9       # зөвшөөрөл
    return abs(v - truth) <= tol, v                                          # (таарсан эсэх, утга)


WAGE_N = r"(?P<v>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?(?P<u>мянган ₮|сая ₮|₮)"  # цалингийн тоо + нэгж
WAGE_MULT = {"мянган ₮": 1, "сая ₮": 1000, "₮": 0.001}                    # мянган ₮ руу хөрвүүлэх үржүүлэгч


def wage_periods(T, texts):
    """Хоёр цалингийн эх сурвалжийг ижил хугацаатай үед л харьцуулна; хугацаа өөр бол дэлгэц дээрх цалин бүр хугацааны шошготой эсэхийг шалгана."""
    w, wo = T.get("wage"), T.get("wage_ods")                                 # AN ба ODS утга
    qa, qo = T.get("wage_q"), T.get("wage_ods_q")                            # тэдгээрийн хугацаа
    if not (w and wo):                                                       # аль нэг нь байхгүй → харьцуулах зүйлгүй
        return
    norm = lambda q: re.sub(r"[^\d]+", "-", str(q or "")).strip("-")        # "2026-3", "2026 Q3" → "2026-3"
    differ = abs(w - wo) / w > 0.01                                          # 1%-иас их зөрүү эсэх
    if not (qa and qo):                                                      # хугацаа мэдэгдэхгүй → хуучин шиг
        if differ:
            add("WARN", "4.consistency", f"Дундаж цалин: AN.regions(Total)={w} ≠ ODS.wage.national={wo} (хугацаа тодорхойгүй: {qa}/{qo}) — хаана алийг нь харуулж байгааг шалга")
        return
    if norm(qa) == norm(qo):                                                 # ижил хугацаа → утга таарах ёстой
        if differ:
            add("WARN", "4.consistency", f"Дундаж цалин ({qa}): AN.regions(Total)={w} ≠ ODS.wage.national={wo} — ижил хугацаа, өөр утга")
        else:
            add("PASS", "4.consistency", f"Дундаж цалин ({qa}): AN={w} ≈ ODS={wo}")
        return
    add("PASS", "4.consistency", f"Дундаж цалин: AN={w} ({qa}), ODS={wo} ({qo}) — өөр хугацаа, хоёулаа хугацаатайгаа харагдах ёстой")  # өөр хугацаа → зөрүү хэвийн
    truths = [(w, qa), (wo, qo)]                                             # (утга, хугацаа) хос
    shown, unlabeled = [], []                                                # шошготой / шошгогүй газрууд
    for p, t in texts.items():                                               # pane бүрийн текст
        if p in CODE_PANES:                                                  # код/баримт табыг алгасна
            continue
        for m in re.finditer(WAGE_N, t):                                     # тоо+нэгж бүр
            mult = WAGE_MULT[m.group("u")]                                   # мянган ₮ руу
            hit = next((q for tv, q in truths if rounding_match(m.group("v"), mult, tv)[0]), None)  # аль цалинтай таарсан
            if hit is None:                                                  # цалин биш
                continue
            if "цалин" not in t[max(0, m.start() - 300):m.start()].lower():  # ойролцоо "цалин" гэж байхгүй бол өөр тоо
                continue
            pre = "\n".join(t[max(0, m.start() - 60):m.start()].split("\n")[-2:])  # өмнөх ≤60 тэмдэгт, ≤1 мөр дээш (хөрш хавтан биш)
            post = "\n".join(t[m.end():m.end() + 60].split("\n")[:2])     # дараах ≤60 тэмдэгт, ≤1 мөр доош
            near = pre + m.group(0) + post                                   # тухайн тооны ойр орчин
            year = norm(hit).split("-")[0]                                   # тухайн хугацааны он
            snip = m.group(0).replace("\n", " ")                            # тайланд харуулах хэсэг
            if year and year in near:                                        # зөв он ойролцоо байна → шошготой
                shown.append(f"{p}: {snip} ({hit})")
            else:                                                            # он/улирал алга → шошгогүй
                unlabeled.append(f"{p}: «{snip}» ({hit} гэж харагдах ёстой{', улирал гэж бий ч он алга' if 'улирал' in near.lower() else ''})")
    if unlabeled:                                                            # шошгогүй тоо байвал WARN
        add("WARN", "4.consistency", f"цалингийн тоо хугацаагүй харагдаж байна: {len(unlabeled)} газар — " + " | ".join(unlabeled[:6]))
    elif shown:                                                              # бүгд шошготой
        add("PASS", "4.consistency", f"Цалингийн хугацааны шошго: {len(shown)} газар OK ({'; '.join(shown[:4])})")
    else:                                                                    # нэг ч олдоогүй
        add("WARN", "4.consistency", "Цалингийн тоо хуудсанд олдсонгүй (хугацааны шошгыг шалгаж чадсангүй)")


YEAR_RE = re.compile(r"(?<![\d.,])((?:19|20)\d{2})(?:-[1-4])?(?=\s?он|\s?\(|\)|\s?·|\s?улирал|$|[\s,])", re.M)  # «2025 оны», «(2025)», «2026-3» доторх он
PERIOD_CUE_RE = re.compile(r"оны эцэс|гүйцэтгэл|жилийн дүн", re.I)          # оныг заалгүй хугацааны шошго («(оны эцэс)»)
PERIOD_HEAD_RE = re.compile(r"^[ \t]*((?:19|20)\d{2}) он(?: · [^\n]{0,40})?[ \t]*$", re.M)   # хэсгийн толгой мөр «2025 он · гүйцэтгэл»


def other_period(t, m, truth_q):
    """Тоо үнэн утгаас ӨӨР хугацаатай гэж шошгологдсон бол тэр шошгыг буцаана (зөвхөн тэр үед алгасна), үгүй бол None."""
    ty = re.match(r"\d{4}", str(truth_q or ""))                              # үнэн утгын он
    if not ty:                                                               # хугацаа мэдэгдэхгүй → алгасахгүй
        return None
    ty = ty.group(0)                                                         # жнь "2026"
    raw_pre = t[max(0, m.start() - 80):m.start()]                            # өмнөх ≤80 тэмдэгт (мөр харгалзахгүй — хүснэгтийн гарчиг)
    pre = "\n".join(raw_pre.split("\n")[-2:])                                # он хайхад: ≤1 мөр дээш (хөрш хавтан биш)
    post = "\n".join(t[m.end():m.end() + 80].split("\n")[:2])               # дараах ≤80 тэмдэгт, ≤1 мөр доош
    own = m.group(0)                                                         # шошго+тоо өөрөө («Засгийн газрын өр (2025 оны эцэс) 35.4»)
    yrs = set(YEAR_RE.findall(own)) or set(YEAR_RE.findall(pre + own + post))  # шошгон доторх он эхэлж, дараа нь орчны он
    if yrs:                                                                  # он бичигдсэн
        return None if ty in yrs else "/".join(sorted(yrs))                  # үнэн он байвал → харьцуулна; өөр он л байвал → алгасна
    if not PERIOD_CUE_RE.search(raw_pre + own + post):                       # «оны эцэс» мэт шошго ч алга → шошгогүй зөрүү (WARN хэвээр)
        return None
    heads = PERIOD_HEAD_RE.findall(t[max(0, m.start() - 1500):m.start()])   # дээрх хэсгийн толгой «2025 он · …»
    if heads and heads[-1] != ty:                                            # хамгийн ойрын толгой өөр он
        return heads[-1] + " (хэсгийн толгой)"
    return None                                                              # бусад үед алгасахгүй


FX_HOME_RE = re.compile(r"1 USD \(Монголбанк\)[^\n]{0,20}\n\s*" + N + r"\s?₮")     # нүүр карт «1 USD (Монголбанк)\n3,628.19₮»
FX_DASH_RE = re.compile(r"USD/MNT ханш[^\n]{0,20}\n\s*" + N + r"\s?₮")              # Ханш таб «USD/MNT ханш\n3,628.19₮»
ISO_D_RE = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")                       # YYYY-MM-DD огноо


MON_LBL_RE = re.compile(r"((?:19|20)\d{2}) оны (\d{1,2})-р сар")              # «2026 оны 9-р сар» хэлбэрийн сарын шошго


def cpi_other_month(t, m, T):
    """Инфляцын тоо үнэн сараас ӨӨР сарын шошготой бөгөөд тэр сарын ҮСХ-ны утгатай таарвал шошгыг буцаана, үгүй бол None."""
    post = t[m.end():m.end() + 60].split("\n")[0]                             # тооны дараах ≤60 тэмдэгт (тэр мөрөнд)
    lm = MON_LBL_RE.search(post)                                             # сарын шошго
    if not lm:                                                               # шошгогүй → зөрүү хэвээр
        return None
    mon = f"{lm.group(1)}-{int(lm.group(2)):02d}"                            # «2026-09»
    if mon == str(T.get("cpi_p") or "")[:7]:                                 # үнэн утгын сар → алгасахгүй
        return None
    hv = (T.get("cpi_hist") or {}).get(mon)                                  # тэр сарын бодит инфляц
    if hv is None or not rounding_match(m.group("v"), 1, hv)[0]:             # тэр сарын утгатай таарахгүй → зөрүү хэвээр
        return None
    return f"{mon} сарын инфляц {hv}"                                        # алгассан шалтгаан


def fx_spot_truth(T):
    """fx_spot (usd, date): эхлээд хуудсанд суусан AN.fx_spot, үгүй бол data/analysis.json."""
    if T.get("spot") is not None:                                            # хуудаснаас авсан
        return T.get("spot"), T.get("spot_date")                             # ханш, огноо
    try:                                                                     # файлаас унших
        fs = json.load(open(os.path.join(DATA_DIR, "analysis.json"), encoding="utf-8")).get("fx_spot") or {}   # fx_spot
        return fs.get("usd"), fs.get("date")                                 # ханш, огноо
    except Exception:                                                        # уншиж чадсангүй
        return None, None                                                    # мэдэгдэхгүй


def fx_today_check(T, texts):
    """4.consistency: нүүр карт ба Ханш табын «өнөөдрийн» USD ханш хоорондоо, fx_spot-той таарах (FAIL); ирээдүйн огноотой ханш (WARN)."""
    from datetime import date                                                # өнөөдрийн огноо
    chk = "4.consistency"                                                    # шалгалтын нэр
    spot, sdate = fx_spot_truth(T)                                           # fx_spot ханш ба огноо
    shown = {}                                                               # pane → харагдсан ханш
    for pane, rx in (("home", FX_HOME_RE), ("dash", FX_DASH_RE)):            # нүүр ба Ханш таб
        m = rx.search(texts.get(pane, ""))                                   # эхний карт
        if m:                                                                # олдсон
            shown[pane] = (to_num(m.group("v")), m)                          # утга ба таарц
    if len(shown) < 2:                                                       # аль нэг нь алга
        add("WARN", chk, f"USD ханш (нүүр ↔ Ханш): карт олдсонгүй — {sorted(set(['home', 'dash']) - set(shown))}")   # hook алга
    else:                                                                    # хоёулаа байна
        h, d = shown["home"][0], shown["dash"][0]                            # нүүр, Ханш
        if abs(h - d) > 0.005:                                               # хоорондоо зөрсөн
            add("FAIL", chk, f"USD ханш: нүүр {h:,.2f}₮ ≠ Ханш таб {d:,.2f}₮ (fx_spot={spot})")   # FAIL
        elif spot is not None and abs(h - spot) > 0.005:                     # хоёулаа fx_spot-оос зөрсөн
            add("FAIL", chk, f"USD ханш: нүүр = Ханш = {h:,.2f}₮ ≠ fx_spot.usd {spot:,.2f}₮ ({sdate})")   # FAIL
        elif spot is None:                                                   # fx_spot алга
            add("WARN", chk, f"USD ханш: нүүр = Ханш = {h:,.2f}₮, гэхдээ fx_spot олдсонгүй")   # WARN
        else:                                                                # бүгд таарсан
            add("PASS", chk, f"USD ханш: нүүр = Ханш таб = fx_spot.usd = {spot:,.2f}₮ ({sdate})")   # PASS
    today = date.today().isoformat()                                         # өнөөдөр (YYYY-MM-DD)
    if sdate and str(sdate)[:10] > today:                                    # fx_spot өөрөө ирээдүйн огноотой
        add("WARN", chk, f"fx_spot.date={sdate} өнөөдрөөс ({today}) хойш")    # WARN
    fut = []                                                                 # ирээдүйн огноотой ханшийн шошго
    vals = {round(v, 2) for v, _ in shown.values()} | ({round(spot, 2)} if spot else set())   # харагдах ханшууд
    for pane, t in texts.items():                                            # бүх таб
        if pane in CODE_PANES:                                               # код/баримт алгасна
            continue
        for m in re.finditer(N + r"\s?₮", t):                                # ₮-тэй тоо бүр
            v = to_num(m.group("v"))                                         # утга
            if round(v, 2) not in vals:                                      # «өнөөдрийн» ханш биш
                continue
            pre = "\n".join(t[max(0, m.start() - 100):m.start()].split("\n")[-1:])   # өмнөх мөр (ижил мөр)
            post = "\n".join(t[m.end():m.end() + 100].split("\n")[:2])     # дараах ≤1 мөр
            for dm in ISO_D_RE.finditer(pre + " | " + post):                 # ойрын огноонууд
                if dm.group(0) > today:                                      # өнөөдрөөс хойш
                    fut.append(f"{pane}: {v:,.2f}₮ ↔ {dm.group(0)}")         # бүртгэнэ
    if fut:                                                                  # ирээдүйн огноотой
        add("WARN", chk, f"USD ханш өнөөдрөөс ({today}) хойших огноотой шошготой: " + " | ".join(sorted(set(fut))[:6]))   # WARN
    else:                                                                    # бүгд өнөөдөр хүртэл
        add("PASS", chk, f"USD ханшийн огнооны шошго өнөөдрөөс ({today}) хойш биш")   # PASS


def consistency(store):
    """Түлхүүр үзүүлэлт бүрийг pane-уудын текстээс (шошго+тоо+нэгж зэрэгцсэн газарт л) хайж үнэн утгатай харьцуулна → WARN."""
    T, texts = store.get("truth") or {}, store.get("text") or {}             # үнэн утга, текстүүд
    # (нэр, [regex...], үнэн утга(ууд), нэгжгүй үед үржүүлэгч, хүрээ) — тоо нь шошгын ЯГ дараа, нэгжтэйгээ байх ёстой (дуу чимээ бага)
    specs = [
        ("USD/MNT өнөөдөр", [r"(?:1 USD[^\n\d]{0,20}|USD/MNT ханш|Долларын ханш|өнөөдрийн)" + SEP + N + r"\s?₮"], [fx_spot_truth(T)[0]], 1, (2500, 6000)),   # үнэн = fx_spot (macro.json биш)
        ("12 сарын ханшийн таамаг", [r"12 сарын (?:дараа|таамаг)" + SEP + N + r"\s?₮"], [T.get("fc")], 1, (2500, 6000)),
        ("Инфляц (жилийн)", [r"(?<!\w)(?<!хүнсний )(?<!Хүнсний )(?<!ХҮНСНИЙ )Инфляц(?: \(жилийн\))?" + SEP + N + r"\s?%"], [T.get("cpi")], 1, (0.1, 80)),   # «Хүнсний инфляц» бол өөр үзүүлэлт — тооцохгүй
        ("Бодлогын хүү", [r"Бодлогын хүү" + SEP + N + r"\s?%"], [T.get("rate")], 1, (0.5, 40)),
        ("Нийт банкны зээл (тэрбум ₮)", [r"нийт (?:банкны )?зээл(?:ийн үлдэгдэл)?" + SEP + N + r"\s?(?P<u>их наяд|тэрбум)"], [T.get("loans")], 1, (1000, 500000)),
        ("Засгийн газрын өр (тэрбум ₮)", [r"Засгийн газрын (?:нийт )?өр(?: \((?=[^)\n]{0,30}\d{4})[^)\n]{1,30}\))?" + SEP + N + r"\s?(?P<u>их наяд|тэрбум)"], [T.get("debt")], 1, (1000, 500000)),
        ("Хүн ам", [N + r"\s?(?P<u>сая) хүн(?!\w)", r"(?:нийт )?хүн ам(?!\w)" + SEP + N + r"\s?(?P<u>сая)"], [T.get("pop")], 1, (1e6, 6e6)),
        ("Дундаж цалин (мянган ₮)", [r"дундаж цалин" + SEP + N + r"\s?(?P<u>мянган|сая)"], [T.get("wage"), T.get("wage_ods")], 1, (300, 20000)),
        ("Өр / ДНБ % (дотоод зөвшилцөл)", [r"өр\s?/\s?ДНБ" + SEP + N + r"\s?%", r"өр[^\n]{0,60}ДНБ-ий \(тооцоо\)\s" + N + r"%"], None, 1, (5, 300)),
    ]
    fx_today_check(T, texts)                                                 # нүүр ↔ Ханш табын «өнөөдрийн» ханш ↔ fx_spot, огноо
    periods = {"Засгийн газрын өр (тэрбум ₮)": T.get("debt_q")}              # үнэн утга ямар хугацааных (он/улирал)
    wage_periods(T, texts)                                                   # цалин: хугацаанд суурилсан харьцуулалт + шошго
    for name, regs, truths, _, (lo, hi) in specs:                            # үзүүлэлт бүрээр
        found = []                                                           # (pane, текст, утга, таарсан)
        skipped = []                                                         # өөр хугацаатай гэж шошгологдсон тул алгассан газрууд
        for p, t in texts.items():
            if p in CODE_PANES:                                              # код/баримт табыг алгасна
                continue
            for rg in regs:
                for m in re.finditer(rg, t, re.I):                           # том жижиг үсэг хамаагүй
                    u = (m.groupdict().get("u") or "").lower()               # нэгж
                    mult = UNIT_MULT.get(u, 1)                               # үржүүлэгч
                    v = to_num(m.group("v")) * mult                          # утга
                    before = t[max(0, m.start() - 25):m.start()].split("\n")[-1].lower()  # шошгын өмнөх текст (зөвхөн тэр мөрөнд)
                    if re.search(r"хүлээгдэх|таамаг|зохистой|тейлор|өмнөх|хуучин|зорилт", before):  # ирээдүй/өмнөх утга → алгасна
                        continue
                    if not (lo <= abs(v) <= hi):                             # хүрээнээс гадуур → өөр зүйл
                        continue
                    ok = any(tr is not None and rounding_match(m.group("v"), mult, tr)[0] for tr in (truths or []))
                    op = None if ok else other_period(t, m, periods.get(name))  # зөрсөн бол: өөр он/хугацаа гэж бичигдсэн эсэх
                    if not ok and not op and name.startswith("Инфляц"):     # инфляц: өөр сарын шошготой эсэхийг тусад нь шалгана
                        op = cpi_other_month(t, m, T)                        # «12.9% (2026 оны 9-р сар …)» → тэр сарын бодит утгатай таарвал алгасна
                    if op:                                                   # өөр хугацааны (жнь 2025 оны эцэс) зөв шошготой тоо → зөрүү биш
                        skipped.append(f"{p}: {op}")
                        continue
                    found.append((p, m.group(0).replace("\n", "⏎")[:70], v, ok))
        if truths is None:                                                   # үнэн утгагүй → бие биетэйгээ харьцуулна
            vals = sorted({round(f[2], 1) for f in found})
            if len(vals) > 1 and vals[-1] - vals[0] > 1.0:
                add("WARN", "4.consistency", f"{name}: өөр өөр утга {vals} — " + " | ".join(f"{f[0]}: «{f[1]}»" for f in found[:6]))
            else:
                add("PASS", "4.consistency", f"{name}: {len(found)} газар, утга {vals}")
            continue
        if all(tr is None for tr in truths):
            add("WARN", "4.consistency", f"{name}: үнэн утга global-д олдсонгүй"); continue
        bad = [f for f in found if not f[3]]                                 # зөрсөн газрууд
        nok = len(found) - len(bad)                                          # таарсан тоо
        tv = " / ".join(str(t) for t in truths if t is not None)             # үнэн утга(ууд)
        if bad:
            add("WARN", "4.consistency", f"{name} (үнэн={tv}): {len(bad)} зөрүү, {nok} тохирол — " + " | ".join(f"{f[0]}: «{f[1]}»" for f in bad[: (20 if VERBOSE else 4)]))
        elif found:
            sk = f"; өөр хугацааны шошготой {len(skipped)} алгасав ({', '.join(skipped[:3])})" if skipped else ""   # алгассаныг ил харуулна
            add("PASS", "4.consistency", f"{name} = {tv}: {nok} газар тохирсон ({', '.join(sorted({f[0] for f in found}))}){sk}")
        else:
            add("WARN", "4.consistency", f"{name}: хуудсан дээр шошго+тоо хэлбэрээр олдсонгүй (regex-ээ шалга)")


# ---------- 9. Бодлогын хүү Монголбанкнаас хоцроогүй эсэх ----------
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # репогийн үндэс (scripts/-ийн эцэг)
POLICY_JSON = os.environ.get("POLICY_JSON", os.path.join(REPO, "data", "policy_rate.json"))   # Монголбанкны хүүний файл (тестэд орчноор сольж болно)
ANALYSIS_JSON = os.environ.get("ANALYSIS_JSON", os.path.join(REPO, "data", "analysis.json"))  # шинжилгээний файл (тестэд орчноор сольж болно)
POLICY_MAX_AGE_D = 14                                                        # "fetched" огнооны зөвшөөрөгдөх нас (хоног)


def to_date(s):
    """'YYYY-MM-DD' текстийг date болгоно; буруу бол None."""
    from datetime import date                                                # огнооны төрөл
    try:
        return date.fromisoformat(str(s)[:10])                               # эхний 10 тэмдэгт = огноо
    except (ValueError, TypeError):                                          # формат буруу
        return None


def policy_fresh(store):
    """policy_rate.json (Монголбанк)-ийн сүүлийн хүүг analysis.json болон хуудасны тексттэй харьцуулна."""
    from datetime import date                                                # өнөөдрийн огноо
    chk = "9.policy"                                                         # шалгалтын нэр
    if not os.path.exists(POLICY_JSON):                                      # файл алга → WARN (FAIL биш)
        add("WARN", chk, "Монголбанкны бодлогын хүүний файл алга (ҮСХ-оор)"); return
    try:
        with open(POLICY_JSON, encoding="utf-8") as f:                       # Монголбанкны файл
            pr = json.load(f)
        with open(ANALYSIS_JSON, encoding="utf-8") as f:                     # шинжилгээний файл
            pol = (json.load(f) or {}).get("policy") or {}                   # "policy" хэсэг
    except Exception as e:                                                   # уншиж чадсангүй → FAIL
        add("FAIL", chk, f"файл уншиж чадсангүй: {type(e).__name__}: {str(e)[:120]}"); return
    latest = pr.get("latest") or {}                                          # сүүлийн шийдвэр
    rate, eff = latest.get("rate"), to_date(latest.get("effective_from"))    # хүү, хүчинтэй огноо
    if rate is None or eff is None:                                          # бүтэц дутуу → FAIL
        add("FAIL", chk, f"policy_rate.json latest дутуу: {latest}"); return
    cur, since = pol.get("current"), to_date(pol.get("since"))               # analysis.json-ийн утга, огноо
    fails = []                                                               # FAIL шалтгаанууд
    if cur is None or abs(float(cur) - float(rate)) > 1e-9:                  # хүү таарахгүй
        fails.append(f"analysis.json policy.current={cur} ≠ Монголбанк {rate}% ({latest.get('effective_from')})")
    if since is None or since < eff:                                         # огноо хуучин
        fails.append(f"policy.since={pol.get('since')} < Монголбанкны effective_from={latest.get('effective_from')}")
    an = (store.get("truth") or {}).get("an_rate")                           # хуудсанд суусан AN.policy.current
    if an is not None and abs(float(an) - float(rate)) > 1e-9:               # бүтээсэн хуудас хуучин өгөгдөлтэй
        fails.append(f"хуудасны AN.policy.current={an} ≠ Монголбанк {rate}%")
    shown = []                                                               # хуудсан дээр харагдсан хүүнүүд
    for p, t in (store.get("text") or {}).items():                           # pane бүрийн текст
        if p in CODE_PANES:                                                  # код/баримт табыг алгасна
            continue
        for m in re.finditer(r"Бодлогын хүү" + SEP + N + r"\s?%", t, re.I):  # «Бодлогын хүү 12.5%» хэлбэр
            before = t[max(0, m.start() - 25):m.start()].split("\n")[-1].lower()  # шошгын өмнөх текст
            if re.search(r"хүлээгдэх|таамаг|зохистой|тейлор|өмнөх|хуучин|зорилт", before):  # таамаг/өмнөх → алгасна
                continue
            shown.append((p, to_num(m.group("v"))))                          # (таб, утга)
    off = sorted({f"{p}: {v}%" for p, v in shown if abs(v - float(rate)) > 0.05})  # Монголбанкнаас зөрсөн харагдац (давхардалгүй)
    if off:                                                                  # хуудсан дээр хуучин хүү
        fails.append(f"хуудсан дээр өөр хүү: {', '.join(off[:6])}")
    if fails:                                                                # аль нэг нь зөрсөн → FAIL
        add("FAIL", chk, "Бодлогын хүү хоцорсон: " + " | ".join(fails)); return
    fetched = to_date(pr.get("fetched"))                                     # татсан огноо
    age = (date.today() - fetched).days if fetched else None                 # хэдэн хоногийн өмнө
    page = f", хуудсан дээр {len(shown)} газар" if shown else ", хуудасны текстээс олдсонгүй"  # хуудасны дүн
    if age is None or age > POLICY_MAX_AGE_D:                                # хуучирсан/огноогүй → WARN
        add("WARN", chk, f"policy_rate.json fetched={pr.get('fetched')} — {age} хоног (> {POLICY_MAX_AGE_D}); хүү {rate}% таарч байна{page}")
    else:                                                                    # бүгд зөв → PASS
        add("PASS", chk, f"Бодлогын хүү {rate}% ({latest.get('effective_from')}-ээс) = analysis.json, since={pol.get('since')}, fetched {age} хоногийн өмнө{page}")


# ---------- 10. Хориотой / албан бус эх сурвалж ----------
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(REPO, "data"))           # data/*.json хавтас (тестэд орчноор сольж болно)
SRC_RES = [(re.compile(p, re.I), p, lvl) for p, lvl in SOURCE_RULES.items()]  # хөрвүүлсэн хэв маяг + түвшин


def json_strings(obj, path=""):
    """JSON-ийн бүх текст утга (болон түлхүүр)-ыг (зам, текст) хэлбэрээр гаргана."""
    if isinstance(obj, dict):                                                # объект → түлхүүр бүрээр
        for k, v in obj.items():
            kp = f"{path}.{k}" if path else str(k)                           # түлхүүрийн зам (a.b.c)
            yield kp, str(k)                                                 # түлхүүр өөрөө ч шалгагдана
            yield from json_strings(v, kp)                                   # доош нь
    elif isinstance(obj, list):                                              # жагсаалт → индексээр
        for i, v in enumerate(obj):
            yield from json_strings(v, f"{path}[{i}]")                       # a[3] хэлбэрийн зам
    elif isinstance(obj, str):                                               # текст утга
        yield path, obj


def sources_check():
    """SITE_HTML болон data/*.json-оос SOURCE_RULES-ийн домэйнуудыг хайна: FAIL түвшин → FAIL, WARN → тоо + хаана."""
    import glob                                                              # файлын жагсаалт
    chk = "10.sources"                                                       # шалгалтын нэр
    hits = {p: [] for _, p, _ in SRC_RES}                                    # хэв маяг → [(файл, байршил)]
    if os.path.exists(HTML_PATH):                                            # бүтээсэн HTML
        with open(HTML_PATH, encoding="utf-8", errors="replace") as f:
            html = f.read()
        for rx, p, _ in SRC_RES:                                             # хэв маяг бүрээр
            for m in rx.finditer(html):                                      # олдсон газар бүр
                line = html.count("\n", 0, m.start()) + 1                    # мөрийн дугаар
                hits[p].append((os.path.basename(HTML_PATH), f"мөр {line}"))
    else:                                                                    # HTML алга → WARN
        add("WARN", chk, f"SITE_HTML={HTML_PATH} олдсонгүй — зөвхөн data/*.json шалгав")
    for fp in sorted(glob.glob(os.path.join(DATA_DIR, "*.json"))):           # data/*.json (тогтмол дараалал)
        name = "data/" + os.path.basename(fp)                                # тайланд харагдах нэр
        try:
            with open(fp, encoding="utf-8") as f:
                raw = f.read()
        except Exception as e:                                               # уншиж чадсангүй → WARN
            add("WARN", chk, f"{name} уншиж чадсангүй: {type(e).__name__}"); continue
        todo = [(rx, p) for rx, p, _ in SRC_RES if rx.search(raw)]           # түүхий текстэд байгаа хэв маяг л (хурдан)
        if not todo:                                                         # алга бол задлах шаардлагагүй
            continue
        try:
            items = list(json_strings(json.loads(raw)))                      # (түлхүүрийн зам, текст)
        except ValueError:                                                   # JSON эвдэрсэн → түүхий текстээр
            items = [("(raw)", raw)]
        for rx, p in todo:
            for kp, s in items:                                              # текст бүрт
                if rx.search(s):                                             # олдвол түлхүүрийг тэмдэглэнэ
                    if name in SOURCE_NEWS_ONLY_FILES and any(d and d in s.lower() for d in media_doms()):   # news.json дахь хэвлэлийн домэйн
                        continue                                             # мэдээний хэсэгт зөвшөөрсөн тул алгасна
                    hits[p].append((name, kp))
    lim = 10**6 if VERBOSE else 6                                            # мессеж дэх жишээний тоо
    for rx, p, lvl in SRC_RES:                                               # түвшин бүрээр дүн
        h = hits[p]
        if not h:                                                            # олдоогүй
            continue
        files = sorted({fn for fn, _ in h})                                  # аль файлууд
        where = " | ".join(f"{fn}: {loc}" for fn, loc in h[:lim])            # хаана (файл: түлхүүр/мөр)
        more = f" … +{len(h) - lim}" if len(h) > lim else ""                 # үлдсэн тоо
        why = "хориотой сайт (дүрэм 3)" if lvl == "FAIL" else "албан бус эх сурвалж"  # шалтгаан
        add(lvl, chk, f"«{p}» — {why}: {len(h)} газар, {len(files)} файл ({', '.join(files)}) — {where}{more}")
    if not any(hits.values()):                                               # юу ч олдоогүй → PASS
        add("PASS", chk, f"Хориотой/албан бус домэйн ({', '.join(SOURCE_RULES)}) HTML болон data/*.json-д алга")


# ---------- 11. data/*.json доторх огнооны үнэмшил ----------
DATE_KEY_RE = re.compile(r"^(date|updated|updated_at|last_updated|as_of|asof)$|_date$", re.I)  # огноо агуулах түлхүүрүүд
DATE_VAL_RE = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?(?:[T ][\d:.+\-Z]*)?$")  # YYYY-MM эсвэл YYYY-MM-DD (цагтай ч болно)
DATE_MIN_YEAR = 1990                                                         # үүнээс өмнөх он = үнэмшилгүй
DATE_MAX_AHEAD_D = 31                                                        # ирээдүйд зөвшөөрөх хоног


def json_dates(obj, key=""):
    """JSON-оос огнооны түлхүүртэй текст утгуудыг (түлхүүр, утга) хэлбэрээр гаргана."""
    if isinstance(obj, dict):                                                # объект → түлхүүр бүрээр
        for k, v in obj.items():                                             # түлхүүр, утга бүр
            yield from json_dates(v, str(k))                                 # түлхүүрийн нэрийг дамжуулна
    elif isinstance(obj, list):                                              # жагсаалт → эцгийн түлхүүрээр
        for v in obj:                                                        # элемент бүр
            yield from json_dates(v, key)                                    # эцгийн түлхүүрээр доош
    elif isinstance(obj, str) and DATE_KEY_RE.search(key):                   # огнооны түлхүүртэй текст
        yield key, obj                                                       # (түлхүүр, огноо) буцаана


def dates_check():
    """data/*.json (дэд хавтасгүй)-ийн огноо: он < 1990 эсвэл 31 хоногоос цааш ирээдүй → WARN (файл + тоо + жишээ)."""
    import glob                                                              # файлын жагсаалт
    from datetime import date, timedelta                                     # огнооны төрөл
    chk = "11.dates"                                                         # шалгалтын нэр
    limit = date.today() + timedelta(days=DATE_MAX_AHEAD_D)                  # ирээдүйн дээд хязгаар
    n_all, n_files, warned = 0, 0, False                                     # тоолуурууд
    for fp in sorted(glob.glob(os.path.join(DATA_DIR, "*.json"))):           # зөвхөн дээд түвшин (archive/history/co алгасна)
        name = "data/" + os.path.basename(fp)                                # тайланд харагдах нэр
        try:                                                                 # алдаанаас хамгаална
            with open(fp, encoding="utf-8") as f:                            # файлыг нээнэ
                obj = json.load(f)                                           # JSON задлана
        except Exception:                                                    # эвдэрсэн → 10-р шалгалт мэдээлнэ, энд алгасна
            continue                                                         # алгасна
        old, fut, bad = [], [], []                                           # хуучин, ирээдүй, формат буруу
        for k, s in json_dates(obj):                                         # огноо бүр
            m = DATE_VAL_RE.match(s.strip())                                 # огнооны хэлбэр мөн эсэх
            if not m:                                                        # огноо биш текст → алгасна
                continue                                                     # алгасна
            n_all += 1                                                       # нийт огноо
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)  # он, сар, өдөр (сар л бол 1)
            try:                                                             # алдаанаас хамгаална
                dt = date(y, mo, d)                                          # бодит огноо эсэх
            except ValueError:                                               # 2026-13-01 гэх мэт
                bad.append(f"{k}={s}"); continue                             # буруу огноо
            if y < DATE_MIN_YEAR:                                            # хэт хуучин он
                old.append(f"{k}={s}")                                       # хуучин жагсаалтад
            elif dt > limit:                                                 # хэт ирээдүй
                fut.append(f"{k}={s}")                                       # ирээдүйн жагсаалтад
        n_files += 1                                                         # шалгасан файл
        for lst, why in ((old, f"он < {DATE_MIN_YEAR}"), (fut, f"{DATE_MAX_AHEAD_D}+ хоног ирээдүйд"), (bad, "байхгүй огноо")):# ангилал бүрээр
            if lst:                                                          # олдсон бол WARN
                ex = ", ".join(sorted(set(lst))[:3])                         # давхардалгүй жишээ
                add("WARN", chk, f"{name}: {len(lst)} огноо {why} — жнь {ex}"); warned = True# файл + тоо + жишээ
    if not warned:                                                           # бүгд үнэмшилтэй → PASS
        add("PASS", chk, f"{n_files} файлын {n_all} огноо {DATE_MIN_YEAR}..{limit} хооронд")# PASS дүн


# ---------- 13. Ерөнхий сайдын жагсаалт (pm_list) төсвийн онуудтай таарч буй эсэх ----------
PM_JSON = os.path.join(DATA_DIR, "pm_list.json")                            # он → [Ерөнхий сайд, нам]
EVENTS_JSON = os.path.join(DATA_DIR, "budget_events.json")                   # он → онцлох үйл явдал
BUDGET_CSV = os.path.join(DATA_DIR, "stats", "budget_year.csv")             # ҮСХ-ны жилийн төсөв
PM_PENDING = "⏳ шалгагдаж"                                                   # build_dashboard өмнөх ЕС-ыг түр тавьсан тэмдэг


def pm_check(store=None):
    """budget_year.csv-ийн он pm_list-д алга → FAIL; энэ он pm_list/budget_events-д алга → WARN; хуудсанд «⏳ шалгагдаж» → FAIL."""
    import csv                                                               # CSV унших
    from datetime import date                                                # одоогийн он
    chk = "13.pm"                                                            # шалгалтын нэр
    try:                                                                     # шалгагч өөрөө унахгүй
        with open(PM_JSON, encoding="utf-8") as f:                           # pm_list нээнэ
            pm = (json.load(f).get("years") or {})                           # он → жагсаалт
        with open(EVENTS_JSON, encoding="utf-8") as f:                       # budget_events нээнэ
            ev = (json.load(f).get("years") or {})                           # он → үйл явдал
        with open(BUDGET_CSV, encoding="utf-8-sig") as f:                    # BOM-той CSV
            by = {r["time"].strip().rstrip("*")[:4] for r in csv.DictReader(f) if r.get("time")}  # төсвийн онууд
        by = {y for y in by if y.isdigit()}                                  # зөвхөн тоон он
        pm_min = min(pm) if pm else "9999"                                   # pm_list хамрах эхний он (1990 өмнөх ЕС-ыг шаардахгүй)
        miss = sorted(y for y in by if y >= pm_min and y not in pm)          # ЕС-гүй төсвийн онууд
        if miss:                                                             # олдсон бол FAIL
            add("FAIL", chk, f"budget_year.csv-ийн {len(miss)} он pm_list.json-д алга: {', '.join(miss[:8])} (build_dashboard өмнөх ЕС-ыг түр тавина)")
        cy = str(date.today().year)                                          # одоогийн он
        nolist = [n for n, d in (("pm_list.json", pm), ("budget_events.json", ev)) if cy not in d]  # одоогийн он дутуу файлууд
        if nolist:                                                           # дутуу бол WARN
            add("WARN", chk, f"{cy} он {', '.join(nolist)}-д алга — Судлаач албан эх сурвалжаар нэмэх (build_dashboard өмнөх оны ЕС-ыг чимээгүй үргэлжлүүлж магадгүй)")
        html = ""                                                            # бүтээгдсэн хуудас
        if os.path.exists(HTML_PATH):                                        # файл байвал
            with open(HTML_PATH, encoding="utf-8", errors="replace") as f:   # уншина
                html = f.read()                                              # бүх текст
        # Анхаар: «⏳ шалгагдаж» нь template-ийн JS дотор үргэлж 1 удаа бичигдсэн (нөхцөлт) тул түүхий HTML-ээс биш,
        # build_dashboard-ийн PM.auto жагсаалт болон хөтөч дээр зурагдсан текстээс хайна.
        auto = re.search(r'"auto":\s*\[([^\]]*)\]', html)                # build_dashboard-ийн нөхсөн онууд
        yrs = auto.group(1).replace('"', '').strip() if auto else ""         # онуудыг мөр болгоно
        shown = [p for p, t in ((store or {}).get("text") or {}).items() if PM_PENDING in (t or "")]  # зурагдсан pane-ууд
        if yrs:                                                              # түр ЕС тавьсан он байна → FAIL
            add("FAIL", chk, f"хуудсанд «{PM_PENDING}» — PM.auto=[{yrs}] (pm_list.json-д тэр онуудыг нэмэх)")
        elif shown:                                                          # дэлгэцэнд харагдсан → FAIL
            add("FAIL", chk, f"«{PM_PENDING}» дараах табд харагдсан: {', '.join(shown)}")
        elif PM_PENDING in html and not auto:                                # auto алга боловч тэмдэг байна → FAIL
            add("FAIL", chk, f"хуудсанд «{PM_PENDING}» олдсон, PM.auto тодорхойгүй")
        if not miss and not nolist and not any(c == chk for _, c, _ in RESULTS):  # бүх зүйл зөв
            add("PASS", chk, f"pm_list {len(pm)} он ({pm_min}–{max(pm)}), төсвийн онууд бүгд хамрагдсан, {cy} он байгаа")
    except Exception as e:                                                   # шалгагчийн алдаа → WARN
        add("WARN", chk, f"шалгаж чадсангүй: {type(e).__name__}: {str(e)[:120]}")


# ---------- 14. Тендерийн эрсдэлийн туг (analysis.json → tender_flags) ----------
TF_OK_DOMAINS = ("shilendans.gov.mn", "tender.gov.mn")                       # зөвшөөрөгдсөн албан домэйн
TF_BAN_KEY_RE = re.compile(r"winner|supplier|company|vendor|bidder|компани|ялагч|нийлүүлэгч", re.I)  # компанийн шошго гаргах түлхүүр
TF_MAX_AGE_D = 45                                                            # asof-ийн хуучрах хязгаар (хоног)


def tf_walk(obj, path="tender_flags"):
    """tender_flags-ийн бүх (зам, түлхүүр, утга)-г гаргана."""
    if isinstance(obj, dict):                                                # объект → түлхүүр бүр
        for k, v in obj.items():                                             # түлхүүр, утга
            yield path, str(k), v                                            # энэ түвшин
            yield from tf_walk(v, f"{path}.{k}")                             # доош
    elif isinstance(obj, list):                                              # жагсаалт → элемент бүр
        for i, v in enumerate(obj):                                          # индекстэй
            yield from tf_walk(v, f"{path}[{i}]")                            # доош


def tflags_check():
    """tender_flags: *_pct 0..100, n_rows/totals.n > 0, src_url албан домэйн, компанийн түлхүүргүй, asof ≤ 45 хоног."""
    from datetime import date                                                # өнөөдөр
    from urllib.parse import urlparse                                        # URL задлах
    chk = "14.tflags"                                                        # шалгалтын нэр
    try:                                                                     # шалгагч өөрөө унахгүй
        with open(ANALYSIS_JSON, encoding="utf-8") as f:                     # analysis.json нээнэ
            A = json.load(f)                                                 # задлана
        tf = A.get("tender_flags")                                           # тендерийн туг
        if tf is None:                                                       # байхгүй бол WARN
            add("WARN", chk, "tender_flags алга"); return                    # дуусна
        bad = []                                                             # FAIL шалтгаанууд
        urls = []                                                            # олдсон src_url
        for p, k, v in tf_walk(tf):                                          # бүх түлхүүрээр
            if TF_BAN_KEY_RE.search(k):                                      # компанийн шошго
                bad.append(f"{p}.{k}: компанийн шошго хориотой")             # FAIL
            if k.endswith("_pct") and not isinstance(v, (dict, list)):       # хувь
                try:                                                         # тоо болгоно
                    x = float(v)                                             # хөрвүүлнэ
                    if not (0 <= x <= 100):                                  # хязгаараас гарсан
                        bad.append(f"{p}.{k}={v} (0..100 биш)")              # FAIL
                except (TypeError, ValueError):                              # тоо биш
                    if v is not None:                                        # null-г алгасна
                        bad.append(f"{p}.{k}={v!r} тоо биш")                 # FAIL
            if k == "src_url" and isinstance(v, str):                        # эх сурвалжийн холбоос
                urls.append((p, v))                                          # хадгална
        nr = tf.get("n_rows") if isinstance(tf, dict) else None              # мөрийн тоо
        tn = (tf.get("totals") or {}).get("n") if isinstance(tf, dict) else None  # нийт тоо
        for nm, v in (("n_rows", nr), ("totals.n", tn)):                     # хоёуланг шалгана
            if not isinstance(v, (int, float)) or v <= 0:                    # байхгүй/0/сөрөг
                bad.append(f"{nm}={v!r} (> 0 байх ёстой)")                   # FAIL
        if not urls:                                                         # src_url огт алга
            bad.append("src_url алга")                                       # FAIL
        for p, u in urls:                                                    # холбоос бүр
            h = (urlparse(u).hostname or "").lower()                         # хост
            if not any(h == d or h.endswith("." + d) for d in TF_OK_DOMAINS):  # албан домэйн биш
                bad.append(f"{p}.src_url={u[:80]} албан домэйн биш")         # FAIL
        for b in bad[:10]:                                                   # эхний 10-ыг
            add("FAIL", chk, b)                                              # FAIL мөр
        asof = str(tf.get("asof") or "") if isinstance(tf, dict) else ""     # огноо
        m = re.match(r"(\d{4})-(\d{2})(?:-(\d{2}))?", asof)                  # YYYY-MM(-DD)
        if not m:                                                            # огноогүй
            add("WARN", chk, f"asof={asof!r} огноо биш")                     # WARN
        else:                                                                # огноо байна
            age = (date.today() - date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))).days  # хэдэн хоногийн өмнө
            if age > TF_MAX_AGE_D:                                           # хуучирсан
                add("WARN", chk, f"asof={asof} — {age} хоног хуучирсан (> {TF_MAX_AGE_D})")  # WARN
            elif not bad:                                                    # бүгд зөв
                add("PASS", chk, f"tender_flags зөв: n_rows={nr}, totals.n={tn}, asof={asof} ({age} хоног), эх сурвалж албан")
    except Exception as e:                                                   # шалгагчийн алдаа → WARN
        add("WARN", chk, f"шалгаж чадсангүй: {type(e).__name__}: {str(e)[:120]}")


def spell_pairs():                                                            # 15b + 89: буруу=зөв хосыг уншина (алга бол None)
    """scripts/spell_mn.txt-ийн (буруу, зөв) хосууд; файл алга бол None."""
    try:                                                                     # унших оролдлого
        return [l.strip().split("=", 1) for l in open(Path(__file__).resolve().parent / "spell_mn.txt", encoding="utf-8")   # буруу=зөв мөрүүд
                if "=" in l and not l.lstrip().startswith("#")]              # тайлбар мөрийг алгасна
    except OSError:                                                          # жагсаалт алга
        return None                                                          # дуудагч WARN гаргана


def spell_hits(name, t, pairs):                                              # 15b + 89: нэг текстэд буруу хэлбэрийг тоолно
    """«нэр: «буруу» → «зөв» ×N» жагсаалт буцаана."""
    out = []                                                                 # олдсон алдаа
    for a, b in pairs:                                                       # хос бүр
        n = len(re.findall(r"(?<![А-Яа-яӨөҮүЁё])" + re.escape(a.strip()) + r"(?![А-Яа-яӨөҮүЁё])", t))   # бүтэн үгээр тоолно
        if n:                                                                # олдсон бол
            out.append(f"{name}: «{a.strip()}» → «{b.strip()}» ×{n}")       # бүртгэнэ
    return out                                                               # буцаана


def spelling_mn():
    """15b. Монгол үг үсгийн алдаа: scripts/spell_mn.txt-ийн буруу хэлбэр эх файлд байвал FAIL (push хийхгүй)."""
    base = Path(__file__).resolve().parent                                   # scripts/ хавтас
    pairs = spell_pairs()                                                    # буруу=зөв мөрүүд
    if pairs is None:                                                        # жагсаалт алга → анхааруулна
        add("WARN", "15b.spell", "scripts/spell_mn.txt олдсонгүй"); return
    srcs = [base / "dashboard_template.html", base / "budget_explorer.js", base / "fxdraw.js",
            base.parent / "data" / "analysis.json"]                          # сайтад харагдах текстийн эх
    bad = []                                                                 # олдсон алдаа
    for f in srcs:
        if not f.exists():                                                   # байхгүй файлыг алгасна
            continue
        t = f.read_text(encoding="utf-8")                                    # файлын текст
        bad += spell_hits(f.name, t, pairs)                                  # хуваалцсан туслахаар тоолно
    if bad:
        add("FAIL", "15b.spell", "Үг үсгийн алдаа: " + "; ".join(bad[:8]))
    else:
        add("PASS", "15b.spell", f"{len(pairs)} түгээмэл алдаа шалгав — олдсонгүй")


# ---------- 19. Иргэнд харагдах хөгжүүлэгчийн текст (файлын нэр, техник үг, эвгүй хэллэг) ----------
DEVX_JS = """()=>{                                                           // идэвхтэй pane-ийн «яаж бодсон» popup ба товчны текст
  const pane=document.querySelector('.pane.on'); if(!pane) return {why:[],btn:[]};   // pane алга
  const why=[];                                                              // popup-уудын текст
  for(const s of pane.querySelectorAll('.pct-why[data-w]')){                 // дарж болох хувь бүр
    try{const d=document.createElement('div');                               // түр сав
        d.innerHTML=whyHtml((window.WHYS||[])[+s.dataset.w]||{});            // popup-ийн HTML-ийг өгөгдлөөс бүтээнэ
        d.querySelectorAll('br').forEach(b=>b.replaceWith('\\n'));             // <br>-ийг мөр болгоно («× 100» ба дараагийн тоо наалдахгүй)
        why.push(d.textContent||'');}catch(e){}                              // текстийг нь авна (алдааг алгасна)
  }   // давталт төгсөв
  const srcOk=b=>b.id==='lrn-src-a'&&/^https:\\/\\/github\\.com\\/[\\w.\\-]+\\/[\\w.\\-]+\\/?$/.test(b.href||'')&&/Код, аргачлал/.test(b.parentElement?.textContent||'');   // Сурах табын «Код, аргачлал: GitHub ↗» — нээлттэй эх кодын зориудын холбоос (дүрэм 9: «яаж бодсон»), href нь репо байвал л зөвшөөрнө
  const btn=[...pane.querySelectorAll('button,a,[role=button]')].filter(b=>!srcOk(b)).map(b=>(b.innerText||b.textContent||'').trim()).filter(Boolean);  // товч, холбоосын шошго (зөвшөөрсөн эх кодын холбоосыг хасна)
  const rows=[...pane.querySelectorAll('tr')].map(r=>[...r.cells].map(c=>(c.textContent||'').replace(/\\s+/g,' ').trim()));   // 38: хүснэгтийн мөр бүрийн нүднүүд (хаалттай <details> доторх ч textContent-оор орно)
  const c=pane.cloneNode(true); c.querySelectorAll('script,style,template,svg').forEach(e=>e.remove());   // хуулбараас код/зургийг хасна
  const all=c.textContent||'';                                               // хаалттай <details>, далд хэсгийн текст ч орно
  return {why,btn,all,rows};                                                 // буцаана (+ хүснэгтийн мөрүүд)
}"""   # JS төгсгөл
URL_MASK_RE = re.compile(r"https?://\S+|\b[\w\-]+(?:\.[\w\-]+)*\.(?:mn|com|org|net|int|gov|io)\b(?:/\S*)?", re.I)   # холбоос, домэйн (1212.mn, mongolbank.mn, tender.gov.mn) — эх сурвалжийн ишлэл
DEVX_RES = [                                                                 # (нэр, хэв маяг) — иргэнд харагдах ёсгүй зүйлс
    ("файлын нэр", re.compile(r"\b[\w\-]+\.(?:json|py|yml|yaml|csv)\b", re.I)),   # macro.json, analysis.py, data.csv
    ("ҮСХ-ны хүснэгтийн код", re.compile(r"\bDT_NSO\w*")),                     # DT_NSO, DT_NSO_0300_001V1 мэт дотоод код
    ("хүснэгтийн баганын заалт", re.compile(r"(?<!\w)[A-ZА-ЯӨҮ]{1,2}\s?баган(?:а|ы|ад)\b")),   # «H багана», «AB баганы» — Excel-ийн дотоод заалт
    ("snake_case код", re.compile(r"(?<![\w/.\-])[a-z][a-z0-9]*_[a-z0-9_]*[a-z0-9]\b")),   # tender_flags, tenders_latest мэт програмын нэр
    ("англи техник үг «flags»", re.compile(r"(?<![\w/.\-])flags?\b", re.I)),   # «→ flags» мэт өгөгдлийн талбарын нэр
    ("хаалтан дахь латин код", re.compile(r"\(\s*[a-z][a-z0-9]{2,}\s*,")),    # «(nrej, …» — товчилсон дотоод нэр (glossary «(yield)»-г алгасна)
    ("хэллэг «каноник»", re.compile(r"каноник\w*", re.I)),                     # програмчлалын жаргон → «үндсэн», «албан»
    ("«(JSON)» шошго", re.compile(r"\(JSON\)")),                                # «Татах (JSON)»
    ("«0 сарын дараа»", re.compile(r"(?<![\d.,])0 сарын дараа")),              # эвгүй хэллэг → «одоо»
    ("ижил төгсгөлтэй хүрээ", re.compile(r"(?<![\d.,\-–/])(\d[\d,.]*\d|\d)\s*(?:[–—]|\s-\s)\s*\1(?![\d.,\-–])")),   # «5,700–5,700₮»
    ("«улирал-ын»", re.compile(r"улирал-ын")),                                   # → «улирлын»
]


def devtext_check(store):
    """19. Иргэнд харагдах pane (code/docs-оос бусад)-ийн текст + popup-д файлын нэр, техник үг, эвгүй хэллэг байгаа эсэх. Одоохондоо WARN."""
    chk = "19.devtext"                                                       # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                      # pane текст, popup/товч
    hits = []                                                                # (pane, төрөл, жишээ)
    for p, t in T.items():
        if p in CODE_PANES:                                                  # хөгжүүлэгчийн табыг алгасна
            continue
        x = X.get(p, {})                                                     # энэ pane-ийн popup/товч
        seen = set()                                                         # pane дотор ижил жишээг давтахгүй (эх үүсвэр хооронд ч)
        for src, body in (("", t), ("popup", "\n".join(x.get("why", []))), ("далд", x.get("all", ""))):  # харагдах текст, popup, дараа нь хаалттай/далд хэсэг
            masked = URL_MASK_RE.sub(lambda m: " " * len(m.group(0)), body)  # эх сурвалжийн холбоос/домэйныг (1212.mn г.м.) хоосон зайгаар далдална — байрлал хэвээр
            for name, rg in DEVX_RES:
                for m in rg.finditer(masked):                                # далдалсан текстээс хайна (худал илрэлгүй)
                    ex = re.sub(r"\s+", " ", body[max(0, m.start() - 30):m.end() + 15]).strip()   # эргэн тойрны текст
                    if (name, m.group(0)) in seen:                           # ижил үг давтагдвал нэг л удаа
                        continue
                    seen.add((name, m.group(0)))
                    hits.append((p + (f" ({src})" if src else ""), name, ex))  # бүртгэнэ (эх үүсвэрийг тэмдэглэнэ)
        for b in x.get("btn", []):                                           # товчны шошгонд GitHub
            if re.search(r"github", b, re.I):
                hits.append((p, "товчинд «GitHub»", re.sub(r"\s+", " ", b)[:60]))
    if not hits:
        add("PASS", chk, f"{len(T) - len(CODE_PANES & set(T))} pane + popup-д файлын нэр, DT_NSO, баганын заалт, snake_case, flags, «каноник», (JSON), GitHub товч, «0 сарын дараа», ижил хүрээ, «улирал-ын» алга")   # шинэ хэв маягийг жагсаав
        return
    for i, (p, name, ex) in enumerate(hits[:8]):                             # хамгийн ихдээ 8 жишээ
        pre = f"нийт {len(hits)} — " if i == 0 else ""                       # эхний мөрөнд нийт тоо
        add("WARN", chk, f"{pre}{p}: {name} — «…{ex}…»")


# ---------- 21. Ханшийн таамгийн суурь («сарын дундаж 3,604₮-өөс +6.5%» ба «өнөөдрийн 3,625₮-өөс +5.9%») ----------
FXBASE_PANES = ("adv", "home", "dash")                                       # шалгах pane (Зөвлөмж гол, нүүр/самбар нэмэлт)
FXBASE_RE = re.compile(r"([\d,]{4,})\s?₮-өөс\s*([+−\-]\s?\d+(?:\.\d+)?)\s?%")    # «3,604₮-өөс +6.5%» — суурь, хувь
FXTGT_RE = re.compile(r"([\d,]{4,})\s?₮")                                     # өмнөх таамгийн дүн «≈3,838₮»
SENT_RE = re.compile(r"(?<!\d)[.!?](?!\d)|\n")                                # өгүүлбэр хуваагч (тооны цэгийг алгасна; «;» нэг өгүүлбэр)


def fxbase_check(store):
    """21. Нэг таамаг (≈X₮)-т өөр суурь (сарын дундаж / өнөөдөр)-аас өөр % байгаа ба хоёр суурийг нэг өгүүлбэрт нэрлээгүй бол → WARN."""
    chk = "21.fxbase"                                                        # шалгалтын нэр
    T = store.get("text", {})                                                # pane текст
    warned, seen_any = False, False                                          # WARN гарсан эсэх, хос олдсон эсэх
    for p in FXBASE_PANES:
        t = T.get(p)
        if not t:                                                            # pane алга → алгасна
            continue
        groups = {}                                                          # таамаг → {суурь: хувь}
        for m in FXBASE_RE.finditer(t):
            pre = t[max(0, m.start() - 80):m.start()]                        # суурийн өмнөх 80 тэмдэгт
            tg = [g.group(1) for g in FXTGT_RE.finditer(pre) if not pre[g.end():].startswith("-өөс")]   # тэнд байгаа ₮ дүн (өөр суурь «…₮-өөс»-ийг хасна)
            if not tg:                                                       # таамаг олдсонгүй → алгасна
                continue
            base, pct = m.group(1), re.sub(r"\s", "", m.group(2)).replace("−", "-")   # суурь, хувь (тэмдэгтэй)
            groups.setdefault(tg[-1], {}).setdefault(base, set()).add(pct)  # хамгийн ойрын дүнг таамаг гэж үзнэ
        sents = SENT_RE.split(t)                                             # өгүүлбэрүүд
        for tgt, bases in groups.items():
            if len(bases) < 2:                                               # ганц суурь → зөрчилгүй
                continue
            pcts = {x for v in bases.values() for x in v}                    # бүх хувь
            if len(pcts) < 2:                                                # хувь ижил → зөрчилгүй
                continue
            seen_any = True                                                  # хос олдсон
            bl = list(bases)                                                 # суурийн жагсаалт
            both = any(all(b in s for b in bl) for s in sents)               # бүх суурийг нэг өгүүлбэрт нэрлэсэн эсэх
            if both:                                                         # тайлбарласан → OK
                continue
            warned = True
            desc = ", ".join(f"{b}₮-өөс {'/'.join(sorted(v))}%" for b, v in bases.items())   # «3,604₮-өөс +6.5%, 3,625₮-өөс +5.9%»
            add("WARN", chk, f"{p}: ≈{tgt}₮ таамагт өөр суурь — {desc}; хоёр суурийг (сарын дундаж / өнөөдрийн ханш) нэг өгүүлбэрт нэрлэж тайлбарла")
    if not warned:                                                           # зөрчил алга → PASS
        add("PASS", chk, "ханшийн таамгийн суурь нэг утгатай" + (" (өөр суурийг нэг өгүүлбэрт тайлбарласан)" if seen_any else ""))


# ---------- 22. Бичсэн арифметик («A + B = C», «A × B ≈ C») ба «нийт 100%» хувийн нийлбэр ----------
AR_TOK_RE = re.compile(                                                      # нэг мөрийг токен болгох хэв маяг (дарааллаар нь)
    r"(?P<ws>[ \u00a0\u2009\u202f]+)"                                         # зай (алгасна)
    r"|(?P<glued>\d[\d,.]*(?:[-–—/:]\d[\d,.]*)+)"                             # огноо 2026-12-25, хүрээ 3,400–4,300, утас 7011-2345, цаг 17:30 → тоо биш
    r"|(?P<num>~?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s?%)?(?:₮|\$)?(?:-[А-Яа-яӨөҮүЁё]+)?)"   # тоо (~, $, таслал, аравтын, %, ₮, «-ийн» нөхцөл)
    r"|(?P<op>[+×÷−-])"                                                      # үйлдэл (нэмэх, үржих, хуваах, хасах)
    r"|(?P<lp>\()|(?P<rp>\))"                                                 # хаалт
    r"|(?P<rel>[=≈])"                                                        # тэнцүү / ойролцоо
    r"|(?P<unit>[%₮$])"                                                      # тусдаа нэгжийн тэмдэг
    r"|(?P<word>[А-Яа-яӨөҮүЁё]+(?:-[А-Яа-яӨөҮүЁё]+)?)"                         # кирилл үг (шошго: «зарлага», «их наяд»)
    r"|(?P<other>.)")                                                        # бусад тэмдэгт (латин үсэг, «·», «→», «:») → гинжийг таслана
AR_SCALE = {"мянга", "мянган", "сая", "тэрбум", "наяд"}                       # хэмжээний үг (өөр өөр байвал харьцуулахгүй)
AR_SUM_RE = re.compile(r"(?:нийт|нийлбэр|бүгд|дүн)[^\d%\n]{0,12}100\s?%")     # «нийт 100%», «нийлбэр нь 100%» — хувийн нийлбэрийн шошго
AR_PCT_RE = re.compile(r"(?<![\d.,+−\-])(\d{1,3}(?:\.\d+)?)\s?%")             # тэмдэггүй хувь (өөрчлөлт «+5%»-ийг алгасна)
AR_PERIOD_RE = re.compile(r"^(?:сар|жил|хоног|өдр|улирл|долоо)", re.I)        # хугацааны үг («12 сарын», «5 жилийн») — өмнөх тоо нь шошго


def ar_tokens(line):                                                           # мөрийг токенд хуваагч
    """Мөрийг (төрөл, текст, өмнө зайтай, дараа зайтай) токенуудад хуваана."""
    out = []                                                                 # токены жагсаалт
    for m in AR_TOK_RE.finditer(line):                                         # давталт
        k = m.lastgroup                                                      # токены төрөл
        if k == "ws":                                                        # зайг өмнөх токенд тэмдэглэнэ
            if out:                                                            # нөхцөл шалгана
                out[-1][3] = True                                            # өмнөх токены дараа зай бий
            continue                                                           # алгасна
        if k == "num" and out and not out[-1][3] and out[-1][1] in ",." and len(out) > 1 and out[-2][0] == "num":   # «1001,531.2» — өмнөх тоонд наалдсан хэсэг → тоо биш
            k = "other"                                                        # утга оноох
        out.append([k, m.group(0), bool(out) and out[-1][3] or not out, False])   # [төрөл, текст, өмнө зай/эхлэл, дараа зай]
    for j in range(len(out) - 3):                                              # «12 сарын таамаг +14.3%» — хугацааны тоо нь шошго
        if out[j][0] != "num" or out[j + 1][0] != "word" or not AR_PERIOD_RE.match(out[j + 1][1]):   # тоо + хугацааны үг биш → алгасна
            continue                                                           # алгасна
        k2 = j + 2                                                             # хугацааны үгийн араас
        while k2 < len(out) and out[k2][0] == "word" and k2 - j <= 3:          # 1–2 нэмэлт шошго үг («таамаг», «чиг»)
            k2 += 1                                                            # шилжүүлнэ
        if (k2 + 1 < len(out) and out[k2][0] == "op" and out[k2][1] in "+−-"   # дараа нь наалдсан тэмдэгтэй тоо
                and out[k2][2] and not out[k2][3] and out[k2 + 1][0] == "num"):   # «таамаг +14.3%» (+ ба тоо наалдсан)
            out[j][0] = "word"                                                 # «12», «5» нь нэмэгдэхүүн биш, шошгын нэг хэсэг
    return out                                                                 # үр дүнг буцаана


def ar_num(s, pct_mode):                                                       # тоон токеныг утга болгогч
    """Тооны токеныг (утга, аравтын орон, %, хэмжээний үг биш) болгоно; pct_mode=True бол % → /100."""
    s = re.sub(r"-[А-Яа-яӨөҮүЁё]+$", "", s)                                  # «-ийн» нөхцөлийг хасна
    pct = "%" in s                                                           # хувь эсэх
    core = re.sub(r"[~$₮%\s,]", "", s)                                       # цэвэр тоо
    d = len(core.split(".")[1]) if "." in core else 0                        # харагдах аравтын орон
    v = float(core)                                                          # утга
    if pct and pct_mode:                                                     # хувийг бутархай болгоно
        v, d = v / 100, d + 2                                                  # утга оноох
    return v, d, pct                                                           # үр дүнг буцаана


class ArParse:                                                                 # илэрхийлэл задлагч
    """Жижиг задлагч: side := term (op term)*, term := шошго* [±] (тоо | (side)) шошго*. Үсэгтэй (хувьсагч) бол None."""
    def __init__(self, toks):                                                  # эхлүүлэх
        self.t, self.i = toks, 0                                             # токенууд, байрлал

    def peek(self, k=0):                                                       # дараагийн токеныг харах
        j = self.i + k                                                       # харах байрлал
        return self.t[j] if j < len(self.t) else None                        # токен эсвэл None

    def labels(self, lim):                                                     # шошго үгсийг алгасах
        n = 0                                                                # уншсан шошгын тоо
        while self.peek() and self.peek()[0] in ("word", "unit") and n < lim:   # кирилл үг / нэгж
            self.i += 1; n += 1                                                # байрлалыг шилжүүлнэ/сэргээнэ
        return n                                                               # үр дүнг буцаана

    def atom(self):                                                            # тоо эсвэл хаалт
        tk = self.peek()                                                     # одоогийн токен
        sign, expl = 1, False                                                # нэгт тэмдэг, тэмдэг бичигдсэн эсэх
        if tk and tk[0] == "op" and tk[1] in "+−-" and not tk[3]:            # «−1.03», «+5» — тоонд наалдсан тэмдэг
            nx = self.peek(1)                                                # дараагийн токен
            if nx and nx[0] in ("num", "lp"):                                  # нөхцөл шалгана
                sign = -1 if tk[1] != "+" else 1                               # утга оноох
                expl = True                                                    # «+14.3%» — тэмдэгтэй утга (өөрчлөлт)
                self.i += 1; tk = nx                                           # байрлалыг шилжүүлнэ/сэргээнэ
        if not tk:                                                           # мөр дууссан
            return None                                                        # хүчингүй
        if tk[0] == "num":                                                   # тоо
            self.i += 1                                                        # байрлалыг шилжүүлнэ/сэргээнэ
            return ("n", tk[1], sign, expl)                                    # үр дүнг буцаана (4-р нь тэмдэгтэй эсэх)
        if tk[0] == "lp":                                                    # хаалттай дэд илэрхийлэл
            self.i += 1                                                        # байрлалыг шилжүүлнэ/сэргээнэ
            e = self.side(inner=True)                                          # бодолт/задлалт
            if e is None or not self.peek() or self.peek()[0] != "rp":       # хаалт хаагдаагүй/үсэгтэй → хүчингүй
                return None                                                    # хүчингүй
            self.i += 1                                                        # байрлалыг шилжүүлнэ/сэргээнэ
            e = ("p", e)                                                     # хаалтыг тэмдэглэнэ (эрэмбэ алдагдахгүй)
            return ("neg", e) if sign < 0 else e                               # үр дүнг буцаана
        return None                                                          # тоо ч, хаалт ч биш

    def term(self, inner):                                                     # нэг гишүүн
        st = self.i                                                          # эхлэл
        if not inner and self.labels(3) and self.peek() and self.peek()[0] == "op" and self.peek()[3]:   # «инфляц + …» — үг өөрөө операнд → хүчингүй
            return None                                                        # хүчингүй
        if inner and self.peek() and self.peek()[0] == "word":               # хаалтан доторх үг (хувьсагч) → хүчингүй
            return None                                                        # хүчингүй
        a = self.atom()                                                      # гол тоо
        if a is None:                                                          # нөхцөл шалгана
            self.i = st                                                        # байрлалыг шилжүүлнэ/сэргээнэ
            return None                                                        # хүчингүй
        if not inner:                                                          # нөхцөл шалгана
            self.labels(3)                                                   # араас нь шошго («зарлага», «их наяд ₮»)
        return a                                                               # одоогийн илэрхийллийг буцаана

    def side(self, inner=False):                                               # тэнцүүгийн нэг тал
        a = self.term(inner)                                                 # эхний гишүүн
        if a is None:                                                          # нөхцөл шалгана
            return None                                                        # хүчингүй
        while True:                                                            # үйлдэл дуустал
            tk = self.peek()                                                 # үйлдэл байна уу
            if not tk or tk[0] != "op":                                        # нөхцөл шалгана
                return a                                                       # одоогийн илэрхийллийг буцаана
            if tk[1] in "−-" and not (tk[2] and tk[3]):                      # хасахыг зөвхөн хоёр талдаа зайтай үед (огноо/«r)−n»-ийг алгасна)
                return a                                                       # одоогийн илэрхийллийг буцаана
            st = self.i                                                        # утга оноох
            self.i += 1                                                        # байрлалыг шилжүүлнэ/сэргээнэ
            b = self.term(inner)                                             # дараагийн гишүүн
            if b is None:                                                    # «× ханш» мэт үгтэй → энд зогсоно
                self.i = st                                                    # байрлалыг шилжүүлнэ/сэргээнэ
                return None if inner else ("bad", a)                           # хаалтанд хүчингүй, гадна хэсэгчилсэн
            a = (tk[1], a, b)                                                # бинар зангилаа (дараалал: зүүнээс баруун, × ÷ эрэмбэ доор)


def ar_prec(e):                                                                # × ÷ эрэмбэ
    """Зүүнээс баруун модыг × ÷ эхэлж бодох эрэмбэтэй болгоно."""
    flat, ops = [], []                                                       # гишүүд, үйлдлүүд
    while isinstance(e, tuple) and e[0] in "+×÷−-" and len(e) == 3:            # давтана
        flat.append(ar_prec_leaf(e[2])); ops.append(e[0]); e = e[1]          # баруунаас нь задална
    flat.append(ar_prec_leaf(e)); flat.reverse(); ops.reverse()              # зөв дараалал
    terms, cur = [], flat[0]                                                 # нэмэх/хасахаар хуваасан гишүүд
    sg = []                                                                  # гишүүдийн тэмдэг
    for op, x in zip(ops, flat[1:]):                                           # давталт
        if op in "×÷":                                                         # нөхцөл шалгана
            cur = (op, cur, x)                                               # үржвэрийг шууд нийлүүлнэ
        else:                                                                  # эсрэг тохиолдол
            terms.append(cur); sg.append(op); cur = x                        # шинэ нэмэгдэхүүн
    terms.append(cur)                                                          # бүртгэнэ
    out = terms[0]                                                             # утга оноох
    for op, x in zip(sg, terms[1:]):                                           # давталт
        out = (op, out, x)                                                   # нэмэх/хасах
    return out                                                                 # үр дүнг буцаана


def ar_prec_leaf(e):                                                           # навч/хаалтыг эрэмбэлэх
    if isinstance(e, tuple) and e[0] == "neg":                               # хасах тэмдэгтэй хаалт
        return ("neg", ar_prec_leaf(e[1]))                                     # үр дүнг буцаана
    if isinstance(e, tuple) and e[0] == "p":                                 # хаалтан доторх модыг тусад нь эрэмбэлнэ
        return ar_prec(e[1])                                                   # үр дүнг буцаана
    if isinstance(e, tuple) and len(e) == 3 and e[0] in "+×÷−-":             # хаалтан доторх мод
        return ar_prec(e)                                                      # үр дүнг буцаана
    return e                                                                 # тоо


def ar_eval(e, pm):                                                            # модыг бодох
    """(утга, үржих/хуваахаас гарах алдаа, навчны дугуйлалт h, макс аравтын орон, хувь_тоо, нийт_тоо)."""
    if e[0] == "n":                                                          # тоо
        v, d, p = ar_num(e[1], pm)                                    # тооны утга, орон, хувь
        return v * e[2], 0.0, 0.5 * 10 ** -d, d, int(p), 1                     # үр дүнг буцаана
    if e[0] == "neg":                                                        # −(…)
        v, er, h, d, p, n = ar_eval(e[1], pm)                                  # бодолт/задлалт
        return -v, er, h, d, p, n                                              # үр дүнг буцаана
    op, a, b = e                                                             # бинар
    va, ea, ha, da, pa, na = ar_eval(a, pm)                                    # бодолт/задлалт
    vb, eb, hb, db, pb, nb = ar_eval(b, pm)                                    # бодолт/задлалт
    d, p, n = max(da, db), pa + pb, na + nb                                  # орон, хувь, тоо
    if op == "+":                                                              # нөхцөл шалгана
        return va + vb, ea + eb, 0.0, d, p, n                                # нэмэхэд дугуйлалтыг тусад нь (1.5 орон) тооцно
    if op in "−-":                                                             # нөхцөл шалгана
        return va - vb, ea + eb, 0.0, d, p, n                                # хасах
    if op == "×":                                                              # нөхцөл шалгана
        return va * vb, abs(vb) * (ea + ha) + abs(va) * (eb + hb), 0.0, d, p, n   # үржвэрийн алдаа дамжина
    if vb == 0:                                                              # тэгд хуваах → бодохгүй
        raise ZeroDivisionError                                                # тэгд хуваахыг дээр барина
    return va / vb, (ea + ha) / abs(vb) + abs(va) * (eb + hb) / vb ** 2, 0.0, d, p, n   # хуваах


def ar_has_op(e):                                                              # үйлдэлтэй эсэх
    return isinstance(e, tuple) and (e[0] in ("neg", "p") and ar_has_op(e[1]) or len(e) == 3 and e[0] in "+×÷−-")   # үйлдэлтэй эсэх


def ar_chains(line):                                                           # гинж хайгч
    """Мөрөөс «илэрхийлэл (=|≈) илэрхийлэл …» гинжүүдийг олно → [(эх текст, [(мод, текст)], [rel])]."""
    toks = ar_tokens(line)                                                   # токенууд
    res, i = [], 0                                                           # олдсон гинж, байрлал
    while i < len(toks):                                                       # давтана
        prev = toks[i - 1][0] if i else None                                 # өмнөх токен
        if prev in ("op", "lp", "num", "rp") or toks[i][0] not in ("num", "lp", "op", "word", "unit"):   # хэсэгчилсэн илэрхийлэл эсвэл тоо биш эхлэл → алгасна
            i += 1; continue                                                   # алгасна
        P = ArParse(toks); P.i = i                                           # энэ байрлалаас задлана
        a = P.side()                                                           # бодолт/задлалт
        if a is None or a[0] == "bad" or not P.peek() or P.peek()[0] != "rel":   # эхний тал + тэнцүү тэмдэг заавал
            i += 1; continue                                                   # алгасна
        sides, rels, st = [(a, i, P.i)], [], i                               # талууд, тэмдгүүд
        while P.peek() and P.peek()[0] == "rel":                               # давтана
            r = P.peek()[1]; P.i += 1                                        # = эсвэл ≈
            j = P.i                                                            # байрлалыг шилжүүлнэ/сэргээнэ
            b = P.side()                                                       # бодолт/задлалт
            if b is None or b[0] == "bad":                                   # баруун тал хүчингүй → гинж дуусна
                P.i = j - 1 if b is None else P.i                              # байрлалыг шилжүүлнэ/сэргээнэ
                break                                                          # гинжийг дуусгана
            sides.append((b, j, P.i)); rels.append(r)                          # байрлалыг шилжүүлнэ/сэргээнэ
        if rels:                                                               # нөхцөл шалгана
            res.append(([(s, " ".join(t[1] for t in toks[x:y])) for s, x, y in sides], rels,  # бүртгэнэ
                        " ".join(t[1] for t in toks[st:P.i])))                # (талууд, тэмдгүүд, эх текст)
        i = max(P.i, i + 1)                                                  # гинжийн араас үргэлжлүүлнэ
    return res                                                                 # үр дүнг буцаана


def ar_scale_ok(text):                                                         # хэмжээний үг шалгагч
    sc = {w for w in AR_SCALE if w in text}                                  # гинжинд орсон хэмжээний үг
    return len(sc) <= 1                                                      # өөр өөр (сая ба тэрбум) бол харьцуулахгүй


def ar_cmp(a, b, r):                                                           # хоёр тал харьцуулагч
    """Хоёр талыг (% = нэгж / % = бутархай) хоёр горимоор харьцуулна → (таарсан эсэх, (зүүн, баруун, горим))."""
    best = None                                                              # тайланд гаргах бодолт
    for pm in (False, True):                                                 # аль нэг горим таарвал OK
        try:                                                                   # тэгд хуваахаас сэргийлнэ
            va, ea, _, da, pa, _ = ar_eval(ar_prec(a), pm)                     # бодолт/задлалт
            vb, eb, _, db, pb, _ = ar_eval(ar_prec(b), pm)                     # бодолт/задлалт
        except ZeroDivisionError:                                              # тэгд хуваасан
            return True, None                                                # бодох боломжгүй → алгасна
        if pm and pa + pb == 0:                                              # хувьгүй бол 2-р горим хэрэггүй
            continue                                                           # алгасна
        u = 10 ** -min(da, db)                                               # харагдах сүүлийн орон
        tol = (max(1.5 * u, 0.01 * abs(vb)) if r == "≈" else 1.5 * u) + ea + eb   # «=»: ±1.5 орон, «≈»: 1% хүртэл (+үржвэрийн дугуйлалт)
        if abs(va - vb) <= tol + 1e-9:                                         # нөхцөл шалгана
            return True, None                                                  # үр дүнг буцаана
        if best is None:                                                       # нөхцөл шалгана
            best = (va, vb, pm)                                              # эхний (%=нэгж) бодолтыг тайланд
    return False, best                                                         # үр дүнг буцаана


def ar_check_line(line):                                                       # нэг мөрийг шалгагч
    """Нэг мөрийн бичсэн арифметикийг шалгана → (шалгасан тоо, [(эх текст, тайлбар)])."""
    n, bad = 0, []                                                           # шалгасан харьцуулалт, зөрүү
    for sides, rels, src in ar_chains(line):                                   # давталт
        if not ar_scale_ok(src):                                             # өөр хэмжээний нэгжтэй → алгасна
            continue                                                           # алгасна
        for k, r in enumerate(rels):                                           # давталт
            (a, ta), (b, tb) = sides[k], sides[k + 1]                        # хоёр зэргэлдээ тал
            signed1 = isinstance(a, tuple) and a[0] == "n" and len(a) > 3 and a[3]   # зүүн тал ганц тэмдэгтэй утга («таамаг +14.3% = ханш +1.5 + чиг +12.8»)
            if not ar_has_op(a) and not (signed1 and ar_has_op(b)):          # зүүн тал ганц тоо («1$ = …», «1 CNY =») → тодорхойлолт, алгасна
                continue                                                       # алгасна
            ok, best = ar_cmp(a, b, r)                                       # хоёр талыг харьцуулна
            if not ok and ar_has_op(b):                                      # «A = B × C = D» гүйдэг бичлэг: B нь A-тай тэнцүү бол OK
                b0 = b                                                       # баруун талаас эхэлнэ
                while isinstance(b0, tuple) and len(b0) == 3 and b0[0] in "+×÷−-":  # давтана
                    b0 = b0[1]                                               # баруун талын эхний гишүүн
                ok = ar_cmp(a, b0, r)[0]                                       # бодолт/задлалт
            n += 1                                                             # утга оноох
            if not ok and best:                                                # нөхцөл шалгана
                va, vb, pm = best                                              # утга оноох
                bad.append((src, f"{ta} = {va:,.4g}{' (% → бутархай)' if pm else ''}, бичсэн нь {tb}"))   # зөрүүг тайлбарлана
    for s in re.split(r"(?<!\d)[.;](?!\d)", line):                           # өгүүлбэр бүрээр хувийн нийлбэр
        m = AR_SUM_RE.search(s)                                      # «нийт 100%» шошго
        if not m or "+" in s or "=" in s:                                    # шошгогүй, эсвэл дээрх арифметикээр шалгасан → алгасна
            continue                                                           # алгасна
        rest = s[:m.start()] + " " * (m.end() - m.start()) + s[m.end():]     # «нийт 100%»-ийг хасна
        ps = AR_PCT_RE.findall(rest)                                         # бусад хувь
        if len(ps) < 2 or re.search(r"[+−]\s?\d", rest):                     # хэсэг цөөн эсвэл өөрчлөлт (±) холилдсон → итгэлгүй, алгасна
            continue                                                           # алгасна
        tot = sum(float(x) for x in ps)                                      # нийлбэр
        tol = sum(0.5 * 10 ** -(len(x.split(".")[1]) if "." in x else 0) for x in ps) + 0.05   # дугуйлалтын зөвшөөрөл
        n += 1                                                                 # утга оноох
        if abs(tot - 100) > tol:                                               # нөхцөл шалгана
            bad.append((s.strip()[:120], f"хувиуд {' + '.join(ps)} = {tot:g}%, «100%» биш"))   # нийлбэр таарсангүй
    return n, bad                                                              # үр дүнг буцаана


AR_SELFTEST = [                                                              # (жишээ текст, зөрүү гарах ёстой эсэх)
    ("суурь ~4% + 5.9% ≈ 10.1% болно", True),                                # мэдэгдсэн алдаа: 4 + 5.9 = 9.9
    ("Шалгалт: 33.40 + 0.79 + 1.23 = 35.42 их наяд ₮ ✓", False),            # зөв нийлбэр
    ("30.30 − 31.33 зарлага = −1.03 их наяд ₮ алдагдал", False),             # шошготой хасах, сөрөг үр дүн
    ("1,000,000 × (1 + 12.98%) = 1,000,000 × 1.1298 = 1,129,800₮", False),  # % = бутархай горим
    ("Товч: (1 + 12.98%) ÷ (1 + 4.01%) − 1 = 1.1298 ÷ 1.0401 − 1 = 8.6%.", False),   # хаалт, хуваах
    ("Жишээ (хүнс): 0.173 × 81.5% ≈ 14.1 нэгж.", False),                     # % = нэгж горим
    ("1$ = 1,129,800 ÷ 286.7 = 3,940₮ байх ёстой", False),                   # «1$ =» тодорхойлолтыг алгасна
    ("улсын 1,826.2 + орон нутгийн 425.9 − нэгдсэн 799.6 = 1,452.5 тул", False),   # дундаа шошготой
    ("12 + 5 = 19 болно", True),                                             # бүхэл тооны алдаа
    ("2.0 × 3.5 = 7.5", True),                                               # үржвэрийн алдаа
    ("2026-12-25 = 2026 он", False),                                         # огноо → алгасна
    ("3,400–4,300 = 900", False),                                            # хүрээ → алгасна
    ("утас 7011-2345 = 1", False),                                           # утасны дугаар → алгасна
    ("хүү = 2 + инфляц + 0.5 × (инфляц − зорилт)", False),                   # хувьсагчтай томьёо → алгасна
    ("r = жилийн хүү ÷ 12, n = сар", False),                                 # латин хувьсагч → алгасна
    ("Бүтэц: хүнс 65%, үйлчилгээ 21%, бусад 15% (нийт 100%)", False),        # 101 — дугуйлалтын хүрээнд
    ("Бүтэц: хүнс 60%, үйлчилгээ 21%, бусад 15% (нийт 100%)", True),         # 96 ≠ 100
    ("12 + 3 + 252 + 21 = 288₮ × өсөлт 1.58 тул", False),                      # «A = B × C» гүйдэг бичлэг (B = A)
    ("нийт × 1001,531.2 ÷ 1,826.2 × 100 = 83.8%", False),                    # наалдсан тоо («100» + «1,531.2») → алгасна
    ("65% · 21% · 15% хувь", False),                                         # нийлбэрийн шошгогүй → алгасна
    ("Гурилын 12 сарын таамаг +14.3% = ханш +1.5 пп + 5 жилийн чиг +12.8 пп (ханшийн", False),   # «12 сарын», «5 жилийн» нь шошго: 14.3 = 1.5 + 12.8
    ("Гурилын 12 сарын таамаг +14.3% = ханш +1.5 пп + 5 жилийн чиг +11.8 пп", True),   # буруу задаргаа: 1.5 + 11.8 = 13.3 ≠ 14.3
    ("12 сарын + 5 сарын = 17 сар", False),                                  # зайтай «+» — хугацааны тоо нэмэгдэхүүн хэвээр
    ("12 сарын + 5 сарын = 20 сар", True),                                   # буруу нийлбэр хэвээр илэрнэ
]                                                                              # жишээний жагсаалт төгсөв


def arith_selftest():                                                          # өөрийн тест
    """22-ын задлагчийг жижиг жишээгээр шалгана → буруу таарсан жишээнүүдийн жагсаалт."""
    return [s for s, want in AR_SELFTEST if bool(ar_check_line(s)[1]) != want]   # хүлээлттэй зөрсөн жишээ


def arith_check(store):                                                        # 22-р шалгалт
    """22. Таб бүрийн харагдах текст + popup-д бичсэн «A + B = C» мэт арифметик ба «нийт 100%» нийлбэрийг шалгана → зөрүү WARN."""
    chk = "22.arith"                                                         # шалгалтын нэр
    bad_t = arith_selftest()                                                 # эхлээд өөрийгөө шалгана
    if bad_t:                                                                  # нөхцөл шалгана
        add("WARN", chk, f"өөрийн тест {len(bad_t)} жишээнд буруу: " + " | ".join(bad_t[:3]))   # задлагч эвдэрсэн
    T, X = store.get("text", {}), store.get("devx", {})                      # pane текст, popup
    n, hits, seen = 0, [], set()                                             # шалгасан тоо, зөрүү, давхардал
    for p, t in T.items():                                                     # давталт
        if p in CODE_PANES:                                                  # код/баримт табыг алгасна
            continue                                                           # алгасна
        for src, body in (("", t), (" (popup)", "\n".join((X.get(p) or {}).get("why", [])))):   # харагдах текст ба «яаж бодсон» popup
            for line in re.split(r"[\n\t]", body):                           # мөр/хүснэгтийн нүд бүрээр
                if not re.search(r"\d", line) or not re.search(r"[=≈%]", line):   # тоо ба тэмдэггүй мөрийг хурдан алгасна
                    continue                                                   # алгасна
                k, bad = ar_check_line(line)                                   # бодолт/задлалт
                n += k                                                         # утга оноох
                for s, why in bad:                                             # давталт
                    if (p, s) in seen:                                       # ижил зөрүүг нэг pane-д нэг удаа
                        continue                                               # алгасна
                    seen.add((p, s)); hits.append((p + src, s, why))           # бүртгэнэ
    if not hits:                                                               # нөхцөл шалгана
        add("PASS", chk, f"{n} бичсэн тооцоо (A + B = C, ×, ÷, «нийт 100%») шалгав, бүгд таарсан" + ("" if not bad_t else " (өөрийн тест анхаар)"))  # бүртгэнэ
        return                                                                 # үр дүнг буцаана
    for i, (p, s, why) in enumerate(hits[:8]):                               # хамгийн ихдээ 8 жишээ
        pre = f"нийт {len(hits)}/{n} — " if i == 0 else ""                   # эхний мөрөнд нийт тоо
        add("WARN", chk, f"{pre}{p}: «{s[:110]}» — {why}")                     # бүртгэнэ


# ---------- 24. Өрийн үндсэн төлбөр: он бүрийн нийлбэр ≤ 2015–2025 нийт (R15-1) ----------
def principal_check():                                                         # 24-р шалгалт
    """24. state.fin_hist-ийн он бүрийн principal нийлбэр (2015–2025) ≤ debt_history.nso_sum.principal_2015_2025 × 1.05; d_bond+d_loan+d_dom(+d_other) = d_debt."""
    chk = "24.principal"                                                     # шалгалтын нэр
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))       # репогийн хавтас
    try:                                                                       # файл уншина
        A = json.load(open(os.path.join(root, "data", "analysis.json"), encoding="utf-8"))   # шинжилгээний өгөгдөл
    except Exception as e:                                                     # уншиж чадаагүй
        add("FAIL", chk, f"analysis.json уншсангүй: {e}"); return              # бүртгээд гарна
    H = ((A.get("state") or {}).get("fin_hist")) or []                       # он бүрийн өрийн түүх
    if not H:                                                                  # түүх алга
        add("WARN", chk, "analysis.json state.fin_hist алга — шалгаж чадсангүй"); return   # бүртгээд гарна
    try:                                                                       # нийт дүнгийн файл
        DH = json.load(open(os.path.join(root, "data", "debt_history.json"), encoding="utf-8"))   # өрийн түүх (Судлаач)
    except Exception:                                                          # файл алга
        DH = {}                                                                # хоосон
    tot = (DH.get("nso_sum") or {}).get("principal_2015_2025")               # сайтад бичсэн 2015–2025 нийт (тэрбум ₮)
    bad = []                                                                   # (түвшин, мессеж)
    # (a) он бүрийн үндсэн төлбөрийн нийлбэр ≤ нийт + 5%
    yrs = [r for r in H if str(r.get("year", "")).isdigit() and 2015 <= int(r["year"]) <= 2025 and r.get("principal") is not None]   # 2015–2025 оны мөрүүд
    s = sum(r["principal"] for r in yrs)                                       # он бүрийн нийлбэр
    if tot is None:                                                            # нийт дүн олдсонгүй
        bad.append(("WARN", "debt_history.json nso_sum.principal_2015_2025 алга — нийлбэрийг харьцуулж чадсангүй"))   # анхааруулга
    elif s > tot * 1.05:                                                       # нийлбэр нийтээс хэтэрсэн
        ref = {int(r["year"]): r.get("principal") for r in (DH.get("nso_mnt") or []) if r.get("year")}   # ҮСХ-ны он бүрийн зөв дүн
        ex = [f"{r['year']}: {r['principal']:,.1f} ↔ ҮСХ {ref[int(r['year'])]:,.1f}" for r in yrs
              if ref.get(int(r["year"])) and abs(r["principal"] - ref[int(r["year"])]) > 1][:4]   # зөрсөн онууд (≤4)
        bad.append(("FAIL", f"fin_hist.principal {yrs[0]['year']}–{yrs[-1]['year']} ({len(yrs)} он) нийлбэр {s/1000:,.2f} их наяд ₮ > сайтын «2015–2025 нийт» {tot/1000:,.2f} + 5% (оны эхнээс хуримтлагдсан улирлыг давхар нэмсэн? R15-1)"
                        + (" — " + "; ".join(ex) if ex else "")))              # жишээтэй FAIL
    # (b) хэрэгслийн задаргаа: бонд + гадаад зээл + дотоод (+ бусад) = өрийн өөрчлөлт
    big = max((abs(r.get("d_debt") or 0) for r in H), default=0) > 100        # тэрбум ₮ эсэх (их наяд бол жижиг тоо)
    k = 1000 if big else 1                                                     # их наяд ₮ → өгөгдлийн нэгж
    has_other = any("d_other" in r for r in H)                                 # d_other талбар байгаа эсэх
    nb = 0                                                                     # шалгасан он
    for r in H:                                                                # он бүрээр
        if any(r.get(f) is None for f in ("d_debt", "d_bond", "d_loan", "d_dom")):   # дутуу мөр
            continue                                                           # алгасна
        nb += 1                                                                # тоолно
        parts = r["d_bond"] + r["d_loan"] + r["d_dom"]                         # 3 хэрэгслийн нийлбэр
        if has_other:                                                          # d_other байгаа бол хатуу
            diff = parts + (r.get("d_other") or 0) - r["d_debt"]               # зөрүү
            if abs(diff) > 0.01 * k:                                           # 0.01 их наяд ₮-өөс их
                bad.append(("FAIL", f"{r['year']}: бонд {r['d_bond']} + зээл {r['d_loan']} + дотоод {r['d_dom']} + бусад {r.get('d_other')} ≠ өрийн өөрчлөлт {r['d_debt']} (зөрүү {diff:+,.1f})"))   # FAIL
        else:                                                                  # d_other хараахан алга
            diff = parts - r["d_debt"]                                         # зөрүү
            if abs(diff) > 0.05 * k:                                           # 0.05 их наяд ₮-өөс их
                bad.append(("WARN", f"{r['year']}: бонд + зээл + дотоод = {parts:,.1f} ≠ өрийн өөрчлөлт {r['d_debt']:,.1f} (зөрүү {diff:+,.1f}; d_other талбар алга — R15-2)"))   # WARN
    for lvl, m in bad:                                                         # бүртгэнэ
        add(lvl, chk, m)                                                       # тайланд
    if not any(l == "FAIL" for l, _ in bad):                                   # FAIL байхгүй бол
        add("PASS", chk, f"үндсэн төлбөр {len(yrs)} оны нийлбэр {s/1000:,.2f} ≤ нийт {(tot or 0)/1000:,.2f} их наяд ₮ + 5%; задаргаа {nb} он" + ("" if has_other else " (d_other алга)"))   # PASS


# ---------- 25. Тэмдэгийн алдаа («+−220₮», «--5», «++») ----------
SIGN_RE = re.compile(r"\+\+|\+[−\-–](?=\s?\d)|[−\-–][−\-](?=\s?\d)|[−\-]–(?=\s?\d)")   # наалдсан давхар тэмдэг («+−220₮», «--5», «++») → FAIL
SIGN_SP_RE = re.compile(r"(?<=[\d%)₮])\s\+\s[−\-](?=\d)")                    # «A + −0.03» (нэмэх ба хасах тоо) → WARN: «A − 0.03» гэж бичих
SIGN_SKIP_RE = re.compile(r"⬇|↻|PNG|CSV|Excel|JSON|цэвэрл|Харьцуулах|Шинэчлэх", re.I)   # татах/шинэчлэх товчийг дарахгүй
SIGN_BTN_JS = """()=>[...document.querySelectorAll('.pane.on .btns button')].filter(e=>e.offsetParent).map((e,i)=>[i,e.innerText.trim().slice(0,24)])"""   # харагдах сэлгэх товчнууд [индекс, нэр]


def sign_scan(body, where, out, rx=SIGN_RE):                                   # текстээс буруу тэмдэг хайгч
    """body-оос rx-ийн олдвор бүрийг (хаана, орчны хэсэг) болгон out-д нэмнэ."""
    for m in rx.finditer(body or ""):                                          # олдвор бүр
        a, b = max(0, m.start() - 25), min(len(body), m.end() + 20)            # орчны хэсэг
        out.append((where, body[a:b].replace("\n", " ⏎ ").strip()))            # бүртгэнэ


async def worker_sign(browser, tabs, store):                                   # 25: сэлгэх товч дарсны дараах текст
    """25. Таб бүрийн .btns сэлгэх товчийг (ихдээ 20, нийт ≤45 с) дарж, шинээр гарсан текстэд буруу тэмдэг хайна («Дизель» дарахад л гардаг аймгийн жагсаалт г.м.)."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    hits, sp, nclick, t0 = [], [], 0, time.time()                              # олдвор, зайтай олдвор, дарсан тоо, эхлэх цаг
    try:                                                                       # хаахыг баталгаажуулна
        for p, g in tabs:                                                      # таб бүрээр
            if p in CODE_PANES or time.time() - t0 > 45:                       # код таб / хугацаа дууссан бол алгасна
                continue                                                       # алгасна
            if not await goto_tab(page, p, g):                                 # табыг нээнэ
                continue                                                       # нээгдээгүй бол алгасна
            btns = [b for b in await page.evaluate(SIGN_BTN_JS) if b[1] and not SIGN_SKIP_RE.search(b[1])][:20]   # дарах товчнууд
            for i, name in btns:                                               # товч бүрээр
                if time.time() - t0 > 45:                                      # нийт хугацааны хязгаар
                    break                                                      # зогсоно
                try:                                                           # нэг товчны алдаа бусдыг зогсоохгүй
                    await page.evaluate("i=>{const b=[...document.querySelectorAll('.pane.on .btns button')].filter(e=>e.offsetParent)[i];if(b)b.click()}", i)   # товч дарна
                    await page.wait_for_timeout(90)                            # дахин зурагдахыг хүлээнэ
                    txt = await page.evaluate("()=>{const e=document.querySelector('.pane.on');return e?e.innerText:''}")   # pane-ийн текст
                    nclick += 1                                                # тоолно
                    sign_scan(txt, f"{p} [«{name}» дарсны дараа]", hits)        # наалдсан тэмдэг
                    sign_scan(txt, f"{p} [«{name}» дарсны дараа]", sp, SIGN_SP_RE)   # зайтай «+ −»
                except Exception:                                              # товч алга болсон г.м.
                    pass                                                       # алгасна
    finally:                                                                   # үргэлж
        store["sign_btn"] = (hits, sp, nclick)                                 # үр дүнг хадгална
        await ctx.close()                                                      # context хаана


# ---------- 26. «Яаж бодсон бэ?» popup-ын хувь ↔ дарсан тооны хувь ----------
WHYPCT_MAX = {"house": 12, "prices": 8}                                        # pane бүрээс дарах дээд тоо (нийт ≈20, хурдан)
WHYPCT_TOL = 0.05                                                              # зөвшөөрөх зөрүү (пп)
WHYPCT_JS = """([p, n]) => {                                                   // нэг evaluate-д дарж уншина (хурдан)
    const P = document.getElementById('gpop'), pane = document.getElementById('pane-' + p);   // popup, pane
    if (!P || !pane || typeof window.whyHtml !== 'function') return null;     // hook алга → null
    const num = s => { const m = String(s || '').replace(/−/g, '-').replace(/,/g, '').match(/[+-]?\\d+(?:\\.\\d+)?(?=\\s*%)/); return m ? parseFloat(m[0]) : null; };   // эхний «X%»
    let els = [...pane.querySelectorAll('.pct-why')];                          // дарж болох бүх тоо
    if (p === 'prices') els = els.filter(e => e.closest('#diesel-body') || /Бензин|Дизель|дизель|АИ-\\d|түлш/.test(e.closest('#pr-tab tr')?.querySelector('td')?.textContent || ''));   // зөвхөн шатахуун
    els = els.filter(e => /^[+−-]?\\d[\\d,]*(?:\\.\\d+)?\\s*%$/.test(e.textContent.trim()));   // цэвэр «±X.X%» тексттэй
    const out = [];                                                            // үр дүн
    for (const e of els.slice(0, n)) {                                         // n хүртэл
        e.click();                                                             // popup нээнэ (handler синхрон)
        const t = P.innerText || '';                                           // popup текст
        const ms = [...t.replace(/−/g, '-').replace(/,/g, '').matchAll(/=\\s*([+-]?\\d+(?:\\.\\d+)?)\\s*%/g)];   // «= ±X.X%» бүгд
        const row = (e.closest('tr')?.querySelector('td')?.innerText || '').split('\\n')[0].trim().slice(0, 30);   // мөрийн нэр (эхний мөр л)
        out.push({row, el: num(e.textContent), pop: ms.length ? parseFloat(ms[ms.length - 1][1]) : null, txt: e.textContent.trim()});   // элемент ба popup-ын хувь
    }
    P.style.display = 'none'; P.classList.remove('why');                       // popup хаана
    return {total: els.length, out};                                           // нийт ба шалгасан
}"""                                                                           # JS төгсгөл


async def worker_whypct(browser, tabs, store):                                 # 26: popup-ын хувь картын хувьтай таарах эсэх
    """26. pane-house болон «Үнэ»-ийн шатахууны мөрөнд дарж болох хувь (.pct-why)-ийг дарж, popup-ын эцсийн «= ±X.X%»-тэй харьцуулна → зөрүү > 0.05 бол WARN."""
    chk = "26.whypct"                                                          # шалгалтын нэр
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        res, miss = [], []                                                     # үр дүн, hook олдоогүй pane
        for p, nmax in WHYPCT_MAX.items():                                     # pane бүрээр
            g = next((g for q, g in tabs if q == p), None)                     # табын бүлэг
            if not await goto_tab(page, p, g):                                 # таб нээгдээгүй бол
                miss.append(p); continue                                       # алгасна
            r = await asyncio.wait_for(page.evaluate(WHYPCT_JS, [p, nmax]), 5)  # ≤5 с-д дарж уншина
            if not r or not r["total"]:                                        # hook/элемент алга
                miss.append(p); continue                                       # алгасна
            res += [(p, x) for x in r["out"]]                                  # нэгтгэнэ
        cmp_ = [(p, x) for p, x in res if x["el"] is not None and x["pop"] is not None]   # хоёулаа тоотой
        bad = [(p, x) for p, x in cmp_ if abs(x["el"] - x["pop"]) > WHYPCT_TOL]   # зөрсөн
        if miss:                                                               # hook олдоогүй
            add("WARN", chk, f"hooks not found: {', '.join('pane-' + m for m in miss)} (.pct-why / #gpop / whyHtml)")   # WARN
        if bad:                                                                # зөрүүтэй → одоохондоо WARN
            ex = " | ".join(f"{p}: {x['row'] or '?'} «{x['txt']}» ≠ popup «= {x['pop']:+.1f}%»" for p, x in bad[:5])   # ≤5 жишээ
            add("WARN", chk, f"{len(bad)}/{len(cmp_)} дарсан хувь popup-ын үр дүнгээс >{WHYPCT_TOL} зөрүүтэй — {ex}")   # WARN
        elif cmp_:                                                             # бүгд таарсан
            add("PASS", chk, f"{len(cmp_)} дарсан хувь (байр + шатахуун) popup-ын «= ±X.X%»-тэй таарсан")   # PASS
        elif not miss:                                                         # харьцуулах зүйл алга
            add("WARN", chk, f"{len(res)} хувь дарсан ч popup-д «= ±X.X%» олдсонгүй")   # WARN
    except Exception as e:                                                     # шалгагчийн алдаа → WARN (бүхэлдээ унахгүй)
        add("WARN", chk, f"шалгагч алдаа: {type(e).__name__}: {str(e)[:120]}")   # WARN
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


# ---------- 27. Тооцоолуурт бодит бус (сөрөг) үнэ оруулахад ----------
SIM_BAD_VAL = -500                                                             # туршиж оруулах сөрөг үнэ (₮/литр)
SIM_PCT_RE = re.compile(r"[−\-–]\s?(\d[\d,]*(?:\.\d+)?)\s*%")                 # сөрөг хувь «−117.6%»
SIM_RES_RE = re.compile(r"Нийт инфляц\s*\n?\s*[+−\-–]?\d+(?:\.\d+)?\s*пп")     # тооцоолсон «Нийт инфляц ±X пп» үр дүн
SIM_SET_JS = """([id, v]) => {                                                 // утга оруулж, үйл явдал илгээнэ
    const e = document.getElementById(id); if (!e) return null;               // hook алга → null
    const old = e.value; e.value = String(v);                                  // хуучин утгыг хадгалж, шинийг тавина
    e.dispatchEvent(new Event('input', {bubbles: true}));                      // input үйл явдал
    e.dispatchEvent(new Event('change', {bubbles: true}));                     // change үйл явдал
    return old;                                                                // хуучин утгыг буцаана (сэргээхэд)
}"""                                                                           # JS төгсгөл
SIM_WRN_JS = """() => [...document.querySelectorAll('#pane-sim .box.wrn, #pane-sim .wrn, #pane-sim [role=alert], #pane-sim .warn')]   // анхааруулгын элементүүд
    .filter(e => e.offsetParent && /бодит|сөрөг|0-ээс|тэгээс|буруу/i.test(e.innerText)).map(e => e.innerText.trim().slice(0, 80))"""   # харагдах ба «бодит»-той


async def worker_siminput(browser, tabs, store):                               # 27 + 28: тооцоолуурын оролт, ханшийн суурь
    """27. pane-sim-д #sim-ai = −500 оруулж, анхааруулга гарч, −100%-иас доош хувьтай «Нийт инфляц» үр дүн гарахгүй байгааг шалгана. 28-д зориулж pane-sim-ийн текстийг хадгална."""
    chk = "27.siminput"                                                        # шалгалтын нэр
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "sim"), None)                     # sim табын бүлэг
        if not await goto_tab(page, "sim", g):                                 # таб нээгдээгүй бол
            add("WARN", chk, "hooks not found: pane-sim (.tab[data-p=sim])"); return   # WARN, цааш шалгахгүй
        pane_js = "()=>{const e=document.getElementById('pane-sim');return e?e.innerText:''}"   # pane-ийн текст авах JS
        store["sim_txt"] = await page.evaluate(pane_js)                        # 28-д: өөрчлөхөөс өмнөх текст
        old = await page.evaluate(SIM_SET_JS, ["sim-ai", SIM_BAD_VAL])         # сөрөг үнэ оруулна
        if old is None:                                                        # #sim-ai алга
            add("WARN", chk, "hooks not found: #sim-ai (АИ-92 оролт)"); return   # WARN
        await page.wait_for_timeout(300)                                       # дахин тооцоолохыг хүлээнэ
        txt = await page.evaluate(pane_js)                                     # өөрчилсний дараах текст
        wrn = await page.evaluate(SIM_WRN_JS)                                  # харагдах анхааруулга
        await page.evaluate(SIM_SET_JS, ["sim-ai", old])                       # оролтыг сэргээнэ
        i0 = min([i for i in (txt.find("Оролт:"), txt.find("Нийт инфляц")) if i >= 0] or [len(txt)])   # үр дүнгийн хэсгийн эхлэл
        res = txt[i0:]                                                         # зөвхөн үр дүнгийн хэсэг
        low = [m.group(0) for m in SIM_PCT_RE.finditer(res) if float(m.group(1).replace(",", "")) > 100]   # −100%-иас доош хувь
        shown = bool(SIM_RES_RE.search(res))                                   # «Нийт инфляц ±X пп» тооцоолсон эсэх
        if shown and low:                                                      # сөрөг үнээр тооцоолсон үр дүн
            m = SIM_RES_RE.search(res).group(0).replace("\n", " ")             # үр дүнгийн жишээ
            add("FAIL", chk, f"АИ-92 = {SIM_BAD_VAL}₮ оруулахад «{low[0]}» (−100%-иас доош) хувиар «{m}» тооцоолж харуулсан — бодит бус үнэд анхааруулаад тооцоог зогсоох ёстой")   # FAIL
        if not wrn:                                                            # анхааруулга харагдсангүй
            add("WARN", chk, f"АИ-92 = {SIM_BAD_VAL}₮ оруулахад «бодит» гэсэн харагдах анхааруулга (.box.wrn) алга")   # WARN
        if wrn and not (shown and low):                                        # бүх зүйл зөв
            add("PASS", chk, f"АИ-92 = {SIM_BAD_VAL}₮: анхааруулга «{wrn[0][:50]}», −100%-иас доош хувьтай үр дүн алга")   # PASS
    except Exception as e:                                                     # шалгагчийн алдаа → WARN
        add("WARN", chk, f"шалгагч алдаа: {type(e).__name__}: {str(e)[:120]}")   # WARN
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


# ---------- 28. Ханшийн суурийн огноо ба таамгийн хувь ----------
FXB_DATE_RE = re.compile(r"(?:Суурь|суурь)[^\n]{0,40}?(?:USD|\$|ханш)[^\n]{0,60}?(20\d\d)[.\-/](\d\d)[.\-/](\d\d)")   # «Суурь: USD 3,628 (2026.12.27)»
FXB_PCT_RE = re.compile(r"ханш\w*\s+(?:\w+\s+){0,2}таамаг\w*[^%\d\n]{0,20}([+−\-]?\d+(?:[.,]\d+)?)\s*%")   # «ханшийн загварын таамаг +6.5%»


def fxbase2_check(store):                                                      # 28-р шалгалт
    """28. (a) «Суурь: USD …»-ийн хажуудах огноо ≤ өнөөдөр (Улаанбаатар) байх; (b) pane-sim-ийн ханшийн таамгийн хувь = analysis.json fx_spot.fc_pct_spot (±0.1) эсвэл «дундаж» суурийг нэрлэсэн байх."""
    chk = "28.fxbase"                                                          # шалгалтын нэр
    from datetime import datetime                                              # огноо
    from zoneinfo import ZoneInfo                                              # цагийн бүс
    today = datetime.now(ZoneInfo("Asia/Ulaanbaatar")).strftime("%Y-%m-%d")    # өнөөдөр (УБ)
    T = dict(store.get("text", {}))                                            # бүх pane текст
    if store.get("sim_txt"):                                                   # 27-ийн хадгалсан sim текст
        T["sim (27)"] = store["sim_txt"]                                       # нэмнэ
    fut, nd = [], 0                                                            # ирээдүйн огноо, нийт олдсон
    for p, t in T.items():                                                     # pane бүрээр
        for m in FXB_DATE_RE.finditer(t or ""):                                # «Суурь … USD … огноо»
            nd += 1                                                            # тоолно
            d = "-".join(m.groups())                                           # YYYY-MM-DD
            if d > today:                                                      # ирээдүйн огноо
                fut.append((p, d, m.group(0)[:70]))                            # бүртгэнэ
    seen = set()                                                               # давхардлыг хасна
    for p, d, s in fut:                                                        # ирээдүйн огноо бүр
        if (d, s) in seen:                                                     # ижил мөр (sim ба sim (27))
            continue                                                           # алгасна
        seen.add((d, s))                                                       # тэмдэглэнэ
        add("FAIL", chk, f"{p}: ханшийн суурийн огноо {d} > өнөөдөр {today} (УБ) — «{s}»")   # FAIL
    if not fut:                                                                # ирээдүйн огноо алга
        add("PASS" if nd else "WARN", chk, f"«Суурь: USD …» огноо {nd} газар, бүгд ≤ {today}" if nd else "«Суурь: USD … (огноо)» шошго олдсонгүй (hook)")   # PASS / WARN
    try:                                                                       # (b) хэсэг
        fs = json.load(open(os.path.join(DATA_DIR, "analysis.json"), encoding="utf-8")).get("fx_spot") or {}   # fx_spot
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"data/analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    st = store.get("sim_txt") or T.get("sim", "")                              # pane-sim текст
    ms = list(FXB_PCT_RE.finditer(st))                                         # ханшийн таамгийн хувь
    sp = fs.get("fc_pct_spot")                                                 # өнөөдрөөс бодсон таамаг
    if not ms or sp is None:                                                   # hook / өгөгдөл алга
        add("WARN", chk, "hooks not found: pane-sim-д «ханшийн … таамаг ±X%» эсвэл fx_spot.fc_pct_spot алга"); return   # WARN
    bad = []                                                                   # зөрсөн
    for m in ms:                                                               # олдвор бүр
        v = float(m.group(1).replace("−", "-").replace(",", "."))              # хувь
        near = st[max(0, m.start() - 120):m.end() + 120]                       # орчны текст
        if abs(v - sp) > 0.1 and "дундаж" not in near:                         # өөр суурь, тайлбаргүй
            bad.append(f"«{m.group(0).strip()}» ≠ {sp:+.1f}% (өнөөдрийн {fs.get('usd')}₮-өөс)")   # бүртгэнэ
    if bad:                                                                    # зөрүүтэй
        add("WARN", chk, f"ханшийн таамаг 2 өөр суурьтай: pane-sim {bad[0]}; сарын дундаж ({fs.get('base_period')}) суурь гэж бичээгүй")   # WARN
    else:                                                                      # таарсан
        add("PASS", chk, f"pane-sim ханшийн таамаг {len(ms)} газар = fc_pct_spot {sp:+.1f}% эсвэл «дундаж» суурийг нэрлэсэн")   # PASS


# ---------- 29. Гишүүдийн зээлдүүлэгчид хувь хүний нэр ----------
LND_NAME_RE = re.compile(r"(?<![А-ЯЁӨҮа-яёөү])[А-ЯЁӨҮ]\.\s?[А-ЯЁӨҮ][а-яёөү]{2,}")   # «Б.Нэр» / «Б. Нэр» хувь хүний нэр
LND_ORG_RE = re.compile(r"ХХК|ББСБ|ХК\b|ТӨК|LLC|банк|\bсан\b|ХЗХ|НӨҮГ", re.I)   # байгууллагын түлхүүр үг
LND_KEY_RE = re.compile(r"lender|creditor|loan_from", re.I)                   # зээлдүүлэгчийн талбарын нэр


def lnd_hits(path):                                                            # нэг файлаас хувь хүний нэр хайгч
    """officials*.json-ийн members[].years[] доторх lender талбаруудаас «Б.Нэр» хэлбэрийн, байгууллага биш хэсгийг буцаана."""
    d = json.load(open(path, encoding="utf-8"))                                # файлыг уншина
    hits, nf = [], 0                                                           # олдвор, шалгасан талбарын тоо
    for m in d.get("members", []):                                             # гишүүн бүр
        for y in m.get("years", []):                                           # мэдүүлгийн он бүр
            for k, v in y.items():                                             # талбар бүр
                if not LND_KEY_RE.search(k) or not v:                          # зээлдүүлэгчийн талбар биш / хоосон
                    continue                                                   # алгасна
                nf += 1                                                        # тоолно
                vals = v if isinstance(v, list) else [v]                       # жагсаалт эсвэл мөр
                for s in vals:                                                 # утга бүр
                    for part in re.split(r"[,;]", str(s)):                      # таслалаар хэсэглэнэ
                        if LND_NAME_RE.search(part) and not LND_ORG_RE.search(part):   # хувь хүний нэр, байгууллага биш
                            hits.append((m.get("id"), y.get("year"), part.strip()))     # бүртгэнэ
    return hits, nf                                                            # буцаана


LENDER_NAMES_OK = True                                                         # Galaa 2026-12-28: зээлдүүлэгчийн нэр (АТГ-ын ХАСХОМ мэдүүлэг) нийтэд нээлттэй тул сайтад харуулахыг зөвшөөрсөн


def lenders_check():                                                           # 29-р шалгалт
    """29. data/officials_public.json (сайт ачаалдаг) зээлдүүлэгчид «Б.Нэр» хувь хүний нэр байвал FAIL; түүхий officials.json-д байвал WARN (тоо)."""
    chk = "29.lenders"                                                         # шалгалтын нэр
    pub = os.path.join(DATA_DIR, "officials_public.json")                      # нийтийн (нэргүйжүүлсэн) файл
    raw = os.path.join(DATA_DIR, "officials.json")                             # түүхий файл
    try:                                                                       # нийтийн файл
        hits, nf = lnd_hits(pub)                                               # хайна
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"officials_public.json уншсангүй: {type(e).__name__}"); hits, nf = None, 0   # WARN
    if hits:                                                                   # хувь хүний нэр олдсон
        ex = "; ".join(f"id{i} {yr}" for i, yr, _ in hits[:3])                 # жишээ (≤3) — М1: нэрийг хэвлэхгүй, зөвхөн id/он
        add("PASS" if LENDER_NAMES_OK else "FAIL", chk, f"officials_public.json зээлдүүлэгчид хувь хүний нэр {len(hits)} газар" + (" — АТГ-ын ХАСХОМ мэдүүлгийн нээлттэй мэдээлэл (Galaa 2026-12-28 зөвшөөрсөн)" if LENDER_NAMES_OK else f" (дүрэм 4) — {ex}"))   # зөвшөөрсөн бол PASS, үгүй бол FAIL
    elif hits is not None:                                                     # цэвэр
        add("PASS" if nf else "WARN", chk, f"officials_public.json: {nf} зээлдүүлэгчийн талбарт «Б.Нэр» хувь хүний нэр 0" if nf else "officials_public.json-д lenders талбар олдсонгүй (hook)")   # PASS / WARN
    try:                                                                       # түүхий файл
        rh, _ = lnd_hits(raw)                                                  # хайна
    except Exception:                                                          # байхгүй бол
        rh = []                                                                # алгасна
    if rh:                                                                     # түүхий файлд нэр байна
        # Galaa 2026-12-28: зээлдүүлэгчийн нэр нь төрөөс нээсэн мэдээлэл тул асуудалгүй → PASS
        add("PASS", chk, f"түүхий data/officials.json: зээлдүүлэгчийн нэр {len(rh)} газар — АТГ-ын ХАСХОМ мэдүүлгийн нийтэд нээлттэй мэдээлэл (Galaa 2026-12-28 зөвшөөрсөн)")   # PASS
    lenders_html_check(chk)                                                    # М1: HTML-д шингэсэн өгөгдлийг мөн шалгана


def lnd_strings(v):                                                            # JSON утгаас бүх мөрийг гаргагч
    """dict / list / str утгаас бүх текстийг жагсаалт болгоно (null → хоосон)."""
    if isinstance(v, str):                                                     # мөр
        return [v]                                                             # шууд буцаана
    if isinstance(v, dict):                                                    # толь
        return [s for x in v.values() for s in lnd_strings(x)]                 # утга бүрээс
    if isinstance(v, list):                                                    # жагсаалт
        return [s for x in v for s in lnd_strings(x)]                          # элемент бүрээс
    return []                                                                  # тоо / null → алга


LND_HTML_KEY_RE = re.compile(r'"(?:lender|creditor|loan_from)\w*"\s*:\s*', re.I)   # HTML-д шингэсэн JSON-ийн зээлдүүлэгчийн түлхүүр


def lenders_html_check(chk):                                                   # 29-р шалгалтын М1 өргөтгөл
    """29 (М1). index.html (сайт) ба dashboard.html-д шингэсэн JSON-ийн lender/creditor талбараас «Б.Нэр» хайна — зөвхөн тоог мэдээлнэ, нэрийг хэзээ ч хэвлэхгүй."""
    dec = json.JSONDecoder()                                                   # JSON задлагч (байрлалаас уншина)
    base = os.path.dirname(os.path.abspath(HTML_PATH))                         # бүтээгдсэн файлын хавтас
    for fn, lvl in (("index.html", "FAIL"), ("dashboard.html", "WARN")):       # сайт → FAIL, туслах хуулбар → WARN
        path = HTML_PATH if fn == "index.html" else os.path.join(base, fn)     # файлын зам
        try:                                                                   # уншина
            h = open(path, encoding="utf-8").read()                            # HTML текст
        except Exception:                                                      # файл алга
            continue                                                           # алгасна
        nf, nh = 0, 0                                                          # шалгасан талбар, олдсон нэр
        for m in LND_HTML_KEY_RE.finditer(h):                                  # түлхүүр бүр
            try:                                                               # утгыг JSON-оор уншина
                v, _ = dec.raw_decode(h, m.end())                              # утга
            except ValueError:                                                 # JS код (JSON биш)
                continue                                                       # алгасна
            ss = lnd_strings(v)                                                # текстүүд
            if not ss:                                                         # null / тоо
                continue                                                       # алгасна
            nf += 1                                                            # тоолно
            nh += sum(1 for s in ss for part in re.split(r"[,;]", s)           # таслалаар хэсэглэж
                      if LND_NAME_RE.search(part) and not LND_ORG_RE.search(part))   # хувь хүний нэр, байгууллага биш
        if nh:                                                                 # нэр олдсон
            lvl = "PASS" if LENDER_NAMES_OK else lvl                           # зөвшөөрсөн бол PASS (мэдээллийн зорилгоор тоог л бичнэ)
            add(lvl, chk, f"{fn}-д шингэсэн өгөгдөл: {nf} зээлдүүлэгчийн талбарт «Б.Нэр» хувь хүний нэр {nh} газар (дүрэм 4; нэрийг хэвлэхгүй — М1)")   # FAIL / WARN
        else:                                                                  # цэвэр
            add("PASS", chk, f"{fn}-д шингэсэн өгөгдөл: {nf} зээлдүүлэгчийн талбарт «Б.Нэр» хувь хүний нэр 0 (М1)")   # PASS


# ---------- 30. Нүүр табын USD ханш ба огноо ----------
FXD_HOME_RE = re.compile(r"1 USD[^\n]{0,40}\n\s*([\d,]+(?:\.\d+)?)\s*₮[^\n]{0,10}\n\s*(20\d\d)[.\-/](\d\d)[.\-/](\d\d)")   # «1 USD (Монголбанк)\n3,627.61₮\n2026-12-25»


def fxdate_check(store):                                                       # 30-р шалгалт
    """30. Нүүр табын «1 USD» ханш = analysis.json fx_spot.usd; хажуудах огноонд fx_daily.json өөр USD ханш заагаагүй байх."""
    chk = "30.fxdate"                                                          # шалгалтын нэр
    t = (store.get("text") or {}).get("home", "")                              # нүүр табын текст (playwright)
    m = FXD_HOME_RE.search(t)                                                  # ханш + огноо
    if not m:                                                                  # олдсонгүй
        add("WARN", chk, "hooks not found: pane-home-д «1 USD … ₮ \\n YYYY-MM-DD» алга"); return   # WARN
    v = float(m.group(1).replace(",", ""))                                     # харагдсан ханш
    d = "-".join(m.groups()[1:])                                               # харагдсан огноо
    try:                                                                       # өгөгдөл унших
        fs = json.load(open(os.path.join(DATA_DIR, "analysis.json"), encoding="utf-8")).get("fx_spot") or {}   # fx_spot
        ser = json.load(open(os.path.join(DATA_DIR, "fx_daily.json"), encoding="utf-8"))["series"]["USD"]   # өдрийн USD цуваа
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json / fx_daily.json уншсангүй: {type(e).__name__}"); return   # WARN
    daily = {a: b for a, b in ser}                                             # огноо → ханш
    bad = []                                                                   # зөрүүнүүд
    sp = fs.get("usd")                                                         # өнөөдрийн ханш
    if sp is None:                                                             # fx_spot алга
        add("WARN", chk, "analysis.json fx_spot.usd алга")                     # WARN
    elif abs(v - sp) > 0.005:                                                  # ханш зөрсөн
        bad.append(f"ханш {v:,.2f}₮ ≠ fx_spot.usd {sp:,.2f}₮ ({fs.get('date')})")   # бүртгэнэ
    if d in daily and abs(daily[d] - v) > 0.005:                               # тэр огноонд өөр ханш
        own = [a for a, b in ser if abs(b - v) <= 0.005]                       # энэ ханш үнэндээ аль өдрийнх
        bad.append(f"огноо {d}: fx_daily {daily[d]:,.2f}₮ гэж заадаг, {v:,.2f}₮ бол {own[-1] if own else '?'}-ийн ханш")   # бүртгэнэ
    if bad:                                                                    # зөрүүтэй
        add("FAIL", chk, f"pane-home «{v:,.2f}₮ · {d}»: " + "; ".join(bad))     # FAIL
    elif sp is not None:                                                       # таарсан
        add("PASS", chk, f"pane-home 1 USD = {v:,.2f}₮ = fx_spot.usd, огноо {d} fx_daily-тай нийцсэн")   # PASS


# ---------- 31. ФЕД-ийн хүүний хавтан: хугацааг «шийдвэрийн огноо» гэж харуулахгүй ----------
FED_TILE_RE = re.compile(r"ФЕД-ийн хүү\n\s*" + N + r"\s?%[^\n]*((?:\n[^\n]*){0,3})")   # «АНУ-ын ФЕД-ийн хүү\n4.25%» + дараах ≤3 мөр


def fed_check(store):                                                          # 31-р шалгалт
    """31. macro.json fed-д `decided` байхгүй үед хавтан fed.period огноог «шийдвэрийн» огноо мэт харуулахгүй байх (WARN)."""
    chk = "31.fed"                                                             # шалгалтын нэр
    try:                                                                       # macro.json унших
        fed = json.load(open(os.path.join(DATA_DIR, "macro.json"), encoding="utf-8")).get("fed") or {}   # fed хэсэг
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"macro.json уншсангүй: {type(e).__name__}"); return  # WARN
    per, dec = str(fed.get("period") or ""), fed.get("decided")                # хугацаа, шийдвэрийн огноо
    tiles = []                                                                 # (pane, хавтангийн текст)
    for pane, t in (store.get("text") or {}).items():                          # бүх таб
        for m in FED_TILE_RE.finditer(t):                                      # ФЕД хавтан бүр
            tiles.append((pane, m.group(0)))                                   # бүртгэнэ
    tiles = [(p, b) for p, b in tiles if ISO_D_RE.search(b)]                   # зөвхөн огноотой хавтан
    if not tiles:                                                              # огноотой хавтан алга
        add("PASS", chk, "ФЕД-ийн хүүний огноотой хавтан олдсонгүй — шалгах зүйлгүй"); return   # PASS
    if dec:                                                                    # шийдвэрийн огноо мэдэгдэж байна
        add("PASS", chk, f"fed.decided={dec} байгаа — {len(tiles)} хавтан шийдвэрийн огноо харуулж болно"); return   # PASS
    bad = []                                                                   # буруу танилцуулсан хавтан
    for pane, b in tiles:                                                      # хавтан бүр
        if "шийдвэр" not in b:                                                 # «шийдвэр» гэж бичээгүй → зөв
            continue
        ds = set(ISO_D_RE.findall(b))                                          # хавтан дахь огноонууд
        ds = {"-".join(x) for x in ds}                                         # «YYYY-MM-DD» болгох
        if per[:10] in ds or not ds - {per[:10]}:                              # зөвхөн хугацааны огноо (шийдвэрийн биш)
            bad.append(f"{pane}: «{b.replace(chr(10), '⏎')[:90]}»")            # бүртгэнэ
    if bad:                                                                    # асуудалтай
        add("WARN", chk, f"fed.decided алга, гэтэл «шийдвэр» гэсэн хавтанд зөвхөн fed.period={per} огноо (шийдвэрийн огноо мэт): " + " | ".join(bad[:4]))   # WARN
    else:                                                                      # зөв
        add("PASS", chk, f"{len(tiles)} ФЕД хавтан: fed.period={per}-ийг шийдвэрийн огноо мэт харуулаагүй")   # PASS


# ---------- 32. Санхүүжилтийн түүх: дутуу оны алдагдал = тэр сарын бодит өссөн дүн ----------
FH_TOL = 1.0                                                                   # алдагдлын зөвшөөрөх зөрүү (тэрбум ₮)


def finhist_check():                                                           # 32-р шалгалт
    """32. state.fin_hist-ийн q<4 мөрийн алдагдал = budget_bal.json-ийн deficit_month сарын өссөн тэнцэл (−, сая→тэрбум ₮); оны эцсийн таамгийг хольсон бол FAIL. Мөн тухайн оны тооцоонд сангийн хуримтлал 0.0 бол WARN."""
    chk = "32.finhist"                                                         # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        st = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("state") or {}   # analysis.json → state
        bb = json.load(open(os.path.join(DATA_DIR, "explorer", "budget_bal.json"), encoding="utf-8"))   # сарын өссөн тэнцэл
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json / explorer/budget_bal.json уншсангүй: {type(e).__name__}"); return   # WARN
    mult = 1e-3 if "сая" in str(bb.get("unit", "сая ₮")) else 1.0             # сая ₮ → тэрбум ₮ үржүүлэгч
    ytd = dict(zip(bb.get("times") or [], ((bb.get("series") or [{}])[0].get("v") or [])))   # сар → өссөн тэнцэл (сая ₮)
    rows = {str(r.get("year")): r for r in (st.get("rows") or [])}            # он → төсвийн мөр
    fh = [r for r in (st.get("fin_hist") or []) if (r.get("q") or 4) < 4]     # дутуу оны (q<4) мөрүүд
    if not fh:                                                                 # дутуу он алга
        add("PASS", chk, "fin_hist-д q<4 (дутуу он) мөр алга — шалгах зүйлгүй")   # PASS
    for r in fh:                                                               # мөр бүр
        y, q, d = str(r.get("year")), r.get("q"), r.get("deficit")             # он, улирал, алдагдал (тэрбум ₮)
        lab = f"{y} ({q}-р улирал)"                                             # мессежийн шошго
        mon = r.get("deficit_month") or f"{y}-{3 * int(q):02d}"                # харьцуулах сар (алга бол улирлын сүүл сар)
        tv = ytd.get(mon)                                                      # тэр сарын өссөн тэнцэл (сая ₮)
        want = round(-tv * mult, 1) if tv is not None else None               # хүлээгдэх алдагдал (тэрбум ₮)
        ms = f"1–{int(mon[5:7])} сар" if len(mon) >= 7 else mon               # «1–9 сар» хэлбэрийн хугацаа
        if d is None:                                                          # алдагдал алга
            add("WARN", chk, f"{lab}: deficit алга"); continue                 # WARN
        src = r.get("deficit_src")                                             # алдагдлын эх (шинэ талбар)
        if src is not None:                                                    # шинэ өгөгдөл
            if src != "ytd":                                                   # бодит өссөн дүн биш
                add("FAIL", chk, f"{lab}: deficit_src=«{src}» — дутуу онд {ms}ын бодит өссөн дүнг (ytd) ашигла"); continue   # FAIL
            if want is None:                                                   # budget_bal-д тэр сар алга
                add("FAIL", chk, f"{lab}: deficit_month={mon} budget_bal.json-д алга"); continue   # FAIL
            if abs(d - want) <= FH_TOL:                                        # таарсан
                add("PASS", chk, f"{lab}: алдагдал {d:,.1f} = {ms}ын бодит өссөн дүн {want:,.1f} тэрбум ₮ (budget_bal {mon})")   # PASS
            else:                                                              # зөрсөн
                add("FAIL", chk, f"{lab}: алдагдал {d:,.1f} ≠ {ms}ын бодит өссөн дүн {want:,.1f} тэрбум ₮ (budget_bal {mon}, зөрүү {f'{d - want:+,.1f}'.replace('-', '−')})")   # FAIL («−» тэмдэгтэй зөрүү)
            continue                                                           # дараагийн мөр
        rw = rows.get(y) or {}                                                 # тэр оны төсвийн мөр
        est = rw.get("kind") in ("estimate", "approved") and rw.get("balance") is not None   # оны эцсийн таамаг/төлөвлөгөө эсэх
        if est and abs(d - (-rw["balance"] / 1000)) <= 0.05:                   # алдагдал = оны эцсийн таамаг
            hint = f" ({want:,.1f} тэрбум ₮, budget_bal {mon})" if want is not None else ""   # зөв утгын санамж
            add("FAIL", chk, f"{y} ({q}-р улирал): алдагдал оны эцсийн таамгаас авсан ({d:,.1f}) — {ms}ын бодит өссөн дүнг ашигла{hint}")   # FAIL
        elif want is not None and abs(d - want) <= FH_TOL:                     # хуучин өгөгдөл ч ytd-тэй таарсан
            add("PASS", chk, f"{lab}: алдагдал {d:,.1f} = {ms}ын өссөн дүн (deficit_src талбар алга)")   # PASS
        else:                                                                  # эх нь тодорхойгүй
            add("WARN", chk, f"{lab}: алдагдал {d:,.1f}-ийн эх тодорхойгүй (deficit_src алга, {ms}ын өссөн дүн {want if want is None else f'{want:,.1f}'})")   # WARN
    cy = str(st.get("cy") or "")                                               # тухайн он
    rw = rows.get(cy) or {}                                                    # тухайн оны мөр
    if rw.get("kind") == "estimate" and rw.get("revenue") is not None:         # оны эцсийн тооцоо байгаа
        tot = rw.get("rev_total") or rw["revenue"]                             # сайтын модны нийт орлого (renderStTiles-тэй адил)
        fund = (tot - rw["revenue"]) / 1000                                    # сангийн хуримтлал (тэрбум ₮)
        ft = (st.get("ftree") or {}).get(rw.get("ytd_month") or "") or {}      # оны эхнээс хойших бодит мод
        rv = ft.get("rev") or {}                                               # орлогын мод
        yf = (rv.get("v") or 0) - (((rv.get("c") or [{}])[0]).get("v") or 0)  # бодит сангийн хуримтлал (тэрбум ₮)
        if abs(fund) < 0.05 and yf > 0.05:                                     # таамагт 0.0, бодитоор > 0
            add("WARN", chk, f"{cy}: сангийн хуримтлал 0.0 — оны эцсийн тооцоо алга бол ⚠ гэж харуул (бодит {rw.get('ytd_month')}: {yf:,.1f} тэрбум ₮)")   # WARN
        else:                                                                  # зөв
            add("PASS", chk, f"{cy} тооцоо: сангийн хуримтлал {fund:,.1f} тэрбум ₮ (бодит {rw.get('ytd_month')}: {yf:,.1f})")   # PASS


# ---------- 33. Шатахууны суурь: ХҮИ-д ороогүй бууралт (R22-1) ба дизелийн өртгийн нэг суурь (R22-2) ----------
FB_PP_TOL = 0.15                                                               # пп / % зөвшөөрөх зөрүү
FB_TG_TOL = 5                                                                  # ₮/л зөвшөөрөх зөрүү
FB_BE_TOL = 3                                                                  # даах хилийн үнийн зөрүү ($/т)


def fb_num(v):                                                                 # тоо эсэхийг шалгаж float буцаана
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None   # тоо биш бол None


def fb_shown(txt, v):                                                          # хуудсанд «−1.7» / «1.7» хэлбэрээр бичигдсэн эсэх
    s = f"{abs(v):.1f}"                                                        # нэг оронтой бутархай
    return re.search(r"(?<![\d.,])" + re.escape(s) + r"\s?(?:пп|%)", txt) is not None   # тоо бүхлээрээ, ард нь «пп»/«%» (санамсаргүй тоог тоолохгүй)


def fuelbase_check(store):                                                     # 33-р шалгалт
    """33. analysis.json fuel_cpi_pending: total_pp ≈ дамжуулалт × idx_pct, idx_pct ≈ w×дизель + (1−w)×бензин, pane-sim-д total_pp харагдах; diesel.cost_now/gap_now: gap = өртөг − одоогийн үнэ, өртөг ба даах хилийн үнэ нэг суурьтай. Талбар алга → WARN, тоо зөрвөл → FAIL."""
    chk = "33.fuelbase"                                                        # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    TX, DX = store.get("text") or {}, store.get("devx") or {}                 # pane текст, popup (түлхүүр «sim» эсвэл «pane-sim»)
    sim = TX.get("sim") or TX.get("pane-sim") or ""                            # 🔮 Шатахуун → үнэ табын текст
    sim += "\n" + "\n".join((DX.get("sim") or DX.get("pane-sim") or {}).get("why", []))   # + тайлбар цонхнууд
    can = A.get("fuel_cpi_canon") or {}                                        # симуляторын каноник коэффициент
    grp = (A.get("fuel_cpi") or {}).get("groups") or {}                        # бүлэг бүрийн загвар
    # --- R22-1: ХҮИ-д хараахан ороогүй шатахууны бууралт ---
    P = A.get("fuel_cpi_pending")                                              # хүлээгдэж буй нөлөө
    if not isinstance(P, dict):                                                # талбар алга
        add("WARN", chk, "fuel_cpi_pending алга — 12-р сарын (ХҮИ-д ороогүй) шатахууны бууралтын нөлөөг шалгаж чадсангүй (R22-1)")   # WARN
    else:                                                                      # талбар байна
        miss = [k for k in ("ai92_pct", "diesel_pct", "idx_pct", "total_pp") if fb_num(P.get(k)) is None]   # заавал тоон талбарууд
        if miss:                                                               # дутуу
            add("WARN", chk, f"fuel_cpi_pending-д тоон талбар алга: {', '.join(miss)}")   # WARN
        else:                                                                  # бүгд байна
            ai, dz, ix, tp = (float(P[k]) for k in ("ai92_pct", "diesel_pct", "idx_pct", "total_pp"))   # утгууд
            w = next((fb_num(x) for x in (P.get("mix_w"), P.get("w_dz"), can.get("mix_w"), (grp.get("Нийт инфляц") or {}).get("mix_w")) if fb_num(x) is not None), 0.71)   # дизелийн жин (өгөгдлөөс, алга бол 0.71)
            ix_exp = w * dz + (1 - w) * ai                                     # хүлээгдэх индексийн %
            bad = []                                                           # зөрүүнүүд
            if abs(ix - ix_exp) > FB_PP_TOL:                                   # индекс зөрсөн
                bad.append(f"idx_pct {ix:+.1f} ≠ {w:.2f}×{dz:+.1f} + {1 - w:.2f}×{ai:+.1f} = {ix_exp:+.1f}")   # бүртгэнэ
            pairs = [("total_pp", "Нийт инфляц", P.get("beta") or can.get("beta"))]   # (талбар, бүлэг, дамжуулалт)
            pairs += [("food_pp", "Хүнс", None), ("transport_pp", "Тээвэр", None)]   # хүнс, тээвэр
            ok_txt = []                                                        # PASS мессежийн хэсэг
            for key, gname, b in pairs:                                        # бүлэг бүр
                v = fb_num(P.get(key))                                         # тухайн пп
                b = fb_num(b) if b is not None else fb_num((grp.get(gname) or {}).get("b_mix"))   # дамжуулалт (b_mix)
                if v is None:                                                  # талбар алга
                    if key != "total_pp":                                      # нэмэлт талбар → WARN
                        add("WARN", chk, f"fuel_cpi_pending.{key} алга")       # WARN
                    continue                                                   # дараагийнх
                if b is None:                                                  # коэффициент олдсонгүй
                    add("WARN", chk, f"{gname}: дамжуулалтын коэффициент (b_mix) олдсонгүй — {key} шалгагдсангүй"); continue   # WARN
                if abs(v - b * ix) > FB_PP_TOL:                                # пп зөрсөн
                    bad.append(f"{key} {v:+.1f} ≠ {b:.3f} × {ix:+.1f} = {b * ix:+.1f}")   # бүртгэнэ
                else:                                                          # таарсан
                    ok_txt.append(f"{key} {v:+.1f} = {b:.3f}×{ix:+.1f}")       # тэмдэглэнэ
            if bad:                                                            # тоо зөрсөн
                add("FAIL", chk, "fuel_cpi_pending тоо зөрсөн: " + "; ".join(bad))   # FAIL
            else:                                                              # тоо зөв
                add("PASS", chk, f"fuel_cpi_pending: idx {ix:+.1f}% = {w:.2f}×дизель {dz:+.1f} + {1 - w:.2f}×бензин {ai:+.1f}; " + "; ".join(ok_txt) + f" (суурь {P.get('base_month')}, үнэ {P.get('price_date')})")   # PASS
            if not sim.strip():                                                # таб уншигдаагүй
                add("WARN", chk, "pane-sim текст уншигдсангүй — total_pp харагдаж буйг шалгаж чадсангүй")   # WARN
            elif fb_shown(sim, tp):                                            # хуудсанд бий
                add("PASS", chk, f"pane-sim-д fuel_cpi_pending.total_pp «{abs(tp):.1f}» харагдаж байна")   # PASS
            else:                                                              # хуудсанд алга
                add("FAIL", chk, f"pane-sim-д fuel_cpi_pending.total_pp «{tp:+.1f}» (1 оронтой) харагдахгүй байна — 🔮 Шатахуун → үнэ табд ХҮИ-д ороогүй бууралтыг харуул (R22-1)")   # FAIL
    # --- R22-2: дизелийн өртөг ба даах хилийн үнэ нэг суурьтай ---
    D = A.get("diesel") or {}                                                  # дизелийн хэсэг
    cn, gn = fb_num(D.get("cost_now")), fb_num(D.get("gap_now"))               # өртөг, зөрүү
    if cn is None:                                                             # талбар алга
        add("WARN", chk, "diesel.cost_now алга — дизель өртгөөсөө хэд доогуур зарагдаж буйг шалгаж чадсангүй (R22-2)"); return   # WARN
    now = fb_num(((A.get("fuel_now") or {}).get("diesel") or {}).get("price")) or fb_num(D.get("now"))   # одоогийн жижиглэн үнэ
    bad, ok_txt = [], []                                                       # зөрүү, PASS хэсэг
    if gn is None:                                                             # зөрүү алга
        add("WARN", chk, "diesel.gap_now алга")                                # WARN
    elif now is None:                                                          # одоогийн үнэ алга
        add("WARN", chk, "fuel_now.diesel.price / diesel.now алга — gap_now шалгагдсангүй")   # WARN
    elif abs(gn - (cn - now)) > FB_TG_TOL:                                     # зөрүү буруу
        bad.append(f"gap_now {gn:,.0f} ≠ cost_now {cn:,.0f} − одоогийн {now:,.0f} = {cn - now:,.0f}₮")   # бүртгэнэ
    else:                                                                      # зөв
        ok_txt.append(f"gap_now {gn:,.0f} = {cn:,.0f} − {now:,.0f}")           # тэмдэглэнэ
    B = D.get("cost_basis") if isinstance(D.get("cost_basis"), dict) else (D.get("below_cost") or {})   # өртгийн бүтэц (ханш, зардал, татвар, т→л)
    fx, dom, tax, lt = (fb_num(B.get(k)) for k in ("fx", "dom", "tax", "lt"))  # суурийн бүрэлдэхүүн
    brd = fb_num(B.get("border")) or fb_num(D.get("border_last"))              # хилийн үнэ ($/т)
    bfx, be = fb_num(D.get("be_fx")), fb_num(D.get("breakeven_border"))        # даах үнийн ханш, даах хилийн үнэ
    if None in (fx, dom, tax, lt, brd):                                        # бүтэц дутуу
        add("WARN", chk, "diesel өртгийн бүтэц (below_cost/cost_basis: fx, dom, tax, lt, border) дутуу — суурийн нийцлийг шалгаж чадсангүй")   # WARN
    else:                                                                      # бүтэц бүрэн
        c_exp = (brd * fx / lt + dom + tax) * 1.1                              # тэр суурийн өртөг (НӨАТ-тай)
        if abs(cn - c_exp) > FB_TG_TOL:                                        # өртөг өөр суурьтай
            sc = (brd * fb_num(D.get("fx_fc")) / lt + 400) * 1.1 if fb_num(D.get("fx_fc")) else None   # хувилбарын суурь (таамаг ханш, 400₮)
            hint = f" (хувилбарын суурь ханш {D.get('fx_fc')}₮ + 400₮-өөр {sc:,.0f}₮)" if sc and abs(cn - sc) <= FB_TG_TOL else ""   # аль суурьтай таарсныг хэлнэ
            bad.append(f"cost_now {cn:,.0f} ≠ ({brd:,.0f} × {fx:,.2f} ÷ {lt:,.0f} + {dom:,.0f} + {tax:,.0f}) × 1.1 = {c_exp:,.0f}₮{hint}")   # бүртгэнэ
        else:                                                                  # таарсан
            ok_txt.append(f"cost_now {cn:,.0f} = ({brd:,.0f}×{fx:,.2f}÷{lt:,.0f} + {dom:,.0f} + {tax:,.0f})×1.1")   # тэмдэглэнэ
        if bfx is not None and abs(bfx - fx) > 0.01:                           # даах үнэ өөр ханштай
            bad.append(f"даах хилийн үнийн ханш be_fx {bfx:,.2f} ≠ өртгийн ханш {fx:,.2f}")   # бүртгэнэ
        if be is not None and now is not None:                                 # даах хилийн үнийг буцааж бодно
            be_exp = (now / 1.1 - dom - tax) * lt / (bfx or fx)                # (үнэ ÷ 1.1 − зардал − татвар) × т→л ÷ ханш
            if abs(be - be_exp) > FB_BE_TOL:                                   # өөр зардлаар бодсон
                bad.append(f"breakeven_border {be:,.0f} ≠ ({now:,.0f} ÷ 1.1 − {dom:,.0f} − {tax:,.0f}) × {lt:,.0f} ÷ {bfx or fx:,.2f} = {be_exp:,.0f} $/т")   # бүртгэнэ
            else:                                                              # таарсан
                ok_txt.append(f"даах хил {be:,.0f} $/т ижил суурь")             # тэмдэглэнэ
        bs = str(D.get("be_basis") or "")                                      # даах үнийн суурийн тайлбар
        if bs and not (f"{fx:,.2f}" in bs and re.search(rf"(?<!\d){dom:.0f}₮", bs)):   # тайлбарт өөр ханш/зардал
            bad.append(f"be_basis «{bs[:70]}» ханш {fx:,.2f} / зардал {dom:.0f}₮-ийг заагаагүй")   # бүртгэнэ
    if not D.get("basis_note"):                                                # суурийн тайлбар алга
        add("WARN", chk, "diesel.basis_note алга — хувилбар (таамаг ханш) ба өртөг (өнөөдрийн ханш)-ийн суурийн ялгааг тайлбарла")   # WARN
    if bad:                                                                    # суурь зөрсөн
        add("FAIL", chk, "дизелийн өртгийн суурь зөрсөн: " + "; ".join(bad))  # FAIL
    elif ok_txt:                                                               # бүгд нийцсэн
        add("PASS", chk, "дизель: " + "; ".join(ok_txt))                       # PASS
    if sim.strip() and gn is not None:                                         # хуудсанд зөрүү харагдаж буйг шалгана
        gs = f"{abs(gn):,.0f}"                                                 # «530»
        if not re.search(r"(?<![\d,])" + re.escape(gs) + r"\s?₮", sim):     # хуудсанд алга
            add("WARN", chk, f"pane-sim-д diesel.gap_now «{gs}₮» харагдахгүй байна (R22-2)")   # WARN
        else:                                                                  # хуудсанд бий
            add("PASS", chk, f"pane-sim-д diesel.gap_now «{gs}₮» харагдаж байна")   # PASS


# ---------- 34. Нэг хуудсанд ханшийн огноо нэг өдөр (USD ↔ CNY/EUR/RUB ↔ 📋 Эх сурвалж) — R23-2 ----------
FXS_ROW_JS = """() => {                                                        // «📋 Эх сурвалж» хүснэгтийн ханшийн мөрийг уншина
    const t = document.getElementById('src-tab'); if (!t) return null;         // хүснэгт алга → null
    const rows = [...t.querySelectorAll('tr')].map(r => [...r.children].map(c => (c.textContent || '').trim()));   // мөр бүрийн нүднүүд (хаалттай details-д ч textContent уншигдана)
    return rows.filter(r => r.length && /Ханш/.test(r[0]));                    // эхний нүдэнд «Ханш» гэсэн мөрүүд
}"""                                                                           # JS төгсгөл
FXS_HOME_RE = re.compile(r"1 USD[^\n]{0,40}\n\s*" + N + r"\s?₮[^\n]{0,10}\n([^\n]*)")   # нүүр: «1 USD (Монголбанк)\n3,628.19₮\n<огноо · 1 CNY = …>»
FXS_HCNY_RE = re.compile(r"1 CNY\s?=\s?" + N + r"\s?₮")                       # нүүр: «1 CNY = 542.97₮»
FXS_DUSD_RE = re.compile(r"USD/MNT ханш\n\s*" + N + r"\s?₮((?:\n[^\n]*){0,3})")   # Ханш таб: USD карт + дараах ≤3 мөр
FXS_DCNY_RE = re.compile(r"CNY/MNT ханш\n\s*" + N + r"\s?₮((?:\n[^\n]*){0,3})")   # Ханш таб: CNY карт + дараах ≤3 мөр
FXS_DEUR_RE = re.compile(r"(?:EUR · RUB|Евро \(EUR\)) ханш\n\s*" + N + r"\s?₮((?:\n[^\n]*){0,3})")   # Ханш таб: EUR карт («EUR · RUB ханш» эсвэл «Евро (EUR) ханш») + дараах ≤3 мөр
FXS_RUB_RE = re.compile(r"(?:RUB|[Рр]убль)\s+" + N + r"\s?₮")                  # «RUB 44.22₮» эсвэл «рубль 44.22₮»
FXS_VALID_RE = re.compile(r"хүчинтэй:?\s*(20\d\d-\d\d-\d\d)")                  # «хүчинтэй: YYYY-MM-DD» (тогтоосон өдөр биш)


async def worker_fxsrc(browser, tabs, store):                                  # 34: эх сурвалжийн хүснэгтийн ханшийн мөр
    """34. Нүүр табын «📋 Эх сурвалж» (#src-tab) хүснэгтээс «Ханш …» мөрийг уншиж store['fxsrc']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "home"), None)                    # нүүр табын бүлэг
        await goto_tab(page, "home", g)                                        # нүүр таб нээнэ
        store["fxsrc"] = await asyncio.wait_for(page.evaluate(FXS_ROW_JS), 5)  # мөрүүд (эсвэл None)
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["fxsrc_err"] = f"{type(e).__name__}: {str(e)[:100]}"             # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def fxs_dates(s):                                                              # мөр дэх «тогтоосон/өгөгдлийн» огноонууд («хүчинтэй:»-г хасна)
    valid = set(FXS_VALID_RE.findall(s))                                       # хүчинтэй огноонууд
    s2 = FXS_VALID_RE.sub(" ", s)                                              # тэдгээрийг текстээс хасна
    return ["-".join(m.groups()) for m in ISO_D_RE.finditer(s2)], valid         # (тогтоосон огноонууд, хүчинтэй огноонууд)


def fxs_close(vtxt, truth):                                                    # харагдсан тоо (бөөрөнхийлсөн) үнэн утгатай таарах эсэх
    return abs(to_num(vtxt) - truth) <= 0.5 * 10 ** -decimals(vtxt) + 0.005    # бөөрөнхийллийн зөрүүг л зөвшөөрнө


def fxsame_check(store):                                                       # 34-р шалгалт
    """34. USD, CNY/EUR/RUB, «📋 Эх сурвалж»-ийн ханшийн огноо = fx_spot.valid_from (эсвэл fx_spot.cross.date); cross байвал CNY/EUR/RUB утга = cross (FAIL), cross алга бол зөрүү → WARN."""
    chk = "34.fxdate"                                                          # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        fs = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("fx_spot") or {}   # fx_spot
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    try:                                                                       # өдрийн ханш (cross алга үед лавлах)
        daily = json.load(open(os.path.join(DATA_DIR, "fx_daily.json"), encoding="utf-8")).get("series") or {}   # fx_daily цуваа
    except Exception:                                                          # алга
        daily = {}                                                             # хоосон
    cross = fs.get("cross") if isinstance(fs.get("cross"), dict) else None    # CNY/EUR/RUB-ийн нэг өдрийн ханш (Өгөгдлийн инженер нэмж байгаа)
    usd_d = str(fs.get("valid_from") or fs.get("date") or "")[:10]            # USD тогтоосон өдөр
    exp_d = str((cross or {}).get("date") or usd_d)[:10]                      # хүлээгдэх нэг өдөр
    if not exp_d:                                                              # огноо алга
        add("WARN", chk, "fx_spot.valid_from / date алга — ханшийн огноог шалгаж чадсангүй"); return   # WARN
    lvl = "FAIL" if cross else "WARN"                                          # cross байвал FAIL, алга бол WARN
    T = store.get("text") or {}                                                # pane текстүүд
    home, dash = T.get("home", ""), T.get("dash", "")                          # нүүр, Ханш таб
    shown, vals, miss = [], [], []                                             # (газар, огноо), (газар, валют, тоо), олдоогүй hook
    m = FXS_HOME_RE.search(home)                                               # нүүр USD карт
    if m:                                                                      # олдсон
        ds, _ = fxs_dates(m.group(m.lastindex))                                # дараах мөрийн тогтоосон огноо
        shown += [("нүүр USD", d) for d in ds[:1]]                             # эхний огноо
        mc = FXS_HCNY_RE.search(m.group(m.lastindex))                          # «1 CNY = …» ижил мөрөнд
        if mc:                                                                 # олдсон
            vals.append(("нүүр «1 CNY»", "cny", mc.group("v")))                # бүртгэнэ (USD-ийн огноотой хажууд)
    else:                                                                      # алга
        miss.append("нүүр «1 USD»")                                            # hook алга
    for name, rx, cur in (("Ханш USD", FXS_DUSD_RE, None), ("Ханш CNY", FXS_DCNY_RE, "cny"), ("Ханш EUR", FXS_DEUR_RE, "eur")):   # Ханш табын картууд
        m = rx.search(dash)                                                    # карт
        if not m:                                                              # алга
            miss.append(name); continue                                        # дараагийнх
        tail = m.group(m.lastindex)                                            # дараах мөрүүд
        ds, valid = fxs_dates(tail)                                            # огноонууд
        if ds:                                                                 # тогтоосон/өгөгдлийн огноо бий
            shown.append((name, ds[0]))                                        # эхнийх
        elif cur is None and valid and fs.get("date") and str(fs.get("date"))[:10] not in valid:   # USD зөвхөн «хүчинтэй: …» бөгөөд fx_spot.date биш
            shown.append((name + " (хүчинтэй)", sorted(valid)[0]))             # зөрүү гэж бүртгэнэ
        if cur:                                                                # CNY/EUR утга
            vals.append((name, cur, m.group("v")))                             # бүртгэнэ
        if cur == "eur":                                                       # RUB нь EUR картын доор
            mr = FXS_RUB_RE.search(tail)                                       # «RUB 44.22₮»
            if mr:                                                             # олдсон
                vals.append(("Ханш RUB", "rub", mr.group("v")))                # бүртгэнэ
            else:                                                              # алга
                miss.append("Ханш RUB")                                        # hook алга
    rows = store.get("fxsrc")                                                  # 📋 Эх сурвалж хүснэгтийн ханшийн мөрүүд
    if not rows:                                                               # уншигдсангүй
        miss.append("📋 Эх сурвалж «Ханш» мөр" + (f" ({store['fxsrc_err']})" if store.get("fxsrc_err") else ""))   # hook алга
    else:                                                                      # мөр бий
        for r in rows:                                                         # мөр бүр
            lab = re.match(r"[^)]*\)?", r[0]).group(0)[:20]                    # мөрийн нэр («Ханш (1 USD)»; нүдэнд наалдсан тайлбарыг хасна)
            ds = [d for c in r[1:] for d in fxs_dates(c)[0]]                   # 2-р нүднээс хойших огноонууд (эхнийх = өгөгдлийн хугацаа)
            if ds:                                                             # огноо бий
                shown.append((f"📋 «{lab}»", ds[0]))                           # өгөгдлийн хугацаа (шинэчилсэн огноо биш)
            else:                                                              # огноо алга
                miss.append(f"📋 «{lab}» огноо")                               # hook алга
    if miss:                                                                   # олдоогүй hook
        add("WARN", chk, "hooks not found: " + ", ".join(miss))                # WARN
    bad = [f"{w} {d}" for w, d in shown if d != exp_d]                         # хүлээгдэх өдрөөс өөр огноо
    if cross and usd_d and str(cross.get("date"))[:10] != usd_d:               # cross ба USD өөр өдөр
        bad.append(f"fx_spot.cross.date {cross.get('date')} ≠ fx_spot.valid_from {usd_d}")   # бүртгэнэ
    ref = cross or {}                                                          # утгын лавлах
    src = "fx_spot.cross"                                                      # лавлахын нэр
    if not cross:                                                              # cross алга → fx_daily-ийн тэр өдрийн утга
        ref = {k.lower(): dict((a, b) for a, b in (daily.get(k.upper()) or [])).get(exp_d) for k in ("cny", "eur", "rub")}   # тэр өдрийн CNY/EUR/RUB
        src = f"fx_daily {exp_d}"                                              # лавлахын нэр
    vbad = []                                                                  # утгын зөрүү
    for w, cur, vt in vals:                                                    # харагдсан утга бүр
        tv = fb_num(ref.get(cur))                                              # үнэн утга
        if tv is not None and not fxs_close(vt, tv):                           # зөрсөн
            vbad.append(f"{w} {vt}₮ ≠ {src}.{cur} {tv:,.2f}₮")                  # бүртгэнэ
    msg = []                                                                   # мессеж
    if bad:                                                                    # огноо зөрсөн
        msg.append(f"нэг хуудсанд ханшийн огноо {exp_d}-аас өөр: " + "; ".join(bad))   # огнооны хэсэг
    if vbad:                                                                   # утга зөрсөн
        msg.append("CNY/EUR/RUB утга: " + "; ".join(vbad))                     # утгын хэсэг
    if msg:                                                                    # зөрүүтэй
        note = "" if cross else " — fx_spot.cross хараахан алга (R23-2), тиймээс WARN"   # cross алга бол тайлбар
        add(lvl, chk, " | ".join(msg) + note)                                  # FAIL эсвэл WARN
    elif shown or vals:                                                        # бүгд таарсан
        add("PASS", chk, f"ханшийн {len(shown)} огноо = {exp_d}, {len(vals)} CNY/EUR/RUB утга = {src}")   # PASS
    if not cross:                                                              # cross алга
        add("WARN", chk, "analysis.json fx_spot.cross алга — CNY/EUR/RUB-г USD-тэй нэг өдрөөр тулгаж чадсангүй (R23-2)")   # WARN


# ---------- 35. АИ-92 «илүү/дутуу» НӨАТ-тай (дизельтэй нэг суурь), хувилбарын задаргаа — R23-3 ----------
FG_N = r"([+−\-–]?\d{1,3}(?:,\d{3})+|[+−\-–]?\d+)\s?₮"                       # бүхэл ₮ тоо (тэмдэгтэй)
FG_DEC_TOL = 0.05                                                              # задаргааны нийлбэрийн зөвшөөрөх зөрүү (пп)


def fuelgap_check(store):                                                      # 35-р шалгалт
    """35. fuel.gap_vat байвал Үнэ табын АИ-92 «илүү/дутуу» = gap_vat (НӨАТ-тай); зөвхөн НӨАТ-гүй тоо харагдвал WARN. fuel.scenarios[i].decomp: fx_pp + brent_pp + other_pp = pct (±0.05) → үгүй бол FAIL."""
    chk = "35.fuelgap"                                                         # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        F = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("fuel") or {}   # fuel хэсэг
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    T, DX = store.get("text") or {}, store.get("devx") or {}                  # pane текст, popup
    txt = "\n".join([T.get("prices", ""), T.get("sim", "")] + list((DX.get("prices") or {}).get("why", [])))   # Үнэ + 🔮 таб + тайлбар цонх
    gv, now = fb_num(F.get("gap_vat")), fb_num(F.get("now"))                   # НӨАТ-тай зөрүү, одоогийн АИ-92 үнэ
    if gv is None:                                                             # талбар алга
        add("WARN", chk, "fuel.gap_vat алга — АИ-92 «илүү/дутуу»-г дизельтэй нэг (НӨАТ-тай) сууриар шалгаж чадсангүй (R23-3)")   # WARN
    else:                                                                      # талбар байна
        key = f"{now:,.0f}₮" if now else "АИ-92"                               # АИ-92 мөрийг таних түлхүүр («2,842₮»)
        lines = [l for l in txt.split("\n") if key in l and re.search(r"илүү/дутуу|доогуур|алдагдал", l) and not re.search(r"[Дд]изель", l)]   # АИ-92-ын зөрүүтэй мөрүүд
        nums = {abs(to_num(x)) for l in lines for x in re.findall(FG_N, l)}    # мөр дэх ₮ тоонууд (абсолют)
        hit = lambda v: any(abs(x - abs(v)) <= FB_TG_TOL for x in nums)        # тоо харагдсан эсэх
        if not lines:                                                          # мөр алга
            add("WARN", chk, f"hooks not found: «{key} … илүү/дутуу/доогуур» мөр Үнэ табд алга")   # WARN
        elif hit(gv):                                                          # НӨАТ-тай тоо харагдсан
            add("PASS", chk, f"АИ-92 «илүү/дутуу» {abs(gv):,.0f}₮ = fuel.gap_vat (НӨАТ-тай, дизельтэй нэг суурь)")   # PASS
        elif hit(gv / 1.1):                                                    # зөвхөн НӨАТ-гүй тоо
            add("WARN", chk, f"АИ-92 «илүү/дутуу» зөвхөн НӨАТ-гүй {abs(gv) / 1.1:,.0f}₮ харагдаж байна, fuel.gap_vat {abs(gv):,.0f}₮ (НӨАТ-тай) алга — дизельтэй өөр суурь (R23-3)")   # WARN
        else:                                                                  # өөр тоо
            add("WARN", chk, f"АИ-92 «илүү/дутуу» мөрөнд fuel.gap_vat {abs(gv):,.0f}₮ ч, НӨАТ-гүй {abs(gv) / 1.1:,.0f}₮ ч алга: «{lines[0][:90]}»")   # WARN
    sc = [s for s in (F.get("scenarios") or []) if isinstance(s, dict)]        # хувилбарууд
    dec = [s for s in sc if isinstance(s.get("decomp"), dict)]                 # задаргаатай хувилбарууд
    if not dec:                                                                # задаргаа алга
        add("WARN", chk, f"fuel.scenarios[].decomp алга ({len(sc)} хувилбар) — +X%-ийн задаргааг (ханш + Brent + бусад) шалгаж чадсангүй (R23-3)"); return   # WARN
    bad, ok = [], []                                                           # зөрүү, таарсан
    for s in dec:                                                              # хувилбар бүр
        d, pct = s["decomp"], fb_num(s.get("pct"))                             # задаргаа, нийт %
        parts = [fb_num(d.get(k)) for k in ("fx_pp", "brent_pp", "other_pp")]  # 3 хэсэг
        if pct is None or None in parts:                                       # талбар дутуу
            bad.append(f"«{s.get('name')}»: pct/fx_pp/brent_pp/other_pp дутуу"); continue   # бүртгэнэ (FAIL)
        tot = sum(parts)                                                       # нийлбэр
        if abs(tot - pct) > FG_DEC_TOL:                                        # нийлбэр зөрсөн
            bad.append(f"«{s.get('name')}»: {parts[0]:+.2f} + {parts[1]:+.2f} + {parts[2]:+.2f} = {tot:+.2f} ≠ pct {pct:+.2f}")   # бүртгэнэ
        else:                                                                  # таарсан
            ok.append(f"«{s.get('name')}» {tot:+.1f}={pct:+.1f}")              # тэмдэглэнэ
    if bad:                                                                    # зөрүүтэй
        add("FAIL", chk, "fuel.scenarios задаргаа: " + "; ".join(bad))         # FAIL
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"fuel.scenarios задаргаа fx + Brent + бусад = pct: " + "; ".join(ok))   # PASS
    if len(dec) < len(sc):                                                     # зарим хувилбарт задаргаа алга
        add("WARN", chk, f"{len(sc) - len(dec)}/{len(sc)} хувилбарт decomp алга")   # WARN


# ---------- 36. Харагдах текстэд «(2026-3)», «2026-3-ийн» мэт түүхий улирлын шошго ----------
QL_RE = re.compile(r"(?<![\d/.\-])(20\d\d)-([1-4])(?!\d)(?!-\d)(?!\s?-?р\s?сар)")   # «2026-3» (огноо 2026-12-17, сар 2026-11, «1-р сар»-ыг алгасна)


def qlabel_check(store):                                                       # 36-р шалгалт
    """36. Таб бүрийн харагдах текст (+ popup)-д «(2026-3)», «2026-3-ийн» хэлбэрийн улирлын түүхий шошго байвал FAIL («2026 оны III улирал» гэж бичих ёстой)."""
    chk = "36.qlabel"                                                          # шалгалтын нэр
    T, X = store.get("text") or {}, store.get("devx") or {}                    # pane текст, popup
    if not T:                                                                  # текст уншаагүй
        add("WARN", chk, "pane текст алга — улирлын шошгыг шалгаж чадсангүй"); return   # WARN
    hits = []                                                                  # (pane, жишээ)
    for p, t in T.items():                                                     # pane бүрээр
        if p in CODE_PANES:                                                    # код/баримт табыг алгасна
            continue                                                           # алгасна
        for src, body in (("", t), (" (popup)", "\n".join((X.get(p) or {}).get("why", [])))):   # текст ба popup
            for m in QL_RE.finditer(body or ""):                               # олдвор бүр
                e = re.sub(r"\s+", " ", body[max(0, m.start() - 30):m.end() + 12]).strip()   # эргэн тойрны текст
                hits.append((p + src, e))                                      # бүртгэнэ
    if not hits:                                                               # олдсонгүй
        add("PASS", chk, f"{len(T)} pane-ийн харагдах текстэд «2026-3» мэт түүхий улирлын шошго алга"); return   # PASS
    panes = sorted({p for p, _ in hits})                                       # аль pane-д
    ex = " | ".join(f"{p}: «…{e}…»" for p, e in hits[:6])                       # ихдээ 6 жишээ
    add("FAIL", chk, f"түүхий улирлын шошго {len(hits)} газар ({', '.join(panes)}) — «2026 оны III улирал» гэж бичнэ: {ex}")   # FAIL


# ---------- 37. Төрөлтийн жилийн тооцоо: үлдсэн сарын далд тоо ≤ сүүлийн 4 жилийн дээд ----------
BR_TOL = 0.03                                                                  # зөвшөөрөх илүүдэл (3%)


def births_check():                                                            # 37-р шалгалт
    """37. social.births_now: est_full − ytd (үлдсэн саруудын далд төрөлт) ≤ Σ (үлдсэн сар бүрийн сүүлийн 4 жилийн дээд утга) × (1+3%) → үгүй бол FAIL."""
    chk = "37.births"                                                          # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    B = (A.get("social") or {}).get("births_now") or {}                        # төрөлтийн өссөн дүн
    est, ytd, mon, mo = B.get("est_full"), B.get("ytd"), B.get("month"), B.get("monthly")   # талбарууд
    try:                                                                       # тоо болгоно
        est, ytd, mon, yr = float(est), float(ytd), int(mon), int(B.get("year"))   # жилийн тооцоо, өссөн дүн, сар, он
        ser = {str(k): float(v) for k, v in mo}                                # «YYYY-MM» → тоо
    except Exception:                                                          # талбар дутуу/буруу
        add("WARN", chk, "social.births_now.est_full/ytd/month/year/monthly дутуу — жилийн тооцоог шалгаж чадсангүй"); return   # WARN
    rem = list(range(mon + 1, 13))                                             # үлдсэн сарууд
    if not rem:                                                                # жил дууссан
        gap = est - ytd                                                        # зөрүү (0 байх ёстой)
        add("PASS" if abs(gap) <= BR_TOL * est else "FAIL", chk, f"12 сарын дүн бүрэн: est_full {est:,.0f} − ytd {ytd:,.0f} = {gap:,.0f}"); return   # бүтэн жил
    caps, miss = [], []                                                        # сар бүрийн дээд, дутуу сар
    for m in rem:                                                              # үлдсэн сар бүр
        vals = [ser[k] for k in (f"{y}-{m:02d}" for y in range(yr - 4, yr)) if k in ser]   # сүүлийн 4 жилийн тэр сар
        if not vals:                                                           # түүх алга
            miss.append(m); continue                                           # бүртгэнэ
        caps.append(max(vals))                                                 # дээд утга
    if miss:                                                                   # түүх дутуу
        add("WARN", chk, f"births_now.monthly-д {miss}-р сарын сүүлийн 4 жилийн тоо алга — шалгаж чадсангүй"); return   # WARN
    gap, cap = est - ytd, sum(caps)                                            # далд үлдэгдэл, дээд хязгаар
    msg = f"{yr} он: est_full {est:,.0f} − ytd {ytd:,.0f} (1–{mon} сар) = {gap:,.0f} үлдсэн {len(rem)} сард; сүүлийн 4 жилийн дээд {cap:,.0f}"   # тайлбар
    if gap > cap * (1 + BR_TOL):                                               # хэтэрсэн
        add("FAIL", chk, msg + f" → {gap / cap - 1:+.0%} хэтэрсэн (жилийн тооцоо хэт өндөр)")   # FAIL
    elif gap < 0:                                                              # сөрөг үлдэгдэл
        add("FAIL", chk, msg + " → жилийн тооцоо өссөн дүнгээс бага")         # FAIL
    else:                                                                      # хэвийн
        add("PASS", chk, msg)                                                  # PASS


# ---------- 38. Яамны мөр: урсгал + хөрөнгө ≠ нийт бол «бусад»-ыг тайлбарласан эсэх ----------
MIN_GAP = 50                                                                   # зөвшөөрөх зөрүү (тэрбум ₮)


def ministry_check(store):                                                     # 38-р шалгалт
    """38. data/budget2027.json min[]: [нэр, урсгал, хөрөнгө, нийт, %] — |урсгал + хөрөнгө − нийт| > 50 тэрбум бол Төр табын текстэд тэр яамны ойролцоо «бусад» байх ёстой; үгүй бол WARN."""
    chk = "38.ministry"                                                        # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        rows = json.load(open(os.path.join(DATA_DIR, "budget2027.json"), encoding="utf-8")).get("min") or []   # яамны мөрүүд
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"budget2027.json уншсангүй: {type(e).__name__}"); return   # WARN
    T, X = store.get("text") or {}, store.get("devx") or {}                    # pane текст, popup
    txt = "\n".join([T.get("state", "")] + list((X.get("state") or {}).get("why", [])))   # Төр таб + тайлбар цонх
    trows = (X.get("state") or {}).get("rows") or []                           # Төр табын хүснэгтийн мөрүүд (нүднүүдийн textContent)
    bad, ok, nchk = [], [], 0                                                  # тайлбаргүй, тайлбартай, шалгасан мөр
    for r in rows:                                                             # мөр бүр
        try:                                                                   # тоо болгоно
            name, cur, cap, tot = str(r[0]), float(r[1]), float(r[2]), float(r[3])   # нэр, урсгал, хөрөнгө, нийт
        except Exception:                                                      # буруу мөр
            continue                                                           # алгасна
        nchk += 1                                                              # тоолно
        d = tot - cur - cap                                                    # зөрүү
        if abs(d) <= MIN_GAP:                                                  # таарч байна
            continue                                                           # дараагийн мөр
        key = name.split("(")[0].strip()                                       # «Сангийн сайд» мэт түлхүүр (хаалтгүй)
        others = [str(o[0]).split("(")[0].strip() for o in rows if o is not r and o and str(o[0]).split("(")[0].strip()]   # бусад яамны нэр
        near = [" | ".join(c) for c in trows if c and key and c[0].startswith(key)]   # хүснэгтийн мөр: эхний нүд нь яамны нэрээр эхэлсэн (хаалттай <details> доторх тайлбар ч орно)
        for m in (re.finditer(re.escape(key), txt) if key and not near else []):   # мөр олдоогүй бол л харагдах текстээс нэрийн ойролцоог хайна
            seg = txt[m.start():m.start() + 300]                               # нэрээс хойш 300 тэмдэгт
            cut = [seg.find(o, len(key)) for o in others if seg.find(o, len(key)) > 0]   # дараагийн яамны нэр хаана
            near.append(seg[:min(cut)] if cut else seg)                        # дараагийн яам хүртэл тасална
        lab = f"«{name}»: {cur:,.1f} + {cap:,.1f} = {cur + cap:,.1f} ≠ {tot:,.1f} (зөрүү {d:+,.0f} тэрбум)"   # тайлбар
        if not near:                                                           # хуудсанд нэр алга
            bad.append(lab + " — Төр табд нэр олдсонгүй")                     # бүртгэнэ
        elif any(re.search(r"[Бб]усад", s) for s in near):                     # «бусад» тайлбартай
            ok.append(lab)                                                     # тэмдэглэнэ
        else:                                                                  # тайлбаргүй
            bad.append(lab + " — ойролцоо «бусад» тайлбар алга")              # бүртгэнэ
    if not rows or not nchk:                                                   # мөр алга
        add("WARN", chk, "budget2027.json min[] хоосон — шалгасангүй"); return   # WARN
    if bad:                                                                    # тайлбаргүй мөр
        add("WARN", chk, f"{len(bad)}/{nchk} яамны мөрөнд урсгал + хөрөнгө ≠ нийт, «бусад» тайлбаргүй: " + "; ".join(bad))   # WARN
    else:                                                                      # бүгд зүгээр
        add("PASS", chk, f"{nchk} яамны мөр: урсгал + хөрөнгө ≈ нийт (±{MIN_GAP} тэрбум)" + (f", зөрүүтэй нь «бусад»-аар тайлбарлагдсан: " + "; ".join(ok) if ok else ""))   # PASS


# ---------- 39. Тендер: «🆕 Сүүлийн тендерүүд» — «Шинэ эхэндээ» эрэмбэд огноо буурах дарааллаар ----------
TND_LIST_JS = """()=>{                                                        // идэвхтэй салбарын «Сүүлийн тендерүүд» жагсаалтыг уншина
  const box=document.getElementById('td-cats'); if(!box) return null;         // тендерийн сав алга
  const card=[...box.querySelectorAll('.card')].find(c=>/Сүүлийн тендер/.test(c.querySelector('b')?.textContent||''));   // «🆕 Сүүлийн тендерүүд» карт
  if(!card) return null;                                                     // карт алга
  const on=card.querySelector('[data-ts].on');                               // идэвхтэй эрэмбийн товч
  const cat=box.querySelector('[data-tk].on');                               // идэвхтэй салбарын товч
  const rows=[...card.querySelectorAll('li')].map(li=>{                      // мөр бүр
    const c=li.cloneNode(true); c.querySelectorAll('button,script,style').forEach(e=>e.remove());   // «Код хуулах» товчийг хасна
    const tm=[...li.querySelectorAll('time')].map(t=>(t.textContent||'').trim()).filter(Boolean);   // <time> доторх харагдах огноо
    return {t:(c.textContent||'').replace(/\\s+/g,' ').trim(), tm};            // мөрийн текст + <time>
  });
  return {sort:on?.dataset.ts||null, sortl:(on?.textContent||'').trim(), cat:(cat?.textContent||'').trim(), rows};   // буцаана
}"""   # JS төгсгөл
TND_DATE_RES = [                                                               # харагдах огнооны хэлбэрүүд (эхний таарсныг авна)
    re.compile(r"(?<!\d)(20\d\d)[-./](\d{1,2})[-./](\d{1,2})(?!\d)"),           # 2026-10-13, 2026.10.13, 2026/10/13
    re.compile(r"(?<!\d)(20\d\d)\s*оны\s*(\d{1,2})\s*(?:-р\s*)?сарын\s*(\d{1,2})"),   # «2026 оны 10 сарын 13»
    re.compile(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d\d)(?!\d)"),              # 13.10.2026 (өдөр.сар.он)
]


def tnd_date(row):                                                             # мөрөөс харагдах огноог (он, сар, өдөр) болгоно
    for src in list(row.get("tm") or []) + [row.get("t") or ""]:               # эхлээд <time>, дараа нь мөрийн текст
        for i, rg in enumerate(TND_DATE_RES):                                  # хэлбэр бүр
            m = rg.search(src)                                                 # хайна
            if not m:                                                          # таарсангүй
                continue                                                       # дараагийн хэлбэр
            a, b, c = (int(x) for x in m.groups())                             # гурван тоо
            y, mo, d = (c, b, a) if i == 2 else (a, b, c)                      # өдөр.сар.он бол эргүүлнэ
            if 1 <= mo <= 12 and 1 <= d <= 31:                                 # үнэмшилтэй огноо
                return (y, mo, d), m.group(0)                                  # огноо + харагдсан текст
    return None, None                                                          # огноо алга


async def worker_tenderdate(browser, tabs, store):                             # 39: салбар бүрээр «Шинэ эхэндээ» жагсаалтыг уншина
    """39. Тендер таб: салбар бүрийн товчийг дарж, «Шинэ эхэндээ» эрэмбийг идэвхжүүлээд жагсаалтын мөрүүдийг store['tnd']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = []                                                                   # салбар бүрийн үр дүн
    try:
        g = next((g for q, g in tabs if q == "tender"), None)                  # тендер табын бүлэг
        if not await goto_tab(page, "tender", g):                              # таб нээгдсэнгүй
            store["tnd_err"] = "Тендер таб нээгдсэнгүй"; return                # дараа нь WARN
        cats = await page.evaluate("()=>[...document.querySelectorAll('#td-cats [data-tk]')].map(b=>b.dataset.tk)")   # салбарын түлхүүрүүд
        for k in cats or [None]:                                               # салбар бүр (товч алга бол одоогийнхыг)
            if k:                                                              # салбарын товч дарна (innerHTML дахин бүтээгддэг тул шинээр хайна)
                await page.evaluate("k=>document.querySelector('#td-cats [data-tk=\"'+k+'\"]')?.click()", k)
            await page.evaluate("()=>{const b=document.querySelector('#td-cats [data-ts=\"new\"]'); if(b&&!b.classList.contains('on')) b.click();}")   # «Шинэ эхэндээ»-г идэвхжүүлнэ
            await page.wait_for_timeout(150)                                   # дахин зурагдахыг хүлээнэ
            r = await asyncio.wait_for(page.evaluate(TND_LIST_JS), 5)          # жагсаалт уншина
            if r is not None:                                                  # карт олдсон
                r["k"] = k                                                     # салбарын түлхүүр
            out.append(r)                                                      # хадгална
        store["tnd"] = out                                                     # бүх салбар
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["tnd_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def tenderdate_check(store):                                                   # 39-р шалгалт
    """39. «Шинэ эхэндээ» идэвхтэй үед мөрүүдийн харагдах огноо буурахгүй (non-increasing) байх: огноо харагдахгүй → WARN, дараалал зөрвөл → FAIL."""
    chk = "39.tenderdate"                                                      # шалгалтын нэр
    if store.get("tnd_err"):                                                   # ажилчин алдсан
        add("WARN", chk, f"тендерийн жагсаалт уншсангүй: {store['tnd_err']}"); return   # WARN
    L = [r for r in (store.get("tnd") or []) if r]                             # карт олдсон салбарууд
    if not L:                                                                  # «Сүүлийн тендерүүд» карт алга
        add("WARN", chk, "«🆕 Сүүлийн тендерүүд» карт олдсонгүй (өгөгдөл ороогүй?)"); return   # WARN
    bad, nodate, okc, nrows, ndated = [], [], [], 0, 0                         # зөрсөн, огноогүй, зөв салбар, мөр, огноотой мөр
    for r in L:                                                                # салбар бүр
        cat = r.get("cat") or r.get("k") or "?"                                # салбарын нэр
        if r.get("sort") != "new":                                             # «Шинэ эхэндээ» идэвхжээгүй
            bad.append(f"{cat}: «Шинэ эхэндээ» товч идэвхжсэнгүй (идэвхтэй: «{r.get('sortl') or '—'}»)"); continue   # FAIL болгоно
        ds = [tnd_date(x) for x in r.get("rows") or []]                        # мөр бүрийн огноо
        nrows += len(ds)                                                       # мөрийг тоолно
        dated = [(i, d, s) for i, (d, s) in enumerate(ds) if d]                # огноотой мөрүүд (байрлал, огноо, текст)
        ndated += len(dated)                                                   # огноотойг тоолно
        if not dated:                                                          # огноо огт харагдахгүй
            nodate.append(f"{cat} ({len(ds)} мөр)"); continue                  # WARN болгоно
        inv = [(a, b) for a, b in zip(dated, dated[1:]) if b[1] > a[1]]        # дараагийнх нь шинэ → дараалал эвдэрсэн
        if inv:                                                                # зөрсөн
            a, b = inv[0]                                                      # эхний жишээ
            bad.append(f"{cat}: {len(inv)} газар дараалал зөрсөн — {a[0] + 1}-р мөр «{a[2]}» < {b[0] + 1}-р мөр «{b[2]}»")   # бүртгэнэ
        else:                                                                  # зөв
            okc.append(f"{cat} {len(dated)}/{len(ds)}")                        # тэмдэглэнэ
    if bad:                                                                    # огноо харагдаж байгаа ч дараалал буруу
        add("FAIL", chk, "«Шинэ эхэндээ» эрэмбэд огноо буурах дараалалгүй: " + "; ".join(bad))   # FAIL
    if nodate:                                                                 # огноо харагдахгүй салбар
        add("WARN", chk, "«🆕 Сүүлийн тендерүүд» мөрөнд огноо харагдахгүй (шинэ эхэндээ гэдгийг шалгах боломжгүй): " + ", ".join(nodate))   # WARN
    if not bad and not nodate:                                                 # бүгд зөв
        add("PASS", chk, f"{len(okc)} салбарт «Шинэ эхэндээ» огноо буурах дараалалтай (огноотой мөр/нийт: " + ", ".join(okc) + ")")   # PASS


# ---------- 40. Шатахуун → үнэ: бэлэн хувилбар / «↺ Одоогийн үнэ» дарахад ханшийн нэмэлт % 0 болох ----------
SR_FX_VAL = "10"                                                               # #sim-fx-д бичих туршилтын утга (%)


def num_in(s):                                                                 # текстээс эхний тоог аюулгүй уншина (алга бол None)
    m = re.search(r"[+−\-]?\d[\d,]*(?:\.\d+)?", s or "")                       # «17.3%», «−0.0», «0» мэт
    return to_num(m.group(0)) if m else None                                   # тоо эсвэл None


async def worker_simreset(browser, tabs, store):                               # 40: чип дарсны дараах #sim-fx утгыг уншина
    """40. pane-sim: #sim-fx-д 10 бичээд (а) нэг бэлэн хувилбарын чип, (б) «↺ Одоогийн үнэ»-г дарж, тус бүрийн дараах #sim-fx утгыг store['simreset']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = []                                                                   # (товчны нэр, дарсны дараах утга)
    try:
        g = next((g for q, g in tabs if q == "sim"), None)                     # sim табын бүлэг
        if not await goto_tab(page, "sim", g):                                 # таб нээгдсэнгүй
            store["simreset_err"] = "pane-sim нээгдсэнгүй"; return             # дараа нь WARN
        pres = await page.evaluate("()=>[...document.querySelectorAll('#sim-pre [data-pre]')].map(b=>[b.dataset.pre,(b.textContent||'').trim()])")   # чипүүдийн жагсаалт
        if not pres or not await page.query_selector("#sim-fx"):               # hook алга
            store["simreset_err"] = "hooks not found: #sim-fx эсвэл [data-pre] чип"; return   # дараа нь WARN
        pick = next((p for p in pres if p[0] != "reset"), None)                # эхний бэлэн хувилбар (reset биш)
        reset = next((p for p in pres if p[0] == "reset"), None)               # «↺ Одоогийн үнэ» товч
        for p in (pick, reset):                                                # хоёр товчийг ээлжлэн
            if not p:                                                          # товч алга
                out.append((None, None)); continue                             # дараа нь WARN
            await page.fill("#sim-fx", SR_FX_VAL)                              # хэрэглэгч шиг 10 бичнэ (input үйл явдал)
            await page.wait_for_timeout(100)                                   # тооцоог хүлээнэ
            before = await page.input_value("#sim-fx")                         # бичигдсэн эсэх
            await page.click(f'#sim-pre [data-pre="{p[0]}"]', timeout=5000)    # жинхэнэ товшилт
            await page.wait_for_timeout(200)                                   # дахин зурагдахыг хүлээнэ
            after = await page.input_value("#sim-fx")                          # дарсны дараах утга
            out.append((p[1] or p[0], before, after))                          # хадгална
        store["simreset"] = out                                                # үр дүн
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["simreset_err"] = f"{type(e).__name__}: {str(e)[:100]}"          # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def simreset_check(store):                                                     # 40-р шалгалт
    """40. #sim-fx = 10 байхад чип эсвэл «↺ Одоогийн үнэ» дарахад #sim-fx 0 (эсвэл хоосон) болох ёстой — үгүй бол FAIL (хуучин ханшийн % үр дүнд нууцаар үлдэнэ)."""
    chk = "40.simreset"                                                        # шалгалтын нэр
    if store.get("simreset_err"):                                              # ажилчин алдсан
        add("WARN", chk, f"тооцоолуурын товчийг шалгасангүй: {store['simreset_err']}"); return   # WARN
    R = store.get("simreset")                                                  # үр дүн
    if R is None:                                                              # ажилчин дуусаагүй
        add("WARN", chk, "тооцоолуурын ажилчин үр дүн өгсөнгүй"); return     # WARN
    zero = lambda v: (v or "").strip() in ("", "0") or (lambda f: f is not None and abs(f) < 1e-9)(num_in(v))   # 0, «0.0», хоосон → тэг
    bad, ok = [], []                                                           # тэглээгүй, тэгэлсэн
    for i, r in enumerate(R):                                                  # товч бүр
        lab = ("бэлэн хувилбар", "«↺ Одоогийн үнэ»")[min(i, 1)]               # аль товч
        if r[0] is None:                                                       # товч олдсонгүй
            add("WARN", chk, f"{lab} товч ([data-pre]) олдсонгүй"); continue   # WARN
        name, before, after = r                                                # товчны нэр, өмнөх, дараах
        if (before or "").strip() != SR_FX_VAL:                                # 10 бичигдээгүй → туршилт хүчингүй
            add("WARN", chk, f"#sim-fx-д {SR_FX_VAL} бичигдсэнгүй (утга «{before}») — {lab}-ыг шалгасангүй"); continue   # WARN
        (ok if zero(after) else bad).append(f"{lab} «{name}» → #sim-fx «{after}»")   # ангилна
    if bad:                                                                    # тэглээгүй
        add("FAIL", chk, f"#sim-fx = {SR_FX_VAL}% байхад товч дарсны дараа ханшийн нэмэлт % 0 болсонгүй (үр дүнд хуучин % нууцаар орно): " + "; ".join(bad))   # FAIL
    if ok and not bad:                                                         # бүгд тэгэлсэн
        add("PASS", chk, f"#sim-fx = {SR_FX_VAL}% → " + "; ".join(ok))        # PASS


# ---------- 41. Магадлал, хүү: «хүү өсвөл → зээлийн хүү ≈ X%» = харагдах зээлийн хүү + avg_up ----------
LR_TOL = 0.15                                                                  # зөвшөөрөх зөрүү (пп)
LR_JS = """()=>{const b=document.getElementById('rate-body'); if(!b) return null;   // #rate-body сав
  const v=b.querySelector('.it .v'); const f=b.querySelector('.formula');     // эхний харагдах хүү, томьёо
  return {v:(v?.textContent||'').trim(), f:f?f.innerHTML:'', ft:(f?.textContent||'').replace(/\\s+/g,' ').trim()}}"""   # буцаана
LR_RE = re.compile(r"өсвөл[^≈<]{0,120}≈[^<≈]{0,40}<b>\s*([\d.,]+)\s*%\s*</b>")   # «өсвөл → зээлийн хүү ≈ <b>19.9%</b>» ба «≈ 17.3 + 1.9 = <b>19.2%</b>»
LR_ANY_RE = re.compile(r"≈[^<≈]{0,40}<b>\s*([\d.,]+)\s*%\s*</b>")                # нөөц: дурын «≈ … <b>X%</b>»


async def worker_loanrate(browser, tabs, store):                               # 41: #rate-body-г уншина
    """41. Магадлал табыг нээж #rate-body-ийн эхний .it .v ба .formula-г store['lrate']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "prob"), None)                    # prob табын бүлэг
        if not await goto_tab(page, "prob", g):                                # таб нээгдсэнгүй
            store["lrate_err"] = "pane-prob нээгдсэнгүй"; return               # дараа нь WARN
        store["lrate"] = await asyncio.wait_for(page.evaluate(LR_JS), 5)       # уншина
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["lrate_err"] = f"{type(e).__name__}: {str(e)[:100]}"             # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


LR_FULL_RE = re.compile(r"бүрэн\s+дамжвал[^%\d]{0,20}([\d.,]+)\s*%")             # «бүрэн дамжвал 19.2%» — бүрэн дамжилтын тоо (шошготой)
LR_PCT_RE = re.compile(r"(?<![\d.])(\d{1,2}[.,]\d{1,2})\s*%")                  # текстэн дэх «19.2%» маягийн хувь бүр
LR_BETA_RE = re.compile(r"≈\s*([\d.,]+)\s*\+\s*([\d.,]+)\s*×\s*([\d.,]+)\s*=") # «≈ 17.34 + 0.37 × 1.85 =» — одоогийн хүү + β × өсөлт


def loanrate_check(store):                                                     # 41-р шалгалт
    """41. «Хүү +up пп өсвөл → шинэ зээлийн хүү ≈ X%». loan_rates.if_up байвал (R44-1, түүхэн дамжилт β): X ≈ if_up (±0.15) → PASS; «a + β × up =» томьёоны a ≈ харагдах хүү, β ≈ beta_policy, up ≈ up_pp, a+β·up ≈ X; бүрэн дамжилтын тоо (if_up_1to1) зөвхөн «бүрэн дамжвал» шошготой байж болно, шошгогүй эсвэл гол тоо болвол FAIL. if_up алга бол хуучин дүрэм: X ≈ харагдах хүү + avg_up; 2 жилийн дундаж зөрүүгээр бодсон бол FAIL; хэлбэр олдохгүй бол WARN."""
    chk = "41.loanrate"                                                        # шалгалтын нэр
    if store.get("lrate_err"):                                                 # ажилчин алдсан
        add("WARN", chk, f"#rate-body уншсангүй: {store['lrate_err']}"); return   # WARN
    R = store.get("lrate")                                                     # уншсан үр дүн
    if not R:                                                                  # сав алга
        add("WARN", chk, "hooks not found: #rate-body"); return                # WARN
    try:                                                                       # өгөгдөл унших
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    P, L = A.get("policy") or {}, A.get("loan_rates") or {}                    # бодлогын хүү, зээлийн хүү
    up = L.get("up_pp") if L.get("up_pp") is not None else P.get("avg_up")    # өсгөсөн үеийн дундаж өсөлт (пп): loan_rates.up_pp → policy.avg_up
    up = 1.0 if up is None else float(up)                                      # загвар шиг: алга бол 1 пп
    m = LR_RE.search(R.get("f") or "") or LR_ANY_RE.search(R.get("f") or "")   # «≈ <b>X%</b>» хайна
    cur = num_in(R.get("v"))                                                   # харагдах одоогийн зээлийн хүү
    if not m or cur is None:                                                   # хэлбэр олдсонгүй
        add("WARN", chk, f"#rate-body-д «≈ <b>X%</b>» эсвэл эхний .it .v тоо олдсонгүй (v «{R.get('v')}», томьёо «{(R.get('ft') or '')[:90]}»)"); return   # WARN
    x = float(m.group(1).replace(",", ""))                                     # харагдсан өсөлтийн дараах хүү (гол тоо)
    ft = R.get("ft") or ""                                                     # томьёоны цэвэр текст
    full = cur + up                                                            # бүрэн дамжилт (1:1): одоогийн хүү + өсөлт
    if L.get("if_up_1to1") is not None:                                        # analysis.json-д бүрэн дамжилтын тоо байвал
        full = float(L["if_up_1to1"])                                          # түүнийг ашиглана
    alt = None                                                                 # 2 жилийн дундаж зөрүүгээр бодсон хувилбар
    if P.get("current") is not None and L.get("spread") is not None:           # өгөгдөл бүрэн
        alt = float(P["current"]) + up + float(L["spread"])                    # бодлогын хүү + up + дундаж зөрүү
    if L.get("if_up") is None:                                                 # β (түүхэн дамжилт) алга → хуучин дүрэм (бүрэн дамжилт)
        exp = cur + up                                                         # хүлээгдэх: одоогийн зээлийн хүү + up
        msg = f"«≈ {x:g}%» ↔ харагдах зээлийн хүү {cur:g}% + өсөлт {up:g} пп = {exp:.2f}% (loan_rates.if_up алга — бүрэн дамжилт)"   # тайлбар
        if abs(x - exp) <= LR_TOL:                                             # таарсан
            add("PASS", chk, msg + f" (±{LR_TOL})")                           # PASS
        elif alt is not None and abs(x - alt) <= LR_TOL:                       # 2 жилийн дунджаас бодсон
            add("FAIL", chk, msg + f" — харин {P['current']:g} + {up:g} + {L['spread']:g} (2 жилийн дундаж зөрүү) = {alt:.2f}%-иар бодсон; одоогийн харагдах хүүнээс бодно")   # FAIL
        else:                                                                  # өөр зүйлээр бодсон
            add("FAIL", chk, msg + f" — зөрүү {x - exp:+.2f} пп > {LR_TOL}")   # FAIL
        return                                                                 # хуучин дүрэм дууслаа
    exp = float(L["if_up"])                                                    # R44-1: түүхэн дамжилтаар бодсон шинэ зээлийн хүү
    beta = L.get("beta_policy")                                                # дамжилтын коэффициент β
    msg = f"«≈ {x:g}%» ↔ loan_rates.if_up {exp:g}% ({L.get('if_up_formula') or f'{cur:g} + β × {up:g}'})"   # тайлбар
    bad = []                                                                   # алдаанууд
    if abs(x - exp) > LR_TOL:                                                  # гол тоо if_up-тай таарахгүй
        if abs(x - full) <= LR_TOL:                                            # бүрэн дамжилтаар бодсон хэвээр
            bad.append(f"гол тоо {x:g}% = бүрэн дамжилт ({full:g}%) — түүхэн дамжилт β={beta}-аар бодсон {exp:g}%-ийг харуулна")   # FAIL шалтгаан
        elif alt is not None and abs(x - alt) <= LR_TOL:                       # 2 жилийн дундаж зөрүүгээр бодсон
            bad.append(f"гол тоо {x:g}% = {P['current']:g} + {up:g} + {L['spread']:g} (2 жилийн дундаж зөрүү) = {alt:.2f}%")   # FAIL шалтгаан
        else:                                                                  # өөр зүйл
            bad.append(f"гол тоо зөрүү {x - exp:+.2f} пп > {LR_TOL}")         # FAIL шалтгаан
    fm = LR_BETA_RE.search(ft)                                                 # «≈ a + β × up =» томьёо
    if fm:                                                                     # томьёо бичигдсэн бол гишүүдийг шалгана
        a, b, c = (float(fm.group(i).replace(",", ".")) for i in (1, 2, 3))    # a, β, up
        if abs(a - cur) > LR_TOL:                                              # a ≠ харагдах одоогийн хүү
            bad.append(f"томьёоны суурь {a:g} ≠ харагдах зээлийн хүү {cur:g}%")   # FAIL шалтгаан
        if beta is not None and abs(b - float(beta)) > 0.006:                  # β буруу (2 оронтой бөөрөнхийлөлт)
            bad.append(f"томьёоны β {b:g} ≠ beta_policy {beta}")              # FAIL шалтгаан
        if abs(c - up) > 0.006:                                                # өсөлт буруу
            bad.append(f"томьёоны өсөлт {c:g} ≠ up_pp {up:g}")                # FAIL шалтгаан
        if abs(a + b * c - x) > 0.06:                                          # бодолт зөрүүтэй (1 оронтой бөөрөнхийлөлт)
            bad.append(f"{a:g} + {b:g} × {c:g} = {a + b * c:.2f} ≠ {x:g}%")    # FAIL шалтгаан
    else:                                                                      # томьёо харагдахгүй (тайлбаргүй тоо)
        add("WARN", chk, f"«≈ a + β × өсөлт = X%» томьёо #rate-body-д олдсонгүй — {exp:g}% хаанаас гарсныг харуулна (R44-1)")   # WARN
    lab = [float(v.replace(",", ".")) for v in LR_FULL_RE.findall(ft)]         # «бүрэн дамжвал X%» тоонууд
    for v in lab:                                                              # шошготой бүрэн дамжилтын тоо бүр
        if abs(v - full) > LR_TOL:                                             # if_up_1to1-тэй таарахгүй
            bad.append(f"«бүрэн дамжвал {v:g}%» ≠ if_up_1to1 {full:g}%")       # FAIL шалтгаан
    for mm in LR_PCT_RE.finditer(ft):                                          # текстэн дэх хувь бүр
        v = float(mm.group(1).replace(",", "."))                               # утга
        if abs(v - full) <= LR_TOL and abs(v - exp) > LR_TOL:                  # бүрэн дамжилтын тоо (if_up биш)
            pre = ft[max(0, mm.start() - 30):mm.start()]                       # өмнөх 30 тэмдэгт
            if not re.search(r"бүрэн\s+дамжвал", pre):                         # шошгогүй
                bad.append(f"бүрэн дамжилтын {v:g}% «бүрэн дамжвал» шошгогүй бичигдсэн («…{ft[max(0, mm.start() - 40):mm.end()]}»)")   # FAIL шалтгаан
    if bad:                                                                    # алдаатай
        add("FAIL", chk, msg + " — " + "; ".join(bad))                         # FAIL
    else:                                                                      # бүгд зөв
        add("PASS", chk, msg + f" (±{LR_TOL})" + (f"; бүрэн дамжвал {lab[0]:g}% ≈ if_up_1to1 {full:g}%" if lab else ""))   # PASS


# ---------- 42. Иргэдийн зээлийн задаргаа: хэрэглээ + үл хөдлөх + бизнес = нийт ≈ indiv_mb_bn ----------
IS_TOL = 1                                                                     # зөвшөөрөх зөрүү (тэрбум ₮, бүхэлтгэл)


def indivsplit_check():                                                        # 42-р шалгалт
    """42. finance.loans.indiv_split: consumer_bn + realestate_bn + business_bn = total_bn (±1), total_bn ≈ finance.loans.indiv_mb_bn (±1); талбар алга бол WARN."""
    chk = "42.indivsplit"                                                      # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    Ln = (A.get("finance") or {}).get("loans") or {}                           # зээлийн хэсэг
    S = Ln.get("indiv_split")                                                  # иргэдийн зээлийн задаргаа
    if not isinstance(S, dict) or not S:                                       # алга
        add("WARN", chk, "finance.loans.indiv_split алга — иргэдийн зээлийн задаргааг шалгасангүй"); return   # WARN
    keys = ("consumer_bn", "realestate_bn", "business_bn", "total_bn")         # шаардлагатай талбарууд
    try:                                                                       # тоо болгоно
        c, r, b, t = (float(S[k]) for k in keys)                               # хэрэглээ, үл хөдлөх, бизнес, нийт
    except Exception:                                                          # талбар дутуу/буруу
        add("WARN", chk, f"indiv_split-д {', '.join(k for k in keys if not isinstance(S.get(k), (int, float)))} алга/тоо биш"); return   # WARN
    bad = []                                                                   # алдаанууд
    s = c + r + b                                                              # хэсгүүдийн нийлбэр
    msg = f"{c:,.0f} + {r:,.0f} + {b:,.0f} = {s:,.0f} ↔ total_bn {t:,.0f}"     # тайлбар
    if abs(s - t) > IS_TOL:                                                    # нийлбэр зөрсөн
        bad.append(msg + f" (зөрүү {s - t:+,.0f})")                            # бүртгэнэ
    mb = Ln.get("indiv_mb_bn")                                                 # Монголбанкны иргэдийн зээлийн нийт
    if not isinstance(mb, (int, float)):                                       # алга
        add("WARN", chk, "finance.loans.indiv_mb_bn алга — total_bn-ийг харьцуулсангүй")   # WARN
    elif abs(t - mb) > IS_TOL:                                                 # нийт зөрсөн
        bad.append(f"total_bn {t:,.0f} ≠ indiv_mb_bn {mb:,.0f} (зөрүү {t - mb:+,.0f})")   # бүртгэнэ
    if bad:                                                                    # алдаатай
        add("FAIL", chk, "иргэдийн зээлийн задаргаа таарахгүй: " + "; ".join(bad))   # FAIL
    else:                                                                      # зөв
        add("PASS", chk, msg + (f", indiv_mb_bn {mb:,.0f}" if isinstance(mb, (int, float)) else "") + f" (±{IS_TOL} тэрбум)")   # PASS


# ---------- 43. Нүүрний «Загвар: (…)» хүчин зүйлс ↔ Ханш таб / data/model.json (R28-1) ----------
MODEL_JSON = os.path.join(DATA_DIR, "model.json")                              # ханшийн загварын файл
HF_STOP = {"ба", "болон", "нь", "z", "үнэ", "үнийн", "өөрчлөлт"}              # тааруулахад тооцохгүй ерөнхий үгс
HF_ALIAS = {"метал": "зэс алтны", "fed": "фед", "ам.доллар": "доллар"}        # ижил утгатай үгс (Ханш таб «металл» = «зэс + алт»)


def hf_stems(s):                                                               # нэрийг үгийн үндэс (эхний 4 үсэг) болгоно
    s = (s or "").lower()                                                      # жижиг үсэг
    for a, b in HF_ALIAS.items():                                              # ижил утгатай үгийг солино
        s = s.replace(a, b)                                                    # жишээ: «металл» → «зэс алтны»
    ws = re.findall(r"[а-яёөүa-z]+", s)                                        # зөвхөн үсгээр бүтсэн үгс
    return {w[:4] for w in ws if w not in HF_STOP and len(w) >= 3}             # 3+ үсэгтэй утгатай үгсийн үндэс


def hf_best(name, facs):                                                       # Нүүрний нэрэнд хамгийн ойр хүчин зүйл
    st = hf_stems(name)                                                        # Нүүрний нэрийн үндэс
    if not st:                                                                 # үг алга
        return None, 0                                                         # таарсангүй
    best, sc = None, 0                                                         # хамгийн сайн, оноо
    for f in facs:                                                             # хүчин зүйл бүр
        s = len(st & hf_stems(f["name"])) / len(st)                            # давхцсан үндсийн хувь
        if s > sc or (s == sc and s > 0 and f["in"] and not (best or {}).get("in")):   # их оноо, тэнцвэл загварт орсныг
            best, sc = f, s                                                    # шинэчилнэ
    return best, sc                                                            # хариу


def homefactors_check(store):                                                  # 43-р шалгалт
    """43. Нүүрний «Загвар: … (A, B, C) …» жагсаалтын нэр бүр data/model.json-ийн in_model хүчин зүйл (эсвэл Ханш табын «Индекс = дундаж(…)»)-д байх ёстой; зөрвөл / олдохгүй бол WARN (FAIL биш — UX засаж байна)."""
    chk = "43.homefactors"                                                     # шалгалтын нэр
    T = store.get("text") or {}                                                # pane-уудын харагдах текст
    home = T.get("home") or ""                                                 # Нүүр табын текст
    m = re.search(r"Загвар:([^\n]{0,200}?)\(([^()]{3,200})\)", home)           # «Загвар: … ( жагсаалт )»
    if not m:                                                                  # өгүүлбэр алга
        add("WARN", chk, "pane-home-д «Загвар: … (хүчин зүйлс)» өгүүлбэр олдсонгүй — хүчин зүйлийн нэрийг шалгасангүй"); return   # WARN
    names = [x.strip() for x in re.split(r",|;| ба ", m.group(2)) if x.strip()]   # Нүүрний нэрс
    try:                                                                       # загварын файл унших
        F = (json.load(open(MODEL_JSON, encoding="utf-8")).get("factors") or {})   # factors
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"model.json уншсангүй: {type(e).__name__}"); return  # WARN
    facs = [{"name": str(v.get("name") or k), "in": bool(v.get("in_model"))} for k, v in F.items() if isinstance(v, dict)]   # бүх хүчин зүйл
    dm = re.search(r"Индекс\s*=\s*дундаж\s*\(([^)]{3,200})\)", T.get("dash") or "")   # Ханш табын «Индекс = дундаж( z … )»
    if dm:                                                                     # Ханш табын жагсаалт олдсон
        facs += [{"name": x.strip(), "in": True} for x in dm.group(1).split("+") if x.strip()]   # загварт орсон гэж нэмнэ
    inm = [f["name"] for f in facs if f["in"]]                                 # загварт орсон нэрс
    if not inm:                                                                # загварт хүчин зүйл алга
        add("WARN", chk, "model.json factors-д in_model=true хүчин зүйл алга"); return   # WARN
    bad = []                                                                   # таарахгүй нэрс
    for n in names:                                                            # Нүүрний нэр бүр
        f, sc = hf_best(n, facs)                                               # хамгийн ойр
        if not f or sc < 0.5:                                                  # огт таараагүй
            bad.append(f"«{n}» (загварт алга)")                                # бүртгэнэ
        elif not f["in"]:                                                      # зөвхөн мэдээллийн хүчин зүйл
            bad.append(f"«{n}» (= «{f['name']}», in_model=false)")            # бүртгэнэ
    if bad:                                                                    # зөрүүтэй
        add("WARN", chk, f"Нүүрний «Загвар: ({', '.join(names)})» ↔ загварын хүчин зүйл ({', '.join(dict.fromkeys(inm))}): таарахгүй — " + ", ".join(bad))   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"Нүүрний {len(names)} хүчин зүйл ({', '.join(names)}) бүгд загварт байна")   # PASS


# ---------- 44. Нүүр drill «🏛 Төр»: тэнцлийн томьёоны арифметик ↔ харагдах тэнцэл (R28-6) ----------
SB_TOL = 0.02                                                                  # зөвшөөрөх зөрүү (их наяд ₮)
SB_NUM = r"[+−\-]?\d[\d,]*(?:\.\d+)?"                                          # тооны хэлбэр
SB_JS = """()=>{const b=document.getElementById('dr-body'); if(!b) return null;
  return {f:[...b.querySelectorAll('.formula')].map(x=>x.innerText),
          rows:[...b.querySelectorAll('.dr-row')].map(x=>x.innerText)}}"""     # drill-ийн томьёо, мөрүүд


async def worker_statebal(browser, tabs, store):                               # 44: Нүүр «🏛 Төр» drill-ийг нээж уншина
    """44. pane-home → #emap доторх «Төр» хавтанг дарж #dr-body-ийн .formula, .dr-row текстийг store['sbal']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "home"), None)                    # home табын бүлэг
        if not await goto_tab(page, "home", g):                                # таб нээгдсэнгүй
            store["sbal_err"] = "pane-home нээгдсэнгүй"; return                # дараа нь WARN
        ok = await page.evaluate("""()=>{const t=[...document.querySelectorAll('#emap [data-dt]')].find(e=>/Төр/.test(e.innerText||''));
            if(!t) return false; t.click(); return true}""")                  # «Төр» хавтанг дарна
        if not ok:                                                             # хавтан алга
            store["sbal_err"] = "#emap-д «Төр» хавтан олдсонгүй"; return       # дараа нь WARN
        await page.wait_for_timeout(400)                                       # drill зурагдахыг хүлээнэ
        store["sbal"] = await asyncio.wait_for(page.evaluate(SB_JS), 5)        # уншина
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["sbal_err"] = f"{type(e).__name__}: {str(e)[:100]}"              # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def sb_row(rows, rx):                                                          # нэрээр мөр олж (тэмдэглэл, утга) буцаана
    for r in rows:                                                             # мөр бүр
        if re.search(rx, r, re.I):                                             # нэр таарсан
            vs = re.findall("(" + SB_NUM + r")\s*их наяд", r)                         # «… их наяд ₮» утга
            return r, (to_num(vs[-1]) if vs else None)                         # мөр, сүүлийн утга
    return None, None                                                          # олдсонгүй


def statebal_check(store):                                                     # 44-р шалгалт
    """44. Нүүр drill «🏛 Төр»: (а) .formula мөр бүрийн «A − B = C» арифметик, сүүлийн үр дүн = «Төсвийн тэнцэл» мөрийн утга; (б) «Тэнцэл = <орлого> − зарлага» тэмдэглэлийг харагдах орлого/зарлагын мөрөөр бодоход тэнцэл гарах (±0.02). Зөрвөл / олдохгүй бол WARN."""
    chk = "44.statebal"                                                        # шалгалтын нэр
    if store.get("sbal_err"):                                                  # ажилчин алдсан
        add("WARN", chk, f"«🏛 Төр» drill уншсангүй: {store['sbal_err']}"); return   # WARN
    S = store.get("sbal") or {}                                                # уншсан үр дүн
    rows = S.get("rows") or []                                                 # drill-ийн мөрүүд
    brow, bal = sb_row(rows, r"Төсвийн тэнцэл")                                # тэнцлийн мөр, утга
    if bal is None:                                                            # тэнцэл алга
        add("WARN", chk, "«🏛 Төр» drill-д «Төсвийн тэнцэл … их наяд ₮» мөр олдсонгүй"); return   # WARN
    bad, ok = [], []                                                           # зөрүү, зөв мэдээлэл
    last = None                                                                # томьёоны сүүлийн үр дүн
    for f in S.get("f") or []:                                                 # .formula блок бүр
        for ln in f.split("\n"):                                               # мөр бүр
            if "=" not in ln:                                                  # тэнцүүгүй мөр алгасна
                continue
            lhs, rhs = ln.rsplit("=", 1)                                       # зүүн, баруун тал
            lhs = re.sub(r"\([^()]*\)", " ", lhs)                              # хаалтан доторх тайлбарыг хасна
            ts = re.findall(r"([+−\-]?)\s*(\d[\d,]*(?:\.\d+)?)", lhs)          # (тэмдэг, тоо) хос
            rv = re.search(SB_NUM, rhs)                                        # баруун талын тоо
            if len(ts) < 2 or not rv:                                          # томьёо биш
                continue
            calc = sum((-1 if s in "−-" and s else 1) * to_num(n) for s, n in ts)   # зүүн талыг бодно
            r = to_num(rv.group(0))                                            # харагдах үр дүн
            if re.search(r"алдагдал", rhs) and r > 0:                         # «1.03 алдагдал» хэлбэр → хасах
                r = -r                                                         # тэмдгийг засна
            last = r                                                           # сүүлийн үр дүн
            (bad if abs(calc - r) > SB_TOL else ok).append(f"«{ln.strip()[:70]}» ({calc:+.2f})")   # бүртгэнэ
    if last is not None and abs(last - bal) > SB_TOL:                          # томьёоны үр дүн ≠ тэнцлийн мөр
        bad.append(f"томьёоны үр дүн {last:+.2f} ≠ «Төсвийн тэнцэл» {bal:+.2f}")   # бүртгэнэ
    nm = re.search(r"Тэнцэл\s*=\s*([^.()\n]{3,80})", brow or "")               # «Тэнцэл = … − …» тэмдэглэл
    if nm:                                                                     # тэмдэглэл олдсон
        expr = nm.group(1)                                                     # томьёоны үгс
        _, exp_v = sb_row(rows, r"нийт зарлага|зарлага")                       # зарлагын мөрийн утга
        if re.search(r"тэнцвэржүүлсэн", expr, re.I):                          # тэнцвэржүүлсэн орлого гэж бичсэн
            rev_v, rlbl = None, "тэнцвэржүүлсэн орлого"                        # томьёоны «= C» тоог ашиглана
            for f in S.get("f") or []:                                         # «… сан = C» мөр
                mm = re.search(r"сан[^=\n]*=\s*(" + SB_NUM + ")", f)          # C
                if mm:                                                         # олдсон
                    rev_v = to_num(mm.group(1)); break                         # C
        else:                                                                  # энгийн «орлого»
            _, rev_v = sb_row(rows, r"нийт орлого|орлого")                     # орлогын мөрийн утга
            rlbl = "орлого"                                                    # шошго
        if rev_v is None or exp_v is None:                                     # тоо дутуу
            bad.append(f"«Тэнцэл = {expr.strip()}»-ийн {rlbl}/зарлагын тоо drill-д олдсонгүй")   # бүртгэнэ
        elif abs(rev_v - exp_v - bal) > SB_TOL:                                # тэмдэглэлийн томьёо таарахгүй
            bad.append(f"«Тэнцэл = {expr.strip()}»: {rlbl} {rev_v:,.2f} − зарлага {exp_v:,.2f} = {rev_v - exp_v:+.2f} ≠ тэнцэл {bal:+.2f}")   # бүртгэнэ
        else:                                                                  # таарсан
            ok.append(f"«Тэнцэл = {expr.strip()}»: {rev_v:,.2f} − {exp_v:,.2f} = {bal:+.2f}")   # бүртгэнэ
    if not ok and not bad:                                                     # юу ч шалгасангүй
        add("WARN", chk, f"«🏛 Төр» drill-д тэнцлийн томьёо олдсонгүй (тэнцэл {bal:+.2f})"); return   # WARN
    if bad:                                                                    # зөрүүтэй
        add("WARN", chk, "«🏛 Төр» тэнцлийн томьёо таарахгүй: " + "; ".join(bad).replace("-", "−"))   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"«🏛 Төр» тэнцэл {bal:+.2f}: " + "; ".join(ok) + f" (±{SB_TOL})")   # PASS


# ---------- 45. Инфляцын таамгийн задаргаа: суурь + ханш + шатахуун + бусад = таамаг (R28-2) ----------
CD_TOL = 0.15                                                                  # зөвшөөрөх зөрүү (пп)
CD_LBL = [("суурь", r"суурь"), ("ханш", r"ханш"), ("шатахуун", r"шатахуун"), ("бусад", r"бусад|инерц|удаашрал")]   # хэсгүүдийн шошго
CD_NUM = r"([+−\-]?\s?\d+(?:\.\d+)?)"                                          # тоо (тэмдэгтэй)
CD_KEYS = {"суурь": "base", "ханш": "fx_part", "шатахуун": "fuel_part", "бусад": "other_part"}   # хуудасны шошго → JSON талбар


def cd_sign(op, n):                                                            # шошгоны өмнөх «−» ба тооны тэмдгийг нийлүүлнэ
    v = to_num(n.replace(" ", ""))                                             # тоо (өөрийн тэмдэгтэй)
    return -v if op and op in "−-" else v                                      # «− шатахуун 2.9» → −2.9; «+ шатахуун −3.1» → −3.1


def cd_page(T):                                                                # хуудаснаас задаргааны мөрүүдийг олно
    """Буцаана: [(pane, төрөл, {шошго: утга}, нийт)] — төрөл: «full» (4 хэсэг = таамаг), «model» (суурь+ханш+шатахуун = загвар), «parts» (Хэсгээр: a + b − c + d = таамаг)."""
    out, seen = [], set()                                                      # үр дүн, давхардал
    for p, txt in T.items():                                                   # pane бүр
        txt = txt or ""                                                        # хоосон бол ""
        for m in re.finditer(r"суурь[^\n=]{0,160}?=\s*" + CD_NUM, txt):       # «суурь … = 3.9» эсвэл «= 9.2»
            seg = re.sub(r"\([^()]*\)", " ", m.group(0).rsplit("=", 1)[0])     # «=»-ээс өмнөх хэсэг, хаалтгүй
            parts = {}                                                         # шошго → утга
            for k, rx in CD_LBL:                                               # хэсэг бүр
                mm = re.search(r"([+−\-]?)\s*(?:" + rx + r")[^\d+−\-=]{0,25}" + CD_NUM, seg)   # «[тэмдэг] шошго … тоо»
                if mm:                                                         # олдсон
                    parts[k] = cd_sign(mm.group(1), mm.group(2))               # тэмдэгтэй утга
            if "шатахуун" in parts and len(parts) >= 3:                        # задаргаа мөн
                kind = "full" if "бусад" in parts else "model"                 # 4 хэсэг эсвэл 3 хэсэгт загвар
                key = (kind, tuple(sorted(parts.items())))                     # давхардлын түлхүүр
                if key not in seen:                                            # шинэ
                    seen.add(key); out.append((p, kind, parts, to_num(m.group(1).replace(" ", ""))))   # нэмнэ
        for m in re.finditer(r"Хэсгээр:\s*([^\n=]{3,120})=\s*" + CD_NUM, txt): # «Хэсгээр: 6.1 + 0.7 − 2.9 + 5.1 (удаашрал) = 9.0»
            seg = re.sub(r"\([^()]*\)", " ", m.group(1))                       # хаалтан доторх шошгыг хасна
            ts = re.findall(r"([+−\-]?)\s*(\d+(?:\.\d+)?)", seg)               # (тэмдэг, тоо) хос
            if len(ts) == 4:                                                   # суурь, ханш, шатахуун, удаашрал
                parts = {k: cd_sign(s, n) for k, (s, n) in zip(CD_KEYS, ts)}  # дарааллаар шошго онооно
                key = ("parts", tuple(sorted(parts.items())))                  # давхардлын түлхүүр
                if key not in seen:                                            # шинэ
                    seen.add(key); out.append((p, "parts", parts, to_num(m.group(2).replace(" ", ""))))   # нэмнэ
    return out                                                                 # бүх олдвор


def cd_join(lbls, vals):                                                       # «суурь 6.6 + ханш 0.8 − шатахуун 3.1» хэлбэрээр бичнэ
    out = ""                                                                   # үр дүн
    for i, (l, v) in enumerate(zip(lbls, vals)):                               # хэсэг бүр
        sg = ("−" if v < 0 else "") if i == 0 else (" − " if v < 0 else " + ")  # эхнийх нь тэмдэггүй, бусад нь «+»/«−»
        out += sg + (l.strip() + " " if l.strip() else "") + f"{abs(v):g}"     # тэмдэг + шошго + тоо
    return out                                                                 # мөр


def cpidecomp_check(store):                                                    # 45-р шалгалт
    """45. Инфляцын таамгийн задаргаа: хуудсанд «суурь + ханш + шатахуун [+ бусад/удаашрал] = нийт» эсвэл «Хэсгээр: a + b − c + d = нийт» — нийлбэр ±0.15 пп; 3 хэсэгтийн нийт ≈ inflation.model_val, 4 хэсэгтийнх ≈ inflation.fc; хэсэг бүр ↔ JSON ±0.05; JSON base + fx_part + fuel_part + other_part = fc. Зөрвөл / олдохгүй бол WARN."""
    chk = "45.cpidecomp"                                                       # шалгалтын нэр
    bad, ok = [], []                                                           # зөрүү, зөв мэдээлэл
    I = {}                                                                     # analysis.json inflation
    try:                                                                       # өгөгдөл унших
        I = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("inflation") or {}   # inflation хэсэг
    except Exception as e:                                                     # уншиж чадсангүй
        bad.append(f"analysis.json уншсангүй: {type(e).__name__}")             # бүртгэнэ
    num = lambda k: float(I[k]) if isinstance(I.get(k), (int, float)) else None   # JSON тоо эсвэл None
    found = cd_page(store.get("text") or {})                                   # хуудасны задаргаанууд
    if not found:                                                              # хуудсанд алга
        bad.append("хуудсанд «суурь … шатахуун … = нийт» эсвэл «Хэсгээр: … = нийт» задаргаа олдсонгүй")   # бүртгэнэ
    for p, kind, parts, tot in found:                                          # олдвор бүр
        s = sum(parts.values())                                                # хэсгүүдийн нийлбэр
        lbl = {"full": "", "model": "загвар ", "parts": "Хэсгээр "}[kind]     # төрлийн шошго
        txt = f"{p}: {lbl}" + cd_join([f"{k} " for k in parts], list(parts.values())) + f" = {s:.2f} ↔ {tot:g}"   # тайлбар
        (bad if abs(s - tot) > CD_TOL else ok).append(txt)                     # нийлбэр шалгана
        diff = [f"{k} {v:g}≠{num(CD_KEYS[k]):g}" for k, v in parts.items() if num(CD_KEYS[k]) is not None and abs(v - num(CD_KEYS[k])) > 0.05]   # хэсэг ↔ JSON
        tk = "model_val" if kind == "model" else "fc"                          # нийтийг харьцуулах талбар
        if num(tk) is not None and abs(tot - num(tk)) > 0.05:                  # нийт ↔ JSON
            diff.append(f"нийт {tot:g}≠{tk} {num(tk):g}")                     # бүртгэнэ
        elif num(tk) is None and kind == "model":                              # model_val алга
            diff.append("inflation.model_val алга")                            # бүртгэнэ
        if diff:                                                               # зөрүүтэй
            bad.append(f"{p} {lbl}↔ analysis.json: " + ", ".join(diff))        # бүртгэнэ
    vals = [num(k) for k in CD_KEYS.values()]                                  # JSON хэсгүүд
    if I and None not in vals and num("fc") is not None:                       # JSON бүрэн
        js = sum(vals)                                                         # JSON нийлбэр
        jt = "JSON " + cd_join([""] * 4, vals) + f" = {js:.2f} ↔ fc {num('fc'):g}"   # тайлбар
        (bad if abs(js - num("fc")) > CD_TOL else ok).append(jt)               # бүртгэнэ
    elif I:                                                                    # JSON дутуу
        bad.append("analysis.json inflation-д base/fx_part/fuel_part/other_part/fc дутуу")   # бүртгэнэ
    if bad:                                                                    # зөрүүтэй
        add("WARN", chk, "инфляцын таамгийн задаргаа: " + "; ".join(bad + ok))   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, "; ".join(ok) + f" (±{CD_TOL} пп)")                  # PASS


# ---------- 46. Байр ↔ Өгөгдөл судлаач: нэг цувааны 12 сарын таамаг (R29-1) ----------
FS_IND = {"Шинэ": "Average price of new apartment", "Хуучин": "Average price of old apartment"}   # Байр табын төрөл → судлаачийн үзүүлэлт
FS_TOL = 1.0                                                                   # 2 таамгийг «өөр» гэх зааг, % (R29-1: 1 пп)
FS_JS = """([ind, dist])=>{const ss=[...document.querySelectorAll('#ex-dims select')];   // 2 шүүлтүүр
    if(ss.length<2) return {err:'шүүлтүүр алга'};                             // бүтэц өөрчлөгдсөн
    const has=(s,v)=>[...s.options].some(o=>o.value===v);                      // сонголт байгаа эсэх
    if(!has(ss[0],ind)||!has(ss[1],dist)) return {err:'сонголт алга: '+ind+' · '+dist};   // утга алга
    ss[0].value=ind; ss[1].value=dist; ss[1].dispatchEvent(new Event('change',{bubbles:true}));   // сонгоод зурна
    const fc=document.getElementById('ex-fc'); if(fc&&!fc.checked){fc.checked=true; fc.dispatchEvent(new Event('change',{bubbles:true}));}   // таамгийг асаана
    return {ok:true}}"""                                                       # амжилттай
FS_READ = """([ind, dist])=>{const s=(typeof EX!=='undefined'&&EX.sel&&EX.sel[0])||null;   // одоогийн цуваа
    if(!s||!s.key||s.key[0]!==ind||s.key[1]!==dist) return null;               // хараахан зурагдаагүй
    const tr=document.querySelectorAll('#ex-stats tr')[1], n=document.getElementById('ex-fcnote');   // хүснэгтийн мөр, тайлбар
    return {row: tr?tr.innerText:'', note: n?n.innerText:''}}"""               # текстийг буцаана


async def worker_fcsame(browser, tabs, store):                                 # 46: судлаачид байрны 14 цувааг сонгож уншина
    """46. pane-ex → «house_m2_all» → analysis.json house-ийн мөр бүрийн (төрөл, дүүрэг)-ийг сонгож #ex-stats мөр + #ex-fcnote текстийг store['fcsame']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        H = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("house") or []   # Байр табын мөрүүд
        g = next((g for q, g in tabs if q == "ex"), None)                      # судлаач табын бүлэг
        if g is None or not await goto_tab(page, "ex", g):                     # таб нээгдсэнгүй
            store["fcsame_err"] = "pane-ex нээгдсэнгүй"; return                # дараа нь WARN
        has = await page.evaluate("()=>{const s=document.getElementById('ex-ds');if(!s||![...s.options].some(o=>o.value==='house_m2_all'))return false;s.value='house_m2_all';s.dispatchEvent(new Event('change'));return true}")   # байрны өгөгдлийг сонгоно
        if not has:                                                            # сонголтод алга
            store["fcsame_err"] = "#ex-ds-д house_m2_all алга"; return         # дараа нь WARN
        await page.wait_for_function("()=>{try{return EX.ds&&EX.cache['house_m2_all']===EX.ds}catch(e){return false}}", timeout=6000)   # ачаалагдахыг хүлээнэ
        out = []                                                               # уншсан мөрүүд
        for h in H:                                                            # Байр табын мөр бүр
            ind, dist = FS_IND.get(h.get("type")), h.get("district")           # судлаачийн түлхүүр
            if not ind or not dist:                                            # тохирох түлхүүргүй
                continue                                                       # алгасна
            r = await page.evaluate(FS_JS, [ind, dist])                        # сонгоно
            if not r.get("ok"):                                                # сонгож чадсангүй
                out.append((h, None, r.get("err"))); continue                  # тэмдэглэнэ
            try:                                                               # зурагдахыг хүлээнэ
                rd = await (await page.wait_for_function(FS_READ, arg=[ind, dist], timeout=3000)).json_value()   # мөр, тайлбар
            except Exception:                                                  # хугацаа хэтэрсэн
                out.append((h, None, "3 с-д зурагдсангүй")); continue          # тэмдэглэнэ
            out.append((h, rd, None))                                          # хадгална
        store["fcsame"] = out                                                  # дараа нь шалгана
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["fcsame_err"] = f"{type(e).__name__}: {str(e)[:100]}"            # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


FS_NUM = r"≈\s*([\d,]+(?:\.\d+)?)\s*(?:сая\s*₮?\s*)?(?:\(\s*([+\-−]?\d+(?:\.\d+)?)\s*%\s*\))?"   # «≈5.07 (+4.1%)» хэлбэр


def fs_vals(txt):                                                              # текстээс (утга, хувь, байрлал) жагсаалт
    return [(float(m.group(1).replace(",", "")), (float(m.group(2).replace("−", "-")) if m.group(2) else None), m.start())
            for m in re.finditer(FS_NUM, txt or "")]                           # бүх «≈N (±P%)»


def fcsame_check(store):                                                       # 46-р шалгалт
    """46. Байр табын мөр (house fc, fc_pct) ↔ судлаачийн ижил цуваа: судлаачид өөр 12 сарын таамаг (>1%) харагдвал «энгийн чиг» шошготой байх (үгүй → FAIL); «сайтын таамаг» гэсэн тоо Байрынхтай таарах (үгүй → FAIL); «сайтын таамаг» шошго хараахан алга бол WARN."""
    chk = "46.fcsame"                                                          # шалгалтын нэр
    if store.get("fcsame_err") or not store.get("fcsame"):                    # уншаагүй
        add("WARN", chk, f"судлаачийн байрны цуваа уншсангүй: {store.get('fcsame_err') or 'мөр алга'}"); return   # WARN
    fails, warns, ok = [], [], []                                              # FAIL, WARN, PASS жагсаалт
    for h, rd, err in store["fcsame"]:                                         # мөр бүр
        lbl = f"{h.get('type')} {h.get('district')}"                           # тайланд харагдах нэр
        fc, fp = h.get("fc"), h.get("fc_pct")                                  # Байр табын таамаг
        if err or rd is None:                                                  # уншаагүй
            warns.append(f"{lbl}: {err}"); continue                            # WARN
        if not isinstance(fc, (int, float)):                                   # Байрын таамаг алга
            warns.append(f"{lbl}: analysis.json house.fc алга"); continue      # WARN
        txt = rd["row"] + "\n" + rd["note"]                                    # хүснэгт + тайлбар
        low = txt.lower()                                                      # жижиг үсгээр
        same = lambda v, p: abs(v - fc) <= max(0.015, abs(fc) * 0.002) or (p is not None and isinstance(fp, (int, float)) and abs(p - fp) <= 0.15)   # Байрын тоотой ижил эсэх
        site = [m for m in re.finditer(r"сайтын\s+(?:загварын\s+)?таамаг", low)]   # «сайтын таамаг» шошго
        sv = []                                                                # шошгын дараах тоо
        for m in site:                                                         # шошго бүр
            vs = [v for v in fs_vals(txt[m.end():m.end() + 80])]               # ойрын «≈N»
            if vs: sv.append(vs[0])                                            # эхнийх нь
        bad_site = [v for v in sv if not same(v[0], v[1])]                     # Байрынхаас өөр «сайтын таамаг»
        if bad_site:                                                           # буруу тоо
            v = bad_site[0]                                                    # жишээ
            fails.append(f"{lbl}: «сайтын таамаг» ≈{v[0]:g}{'' if v[1] is None else f' ({v[1]:+g}%)'} ≠ Байр ≈{fc:g} ({fp:+g}%)"); continue   # FAIL
        other = [v for v in fs_vals(txt) if not same(v[0], v[1]) and abs(v[0] / fc - 1) * 100 > FS_TOL]   # Байрынхаас >1% зөрөх таамаг
        trend = "энгийн чиг" in low                                            # «энгийн чиг» шошго
        if other and not trend:                                                # шошгогүй 2 өөр таамаг
            v = other[0]                                                       # жишээ
            fails.append(f"{lbl}: судлаач ≈{v[0]:g} ↔ Байр ≈{fc:g} ({fp:+g}%) — «энгийн чиг»/«сайтын таамаг» шошгогүй 2 өөр таамаг (R29-1)"); continue   # FAIL
        if not sv:                                                             # сайтын таамгийг судлаачид харуулаагүй
            ex = f" (судлаач ≈{other[0][0]:g} — «энгийн чиг» гэж шошголсон)" if other else ""   # тайлбар
            warns.append(f"{lbl}: «сайтын таамаг (Байр таб): ≈{fc:g}» судлаачид алга{ex}"); continue   # WARN (дизайн хийгдэж байна)
        ok.append(f"{lbl} ≈{fc:g}")                                            # бүх зүйл таарсан
    for f in fails[:10]:                                                       # ихдээ 10 FAIL
        add("FAIL", chk, f)                                                    # FAIL
    if warns:                                                                  # WARN-уудыг нэг мөрөнд
        add("WARN", chk, f"{len(warns)}/{len(store['fcsame'])} цуваа: " + "; ".join(warns[:4]) + (" …" if len(warns) > 4 else ""))   # WARN
    if ok:                                                                     # таарсан мөр
        add("PASS", chk, f"{len(ok)}/{len(store['fcsame'])} байрны цуваа: судлаачид «сайтын таамаг» = Байр таб, энгийн чиг шошготой ({', '.join(ok[:4])}{' …' if len(ok) > 4 else ''})")   # PASS


# ---------- 47. Барааны таамгийн задаргаа: ханш + бусад = нийт (R29-3) ----------
FD_TOL = 0.15                                                                  # нийлбэрийн зөвшөөрөх зөрүү, пп


def flourdecomp_check():                                                       # 47-р шалгалт
    """47. analysis.json goods: fc_fx_pp ба fc_rest_pp тоо бол fc_fx_pp + fc_rest_pp = fc_pct (±0.15 пп) — үгүй бол FAIL; талбар алга бол WARN."""
    chk = "47.flourdecomp"                                                     # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        G = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("goods") or []   # барааны жагсаалт
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    G = [g for g in G if isinstance(g, dict)]                                  # зөвхөн объект
    isn = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)    # тоо эсэх
    has = [g for g in G if "fc_fx_pp" in g and "fc_rest_pp" in g]              # талбартай бараа
    if not has:                                                                # хараахан нэмээгүй
        add("WARN", chk, f"analysis.json goods ({len(G)} бараа)-д fc_fx_pp / fc_rest_pp талбар алга — задаргааг шалгаж чадсангүй (R29-3)"); return   # WARN
    bad, ok, skip = [], [], 0                                                  # зөрүүтэй, зөв, null
    for g in has:                                                              # бараа бүр
        fx, rest, tot = g.get("fc_fx_pp"), g.get("fc_rest_pp"), g.get("fc_pct")   # хэсгүүд, нийт
        if not (isn(fx) and isn(rest)):                                        # null бол алгасна
            skip += 1; continue                                                # тоолно
        nm = g.get("name") or g.get("key")                                     # нэр
        if not isn(tot):                                                       # нийт алга
            bad.append(f"{nm}: fc_pct алга (ханш {fx:+g} + бусад {rest:+g})"); continue   # FAIL
        s = fx + rest                                                          # нийлбэр
        (bad if abs(s - tot) > FD_TOL else ok).append(f"{nm}: ханш {fx:+g} пп, бусад {rest:+g} пп → {s:+.1f} ↔ fc_pct {tot:+g}")   # шалгана
    for b in bad[:10]:                                                         # ихдээ 10
        add("FAIL", chk, f"ханш + бусад ≠ 12 сарын таамаг (±{FD_TOL} пп): {b}")   # FAIL
    miss = len(G) - len(has)                                                   # талбаргүй бараа
    if not ok and not bad:                                                     # бүгд null
        add("WARN", chk, f"{len(has)} бараанд fc_fx_pp / fc_rest_pp null — шалгах тоо алга"); return   # WARN
    if ok:                                                                     # зөв нь
        fl = next((o for o in ok if "Гурил" in o), ok[0])                      # гурилыг жишээ болгоно
        add("PASS", chk, f"{len(ok)} бараа: ханш + бусад = fc_pct (±{FD_TOL} пп), жишээ {fl}" + (f"; null {skip}, талбаргүй {miss}" if skip or miss else ""))   # PASS


# ---------- 48. «Зээлийн хүү = бодлогын хүү + зөрүү» ижил сарын тоогоор (R29-2) ----------
LD_NEW = re.compile(r"бодлогын\s+хүү\s*(\d+(?:[.,]\d+)?)\s*%?\s*\+\s*зөрүү\s*(\d+(?:[.,]\d+)?)", re.I)   # шинэ бичлэг «бодлогын хүү X + зөрүү Y»
LD_OLD = re.compile(r"бодлогын\s+хүү\s*\+\s*5[.,]5\s*пп", re.I)                # хуучин бичлэг «бодлогын хүү + 5.5 пп»
LD_TOL, LD_OLDTOL = 0.15, 0.3                                                  # нийлбэрийн зөрүү, хуучин 5.5-ын зөрүү


def loandef_check(store):                                                      # 48-р шалгалт
    """48. Зөвлөмжийн «бодлогын хүү X + зөрүү Y»: X + Y = finance.loan_rate.mnt_new (±0.15) — үгүй бол FAIL; хуучин «+ 5.5 пп» үлдсэн ба бодит зөрүү (mnt_new − policy.current) 5.5-аас >0.3 зөрвөл FAIL; бичлэг олдохгүй бол WARN."""
    chk = "48.loandef"                                                         # шалгалтын нэр
    try:                                                                       # өгөгдөл унших
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    lr = ((A.get("finance") or {}).get("loan_rate") or {})                     # шинэ зээлийн хүү
    rate, per = lr.get("mnt_new"), lr.get("period")                            # хүү, сар
    pol = (A.get("policy") or {}).get("current")                               # бодлогын хүү
    if not isinstance(rate, (int, float)) or not isinstance(pol, (int, float)):   # талбар дутуу
        add("WARN", chk, f"analysis.json finance.loan_rate.mnt_new={rate!r} / policy.current={pol!r} — шалгаж чадсангүй"); return   # WARN
    spread = rate - pol                                                        # ижил сарын бодит зөрүү
    srcs = [(f"pane-{p}", t) for p, t in (store.get("text") or {}).items()]    # хуудасны текст
    srcs += [(f"analysis.json {k}", s) for k, s in json_strings(A.get("advice") or {}, "advice")]   # зөвлөмжийн текст
    srcs += [(f"analysis.json {k}", s) for k, s in json_strings(A.get("advice_top") or [], "advice_top")]   # гол дүгнэлт
    new, old = [], []                                                          # олдворууд
    for where, t in srcs:                                                      # эх бүр
        for m in LD_NEW.finditer(t or ""):                                     # шинэ бичлэг
            new.append((where, float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))))   # (хаана, X, Y)
        if LD_OLD.search(t or ""):                                             # хуучин бичлэг
            old.append(where)                                                  # хаана
    fails = []                                                                 # FAIL жагсаалт
    for where, x, y in new:                                                    # шинэ бичлэг бүр
        if abs(x + y - rate) > LD_TOL:                                         # нийлбэр таарахгүй
            fails.append(f"{where}: бодлогын хүү {x:g} + зөрүү {y:g} = {x + y:.2f} ≠ шинэ зээлийн хүү {rate:g}% ({per})")   # FAIL
    if old and abs(5.5 - spread) > LD_OLDTOL:                                  # хуучин 5.5 үлдсэн ба бодит зөрүү өөр
        fails.append(f"хуучин «бодлогын хүү + 5.5 пп» үлдсэн ({', '.join(sorted(set(old))[:3])}) — ижил сарын зөрүү {rate:g} − {pol:g} = {spread:.2f} пп (R29-2)")   # FAIL
    for f in fails[:10]:                                                       # ихдээ 10
        add("FAIL", chk, f)                                                    # FAIL
    if fails:                                                                  # FAIL байвал PASS гаргахгүй
        return
    if not new and not old:                                                    # бичлэг олдсонгүй
        add("WARN", chk, f"«бодлогын хүү X + зөрүү Y» бичлэг олдсонгүй (шинэ зээлийн хүү {rate:g}% = {pol:g} + {spread:.2f}, {per})"); return   # WARN
    w = sorted({x for x, _, _ in new})                                         # хаана олдсон
    add("PASS", chk, f"{len(new)} газар «бодлогын хүү X + зөрүү Y» = {rate:g}% (±{LD_TOL}, {per}; {', '.join(w[:3])})" + (f"; хуучин «+ 5.5 пп» {len(old)} — бодит зөрүү {spread:.2f} ≈5.5" if old else ""))   # PASS


# ---------- 49–51. Мөчлөг 30-ын уншигчийн олдвор (R30-1, R30-2, R30-3) ----------
R30_STRUCT_JS = r"""()=>{const P=document.getElementById('pane-state');if(!P)return null;   // Төр таб
  const d=[...P.querySelectorAll('details')].find(x=>/Зарлагын бүтэц/.test(x.querySelector('summary')?.textContent||''));   // 2027 оны бүтцийн карт
  if(!d)return null; d.open=true;                                                          // картыг нээнэ
  const rows=[...d.querySelectorAll('.sbar')].map(r=>r.innerText.replace(/\s+/g,' ').trim());   // урсгал / хөрөнгийн мөрүүд
  return {txt:d.innerText, rows}}"""                                         # картын текст, мөрүүд
R30_DEF_JS = r"""()=>{const P=document.getElementById('pane-state');if(!P)return null;   // Төр таб
  const b=[...P.querySelectorAll('.box')].find(x=>/алдагдал[^\n]{0,80}гэдэг юу/.test(x.innerText||''));   // «💡 … алдагдал гэдэг юу» блок
  return b?b.innerText:null}"""                                              # блокийн текст


async def worker_r30(browser, tabs, store):                                    # 49 + 50: Төр табын 2027 бүтэц ба 2026 алдагдлын блок
    """49/50. pane-state-ийн «🧱 Зарлагын бүтэц» картыг нээж уншина (store['r30s']); «2026» оныг сонгоод алдагдлын блокийг уншина (store['r30d'])."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "state"), None)                   # state табын бүлэг
        if not await goto_tab(page, "state", g):                               # таб нээгдсэнгүй
            store["r30_err"] = "pane-state нээгдсэнгүй"; return                # дараа нь WARN
        store["r30s"] = await asyncio.wait_for(page.evaluate(R30_STRUCT_JS), 5)   # бүтцийн карт
        ok = await page.evaluate("""()=>{const b=[...document.querySelectorAll('#pane-state button')].find(e=>/^2026/.test((e.innerText||'').trim()));
            if(!b)return false; b.click(); return true}""")                   # «2026 ~» товч дарна
        if not ok:                                                             # товч алга
            store["r30d_err"] = "«2026» оны товч олдсонгүй"; return            # дараа нь WARN
        await page.wait_for_timeout(500)                                       # зурагдахыг хүлээнэ
        store["r30d"] = await asyncio.wait_for(page.evaluate(R30_DEF_JS), 5)   # алдагдлын блок
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["r30_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


R30_NUM = r"(\d{1,3}(?:[.,]\d+)?)"                                             # тоо (аравтын цэг/таслалтай)
SP_PCT_RE = re.compile(R30_NUM + r"\s?%")                                      # хувь
SP_TOL, SP_ATT = 0.3, 0.06                                                     # ялгаатай хувь гэх зөрүү (пп), хуваагчтай таарах зөрүү (пп)
SP_SUMBAD_RE = re.compile(r"нийлбэр[^\d\n]{0,25}(10[0-9](?:[.,]\d+)?)\s?%")      # «хоёр хувийн нийлбэр 100.8%»


def r30f(s):                                                                   # «41,586» / «80,1» → float
    s = s.replace(",", ".") if s.count(",") == 1 and len(s.split(",")[1]) != 3 else s.replace(",", "")   # таслалыг аравтын эсвэл мянгатын гэж ялгана
    try:                                                                       # хөрвүүлнэ
        return float(s)                                                        # утга
    except ValueError:                                                         # тоо биш
        return None                                                            # хүчингүй


def structpct_check(store):                                                    # 49-р шалгалт
    """49. Төр табын 2027 «🧱 Зарлагын бүтэц» карт: нэг хэсгийн (урсгал/хөрөнгө) 2 өөр хувь (>0.3 пп) гарвал хувь бүрийн хажууд өөрийн хуваагч (D: v ÷ D = %) нэрлэгдсэн байх ёстой — үгүй бол FAIL; «нийлбэр 100.8%» мэт >100 нийлбэр FAIL; карт алга бол WARN (R30-1)."""
    chk = "49.structpct"                                                       # шалгалтын нэр
    S = store.get("r30s")                                                      # картын өгөгдөл
    if not S or not S.get("txt"):                                              # олдсонгүй
        add("WARN", chk, f"Төр табын «🧱 Зарлагын бүтэц» карт олдсонгүй ({store.get('r30_err') or 'pane-state'}) — R30-1-ийг шалгаж чадсангүй"); return   # WARN
    txt = S["txt"].replace("\u00a0", " ")                                      # картын текст
    vals = []                                                                  # мөр бүрийн (нэр, их наяд)
    for r in S.get("rows") or []:                                              # мөр бүр
        m = re.search(R30_NUM + r"\s*их наяд", r.replace("\u00a0", " "))      # «33.58 их наяд ₮»
        v = r30f(m.group(1)) if m else None                                    # утга
        if v:                                                                  # тоо олдсон
            vals.append((r.split(" ")[0] if r else "?", v))                    # (эхний үг, утга)
    if len(vals) < 2:                                                          # мөр дутуу
        add("WARN", chk, f"бүтцийн картад урсгал/хөрөнгийн 2 мөр олдсонгүй ({len(vals)}) — R30-1-ийг шалгаж чадсангүй"); return   # WARN
    tot = sum(v for _, v in vals)                                              # хэсгүүдийн нийлбэр
    nums = [(m.start(), r30f(m.group(1))) for m in re.finditer(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})*(?:\.\d+)?)(?![\d%])", txt)]   # картын бүх тоо (хуваагч хайхад)
    fails, seen = [], []                                                       # FAIL, шалгасан хувиуд
    for nm, v in vals:                                                         # хэсэг бүр
        exp = 100 * v / tot                                                    # нийлбэрээс бодсон хувь
        occ = [(m.start(), r30f(m.group(1))) for m in SP_PCT_RE.finditer(txt)]   # бүх хувь
        occ = [(i, p) for i, p in occ if p is not None and abs(p - exp) <= 1.5]   # энэ хэсгийн хувилбарууд (±1.5 пп)
        dist = []                                                              # ялгаатай утгууд
        for _, p in occ:                                                       # бүлэглэнэ
            if not any(abs(p - q) <= SP_TOL for q in dist):                    # шинэ утга
                dist.append(p)                                                 # нэмнэ
        seen.append(f"{nm} {'/'.join(f'{p:g}%' for p in dist)}")               # тайланд
        if len(dist) < 2:                                                      # ганц хувь → зөрчилгүй
            continue                                                           # алгасна
        for p in dist:                                                         # хувилбар бүр
            att = False                                                        # хуваагч нэрлэгдсэн эсэх
            for i, q in occ:                                                   # энэ утгын тохиолдол бүр
                if abs(q - p) > SP_TOL:                                        # өөр утга
                    continue                                                   # алгасна
                for j, d in nums:                                              # ойрын тоонууд
                    if d and d > v and i - 70 <= j <= i + 40 and abs(100 * v / d - q) <= SP_ATT:   # v ÷ d = q
                        att = True; break                                      # хуваагч олдсон
                if att:                                                        # олдсон
                    break                                                      # дараагийн утга
            if not att:                                                        # хуваагчгүй хувь
                fails.append(f"{nm}: {p:g}% ↔ {'/'.join(f'{x:g}%' for x in dist if x != p)} — {p:g}%-ийн хажууд хуваагч (÷…) нэрлэгдээгүй")   # FAIL
    for m in SP_SUMBAD_RE.finditer(txt):                                       # «нийлбэр 100.8%»
        s = r30f(m.group(1))                                                   # утга
        if s and abs(s - 100) > 0.15:                                          # 100-аас өөр
            fails.append(f"«{txt[max(0, m.start() - 30):m.end()].strip()}» — нэг хэсгийн хувиуд өөр хуваагчтай тул нийлбэр {s:g}%")   # FAIL
    for f in fails[:6]:                                                        # ихдээ 6
        add("FAIL", chk, f"2027 «🧱 Зарлагын бүтэц»: {f} (R30-1)")             # FAIL
    if not fails:                                                              # зөв
        add("PASS", chk, f"2027 «🧱 Зарлагын бүтэц»: {', '.join(seen)} — хувь бүр өөрийн хуваагчтай (нийлбэр {tot:.2f})")   # PASS


DF_VAL_RE = re.compile(r"(\d{1,2}[.,]\d{1,2})\s*их наяд ₮\s*алдаг|алдагдал\s*=[^=\n]{0,80}=\s*(\d{1,2}[.,]\d{1,2})\s*их наяд")   # «0.68 их наяд ₮ алдагдал», «Алдагдал = … = 0.68 их наяд»
DF_LBL_RE = re.compile(r"таамаг|тооцоо|оны эцсийн|бодит|гүйцэтгэл|\d\s?[–-]\s?\d{1,2}\s*сар|\d-р улирал|улирал хүртэл|сар хүртэл", re.I)   # хугацаа/төрлийн шошго


def deficit2026_check(store):                                                  # 50-р шалгалт
    """50. Төр табын 2026 оны «💡 … алдагдал гэдэг юу» блок: 2 өөр алдагдал (>0.05) гарвал утга бүрийн хажууд «таамаг» / «1–9 сар» мэт шошго байх ёстой — шошгогүй нь FAIL; блок алга бол WARN (R30-2)."""
    chk = "50.deficit2026"                                                     # шалгалтын нэр
    t = store.get("r30d")                                                      # блокийн текст
    if not t:                                                                  # олдсонгүй
        add("WARN", chk, f"2026 оны «алдагдал гэдэг юу» блок олдсонгүй ({store.get('r30d_err') or store.get('r30_err') or 'pane-state'}) — R30-2-ыг шалгаж чадсангүй"); return   # WARN
    t = t.replace("\u00a0", " ")                                               # зайг жигдэлнэ
    occ = []                                                                   # (байрлал, утга)
    for m in DF_VAL_RE.finditer(t):                                            # алдагдлын тоо бүр
        g = 1 if m.group(1) else 2                                             # аль бүлэг таарсан
        occ.append((m.start(), m.end(), r30f(m.group(g))))                     # бүртгэнэ (тааралтын эхлэл, төгсгөл, утга)
    dist = []                                                                  # ялгаатай утгууд
    for _, _, v in occ:                                                        # бүлэглэнэ
        if v is not None and not any(abs(v - q) <= 0.05 for q in dist):        # шинэ утга
            dist.append(v)                                                     # нэмнэ
    if not dist:                                                               # тоо олдсонгүй
        add("WARN", chk, "2026 оны алдагдлын блокт «N их наяд ₮ алдагдал» тоо олдсонгүй — R30-2-ыг шалгаж чадсангүй"); return   # WARN
    if len(dist) < 2:                                                          # ганц алдагдал → зөрчилгүй
        add("PASS", chk, f"2026 оны блокт нэг л алдагдал {dist[0]:g} их наяд ₮"); return   # PASS
    bad = []                                                                   # шошгогүй утгууд
    for v in dist:                                                             # утга бүр
        lab = any(x is not None and abs(x - v) <= 0.05 and DF_LBL_RE.search(t[max(0, i - 60):j + 40]) for i, j, x in occ)   # аль нэг тохиолдол (томьёоны мөр бүхэлдээ ± 60/40 тэмдэгт) шошготой эсэх
        if not lab:                                                            # шошгогүй
            bad.append(v)                                                      # бүртгэнэ
    if bad:                                                                    # зөрчил
        add("FAIL", chk, f"2026 оны блокт {len(dist)} өөр алдагдал ({' / '.join(f'{v:g}' for v in dist)} их наяд ₮); {', '.join(f'{v:g}' for v in bad)} нь «таамаг» / «1–9 сар» гэх шошгогүй (R30-2)")   # FAIL
    else:                                                                      # бүгд шошготой
        add("PASS", chk, f"2026 оны блокт {len(dist)} алдагдал ({' / '.join(f'{v:g}' for v in dist)} их наяд ₮) — тус бүр таамаг / бодит хугацааны шошготой")   # PASS


MG_RE = re.compile(r"([^\d\n]{0,40}?)(?<![\d.,])(\d{1,2}[.,]\d{1,2})(?![\d.,]|\s?%|\s?пп|\s?(?:сая|тэрбум|мянга|жил|сар|он))")   # шошго + их наядын тоо (хувь, бусад хэмжээг алгасна)
MG_DIST_RE = re.compile(r"нийт|МИК|шилж|банк|баланс|хөтөлбөр|6%|шинэ|хүү|эх үүсвэр|бусад|өмнөх|олголт|байршл|аймаг|дүүрэг|зээлдэгч|хугацаа|чанар", re.I)   # ялгах үг


def mortgage_check(store):                                                     # 51-р шалгалт
    """51. Санхүү табын харагдах текст: зөвхөн «ипотек» гэж (ялгах үггүй) шошголсон тоонууд хоорондоо >0.1 зөрвөл FAIL (жишээ «Ипотек 13.2» ↔ «(ипотек) 7.8», R30-3); текст алга бол WARN."""
    chk = "51.mortgage"                                                        # шалгалтын нэр
    t = (store.get("text") or {}).get("fin")                                   # Санхүү табын текст
    if not t:                                                                  # алга
        add("WARN", chk, "pane-fin текст алга — R30-3-ыг шалгаж чадсангүй"); return   # WARN
    t = t.replace("\u00a0", " ")                                               # зайг жигдэлнэ
    plain, dist = [], 0                                                        # ялгах үггүй ба ялгах үгтэй ипотекийн тоо
    for m in MG_RE.finditer(t):                                                # шошготой тоо бүр
        lab = m.group(1)                                                       # шошго (тоо хүртэлх 40 тэмдэгт)
        if not re.search(r"ипотек", lab, re.I):                                # ипотек гэж шошгогүй
            continue                                                           # алгасна
        if MG_DIST_RE.search(lab):                                             # ялгах үгтэй («банкин дахь ипотек»)
            dist += 1; continue                                                # тоолно
        v = r30f(m.group(2))                                                   # утга
        if v is not None:                                                      # тоо
            plain.append((v, re.sub(r"\s+", " ", (lab + m.group(2)).strip())[-50:]))   # (утга, шошготой текст)
    vs = sorted({round(v, 2) for v, _ in plain})                               # ялгаатай утгууд
    if len(vs) >= 2 and vs[-1] - vs[0] > 0.1:                                  # 2 өөр «ипотек»
        ex = []                                                                # жишээ
        for v in vs:                                                           # утга бүрийн эхний жишээ
            ex.append(next(f"«{s}»" for x, s in plain if round(x, 2) == v))     # жишээ текст
        add("FAIL", chk, f"Санхүү табд «ипотек» гэж ялгах үггүй шошголсон {len(vs)} өөр тоо: {' ↔ '.join(ex[:4])} — нэг нь өөр хүснэгтийнх бол «үл хөдлөх хөрөнгийн зээл» / «банкин дахь ипотек» гэж ялга (R30-3)")   # FAIL
        return                                                                 # PASS гаргахгүй
    if not plain and not dist:                                                 # огт олдсонгүй
        add("WARN", chk, "Санхүү табд «ипотек» гэж шошголсон тоо олдсонгүй — R30-3-ыг шалгаж чадсангүй"); return   # WARN
    add("PASS", chk, f"«ипотек» шошготой тоо: ялгах үггүй {len(vs)} утга ({', '.join(f'{v:g}' for v in vs)}), ялгах үгтэй {dist}")   # PASS


# ---------- 52–53. Мөчлөг 31-ийн уншигчийн олдвор (R31-1, R31-4) ----------
TM_COUNT_JS = r"""()=>{const vis=e=>{const r=e.getBoundingClientRect();return e.offsetParent!==null&&r.height>0&&r.width>0};   // харагдаж буй эсэх
  const P=document.getElementById('pane-tender');if(!P)return null;                        // Тендер таб
  const rows=[...P.querySelectorAll('.tm-r, [data-cust]')].filter(vis).length;              // табд харагдах захиалагчийн мөр
  const dr=[...document.querySelectorAll('#drill.on .dr-row')].filter(vis).length;          // drill цонхонд харагдах мөр
  return {rows, dr}}"""                                                       # мөрийн тоо
TM_MORE_JS = r"""()=>{const m=document.querySelector('#pane-tender #td-map .tm-more');if(!m)return null;   // эхний «+ N захиалагч» холбоос
  const n=+((m.innerText||'').match(/\+\s*(\d+)\s*захиалагч/)||[])[1]||0;                   // N
  return {n, txt:(m.innerText||'').trim()}}"""                               # N ба текст


async def worker_tmmore(browser, tabs, store):                                 # 52: Тендерийн «+ N захиалагч» холбоос
    """52. Утсан (390px) дээр Тендер табын `.tm-more`-ийг дарж, өмнө/дараа харагдах захиалагчийн мөрийг тоолно (store['tmm'])."""
    ctx, page = await new_page(browser, PHONE, "light")                       # утасны хуудас (tm-more зөвхөн < 600px)
    try:
        g = next((g for q, g in tabs if q == "tender"), None)                  # tender табын бүлэг
        if not await goto_tab(page, "tender", g):                              # таб нээгдсэнгүй
            store["tmm_err"] = "pane-tender нээгдсэнгүй"; return               # дараа нь WARN
        await page.evaluate("()=>document.getElementById('td-map')?.scrollIntoView()")   # газрын зураг руу гүйлгэнэ (зурагдахыг өдөөнө)
        await page.wait_for_timeout(500)                                       # зурагдахыг хүлээнэ
        info = await page.evaluate(TM_MORE_JS)                                 # N ба текст
        if not info:                                                           # холбоос алга
            store["tmm_err"] = "#td-map .tm-more олдсонгүй"; return            # дараа нь WARN
        before = await page.evaluate(TM_COUNT_JS)                              # дарахаас өмнөх мөрийн тоо
        await page.evaluate("()=>document.querySelector('#pane-tender #td-map .tm-more').click()")   # холбоосыг дарна
        await page.wait_for_timeout(800)                                       # гүйлгэлт / drill-ийг хүлээнэ
        after = await page.evaluate(TM_COUNT_JS)                               # дарсны дараах мөрийн тоо
        store["tmm"] = {**info, "before": before, "after": after}              # хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["tmm_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def tmmore_check(store):                                                       # 52-р шалгалт
    """52. «+ N захиалагч · бүгдийг доор харах ›» дарахад N нэмэлт захиалагчийн мөр (табд эсвэл drill-д) харагдах ёстой — үгүй бол WARN (R31-1)."""
    chk = "52.tmmore"                                                          # шалгалтын нэр
    d = store.get("tmm")                                                       # ажилчны үр дүн
    if not d:                                                                  # үр дүнгүй
        add("WARN", chk, f"Тендерийн «+ N захиалагч» холбоосыг шалгаж чадсангүй ({store.get('tmm_err') or 'pane-tender'}) — R31-1"); return   # WARN
    b, a, n = d["before"] or {}, d["after"] or {}, d["n"]                      # өмнө, дараа, N
    nb = (b.get("rows") or 0) + (b.get("dr") or 0)                             # өмнө харагдсан мөр
    na = (a.get("rows") or 0) + (a.get("dr") or 0)                             # дараа харагдсан мөр (табд + drill)
    if n and na - nb >= n:                                                     # N-ээс багагүй шинэ мөр гарсан
        add("PASS", chk, f"«{d['txt'][:40]}» дарахад {na - nb} нэмэлт захиалагчийн мөр харагдав ({nb} → {na}; drill {a.get('dr') or 0})")   # PASS
    else:                                                                      # шинэ мөр гараагүй / дутуу
        add("WARN", chk, f"«{d['txt'][:40]}» дарахад {n} захиалагч гарах ёстой, гэтэл харагдах мөр {nb} → {na} (+{na - nb}; drill {a.get('dr') or 0}) — үлдсэн захиалагчид хаана ч харагдахгүй (R31-1, UX дизайнер)")   # WARN


FXFC_LEARN_RE = re.compile(r"ханшийн\s+1\s+жилийн\s+таамаг\s*([+−-]?\d+(?:[.,]\d+)?)\s*%")   # Сурах: «ханшийн 1 жилийн таамаг +6.5%»
FXFC_SIM_RE = re.compile(r"ханшийн\s+загварын\s+таамаг\s*([+−-]?\d+(?:[.,]\d+)?)\s*%")       # Тооцоолуур: «ханшийн загварын таамаг +5.8%»
FXFC_HOME_RE = re.compile(r"12\s+сарын\s+дараа[\s\S]{0,40}?өнөөдрийн[^\n%]{0,25}?([+−-]\d+(?:[.,]\d+)?)\s*%")   # Нүүр: «12 сарын дараа … өнөөдрийн 3,628₮-өөс +5.8%»
FXFC_JS = r"""p=>{const e=document.getElementById('pane-'+p);if(!e)return null;   // тухайн pane
  e.querySelectorAll('details').forEach(d=>d.open=true); return e.innerText}"""   # бүх details нээж текстийг авна


async def worker_fxfc(browser, tabs, store):                                   # 53: ханшийн 1 жилийн таамгийн хувь 3 табд
    """53. home, sim, learn табын текстийг (бүх details нээж) store['fxfc']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = {}                                                                   # pane → текст
    try:
        for p in ("home", "sim", "learn"):                                     # 3 таб
            g = next((g for q, g in tabs if q == p), None)                     # табын бүлэг
            if await goto_tab(page, p, g):                                     # нээгдвэл
                out[p] = await asyncio.wait_for(page.evaluate(FXFC_JS, p), 5)  # текстийг авна
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["fxfc_err"] = f"{type(e).__name__}: {str(e)[:100]}"              # алдааг хадгална
    finally:                                                                   # үргэлж
        store["fxfc"] = out                                                    # олдсоныг хадгална
        await ctx.close()                                                      # context хаана


def fxfc_check(store):                                                         # 53-р шалгалт
    """53. Сурах табын «ханшийн 1 жилийн таамаг X%» ↔ Тооцоолуур / Нүүрний 12 сарын ханшийн таамгийн % (±0.1) — зөрвөл WARN, хоёуланг нь бичнэ (R31-4)."""
    chk = "53.fxfc"                                                            # шалгалтын нэр
    T = store.get("fxfc") or {}                                                # pane → текст
    num = lambda m: r30f(m.group(1).replace("−", "-")) if m else None          # тааралтаас тоо (− тэмдгийг хөрвүүлнэ)
    get = lambda p, rg: num(rg.search((T.get(p) or "").replace("\u00a0", " ")))   # pane-ийн текстээс тоо
    lv = get("learn", FXFC_LEARN_RE)                                           # Сурах табын хувь
    ref = {k: v for k, v in (("pane-sim", get("sim", FXFC_SIM_RE)), ("home", get("home", FXFC_HOME_RE))) if v is not None}   # харьцуулах хувиуд
    if lv is None or not ref:                                                  # аль нэг нь олдсонгүй
        add("WARN", chk, f"ханшийн 1 жилийн таамгийн % олдсонгүй (pane-learn {lv}, бусад {ref or 'алга'}{'; ' + store['fxfc_err'] if store.get('fxfc_err') else ''}) — R31-4-ийг шалгаж чадсангүй"); return   # WARN
    diff = {k: v for k, v in ref.items() if abs(v - lv) > 0.1}                 # ±0.1-ээс их зөрсөн
    refs = ", ".join(f"{k} {v:+.1f}%" for k, v in ref.items())                 # харьцуулсан утгууд
    if diff:                                                                   # зөрүүтэй
        add("WARN", chk, f"Ханшийн 1 жилийн таамаг 2 янз: pane-learn «{lv:+.1f}%» ↔ {refs} — Сурах таб 11 сарын дунджаас, бусад нь өнөөдрийн ханшаас бодсон байж магадгүй; нэг суурь болгох (R31-4)")   # WARN
    else:                                                                      # таарсан
        add("PASS", chk, f"Ханшийн 1 жилийн таамаг pane-learn {lv:+.1f}% = {refs} (±0.1)")   # PASS


# ---------- 54–55. Бодит хүү нэг утгатай, татаасын ангиллын нийлбэр ----------
RR_RE = re.compile(r"[Бб]одит\s+хүү")                                          # «Бодит хүү» / «бодит хүү»
RR_NUM = r"([+−-]?\d+(?:[.,]\d+)?)\s*%"                                         # «−1.5%» хэлбэрийн хувь
RR_NUM_RE = re.compile(RR_NUM)                                                 # хөрвүүлсэн хэв маяг
RR_JS = r"""p=>{const e=document.getElementById('pane-'+p);if(!e)return null;   // тухайн pane
  e.querySelectorAll('details').forEach(d=>d.open=true);                        // бүх details нээнэ
  const t=document.querySelector('.tab[data-p="'+p+'"]');                       // табын товч (нэрийг авах)
  return {name:t?t.innerText.trim():p, text:e.innerText}}"""                   # табын нэр + текст


def rr_values(t):                                                              # текстээс бодит хүүний утгуудыг олно
    """«Бодит хүү … = X%» (томьёоны эцсийн утга), «Бодит хүү X%» эсвэл «Бодит хүү\\nX%» (хавтан) хэлбэрийг уншина; тоогүй дурдлагыг алгасна."""
    out = []                                                                   # [(утга, контекст)]
    t = (t or "").replace("\u00a0", " ")                                       # тасрахгүй зайг энгийн болгоно
    for m in RR_RE.finditer(t):                                                # дурдлага бүр
        line, _, nxt = t[m.end():m.end() + 500].partition("\n")                # тухайн мөрийн үлдсэн хэсэг, дараагийн мөрүүд
        if not line.strip():                                                   # шошго ганцаараа (хавтан) → дараагийн мөр
            mm = re.fullmatch(RR_NUM, nxt.split("\n", 1)[0].strip())           # дараагийн мөр зөвхөн хувь уу
            if mm:                                                             # тийм бол
                out.append((r30f(mm.group(1).replace("−", "-")), "Бодит хүү " + mm.group(0)))   # утга
            continue                                                           # дараагийн дурдлага
        seg = re.split(r"→|\.\s|;", line)[0]                                   # өгүүлбэрийн эхний хэсэг (→ / «. »-ээр таслана)
        if "=" in seg:                                                         # томьёо → сүүлийн «=»-ийн дараах утга
            mm = RR_NUM_RE.search(seg.rsplit("=", 1)[1])                       # эцсийн утга
        else:                                                                  # томьёогүй → шууд дараах тоо
            mm = re.match(r"[\s:(]*" + RR_NUM, seg)                            # «Бодит хүү −1.5%» / «Бодит хүү: −1.5%»
        if mm:                                                                 # тоо олдсон
            out.append((r30f(mm.group(1).replace("−", "-")), re.sub(r"\s+", " ", (m.group(0) + seg)[:90]).strip()))   # утга + контекст
    return [(v, c) for v, c in out if v is not None]                           # тоо болсон утгууд


async def worker_realrate(browser, tabs, store):                               # 54: бүх табаас «Бодит хүү» текстийг цуглуулна
    """54. Компьютер, цайвар горимоор таб бүрийг нээж (бүх details нээлттэй) текстийг store['rr']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = {}                                                                   # pane → {name, text}
    try:
        for p, g in tabs:                                                      # таб бүр
            if p in CODE_PANES:                                                # код/баримтын табыг алгасна
                continue                                                       # алгасна
            if await goto_tab(page, p, g):                                     # нээгдвэл
                out[p] = await asyncio.wait_for(page.evaluate(RR_JS, p), 5)    # нэр + текст
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["rr_err"] = f"{type(e).__name__}: {str(e)[:100]}"                # алдааг хадгална
    finally:                                                                   # үргэлж
        store["rr"] = out                                                      # олдсоныг хадгална
        await ctx.close()                                                      # context хаана


def realrate_check(store):                                                     # 54-р шалгалт
    """54. «Бодит хүү … X%» бүх табд нэг утгатай (0.1-ээр бөөрөнхийлсөн) байх ёстой — 2+ утга бол FAIL (pane + утга); нэг ч олдохгүй бол WARN."""
    chk = "54.realrate"                                                        # шалгалтын нэр
    R = store.get("rr") or {}                                                  # pane → {name, text}
    found = {}                                                                 # утга → [(pane, нэр, контекст)]
    for p, d in R.items():                                                     # pane бүр
        for v, c in rr_values((d or {}).get("text")):                         # олдсон утга бүр
            found.setdefault(round(v, 1), []).append((p, (d or {}).get("name") or p, c))   # утгаар бүлэглэнэ
    if not found:                                                              # нэг ч олдсонгүй
        add("WARN", chk, f"«Бодит хүү … X%» {len(R)} табаас олдсонгүй{'; ' + store['rr_err'] if store.get('rr_err') else ''} — шалгаж чадсангүй"); return   # WARN
    fv = lambda v: f"{v:+.1f}%".replace("-", "−")                              # «−1.5%» хэлбэр
    if len(found) > 1:                                                         # 2+ өөр утга
        parts = [f"{fv(v)}: " + " · ".join(sorted({f'{n} (pane-{p})' for p, n, _ in L})) + f" — «{L[0][2][:70]}»" for v, L in sorted(found.items())]   # утга бүрийн табууд + жишээ
        add("FAIL", chk, f"Бодит хүү {len(found)} өөр утгатай: " + " | ".join(parts) + " — нэг тодорхойлолт (бодлогын хүү − инфляц эсвэл хадгаламжийн хүү − инфляц) сонгож бүх табд ижил болгох (UX дизайнер)")   # FAIL
    else:                                                                      # нэг утга
        v, L = next(iter(found.items()))                                       # цорын ганц утга
        add("PASS", chk, f"Бодит хүү {len(L)} газар ({' · '.join(sorted({n for _, n, _ in L}))}) бүгд {fv(v)}")   # PASS


SUB_JS = r"""()=>{const P=document.getElementById('pane-bx');if(!P)return null;   // Төсвийн өгөгдөл pane
  const num=s=>{s=(s||'').replace(/−/g,'-').replace(/,/g,'').match(/-?\d+(?:\.\d+)?/);return s?+s[0]:null};   // «1,234.5 тэрбум ₮» → тоо
  const dec=s=>{const m=(s||'').match(/\.(\d+)/);return m?m[1].length:0};      // аравтын оронгийн тоо (бөөрөнхийллийн алдаа)
  const k=[...P.querySelectorAll('#bx-kpi .kpi')].find(x=>/Улсын төсвийн татаас/.test(x.querySelector('.k')?.innerText||''));   // нийт татаасын KPI
  const tot=k?k.querySelector('.v').innerText.trim():null;                     // харагдах нийт
  const kl=[...P.querySelectorAll('#bx-kpi .kpi')].find(x=>/Орон нутгийн төсвийн татаас/.test(x.querySelector('.k')?.innerText||''));   // орон нутгийн татаасын KPI
  const loc=kl?kl.querySelector('.v').innerText.trim():null;                   // харагдах орон нутгийн дүн
  const rows=[...P.querySelectorAll('#bx-catc rect.bx-hit')].map(r=>{const nm=r.nextElementSibling, vt=nm?.nextElementSibling?.nextElementSibling;   // мөр: нэр, багана, тоо
    return {n:r.getAttribute('aria-label')||nm?.textContent||'', txt:(vt?.textContent||'').trim()}});   // бүтэн нэр + харагдах тоо
  const h=P.querySelector('#bx-catc')?.closest('.card')?.querySelector('h3')?.innerText||'';   // картын гарчиг (он)
  return {tot, totV:num(tot), totD:dec(tot), loc, locV:num(loc), locD:dec(loc), head:h, rows:rows.map(r=>({...r, v:num(r.txt), d:dec(r.txt)}))}}"""   # үр дүн


async def worker_subsidy(browser, tabs, store):                                # 55: Төсвийн өгөгдөл → 💸 Татаас
    """55. «📊 Төсвийн өгөгдөл» табыг нээж «💸 Татаас» хэсгийг дарж, ангиллын мөрүүд ба нийт KPI-г store['sub']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "bx"), None)                      # bx табын бүлэг
        if not await goto_tab(page, "bx", g):                                  # таб нээгдсэнгүй
            store["sub_err"] = "pane-bx нээгдсэнгүй"; return                   # дараа нь WARN
        btn = '#pane-bx [data-view="sub"]'                                     # «💸 Татаас» товч
        await page.wait_for_selector(btn, timeout=8000)                        # судлаач зурагдахыг хүлээнэ
        await page.click(btn)                                                  # Татаас хэсгийг нээнэ
        await page.wait_for_selector("#pane-bx #bx-catc svg, #pane-bx #bx-catc .sub", timeout=8000)   # ангиллын график эсвэл «⚠ мөр алга»
        await page.wait_for_timeout(300)                                       # KPI зурагдахыг хүлээнэ
        store["sub"] = await asyncio.wait_for(page.evaluate(SUB_JS), 5)        # мөрүүд + нийт
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["sub_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def subsidy_check(store):                                                      # 55-р шалгалт
    """55. Татаас хэсгийн «🏷 Ангиллаар» мөрүүдийн нийлбэр ≈ «Улсын төсвийн татаас» KPI (0.5 тэрбум ₮ + харагдах тооны бөөрөнхийлөл) — үгүй бол WARN; «Нийгмийн даатгал» мөр алга бол WARN."""
    chk = "55.subsidy_sum"                                                     # шалгалтын нэр
    d = store.get("sub")                                                       # ажилчны үр дүн
    if not d or not d.get("rows") or d.get("totV") is None:                    # мөр эсвэл нийт алга
        add("WARN", chk, f"Татаас хэсгийн ангиллын мөр / нийт олдсонгүй ({store.get('sub_err') or ('нийт ' + str((d or {}).get('tot')) + ', мөр ' + str(len((d or {}).get('rows') or [])))})"); return   # WARN
    rows = [r for r in d["rows"] if r.get("v") is not None]                    # тоотой мөрүүд
    sm, tot = sum(r["v"] for r in rows), d["totV"]                             # мөрийн нийлбэр, харагдах нийт
    slack = sum(0.5 * 10 ** -r["d"] for r in rows) + 0.5 * 10 ** -d["totD"]    # харагдах тоонуудын бөөрөнхийллийн дээд алдаа
    gap = sm - tot                                                             # зөрүү
    yr = re.sub(r"^.*—\s*", "", d.get("head") or "").strip()                   # картын гарчгаас он
    fs = lambda x: f"{x:+,.1f}".replace("-", "−")                              # «−3.2» хэлбэр
    lv0 = d.get("locV")                                                        # орон нутгийн KPI (байвал)
    if lv0 is not None and re.search(r"улсын\s*\+\s*орон\s+нутгийн", d.get("head") or ""):   # гарчигт хоёулаа гэж бичсэн бол
        g2 = sm - tot - lv0                                                    # улсын + орон нутгийн нийттэй зөрүү
        if abs(g2) <= 0.5 + slack + 0.5 * 10 ** -(d.get("locD") or 0):         # хүлцэлд багтвал
            add("PASS", chk, f"Татаас {yr}: {len(rows)} ангиллын мөрийн нийлбэр {sm:,.1f} = улсын {d['tot']} + орон нутгийн {d['loc']} (гарчигт тэмдэглэсэн, зөрүү {fs(g2)})")   # PASS
            gap = 0                                                            # доорх WARN-ийг алгасна
    if abs(gap) > 0.5 + slack:                                                 # 0.5 тэрбумаас (+ бөөрөнхийлөл) их зөрсөн
        lv = d.get("locV")                                                     # орон нутгийн KPI (байвал)
        both = lv is not None and abs(sm - tot - lv) <= 0.5 + slack + 0.5 * 10 ** -(d.get("locD") or 0)   # улсын + орон нутгийн нийттэй таарах уу
        hint = (f"мөрүүд = улсын {d['tot']} + орон нутгийн {d['loc']} (орон нутгийн мөр орсон) — картын гарчигт «улсын + орон нутгийн» гэж бичих эсвэл KPI-д нийт дүнг харуулах" if both
                else "ангиллын мөрт задлаагүй / давхар дүн орсон эсвэл дутуу байж магадгүй")   # зөрүүний тайлбар
        add("WARN", chk, f"Татаас {yr}: {len(rows)} ангиллын мөрийн нийлбэр {sm:,.1f} ≠ «Улсын төсвийн татаас» {d['tot']} (зөрүү {fs(gap)} тэрбум ₮; хүлцэл 0.5 + бөөрөнхийлөл {slack:.2f}) — {hint}")   # WARN
    elif gap != 0 or lv0 is None or not re.search(r"улсын\s*\+\s*орон\s+нутгийн", d.get("head") or ""):   # таарсан (дээр PASS бичээгүй бол)
        add("PASS", chk, f"Татаас {yr}: {len(rows)} ангиллын мөрийн нийлбэр {sm:,.1f} = нийт {d['tot']} (зөрүү {fs(gap)}, хүлцэл 0.5 + {slack:.2f})")   # PASS
    if not any(re.search(r"Нийгмийн\s+даатгал", r.get("n") or "") for r in d["rows"]):   # НДС-гийн мөр алга
        add("WARN", chk, f"Татаас {yr}: ангиллын мөрүүдэд «Нийгмийн даатгал» алга ({', '.join((r.get('n') or '')[:20] for r in d['rows'][:6])}…) — НДС-д өгсөн татаас нийтэд орсон бол тусад нь харуулах")   # WARN


SN_ROW_JS = r"""(rx)=>{const P=document.getElementById('pane-bx');if(!P)return null;   // 75: Зарлагын хүснэгтээс мөр олно
  const re=new RegExp(rx);                                                     // мөрийн нэрийн хэв
  const th=[...P.querySelectorAll('table thead th')].map(h=>h.innerText.trim());   // толгой (онууд)
  const tr=[...P.querySelectorAll('tr[data-i]')].find(r=>re.test(r.cells[0]?.innerText||''));   // тохирох мөр
  if(!tr) return {names:[...P.querySelectorAll('tr[data-i]')].map(r=>(r.cells[0]?.innerText||'').trim())};   // олдсонгүй → нэрсийг буцаана
  const attrs=[tr,...tr.querySelectorAll('*')].map(e=>[e.title,e.getAttribute('aria-label'),e.dataset?.tip].filter(Boolean).join(' ')).join(' ');   // popup/title текст
  const card=tr.closest('.card');                                              // хүснэгтийн карт
  const notes=card?[...card.querySelectorAll('.fnote,.sub,.box,.bx-note')].map(e=>e.innerText).join('\n'):'';   // картын тайлбарууд
  const nx=tr.nextElementSibling&&!tr.nextElementSibling.dataset.i?tr.nextElementSibling.innerText:'';   // мөрийн доорх тайлбар мөр (байвал)
  return {th, cells:[...tr.cells].map(c=>c.innerText.trim()), attrs, notes, next:nx}}"""   # мөрийн нүд + ойрын тайлбар
SN_KPI_JS = r"""()=>{const P=document.getElementById('pane-bx');if(!P)return null;   // 75: Татаас харагдацын «Төрийн өмчит» KPI
  const k=[...P.querySelectorAll('#bx-kpi .kpi')].find(x=>/Төрийн өмчит/.test(x.querySelector('.k')?.innerText||''));   // KPI
  const t=[...P.querySelectorAll('#bx-kpi .kpi')].find(x=>/Улсын төсвийн татаас/.test(x.querySelector('.k')?.innerText||''));   // гарчиг (он)
  return {v:k?.querySelector('.v')?.innerText||null, s:k?.querySelector('.s')?.innerText||'', head:t?.querySelector('.k')?.innerText||'',
    attrs:k?[k,...k.querySelectorAll('*')].map(e=>[e.title,e.getAttribute('aria-label'),e.dataset?.tip].filter(Boolean).join(' ')).join(' '):'', ksrc:P.querySelector('#bx-ksrc')?.innerText||''}}"""   # утга, доорх мөр, эх


async def worker_subsnote(browser, tabs, store):                               # 75: Төсвийн өгөгдөл — Зарлага ↔ Татаас «Төрийн өмчит»
    """75. «📊 Төсвийн өгөгдөл»: Зарлага → Урсгал зарлага → Татаас, шилжүүлэг хүртэл задалж «Төрийн өмчит компанид олгох татаас» мөрийг, дараа нь «💸 Татаас»-ын «Төрийн өмчит байгууллагад» KPI-г store['snote']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = {}                                                                   # үр дүн
    try:
        g = next((g for q, g in tabs if q == "bx"), None)                      # bx табын бүлэг
        if not await goto_tab(page, "bx", g):                                  # таб нээгдсэнгүй
            store["snote_err"] = "pane-bx нээгдсэнгүй"; return                 # дараа нь WARN
        await page.wait_for_selector("#pane-bx tr[data-i]", timeout=8000)      # Зарлагын хүснэгт зурагдахыг хүлээнэ
        for rx in ("^Урсгал зарлага", "^Татаас"):                              # 2 түвшин задална
            r = await asyncio.wait_for(page.evaluate(SN_ROW_JS, rx), 5)        # мөрийг олно
            if not r or "cells" not in r:                                      # олдсонгүй
                store["snote_err"] = f"Зарлагад «{rx[1:]}» мөр алга ({', '.join((r or {}).get('names', [])[:5])})"; return   # WARN
            await page.locator("#pane-bx tr[data-i]").filter(has_text=re.compile(rx)).first.click()   # мөр дээр дарж задална
            await page.wait_for_timeout(400)                                   # дахин зурагдахыг хүлээнэ
        out["exp"] = await asyncio.wait_for(page.evaluate(SN_ROW_JS, "Төрийн өмчит"), 5)   # «Төрийн өмчит компанид олгох татаас» мөр
        await page.click('#pane-bx [data-view="sub"]')                         # «💸 Татаас» харагдац
        await page.wait_for_selector("#pane-bx #bx-kpi .kpi", timeout=8000)    # KPI зурагдахыг хүлээнэ
        await page.wait_for_timeout(300)                                       # бүрэн зурагдахыг хүлээнэ
        out["sub"] = await asyncio.wait_for(page.evaluate(SN_KPI_JS), 5)       # KPI
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["snote_err"] = f"{type(e).__name__}: {str(e)[:100]}"             # алдааг хадгална
    finally:                                                                   # үргэлж
        store["snote"] = out                                                   # олдсоныг хадгална
        await ctx.close()                                                      # context хаана


async def worker_sub_seq(browser, tabs, store):                                # 55 + 75: нэг ажилчинд дараалан
    """55 ба 75-ын ажилчдыг дараалан ажиллуулна (2 CPU-д зэрэг хуудас нэмбэл бусад ажилчны goto хугацаа хэтэрдэг)."""
    await worker_subsidy(browser, tabs, store)                                 # 55: Татаас
    await worker_subsnote(browser, tabs, store)                                # 75: Зарлага ↔ Татаас


SN_NOTE_RE = re.compile(r"Нийгмийн даатгалын сан|нэгдсэн төсөв|НДС", re.I)     # 75: тайлбарын түлхүүр үг (НДС = Нийгмийн даатгалын сан; «Нэгдсэн төсвийн …» эх сурвалжийн мөрийг тооцохгүй)


def sn_val(txt):                                                               # 75: «1.53 их наяд ₮» / «799.6» → тэрбум ₮
    """Харагдах текстээс тэрбум ₮-өөр утга (их наяд → ×1000); алга бол None."""
    m = re.search(r"(-?[\d,]+(?:\.\d+)?)", (txt or "").replace("−", "-"))      # эхний тоо
    if not m:                                                                  # тоо алга
        return None                                                            # None
    v = float(m.group(1).replace(",", ""))                                     # тоо
    return v * 1000 if "их наяд" in txt else v                                 # их наяд → тэрбум


def subsnote_check(store):                                                     # 75-р шалгалт
    """75. 📊 Төсвийн өгөгдөл: Зарлага (нэгдсэн) «Төрийн өмчит компанид олгох татаас» ба 💸 Татаас «Төрийн өмчит байгууллагад» гол оны дүн 10%-иас их зөрвөл Зарлагын мөрийн ойролцоо (мөр, title, доорх мөр, картын тайлбар) «Нийгмийн даатгалын сан» / «нэгдсэн төсөв» тайлбар байх; алга бол WARN (R37-2)."""
    chk = "75.subsnote"                                                        # шалгалтын нэр
    D = store.get("snote") or {}                                               # ажилчны үр дүн
    E_, Sb = D.get("exp") or {}, D.get("sub") or {}                            # Зарлагын мөр, Татаасын KPI
    if store.get("snote_err") or not E_.get("cells") or not Sb.get("v"):       # уншиж чадсангүй
        add("WARN", chk, f"Зарлага/Татаасын «Төрийн өмчит» дүнг уншиж чадсангүй: {store.get('snote_err') or ('KPI ' + str(Sb.get('v')) + ', мөр ' + str(bool(E_.get('cells'))))}"); return   # WARN
    yr = (re.search(r"(20\d\d)", Sb.get("head") or "") or [None, None])[1]     # Татаасын KPI-ийн он
    th = E_.get("th") or []                                                    # Зарлагын толгой
    col = next((i for i, h in enumerate(th) if yr and h.strip() == yr), None)  # тэр оны багана
    if col is None or col >= len(E_["cells"]):                                 # он олдсонгүй
        add("WARN", chk, f"Зарлагын хүснэгтэд {yr} оны багана алга (толгой: {', '.join(th[:10])})"); return   # WARN
    ve, vs = sn_val(E_["cells"][col]), sn_val(Sb["v"])                         # Зарлага (нэгдсэн), Татаас (улсын)
    if ve is None or vs is None:                                               # тоо уншигдсангүй
        add("WARN", chk, f"«Төрийн өмчит» тоо уншигдсангүй: Зарлага «{E_['cells'][col]}», Татаас «{Sb['v']}»"); return   # WARN
    gap = abs(vs - ve) / (abs(ve) or 1)                                        # Зарлагын (нэгдсэн) дүнгээс харьцангуй зөрүү
    nm = E_["cells"][0]                                                        # мөрийн нэр
    desc = f"{yr}: Зарлага «{nm}» {ve:,.1f} ↔ 💸 Татаас «Төрийн өмчит байгууллагад» {Sb['v']} ({vs:,.0f}), зөрүү {100 * gap:.0f}%"   # тайлбар
    if gap <= 0.10:                                                            # 10%-д багтана
        add("PASS", chk, f"{desc} ≤ 10% — тайлбар шаардлагагүй"); return      # PASS
    near_e = " ".join([" ".join(E_["cells"][1:]), E_.get("attrs") or "", E_.get("next") or "", "\n".join(l for l in (E_.get("notes") or "").split("\n") if re.search(r"өмчит|татаас|Татаас", l))])   # Зарлагын мөрийн ойрын текст (картын тайлбараас зөвхөн татаасын мөр)
    near_s = " ".join([Sb.get("s") or "", Sb.get("attrs") or ""])              # Татаасын KPI-ийн доорх мөр
    ok_e, ok_s = bool(SN_NOTE_RE.search(near_e)), bool(SN_NOTE_RE.search(near_s) or re.search(r"Зарлага|нэгдсэн", near_s))   # тайлбар бий эсэх
    if ok_e:                                                                   # Зарлагын талд тайлбартай
        add("PASS", chk, f"{desc} > 10% — Зарлагын мөрийн хажууд тайлбар бий" + ("" if ok_s else " (⚠ Татаасын KPI-д нэгдсэн төсвийн дүн дурдаагүй)"))   # PASS
    else:                                                                      # тайлбаргүй
        add("WARN", chk, f"{desc} > 10% боловч Зарлагын мөрийн хажууд «Нийгмийн даатгалын сан» / «нэгдсэн төсөв» тайлбар алга" + ("" if ok_s else "; Татаасын KPI-д ч алга") + " — budget_explorer.js мөрийн тэмдэглэл / KPI доор 1 мөр (UX дизайнер, R37-2)")   # WARN


PB_JS = r"""()=>{const B=document.getElementById('pb-bars');if(!B)return null;   // Магадлалын баганууд
  const C=B.cloneNode(true);C.querySelectorAll('.pb-d').forEach(e=>e.remove());   // «өнөөдрөөс +2.0%» зөрүүг хасна (магадлал биш)
  const rows=[...C.querySelectorAll('.pbar')].map(r=>({thr:(r.querySelector('span')?.textContent||'').trim(), p:(r.querySelector(':scope>b')?.textContent||'').trim()}));   // босго + магадлал
  [...C.querySelectorAll('.pbar')].forEach(e=>e.remove());                     // мөрүүдийг тусад нь шалгах тул текстээс хасна
  return {rows, text:C.innerText||C.textContent||''}}"""                      # мөрүүд + бусад текст (чангарах магадлал, «N удаа»)
PB_ZERO_RE = re.compile(r"(?<![\d.,])(?:0|100)\s?%(?![\d.,])")                # яг «0%» / «100%» («10%», «0.5%», «100.0%»-г тооцохгүй)
PB_TIMES_RE = re.compile(r"(?<![\d.,])0\s+удаа")                              # «0 удаа» («100 удаа»-г тооцохгүй)


async def worker_pbzero(browser, tabs, store):                                 # 56: Магадлал таб, хугацааны товч бүрийг дарна
    """56. «Магадлал» (pane-prob) табыг нээж #pb-h-ийн товч бүрийг дарж, #pb-bars-ын босго/магадлал ба текстийг store['pbz']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out = []                                                                   # [(товчны шошго, PB_JS үр дүн)]
    try:
        g = next((g for q, g in tabs if q == "prob"), None)                    # prob табын бүлэг
        if not await goto_tab(page, "prob", g):                                # таб нээгдсэнгүй
            store["pbz_err"] = "pane-prob нээгдсэнгүй"; return                 # дараа нь WARN
        await page.wait_for_selector("#pb-h button", timeout=8000)             # товчнууд зурагдахыг хүлээнэ
        n = await page.locator("#pb-h button").count()                         # хугацааны товчны тоо
        for i in range(n):                                                     # товч бүр (дарахад innerHTML дахин зурагдана)
            b = page.locator("#pb-h button").nth(i)                            # i-р товч (шинээр олно)
            lab = (await b.inner_text()).strip()                               # «12 сар» шошго
            await b.click()                                                    # хугацааг сонгоно
            await page.wait_for_timeout(150)                                   # дахин зурагдахыг хүлээнэ
            out.append((lab, await asyncio.wait_for(page.evaluate(PB_JS), 5)))   # мөрүүд + текст
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["pbz_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        store["pbz"] = out                                                     # олдсоныг хадгална
        await ctx.close()                                                      # context хаана


def pbzero_check(store):                                                       # 56-р шалгалт
    """56. Магадлалын баганад яг «0%» / «100%» (→ «<1%» / «>99%» байх ёстой) эсвэл «0 удаа» гарвал FAIL; товч/мөр олдохгүй бол WARN."""
    chk = "56.pbzero"                                                          # шалгалтын нэр
    D = store.get("pbz") or []                                                 # [(шошго, үр дүн)]
    if not D or not any(d and d.get("rows") for _, d in D):                    # мөр алга
        add("WARN", chk, f"#pb-bars магадлалын мөр олдсонгүй ({store.get('pbz_err') or str(len(D)) + ' товч'}) — шалгаж чадсангүй"); return   # WARN
    bad = []                                                                   # [мессеж]
    for lab, d in D:                                                           # хугацаа бүр
        for r in (d or {}).get("rows") or []:                                  # босго бүр
            if PB_ZERO_RE.search(r["p"]):                                      # «0%» / «100%» магадлал
                bad.append(f"{lab}: «{r['thr']}» → «{r['p']}»")                # хаана
        t = re.sub(r"\s+", " ", (d or {}).get("text") or "")                   # бусад текст
        for m in list(PB_ZERO_RE.finditer(t)) + list(PB_TIMES_RE.finditer(t)):   # чангарах магадлал, «0 удаа»
            bad.append(f"{lab}: «…{t[max(0, m.start() - 45):m.end() + 10].strip()}…»")   # контекст
    if bad:                                                                    # олдсон
        add("FAIL", chk, f"{len(bad)} газар магадлал яг 0%/100% эсвэл «0 удаа»: " + " | ".join(bad[:8]) + (" …" if len(bad) > 8 else "") + " — «<1%» / «>99%», «100 удаа давтагдвал бараг давахгүй» гэж бичих (UX дизайнер)")   # FAIL
    else:                                                                      # цэвэр
        add("PASS", chk, f"{len(D)} хугацаа ({', '.join(l for l, _ in D)}) × {sum(len((d or {}).get('rows') or []) for _, d in D)} босго: яг 0%/100% ба «0 удаа» алга")   # PASS


EV_JS = r"""()=>{const E=document.getElementById('mac-ev');if(!E)return null;   // үйл явдлын жагсаалт
  return [...E.querySelectorAll('li')].map(li=>({t:(li.querySelector('b')?.textContent||li.textContent||'').trim().slice(0,70),   // огноо · гарчиг
    a:[...li.querySelectorAll('a[href]')].some(x=>!/^#?$/.test(x.getAttribute('href'))), w:(li.textContent||'').includes('⚠')}))}"""   # холбоостой эсэх, ⚠ тэмдэгтэй эсэх


async def worker_evsrc(browser, tabs, store):                                  # 57: Магадлал таб → #mac-ev үйл явдлын мөрүүд
    """57. pane-prob-ийг нээж #mac-ev жагсаалтын мөр бүрийн эх сурвалжийн холбоос / ⚠ тэмдгийг store['evs']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        p = await page.evaluate("()=>document.getElementById('mac-ev')?.closest('[id^=pane-]')?.id?.slice(5)||'prob'")   # #mac-ev аль табд байгааг олно
        g = next((g for q, g in tabs if q == p), None)                         # тухайн табын бүлэг
        if not await goto_tab(page, p, g):                                     # таб нээгдсэнгүй
            store["evs_err"] = f"pane-{p} нээгдсэнгүй"; return                 # дараа нь WARN
        await page.wait_for_selector("#mac-ev li", state="attached", timeout=8000)   # мөрүүд зурагдахыг хүлээнэ (details хаалттай байж болно)
        store["evs"] = await asyncio.wait_for(page.evaluate(EV_JS), 5)         # мөрүүд
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["evs_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def evsrc_check(store):                                                        # 57-р шалгалт
    """57. #mac-ev-ийн үйл явдлын мөр эх сурвалжийн холбоосгүй, «⚠» тэмдэггүй бол WARN (мөр бүрийг)."""
    chk = "57.evsrc"                                                           # шалгалтын нэр
    L = store.get("evs") or []                                                 # мөрүүд
    if not L:                                                                  # мөр алга
        add("WARN", chk, f"#mac-ev үйл явдлын мөр олдсонгүй ({store.get('evs_err') or '0 мөр'}) — шалгаж чадсангүй"); return   # WARN
    bad = [r["t"] for r in L if not r["a"] and not r["w"]]                     # холбоосгүй, ⚠-гүй мөрүүд
    for t in bad:                                                              # мөр бүрт нэг WARN
        add("WARN", chk, f"«{t}» эх сурвалжийн холбоосгүй, «⚠» тэмдэггүй — data/events.json-д src нэмэх эсвэл «⚠ эх сурвалж шалгагдаж байна» гэж тэмдэглэх (Өгөгдлийн инженер)")   # WARN
    if not bad:                                                                # бүгд OK
        add("PASS", chk, f"{len(L)} үйл явдал: бүгд эх сурвалжийн холбоостой эсвэл «⚠» тэмдэгтэй ({sum(r['a'] for r in L)} холбоос, {sum(r['w'] and not r['a'] for r in L)} ⚠)")   # PASS
    else:                                                                      # нийт тоо
        add("WARN", chk, f"нийт {len(bad)}/{len(L)} үйл явдал эх сурвалжгүй")  # хураангуй WARN


# ---------- 58. «хүлээгдэх N%» бодлогын хүү табуудад нэг утгатай, «өсгөвөл» хувилбартай ----------
EXP_PANES = ("home", "prob", "adv")                                            # Нүүр, Магадлал, Зөвлөмж табууд
EXP_JS = "p=>{const e=document.getElementById('pane-'+p);return e?(e.textContent||''):null}"   # pane-ийн бүх текст (хаалттай details орно); pane алга → null
EXP_RE = re.compile(r"хүлээгдэх(?:\s+[А-Яа-яӨөҮүЁё\-]+){0,3}\s*[≈~]?\s*(\d+(?:[.,]\d+)?)\s?%")   # «хүлээгдэх 13.7%», «хүлээгдэх бодлогын хүү 13.7%»
ALT_RE = re.compile(r"өсгөвөл|өссөн\s+тохиолдолд")                            # өөр хувилбарын («өсгөвөл» / «өссөн тохиолдолд») үг
ALT_NUM_RE = re.compile(r"(?:өсгөвөл|өссөн\s+тохиолдолд)[^%]{0,60}?(\d+(?:[.,]\d+)?)\s?%")   # хувилбарын дараах эхний хувь (тайланд харуулна)


async def worker_exprate(browser, tabs, store):                                # 58: Нүүр, Магадлал, Зөвлөмж табын текст
    """58. home / prob / adv табыг ээлжлэн нээж pane-ийн текстийг store['exr']-д хадгална (pane нээгдээгүй бол store['exr_err'])."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    out, errs = {}, []                                                         # pane → текст, алдааны жагсаалт
    try:
        for p in EXP_PANES:                                                    # таб бүр
            g = next((g for q, g in tabs if q == p), None)                     # тухайн табын бүлэг
            if not await goto_tab(page, p, g):                                 # таб нээгдсэнгүй
                errs.append(f"pane-{p} нээгдсэнгүй"); continue                 # алдааг тэмдэглээд дараагийнх
            await page.wait_for_timeout(400)                                   # өгөгдөл зурагдахыг хүлээнэ
            t = await asyncio.wait_for(page.evaluate(EXP_JS, p), 5)            # pane-ийн текст
            if t is None:                                                      # pane элемент алга
                errs.append(f"pane-{p} элемент алга"); continue                # алдаа
            out[p] = re.sub(r"\s+", " ", t)                                    # зайг нэгтгэж хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        errs.append(f"{type(e).__name__}: {str(e)[:100]}")                     # алдааг хадгална
    finally:                                                                   # үргэлж
        store["exr"], store["exr_err"] = out, errs                             # үр дүн хадгална
        await ctx.close()                                                      # context хаана


def exprate_check(store):                                                      # 58-р шалгалт
    """58. «хүлээгдэх N%» тоо home/prob/adv табуудад өөр өөр бол WARN; Нүүрэнд «хүлээгдэх» байгаа ч «өсгөвөл»/«өссөн тохиолдолд» хувилбар хаана ч алга бол WARN; текст алга бол WARN; бусад үед PASS."""
    chk = "58.exprate"                                                         # шалгалтын нэр
    T, errs = store.get("exr") or {}, store.get("exr_err") or []               # pane текстүүд, алдаа
    if not T:                                                                  # нэг ч pane уншигдсангүй
        add("WARN", chk, f"Нүүр/Магадлал/Зөвлөмж табын текст уншигдсангүй ({'; '.join(errs) or 'хоосон'}) — шалгаж чадсангүй"); return   # WARN
    if errs:                                                                   # зарим pane уншигдаагүй
        add("WARN", chk, "зарим таб уншигдсангүй: " + "; ".join(errs))       # WARN (үлдсэнийг шалгана)
    norm = lambda x: float(x.replace(",", "."))                                # «13,7» → 13.7
    exp = {p: sorted({norm(m) for m in EXP_RE.findall(t)}) for p, t in T.items()}   # pane → «хүлээгдэх» тоонууд
    alt = {p: ALT_NUM_RE.findall(t) for p, t in T.items()}                     # pane → «өсгөвөл» тоонууд (тайланд)
    has_alt = any(ALT_RE.search(t) for t in T.values())                        # хувилбар аль нэг табд байгаа эсэх
    allv = sorted({v for L in exp.values() for v in L})                        # бүх ялгаатай «хүлээгдэх» утга
    show = "; ".join(f"{p}: {', '.join(f'{v:g}%' for v in L) or '—'}" for p, L in exp.items())   # «home: 13.7%; prob: —» тайлбар
    if not allv:                                                               # «хүлээгдэх N%» хаана ч алга
        add("WARN", chk, f"«хүлээгдэх N%» бодлогын хүүгийн тоо Нүүр/Магадлал/Зөвлөмж табд олдсонгүй — текст өөрчлөгдсөн эсэхийг шалга"); return   # WARN
    bad = False                                                                # WARN гарсан эсэх
    if len(allv) > 1:                                                          # ижил шошго, өөр тоо
        add("WARN", chk, f"«хүлээгдэх» бодлогын хүү табуудад өөр өөр: {show} — нэг утга (data/analysis.json) ашиглах"); bad = True   # WARN
    if exp.get("home") and not has_alt:                                        # Нүүрэнд «хүлээгдэх» байгаа ч хувилбаргүй
        add("WARN", chk, f"Нүүрэнд «хүлээгдэх {exp['home'][0]:g}%» байгаа ч «өсгөвөл» / «өссөн тохиолдолд» хувилбар Нүүр/Магадлал/Зөвлөмжийн аль ч табд алга — «хүү өсгөвөл → N%» хувилбар нэмэх"); bad = True   # WARN
    if not bad:                                                                # бүгд OK
        alts = "; ".join(f"{p}: {', '.join(v + '%' for v in L)}" for p, L in alt.items() if L) or "тоогүй"   # хувилбарын тоонууд
        add("PASS", chk, f"«хүлээгдэх» нэг утгатай ({allv[0]:g}%; {show}); «өсгөвөл» хувилбар байна ({alts})")   # PASS


# ---------- 59–60. Төр табын Ерөнхий сайдын хүснэгтийн тэмдэг, бондын эх сурвалжийн шошго (R30-8) ----------
PMB_JS = r"""()=>{const e=document.getElementById('pane-state');if(!e)return null;   // Төр таб алга → null
  const T=[...e.querySelectorAll('table')];                                         // Төр табын бүх хүснэгт
  const pm=T.find(t=>/^Ерөнхий сайд/.test((t.rows[0]?.cells[0]?.textContent||'').trim()));   // «Ерөнхий сайд бүрийн үед» хүснэгт
  let tot=null;                                                                     // нийт тэнцлийн нүднүүд
  if(pm){const h=[...pm.rows[0].cells].map(c=>c.textContent.trim());                // толгойн мөр
    const k=h.findIndex(x=>/Нийт тэнцэл/.test(x));                                  // «Нийт тэнцэл» багана
    tot=k<0?[]:[...pm.rows].slice(1).map(r=>[r.cells[0]?.textContent.trim(),(r.cells[k]?.textContent||'').trim()]);}   // [Ерөнхий сайд, нийт]
  const bonds=T.filter(t=>/^Бонд$/.test((t.rows[0]?.cells[0]?.textContent||'').trim())).map((t,i)=>{   // «Бонд» багана-тай хүснэгтүүд
    const ttl=(t.closest('details')?.querySelector('summary')?.textContent||('хүснэгт '+(i+1))).trim().slice(0,40);   // хүснэгтийн гарчиг
    const rows=[...t.rows].slice(1).map(r=>{const c=r.cells;if(!c.length)return null;   // толгойгүй мөрүүд
      const nm=(c[0].querySelector('b')?.textContent||c[0].textContent).trim();      // бондын нэр (<b>)
      const lab=[...c[c.length-1].querySelectorAll('a')].map(a=>a.textContent.trim()).find(x=>/^(албан|мэдээ)$/.test(x))||null;   // эхний «албан»/«мэдээ» холбоос
      return [nm,lab]}).filter(Boolean);                                            // хоосон мөрийг хасна
    return {ttl,rows}});
  return {tot,bonds}}"""                                                           # үр дүн
PMSIGN_RE = re.compile(r"^([+\-−])?\s*(\d[\d,]*(?:\.\d+)?)")                       # «+55.09 тэрбум ₮» → тэмдэг, тоо


async def worker_pmbond(browser, tabs, store):                                 # 59 + 60: Төр табын хүснэгтүүд
    """59–60. pane-state-ийг нээж Ерөнхий сайдын «Нийт тэнцэл» нүд, бондын хүснэгтийн шошгыг store['pmb']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "state"), None)                   # Төр табын бүлэг
        if not await goto_tab(page, "state", g):                               # таб нээгдсэнгүй
            store["pmb_err"] = "pane-state нээгдсэнгүй"; return                # дараа нь WARN
        store["pmb"] = await asyncio.wait_for(page.evaluate(PMB_JS), 5)        # хүснэгтийн өгөгдөл
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["pmb_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def pmsign_check(store):                                                       # 59-р шалгалт
    """59. «Ерөнхий сайд бүрийн үед» хүснэгтийн тэгээс ялгаатай «Нийт тэнцэл» нь «+» / «−» тэмдэггүй бол WARN (R30-8)."""
    chk = "59.pmsign"                                                          # шалгалтын нэр
    D = store.get("pmb") or {}                                                 # Төр табын өгөгдөл
    L = D.get("tot")                                                           # [Ерөнхий сайд, нийт] мөрүүд
    if not L:                                                                  # хүснэгт / багана олдсонгүй
        add("WARN", chk, f"Төр табд «Ерөнхий сайд бүрийн үед» хүснэгтийн «Нийт тэнцэл» багана олдсонгүй ({store.get('pmb_err') or 'хүснэгт/багана алга'}) — шалгаж чадсангүй"); return   # WARN
    bad = []                                                                   # тэмдэггүй нүднүүд
    for nm, v in L:                                                            # мөр бүр
        m = PMSIGN_RE.match(v)                                                 # тэмдэг, тоо
        if m and float(m.group(2).replace(",", "")) != 0 and not m.group(1):   # тэг биш, тэмдэггүй
            bad.append(f"{nm.split(' (')[0]}: «{v}»")                          # «Ц.Элбэгдорж: «55.09 тэрбум ₮»»
    if bad:                                                                    # тэмдэггүй байна
        add("WARN", chk, f"{len(bad)}/{len(L)} Ерөнхий сайдын нийт тэнцэл «+»/«−» тэмдэггүй: {'; '.join(bad[:5])} — илүүдлийг «+» гэж бичих (UX дизайнер, R30-8)")   # WARN
    else:                                                                      # бүгд OK
        add("PASS", chk, f"{len(L)} Ерөнхий сайдын нийт тэнцэл бүгд «+»/«−» тэмдэгтэй (тэгээс бусад)")   # PASS


def bondlab_check(store):                                                      # 60-р шалгалт
    """60. Нэг бонд Төр табын нэг хүснэгтэд «мэдээ», нөгөөд «албан» шошготой бол WARN (R30-8(в))."""
    chk = "60.bondlab"                                                         # шалгалтын нэр
    B = (store.get("pmb") or {}).get("bonds") or []                            # бондын хүснэгтүүд
    if len(B) < 2:                                                             # харьцуулах 2 хүснэгт алга
        add("WARN", chk, f"Төр табд «Бонд» хүснэгт {len(B)} олдлоо (2+ хэрэгтэй; {store.get('pmb_err') or 'бүтэц өөрчлөгдсөн?'}) — шалгаж чадсангүй"); return   # WARN
    seen = {}                                                                  # бонд → {хүснэгт: шошго}
    for t in B:                                                                # хүснэгт бүр
        for nm, lab in t["rows"]:                                              # мөр бүр
            if lab:                                                            # шошготой мөр
                seen.setdefault(nm, {})[t["ttl"]] = lab                        # хадгална
    bad = {nm: d for nm, d in seen.items() if len(set(d.values())) > 1}        # «албан» ба «мэдээ» холилдсон бонд
    if bad:                                                                    # зөрүүтэй бонд байна → нэг мөр WARN
        ex = "; ".join(f"«{nm}» " + " / ".join(f"{k[:2].strip()} {v}" for k, v in d.items()) for nm, d in list(bad.items())[:5])   # «Чингис (2018)» 💵 мэдээ / 🏛 албан
        add("WARN", chk, f"{len(bad)}/{len(seen)} бонд хүснэгт хооронд «албан»/«мэдээ» зөрүүтэй: {ex} — нэг бонд нэг шошготой байх (R30-8(в))")   # WARN
    else:                                                                      # бүгд OK
        add("PASS", chk, f"{len(seen)} бонд {len(B)} хүснэгтэд ижил эх сурвалжийн шошготой")   # PASS


# ---------- 61. Үнэ / Байр табын sparkline өнгө ↔ «улаан = / ногоон =» тайлбар ----------
SPK_PANES = ("prices", "house")                                                # шалгах табууд
SPK_JS = r"""(p)=>{const e=document.getElementById('pane-'+p);if(!e)return null;   // pane алга → null
  const txt=(e.textContent||'').replace(/\s+/g,' ');                            // pane-ийн бүх текст (хаалттай <details> «Хэрхэн тооцсон бэ?» доторхыг ч)
  const leg=[...txt.matchAll(/(улаан|ногоон)\s*[=:]/gi)].map(m=>m[0]);              // «улаан =» / «ногоон =» тайлбар
  const rgb=v=>{const d=document.createElement('span');d.style.color=v;e.appendChild(d);const c=getComputedStyle(d).color;d.remove();return c};   // CSS хувьсагчийг rgb болгоно
  const bad=rgb('var(--bad)'),good=rgb('var(--good)');                             // өсөлт = --bad, бууралт = --good
  const sp=[];                                                                      // sparkline бүр
  for(const s of e.querySelectorAll('svg')){                                        // pane-ийн бүх svg
    const h=s.getBoundingClientRect().height||+s.getAttribute('height')||0;         // өндөр
    const L=s.querySelectorAll('polyline,path');                                    // зураас
    if(h>40||L.length!==1)continue;                                                 // жижиг, нэг зураастай л sparkline
    const ln=L[0];let pts=[];                                                       // цэгүүд
    if(ln.tagName==='polyline')pts=(ln.getAttribute('points')||'').trim().split(/\s+/).map(q=>q.split(',').map(Number));   // «x,y x,y»
    else pts=[...(ln.getAttribute('d')||'').matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m=>[+m[1],+m[2]]);   // path-ийн «x y» хос
    pts=pts.filter(q=>q.length===2&&isFinite(q[1]));                                // буруу цэгийг хасна
    if(pts.length<2)continue;                                                       // 2-оос цөөн цэг → алгасна
    const dy=pts[pts.length-1][1]-pts[0][1];                                        // svg-д y доош өснө: dy<0 → өссөн
    sp.push({dir:dy<0?'up':dy>0?'down':'flat',col:getComputedStyle(ln).stroke})}    // чиглэл, бодит өнгө
  return {leg,bad,good,sp,txt}}"""                                                 # үр дүн


async def worker_spark(browser, tabs, store):                                  # 61 (+62 текст): Үнэ, Байр табын sparkline
    """61. Бусад ажилчны ДАРАА (ачаалал багассан үед) prices / house табыг нээж тайлбар, sparkline-ийн чиглэл ба stroke өнгийг store['spk']-д хадгална."""
    out, errs, ctx = {}, [], None                                              # pane → өгөгдөл, алдаа, context
    try:
        ctx, page = await new_page(browser, DESK, "light")                    # тусдаа хуудас (алдаа гарвал WARN болно)
        for p in SPK_PANES:                                                    # таб бүр
            g = next((g for q, g in tabs if q == p), None)                     # тухайн табын бүлэг
            if not await goto_tab(page, p, g):                                 # таб нээгдсэнгүй
                errs.append(f"pane-{p} нээгдсэнгүй"); continue                 # алдаа тэмдэглэнэ
            await page.wait_for_timeout(400)                                   # sparkline зурагдахыг хүлээнэ
            r = await asyncio.wait_for(page.evaluate(SPK_JS, p), 5)            # өгөгдөл унших
            if r is None:                                                      # pane элемент алга
                errs.append(f"pane-{p} элемент алга"); continue                # алдаа
            out[p] = r                                                         # хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        errs.append(f"{type(e).__name__}: {str(e)[:100]}")                     # алдааг хадгална
    finally:                                                                   # үргэлж
        store["spk"], store["spk_err"] = out, errs                             # үр дүн хадгална
        if ctx:                                                                # хуудас нээгдсэн бол
            await ctx.close()                                                  # context хаана


def spark_check(store):                                                        # 61-р шалгалт
    """61. Үнэ/Байр табд «улаан =»/«ногоон =» тайлбар байвал sparkline өсөлт → --bad, бууралт → --good өнгөтэй байх; бүгд нэг өнгө → WARN, зөрүү → WARN."""
    chk = "61.spark"                                                           # шалгалтын нэр
    D, errs = store.get("spk") or {}, store.get("spk_err") or []               # өгөгдөл, алдаа
    if not D:                                                                  # нэг ч pane уншигдсангүй
        add("WARN", chk, f"Үнэ/Байр табын sparkline уншигдсангүй ({'; '.join(errs) or 'хоосон'}) — шалгаж чадсангүй"); return   # WARN
    if errs:                                                                   # зарим pane уншигдаагүй
        add("WARN", chk, "зарим таб уншигдсангүй: " + "; ".join(errs))       # WARN (үлдсэнийг шалгана)
    for p, r in D.items():                                                     # pane бүр
        sp, leg = r.get("sp") or [], r.get("leg") or []                        # sparkline, тайлбар
        nu = sum(s["dir"] == "up" for s in sp); nd = sum(s["dir"] == "down" for s in sp)   # өссөн, буурсан тоо
        if not leg:                                                            # тайлбаргүй → өнгөний шаардлага алга
            add("PASS", chk, f"{p}: «улаан =/ногоон =» тайлбар алга — {len(sp)} sparkline ({nu} өссөн, {nd} буурсан), өнгө шалгах шаардлагагүй"); continue   # PASS
        if not sp:                                                             # тайлбар байгаа ч sparkline алга
            add("WARN", chk, f"{p}: тайлбар ({', '.join(sorted(set(leg)))}) байгаа ч sparkline svg олдсонгүй"); continue   # WARN
        cols = {s["col"] for s in sp if s["dir"] != "flat"}                    # чиглэлтэй зураасны өнгөнүүд
        ok_u = sum(s["dir"] == "up" and s["col"] == r["bad"] for s in sp)      # өссөн ба --bad
        ok_d = sum(s["dir"] == "down" and s["col"] == r["good"] for s in sp)   # буурсан ба --good
        cnt = f"{len(sp)} sparkline: өссөн {ok_u}/{nu} --bad, буурсан {ok_d}/{nd} --good"   # тайлангийн тоо
        if nu and nd and len(cols) <= 1:                                       # хоёр чиглэл байгаа ч нэг өнгө
            add("WARN", chk, f"{p}: тайлбар «улаан/ногоон» гэсэн ч бүх sparkline нэг өнгөтэй ({next(iter(cols), '—')}) — {cnt} (UX дизайнер засаж байна)")   # WARN
        elif ok_u < nu or ok_d < nd:                                           # зарим нь чиглэлийн өнгөгүй
            add("WARN", chk, f"{p}: sparkline өнгө чиглэлтэй зөрүүтэй — {cnt} (--bad={r['bad']}, --good={r['good']})")   # WARN
        else:                                                                  # бүгд таарсан
            add("PASS", chk, f"{p}: {cnt} — тайлбартай таарч байна")           # PASS


# ---------- 62. Барааны таамгийн дундаж ↔ ХҮИ-ийн таамгийн зөрүүний тайлбар ----------
FC_GAP_PP = 3.0                                                                # ийм зөрүүнээс их бол ⚠ тайлбар шаардана
FUEL_KEY_RE = re.compile(r"ai-?92|diesel|dz", re.I)                            # шатахууны барааны түлхүүр
FCG_NUM_RE = re.compile(r"[−-]?\d+(?:[.,]\d+)?")                               # 62-ын тоо («12,7», «−2.4»); 3.formula-ийн NUM_RE-г дарж бичихгүйн тулд тусдаа нэр


def fcgap_check(store):                                                        # 62-р шалгалт
    """62. goods[].fc_pct (шатахуунгүй)-ийн энгийн дундаж ↔ inflation.fc: зөрүү > 3 пп бол Үнэ табд хоёр тоог дурдсан ⚠ тайлбар байх (WARN); goods_fc_summary.mean_pct ≠ дундаж (±0.1) → FAIL."""
    chk = "62.fcgap"                                                           # шалгалтын нэр
    try:
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй → WARN
        add("WARN", chk, f"analysis.json уншиж чадсангүй: {type(e).__name__}"); return   # WARN
    G = A.get("goods") or []                                                   # барааны жагсаалт
    V = [g["fc_pct"] for g in G if isinstance(g, dict) and isinstance(g.get("fc_pct"), (int, float))   # тоон таамагтай
         and not g.get("fuel_model") and not FUEL_KEY_RE.search(str(g.get("key", "")))]   # шатахууныг хасна
    cpi = (A.get("inflation") or {}).get("fc")                                 # ХҮИ-ийн 1 жилийн таамаг
    if not V or not isinstance(cpi, (int, float)):                             # харьцуулах зүйл алга
        add("WARN", chk, f"goods[].fc_pct ({len(V)} бараа) эсвэл inflation.fc ({cpi}) алга — шалгаж чадсангүй"); return   # WARN
    mean = sum(V) / len(V)                                                     # энгийн дундаж
    gap = mean - cpi                                                           # зөрүү (пп)
    S = A.get("goods_fc_summary") if isinstance(A.get("goods_fc_summary"), dict) else None   # шинэ нэгтгэл (байвал)
    if S and isinstance(S.get("mean_pct"), (int, float)) and abs(S["mean_pct"] - mean) > 0.1:   # нэгтгэл буруу
        add("FAIL", chk, f"goods_fc_summary.mean_pct={S['mean_pct']} ≠ {len(V)} барааны (шатахуунгүй) энгийн дундаж {mean:.2f}% (±0.1)")   # FAIL
    base = f"{len(V)} барааны (шатахуунгүй) таамгийн дундаж {mean:.1f}% ↔ ХҮИ таамаг {cpi:g}% (зөрүү {gap:+.1f} пп)"   # тайлангийн мөр
    if abs(gap) <= FC_GAP_PP:                                                  # зөрүү бага
        add("PASS", chk, f"{base} ≤ {FC_GAP_PP:g} пп — тайлбар шаардлагагүй"); return   # PASS
    T = ((store.get("spk") or {}).get("prices") or {}).get("txt") or (store.get("text") or {}).get("prices") or ""   # Үнэ табын текст
    if not T:                                                                  # текст алга
        add("WARN", chk, f"{base} > {FC_GAP_PP:g} пп, Үнэ табын текст уншигдсангүй — тайлбарыг шалгаж чадсангүй"); return   # WARN
    want_m = S.get("mean_pct", mean) if S else mean                            # хуудсанд харагдах ёстой дундаж
    want_c = S.get("cpi_fc_pct", cpi) if S else cpi                            # хуудсанд харагдах ёстой ХҮИ таамаг
    has = lambda seg, v: any(abs(float(n.replace(",", ".").replace("−", "-")) - v) <= 0.051 for n in FCG_NUM_RE.findall(seg))   # сегментэд v тоо байгаа эсэх
    segs = [T[i:i + 400] for i in [m.start() for m in re.finditer("⚠", T)]]    # ⚠-ээс эхэлсэн 400 тэмдэгт
    hit = next((s for s in segs if has(s, round(want_m, 1)) and has(s, float(want_c))), None)   # хоёр тоог дурдсан ⚠
    if hit:                                                                    # тайлбар байна
        add("PASS", chk, f"{base} > {FC_GAP_PP:g} пп — Үнэ табд ⚠ тайлбар хоёр тоотой: «{re.sub(chr(10), ' ', hit[:90])}…»")   # PASS
    else:                                                                      # тайлбар алга
        add("WARN", chk, f"{base} > {FC_GAP_PP:g} пп — Үнэ табд {want_m:.1f}% ба {want_c:g}%-ийг дурдсан ⚠ тайлбар алга ({len(segs)} ⚠; goods_fc_summary {'байна' if S else 'алга'}) — яагаад зөрүүтэйг тайлбарлах")   # WARN


# ---------- 63–67. Мөчлөг 35-ын уншигчийн олдвор (R35-1, R35-2, R35-3, R35-4, R35-7) ----------
R35_PANE_JS = r"""()=>{const P=document.getElementById('pane-state');if(!P)return null;   // Төр таб
  P.querySelectorAll('details').forEach(d=>d.open=true);                       // бүх «Нээх ▼»-г нээнэ
  const s=document.getElementById('st-subs');                                  // «💰 Татаас: хэнд, хэд вэ?» хэсэг
  return {pane:P.innerText||'', subs:s?s.innerText:null}}"""                  # pane-ийн харагдах текст, татаасын хэсэг


async def worker_r35(browser, tabs, store):                                    # 63 + 64 + 67: Төр таб (анхдагч он ба «2027 ✓»)
    """63/64/67. pane-state-ийг нээж бүх details-ийг нээгээд татаасын хэсгийг (store['r35sub']) уншина; «2027» оныг сонгоод pane-ийн текстийг store['r35y27']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "state"), None)                   # state табын бүлэг
        if not await goto_tab(page, "state", g):                               # таб нээгдсэнгүй
            store["r35_err"] = "pane-state нээгдсэнгүй"; return                # дараа нь WARN
        r = await asyncio.wait_for(page.evaluate(R35_PANE_JS), 5)              # анхдагч оны текст
        store["r35sub"] = (r or {}).get("subs")                                # татаасын хэсгийн текст
        ok = await page.evaluate("""()=>{const b=[...document.querySelectorAll('#pane-state button')].find(e=>/^2027/.test((e.innerText||'').trim()));
            if(!b)return false; b.click(); return true}""")                   # «2027 ✓» товч дарна
        if not ok:                                                             # товч алга
            store["r35_err"] = "«2027» оны товч олдсонгүй"; return             # дараа нь WARN
        await page.wait_for_timeout(500)                                       # зурагдахыг хүлээнэ
        r = await asyncio.wait_for(page.evaluate(R35_PANE_JS), 5)              # 2027 оны текст
        store["r35y27"] = ((r or {}).get("pane") or "").replace("\u00a0", " ")   # зайг жигдэлж хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["r35_err"] = f"{type(e).__name__}: {str(e)[:100]}"               # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


FUND0_RE = re.compile(r"(?<![\d.,])0[.,]0\s*тэрбум\s*₮")                       # яг «0.0 тэрбум ₮» («10.0»-г тооцохгүй)
FUND_CTX_RE = re.compile(r"сан(?:гууд|д|\s+руу|г)", re.I)                     # ойролцоо «сангууд/санд/сан руу» үг
FUNDINC_RE = re.compile(r"Нийт орлого \(сангууд орно\)\s*\n?\s*(\d+[.,]\d+)\s*их наяд[^\n]*\n?[^\n]*?тэнцвэржүүлсэн\)\s*(\d+[.,]\d+)")   # «Нийт орлого (сангууд орно) X» ба «тэнцвэржүүлсэн) Y»


def fund27_check(store):                                                       # 63-р шалгалт
    """63. Төр таб «2027 ✓»: сан руу орох дүнг «0.0 тэрбум ₮» гэж харуулбал WARN; «Нийт орлого (сангууд орно)» = «тэнцвэржүүлсэн» бол WARN (R35-2)."""
    chk = "63.fund27"                                                          # шалгалтын нэр
    T = store.get("r35y27")                                                    # 2027 оны текст
    if not T:                                                                  # уншигдсангүй
        add("WARN", chk, f"Төр табын 2027 оны текст уншигдсангүй ({store.get('r35_err') or 'хоосон'}) — R35-2-ыг шалгаж чадсангүй"); return   # WARN
    hits = [m for m in FUND0_RE.finditer(T) if FUND_CTX_RE.search(T[max(0, m.start() - 120):m.end() + 120])]   # «сан»-тай ойр «0.0 тэрбум ₮»
    n = 0                                                                      # WARN-ийн тоо
    for m in hits[:3]:                                                         # ихдээ 3-ыг харуулна
        add("WARN", chk, f"2027: сангуудад орох дүн «0.0 тэрбум ₮» гэж харагдана — «{re.sub(r'\s+', ' ', T[max(0, m.start() - 70):m.end() + 50])}» — мэдэгдэхгүй бол «⚠ тусад нь тооцоогүй» гэж бичих (R35-2)"); n += 1   # WARN
    f = FUNDINC_RE.search(T)                                                   # «сангууд орно» ↔ «тэнцвэржүүлсэн»
    if f and abs(r30f(f.group(1)) - r30f(f.group(2))) < 0.005:                 # хоёр тоо ижил
        add("WARN", chk, f"2027: «Нийт орлого (сангууд орно)» {f.group(1)} = «тэнцвэржүүлсэн» {f.group(2)} их наяд ₮ — сан руу орох дүн тооцоогүй тул нэрийг «Орлого (тэнцвэржүүлсэн)» болгох (R35-2)"); n += 1   # WARN
    if not n:                                                                  # асуудал алга
        add("PASS", chk, "2027: сан руу орох дүнд «0.0 тэрбум ₮» алга" + (f", «сангууд орно» {f.group(1)} ≠ «тэнцвэржүүлсэн» {f.group(2)}" if f else ""))   # PASS


SUBS_UN_RE = re.compile(r"нэрлээгүй|нэрлэгдээгүй|задлаагүй")                   # «хүлээн авагчаар нэрлээгүй» үг
SUBS_YR_RE = re.compile(r"Улсын төсвийн татаас\s*(\d{4})")                     # харагдаж буй он


def subsidy_un_check(store):                                                   # 64-р шалгалт
    """64. Татаас (Төр таб): «X тэрбум ₮ … нэрлээгүй» гарчигт хувийн хэвшлийн нэрлээгүй дүн, төрийн ангиллын илүүдэл ба цэвэр зөрүү 3-уулаа харагдах (WARN); өгөгдөлд нэрлэсэн мөр + нэрлээгүй = нийт (FAIL) (R35-3)."""
    chk = "64.subsidy"                                                         # шалгалтын нэр
    try:
        S = json.load(open(os.path.join(DATA_DIR, "subsidy_recipients.json"), encoding="utf-8"))   # татаасын өгөгдөл
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"subsidy_recipients.json уншиж чадсангүй: {type(e).__name__}"); return   # WARN
    Y = S.get("years") or {}                                                   # он → өгөгдөл
    ok_y = []                                                                  # тулгалт таарсан онууд
    for yr, d in sorted(Y.items()):                                            # он бүр
        it, tot, us, up = d.get("items") or [], d.get("total"), d.get("unitemized_state"), d.get("unitemized_private")   # мөрүүд, нийт, нэрлээгүй
        if not it or not isinstance(tot, (int, float)) or not isinstance(us, (int, float)) or not isinstance(up, (int, float)):   # шаардлагатай талбар алга
            continue                                                           # алгасна
        sN = sum(i.get("v") or 0 for i in it if i.get("type") in ("state", "fund"))   # төрийн өмчит + НДС мөрүүд
        pN = sum(i.get("v") or 0 for i in it if i.get("type") == "private")    # хувийн хэвшлийн мөрүүд
        gap = sN + pN + us + up - tot                                          # нэрлэсэн + нэрлээгүй − нийт
        if abs(gap) > 0.2:                                                     # 0.2 тэрбумаас их зөрсөн → өгөгдөл зөрчилтэй
            add("FAIL", chk, f"{yr}: нэрлэсэн мөр {sN:,.1f} + {pN:,.1f} + нэрлээгүй ({us:+.1f}) + ({up:+.1f}) = {sN + pN + us + up:,.1f} ≠ нийт {tot:,.1f} (зөрүү {gap:+.1f}) — subsidy_recipients.json")   # FAIL
        else:                                                                  # таарсан
            ok_y.append(yr)                                                    # бүртгэнэ
    T = store.get("r35sub")                                                    # татаасын хэсгийн харагдах текст
    if not T:                                                                  # уншигдсангүй
        add("WARN", chk, f"«💰 Татаас: хэнд, хэд вэ?» хэсэг уншигдсангүй ({store.get('r35_err') or '#st-subs алга'}); өгөгдлийн тулгалт {len(ok_y)} он таарсан"); return   # WARN
    m = SUBS_YR_RE.search(T)                                                   # харагдаж буй он
    yr = m.group(1) if m else None                                             # он
    d = Y.get(yr) or {}                                                        # тухайн оны өгөгдөл
    us, up, tot = d.get("unitemized_state"), d.get("unitemized_private"), d.get("total")   # нэрлээгүй хэсгүүд, нийт
    if not (isinstance(us, (int, float)) and isinstance(up, (int, float)) and us < -0.05 and up > 0.05):   # хасах/нэмэх хоёулаа биш → 3 тоо шаардлагагүй
        add("PASS", chk, f"Татаас {yr}: нэрлээгүй хэсэг нэг чиглэлтэй (төр {us}, хувь {up}) — гарчгийн 3 тооны шаардлагагүй; өгөгдлийн тулгалт {len(ok_y)} он таарсан"); return   # PASS
    fm = lambda v: f"{abs(v):,.1f}"                                            # «1,618.3» хэлбэр
    net = round(up + us, 1)                                                    # цэвэр нэрлээгүй (112.0 − 87.1 = 24.9)
    sN = sum(i.get("v") or 0 for i in d.get("items") or [] if i.get("type") in ("state", "fund"))   # төрийн нэрлэсэн мөрүүд
    pN = sum(i.get("v") or 0 for i in d.get("items") or [] if i.get("type") == "private")   # хувийн нэрлэсэн мөрүүд
    calc = f"{fm(sN)} + {fm(pN)} + {fm(net)} = {fm(sN + pN + net)} ≈ {fm(tot or 0)}"   # 1,618.3 + 183.0 + 24.9 ≈ 1,826.2
    heads = [x for x in re.finditer(re.escape(fm(up)), T) if SUBS_UN_RE.search(T[x.end():x.end() + 160])]   # «112.0 … нэрлээгүй» гарчиг
    if not heads:                                                              # гарчигт 112.0 нэрлээгүй гэж бичээгүй
        add("PASS", chk, f"Татаас {yr}: «{fm(up)} … нэрлээгүй» гарчиг алга (өөр хэлбэрээр бичсэн); өгөгдөл: {calc}"); return   # PASS
    h = heads[0].start()                                                       # эхний гарчгийн байрлал
    win = T[max(0, h - 200):h + 600]                                           # гарчгийн орчим (тайлбарын мөрүүдтэй)
    miss = [fm(v) for v in (us, net) if fm(v) not in win]                      # орчимд харагдаагүй тоо
    if miss:                                                                   # 87.1 эсвэл 24.9 тайлбаргүй
        add("WARN", chk, f"Татаас {yr}: гарчигт «{fm(up)} тэрбум ₮ … нэрлээгүй» гэсэн ч ойролцоо {' ба '.join(miss)} алга — «хувийн хэвшилд нэрлээгүй {fm(up)} − төрийн ангиллын илүүдэл {fm(us)} = цэвэр {fm(net)}» гэж тайлбарлах (R35-3); өгөгдөл: {calc}")   # WARN
    else:                                                                      # 3 тоо хамт
        add("PASS", chk, f"Татаас {yr}: гарчигт {fm(up)}, {fm(us)}, {fm(net)} хамт тайлбартай; өгөгдөл: {calc}")   # PASS


RW_SUB_RE = re.compile(r"цалингийн\s+өсөлт\s*[−-]\s*инфляц")                   # хасах хэлбэр (буруу ойлгогдоно)
RW_RATIO_RE = re.compile(r"÷\s*\(\s*1\s*\+\s*инфляц")                         # харьцааны хэлбэр «÷ (1 + инфляц)»
RW_ARITH_RE = re.compile(r"(\d[.,]\d{2,4})\s*÷\s*(\d[.,]\d{2,4})\s*[−-]\s*1\s*=\s*([−-]?\d+(?:[.,]\d+)?)\s*%")   # «1.118 ÷ 1.129 − 1 = −1.0%»


def realwage_check(store):                                                     # 65-р шалгалт
    """65. Хүн ам таб: «цалингийн өсөлт − инфляц» (хасах) томьёо гарвал WARN; «÷ (1 + инфляц)» байвал PASS; «a ÷ b − 1 = c%» арифметик буруу бол FAIL (R35-7)."""
    chk = "65.realwage"                                                        # шалгалтын нэр
    T = (store.get("text") or {}).get("pop") or ""                             # Хүн ам табын текст
    if not T:                                                                  # текст алга
        add("WARN", chk, "Хүн ам (pane-pop) табын текст уншигдсангүй — шалгаж чадсангүй"); return   # WARN
    for m in RW_ARITH_RE.finditer(T):                                          # харьцааны арифметик бүр
        a, b, c = r30f(m.group(1)), r30f(m.group(2)), r30f(m.group(3).replace("−", "-"))   # тоонууд
        if a and b and c is not None and abs((a / b - 1) * 100 - c) > 0.051 + 0.5 * 10 ** -len((m.group(3).split(".") + [""])[1]):   # бөөрөнхийллээс их зөрсөн
            add("FAIL", chk, f"«{m.group(0)}» буруу: {a} ÷ {b} − 1 = {(a / b - 1) * 100:.2f}%")   # FAIL
    s, r = RW_SUB_RE.search(T), RW_RATIO_RE.search(T)                          # хасах, харьцаа
    if s:                                                                      # хасах хэлбэр үлдсэн
        add("WARN", chk, f"Бодит цалингийн томьёо хасах хэлбэрээр: «{re.sub(r'\s+', ' ', T[max(0, s.start() - 30):s.end() + 30])}» — иргэн шууд хасаж өөр тоо гаргана; «(1 + цалингийн өсөлт) ÷ (1 + инфляц) − 1» болгох (R35-7)")   # WARN
    elif r:                                                                    # харьцааны хэлбэр
        add("PASS", chk, f"Бодит цалин харьцааны томьёотой: «{re.sub(r'\s+', ' ', T[max(0, r.start() - 50):r.end() + 30])}»")   # PASS
    else:                                                                      # аль нь ч алга
        add("WARN", chk, "Хүн ам табд бодит цалингийн томьёо («÷ (1 + инфляц)») олдсонгүй — тооцоо хаанаас гарсныг харуулах (R35-7)")   # WARN


BS_AMT_RE = re.compile(r"(?<![\d.,])(\d{1,4}(?:[.,]\d+)?)\s*сая\s*\$")         # «321.6 сая $»
BS_REM_RE = re.compile(r"(?:үлдэгдэл|үлдсэн)\s*$")                            # өмнө нь «үлдэгдэл» → үлдэгдэл (төлөлт биш)
BS_TOT_RE = re.compile(r"нийт\s*$")                                           # өмнө нь «нийт» → нийт төлөлт
BS_ACT_RE = re.compile(r"буцааж|төлсөн|төлөгдсөн|сольсон|солиод")              # төлөлт/буцаалтын өгүүлбэр
BS_NUM_KEYS = ("repaid", "bought_back", "repaid_total", "paid_amt")            # ирээдүйд нэмэгдэж болох тоон талбар


def bondsum_check():                                                           # 66-р шалгалт
    """66. data/bonds.json: үлдэгдэлтэй бонд бүрт гаргасан − буцааж авсан/төлсөн ≈ үлдэгдэл (±1 сая $), үлдэгдэл ≤ гаргасан — зөрвөл WARN, нэрсийг жагсаана (R35-4)."""
    chk = "66.bondsum"                                                         # шалгалтын нэр
    try:
        B = json.load(open(os.path.join(DATA_DIR, "bonds.json"), encoding="utf-8")).get("bonds") or []   # бондын жагсаалт
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"bonds.json уншиж чадсангүй: {type(e).__name__}"); return   # WARN
    bad, okn, skip = [], 0, 0                                                  # зөрүүтэй, таарсан, мэдээлэлгүй
    for b in B:                                                                # бонд бүр
        nm, amt, out = b.get("name") or "?", b.get("amount"), b.get("outstanding")   # нэр, гаргасан, үлдэгдэл
        if not isinstance(amt, (int, float)) or not isinstance(out, (int, float)):   # тоо алга
            skip += 1; continue                                                # алгасна
        if out > amt + 1:                                                      # үлдэгдэл гаргаснаас их
            ex = out - amt                                                     # нэмэлт гаргалтын хэмжээ
            note = f"{b.get('note') or ''} {b.get('paid') or ''}"              # тайлбар
            if not any(abs(r30f(x) - ex) <= 1 for x in re.findall(r"\d+(?:\.\d+)?", note) if r30f(x) is not None):   # нэмэлтийн тоогоор тайлбарлаагүй
                bad.append(f"«{nm}» үлдэгдэл {out:g} > гаргасан {amt:g} (+{ex:.1f} тайлбаргүй)")   # зөрүү
                continue                                                       # дараагийн бонд
        rp = next((b[k] for k in BS_NUM_KEYS if isinstance(b.get(k), (int, float))), None)   # тоон төлөлтийн талбар
        how = "тоон талбар"                                                    # эх
        if rp is None and out > 0:                                             # текстээс задлана (үлдэгдэлтэй бонд)
            sent = [x for x in re.split(r"(?<=[.;])\s+", f"{b.get('paid') or ''} {b.get('note') or ''}") if BS_ACT_RE.search(x)]   # төлөлтийн өгүүлбэрүүд
            ind, tot = [], []                                                  # тус бүрийн, нийт дүн
            for x in sent:                                                     # өгүүлбэр бүр
                for m in BS_AMT_RE.finditer(x):                                # «N сая $» бүр
                    pre, post = x[max(0, m.start() - 20):m.start()], x[m.end():m.end() + 12]   # өмнөх, дараах үг
                    if BS_REM_RE.search(pre) or "нэмэлт" in post:              # үлдэгдэл эсвэл нэмэлт гаргалт
                        continue                                               # төлөлт биш
                    (tot if BS_TOT_RE.search(pre) else ind).append(r30f(m.group(1)))   # нийт эсвэл тус бүр
            if tot or ind:                                                     # төлөлт олдсон
                rp = max(tot) if tot else sum(ind)                             # «нийт» байвал түүнийг, үгүй бол нийлбэр
                how = (f"«нийт {max(tot):g}»" if tot else " + ".join(f"{v:g}" for v in ind))   # хаанаас
        if rp is None:                                                         # төлөлтийн дүн мэдэгдэхгүй
            skip += 1; continue                                                # алгасна
        if abs(amt - rp - out) > 1:                                            # 1 сая $-оос их зөрсөн
            bad.append(f"«{nm}» {amt:g} − {rp:g} ({how}) = {amt - rp:.1f} ≠ үлдэгдэл {out:g}")   # зөрүү
        else:                                                                  # таарсан
            okn += 1                                                           # тоолно
    if bad:                                                                    # зөрүүтэй бонд байна
        add("WARN", chk, f"{len(bad)} бонд гаргасан − төлсөн ≠ үлдэгдэл: " + "; ".join(bad[:6]) + f" (таарсан {okn}, мэдээлэлгүй {skip}) — R35-4")   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"{okn} бонд гаргасан − төлсөн = үлдэгдэл (±1 сая $), үлдэгдэл ≤ гаргасан; мэдээлэлгүй {skip}")   # PASS


DF27_AT_RE = re.compile(r"тулсан")                                             # «хязгаарт тулсан»
DF27_OVER_RE = re.compile(r"хязгаар[^\n]{0,40}(?:давж|давна|давсан|хэтэрнэ|хэтэрсэн|хэтэрч)")   # «хязгаараас … давж/хэтэрнэ»


def deficit27_check(store):                                                    # 67-р шалгалт
    """67. Төр таб «2027 ✓»: нэг газар «тулсан», нөгөө газар «давж/хэтэрнэ» гэвэл мөр бүр ДНБ-ий суурийг (Засгийн газрын / сайтын ДНБ) нэрлэх ёстой — нэрлээгүй мөр бол WARN (R35-1)."""
    chk = "67.deficit27"                                                       # шалгалтын нэр
    T = store.get("r35y27")                                                    # 2027 оны текст
    if not T:                                                                  # уншигдсангүй
        add("WARN", chk, f"Төр табын 2027 оны текст уншигдсангүй ({store.get('r35_err') or 'хоосон'}) — R35-1-ийг шалгаж чадсангүй"); return   # WARN
    L = [x.strip() for x in T.split("\n") if x.strip()]                        # мөрүүд
    at = [x for x in L if DF27_AT_RE.search(x)]                                # «тулсан» мөрүүд
    ov = [x for x in L if DF27_OVER_RE.search(x)]                              # «давж» мөрүүд
    if not at or not ov:                                                       # хоёулаа биш → зөрчилгүй
        add("PASS", chk, f"2027: «тулсан» {len(at)}, «давж/хэтэрнэ» {len(ov)} мөр — зөрчилтэй хариулт алга"); return   # PASS
    nob = [x for x in dict.fromkeys(at + ov) if "ДНБ" not in x]                # ДНБ-ий суурь нэрлээгүй мөр
    if nob:                                                                    # тайлбаргүй мөр
        add("WARN", chk, f"2027: «тулсан» ({len(at)}) ба «давж/хэтэрнэ» ({len(ov)}) зэрэг гарсан; ДНБ-ий суурь нэрлээгүй: " + " | ".join(f"«{x[:70]}»" for x in nob[:3]) + " — «Засгийн газрын ДНБ-ээр 2.0% (тулсан); сайтын ДНБ-ээр 2.1% (давна)» гэж бичих (R35-1)")   # WARN
    else:                                                                      # бүгд суурьтай
        add("PASS", chk, f"2027: «тулсан» ({len(at)}) ба «давж» ({len(ov)}) мөр бүр ДНБ-ий суурийг нэрлэсэн")   # PASS


# ---------- 68–71. Мөчлөг 36-гийн уншигчийн олдвор (R36-1, R36-2, R36-5) ----------
def r36_load():                                                                # analysis.json-ийг нэг удаа уншина
    """analysis.json-ийг уншиж dict буцаана; уншиж чадахгүй бол (None, алдааны нэр)."""
    try:
        return json.load(open(ANALYSIS_JSON, encoding="utf-8")), None          # өгөгдөл, алдаагүй
    except Exception as e:                                                     # уншиж чадсангүй
        return None, type(e).__name__                                          # алдааны нэр


MBBAND_RE = re.compile(r"Монголбанк[^\n]{0,160}?(\d+[.,]\d)\s*%?\s*\((\d+[.,]\d)\s*[–-]\s*(\d+[.,]\d)\)")   # «Монголбанкны … 7.0% (5.6–8.4)»


def inflmb_check(store):                                                       # 68-р шалгалт
    """68. analysis.json inflation.vs_mb: gap_pp = round(site − mb_hi, 1) (site > mb_hi үед, үгүй бол null), gap_pp байвал why хоосон биш (FAIL); Зөвлөмжийн таамаг Монголбанкны дээд хязгаараас дээш бол «хүрээнээс» тайлбар харагдах (WARN) (R36-1)."""
    chk = "68.inflmb"                                                          # шалгалтын нэр
    A, err = r36_load()                                                        # analysis.json
    if A is None:                                                              # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {err}"); return            # WARN
    I = A.get("inflation") or {}                                               # инфляцын хэсэг
    V = I.get("vs_mb")                                                         # Монголбанктай харьцуулалт
    bad, warns, info = [], [], []                                              # FAIL, WARN, PASS-ийн тайлбар
    site, hi = None, None                                                      # сайтын таамаг, Монголбанкны дээд хязгаар
    if not isinstance(V, dict):                                                # талбар алга
        warns.append("analysis.json inflation.vs_mb алга — сайтын таамгийг Монголбанкны хүрээтэй харьцуулсан өгөгдөл байхгүй")   # WARN
    else:                                                                      # талбар байна
        site, hi, gap = V.get("site"), V.get("mb_hi"), V.get("gap_pp")         # сайт, дээд хязгаар, зөрүү
        if not isinstance(site, (int, float)) or not isinstance(hi, (int, float)):   # тоо дутуу
            warns.append(f"vs_mb.site={site!r} / mb_hi={hi!r} тоо биш")        # WARN
        else:                                                                  # тоо бүрэн
            want = round(site - hi, 1) if site > hi else None                  # хүлээгдэх зөрүү
            if (want is None) != (gap is None) or (want is not None and (not isinstance(gap, (int, float)) or abs(gap - want) > 0.051)):   # зөрүү таарахгүй
                bad.append(f"vs_mb.gap_pp={gap!r} ≠ {'round(' + f'{site:g} − {hi:g}' + ', 1) = ' + f'{want:g}' if want is not None else 'null (site ≤ mb_hi)'}")   # FAIL
            else:                                                              # таарсан
                info.append(f"gap_pp={gap!r} (site {site:g}, mb_hi {hi:g})")   # тайлбар
            if gap is not None and not str(V.get("why") or "").strip():        # зөрүүтэй ч шалтгаангүй
                bad.append(f"vs_mb.gap_pp={gap!r} байхад «why» хоосон")         # FAIL
    T = (store.get("exr") or {}).get("adv")                                    # Зөвлөмж табын текст (58-аас)
    if not T:                                                                  # текст алга
        warns.append("Зөвлөмж табын текст уншигдсангүй — «хүрээнээс» тайлбарыг шалгаж чадсангүй")   # WARN
    else:                                                                      # текст байна
        m = MBBAND_RE.search(T)                                                # Монголбанкны хүрээ хуудсанд
        if hi is None and m:                                                   # өгөгдөлд алга бол хуудаснаас
            hi = r30f(m.group(3))                                              # дээд хязгаар
        if site is None:                                                       # өгөгдөлд алга бол
            site = I.get("fc") if isinstance(I.get("fc"), (int, float)) else None   # inflation.fc
        if site is None or hi is None:                                         # харьцуулах тоо алга
            warns.append("сайтын таамаг эсвэл Монголбанкны дээд хязгаар олдсонгүй — хуудсыг шалгаж чадсангүй")   # WARN
        elif site > hi and "хүрээнээс" not in T:                               # дээш гарсан ч тайлбаргүй
            warns.append(f"Зөвлөмж: сайтын таамаг {site:g}% > Монголбанкны дээд хязгаар {hi:g}% (+{site - hi:.1f} пп) боловч «хүрээнээс … дээгүүр: шалтгаан» тайлбар харагдахгүй (R36-1)")   # WARN
        else:                                                                  # OK
            info.append(f"хуудас: {site:g}% vs дээд {hi:g}%" + (" — «хүрээнээс» тайлбартай" if site > hi else " — хүрээнд"))   # тайлбар
    for b in bad:                                                              # зөрчил бүр
        add("FAIL", chk, b + " (R36-1)")                                       # FAIL
    for w in warns:                                                            # анхааруулга бүр
        add("WARN", chk, w)                                                    # WARN
    if not bad and not warns:                                                  # бүгд OK
        add("PASS", chk, "; ".join(info))                                      # PASS


def policyprob_check():                                                        # 69-р шалгалт
    """69. analysis.json policy: хувилбаруудын магадлал нийлбэр 100 (±0.5) — үгүй бол FAIL; base + Σ p×Δ = харуулсан хүлээгдэх хүү (±0.05) — үгүй бол FAIL; талбар алга бол WARN (R36-2)."""
    chk = "69.policyprob"                                                      # шалгалтын нэр
    A, err = r36_load()                                                        # analysis.json
    if A is None:                                                              # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {err}"); return            # WARN
    P = A.get("policy") or {}                                                  # бодлогын хүүгийн хэсэг
    E = P.get("exp_parts") or {}                                               # хүлээгдэх хүүгийн задаргаа
    S = E.get("scen") or []                                                    # хувилбарууд
    if not S:                                                                  # задаргаа алга → хуучин талбараас
        S = [{"label": k, "p": P.get("p_" + k), "delta_pp": d} for k, d in (("up", P.get("avg_up")), ("hold", 0.0), ("down", -(P.get("avg_down") or 0) if P.get("avg_down") is not None else None))]   # p_up/p_hold/p_down
    ps = [s.get("p") for s in S]                                               # магадлалууд
    if not S or any(not isinstance(p, (int, float)) for p in ps):              # магадлал дутуу
        add("WARN", chk, f"policy хувилбаруудын магадлал дутуу: {ps}"); return   # WARN
    bad, msg = [], []                                                          # FAIL, тайлбар
    tot = sum(ps)                                                              # нийлбэр
    if abs(tot - 100) > 0.5:                                                   # 100 биш
        bad.append(f"магадлалын нийлбэр {' + '.join(f'{p:g}' for p in ps)} = {tot:g} ≠ 100")   # FAIL
    msg.append(f"Σp = {tot:g}")                                                # тайлбар
    base = E.get("base", P.get("current"))                                     # суурь хүү
    ds = [s.get("delta_pp") for s in S]                                        # өөрчлөлтүүд
    if not isinstance(base, (int, float)) or any(not isinstance(d, (int, float)) for d in ds):   # тоо дутуу
        add("WARN", chk, f"policy суурь хүү / delta_pp дутуу (base={base!r}, Δ={ds}) — томьёог шалгаж чадсангүй")   # WARN
    else:                                                                      # тоо бүрэн
        ev = base + sum(p / 100 * d for p, d in zip(ps, ds))                   # хүлээгдэх утга
        shown = {"exp": P.get("exp"), "exp_parts.result": E.get("result")}     # харуулсан утгууд
        fm = re.search(r"=\s*(\d+(?:\.\d+)?)\s*%\s*$", str(P.get("exp_formula") or ""))   # томьёоны «= 13.49%»
        if fm:                                                                 # томьёонд үр дүн бий
            shown["exp_formula"] = float(fm.group(1))                          # нэмнэ
        for k, v in shown.items():                                             # харуулсан утга бүр
            if isinstance(v, (int, float)) and abs(v - ev) > 0.05:             # 0.05-аас их зөрсөн
                bad.append(f"{k} = {v:g} ≠ {base:g} + Σ p×Δ = {ev:.3f}")       # FAIL
        for s in S:                                                            # хувилбарын хүү = суурь + Δ
            r = s.get("rate")                                                  # хувилбарын хүү
            if isinstance(r, (int, float)) and abs(r - (base + s["delta_pp"])) > 0.05:   # зөрсөн
                bad.append(f"{s.get('label')}: rate {r:g} ≠ {base:g} + {s['delta_pp']:g}")   # FAIL
        msg.append(f"{base:g} + Σ p×Δ = {ev:.3f} ≈ exp {P.get('exp')!r}")      # тайлбар
    for b in bad:                                                              # зөрчил бүр
        add("FAIL", chk, b + " (R36-2)")                                       # FAIL
    if not bad:                                                                # OK
        add("PASS", chk, "; ".join(msg))                                       # PASS


ADVM_RE = re.compile(r"(\d{1,2})-р\s+сар")                                    # «6-р сард», «2-р сар–3-р сард»
ADVM_LOW_RE = re.compile(r"([А-ЯӨҮЁа-яөүё]+(?:\s+[а-яөүё]+)?)\s+(\d{1,2})-р\s+сард\s+(?:хамгийн\s+)?хямд")   # «Гурил 6-р сард хамгийн хямд»
ADVM_SELL_RE = re.compile(r"борлуул|зарах|\bзар\b|үнэтэй\s+үед")              # зарах зөвлөмж (хямд сар биш, алгасна)


def advm_groups(txt, G):                                                       # текстэд дурдсан барааг бүлгээр олно
    """txt-д дурдсан барааг {бүлэг: [(нэр, low)]} болгож буцаана: эхний үгээр («гурил» → 1, 2-р зэрэг); тодорхой мах дурдаагүй ч «мах» гэвэл бүх мах нэг бүлэг."""
    t = txt.lower()                                                            # жижиг үсэг
    out, meat = {}, []                                                         # бүлгүүд, махны бүх төрөл
    for g in G:                                                                # бараа бүр
        low = (g.get("season") or {}).get("low")                               # хамгийн хямд сар
        nm = str(g.get("name") or "")                                          # нэр
        if not isinstance(low, int) or not nm:                                 # улирлын өгөгдөлгүй
            continue                                                           # алгасна
        stem = re.split(r"[\s,(]", nm.lower())[0]                              # эхний үг («гурил», «хонины»)
        if " мах" in nm.lower():                                               # махны төрөл
            meat.append((nm, low))                                             # ерөнхий бүлэгт
        if len(stem) >= 4 and stem[:5] in t:                                   # нэр дурдагдсан
            out.setdefault(stem, []).append((nm, low))                         # бүлэгт нэмнэ
    if "мах" in t and not any(" мах" in n.lower() for L in out.values() for n, _ in L):   # зөвхөн ерөнхий «мах»
        out["мах (бүх төрөл)"] = meat                                          # аль нэг мах таарвал OK
    return out                                                                 # бүлгүүд


def advmonth_check():                                                          # 70-р шалгалт
    """70. analysis.json advice: «N-р сард» худалдан авах зөвлөмжийн сар = тухайн барааны goods[*].season.low (хамгийн хямд сар); «X N-р сард хамгийн хямд» өгүүлбэр ч мөн — зөрвөл WARN, жагсаана (R36-5)."""
    chk = "70.advmonth"                                                        # шалгалтын нэр
    A, err = r36_load()                                                        # analysis.json
    if A is None:                                                              # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {err}"); return            # WARN
    G = A.get("goods") or []                                                   # бараа (season.low)
    ADV = A.get("advice") or []                                                # зөвлөмжийн бүлгүүд
    if not G or not ADV:                                                       # өгөгдөл алга
        add("WARN", chk, "analysis.json goods / advice алга — шалгаж чадсангүй"); return   # WARN
    bad, n = [], 0                                                             # зөрүү, шалгасан тоо
    def test(lbl, txt, ms):                                                    # нэг текстийг шалгана
        nonlocal n                                                             # тоолуур
        for stem, L in advm_groups(txt, G).items():                            # дурдсан бүлэг бүр
            n += 1                                                             # тоолно
            if not any(low in ms for _, low in L):                             # аль ч төрөл таарахгүй
                bad.append(f"{lbl} — {stem}: хамгийн хямд " + "/".join(sorted({f"{low}-р сар" for _, low in L})) + f" ≠ {'/'.join(map(str, sorted(ms)))}-р сар")   # зөрүү
    for grp in ADV:                                                            # бүлэг бүр
        for it in grp.get("items") or []:                                      # зөвлөмж бүр
            do = str(it.get("do") or "")                                       # «юу хийх» текст
            ms = {int(x) for x in ADVM_RE.findall(do)}                         # дурдсан сарууд
            if ms and not ADVM_SELL_RE.search(do):                             # сартай, худалдан авах зөвлөмж
                test(f"[{grp.get('name')}] «{do[:60]}»", do, ms)               # шалгана
            for m in ADVM_LOW_RE.finditer(str(it.get("why") or "")):           # «X N-р сард хамгийн хямд»
                test(f"[{grp.get('name')}] тайлбар «{m.group(0)}»", m.group(1), {int(m.group(2))})   # шалгана
    bad = list(dict.fromkeys(bad))                                             # давхардлыг арилгана
    if bad:                                                                    # зөрүү байна
        add("WARN", chk, f"{len(bad)} зөвлөмжийн сар улирлын хүснэгттэй зөрнө: " + "; ".join(bad[:6]) + " (R36-5)")   # WARN
    elif not n:                                                                # шалгах зүйл олдсонгүй
        add("WARN", chk, "«N-р сард» + барааны нэртэй зөвлөмж олдсонгүй — текст өөрчлөгдсөн эсэхийг шалга")   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"{n} бараа–сарын хослол улирлын хамгийн хямд сартай таарсан")   # PASS


FXTH_RE = re.compile(r"[Хх]анш\s+(\d{1,2}[,\s]?\d{3}(?:\.\d+)?)\s*₮\s*давмагц")   # «Ханш 3,650₮ давмагц»


def fxthresh_check():                                                          # 71-р шалгалт
    """71. analysis.json advice: «Ханш X₮ давмагц» босго ≥ fx_spot.usd × 1.01 байх — бага бол WARN (бараг одоо гэсэн үг) (R36-5)."""
    chk = "71.fxthresh"                                                        # шалгалтын нэр
    A, err = r36_load()                                                        # analysis.json
    if A is None:                                                              # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {err}"); return            # WARN
    spot = (A.get("fx_spot") or {}).get("usd")                                 # өнөөдрийн ханш
    if not isinstance(spot, (int, float)):                                     # ханш алга
        add("WARN", chk, "analysis.json fx_spot.usd алга — шалгаж чадсангүй"); return   # WARN
    txt = json.dumps({"a": A.get("advice"), "t": A.get("advice_top")}, ensure_ascii=False)   # зөвлөмжийн бүх текст
    th = [float(re.sub(r"[,\s]", "", x)) for x in FXTH_RE.findall(txt)]        # босгууд
    if not th:                                                                 # босго алга
        add("PASS", chk, "«Ханш X₮ давмагц» босго зөвлөмжид алга — шалгах зүйлгүй"); return   # PASS
    low = sorted({x for x in th if x < spot * 1.01})                           # 1%-иас бага зайтай босго
    if low:                                                                    # ойрхон босго
        add("WARN", chk, "«Ханш X₮ давмагц» босго өнөөдрийн ханшид хэт ойр: " + ", ".join(f"{x:,.0f}₮ (+{(x / spot - 1) * 100:.1f}%)" for x in low) + f" — одоо {spot:,.2f}₮; ≥ +1% ({spot * 1.01:,.0f}₮) болгох эсвэл «одоо» гэж бичих (R36-5)")   # WARN
    else:                                                                      # бүгд хангалттай зайтай
        add("PASS", chk, ", ".join(f"{x:,.0f}₮ (+{(x / spot - 1) * 100:.1f}%)" for x in sorted(set(th))) + f" ≥ одоогийн {spot:,.2f}₮ × 1.01")   # PASS


NEWS_MAX_AGE_H = 6                                                             # 72: мэдээ шинэчлэгдсэн байх дээд хугацаа (цаг)
EMBASSY_RE = re.compile(r"[Ээ]лчин\s+сайдын\s+яам")                            # 72: «Элчин сайдын яам»
MN_EMBASSY_RE = re.compile(r"Монгол\s+Улсын\s+[^.\n]{0,40}?[Ээ]лчин|Монголын\s+[Ээ]лчин")   # 72: Монгол Улсын элчин сайдын яам (албан, OK)


def news_age_h(s):                                                             # 72: ISO огнооноос хэдэн цаг өнгөрсөн
    """«2026-12-29T15:24+08:00» → одооноос хойш өнгөрсөн цаг (float); уншиж чадахгүй бол None."""
    from datetime import datetime, timezone, timedelta                         # огноо, цагийн бүс
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))              # ISO уншина
    except Exception:                                                          # формат буруу
        return None                                                            # мэдэгдэхгүй
    if d.tzinfo is None:                                                       # цагийн бүсгүй бол
        d = d.replace(tzinfo=timezone(timedelta(hours=8)))                     # Улаанбаатарын цаг гэж үзнэ
    return (datetime.now(timezone.utc) - d).total_seconds() / 3600             # өнгөрсөн цаг


def media_doms(N=None):                                                         # 72 + 10: хэвлэлийн (албан бус) домэйнууд
    """news.json-ийн media_sources[].dom + media: true мэдээний dom (жижиг үсгээр); уншиж чадахгүй бол MEDIA_DOM_FALLBACK."""
    if N is None:                                                              # dict өгөөгүй бол файлаас уншина
        try:
            N = json.load(open(os.path.join(DATA_DIR, "news.json"), encoding="utf-8"))   # мэдээний файл
        except Exception:                                                      # уншигдсангүй
            N = {}                                                             # хоосон гэж үзнэ
    if not isinstance(N, dict):                                                # буруу хэлбэр
        N = {}                                                                 # хоосон
    MS = N.get("media_sources") if isinstance(N.get("media_sources"), list) else []   # хэвлэлийн эхүүд
    D = {str(s.get("dom") or "").lower().strip() for s in MS if isinstance(s, dict)}   # тэдгээрийн домэйн
    D |= {str(i.get("dom") or "").lower().strip() for i in (N.get("items") or []) if isinstance(i, dict) and i.get("media") is True}   # media мэдээний домэйн
    D |= {d.lower() for d in MEDIA_DOM_FALLBACK}                               # нөөц домэйн (тогтмол)
    return {re.sub(r"^www\.", "", d) for d in D if d}                         # «www.»-г хасаад хоосныг хаяна


def dom_in(host, doms):                                                        # 72: хост нь жагсаалтын домэйн (эсвэл дэд домэйн) мөн эсэх
    h = re.sub(r"^www\.", "", str(host or "").lower())                        # «www.»-г хасна
    return any(h == d or h.endswith("." + d) for d in doms)                     # яг таарах эсвэл дэд домэйн


NEWS_ALT_DOMS = {"cabinet.gov.mn": {"mongolia.gov.mn", "cabinet.gov.mn"}}   # 72: Засгийн газрын эхийн нэмэлт албан домэйн (news_fetch.py HTML_LISTS / allowed_doms-той адил)
NEWS_CARRIERS = {"news.google.com"}                                            # 72: мэдээг дамжуулагч (холбоос нь энд байж болно, харин dom нь албан/хэвлэл байх ёстой)
NEWS_DOM_JS = r"""()=>{                                                        // 72: мэдээний таб + нүүрийн картын холбоосыг бүсээр нь
  const host=document.getElementById('pane-news'), home=document.getElementById('home-news');   // мэдээний таб, нүүрийн карт
  const low=e=>(e.textContent||'').toLowerCase();                              // жижиг үсэгтэй текст
  const hd=host?[...host.querySelectorAll('h1,h2,h3,h4,h5,summary,legend,b,strong')].find(e=>low(e).includes('албан бус')&&low(e).includes('bloomberg')):null;   // хэвлэлийн хэсгийн гарчиг
  const sec=[];                                                                // хэвлэлийн хэсгийн элементүүд
  if(hd){const box=hd.closest('details,section,fieldset,aside');               // гарчгийг агуулсан хайрцаг
    if(box&&box!==host&&host.contains(box)) sec.push(box);                     // хайрцаг байвал түүнийг бүхэлд нь
    else {sec.push(hd); for(let n=hd.nextElementSibling;n&&!/^H[1-4]$/.test(n.tagName)&&n.tagName!=='DETAILS';n=n.nextElementSibling) sec.push(n);}}   // үгүй бол дараагийн гарчиг хүртэлх ах дүүс
  const zone=a=>home&&home.contains(a)?'home':sec.some(s=>s.contains(a))?'media':'official';   // холбоосын бүс
  const A=[...(host?host.querySelectorAll('a[href]'):[]),...(home?home.querySelectorAll('a[href]'):[])];   // бүх холбоос
  return {sec:!!hd, head:hd?hd.textContent.trim().slice(0,80):'', drawn:!!(host&&host.querySelector('#nw')), links:A.map(a=>[zone(a),a.getAttribute('href')||''])};   // дүн
}"""


async def worker_news(browser, tabs, store):                                   # 72: мэдээний таб, нүүрийн картын DOM-г уншина
    """72. #pane-news ба #home-news-ийн холбоосыг (бүс, href) store['news_dom']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                         # тусдаа хуудас
    try:
        try:
            await page.wait_for_function("()=>{const h=document.getElementById('pane-news');return !h||h.querySelector('main')}", timeout=10000)   # news.js зурж дуустал
        except PWTimeout:                                                      # зурагдаагүй ч уншина
            pass                                                               # доор drawn=false гэж гарна
        store["news_dom"] = await asyncio.wait_for(page.evaluate(NEWS_DOM_JS), 5)   # холбоосууд
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["news_dom_err"] = f"{type(e).__name__}: {str(e)[:100]}"          # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def news_check(store=None, N=None):                                            # 72-р шалгалт (N — тестэд dict өгч болно)
    """72. data/news.json: updated ≤ 6 ц (WARN), тохируулсан эхийн тал нь ч мэдээ өгөөгүй (WARN), iltodmedee (FAIL), гадаадын элчин сайдын яамны мэдээ албан гэж тооцогдсон (WARN; `off: true` мэдээг алгасна), гарчиг нь зөвхөн сайтын нэр / < 3 үг (WARN) (R37-1, R37-4, R39-1)."""
    chk = "72.news"                                                            # шалгалтын нэр
    if N is None:                                                              # dict өгөөгүй бол файлаас
        try:
            N = json.load(open(os.path.join(DATA_DIR, "news.json"), encoding="utf-8"))   # мэдээний файл
        except Exception as e:                                                 # уншиж чадсангүй
            add("WARN", chk, f"data/news.json уншсангүй: {type(e).__name__}"); return   # WARN
    all_items = [i for i in (N.get("items") or []) if isinstance(i, dict)] if isinstance(N, dict) else []   # бүх мэдээ (хэвлэлийнхийг оруулаад)
    ok = []                                                                    # PASS тайлбарууд
    mdoms = media_doms(N)                                                      # хэвлэлийн домэйнууд (media_sources[].dom)
    MS = N.get("media_sources") if isinstance(N, dict) and isinstance(N.get("media_sources"), list) else []   # хэвлэлийн эхүүд
    mnames = {str(s.get("name") or (s.get("n") if isinstance(s.get("n"), str) else "") or "").strip().lower() for s in MS if isinstance(s, dict)} - {""}   # хэвлэлийн эхийн нэрс
    media = [i for i in all_items if i.get("media") is True]                   # хэвлэлийн (албан бус) мэдээ
    items = [i for i in all_items if i.get("media") is not True]               # (a) албан мэдээ л — доорх тоо, шалгалтад
    sneak = [i for i in items if dom_in(i.get("dom"), mdoms) or str(i.get("src") or "").strip().lower() in mnames]   # хэвлэлийнх боловч media туггүй
    if sneak:                                                                  # албан гэж тооцогдсон
        add("FAIL", chk, f"{len(sneak)} хэвлэлийн мэдээ «media: true» туггүй тул албан гэж тооцогдсон: " + "; ".join(f"«{str(i.get('title'))[:50]}» ({i.get('dom')})" for i in sneak[:3]) + " — дүрэм 3")   # FAIL
        items = [i for i in items if i not in sneak]                           # тоололоос хасна
    elif media:                                                                # хэвлэлийн мэдээ зөв тэмдэглэгдсэн
        ok.append(f"хэвлэлийн мэдээ {len(media)} албан тоонд ороогүй")         # PASS тайлбар
    age = news_age_h(N.get("updated")) if isinstance(N, dict) and N.get("updated") else None   # шинэчилснээс хойшх цаг
    if age is None:                                                            # огноо алга/уншигдахгүй
        add("WARN", chk, "news.json «updated» талбар алга эсвэл уншигдсангүй — шинэ эсэхийг шалгаж чадсангүй (R37-1)")   # WARN
    elif age > NEWS_MAX_AGE_H:                                                 # хэт хуучин
        add("WARN", chk, f"мэдээ {age:.1f} цагийн өмнө шинэчлэгдсэн (updated {N.get('updated')}) > {NEWS_MAX_AGE_H} ц — «2 цаг тутам» гэсэнтэй зөрнө (R37-1)")   # WARN
    else:                                                                      # шинэ
        ok.append(f"{age:.1f} ц өмнө шинэчлэгдсэн")                            # PASS тайлбар
    S = N.get("sources")                                                       # тохируулсан эхүүд
    if isinstance(S, list):                                                    # (a) хэвлэлийн эхийг албан эхийн тооноос хасна
        S = [s for s in S if not (isinstance(s, dict) and (dom_in(s.get("dom"), mdoms) or str(s.get("name") or (s.get("n") if isinstance(s.get("n"), str) else "") or "").strip().lower() in mnames))]   # албан эх л үлдэнэ
    srcs = sorted({str(i.get("src") or i.get("source") or i.get("dom") or "") for i in items} - {""})   # мэдээ өгсөн эхүүд (items-ээс)
    if isinstance(S, list) and S and all(isinstance(s, dict) for s in S):      # [{name,n,ok}] / [{n,dom,count}] хэлбэр
        def got(s):                                                            # энэ эх мэдээ өгсөн эсэх
            if "delivered" in s:                                               # шинэ хэлбэр: энэ ажиллагаанд мэдээ хүргэсэн туг (R39-1)
                return bool(s.get("delivered"))                                # түүнийг шууд ашиглана
            if isinstance(s.get("n_ok"), (int, float)):                        # шинэ хэлбэр: шүүлтүүр давсан мэдээний тоо
                return s["n_ok"] > 0                                           # 0-ээс их бол мэдээ өгсөн
            c = s.get("count", s.get("n") if isinstance(s.get("n"), (int, float)) else None)   # мэдээний тоо
            return bool(s.get("ok")) if c is None and "ok" in s else bool(c) and (s.get("ok", True) is not False)   # ok туг эсвэл тоо > 0
        nm = lambda s: str(s.get("name") or (s.get("n") if isinstance(s.get("n"), str) else "") or s.get("dom") or "?")   # эхийн нэр
        tot, dead = len(S), [nm(s) + (f" (сүүлийн мэдээ {str(s['last_item'])[:10]})" if s.get("last_item") else "") for s in S if not got(s)]   # нийт, мэдээ өгөөгүй эхүүд (+ хадгалсан сүүлийн мэдээний огноо)
        live = tot - len(dead)                                                 # мэдээ өгсөн эхийн тоо
    elif isinstance(S, (int, float)) and S > 0:                                # зөвхөн тоо (хуучин хэлбэр)
        dv = N.get("sources_delivered")                                        # мэдээ хүргэсэн эхийн тоо (шинэ талбар)
        tot, live, dead = int(S), (int(dv) if isinstance(dv, (int, float)) else len(srcs)), []   # байвал түүгээр, үгүй бол items-ээс тоолно
    else:                                                                      # талбар алга
        tot = None                                                             # тохируулсан тоо мэдэгдэхгүй
    if tot is None:                                                            # эхийн тоо алга
        add("WARN", chk, f"news.json «sources» талбар алга — мэдээ өгсөн эх {len(srcs)} ({', '.join(srcs) or '—'}), тохируулсантай харьцуулж чадсангүй (R37-1)")   # WARN
    elif live * 2 < tot:                                                       # талаас бага нь мэдээ өгсөн
        run = f"news.json татсан: {N.get('updated')}" + (f", {age:.1f} ц өмнө" if age is not None else "") if isinstance(N, dict) and N.get("updated") else "news.json татсан огноо алга"   # аль ажиллагааны үр дүн болохыг (хуучирсан эсэх) харуулна
        add("WARN", chk, f"тохируулсан {tot} эхийн {live} нь л мэдээ өгсөн (< тал; {run})" + (f"; 0 мэдээтэй: {', '.join(dead[:8])}" if dead else f"; мэдээтэй: {', '.join(srcs)}") + " — news_fetch.py-ийн RSS/шүүлтүүрийг шалга (R37-1)")   # WARN (татсан огноотой)
    else:                                                                      # хангалттай
        ok.append(f"{live}/{tot} эх мэдээ өгсөн")                              # PASS тайлбар
    bad = [i for i in all_items if re.search(r"iltod[\s._-]?medee", json.dumps(i, ensure_ascii=False), re.I)]   # хуулбар сайт
    if bad:                                                                    # олдсон
        add("FAIL", chk, f"{len(bad)} мэдээнд iltodmedee (хуулбар сайт) байна: " + "; ".join(str(i.get("title"))[:60] for i in bad[:3]) + " — багийн дүрэм 3")   # FAIL
    emb = []                                                                   # гадаадын элчин сайдын яамны мэдээ
    n_off = 0                                                                  # «off: true» (албан бус, тусад нь харуулсан) мэдээний тоо
    for i in items:                                                            # мэдээ бүр
        if i.get("off") is True:                                               # албан бус гэж тэмдэглэсэн → аль хэдийн тусад нь
            n_off += 1; continue                                               # тоолоод алгасна
        t = f"{i.get('title') or ''} {i.get('desc') or ''}"                    # гарчиг + тайлбар
        if EMBASSY_RE.search(t) and not MN_EMBASSY_RE.search(t):               # Монгол Улсынх биш элчин сайдын яам
            emb.append(f"«{str(i.get('title'))[:70]}» ({i.get('src') or i.get('dom')})")   # жишээ
    if emb:                                                                    # олдсон
        add("WARN", chk, f"{len(emb)} мэдээ гадаадын элчин сайдын яамных боловч албан (төрийн байгууллага) гэж тооцогдсон: " + "; ".join(emb[:4]) + " (R37-4)")   # WARN
    if not bad:                                                                # iltodmedee алга
        ok.append(f"{len(items)} мэдээнд iltodmedee 0")                        # PASS тайлбар
    if not emb:                                                                # элчин сайдын яам алга
        ok.append("гадаадын элчин сайдын яамны мэдээ албан гэж тооцогдсон 0" + (f" (off: {n_off} тусад нь)" if n_off else ""))   # PASS тайлбар
    snames = {str(s.get("name") or s.get("n") or "").strip().lower() for s in S if isinstance(s, dict)} if isinstance(S, list) else set()   # тохируулсан эхийн нэрс
    snames |= {str(i.get(k) or "").strip().lower() for i in items for k in ("src", "dom")}   # мэдээний эх, домэйн нэрс
    snames.discard("")                                                         # хоосныг хасна
    junk = []                                                                  # мэдээ биш гарчгууд (R39-1)
    for i in items:                                                            # мэдээ бүр
        if i.get("off") is True:                                               # албан бус / нуусан мэдээ → алгасна
            continue                                                           # дараагийн мэдээ
        raw = str(i.get("title") or "").strip()                                # түүхий гарчиг
        head = re.sub(r"(?:^|\s+)[-–—]\s+[^-–—]+$", "", raw).strip()           # «Гарчиг - Эх» → «Гарчиг» («- Эх» → хоосон)
        nw = len(re.findall(r"[0-9A-Za-zА-Яа-яЁёӨөҮү]+", head))               # үгийн тоо
        if nw < 3 or head.lower() in snames:                                   # < 3 үг эсвэл зөвхөн сайтын/эхийн нэр
            junk.append(f"«{raw[:60]}» ({i.get('src') or i.get('dom')})")      # жишээ
    if junk:                                                                   # олдсон
        add("WARN", chk, f"{len(junk)} мэдээний гарчиг нь мэдээ биш (« - Эх»-ийг хассаны дараа сайтын нэр эсвэл < 3 үг): " + "; ".join(junk[:4]) + " — news_fetch.py-д шүүх (R39-1)")   # WARN
    else:                                                                      # бүгд жинхэнэ гарчиг
        ok.append("сайтын нэр / < 3 үгтэй гарчиг 0")                           # PASS тайлбар
    news_links_check(chk, S, all_items, media, mdoms, store, ok)               # (b) + (c): хуудасны бүс, домэйн
    if ok:                                                                     # PASS хэсэг
        add("PASS", chk, " · ".join(ok))                                       # нэг мөр PASS


def news_links_check(chk, S, all_items, media, mdoms, store, ok):              # 72 (b, c): хэвлэлийн мэдээ тусдаа хэсэгт, домэйн зөвшөөрсөн
    """(c) мэдээний холбоос/dom албан эх эсвэл хэвлэлийн домэйн биш бол FAIL; (b) хуудсанд хэвлэлийн мэдээ албан жагсаалт/нүүрт бол FAIL, хэсэг олдохгүй бол WARN."""
    from urllib.parse import urlparse                                          # URL задлах
    odoms = {re.sub(r"^www\.", "", str(s.get("dom") or "").lower().strip()) for s in S if isinstance(s, dict)} - {""} if isinstance(S, list) else set()   # албан домэйнууд
    odoms |= {x for d in odoms for x in NEWS_ALT_DOMS.get(d, ())}             # Засгийн газрын эх тохируулсан бол mongolia.gov.mn-ийг нэмнэ (албан HTML жагсаалт)
    allow = odoms | mdoms                                                      # зөвшөөрсөн домэйн
    if not odoms:                                                              # албан домэйн мэдэгдэхгүй
        add("WARN", chk, "news.json «sources[].dom» алга — мэдээний холбоосын домэйныг шалгаж чадсангүй (дүрэм 3)")   # WARN
    else:
        stray = []                                                             # зөвшөөрөгдөөгүй домэйнтэй мэдээ
        for i in all_items:                                                    # мэдээ бүр
            h = (urlparse(str(i.get("link") or "")).hostname or "").lower()    # холбоосын хост
            d = str(i.get("dom") or "").lower()                                # мэдээний домэйн
            good_d = dom_in(d, allow) if d else False                          # dom зөвшөөрсөн эсэх
            good_h = dom_in(h, allow) or (h in NEWS_CARRIERS and good_d)       # хост зөвшөөрсөн эсвэл дамжуулагч + зөв dom
            if not (good_h and (good_d or not d)):                             # аль нэг нь буруу
                stray.append(f"«{str(i.get('title'))[:40]}» ({h or '—'} / {d or '—'})")   # жишээ
        if stray:                                                              # олдсон
            add("FAIL", chk, f"{len(stray)} мэдээ албан эх ({len(odoms)}) ба хэвлэлийн домэйн ({', '.join(sorted(mdoms)) or '—'})-оос өөр домэйнтэй: " + "; ".join(stray[:4]) + " — дүрэм 3")   # FAIL
        else:                                                                  # бүгд зөв
            ok.append(f"мэдээний домэйн бүгд албан/хэвлэлийн жагсаалтад")      # PASS тайлбар
    if store is None:                                                          # хөтөчгүй (тест) → хуудсыг шалгахгүй
        return                                                                 # гарна
    dom = store.get("news_dom")                                                # хуудасны холбоосууд
    if not dom:                                                                # уншиж чадаагүй
        add("WARN", chk, f"мэдээний табыг уншиж чадсангүй: {store.get('news_dom_err', 'ажилчин дуусаагүй')}"); return   # WARN
    mlinks = {str(i.get("link") or "") for i in media} - {""}                  # хэвлэлийн мэдээний холбоосууд
    known = {str(i.get("link") or ""): i for i in all_items}                   # href → мэдээ
    misplaced, wrongdom = [], []                                               # буруу бүсэд / буруу домэйнтэй
    for zone, href in dom.get("links") or []:                                  # хуудасны холбоос бүр
        if not href.lower().startswith("http"):                                # дотоод (#news г.м.) → алгасна
            continue                                                           # дараагийн
        h = (urlparse(href).hostname or "").lower()                            # хост
        it = known.get(href)                                                   # json-ийн мэдээ
        is_media = href in mlinks or dom_in(h, mdoms) or (it is not None and dom_in(it.get("dom"), mdoms))   # хэвлэлийн холбоос эсэх
        if is_media and zone != "media":                                       # (b) албан жагсаалт / нүүрт
            misplaced.append(f"{'нүүр' if zone == 'home' else 'албан жагсаалт'}: {href[:60]}")   # жишээ
        if odoms and not (dom_in(h, allow) or (h in NEWS_CARRIERS and it is not None and dom_in(it.get("dom"), allow))):   # (c) хуудсан дээрх домэйн
            wrongdom.append(f"{zone}: {h}")                                    # жишээ
    if misplaced:                                                              # олдсон
        add("FAIL", chk, f"{len(misplaced)} хэвлэлийн (албан бус) мэдээ тусдаа хэсгийн гадна: " + "; ".join(misplaced[:4]) + " — дүрэм 3")   # FAIL
    if wrongdom:                                                               # олдсон
        add("FAIL", chk, f"мэдээний табд/нүүрт зөвшөөрөгдөөгүй домэйн {len(wrongdom)}: " + "; ".join(sorted(set(wrongdom))[:4]) + " — дүрэм 3")   # FAIL
    if media and not dom.get("sec"):                                           # хэвлэлийн мэдээ байгаа ч хэсэг олдсонгүй
        add("WARN", chk, f"{len(media)} хэвлэлийн мэдээ байгаа ч «албан бус … Bloomberg» гарчигтай хэсэг мэдээний табд олдсонгүй" + ("" if dom.get("drawn") else " (таб зурагдаагүй)"))   # WARN
    if not misplaced and not wrongdom:                                         # хуудас цэвэр
        ok.append(f"хуудсанд хэвлэлийн мэдээ зөвхөн тусдаа хэсэгт" + (f" («{dom.get('head')}»)" if dom.get("sec") else ""))   # PASS тайлбар


LS_CARD_RE = {                                                                 # 73: Магадлал табын зээлийн хүүгийн карт (шошго → утга, доорх мөр)
    "₮ зээл": re.compile(r"Төгрөгийн зээлийн дундаж хүү\s*\n\s*([\d.,]+)\s?%\s*\n([^\n]*)"),   # «Төгрөгийн зээлийн дундаж хүү / 17.3% / 2026 оны 11-р сар · …»
    "валютын зээл": re.compile(r"Валютын \(долларын\) зээлийн хүү\s*\n\s*([\d.,]+)\s?%\s*\n([^\n]*)"),   # «Валютын (долларын) зээлийн хүү / 10.0% / 2026 оны 11-р сар»
    "2 жилийн дундаж зөрүү": re.compile(r"2 жилийн дундаж\s*\+?([\d.,]+)\s?пп([^\n]{0,80})"),   # «2 жилийн дундаж +5.1 пп»
}


def ls_month(per):                                                             # 73: «2026-11» → «2026 оны 11-р сар» (template-ийн mnName-тэй ижил)
    """«YYYY-MM» сарыг хуудсанд бичигддэг хэлбэрт хувиргана (алга бол None)."""
    m = re.match(r"^(\d{4})-(\d{2})", str(per or ""))                         # он, сар
    return f"{m.group(1)} оны {int(m.group(2))}-р сар" if m else None          # «2026 оны 11-р сар»


def loanser_check(store, A=None):                                              # 73-р шалгалт (A — тестэд analysis.json-ийг орлуулна)
    """73. Магадлал «💰 Хадгаламж, зээлийн хүү» карт: ₮ зээл, валютын зээл, 2 жилийн дундаж зөрүү analysis.json `loan_rates` (series, mnt_period, fx_period, spread_to)-ийн НЭГ цуваа, нэг сарынх эсэх (өгөгдөл зөрвөл WARN), хуудсанд харагдах тоо тэр талбартай таарах (зөрвөл FAIL), ₮/валютын картад сар шошголсон эсэх (алга бол WARN) (R37-3)."""
    chk = "73.loanser"                                                         # шалгалтын нэр
    if A is None:                                                              # тест биш бол
        A, err = r36_load()                                                    # analysis.json
        if A is None:                                                          # уншиж чадсангүй
            add("WARN", chk, f"analysis.json уншсангүй: {err}"); return        # WARN
    L = A.get("loan_rates") or {}                                              # картын өгөгдөл (R37-3: series, fx_period)
    R = (A.get("finance") or {}).get("loan_rate") or {}                        # Мөнгө табын Монголбанкны шинэ зээлийн хүү (карт mnt_new-ийг түрүүлж харуулна)
    if not L:                                                                  # алга
        add("WARN", chk, "analysis.json loan_rates алга — шалгаж чадсангүй"); return   # WARN
    miss = [k for k in ("series", "mnt", "mnt_period", "fx", "fx_period", "spread") if L.get(k) in (None, "")]   # шаардлагатай шинэ талбарууд
    if miss:                                                                   # дутуу
        add("WARN", chk, f"loan_rates-д {', '.join(miss)} талбар алга — карт нэг цуваа эсэхийг шалгах боломжгүй (scripts/analysis.py, R37-3)"); return   # WARN
    bad, warn = [], []                                                         # FAIL ба WARN шалтгаан
    per = L["mnt_period"]                                                      # картын нэг сар
    pers = {"₮ зээл": per, "валютын зээл": L["fx_period"]}                     # тоо бүрийн сар
    if L.get("spread_to"):                                                     # 2 жилийн цонхны төгсгөл
        pers["2 жилийн дундаж зөрүү"] = L["spread_to"]                         # зөрүүний сүүлийн сар
    if R.get("period"):                                                        # Мөнгө табын Монголбанкны сар
        pers["finance.loan_rate"] = R["period"]                                # харьцуулна
    if len(set(pers.values())) > 1:                                            # өөр сар холилдсон
        warn.append("өөр сар: " + ", ".join(f"{k} {v}" for k, v in pers.items()))   # шалтгаан
    if R.get("mnt_new") is not None and abs(float(R["mnt_new"]) - float(L["mnt"])) > 0.005:   # карт mnt_new ?? mnt-ийг харуулдаг → өөр бол өөр цуваа
        warn.append(f"finance.loan_rate.mnt_new {R['mnt_new']} ≠ loan_rates.mnt {L['mnt']} (картын ₮ хүү ба зөрүү өөр цуваанаас)")   # шалтгаан
    if R.get("spread_same") is not None and L.get("spread_now") is not None and abs(float(R["spread_same"]) - float(L["spread_now"])) > 0.05:   # одоогийн зөрүү 2 газар
        warn.append(f"одоогийн зөрүү finance {R['spread_same']} ≠ loan_rates.spread_now {L['spread_now']}")   # шалтгаан
    if L.get("spread_n") not in (None, 24):                                    # «2 жил» = 24 сар байх ёстой
        warn.append(f"spread_n {L['spread_n']} ≠ 24 сар («2 жилийн дундаж» гэсэн шошготой зөрнө)")   # шалтгаан
    T = (store or {}).get("text", {}).get("prob") or ""                        # Магадлал табын текст
    want = {"₮ зээл": L["mnt"], "валютын зээл": L["fx"], "2 жилийн дундаж зөрүү": L["spread"]}   # хуудсанд харагдах ёстой утга (нэг цуваа)
    seen = []                                                                  # тайлбар
    if not T:                                                                  # текст цуглаагүй
        warn.append("Магадлал табын текст алга — хуудсан дээрх тоог шалгасангүй")   # WARN
    for k, rg in LS_CARD_RE.items():                                           # карт бүр
        if not T:                                                              # текстгүй
            break                                                              # алгасна
        m = rg.search(T)                                                       # хуудаснаас
        if not m:                                                              # карт олдсонгүй
            warn.append(f"хуудсанд «{k}» карт олдсонгүй (шошго өөрчлөгдсөн?)"); continue   # WARN
        v = to_num(m.group(1))                                                 # харагдах утга
        if v is None or abs(v - round(float(want[k]), 1)) > 0.051:             # 1 оронтой бүхэлтгэлээр таарах ёстой
            bad.append(f"{k}: хуудсанд {m.group(1)} ≠ loan_rates {want[k]} (≈{float(want[k]):.1f})")   # FAIL
        seen.append(f"{k} {m.group(1)}")                                       # тайлбар
        lab = ls_month(pers.get(k, per))                                       # энэ тооны сар
        if k != "2 жилийн дундаж зөрүү" and lab and lab not in m.group(2):     # ₮ / валютын картын доор сар бичигдээгүй
            warn.append(f"«{k}» картын доор сар «{lab}» алга (харагдсан: «{m.group(2).strip()[:50]}»)")   # WARN
    desc = f"{L['series'][:60]}… · {per}" + (f" · зөрүү {L.get('spread_from')}–{L.get('spread_to')}" if L.get("spread_from") else "")   # цуваа, сар
    for x in bad:                                                              # хуудасны тоо өгөгдөлтэй зөрсөн
        add("FAIL", chk, f"{x} — картын тоо loan_rates-ийн нэг цуваанаас биш ({desc}) (R37-3)")   # FAIL
    if warn:                                                                   # бусад зөрүү
        add("WARN", chk, "зээлийн хүүгийн карт: " + "; ".join(warn) + f" — {desc} (R37-3)")   # WARN
    if not bad and not warn:                                                   # бүгд таарсан
        add("PASS", chk, f"зээлийн хүүгийн карт нэг цуваа, нэг сар: {', '.join(seen)} = loan_rates ({desc}); ₮/валютын картад «{ls_month(per)}» шошготой")   # PASS


# 74: Монгол тооны үгийн эгшиг зохицол — (гарах -аас нөхцөл, илүү эгшигтэй (-ний) эсэх)
MN_NUM_ABL = {1: "ээ", 2: "оо", 3: "аа", 4: "өө", 5: "аа", 6: "аа", 7: "оо", 8: "аа", 9: "өө",   # нэг, хоёр, гурав, дөрөв, тав, зургаа, долоо, найм, ес
              10: "аа", 20: "ио", 30: "аа", 40: "өө", 50: "иа", 60: "аа", 70: "аа", 80: "аа", 90: "өө",   # арав, хорь, гуч, дөч, тавь, жар, дал, ная, ер
              100: "аа", 1000: "аа"}                                           # зуу, мянга
MN_NUM_FRONT = {1, 4, 9, 40, 90}                                               # нэг, дөрөв, ес, дөч, ер → -ний / -ийн (бусад нь -ны / -ын)
MN_NUM_WORD = {1: "нэг", 2: "хоёр", 3: "гурав", 4: "дөрөв", 5: "тав", 6: "зургаа", 7: "долоо", 8: "найм", 9: "ес", 10: "арав", 20: "хорь", 30: "гуч", 40: "дөч", 50: "тавь", 60: "жар", 70: "дал", 80: "ная", 90: "ер", 100: "зуу", 1000: "мянга"}   # тайланд харуулах үг
# 74: ⚑ ЗОХИЦУУЛАГЧИЙН ТУГ — False: буруу нөхцөл WARN (мөчлөг 39: бусад агент хэлбэрийг засаж байна); True: FAIL (дараагийн мөчлөгт солино)
SUFFIX_FAIL = True                                                             # 74: мөчлөг 39 — сүүлийн «2023-оос» засагдаж байгаа тул FAIL горим
if os.environ.get("SUFFIX_FAIL") == "1":                                       # 74: орчноор түр асаах (SUFFIX_FAIL=1)
    SUFFIX_FAIL = True                                                         # 74: FAIL горим
MN_NUM_LONG = {6, 7, 100}                                                      # 74: урт эгшгээр төгсөх тоо (зургаа, долоо, зуу) → «-гаас/-гоос», «-гийн» ч зөв
SUF_RE = r"([нг]?(?:аас|ээс|оос|өөс|иас|иос|ний|ийн|ны|ын))(?![А-Яа-яӨөҮүЁё])"     # 74: гарах / харьяалахын нөхцөл (н-тэй ч)
NUMSUF_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)*)\s?[-‑]\s?" + SUF_RE)     # 74: «29-ны», «3,629-аас», «2026-08-12-наас»
PCTSUF_RE = re.compile(r"(\d[\d,.]*\s?%)\s?[-‑]\s?" + SUF_RE)                  # 74: «4.8%-иас» (% = хувь → -иас / -ийн)
TUGSUF_RE = re.compile(r"(\d[\d,.]*\s?₮)\s?[-‑]\s?" + SUF_RE)                  # 74: «3,629₮-аас» (₮ = төгрөг → -өөс / -ийн)


def mn_last_word(numstr):                                                      # 74: тооны сүүлийн дуудагдах үг
    """«3,629» → 9, «2026-12-29»-ийн «29» → 9, «120» → 20, «1.25» → 5, «1000» → 1000 (MN_NUM_ABL-ийн түлхүүр)."""
    s = numstr.replace(",", "")                                                # мянганы таслалыг хасна
    if "." in s:                                                               # аравтын бутархай
        s = s.split(".")[-1]                                                   # бутархай хэсгийг бүтнээр нь дуудна («1.20» → «хорь», «1.25» → «тав»; 0-ийг хасахгүй)
    n = int(s or 0)                                                            # бүхэл тоо
    if n == 0:                                                                 # «0» (тэг) — дүрэмд ороогүй
        return None                                                            # алгасна
    if n % 10:                                                                 # нэгжийн орон
        return n % 10                                                          # 1–9
    if n % 100:                                                                # аравтын орон
        return n % 100                                                         # 10–90
    return 100 if n % 1000 else 1000                                           # зуу / мянга (сая+ → мянга шиг -аас)


def suf_ok(suf, abl, front, long_v=False):                                     # 74: нөхцөл тооны үгтэй зохицох эсэх (long_v — зургаа/долоо/зуу)
    """suf = олдсон нөхцөл, abl = хүлээгдэх 2 эгшиг, front = -ний/-ийн эсэх → (зөв эсэх, зөв хэлбэр)."""
    core = suf[1:] if suf[0] in "нг" and len(suf) > 3 else suf                 # «наас» → «аас», «гаас» → «аас» (н/г холбох)
    if suf[0] == "г" and not long_v:                                           # «-гаас/-гийн» зөвхөн урт эгшигт тоонд
        return False, (f"-{abl}с" if core.endswith("с") else ("-ний/-ийн" if front else "-ны/-ын"))   # буруу
    if long_v and not core.endswith("с") and core == "ийн":                    # «зургаагийн», «зуугийн» (-гийн / -ийн бичлэгийг зөвшөөрнө)
        return True, "-гийн"                                                   # зөв
    if core.endswith("с"):                                                     # гарах тийн ялгал
        return core[:2] == abl, f"-{abl}с"                                     # эгшиг таарах ёстой
    return ("и" in core) == front, ("-ний/-ийн" if front else "-ны/-ын")       # харьяалах: урд/хойд эгшиг


FXP_CARD_RE = re.compile(r"12 сарын дараа\s*\n\s*≈?\s*([\d,]+)\s?₮\s*\n[^\n]*?өнөөдрийн\s+([\d,.]+)\s?₮[^\n%]*?([+−-]\d+(?:\.\d+)?)\s?%")   # 76: картын «12 сарын дараа / 3,838₮ / өнөөдрийн 3,629₮-өөс +5.7%»
FXP_SUM_RE = re.compile(r"12 сарын дараа\s*≈?\s*([\d,]+)\s?₮\s*\(\s*өнөөдрийн\s+([\d,.]+)\s?₮[^)%\n]*?([+−-]\d+(?:\.\d+)?)\s?%")   # 76: «Ханш 12 сарын дараа ≈3,838₮ (өнөөдрийн 3,629₮-өөс +5.8%»


def fxpct_check(store):                                                        # 76-р шалгалт
    """76. Тойм: «🔮 Төгрөгийн ханшийн таамаг» картын 12 сарын % ба «🎯 Өнөөдрийн гол дүгнэлт»-ийн % (хоёулаа өнөөдрийн ханшаас) ≥ 0.1 пп зөрвөл FAIL (R39-2)."""
    chk = "76.fxpct"                                                           # шалгалтын нэр
    h = ((store.get("text") or {}).get("home") or "").replace("\u00a0", " ")   # Тойм табын текст
    if not h:                                                                  # текст алга
        add("WARN", chk, "Тойм табын текст цуглаагүй — шалгаж чадсангүй (R39-2)"); return   # WARN
    i, j = h.find("Төгрөгийн ханшийн таамаг"), h.find("Өнөөдрийн гол дүгнэлт")   # 2 хэсгийн эхлэл
    card = FXP_CARD_RE.search(h[i:i + 1500]) if i >= 0 else None               # картаас (эхний 1500 тэмдэгт)
    summ = FXP_SUM_RE.search(h[j:j + 1500]) if j >= 0 else None                # Гол дүгнэлтээс
    if not card or not summ:                                                   # аль нэг нь олдсонгүй
        add("WARN", chk, f"12 сарын ханшийн % олдсонгүй (карт {'✓' if card else '✗'}, Гол дүгнэлт {'✓' if summ else '✗'}) — шошго өөрчлөгдсөн? (R39-2)"); return   # WARN
    (cv, cb, cp), (sv, sb, sp) = [tuple(to_num(x) for x in m.groups()) for m in (card, summ)]   # (таамаг, суурь, %) хоёулангаас
    calc = lambda v, b: (v / b - 1) * 100 if b else float("nan")               # харагдах тоогоор дахин бодно
    desc = f"карт {cv:,.0f}₮ ÷ {cb:,.0f}₮ → «{cp:+.1f}%» (≈{calc(cv, cb):+.2f}%) ↔ Гол дүгнэлт {sv:,.0f}₮ ÷ {sb:,.0f}₮ → «{sp:+.1f}%» (≈{calc(sv, sb):+.2f}%)"   # тайлбар
    if abs(cp - sp) >= 0.1 - 1e-9:                                             # ≥ 0.1 пп зөрүү
        add("FAIL", chk, f"Тойм дээр ханшийн 12 сарын таамаг 2 янз: {desc} — хоёулаа «өнөөдрийн» ханшаас тул нэг бүхэлтгэл, нэг тоо байх ёстой (R39-2)")   # FAIL
    elif abs(cb - sb) > 0.5 or abs(cv - sv) > 0.5:                             # % таарсан ч суурь / таамаг өөр
        add("WARN", chk, f"% таарсан ч ханш өөр: {desc} (R39-2)")             # WARN
    else:                                                                      # таарсан
        add("PASS", chk, f"12 сарын ханшийн таамаг карт = Гол дүгнэлт: {desc} (R39-2)")   # PASS


SPOT_DATE_RE = re.compile(r"(?<!\d)(20\d\d)[-./](\d\d)[-./](\d\d)(?!\d)")       # 77: «2026-12-29», «2026.12.29» огноо
SPOT_OK_RE = re.compile(r"байдлаар|хүчинтэй")                                   # 77: огноог үгээр тайлбарласан («… байдлаар», «… хүчинтэй»)


def spotdate_check(store, A=None):                                             # 77-р шалгалт (A — тестэд analysis.json-ийг орлуулна)
    """77. Албан ханш (fx_spot.usd, ж. «3,629₮») огноотой зэрэгцэн гарах газар бүрт тэр огноо = fx_spot.valid_from (тогтоосон өдөр), эсвэл «… байдлаар»/«хүчинтэй» гэж үгтэй. Өөр нүцгэн огноотой табуудыг WARN (R39-3)."""
    chk = "77.spotdate"                                                        # шалгалтын нэр
    if A is None:                                                              # тест биш бол
        A, err = r36_load()                                                    # analysis.json
        if A is None:                                                          # уншиж чадсангүй
            add("WARN", chk, f"analysis.json уншсангүй: {err}"); return        # WARN
    S = A.get("fx_spot") or {}                                                 # албан ханшийн өгөгдөл
    usd, vf = S.get("usd"), str(S.get("valid_from") or "")                     # ханш, тогтоосон өдөр
    if not usd or not vf:                                                      # талбар алга
        add("WARN", chk, "analysis.json fx_spot.usd / valid_from алга — шалгаж чадсангүй (R39-3)"); return   # WARN
    ip = f"{int(float(usd)):,}"                                                # бүхэл хэсэг «3,629»
    rate_re = re.compile(r"(?<![\d,.])" + re.escape(ip) + r"(?:[.,]\d{1,2})?(?![\d,])")   # «3,629», «3,629.48», «3,629.5»
    T, X = store.get("text", {}), store.get("devx", {})                        # pane текст, popup / далд текст
    if not T:                                                                  # текст цуглаагүй
        add("WARN", chk, "хуудасны текст цуглаагүй — шалгаж чадсангүй (R39-3)"); return   # WARN
    bad, n_ok, n_all = {}, 0, 0                                                # pane → олдвор, зөв тоо, нийт
    for p, t in T.items():                                                     # pane бүр
        if p in CODE_PANES:                                                    # код/баримт табыг алгасна
            continue                                                           # алгасна
        x = X.get(p) or {}                                                     # popup, далд текст
        body = "\n".join([t] + list(x.get("why", [])) + [x.get("all", "")]).replace("\u00a0", " ")   # харагдах + popup + хаалттай хичээл
        seen = set()                                                           # давхардлыг хасна (innerText ба textContent)
        for m in rate_re.finditer(body):                                       # ханш гарсан газар бүр
            a = body[m.end():m.end() + 50].split("\n\n")[0]                    # араас 50 тэмдэгт (хоосон мөр хүртэл)
            b = body[max(0, m.start() - 30):m.start()].split("\n")[-1]         # өмнөөс 30 тэмдэгт (нэг мөрөнд)
            for seg, off in ((a, m.end()), (b, m.start() - len(b))):           # араас, өмнөөс
                for d in SPOT_DATE_RE.finditer(seg):                           # огноо бүр
                    tail = body[off + d.end():off + d.end() + 40]              # огнооны араас 40 тэмдэгт
                    if re.match(r"\s*\d{1,2}:\d\d", tail):                     # «2026-12-29 17:27» — шалгасан цаг, ханшийн огноо биш
                        continue                                               # алгасна
                    ds = "-".join(d.groups())                                  # «2026-12-29» хэлбэрт
                    n_all += 1                                                 # тоолно
                    if ds == vf or SPOT_OK_RE.search(tail):                    # тогтоосон өдөр эсвэл үгээр тайлбарласан
                        n_ok += 1; continue                                    # зөв
                    ctx = re.sub(r"\s+", " ", body[max(0, m.start() - 20):m.end() + 30]).strip()   # харуулах хэсэг
                    key = (ds, re.sub(r"\W+", "", body[max(0, m.start() - 40):m.start()])[-12:])   # давхардлын түлхүүр (огноо + ханшийн өмнөх үгс; innerText/textContent зайн ялгааг үл тооно)
                    if key not in seen:                                        # шинэ олдвор
                        seen.add(key); bad.setdefault(p, []).append(f"«{ctx}»")   # хадгална
    if bad:                                                                    # өөр нүцгэн огноо олдсон
        add("WARN", chk, f"албан ханш {ip}₮ (тогтоосон {vf}) өөр огноотой: " + "; ".join(f"{p}: {', '.join(v[:3])}" for p, v in bad.items()) + f" — {vf}-нд тогтоосон гэж, эсвэл «… байдлаар»/«хүчинтэй» гэж бич (R39-3)")   # WARN
    elif n_all:                                                                # бүгд зөв
        add("PASS", chk, f"албан ханш {ip}₮-ийн хажуудах {n_all} огноо бүгд {vf} эсвэл «байдлаар»/«хүчинтэй» үгтэй (R39-3)")   # PASS
    else:                                                                      # огноотой ханш олдсонгүй
        add("WARN", chk, f"хуудсанд {ip}₮ ханш огноотой зэрэгцэн олдсонгүй — шошго өөрчлөгдсөн? (R39-3)")   # WARN


LOANSRC_JS = """()=>{const b=document.querySelector('#dr-body'); return b?(b.innerText||''):''}"""   # 78: задаргааны цонхны текст


async def worker_loansrc(browser, tabs, store):                                # 78: Тойм «🏦 Мөнгө, санхүү» → «💳 Банкны зээл» задаргаа
    """78. pane-home → #emap «Мөнгө» хавтан → drill-ийн «Банкны зээл» мөр (текст) → дарж дэд түвшний текстийг store['loansrc']-д хадгална."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "home"), None)                    # home табын бүлэг
        if not await goto_tab(page, "home", g):                                # таб нээгдсэнгүй
            store["loansrc_err"] = "pane-home нээгдсэнгүй"; return             # дараа нь WARN
        ok = await page.evaluate("""()=>{const t=[...document.querySelectorAll('#emap [data-dt]')].find(e=>/Мөнгө/.test(e.innerText||''));
            if(!t) return false; t.click(); return true}""")                  # «Мөнгө, санхүү» хавтанг дарна
        if not ok:                                                             # хавтан алга
            store["loansrc_err"] = "#emap-д «Мөнгө» хавтан олдсонгүй"; return  # дараа нь WARN
        await page.wait_for_timeout(400)                                       # drill зурагдахыг хүлээнэ
        row = await page.evaluate("""()=>{const r=[...document.querySelectorAll('#dr-body .dr-row')].find(e=>/Банкны зээл/.test(e.innerText||''));
            if(!r) return null; const t=r.innerText||''; if(r.classList.contains('go')&&!/хэсэг рүү очих/.test(t)) r.click(); return t}""")   # мөрийн текст, дэд түвшинтэй бол дарна
        if row is None:                                                        # мөр алга
            store["loansrc_err"] = "drill-д «Банкны зээл» мөр олдсонгүй"; return   # дараа нь WARN
        await page.wait_for_timeout(400)                                       # дэд түвшин зурагдахыг хүлээнэ
        sub = await asyncio.wait_for(page.evaluate(LOANSRC_JS), 5)             # дэд түвшний текст
        store["loansrc"] = {"row": row, "sub": sub if "Банкны зээл" in sub else ""}   # хадгална (дэд түвшин нээгдээгүй бол хоосон)
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["loansrc_err"] = f"{type(e).__name__}: {str(e)[:100]}"           # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def loansrc_check(store, A=None):                                              # 78-р шалгалт (A — тестэд analysis.json-ийг орлуулна)
    """78. finance.loans.nso_total_bn ба total_bn > 0.5% зөрвөл Тойм «Банкны зээл» мөр/задаргаанд огноо (period) ба «ҮСХ» тайлбар байх; алга бол WARN (R39-4)."""
    chk = "78.loansrc"                                                         # шалгалтын нэр
    if A is None:                                                              # тест биш бол
        A, err = r36_load()                                                    # analysis.json
        if A is None:                                                          # уншиж чадсангүй
            add("WARN", chk, f"analysis.json уншсангүй: {err}"); return        # WARN
    L = (A.get("finance") or {}).get("loans") or {}                            # зээлийн өгөгдөл
    mb, nso, per = L.get("total_bn"), L.get("nso_total_bn"), str(L.get("period") or "")   # Монголбанк, ҮСХ, сар
    if not mb or not nso:                                                      # аль нэг нь алга
        add("PASS" if mb else "WARN", chk, f"finance.loans: total_bn {mb}, nso_total_bn {nso} — 2 эхийн харьцуулалт алга (R39-4)"); return   # харьцуулах зүйлгүй
    gap = abs(float(nso) - float(mb)) / float(mb) * 100                        # зөрүү, %
    desc = f"Монголбанк {float(mb):,.0f} ↔ ҮСХ {float(nso):,.0f} тэрбум ₮ ({per}, зөрүү {gap:.2f}%)"   # тайлбар
    if gap <= 0.5:                                                             # бага зөрүү
        add("PASS", chk, f"{desc} ≤ 0.5% — тайлбар шаардлагагүй (R39-4)"); return   # PASS
    if store.get("loansrc_err") or not store.get("loansrc"):                   # ажилчин алдсан
        add("WARN", chk, f"{desc}; Тойм задаргааг уншсангүй: {store.get('loansrc_err') or 'өгөгдөл алга'} (R39-4)"); return   # WARN
    D = store["loansrc"]                                                       # мөр, дэд түвшний текст
    txt = (D.get("row", "") + "\n" + D.get("sub", "")).replace("\u00a0", " ")  # нэгтгэсэн текст
    m = re.match(r"^(\d{4})-(\d{2})", per)                                     # он, сар
    pats = [re.escape(per)] + ([f"{m.group(1)} оны {int(m.group(2))}", f"{int(m.group(2))}-р сар"] if m else [])   # «2026-11», «2026 оны 11», «11-р сар»
    has_date = bool(per) and any(re.search(x, txt) for x in pats)              # огноо харагдсан эсэх
    has_nso = "ҮСХ" in txt                                                     # ҮСХ-ны тайлбар байгаа эсэх
    miss = ([] if has_date else [f"огноо «{per}»"]) + ([] if has_nso else ["«ҮСХ»-ны тоотой ялгааны тайлбар"])   # дутуу зүйлс
    rw = re.sub(r"\s+", " ", D.get("row", "")).strip()[:80]                   # мөрийн текст (тайланд)
    if miss:                                                                   # дутуу
        add("WARN", chk, f"{desc}; Тойм «💳 Банкны зээл» мөр/задаргаанд {', '.join(miss)} алга (мөр: «{rw}») — Судлаачийн ҮСХ-ны тоотой зөрөхийг тайлбарла (R39-4)")   # WARN
    else:                                                                      # бүгд байна
        add("PASS", chk, f"{desc}; Тойм «Банкны зээл» задаргаанд огноо ба «ҮСХ» тайлбартай (R39-4)")   # PASS


# ---------- 87. Бага суурьтай (small_base) зээлийн мөрөнд том жилийн % харагдахгүй ----------
SMALLBASE_MAX_PCT = 300                                                        # 87: бага суурьтай мөрөнд үүнээс их % харагдвал FAIL
SMALLBASE_JS = """(key)=>{                                                     // 87: Санхүү табын зээлийн хавтан → drill-ийн мөрүүдийг шат шатаар уншина
  const t=document.querySelector('#fin-loans [data-dt="'+key+'"]');            // хавтан («ind» = Иргэд, «pri» = Хувийн байгууллага)
  if(!t) return {err:'#fin-loans [data-dt='+key+'] хавтан олдсонгүй'};          // хавтан алга
  t.click();                                                                    // drill нээнэ (drillOpen синхрон зурна)
  const dr=document.getElementById('drill');                                    // drill цонх
  if(!dr||!dr.classList.contains('on')) return {err:'drill нээгдсэнгүй ('+key+')'};   // нээгдээгүй
  const out=[], rows=()=>[...document.querySelectorAll('#dr-body .dr-row[data-k]')];   // үр дүн, одоогийн мөрүүд
  const depth=()=>document.querySelectorAll('#dr-bc a').length;                 // одоогийн шат (breadcrumb-ийн холбоосын тоо)
  const cur=()=>(document.querySelector('#dr-bc b')?.innerText||'').trim();     // одоогийн зангилааны нэр (мөрүүдийн эцэг)
  const walk=(lvl)=>{                                                           // нэг шатны мөрүүдийг уншаад дэд шат руу орно
    const par=cur(), R=rows();                                                  // эцгийн нэр, мөрүүд
    const info=R.map(r=>({n:((r.children[1]?.children[0]?.innerText)||'').trim(), t:(r.innerText||''), sub:/задлах ›/.test(r.children[1]?.children[0]?.innerText||'')&&!/🏢/.test(r.innerText||'')}));   // нэр, бүтэн текст, дэд шаттай эсэх (байгууллагын 🏢 задаргааг алгасна)
    info.forEach(x=>out.push({par, n:x.n, t:x.t}));                             // бүртгэнэ
    if(lvl>=3) return;                                                          // 3 шатнаас гүнзгий орохгүй
    info.forEach((x,i)=>{ if(!x.sub) return;                                    // дэд шатгүй мөрийг алгасна
      const d0=depth(); rows()[i]?.click();                                     // мөр дээр дарна
      if(depth()<=d0) return;                                                   // шат нэмэгдээгүй (өөр үйлдэл) → алгасна
      walk(lvl+1);                                                              // дэд шатыг уншина
      document.getElementById('dr-back')?.click(); });                          // буцна
  };
  walk(1);                                                                      // эхний шатнаас эхэлнэ
  document.getElementById('dr-x')?.click();                                     // drill хаана
  return {rows:out};                                                            // буцаана
}"""   # 87: JS төгсгөл


async def worker_smallbase(browser, tabs, store):                              # 87 + 88: Санхүү табын зээлийн drill, хуудасны гадна текст
    """87. pane-fin → #fin-loans «Иргэд»/«Хувийн байгууллага» хавтан → drill-ийн мөр бүрийг (3 шат) store['smallbase']-д; 88: body-ийн pane-аас гадуурх текст store['outside_text']-д."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        store["outside_text"] = await page.evaluate("""()=>{const c=document.body.cloneNode(true);   // 88: pane-ууд, drill-ийг хассан хуулбар (толгой, хөл)
            c.querySelectorAll('.pane,#drill,script,style,template,svg').forEach(e=>e.remove()); return c.innerText||c.textContent||''}""")   # 88: pane-аас гадуурх текст
        g = next((g for q, g in tabs if q == "fin"), None)                     # fin табын бүлэг
        if not await goto_tab(page, "fin", g):                                 # таб нээгдсэнгүй
            store["smallbase_err"] = "pane-fin нээгдсэнгүй"; return            # дараа нь WARN
        try:                                                                   # зээлийн хэсэг зурагдахыг хүлээнэ
            await page.wait_for_function("()=>document.querySelector('#fin-loans [data-dt]')", timeout=8000)   # хавтан гарч иртэл
        except PWTimeout:                                                      # зурагдаагүй ч үргэлжилнэ
            pass                                                               # доор err гэж гарна
        res = {}                                                               # хавтан бүрийн үр дүн
        for key in ("ind", "pri"):                                             # Иргэд, Хувийн байгууллага
            res[key] = await asyncio.wait_for(page.evaluate(SMALLBASE_JS, key), 15)   # drill-ийн мөрүүд
        store["smallbase"] = res                                               # хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["smallbase_err"] = f"{type(e).__name__}: {str(e)[:100]}"         # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def sb_norm(s):                                                                # 87: нэрийг харьцуулахад хэвийн болгоно
    return re.sub(r"\s+", " ", str(s or "").replace("\u00a0", " ")).strip()   # зай, NBSP-г нэг зай болгоно


def smallbase_nodes(A):                                                        # 87: analysis.json-ийн loan_tree-ээс small_base зангилаанууд
    out = []                                                                   # (эцгийн нэр, нэр, yoy)
    def walk(n, par):                                                          # модыг тойрно
        for c in (n.get("c") or []):                                           # хүүхэд бүр
            if isinstance(c, dict):                                            # зөв бүтэцтэй
                if c.get("small_base") is True:                                # бага суурьтай мөр
                    out.append((sb_norm(n.get("n")), sb_norm(c.get("n")), c.get("yoy")))   # бүртгэнэ
                walk(c, c)                                                     # дэд шат
    T = (((A or {}).get("finance") or {}).get("loan_tree") or {}).get("tree")  # зээлийн мод
    if isinstance(T, dict):                                                    # мод байвал
        walk(T, T)                                                             # эхнээс нь
    return out                                                                 # буцаана


SB_PCT_RE = re.compile(r"([+−\-]?)(\d[\d,]*(?:\.\d+)?)\s*%")                  # 87: мөрийн текст дэх хувь («+676.0%», «−34.2%»)


def smallbase_check(store, A=None):                                            # 87-р шалгалт (A — тестэд analysis.json-ийг орлуулна)
    """87. analysis.json finance.loan_tree-ийн small_base: true мөр Санхүү табын зээлийн drill-д |%| > 300 (жишээ «+676.0%») харуулбал FAIL; drill уншигдахгүй/мөр олдохгүй бол WARN (R41-8)."""
    chk = "87.smallbase"                                                       # шалгалтын нэр
    if A is None:                                                              # тест биш бол
        A, err = r36_load()                                                    # analysis.json
        if A is None:                                                          # уншиж чадсангүй
            add("WARN", chk, f"analysis.json уншсангүй: {err}"); return        # WARN
    SB = smallbase_nodes(A)                                                    # бага суурьтай зангилаанууд
    if not SB:                                                                 # тэмдэглэсэн мөр алга
        add("PASS", chk, "loan_tree-д small_base мөр алга — шалгах зүйлгүй (R41-8)"); return   # PASS
    big_data = [f"«{n[:40]}» {y:+.1f}%" for _, n, y in SB if isinstance(y, (int, float)) and abs(y) > SMALLBASE_MAX_PCT]   # өгөгдөлд том % бүхий мөрүүд (тайланд)
    if store.get("smallbase_err") or not store.get("smallbase"):               # ажилчин алдсан
        add("WARN", chk, f"{len(SB)} small_base мөр ({len(big_data)} нь >{SMALLBASE_MAX_PCT}%); Санхүү табын зээлийн drill-г уншсангүй: {store.get('smallbase_err') or 'өгөгдөл алга'} (R41-8)"); return   # WARN
    rows, errs = [], []                                                        # drill-ийн бүх мөр, хавтангийн алдаа
    for key, r in store["smallbase"].items():                                  # хавтан бүр
        if not isinstance(r, dict) or r.get("err"):                            # хавтан/drill алга
            errs.append(f"{key}: {(r or {}).get('err') if isinstance(r, dict) else r}"); continue   # тэмдэглэнэ
        rows += r.get("rows") or []                                            # мөрүүдийг нэмнэ
    if not rows:                                                               # нэг ч мөр уншигдсангүй
        add("WARN", chk, f"{len(SB)} small_base мөр; drill-ийн мөр олдсонгүй ({'; '.join(errs) or 'хоосон'}) (R41-8)"); return   # WARN
    seen, bad = set(), []                                                      # олдсон small_base, том % харуулсан мөрүүд
    for row in rows:                                                           # drill-ийн мөр бүр
        rn, rp = sb_norm(row.get("n")), sb_norm(row.get("par"))                # мөрийн нэр, эцгийн нэр
        for par, n, y in SB:                                                   # small_base зангилаа бүр
            if not rn.startswith(n) or (rp and par and rp != par and not rp.startswith(par[:30])):   # нэр (эхлэл) ба эцэг таарахгүй
                continue                                                       # дараагийн зангилаа
            seen.add((par, n))                                                 # drill-д харагдсан
            pcts = [float(m.group(2).replace(",", "")) for m in SB_PCT_RE.finditer(row.get("t") or "")]   # мөрийн бүх хувь
            hi = [p for p in pcts if p > SMALLBASE_MAX_PCT]                    # хэт том хувь
            if hi:                                                             # том % харагдсан
                bad.append(f"«{n[:45]}» ({par[:25]}): {max(hi):,.1f}%")        # бүртгэнэ
    if bad:                                                                    # олдсон
        add("FAIL", chk, f"бага суурьтай (<10 тэрбум ₮) {len(bad)} мөр drill-д >{SMALLBASE_MAX_PCT}% жилийн өсөлт харуулж байна: " + "; ".join(bad[:5]) + " — «бага суурьтай» гэж % нуух/тэмдэглэх (R41-8)")   # FAIL
    elif not seen:                                                             # нэг ч small_base мөр drill-д таарсангүй
        add("WARN", chk, f"{len(SB)} small_base мөрийн нэг нь ч drill-д олдсонгүй ({len(rows)} мөр уншсан{'; ' + '; '.join(errs) if errs else ''}) — нэр өөрчлөгдсөн эсэхийг шалга (R41-8)")   # WARN
    else:                                                                      # бүгд зөв
        add("PASS", chk, f"{len(seen)}/{len(SB)} small_base мөр drill-д харагдсан, >{SMALLBASE_MAX_PCT}% жилийн өсөлт харуулаагүй ({len(rows)} мөр уншсан) (R41-8)")   # PASS


# ---------- 88. Харагдах текстэд «Wikipedia», «DT_NSO_», «e-barimt» ----------
FORBID_TXT = [                                                                 # 88: (хэв маяг, түвшин, тайлбар)
    (re.compile(r"wikipedia|википеди", re.I), "FAIL", "албан бус эх «Wikipedia» (дүрэм 3)"),   # хориотой эх сурвалж
    (re.compile(r"DT_NSO_\w*"), "WARN", "ҮСХ-ны дотоод хүснэгтийн код"),       # иргэнд ойлгогдохгүй код
    (re.compile(r"e-barimt", re.I), "WARN", "«e-barimt» → «И-баримт»"),        # латин бичлэг
]


def forbidtext_check(store):                                                   # 88-р шалгалт
    """88. Таб бүрийн харагдах текст (+popup, + pane-аас гадуурх толгой/хөл)-д «Wikipedia» → FAIL; «DT_NSO_…», «e-barimt» → WARN (code/docs табыг алгасна)."""
    chk = "88.forbidtext"                                                      # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                        # pane текст, popup
    if not T:                                                                  # текст уншигдаагүй
        add("WARN", chk, "pane-уудын текст алга — шалгаж чадсангүй"); return   # WARN
    srcs = [(p, t + "\n" + "\n".join(X.get(p, {}).get("why", []))) for p, t in T.items() if p not in CODE_PANES]   # (pane, харагдах текст + popup)
    srcs.append(("толгой/хөл", store.get("outside_text") or ""))              # pane-аас гадуурх текст
    hits = {}                                                                  # (түвшин, тайлбар) → [жишээ]
    for p, body in srcs:                                                       # эх бүр
        for rg, lvl, name in FORBID_TXT:                                       # хэв маяг бүр
            ms = list(rg.finditer(body))                                       # олдсон бүх тохирол
            if ms:                                                             # олдсон
                m = ms[0]; ex = re.sub(r"\s+", " ", body[max(0, m.start() - 30):m.end() + 20]).strip()   # эхний жишээний орчин
                hits.setdefault((lvl, name), []).append(f"{p} ×{len(ms)} «…{ex}…»")   # бүртгэнэ
    for (lvl, name), ex in sorted(hits.items()):                               # олдвор бүр
        add(lvl, chk, f"{name}: {len(ex)} хэсэгт — " + "; ".join(ex[:4]))     # FAIL / WARN
    if not hits:                                                               # юу ч олдсонгүй
        add("PASS", chk, f"{len(srcs)} хэсэгт «Wikipedia», «DT_NSO_», «e-barimt» алга")   # PASS


SECRET_RES = [                                                                 # 89: нууц түлхүүр шиг утга (нэр биш, утга)
    ("GitHub токен ghp_", re.compile(r"ghp_[A-Za-z0-9]{20,}")),                # GitHub classic токен
    ("GitHub токен github_pat_", re.compile(r"github_pat_[A-Za-z0-9_]{10,}")), # GitHub fine-grained токен
    ("API түлхүүр sk-", re.compile(r"sk-[A-Za-z0-9]{20,}")),                   # OpenAI мэт түлхүүр
    ("Slack токен xox?-", re.compile(r"xox[bap]-[A-Za-z0-9-]{6,}")),           # Slack bot/app/user токен
    ("AWS түлхүүр AKIA", re.compile(r"AKIA[0-9A-Z]{16}")),                     # AWS access key id
    ("Telegram бот токен", re.compile(r"TELEGRAM_BOT_TOKEN\s*[:=]\s*['\"]?\d{6,}:")),   # нэр = 123456:… утгатай (нэр ганцаараа зөв)
]


def embedded_js(html, name, empty):                                            # 89: «const NAME = <JSON>» утгыг задална
    """HTML дахь `const NAME = …;` JSON утга; маркер алга бол None."""
    m = re.search(r"^const\s+" + name + r"\s*=\s*(?:/\*" + name + r"\*/)?", html, re.M)   # мөрийн эхэнд (JSON доторх «\n» биш) тунхаглал; орлуулаагүй маркер ч байж болно
    if not m:                                                                  # тунхаглал алга
        return None                                                            # дуудагч WARN
    try:                                                                       # JSON задлах оролдлого
        return json.JSONDecoder().raw_decode(html, m.end())[0]                 # «<\/» ч зөв задарна
    except ValueError:                                                         # JSON биш (жишээ нь өөр бичлэг)
        return empty                                                           # хоосон гэж үзнэ


def html_text(h):                                                              # 89: HTML → энгийн текст (хаалттай <details> ч орно)
    import html as _h                                                          # HTML entity тайлагч
    return _h.unescape(re.sub(r"<[^>]+>", " ", h or ""))                       # шошгыг зайгаар солиод entity-г тайлна


def docs_check(store, tabs):                                                   # 89-р шалгалт
    """89. «📄 Арга зүй» таб нийтийн хувилбарт: .tab[data-p=docs] + #pane-docs ≥ 300 тэмдэгт, «RMSE»/«Алдаа» → PASS; таб алга → WARN; DOCS/FILES-д нууц түлхүүр шиг утга → FAIL; «Код» таб эсвэл хоосон биш FILES → FAIL (эх код алдагдсан); docs текстэд 15b-ийн үг үсгийн алдаа → FAIL."""
    chk = "89.docs"                                                            # шалгалтын нэр
    try:                                                                       # бүтээсэн HTML-ийг уншина
        html = open(HTML_PATH, encoding="utf-8", errors="replace").read()     # SITE_HTML
    except OSError:                                                            # файл алга
        add("WARN", chk, f"SITE_HTML={HTML_PATH} олдсонгүй — DOCS/FILES шалгасангүй"); html = ""   # WARN, DOM-оор үргэлжлүүлнэ
    files = embedded_js(html, "FILES", []) if html else []                    # шингээсэн эх код
    docs = embedded_js(html, "DOCS", "") if html else ""                      # шингээсэн арга зүйн HTML
    if html and (files is None or docs is None):                               # тунхаглал олдсонгүй
        add("WARN", chk, "index.html-д `const FILES`/`const DOCS` олдсонгүй — бүтэц өөрчлөгдсөн үү?")   # WARN
    files = files if isinstance(files, list) else []                           # жагсаалт биш бол хоосон
    docs = docs if isinstance(docs, str) else ""                               # мөр биш бол хоосон
    # --- 1) эх код алдагдсан эсэх ---
    pset = {p for p, _ in tabs}                                                # DOM дахь табууд (JS ажилласны дараа)
    leak = []                                                                  # алдагдлын шинж
    if files:                                                                  # FILES хоосон биш
        leak.append(f"FILES-д {len(files)} файл ({', '.join(str(f.get('path', '?')) for f in files[:3] if isinstance(f, dict))}…)")   # аль файлууд
    if "code" in pset:                                                         # «Код» таб цэсэнд байна
        leak.append("«🧩 Код» таб (.tab[data-p=code]) цэсэнд харагдаж байна")  # шинж
    if leak:                                                                   # эх код нийтэд гарсан
        add("FAIL", chk, "Эх код нийтийн index.html-д алдагдсан: " + "; ".join(leak) + " — PUBLIC_SRC=1-гүй бүтээ")   # FAIL
    # --- 2) нууц түлхүүр шиг утга ---
    blobs = [("DOCS", docs)] + [(f"FILES:{f.get('path', '?')}", str(f.get("text", ""))) for f in files if isinstance(f, dict)]   # шалгах текстүүд
    sec = []                                                                   # олдсон нууц
    for where, body in blobs:                                                  # текст бүр
        for name, rx in SECRET_RES:                                            # хэв маяг бүр
            m = rx.search(body)                                                # эхний тохирол
            if m:                                                              # олдсон
                sec.append(f"{where}: {name} «{m.group(0)[:8]}…»")            # утгыг бүтэн хэвлэхгүй (8 тэмдэгт)
    if sec:                                                                    # нууц олдсон
        add("FAIL", chk, "Нууц түлхүүр шиг утга нийтийн хуудсанд: " + "; ".join(sec[:6]))   # FAIL
    # --- 3) Арга зүй таб ---
    if "docs" not in pset:                                                     # таб алга
        add("WARN", chk, "«📄 Арга зүй» таб (.tab[data-p=docs]) нийтийн хуудсанд алга" + (f" (DOCS {len(docs)} тэмдэгт шингэсэн)" if docs else " (DOCS хоосон)"))   # WARN (энэ мөчлөгт нэмэгдэнэ)
    else:                                                                      # таб байна
        vis = re.sub(r"\s+", " ", (store.get("text") or {}).get("docs") or "").strip()   # харагдах текст (worker_tabs, desk-light)
        full = vis + " " + html_text(docs)                                     # + хаалттай <details> доторх текст
        if len(vis) < 300:                                                     # хэт богино
            add("FAIL", chk, f"#pane-docs харагдах текст {len(vis)} тэмдэгт (< 300) — арга зүй хоосон: «{vis[:80]}»")   # FAIL
        elif not re.search(r"RMSE|алдаа", full, re.I):                         # гол ойлголт алга
            add("FAIL", chk, f"#pane-docs ({len(vis)} тэмдэгт)-д «RMSE»/«Алдаа» алга — BACKTEST.md орсон уу?")   # FAIL
        else:                                                                  # бүгд зөв
            add("PASS", chk, f"«📄 Арга зүй» таб: харагдах {len(vis)} тэмдэгт, DOCS {len(docs)} тэмдэгт, RMSE/Алдаа байна")   # PASS
    # --- 4) үг үсэг (15b-ийн жагсаалт; 15b эх файлыг л уншдаг тул docs-ийг энд) ---
    pairs = spell_pairs()                                                      # буруу=зөв хосууд
    dtxt = html_text(docs) or (store.get("text") or {}).get("docs") or ""      # DOCS-ийн бүрэн текст, алга бол харагдах текст
    if pairs and dtxt:                                                         # шалгах зүйл байна
        bad = spell_hits("pane-docs", dtxt, pairs)                             # 15b-ийн туслах
        if bad:                                                                # алдаа олдсон
            add("FAIL", chk, "Арга зүйн текстэд үг үсгийн алдаа: " + "; ".join(bad[:8]))   # FAIL
        else:                                                                  # алдаагүй
            add("PASS", chk, f"Арга зүйн текст ({len(dtxt)} тэмдэгт)-д {len(pairs)} түгээмэл алдаа алга")   # PASS


WINTER = {12, 1, 2}                                                            # 79: өвлийн сарууд
SEAS_T_RE = re.compile(r"Улирл\S*\s+(?:хэв\s+маяг|нөлөө|хэлбэлзэл)", re.I)     # 79: «Улирлын хэв маяг» мэт толийн нэр
MON_RE = re.compile(r"(?<!\d)(1[0-2]|[1-9])\s*-?\s*р\s+сар\S*\s+(?:хамгийн\s+)?(хямд|үнэтэй)")   # 79: «12-р сард (хамгийн) хямд/үнэтэй»
WDEAR_RE = re.compile(r"өвөл\S*(?:\s+сар\S*)?\s+(?:хамгийн\s+)?үнэтэй", re.I) # 79: «өвөл-хавар үнэтэй», «өвөл үнэтэй»
WCHEAP_RE = re.compile(r"өвөл\S*(?:\s+сар\S*)?\s+(?:хамгийн\s+)?хямд", re.I)  # 79: «өвөл хямд»
TRADE_RE = re.compile(r"Худалдааны\s+тэнцэл|[Ээ]кспорт|[Ии]мпорт")             # 79: гадаад худалдааны нэр томьёо


def season_check(A=None, G=None, html=None):                                   # 79-р шалгалт (A, G, html — тестэд орлуулна)
    """79. Толь «Улирлын хэв маяг» ↔ analysis.json goods «Хонины мах» season.low/high (Зөвлөмж «12-р сард хамгийн хямд»): өвлийг үнэтэй гэвэл FAIL, ижил хямд сар нэрлэвэл PASS; толийн бүх `p` → pane-<p> байх (FAIL), худалдааны нэр «pop» руу (WARN) (R39-6)."""
    chk = "79.season"                                                          # шалгалтын нэр
    if A is None:                                                              # тест биш бол
        A, err = r36_load()                                                    # analysis.json
        if A is None:                                                          # уншиж чадсангүй
            add("WARN", chk, f"analysis.json уншсангүй: {err} (R39-6)"); A = {}   # WARN, үргэлжлүүлнэ
    if G is None:                                                              # тест биш бол
        try:                                                                   # унших оролдлого
            G = json.load(open(os.path.join(DATA_DIR, "glossary.json"), encoding="utf-8"))   # толь
        except Exception as e:                                                 # уншиж чадсангүй
            add("WARN", chk, f"data/glossary.json уншсангүй: {type(e).__name__} (R39-6)"); return   # WARN
    if isinstance(G, dict):                                                    # {"terms": [...]} хэлбэртэй бол
        G = G.get("terms") or G.get("items") or list(G.values())               # жагсаалтыг гаргана
    G = [e for e in G if isinstance(e, dict)]                                  # зөвхөн dict мөрүүд
    # --- 1) махны улирал: толь ↔ өгөгдөл ---
    goods = A.get("goods") or []                                               # барааны жагсаалт
    gd = next((g for g in goods if "Хонины мах" in str(g.get("name", "")) and (g.get("season") or {}).get("low")), None) \
        or next((g for g in goods if "мах" in str(g.get("name", "")).lower() and (g.get("season") or {}).get("low")), None)   # хонины мах, эсвэл эхний мах
    ent = next((e for e in G if SEAS_T_RE.search(str(e.get("t", "")))), None)  # толийн «Улирлын хэв маяг»
    if not gd:                                                                 # өгөгдөлд махны улирал алга
        add("WARN", chk, "analysis.json goods-д махны season.low/high алга — толийг тулгаж чадсангүй (R39-6)")   # WARN
    elif not ent:                                                              # толинд улирлын нэр алга
        add("WARN", chk, "glossary.json-д «Улирлын хэв маяг» нэр олдсонгүй (R39-6)")   # WARN
    else:                                                                      # хоёулаа байна
        lo, hi = int(gd["season"]["low"]), int(gd["season"].get("high") or 0)  # хямд, үнэтэй сар
        txt = " ".join(str(ent.get(k, "")) for k in ("s", "m", "f")).replace("\u00a0", " ")   # толийн текст
        sents = [s for s in re.split(r"(?<=[.;!?])\s+|\n", txt) if "мах" in s.lower()]   # махтай өгүүлбэрүүд
        dear_w = [s for s in sents if WDEAR_RE.search(s)]                      # «өвөл … үнэтэй»
        mons = [(int(m.group(1)), m.group(2)) for s in sents for m in MON_RE.finditer(s)]   # (сар, хямд/үнэтэй)
        dear_m = [mo for mo, w in mons if w == "үнэтэй" and mo in WINTER]      # өвлийн сарыг үнэтэй гэсэн
        cheap_m = [mo for mo, w in mons if w == "хямд"]                        # хямд гэж нэрлэсэн сарууд
        desc = f"толь «{ent.get('t')}»: «{re.sub(chr(10), ' ', ' '.join(sents) or txt)[:110]}» ↔ өгөгдөл {gd.get('name')}: {lo}-р сард хамгийн хямд, {hi}-р сард хамгийн үнэтэй"   # тайлбар
        if re.search(r"Мах\s+өвөл-хавар\s+үнэтэй", txt) or ((dear_w or dear_m) and lo in WINTER):   # өвлийг үнэтэй гэсэн ч өгөгдөлд өвөл хямд
            add("FAIL", chk, f"махны улирал зөрчилтэй: {desc} — Хичээлийн толь Зөвлөмжтэй эсрэг (R39-6, R17-11)")   # FAIL
        elif lo in cheap_m:                                                    # ижил хямд сар нэрлэсэн
            add("PASS", chk, f"махны хямд сар толь = Зөвлөмж: {desc} (R39-6)") # PASS
        elif cheap_m:                                                          # өөр хямд сар нэрлэсэн
            add("WARN", chk, f"толь махны хямд сарыг {cheap_m} гэж, өгөгдөл {lo} гэж: {desc} (R39-6)")   # WARN
        elif lo in WINTER and WCHEAP_RE.search(" ".join(sents)):               # «өвөл хямд» гэж ерөнхийд нь зөв
            add("PASS", chk, f"толь махыг өвөл хямд гэсэн = өгөгдөл: {desc} (R39-6)")   # PASS
        else:                                                                  # тодорхой сар нэрлээгүй
            add("WARN", chk, f"толь махны хямд сарыг тодорхой нэрлээгүй: {desc} — «{lo}-р сард хамгийн хямд» гэж бич (R39-6)")   # WARN
    # --- 2) толийн `p` → pane-<p> ---
    if html is None:                                                           # тест биш бол
        try:                                                                   # унших оролдлого
            html = open(HTML_PATH, encoding="utf-8").read()                    # бүтээгдсэн хуудас
        except Exception as e:                                                 # уншиж чадсангүй
            add("WARN", chk, f"index.html уншсангүй: {type(e).__name__} — толийн табыг шалгасангүй (R39-6)"); return   # WARN
    panes = set(re.findall(r'id="pane-([\w-]+)"', html))                       # pane-ийн id-нууд
    ids = set(re.findall(r'id="([\w-]+)"', html))                              # бүх id (#fuel-card мэт)
    bad, warn, n = [], [], 0                                                   # буруу таб, анкор WARN, шалгасан тоо
    for e in G:                                                                # толийн нэр бүр
        p = str(e.get("p") or "")                                              # зорилтот таб
        if not p:                                                              # таб заагаагүй
            continue                                                           # алгасна
        n += 1                                                                 # тоолно
        base, _, anc = p.partition("#")                                        # «prices#fuel-card» → таб, анкор
        if base not in panes:                                                  # pane алга
            bad.append(f"«{e.get('t')}» → {p}")                                # буруу
        elif anc and anc not in ids:                                           # анкор алга
            warn.append(f"«{e.get('t')}» → {p} (#{anc} алга)")                 # WARN
        if base == "pop" and TRADE_RE.search(str(e.get("t", ""))):             # худалдааны нэр Хүн ам руу
            warn.append(f"«{e.get('t')}» → pop (Хүн ам) — худалдааны нэр Тойм/Ханш/Судлаач руу очих ёстой")   # WARN
    if bad:                                                                    # байхгүй таб руу
        add("FAIL", chk, f"толийн {len(bad)} нэр байхгүй таб руу заасан: " + "; ".join(bad[:8]) + " (R39-6)")   # FAIL
    if warn:                                                                   # анкор алга / буруу таб
        add("WARN", chk, "толийн холбоос: " + "; ".join(warn[:8]) + " (R39-6)")   # WARN
    if not bad and not warn:                                                   # бүгд зөв
        add("PASS", chk, f"толийн {n} нэрийн таб бүгд pane-<p>-тэй, худалдааны нэр «pop» руу заагаагүй (R39-6)")   # PASS


def ex_tnum(t):                                                                # 80: хугацааг сарын дугаар болгоно (он×12 + сар)
    """«2026-11» → сар, «2026-3» (улирал) → 3×улирал, «2026» → 12-р сар, «2026-12-21» → сар, «2026.02» → сар; уншигдахгүй бол None."""
    m = re.match(r"^(\d{4})(?:[-.](\d{1,2}))?(?:-(\d{1,2}))?", str(t))         # он, сар/улирал, өдөр
    if not m:                                                                  # он алга
        return None                                                            # None
    y, a, d = int(m.group(1)), m.group(2), m.group(3)                          # хэсгүүд
    if a is None:                                                              # зөвхөн он
        return y * 12 + 12                                                     # жилийн сүүл
    a = int(a)                                                                 # сар эсвэл улирал
    if re.match(r"^\d{4}-\d$", str(t)):                                        # «2026-3» — улирал
        return y * 12 + a * 3                                                  # улирлын сүүлийн сар
    return y * 12 + a                                                          # сар


EXPREF_RE = re.compile(r"s\.options\]\.find\(o\s*=>\s*/((?:[^/\\]|\\.)+)/(\w*)\.test\(o\.value\)\)")   # 80: анхдагч сонголтын regex (exPick)


EXDEF_RE = re.compile(r"const\s+EXDEF\s*=\s*\{(.*?)\};", re.S)                # 80: EXDEF объектын бие
EXDEF_ITEM_RE = re.compile(r"(\w+)\s*:\s*(?:\w+\s*=>\s*)?\[([^\]]*)\]")        # 80: «нэр: [..]» эсвэл «нэр: d => [..]»
EXDEF_FRESH_RE = re.compile(r"(\w+)\s*:\s*\w+\s*=>\s*exFresh\(\w+\)")         # 80: «нэр: d => exFresh(d)» (R40: хамгийн шинэ хослол)


def exdef_parse(html):                                                         # 80: EXDEF-ийг Python руу задлагч
    """index.html-ийн EXDEF → {нэр: [мөр | "@cpi" | None]}; «exCpiBase(d)» → "@cpi", танигдахгүй илэрхийлэл → None (тэр хэмжээсийг regex анхдагчаар үлдээнэ)."""
    m = EXDEF_RE.search(html or "")                                            # EXDEF хайна
    if not m:                                                                  # байхгүй (хуучин хуудас)
        return {}                                                              # хоосон
    body = re.sub(r"//[^\n]*", "", m.group(1))                                 # «//» тайлбарыг хасна (хаалт андуурахгүй)
    out = {}                                                                   # үр дүн
    for nm, arr in EXDEF_ITEM_RE.findall(body):                                # зүйл бүр
        vals = []                                                              # утгууд
        for tok in re.findall(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|[^,]+', arr):   # таслалаар (мөрийн доторхыг хадгална)
            tok = tok.strip()                                                  # зай хасна
            if not tok:                                                        # хоосон
                continue                                                       # алгасна
            if tok[0] in "\"'":                                                # мөр литерал
                vals.append(tok[1:-1])                                         # утга
            elif re.fullmatch(r"exCpiBase\(\w+\)", tok):                      # ИНЕГ-ийн шинэ суурь он
                vals.append("@cpi")                                            # тэмдэг
            else:                                                              # танигдахгүй (null гэх мэт)
                vals.append(None)                                              # алгасна
        out[nm] = vals                                                         # хадгална
    for nm in EXDEF_FRESH_RE.findall(body):                                    # «d => exFresh(d)» зүйлс
        out[nm] = "@fresh"                                                     # тэмдэг (өгөгдлөөс бодно)
    return out                                                                 # буцаана


def ex_fresh(d):                                                               # 80: JS exFresh-ийн хуулбар
    """Сүүлийн утгатай хугацаа нь хамгийн шинэ цуваа; тэнцвэл Улаанбаатар, дараа нь олон утгатай → түүний k (байхгүй бол None)."""
    T = d.get("times") or []                                                   # хугацаа
    S = []                                                                     # [(сүүлийн хугацаа, УБ, утгын тоо, k)]
    for x in d.get("series") or []:                                            # цуваа бүр (дараалал хадгална — JS sort тогтвортой)
        v = x.get("v") or []                                                   # утгууд
        k = x.get("k") or []                                                   # түлхүүр
        li = next((i for i in range(len(v) - 1, -1, -1) if v[i] is not None), None)   # сүүлийн утгатай индекс
        last = (T[li] if li is not None and li < len(T) else "") or ""         # JS: d.times[i] (байхгүй бол хоосон)
        if not last:                                                           # утгагүй цуваа → хасна
            continue                                                           # дараагийнх
        ub = 1 if any(re.search(r"Ulaanbaatar", str(t), re.I) for t in k) else 0   # Улаанбаатар эсэх
        cnt = sum(1 for t in v if t is not None)                               # утгын тоо
        S.append((str(last), ub, cnt, k))                                      # нэмнэ
    S.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)                     # шинэ → УБ → олон утга (reverse ч тогтвортой)
    return list(S[0][3]) if S else None                                        # эхнийх


def ex_cpi_base(d):                                                            # 80: JS exCpiBase-ийн хуулбар
    """«Overall index» цуваануудаас хамгийн сүүлийн сарын утгатай, тэнцвэл хамгийн шинэ суурь оныг буцаана."""
    T = d.get("times") or []                                                   # хугацаа
    L = []                                                                     # [(суурь, сүүлийн сар)]
    for s in d.get("series") or []:                                            # цуваа бүр
        k = s.get("k") or []                                                   # түлхүүр
        if len(k) > 1 and k[1] == "Overall index":                             # ерөнхий индекс
            last = [T[i] for i, v in enumerate(s.get("v") or []) if v is not None and i < len(T)]   # утгатай сарууд
            L.append((str(k[0]), str(last[-1]) if last else ""))               # нэмнэ
    L.sort(key=lambda p: (p[1], p[0]), reverse=True)                           # сүүлийн сар, дараа нь шинэ суурь (буурахаар)
    return L[0][0] if L else None                                              # эхнийх


def exdef_value(spec, d):                                                      # 80: EXDEF-ийн утгыг бодно
    """EXDEF-ийн задалсан жагсаалт → бодит сонголт (функц бол өгөгдлөөс)."""
    if not spec:                                                               # EXDEF-д байхгүй
        return None                                                            # None
    if spec == "@fresh":                                                       # exFresh(d) → бүтэн хослол
        return ex_fresh(d)                                                     # өгөгдлөөс бодно
    return [ex_cpi_base(d) if v == "@cpi" else v for v in spec]                # «@cpi»-г бодно


def exfresh_check(html=None, today=None):                                      # 80-р шалгалт (html, today — тестэд орлуулна)
    """80. data/explorer/*.json: %-ийн сарын цуваанд ≥12 сар дараалсан 0.0 (null байх ёстой) → WARN; exPick-ийн анхдагч сонголт (regex эсвэл эхний утга) бүхий цуваа өнөөдрөөс 2+ жилийн өмнө дууссан → WARN (R39-8)."""
    chk = "80.exfresh"                                                         # шалгалтын нэр
    t0 = time.time()                                                           # хугацаа хэмжинэ
    xd = os.path.join(DATA_DIR, "explorer")                                    # explorer хавтас
    try:                                                                       # унших оролдлого
        idx = json.load(open(os.path.join(xd, "index.json"), encoding="utf-8")).get("datasets") or []   # өгөгдлийн жагсаалт
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"data/explorer/index.json уншсангүй: {type(e).__name__} (R39-8)"); return   # WARN
    if html is None:                                                           # тест биш бол
        try:                                                                   # унших оролдлого
            html = open(HTML_PATH, encoding="utf-8").read()                    # бүтээгдсэн хуудас
        except Exception:                                                      # уншиж чадсангүй
            html = ""                                                          # анхдагчийг шалгахгүй
    mp = EXPREF_RE.search(html)                                                # анхдагч сонголтын regex
    pref = None                                                                # JS regex → Python
    if mp:                                                                     # олдсон
        try:                                                                   # унших оролдлого
            pref = re.compile(mp.group(1), re.I if "i" in mp.group(2) else 0)  # хөрвүүлнэ
        except re.error:                                                       # Python-д хөрвөхгүй
            pref = None                                                        # анхдагчийг алгасна
    exdef = exdef_parse(html)                                                  # EXDEF {нэр: [утга | ("cpi",) | None]} задлана
    td = today or time.localtime()                                             # өнөөдөр
    now = (td.tm_year * 12 + td.tm_mon) if hasattr(td, "tm_year") else int(td)   # өнөөдрийн сарын дугаар
    zero, stale, nodef, nds = [], [], [], 0                                   # тэг, хуучирсан, анхдагчгүй, файлын тоо
    zreal = []                                                                 # индексээр баталгаажсан жинхэнэ тэгтэй файлууд
    for ds in idx:                                                             # өгөгдөл бүр
        name = ds.get("name")                                                  # түлхүүр
        try:                                                                   # унших оролдлого
            d = json.load(open(os.path.join(xd, f"{name}.json"), encoding="utf-8"))   # өгөгдлийн файл
        except Exception:                                                      # файл алга / эвдэрсэн
            continue                                                           # алгасна (бусад шалгалт барина)
        nds += 1                                                               # тоолно
        T = d.get("times") or []                                               # хугацааны тэнхлэг
        monthly = bool(T) and all(re.match(r"^\d{4}[-.]\d{2}$", str(t)) for t in T[:3])   # сарын цуваа эсэх
        if "%" in str(d.get("unit", "")) and monthly:                          # хувь, сараар
            hit = []                                                           # тэгтэй цуваа
            for s in d.get("series") or []:                                    # цуваа бүр
                run = best = 0                                                 # одоогийн, хамгийн урт тэгийн дараалал
                for v in s.get("v") or []:                                     # утга бүр
                    run = run + 1 if v == 0 else 0                             # 0.0 дараалал
                    best = max(best, run)                                      # дээд урт
                if best >= 12:                                                 # ≥ 12 сар тэг
                    hit.append(f"{' / '.join(map(str, s.get('k', [])))[:45]} ({best} сар)")   # тэмдэглэнэ
            zr = d.get("zero_real") if isinstance(d.get("zero_real"), dict) else None   # өгөгдлийн инженерийн тэгийн баталгаа
            zr_ok = bool(zr) and isinstance(zr.get("mismatch"), (int, float)) and zr["mismatch"] <= 2 and bool(str(zr.get("note") or "").strip())   # зөрүү ≤ 2, тайлбартай бол итгэнэ
            if hit and zr_ok:                                                  # тэг нь суурь индексээр баталгаажсан
                zreal.append(f"{name}: {len(hit)} цуваа (ok {zr.get('ok')}, зөрүү {zr.get('mismatch')}, шалгаагүй {zr.get('unverified')})")   # PASS-д тэмдэглэнэ
            elif hit:                                                          # баталгаагүй тэг
                zero.append(f"{name}: {len(hit)} цуваа, ж. {hit[0]}")         # нэгтгэнэ
        if pref is None or not d.get("dimValues"):                             # анхдагч тодорхойгүй
            continue                                                           # алгасна
        full = [s for s in d.get("series") or [] if any(v is not None for v in s.get("v") or [])]   # exPick: дор хаяж нэг утгатай цуваа
        used = [{tuple(s.get("k") or [])[i] for s in full if len(s.get("k") or []) > i} for i in range(len(d["dimValues"]))]   # хэмжээс бүрт өгөгдөлтэй утгууд
        dvs = [[v for v in vals if v in used[i]] or vals for i, vals in enumerate(d["dimValues"])]   # exPick шиг хоосон сонголтыг нууна (бүгд хоосон бол хэвээр)
        k = [next((v for v in dv if pref.search(str(v))), dv[0] if dv else None) for dv in dvs]   # exPick-ийн regex/эхний утгын анхдагч
        dfx = exdef_value(exdef.get(name), d)                                  # EXDEF-ийн өгөгдөл тус бүрийн анхдагч
        for i, v in enumerate(dfx or []):                                      # хэмжээс бүр
            if i < len(k) and v is not None and v in dvs[i]:                   # сонголт жагсаалтад байвал л (JS-тэй ижил)
                k[i] = v                                                       # EXDEF-ээр солино
        s = next((s for s in d.get("series") or [] if s.get("k") == k), None)  # тохирох цуваа
        if s is None:                                                          # хослолд цуваа алга → «өгөгдөл алга» гарна
            nodef.append(f"{name} [{' / '.join(map(str, k))[:50]}]"); continue # тэмдэглэнэ
        li = max((i for i, v in enumerate(s.get("v") or []) if v is not None), default=-1)   # сүүлийн утгатай индекс
        tn = ex_tnum(T[li]) if 0 <= li < len(T) else None                      # сүүлийн хугацаа
        if tn is not None and now - tn > 24:                                   # 2 жилээс хуучин
            stale.append(f"{name} ({ds.get('title', '')[:30]}): «{' / '.join(map(str, k))[:50]}» → {T[li]}")   # тэмдэглэнэ
    dt = time.time() - t0                                                      # зарцуулсан хугацаа
    if zreal:                                                                  # жинхэнэ тэгтэй файлууд
        add("PASS", chk, "жинхэнэ тэг (индексээр баталгаажсан): " + "; ".join(zreal[:8]) + " (R39-8)")   # PASS — WARN биш
    if zero:                                                                   # тэгтэй цуваа
        add("WARN", chk, f"%-ийн цуваанд ≥12 сар дараалсан 0.0 (null байх ёстой — «тэг эсвэл сөрөг утгатай» гэж худал гарна): " + "; ".join(zero[:8]) + " (R39-8)")   # WARN
    if stale:                                                                  # хуучирсан анхдагч
        add("WARN", chk, f"анхдагч сонголт 2+ жилийн өмнө дууссан {len(stale)}: " + "; ".join(stale[:8]) + " — шинэ цуваа (Нийт/Улаанбаатар) анхдагч болго (R39-8)")   # WARN
    if nodef:                                                                  # анхдагч хослолд өгөгдөлгүй
        add("WARN", chk, f"анхдагч хослолд цуваа алга {len(nodef)}: " + "; ".join(nodef[:6]) + " — «Энэ хослолд өгөгдөл алга» гарна (R39-8)")   # WARN
    if pref is None:                                                           # анхдагчийн regex олдсонгүй
        add("WARN", chk, "index.html-д exPick-ийн анхдагч сонголт (s.options].find(o => /…/.test(o.value))) олдсонгүй — анхдагчийн шинэлгийг шалгасангүй (R39-8)")   # WARN
    if not (zero or stale or nodef) and pref is not None:                      # бүгд зөв
        add("PASS", chk, f"{nds} өгөгдөл: %-ийн цуваанд урт 0.0 дараалал алга, анхдагч цуваа бүгд сүүлийн 2 жилд хүрсэн ({dt:.2f} с) (R39-8)")   # PASS


def fuelcost_check(store):                                                     # 81-р шалгалт
    """81. analysis.json fuel.to_cost_pct ≥ 10 бол «Үнэ» табад #ai92-cost элемент өртгийн АИ-92 үнийг (fuel.cost_vat, «3,908») харуулах ёстой; алга/тоо таарахгүй → WARN."""
    chk = "81.fuelcost"                                                        # шалгалтын нэр
    try:                                                                       # унших оролдлого
        F = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("fuel") or {}  # analysis.json → fuel
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    pct, cost = F.get("to_cost_pct"), F.get("cost_vat")                        # өртөг хүртэл %, НӨАТ-тэй өртөг
    if not isinstance(pct, (int, float)) or not isinstance(cost, (int, float)):   # тоо алга
        add("WARN", chk, "analysis.json fuel.to_cost_pct / fuel.cost_vat алга — шалгасангүй (Өгөгдлийн инженер)"); return   # WARN
    if pct < 10:                                                               # зөрүү бага
        add("PASS", chk, f"АИ-92 өртөг хүртэл {pct:+.1f}% (< 10%) — өртгийн тоо заавал биш"); return   # PASS
    want = f"{round(cost):,}"                                                  # «3,908» хэлбэр
    if "ai92cost" not in store:                                                # ажилчин цуглуулж чадсангүй
        add("WARN", chk, "«Үнэ» табыг уншиж чадсангүй — #ai92-cost шалгасангүй"); return   # WARN
    txt = store.get("ai92cost")                                                # элементийн текст
    if txt is None:                                                            # элемент алга
        add("WARN", chk, f"өртөг хүртэл {pct:.1f}% ≥ 10% боловч pane-prices-д #ai92-cost алга — өртгийн АИ-92 {want}₮ харагдах ёстой (UX)"); return   # WARN
    if want not in re.sub(r"[\u202f\u00a0 ]", ",", txt) and want not in txt:   # тоо байхгүй (зайгаар мянгатыг тусгаарласныг ч зөвшөөрнө)
        add("WARN", chk, f"#ai92-cost-д {want}₮ алга: «{txt.strip()[:80]}» (fuel.cost_vat = {cost})"); return   # WARN
    add("PASS", chk, f"өртөг хүртэл {pct:.1f}% → #ai92-cost-д өртгийн АИ-92 {want}₮ харагдаж байна")   # PASS


EVT_FUEL_RE = re.compile(r"Евро(?:[-‑]\d)?(?:[-‑\s]*\d?\s*АИ-92)?|АИ-92")    # 82: шатахууны нэр (Евро эхэлж — «Евро АИ-92»-г Евро гэж уншина)
EVT_PRICE_RE = re.compile(r"(?<![\d,.+−\-])(?:(\d{1,2},\d{3})\s*[–-]\s*)?(\d{1,2},\d{3}|\d{4})\s*₮")   # 82: «2,850₮», «3,540–3,600₮» (өмнө нь +/− байвал өөрчлөлт тул алгасна)


def evtprice_check(today=None):                                                # 82-р шалгалт (today — тестэд орлуулна)
    """82. data/events.json: сүүлийн 60 хоногийн үйл явдлын текстэд Евро/АИ-92-ын ₮ үнэ (⚠-тэй өгүүлбэр биш) ↔ ҮСХ-ны үнэ (тэр долоо хоног эсвэл сүүлийн) 5%-иас их зөрвөл WARN."""
    chk = "82.evtprice"                                                        # шалгалтын нэр
    try:                                                                       # унших оролдлого
        E = json.load(open(os.path.join(DATA_DIR, "events.json"), encoding="utf-8")).get("events") or []   # үйл явдлууд
        A = json.load(open(ANALYSIS_JSON, encoding="utf-8"))                   # analysis.json
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"events.json/analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    G = {g.get("key"): g for g in A.get("goods") or []}                        # бараа түлхүүрээр
    F = A.get("fuel") or {}                                                    # шатахууны блок
    ai = G.get("Gasoline, AI-92") or {}                                        # АИ-92
    eu = G.get("Euro AI-92") or {}                                             # Евро АИ-92
    latest = {"ai92": ai.get("week") or ai.get("now") or F.get("now"),         # АИ-92-ын сүүлийн ҮСХ үнэ
              "euro": eu.get("week") or eu.get("last")}                        # Евро-гийн сүүлийн ҮСХ үнэ
    hist = {"ai92": sorted(F.get("wk_hist") or [])}                            # АИ-92-ын долоо хоногийн түүх [(огноо, үнэ)]
    td = today or datetime.date.today()                                        # өнөөдөр
    lo = td - datetime.timedelta(days=60)                                      # 60 хоногийн өмнө
    bad, n = [], 0                                                             # зөрсөн, шалгасан тоо
    for ev in E:                                                               # үйл явдал бүр
        ds = str(ev.get("date", ""))                                           # огноо
        try:                                                                   # огноо унших
            dd = datetime.date.fromisoformat(ds if len(ds) == 10 else ds[:7] + "-01")   # «YYYY-MM» → сарын 1
        except ValueError:                                                     # уншигдахгүй
            continue                                                           # алгасна
        if dd < lo or dd > td:                                                 # 60 хоногоос хуучин / ирээдүй
            continue                                                           # алгасна
        body = f"{ev.get('title', '')}. {ev.get('text', '')}"                  # гарчиг + текст
        for sent in re.split(r"(?<=[.!?])\s+|\n", body):                     # өгүүлбэр бүр («;»-ээр хуваахгүй — ⚠ бүтэн өгүүлбэрт үйлчилнэ)
            if "⚠" in sent:                                                    # ⚠ — баталгаагүй гэж тэмдэглэсэн
                continue                                                       # алгасна
            for pm in EVT_PRICE_RE.finditer(sent):                             # ₮ үнэ бүр
                fz = [f for f in EVT_FUEL_RE.finditer(sent[:pm.start()])]      # өмнөх шатахууны нэрс
                if not fz:                                                     # шатахуун нэрлээгүй
                    continue                                                   # алгасна
                fu = "euro" if fz[-1].group(0).startswith("Евро") else "ai92"  # хамгийн ойрын нэр
                hi = int(pm.group(2).replace(",", ""))                         # үнэ (дээд)
                lo_p = int(pm.group(1).replace(",", "")) if pm.group(1) else hi   # үнэ (доод, хүрээ бол)
                if not 1000 <= hi <= 10000:                                    # литрийн үнэ биш
                    continue                                                   # алгасна
                ref = [latest.get(fu)]                                         # жишиг: сүүлийн ҮСХ үнэ
                after = [p for d0, p in hist.get(fu, []) if str(d0) >= dd.isoformat()]   # үйл явдлаас хойших долоо хоногийн үнэ
                if after:                                                      # байвал
                    ref.append(after[0])                                       # тэр долоо хоногийн үнийг ч зөвшөөрнө
                ref = [r for r in ref if isinstance(r, (int, float)) and r > 0]   # тоотой жишиг
                if not ref:                                                    # ҮСХ үнэ алга
                    continue                                                   # алгасна
                n += 1                                                         # тоолно
                if all(hi < r * 0.95 or lo_p > r * 1.05 for r in ref):         # бүх жишгээс 5%-иас их зөрнө
                    bad.append(f"{ds} «{fz[-1].group(0)} {pm.group(0)}» ↔ ҮСХ {ref[0]:,.0f}₮ ({(hi / ref[0] - 1) * 100:+.1f}%)")   # тэмдэглэнэ
    if bad:                                                                    # зөрүүтэй
        add("WARN", chk, f"events.json-ийн шатахууны үнэ ҮСХ-оос >5% зөрнө {len(bad)}: " + "; ".join(bad[:5]) + " — засах эсвэл «⚠»-ээр тэмдэглэх (Өгөгдлийн инженер)")   # WARN
    else:                                                                      # бүгд таарсан
        add("PASS", chk, f"сүүлийн 60 хоногийн үйл явдлын Евро/АИ-92 үнэ {n} ширхэг ҮСХ-той ±5%-д таарна")   # PASS


EN_PANES = ("dash", "prices", "house")                                         # 83: шалгах табууд (Ханш, Үнэ, Байр)
EN_OK = {"USD", "CNY", "EUR", "RUB", "MNT", "JPY", "KRW", "GBP", "Brent", "RMSE", "CSV", "JSON", "xlsx", "WTI"}   # 83: зөвшөөрсөн нэр томьёо (валютын код, Brent, RMSE, файлын төрөл)
EN_TOK_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:\s+[A-Z][a-z]+)?")   # 83: латин үг (+ «Pink Sheet» шиг дараагийн том үсэгтэй үг)
EN_PAREN_RE = re.compile(r"[А-Яа-яӨөҮүЁё][^()\n]{0,40}\(\s*$")                # 83: «Дундаж алдаа (» — монгол тайлбарын араас хаалтанд бол тайлбартай гэж үзнэ
EN_CTX = {"Excel": re.compile(r"^Excel(?:\s*\(\.xlsx\)|-д)")}                  # 83: «Excel (.xlsx)» товч, «Excel-д нээгдэнэ» зөвшөөрнө; «сүүлийн Excel файл» → WARN


def english_check(store):                                                      # 83-р шалгалт
    """83. Ханш/Үнэ/Байр табын харагдах текст + popup-д иргэнд ойлгогдохгүй англи үг / түүхий код (DFEDTARU, Pink Sheet, тайлбаргүй MAE, PMI, «Excel файл») → WARN (R40-9). Зөвшөөрөл: EN_OK, 1 үсэг (R², z), домэйн, монгол үгийн араас хаалтанд «(MAE)»."""
    chk = "83.english"                                                         # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                        # pane текст, popup
    if not any(T.get(p) for p in EN_PANES):                                    # текст цуглаагүй
        add("WARN", chk, "Ханш/Үнэ/Байр табын текст цуглаагүй — шалгаж чадсангүй"); return   # WARN
    hits, n = {}, 0                                                            # олдвор (үг → (pane, контекст)), шалгасан латин үгийн тоо
    for p in EN_PANES:                                                         # таб бүр
        x = X.get(p) or {}                                                     # энэ табын popup
        for src, body in (("", T.get(p, "")), ("popup", "\n".join(x.get("why", [])))):   # харагдах текст ба popup
            masked = URL_MASK_RE.sub(lambda m: " " * len(m.group(0)), body)    # холбоос/домэйныг зайгаар далдална (байрлал хэвээр)
            for m in EN_TOK_RE.finditer(masked):                               # латин үг бүр
                w = m.group(0)                                                 # үг (эсвэл 2 үгийн хэллэг)
                w1 = w.split()[0]                                              # эхний үг
                n += 1                                                         # тоолно
                if len(w) == 1 or w1 in EN_OK and " " not in w:                # 1 үсэг эсвэл зөвшөөрсөн үг
                    continue                                                   # алгасна
                if w1 in EN_OK:                                                # «Brent Crude» мэт — эхний үг зөвшөөрөгдсөн
                    continue                                                   # алгасна
                if w1 in EN_CTX and EN_CTX[w1].match(masked[m.start():m.start() + 20]):   # зөвшөөрсөн хэллэг («Excel (.xlsx)»)
                    continue                                                   # алгасна
                if EN_PAREN_RE.search(masked[max(0, m.start() - 45):m.start()]) and masked[m.end():m.end() + 2].lstrip().startswith(")"):   # «Дундаж алдаа (MAE)» — тайлбартай
                    continue                                                   # алгасна
                if w not in hits:                                              # үг бүрийг нэг л удаа
                    ctx = re.sub(r"\s+", " ", body[max(0, m.start() - 30):m.end() + 15]).strip()   # эргэн тойрны текст
                    hits[w] = (p + (f" ({src})" if src else ""), ctx)          # бүртгэнэ
    if hits:                                                                   # олдсон
        ex = [f"{w} [{p}: «…{c}…»]" for w, (p, c) in list(hits.items())[:None if VERBOSE else 10]]   # ихдээ 10 жишээ (-v бол бүгд)
        add("WARN", chk, f"{len(hits)} тайлбаргүй англи үг/код ({n} латин үг шалгав): " + "; ".join(ex) + " — монголоор бичих, хасах эсвэл «Монгол (EN)» хэлбэрээр тайлбарлах (UX, R40-9)")   # WARN
    else:                                                                      # алга
        add("PASS", chk, f"Ханш/Үнэ/Байр + popup-д {n} латин үг шалгав — бүгд зөвшөөрсөн эсвэл тайлбартай")   # PASS


def seasongap_check(store):                                                    # 84-р шалгалт
    """84. analysis.json goods[].season_gap (долоо хоногийн ба сарын жилийн % ≥3 пп зөрсөн бараа) байвал «Үнэ» таб (+popup)-д тэр барааны нэр «улирал»-тай ойрхон (±300 тэмдэгт) бичигдсэн байх ёстой; алга → WARN."""
    chk = "84.seasongap"                                                       # шалгалтын нэр
    try:                                                                       # унших оролдлого
        G = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("goods") or []   # барааны жагсаалт
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    if not any("season_gap" in g for g in G):                                  # түлхүүр хараахан нэмэгдээгүй
        add("PASS", chk, "goods[].season_gap — өгөгдөл хараахан алга (Өгөгдлийн инженер нэмж байна)"); return   # PASS
    gap = [g for g in G if g.get("season_gap")]                                # зөрүүтэй бараа (утга нь true/тоо/dict)
    if not gap:                                                                # зөрүүтэй бараа алга
        add("PASS", chk, f"season_gap түлхүүр {sum('season_gap' in g for g in G)} бараанд бий — ≥3 пп зөрүүтэй бараа алга"); return   # PASS
    X = (store.get("devx") or {}).get("prices") or {}                          # Үнэ табын popup
    txt = "\n".join([(store.get("text") or {}).get("prices", "")] + list(X.get("why", [])))   # Үнэ таб + popup
    if not txt.strip():                                                        # текст цуглаагүй
        add("WARN", chk, "«Үнэ» табын текст цуглаагүй — шалгаж чадсангүй"); return   # WARN
    low = txt.lower()                                                          # жижиг үсгээр
    spots = [m.start() for m in re.finditer(r"улирал|улирлын", low)]           # «улирал»-ын байрлалууд
    miss, ok = [], []                                                          # тайлбаргүй, тайлбартай бараа
    for g in gap:                                                              # зөрүүтэй бараа бүр
        nm = re.sub(r"\s*\(.*?\)", "", str(g.get("name") or g.get("key") or "")).strip()   # «Үхрийн мах (1 кг)» → «Үхрийн мах»
        w0 = (nm.split() or [""])[0].lower()                                   # эхний үг
        stem = w0[:max(4, len(w0) - 2)]                                        # нөхцөлгүй үндэс («үхрийн» → «үхри»)
        found = any(stem and stem in low[max(0, s - 300):s + 300] for s in spots)   # «улирал»-ын ойролцоо нэр бий эсэх
        sg = g.get("season_gap")                                               # зөрүүний утга
        pp = sg.get("pp") if isinstance(sg, dict) else (sg if isinstance(sg, (int, float)) and not isinstance(sg, bool) else None)   # пп (байвал)
        lab = nm + (f" ({pp:+.1f} пп)" if isinstance(pp, (int, float)) else "")   # шошго
        (ok if found else miss).append(lab)                                    # ангилна
    if miss:                                                                   # тайлбаргүй бараа бий
        add("WARN", chk, f"{len(miss)}/{len(gap)} барааны долоо хоног ↔ сарын жилийн % ≥3 пп зөрүүтэй боловч «Үнэ» табад нэрийн ойролцоо «улирал»-ын тайлбар алга: " + ", ".join(miss[:8]) + " (UX)")   # WARN
    else:                                                                      # бүгд тайлбартай
        add("PASS", chk, f"{len(gap)} зөрүүтэй бараа бүгд «улирал»-ын тайлбартай: " + ", ".join(ok[:6]))   # PASS


def expmix_check(store):                                                       # 85-р шалгалт
    """85. analysis.json fx_exp_mix: (a) rows[].contrib_pp-ийн нийлбэр ≈ total_yoy (>1 пп → FAIL, 0.3–1 → WARN); (b) Ханш табын #fx-exp-mix-д нийт % ба мөр бүрийн хувь нэмэр («+16.4») бий эсэх → алга бол WARN; (c) model.json factors-д in_model=false байвал Ханш табад «загварт ордоггүй» бичигдсэн байх → алга бол WARN."""
    chk = "85.expmix"                                                          # шалгалтын нэр
    try:                                                                       # унших оролдлого
        M = json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("fx_exp_mix")   # analysis.json → fx_exp_mix
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    if not isinstance(M, dict) or not M.get("rows"):                           # өгөгдөл алга
        add("WARN", chk, "analysis.json fx_exp_mix.rows алга — шалгасангүй (Өгөгдлийн инженер)"); return   # WARN
    rows, tot = M["rows"], M.get("total_yoy")                                  # мөрүүд, нийт жилийн %
    cps = [r.get("contrib_pp") for r in rows]                                  # хувь нэмрүүд
    if not isinstance(tot, (int, float)) or not all(isinstance(c, (int, float)) for c in cps):   # тоо дутуу
        add("WARN", chk, f"fx_exp_mix.total_yoy / rows[].contrib_pp тоо биш: total={tot}, contrib={cps}")   # WARN
    else:                                                                      # (a) нийлбэр шалгана
        sm = sum(cps); d = abs(sm - tot)                                       # нийлбэр, зөрүү
        frm = (f"{cps[0]:.1f}" + "".join(f" {'+' if c >= 0 else '−'} {abs(c):.1f}" for c in cps[1:]) + f" = {sm:+.1f} пп ↔ нийт {tot:+.1f}%").replace("-", "−")   # томьёо («8.2 + 16.4 − 2.7»)
        lvl = "FAIL" if d > 1 else ("WARN" if d > 0.3 else "PASS")             # >1 FAIL, 0.3–1 WARN
        add(lvl, chk, f"(a) экспортын хувь нэмрийн нийлбэр: {frm} (зөрүү {d:.2f} пп)" + ("" if lvl == "PASS" else " (Өгөгдлийн инженер)"))   # үр дүн
    if "expmix" not in store:                                                  # ажилчин цуглуулж чадсангүй
        add("WARN", chk, "Ханш табыг уншиж чадсангүй — #fx-exp-mix шалгасангүй " + store.get("expmix_err", ""))   # WARN
    else:                                                                      # (b) элемент шалгана
        txt = store.get("expmix")                                              # элементийн текст
        if txt is None:                                                        # элемент алга
            add("WARN", chk, f"(b) #pane-dash #fx-exp-mix алга — нийт экспорт {tot:+.1f}% ба мөр бүрийн хувь нэмэр харагдах ёстой (UX)")   # WARN
        else:                                                                  # элемент бий
            t = txt.replace("−", "-").replace("−", "-")                  # хасах тэмдгийг нэгтгэнэ
            want = [(f"нийт {tot:+.1f}%", [f"{tot:+.1f}", f"{tot:.1f}"])] if isinstance(tot, (int, float)) else []   # нийт %
            want += [(f"{r.get('name')} {r['contrib_pp']:+.1f}", [f"{r['contrib_pp']:+.1f}"]) for r in rows if isinstance(r.get("contrib_pp"), (int, float))]   # мөр бүрийн хувь нэмэр
            miss = [lab for lab, alts in want if not any(a in t for a in alts)]   # дутуу тоо
            if miss:                                                           # дутуу
                add("WARN", chk, f"(b) #fx-exp-mix-д алга: " + ", ".join(miss) + f" — «{txt.strip()[:100]}» (UX)")   # WARN
            else:                                                              # бүгд бий
                add("PASS", chk, f"(b) #fx-exp-mix-д нийт {tot:+.1f}% ба {len(rows)} мөрийн хувь нэмэр бүгд харагдаж байна")   # PASS
    try:                                                                       # (c) model.json унших
        F = json.load(open(MODEL_JSON, encoding="utf-8")).get("factors") or {}   # хүчин зүйлс
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"(c) model.json уншсангүй: {type(e).__name__}"); return   # WARN
    FL = F.values() if isinstance(F, dict) else F                              # dict эсвэл жагсаалт
    out = [str(f.get("name") or "?") for f in FL if isinstance(f, dict) and f.get("in_model") is False]   # загварт ороогүй хүчин зүйлс
    if not out:                                                                # бүгд загварт
        add("PASS", chk, "(c) model.json factors бүгд in_model — «загварт ордоггүй» тайлбар шаардлагагүй"); return   # PASS
    dash = (store.get("dash_full") or "") + "\n" + (store.get("text") or {}).get("dash", "")   # Ханш табын текст (нуугдсан + харагдах)
    if "загварт ордоггүй" in dash.lower():                                     # тайлбар бий
        add("PASS", chk, f"(c) {len(out)} хүчин зүйл загварт ороогүй ({', '.join(out[:4])}) — Ханш табад «загварт ордоггүй» бичигдсэн")   # PASS
    else:                                                                      # тайлбар алга
        add("WARN", chk, f"(c) {len(out)} хүчин зүйл in_model=false ({', '.join(out[:4])}) боловч Ханш табад «загварт ордоггүй» алга (UX)")   # WARN


# ---------- 86. Задаргааны томьёо «X = a + b + …» ба «… = N … ✓» (R41-1) ----------
F86_NUM = r"[+\-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[+\-−]?\d+(?:\.\d+)?"       # энгийн аравтын тоо (1,234.5 / 0.28)
F86_NUM_RE = re.compile(r"(?<![\d.,])(" + F86_NUM + r")(?![\d.]|,\d)(?!\s*%)")   # хувь биш, бүтэн тоо
F86_SPLIT = re.compile(r"\s+([+−\-])\s+")                                     # « + » / « − » гишүүн тусгаарлагч


def f86_terms(seg):                                                            # нэг талыг гишүүдэд задлах
    """«нэр 1.2 + нэр 3.4 − нэр 0.5» → [(+1, '1.2'), (+1, '3.4'), (-1, '0.5')]; тоогүй гишүүн/хувь/×÷ байвал None."""
    if re.search(r"[×÷*/^Φ√<>≥≤%]", seg):                                     # нийлбэр биш (үржих, хуваах, хувь)
        return None                                                            # алгасна
    parts = F86_SPLIT.split(seg)                                               # [гишүүн, тэмдэг, гишүүн, …]
    out, sg = [], 1                                                            # үр дүн, эхний тэмдэг
    for i, t in enumerate(parts):                                              # хэсэг бүр
        if i % 2:                                                              # тэмдэг
            sg = 1 if t == "+" else -1; continue                               # дараагийн гишүүний тэмдэг
        ns = F86_NUM_RE.findall(re.sub(r"\([^()]*\)", " ", t))                 # хаалтын тайлбарыг хасаад тоонууд
        if not ns:                                                             # тоогүй гишүүн → томьёо биш
            return None                                                        # алгасна
        n = ns[-1]                                                             # сүүлийн тоо = утга
        out.append((-sg if n[0] in "−-" else sg, n.lstrip("+−-")))             # тэмдэгтэй хадгална
    return out                                                                 # гишүүд


def f86_val(terms):                                                            # гишүүдийн нийлбэр ба нэгж
    """(нийлбэр, хамгийн бүдүүн орон (10^-dec)) буцаана."""
    tot = sum(sg * float(n.replace(",", "")) for sg, n in terms)              # нийлбэр
    dec = min(len(n.split(".")[1]) if "." in n else 0 for _, n in terms)      # хамгийн цөөн аравтын орон
    return tot, 10 ** -dec                                                     # нийлбэр, сүүлийн оронгийн нэгж


def f86_sum_line(line):                                                        # (a) «X = a + b + …»
    """Нэг томьёоны мөр: зөрүүтэй бол тайлбар текст, таарсан бол «», шалгах боломжгүй бол None."""
    if "бусад" in line.lower() or "≈" in line or line.count("=") != 1:         # «бусад», ойролцоо, гинж → алгасна
        return None                                                            # алгасна
    lhs, rhs = line.split("=")                                                 # хоёр тал
    L, R = F86_NUM_RE.findall(lhs), f86_terms(rhs)                             # зүүн талын тоо, баруун талын гишүүд
    if not L or not R or len(R) < 2:                                           # нийлбэрийн хэлбэр биш
        return None                                                            # алгасна
    x = L[-1]                                                                  # X = зүүн талын сүүлийн тоо
    xs = -1 if x[0] in "−-" else 1                                             # X-ийн тэмдэг
    s, u = f86_val(R)                                                          # a + b + … нийлбэр
    xv, xu = f86_val([(xs, x.lstrip("+−-"))])                                  # X-ийн утга, нэгж
    unit = max(u, xu)                                                          # бүдүүн орон
    if abs(xv - s) > unit + 1e-9:                                              # 1 нэгжээс их зөрүү
        return f"{x} ≠ {' '.join(('+' if g > 0 else '−') + n for g, n in R)} = {s:,.6g}"   # тайлбар
    return ""                                                                  # таарсан


def f86_check_tick(text):                                                      # (b) «… = N … ✓»
    """✓-ийн өмнөх «a ± b = N [→ … M]» хэсгийг шалгана → [(эх текст, тайлбар)], шалгасан тоо."""
    bad, n = [], 0                                                             # зөрүү, шалгасан
    for seg in re.split(r"✓", text)[:-1]:                                     # ✓ бүрийн өмнөх хэсэг
        seg = re.split(r"[\n·;]|\.\s|✓|<br>", seg)[-1]                         # тухайн ✓-ийн өгүүлбэр
        if "=" not in seg:                                                     # тэнцүүгүй → алгасна
            continue                                                           # алгасна
        pre, post = seg.rsplit("=", 1)                                         # сүүлийн «=»-ийн өмнө/дараа
        pre = re.split(r"[:=]", pre)[-1]                                       # «Шалгалт:» г.м. шошгыг хасна
        N = F86_NUM_RE.findall(post.split("→")[0])                             # N = «=»-ийн дараах эхний тоо
        T = f86_terms(pre)                                                     # a ± b ± … гишүүд
        if not N:                                                              # N алга
            continue                                                           # алгасна
        nv, nu = f86_val([(-1 if N[0][0] in "−-" else 1, N[0].lstrip("+−-"))]) # N-ийн утга
        src = seg.strip()[-150:]                                               # тайланд гарах хэсэг
        if T and len(T) >= 2:                                                  # арифметиктай
            n += 1                                                             # тоолно
            s, u = f86_val(T)                                                  # нийлбэр
            if abs(s - nv) > max(u, nu) + 1e-9:                                # 1 нэгжээс их зөрүү
                bad.append((src, f"бодоход {s:,.4g}, бичсэн нь {N[0]} ✓")); continue   # бүртгэнэ
        if "→" in post:                                                        # «= N → … M ✓» — N ба M ижил байх ёстой
            M = F86_NUM_RE.findall(post.split("→")[-1])                        # сумны дараах тоонууд
            M = [m for m in M if not re.fullmatch(r"(19|20)\d\d", m)]          # оныг хасна
            if M:                                                              # M олдсон
                n += 1                                                         # тоолно
                mv, mu = f86_val([(-1 if M[-1][0] in "−-" else 1, M[-1].lstrip("+−-"))])   # M-ийн утга
                if abs(mv - nv) > max(nu, mu) + 1e-9:                          # таарахгүй ч ✓ тавьсан
                    bad.append((src, f"{N[0]} ≠ {M[-1]}, гэтэл ✓ тавьсан"))     # бүртгэнэ
    return bad, n                                                              # үр дүн


F86_SELFTEST = [                                                               # (мөр, зөрүү гарах ёстой эсэх) — (a)
    ("Нийт зарлага 30.3 = Урсгал 25.1 + Хөрөнгийн 5.2", False),                # зөв
    ("Нийт зарлага 30.3 = Урсгал 25.1 + Хөрөнгийн 5.0", True),                 # 0.2 зөрүү
    ("Нийт 30.3 = А 25.1 + бусад 5.0", None),                                  # «бусад» → алгасна
    ("Хүн ам 3,591,120 = Хот 2,000,000 + Хөдөө 1,591,120", False),             # таслалтай бүхэл
]                                                                              # жагсаалт төгсөв
F86_TICK_TEST = [                                                              # (текст, зөрүү гарах ёстой эсэх) — (b)
    ("Шалгалт: 33.40 + 0.79 + 1.23 = 35.42 их наяд ₮ ✓", False),               # зөв
    ("1992 оны өр 0.28 + шинээр авсан 20.17 − төлсөн 8.73 = 11.72 тэрбум $ → 2025 оны бодит өр 11.40 тэрбум $ ✓", True),   # R41-1
    ("1992 оны өр 0.28 + шинээр авсан 2.10 − төлсөн 0.96 = 1.83 тэрбум $ ✓", True),   # нийлбэр 1.42
]                                                                              # жагсаалт төгсөв


def formula86_check(store):                                                    # 86-р шалгалт
    """86. (a) задаргааны .formula «X = a + b + …» (энгийн аравтын тоо, «бусад»/«≈»-гүй) — нийлбэр X-ээс сүүлийн оронгийн 1 нэгжээс их зөрвөл WARN; (b) «… = N … ✓» мөрийн арифметик / «→ M ✓» таарахгүй бол WARN (R41-1)."""
    chk = "86.formula"                                                         # шалгалтын нэр
    st = [l for l, w in F86_SELFTEST if (lambda r: (None if r is None else bool(r)) != w)(f86_sum_line(l))]   # (a) өөрийн тест
    st += [t for t, w in F86_TICK_TEST if bool(f86_check_tick(t)[0]) != w]     # (b) өөрийн тест
    if st:                                                                     # задлагч эвдэрсэн
        add("WARN", chk, f"өөрийн тест {len(st)} жишээнд буруу: " + " | ".join(x[:60] for x in st[:3]))   # WARN
    items = store.get("drill_items") or []                                     # задаргааны түвшнүүд
    na, bad_a, seen = 0, [], set()                                             # шалгасан, зөрүү, давхардал
    for p, path, forms, _ in items:                                            # түвшин бүр
        for f in forms:                                                        # томьёо бүр
            for line in re.split(r"\n", f):                                    # мөр бүр
                r = f86_sum_line(line)                                         # шалгана
                if r is None:                                                  # хэлбэр биш
                    continue                                                   # алгасна
                na += 1                                                        # тоолно
                if r and (p, line) not in seen:                                # зөрүүтэй, шинэ
                    seen.add((p, line)); bad_a.append(f"{p} › {path[:50]}: «{line.strip()[:110]}» — {r}")   # бүртгэнэ
    nb, bad_b, seen = 0, [], set()                                             # (b) шалгасан, зөрүү, давхардал
    srcs = [(p, t) for p, fs in (store.get("pane_formulas") or {}).items() for t in fs]   # pane-ийн бүх .formula
    srcs += [(p, t) for p, _, _, t in items]                                   # задаргааны текст
    for p, t in srcs:                                                          # эх бүр
        if "✓" not in t:                                                      # ✓-гүй → алгасна
            continue                                                           # алгасна
        b, k = f86_check_tick(t)                                               # шалгана
        nb += k                                                                # тоолно
        for s, why in b:                                                       # зөрүү бүр
            if (p, s) not in seen:                                             # давхардуулахгүй
                seen.add((p, s)); bad_b.append(f"{p}: «{s[-110:]}» — {why}")    # бүртгэнэ
    if not items:                                                              # задаргаа уншаагүй
        add("WARN", chk, "задаргааны түвшин уншигдсангүй — (a)-г шалгаж чадсангүй")   # WARN
    for i, b in enumerate(bad_a[:6]):                                          # (a) зөрүү
        add("WARN", chk, (f"задаргааны томьёо {len(bad_a)}/{na} зөрүүтэй — " if i == 0 else "") + b)   # WARN
    for i, b in enumerate(bad_b[:6]):                                          # (b) зөрүү
        add("WARN", chk, (f"«= N ✓» {len(bad_b)}/{nb} таарахгүй (R41-1) — " if i == 0 else "") + b)   # WARN
    if items and na and not bad_a:                                             # (a) бүгд зөв
        add("PASS", chk, f"задаргааны {na} томьёо (X = a + b + …, ±сүүлийн оронгийн 1 нэгж) бүгд таарсан")   # (a) PASS
    elif items and not na:                                                     # (a) нэг ч томьёо задлагдсангүй
        add("WARN", chk, "задаргаанаас «X = a + b + …» томьёо нэг ч задлагдсангүй — задлагчаа шалга")   # WARN
    if nb and not bad_b:                                                       # (b) бүгд зөв
        add("PASS", chk, f"{nb} «= N ✓» мөрийн арифметик бүгд таарсан (R41-1)")   # (b) PASS


def suffix_check(store):                                                       # 74-р шалгалт
    """74. Хуудасны харагдах текст (+popup)-д ₮ болон тоо/огнооны араас буруу нөхцөл («₮-аас», «29-ны», «12-наас») → WARN (эхний удаа, хуурамч олдвор харах) (R37-5)."""
    chk = "74.suffix"                                                          # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                        # pane текст, popup
    if not T:                                                                  # текст цуглаагүй
        add("WARN", chk, "хуудасны текст цуглаагүй — шалгаж чадсангүй"); return   # WARN
    hits, n = {}, 0                                                            # олдвор (хэлбэр → (pane, контекст)), шалгасан тоо
    for p, t in T.items():                                                     # pane бүр
        if p in CODE_PANES:                                                    # код/баримт табыг алгасна
            continue                                                           # алгасна
        body = t + "\n" + "\n".join((X.get(p) or {}).get("why", []))           # текст + popup
        for m in TUGSUF_RE.finditer(body):                                     # ₮-ийн араас
            n += 1                                                             # тоолно
            good, want = suf_ok(m.group(2), "өө", True)                        # төгрөг → -өөс / -ийн
            if not good:                                                       # буруу
                hits.setdefault(f"₮-{m.group(2)} → ₮{want}", (p, body[max(0, m.start() - 25):m.end() + 10].replace("\n", " ")))   # жишээ
        for m in PCTSUF_RE.finditer(body):                                     # %-ийн араас
            n += 1                                                             # тоолно
            good, want = suf_ok(m.group(2), "иа", True)                        # хувь → -иас / -ийн
            if not good:                                                       # буруу
                hits.setdefault(f"%-{m.group(2)} → %{want} (хувь)", (p, body[max(0, m.start() - 25):m.end() + 10].replace("\n", " ")))   # жишээ
        for m in NUMSUF_RE.finditer(body):                                     # тооны араас
            w = mn_last_word(m.group(1))                                       # сүүлийн дуудагдах үг
            if w is None:                                                      # тэг — алгасна
                continue                                                       # алгасна
            n += 1                                                             # тоолно
            good, want = suf_ok(m.group(2), MN_NUM_ABL[w], w in MN_NUM_FRONT, w in MN_NUM_LONG)  # дүрмээр шалгана
            if not good:                                                       # буруу
                hits.setdefault(f"{m.group(1)}-{m.group(2)} → {want} ({MN_NUM_WORD[w]})", (p, body[max(0, m.start() - 25):m.end() + 10].replace("\n", " ")))   # жишээ
    if hits:                                                                   # олдсон
        ex = [f"{k} [{p}: «…{c.strip()}…»]" for k, (p, c) in list(hits.items())[:None if VERBOSE else 8]]   # ихдээ 8 жишээ (-v бол бүгд)
        add("FAIL" if SUFFIX_FAIL else "WARN", chk, f"{len(hits)} өөр буруу нөхцөл ({n} тоо/₮/% + нөхцөл шалгав): " + "; ".join(ex) + f" (R37-5; SUFFIX_FAIL={SUFFIX_FAIL})")   # SUFFIX_FAIL тугаар FAIL / WARN
    else:                                                                      # алга
        add("PASS", chk, f"{n} тоо/₮/% + нөхцөлд эгшиг зохицлын алдаа алга")   # PASS


def sign_check(store):                                                      # 25-р шалгалт
    """25. Таб бүрийн харагдах текст (+ popup, + сэлгэх товч дарсны дараах текст)-д «+−», «+-», «−-», «--» (тооны өмнө), «++» → FAIL; «A + −B» → WARN."""
    chk = "25.sign"                                                          # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                      # pane текст, popup
    hits, sp = [], []                                                          # наалдсан, зайтай олдвор
    for p, t in T.items():                                                     # pane бүрээр
        if p in CODE_PANES:                                                    # код/баримт табыг алгасна («--» код байж болно)
            continue                                                           # алгасна
        for src, body in (("", t), (" (popup)", "\n".join((X.get(p) or {}).get("why", [])))):   # текст ба popup
            sign_scan(body, p + src, hits)                                     # наалдсан тэмдэг
            sign_scan(body, p + src, sp, SIGN_SP_RE)                           # зайтай «+ −»
    bh, bs, nclick = store.get("sign_btn", ([], [], 0))                        # товч дарсны дараах олдвор
    hits += bh; sp += bs                                                       # нэгтгэнэ
    uniq = lambda L: list({(p.split(" [")[0], s): (p, s) for p, s in reversed(L)}.values())[::-1]   # ижил pane+хэсгийг нэг удаа (эхний товчийг үлдээнэ)
    hits, sp = uniq(hits), uniq(sp)                                            # давхардлыг хасна
    if not hits:                                                               # наалдсан тэмдэг алга
        add("PASS", chk, f"{len(T)} pane + {nclick} товч дарсны дараах текстэд «+−», «--», «++» мэт буруу тэмдэг алга")   # PASS
    for i, (p, s) in enumerate(hits[:10]):                                     # ихдээ 10 жишээ
        pre = f"нийт {len(hits)} — " if i == 0 else ""                         # эхний мөрөнд нийт тоо
        add("FAIL", chk, f"{pre}{p}: «…{s}…»")                                 # FAIL
    if sp:                                                                     # «A + −B» бичлэг
        ex = sorted({p for p, _ in sp})                                        # хаана
        add("WARN", chk, f"«A + −B» бичлэг {len(sp)} газар ({', '.join(ex)}), жишээ: «…{sp[0][1]}…» — «A − B» гэж бичвэл ойлгомжтой")   # нэг мөр WARN


# ---------- 20. Нэгж ба цэг таслалын бичлэг («мян₮», «Цахилгаан,хий») ----------
CYR = "А-Яа-яӨөҮүЁё"                                                          # кирилл үсгийн бүлэг
UNIT_RES = [                                                                 # (нэр, хэв маяг) — иргэнд харагдах ёсгүй товчлол/бичлэг
    ("«мян₮» → «мянган ₮»", re.compile(r"мян\.?\s?₮")),                       # «мян₮», «мян ₮», «мян.₮»
    ("таслалын дараа зай алга", re.compile(rf"(?<=[{CYR}]),(?=[{CYR}])")),    # «Цахилгаан,хий» → «Цахилгаан, хий»
]


def units_check(store):
    """20. Хуудасны харагдах текст (+popup) ба data/analysis.json-д «мян₮», зайгүй таслалтай кирилл үг байгаа эсэх → WARN (тоо + ≤3 жишээ)."""
    chk = "20.units"                                                         # шалгалтын нэр
    T, X = store.get("text", {}), store.get("devx", {})                      # pane текст, popup/товч
    srcs = []                                                                # (хаана, текст) жагсаалт
    for p, t in T.items():
        if p in CODE_PANES:                                                  # код/баримт табыг алгасна
            continue
        srcs.append((p, t))                                                  # харагдах текст
        srcs.append((p + " (popup)", "\n".join((X.get(p) or {}).get("why", []))))   # «яаж бодсон» popup
    try:
        A = json.load(open(os.path.join(DATA_DIR, "analysis.json"), encoding="utf-8"))   # өгөгдлийн файл
        srcs += [("analysis.json:" + kp, s) for kp, s in json_strings(A)]    # бүх текст утга, түлхүүр
    except Exception as e:                                                   # уншиж чадсангүй
        add("WARN", chk, f"data/analysis.json уншсангүй: {type(e).__name__}")
    for name, rg in UNIT_RES:                                                # хэв маяг бүрээр тусад нь
        n, ex, seen = 0, [], set()                                           # нийт тоо, жишээ, давтагдсан жишээ
        for where, body in srcs:
            for m in rg.finditer(body):
                n += 1                                                       # тоолно
                e = re.sub(r"\s+", " ", body[max(0, m.start() - 20):m.end() + 15]).strip()   # эргэн тойрны текст
                if e not in seen and len(ex) < 3:                            # ижил жишээг давтахгүй, ≤3
                    seen.add(e); ex.append(f"{where}: «…{e}…»")
        if n:                                                                # олдсон → WARN
            add("WARN", chk, f"{name}: {n} газар — " + " | ".join(ex))
        else:                                                                # алга → PASS
            add("PASS", chk, f"{name}: 0 (хуудас + popup + analysis.json)")


# ---------- Гол урсгал ----------
# ---------- 15. Текстийн цэвэр байдал (QA: «-0», давхардсан үг, дотоод түлхүүр, түүхий улирлын огноо, хувийн нийлбэр) ----------
NEG0_RE = re.compile(r"(?:(?<=\s)|^)[-−]0(?:\.0+)?(?=\s|%|$| пп)", re.M)        # «-0», «−0.0%» — тэг тэмдэгтэй харагдах ёсгүй
DUPW_RE = re.compile(r"(?<![А-Яа-яӨөҮүЁё])([А-Яа-яӨөҮүЁё]{3,}(?: [А-Яа-яӨөҮүЁё]{3,})?) (?:\([^)\n]{1,25}\) )?\1(?![А-Яа-яӨөҮүЁё])")   # «үнэтэй үед (6-р сар) үнэтэй үед», «үг үг» — шууд давхардал
KEY_RE = re.compile(r"(?<![\w/.\-])[a-z]{3,}_[a-z_]{3,}(?![\w/.\-])")          # «unitemized_state» мэт дотоод JSON түлхүүр
RAWQ_RE = re.compile(r"\(\d{4}-[1-4]\)|\b\d{4}-[1-4] улирал")                    # «(2026-3)», «2026-3 улирал» — «2026 оны III улирал» гэж бичих ёстой
DUP_OK = {"аль", "өөр", "шат", "сар", "жил", "бага", "том", "янз", "нэг", "хоёр", "олон", "хэд", "ойр"}   # зөв давталтууд (аль аль, өөр өөр, шат шат...)
SHARE_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)% / (\d{1,3}(?:\.\d+)?)%(?![\d])")  # «80.8% / 20%» — 2 хэсгийн хувь


def text_hygiene(store):
    """Компьютер+цайвар горимын pane текстээс дэлгэцийн жижиг алдааг хайна. Загварын (template) засвар хүлээгдэж буй тул WARN."""
    T = store.get("text", {})                                                # {pane: текст}
    found = 0                                                                # олдсон тоо
    for p, t in T.items():
        if p in CODE_PANES:                                                  # код/арга зүйн табыг алгасна
            continue
        checks = [("«-0» тэмдэгтэй тэг", NEG0_RE), ("ижил үг давхардсан", DUPW_RE),
                  ("дотоод түлхүүр харагдаж байна", KEY_RE), ("улирлын огноо түүхий (YYYY-Q)", RAWQ_RE)]
        for name, rg in checks:
            ms = [m for m in rg.finditer(t) if not (rg is DUPW_RE and m.group(1).lower() in DUP_OK)]   # монгол хэлний давталт (аль аль, өөр өөр)-ыг алгасна
            if ms:
                found += 1
                ex = re.sub(r"\s+", " ", t[max(0, ms[0].start() - 35):ms[0].end() + 15])   # эхний жишээ
                add("WARN", "15.text", f"{p}: {name} ×{len(ms)} — «…{ex}…»")
        cm = re.findall(r"(?:^|\s)//\s?(?:R\d|[А-Яа-яӨөҮү])", t)                      # JS тайлбар (// …) текст болж гарсан эсэх
        if cm:
            found += 1
            add("FAIL", "15.text", f"{p}: кодын тайлбар «// …» дэлгэцэнд харагдаж байна ×{len(cm)} (template literal дотор // бичсэн)")
        for m in SHARE_RE.finditer(t):                                       # 2 хэсгийн хувь 100 болох ёстой
            a, b = float(m.group(1)), float(m.group(2))
            if 60 <= a + b <= 140 and abs(a + b - 100) > 0.6:                # хуваарилалт гэж үзэх хүрээ
                found += 1
                add("WARN", "15.text", f"{p}: «{m.group(0)}» нийлбэр {a + b:.1f}% ≠ 100%")
    if not found:
        add("PASS", "15.text", f"{len(T)} pane-д «-0», давхардсан үг, дотоод түлхүүр, түүхий улирал, хувийн нийлбэрийн алдаа алга")


# ---------- 16. analysis.json-ийн дотоод уялдаа (QA: суурь холилдох, шошго–утга, эх сурвалж) ----------
OFFICIAL_LINK_RE = re.compile(r"(parliament\.mn|gov\.mn|legalinfo\.mn|1212\.mn|mongolbank\.mn|audit\.mn)")   # албан домэйн


def data_invariants():
    """Хөтөчгүй, хурдан: analysis.json-ийн тоонууд өөр хоорондоо (ба шошготойгоо) таарч байгааг шалгана."""
    Phi = lambda z: 0.5 * (1 + __import__("math").erf(z / 2 ** 0.5))        # хэвийн тархалтын CDF
    ln = __import__("math").log                                              # натурал логарифм
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))       # репо
    try:
        A = json.load(open(os.path.join(root, "data", "analysis.json"), encoding="utf-8"))
        M = json.load(open(os.path.join(root, "data", "model.json"), encoding="utf-8"))
    except Exception as e:
        add("FAIL", "16.data", f"analysis.json/model.json уншсангүй: {e}"); return
    bad, ok = [], 0                                                          # (түвшин, мессеж), амжилт
    spot = (A.get("fx_spot") or {}).get("usd")                               # өнөөдрийн ханш
    rm = M.get("rmse_pct")                                                   # 12 сарын σ, %
    # 16а. «Одоогийнхоос чангарах магадлал» = P(ханш_h < өнөөдрийн ханш) — суурь сарын дунджаар биш
    if spot and rm:
        for r in A.get("fx_prob", []):
            sig = rm / 100 * (r["months"] / 12) ** 0.5                       # h сарын σ
            exp = 100 * Phi((ln(spot) - ln(r["center"])) / sig)              # хүлээгдэх магадлал
            if abs(exp - r["p_stronger"]) > 0.8: bad.append(("FAIL", f"fx_prob {r['months']} сар: p_stronger {r['p_stronger']} ≠ өнөөдрийн ханшаар {exp:.1f}"))
            else: ok += 1
    else:
        bad.append(("WARN", "analysis.json-д fx_spot алга — «өнөөдрөөс» тооцоог шалгаж чадсангүй"))
    # 16б. Хадгаламж: тэнцэх ханш = өнөөдрийн ханш × (1+тэнцэх %), магадлал нь тэр ханшаар
    D = ((A.get("finance") or {}).get("deposit")) or {}
    if D and spot and rm:
        be_usd = spot * (1 + D["breakeven_fx"] / 100)                        # тэнцэх ханш
        p_exp = 100 * (1 - Phi((ln(be_usd) - ln(M["usd_base"] * (1 + M["forecast_pct"] / 100))) / (rm / 100)))
        if abs(p_exp - D["p_fx_wins"]) > 1.5: bad.append(("FAIL", f"deposit.p_fx_wins {D['p_fx_wins']} ≠ {p_exp:.0f} (тэнцэх {be_usd:,.0f}₮ > таамаг)"))
        else: ok += 1
    # 16в. «Импортын X% нь дизель» = дизель ÷ бүх шатахууны импорт (хүснэгтийн сүүлийн мөр)
    F = A.get("fuel_cpi") or {}
    yrs = ((F.get("imp") or {}).get("years")) or []
    if yrs and F.get("imp_share") is not None:
        y = yrs[-1]; tot = sum(y.get(k) or 0 for k in ("dz", "pt", "jet", "maz"))   # нийт импорт
        exp = 100 * (y.get("dz") or 0) / tot if tot else None
        if exp is None or abs(exp - F["imp_share"]) > 0.3: bad.append(("FAIL", f"fuel_cpi.imp_share {F['imp_share']} ≠ дизель/нийт {exp and round(exp, 1)}"))
        elif F.get("imp_dz") is not None and round(F["imp_dz"]) != round(y.get("dz") or 0): bad.append(("WARN", f"imp_dz {F['imp_dz']} ба хүснэгт {y.get('dz')} өөр бүхэлжинэ"))
        else: ok += 1
    # 16г. Батлагдсан төсвийн мөрийн холбоос албан эх сурвалж байх
    for r in ((A.get("state") or {}).get("rows")) or []:
        if r.get("kind") == "approved":
            if r.get("src") and not OFFICIAL_LINK_RE.search(r["src"]): bad.append(("FAIL", f"state.rows {r['year']} src албан бус: {r['src'][:60]}"))
            else: ok += 1
    # 16д. 2027 төсвийн зарлагын бүтэц (урсгал/хөрөнгийн) 100% болох ёстой — budget2027.json (судлаач/өгөгдлийн эзэмшил) → WARN
    try:
        B = json.load(open(os.path.join(root, "data", "budget2027.json"), encoding="utf-8"))
        tot = sum(x[2] for x in B.get("struct", []))                         # хувийн нийлбэр
        if B.get("struct") and abs(tot - 100) > 0.6: bad.append(("WARN", f"budget2027.struct хувийн нийлбэр {tot:.1f}% ≠ 100 (хэсгүүдийн дүн {sum(x[1] for x in B['struct']):.2f} их наяд ₮ — нийт зарлагаас их; docs/qa_findings.md)"))
        else: ok += 1
    except Exception:
        pass
    # 16е. Ахмад 65+ (2025): төсөөллийн суурь ба бодит пирамид — 5%-иас их зөрвөл дэлгэц хоёуланг нь шошготой харуулах ёстой
    O = ((A.get("demo") or {}).get("outlook")) or {}
    act = (O.get("actual") or {}).get("old"); prj = (O.get("old") or {}).get("2025")
    if act and prj and abs(prj / act - 1) > 0.05:
        lbl = str(O.get("old_label") or "")                                  # өгөгдлийн инженерийн шошго («төсөөллийн суурь …»)
        if re.search(r"төсөөл", lbl):                                        # шошго нь төсөөллийн суурь гэдгийг хэлж байвал зөрүү үнэн, шударга
            ok += 1                                                          # PASS-д тоолно
        else:                                                                # шошгогүй → уншигч 2 өөр тоог ялгахгүй
            bad.append(("WARN", f"demo.outlook.old[2025]={prj:,} (ҮСХ төсөөлөл) ≠ бодит пирамид {act:,} ({100 * (prj / act - 1):+.1f}%) — demo.outlook.old_label («төсөөллийн суурь» шошго) алга (docs/qa_findings.md)"))   # WARN
    for lvl, m in bad:
        add(lvl, "16.data", m)
    if not any(l == "FAIL" for l, _ in bad):
        add("PASS", "16.data", f"analysis.json дотоод уялдаа: {ok} шалгалт OK (ханшийн суурь, хадгаламж, импортын хувь, төсвийн эх сурвалж, ахмадын төсөөллийн шошго)")


# ---------- 15.links. Аюултай / https биш холбоос (хуудас + data/*.json) ----------
LINKS_JS = """()=>[...document.querySelectorAll('a[href]')].map(a=>{            // бүх <a href> (бүх pane)
  const p=a.closest('.pane'); return [p?p.id.replace(/^pane-/,''):'(pane гадна)', a.getAttribute('href')||''];})"""  # [pane, түүхий href]
BAD_SCHEME_RE = re.compile(r"^\s*(javascript|data)\s*:", re.I)                 # javascript: / data: эхлэлтэй href → FAIL
JS_URL_RE = re.compile(r"javascript\s*:", re.I)                                # data/*.json текст доторх javascript: URL


# ---------- 90. Хожуу ачаалал (7.perf): index.html-ийн ftree_lazy ⇒ data/ftree.json бүрэн, Төр табын үеийн сонголт ----------
def built_html():                                                              # 7.perf / 90: бүтээгдсэн index.html-ийн зам
    """SITE_HTML (HTML_PATH) байвал түүнийг, үгүй бол репогийн index.html-ийг буцаана."""
    if os.path.exists(HTML_PATH):                                              # орчноор өгсөн/анхдагч зам байгаа
        return HTML_PATH                                                       # түүнийг
    return os.path.join(REPO, "index.html")                                    # репогийн үндэс дэх нийтийн хуудас


async def worker_lazy(browser, tabs, store):                                   # 90: Төр табыг нээж бүрэн мод ирсний дараах үеийн сонголтыг уншина
    """90. pane-state-ийг нээж (goto_tab → lazy_wait) loadFtree-ийн төлөв, «🧱» картын үеийн товчнуудыг (data-stp) store['lazy']-д хадгална; pane-bx-ийн «⏳» үлдсэн эсэхийг мөн шалгана."""
    ctx, page = await new_page(browser, DESK, "light")                        # тусдаа хуудас
    try:
        g = next((g for q, g in tabs if q == "state"), None)                   # state табын бүлэг
        if not await goto_tab(page, "state", g):                               # таб нээгдсэнгүй
            store["lazy_err"] = "pane-state нээгдсэнгүй"; return               # дараа нь WARN
        R = await page.evaluate("""()=>({stp:[...document.querySelectorAll('#pane-state .st-per button[data-stp]')].map(b=>b.dataset.stp),   // үеийн товчнууд
            yrs:[...document.querySelectorAll('#st-years-top button')].map(b=>(b.innerText||'').trim()),                                     // дээд оны сонголт
            pend:/⏳\\s*ачаалж байна/.test(document.getElementById('pane-state')?.textContent||''),                                          // «⏳» үлдсэн эсэх
            n:Object.keys((typeof AN!=='undefined'&&AN?.state?.ftree)||{}).length})""")   # хуудсан дахь модны үеийн тоо
        R["st"] = getattr(page, "_lazy", None)                                 # loadFtree-ийн төлөв (ok/err/timeout/full)
        g2 = next((g for q, g in tabs if q == "bx"), None)                     # bx табын бүлэг
        if g2 is not None and await goto_tab(page, "bx", g2):                  # Төсвийн өгөгдөл таб нээгдсэн
            R["bx_pend"] = await page.evaluate("()=>/⏳\\s*ачаалж байна/.test(document.getElementById('pane-bx')?.textContent||'')")   # «⏳» үлдсэн эсэх
        store["lazy"] = R                                                      # хадгална
    except Exception as e:                                                     # алдаа → дараа нь WARN
        store["lazy_err"] = f"{type(e).__name__}: {str(e)[:100]}"              # алдааг хадгална
    finally:                                                                   # үргэлж
        await ctx.close()                                                      # context хаана


def lazy_check(store):                                                         # 90-р шалгалт
    """90. Бүтээгдсэн index.html-д "ftree_lazy": true бол data/ftree.json байх, задрах, analysis.json state.ftree-ийн бүх үеийг агуулах ёстой (алга бол FAIL); Төр таб нээгдсэний дараа «🧱» картын үеийн товч = analysis.json-ийн үеүүд (зөрвөл FAIL); loadFtree алдсан/«⏳» үлдсэн бол FAIL."""
    chk = "90.lazy"                                                            # шалгалтын нэр
    hp = built_html()                                                          # бүтээгдсэн хуудас
    try:                                                                       # хуудсыг унших
        H = open(hp, encoding="utf-8").read()                                  # index.html
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"{hp} уншсангүй: {type(e).__name__}"); return        # WARN
    lazy = bool(re.search(r'"ftree_lazy"\s*:\s*true', H))                     # хөнгөн хувилбар эсэх
    try:                                                                       # шинжилгээний файл
        AS = (json.load(open(ANALYSIS_JSON, encoding="utf-8")).get("state") or {})   # analysis.json → state
    except Exception as e:                                                     # уншиж чадсангүй
        add("WARN", chk, f"analysis.json уншсангүй: {type(e).__name__}"); return   # WARN
    want = sorted((AS.get("ftree") or {}).keys())                              # бүх үе (analysis.json)
    if not lazy:                                                               # бүтэн хувилбар — бүх өгөгдөл хуудсанд
        add("PASS", chk, f"{os.path.basename(hp)}-д ftree_lazy алга — бүх {len(want)} үе хуудсанд шингэсэн"); return   # PASS
    fp = os.path.join(REPO, "data", "ftree.json")                              # хожуу татах файл
    if not os.path.exists(fp):                                                 # файл алга
        add("FAIL", chk, f"index.html ftree_lazy=true боловч data/ftree.json алга — Төр/Төсвийн өгөгдөл таб «⏳»/⚠-д гацна"); return   # FAIL
    try:                                                                       # задлах
        D = json.load(open(fp, encoding="utf-8"))                              # ftree.json
    except Exception as e:                                                     # задарсангүй
        add("FAIL", chk, f"data/ftree.json задарсангүй: {type(e).__name__}: {str(e)[:80]}"); return   # FAIL
    have = set((D.get("ftree") or {}).keys()) if isinstance(D, dict) else set()   # файлд байгаа үеүүд
    miss = [k for k in want if k not in have]                                  # дутуу үеүүд
    if miss:                                                                   # дутуу
        add("FAIL", chk, f"data/ftree.json-д analysis.json state.ftree-ийн {len(miss)} үе алга: {', '.join(miss[:8])}")   # FAIL
    else:                                                                      # бүрэн
        add("PASS", chk, f"data/ftree.json {os.path.getsize(fp) / 1024:.0f} KB, {len(have)} үе ⊇ analysis.json {len(want)} үе" + (", subs_rcp_years бий" if D.get("subs_rcp_years") else ""))   # PASS
    if (AS.get("subs_rcp") or {}).get("years") and not D.get("subs_rcp_years"):   # татаасын он бүрийн задаргаа дутуу
        add("FAIL", chk, "analysis.json state.subs_rcp.years байгаа ч data/ftree.json-д subs_rcp_years алга — Татаасын оны сонголт хоосорно")   # FAIL
    for p, st in LAZY_ISSUES:                                                  # хүлээлтийн асуудлууд (бүх ажилчнаас)
        add("FAIL" if st in ("err", "⏳ үлдсэн") else "WARN", chk, f"pane-{p}: хожуу ачаалал «{st}» — хагас ачаалсан хуудсыг уншсан байж магадгүй")   # FAIL/WARN
    if store.get("lazy_err"):                                                  # ажилчин алдсан
        add("WARN", chk, f"Төр таб уншсангүй: {store['lazy_err']}"); return    # WARN
    R = store.get("lazy") or {}                                                # уншсан үр дүн
    if R.get("st") not in ("ok", None):                                        # loadFtree амжилтгүй
        add("FAIL", chk, f"Төр таб нээхэд loadFtree() «{R.get('st')}» буцаав — data/ftree.json ирсэнгүй")   # FAIL
    if R.get("pend") or R.get("bx_pend"):                                      # «⏳» үлдсэн
        add("FAIL", chk, "Төр/Төсвийн өгөгдөл табд «⏳ ачаалж байна» үлдсэн" + (" (pane-bx)" if R.get("bx_pend") else " (pane-state)"))   # FAIL
    got = sorted(R.get("stp") or [])                                           # хуудсан дахь үеийн товчнууд
    if not got:                                                                # товч олдсонгүй
        add("WARN", chk, "hooks not found: #pane-state .st-per button[data-stp] — үеийн сонголтыг шалгасангүй"); return   # WARN
    if got != want:                                                            # зөрсөн
        add("FAIL", chk, f"Төр табын үеийн сонголт {len(got)} үе ≠ analysis.json {len(want)} үе (дутуу: {', '.join(sorted(set(want) - set(got))[:6]) or '—'}; илүү: {', '.join(sorted(set(got) - set(want))[:6]) or '—'})")   # FAIL
    else:                                                                      # таарсан
        add("PASS", chk, f"Төр таб нээгдсэний дараа үеийн сонголт {len(got)} үе = analysis.json ({got[0]} … {got[-1]})")   # PASS


def links_check(store):
    """Хуудасны <a href>: javascript:/data: → FAIL, гадаад http:// → WARN; data/*.json-д javascript: → FAIL (файлын нэртэй)."""
    import glob                                                              # файлын жагсаалт
    from urllib.parse import urlparse                                        # URL задлах
    chk = "17.links"                                                         # шалгалтын нэр
    bad = False                                                              # FAIL гарсан эсэх
    local = {(urlparse(URL).hostname or "").lower(), "localhost", "127.0.0.1", ""}  # дотоод хостууд (гадаад биш)
    links = store.get("links")                                               # drill ажилчны цуглуулсан холбоос
    if links is None:                                                        # цуглуулж чадаагүй
        add("WARN", chk, f"хуудасны холбоосыг уншиж чадсангүй: {store.get('links_err', 'drill ажилчин дуусаагүй')}")
        links = []                                                           # data шалгалтыг үргэлжлүүлнэ
    danger = [(p, h) for p, h in links if BAD_SCHEME_RE.match(h)]           # аюултай схемтэй
    if danger:                                                               # олдвол FAIL
        bad = True
        add("FAIL", chk, f"javascript:/data: холбоос {len(danger)} — " + " | ".join(f"{p}: {h.strip()[:60]}" for p, h in danger[:3]))
    plain = [(p, h.strip()) for p, h in links if h.strip().lower().startswith("http://")
             and (urlparse(h.strip()).hostname or "").lower() not in local]  # гадаад http:// (https биш)
    if plain:                                                                # олдвол WARN (тоо + 3 жишээ)
        add("WARN", chk, f"https биш гадаад холбоос {len(plain)} — " + " | ".join(f"{p}: {h[:70]}" for p, h in plain[:3]))
    for fp in sorted(glob.glob(os.path.join(DATA_DIR, "*.json"))):           # зөвхөн data/ дээд түвшний json
        name = "data/" + os.path.basename(fp)                                # тайланд харагдах нэр
        try:
            with open(fp, encoding="utf-8") as f:
                raw = f.read()                                               # түүхий текст
            if not JS_URL_RE.search(raw):                                    # түүхийд алга → задлахгүй (хурдан)
                continue
            hits = [kp for kp, s in json_strings(json.loads(raw)) if JS_URL_RE.search(s)]  # аль түлхүүрт
        except Exception as e:                                               # уншиж/задлаж чадсангүй
            add("WARN", chk, f"{name} шалгаж чадсангүй: {type(e).__name__}"); continue
        if hits:                                                             # javascript: URL → FAIL
            bad = True
            add("FAIL", chk, f"{name}: javascript: URL {len(hits)} газар — {', '.join(hits[:3])}")
    if not bad and not plain:                                                # бүгд цэвэр → PASS
        add("PASS", chk, f"{len(links)} холбоос: javascript:/data: 0, гадаад http:// 0; data/*.json-д javascript: алга")


# =====================================================================
# 18. ДИЗАЙНЫ ХАМГААЛАГЧ (design guard) — дүрэм: docs/design_rules.md
# Томьёо: Зөв дизайн = Inter Variable фонт + токены үсгийн хэмжээ + CSS хувьсагчийн өнгө + 390px-д багтах + уншигдах тодрол
#   FAIL: фонт Inter биш / фонт ачаалагдаагүй / 390px хэтэрсэн / тодрол < 3 (≥14px) эсвэл < 4.5 (<14px)
#   WARN: зөвшөөрөгдөөгүй үсгийн хэмжээ, pane доторх inline style (font-size/color/background/padding), зургийн зөрүү > 8%
# =====================================================================
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "design"))   # scripts/design/shoot.py
DESIGN_SIZES = {11, 11.5, 12, 12.5, 13, 13.5, 14, 15, 16, 20, 22, 28}    # зөвшөөрсөн үсгийн хэмжээ (px) — токен --f12..--f28 + туслах
DESIGN_CAP = 700                                                           # нэг табд шалгах текст элементийн дээд тоо (хурд)
FONT_URL = URL.rsplit("/", 1)[0] + "/fonts/inter-cyrillic-wght-normal.woff2"   # орон нутгийн фонт (кирилл)

DESIGN_JS = r"""([sizes,cap,doContrast,doStyle])=>{                          // нэг табын дизайны хэмжилт
  const pane=document.querySelector('.pane.on'); if(!pane) return null;      // нээлттэй pane
  const SZ=new Set(sizes);                                                   // зөвшөөрсөн хэмжээ
  const sel=e=>{let s=e.tagName.toLowerCase();                               // элементийн богино нэр: #эцгийн-id tag#id.class
    if(e.id) s+='#'+e.id; else if(typeof e.className==='string'&&e.className.trim()) s+='.'+e.className.trim().split(/\s+/).slice(0,2).join('.');
    const a=e.parentElement&&e.parentElement.closest('[id]'); return (a&&!e.id?'#'+a.id+' ':'')+s};
  const rgb=c=>{let m=/rgba?\(([^)]+)\)/.exec(c);                            // өнгө → [r,g,b,a]
    if(m){const v=m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);return [v[0],v[1],v[2],v.length>3?v[3]:1]}
    m=/color\(srgb ([^)]+)\)/.exec(c);                                       // color-mix() → color(srgb r g b / a)
    if(m){const v=m[1].split(/[ \/]+/).filter(Boolean).map(parseFloat);return [v[0]*255,v[1]*255,v[2]*255,v.length>3?v[3]:1]}
    return null};                                                            // бусад хэлбэр → мэдэгдэхгүй
  const lum=c=>{const f=x=>{x/=255;return x<=.03928?x/12.92:Math.pow((x+.055)/1.055,2.4)};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};  // гэрэлтэлт
  const bgOf=e=>{const L=[];                                                 // жинхэнэ дэвсгэр: эцгүүдийн өнгийг давхарлана
    for(let x=e;x;x=x.parentElement){const cs=getComputedStyle(x);
      if(cs.backgroundImage&&cs.backgroundImage!=='none') return null;       // градиент/зураг → тооцохгүй
      const bc=cs.backgroundColor, c=rgb(bc);
      if(!c&&bc!=='transparent') return null;                                // oklab()/бусад хэлбэр → тооцохгүй (худал FAIL гаргахгүй)
      if(c&&c[3]>0){L.push(c); if(c[3]>=1) break}}
    let b=[255,255,255]; for(const c of L.reverse()) b=b.map((v,i)=>v*(1-c[3])+c[i]*c[3]); return b};  // доороос дээш холино
  const out={fam:[],sizes:{},inline:{},props:{},con:[],n:0};                 // үр дүн
  const tw=document.createTreeWalker(pane,NodeFilter.SHOW_TEXT);             // бүх текст зангилаа
  const seen=new Set();                                                      // нэг элементийг нэг л удаа
  for(let t=tw.nextNode();t&&out.n<cap;t=tw.nextNode()){
    if(!t.nodeValue.trim()) continue;                                        // хоосон зай
    const e=t.parentElement; if(!e||seen.has(e)) continue; seen.add(e);
    if(e.closest('script,style,noscript,template')) continue;                // харагдахгүй төрөл
    const r=e.getBoundingClientRect(); if(r.width<2||r.height<2||r.right<0) continue;   // харагдахгүй (хураасан, нуусан)
    const cs=getComputedStyle(e); if(cs.visibility==='hidden'||cs.display==='none') continue;
    out.n++;
    const code=e.closest('pre,code,kbd,samp');                               // код блок — моноширин зөвшөөрнө
    if(!code&&!cs.fontFamily.replace(/["']/g,'').startsWith('Inter Variable')) out.fam.push(sel(e)+' → '+cs.fontFamily.slice(0,40));
    const fs=Math.round(parseFloat(cs.fontSize)*2)/2;                        // хэмжээ 0.5px нарийвчлалаар
    if(!code&&!SZ.has(fs)){const o=out.sizes[fs]||(out.sizes[fs]={}); const k=sel(e); o[k]=(o[k]||0)+1}
    const glyph=!/[\p{L}\p{N}]/u.test(t.nodeValue);                        // «■ ●» зэрэг өнгөт тэмдэг = график, бичиг биш
    if(doContrast&&!glyph&&!e.closest('svg')){                               // SVG-д fill хэрэглэдэг тул алгасна
      let fg=rgb(cs.color), bg=bgOf(e); if(!fg||!bg||fg[3]===0) continue;
      let op=1; for(let x=e;x&&x!==document.body;x=x.parentElement) op*=parseFloat(getComputedStyle(x).opacity)||1;  // эцгүүдийн opacity
      const a=fg[3]*op; const f=bg.map((v,i)=>v*(1-a)+fg[i]*a);              // хагас тунгалаг бичгийг дэвсгэртэй холино
      const l1=lum(f),l2=lum(bg),cr=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);   // WCAG тодрол
      const need=parseFloat(cs.fontSize)>=14?3:4.5;                          // том бичиг 3, жижиг 4.5
      if(cr<need) out.con.push({s:sel(e),cr:Math.round(cr*100)/100,fs,t:t.nodeValue.trim().slice(0,28),
        fg:'rgb('+f.map(Math.round)+')',bg:'rgb('+bg.map(Math.round)+')'});
    }
  }
  if(doStyle){                                                               // pane доторх inline style (font-size/color/background/padding)
    const RE=/(?:^|;)\s*(font-size|color|background(?:-color)?|padding(?:-[a-z]+)?)\s*:/gi;
    for(const e of pane.querySelectorAll('[style]')){
      if(e.closest('svg')) continue;                                         // SVG-ийн fill/stroke-ыг тоолохгүй
      const st=e.getAttribute('style')||''; const ps=[...st.matchAll(RE)].map(m=>m[1].toLowerCase().replace(/-(top|bottom|left|right|color)$/,''));
      if(!ps.length) continue;
      const a=e.closest('[id]'); const k=a?'#'+a.id:'(id алга)';             // хамгийн ойрын id
      out.inline[k]=(out.inline[k]||0)+1; for(const p of new Set(ps)) out.props[p]=(out.props[p]||0)+1;
    }
  }
  out.sw=document.documentElement.scrollWidth;                               // хэвтээ өргөн (390px-д хэтрэлт)
  out.wide=[]; if(out.sw>innerWidth+2) for(const e of pane.querySelectorAll('*')){const r=e.getBoundingClientRect();
    if(r.right>innerWidth+2&&r.width>0){out.wide.push(sel(e)+'→'+Math.round(r.right)); if(out.wide.length>3) break}}
  out.fam=[...new Set(out.fam)];
  return out;
}"""   # JS төгсгөл
FONTS_JS = """async()=>{await document.fonts.ready;                              // фонт бүр ачаалагдтал хүлээнэ
  const F=[...document.fonts]; return {status:document.fonts.status,
    failed:F.filter(f=>f.status==='error').map(f=>f.family+' '+(f.unicodeRange||'').slice(0,14)),   // унасан фонт
    inter:F.filter(f=>f.family.replace(/["']/g,'')==='Inter Variable'&&f.status==='loaded').length}}"""   # ачаалагдсан Inter-ийн тоо
MARK_JS = """()=>{document.querySelectorAll('[data-dgf]').forEach(e=>e.removeAttribute('data-dgf'));   // өмнөх тэмдгийг арилгана
  const pane=document.querySelector('.pane.on'); if(!pane) return 0; let n=0;
  for(const e of pane.querySelectorAll('h1,h2,h3,p,td,li,.kpi .v,.sub,b,span')){                  // жинхэнэ зурсан фонтыг шалгах дээж
    if(n>=8) break; const r=e.getBoundingClientRect();
    if(r.width>2&&r.height>2&&!e.closest('pre,code,svg')&&/[а-яөүА-ЯӨҮ0-9a-z]/.test(e.textContent||'')){e.setAttribute('data-dgf','1');n++}}
  return n}"""   # JS төгсгөл


async def used_fonts(cdp):
    """CDP: тэмдэглэсэн элементүүдэд ЖИНХЭНЭ зурсан фонтын глифийн тоо {нэр: глиф}."""
    doc = await cdp.send("DOM.getDocument", {"depth": 0})                   # DOM-ийн үндэс (таб бүрт шинэ)
    q = await cdp.send("DOM.querySelectorAll", {"nodeId": doc["root"]["nodeId"], "selector": "[data-dgf]"})
    tot = {}                                                                 # фонт → глиф
    for nid in q.get("nodeIds", []):
        try:
            r = await cdp.send("CSS.getPlatformFontsForNode", {"nodeId": nid})   # хөтөч ямар фонтоор зурсан
        except Exception:
            continue                                                         # зангилаа алга болсон → алгасна
        for f in r.get("fonts", []):
            tot[f["familyName"]] = tot.get(f["familyName"], 0) + f["glyphCount"]
    return tot


async def worker_design(browser, tabs, theme, store, served):
    """18. Утас (390px) + сэдэв: фонт, хэмжээ, inline style, хэтрэлт, тодрол. Цайвар горимд CDP-ээр жинхэнэ фонтыг шалгана."""
    tag = f"phone-{theme}"                                                   # горимын нэр
    ctx, page = await new_page(browser, PHONE, theme)                       # хуудас
    d = store.setdefault("design", {"fam": {}, "sizes": {}, "inline": {}, "props": {}, "con": [], "wide": {}, "used": {}, "fonts": [], "n": 0})
    try:
        fz = await page.evaluate(FONTS_JS)                                   # фонт ачаалалт
        d["fonts"].append((tag, fz))
        cdp = None                                                           # CDP зөвхөн цайвар горимд (нэг удаа хангалттай)
        if theme == "light" and served:
            cdp = await ctx.new_cdp_session(page)
            await cdp.send("DOM.enable"); await cdp.send("CSS.enable")
        light = theme == "light"                                             # хэмжээ/inline-г нэг л горимд тоолно
        for p, g in tabs:
            if not await goto_tab(page, p, g):                               # таб нээгдээгүй → 1.tab шалгалт мэдэгдэнэ
                continue
            r = await page.evaluate(DESIGN_JS, [sorted(DESIGN_SIZES), DESIGN_CAP, True, light])
            if not r:
                continue
            d["n"] += r["n"]
            if light:
                if r["fam"]:
                    d["fam"][p] = r["fam"]
                for fs, sels in r["sizes"].items():                         # хэмжээ → {selector: тоо}
                    o = d["sizes"].setdefault(fs, {})
                    for k, v in sels.items():
                        o[f"{p}:{k}"] = o.get(f"{p}:{k}", 0) + v
                for k, v in r["inline"].items():
                    d["inline"][f"{p}:{k}"] = v
                for k, v in r["props"].items():
                    d["props"][k] = d["props"].get(k, 0) + v
                if r["sw"] > PHONE["width"] + 2:
                    d["wide"][p] = (r["sw"], r["wide"])
            for c in r["con"]:
                d["con"].append((tag, p, c))
            if cdp:                                                          # жинхэнэ зурсан фонт
                if await page.evaluate(MARK_JS):
                    for k, v in (await used_fonts(cdp)).items():
                        d["used"].setdefault(k, {}).setdefault(p, 0)
                        d["used"][k][p] += v
    finally:
        await ctx.close()


async def worker_visual(browser, tabs, store):
    """18. Зургийн регресс: суурь (/tmp/design_base) байвал одоогийн зургийг авч харьцуулна."""
    import shoot                                                             # scripts/design/shoot.py
    if not os.path.isdir(shoot.BASE_DIR) or not os.listdir(shoot.BASE_DIR):
        store["visual"] = None; return                                       # суурь алга → алгасна
    await shoot.shoot_all(browser, shoot.NOW_DIR, tabs, shoot.QUICK_MODES)   # хурдан: 390 цайвар + 1300 бараан (бүтэн 4 = compare.py)
    store["visual"] = shoot.compare_dirs(modes=shoot.QUICK_MODES)            # [(нэр, %, зөвшөөрсөн)]


def font_served():
    """Орон нутгийн /fonts/*.woff2 сервер дээр байгаа эсэх (байхгүй бол фонтын FAIL-ийг алгасна)."""
    import urllib.request                                                    # энгийн HTTP
    try:
        with urllib.request.urlopen(urllib.request.Request(FONT_URL, method="HEAD"), timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def design_report(store, served):
    """18. Дизайны хэмжилтийг нэгтгэж FAIL/WARN/PASS мөр болгоно; дэлгэрэнгүйг /tmp/design_report.json-д."""
    chk = "18.design"                                                        # шалгалтын нэр
    d = store.get("design")
    if not d:
        add("FAIL", chk, "дизайны ажилчин үр дүн өгсөнгүй"); return
    nf = 0                                                                   # FAIL тоо
    if not served:
        add("WARN", chk, f"фонт сервер дээр алга ({FONT_URL}) — `cp fonts/*.woff2 /home/claude/app/fonts/` хийгээд дахин ажиллуул; фонтын шалгалт алгасав")
    else:
        for tag, fz in d["fonts"]:                                           # document.fonts
            if fz["failed"]:
                add("FAIL", chk, f"[{tag}] фонт ачаалагдсангүй: {', '.join(fz['failed'][:4])}"); nf += 1
            if not fz["inter"]:
                add("FAIL", chk, f"[{tag}] Inter Variable нэг ч файл ачаалагдсангүй (status={fz['status']})"); nf += 1
        for p, fam in d["fam"].items():                                      # computed font-family
            add("FAIL", chk, f"{p}: {len(fam)} элементийн фонт Inter биш — {'; '.join(fam[:4])}"); nf += 1
        used = d.get("used", {})                                             # жинхэнэ зурсан фонт
        tot = sum(sum(v.values()) for v in used.values()) or 1
        inter = sum(sum(v.values()) for k, v in used.items() if k.startswith("Inter"))
        if used and inter / tot < 0.9:
            other = sorted(((k, sum(v.values())) for k, v in used.items() if not k.startswith("Inter")), key=lambda x: -x[1])
            add("FAIL", chk, f"жинхэнэ зурсан глифийн {100*inter/tot:.0f}% л Inter — нөөц фонт: {', '.join(f'{k}×{n}' for k, n in other[:3])}"); nf += 1
    for p, (sw, wide) in d["wide"].items():                                  # 390px хэтрэлт
        add("FAIL", chk, f"{p}: 390px дээр scrollWidth={sw} ({', '.join(wide)})"); nf += 1
    seen = set()                                                             # тодрол (нэг selector-ийг нэг удаа)
    for tag, p, c in sorted(d["con"], key=lambda x: x[2]["cr"]):
        key = (tag, p, c["s"])
        if key in seen:
            continue
        seen.add(key)
        add("FAIL", chk, f"[{tag}] {p}: тодрол {c['cr']} < {'3' if c['fs'] >= 14 else '4.5'} ({c['fs']}px) {c['s']} «{c['t']}» {c['fg']} на {c['bg']}"); nf += 1
    sz = sorted(d["sizes"].items(), key=lambda kv: -sum(kv[1].values()))     # зөвшөөрөгдөөгүй хэмжээ
    if sz:
        parts = []
        for fs, sels in sz[:10]:
            top = sorted(sels.items(), key=lambda x: -x[1])[:2]
            parts.append(f"{fs}px×{sum(sels.values())} ({', '.join(f'{k}×{v}' for k, v in top)})")
        add("WARN", chk, "токены бус үсгийн хэмжээ: " + " | ".join(parts))
    if d["inline"]:                                                          # inline style
        top = sorted(d["inline"].items(), key=lambda x: -x[1])[:10]
        props = ", ".join(f"{k}×{v}" for k, v in sorted(d["props"].items(), key=lambda x: -x[1]))
        add("WARN", chk, f"pane доторх inline style {sum(d['inline'].values())} элемент [{props}] — их нь: " + ", ".join(f"{k}×{v}" for k, v in top))
    vis = store.get("visual")                                                # зургийн регресс
    if "visual" not in store:                                                # --no-visual → алгассан
        pass
    elif vis is None:                                                        # суурь алга
        add("WARN", chk, "зургийн суурь алга — `python3 scripts/design/baseline.py` (зөвшөөрсөн дизайн дээр)")
    else:
        import shoot
        bad = [r for r in vis if r[1] > shoot.LIMIT_PCT and not r[2]]
        for name, pct, _ in bad[:12]:
            add("WARN", chk, f"зураг {name}: суурьтай {pct:.1f}% зөрүү > {shoot.LIMIT_PCT}% — зориуд бол `echo {name.split('_')[0]} >> {shoot.OK_FILE}`, {shoot.NOW_DIR}/{name.split(' ')[0]}.png")
        if not bad:
            add("PASS", chk, f"зураг {len(vis)}: бүгд суурьтай ≤{shoot.LIMIT_PCT}% (эсвэл зөвшөөрсөн)")
    with open("/tmp/design_report.json", "w") as f:                          # бүрэн тайлан
        json.dump(d, f, ensure_ascii=False, indent=1, default=str)
    if not nf:
        add("PASS", chk, f"{d['n']} текст элемент: фонт Inter, 390px хэтрэлтгүй, тодрол OK ({'' if served else 'фонт алгассан; '}дэлгэрэнгүй /tmp/design_report.json)")


async def main():
    t0 = time.time()                                                        # эхлэх цаг
    mt0 = os.path.getmtime(built_html()) if os.path.exists(built_html()) else 0   # шалгалтын өмнөх файлын огноо (SITE_HTML эсвэл репогийн index.html)
    os.makedirs(SHOT_DIR, exist_ok=True)                                     # зургийн хавтас
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--disable-gpu"])           # нэг хөтөч, олон context
        _, probe = await new_page(browser, DESK, "light")                   # табын жагсаалт авах түр хуудас
        tabs = await tab_list(probe)                                         # бүх таб
        await probe.context.close()
        if not tabs:
            add("FAIL", "1.tab", "Нэг ч таб олдсонгүй (.tab[data-p])")
        store = {}                                                           # ажилчдын хуваалцах сав
        served = font_served()                                               # 18: орон нутгийн фонт сервер дээр байгаа эсэх
        half = (len(tabs) + 1) // 2                                          # том ажлыг 2 хувааж хурдасгана
        jobs = [                                                             # зэрэг ажиллах ажилчид
            worker_tabs(browser, tabs[:half], DESK, "light", "desk-light", store),
            worker_tabs(browser, tabs[half:], DESK, "light", "desk-light", store),
            worker_tabs(browser, tabs[:half], PHONE, "light", "phone-light", store),
            worker_tabs(browser, tabs[half:], PHONE, "light", "phone-light", store),
            worker_tabs(browser, tabs, DESK, "dark", "desk-dark", store),
            worker_tabs(browser, tabs, PHONE, "dark", "phone-dark", store),
            worker_drill(browser, tabs, store),
            worker_prices(browser, tabs, store),                             # 17: «Үнэ» хүснэгтийн нэг суурь
            worker_explorer(browser, tabs, store),                           # 23: Өгөгдөл судлаачийн таамаг, NaN, индекс
            worker_sign(browser, tabs, store),                               # 25: сэлгэх товч дарсны дараах буруу тэмдэг
            worker_whypct(browser, tabs, store),                             # 26: popup-ын хувь ↔ дарсан тооны хувь
            worker_siminput(browser, tabs, store),                           # 27: тооцоолуурт сөрөг үнэ оруулах
            worker_fxsrc(browser, tabs, store),                              # 34: «📋 Эх сурвалж» хүснэгтийн ханшийн мөр
            worker_tenderdate(browser, tabs, store),                         # 39: «🆕 Сүүлийн тендерүүд» огнооны дараалал
            worker_simreset(browser, tabs, store),                           # 40: чип / «↺ Одоогийн үнэ» дарахад #sim-fx тэглэгдэх
            worker_loanrate(browser, tabs, store),                           # 41: «хүү өсвөл → зээлийн хүү ≈ X%»
            worker_statebal(browser, tabs, store),                           # 44: Нүүр «🏛 Төр» drill-ийн тэнцлийн томьёо
            worker_fcsame(browser, tabs, store),                             # 46: судлаачийн байрны цуваа ↔ Байр табын таамаг
            worker_r30(browser, tabs, store),                                # 49 + 50: Төр табын 2027 бүтэц, 2026 алдагдлын блок
            worker_tmmore(browser, tabs, store),                             # 52: Тендерийн «+ N захиалагч» дарахад мөр нэмэгдэх
            worker_lazy(browser, tabs, store),                               # 90: Төр табын хожуу ачаалал (data/ftree.json), үеийн сонголт
            worker_fxfc(browser, tabs, store),                               # 53: ханшийн 1 жилийн таамаг Сурах ↔ Тооцоолуур/Нүүр
            worker_realrate(browser, tabs, store),                           # 54: «Бодит хүү» бүх табд нэг утга
            worker_sub_seq(browser, tabs, store),                            # 55 → 75: Татаасын нийлбэр, дараа нь Зарлага ↔ Татаас «Төрийн өмчит» тайлбар (дараалан — зэрэг хуудасны тоог нэмэхгүй)
            worker_pbzero(browser, tabs, store),                             # 56: Магадлалын хугацаа бүрт яг 0%/100%, «0 удаа»
            worker_evsrc(browser, tabs, store),                              # 57: үйл явдлын мөр эх сурвалжтай эсэх
            worker_exprate(browser, tabs, store),                            # 58: «хүлээгдэх N%» табуудад нэг утга, «өсгөвөл» хувилбар
            worker_pmbond(browser, tabs, store),                             # 59 + 60: Ерөнхий сайдын тэнцлийн тэмдэг, бондын шошго
            worker_loansrc(browser, tabs, store),                            # 78: Тойм «Банкны зээл» задаргааны огноо, ҮСХ тайлбар
            worker_news(browser, tabs, store),                               # 72: мэдээний таб, нүүрийн картын холбоосын бүс
            worker_smallbase(browser, tabs, store),                          # 87 + 88: Санхүү табын зээлийн drill-ийн бага суурьтай мөр, толгой/хөлийн текст
            worker_design(browser, tabs[:half], "light", store, served),     # 18: дизайн (утас, цайвар) — 1-р хагас
            worker_design(browser, tabs[half:], "light", store, served),     # 18: дизайн (утас, цайвар) — 2-р хагас
            worker_design(browser, tabs, "dark", store, served),             # 18: дизайн (утас, бараан) — тодрол
        ]
        if "--no-visual" not in ARGS:                                        # 18: зургийн регресс (суурь байвал)
            jobs.append(worker_visual(browser, tabs, store))
        rs = await asyncio.gather(*[asyncio.wait_for(j, WORKER_BUDGET_S) for j in jobs], return_exceptions=True)  # бүгдийг зэрэг
        try:                                                                 # 61 (+62): бусад ажилчны дараа дангаар (зэрэг ачааллаас зайлсхийнэ)
            await asyncio.wait_for(worker_spark(browser, tabs, store), 60)   # Үнэ/Байр табын sparkline, Үнэ табын текст
        except Exception as e:                                               # хугацаа хэтэрсэн → 61-д WARN
            store.setdefault("spk_err", []).append(f"{type(e).__name__}")    # алдааг тэмдэглэнэ
        try:                                                                 # 63 + 64 + 67: мөн дангаар (зэрэг ачаалалд goto хугацаа хэтэрдэг)
            await asyncio.wait_for(worker_r35(browser, tabs, store), 45)     # Төр табын татаас, 2027 оны текст
        except Exception as e:                                               # хугацаа хэтэрсэн → 63/64/67-д WARN
            store["r35_err"] = f"{type(e).__name__}"                         # алдааг тэмдэглэнэ
        for r in rs:                                                         # ажилчин бүхэлдээ унасан бол
            if isinstance(r, Exception):
                add("FAIL", "script", f"ажилчин унасан: {type(r).__name__}: {str(r)[:150]}")
        await browser.close()
    # ---- нэгтгэсэн шалгалтууд ----
    n_tabs = len(tabs)
    if not any(c in ("1.errors",) for _, c, _ in RESULTS):
        add("PASS", "1.errors", f"{n_tabs} таб × 6 горимд JS/консол алдаа 0")
    if not any(c in ("1.text", "3.drill-text") for _, c, _ in RESULTS):
        add("PASS", "1.text", "NaN/undefined/Infinity/[object/null харагдсангүй")
    po = store.get("phone_ok", [])
    if not any(c == "2.phone" for _, c, _ in RESULTS):
        add("PASS", "2.phone", f"390px дээр {len(set(po))} таб хэтрэлтгүй")
    nf, nb, no = store.get("formulas", (0, 0, 0))
    if nb == 0:
        add("PASS", "3.formula", f"{nf} томьёо шалгав, бүгд нийлбэр таарсан; задаргааны нээлт {no} ({'; '.join(store.get('drill', []))})")
    if not any(c == "6.dark" for _, c, _ in RESULTS):
        add("PASS", "6.dark", "Бараан горимд цагаан дэвсгэр олдсонгүй")
    consistency(store)                                                       # 4-р шалгалт
    policy_fresh(store)                                                      # 9-р шалгалт: бодлогын хүү Монголбанктай
    sources_check()                                                          # 10-р шалгалт: хориотой/албан бус эх сурвалж
    dates_check()                                                            # 11-р шалгалт: data/*.json огнооны үнэмшил
    pm_check(store)                                                          # 13-р шалгалт: Ерөнхий сайдын жагсаалт ↔ төсвийн онууд
    tflags_check()                                                           # 14-р шалгалт: тендерийн эрсдэлийн туг
    spelling_mn()                                                            # 15b: үг үсгийн алдаа
    text_hygiene(store)                                                      # 15-р шалгалт: «-0», давхардсан үг, дотоод түлхүүр, түүхий улирал
    data_invariants()                                                        # 16-р шалгалт: analysis.json-ийн дотоод уялдаа
    design_report(store, served)                                             # 18-р шалгалт: дизайны хамгаалагч
    devtext_check(store)                                                     # 19-р шалгалт: иргэнд харагдах хөгжүүлэгчийн текст
    units_check(store)                                                       # 20-р шалгалт: «мян₮», зайгүй таслал
    fxbase_check(store)                                                      # 21-р шалгалт: ханшийн таамгийн суурь (сарын дундаж ба өнөөдөр)
    arith_check(store)                                                       # 22-р шалгалт: бичсэн арифметик (A + B = C) зөв эсэх
    principal_check()                                                        # 24-р шалгалт: өрийн үндсэн төлбөрийн нийлбэр, задаргаа
    sign_check(store)                                                        # 25-р шалгалт: «+−», «--», «++» буруу тэмдэг
    fxbase2_check(store)                                                     # 28-р шалгалт: ханшийн суурийн огноо, таамгийн хувь
    lenders_check()                                                          # 29-р шалгалт: зээлдүүлэгчид хувь хүний нэр
    fxdate_check(store)                                                      # 30-р шалгалт: нүүр табын USD ханш ↔ огноо
    fed_check(store)                                                         # 31-р шалгалт: ФЕД хавтангийн огноо ↔ шийдвэр
    finhist_check()                                                          # 32-р шалгалт: дутуу оны алдагдал ↔ сарын өссөн дүн
    fuelbase_check(store)                                                    # 33-р шалгалт: шатахууны ХҮИ-д ороогүй нөлөө, дизелийн өртгийн суурь
    fxsame_check(store)                                                      # 34-р шалгалт: USD ↔ CNY/EUR/RUB ↔ 📋 Эх сурвалж ханшийн нэг өдөр
    fuelgap_check(store)                                                     # 35-р шалгалт: АИ-92 «илүү/дутуу» НӨАТ-тай, хувилбарын задаргаа
    qlabel_check(store)                                                      # 36-р шалгалт: «(2026-3)» мэт түүхий улирлын шошго
    births_check()                                                           # 37-р шалгалт: төрөлтийн жилийн тооцоо ↔ сүүлийн 4 жилийн дээд
    ministry_check(store)                                                    # 38-р шалгалт: яамны урсгал + хөрөнгө ≠ нийт бол «бусад»
    tenderdate_check(store)                                                  # 39-р шалгалт: «Шинэ эхэндээ» тендерийн огноо буурах дараалал
    simreset_check(store)                                                    # 40-р шалгалт: тооцоолуурын товч дарахад ханшийн % 0 болох
    loanrate_check(store)                                                    # 41-р шалгалт: өсөлтийн дараах зээлийн хүү = харагдах хүү + avg_up
    indivsplit_check()                                                       # 42-р шалгалт: иргэдийн зээлийн задаргааны нийлбэр
    homefactors_check(store)                                                 # 43-р шалгалт: Нүүрний «Загвар:» хүчин зүйлс ↔ model.json
    statebal_check(store)                                                    # 44-р шалгалт: «🏛 Төр» тэнцлийн арифметик
    cpidecomp_check(store)                                                   # 45-р шалгалт: инфляцын таамгийн задаргааны нийлбэр
    fcsame_check(store)                                                      # 46-р шалгалт: Байр ↔ судлаачийн нэг цувааны 12 сарын таамаг
    flourdecomp_check()                                                      # 47-р шалгалт: барааны таамаг = ханш + бусад
    loandef_check(store)                                                     # 48-р шалгалт: «бодлогын хүү X + зөрүү Y» = шинэ зээлийн хүү
    structpct_check(store)                                                   # 49-р шалгалт: 2027 бүтцийн хувь бүр өөрийн хуваагчтай
    deficit2026_check(store)                                                 # 50-р шалгалт: 2026 оны 2 алдагдал шошготой
    mortgage_check(store)                                                    # 51-р шалгалт: «ипотек» гэж шошголсон 2 өөр тоо
    tmmore_check(store)                                                      # 52-р шалгалт: «+ N захиалагч» дарахад N мөр харагдах
    fxfc_check(store)                                                        # 53-р шалгалт: ханшийн таамгийн % 3 табд ижил
    realrate_check(store)                                                    # 54-р шалгалт: бодит хүү бүх табд нэг утга
    subsidy_check(store)                                                     # 55-р шалгалт: татаасын ангиллын нийлбэр = нийт
    pbzero_check(store)                                                      # 56-р шалгалт: магадлал «<1%»/«>99%» байх (0%/100% биш)
    evsrc_check(store)                                                       # 57-р шалгалт: үйл явдал эх сурвалжгүй, ⚠-гүй
    exprate_check(store)                                                     # 58-р шалгалт: «хүлээгдэх» хүү нэг утгатай, хувилбартай
    pmsign_check(store)                                                      # 59-р шалгалт: Ерөнхий сайдын нийт тэнцэл «+»/«−» тэмдэгтэй
    bondlab_check(store)                                                     # 60-р шалгалт: бонд хүснэгт хооронд «албан»/«мэдээ» ижил
    spark_check(store)                                                       # 61-р шалгалт: sparkline өнгө ↔ «улаан/ногоон» тайлбар
    fcgap_check(store)                                                       # 62-р шалгалт: барааны таамгийн дундаж ↔ ХҮИ таамаг, ⚠ тайлбар
    fund27_check(store)                                                      # 63-р шалгалт: 2027 сан руу «0.0 тэрбум ₮»
    subsidy_un_check(store)                                                  # 64-р шалгалт: татаасын нэрлээгүй 112.0 / 87.1 / 24.9
    realwage_check(store)                                                    # 65-р шалгалт: бодит цалингийн томьёо харьцаагаар
    bondsum_check()                                                          # 66-р шалгалт: бонд гаргасан − төлсөн = үлдэгдэл
    deficit27_check(store)                                                   # 67-р шалгалт: 2027 «тулсан»/«давж» ДНБ-ий суурьтай
    inflmb_check(store)                                                      # 68-р шалгалт: инфляцын таамаг ↔ Монголбанкны хүрээ
    policyprob_check()                                                       # 69-р шалгалт: бодлогын хүүгийн магадлал = 100, томьёо
    advmonth_check()                                                         # 70-р шалгалт: зөвлөмжийн сар = хамгийн хямд сар
    fxthresh_check()                                                         # 71-р шалгалт: «Ханш X₮ давмагц» ≥ одоо +1%
    news_check(store)                                                        # 72-р шалгалт: мэдээ шинэ, эх сурвалж, iltodmedee, элчин сайдын яам, хэвлэлийн хэсэг
    loanser_check(store)                                                     # 73-р шалгалт: зээлийн хүүгийн карт нэг сар, нэг цуваа
    subsnote_check(store)                                                    # 75-р шалгалт: Зарлага ↔ Татаас «Төрийн өмчит» зөрүүний тайлбар
    suffix_check(store)                                                      # 74-р шалгалт: ₮ ба тоо/огнооны араас нөхцөлийн эгшиг зохицол
    fxpct_check(store)                                                       # 76-р шалгалт: Тойм картын 12 сарын ханшийн % = Гол дүгнэлтийн %
    spotdate_check(store)                                                    # 77-р шалгалт: албан ханшийн хажуудах огноо = тогтоосон өдөр
    loansrc_check(store)                                                     # 78-р шалгалт: 2 эхийн зээлийн дүн зөрвөл Тоймд огноо, ҮСХ тайлбар
    season_check()                                                           # 79-р шалгалт: толийн махны улирал ↔ Зөвлөмж, толийн таб
    exfresh_check()                                                          # 80-р шалгалт: судлагчийн 0.0 дараалал, анхдагч цувааны шинэлэг
    fuelcost_check(store)                                                    # 81-р шалгалт: өртөг ≥10% бол #ai92-cost-д өртгийн АИ-92 үнэ
    evtprice_check()                                                         # 82-р шалгалт: events.json-ийн шатахууны ₮ үнэ ↔ ҮСХ (±5%)
    english_check(store)                                                     # 83-р шалгалт: Ханш/Үнэ/Байрт тайлбаргүй англи үг, түүхий код
    seasongap_check(store)                                                   # 84-р шалгалт: season_gap бараанд «улирал»-ын тайлбар
    formula86_check(store)                                                   # 86-р шалгалт: задаргааны «X = a + b + …», «= N ✓» (R41-1)
    expmix_check(store)                                                      # 85-р шалгалт: экспортын хувь нэмрийн нийлбэр, #fx-exp-mix, «загварт ордоггүй»
    smallbase_check(store)                                                   # 87-р шалгалт: small_base мөрөнд >300% жилийн өсөлт харагдахгүй
    forbidtext_check(store)                                                  # 88-р шалгалт: «Wikipedia» (FAIL), «DT_NSO_», «e-barimt» (WARN)
    docs_check(store, tabs)                                                  # 89-р шалгалт: «📄 Арга зүй» нийтэд, нууц/эх код алдагдаагүй, үг үсэг
    links_check(store)                                                       # 15.links: javascript:/data:/http:// холбоос
    lazy_check(store)                                                        # 90-р шалгалт: ftree_lazy ⇒ data/ftree.json бүрэн, Төр табын үеийн сонголт
    mt1 = os.path.getmtime(built_html()) if os.path.exists(built_html()) else 0   # шалгалтын дараах огноо (ижил файл)
    if mt1 != mt0:                                                           # дундуур нь дахин бүтээгдсэн бол
        add("WARN", "build", "index.html шалгалтын явцад дахин бүтээгдсэн (өөр агент засаж байна?) — үр дүн холилдсон байж магадгүй, дахин ажиллуул")
    with open("/tmp/site_texts.json", "w") as f:                             # pane-уудын текст (regex тааруулахад)
        json.dump(store.get("text", {}), f, ensure_ascii=False)
    hp = built_html()                                                        # 7. бүтээгдсэн хуудас (SITE_HTML эсвэл репогийн index.html)
    size = os.path.getsize(hp) if os.path.exists(hp) else 0                  # 7. файлын хэмжээ
    try:                                                                     # 7. gzip хэмжээ (мэдээллийн, босго хэвээр)
        gz = len(gzip.compress(open(hp, "rb").read(), 6)) if size else 0     # сервер шахаж дамжуулах хэмжээ
    except Exception:                                                        # уншиж чадсангүй
        gz = 0                                                               # мэдээлэлгүй
    perf = store.get("perf") or {}
    lt = perf.get("load") or 0
    msg = f"index.html {size/1024:.0f} KB (gzip {gz/1024:.0f} KB), ачаалал {lt/1000:.2f} с (DOMContentLoaded {perf.get('dcl', 0)/1000:.2f} с)"   # 7. gzip хэмжээг нэмж мэдээлнэ
    add("WARN" if (size > 900 * 1024 or lt > 1500) else "PASS", "7.perf", msg)
    if SHOTS:
        add("PASS", "8.shots", f"{len([f for f in os.listdir(SHOT_DIR) if f.endswith('.png')])} зураг → {SHOT_DIR}/<pane>_m.png, _d.png")
    # ---- тайлан хэвлэх ----
    merged = {}                                                              # ижил мессежийг горимуудаар нэгтгэнэ
    for lvl, chk, m in RESULTS:
        mm = re.match(r"^\[([^\]]+)\] (.*)$", m, re.S)                       # "[desk-light] ..." хэлбэр
        tag, rest = (mm.group(1), mm.group(2)) if mm else ("", m)
        merged.setdefault((lvl, chk, rest), set()).add(tag)
    RESULTS[:] = [(l, c, r + (f"  [{', '.join(sorted(t - {''}))}]" if t - {""} else "")) for (l, c, r), t in merged.items()]
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}                               # FAIL эхэнд
    RESULTS.sort(key=lambda r: (order[r[0]], r[1]))
    cnt = {k: sum(1 for r in RESULTS if r[0] == k) for k in order}           # тоо
    shown = {}                                                               # нэг шалгалтаас хэт олон мөр гаргахгүй
    for lvl, chk, m in RESULTS:
        shown[(lvl, chk)] = shown.get((lvl, chk), 0) + 1
        lim = 10**6 if VERBOSE else (20 if lvl == "FAIL" else 8)
        if shown[(lvl, chk)] <= lim:
            print(f"{lvl:4} {chk:14} {m}")
        elif shown[(lvl, chk)] == lim + 1:
            print(f"{lvl:4} {chk:14} … (бусдыг -v-ээр эсвэл JSON тайлангаас харна)")
    with open("/tmp/site_check_report.json", "w") as f:                      # бүрэн тайланг JSON-оор
        json.dump(RESULTS, f, ensure_ascii=False, indent=1)
    print(f"\nДҮН: FAIL {cnt['FAIL']} · WARN {cnt['WARN']} · PASS {cnt['PASS']} · {time.time()-t0:.1f} с · бүрэн тайлан /tmp/site_check_report.json")
    return 1 if cnt["FAIL"] else 0                                           # гарах код


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))                                            # эхлүүлнэ
