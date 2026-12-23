"""Монголбанкны бодлогын хүүний түүх → data/policy_rate.json

Эх сурвалж: Монголбанк — https://www.mongolbank.mn/mn/policy-interest-rate
Арга: хуудасны өөрийн JSON endpoint-ыг (POST .../policy-interest-rate/data) энгийн requests-ээр дуудна.
Мөр бүр EFFECTIVE_FROM (хүчин төгөлдөр болсон огноо), POLICY_RATE (хүү, %) талбартай.
Хүсэлт/задлал бүтэлгүйтвэл хуучин файлыг ХӨНДӨХГҮЙ, 0-ээс өөр кодоор гарна.
"""
import datetime as dt                                                      # огноо
import json                                                                # JSON
import os                                                                  # файлын зам
import re                                                                  # тогтмол илэрхийлэл
import sys                                                                 # гаралтын код

import requests                                                            # HTTP хүсэлт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))         # репогийн үндэс
OUT = os.path.join(ROOT, "data", "policy_rate.json")                       # гаралтын файл
BASE = "https://www.mongolbank.mn"                                         # Монголбанк
PAGE = BASE + "/mn/policy-interest-rate"                                   # бодлогын хүүний хуудас
URL = PAGE + "/data"                                                       # JSON endpoint
UA = "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)"       # эелдэг User-Agent
HDR = {"User-Agent": UA, "Accept": "application/json, text/plain, */*",    # толгой мэдээлэл
       "Content-Type": "application/json", "Origin": BASE, "Referer": PAGE}
TIMEOUT = 30                                                               # хүлээх дээд хугацаа, сек
START = "2000-01-01"                                                       # түүхийн эхлэл (endpoint-д startDate болгон өгнө)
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
    """«12.5» эсвэл «12,5» → 12.5 (тоо биш, эсвэл боломжгүй утга бол None)."""
    try:
        x = float(str(v).replace(",", ".").replace("%", "").strip())       # таслал, % тэмдгийг цэвэрлэнэ
    except (TypeError, ValueError):
        return None                                                        # тоо биш
    return x if 0 < x < 100 else None                                      # бодлогын хүү 0–100% хооронд


def find_rows(obj):
    """JSON доторх EFFECTIVE_FROM, POLICY_RATE талбартай мөрүүдийг хайж олно (бүтэц нь list эсвэл {data: [...]})."""
    if isinstance(obj, list):                                              # жагсаалт бол
        if obj and all(isinstance(r, dict) for r in obj) and any(
                "EFFECTIVE_FROM" in r and "POLICY_RATE" in r for r in obj):  # хэрэгтэй мөрүүд мөн үү
            return obj                                                     # олдлоо
        for x in obj:                                                      # үгүй бол доош хайна
            r = find_rows(x)                                               # дэд элемент
            if r:
                return r                                                   # олдлоо
    elif isinstance(obj, dict):                                            # объект бол утгуудаар хайна
        for x in obj.values():                                             # утга бүр
            r = find_rows(x)                                               # дэд элемент
            if r:
                return r                                                   # олдлоо
    return None                                                            # олдсонгүй


def main():
    span = {"startDate": START, "endDate": dt.date.today().isoformat()}     # бүх түүхийг хүсэх хугацааны муж (Судлаачийн тэмдэглэлээр)
    data, raw, last_err = None, [], None                                   # хариу, мөрүүд, сүүлийн алдаа
    for params in (span, None):                                            # эхлээд мужтай, бүтэлгүйтвэл мужгүйгээр
        try:
            r = requests.post(URL, params=params, json={}, headers=HDR, timeout=TIMEOUT)  # endpoint-ыг дуудна
            r.raise_for_status()                                           # HTTP алдааг илрүүлнэ
            data = r.json()                                                # JSON задлана
        except (requests.RequestException, ValueError) as e:               # сүлжээ/JSON алдаа
            last_err = e                                                   # дараагийн оролдлогод үлдээнэ
            if isinstance(e, requests.ConnectionError):                    # хост хүрэхгүй бол дахин оролдох утгагүй
                break
            continue                                                       # мужгүй хувилбарыг туршина
        raw = find_rows(data) or []                                        # түүхий мөрүүд
        if raw:                                                            # мөр олдвол хангалттай
            break
    if data is None:                                                       # хоёр оролдлого хоёулаа бүтэлгүй
        print(f"АЛДАА: Монголбанкнаас татаж чадсангүй: {last_err}", file=sys.stderr)  # тайлбар
        return 1                                                           # хуучин файлд хүрэхгүй
    by_date = {}                                                           # огноо → хүү (давхардлыг арилгана)
    for row in raw:                                                        # мөр бүр
        d, v = norm_date(row.get("EFFECTIVE_FROM")), num(row.get("POLICY_RATE"))  # огноо, хүү
        if d and v is not None:                                            # хоёулаа зөв бол
            by_date[d] = v                                                 # хадгална
    if not by_date:                                                        # нэг ч зөв мөр алга
        print(f"АЛДАА: хариунд EFFECTIVE_FROM/POLICY_RATE мөр олдсонгүй ({len(raw)} түүхий мөр)",
              file=sys.stderr)                                             # тайлбар
        return 2                                                           # хуучин файлд хүрэхгүй
    rows = [{"effective_from": d, "rate": by_date[d]} for d in sorted(by_date)]  # огноогоор өсөхөөр эрэмбэлнэ
    doc = {"source": "Монголбанк", "url": PAGE,                            # эх сурвалж
           "fetched": dt.date.today().isoformat(),                         # татсан огноо
           "rows": rows, "latest": rows[-1]}                               # бүх түүх + сүүлийн шийдвэр
    tmp = OUT + ".tmp"                                                     # түр файл (хагас бичигдэхээс сэргийлнэ)
    with open(tmp, "w", encoding="utf-8") as f:                            # бичнэ
        json.dump(doc, f, ensure_ascii=False, indent=1)                    # монгол үсгээр
    os.replace(tmp, OUT)                                                   # нэг алхмаар солино
    print(f"OK: {len(rows)} мөр, сүүлийн: {rows[-1]['effective_from']} → {rows[-1]['rate']:g}%")  # тайлан
    return 0                                                               # амжилттай


if __name__ == "__main__":
    sys.exit(main())                                                       # гаралтын код
