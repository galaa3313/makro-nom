# -*- coding: utf-8 -*-
"""
ДАШБОАРД БҮТЭЭХ: data/model.json + data/history/panel.csv + data/makro_history.xlsx
→ dashboard.html (нэг файл, өгөгдөл дотроо, интернэтгүй ч нээгдэнэ, татах товчтой)
"""
import base64                                                         # Excel-ийг файл дотор суулгах
import json                                                           # JSON
import os, re                                                             # зам

import pandas as pd                                                   # хүснэгт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # repo
RAW = "https://raw.githubusercontent.com/galaa3313/makro-nom/main/"   # GitHub дээрх шинэ хувилбар

model = json.load(open(os.path.join(ROOT, "data", "model.json"), encoding="utf-8"))
P = pd.read_csv(os.path.join(ROOT, "data", "history", "panel.csv"))
cols = ["month", "usd", "cny", "eur", "rub", "past12", "y12", "drift", "index", "forecast", "coal_kt", "exp_musd", "imp_musd",
        "ca_musd", "res_flow_musd", "cpi_yoy", "policy_rate", "copper_usd_t", "gold_usd_oz", "fed_upper",
        "top20", "mcap_bn", "stock_turnover_mn",
        "f_coal", "f_ca12", "f_metal", "f_real", "f_imp", "f_res12", "f_fed6"]
cols = [c for c in cols if c in P.columns]                              # байгаа баганууд л
rows = P[cols].round(3).astype(object).where(P[cols].notna(), None).values.tolist()   # NaN → null
xlsx = base64.b64encode(open(os.path.join(ROOT, "data", "makro_history.xlsx"), "rb").read()).decode()
csv_txt = P[cols].to_csv(index=False)

# Кодын файлууд (табд харуулна) ба тайлбар
FILES = [("scripts/fetch_all.py", "Өдөр бүр: ханш, ҮСХ, Fed, PMI, металл татаж Telegram руу илгээнэ"),
         ("scripts/backtest_fetch.py", "Сар бүр: бүх түүхэн цуваа татна (ҮСХ PxWeb API, Pink Sheet, federalreserve.gov, Монголбанк)"),
         ("scripts/model.py", "Загвар: 4 хүчин зүйлийн индекс, түүхэн тест, Excel, model.json"),
         ("scripts/build_dashboard.py", "Энэ дашбоардыг бүтээнэ"),
         ("scripts/api_examples.py", "Үнэгүй API-уудын жишээ код"),
         ("scripts/research/backtest_analyze.py", "Судалгаа: олон аргын харьцуулалт"),
         (".github/workflows/macro-data.yml", "Өдөр бүрийн автомат ажил (ажлын өдөр 10:07)"),
         (".github/workflows/backtest-data.yml", "Сар бүрийн 16-ны автомат ажил"),
         ("data/manual.json", "Гараар оруулах дохио (бонд, төсөв)")]
files = [{"path": f, "about": a, "text": open(os.path.join(ROOT, f), encoding="utf-8").read()}
         for f, a in FILES if os.path.exists(os.path.join(ROOT, f))]
try:
    import markdown                                                   # .md → HTML
    docs = "".join(markdown.markdown(open(os.path.join(ROOT, "docs", d), encoding="utf-8").read(), extensions=["tables", "fenced_code"])
                   + "<hr>" for d in ("BACKTEST.md", "API-GUIDE.md") if os.path.exists(os.path.join(ROOT, "docs", d)))
except ImportError:
    docs = "<p>markdown сан суугаагүй</p>"
BOOK = os.getenv("BOOK_URL", "book.html")                             # ном тусдаа файлд
MACRO = json.load(open(os.path.join(ROOT, "data", "macro.json"), encoding="utf-8"))   # өдөр бүрийн өгөгдөл
PAGES = "https://galaa3313.github.io/makro-nom/"
ap = os.path.join(ROOT, "data", "analysis.json")                    # салбарын шинжилгээ
ANALYSIS = json.load(open(ap, encoding="utf-8")) if os.path.exists(ap) else None
def _j(n):                                                          # data/ доторх JSON-ыг уншина (байхгүй бол None)
    q = os.path.join(ROOT, "data", n)
    return json.load(open(q, encoding="utf-8")) if os.path.exists(q) else None
ALERTS = {"alerts": (_j("alerts.json") or {}).get("alerts", [])[:60], "checked": (_j("alerts.json") or {}).get("checked"),
          "news": (_j("bond_news.json") or {}).get("items", [])[:20], "rules": (_j("alert_rules.json") or {}).get("rules", [])}                     # GitHub Pages хаяг

def _j(name, default):
    """data/ доторх JSON файлыг уншина, байхгүй бол анхны утга."""
    try:
        return json.load(open(os.path.join(ROOT, "data", name), encoding="utf-8"))
    except Exception:
        return default


html = open(os.path.join(ROOT, "scripts", "dashboard_template.html"), encoding="utf-8").read()

# Ханш зурах хэрэгсэл (scripts/fxdraw.js) ба өдрийн ханшийг загварт шууд суулгана (бусад орлуулалтаас ӨМНӨ, нэг л удаа)
_fxp = os.path.join(ROOT, "scripts", "fxdraw.js")                                     # зурах модулийн зам
if os.path.exists(_fxp):                                                                # файл байвал
    html = html.replace("/*FXDRAW_JS*/", open(_fxp, encoding="utf-8").read().replace("</", "<\\/"), 1)   # </script>-ээс хамгаална
# «📰 Мэдээ» (scripts/news.js) — data/news.json-оос уншиж зурна
_nwp = os.path.join(ROOT, "scripts", "news.js")                                       # мэдээний кодын зам
if os.path.exists(_nwp):                                                                # файл байвал
    html = html.replace("/*NEWS_JS*/", open(_nwp, encoding="utf-8").read().replace("</", "<\\/"), 1)   # </script>-ээс хамгаална
# «📊 Төсвийн өгөгдөл» судлагч (scripts/budget_explorer.js) — FXDRAW шиг загварт шууд суулгана; аймаг/сангийн өгөгдлийг data/bx.json болгож бэлдэнэ
_bxp = os.path.join(ROOT, "scripts", "budget_explorer.js")                            # судлагчийн кодын зам
if os.path.exists(_bxp):                                                                # файл байвал
    html = html.replace("/*BUDGET_EXPLORER_JS*/", open(_bxp, encoding="utf-8").read().replace("</", "<\\/"), 1)   # </script>-ээс хамгаална
    try:                                                                                # data/bx.json-г шинэчилнэ (ҮСХ-ны аймгийн хүснэгт + сангийн албан цэг)
        import importlib.util as _ilu                                                   # скриптийг модуль болгож ачаална
        _sp = _ilu.spec_from_file_location("bx_build", os.path.join(ROOT, "scripts", "bx_build.py"))   # bx_build.py
        _bm = _ilu.module_from_spec(_sp); _sp.loader.exec_module(_bm); _bm.main()       # ажиллуулна
    except Exception as _e:                                                             # алдаа гарвал сайтыг унагаахгүй
        print("bx.json алгасав:", _e)                                                   # анхааруулга
_fxd = _j("fx_daily.json", None)                                                        # Монголбанкны өдрийн ханш
if not (_fxd and _fxd.get("series", {}).get("USD")):                                    # байхгүй бол сарын ханшаар орлуулна
    try:
        import csv as _csv                                                              # CSV уншигч
        _s = {}                                                                         # валют → [[сар, ханш]]
        for _r in _csv.DictReader(open(os.path.join(ROOT, "data", "history", "fx_month.csv"), encoding="utf-8-sig")):
            if _r["Үзүүлэлт"] in ("USD", "CNY", "RUB", "EUR") and _r["value"] and _r["time"] >= "2010":   # 2010 оноос
                _s.setdefault(_r["Үзүүлэлт"], []).append([_r["time"][:7], float(_r["value"])])          # сар, ханш
        _fxd = {"updated": None, "src": "Монголбанкны албан ханш, сарын дундаж (ҮСХ DT_NSO_0700_008V1)", "freq": "M",
                "series": {k: sorted(v) for k, v in _s.items()}}                        # сарын цуваа
    except Exception as _e:
        print("ханшийн цуваа алгасав:", _e); _fxd = None                                # алдаа гарвал хоосон
html = html.replace("/*FXDAILY*/null", json.dumps(_fxd, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"), 1)   # хөнгөн ба бүрэн хувилбарт адил (≈60 KB)

# Нэгдсэн төсөв 1990 оноос (ҮСХ DT_NSO_0800_001V1, сая ₮) + тухайн оны Ерөнхий сайд
BUDHIST = {}
try:
    import csv
    for r in csv.DictReader(open("data/stats/budget_year.csv", encoding="utf-8-sig")):
        y = int(r["time"][:4]); k = {"Revenue": 0, "Expenditure": 1, "Balance": 2}.get(r["Indicator"])
        if y >= 1990 and k is not None and r["Total"] == "Total" and r["value"] not in ("", None):
            BUDHIST.setdefault(str(y), [None, None, None])[k] = float(r["value"])
    # ДНБ-ий бодит өсөлт (%) ба жилийн инфляц (12-р сарын жилийн өөрчлөлт, %)
    GROW, INFL = {}, {}
    for r in csv.DictReader(open("data/stats/gdp_year.csv", encoding="utf-8-sig")):
        if r["Statistical indicator"].startswith("Annual changes") and r["Economic activity"] == "Total" and r["value"]:
            GROW[r["time"].rstrip("*")[:4]] = round(float(r["value"]), 1)
    for r in csv.DictReader(open("data/history/cpi_yoy.csv", encoding="utf-8-sig")):
        if r["time"].endswith("-12") and r["value"] and r["time"][:4] not in INFL:
            INFL[r["time"][:4]] = round(float(r["value"]), 1)
    # Ажилгүйдлийн түвшин (ҮСХ, ажиллах хүчний судалгаа, жилээр)
    UNEMP = {}
    for r in csv.DictReader(open("data/stats/labour_main.csv", encoding="utf-8-sig")):
        if r["Indicator"].startswith("Unemployment rate") and r["Sex"] == "Total" and r["value"]:
            UNEMP[r["time"][:4]] = float(r["value"])
    BUDHIST = {"years": {y: v for y, v in sorted(BUDHIST.items()) if v[0]},           # орлоготой онууд л
               "unemp": UNEMP,
               "growth": GROW, "infl": INFL,
               "events": json.load(open("data/budget_events.json", encoding="utf-8")),
               "pm": json.load(open("data/pm_list.json", encoding="utf-8"))}
    # Шинэ он нэмэгдэхэд Ерөнхий сайдын мэдээлэл хараахан ороогүй бол сүүлийн Ерөнхий сайдыг түр тавьж, «шалгах» гэж тэмдэглэнэ
    _pm = BUDHIST["pm"].setdefault("years", {}); _auto = []
    for _y in BUDHIST["years"]:
        if _y not in _pm and _pm:
            _prev = max(k for k in _pm if k < _y) if any(k < _y for k in _pm) else None   # өмнөх хамгийн ойрын он
            if _prev: _pm[_y] = [_pm[_prev][-1]]; _auto.append(_y)                          # тухайн оны сүүлийн Ерөнхий сайд
    BUDHIST["pm"]["auto"] = _auto                                                          # автоматаар нөхсөн онууд
except Exception as e:
    print("төсвийн түүх алгасав:", e); BUDHIST = {}
# Хувийн нууц (дүрэм 4): зээлдүүлэгчийн жагсаалтаас зөвхөн байгууллагын нэрийг үлдээж, хувь хүнийг «хувь хүн (N)» гэж тоогоор харуулна
_ORG = re.compile(r"(ХХК|ХК|ББСБ|ХЗХ|ТӨК|ТӨҮГ|ОНӨҮГ|банк|bank|кредит|финанс|санхүү|сан\b|ХХБ|ХАСБ|ТДБ|ҮХО|ГХО|компани|LLC|ХОРШОО|хоршоо|групп|холдинг|лизинг|капитал|Засгийн газар|яам|газар\b)", re.I)   # байгууллагын тэмдэг
SHOW_LENDER_NAMES = True                                                 # Galaa 2026-12-28: зээлдүүлэгчийн нэр = АТГ-ын ХАСХОМ мэдүүлгийн нийтэд нээлттэй мэдээлэл → нэрийг харуулна
def _lenders_safe(v):                                                    # нэг мөр зээлдүүлэгчийг цэвэрлэнэ
    if SHOW_LENDER_NAMES: return v                                       # зөвшөөрсөн тул нэрийг хэвээр үлдээнэ
    if not isinstance(v, str) or not v.strip(): return v                 # хоосон бол хэвээр
    parts = [x.strip() for x in re.split(r"[,;\n]+", v) if x.strip()]   # таслал, цэгтэй таслалаар салгана
    orgs = [x for x in parts if _ORG.search(x)]                          # байгууллагууд
    n = len(parts) - len(orgs)                                           # хувь хүний тоо
    return ", ".join(orgs + ([f"хувь хүн ({n})"] if n else []))          # нэргүйгээр тоолно
def _mps_safe(o):                                                        # officials.json-ыг бүхэлд нь гүйж lenders-ийг цэвэрлэнэ
    if isinstance(o, dict): return {k: (_lenders_safe(v) if k == "lenders" else _mps_safe(v)) for k, v in o.items()}   # толь
    if isinstance(o, list): return [_mps_safe(x) for x in o]              # жагсаалт
    return o                                                             # бусад утга
json.dump(_mps_safe(_j("officials.json", {})), open(os.path.join(ROOT, "data", "officials_public.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))   # хөнгөн хуудас татах нийтийн (нэргүй) хувилбар
html = (html.replace("/*MODEL*/null", json.dumps(model, ensure_ascii=False))
            .replace("/*COLS*/[]", json.dumps(cols))
            .replace("/*ROWS*/[]", json.dumps(rows, ensure_ascii=False))
            .replace("/*XLSX*/\"\"", json.dumps(xlsx))
            .replace("/*CSV*/\"\"", json.dumps(csv_txt, ensure_ascii=False))
            .replace("/*RAW*/\"\"", json.dumps(RAW))
            .replace("/*BOOK*/\"index.html\"", json.dumps(BOOK))
            .replace("/*MACRO*/null", json.dumps(MACRO, ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*PAGES*/\"\"", json.dumps(PAGES))
            .replace("/*ANALYSIS*/null", json.dumps(ANALYSIS, ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*GLOSS*/[]", json.dumps(_j("glossary.json", []), ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*TG*/{}", json.dumps({"invite": _j("telegram.json", {}).get("invite", "")}, ensure_ascii=False))
            .replace("/*TGUIDE*/{}", json.dumps(_j("tender_guide.json", {}), ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*TAXRULES*/null", json.dumps(_j("tax_rules.json", {}), ensure_ascii=False).replace("</", "<\\/"))  # татварын дүрмийг хуудсанд шингээнэ (офлайн ажиллана)
            .replace("/*TLATEST*/{}", json.dumps(_j("tenders_latest.json", {}), ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*BUDHIST*/{}", json.dumps(BUDHIST, ensure_ascii=False, separators=(",", ":")))
            .replace("/*MPS*/{}", json.dumps(_mps_safe(_j("officials.json", {})), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
            .replace("/*ODS*/{}", json.dumps(_j("opendata_summary.json", {}), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
            .replace("/*SUPTOP*/{}", json.dumps(_j("shilen_suppliers_top.json", {}), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
            .replace("/*SHTOP*/{}", json.dumps(_j("shilen_top.json", {}), ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*FUELMKT*/{}", json.dumps(_j("fuel_market.json", {}), ensure_ascii=False).replace("</", "<\\/"))   # Шунхлайн шатахууны жишиг үнэ
            .replace("/*B27*/{}", json.dumps(_j("budget2027.json", {}), ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*DEBTHIST*/{}", json.dumps(_j("debt_history.json", {}), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))   # өрийн түүх: хэдийг зээлж, хэдийг төлсөн (Судлаач)
            .replace("/*ALERTS*/null", json.dumps(ALERTS, ensure_ascii=False).replace("</", "<\\/"))
            # Код, docs-ийг ХАМГИЙН СҮҮЛД оруулна (кодын текст дотор /*…*/ тэмдэг байгаа тул)
            # Аюулгүй байдал: нийтэд гарах хувилбарт эх код, баримт бичгийг оруулахгүй (PUBLIC_SRC=1 бол л оруулна)
            .replace("/*FILES*/[]", json.dumps(files if os.environ.get("PUBLIC_SRC") == "1" else [], ensure_ascii=False).replace("</", "<\\/"))
            .replace("/*DOCS*/\"\"", json.dumps(docs, ensure_ascii=False).replace("</", "<\\/")))   # Арга зүй (BACKTEST, API-GUIDE) нийтэд үргэлж — Аюулгүй байдлын ажилтан 2026-12-30 ✅ (R42-8)
# Нүүр хуудас (index.html) = нэгдсэн апп; dashboard.html = хуучин холбоос ажиллахаар ижил хуулбар
# Хөнгөн хувилбар (index.html — вэб/артефакт): том өгөгдлийг (гишүүд, Excel, CSV) хуудастай хамт биш, хэрэгтэй үед нь тусад нь татна → хурдан нээгдэнэ
P[cols].to_csv(os.path.join(ROOT, "data", "makro_panel.csv"), index=False, float_format="%.10g")   # 10 оронтой бүхэлтгэнэ — CI ба орон нутгийн бүтээлтийн сүүлийн оронгийн зөрүүгээс (tender.yml push-ын алдаа) сэргийлнэ
lite = (html.replace("const XLSX_B64 = " + json.dumps(xlsx), "const XLSX_B64 = \"\"")
            .replace("const CSV_TXT = " + json.dumps(csv_txt, ensure_ascii=False), "const CSV_TXT = \"\""))
if ANALYSIS and (ANALYSIS.get("state") or {}).get("ftree") and os.path.exists(os.path.join(ROOT, "data", "ftree.json")) \
        and (json.load(open(os.path.join(ROOT, "data", "ftree.json"), encoding="utf-8")).get("updated") == ANALYSIS.get("updated")):   # ftree.json нь analysis.json-той нэг тооцооных бол л хөнгөрүүлнэ (хуучирсан файлаас сэргийлнэ)   # 7.perf: хөнгөн хувилбарт задаргааны түүхийг data/ftree.json-оос дараа нь татна
    _full = json.dumps(ANALYSIS, ensure_ascii=False).replace("</", "<\\/")              # бүрэн хувилбарт шигтгэсэн ижил мөр
    _la = json.loads(json.dumps(ANALYSIS))                                                # гүн хуулбар (эх өгөгдөлд хүрэхгүй)
    _ft = _la["state"]["ftree"]; _k = max(_ft)                                            # хамгийн сүүлийн үе
    _la["state"]["ftree"] = {_k: _ft[_k]}                                                 # зөвхөн сүүлийн үеийг үлдээнэ (нүүрний хавтан шууд зурагдана)
    if isinstance(_la["state"].get("subs_rcp"), dict): _la["state"]["subs_rcp"].pop("years", None)   # татаасын он бүрийн задаргааг дараа нь татна
    _la["state"]["ftree_lazy"] = True                                                     # загварт «data/ftree.json-оос татаарай» гэсэн тэмдэг
    _lite = json.dumps(_la, ensure_ascii=False).replace("</", "<\\/")                   # хөнгөн мөр
    if _full in lite: lite = lite.replace(_full, _lite, 1)                                 # 1 удаа солино; олдохгүй бол хэвээр (бүрэн өгөгдөлтэй ажиллана)
    else: print("⚠ ANALYSIS мөр олдсонгүй — хөнгөрүүлэлт алгасав")                        # аюулгүй: юу ч эвдэхгүй
i0 = lite.find("\nlet MPS = {\""); i0 = i0 + 1 if i0 >= 0 else -1; i1 = lite.find("\n", i0)   # жинхэнэ зарлалт (кодын жагсаалт доторх биш)
if i0 > 0: lite = lite[:i0] + "let MPS = {};                                                    // хөнгөн хувилбар: data/officials.json-оос дараа нь татна" + lite[i1:]
open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8").write(lite)
# Бүрэн хувилбар (dashboard.html — нэг файл, интернэтгүй ч ажиллана)
open(os.path.join(ROOT, "dashboard.html"), "w", encoding="utf-8").write(html)
print("index.html (хөнгөн):", round(len(lite) / 1024), "KB")
print("dashboard.html:", round(len(html) / 1024), "KB")
