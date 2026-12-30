# Албан эх сурвалжуудыг хэрхэн холбосон бэ (заавар + код)

## 1. Том зураг

```
                ┌─────────── GitHub Actions (үнэгүй сервер, ажлын өдөр 10:07) ───────────┐
                │                                                                       │
  ҮСХ API ──────┤  requests (JSON)       ─┐                                             │
  FRED CSV ─────┤  requests (CSV)         ├─► fetch_all.py ─► оноо ─► data/*.json ──────┼─► GitHub repo
  Дэлхийн банк ─┤  requests (Excel)       │        │                                    │
  NBS (Хятад) ──┤  requests (HTML текст)  │        └──► Telegram Bot API ───────────────┼─► таны утас
  Монголбанк ───┤  Playwright (хөтөч)    ─┘                                             │
                └───────────────────────────────────────────────────────────────────────┘
```

**Томьёо:**
- Албан сайт + API байгаа = `requests` (хурдан, хөнгөн)
- Албан сайт + API байхгүй + тоо скриптээр ачаалагддаг = `Playwright` (жинхэнэ хөтөч нээж уншина)
- Нууц түлхүүр (Telegram токен) = GitHub Secrets (кодонд бичихгүй)

## 2. Эрх ба нууц түлхүүр — юуг хаана холбосон бэ

| Юу | Хаана | Яагаад |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | GitHub → Settings → Secrets | Бот танд мессеж илгээх «нууц үг». Кодонд бичвэл хэн ч харна, тиймээс нууцад хадгална |
| `TELEGRAM_CHAT_ID` | GitHub → Settings → Secrets | Мессеж *хэнд* очих вэ (таны дугаар) |
| `GITHUB_TOKEN` | GitHub өөрөө автоматаар өгнө | Workflow `data/` хавтсанд commit хийх эрх |
| **Read and write permissions** | Settings → Actions → General | `GITHUB_TOKEN`-д бичих эрх олгоно |
| `permissions: contents: write` | `macro-data.yml` файлд | Мөн адил бичих эрхийг workflow дотор зарлана |

Workflow нууцыг ингэж уншина:

```yaml
env:
  TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}   # GitHub нууцаас → орчны хувьсагч
```

Python дотор:

```python
import os
tok = os.getenv("TELEGRAM_BOT_TOKEN")   # орчны хувьсагчаас уншина (кодонд токен байхгүй)
```

## 3. Үнэгүй, түлхүүргүй API-ууд ба код

Доорх кодууд бүгд **үнэгүй, бүртгэлгүй**. `scripts/api_examples.py` файлд бүгдийг нь нэг дор бичсэн, `python scripts/api_examples.py` гэж ажиллуулна.

### 3.1 ҮСХ (1212.mn) — PxWeb API ⭐ хамгийн сайн

- Хаяг: `https://data.1212.mn/api/v1/mn/NSO/` (англиар `.../en/NSO/`)
- Лиценз: CC BY 4.0 — ашигтай ч, ашиггүй ч зорилгоор чөлөөтэй
- Алхам: **GET** = хүснэгтийн бүтэц → **POST** = өгөгдөл

```python
import requests                                                      # HTTP сан

URL = "https://data.1212.mn/api/v1/en/NSO/Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px"

meta = requests.get(URL, timeout=60).json()                          # 1) хүснэгтийн хувьсагчууд
for v in meta["variables"]:
    print(v["code"], v["text"], v["valueTexts"][:5])                 # ямар сонголт байгааг харна

body = {                                                             # 2) юу авахаа сонгоно
  "query": [
    {"code": "Суурь он", "selection": {"filter": "item", "values": ["2"]}},   # 2023=100
    {"code": "Бүлэг",    "selection": {"filter": "item", "values": ["0"]}},   # Overall index
    {"code": "Сар",      "selection": {"filter": "top",  "values": ["12"]}}   # сүүлийн 12 сар
  ],
  "response": {"format": "json"}
}
data = requests.post(URL, json=body, timeout=60).json()              # 3) өгөгдөл
for row in data["data"]:
    print(row["key"], row["values"])                                 # [он, бүлэг, сар] → утга
```

Хүснэгт хайх: `https://data.1212.mn/api/v1/en/NSO/` хаягийг хөтөчөөр нээгээд хавтас хавтасаар орно.

| Хэрэгтэй тоо | Хүснэгтийн зам |
|---|---|
| Инфляц | `Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px` |
| Гадаад худалдаа | `Economy, environment/Foreign Trade/FOREIGN TRADE TOTAL TURNOVER, EXPORT, IMPORT/DT_NSO_1400_001V1_month.px` |
| Нүүрсний экспорт | `Economy, environment/Foreign Trade/EXPORT BY MAIN COMMODITIES/DT_NSO_1400_006V2_month.px` |
| Төлбөрийн тэнцэл | `Economy, environment/Balance of Payments/BALANCE OF PAYMENTS/DT_NSO_0100_001V10.px` |
| Бодлогын хүү, зээлийн хүү | `Economy, environment/Money and Finance/DT_NSO_0700_018V1.px` |
| Сарын дундаж ханш | `Economy, environment/Money and Finance/DT_NSO_0700_008V1.px` |
| Мөнгөний нийлүүлэлт (M2) | `Economy, environment/Money and Finance/DT_NSO_0700_001V2.px` |
| Байрны үнийн индекс | `Economy, environment/Housing price index/` |
| Төсөв | `Economy, environment/Government budget/` |

### 3.2 FRED (АНУ, Сент-Луисийн ХНБ) — түлхүүргүй CSV

```python
import csv, io, requests

url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU"  # Fed-ийн хүүний дээд хязгаар
rows = list(csv.DictReader(io.StringIO(requests.get(url, timeout=60).text)))
print(rows[-1])                                                      # хамгийн сүүлийн өдөр
```

Бусад цуваа: `DGS10` (АНУ-ын 10 жилийн бонд), `DTWEXBGS` (долларын индекс), `DCOILBRENTEU` (Brent нефть).
Түлхүүртэй JSON API хэрэгтэй бол fred.stlouisfed.org дээр үнэгүй бүртгүүлж `api_key` авна.

### 3.3 Дэлхийн банк — Pink Sheet (зэс, алт, нүүрс, нефтийн сарын үнэ)

```python
import io, re, requests, openpyxl

page = requests.get("https://www.worldbank.org/en/research/commodity-markets", timeout=60).text
xlsx = re.search(r'https?://[^"\']+CMO-Historical-Data-Monthly\.xlsx', page).group(0)  # Excel-ийн холбоос
wb = openpyxl.load_workbook(io.BytesIO(requests.get(xlsx, timeout=120).content), read_only=True)
ws = wb["Monthly Prices"]                                            # сарын үнийн хуудас
for r in list(ws.iter_rows(values_only=True))[-3:]:
    print(r[:5])                                                     # сүүлийн 3 сар
```

### 3.4 Дэлхийн банк — Open Data API (ДНБ, гадаад өр, жилийн тоо)

```python
import requests

url = "https://api.worldbank.org/v2/country/MNG/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=5"
for x in requests.get(url, timeout=60).json()[1]:
    print(x["date"], x["value"])                                     # Монголын ДНБ-ий өсөлт, %
```

Бусад үзүүлэлт: `FP.CPI.TOTL.ZG` (инфляц), `DT.DOD.DECT.CD` (гадаад өр), `FI.RES.TOTL.CD` (нөөц).

### 3.5 ОУВС (IMF) — DataMapper API (таамаг)

```python
import requests

url = "https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/MNG"   # бодит ДНБ-ий өсөлт
print(requests.get(url, timeout=60).json()["values"]["NGDP_RPCH"]["MNG"])  # он → утга (таамаг орсон)
```

### 3.6 Хятадын Статистикийн газар (NBS) — API байхгүй, HTML текст

```python
import re, requests

lst = requests.get("https://www.stats.gov.cn/english/PressRelease/", timeout=60).text
link = re.search(r'href="\./(\d{6}/t\d+_\d+\.html)"[^>]*>[^<]*Purchasing Managers', lst).group(1)
txt = requests.get("https://www.stats.gov.cn/english/PressRelease/" + link, timeout=60).text
print(re.search(r"manufacturing industry was (\d{2}\.\d)%", txt).group(1))   # PMI
```

### 3.7 Монголбанк — API байхгүй, Playwright хөтөч

Монголбанкны хуудас тоогоо JavaScript-ээр ачаалдаг тул энгийн `requests` хоосон «0.00» л авна. Тиймээс жинхэнэ хөтөч ажиллуулна:

```python
from playwright.sync_api import sync_playwright   # pip install playwright && playwright install chromium

with sync_playwright() as p:
    b = p.chromium.launch()                                          # харагдахгүй Chrome
    pg = b.new_page()
    pg.goto("https://www.mongolbank.mn/mn/currency-rates")
    pg.wait_for_function("() => /USD[\\s\\S]{0,80}?[1-9][\\d,]*\\.\\d{2}/.test(document.body.innerText)")
    print(pg.inner_text("main")[:500])                               # ханшийн текст
    b.close()
```

### 3.8 Telegram Bot API — мессеж илгээх

```python
import os, requests

requests.post(
    f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
    json={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": "Сайн уу! 📊"},
    timeout=30,
)
```

## 4. Дүрэм (санах)

- **API байвал → API.** Хурдан, тогтвортой, хуулийн дагуу.
- **API байхгүй → албан хуудсыг хөтчөөр.** Бүтэц өөрчлөгдвөл скрипт эвдэрнэ, «⚠» анхааруулга гарна.
- **Мэдээний сайт → ашиглахгүй.** Тоог буруу хуулах эрсдэлтэй.
- **Нууц түлхүүр → зөвхөн GitHub Secrets.** Кодонд, зурагт, чатад хэзээ ч бичихгүй.
