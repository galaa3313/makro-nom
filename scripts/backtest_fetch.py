# -*- coding: utf-8 -*-
"""
Түүхэн тест (backtest)-д зориулж албан эх сурвалжаас БҮХ түүхэн цувааг татна.
GitHub Actions дээр ажиллана (эх сурвалжууд руу сүлжээ нээлттэй).
Гаралт: data/history/*.csv  ба  data/history/_meta.json (хүснэгтийн бүтэц, алдаа)
"""

import csv          # CSV бичих
import io           # санах ойн файл
import json         # мета мэдээлэл
import os           # хавтас
import re           # текст хайх
import sys          # лог
import requests     # HTTP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_all as F                                                 # px_latest, get_html-ийг дахин ашиглана

OUT = os.path.join(F.ROOT, "data", "history")                         # гаралтын хавтас
os.makedirs(OUT, exist_ok=True)
META = {"errors": [], "tables": {}}                                   # бүтэц ба алдааны тэмдэглэл


def save(name, rows, cols):
    """Мөрүүдийг CSV болгож хадгална."""
    with open(os.path.join(OUT, name + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"  ✓ {name}: {len(rows)} мөр")


def px_meta(path):
    """Хүснэгтийн бүтцийг мета файлд тэмдэглэнэ (сонголтын нэрсийг харахад)."""
    m = requests.get(F.px_url(path), headers=F.HEADERS, timeout=60).json()
    META["tables"][path] = [{"code": v["code"], "text": v["text"], "n": len(v["values"]),
                             "first": v["valueTexts"][:60]} for v in m["variables"]]


def px_try(name, path, wants):
    """Хэд хэдэн сонголтын хувилбараар оролдоно; эхний амжилттайг хадгална."""
    try:
        px_meta(path)
    except Exception as e:
        META["errors"].append(f"{name} мета: {e}")
    for want in wants:
        try:
            rows = F.px_latest(path, want, n_time=1000)                # бүх хугацаа
            cols = sorted({k for r in rows for k in r})
            save(name, rows, cols)
            return
        except Exception as e:
            META["errors"].append(f"{name} {want}: {str(e)[:300]}")
    print(f"  ✗ {name}")


NSO = [
    ("fx_month", "Economy, environment/Money and Finance/DT_NSO_0700_008V1.px",
     [{"indicator": ["usd", "cny", "eur", "rub"]}, {"indicator": ["usd", "cny"]}, {"indicator": ["usd"]}]),
    ("coal_cum", "Economy, environment/Foreign Trade/EXPORT BY MAIN COMMODITIES/DT_NSO_1400_006V2_month.px",
     [{"indicator": ["volume", "value"], "commodit": ["coal"]}]),
    ("copper_cum", "Economy, environment/Foreign Trade/EXPORT BY MAIN COMMODITIES/DT_NSO_1400_006V2_month.px",
     [{"indicator": ["volume", "value"], "commodit": ["copper ores"]}]),
    ("trade_cum", "Economy, environment/Foreign Trade/FOREIGN TRADE TOTAL TURNOVER, EXPORT, IMPORT/DT_NSO_1400_001V1_month.px",
     [{"indicator": ["export", "import"]}]),
    ("bop_month", "Economy, environment/Balance of Payments/BALANCE OF PAYMENTS/DT_NSO_0100_001V10.px",
     [{"indicator": ["current account", "financial account", "overall balance"]},
      {"indicator": ["current account", "financial account"]}, {"indicator": ["current account"]}]),
    ("bop_reserve", "Economy, environment/Balance of Payments/BALANCE OF PAYMENTS/DT_NSO_0100_001V10.px",
     [{"indicator": ["reserve assets"]}, {"indicator": ["reserve"]}]),
    ("cpi_yoy", "Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px",
     [{"reference": ["2023=100", "2020=100", "2015=100"], "group": ["overall index"]}]),
    ("policy_rate", "Economy, environment/Money and Finance/DT_NSO_0700_018V1.px",
     [{"indicator": ["policy rate", "weighted interest rate of total issued loan"]}]),
    ("m2", "Economy, environment/Money and Finance/DT_NSO_0700_001V2.px",
     [{"indicator": ["money supply (m2)"]}, {"indicator": ["m2"]}, {"indicator": ["money"]}]),
    # Хөрөнгийн бирж (ҮСХ-ны албан хүснэгт; mse.mn өөрөө API өгдөггүй, роботыг хаадаг)
    ("stock_main", "Economy, environment/Money and Finance/DT_NSO_0300_2024V02.px",
     [{"indicator": ["close", "average", "market capitalization", "trading days", "registered companies"]},
      {"indicator": ["close", "market capitalization"]}]),
    ("stock_sales", "Economy, environment/Money and Finance/DT_NSO_0300_2024V01.px",
     [{"indicator": ["total turnover of stocks", "secondary market trading /million"]},
      {"indicator": ["total turnover of stocks"]}]),
    # Орон сууц (ҮСХ): м²-ийн дундаж үнэ (шинэ/хуучин, дүүргээр), үнийн индекс, түрээс
    ("house_m2", "Economy, environment/Housing price index/DT_NSO_0300_00V4.px",
     [{"indicator": ["new apartment", "old apartment"], "district": ["bayanzurkh", "average", "bayangol", "sukhbaatar", "khan-uul"]}]),
    ("house_index", "Economy, environment/Housing price index/DT_NSO_0300_071V0.px",
     [{"reference": ["2022.I", "updated regression"]}, {"reference": ["2022.I"]}]),
    ("house_rent", "Economy, environment/Housing price index/DT_NSO_0300_00V5.px",
     [{"indicator": ["one-room", "two-room"], "district": ["bayanzurkh", "average", "bayangol", "sukhbaatar"]}]),
    ("house_yoy", "Economy, environment/Housing price index/DT_NSO_0300_00V1.px",
     [{}]),
    ("neer_reer", "Economy, environment/Money and Finance/DT_NSO_0700_030V1.px",
     [{"indicator": ["reer", "neer"]}, {"indicator": ["real"]}]),
]


def fred(series):
    """FRED-ийн түлхүүргүй CSV."""
    try:
        txt = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}",
                           headers=F.HEADERS, timeout=60).text
        rows = list(csv.DictReader(io.StringIO(txt)))
        if not rows:
            raise ValueError("хоосон")
        save("fred_" + series, rows, list(rows[0].keys()))
    except Exception as e:
        META["errors"].append(f"FRED {series}: {e}")


def pink():
    """Дэлхийн банкны Pink Sheet: зэс, алт, нүүрс (Австрали), нефть — 1960 оноос."""
    try:
        import openpyxl
        page = F.get_html("https://www.worldbank.org/en/research/commodity-markets")
        url = re.search(r'https?://[^"\']+CMO-Historical-Data-Monthly\.xlsx', page).group(0)
        ws = openpyxl.load_workbook(io.BytesIO(requests.get(url, headers=F.HEADERS, timeout=120).content),
                                    read_only=True, data_only=True)["Monthly Prices"]
        rows = list(ws.iter_rows(values_only=True))
        hi = next(i for i, r in enumerate(rows[:15]) if any(str(c).strip().lower() == "copper" for c in r if c))
        hdr = [str(c).strip() if c else "" for c in rows[hi]]
        want = {"copper": "copper", "gold": "gold", "coal, australian": "coal_aus", "crude oil, brent": "brent"}
        idx = {}
        for i, h in enumerate(hdr):
            for k, v in want.items():
                if h.lower().startswith(k) and v not in idx:
                    idx[v] = i
        out = []
        for r in rows[hi + 1:]:
            if r and isinstance(r[0], str) and re.match(r"^\d{4}M\d{2}$", r[0]):
                out.append({"time": r[0][:4] + "-" + r[0][5:], **{k: r[i] for k, i in idx.items()}})
        save("pink", out, ["time"] + list(idx))
    except Exception as e:
        META["errors"].append(f"Pink Sheet: {e}")


def fed_history():
    """ХНС-ийн албан хуудас: FOMC-ийн бүх хүүний өөрчлөлт (FRED GitHub-аас хаалттай тул)."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto("https://www.federalreserve.gov/monetarypolicy/openmarket.htm", timeout=90000)
            tables = pg.eval_on_selector_all("table", """ts => ts.map(t => ({
                cap: (t.querySelector('caption')||t.previousElementSibling||{}).innerText||'',
                rows: [...t.querySelectorAll('tr')].map(tr => [...tr.querySelectorAll('td,th')].map(c => c.innerText.trim()))}))""")
            b.close()
        out = []
        for tb in tables:
            year = re.search(r"(19|20)\d{2}", tb["cap"] or "")
            for r in tb["rows"]:
                if len(r) >= 2 and re.search(r"\d+\.\d+", r[-1]):
                    out.append({"year": year.group(0) if year else "", "date": r[0], "level": r[-1]})
        save("fed_changes", out, ["year", "date", "level"])
    except Exception as e:
        META["errors"].append(f"Fed түүх: {e}")


def reserves_history():
    """Монголбанкны валютын нөөцийн хүснэгт (хуудсанд харагдах бүх мөр)."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto("https://www.mongolbank.mn/mn/international-reserves", timeout=90000)
            pg.wait_for_selector("table tbody tr td", timeout=60000)
            # Эхлэх огноог хамгийн эрт болгож шүүх оролдлого (талбар байвал)
            try:
                pg.fill("input[placeholder*='Эхлэх']", "2010-01-01")
                pg.click("button:has-text('Шүүх')")
                pg.wait_for_timeout(4000)
            except Exception:
                pass
            rows = pg.eval_on_selector_all("table tbody tr",
                   "trs => trs.map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.trim()))")
            b.close()
        out = [{"time": r[0], "reserves": r[1]} for r in rows if len(r) >= 2]
        save("reserves", out, ["time", "reserves"])
    except Exception as e:
        META["errors"].append(f"Монголбанк нөөц: {e}")


if __name__ == "__main__":
    for name, path, wants in NSO:
        print("▶", name)
        px_try(name, path, wants)
    # FRED нь GitHub серверээс хаалттай тул federalreserve.gov-оос л татна
    print("▶ Fed"); fed_history()
    print("▶ Pink Sheet"); pink()
    print("▶ Монголбанк нөөц"); reserves_history()
    json.dump(META, open(os.path.join(OUT, "_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Алдаа:", json.dumps(META["errors"], ensure_ascii=False, indent=1))
