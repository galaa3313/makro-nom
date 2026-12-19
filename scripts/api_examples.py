# -*- coding: utf-8 -*-
"""
Үнэгүй, түлхүүргүй албан API-уудын жишээ (сурах зорилготой).
Ажиллуулах:  pip install requests openpyxl
             python scripts/api_examples.py
Монголбанкны жишээнд нэмэлтээр: pip install playwright && python -m playwright install chromium
Дэлгэрэнгүй тайлбар: docs/API-GUIDE.md
"""

import csv          # CSV задлах
import io           # санах ойд файл мэт ажиллах
import re           # текстээс тоо хайх
import requests     # HTTP хүсэлт

H = {"User-Agent": "makro-nom-examples/1.0"}                          # хүсэлтийн толгой
T = 60                                                                # хүлээх хугацаа (секунд)


def nso_cpi():
    """1) ҮСХ PxWeb API: сүүлийн 12 сарын инфляц."""
    url = "https://data.1212.mn/api/v1/en/NSO/Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px"
    meta = requests.get(url, headers=H, timeout=T).json()             # хүснэгтийн бүтэц
    month = next(v for v in meta["variables"] if v["text"] == "Month")    # сарын хувьсагч
    body = {"query": [
        {"code": "Суурь он", "selection": {"filter": "item", "values": ["2"]}},   # 2023=100
        {"code": "Бүлэг",    "selection": {"filter": "item", "values": ["0"]}},   # Overall index
        {"code": month["code"], "selection": {"filter": "top", "values": ["12"]}} # сүүлийн 12 сар
    ], "response": {"format": "json"}}
    data = requests.post(url, json=body, headers=H, timeout=T).json()  # өгөгдөл
    names = dict(zip(month["values"], month["valueTexts"]))           # сарын код → нэр
    for row in data["data"]:
        print("  ", names.get(row["key"][-1]), row["values"][0], "%")  # 2026-11 14.0 %


def fred_fed():
    """2) FRED: Fed-ийн бодлогын хүүний дээд хязгаар (түлхүүргүй CSV)."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU"
    rows = list(csv.DictReader(io.StringIO(requests.get(url, headers=H, timeout=T).text)))
    print("  ", rows[-1])                                             # сүүлийн өдөр


def worldbank_api():
    """3) Дэлхийн банкны Open Data API: Монголын ДНБ-ий өсөлт."""
    url = "https://api.worldbank.org/v2/country/MNG/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=5"
    for x in requests.get(url, headers=H, timeout=T).json()[1]:      # [0] = мета, [1] = өгөгдөл
        print("  ", x["date"], x["value"])


def imf_weo():
    """4) ОУВС DataMapper: бодит ДНБ-ий өсөлт (таамаг орсон)."""
    url = "https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/MNG"
    vals = requests.get(url, headers=H, timeout=T).json()["values"]["NGDP_RPCH"]["MNG"]
    for y in sorted(vals)[-5:]:                                       # сүүлийн 5 он
        print("  ", y, vals[y])


def worldbank_pink():
    """5) Дэлхийн банкны Pink Sheet: зэс, алтны сарын дундаж үнэ (Excel)."""
    import openpyxl                                                   # Excel унших
    page = requests.get("https://www.worldbank.org/en/research/commodity-markets", headers=H, timeout=T).text
    xlsx = re.search(r'https?://[^"\']+CMO-Historical-Data-Monthly\.xlsx', page).group(0)
    wb = openpyxl.load_workbook(io.BytesIO(requests.get(xlsx, headers=H, timeout=120).content),
                                read_only=True, data_only=True)
    rows = list(wb["Monthly Prices"].iter_rows(values_only=True))
    hdr_i = next(i for i, r in enumerate(rows[:15]) if any(str(c).strip().lower() == "copper" for c in r if c))
    hdr = [str(c).strip().lower() if c else "" for c in rows[hdr_i]]
    ci, gi = hdr.index("copper"), hdr.index("gold")                   # баганын байрлал
    for r in rows[-3:]:
        print("  ", r[0], "зэс", r[ci], "$/тн · алт", r[gi], "$/унц")


def nbs_pmi():
    """6) Хятадын NBS: үйлдвэрлэлийн PMI (API байхгүй → мэдээний текст)."""
    base = "https://www.stats.gov.cn/english/PressRelease/"
    lst = requests.get(base, headers=H, timeout=T).text
    link = re.search(r'href="\./(\d{6}/t\d+_\d+\.html)"[^>]*>[^<]*Purchasing Managers', lst).group(1)
    txt = requests.get(base + link, headers=H, timeout=T).text
    print("   PMI:", re.search(r"manufacturing industry was (\d{2}\.\d)%", txt).group(1))


def mongolbank_rates():
    """7) Монголбанк: API байхгүй, тоо JavaScript-ээр ачаалагддаг → Playwright хөтөч."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()                                       # харагдахгүй Chrome
        pg = b.new_page()
        pg.goto("https://www.mongolbank.mn/mn/currency-rates", timeout=90000)
        pg.wait_for_function("() => /USD[\\s\\S]{0,80}?[1-9][\\d,]*\\.\\d{2}/.test(document.body.innerText)")
        txt = pg.inner_text("main")
        for cur in ("USD", "CNY", "EUR"):
            m = re.search(r"\b" + cur + r"\b\D{0,80}?([1-9][\d,]*\.\d+)", txt)
            print("  ", cur, m.group(1) if m else "олдсонгүй")
        b.close()


if __name__ == "__main__":
    # Жишээ бүрийг дарааллаар ажиллуулна; нэг нь алдаа гаргавал бусад нь үргэлжилнэ
    for name, fn in [("ҮСХ инфляц", nso_cpi), ("FRED Fed", fred_fed), ("Дэлхийн банк ДНБ", worldbank_api),
                     ("ОУВС таамаг", imf_weo), ("Pink Sheet зэс/алт", worldbank_pink),
                     ("Хятадын PMI", nbs_pmi), ("Монголбанк ханш", mongolbank_rates)]:
        print(f"\n▶ {name}")
        try:
            fn()
        except Exception as e:
            print("   алдаа:", e)
