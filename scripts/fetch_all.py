# -*- coding: utf-8 -*-
"""
Макро өгөгдлийг ЗӨВХӨН албан эх сурвалжаас татах скрипт.

Эх сурвалж (номын 2-р хэсгийн дагуу):
  - ҮСХ (1212.mn)       → албан PxWeb API: data.1212.mn/api/v1
  - Монголбанк          → mongolbank.mn хуудсыг Playwright хөтчөөр уншина (API байхгүй)
  - АНУ-ын ХНС (Fed)    → fred.stlouisfed.org (Сент-Луисийн ХНБ-ны албан өгөгдөл)

Дүрэм: албан эх сурвалж уншигдахгүй бол мэдээний сайтаар ОРЛУУЛАХГҮЙ.
       Тухайн утгыг null, оноог 0 болгож "алдаа" жагсаалтад бичнэ.

Гаралт:
  data/rate.json     → вэб номын «Ханш татах» товч уншина {date, usd, cny}
  data/macro.json    → бүх тоо, автомат оноо, алдааны жагсаалт
  data/history.csv   → өдөр бүрийн ханшийн түүх
"""

import csv          # түүхийн CSV файл бичих
import io           # FRED-ийн CSV-г санах ойд унших
import json         # JSON унших, бичих
import os           # орчны хувьсагч (Telegram түлхүүр) унших
import re           # текстээс тоо олох
import sys          # алдааны код буцаах
import urllib.parse # URL-ийн хоосон зай, таслалыг кодлох
from datetime import datetime, timezone, timedelta  # огноо

import requests     # HTTP хүсэлт

# --------------------------------------------------------------------
# 0. Ерөнхий тохиргоо
# --------------------------------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo-гийн үндсэн хавтас
DATA = os.path.join(ROOT, "data")                                    # өгөгдлийн хавтас
os.makedirs(DATA, exist_ok=True)                                     # байхгүй бол үүсгэнэ

UB = timezone(timedelta(hours=8))                                    # Улаанбаатарын цаг
NOW = datetime.now(UB)                                               # одоогийн цаг
TODAY = NOW.strftime("%Y-%m-%d")                                     # өнөөдрийн огноо

PX_BASE = "https://data.1212.mn/api/v1/en/NSO/"                      # ҮСХ-ны API-ийн үндсэн хаяг
HEADERS = {"User-Agent": "makro-nom/1.0 (+github actions)"}           # хүсэлтийн толгой

ERRORS = []                                                          # уншигдаагүй эх сурвалжууд


def err(where, e):
    """Алдааг жагсаалтад бичээд, лог руу хэвлэнэ."""
    msg = f"{where}: {e}"                                            # алдааны мөр
    ERRORS.append(msg)                                               # жагсаалтад нэмнэ
    print("АЛДАА ->", msg, file=sys.stderr)                          # логт харагдана


# --------------------------------------------------------------------
# 1. ҮСХ-ны PxWeb API-ийн туслах функц
# --------------------------------------------------------------------
def px_url(path):
    """Хүснэгтийн замыг URL болгоно (хоосон зай, таслалыг кодлоно)."""
    return PX_BASE + urllib.parse.quote(path)


def px_latest(path, want, n_time=26):
    """
    ҮСХ-ны хүснэгтээс хамгийн сүүлийн n_time хугацааны утгыг татна.

    path  : хүснэгтийн зам, жишээ 'Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px'
    want  : {хувьсагчийн нэрний хэсэг: [сонголтын нэрний хэсэг, ...]}
            жишээ {'group': ['overall index']} → 'Group' хувьсагчаас 'Overall index'-ийг сонгоно
    Буцаах: [{'time': '2026-11', 'value': 14.0, <бусад хувьсагч>: <нэр>}, ...] шинээс хуучин руу
    """
    meta = requests.get(px_url(path), headers=HEADERS, timeout=60).json()  # хүснэгтийн бүтэц
    query, labels = [], {}                                            # хүсэлт ба кодын нэрс
    time_code = None                                                  # хугацааны хувьсагчийн код
    for v in meta["variables"]:                                       # хувьсагч бүрээр
        code, text = v["code"], v["text"]                             # код ба англи нэр
        vals, texts = v["values"], v["valueTexts"]                    # сонголтын код ба нэр
        labels[code] = dict(zip(vals, texts))                         # код → нэр
        # 1) Хугацааны хувьсагч: нэр нь 2026-11 гэх мэт тоогоор эхэлдэг
        is_time = re.search(r"month|year|quarter|сар|он|улирал", text.lower()) and \
                  all(re.match(r"^\d{4}([-./ ]?(\d{1,2}|Q\d|[IV]+))?$", t.strip()) for t in texts[:3])  # «2015=100» хугацаа биш
        if is_time and not any(k.lower() in text.lower() for k in want):
            order = sorted(zip(texts, vals), reverse=True)            # шинээс хуучин руу
            pick = [c for _, c in order[:n_time]]                     # сүүлийн n_time хугацаа
            time_code = code
        else:
            # 2) Бидний сонгох хувьсагч: нэрний хэсгээр тааруулна
            key = next((k for k in want if k.lower() in text.lower()), None)
            if key:
                pick = []
                for w in want[key]:                                   # хүссэн сонголт бүрээр
                    m = [(t, c) for t, c in zip(texts, vals) if w.lower() in t.lower()]
                    if not m:                                         # олдохгүй бол сонголтуудыг логт гаргана
                        raise ValueError(f"'{text}' дотор '{w}' алга. Сонголтууд: {texts[:40]}")
                    pick.append(min(m, key=lambda x: len(x[0].strip()))[1])  # хамгийн богино нэртэйг авна
            elif len(vals) == 1:
                pick = vals                                           # 3) ганц сонголттой бол түүнийг
            else:
                # 4) Олон сонголттой ч заагаагүй бол эхнийхийг авч, логт сануулна
                print(f"  анхаар: '{text}' сонгоогүй, '{texts[0]}' авлаа", file=sys.stderr)
                pick = vals[:1]
        query.append({"code": code, "selection": {"filter": "item", "values": pick}})
    body = {"query": query, "response": {"format": "json"}}           # PxWeb-ийн стандарт хүсэлт
    r = requests.post(px_url(path), json=body, headers=HEADERS, timeout=90)
    r.raise_for_status()                                              # HTTP алдаа бол зогсооно
    res = r.json()
    codes = [c["code"] for c in res["columns"] if c.get("type") != "c"]  # түлхүүр баганууд
    out = []
    for row in res["data"]:                                           # мөр бүрээр
        rec = {}
        for code, key in zip(codes, row["key"]):
            name = labels[code].get(key, key).strip()                 # кодыг нэр болгоно
            rec["time" if code == time_code else code] = name
        raw = row["values"][0]
        rec["value"] = None if raw in ("", "..", ".", "-") else float(str(raw).replace(",", ""))
        out.append(rec)
    out.sort(key=lambda x: x.get("time", ""), reverse=True)           # шинээс хуучин руу
    return out


def pick(rows, **f):
    """Мөрүүдээс нөхцөлд таарахыг шүүнэ: pick(rows, time='2026-11')."""
    return [r for r in rows if all(r.get(k) == v for k, v in f.items())]


# --------------------------------------------------------------------
# 2. ҮСХ: инфляц, импорт/экспорт, нүүрс, урсгал данс
# --------------------------------------------------------------------
def nso():
    res = {}
    # 2.1 Инфляц: улсын хэмжээний ХҮИ, өмнөх оны мөн үеэс (%)
    try:
        rows = px_latest("Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px",
                         {"reference": ["2023=100"], "group": ["overall index"]}, n_time=2)
        res["cpi_yoy"] = {"value": rows[0]["value"], "period": rows[0]["time"],
                          "src": "1212.mn · DT_NSO_0600_010V1"}
    except Exception as e:
        err("ҮСХ инфляц", e)

    # 2.2 Импорт: сар бүрийн дүн (сая $) → оны эхнээс хуримтлагдсан, жилийн өөрчлөлт
    try:
        rows = px_latest("Economy, environment/Foreign Trade/FOREIGN TRADE TOTAL TURNOVER, EXPORT, IMPORT/DT_NSO_1400_001V1_month.px",
                         {"indicator": ["import"]}, n_time=14)
        now, prev = rows[0], next((r for r in rows if r["time"][:4] == str(int(rows[0]["time"][:4]) - 1)
                                    and r["time"][4:] == rows[0]["time"][4:]), None)
        yoy = (now["value"] / prev["value"] - 1) * 100 if prev and prev["value"] else None
        res["imports_cum"] = {"value": now["value"], "period": now["time"], "yoy_pct": yoy,
                              "src": "1212.mn · DT_NSO_1400_001V1_month"}
    except Exception as e:
        err("ҮСХ импорт", e)

    # 2.3 Нүүрсний экспорт (тонн): хуримтлагдсан → сарынх = энэ сар − өмнөх сар
    try:
        rows = px_latest("Economy, environment/Foreign Trade/EXPORT BY MAIN COMMODITIES/DT_NSO_1400_006V2_month.px",
                         {"indicator": ["volume"], "commodit": ["coal"]}, n_time=26)
        def month_val(t):                                             # тухайн сарын дангаараа дүн
            cur = next((r["value"] for r in rows if r["time"] == t), None)
            y, m = int(t[:4]), int(t[5:7])
            if m == 1:
                return cur                                            # 1-р сар бол хуримтлагдсан = сарынх
            p = next((r["value"] for r in rows if r["time"] == f"{y}-{m-1:02d}"), None)
            return None if cur is None or p is None else cur - p
        t = rows[0]["time"]                                           # хамгийн сүүлийн сар
        ly = f"{int(t[:4]) - 1}{t[4:]}"                                # өнгөрсөн оны мөн сар
        a, b = month_val(t), month_val(ly)
        res["coal_month"] = {"value": a, "period": t,
                             "yoy_pct": (a / b - 1) * 100 if a and b else None,
                             "src": "1212.mn · DT_NSO_1400_006V2_month"}
    except Exception as e:
        err("ҮСХ нүүрс", e)

    # 2.4 Урсгал данс (сая $), сар бүрийн
    try:
        rows = px_latest("Economy, environment/Balance of Payments/BALANCE OF PAYMENTS/DT_NSO_0100_001V10.px",
                         {"indicator": ["current account"]}, n_time=3)
        res["current_account"] = {"value": rows[0]["value"], "period": rows[0]["time"],
                                  "src": "1212.mn · DT_NSO_0100_001V10"}
    except Exception as e:
        err("ҮСХ урсгал данс", e)
    return res


# --------------------------------------------------------------------
# 3. Монголбанк: ханш, валютын нөөц (Playwright хөтчөөр)
# --------------------------------------------------------------------
# R20-1: монгол сарын нэр → дугаар (хуудсанд «арван хоёрдугаар сарын» гэж бичсэн тохиолдолд)
MN_MONTHS = {"нэгдүгээр": 1, "хоёрдугаар": 2, "гуравдугаар": 3, "дөрөвдүгээр": 4,   # 1–4-р сар
             "тавдугаар": 5, "зургаадугаар": 6, "долдугаар": 7, "наймдугаар": 8,      # 5–8-р сар
             "есдүгээр": 9, "аравдугаар": 10, "арван нэгдүгээр": 11, "арван хоёрдугаар": 12}   # 9–12-р сар


def parse_rate_date(text):
    """R20-1: «2026 оны 12 сарын 24 өдрийн» → «2026-12-24» (танихгүй бол None)."""
    m = re.search(r"(\d{4})\s*оны\s+(.+?)\s*сарын\s+(\d{1,2})", text or "")   # он, сар, өдөр
    if not m:
        return None                                                   # огнооны текст алга
    mo_txt = m.group(2).strip().lower()                               # сарын хэсэг (тоо эсвэл үг)
    mo = int(mo_txt) if mo_txt.isdigit() else MN_MONTHS.get(re.sub(r"\s+", " ", mo_txt))   # тоо эсвэл нэрээр
    try:
        return datetime(int(m.group(1)), int(mo), int(m.group(3))).strftime("%Y-%m-%d") if mo else None   # ISO огноо
    except ValueError:
        return None                                                   # хүчингүй огноо


def fx_daily_date(usd):
    """R20-1: data/fx_daily.json (Монголбанкны өдрийн цуваа)-д энэ USD ханш аль өдрийнх болохыг хайна.
    Өнөөдрөөс хойшхи мөрийг хасаад, (утга яг таарсан хамгийн сүүлийн өдөр, өдрийн ханш харах функц)-ийг буцаана (олдохгүй бол None)."""
    try:
        ser = json.load(open(os.path.join(DATA, "fx_daily.json"), encoding="utf-8"))["series"]["USD"]   # [[огноо, ханш], ...]
    except Exception:
        return None                                                   # файл байхгүй/эвдэрсэн
    past = [(d, float(v)) for d, v in ser if d <= TODAY]              # өнөөдрөөс хойшхийг хасна
    hit = [d for d, v in past if abs(v - usd) < 0.005]                # яг ижил ханштай өдрүүд
    if not hit:
        return None                                                   # цуваанд энэ ханш алга
    on = dict(past)                                                   # огноо → ханш
    return hit[-1], (lambda p: on.get(p))                             # сүүлийн таарсан өдөр + өдрийн ханш харах функц


def resolve_rate_date(res):
    """R20-1: ханшийн огноог татсан өдрөөр (TODAY) биш, ханшийн өөрийнх нь өдрөөр тогтооно.
    1) хуудсанд бичсэн огноо; 2) fx_daily.json-тэй тулгана; 3) аль нь ч үгүй бол TODAY + алдааны тэмдэглэл."""
    page = parse_rate_date(res.get("rate_date_text"))                 # хуудсанд бичсэн огноо
    fd = fx_daily_date(res["usd"]) if "usd" in res else None          # өдрийн цувааны (огноо, харах функц)
    daily, at = fd if fd else (None, lambda p: None)                  # таарсан өдөр; өдрийн ханш харах
    page_v = at(page) if page else None                               # цуваанд хуудасны өдрийн ханш
    if page and daily and page_v is not None and abs(page_v - res["usd"]) >= 0.005:
        # хуудасны өдөрт цуваа ӨӨР ханштай бол уг тоо тэр өдрийнх биш → тоо таарсан өдрийг авна
        res["rate_date"], res["rate_date_basis"] = daily, f"fx_daily.json (хуудсанд {page} гэж бичсэн ч ханш {daily}-нийх)"
        err("Монголбанк ханшийн огноо", f"хуудас {page} ↔ өдрийн цуваа {daily}; {daily}-г авлаа")   # анхааруулга
    elif page:
        res["rate_date"], res["rate_date_basis"] = page, "хуудсанд бичсэн огноо"   # хамгийн найдвартай
    elif daily:
        res["rate_date"], res["rate_date_basis"] = daily, "fx_daily.json-тэй тулгасан"   # цуваанаас
    else:
        res["rate_date"], res["rate_date_basis"] = TODAY, "⚠ огноо тодорхойгүй — татсан өдөр"   # чимээгүй биш: тэмдэглэнэ
        err("Монголбанк ханшийн огноо", "хуудас ба fx_daily.json-оос огноо олдсонгүй, татсан өдрийг тавилаа")
    res["fetched"] = NOW.isoformat(timespec="minutes")                # хэзээ татсан (ханшийн огнооноос тусдаа)
    return res


def mongolbank():
    res = {}
    try:
        from playwright.sync_api import sync_playwright              # хөтөч удирдах сан
    except Exception as e:
        err("Playwright суугаагүй", e)
        return res
    with sync_playwright() as p:
        b = p.chromium.launch()                                       # толгойгүй Chrome
        pg = b.new_page()
        # 3.1 Өдрийн албан ханш
        try:
            pg.goto("https://www.mongolbank.mn/mn/currency-rates", timeout=90000)
            # тоо 0.00-оос өөр болтол хүлээнэ (скрипт ачаалагдах хүртэл)
            pg.wait_for_function("() => /USD[\\s\\S]{0,80}?[1-9][\\d,]*\\.\\d{2}/.test(document.body.innerText)", timeout=60000)
            txt = pg.inner_text("main")                               # хуудсын үндсэн текст
            for cur in ("USD", "CNY", "EUR", "RUB", "KRW", "JPY"):    # хэрэгтэй валютууд
                # «USD … АНУ-ын доллар … 3,623.47» хэлбэр: кодын дараах 0-ээс ялгаатай эхний тоо
                m = re.search(r"\b" + cur + r"\b\D{0,80}?([1-9][\d,]*\.\d+)", txt)
                if m:
                    res[cur.lower()] = float(m.group(1).replace(",", ""))
            d = re.search(r"(\d{4}) оны (.+?) сарын (\d+) өдрийн", txt)  # огноо
            res["rate_date_text"] = d.group(0) if d else None         # R20-1: олдоогүй бол TODAY-ээр нөхөхгүй
            res["rate_src"] = "mongolbank.mn/mn/currency-rates"
            if "usd" not in res:
                raise ValueError("USD олдсонгүй")
            resolve_rate_date(res)                                    # R20-1: ханшийн өөрийн огноо (татсан өдөр биш)
        except Exception as e:
            err("Монголбанк ханш", e)
        # 3.2 Гадаад валютын улсын нөөц (сая $)
        try:
            pg.goto("https://www.mongolbank.mn/mn/international-reserves", timeout=90000)
            pg.wait_for_selector("table tbody tr td", timeout=60000)  # хүснэгт ачаалагдахыг хүлээнэ
            rows = pg.eval_on_selector_all("table tbody tr",
                   "trs => trs.map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.trim()))")
            num = lambda s: float(re.sub(r"[^\d.\-]", "", s)) if re.search(r"\d", s) else None
            data = [(r[0], num(r[1]), num(r[2]) if len(r) > 2 else None) for r in rows if len(r) >= 2]
            data.sort(key=lambda x: x[0], reverse=True)               # шинээс хуучин руу
            res["reserves"] = {"value": data[0][1], "period": data[0][0], "mom_pct": data[0][2],
                               "prev": data[1][1] if len(data) > 1 else None,
                               "src": "mongolbank.mn/mn/international-reserves"}
        except Exception as e:
            err("Монголбанк нөөц", e)
        b.close()
    return res


# --------------------------------------------------------------------
# 4. АНУ-ын ХНС (Fed): бодлогын хүүний дээд хязгаар, FRED-ээс
# --------------------------------------------------------------------
def fed():
    try:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU"   # түлхүүргүй CSV
        rows = list(csv.DictReader(io.StringIO(requests.get(url, headers=HEADERS, timeout=60).text)))
        rows = [r for r in rows if r.get("DFEDTARU") not in (None, "", ".")]
        if len(rows) < 2:
            raise ValueError("FRED хоосон хариу өглөө")
        last = rows[-1]                                                # сүүлийн өдөр
        month_ago = rows[-32] if len(rows) > 32 else rows[0]           # ~1 сарын өмнө
        out = {"value": float(last["DFEDTARU"]), "period": last["observation_date"] if "observation_date" in last else last.get("DATE"),
               "prev": float(month_ago["DFEDTARU"]), "src": "fred.stlouisfed.org · DFEDTARU"}
        out.update(fed_decided(rows, out["value"]))                     # шийдвэрийн (өөрчлөгдсөн) огноо нэмнэ
        return out
    except Exception as e:
        print("FRED уншигдсангүй, federalreserve.gov руу шилжлээ:", e, file=sys.stderr)
    return fed_official()


def fed_decided(rows, value):
    """Хүү одоогийн түвшиндээ анх хүрсэн өдөр (= шийдвэрийн огноо)-г олно."""
    dk = "observation_date" if "observation_date" in rows[-1] else "DATE"   # FRED-ийн огнооны баганын нэр
    first = rows[-1][dk]                                                  # сүүлийн өдрөөс эхэлнэ
    for r in reversed(rows):                                              # шинээс хуучин руу гүйнэ
        if float(r["DFEDTARU"]) != value:                                 # өөр утга гарвал зогсоно
            break
        first = r[dk]                                                     # одоогийн утгатай хамгийн эртний өдөр
    res = {"decided": first, "decided_how": "FRED DFEDTARU цувааны утга одоогийн түвшинд анх хүрсэн өдөр (хүчин төгөлдөр болсон өдөр)"}
    off = fed_meeting_date(value, first)                                  # ХНС-ийн албан хүснэгтээр тулгана
    if off:
        res = {"decided": off, "decided_how": "federalreserve.gov FOMC шийдвэрийн хүснэгт (data/history/fed_changes.csv), FRED DFEDTARU-тай тулгав"}
    if res["decided"] == rows[0][dk]:                                     # цувааны эхнээс өөрчлөгдөөгүй бол огноо тодорхойгүй
        res = {"decided": None, "decided_note": "⚠ Шийдвэрийн огноо хараахан тодорхойлогдоогүй (FRED цуваанд өөрчлөлт олдсонгүй)"}
    return res


def fed_meeting_date(value, eff):
    """data/history/fed_changes.csv (ХНС-ийн албан хүснэгт)-ийн хамгийн шинэ мөр одоогийн хүүтэй таарч,
    FRED-ийн өөрчлөлтийн өдрөөс 0–3 хоногийн өмнө байвал FOMC хурлын огноог буцаана."""
    try:
        p = os.path.join(DATA, "history", "fed_changes.csv")              # backtest_fetch.py-ийн татсан хүснэгт
        r0 = next(csv.DictReader(open(p, encoding="utf-8")))              # эхний мөр = хамгийн сүүлийн шийдвэр
        if float(re.findall(r"\d+\.\d+", r0["level"])[-1]) != value:   # дээд хязгаар таарахгүй бол ашиглахгүй
            return None
        e = datetime.strptime(eff, "%Y-%m-%d")                            # FRED-ийн өөрчлөлтийн өдөр
        yr = int(r0["year"]) if (r0.get("year") or "").strip() else e.year  # он байхгүй бол FRED-ийн он
        m = datetime.strptime(f"{r0['date'].strip()} {yr}", "%B %d %Y")   # «December 10» → огноо
        return m.strftime("%Y-%m-%d") if 0 <= (e - m).days <= 3 else None  # 0–3 хоногийн зөрүүтэй бол л итгэнэ
    except Exception:
        return None                                                       # уншиж чадахгүй бол FRED-ийн өдрийг үлдээнэ


def fed_official():
    """ХНС-ийн албан хуудас: FOMC-ийн хүүний өөрчлөлтийн хүснэгт."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto("https://www.federalreserve.gov/monetarypolicy/openmarket.htm", timeout=90000)
            rows = pg.eval_on_selector_all("table tbody tr",
                   "trs => trs.map(tr => [...tr.querySelectorAll('td,th')].map(c => c.innerText.trim()))")
            b.close()
        # «4.00-4.25» хэлбэрийн мөрүүдийг л авна (хамгийн сүүлийн шийдвэр эхэнд)
        lv = [(r[0], r[-1]) for r in rows if r and re.search(r"\d+\.\d+\s*-\s*\d+\.\d+", r[-1])]
        upper = lambda s: float(re.findall(r"\d+\.\d+", s)[-1])   # дээд хязгаар
        ds = re.sub(r"\s+", " ", lv[0][0]).strip()                    # «December 10» эсвэл «December 10, 2026»
        try:
            date0 = datetime.strptime(ds, "%B %d, %Y")
        except ValueError:
            date0 = datetime.strptime(f"{ds} {NOW.year}", "%B %d %Y")  # он байхгүй бол энэ он гэж үзнэ
            if date0 > NOW.replace(tzinfo=None):                         # ирээдүй болвол өмнөх он
                date0 = date0.replace(year=NOW.year - 1)
        recent = (NOW.replace(tzinfo=None) - date0).days <= 35          # сүүлийн 35 хоногт шийдвэр гарсан уу
        return {"value": upper(lv[0][1]), "period": lv[0][0],
                "prev": upper(lv[1][1]) if recent and len(lv) > 1 else upper(lv[0][1]),
                "src": "federalreserve.gov/monetarypolicy/openmarket.htm",
                "decided": date0.strftime("%Y-%m-%d"),                    # энэ хүснэгтийн огноо нь шийдвэрийн өдөр өөрөө
                "decided_how": "federalreserve.gov FOMC шийдвэрийн хүснэгт",  # хэрхэн гаргасан
                "src_name": "АНУ-ын Холбооны нөөцийн сан (federalreserve.gov), FRED DFEDTARU"}  # эх сурвалжийн бүтэн нэр
    except Exception as e:
        err("Fed (FRED ба federalreserve.gov)", e)
        return None


# --------------------------------------------------------------------
# 4б. Нэмэлт албан эх сурвалжууд
# --------------------------------------------------------------------
def get_html(url):
    """Хуудсын HTML-ийг энгийн хүсэлтээр, болохгүй бол хөтчөөр авна."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=60)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "utf-8"                   # хятад сайтын кодчилол
        return r.text
    except Exception:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto(url, timeout=90000); html = pg.content(); b.close()
            return html


def policy_rate():
    """Монголбанкны бодлогын хүү: ҮСХ-ны «LOAN RATE» хүснэгтийн «Policy rate» мөр (сараар)."""
    try:
        rows = px_latest("Economy, environment/Money and Finance/DT_NSO_0700_018V1.px",
                         {"indicator": ["policy rate"]}, n_time=3)
        rows = [r for r in rows if r["value"] is not None]
        return {"value": rows[0]["value"], "period": rows[0]["time"], "prev": rows[1]["value"],
                "src": "1212.mn · DT_NSO_0700_018V1 (Монголбанкны бодлогын хүү)"}
    except Exception as e:
        err("ҮСХ бодлогын хүү", e)
        return None


def china_pmi():
    """Хятадын үйлдвэрлэлийн PMI: NBS-ийн англи «Latest Releases» → «Purchasing Managers' Index»."""
    try:
        base = "https://www.stats.gov.cn/english/PressRelease/"
        html = get_html(base)
        m = re.search(r'href="(\./\d{6}/t\d+_\d+\.html)"[^>]*>[^<]*Purchasing Managers.{0,10}Index for ([A-Za-z]+ \d{4})', html)
        if not m:
            raise ValueError("PMI мэдээний холбоос олдсонгүй")
        url = urllib.parse.urljoin(base, m.group(1))                  # мэдээний бүтэн хаяг
        txt = re.sub(r"<[^>]+>", " ", get_html(url))                  # HTML тэмдэглэгээг хасна
        txt = re.sub(r"\s+", " ", txt)
        # Жишээ: «the purchasing managers’ index (PMI) of China’s manufacturing industry was 49.4%, an increase of 0.1 percentage points»
        v = re.search(r"index \(PMI\) of China.{0,3}s manufacturing industry was (\d{2}\.\d)\s*(?:%|percent)", txt, re.I) or \
            re.search(r"manufacturing (?:purchasing managers.{0,3} index|PMI)[^.]{0,80}?(\d{2}\.\d)\s*(?:%|percent)", txt, re.I)
        if not v:
            raise ValueError("PMI-ийн тоо олдсонгүй")
        after = txt[v.end():v.end() + 120]                             # тооны дараах өгүүлбэр
        ch = re.search(r"(increase|decrease|up|down|higher|lower)\w* (?:of |by )?(\d+\.\d) percentage point", after, re.I)
        if ch:
            delta = float(ch.group(2)) * (1 if ch.group(1).lower() in ("increase", "up", "higher") else -1)
        elif re.search(r"unchanged", after, re.I):
            delta = 0.0
        else:
            delta = None
        return {"value": float(v.group(1)), "period": m.group(2), "delta": delta, "src": url}
    except Exception as e:
        err("Хятадын PMI (stats.gov.cn)", e)
        return None


def metals():
    """Зэс, алтны сарын дундаж үнэ: Дэлхийн банкны «Pink Sheet» (албан Excel файл)."""
    try:
        import openpyxl                                               # Excel унших сан
        page = get_html("https://www.worldbank.org/en/research/commodity-markets")
        m = re.search(r'https?://[^"\']+CMO-Historical-Data-Monthly\.xlsx', page)
        if not m:
            raise ValueError("Pink Sheet Excel-ийн холбоос олдсонгүй")
        xb = requests.get(m.group(0), headers=HEADERS, timeout=120).content
        ws = openpyxl.load_workbook(io.BytesIO(xb), read_only=True, data_only=True)["Monthly Prices"]
        rows = list(ws.iter_rows(values_only=True))
        hdr_i = next(i for i, r in enumerate(rows[:15]) if any(str(c).strip().lower() == "copper" for c in r if c))
        hdr = [str(c).strip().lower() if c else "" for c in rows[hdr_i]]
        ci, gi = hdr.index("copper"), hdr.index("gold")               # баганын дугаар
        data = [r for r in rows[hdr_i + 1:] if r and isinstance(r[0], str) and re.match(r"^\d{4}M\d{2}$", r[0])
                and isinstance(r[ci], (int, float)) and isinstance(r[gi], (int, float))]
        a, b = data[-1], data[-2]                                     # сүүлийн 2 сар
        cu, au = (a[ci] / b[ci] - 1) * 100, (a[gi] / b[gi] - 1) * 100
        return {"copper": a[ci], "gold": a[gi], "cu_pct": cu, "au_pct": au, "avg_pct": (cu + au) / 2,
                "period": a[0], "src": "Дэлхийн банк · Pink Sheet (CMO-Historical-Data-Monthly)"}
    except Exception as e:
        err("Зэс, алт (Дэлхийн банк)", e)
        return None


# --------------------------------------------------------------------
# 5. Номын дүрмээр автомат оноо (+1 төгрөгт сайн, −1 муу, 0 тодорхойгүй)
# --------------------------------------------------------------------
def score(x, good, bad):
    """x нь good нөхцөл хангавал +1, bad бол −1, бусад үед 0."""
    if x is None:
        return None                                                   # өгөгдөлгүй → гар утга
    return 1 if good(x) else -1 if bad(x) else 0


def auto_scores(d):
    s = {}
    c = d.get("coal_month") or {}
    s["coal"] = score(c.get("yoy_pct"), lambda v: v > 5, lambda v: v < -5)          # нүүрс: жилийн ±5%
    r = d.get("reserves") or {}
    s["res"] = score(r.get("mom_pct"), lambda v: v > 0.5, lambda v: v < -0.5)       # нөөц: сарын ±0.5%
    ca = d.get("current_account") or {}
    s["ca"] = score(ca.get("value"), lambda v: v > 0, lambda v: v < 0)              # урсгал данс: ашиг/алдагдал
    im = d.get("imports_cum") or {}
    s["imp"] = score(im.get("yoy_pct"), lambda v: v < 0, lambda v: v > 10)          # импорт: буурвал +1, >10% −1
    f = d.get("fed") or {}
    if f.get("value") is not None and f.get("prev") is not None:
        s["fed"] = 1 if f["value"] < f["prev"] else -1 if f["value"] > f["prev"] else 0  # Fed: бууруулбал +1
    pr = d.get("policy_rate") or {}
    if pr.get("value") is not None and pr.get("prev") is not None:
        s["rate"] = 1 if pr["value"] > pr["prev"] else -1 if pr["value"] < pr["prev"] else 0  # Монголбанк өсгөвөл +1
    pm = d.get("china_pmi") or {}
    s["china"] = score(pm.get("value"), lambda v: v >= 50, lambda v: v < 50)          # PMI ≥ 50 тэлэлт = +1
    mt = d.get("metals") or {}
    s["metal"] = score(mt.get("avg_pct"), lambda v: v > 1, lambda v: v < -1)         # зэс+алт дундаж ±1%
    return {k: v for k, v in s.items() if v is not None}              # зөвхөн өгөгдөлтэйг


# Жин (номын онооны самбартай ижил)
WEIGHTS = {"coal": 3, "metal": 2, "china": 2, "res": 2, "ca": 1, "imp": 1, "rate": 1, "fed": 1, "bond": 1, "budget": 2}
NAMES = {"coal": "Нүүрсний экспорт", "metal": "Зэс, алт", "china": "Хятадын ган", "res": "Валютын нөөц",
         "ca": "Урсгал данс", "imp": "Импорт", "rate": "Бодлогын хүү", "fed": "Fed", "bond": "Гадаад бонд",
         "budget": "Төсөв, сонгууль"}


# --------------------------------------------------------------------
# 6. Telegram мэдэгдэл
# --------------------------------------------------------------------
def telegram(text):
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")      # GitHub Secrets
    if not tok or not chat:
        print("Telegram тохируулаагүй, алгаслаа")
        return
    try:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      json={"chat_id": chat, "text": text, "disable_web_page_preview": True}, timeout=30)
    except Exception as e:
        print("Telegram алдаа:", type(e).__name__, file=sys.stderr)  # алдааны текстэд URL доторх токен орж болзошгүй тул зөвхөн төрлийг хэвлэнэ


# --------------------------------------------------------------------
# 7. Үндсэн ажил
# --------------------------------------------------------------------
def main():
    mb = mongolbank()                                                 # Монголбанк
    d = {"updated": NOW.isoformat(timespec="minutes")}
    d.update(nso())                                                   # ҮСХ
    d["fed"] = fed()                                                  # Fed
    d["policy_rate"] = policy_rate()                                  # Монголбанкны бодлогын хүү
    d["china_pmi"] = china_pmi()                                      # Хятадын PMI
    d["metals"] = metals()                                            # Зэс, алт
    if "usd" in mb:
        d["fx"] = {k: mb[k] for k in ("usd", "cny", "eur", "rub", "krw", "jpy") if k in mb}
        d["fx"].update(date=mb["rate_date"], src=mb["rate_src"],
                       date_basis=mb.get("rate_date_basis"), fetched=mb.get("fetched"))   # R20-1: огноо хаанаас, хэзээ татсан
    if "reserves" in mb:
        d["reserves"] = mb["reserves"]

    # Гараар оруулах 5 дохио (зэс-алт, Хятад, бодлогын хүү, бонд, төсөв) → data/manual.json
    man_path = os.path.join(DATA, "manual.json")
    manual = json.load(open(man_path, encoding="utf-8")) if os.path.exists(man_path) else {}
    auto = auto_scores(d)
    scores = {k: (auto[k] if k in auto else int(manual.get(k, {}).get("score", 0))) for k in WEIGHTS}
    total = sum(scores[k] * WEIGHTS[k] for k in WEIGHTS)              # жинлэсэн нийт оноо
    d["scores"] = scores
    d["auto_keys"] = sorted(auto)                                     # аль нь автомат вэ
    d["total"] = total
    d["errors"] = ERRORS

    # Өмнөх ханш (өөрчлөлт тооцоход)
    prev_rate = None
    rp = os.path.join(DATA, "rate.json")
    if os.path.exists(rp):
        try:
            prev_rate = json.load(open(rp, encoding="utf-8")).get("usd")
        except Exception:
            pass

    # Файлууд бичих
    json.dump(d, open(os.path.join(DATA, "macro.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if "fx" in d:
        json.dump({"date": d["fx"]["date"], "usd": d["fx"]["usd"], "cny": d["fx"].get("cny")},
                  open(rp, "w", encoding="utf-8"), ensure_ascii=False)
        hp = os.path.join(DATA, "history.csv")
        new = not os.path.exists(hp)
        last = [] if new else (list(csv.reader(open(hp, encoding="utf-8"))) or [[]])[-1]   # R20: сүүлийн мөр
        same = len(last) >= 2 and last[0] == d["fx"]["date"] and last[1] == str(d["fx"]["usd"])  # ижил өдөр, ижил ханш уу
        with open(hp, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["date", "usd", "cny", "total_score"])
            if not same:                                              # давхар мөр бичихгүй
                w.writerow([d["fx"]["date"], d["fx"]["usd"], d["fx"].get("cny"), total])   # огноо = resolve_rate_date-ийн ханшийн өдөр (татсан өдөр биш)

    # Мэдэгдэл: сарын тайлангийн өдөр, эсвэл ханш 0.5%-иас их хөдөлсөн үед
    report_day = int(os.getenv("REPORT_DAY", "17"))
    usd = d.get("fx", {}).get("usd")
    jump = usd and prev_rate and abs(usd / prev_rate - 1) >= 0.005
    # Дохио бүрийн бодит тоо ба утга (тайланд тайлбартай гаргана)
    def fmt_line(k):
        v = d.get({"coal": "coal_month", "res": "reserves", "ca": "current_account",
                   "imp": "imports_cum", "fed": "fed", "rate": "policy_rate",
                   "china": "china_pmi", "metal": "metals"}.get(k, ""), None) or {}
        try:
            if k == "coal" and v.get("value") is not None:
                return (f"{v['value']/1000:.2f} сая тн ({v['period']}), жилээр {v['yoy_pct']:+.1f}%",
                        "Нүүрс ↓ = орж ирэх доллар ↓ = төгрөг сулрах дарамт")
            if k == "res" and v.get("value") is not None:
                return (f"{v['value']:,.0f} сая $ ({v['period']}), сараар {v['mom_pct']:+.2f}%",
                        "Нөөц ↓ = Монголбанкны ханш хамгаалах «бамбай» сулрана")
            if k == "ca" and v.get("value") is not None:
                return (f"{v['value']:+,.1f} сая $ ({v['period']})",
                        "Хасах = гарсан доллар орсноос их")
            if k == "imp" and v.get("value") is not None:
                return (f"оны эхнээс {v['value']:,.0f} сая $ ({v['period']}), жилээр {v['yoy_pct']:+.1f}%",
                        "Импорт ↑ = долларын эрэлт ↑ = төгрөг сулрах дарамт")
            if k == "rate" and v.get("value") is not None:
                return (f"{v['prev']:.1f}% → {v['value']:.1f}% ({v['period']})",
                        "Монголбанк хүү ↑ = төгрөгийн хадгаламж сонирхолтой = төгрөг дэмжинэ")
            if k == "china" and v.get("value") is not None:
                dl = f", {v['delta']:+.1f}" if v.get("delta") is not None else ""
                return (f"PMI {v['value']:.1f}{dl} ({v['period']})",
                        "PMI < 50 = Хятадын үйлдвэр агшиж байна = нүүрс, зэсийн эрэлт ↓")
            if k == "metal" and v.get("copper") is not None:
                return (f"зэс {v['copper']:,.0f}$/тн ({v['cu_pct']:+.1f}%), алт {v['gold']:,.0f}$/унц ({v['au_pct']:+.1f}%) · {v['period']}",
                        "Металл ↓ = экспортын орлого ↓ = төгрөг сулрах дарамт")
            if k == "fed" and v.get("value") is not None:
                return (f"{v['prev']:.2f}% → {v['value']:.2f}% ({v['period']})",
                        "Fed хүү ↑ = доллар чангарна = төгрөгт сөрөг")
        except Exception:
            pass
        m = manual.get(k, {})                                         # гараар оруулсан дохио
        return (m.get("note", "мэдээлэлгүй") + (f" ({m['date']})" if m.get("date") else ""),
                "гараар оруулсан · " + m.get("src", ""))

    # Шинэ загвар (scripts/model.py, түүхэн тестээр шалгасан): 12 сарын ханшийн таамаг
    #   Таамаг = 5 жилийн чиг + β × Индекс,  Индекс = дундаж(z нүүрс, z урсгал данс, z металл, z бодит хүү)
    model = {}
    mp = os.path.join(DATA, "model.json")
    if os.path.exists(mp):
        try:
            model = json.load(open(mp, encoding="utf-8"))
        except Exception as e:
            err("model.json", e)
    scen = ("Сайн" if total >= 5 else "Суурь" if total >= -4 else "Суурь дээд" if total >= -9 else "Таамгаас муу")
    if model:
        fc_line = (f"12 сарын таамаг ({model['horizon']}): ≈{model['forecast_usd']:,}₮ "
                   f"({model['forecast_pct']:+.1f}%), хүрээ {model['low_usd']:,}–{model['high_usd']:,}₮")
        idx_line = (f"Загварын индекс {model['index']:+.2f} (+ = төгрөгт сайн) · "
                    f"түүхэн алдаа ±{model['rmse_pct']:.1f}% · {model['as_of']} хүртэлх өгөгдөл")
    else:
        fc_line, idx_line = "12 сарын таамаг: model.json алга", ""
    st = model.get("stock") or {}                                     # Хөрөнгийн бирж (сарын)
    sg = lambda v: "—" if v is None else f"{v:+.1f}%"
    stock_line = (f"🏦 МХБ TOP-20: {st['top20']:,.0f} ({st['period']}) · сараар {sg(st.get('mom_pct'))}, "
                  f"жилээр {sg(st.get('yoy_pct'))}, доллараар {sg(st.get('yoy_usd_pct'))}") if st else ""
    dot = {1: "🟢", 0: "⚪", -1: "🔴"}                               # оноо → өнгө

    # 17-нд, эсвэл 17 нь амралтын өдөр таарвал дараагийн Даваа гарагт (18 эсвэл 19)
    report_today = NOW.day == report_day or (NOW.weekday() == 0 and NOW.day in (report_day + 1, report_day + 2))
    if report_today or jump or os.getenv("FORCE_REPORT") == "1":
        lines = [f"📊 Макро тайлан {TODAY}"]
        if usd:
            lines.append(f"💱 Ханш (Монголбанк): USD {usd:,.2f}₮ · CNY {d['fx'].get('cny', 0):,.2f}₮")
        if d.get("cpi_yoy"):
            lines.append(f"🛒 Инфляц {d['cpi_yoy']['value']}% ({d['cpi_yoy']['period']}, ҮСХ)")
        lines.append("")
        lines.append("📈 " + fc_line)
        if idx_line:
            lines.append("   " + idx_line)
        lines.append(f"Дохионы самбар (чанарын): {total:+d} → «{scen}»")
        if stock_line:
            lines.append(stock_line)
        lines.append("")
        for i, k in enumerate(WEIGHTS, 1):
            val, why = fmt_line(k)
            tag = "авто" if k in auto else "гар"
            lines.append(f"{dot[scores[k]]} {i}. {NAMES[k]}: {scores[k]:+d} ×{WEIGHTS[k]} ({tag})")
            lines.append(f"   {val}")
            lines.append(f"   ↳ {why}")
        lines.append("")
        lines.append("🟢 төгрөгт сайн · ⚪ нөлөөгүй · 🔴 төгрөгт муу")
        if ERRORS:
            lines.append("⚠ Уншигдаагүй албан эх сурвалж: " + "; ".join(ERRORS)[:600])
        telegram("\n".join(lines))
    else:
        # Бусад өдөр: богино өдрийн мэдээ
        short = [f"🗓 {TODAY} · Макро өдрийн мэдээ"]
        if usd:
            c = f" ({(usd / prev_rate - 1) * 100:+.2f}%)" if prev_rate else ""
            short.append(f"USD {usd:,.2f}₮{c} · CNY {d['fx'].get('cny', 0):,.2f}₮")
        short.append(f"Самбар {total:+d} «{scen}» · {fc_line}")
        if ERRORS:
            short.append("⚠ " + "; ".join(ERRORS)[:300])
        telegram("\n".join(short))
    print(json.dumps(d, ensure_ascii=False, indent=1)[:3000])         # логт харуулна


if __name__ == "__main__":
    main()
