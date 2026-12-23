"""Монголбанкны өдөр тутмын албан ханш (USD, CNY, RUB, EUR) → data/fx_daily.json

Эх сурвалж: Монголбанк — https://www.mongolbank.mn/mn/currency-rate-movement (ханшийн хөдөлгөөн).
Арга 1: сайтын JSON endpoint-уудыг POST {} -оор (startDate/endDate) оролдоно (gap.md-д тэмдэглэсэн загвар).
Арга 2: бүтэлгүйтвэл Playwright хөтчөөр хуудсыг нээж, хуудасны өөрөө татсан JSON хариуг барина.
Юу ч олдохгүй бол хуучин файлыг хэвээр үлдээнэ (эвдэхгүй).
"""
import datetime as dt                                                      # огноо
import json                                                                # JSON
import os                                                                  # файлын зам
import re                                                                  # тогтмол илэрхийлэл
import sys                                                                 # гаралтын код
import time                                                                # түр хүлээх

import requests                                                            # HTTP хүсэлт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))         # репогийн үндэс
OUT = os.path.join(ROOT, "data", "fx_daily.json")                          # гаралтын файл
UA = "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)"       # эелдэг User-Agent
BASE = "https://www.mongolbank.mn"                                         # Монголбанк
PAGE = BASE + "/mn/currency-rate-movement"                                 # ханшийн хөдөлгөөний хуудас
ENDPOINTS = [BASE + "/mn/currency-rate-movement/data",                     # боломжит JSON endpoint 1
             BASE + "/mn/currency-rates/data"]                             # боломжит JSON endpoint 2
CURS = ("USD", "CNY", "RUB", "EUR")                                        # хэрэгтэй валютууд
YEARS = 4                                                                  # сүүлийн 4 жил (≥3 жил шаардлага)
HDR = {"User-Agent": UA, "Accept": "application/json, text/plain, */*",    # толгой мэдээлэл
       "Content-Type": "application/json", "Origin": BASE, "Referer": PAGE}
DATE_RE = re.compile(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})")              # огнооны хэв


def norm_date(s):
    """Янз бүрийн огноог «YYYY-MM-DD» болгоно (буруу бол None)."""
    m = DATE_RE.match(str(s).strip())                                      # эхэнд нь огноо байна уу
    if not m:
        return None                                                        # огноо биш
    y, mo, d = (int(x) for x in m.groups())                                # он, сар, өдөр
    try:
        return dt.date(y, mo, d).isoformat()                               # ISO огноо
    except ValueError:
        return None                                                        # хүчингүй огноо


def num(v):
    """«3,604.24» → 3604.24 (тоо биш бол None)."""
    try:
        x = float(str(v).replace(",", "").replace(" ", ""))                # таслалыг хасна
        return x if x > 0 else None                                        # 0/сөрөг ханш байхгүй
    except (TypeError, ValueError):
        return None                                                        # тоо биш


def parse(obj, out):
    """Ямар ч бүтэцтэй JSON-оос (огноо, валют, ханш)-ыг ухаж out[cur][date]=v болгоно.
    Хоёр хэлбэрийг таньна:
      а) {"RATE_DATE": "2026-12-01", "USD": "3,604.24", "CNY": ...}  (мөр = өдөр)
      б) {"RATE_DATE": "...", "CODE": "USD", "RATE": "3604.24"}        (мөр = өдөр×валют)"""
    if isinstance(obj, list):                                              # жагсаалт бол элемент бүрийг
        for x in obj:
            parse(x, out)                                                  # рекурс
        return
    if not isinstance(obj, dict):                                          # объект биш бол алгасна
        return
    date = None                                                            # мөрийн огноо
    for k, v in obj.items():                                               # огноо шиг талбар хайна
        if isinstance(v, str) and re.search(r"date|ognoo|огноо|day|time", k, re.I):
            date = norm_date(v) or date                                    # огноо
    if date:
        up = {str(k).upper(): v for k, v in obj.items()}                   # түлхүүрийг том үсгээр
        for c in CURS:                                                     # хэлбэр (а)
            for k in (c, c + "_RATE", "RATE_" + c):
                if k in up and num(up[k]):
                    out[c][date] = num(up[k])                              # ханш
        code = next((str(up[k]).upper() for k in ("CODE", "CURRENCY", "CUR", "CURRENCY_CODE", "CCY")
                     if k in up and isinstance(up[k], str)), None)         # хэлбэр (б): валютын код
        if code in CURS:
            val = next((num(up[k]) for k in ("RATE", "VALUE", "OFFICIAL_RATE", "MID", "RATE_VALUE")
                        if k in up and num(up[k])), None)                  # ханш
            if val:
                out[code][date] = val                                      # хадгална
    for v in obj.values():                                                 # дотор нь үүрлэсэн бүтэц
        if isinstance(v, (list, dict)):
            parse(v, out)                                                  # рекурс


def via_requests(start, end):
    """Арга 1: JSON endpoint-ийг жил жилээр нь POST хийнэ."""
    out = {c: {} for c in CURS}                                            # үр дүн
    s = requests.Session()                                                 # нэг холболт
    s.headers.update(HDR)                                                  # толгой
    for url in ENDPOINTS:                                                  # endpoint бүрийг оролдоно
        a = start
        while a < end:                                                     # 1 жилийн хэсгээр
            b = min(end, a + dt.timedelta(days=365))                       # хэсгийн төгсгөл
            q = {"startDate": a.isoformat(), "endDate": b.isoformat()}     # огнооны муж
            for attempt in (1, 2):                                         # 5xx дээр 1 удаа дахин
                try:
                    r = s.post(url, params=q, json={}, timeout=60)         # POST {}
                    if r.status_code >= 500 and attempt == 1:
                        time.sleep(3); continue                            # түр хүлээгээд дахин
                    if r.ok and "json" in r.headers.get("content-type", ""):
                        parse(r.json(), out)                               # задлана
                    else:
                        print("  ", url, r.status_code, r.headers.get("content-type", "")[:40])  # лог
                except Exception as e:                                     # сүлжээний алдаа
                    print("  ", url, "алдаа:", e)                          # лог
                break                                                      # дахин оролдохгүй
            a = b + dt.timedelta(days=1)                                   # дараагийн хэсэг
            time.sleep(1)                                                  # сайтад ачаалал өгөхгүй
        if sum(len(v) for v in out.values()) > 100:                        # хангалттай өгөгдөл олдвол
            print("endpoint:", url)                                        # лог
            return out, url                                                # буцаана
    return out, None                                                       # олдсонгүй


def via_browser(start, end):
    """Арга 2: Playwright хөтчөөр хуудсыг нээж, хуудасны JSON хариуг барина."""
    out = {c: {} for c in CURS}                                            # үр дүн
    try:
        from playwright.sync_api import sync_playwright                    # хөтөч удирдах сан
    except Exception as e:
        print("Playwright алга:", e)                                       # суугаагүй
        return out
    with sync_playwright() as p:
        b = p.chromium.launch()                                            # толгойгүй Chrome
        pg = b.new_page(user_agent=UA)                                     # шинэ хуудас
        seen = []                                                          # барьсан JSON хариу

        def on_resp(r):                                                    # хариу бүрийг шалгана
            try:
                if "json" in (r.headers.get("content-type") or ""):
                    seen.append((r.url, r.json()))                         # JSON бол хадгална
            except Exception:
                pass                                                       # уншигдахгүй хариу
        pg.on("response", on_resp)                                         # сонсогч
        try:
            pg.goto(PAGE, timeout=90000, wait_until="networkidle")         # хуудас нээнэ
            # Хуудасны өөрийн fetch-ийг ашиглаж endpoint-ийг дуудна (ижил origin, ижил cookie)
            for url in ENDPOINTS:
                a = start
                while a < end:
                    bb = min(end, a + dt.timedelta(days=365))              # 1 жилийн хэсэг
                    js = ("async u => { const r = await fetch(u, {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});"
                          " return r.ok ? await r.text() : ''; }")         # хөтөч доторх POST
                    try:
                        t = pg.evaluate(js, f"{url}?startDate={a.isoformat()}&endDate={bb.isoformat()}")  # дуудна
                        if t and t.strip()[:1] in "[{":
                            parse(json.loads(t), out)                      # задлана
                    except Exception as e:
                        print("  хөтөч:", url, e)                          # лог
                    a = bb + dt.timedelta(days=1)                          # дараагийн хэсэг
                    time.sleep(1)                                          # сайтад ачаалал өгөхгүй (хүсэлт хооронд 1 сек)
        except Exception as e:
            print("хуудас нээгдсэнгүй:", e)                                # лог
        for u, j in seen:                                                  # хуудас өөрөө татсан JSON
            parse(j, out)                                                  # задлана
            print("  барьсан JSON:", u[:120])                              # бүтэц судлахад зориулсан лог
        b.close()                                                          # хөтөч хаана
    return out


def main():
    end = dt.date.today()                                                  # өнөөдөр
    start = end.replace(year=end.year - YEARS)                             # 4 жилийн өмнө
    old = {}
    if os.path.exists(OUT):                                                # хуучин файл
        try:
            old = json.load(open(OUT, encoding="utf-8"))                   # уншина
        except Exception:
            old = {}                                                       # эвдэрсэн бол хоосон
    out, src = via_requests(start, end)                                    # арга 1
    if sum(len(v) for v in out.values()) < 100:                            # хангалтгүй бол
        print("JSON endpoint ажилласангүй → хөтөч")                         # лог
        out = via_browser(start, end)                                      # арга 2
        src = PAGE                                                         # эх
    n = {c: len(v) for c, v in out.items()}                                # валют бүрийн тоо
    print("олдсон өдөр:", n)                                               # лог
    if n.get("USD", 0) < 100:                                              # USD хангалтгүй бол
        print("⚠ өдөр тутмын ханш олдсонгүй — хуучин файл хэвээр")          # эвдэхгүй
        return 0
    _uv = sorted(out["USD"].values())                                      # USD-ийн утгууд (эрэмбэлсэн)
    if not 1000 < _uv[len(_uv) // 2] < 10000:                              # дундаж утга ₮/$-ын боломжит мужаас гадуур бол (буруу талбар уншсан)
        print("⚠ USD ханш боломжгүй утгатай:", _uv[len(_uv) // 2], "— хуучин файл хэвээр")   # эвдэхгүй
        return 0                                                           # бичихгүй
    series = {}
    for c in CURS:                                                         # хуучинтай нэгтгэнэ
        m = {d: v for d, v in (old.get("series", {}).get(c) or [])}        # хуучин утга
        m.update(out[c])                                                   # шинэ утга давуу
        series[c] = [[d, round(v, 4)] for d, v in sorted(m.items()) if d >= start.isoformat()]  # эрэмбэлнэ
    res = {"updated": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",  # шинэчилсэн цаг
           "src": "Монголбанк — албан ханш (" + (src or PAGE).replace(BASE, "mongolbank.mn") + ")",  # эх сурвалж
           "freq": "D",                                                    # өдөр тутам
           "series": series}                                               # цуваа
    tmp = OUT + ".tmp"                                                     # түр файл (хагас бичигдэхээс сэргийлнэ)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))       # нягт JSON
    os.replace(tmp, OUT)                                                   # солино
    print("бичив:", OUT, {c: len(v) for c, v in series.items()})           # лог
    return 0


if __name__ == "__main__":
    sys.exit(main())                                                       # ажиллуулна
