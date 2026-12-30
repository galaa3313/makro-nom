import re
# -*- coding: utf-8 -*-
"""
ШИНЖИЛГЭЭ: ханшийн таамгаас бусад салбар руу дамжих нөлөө + магадлал.

1. Ханшийн магадлал     P(ханш > X) = 1 − Φ((ln X − ln төв) ÷ σ),  σ = түүхэн алдаа × √(сар ÷ 12)
2. Бодлогын хүү          а) Тейлорын дүрэм: i* = r* + π + 0.5 × (π − 6)
                         б) Түүхэн магадлал: ижил нөхцөлд (инфляц > 10%, бодит хүү < 0) дараагийн 6 сард хүү өссөн давтамж
3. Барааны үнэ           12 сарын үнийн өөрчлөлт = α + β × 12 сарын ханшийн өөрчлөлт  (β = ханшийн дамжих нөлөө)
4. Шатахуун              АИ-92 өөрчлөлт = α + β × (Brent × USD/MNT) өөрчлөлт
5. Байр дүүргээр         чиг (2022 оноос) ба сүүлийн 12 сарын өөрчлөлтийн дундаж
6. Хүн ам, цалин         аймаг бүрийн сүүлийн утга ба өөрчлөлт
Гаралт: data/analysis.json
"""
import json
# Аймгийн англи нэр → монгол нэр (ҮСХ англиар өгдөг тул хөрвүүлнэ)
AIM_MN = {"Ulaanbaatar": "Улаанбаатар", "Arkhangai": "Архангай", "Bayan-Ulgii": "Баян-Өлгий", "Bayankhongor": "Баянхонгор", "Bulgan": "Булган",
          "Govi-Altai": "Говь-Алтай", "Dornogovi": "Дорноговь", "Dornod": "Дорнод", "Dundgovi": "Дундговь", "Zavkhan": "Завхан", "Uvurkhangai": "Өвөрхангай",
          "Umnugovi": "Өмнөговь", "Sukhbaatar": "Сүхбаатар", "Selenge": "Сэлэнгэ", "Tuv": "Төв", "Uvs": "Увс", "Khovd": "Ховд", "Khuvsgul": "Хөвсгөл",
          "Khentii": "Хэнтий", "Darkhan-Uul": "Дархан-Уул", "Orkhon": "Орхон", "Govisumber": "Говьсүмбэр"}                                                           # JSON
import math                                                           # магадлал (erf)
import statistics                                                     # R34-1: медиан
import os                                                             # зам
from datetime import datetime, timezone, timedelta                    # огноо
from decimal import Decimal, ROUND_HALF_UP                            # R34-6: тэгээс холдуулж бүхэлтгэх


def _rh(x, nd):
    """R34-6: тэгээс холдуулж бүхэлтгэнэ (9.25 → 9.3, −0.25 → −0.3); Python-ы round() шиг тэгш тоо руу биш."""
    q = Decimal(1).scaleb(-nd)                                        # 10^−nd алхам
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))   # str() → хөвөгч таслалын сүүлийг хасна


def f0(x):
    """R43-4: бүхэл хувь болгож хэвлэнэ — хуудасны JS toFixed(0)-тэй ижил (18.5 → «19»); Python-ы :.0f (18.5 → «18») биш."""
    return f"{_rh(x, 0):.0f}"                                          # R43-4: тэгээс холдуулж бүхэлтгээд бүхэл тоогоор


# R37-5: тоо/огнооны араас тийн ялгалын нөхцөл — dashboard_template.html-ийн mnSfx()-тэй ижил хүснэгт
_MN_SFX = {"gen": {1: "ний", 2: "ны", 3: "ны", 4: "ний", 5: "ны", 6: "ны", 7: "ны", 8: "ны", 9: "ний", 10: "ны", 20: "ны",   # харьяалахын тийн ялгал: «29-ний», «17-ны»
                   30: "ны", 40: "ний", 50: "ны", 60: "ны", 70: "ны", 80: "ны", 90: "ний", 100: "ны", 1000: "ны"},   # арав, зуу, мянгын үгс
           "abl": {1: "ээс", 2: "оос", 3: "аас", 4: "өөс", 5: "аас", 6: "гаас", 7: "гоос", 8: "аас", 9: "өөс", 10: "аас", 20: "иос",   # гарахын тийн ялгал: «12-оос», «21-ээс»
                   30: "аас", 40: "өөс", 50: "иас", 60: "аас", 70: "аас", 80: "наас", 90: "өөс", 100: "гаас", 1000: "наас"}}   # тавь → -иас, ная → -наас, мянга → -наас


def mn_sfx(x, kind="gen"):
    """R37-5: «2026-12-29» → «ний», «2026-11» → «ний», «50» → (abl) «иас», «1.20» → «ны». Сүүлийн дуудагдах тооны үгээр нөхцөл сонгоно."""
    T = _MN_SFX.get(kind, _MN_SFX["gen"])                             # нөхцөлийн хүснэгт
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\D*$", str(x if x is not None else ""))   # мөрийн хамгийн сүүлийн тоо (бутархайтай)
    if not m:                                                         # тоо алга
        return "аас" if kind == "abl" else "ны"                       # түгээмэл хэлбэр
    s = m.group(1).replace(",", "")                                   # мянганы таслалыг хасна
    if "." in s:                                                      # аравтын бутархай: бутархай хэсгийн сүүлээр дуудна (site_check 74-тэй ижил)
        s = s.split(".")[1].rstrip("0") or s.split(".")[0]            # «1.20» → «2», «3.0» → «3»
    n = int(s or 0)                                                   # бүхэл тоо
    if n == 0:                                                        # тэг — хүснэгтэд алга
        return "ээс" if kind == "abl" else "ийн"                      # «тэгээс», «тэгийн»
    k = n % 10 or (n % 100 or (100 if n % 1000 else 1000))            # уншлагын сүүлийн үг: нэгж → арав → зуу → мянга
    return T.get(k, "аас" if kind == "abl" else "ны")                 # хүснэгтэд байхгүй бол түгээмэл хэлбэр


def mn_d(x, kind="gen"):
    """R37-5: тоо/огноо + зураас + зөв нөхцөл: «2026-12-29-ний», «2026-12-21-ээс»."""
    return f"{x}-{mn_sfx(x, kind)}"                                   # огноо ба нөхцөл

import numpy as np                                                    # тооцоо
import pandas as pd                                                   # хүснэгт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
EX = os.path.join(D, "explorer")
UB = timezone(timedelta(hours=8))
model = json.load(open(os.path.join(D, "model.json"), encoding="utf-8"))
P = pd.read_csv(os.path.join(D, "history", "panel.csv"), index_col="month")
P.index = pd.PeriodIndex(P.index, freq="M")
FC = model["forecast_pct"]                                            # 12 сарын ханшийн таамаг, %
RMSE = model["rmse_pct"]
BASE = model["usd_base"]
# QA: өнөөдрийн албан ханш (Монголбанк, macro.json). Хадгаламж нээх, «одоогийнхоос чангарах» зэрэг өнөөдрөөс эхлэх тооцоог үүгээр хийнэ
try:
    _mx = json.load(open(os.path.join(D, "macro.json"), encoding="utf-8")).get("fx", {})   # macro.json-ийн ханшийн хэсэг
except Exception:
    _mx = {}                                                          # файл байхгүй бол хоосон
SPOT = float(_mx.get("usd") or BASE)                                  # өнөөдрийн USD/MNT (байхгүй бол суурь сарын дундаж)
SPOT_DATE = _mx.get("date")                                           # ханшийн огноо (жнь 2026-12-23)
SPOT_FROM = None                                                      # R18-1: энэ ханш хэдний өдрөөс хүчинтэй болсон (Баасан → амралтын өдрүүд)
# R18-1: өдрийн цуваа (fx_daily.json, Монголбанк) байвал түүнээс өнөөдөр (УБ цаг)-өөс хойш биш хамгийн сүүлийн албан ханшийг авна
try:
    _fxu = json.load(open(os.path.join(D, "fx_daily.json"), encoding="utf-8"))["series"]["USD"]   # [[огноо, ханш], ...]
except Exception:
    _fxu = []                                                         # файл байхгүй бол macro.json-оор үлдэнэ
_today = datetime.now(UB).date().isoformat()                          # өнөөдөр, Улаанбаатарын цагаар
_past = [r for r in _fxu if r[0] <= _today]                           # ирээдүйн огноотой мөрийг (урьдчилан зарласан) хасна
if _past:
    SPOT_DATE, SPOT = _past[-1][0], float(_past[-1][1])               # өнөөдөр хүчинтэй албан ханш ба огноо
    SPOT_FROM = SPOT_DATE                                             # ижил ханш үргэлжилсэн эхний өдрийг хайна
    for _d, _v in reversed(_past):                                    # хойноос нь урагш
        if float(_v) != SPOT:
            break                                                     # өөр ханш таарвал зогсоно
        SPOT_FROM = _d                                                # ижил ханштай өдөр
FC_LEVEL = round(BASE * (1 + FC / 100), 1)                            # R18-1: 12 сарын төв таамгийн түвшин (₮), 2 суурьт ижил
FC_SPOT = round((BASE * (1 + FC / 100) / SPOT - 1) * 100, 2)          # 12 сарын таамаг — өнөөдрийн ханшаас хэдэн %
SPOT_SET = SPOT_FROM or SPOT_DATE                                     # R39-3: ханшийг тогтоосон өдөр (valid_from), байхгүй бол хүчинтэй өдөр
SPOT_SET_TXT = f"{SPOT_SET}-нд тогтоосон"                             # R39-3: текст бүрт ижил «2026-12-28-нд тогтоосон» хэлбэр
_vnote = f"Монголбанкны албан ханш, {SPOT_SET_TXT}"                   # R39-3: тогтоосон өдрийг үгээр
if SPOT_FROM and SPOT_FROM != SPOT_DATE:
    _vnote += f"; шинэ ханш гартал хүчинтэй ({mn_d(SPOT_DATE)} байдлаар өөрчлөгдөөгүй)"   # R39-3: хүчинтэй өдөр нь тогтоосон өдрөөс өөр бол тайлбарлана
    if datetime.fromisoformat(SPOT_FROM).weekday() == 4:
        _vnote += " (Баасан гаригийн ханш амралтын өдрүүдэд үйлчилнэ)"  # Баасан бол амралтын өдрийн тайлбар
OUT = {"updated": datetime.now(UB).isoformat(timespec="minutes"), "fx_fc_pct": FC,
       # QA: ханшийн таамгийн 2 суурь — «fx_fc_pct» = суурь сарын дунджаас, «fc_pct_spot» = өнөөдрийн ханшаас (холихгүй байх)
       "fx_spot": {"usd": SPOT, "date": SPOT_DATE, "base": BASE, "base_period": model.get("as_of"), "fc_pct_base": FC, "fc_pct_spot": FC_SPOT,
                   "fc_level": FC_LEVEL,                              # R18-1: төв таамаг ₮ (usd×(1+fc_pct_spot%) ≈ base×(1+fc_pct_base%))
                   "valid_from": SPOT_FROM,                           # R18-1: энэ ханш хүчинтэй болсон эхний өдөр
                   "set_txt": SPOT_SET_TXT,                           # R39-3: «2026-12-28-нд тогтоосон» — дэлгэцэнд харуулах огнооны хэлбэр
                   "valid_note": _vnote}}                             # R18-1: уншигчид харуулах тайлбар
# R31-4: ханшийн 1 жилийн таамгийн НЭГ каноник блок — Сурах, Тооцоолуур, Ханш таб бүгд үүнийг уншина (2 суурийг нэрээр нь ялгана)
_fl, _fh = model.get("low_usd"), model.get("high_usd")                # ±1 алдааны хүрээ ₮ (model.py, суурь сарын дунджаас)
_fl2 = round(BASE * (1 + (FC - 2 * RMSE) / 100) / 100) * 100          # ±2 алдааны доод хил ₮ (100₮-өөр, template-ийн fxBand-тай ижил)
_fh2 = round(BASE * (1 + (FC + 2 * RMSE) / 100) / 100) * 100          # ±2 алдааны дээд хил ₮
_bp = model.get("as_of") or ""                                        # суурь сар (жнь 2026-11)
OUT["fx_fc"] = {"horizon": model.get("horizon"),                      # таамгийн сар (суурь сараас 12 сарын дараа)
                "level": FC_LEVEL,                                    # төв таамаг ₮ (2 суурьт ижил)
                "base_rate": BASE, "base_period": _bp,                # суурь = суурь сарын дундаж албан ханш
                "pct_from_base": round(FC, 2),                        # суурь сарын дунджаас өсөлт %
                "spot_rate": SPOT, "spot_date": SPOT_DATE,            # өнөөдрийн албан ханш ба огноо
                "spot_set_date": SPOT_SET, "spot_set_txt": SPOT_SET_TXT,   # R39-3: ханшийг тогтоосон өдөр ба үгээр бичсэн хэлбэр
                "pct_from_spot": FC_SPOT,                             # өнөөдрийн ханшаас өсөлт % (уншигчид үндсэн тоо)
                "rmse_pct": RMSE,                                     # түүхэн алдаа %
                "lo": _fl, "hi": _fh, "lo2": _fl2, "hi2": _fh2,       # ±1 ба ±2 алдааны хүрээ ₮
                "lo_pct_spot": round((_fl / SPOT - 1) * 100, 1) if _fl else None,   # доод хил өнөөдрийн ханшаас %
                "hi_pct_spot": round((_fh / SPOT - 1) * 100, 1) if _fh else None,   # дээд хил өнөөдрийн ханшаас %
                "label_main": (f"Ханшийн 1 жилийн таамаг: {FC_SPOT:+.1f}% — {SPOT_SET_TXT} өнөөдрийн албан ханш {SPOT:,.0f}₮-{mn_sfx(f'{SPOT:,.0f}', 'abl')} {FC_LEVEL:,.0f}₮ ({model.get('horizon')}) хүртэл; "   # үндсэн шошго
                               f"{_bp} сарын дундаж {BASE:,.0f}₮-өөс бодвол {FC:+.1f}%"),
                "label_base": f"{_bp} сарын дундаж ханш ({BASE:,.0f}₮)-өөс {FC:+.1f}%",   # суурь сарын шошго
                "label_spot": f"{SPOT_SET_TXT} өнөөдрийн албан ханш {SPOT:,.0f}₮-{mn_sfx(f'{SPOT:,.0f}', 'abl')} {FC_SPOT:+.1f}%",   # R39-3: өнөөдрийн шошго, тогтоосон өдрөөр
                "formula_level": f"{BASE:,.0f} × (1 + {FC:.2f} ÷ 100) = {FC_LEVEL:,.0f}₮ ≈ {SPOT:,.0f} × (1 + {FC_SPOT:.2f} ÷ 100)",   # төв таамгийн томьёо (2 суурь)
                "formula_band": (f"Хүрээ = {_bp} сарын дундаж ханш {BASE:,.0f}₮ × (1 + ({FC:.2f} ± {RMSE:.2f}) ÷ 100) ≈ {_fl:,}–{_fh:,}₮ (±1 алдаа, ≈68%; model.json-ийн бүхэлтгээгүй тоогоор)"   # хүрээний томьёо — суурь нь 11-р сарын дундаж (өнөөдрийн ханш биш)
                                 if _fl and _fh else None),
                "note": (f"Таамгийн загвар сарын дундаж ханшаар ажилладаг тул суурь нь {_bp} сарын дундаж {BASE:,.0f}₮. "   # яагаад 2 хувь вэ
                         f"Өнөөдрийн ханш {SPOT:,.0f}₮ аль хэдийн {(SPOT / BASE - 1) * 100:+.1f}% өссөн тул өнөөдрөөс тооцвол {FC_SPOT:+.1f}% үлдэнэ. "
                         f"«Одоогийн ханш × (1 + (таамаг ± алдаа) ÷ 100)» гэж өнөөдрийн ханшаар бодвол хүрээ таарахгүй — суурь сарын дунджаар бодно."),
                "src": "Монголбанкны албан ханш + сайтын загвар (model.json)"}   # эх сурвалж
# R23-2: CNY/EUR/RUB-г USD-тэй ИЖИЛ өдрөөр (fx_daily.json, Монголбанк) — macro.json-ийн 1 өдөр хоцорсон утгыг орлоно
try:
    _fxd = json.load(open(os.path.join(D, "fx_daily.json"), encoding="utf-8"))   # өдрийн ханшийн бүх цуваа
except Exception:
    _fxd = {}                                                         # файл байхгүй бол хоосон
_fxs = _fxd.get("series", {})                                         # валют → [[огноо, ханш], ...]
_xd = SPOT_FROM or SPOT_DATE                                          # USD-ийн тогтоосон өдөр (valid_from), байхгүй бол хүчинтэй өдөр
_xp = max((r[0] for r in _fxu if r[0] < _xd), default=None) if _xd else None   # өмнөх ажлын өдөр (USD цувааны өмнөх огноо)
_xmiss = []                                                           # тухайн өдөр утгагүй валютууд
_cross = {"date": _xd, "valid_on": SPOT_DATE, "prev_date": _xp,       # ханшийн огноо, өнөөдөр хүчинтэй өдөр, өмнөх өдөр
          "src": _fxd.get("src"), "src_file": "data/fx_daily.json"}  # эх сурвалж (Монголбанк)
for _c in ("CNY", "EUR", "RUB"):                                      # 3 валют тус бүр
    _m = {r[0]: float(r[1]) for r in _fxs.get(_c, [])}                # огноо → ханш
    _cross[_c.lower()] = _m.get(_xd)                                  # тогтоосон өдрийн ханш (байхгүй бол None)
    _cross[_c.lower() + "_prev"] = _m.get(_xp)                        # өмнөх өдрийн ханш (байхгүй бол None)
    if _m.get(_xd) is None or _m.get(_xp) is None:
        _xmiss.append(_c)                                             # дутуу валютыг тэмдэглэнэ
if _xmiss:
    _cross["note"] = f"⚠ {', '.join(_xmiss)}: {_xd} эсвэл {mn_d(_xp)} ханш fx_daily.json-д алга — хоосон (null) үлдээв"   # дутууг нуухгүй
OUT["fx_spot"]["cross"] = _cross                                      # R23-2: fx_spot-д нэмнэ
_fts = [t for t in (_mx.get("fetched"), _fxd.get("updated")) if t]   # 2 файлын татсан цаг
OUT["fx_spot"]["fetched"] = str(max(_fts, key=lambda t: datetime.fromisoformat(t.replace("Z", "+00:00")))) if _fts else None   # R23-2: хамгийн сүүлд татсан цаг (цагийн бүс тооцож харьцуулна)

sgnf = lambda v: "—" if v is None else f"{v:+.1f}"                   # тэмдэгтэй тоо (текстэд)
Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))                # стандарт хэвийн тархалтын CDF
_QR = {"1": "I", "2": "II", "3": "III", "4": "IV"}                       # улирлын ром тоо
def _qlabel(q):
    """QA: «2026-3» → «2026 оны III улирал» (түүхий YYYY-Q хэлбэрийг хэрэглэгчид харуулахгүй)."""
    q = str(q or "")
    return f"{q[:4]} оны {_QR[q[5]]} улирал" if len(q) == 6 and q[4] == "-" and q[5] in _QR else q


def load_ex(name):
    """Судлаачийн JSON-ыг ачаална (байхгүй бол None)."""
    p = os.path.join(EX, name + ".json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def ex_series(ds, **match):
    """dims-ийн утгаар (хэсэгчилсэн тааруулалт) цуваа олж pandas Series болгоно."""
    if not ds:
        return None
    for s in ds["series"]:
        ok = all(any(m.lower() in s["k"][i].lower() for m in (v if isinstance(v, list) else [v]))
                 for d, v in match.items() for i in [ds["dims"].index(d)])
        if ok:
            idx = pd.PeriodIndex([t[:7] for t in ds["times"]], freq="M")
            return pd.Series(s["v"], index=idx, dtype=float).dropna()
    return None


# ---------------------------------------------------------------- 1. Ханшийн магадлал
prob = []
for h in (3, 6, 12):
    mid = BASE * (1 + FC * h / 12 / 100)
    sig = RMSE / 100 * math.sqrt(h / 12)
    row = {"months": h, "center": round(mid), "thr": []}
    for x in (3650, 3700, 3800, 3900, 4000, 4200):
        row["thr"].append({"x": x, "p_above": round(100 * (1 - Phi((math.log(x) - math.log(mid)) / sig)), 1)})
    row["p_stronger"] = round(100 * Phi((math.log(SPOT) - math.log(mid)) / sig), 1)   # QA: төгрөг ӨНӨӨДРИЙН ханшаас чангарах магадлал (өмнө нь суурь сарын дунджаас байсан)
    row["p_stronger_base"] = round(100 * Phi((math.log(BASE) - math.log(mid)) / sig), 1)   # суурь сарын дунджаас чангарах (лавлах)
    prob.append(row)
OUT["fx_prob"] = prob

# ---------------------------------------------------------------- 2. Бодлогын хүү
pi = float(P["cpi_yoy"].dropna().iloc[-1])
pol = float(P["policy_rate"].dropna().iloc[-1])
taylor = 2.0 + pi + 0.5 * (pi - 6.0)                                  # r*=2%, зорилт 6%
H = P[["policy_rate", "cpi_yoy"]].dropna().copy()
H["d6"] = H["policy_rate"].shift(-6) - H["policy_rate"]               # дараагийн 6 сарын өөрчлөлт
H["real"] = H["policy_rate"] - H["cpi_yoy"]
cond = H[(H["cpi_yoy"] > 10) & (H["real"] < 0)].dropna()              # одоогийнхтой төстэй нөхцөл
n = len(cond)
def lr_round(vals, total=100):                                        # R36-2: хамгийн их үлдэгдлийн арга — бүхэлтгэсэн хувиудын нийлбэр яг 100
    fl = [math.floor(v) for v in vals]                                # R36-2: эхлээд доош бүхэлтгэнэ
    order = sorted(range(len(vals)), key=lambda i: -(vals[i] - fl[i]))   # R36-2: бутархай хэсэг ихээс бага руу
    for i in order[:total - sum(fl)]:                                 # R36-2: дутуу нэгжийг хамгийн их үлдэгдэлтэйд нэмнэ
        fl[i] += 1                                                    # R36-2: +1 нэгж
    return [float(v) for v in fl]                                     # R36-2: float (хуучин бүтэцтэй ижил төрөл)
_p3raw = ([100 * (cond["d6"] > 0).mean(), 100 * (cond["d6"] == 0).mean(), 100 * (cond["d6"] < 0).mean()] if n else None)   # R36-2: өсөх/хэвээр/буурах бүхэлтгээгүй хувь
_p3 = lr_round(_p3raw) if n else [None, None, None]                   # R36-2: нийлбэр 100 болох бүхэл хувь (бүх газар нэг утга)
OUT["policy"] = {
    "current": pol, "cpi": pi, "real": round(pol - pi, 2), "taylor": round(taylor, 1),
    "similar_months": n,
    "p_up": _p3[0],                                                   # R36-2: өсөх магадлал, % (нийлбэр 100 бүхэлтгэлтэй)
    "p_hold": _p3[1],                                                 # R36-2: хэвээр магадлал, %
    "p_down": _p3[2],                                                 # R36-2: буурах магадлал, %
    "p_raw": [round(v, 2) for v in _p3raw] if n else None,            # R36-2: бүхэлтгэхээс өмнөх [өсөх, хэвээр, буурах] хувь (лавлах)
    "p_rounding": "largest_remainder",                                # R36-2: бүхэлтгэлийн арга (нийлбэр = 100)
    "avg_up": round(float(cond.loc[cond["d6"] > 0, "d6"].mean()), 2) if n and (cond["d6"] > 0).any() else None,
    "avg_down": round(float(-cond.loc[cond["d6"] < 0, "d6"].mean()), 2) if n and (cond["d6"] < 0).any() else None,   # R33-3: буурсан үеийн дундаж бууралт, пп (эерэг хэмжээ; avg_up-тэй ижил түүхээс)
    "horizon": "6 сарын дараа",                                      # R33-3: магадлал = түүхэнд ижил нөхцөлд 6 сарын дараах хүүгийн өөрчлөлт (d6)
}
OUT["policy"]["source"] = "ҮСХ"                                       # анхдагч эх сурвалж: ҮСХ-ийн хүснэгт
# Монголбанкнаас шууд татсан бодлогын хүү (scripts/policy_rate_fetch.py → data/policy_rate.json) — шинэ бол ҮСХ-ийнхийг орлоно
_mb_p = os.path.join(D, "policy_rate.json")                           # Монголбанкны файлын зам
_mb = json.load(open(_mb_p, encoding="utf-8")).get("latest") if os.path.exists(_mb_p) else None   # сүүлийн шийдвэр
_ev0 = os.path.join(D, "events.json")                                 # ҮСХ-ийн хүүг огноолох үйл явдлууд
_nso_ev = [e for e in (json.load(open(_ev0, encoding="utf-8"))["events"] if os.path.exists(_ev0) else [])
           if e.get("cat") == "rate" and f"{pol:g}%" in e.get("title", "")]   # ҮСХ-ийн хүүтэй таарах шийдвэрүүд
_nso_since = max(e["date"] for e in _nso_ev) if _nso_ev else None     # ҮСХ-д тулгуурласан шийдвэрийн огноо
_nso_period = str(P["policy_rate"].dropna().index[-1])                # ҮСХ-ийн хүснэгтийн сүүлийн сар
if _mb and _mb.get("effective_from") and isinstance(_mb.get("rate"), (int, float)):   # файл зөв бүтэцтэй бол
    _eff = str(_mb["effective_from"])                                 # Монголбанкны хүчин төгөлдөр огноо
    _newer = (_eff >= _nso_since) if _nso_since else (float(_mb["rate"]) == pol or _eff[:7] >= _nso_period)   # ҮСХ-ээс хоцроогүй эсэх
    if _newer:                                                        # шинэ буюу ижил бол Монголбанкныхыг авна
        OUT["policy"]["current"] = float(_mb["rate"])                 # одоогийн бодлогын хүү (Монголбанк)
        OUT["policy"]["real"] = round(float(_mb["rate"]) - pi, 2)     # бодит хүүг дахин тооцно
        OUT["policy"]["source"] = "Монголбанк"                        # эх сурвалж
        OUT["policy"]["effective_from"] = _eff                        # хүчин төгөлдөр болсон огноо
# Зээлийн хүү (₮ ба валют) — бодлогын хүүтэй зөрүү
lr = load_ex("loan_rates")
mnt = ex_series(lr, Indicators="Domestic currency")
fxl = ex_series(lr, Indicators="Foreign currency")
if mnt is not None:
    j = pd.concat([mnt.rename("mnt"), P["policy_rate"]], axis=1).dropna()
    spread = float((j["mnt"] - j["policy_rate"]).tail(24).mean())
    OUT["loan_rates"] = {"mnt": round(float(mnt.iloc[-1]), 2), "mnt_period": str(mnt.index[-1]),
                         "fx": round(float(fxl.iloc[-1]), 2) if fxl is not None else None,
                         "spread": round(spread, 2)}
    OUT["loan_rates"]["nso_mnt"] = OUT["loan_rates"]["mnt"]           # R37-3: ҮСХ-ны цувааны төгрөгийн хүү (лавлах, картад хэрэглэхгүй)
    OUT["loan_rates"]["nso_fx"] = OUT["loan_rates"]["fx"]             # R37-3: ҮСХ-ны цувааны валютын хүү (лавлах)
    OUT["loan_rates"]["nso_spread"] = OUT["loan_rates"]["spread"]     # R37-3: ҮСХ-ны цуваагаар бодсон 2 жилийн дундаж зөрүү (лавлах)
    OUT["loan_rates"]["nso_period"] = OUT["loan_rates"]["mnt_period"]   # R37-3: ҮСХ-ны цувааны сүүлийн сар
    OUT["loan_rates"]["nso_series"] = "ҮСХ DT_NSO_0700_018V1 «Зээлийн жигнэсэн дундаж хүү» (⚠ шинэ эсвэл үлдэгдлийн зээл болох нь хүснэгтэд тодорхойгүй)"   # R37-3: цувааны нэр
    OUT["loan_rates"]["series"] = OUT["loan_rates"]["nso_series"]     # R37-3: картын бүх тоо аль цуваанаас (доор Монголбанкныхаар солигдож болно)
    OUT["loan_rates"]["series_kind"] = None                           # R37-3: «шинэ» | «үлдэгдэл» — ҮСХ-нд тодорхойгүй тул None
    OUT["loan_rates"]["fx_period"] = OUT["loan_rates"]["mnt_period"]  # R37-3: валютын хүүгийн сар (ижил цуваа)
# R37-3: Картын БҮХ тоог нэг цуваа, нэг сараар — Монголбанк «Тайлант сард олгосон» (шинэ зээл) төгрөг + валют, бодлогын хүү нь тухайн сарын эцэст хүчинтэй Монголбанкны хүү
_mbl = load_ex("mb_loan_rates")                                       # Монголбанкны зээлийн хүүгийн хүснэгт
_MB_MNT = "Тайлант сард олгосон төгрөгийн зээлийн ЖДХүү, салбарын ангилал болон секторын ангиллаар"   # шинэ төгрөгийн зээл (fin табын mnt_new-тэй ижил)
_MB_FX = "Тайлант сард олгосон гадаад валютын зээлийн ЖДХүү, салбарын ангилал болон секторын ангиллаар"   # шинэ валютын зээл (ижил хүснэгт)
def _mb_s(key):
    """Монголбанкны хүснэгтээс нэрээр (бүтэн тааруулалт) цуваа → pandas Series (сараар)."""
    for s in (_mbl or {}).get("series", []):                          # цуваа бүрээр
        if " · ".join(s["k"]) == key:                                 # нэр таарвал
            pv = [(t, v) for t, v in zip(_mbl["times"], s["v"]) if v is not None]   # хоосныг хасна
            return pd.Series([v for _, v in pv], index=pd.PeriodIndex([t for t, _ in pv], freq="M")) if pv else None   # Series
    return None                                                       # олдсонгүй
_mbm, _mbf = _mb_s(_MB_MNT), _mb_s(_MB_FX)                            # шинэ зээлийн хүү: төгрөг, валют
_prow = sorted(json.load(open(_mb_p, encoding="utf-8")).get("rows", []), key=lambda r: r["effective_from"]) if os.path.exists(_mb_p) else []   # Монголбанкны бодлогын хүүгийн шийдвэрүүд
def _pol_at(per):
    """Тухайн сарын сүүлийн өдөр хүчинтэй байсан бодлогын хүү (Монголбанк), олдохгүй бол None."""
    end = str(per.end_time.date())                                    # сарын сүүлийн өдөр
    r_ = [r["rate"] for r in _prow if r["effective_from"] <= end]     # тэр өдөр хүртэлх шийдвэрүүд
    return float(r_[-1]) if r_ else None                              # хамгийн сүүлийнх
if _mbm is not None and len(_mbm) and _prow:                          # Монголбанкны цуваа ба бодлогын хүү бий бол
    _pp = pd.Series([_pol_at(t) for t in _mbm.index], index=_mbm.index, dtype=float)   # сар бүрийн эцэст хүчинтэй бодлогын хүү
    _jm = pd.concat([_mbm.rename("l"), _pp.rename("p")], axis=1).dropna()   # зээлийн хүү ба бодлогын хүү (ижил сар)
    _per = str(_mbm.index[-1])                                        # картын нэг сар
    _sp24 = (_jm["l"] - _jm["p"]).tail(24)                            # сүүлийн 24 сарын зөрүү (ижил цуваа)
    _d12 = pd.concat([_jm["l"].diff(12).rename("d"), _jm["p"].diff(12).rename("p")], axis=1).dropna()   # 12 сарын өөрчлөлт (хадгаламжийн β-тай ижил арга)
    _beta_l = float(np.polyfit(_d12["p"], _d12["d"], 1)[0]) if len(_d12) > 24 and _d12["p"].std() > 0 else None   # зээлийн хүүгийн дамжилт β (≥25 ажиглалт)
    _r2_l = float(np.corrcoef(_d12["p"], _d12["d"])[0, 1] ** 2) if _beta_l is not None else None   # β-гийн тайлбарлах чадвар R² (0–1)
    _fx_same = float(_mbf[_per]) if _mbf is not None and pd.Period(_per, "M") in _mbf.index else None   # ИЖИЛ сарын валютын зээлийн хүү
    OUT.setdefault("loan_rates", {})                                  # ҮСХ-ны цуваа алга байсан ч бүтэц үүсгэнэ
    OUT["loan_rates"].update({
        "mnt": round(float(_mbm.iloc[-1]), 2),                        # шинэ төгрөгийн зээлийн хүү, % (= finance.loan_rate.mnt_new)
        "mnt_period": _per,                                           # сар (төгрөг, валют, зөрүү бүгд энэ сар)
        "fx": round(_fx_same, 2) if _fx_same is not None else None,   # шинэ валютын зээлийн хүү, % (ижил сар)
        "fx_period": _per if _fx_same is not None else None,          # валютын хүүгийн сар
        "spread": round(float(_sp24.mean()), 2),                      # 2 жилийн дундаж зөрүү, пп (ижил цуваа)
        "spread_n": int(len(_sp24)),                                  # дунджид орсон сарын тоо
        "spread_from": str(_sp24.index[0]), "spread_to": str(_sp24.index[-1]),   # дунджийн хугацаа
        "spread_now": round(float(_jm["l"].iloc[-1] - _jm["p"].iloc[-1]), 2),   # одоогийн зөрүү, пп (ижил сар)
        "policy_at": float(_jm["p"].iloc[-1]),                        # тэр сарын эцэст хүчинтэй бодлогын хүү, %
        "series": "Монголбанк — тайлант сард шинээр олгосон зээлийн жигнэсэн дундаж хүү (төгрөг / гадаад валют)",   # цувааны нэр
        "series_kind": "шинэ",                                        # шинээр олгосон зээл (үлдэгдэл биш)
        "source": "Монголбанк",                                       # эх сурвалж
        "beta_policy": round(_beta_l, 2) if _beta_l is not None else None,   # бодлогын хүүгийн 1 пп өөрчлөлт зээлийн хүүг хэдэн пп өөрчилдөг (түүхэн)
        "beta_n": int(len(_d12)),                                     # β-д орсон ажиглалтын тоо
        "beta_method": "12 сарын өөрчлөлтийн регресс: Δ12(шинэ төгрөгийн зээлийн хүү) = β × Δ12(бодлогын хүү), Монголбанк" if _beta_l is not None else None,   # аргачлал
        "beta_r2": round(_r2_l, 3) if _r2_l is not None else None,    # R²: β хэр найдвартай (бага бол ⚠)
        "pass_note": ("⚠ Зээлийн хүүгийн дамжилт тооцоогүй — бодлогын хүүгийн өөрчлөлт 1:1 дамжина гэсэн таамаг." if _beta_l is None else   # β алга бол таамаг
                      (f"⚠ Түүхэн дамжилт β {_beta_l:.2f} сул (R² {_r2_l:.2f}, {len(_d12)} сар) — түүх зээлийн хүүгийн хариуг тодорхой хэлэхгүй; β-гаар (if_up) ба бүрэн 1:1 (if_up_1to1) хоёр хувилбарыг хамт харуулна." if _r2_l < 0.3 else None)),   # R² бага бол сэрэмжлүүлэг
    })
    _up = OUT.get("policy", {}).get("avg_up")                         # бодлогын хүүг өсгөсөн үеийн дундаж өсөлт, пп
    if _up is not None:                                               # өсөлтийн дундаж бий бол зээлийн хүүгийн хувилбар
        _k = _beta_l if _beta_l is not None else 1.0                  # дамжилт: тооцоолсон β, алга бол ⚠ 1:1
        OUT["loan_rates"]["up_pp"] = round(float(_up), 2)             # бодлогын хүүгийн өсөлт, пп
        OUT["loan_rates"]["if_up"] = round(float(_mbm.iloc[-1]) + _k * float(_up), 2)   # зээлийн хүү ≈ одоогийн + β × өсөлт, %
        OUT["loan_rates"]["if_up_1to1"] = round(float(_mbm.iloc[-1]) + float(_up), 2)   # бүрэн (1:1) дамжвал, % (харьцуулах)
        OUT["loan_rates"]["if_up_formula"] = f"{float(_mbm.iloc[-1]):.2f} + {_k:.2f} × {float(_up):.2f} = {float(_mbm.iloc[-1]) + _k * float(_up):.2f}%"   # давтан бодох томьёо
    if OUT["loan_rates"].get("fx") is None:                           # ижил сарын валютын хүү алга бол
        OUT["loan_rates"]["fx_note"] = f"⚠ Монголбанкны валютын шинэ зээлийн хүү {_per}-нд алга."   # тоо зохиохгүй

# ---------------------------------------------------------------- 3–4. Барааны үнэ ба ханшийн дамжих нөлөө
pr = load_ex("prices")
usd = P["usd"]
GOODS = [("Gasoline, AI-92", "Бензин АИ-92 (1 л)", "fuel"), ("Diesel", "Дизель түлш (1 л)", "fuel"),
         ("Mutton, with bones", "Хонины мах, ястай (кг)", "meat"), ("Beef, with bones", "Үхрийн мах, ястай (кг)", "meat"),
         ("Beef, without bones", "Үхрийн мах, цул (кг)", "meat"), ("Horse meat", "Адууны мах (кг)", "meat"),
         ("Goat meat", "Ямааны мах (кг)", "meat"), ("Chicken", "Тахианы гуя, импорт (кг)", "meat"),
         ("Flour, first grade", "Гурил, 1-р зэрэг (кг)", "food"), ("Flour, second grade", "Гурил, 2-р зэрэг (кг)", "food"),
         ("Rice", "Будаа, цагаан будаа (кг)", "food"), ("Bread", "Талх (ширхэг)", "food"),
         ("Sugar", "Элсэн чихэр (кг)", "food"), ("Vegetable oil", "Ургамлын тос (1 л)", "food"),
         ("Potato", "Төмс (кг)", "food"), ("Egg", "Өндөг (ширхэг)", "food"),
         ("Milk, cows", "Үнээний сүү (л)", "food"), ("Cement", "Цемент (уут)", "build"),
         ("Fuelwood", "Түлээ (шуудай)", "build"), ("Canteen food", "Гуанзны хоол", "service")]


def passthrough(price, x, lag=0):
    """12 сарын лог өөрчлөлтүүдээр α, β, R² тооцно."""
    j = pd.concat([np.log(price).diff(12).rename("p"), np.log(x).diff(12).shift(lag).rename("x")], axis=1).dropna()
    if len(j) < 24:
        return None
    b, a = np.polyfit(j["x"], j["p"], 1)
    r2 = float(np.corrcoef(j["x"], j["p"])[0, 1] ** 2)
    return {"a": float(a), "b": float(b), "r2": r2, "n": len(j)}


goods = []
DRIFT = model["drift_pct"]                                            # ханшийн ердийн жилийн өөрчлөлт
for key, mn, grp in GOODS:
    s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": key})
    if s is None or len(s) < 30:
        continue
    s = s[~s.index.duplicated()]
    last, t = float(s.iloc[-1]), s.index[-1]
    yoy = (last / float(s[t - 12]) - 1) * 100 if (t - 12) in s.index else None
    # 1) Өөрийн чиг: сүүлийн 5 жилийн жилийн дундаж өсөлт (геометр)
    s5 = s[s.index >= t - 60]
    trend = ((s5.iloc[-1] / s5.iloc[0]) ** (12 / max(1, (s5.index[-1] - s5.index[0]).n)) - 1) * 100
    # 2) Ханшийн дамжих нөлөө: 0–12 сарын хоцрогдлоос хамгийн тохирохыг сонгоно (β > 0 байх ёстой)
    cands = [passthrough(s, usd, lag) | {"lag": lag} for lag in range(0, 13) if passthrough(s, usd, lag)]
    cands = [c for c in cands if c["b"] > 0]
    pt = max(cands, key=lambda c: c["r2"]) if cands else None
    use = pt is not None and pt["r2"] >= 0.1                          # сул хамааралтай бол ханшийг тооцохгүй
    fc = trend + (pt["b"] * (FC - DRIFT) if use else 0)               # чиг + ханш ердийнхөөс илүү сулрах нөлөө
    goods.append({"key": key, "name": mn, "group": grp, "last": round(last), "period": str(t),
                  "yoy": None if yoy is None else round(yoy, 1), "trend": round(trend, 1),
                  "beta": round(pt["b"], 2) if pt else None, "lag": pt["lag"] if pt else None,
                  "r2": round(pt["r2"], 2) if pt else None, "fx_used": use,
                  "fc_pct": round(fc, 1), "fc_price": round(last * (1 + fc / 100)),
                  "trend_window": f"{s5.index[0]} – {s5.index[-1]}"})   # R34-1: чиг бодсон бодит сарууд (эхлэх – дуусах)
    # R29-3: таамгийг задлах — fc = чиг + β × (ханшийн таамаг − ердийн сулрал); нэмэх загвар тул яг 2 хэсэгт хуваагдана
    _fxp = round(pt["b"] * (FC - DRIFT), 1) if use else 0.0         # ханшийн хэсэг, пп (ханш ердийнхөөс илүү сулрах нөлөө; ашиглаагүй бол 0)
    goods[-1].update(fc_fx_pp=_fxp,                                   # ханшийн хувь нэмэр, пп
                     fc_rest_pp=round(goods[-1]["fc_pct"] - _fxp, 1),   # бусад = 5 жилийн чиг (бөөрөнхийлөлтийг шингээнэ)
                     fc_fx_in={"fx_fc": round(FC, 2), "drift": round(DRIFT, 2),   # орц: ханшийн 12 сарын таамаг (суурь сарын дунджаас), ердийн жилийн сулрал
                               "basis": "fc_fx_pp = β × (ханшийн таамаг − ердийн сулрал); fc_rest_pp = 5 жилийн дундаж өсөлт (чиг)"})   # томьёо
OUT["goods"] = goods

# Шатахуун ↔ Brent (Дэлхийн банк) × ханш
pk = pd.read_csv(os.path.join(D, "history", "pink.csv")).replace("…", np.nan)
pk.index = pd.PeriodIndex(pk["time"], freq="M")
brent = pd.to_numeric(pk["brent"], errors="coerce").dropna()
ai = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": "Gasoline, AI-92"})
if ai is not None:
    bm = (brent * usd).dropna()                                       # Brent төгрөгөөр
    best = max((passthrough(ai, bm, lag) | {"lag": lag} for lag in range(0, 7) if passthrough(ai, bm, lag)), key=lambda r: r["r2"])
    cpi = P["cpi_yoy"]
    j = pd.concat([cpi.rename("c"), (np.log(ai).diff(12) * 100).shift(3).rename("f")], axis=1).dropna()
    k_cpi = float(np.polyfit(j["f"], j["c"], 1)[0]) if len(j) > 24 else None
    scen = []
    for nm, bchg in (("Brent өөрчлөгдөхгүй", 0), ("Brent +20%", 20), ("Brent −20%", -20)):
        x = (1 + FC / 100) * (1 + bchg / 100)
        pct = (math.exp(best["a"] + best["b"] * math.log(x)) - 1) * 100
        # R23-3: % = exp(α + β·ln(1+ханш%) + β·ln(1+Brent%)) − 1 → 3 хэсэгт задална (нийлбэр нь яг pct)
        _fxp = round((math.exp(best["b"] * math.log(1 + FC / 100)) - 1) * 100, 1)    # ханшийн хэсэг, пп (β × ханшийн таамаг)
        _brp = round((math.exp(best["b"] * math.log(1 + bchg / 100)) - 1) * 100, 1)  # Brent-ийн хэсэг, пп (β × Brent-ийн таамаглал)
        _al = round((math.exp(best["a"]) - 1) * 100, 1)                              # α — Brent, ханшаас үл хамаарах түүхэн дундаж өсөлт, %
        _dec = {"fx_pp": _fxp, "brent_pp": _brp,                                     # ханш ба Brent-ийн хувь нэмэр
                "other_pp": (_dec_o := round(round(pct, 1) - _fxp - _brp, 1)),                    # үлдэгдэл = α + хэсгүүдийн харилцан нөлөө + бөөрөнхийлөлт
                "alpha_pp": _al,                                                      # мэдээллийн: α дангаараа (other_pp-ийн гол хэсэг)
                "fx_chg": FC, "brent_chg": bchg, "beta": round(best["b"], 2), "lag": best["lag"],   # орцууд: ханш %, Brent %, β, хоцрогдол
                "beta_x": round(best["b"], 4),                                # R43-4: бүхэлтгээгүй β (4 орон) — 1.20^β-г уншигч давтан бодоход таарна
                "note": (f"Ханш: β {best['b']:.2f} × ханшийн 12 сарын таамаг {FC:+.1f}% ≈ {_fxp:+.1f} пп; "   # ханшийн хэсгийн тайлбар
                         f"Brent: β {best['b']:.2f} × Brent-ийн таамаглал {bchg:+d}% ≈ {_brp:+.1f} пп; "        # Brent-ийн хэсгийн тайлбар
                         f"бусад {_dec_o:+.1f} пп = загварын тогтмол α ≈{_al:+.1f}% (ҮСХ-ны сарын цуваан дахь АИ-92-ын жилийн өсөлтийн "   # α-ийн тайлбар
                         f"Brent×ханшаар тайлбарлагдаагүй дундаж хэсэг) + хэсгүүдийн үржвэрийн (харилцан) нөлөө + бөөрөнхийлөлт. "   # үлдэгдлийн бүрэлдэхүүн
                         f"⚠ Хоцрогдол ({best['lag']} сар): өнгөрсөн саруудын Brent-ийн өсөлт (жилд {round((float(brent.iloc[-1]) / float(brent.iloc[-13]) - 1) * 100, 1):+.1f}%) "   # хоцрогдлын анхааруулга
                         f"хувилбарт тусгайлан ороогүй — зөвхөн ирэх 12 сарын таамаглалыг β-гаар үржүүлнэ. "   # хоцрогдлын үргэлжлэл
                         f"⚠ Одоогийн үнэ өртгөөс доогуур (fuel.gap_vat), гаалийн татвар 2027.02.01-нд буцах нь энэ загварт ороогүй.")}   # загварт ороогүй хүчин зүйлс
        scen.append({"name": nm, "pct": round(pct, 1), "price": round(float(ai.iloc[-1]) * (1 + pct / 100)), "decomp": _dec})   # R23-3: задаргаатай
    OUT["fuel"] = {"ai92": round(float(ai.iloc[-1])), "period": str(ai.index[-1]),
                   "brent": round(float(brent.iloc[-1]), 1), "brent_period": str(brent.index[-1]),
                   "brent_yoy": round((float(brent.iloc[-1]) / float(brent.iloc[-13]) - 1) * 100, 1),
                   "beta": round(best["b"], 2), "lag": best["lag"], "r2": round(best["r2"], 2),
                   "cpi_per_10": None if k_cpi is None else round(k_cpi * 10, 2), "scenarios": scen,
                   # P2-11: Brent 10% өсөхөд ХҮИ хэдэн пп вэ = (АИ-92-ын мэдрэмж β × 10%) × (бензин 10% → ХҮИ) ÷ 10
                   "cpi_per_brent10": None if k_cpi is None else round(best["b"] * k_cpi * 10, 2)}
    for g in goods:                                                   # АИ-92-ын таамгийг Brent загвараар солино
        if g["key"].startswith("Gasoline"):
            g["fc_pct"], g["fc_price"], g["fuel_model"] = scen[0]["pct"], scen[0]["price"], True
            g["fc_fx_pp"] = scen[0]["decomp"]["fx_pp"]                # R29-3: Brent загварын ханшийн хэсэг (R23-3 задаргаа)
            g["fc_rest_pp"] = round(scen[0]["pct"] - g["fc_fx_pp"], 1)   # бусад = α + Brent (энэ хувилбарт 0) + харилцан нөлөө
            g["fc_fx_in"] = {"basis": "Brent × ханшийн загвар (fuel.scenarios[0].decomp)"}   # аль загвараас авсныг тэмдэглэнэ

# Одоогийн шатахууны үнэ = хамгийн шинэ нь: (а) ҮСХ-ны ДОЛОО ХОНОГИЙН үнэ (автомат), (б) fuel_now.json (Засгийн газрын шийдвэр, гараар)
fn_p = os.path.join(D, "fuel_now.json")
wk_p = os.path.join(D, "weekly.json")
WK = {}                                                               # ҮСХ долоо хоног: барааны нэр → (огноо, үнэ, өмнөх)
if os.path.exists(wk_p):
    for it in json.load(open(wk_p, encoding="utf-8"))["items"]:
        WK[it["k"][0]] = it
WMAP = {"Gasoline, AI-92": "Petrol, A-92,  l", "Diesel": "Diesel fuel,  l", "Mutton, with bones": "Mutton, kg", "Beef, with bones": "Beef, kg",
        "Beef, without bones": "Beef, without bones, kg", "Horse meat": "Horse meat, kg", "Goat meat": "Goat meat, kg",
        "Flour, first grade": "Flour, grade 1, prepacked, kg", "Flour, second grade": "Flour, grade 2, prepacked, kg", "Rice": "Rice, prepacked, kg",
        "Sugar": "Sugar, prepacked, kg, imported", "Vegetable oil": "Vegetable oil, l, imported", "Egg": "Egg, piece, domestic", "Milk, cows": "Milk, fresh, not pasteurised, l"}
for g in goods:                                                       # бараа бүрт ҮСХ-ны сүүлийн долоо хоногийн үнэ
    w = WK.get(WMAP.get(g["key"], ""))
    if w:
        g.update(week=w["price"], week_date=w["date"], week_prev=w["prev"])
# Евро АИ-92: ҮСХ зөвхөн долоо хоногоор (2026-04-өөс) өгдөг тул сарын загваргүй, тусдаа мөр болгоно
_wub = os.path.join(D, "explorer", "weekly_ub.json")                 # ҮСХ-ны УБ долоо хоногийн хүснэгт
if os.path.exists(_wub):
    _d = json.load(open(_wub, encoding="utf-8"))                      # бүх долоо хоногийн цуваа
    for _s in _d["series"]:
        if _s["k"][0] != "Аи-92, Евро, автобензин, л":               # зөвхөн Евро АИ-92
            continue
        _pts = [(t, v) for t, v in zip(_d["times"], _s["v"]) if v is not None and re.match(r"^\d{4}-\d\d-\d\d$", t)]   # хоосон долоо хоног, буруу хэлбэрийн огноог хасна
        if len(_pts) < 2:                                             # хангалттай өгөгдөлгүй бол алгасна
            break
        _t0 = _pts[-1][0]                                             # сүүлийн долоо хоног
        _ya = [v for t, v in _pts if t <= str(int(_t0[:4]) - 1) + _t0[4:]]   # 1 жилийн өмнөх үнэ (байвал)
        _i = next((i for i, g in enumerate(goods) if g["key"] == "Gasoline, AI-92"), -1) + 1   # АИ-92-ын дараа байрлуулна
        goods.insert(_i, {"key": "Euro AI-92", "name": "Бензин Евро АИ-92 (1 л)", "group": "fuel", "weekly_only": True,   # долоо хоногийн мөр
                          "last": round(_pts[-1][1]), "period": _t0[:7], "yoy": round((_pts[-1][1] / _ya[-1] - 1) * 100, 1) if _ya else None,   # жилийн өөрчлөлт (1 жил хүрээгүй бол None)
                          "trend": None, "beta": None, "lag": None, "r2": None, "fx_used": False, "fc_pct": None, "fc_price": None,   # таамаг хийхгүй (цуваа богино)
                          "week": _pts[-1][1], "week_date": _t0, "week_prev": _pts[-2][1], "since_first": _pts[0][0],   # сүүлийн 2 долоо хоног, цувааны эхлэл
                          "spark": [v for _, v in _pts[-156:]]})                # жижиг график: долоо хоногийн үнэ
        break
FN = json.load(open(fn_p, encoding="utf-8")) if os.path.exists(fn_p) else {}
for k, gk in (("ai92", "Petrol, A-92,  l"), ("diesel", "Diesel fuel,  l")):
    w = WK.get(gk)
    if w and (k not in FN or w["date"] >= FN[k]["since"]):            # ҮСХ шинэ бол гар оруулгыг орлоно
        FN[k] = {"price": w["price"], "since": w["date"], "src": "https://data.1212.mn (ҮСХ, долоо хоногийн үнэ DT_NSO_0600_001V4)",
                 "note": "ҮСХ-ны албан долоо хоногийн үнэ (автомат)", "auto": True}
OUT["fuel_now"] = FN
# ШТС-ын төрлөөрх үнэ (АИ-92/95/98, Евро-92, дизель) — компанийн албан үнийн жагсаалт (scripts/fuel_station_fetch.py)
_fs = os.path.join(D, "fuel_stations.json")
if os.path.exists(_fs):
    _F = json.load(open(_fs, encoding="utf-8"))
    OUT["fuel_st"] = {k: _F.get(k) for k in ("updated", "source", "url", "n_stations", "summary")}   # станц бүрийн жагсаалтгүйгээр (хөнгөн)
if FN:
    for g in goods:
        k = "ai92" if g["key"].startswith("Gasoline") else "diesel" if g["key"] == "Diesel" else None
        if k and k in FN and FN[k]["since"][:7] > g["period"]:
            n = FN[k]
            g.update(now=n["price"], now_since=n["since"], now_src=n["src"], now_note=n.get("note", ""))
            g["fc_price"] = round(n["price"] * (1 + g["fc_pct"] / 100))      # таамгийг шинэ суурь үнээс
    if "fuel" in OUT and "ai92" in FN and FN["ai92"]["since"][:7] > OUT["fuel"]["period"]:
        OUT["fuel"].update(now=FN["ai92"]["price"], now_since=FN["ai92"]["since"], now_src=FN["ai92"]["src"],
                           now_note=FN["ai92"].get("note", ""), now_auto=bool(FN["ai92"].get("auto")),     # P2-7: үнийн эх үүсвэр (ҮСХ автомат эсэх)
                           now_label=(f"ҮСХ долоо хоногийн үнэ, {FN['ai92']['since'][5:]}" if FN["ai92"].get("auto")   # P2-7: картын шошго
                                      else f"{mn_d(FN['ai92']['since'], 'abl')} · Засгийн газрын шийдвэр"))
        for s in OUT["fuel"]["scenarios"]:
            s["price"] = round(FN["ai92"]["price"] * (1 + s["pct"] / 100))


# ---------------------------------------------------------------- 11б. Хилийн (гаалийн) дундаж үнэ — ҮСХ импорт
# Томьёо: сарын хилийн үнэ $/т = Δ(үнийн дүн, мянган $) ÷ Δ(тоо хэмжээ, мянган тн)  (хүснэгт нь оны эхнээс өссөн дүнтэй)
BORDER = {}
im = load_ex("imports_main")
if im:
    T_ = im["times"]
    def cum(ind, com):
        for s_ in im["series"]:
            if s_["k"] == [ind, com]:
                return dict(zip(T_, s_["v"]))
        return {}
    for key, com in (("diesel", "Diesel /thous.t/"), ("petrol", "Petrol /thous.t/"), ("jet", "Jet fuel /thous.t/")):
        V, Q = cum("Value(USD.thous)", com), cum("Volume", com)
        rows = []
        for t_ in T_:
            y_, m_ = t_.split("-")
            pv = f"{y_}-{int(m_) - 1:02d}" if m_ != "01" else None   # 1-р сар бол өссөн дүн = сарын дүн
            if V.get(t_) is None or Q.get(t_) is None:
                continue
            dv = V[t_] - (V.get(pv) or 0) if pv else V[t_]
            dq = Q[t_] - (Q.get(pv) or 0) if pv else Q[t_]
            if dq and dq > 0.5:
                rows.append({"t": t_, "usd_t": round(dv / dq), "kt": round(dq, 1)})
        BORDER[key] = rows
    OUT["border"] = {k: v[-48:] for k, v in BORDER.items()}


# ---------------------------------------------------------------- 11в. Сар бүрийн өртөг ба жижиглэнгийн үнийн зөрүү
# Томьёо: илүү/дутуу ₮/л = жижиглэнгийн үнэ ÷ 1.1 − хилийн үнэ × ханш ÷ литр/т − 400₮ (тээвэр, түгээлт, ердийн ашиг) − татвар
# P2-9: дотоод зардлыг сар бүрийн үнийн түвшнээр (ХҮИ), 2026-08-аас өмнө гаалийн 5% татвартай тооцно
FG_C, FG_TAX, FG_CUT = 455, 20, "2026-08"                              # дотоод зардал ₮/л (2026-11 түвшин, АМГТГ 288×1.58), замын татвар ₮/л, гааль/онцгой хассан сар
# ҮСХ-д ХҮИ-ийн түвшин (индекс) алга, зөвхөн жилийн өсөлт (%) байгаа тул сар бүрийн түвшинг ойролцоолно:
# 12 сар тутам яг: түвшин(T−12) ÷ түвшин(T) = 1 ÷ (1 + инфляц_T); завсрын саруудад геометр жигд хуваарилна
_cy = P["cpi_yoy"].dropna()                                            # жилийн инфляц, %
_T = _cy.index[-1]; _cv = {}                                           # сүүлийн сар, үр дүн
for n in range(0, 37):                                                 # 3 жил хүртэл ухарна
    k_, r_ = divmod(n, 12)                                             # бүтэн жил, үлдэгдэл сар
    lv = 1.0
    for j in range(k_):                                                # бүтэн жил бүрийн яг харьцаа
        a_ = _T - 12 * j
        lv /= 1 + float(_cy.get(a_, _cy.iloc[-1])) / 100
    a_ = _T - 12 * k_                                                  # үлдэгдэл саруудыг тухайн жилийн инфляцаар
    lv /= (1 + float(_cy.get(a_, _cy.iloc[-1])) / 100) ** (r_ / 12)
    _cv[_T - n] = lv                                                   # түвшин(T−n) ÷ түвшин(T)
_cpi = pd.Series(_cv)                                                  # сүүлийн сар = 1 гэсэн харьцангуй түвшин
if BORDER:
    gap = {}
    # P2-10: АИ-92-ын нягт 0.760 (АМГТГ) → 1 тонн = 1,316 л (template-тэй ижил), дизель 1,190 л
    for key, gk, LT in (("petrol", "Gasoline, AI-92", 1316), ("diesel", "Diesel", 1190)):
        rs = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": gk})
        rs = rs[~rs.index.duplicated()] if rs is not None else None
        out = []
        for r in BORDER.get(key, [])[-24:]:
            pp = pd.Period(r["t"], "M")
            if rs is None or pp not in rs.index or pp not in usd.index:
                continue
            cost = r["usd_t"] * float(usd[pp]) / LT                              # импортын өртөг ₮/л (тухайн сарын ханшаар)
            ck = float(_cpi[pp]) if pp in _cpi.index else 1.0                   # P2-9: тухайн сарын үнийн түвшин ÷ сүүлийн сар (ойролцоо)
            dom = FG_C * ck                                                       # P2-9: тухайн сарын дотоод зардал ₮/л
            duty = 0.05 * cost if r["t"] < FG_CUT else 0.0                       # P2-9: 2026-08-аас өмнө гаалийн 5% (онцгой татварын дүн repo-д байхгүй)
            out.append({"t": r["t"], "border": r["usd_t"], "cost": round(cost), "retail": round(float(rs[pp])),
                        "fx": round(float(usd[pp]), 2), "lt": LT,                 # P2-8/P2-10: хэрэглэсэн ханш, литр/тонн (template буцааж тооцохгүй)
                        "dom": round(dom), "cpi_k": round(ck, 3), "duty": round(duty), "tax": round(FG_TAX + duty),   # P2-9: сарын зардал, татвар
                        "excise_excl": r["t"] < FG_CUT,                           # P2-9: онцгой татвар байсан ч тооцоонд ороогүй гэсэн тэмдэг
                        "road": FG_TAX, "customs": round(duty),                   # R40-3: хассан замын татвар ₮/л ба гаалийн татвар ₮/л (хуудсанд харуулах)
                        "ded": round(dom + FG_TAX + duty),                        # R40-3: нийт хассан дүн = дотоод зардал + замын + гааль ₮/л
                        "gap": round(float(rs[pp]) / 1.1 - cost - dom - FG_TAX - duty)})   # зөрүү = жижиглэн÷1.1 − өртөг − зардал − татвар
        gap[key] = out
    OUT["fuel_gap"] = gap
# R23-3: АИ-92-ын өртөг ↔ үнийн зөрүүг дизельтэй (diesel.cost_now/gap_now) НЭГ сууриар — НӨАТ-тай ба НӨАТ-гүй хоёуланг
#   «💡 Бодит өртөг» тооцоолууртай ижил: өртөг = (хилийн үнэ × ханш ÷ 1,316 + 455 + 20) × 1.1
if "fuel" in OUT and BORDER.get("petrol"):
    _pb_ = BORDER["petrol"][-1]                                        # АИ-92 (гаалийн «бензин»)-ийн сүүлийн сарын хилийн үнэ
    _pnow = float(OUT["fuel"].get("now") or OUT["fuel"]["ai92"])       # одоогийн жижиглэн (ҮСХ долоо хоног, эсвэл сарын)
    _pimp = _pb_["usd_t"] * SPOT / 1316                                # импортын өртөг ₮/л (өнөөдрийн ханш, 1 т = 1,316 л)
    _pcv = (_pimp + FG_C + FG_TAX) * 1.1                               # бүрэн өртөг ₮/л, НӨАТ-тай (ашиггүй)
    OUT["fuel"].update(cost_vat=round(_pcv),                           # өртөг НӨАТ-тай ₮/л
                       gap_vat=round(_pcv - _pnow),                    # өртөг − жижиглэн, НӨАТ-тай (+ бол өртгөөс доогуур)
                       gap_novat=round(_pcv / 1.1 - _pnow / 1.1),      # НӨАТ-гүй зөрүү = тооцоолуурын «илүү/дутуу»-ийн эсрэг тэмдэг
                       to_cost_pct=round((_pcv / _pnow - 1) * 100, 1), # өртөгт хүрэхэд үнэ хэдэн % өсөх вэ
                       cost_basis={"border": _pb_["usd_t"], "border_t": _pb_["t"], "fx": round(SPOT, 2), "fx_date": SPOT_DATE,   # орцууд: хилийн үнэ, ханш
                                   "imp": round(_pimp), "dom": FG_C, "tax": FG_TAX, "lt": 1316, "now": _pnow,              # импорт, зардал, татвар, литр/т, жижиглэн
                                   "formula": f"({_pb_['usd_t']:,} × {SPOT:,.2f} ÷ 1,316 + {FG_C} + {FG_TAX}) × 1.1 = {_pcv:,.0f}₮; {_pcv:,.0f} − {_pnow:,.0f} = {_pcv - _pnow:,.0f}₮/л (НӨАТ-гүйгээр {(_pcv - _pnow) / 1.1:,.0f}₮)",   # томьёо
                                   "note": "⚠ Гаалийн «бензин»-ий дундаж үнэд Евро, АИ-95 орсон тул АИ-92-ын бодит өртөг арай бага байж болно; ашиг ороогүй."})   # анхааруулга
# ---------------------------------------------------------------- 12. Дизелийн тусдаа загвар
# Томьёо: жижиглэнгийн үнэ = (хилийн үнэ $/т × ханш ÷ 1190 л/т + зардал 400₮ + татвар) × 1.1 (НӨАТ)
#         хилийн үнэ $/т ≈ Brent $/баррель × 7.45 (баррель/т) + «нэмэгдэл» (дизелийн хомсдол, өвлийн дизель, тээвэр)
dz = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": "Diesel"})
if dz is not None and "fuel" in OUT:
    dz = dz[~dz.index.duplicated()]
    bm = (brent * usd).dropna()
    reg = max((passthrough(dz, bm, lag) | {"lag": lag} for lag in range(0, 7) if passthrough(dz, bm, lag)), key=lambda r: r["r2"])
    # 2026 онд регресс хэр таарсан бэ (бодит vs загвар)
    tl = dz.index[-1]
    x12 = math.log(float(bm[tl - reg["lag"]]) / float(bm[tl - reg["lag"] - 12])) if (tl - reg["lag"] - 12) in bm.index else None
    reg_pred = (math.exp(reg["a"] + reg["b"] * x12) - 1) * 100 if x12 is not None else None
    act = (float(dz.iloc[-1]) / float(dz[tl - 12]) - 1) * 100
    # Инфляцад үзүүлэх нөлөө: дизелийн жилийн өөрчлөлт (3 сар хоцорч) → ХҮИ
    jj = pd.concat([P["cpi_yoy"].rename("c"), (np.log(dz).diff(12) * 100).shift(3).rename("f")], axis=1).dropna()
    k_cpi_d = float(np.polyfit(jj["f"], jj["c"], 1)[0]) if len(jj) > 24 else None
    L_T, BBL = 1190, 7.45                                            # литр/тонн, баррель/тонн
    C_L = FG_C + FG_TAX                                              # R22-2: зардал ₮/л = дотоод зардал 455 (АМГТГ 288×1.58) + замын татвар 20 — «Бодит өртөг»-тэй нэг суурь (хуучин эх сурвалжгүй 400₮-ийг орлоно)
    now = FN.get("diesel", {}).get("price") or float(dz.iloc[-1])
    br_now = float(brent.iloc[-1]); fx_fc = BASE * (1 + FC / 100)
    # Нэмэгдэл = хилийн бодит үнэ (ҮСХ гааль) − 7.45 × Brent (хилийн үнэ 1–2 сар хоцорч тогтдог тул өмнөх 2 сарын дундаж Brent)
    def prem_at(row):
        pp = pd.Period(row["t"], "M"); b2 = [float(brent[pp - k]) for k in (1, 2) if (pp - k) in brent.index]
        return row["usd_t"] - BBL * (sum(b2) / len(b2)) if b2 else None
    drows = BORDER.get("diesel", [])
    if drows:
        last_b = drows[-1]
        prem_crisis = prem_at(last_b)                                   # одоогийн (хамгийн сүүлийн сарын) нэмэгдэл
        norm_rows = [r for r in drows if "2024-07" <= r["t"] <= "2025-12"]   # хямралаас өмнөх 18 сар
        pn = [prem_at(r) for r in norm_rows if prem_at(r) is not None]
        prem_norm = sum(pn) / len(pn) if pn else 290.0
        border_known = {"last": last_b["usd_t"], "last_t": last_b["t"]}
    else:
        border_known = {"last": 1551, "last_t": "2026-10"}
        prem_crisis, prem_norm = 1551 - 125 * BBL, 290.0
    def retail(brent_usd, prem, fx, tax=0):
        b = brent_usd * BBL + prem                                     # хилийн үнэ $/т
        return b, (b * fx / L_T + C_L + tax) * 1.1                     # R22-2: C_L = 455 + 20₮ (замын татвар орсон), tax = нэмэлт татвар (жнь +150₮)
    scen = []
    # R16-7: нэмэгдлийг өмнөх 2 сарын Brent-ээр хэмжсэн (хилийн үнэ 1–2 сар хоцордог) тул одоогийн Brent-д нэмэх нь загварын хувьд зөв;
    # хилийн үнэ 1,572 → ≈1,381 болж буурах нь Brent аль хэдийн буурсныг тусгана. Тоог өөрчлөхгүй, харин нэрийг үнэн болгов (Brent одоогийн N $)
    # R20-2: хямралын нэмэгдлийг хэдэн сарын Brent-ээр бодсоныг нэрэнд үнэнээр бичнэ (жнь 9–10-р сар, ≈121 $)
    _lp = pd.Period(border_known["last_t"], "M")                      # хилийн үнийн сүүлийн сар
    _pm = [_lp - k for k in (2, 1) if (_lp - k) in brent.index]        # нэмэгдэл бодсон өмнөх 2 сар
    _pb = sum(float(brent[x]) for x in _pm) / len(_pm) if _pm else None   # тэр 2 сарын дундаж Brent $
    _pm_t = "–".join(str(x.month) for x in _pm) + "-р сарын" if _pm else "өмнөх 2 сарын"   # «9–10-р сарын» гэх мэт
    _cr_nm = (f"Нийлүүлэгчийн нэмэгдэл өндөр хэвээр ({prem_crisis:,.0f} $/т, хэвийн үед ≈{prem_norm:,.0f} $/т; {_pm_t} Brent ≈{_pb:.0f} $-оор бодсон), "   # R20-2/R36-6: хямралын хувилбарын нэр, хэвийн түвшинтэй
              f"Brent одоогийн {br_now:.0f} $ хилийн үнэд бүрэн шингэнэ") if _pb else f"Нийлүүлэгчийн нэмэгдэл өндөр хэвээр, Brent одоогийн {br_now:.0f} $"   # R36-6: «нэмэгдэл» хэнийх болохыг
    _hold_prem = border_known["last"] - br_now * BBL                  # R20-2: хилийн үнэ яг одоогийнхоор үлдэх нэмэгдэл (Brent×7.45 + нэмэгдэл = сүүлийн хилийн үнэ)
    for nm, bm_, pr_, tx in ((f"Хилийн үнэ одоогийнхоороо ({border_known['last']:,.0f} $/т) үлдвэл", 1.0, _hold_prem, 0),   # R20-2: шинэ эхний хувилбар
                             (_cr_nm, 1.0, prem_crisis, 0),           # R20-2: хуучин «Хямрал үргэлжилнэ» — таамаглалыг нэрэнд
                             ("Төв (татвар буцаахгүй гэж үзвэл): нэмэгдэл хагас хэвийн болно, Brent хэвээр", 1.0, (prem_crisis + prem_norm) / 2, 0),   # R28-5: татваргүй гэдгийг нэрэнд
                             ("Хэвийн байдал (нэмэгдэл хямралаас өмнөх түвшин)", 1.0, prem_norm, 0),
                             ("Төв + 2027-02-01-ээс гаалийн татвар буцвал (жишээ +150₮/л, ⚠ хэмжээ баталгаажаагүй)", 1.0, (prem_crisis + prem_norm) / 2, 150),   # R28-5: 150₮ нь албан хэмжээ биш
                             ("Төв + Brent +20%", 1.2, (prem_crisis + prem_norm) / 2, 0),
                             ("Төв + Brent −20%", 0.8, (prem_crisis + prem_norm) / 2, 0)):
        b, r = retail(br_now * bm_, pr_, fx_fc, tx)
        _pr = round(r, -1)                                             # R14-2: харагдах (10₮-өөр бөөрөнхийлсөн) таамгийн үнэ
        scen.append({"name": nm, "border": round(b), "price": _pr,
                     "pct": round((_pr / now - 1) * 100, 1),                 # R14-2: хувь = харагдах үнэ ÷ суурь − 1 (хүснэгт, тайлбар нэг тоо)
                     "base": now,                                             # R14-2: суурь = одоогийн бодит үнэ (ҮСХ долоо хоног), урвуу бодохгүй
                     "base_date": FN.get("diesel", {}).get("since"),          # R14-2: суурь үнийн огноо (YYYY-MM-DD)
                     "is_central": nm.startswith("Төв (татвар буцаахгүй")})    # R20-2/R28-5: төв хувилбарын тэмдэг (индексээр бус үүгээр олно)
    scen_c = next(x for x in scen if x["is_central"])                 # R20-2: төв хувилбар (эхний мөр нэмэгдсэн тул scen[1] биш)
    # R20-3: даах хилийн үнэ ба «өртгөөс доогуур» хоёулаа «💡 Бодит өртөг» хүснэгтийн (fuel_gap «Одоо*» мөр) нэг суурьтай:
    #   ханш = өнөөдрийн албан ханш SPOT (Монголбанк), дотоод зардал FG_C = 455₮/л (АМГТГ 288 × 1.58), замын татвар FG_TAX = 20₮/л, НӨАТ 10%
    #   өртөг ₮/л (НӨАТ-тай) = (хилийн үнэ × ханш ÷ 1,190 + 455 + 20) × 1.1
    #   даах хилийн үнэ $/т = (жижиглэн ÷ 1.1 − 455 − 20) × 1,190 ÷ ханш
    be_fx = SPOT                                                      # R20-3: өнөөдрийн албан ханш (хүснэгтийн «Одоо*»-той ижил)
    be_fx_label = f"Монголбанкны {SPOT_SET_TXT} албан ханш {be_fx:,.2f}₮"   # R39-3: картын ханшийн шошго, тогтоосон өдрөөр
    be_border = (now / 1.1 - FG_C - FG_TAX) * L_T / be_fx            # R20-3: одоогийн үнэ даах хилийн үнэ (хүснэгтийн зардлаар)
    _imp = border_known["last"] * be_fx / L_T                        # R20-3: импортын өртөг ₮/л (сүүлийн хилийн үнэ × ханш ÷ 1,190)
    _cost = (_imp + FG_C + FG_TAX) * 1.1                              # R20-3: бүрэн өртөг ₮/л, НӨАТ-тай (ашиггүй)
    below_cost = {"per_l": round(_cost - now),                        # R20-3: өртөг − жижиглэн, ₮/л (НӨАТ-тай; + бол өртгөөс доогуур зарж байна)
                  "per_l_ex_vat": round((_cost - now) / 1.1),         # R20-3: НӨАТ-гүй зөрүү = хүснэгтийн «Зөрүү» (−тэмдэггүй)
                  "cost": round(_cost), "now": now, "now_since": FN.get("diesel", {}).get("since"),   # R20-3: өртөг, жижиглэн ба түүний огноо
                  "border": border_known["last"], "border_t": border_known["last_t"],   # R20-3: хэрэглэсэн хилийн үнэ ба сар
                  "fx": round(be_fx, 2), "fx_date": SPOT_DATE, "imp": round(_imp), "dom": FG_C, "tax": FG_TAX, "lt": L_T,   # R20-3: тооцооны орцууд
                  "breakeven_border": round(be_border),               # R20-3: ижил суурьтай даах хилийн үнэ
                  "formula": f"({border_known['last']:,} × {be_fx:,.2f} ÷ {L_T:,} + {FG_C} + {FG_TAX}) × 1.1 = {_cost:,.0f}₮; {_cost:,.0f} − {now:,.0f} = {_cost - now:,.0f}₮/л",   # R20-3: томьёо
                  "label": (f"{mn_d(border_known['last_t'])} хилийн үнэ {border_known['last']:,} $/т, өнөөдрийн ханшаар дизелийн өртөг ≈{_cost:,.0f}₮/л (НӨАТ-тай, ашиггүй), "
                            f"харин жижиглэн {now:,.0f}₮ → литр бүр ≈{_cost - now:,.0f}₮ өртгөөсөө доогуур (НӨАТ-гүйгээр ≈{(_cost - now) / 1.1:,.0f}₮). "
                            f"12-р сарын хилийн үнэ ⚠ хараахан нийтлэгдээгүй.") if _cost > now else
                           (f"Өнөөдрийн ханш, {mn_d(border_known['last_t'])} хилийн үнээр дизелийн өртөг ≈{_cost:,.0f}₮/л — жижиглэн {now:,.0f}₮ өртгөөс ≈{now - _cost:,.0f}₮ дээгүүр.")}   # R20-3: товч тайлбар
    OUT["diesel"] = {"now": now, "now_since": FN.get("diesel", {}).get("since"), "ussx": float(dz.iloc[-1]), "period": str(tl),
                     "yoy": round(act, 1), "reg": {"beta": round(reg["b"], 2), "lag": reg["lag"], "r2": round(reg["r2"], 2), "pred_2026": round(reg_pred, 1) if reg_pred else None},
                     "cpi_per_10": round(k_cpi_d * 10, 2) if k_cpi_d else None,
                     "brent": br_now, "fx_fc": round(fx_fc), "border_last": border_known["last"], "border_last_t": border_known["last_t"],
                     "prem_crisis": round(prem_crisis), "prem_norm": round(prem_norm), "breakeven_border": round(be_border),
                     "prem_def": (f"Нийлүүлэгчийн нэмэгдэл = хилийн үнэ (ҮСХ, гаалийн дундаж $/т) − Brent-ээс бодсон үнэ (Brent $/баррель × {BBL} баррель/т, өмнөх 2 сарын дундаж Brent). "   # R36-6: нэмэгдлийн тодорхойлолт
                                  f"Brent = дэлхийн газрын тосны жишиг үнэ. Одоо {prem_crisis:,.0f} $/т; хэвийн үед " + ("(2024-07 – 2025-12-ын дундаж)" if drows and pn else "⚠ (хилийн үнийн өгөгдөлгүй — орлуулах утга)") + f" ≈{prem_norm:,.0f} $/т."),   # R36-6: одоогийн ба хэвийн түвшин
                     "be_fx": round(be_fx, 2), "be_fx_label": be_fx_label,       # R16-7: даах хилийн үнийг бодсон ханш ба шошго (картад харуулна)
                     "be_basis": f"«Бодит өртөг» хүснэгттэй ижил: ханш {be_fx:,.2f}₮, дотоод зардал {FG_C}₮ + замын татвар {FG_TAX}₮, НӨАТ 10%",   # R20-3: нэг суурийн тайлбар
                     "below_cost": below_cost,                                    # R20-3: одоо өртгөөс хэд доогуур
                     "scen_note": f"Хувилбарын үнэ = (хилийн үнэ × 12 сарын таамаг ханш {fx_fc:,.0f}₮ ÷ {L_T:,} + дотоод зардал {FG_C}₮ + замын татвар {FG_TAX}₮ + нэмэлт татвар) × 1.1; хилийн үнэ = Brent × {BBL} + нэмэгдэл",   # R20-2/R22-2: хувилбарын томьёо (зардал «Бодит өртөг»-тэй ижил)
                     "cost_dom": FG_C, "cost_tax": FG_TAX,                       # R22-2: бүх тооцоонд нэг дотоод зардал ба замын татвар ₮/л (template-д 400₮ гэж бичихгүй)
                     "cost_now": round(_cost),                                    # R22-2: өнөөдрийн ханш × сүүлийн хилийн үнээр дизелийн өртөг ₮/л (НӨАТ-тай, ашиггүй)
                     "gap_now": round(_cost - now),                               # R22-2: өртөг − одоогийн жижиглэн, ₮/л (+ бол өртгөөс доогуур зарж байна; site_check 33 тоо шаардана)
                     "gap_now_pct": round((_cost / now - 1) * 100, 1),            # R22-2: зөрүү ÷ одоогийн үнэ, % (өртөг одоогийн үнээс хэдэн % өндөр)
                     "gap_now_pct_of_cost": round((1 - now / _cost) * 100, 1),    # R22-2: жижиглэн өртгөөсөө хэдэн % доогуур
                     "basis_note": (f"Өртөг ≈{_cost:,.0f}₮/л ба даах хилийн үнэ {be_border:,.0f} $/т: өнөөдрийн ханш {be_fx:,.0f}₮ ({SPOT_SET_TXT}), "   # R22-2: аль тоо ямар суурьтайг нэг мөрөнд
                                    f"{mn_d(border_known['last_t'])} хилийн үнэ {border_known['last']:,} $/т, дотоод зардал {FG_C}₮ + замын татвар {FG_TAX}₮, НӨАТ 10%. "
                                    f"Хувилбарууд: 12 сарын таамаг ханш {fx_fc:,.0f}₮-өөр, мөн {FG_C}₮ + {FG_TAX}₮ зардалтай; "   # R22-2: хувилбарын суурь
                                    f"тиймээс «хилийн үнэ одоогийнхоороо» хувилбар өртгөөс ялгарах шалтгаан нь зөвхөн ханшийн таамаг."),
                     "scenarios": scen, "central": scen_c,                       # R20-2: төв хувилбар тэмдгээр
                     "central_label": "Төв (татвар буцаахгүй гэж үзвэл)",       # R28-5: Нүүр, хүснэгтэд харуулах товч нэр
                     "tax_note": ("⚠ «Төв» хувилбарт 2027-02-01-ээс шатахууны импортын гаалийн татварын 0% дуусахыг (Засгийн газар, 2026-08-05) оруулаагүй: "   # R28-5: татварын анхааруулга
                                  "буцах татварын хувь, хэмжээ ⚠ албан эх бичвэрээр баталгаажаагүй (албан эх сурвалжаас хэмжээг олоогүй), онцгой албан татварын тэглэлт хэзээ дуусах нь ⚠ олдоогүй. "   # R28-5: юу дутуу байгааг шууд хэлнэ
                                  "«+150₮/л» мөр нь зөвхөн жишээ дүн."),                                                    # R28-5: 150₮ албан тоо биш
                     "prem_note": (f"«Төв»-ийн нэмэгдэл = (одоогийн {prem_crisis:,.0f} + хямралаас өмнөх {prem_norm:,.0f}) ÷ 2 = {(prem_crisis + prem_norm) / 2:,.0f} $/т — "   # R28-5: нэмэгдлийн таамаглалын томьёо
                                   "хоёрын дундаж болно гэсэн таамаглал, албан мэдээ биш ⚠.")}                           # R28-5: үндэслэлгүйг илэн бичнэ
    for g in goods:                                                   # дизелийн таамгийг энэ загвараар солино
        if g["key"] == "Diesel":
            g["fc_pct"], g["fc_price"], g["fuel_model"] = scen_c["pct"], scen_c["price"], True   # R20-2: төв хувилбар
            g["fc_base"], g["fc_base_date"] = scen_c["base"], scen_c["base_date"]   # R14-2: таамгийн суурь үнэ ба огноо (хүснэгтийн дарж харах тайлбарт)
            # R29-3: дизелийн загвар нь өртгийн томьёо (хилийн үнэ × ханш + зардал + татвар) — ханшийн хэсгийг цэвэр салгах боломжгүй тул null
            g["fc_fx_pp"], g["fc_rest_pp"] = None, None               # задаргаагүй
            g["fc_fx_in"] = {"basis": "задлах боломжгүй: өртгийн томьёо (diesel.scen_note)"}   # шалтгаан
for g in goods:                                                       # R29-3: задаргааны нийлбэрийг шалгана
    if g.get("fc_pct") is None:                                       # таамаггүй мөр (жнь Евро АИ-92)
        g.setdefault("fc_fx_pp", None); g.setdefault("fc_rest_pp", None)   # задаргаа ч байхгүй
    elif g.get("fc_fx_pp") is not None:                               # задаргаатай мөр
        assert abs(g["fc_fx_pp"] + g["fc_rest_pp"] - g["fc_pct"]) <= 0.1, f"{g['key']}: ханш + бусад ≠ таамаг"   # бөөрөнхийлөлтийн шалгалт

# N1: «Одоо», «Жилд өссөн», «12 сарын дараа» гурав НЭГ суурь үнээс бодогдоно (хүснэгтэд харагдах үнэ)
# Дүрэм: суурь = долоо хоногийн үнэ (байвал), эс бол сарын дундаж; 12 сарын үнэ = суурь × (1 + таамаг %)
_WS = {}                                                              # ҮСХ-ны долоо хоногийн бүтэн цуваа: англи нэр → [(огноо, үнэ)]
if os.path.exists(_wub):
    _dw = json.load(open(_wub, encoding="utf-8"))                     # УБ-ын долоо хоногийн хүснэгт
    for _s in _dw["series"]:
        _WS[_s["k"][0]] = [(t, v) for t, v in zip(_dw["times"], _s["v"]) if v is not None and re.match(r"^\d{4}-\d\d-\d\d$", t)]   # хоосон долоо хоног, ҮСХ-ны буруу огноо («2025.10.06» г.м.)-г хасна
def _wk_yoy(pts, d0):
    """d0 огнооны үнийг 1 жилийн өмнөх ижил долоо хоногтой (±10 хоног) харьцуулна; олдохгүй бол None."""
    from datetime import date as _dt, timedelta as _td                # огнооны тооцоо
    t0 = _dt.fromisoformat(d0)                                        # сүүлийн долоо хоног
    lo, hi = (t0 - _td(days=375)).isoformat(), (t0 - _td(days=355)).isoformat()   # 1 жилийн өмнөх цонх
    c = [(t, v) for t, v in pts if lo <= t <= hi]                     # цонхонд орсон цэгүүд
    if not c:
        return None, None                                             # харьцуулах цэггүй
    t1, v1 = min(c, key=lambda p: abs((_dt.fromisoformat(p[0]) - (t0 - _td(days=365))).days))   # 365 хоногт хамгийн ойр
    cur = dict(pts).get(d0)                                           # тухайн долоо хоногийн үнэ
    return (round((cur / v1 - 1) * 100, 1), t1) if cur and v1 else (None, None)   # жилийн % ба харьцуулсан огноо
for g in goods:
    if g.get("weekly_only"):                                          # Евро АИ-92: сарын загваргүй, зөвхөн долоо хоног
        g["base"] = "week"                                            # суурь = долоо хоног
        continue
    show = g.get("now") if g.get("now") is not None else g.get("week")   # хүснэгтэд «Одоо» гэж харагдах үнэ
    pts = _WS.get(WMAP.get(g["key"], ""), [])                         # тухайн барааны долоо хоногийн цуваа
    if show is not None and g.get("week_date"):                       # долоо хоногийн суурьтай мөр
        g["base"] = "week"                                            # суурийн төрөл
        yw, yd = _wk_yoy(pts, g["week_date"])                          # жилийн өөрчлөлт долоо хоногоор
        if yw is not None:
            g["yoy_w"], g["yoy_w_date"] = yw, yd                      # харагдах үнэтэй ижил суурьтай жилийн %
        if g.get("fc_pct") is not None and not g.get("fuel_model"):   # шатахууны таамаг аль хэдийн «Одоо» үнээс бодогдсон
            g["fc_price_m"] = g["fc_price"]                            # мэдээлэл: сарын дунджаас бодсон 12 сарын үнэ (хуучин утгыг хадгална)
            g["fc_price"] = round(show * (1 + g["fc_pct"] / 100))      # харагдах үнэ × (1 + таамаг %)
        g["wk_hist"] = [[t, v] for t, v in pts[-10:]]                 # сүүлийн 10 долоо хоног (сарын дундаж яагаад өөр вэ гэдгийг тайлбарлах)
        _inm = [(t, v) for t, v in pts if t[:7] == g["period"]]       # сарын дунджийн сарын долоо хоногууд (ҮСХ-ны долоо хоногийн цуваанаас)
        if _inm and g.get("last"):                                    # сар ба долоо хоногийн өгөгдөл хоёулаа байвал
            _wm = sum(v for _, v in _inm) / len(_inm)                 # тэр сарын долоо хоногуудын энгийн дундаж
            _aft = [p for p in pts if p[0] > _inm[-1][0]]             # сарын дараах долоо хоногууд
            _chg = [[t, pv, v] for (t, v), (_, pv) in zip(_aft, [_inm[-1]] + _aft[:-1]) if v != pv]   # сарын дараа үнэ өөрчлөгдсөн долоо хоног: [огноо, өмнөх, шинэ]
            _nd = g.get("now_since") or g.get("week_date")            # «Одоо» үнийн огноо
            g["m_vs_w"] = {"month": g["period"], "m_avg": g["last"],  # ҮСХ-ны сарын дундаж
                           "weeks": [[t, v] for t, v in _inm], "w_mean": round(_wm),   # тэр сарын долоо хоногийн үнэ, тэдгээрийн дундаж
                           "match": abs(_wm / g["last"] - 1) <= 0.01,  # долоо хоногийн дундаж ≈ сарын дундаж (±1%) эсэх
                           "now": show, "now_date": _nd,               # «Одоо» баганын үнэ ба огноо
                           "gap_abs": round(show - g["last"]), "gap_pct": round((show / g["last"] - 1) * 100, 1),   # зөрүү ₮ ба %
                           "changes": _chg,                            # сарын дараах үнийн өөрчлөлтүүд
                           "explained": bool(_chg) and pts[-1][1] == show}   # тайлбар бүрэн: сарын дараа үнэ өөрчлөгдсөн, сүүлийн долоо хоног = «Одоо»
    else:
        g["base"] = "month"                                           # долоо хоногийн үнэгүй: бүгд сарын дунджаар
if "fuel" in OUT:                                                     # АИ-92-ын картад ч мөн адил долоо хоногийн жилийн %
    _ga = next((g for g in goods if g["key"] == "Gasoline, AI-92"), {})   # АИ-92-ын мөр
    OUT["fuel"].update({k: _ga[k] for k in ("yoy_w", "yoy_w_date", "wk_hist") if k in _ga})   # ижил суурь
if "diesel" in OUT:                                                   # дизелийн картад ч мөн адил
    _gd = next((g for g in goods if g["key"] == "Diesel"), {})        # дизелийн мөр
    OUT["diesel"].update({k: _gd[k] for k in ("yoy_w", "yoy_w_date", "wk_hist") if k in _gd})   # ижил суурь

# ---------------------------------------------------------------- 5. Байр дүүргээр
hm = load_ex("house_m2_all")
house = []
if hm:
    for s in hm["series"]:
        v = pd.Series(s["v"], index=pd.PeriodIndex([t[:7] for t in hm["times"]], freq="M"), dtype=float).dropna()
        v = v[~v.index.duplicated()]
        if len(v) < 18:
            continue
        yrs = (v.index[-1] - v.index[0]).n / 12
        cagr = ((v.iloc[-1] / v.iloc[0]) ** (1 / yrs) - 1) * 100
        last12 = (v.iloc[-1] / v.iloc[-13] - 1) * 100 if len(v) > 12 else cagr
        # R34-6: НЭГ бүхэлтгэлийн дүрэм (тэгээс холдуулж бүхэлтгэх, ROUND_HALF_UP): үнэ 2 орон (сая ₮/м²), хувь 1 орон.
        # Гинж: харагдах cagr, yoy (1 орон) → таамаг % = (cagr_r + yoy_r) ÷ 2 → 1 орон (fc_pct_r)
        #       → 12 сарын үнэ = last_r × (1 + fc_pct_r ÷ 100) → 2 орон (fc_r). Хуудас яг энэ томьёог харуулдаг тул зөрөхгүй.
        last_r, cagr_r, yoy_r = _rh(float(v.iloc[-1]), 2), _rh(cagr, 1), _rh(last12, 1)   # харагдах суурь утгууд
        fc_avg = (Decimal(str(cagr_r)) + Decimal(str(yoy_r))) / 2     # харагдах 2 хувийн яг дундаж (хөвөгч таслалын алдаагүй)
        fc_pct_r = _rh(fc_avg, 1)                                      # таамгийн хувь, 1 орон
        fc_r = _rh(Decimal(str(last_r)) * (1 + Decimal(str(fc_pct_r)) / 100), 2)   # таамгийн үнэ, 2 орон
        k = dict(zip(hm["dims"], s["k"]))
        _pp = v.index[-1] - 12                                         # R40-4: яг 12 сарын өмнөх сар (буцааж бодохгүй, цуваанаас)
        _pv = float(v[_pp]) if _pp in v.index else None                # ҮСХ-ны тэр сарын бодит утга (сая ₮/м²)
        _w36 = v[v.index > v.index[-1] - 36]                           # сүүлийн 36 сар (жижиг графиктай ижил цонх)
        _prev = ({"prev_yoy": _rh(_pv, 2), "prev_date": str(_pp),     # 1 жилийн өмнөх ҮСХ-ны утга ба сар
                  "peak_base": bool(_pv >= float(_w36.max())),         # тэр утга 36 сарын оргил байсан эсэх
                  "max36": _rh(float(_w36.max()), 2), "max36_date": str(_w36.idxmax()),   # 36 сарын оргил утга ба сар
                  "min36": _rh(float(_w36.min()), 2), "min36_date": str(_w36.idxmin()),   # 36 сарын хамгийн бага утга ба сар
                  "first36": _rh(float(_w36.iloc[0]), 2), "first36_date": str(_w36.index[0]),   # 36 сарын эхний цэг (шугамын өнгөний суурь)
                  "yoy_base_ok": bool(v.index[-13] == _pp) if len(v) > 12 else False}   # yoy-г яг энэ сартай харьцуулсан эсэх (цуваанд цоорхойгүй)
                 if _pv is not None else {"prev_yoy": None, "prev_date": str(_pp), "peak_base": None})   # тэр сар цуваанд алга бол хоосон
        house.append({**_prev,                                         # R40-4: өмнөх оны бодит утга, оргилын тэмдэг
                      "type": "Шинэ" if "new" in str(k).lower() else "Хуучин",
                      "district": next((x for x in s["k"] if "apartment" not in x.lower() and "price" not in x.lower()), s["k"][-1]),
                      "last": last_r, "period": str(v.index[-1]),     # одоогийн үнэ (2 орон)
                      "cagr": cagr_r, "yoy": yoy_r, "fc_pct": fc_pct_r,   # хувиуд (1 орон, нэг дүрэм)
                      "fc": fc_r,                                     # хуучин талбар = fc_r (хуудасны хуучин код ч ижил утга харуулна)
                      "fc_r": fc_r, "fc_pct_r": fc_pct_r,             # R34-6: бүхэлтгэсэн таамаг (үнэ, хувь) — хуудас эдгээрийг л харуулна
                      "fc_avg": float(fc_avg),                        # бүхэлтгэхээс өмнөх дундаж (2 орон, жнь 9.25 → 9.3)
                      "real_fc": round(fc_pct_r - OUT["policy"]["cpi"], 1)})   # түр бодит (доор инфляцын таамгаар солино)
OUT["house"] = house

# ---------------------------------------------------------------- 6. Хүн ам, цалин (аймгаар)
pa = load_ex("pop_aimag")
wa = load_ex("wages_aimag")
reg = []
if pa:
    for s in pa["series"]:
        vals = [(t, v) for t, v in zip(pa["times"], s["v"]) if v is not None]
        if len(vals) >= 2:
            reg.append({"region": s["k"][-1], "pop": vals[-1][1], "year": vals[-1][0],
                        "pop_chg": round((vals[-1][1] / vals[-6][1] - 1) * 100, 1) if len(vals) > 5 else None})
# P2-16: хүснэгтийн хүн амыг картуудтай ижил «оны эцсийн» (pop_location) тоогоор; жилийн дунджийг pop_avg-д үлдээнэ
pl_ = load_ex("pop_location")
if pl_:
    PLm = {s["k"][-1]: [(t, v) for t, v in zip(pl_["times"], s["v"]) if v is not None] for s in pl_["series"] if s["k"][0] == "Total"}   # бүс → (он, оны эцсийн хүн ам)
    for r in reg:
        v_ = PLm.get(r["region"]) or PLm.get(re.sub(r"^\(\d+\)\s*", "", r["region"]))   # «(5) Ulaanbaatar» → «Ulaanbaatar»
        if v_ and v_[-1][0] == r["year"]:                                   # ижил оных бол л солино
            r["pop_avg"], r["pop"], r["pop_def"] = r["pop"], v_[-1][1], "оны эцсийн хүн ам (ҮСХ)"   # дундаж → pop_avg, оны эцэс → pop
            r["pop_avg_def"] = "жилийн дундаж нийт хүн ам (ҮСХ)"            # R13-5: pop_avg-ийн тодорхойлолт
            r["pop_chg"] = round((v_[-1][1] / v_[-6][1] - 1) * 100, 1) if len(v_) > 5 else r.get("pop_chg")   # 5 жилийн өөрчлөлт (оны эцсээр)
        else:
            r["pop_def"] = "жилийн дундаж нийт хүн ам (ҮСХ)"                 # оны эцсийнх олдоогүй (R13-5: «нийт» = MID-YEAR TOTAL)
if wa:
    wmap = {}
    for s in wa["series"]:
        if not any(w in x.lower() for x in s["k"] for w in ("total", "both", "national average")):
            continue
        if any(x.lower() in ("male", "female") for x in s["k"]):           # засвар: эрэгтэй/эмэгтэйн цуваа «Улсын дүн»-г дарж бичдэг байсан
            continue
        vals = [(t, v) for t, v in zip(wa["times"], s["v"]) if v is not None]
        if vals:
            reg_name = next((x for x in s["k"] if not any(w in x.lower() for w in ("total", "both", "male", "female", "national average"))), "Total")
            wmap[reg_name] = {"wage": vals[-1][1], "wq": vals[-1][0], "wage_yoy": round((vals[-1][1] / vals[-5][1] - 1) * 100, 1) if len(vals) > 4 else None,
                             "wage_prev": vals[-5][1] if len(vals) > 4 else None, "wq_prev": vals[-5][0] if len(vals) > 4 else None}   # R14-2: 1 жилийн өмнөх (4 улирлын өмнөх) бодит цалин ба улирал — урвуу бодохгүй
            wmap[reg_name]["wage_def"] = "сарын дундаж нэрлэсэн цалин, мянган ₮ (ҮСХ, 1212.mn)"   # тодорхойлолт: аль цалин, ямар нэгж, эх сурвалж
    for r in reg:
        r.update(wmap.get(r["region"], {}))
    for k, v in wmap.items():
        if not any(r["region"] == k for r in reg):
            reg.append({"region": k, **v})
OUT["regions"] = reg


# ---------------------------------------------------------------- 7. Улирлын хэлбэлзэл (аль сард хямд, аль сард үнэтэй)
MN_M = ["1-р сар", "2-р сар", "3-р сар", "4-р сар", "5-р сар", "6-р сар", "7-р сар", "8-р сар", "9-р сар", "10-р сар", "11-р сар", "12-р сар"]
for g in goods:
    if g.get("weekly_only"):                                          # долоо хоногийн мөрөнд сарын улирлын тооцоо хийхгүй
        continue
    s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": g["key"]})
    s = s[~s.index.duplicated()]
    s = s[s.index >= s.index[-1] - 96]                                 # сүүлийн 8 жил
    ls = np.log(s)
    dev = (ls - ls.rolling(13, center=True).mean()).dropna()           # чигээс хазайлт (лог)
    if len(dev) < 36:
        continue
    m = dev.groupby(dev.index.month).mean() * 100                      # сар бүрийн дундаж хазайлт, %
    g["season"] = {"low": int(m.idxmin()), "high": int(m.idxmax()), "amp": round(float(m.max() - m.min()), 1),   # amp = нэгж хувийн зөрүү (хуучин талбар)
                   "amp_pct": round(((100 + float(m.max())) / (100 + float(m.min())) - 1) * 100, 1),   # R16-9: үнийн харьцаа = (100 + өндөр) ÷ (100 + нам) − 1 (хүснэгтийн хувиар шалгаж болно)
                   "by_month": [round(float(m.get(i, 0)), 1) for i in range(1, 13)]}
    # R40-7: долоо хоногийн ба сарын жилийн % ≥3 пп зөрвөл тайлбарын өгөгдөл (зөвхөн ҮСХ-ны цуваа ба сайтын улирлын тооцооноос)
    if g.get("yoy") is not None and g.get("yoy_w") is not None and g.get("week_date") and abs(g["yoy_w"] - g["yoy"]) >= 3:
        _mm, _wm = int(g["period"][5:7]), int(g["week_date"][5:7])    # сарын тооны сар, долоо хоногийн тооны сар
        _bm = g["season"]["by_month"]                                  # сар бүрийн ердийн хазайлт, %
        _pts = dict(_WS.get(WMAP.get(g["key"], ""), []))               # тухайн барааны долоо хоногийн цуваа {огноо: үнэ}
        _pm = pd.Period(g["period"], freq="M") - 12                    # өнгөрсөн оны ижил сар
        _mprev = float(s[_pm]) if _pm in s.index else None             # ҮСХ-ны өнгөрсөн оны сарын дундаж (бодит, буцааж бодоогүй)
        _wprev = _pts.get(g.get("yoy_w_date"))                         # жилийн өмнөх долоо хоногийн үнэ (yoy_w-ийн суурь)
        g["season_gap"] = {"months": {str(_mm): _bm[_mm - 1], str(_wm): _bm[_wm - 1]},   # {сар: ердийн улирлын %} (хүссэн хэлбэр)
                           "m_month": _mm, "m_season": _bm[_mm - 1],    # сарын тооны сар ба ердийн хазайлт, %
                           "w_month": _wm, "w_season": _bm[_wm - 1],    # долоо хоногийн тооны сар ба ердийн хазайлт, %
                           "season_pp": round(_bm[_wm - 1] - _bm[_mm - 1], 1),   # ердийн жил энэ 2 сарын хооронд хэдэн пп өөрчлөгддөг
                           "yoy_m": g["yoy"], "yoy_w": g["yoy_w"], "gap_pp": round(g["yoy_w"] - g["yoy"], 1),   # 2 жилийн % ба зөрүү
                           "this_from": g["period"], "this_to": g["week_date"],   # энэ жил: сарын дунджаас сүүлийн долоо хоног хүртэл
                           "this_pct": round((g["week"] / g["last"] - 1) * 100, 1) if g.get("week") and g.get("last") else None,   # энэ жилийн өөрчлөлт, %
                           "last_from": str(_pm), "last_to": g.get("yoy_w_date"),   # өнгөрсөн жил: ижил сарын дунджаас жилийн өмнөх долоо хоног хүртэл
                           "last_m": round(_mprev) if _mprev else None, "last_w": _wprev,   # өнгөрсөн оны сарын дундаж ба долоо хоногийн үнэ (₮)
                           "last_pct": round((_wprev / _mprev - 1) * 100, 1) if _mprev and _wprev else None,   # өнгөрсөн жилийн ижил үеийн өөрчлөлт, %
                           "formula": "(1 + yoy_w) = (1 + yoy_m) × (1 + this_pct) ÷ (1 + last_pct)",   # 2 жилийн % хоорондын холбоо
                           "src": "ҮСХ (1212.mn) сарын ба долоо хоногийн дундаж үнэ, УБ; улирлын хазайлт = сайтын тооцоо (season.by_month, сүүлийн 8 жил)"}   # эх сурвалж

# ---------------------------------------------------------------- 8. Инфляцын таамаг = ханш + шатахуун (+ бусад)
cpi = P["cpi_yoy"]
fx12 = np.log(usd).diff(12) * 100
fu12 = np.log(ai).diff(12) * 100 if ai is not None else None
bestfit = None
for lx in range(0, 10):                                                # ханшийн хоцрогдлыг сонгоно
    X = pd.concat([cpi.rename("c"), fx12.shift(lx).rename("x"), fu12.shift(3).rename("f")], axis=1).dropna()
    if len(X) < 36:
        continue
    A = np.column_stack([np.ones(len(X)), X["x"], X["f"]])
    coef, *_ = np.linalg.lstsq(A, X["c"], rcond=None)
    r2 = 1 - ((X["c"] - A @ coef) ** 2).sum() / ((X["c"] - X["c"].mean()) ** 2).sum()
    if coef[1] > 0 and coef[2] > 0 and (bestfit is None or r2 > bestfit["r2"]):
        bestfit = {"lag": lx, "a": float(coef[0]), "bx": float(coef[1]), "bf": float(coef[2]), "r2": float(r2)}
if bestfit and "fuel" in OUT:
    # засвар: ХҮИ-д 11-р сарын үнэ (ai92) орсон тул 12 сарын шатахууны өөрчлөлтийг түүнээс тооцно (12-р сарын бууралтыг оруулна)
    fpct = (OUT["fuel"]["scenarios"][0]["price"] / OUT["fuel"]["ai92"] - 1) * 100
    c_fx, c_fu = bestfit["bx"] * FC, bestfit["bf"] * fpct
    # Загварын тогтмол (a) нь урт хугацааны дундаж; одоогийн инфляцаас 12 сард хагас нь «буцна» гэж үзэв
    model_val = bestfit["a"] + c_fx + c_fu
    fc_cpi = 0.5 * pi + 0.5 * model_val
    c_oth = 0.5 * (pi - model_val)                                     # бусад/инерц: fc = суурь + ханш + шатахуун + 0.5×(одоогийн − загвар)
    assert abs(bestfit["a"] + c_fx + c_fu + c_oth - fc_cpi) < 0.05, "инфляцын бүрэлдэхүүн fc-тэй тэнцэхгүй байна"   # хэсгүүдийн нийлбэр = таамаг
    r_base, r_fx, r_fu, r_fc = round(bestfit["a"], 1), round(c_fx, 1), round(c_fu, 1), round(fc_cpi, 1)   # 1 оронтой бүхэлтгэсэн хэсгүүд
    r_oth = round(r_fc - r_base - r_fx - r_fu, 1)                      # бүхэлтгэлийн зөрүүг «бусад» шингээнэ → харагдах нийлбэр яг таарна
    assert abs(r_oth - c_oth) < 0.2, "бүхэлтгэлийн зөрүү хэт их"        # «бусад» нь тооцсон инерцээс бараг ялгаагүй байх ёстой
    cpi_last = P["cpi_yoy"].dropna().index[-1]                         # ХҮИ-ийн сүүлийн сар
    OUT["inflation"] = {"now": pi, "fc": r_fc, "fx_part": r_fx, "fuel_part": r_fu,
                        "base": r_base, "lag": bestfit["lag"], "r2": round(bestfit["r2"], 2),
                        "per_fx10": round(bestfit["bx"] * 10, 1), "per_fuel10": round(bestfit["bf"] * 10, 1),
                        "other_part": r_oth,                           # бусад/инерц, пп (бүхэлтгэлийг шингээсэн)
                        "other_exact": round(c_oth, 2),                # бусад/инерцийн бүхэлтгээгүй утга, пп
                        "now_month": str(cpi_last),                    # одоогийн инфляцын сар
                        "horizon": str(cpi_last + 12),                 # таамгийн хугацаа = сүүлийн ХҮИ сараас 12 сарын дараа
                        "formula": "fc = суурь + ханш + шатахуун + бусад; бусад = 0.5 × (одоогийн инфляц − загвар)"}   # томьёо

# Байрны бодит өсөлтийг ирэх 12 сарын ХҮЛЭЭГДЭХ инфляцаар (одоогийн биш) тооцно: бодит = нэрлэсэн − инфляцын таамаг
if OUT.get("inflation"):
    for h in house:
        h["real_fc"] = round(h["fc_pct"] - OUT["inflation"]["fc"], 1)

# ---------------------------------------------------------------- 9. Салбар бүрийн зөвлөмж (тоо нь өгөгдлөөс автоматаар)
G = {g["key"]: g for g in goods}
po, L, F, INF = OUT["policy"], OUT.get("loan_rates", {}), OUT.get("fuel", {}), OUT.get("inflation", {})
p12 = next(x for x in prob if x["months"] == 12)
p4000 = next(t["p_above"] for t in p12["thr"] if t["x"] == 4000)
p3800 = next(t["p_above"] for t in p12["thr"] if t["x"] == 3800)
# R10-8: Зөвлөмжийн ханшийн таамгийг НЭГ үндсэн суурь — өнөөдрийн албан ханшаас бичнэ; сарын дунджийн хувийг зөвхөн хоёуланг нэрлэсэн нэг газарт
_bm = model.get("as_of") or model.get("base_period")                       # суурь сар (жнь 2026-11)
BASE_LBL = f"{MN_M[int(_bm[5:7]) - 1]}ын дундаж" if _bm and len(_bm) >= 7 else "суурь сарын дундаж"   # «11-р сарын дундаж»
FX_TODAY = f"{FC_SPOT:+.1f}% (өнөөдрийн {SPOT:,.0f}₮-өөс)"                   # ханшийн таамаг — өнөөдрөөс (үндсэн хэлбэр)
FX_BOTH = (f"≈{p12['center']:,}₮ (өнөөдрийн {SPOT:,.0f}₮-өөс {FC_SPOT:+.1f}%; "   # 12 сарын төв таамаг, 2 суурийг нэг дор
           f"{BASE_LBL} {BASE:,.0f}₮-өөс {FC:+.1f}%)")                       # сарын дунджаас (загварын суурь)
exp_pol = (po["current"] + (po["p_up"] or 0) / 100 * (po["avg_up"] or 0)   # R33-3: хүлээгдэх бодлогын хүү = одоогийн + p_өсөх × дундаж өсөлт
           - (po["p_down"] or 0) / 100 * (po["avg_down"] or 0))            # R33-3: − p_буурах × дундаж бууралт («хэвээр» = 0)
po["exp"] = round(exp_pol, 2)                                              # R33-3: магадлалаар жигнэсэн хүлээгдэх хүү, %
po["if_up"] = round(po["current"] + po["avg_up"], 2) if po.get("avg_up") is not None else None   # R33-3: «хэрэв өсгөвөл» = одоогийн + дундаж өсөлт
po["if_down"] = round(po["current"] - po["avg_down"], 2) if po.get("avg_down") is not None else None   # R33-3: «хэрэв бууруулбал» = одоогийн − дундаж бууралт
po["exp_formula"] = (f"{po['current']:g} + {(po['p_up'] or 0) / 100:.2f} × {po['avg_up'] or 0:g} − {(po['p_down'] or 0) / 100:.2f} × {po['avg_down'] or 0:g} = {exp_pol:.2f}%")   # R33-3: давтан бодох томьёо
_sg36 = lambda v: f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):g}"   # R36-2: тэмдэгтэй тоо (жинхэнэ хасах тэмдэг «−»)
po["exp_scen"] = " · ".join(x for x in (                                  # R36-2: гурван хувилбар нэг мөрөнд (бүхэлтгэсэн, нийлбэр 100)
    f"өсөх {f0(po['p_up'])}%" + (f" (дунджаар {_sg36(po['avg_up'])} пп)" if po.get("avg_up") is not None else ""),   # R36-2: өсөх магадлал + дундаж өсөлт  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    f"хэвээр {f0(po['p_hold'])}%" if po.get("p_hold") is not None else "",   # R36-2: хэвээр магадлал (өөрчлөлт 0)  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    f"буурах {f0(po['p_down'])}%" + (f" ({_sg36(-po['avg_down'])} пп)" if po.get("avg_down") is not None else "")) if x)   # R36-2: буурах магадлал + дундаж бууралт  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
po["exp_full"] = f"{po['exp_scen']}: {po['exp_formula']}"                 # R36-2: хувилбарууд + томьёо («өсөх 65% (…) · хэвээр 20% · буурах 15% (…): 12.5 + … = 13.48%»)
po["exp_parts"] = {"base": po["current"], "result": po["exp"], "formula": po["exp_formula"], "text": po["exp_full"],   # R36-2: UX-д задлах бүтэц (одоогийн хүү, үр дүн, томьёо, мөр)
                   "sum_p": sum(v for v in (po["p_up"], po["p_hold"], po["p_down"]) if v is not None),   # R36-2: магадлалын нийлбэр (= 100)
                   "scen": [{"key": "up", "label": "өсөх", "p": po["p_up"], "delta_pp": po.get("avg_up"), "rate": po["if_up"]},   # R36-2: өсөх хувилбар (магадлал, дундаж өөрчлөлт, хүү)
                            {"key": "hold", "label": "хэвээр", "p": po["p_hold"], "delta_pp": 0.0, "rate": po["current"]},   # R36-2: хэвээр хувилбар (өөрчлөлт 0)
                            {"key": "down", "label": "буурах", "p": po["p_down"], "delta_pp": -po["avg_down"] if po.get("avg_down") is not None else None, "rate": po["if_down"]}],   # R36-2: буурах хувилбар
                   "src": "Түүхэнд инфляц 10%-иас өндөр, бодит хүү сөрөг байсан сарууд (Монголбанк/ҮСХ-ийн бодлогын хүүгийн түүх)", "similar_months": po.get("similar_months")}   # R36-2: аргачлалын эх
po["taylor_txt"] = f"онолын (Тейлорын дүрмийн) хүү {f0(po['taylor'])}% — шийдвэр биш"   # R36-2: «Тейлор 20%»-ийг энгийн үгээр  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
_pr33 = sorted(json.load(open(_mb_p, encoding="utf-8")).get("rows", []), key=lambda r: r["effective_from"]) if os.path.exists(_mb_p) else []   # R33-3: Монголбанкны шийдвэрүүд (огноогоор)
_kept33 = len(_pr33) >= 2 and _pr33[-1]["rate"] == _pr33[-2]["rate"]      # R33-3: сүүлийн шийдвэр өмнөхтэйгөө ижил = хүүг хэвээр үлдээсэн
po["last_decision"] = ({"date": _pr33[-1]["effective_from"], "rate": _pr33[-1]["rate"], "kept": _kept33} if _pr33 else None)   # R33-3: сүүлийн шийдвэр (огноо, хүү, хэвээр эсэх)
po["last_decision_src"] = "https://www.mongolbank.mn/en/r/13602"         # R33-3: 2026-12-17-ны Мөнгөний бодлогын хорооны шийдвэрийн мэдээ (Монголбанк)
_ld33 = (f" Монголбанк {_pr33[-1]['effective_from']}-нд хүүг {_pr33[-1]['rate']:g}%-д {'хэвээр үлдээсэн' if _kept33 else 'тогтоосон'}." if _pr33 else "")   # R33-3: сүүлийн шийдвэрийн өгүүлбэр
from decimal import Decimal as _D33, ROUND_HALF_UP as _H33                 # R33-3: уншигч гараар бодоход таарах «5 бол дээш» бүхэлтгэл
_r33 = lambda v: f"{_D33(str(round(v, 6))).quantize(_D33('0.1'), rounding=_H33)}"   # R33-3: 14.35 → «14.4»
po["exp_note"] = (f"{po['horizon'].capitalize()} хүлээгдэх ≈{_r33(exp_pol)}% — магадлалаар жигнэсэн дундаж (түүхэнд инфляц 10%-иас өндөр, бодит хүү сөрөг байсан {po['similar_months']} сараар): "   # R33-3: хугацаа ба аргачлал
                  f"{po['exp_full']}. "   # R36-2: 3 хувилбар (магадлал + дундаж өөрчлөлт) ба томьёо
                  + (f"Хэрэв өсгөвөл ≈{_r33(po['if_up'])}%" if po['if_up'] is not None else "") + (f", бууруулбал ≈{_r33(po['if_down'])}%." if po['if_down'] is not None else ".") + f"{_ld33} Энэ нь ирээдүйн шийдвэрийн баталгаа биш.")   # R33-3: хувилбар бүрийн утга + сүүлийн шийдвэр
EXP_TXT = f"{po['horizon']} хүлээгдэх ≈{_r33(exp_pol)}% (магадлалаар жигнэсэн — {po['exp_full']}" + (f"; өсгөвөл ≈{_r33(po['if_up'])}%)" if po['if_up'] is not None else ")")   # R36-2: 3 хувилбар + томьёо зөвлөмжийн текстэд
cpi_fc = INF.get("fc", pi)
def nm(k): return G[k]["name"].split(" (")[0] if k in G else k
def lag(k): return G[k]["lag"] if k in G and G[k]["fx_used"] else None
def seas(k): return G.get(k, {}).get("season")
# P2-12: хоцрогдол 0 (шууд) бол 1 болгож солихгүй — зөвхөн тооцоогүй (None) үед анхны утга
fl = lag("Flour, first grade") if lag("Flour, first grade") is not None else 7     # гурил: сар
rc = lag("Rice") if lag("Rice") is not None else 1                                 # будаа: сар
def lagtxt(n): return "шууд (тухайн сардаа)" if n == 0 else f"~{n} сарын дараа"     # P2-12: хоцрогдлыг үгээр
fls = seas("Flour, first grade") or {"low": 6, "high": 12, "amp_pct": 0}   # R29-3: гурилын улирал (өгөгдөлгүй бол хуучин утга)
_fg = G["Flour, first grade"]                                                       # гурилын мөр
FLOUR_SPLIT = (f"Гурилын 12 сарын таамаг {sgnf(_fg['fc_pct'])}% = ханш {sgnf(_fg['fc_fx_pp'])} пп + 5 жилийн чиг {sgnf(_fg['fc_rest_pp'])} пп "   # R29-3: задаргаа тоогоор
               f"(ханшийн хэсэг = β {_fg['beta']:.2f} × (ханш {FC:+.2f}% − ердийн {DRIFT:+.2f}%), {BASE_LBL} суурьтай; "   # ханшийн хэсгийн томьёо (суурь сарын дунджаас); R43-4: 2 оронтой — 0.96 × 1.53 = 1.47 ≈ 1.5 давтан бодогдоно
               f"ердийн сулрал чигт аль хэдийн орсон)." if _fg.get("fc_fx_pp") is not None and _fg.get("beta") is not None   # задаргаатай бол
               else f"Гурилын 12 сарын таамаг {sgnf(_fg['fc_pct'])}% (5 жилийн чиг; ханшийн нөлөө загварт ороогүй).")   # ханшийг ашиглаагүй бол
mut = seas("Mutton, with bones") or {"low": 11, "high": 4, "amp": 0, "amp_pct": 0}
beef = seas("Beef, with bones") or mut


_sgm = lambda v: f"{v:+.1f}".replace("-", "−")                         # R43-1: тэмдэгтэй 1 оронтой тоо, жинхэнэ хасах «−» (толинд ч ижил)


MEAT_WARN_SHORT = {}                                                   # R44-1: бараа → Гол дүгнэлтийн товч анхааруулга (meat_warn бөглөнө)


def meat_warn(k, sz):
    """R43-1: энэ оны долоо хоногийн үнэ 8 жилийн улирлын хэв маягаас эсрэг (хямд сард өссөн) бол 1 өгүүлбэр; үгүй бол ""."""
    g = G.get(k, {})                                                   # барааны мөр (ҮСХ)
    if not (sz and g.get("week") and g.get("last") and g.get("week_date") and g.get("period")):   # долоо хоног/сарын үнэ алга бол
        return ""                                                      # анхааруулахгүй (тоо зохиохгүй)
    sg = g.get("season_gap") or {}                                     # R40-7-ийн задаргаа (байвал)
    this = sg.get("this_pct")                                          # сарын дунджаас сүүлийн долоо хоног хүртэлх өөрчлөлт, %
    if this is None:                                                   # задаргаа үүсээгүй (2 жилийн % ойрхон) бол шууд бодно
        this = _rh((g["week"] / g["last"] - 1) * 100, 1)               # ҮСХ-ны долоо хоногийн үнэ ÷ сарын дундаж − 1
    wm, mm = int(g["week_date"][5:7]), int(g["period"][5:7])           # долоо хоногийн сар, сарын дунджийн сар
    bm = sz.get("by_month") or []                                      # 8 жилийн сар бүрийн ердийн хазайлт, %
    if this <= 0 or wm == mm or len(bm) < 12 or bm[wm - 1] - bm[mm - 1] > 0:   # үнэ буураагүй/сар ижил/хэв маягаар өсдөг бол
        return ""                                                      # хэв маягтай зөрөхгүй — анхааруулахгүй
    hm = sz["high"]                                                    # хамгийн үнэтэй сар (хэв маягаар)
    exp_hi = (_rh(sz["amp_pct"], 0) if wm == sz.get("low")                # R43-1: энэ сар = хямд сар бол Зөвлөмжийн «≈34%»-тай ижил тоо
              else _rh(((100 + bm[hm - 1]) / (100 + bm[wm - 1]) - 1) * 100, 0))   # хэв маягаар үнэтэй сар энэ сараас хэдэн % үнэтэй, %
    s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": k})   # ҮСХ-ны УБ-ын сарын дундаж цуваа
    hp = None                                                          # энэ оны (сүүлийн) үнэтэй сарын бодит дундаж
    if s is not None:                                                  # цуваа олдвол
        s = s[~s.index.duplicated()]                                   # давхардсан сар хасна
        _h = [p for p in s.index if p.month == hm]                     # үнэтэй сартай таарах бүх сар
        hp = (str(_h[-1]), float(s[_h[-1]])) if _h else None           # хамгийн сүүлийнх (он-сар, ₮)
    t = (f"⚠ Энэ жил {MN_M[wm - 1]}ын үнэ {MN_M[mm - 1]}ынхаас {_sgm(this)}% (ҮСХ, долоо хоног, {mn_d(g['week_date'])} үнэ "   # энэ оны бодит өөрчлөлт
         f"{g['week']:,.0f}₮ ↔ {g['period']} сарын дундаж {g['last']:,.0f}₮) — 8 жилийн хэв маягаас өөр "   # 2 үнэ ба эх сурвалж
         f"(ердийн жил {MN_M[mm - 1]} → {MN_M[wm - 1]} {_sgm(bm[wm - 1] - bm[mm - 1])} пп)"   # хэв маягийн өөрчлөлт, пп
         + (f"; өнгөрсөн жил мөн үед {_sgm(sg['last_pct'])}%" if sg.get("last_pct") is not None else "") + ". "   # өнгөрсөн жилийн ижил үе
         f"{MN_M[hm - 1]}тай харьцуулахад хямд хэвээр: хэв маягаар {MN_M[hm - 1]} ≈{exp_hi:.0f}%-иар үнэтэй"   # хэв маягаар үнэтэй сартай
         + (f", {hp[0]} сарын дундаж {hp[1]:,.0f}₮-өөс {_sgm((g['week'] / hp[1] - 1) * 100)}%" if hp and g["week"] < hp[1] else "") + ".")   # энэ оны бодит үнэтэй сартай (хямд бол л)
    cheap = g["week"] < (hp[1] if hp else float("inf"))                # R44-1: үнэтэй сарын бодит дунджаас хямд хэвээр эсэх
    if not cheap:                                                      # одоо тэр сарынхаас ч үнэтэй бол «хямд хэвээр» гэж бичихгүй
        t = t.split(f" {MN_M[hm - 1]}тай")[0]                          # зөвхөн эхний өгүүлбэр (баримт)
    MEAT_WARN_SHORT[k] = (f"(⚠ энэ жил {MN_M[wm - 1]}д {_sgm(this)}% өссөн"   # R44-1: Гол дүгнэлтэд товч хувилбар — ижил тоо (this)
                          + (f" — {MN_M[hm - 1]}тай харьцуулахад хямд хэвээр" if cheap else "") + ")")   # R44-1: урт өгүүлбэртэй ижил нөхцөлөөр
    return t                                                           # анхааруулгын өгүүлбэр


def yoy_both(k):
    """R43-1: жилийн өсөлтийг сарын дундаж ба долоо хоногоор хамт («+48.2% (2026-11 сарын дундаж; долоо хоногоор +53.1%, 2026-12-21)»)."""
    g = G.get(k, {})                                                   # барааны мөр
    t = f"{sgnf(g.get('yoy'))}% ({g.get('period', '')} сарын дунджаар"   # сарын дунджаар жилийн %
    if g.get("yoy_w") is not None and g.get("week_date"):              # долоо хоногийн жилийн % байвал
        t += f"; долоо хоногоор {sgnf(g['yoy_w'])}%, {g['week_date']}"   # долоо хоногийн жилийн % ба огноо
    return t + ")"                                                     # хаалт хаана
MEAT_WARN = meat_warn("Mutton, with bones", seas("Mutton, with bones"))   # R43-1: хонины махны анхааруулга (байхгүй бол "")
OUT["meat_warn"] = MEAT_WARN or None                                   # R43-1: UX/QA-д тусад нь (site_check «хамгийн хямд» ↔ this_pct шалгалт)
cem = seas("Cement") or {"low": 1, "high": 6, "amp": 0, "amp_pct": 0}
fw = seas("Fuelwood") or {"low": 7, "high": 12, "amp": 0, "amp_pct": 0}
# R39-6: Хичээлийн толь «Улирлын хэв маяг»-ийг Зөвлөмжийн тооцоотой (ижил season талбар) нэг тоогоор бичнэ
if seas("Mutton, with bones"):                                               # хонины махны улирал бодогдсон үед л
    _bf39 = seas("Beef, with bones")                                         # үхрийн мах (ястай) — нэмэлт жишээ
    OUT["season_meat_text"] = (f"ҮСХ-ны Улаанбаатарын сарын дундаж үнээр (сүүлийн 8 жил) хонины мах {MN_M[mut['low'] - 1]}д хамгийн хямд, "   # хямд сар
                               f"{MN_M[mut['high'] - 1]}д хамгийн үнэтэй — зөрүү ≈{f0(mut['amp_pct'])}%"   # үнэтэй сар ба зөрүү (Зөвлөмжтэй ижил формат)  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
                               + (f"; үхрийн мах {MN_M[_bf39['low'] - 1]}д хямд, {MN_M[_bf39['high'] - 1]}д үнэтэй (≈{f0(_bf39['amp_pct'])}%)" if _bf39 else "")   # үхрийн мах байвал  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
                               + ". Мах бүр өөр сартай байж болно — дэлгэрэнгүйг 💡 Зөвлөмж табаас. Үүнийг мэдвэл худалдан авалтаа хямд сард төлөвлөж болно."   # эх сурвалж, таб
                               + (" Гэхдээ хэв маяг жил бүр давтагддаггүй: " + MEAT_WARN[2:3].lower() + MEAT_WARN[3:] if MEAT_WARN else ""))   # R43-1: энэ оны зөрүүг толинд ч бичнэ («⚠ »-гүй)
    _gp39 = os.path.join(D, "glossary.json")                                 # толийн файл
    try:                                                                     # толь уншиж чадахгүй бол analysis-ыг зогсоохгүй
        _gl39 = json.load(open(_gp39, encoding="utf-8"))                     # 39 нэр томьёо
        for _e39 in _gl39:                                                   # нэр томьёо бүр
            if _e39.get("t") == "Улирлын хэв маяг" and _e39.get("m") != OUT["season_meat_text"]:   # зөвхөн өөрчлөгдсөн үед
                _e39["m"] = OUT["season_meat_text"]                          # тайлбарыг analysis-ын тоогоор солино
                with open(_gp39, "w", encoding="utf-8") as _f39:             # файлын хэлбэр (indent 1) хэвээр
                    json.dump(_gl39, _f39, ensure_ascii=False, indent=1)     # хадгална
    except (OSError, ValueError) as _x39:                                    # алдааг л хэвлэнэ
        print("⚠ glossary.json шинэчлэгдсэнгүй:", _x39)                      # анхааруулга
hav = [h for h in house if h["district"] == "Average"]
h_old = next((h for h in hav if h["type"] == "Хуучин"), None)
h_new = next((h for h in hav if h["type"] == "Шинэ"), None)
risk = "өндөр" if p4000 > 30 else "дунд" if p4000 > 15 else "бага"
rcs = seas("Rice") or fls                                                    # R36-5: будааны өөрийн улирал (өгөгдөлгүй бол гурилынхаар)
import calendar as _cal36                                                    # R36-5: сарын өдрийн тоо
_T36 = datetime.now(UB)                                                      # R36-5: өнөөдөр (Улаанбаатарын цаг)
def when_m(m):                                                               # R36-5: улирлын хямд сарыг өнөөдрөөс хамааруулж «хэзээ» болгоно
    if _T36.month == m:                                                      # одоо яг тэр сар бол
        _left = _cal36.monthrange(_T36.year, m)[1] - _T36.day                # сарын эцэс хүртэл үлдсэн өдөр
        if _left <= 7:                                                       # сар дуусах дөхсөн бол ирэх оныхыг хамт нэрлэнэ
            return (f"одоо ({MN_M[m - 1]}ын эцэс хүртэл {_left} өдөр) эсвэл {_T36.year + 1} оны {MN_M[m - 1]}д" if _left
                    else f"өнөөдөр ({MN_M[m - 1]}ын сүүлийн өдөр) эсвэл {_T36.year + 1} оны {MN_M[m - 1]}д")   # сүүлийн өдөр
        return f"одоо ({MN_M[m - 1]}д)"                                     # сарын эхэн/дунд бол одоо
    return f"{_T36.year if m > _T36.month else _T36.year + 1} оны {MN_M[m - 1]}д"   # дараагийн тохиох он, сар
_cap36 = lambda t: t[:1].upper() + t[1:]                                     # R36-5: эхний үсгийг томоор («хэзээ» баганад)
_thr36 = next((t for t in p12["thr"] if t["x"] >= SPOT * 1.03), p12["thr"][-1])   # R36-5: өнөөдрийн ханшаас ≥3% дээш эхний босго (одоо аль хэдийн хүрсэн босго биш)

ADV = []
def sector(icon, name, summary, items):
    ADV.append({"icon": icon, "name": name, "summary": summary, "items": items})
def it(do, when, why, level="anhaar"):
    return {"do": do, "when": when, "why": why, "level": level}       # level: hiih (хийх) / anhaar (анхаар) / bitgii (бүү)

sector("🏠", "Өрх гэр бүл", f"Инфляц {pi:.1f}% → {cpi_fc:.1f}% орчим, хүү өсөх магадлал {f0(po['p_up'])}%. Бэлэн мөнгийг бүү хадгал, тогтмол хүүтэй зээл, нөөцлөлт ашигтай.", [   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it((f"Гурил, будаагаа {when_m(fls['low'])} нөөцөл (≈{(fls['high'] - fls['low']) % 12 or 12} сарын нөөц)" if rcs["low"] == fls["low"]   # R36-5: хоёулаа нэг сард хямд бол нэг дор
        else f"Гурилаа {when_m(fls['low'])} (≈{(fls['high'] - fls['low']) % 12 or 12} сарын нөөц), будаагаа {when_m(rcs['low'])} нөөцөл"),   # R36-5: бараа бүр өөрийн хямд сартай
       (f"Гурил {MN_M[fls['low'] - 1]}, будаа {MN_M[rcs['low'] - 1]} (улирлын хямд сар)" if rcs["low"] != fls["low"] else f"{MN_M[fls['low'] - 1]} (улирлын хямд сар)"),   # R36-5: хямд сар бүрийг нэрлэнэ
       (f"Гурил {MN_M[fls['low'] - 1]}д хамгийн хямд, {MN_M[fls['high'] - 1]}д хамгийн үнэтэй (зөрүү ≈{fls['amp_pct']:.1f}%)"   # улирлын хямд/үнэтэй сар
        + (" — одоо үнэтэй үе тул их нөөц бүү ав" if datetime.now(UB).month == fls["high"] else "") + "; "   # одоо улирлын оргил бол анхааруулна
        f"будаа {MN_M[rcs['low'] - 1]}д хамгийн хямд, {MN_M[rcs['high'] - 1]}д хамгийн үнэтэй (зөрүү ≈{rcs['amp_pct']:.1f}%"   # R36-5: будааны өөрийн улирал (хүснэгттэй ижил)
        + (" — улирлаас бараг хамаарахгүй" if rcs["amp_pct"] < 3 else "") + "). "   # R36-5: зөрүү 3%-иас бага бол хэлнэ
        f"Ханш сулралт гурилд {lagtxt(fl)}, будаанд {lagtxt(rc)} дамжина. {FLOUR_SPLIT}"), "hiih"),   # R29-3: таамгийн тоон задаргаа
    it(f"Идэшний махаа {when_m(mut['low'])} ав", _cap36(when_m(mut['low'])),   # R36-5: сар дуусах дөхсөн бол ирэх оны сарыг хамт
       f"Хонины мах {MN_M[mut['low'] - 1]}д хамгийн хямд, {MN_M[mut['high'] - 1]}д хамгийн үнэтэй, үнэ ≈{f0(mut['amp_pct'])}%-иар зөрнө. Хонины махны үнэ жилд {yoy_both('Mutton, with bones')} өссөн." + (" " + MEAT_WARN if MEAT_WARN else ""), "hiih"),   # R16-9: үнийн харьцаа; аль үнэ болохыг нэрлэв  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл  · R43-1: 2 жилийн % ба энэ оны хэв маягаас зөрсөн анхааруулга
    it("Хувьсах хүүтэй зээлээ эрт төл, шинэ зээлийг тогтмол хүүгээр ав", "Ойрын 6 сард",
       f"Бодлогын хүү {po['current']:.1f}% → {EXP_TXT}, {po['taylor_txt']}. Зээлийн хүү ≈ бодлогын хүү + {L.get('spread', 5.5):.1f} пп.", "hiih"),   # R33-3: хугацаа, жигнэсэн дундаж, «өсгөвөл» утга
    it("Хадгаламжаа төгрөг/долларт хуваа", "Одоо",
       f"Долларын хадгаламжийн төгрөгөөрх өгөөж ≈ долларын хүү + ханшийн өсөлт {FX_TODAY}. Ханш 3,800₮ давах магадлал {f0(p3800)}%. Нэг валютад бүгдийг бүү тавь.", "anhaar"),   # R10-8: ханшийн таамаг өнөөдрийн ханшаас  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it(f"Бензиний зардлаа одоогийн үнээс +{F['scenarios'][0]['pct']:.0f}–{F['scenarios'][1]['pct']:.0f}%-иар төсөвлө", "2027 он",
       (lambda S0, S1: f"АИ-92 одоо {F.get('now') or F.get('ai92', 0):,.0f}₮ → ≈{S0['price']:,}₮ ({S0['pct']:+.1f}%). "   # R36-6: Brent хэвээр хувилбар
        f"Brent (дэлхийн газрын тосны жишиг үнэ, баррель тутамд $) хэвээр байсан ч өснө: ханш {S0['decomp']['fx_chg']:+.1f}% сулрах таамгаас ({BASE_LBL} суурьтай) {S0['decomp']['fx_pp']:+.1f} пп, "   # R36-6: ханшийн хэсэг (загварын задаргаа)
        f"бусад {S0['decomp']['other_pp']:+.1f} пп (загварын тогтмол — Brent, ханшаас үл хамаарах түүхэн дундаж өсөлт ≈{S0['decomp']['alpha_pp']:+.1f}%). "   # R36-6: α хэсэг
        f"Brent +20% бол ≈{S1['price']:,}₮ ({S1['pct']:+.1f}% = ханш {S1['decomp']['fx_pp']:+.1f} + Brent {S1['decomp']['brent_pp']:+.1f} + бусад {S1['decomp']['other_pp']:+.1f} пп); Brent-ийн хэсгийг "   # R36-6: 3 хэсгийн нийлбэр
        f"{mn_d('1.20')} {S1['decomp'].get('beta_x', S1['decomp']['beta']):g} зэргээр бодсон "   # R36-6: мэдрэмжийн (лог) томьёо; R43-4: бүхэлтгээгүй β (1.20^β = Brent-ийн хэсэг)
        f"(мэдрэмжийн томьёо — {S1['decomp']['beta']:.2f} × 20 = {S1['decomp']['beta'] * 20:.1f} гэж энгийн үржвэрээр биш). "   # R36-6: иргэний энгийн тооцоо яагаад зөрөхийг
        + (f"⚠ Одоогийн үнэ өртгөөс ≈{F['gap_vat']:,}₮/л доогуур (өртөг ≈{F['cost_vat']:,}₮, НӨАТ-тай) — энэ нь тооцоонд ороогүй." if F.get("gap_vat", 0) > 0 else ""))(F['scenarios'][0], F['scenarios'][1]), "anhaar"),   # R36-6: загварт ороогүй хүчин зүйл
])
sector("🛒", "Жижиглэн худалдаа, хүнсний дэлгүүр", f"Импортын бараа ханшаас {fl} сар хүртэл хоцорч үнэ нэмэгдэнэ → эрт худалдан авалт маржин хамгаална.", [
    it(f"Импортын гурил, будаа, тосны нөөцийг 2–3 сараар нэмэгдүүл", f"Одооноос үе шаттай (ханш {SPOT:,.0f}₮, {SPOT_SET_TXT})",   # R36-5: аль хэдийн хүрсэн босгын оронд өнөөдрийн ханш
       f"Ханш өнөөдөр {SPOT:,.0f}₮; 12 сард {_thr36['x']:,}₮ давах магадлал {f0(_thr36['p_above'])}%. "   # R36-5: өнөөдрөөс ≥3% дээших босго (магадлалын хүснэгтээс)  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
       f"Ханш 10% сулрахад гурил ≈{f0(G['Flour, first grade']['beta'] * 10)}% {fl} сарын дараа өснө. Одоо авсан бараа = дараа нь хямд өртөг. {FLOUR_SPLIT}", "hiih"),   # R29-3: гурилын таамгийн задаргаа  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Үнээ огцом биш, сар бүр бага багаар нэмэгдүүл", "Сар бүр",
       f"Инфляц {pi:.1f}%; хэрэглэгч огцом өсөлтөд мэдрэмтгий. Өртгийн өсөлтийг 1–2 сарын давтамжтай дамжуул.", "anhaar"),
    it(f"Мах, махан бүтээгдэхүүнийг {when_m(mut['low'])} нөөцөл, хөргөлтийн хүчин чадлаа бэлд", _cap36(when_m(mut['low'])),   # R36-5: өнөөдрөөс хамааруулсан хугацаа
       f"Хонины махны улирлын үнийн зөрүү ≈{f0(mut['amp_pct'])}% (хямд сарын үнээс); хямд үед ({MN_M[mut['low'] - 1]}) нөөцөлж, үнэтэй үед ({MN_M[mut['high'] - 1]}) зарах боломж." + (" " + MEAT_WARN if MEAT_WARN else ""), "hiih"),   # QA: «үнэтэй үед» 2 давхардсаныг засав; R16-9: үнийн харьцаа  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл  · R43-1: энэ оны зөрүүг нэмнэ
    it("Нийлүүлэгчтэй гэрээнд ханшийн заалт тусга", "Шинэ гэрээ бүрт",
       f"12 сард 4,000₮ давах магадлал {f0(p4000)}% (эрсдэл {risk}).", "anhaar"),   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Эргэлтийн хөрөнгийн зээлийг өндөр хүүгээр сунгахаас зайлсхий", "Ойрын 6 сар",
       f"Төгрөгийн зээлийн хүү {L.get('mnt', 0):.1f}%; хүү өсөх магадлал {f0(po['p_up'])}%.", "bitgii"),   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
])
sector("🏗", "Барилга, барилгын материал", f"Материалын үнэ ханш ба шатахуунаар өсөх, байрны бодит үнэ буурах хавчуургад байна → гэрээ, худалдан авалтаа түрүүлж түгжих.", [
    it(f"Улирлын материалаа (цемент, арматур, дулаалга) {MN_M[cem['low'] - 1]}–3-р сард урьдчилан ав", "1–3-р сар",
       f"Цемент {MN_M[cem['low'] - 1]}д хямд, {MN_M[cem['high'] - 1]}д үнэтэй (зөрүү ≈{f0(cem['amp_pct'])}%). Хаврын барилгын улирал эхлэхэд эрэлт, үнэ өснө.", "hiih"),   # R16-9: цементийн зөрүү ч үнийн харьцаагаар  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Захиалагчтай гэрээнд материалын үнийн индексжүүлэлтийн заалт оруул", "Гэрээ бүрт",
       f"Ханш {FX_TODAY} сулрах таамагтай; дизель өнгөрсөн жилд +{G.get('Diesel', {}).get('yoy', 0):.1f}% өссөн (сарын дунджаар) (үнэ хэлбэлзэл их). Тогтмол үнийн гэрээ = ашиг алдах эрсдэл.", "hiih"),   # R10-8: ханшийн таамаг өнөөдрийн ханшаас
    it("Урьдчилгаа төлбөрийг нэмэгдүүлж, урьдчилсан борлуулалт хий", "Одоо",
       f"Шинэ байр 1м² нэрлэсэн {sgnf(h_new['fc_pct'] if h_new else 0)}%, бодитоор {sgnf(h_new['real_fc'] if h_new else 0)}%. Мөнгө хурдан эргэлдүүлэх нь инфляцаас хамгаална.", "hiih"),
    it("Импортын материалыг доллараар үе шаттай худалдан ав (бүгдийг нэг дор биш)", "Сар бүр",
       f"Ханш 12 сард 3,800₮ давах {f0(p3800)}%, төгрөг чангарах {f0(p12['p_stronger'])}%. Үе шаттай = дундаж ханш.", "anhaar"),   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
])
sector("🚚", "Тээвэр, логистик", f"Шатахуун нь Brent×ханшаас {F.get('lag', 3)} сар хоцорч хөдөлнө → урьдчилж төлөвлөж болно.", [
    it("Тээврийн гэрээнд шатахууны үнийн нэмэгдлийн заалт оруул", "Шинэ гэрээ бүрт",
       f"Brent×ханш 10% өсөхөд АИ-92 ≈{F.get('beta', 0) * 10:.1f}%; Brent жилд {sgnf(F.get('brent_yoy', 0))}%.", "hiih"),
    it("Brent огцом өсвөл 2–3 сарын түлшээ урьдчилан (купон, гэрээгээр) ав", f"Brent өссөнөөс хойш {F.get('lag', 3)} сарын дотор",
       f"Дэлхийн үнийн өсөлт Монголд {F.get('lag', 3)} сарын дараа хүрнэ.", "hiih"),
    it("Тарифаа инфляцтай уялдуул", "Улирал бүр", f"Бензин 10% өсөхөд инфляц ≈+{F.get('cpi_per_10', 0):.1f} пп.", "anhaar"),
])
sector("📦", "Импортлогч", f"Ханшийн эрсдэл {risk}: 12 сард 4,000₮ давах {f0(p4000)}%.", [   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Долларын хэрэгцээгээ сар бүр тэнцүү хэмжээгээр хувааж ав (тогтмол дүнгээр худалдан авах арга)", "Сар бүр",
       f"Төв таамаг ≈{p12['center']:,}₮; хэлбэлзэл ±{f0(RMSE)}%. Нэг дор авах нь таамаглал, хуваах нь хамгаалалт.", "hiih"),   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Банкнаас форвард/ханш түгжих гэрээ асуу", "Том захиалга бүрт", "Ханшийг урьдчилж түгжвэл маржин тодорхой болно.", "anhaar"),
    it("Үнийн жагсаалтаа ханшид уясан томьёогоор шинэчил", "Сар бүр", "Шинэ үнэ = өртөг (USD) × тухайн өдрийн ханш × (1 + маржин).", "anhaar"),   # R9-12: «өртөг (USD)» хаалтын өмнө зай
])
sector("⛏", "Экспортлогч, уул уурхай", "Төгрөг сулрах нь орлогыг төгрөгөөр өсгөнө, гэхдээ дотоод зардал (шатахуун, цалин) ч өснө.", [
    it("Долларын орлогоо бүгдийг нэг дор бүү хөрвүүл, хэрэгцээгээрээ үе шаттай", "Сар бүр",
       f"Ханш {FX_TODAY} сулрах таамагтай; хүлээх нь дунджаар ашигтай, гэхдээ чангарах магадлал {f0(p12['p_stronger'])}%.", "anhaar"),   # R10-8: ханшийн таамаг өнөөдрийн ханшаас  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Дизелийн зардлаа одоогийн үнээр төсөвлө, огцом өсөлтөд нөөц үлдээ", "2027", (lambda D: f"Дизель одоо {D.get('now', 0):,.0f}₮; 12 сард төв хувилбар (хямралын нэмэгдэл хагас буурч, 2027-02-01-ээс татвар буцаахгүй гэж үзвэл) ≈{D['central']['price']:,.0f}₮ ({D['central']['pct']:+.0f}%), {(lambda W: W['name'][0].lower() + W['name'][1:] + f' ≈{W["price"]:,.0f}₮ ({W["pct"]:+.0f}%)')(max(D['scenarios'], key=lambda x: x['price']))}. Өнгөрсөн жилд +{D.get('yoy', 0):.1f}% өссөн (сарын дунджаар)." if D.get('central') else "")(OUT.get("diesel", {})), "anhaar"),   # R20-2: хамгийн өндөр хувилбарыг нэрээр нь бичнэ (хуучин «хямрал үргэлжилбэл» биш)
])
sector("🐑", "Мал аж ахуй, газар тариалан", "Махны үнэ ханшаас бус улирал, экспортоос хамаарна.", [
    it(f"Махаа {MN_M[mut['high'] - 1]} орчим (үнэтэй үед) борлуул, боломжтой бол хөлдөөж хадгал", f"{MN_M[mut['high'] - 1]}",
       f"Хонины мах {MN_M[mut['low'] - 1]}→{MN_M[mut['high'] - 1]} ≈+{f0(mut['amp_pct'])}%; үхрийн мах ≈+{f0(beef['amp_pct'])}% (хямд сарын үнээс).", "hiih"),   # R16-9: үнийн харьцаа (нэгж хувийн зөрүү биш)  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    it("Тэжээл, түлш, тоног төхөөрөмжийн импортоо ханш сулрахаас өмнө ав", "Хавраас өмнө", f"Ханш {FX_TODAY} сулрах таамагтай.", "anhaar"),   # R10-8: нэг суурь
])
sector("🏘", "Үл хөдлөх хөрөнгө (зарах / авах)", f"Нэрлэсэн үнэ өсөх ч инфляцаас удаан → бодитоор буурна.", [
    dict(it("Байраа зарах бол 1 жил хүлээх нь бодитоор ашиггүй; харин анхны байраа зарах бол 1-р сарын 1-ээс хойш зар", "2027-01-01-ээс хойш, 2027 оны 1-р улирал",   # R10-1: хоёр зөвлөгөөг нэг утгатай болгоно
       f"Хуучин байр 1м² нэрлэсэн {sgnf(h_old['fc_pct'] if h_old else 0)}%, бодитоор {sgnf(h_old['real_fc'] if h_old else 0)}% → 1 жил хүлээвэл бодитоор алдана. "   # R10-1: бодит үнийн таамаг (ҮСХ)
       f"ХХОАТ-ын хуулийн нэмэлт өөрчлөлтөөр (УИХ 2026-06-26 баталсан) 2027-01-01-ээс иргэн анх өмчилж, амьдарч байсан орон сууцаа зарвал 2%-ийн татвараас чөлөөлөгдөнө; "   # R10-1: ирээдүй цагаар, хуулийн нэр, огноо
       f"бусад үл хөдлөх хөрөнгөд (2 дахь байр, газар, хашаа байшин) 2% хэвээр; 2026-12-31 хүртэлх гүйлгээнд 2% мөрдөнө. "   # R10-1: нөхцөл, эргэн үйлчлэхгүй
       f"⚠ Хуулийн эцсийн эх бичвэрийг (legalinfo.mn) уншиж баталж чадаагүй — Засгийн газрын мэдээ, УИХ-ын хуралдааны тэмдэглэлд тулгуурлав.", "hiih"),   # R10-1: эх бичвэр уншигдаагүйг илэн бичнэ
       src=["https://mongolia.gov.mn/news/view/27903",   # R10-1: Засгийн газар 2026-11-16 «анх удаа худалдсан… 2%-иас чөлөөлөгдөнө»
            "https://parliament.mn/uploads/richtext/pdfs/25fdbc3b7a7d459d9b35a31afa17f548.pdf"]),   # R10-1: УИХ 2026-06-26 хуралдааны тэмдэглэл
    it("Авах бол тогтмол хүүтэй зээлийг одоо түгж", "Ойрын 3–6 сар",
       f"Бодлогын хүү {EXP_TXT}.", "hiih"),   # R36-2: 3 магадлал EXP_TXT дотор (давхардуулахгүй)
    it("Түрээсийн үнээ жил бүр инфляцаар индексжүүл", "Гэрээ сунгах бүрт", f"Инфляц {pi:.1f}% → {cpi_fc:.1f}%.", "anhaar"),
])
sector("💼", "Ажил олгогч, цалин", "Цалинг бодит утгаар хадгалах дарамт өндөр.", [
    it("Цалингийн нэмэгдлийг инфляцаас бага бол бусад урамшуулал (хоол, унаа) нэм", "2027 төсөвт",
       f"Улсын дундаж цалин жилд {sgnf(next((r.get('wage_yoy') for r in reg if r['region'] == 'Total'), 0))}% ({_qlabel(next((r.get('wq') for r in reg if r['region'] == 'Total'), ''))}, ҮСХ), инфляц {pi:.1f}%.", "anhaar"),
])
OUT["advice"] = ADV
OUT["advice_top"] = [  # 5 гол дүгнэлт
    f"Ханш 12 сарын дараа {FX_BOTH}; 4,000₮ давах магадлал {f0(p4000)}%.",   # R10-8: үндсэн суурь өнөөдрийн ханш, сарын дунджийг хамт нэрлэнэ  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    f"Бодлогын хүү {po['current']:g}% (Монголбанк {po['last_decision']['date']}-нд {'хэвээр үлдээсэн' if po['last_decision']['kept'] else 'тогтоосон'}); {EXP_TXT} → хүү өсвөл тогтмол хүүтэй зээл ашигтай."   # R36-2: сүүлийн шийдвэр, 3 хувилбар + томьёо (EXP_TXT)
    if po.get("last_decision") else f"Бодлогын хүү {po['current']:g}%; {EXP_TXT} → хүү өсвөл тогтмол хүүтэй зээл ашигтай.",   # R36-2: шийдвэрийн өгөгдөлгүй үед (3 хувилбар EXP_TXT-д)
    (f"Инфляц одоо {pi:.1f}% → {INF['horizon']} гэхэд ≈{cpi_fc:.1f}% (таамаг): суурь {INF['base']:.1f} + ханш {INF['fx_part']:+.1f} + шатахуун {INF['fuel_part']:+.1f} + бусад (инерц) {INF['other_part']:+.1f} = {cpi_fc:.1f}."   # хугацаа, нийлбэр нь таарах томьёо
     if INF.get("horizon") else f"Инфляц одоо {pi:.1f}% (таамаг тооцоогүй)."),   # загвар олдоогүй үед тоо зохиохгүй
    f"Ханшийн нөлөө: будаа {'шууд' if rc == 0 else f'~{rc} сар'}, гурил {'шууд' if fl == 0 else f'~{fl} сар'} (шатахууных өөр — 🔮 табыг хар) → гурилыг улирлын хямд сард ({when_m(fls['low'])}) нөөцөл. Хонины мах {MN_M[mut['low'] - 1]}д хамгийн хямд" + (" " + MEAT_WARN_SHORT["Mutton, with bones"] if MEAT_WARN and MEAT_WARN_SHORT.get("Mutton, with bones") else "") + ".",   # R44-1: meat_warn байвал товч анхааруулга (ижил тоо)  · R43-8: «Ханшийн» хоцрогдол гэдгийг нэрлэж, шатахууны хоцрогдлоос ялгав   # R36-5: дараагийн тохиох он, сар   # R29-3: нөөцийн хугацааг улирлын хямд сартай уялдуулав
    f"Байрны бодит үнэ буурах төлөвтэй (хуучин {sgnf(h_old['real_fc'] if h_old else 0)}%) → 1 жил хүлээх нь бодитоор ашиггүй; харин анхны байраа зарах бол 1-р сарын 1-ээс хойш зарвал 2% хэмнэнэ (ХХОАТ-ын нэмэлт өөрчлөлт, УИХ 2026-06-26; 2027-01-01-ээс).",   # R10-1: доорх зөвлөгөөтэй ижил утга
]

# ---------------------------------------------------------------- 10. Хадгаламж, зээл, ипотек, өр, төсөв (Монголбанк + ҮСХ)
def ser(name, exact):
    """Судлаачийн JSON-оос нэрээр нь (бүтэн тааруулалт) цуваа авна → (огноо, утга) жагсаалт."""
    ds = load_ex(name)
    if not ds:
        return []
    for s in ds["series"]:
        if " · ".join(s["k"]) == exact:
            return [(t, v) for t, v in zip(ds["times"], s["v"]) if v is not None]
    return []
def last(x): return x[-1][1] if x else None
def ago(x, n):
    """n үеийн өмнөх утга."""
    return x[-1 - n][1] if len(x) > n else None
def pct(a, b): return None if a is None or not b else round((a / b - 1) * 100, 1)

FIN = {}
# 10.1 Хадгаламжийн хүү: шинээр татсан, иргэдийн, төгрөг ба валют, хугацаагаар
TERMS = ["Хугацаагүй", "3 сар хүртэл", "4-6 сар", "7-9 сар", "10-12 сар", "13-18 сар", "19-24 сар", "25-36 сар", "36-с дээш"]
NEW_M = "Шинээр татсан хадгаламжийн хүү (секторын ангиллаар, төгрөг) › Иргэд (төгрөг)"
NEW_F = "Шинээр татсан хадгаламжийн хүү (секторын ангиллаар, валют) › Иргэд (валют)"
OUT_M = "Хадгаламжийн үлдэгдэлд жигнэж тооцсон хүү › Нийт хадгаламжийн үлдэгдэлд жигнэж тооцсон хүү (төгрөг)"
OUT_F = "Хадгаламжийн үлдэгдэлд жигнэж тооцсон хүү › Нийт хадгаламжийн үлдэгдэлд жигнэж тооцсон хүү (валют)"
dep_tab = []
for tm in TERMS:
    m = ser("mb_deposit_rates", f"{NEW_M} › {tm} (төгрөг)")
    f = ser("mb_deposit_rates", f"{NEW_F} › {tm} (валют)")
    om = ser("mb_deposit_rates", f"{OUT_M} › {tm} (төгрөг)")
    dep_tab.append({"term": tm, "new_mnt": last(m), "new_fx": last(f), "out_mnt": last(om), "new_mnt_y": ago(m, 12)})
dm, df_ = ser("mb_deposit_rates", OUT_M), ser("mb_deposit_rates", OUT_F)
if dm:
    # Хадгаламжийн хүү бодлогын хүүг хэр дагадаг вэ (12 сарын өөрчлөлтөөр, β)
    s_dm = pd.Series([v for _, v in dm], index=pd.PeriodIndex([t for t, _ in dm], freq="M"))
    j = pd.concat([s_dm.diff(12).rename("d"), P["policy_rate"].diff(12).rename("p")], axis=1).dropna()
    beta_dep = float(np.polyfit(j["p"], j["d"], 1)[0]) if len(j) > 24 else 0.5
    m12 = next((r for r in dep_tab if r["term"] == "10-12 сар"), {})
    f12 = m12.get("new_fx") or (last(df_) or 4)
    mnt12 = m12.get("new_mnt") or last(dm)
    fx_total = f12 + FC_SPOT + f12 * FC_SPOT / 100                    # QA: долларын хадгаламжийн төгрөгөөрх өгөөж — хадгаламжийг ӨНӨӨДӨР нээнэ тул өнөөдрийн ханшаас
    FIN["deposit"] = {"period": dm[-1][0], "mnt": last(dm), "fx": last(df_), "mnt_y": ago(dm, 12), "terms": dep_tab,
                      "real": round(last(dm) - pi, 2), "beta_policy": round(beta_dep, 2),
                      "exp_mnt": round(last(dm) + beta_dep * (exp_pol - po["current"]), 2),
                      "mnt12": mnt12, "fx12": f12, "fx_total": round(fx_total, 1),
                      "breakeven_fx": round(((1 + mnt12 / 100) / (1 + f12 / 100) - 1) * 100, 1),   # ханш үүнээс их өсвөл доллар ашигтай
                      # QA: тэнцэх ханш = өнөөдрийн ханш × (1 + тэнцэх %); магадлал = P(12 сарын дараах ханш > тэнцэх ханш), төв = BASE × (1 + FC)
                      "spot": SPOT, "fc_spot": FC_SPOT,
                      "spot_date": SPOT_DATE,                                    # R12-5: «өнөөдрийн» ханшийн огноо (Монголбанк, macro.json)
                      "spot_set_txt": SPOT_SET_TXT,                              # R39-3: «…-нд тогтоосон» хэлбэр (дэлгэцэнд)
                      "breakeven_usd": round(SPOT * (1 + mnt12 / 100) / (1 + f12 / 100)),
                      "p_fx_wins": round(100 * (1 - Phi((math.log(SPOT * (1 + mnt12 / 100) / (1 + f12 / 100)) - math.log(BASE * (1 + FC / 100))) / (RMSE / 100))), 0)}
# 10.2 Зээлийн хүү (шинээр олгосон)
LR = "Тайлант сард олгосон төгрөгийн зээлийн ЖДХүү, салбарын ангилал болон секторын ангиллаар"
lr_all = ser("mb_loan_rates", LR)
ds_lr = load_ex("mb_loan_rates")
def lr_find(word):
    for s in ds_lr["series"] if ds_lr else []:
        k = s["k"][0]
        if k.startswith(LR + " › ") and k.count("›") == 1 and word in k:
            v = [x for x in s["v"] if x is not None]
            return v[-1] if v else None
lr_period = lr_all[-1][0] if lr_all else None                         # P2-14: шинэ зээлийн хүүгийн сар
FIN["loan_rate"] = {"mnt_new": last(lr_all), "period": lr_period, "indiv": lr_find("иргэд"), "private": lr_find("хувийн"),
                    "mortgage_new": last(ser("mb_mortgage_rate", "Шинээр олгосон зээлийн жигнэсэн дундаж хүү /сараар/")),
                    "mortgage_stock": last(ser("mb_mortgage_rate", "Нийт зээлийн үлдэгдлийн жигнэсэн дундаж хүү"))}
# 10.3 Зээлийн үлдэгдэл салбараар
lo = load_ex("mb_loans_out")
sectors = []
tot = ser("mb_loans_out", "Зээлийн үлдэгдэл")
if lo:
    for s in lo["series"]:
        k = s["k"][0]
        if k.startswith("Зээлийн үлдэгдэл › ") and k.count("›") == 1:
            v = [(t, x) for t, x in zip(lo["times"], s["v"]) if x is not None]
            if v:
                sectors.append({"name": k.split(" › ")[1].split(";")[0].replace("*", "")[:60], "bn": round(last(v) / 1000, 4),
                                "share": round(100 * last(v) / last(tot), 1), "yoy": pct(last(v), ago(v, 12))})
sectors.sort(key=lambda x: -x["bn"])
lc = {k: ser("loans_class", f"{k} · Total") for k in ("Loans outstanding", "Non-performing loans", "Principal in arrears")}
npl = lambda sec: round(100 * last(ser("loans_class", f"Non-performing loans · {sec}")) / last(ser("loans_class", f"Loans outstanding · {sec}")), 1) if ser("loans_class", f"Loans outstanding · {sec}") else None
FIN["loans"] = {"period": tot[-1][0] if tot else None, "total_bn": round(last(tot) / 1000) if tot else None, "yoy": pct(last(tot), ago(tot, 12)),
                "total_prev_bn": round(ago(tot, 12) / 1000) if ago(tot, 12) else None, "prev_period": tot[-13][0] if len(tot) > 12 else None,   # R14-2: 12 сарын өмнөх бодит үлдэгдэл ба сар
                "indiv_bn": round(last(ser("loans_class", "Loans outstanding · Individuals")) / 1000) if ser("loans_class", "Loans outstanding · Individuals") else None,
                "private_bn": round(last(ser("loans_class", "Loans outstanding · Private sector")) / 1000) if ser("loans_class", "Loans outstanding · Private sector") else None,
                "npl": npl("Total"), "npl_indiv": npl("Individuals"), "npl_private": npl("Private sector"), "sectors": sectors,
                "sectors_total_bn": round(last(tot) / 1000, 4) if tot else None,
                # Зээлдэгчээр (ҮСХ/Монголбанк, зээлийн ангилал): бүх хэсэг нь нийлбэртэйгээ яг тэнцэнэ (тэрбум ₮)
                "by_borrower": {"period": (ser("loans_class", "Loans outstanding · Total") or [[None]])[-1][0],
                                **{k: round(last(ser("loans_class", f"Loans outstanding · {k}")) / 1000, 4) for k in
                                   ("Total", "Individuals", "Private sector", "Public sector", "Other financial corporations", "Other")
                                   if ser("loans_class", f"Loans outstanding · {k}")}}}
# 10.3б Зээлийн мод: 50.8 их наядаас эхлээд бүх шатаар (Монголбанкны хүснэгтүүд, тэрбум ₮)
def ltree(name, root, label=None):
    """Монголбанкны «A › B › C» түлхүүрүүдээс мод үүсгэнэ: {n, v, yoy, c:[...]}. Хүүхдүүдийн нийлбэр эцэгтэйгээ таарахгүй бол «Бусад/ангилагдаагүй» нэмнэ."""
    d = load_ex(name)
    if not d: return None
    T = d["times"]; nodes = {}
    for s in d["series"]:
        k = s["k"][0]
        if not (k == root or k.startswith(root + " › ")): continue
        v = [(t, x) for t, x in zip(T, s["v"]) if x is not None]
        if not v: continue
        nodes[k] = {"n": k.split(" › ")[-1].replace("*", "").strip(), "v": round(v[-1][1] / 1000, 4), "yoy": pct(v[-1][1], ago(v, 12)), "c": []}
    if root not in nodes: return None
    for k in sorted(nodes, key=lambda x: x.count("›")):
        if k == root: continue
        par = k.rsplit(" › ", 1)[0]
        if par in nodes: nodes[par]["c"].append(nodes[k])
    def fix(n):
        n["c"].sort(key=lambda x: -x["v"])
        if n["c"]:
            rest = n["v"] - sum(c["v"] for c in n["c"])
            if rest > 0.5: n["c"].append({"n": "Бусад (дэд ангилалд ороогүй)", "v": round(rest, 4), "yoy": None, "c": [], "rest": True})
            for c in n["c"]: fix(c)
    fix(nodes[root]); nodes[root]["n"] = label or nodes[root]["n"]
    for c in nodes[root]["c"]:                                      # «Бусад*» салбар = салбар заагаагүй (цалин, тэтгэврийн г.м. зээл)
        if c["n"] == "Бусад" and c["c"]: c["n"] = "Салбар заагаагүй — хэрэглээний зээлүүд"
    return nodes[root]
T_all = ltree("mb_loans_out", "Зээлийн үлдэгдэл", "Нийт зээлийн үлдэгдэл")
T_ind = ltree("mb_loans_indiv", "Зээлийн үлдэгдэл", "Иргэд")
T_pri = ltree("mb_loans_private", "Зээлийн үлдэгдэл", "Хувийн байгууллага")
T_mor = ltree("mb_mortgage_out", "Нийт зээлийн үлдэгдэл", "Ипотек (орон сууцны зээл)")
if T_all and T_ind and T_pri:
    rest = T_all["v"] - T_ind["v"] - T_pri["v"]
    T_all = {"n": T_all["n"], "v": T_all["v"], "yoy": T_all["yoy"], "src": "Монголбанк — зээлийн үлдэгдэл (салбар, иргэд, хувийн байгууллагаар)",
             "c": [T_ind, T_pri, {"n": "Төр, санхүүгийн байгууллага, бусад", "v": round(rest, 4), "yoy": None, "c": [], "rest": True}],
             "sectors": T_all["c"]}                                   # салбараар огтлол (2 дахь өнцөг)
if T_all and T_all.get("c"):                                           # P2-17: иргэдийн хувийг нэг эх үүсвэрээс (Монголбанк ÷ Монголбанк)
    FIN["loans"]["indiv_mb_bn"] = round(T_all["c"][0]["v"])             # иргэдийн зээл, тэрбум ₮ (Монголбанк)
    FIN["loans"]["indiv_share"] = round(100 * T_all["c"][0]["v"] / T_all["v"], 1)   # нийт банкны зээлд эзлэх хувь
    FIN["loans"]["indiv_nso_bn"] = FIN["loans"].get("indiv_bn")          # R15-4: ҮСХ DT_NSO_0700_002V2 (зээлийн ангилал) «Individuals» — нийт нь 50,846 биш 51,176 тул хадгалж л үлдээнэ (устгахгүй)
    FIN["loans"]["indiv_nso_src"] = f"ҮСХ · DT_NSO_0700_002V2 (банкны зээлийн үлдэгдэл, ангиллаар) · {FIN['loans']['by_borrower'].get('period')}"   # R15-4: ҮСХ-ны утгын эх хүснэгт, сар
    FIN["loans"]["indiv_bn"] = FIN["loans"]["indiv_mb_bn"]               # R15-4: дүгнэлтийн «иргэд»-ийг нийт 50,846-тай нэг эх (Монголбанк)-оос авна → хавтан, drill-тэй нэг тоо
    FIN["loans"]["indiv_src"] = f"Монголбанк · stat.mongolbank.mn · тайлан 103 (иргэдийн зээлийн үлдэгдэл) · {(load_ex('mb_loans_indiv') or {}).get('times', [None])[-1]}"   # R15-4: indiv_bn-ийн эх хүснэгт, сар
# R39-4: ҮСХ-ны нийт зээл (Өгөгдөл судлаачийн loans_class.json) ба Монголбанкны нийт (Тойм) — 2 тоог нэг газарт тайлбартай
_bb = FIN["loans"].get("by_borrower") or {}                           # ҮСХ DT_NSO_0700_002V2, зээлдэгчээр (тэрбум ₮)
if _bb.get("Total") is not None and tot:
    FIN["loans"]["nso_total_bn"] = round(_bb["Total"])                # ҮСХ-ны нийт зээлийн үлдэгдэл, тэрбум ₮
    FIN["loans"]["nso_period"] = _bb.get("period")                    # ҮСХ-ны утгын сар
    FIN["loans"]["nso_src"] = "ҮСХ · DT_NSO_0700_002V2 (data/explorer/loans_class.json)"   # ҮСХ-ны эх хүснэгт
    _gap = _bb["Total"] - last(tot) / 1000                            # ҮСХ − Монголбанк, тэрбум ₮ (бүхэлтгээгүй)
    FIN["loans"]["nso_gap_bn"] = round(_gap)                          # нийт зөрүү, тэрбум ₮
    _ig = None                                                        # иргэдийн зээлийн зөрүү (байхгүй бол None)
    if _bb.get("Individuals") is not None and T_all and T_all.get("c"):
        _ig = _bb["Individuals"] - T_all["c"][0]["v"]                 # ҮСХ иргэд − Монголбанк иргэд, тэрбум ₮
        FIN["loans"]["nso_gap_indiv_bn"] = round(_ig)                 # иргэдийн хэсгийн зөрүү, тэрбум ₮
    _same = _bb.get("period") == FIN["loans"].get("period")          # 2 эх ижил сартай эсэх
    FIN["loans"]["note"] = (                                          # уншигчид 1 өгүүлбэр
        f"Монголбанкны нийт зээл {last(tot) / 1000:,.0f} тэрбум ₮ ({FIN['loans'].get('period')}), ҮСХ-ны {_bb['Total']:,.0f} тэрбум ₮ ({_bb.get('period')})"
        + ("" if _same else " — сар өөр")                            # сар зөрвөл анхааруулна
        + f": зөрүү {_gap:,.0f} тэрбум ₮"                              # нийт зөрүү
        + (f", үүний {_ig:,.0f} тэрбум ₮ нь иргэдийн зээл (ҮСХ {_bb['Individuals']:,.0f} − Монголбанк {T_all['c'][0]['v']:,.0f})" if _ig is not None else "")   # иргэдийн хэсэг
        + " ⚠ хамрах хүрээний ялгааг албан тайлбараар батлаагүй.")   # шалтгааныг зохиохгүй
# R41-8: иргэдийн зээлийн drill — их өсөлттэй мөрөнд «яагаад?»-г зөвхөн өгөгдлөөс харагдах ангиллын өөрчлөлтөөр; бага суурьтай мөрийг тэмдэглэнэ (шалтгаан зохиохгүй)
def _ind_flags(node, d):
    """R41-8: T_ind модонд: v < 10 тэрбум ₮ → small_base; жилд > +30% ба > 1 их наяд ₮ → дүйцэх хэмжээний ах дүү ангилал алга болсон бол why, эс бол why_missing."""
    T = d["times"]                                                          # R41-8: Монголбанкны хүснэгтийн сарууд
    S = {}                                                                  # R41-8: эх түлхүүр → [(сар, утга тэрбум ₮)]
    for s in d["series"]:                                                   # R41-8: зөвхөн «Зээлийн үлдэгдэл › …» цуваа
        k = s["k"][0]
        if k.startswith("Зээлийн үлдэгдэл › "):
            S[k] = [(t, (x / 1000 if x is not None else None)) for t, x in zip(T, s["v"])]   # R41-8: сая ₮ → тэрбум ₮ (ltree-тэй ижил)
    def raw(n):                                                             # R41-8: модны нэр → эх түлхүүрийн нэр (ltree «Бусад*»-ийг нэрлэсэн)
        return "Бусад*" if n.startswith("Салбар заагаагүй") else n
    def walk(n, key):                                                       # R41-8: мөр бүрээр (эх түлхүүртэй)
        sib = [k for k in S if k.rsplit(" › ", 1)[0] == key]                # R41-8: энэ эцгийн шууд хүүхдүүдийн эх түлхүүр
        for c in n.get("c", []):
            if c.get("rest"): continue                                      # R41-8: «Бусад (дэд ангилалд ороогүй)» — өөрийн цуваагүй
            ck = next((k for k in sib if k.rsplit(" › ", 1)[1].replace("*", "").strip() == raw(c["n"]).replace("*", "").strip()), None)   # R41-8: хүүхдийн эх түлхүүр
            if c["v"] < 10:                                                 # R41-8: 10 тэрбум ₮-өөс бага үлдэгдэл → жилийн % нь бага суурьтай
                c["small_base"] = True
            if c.get("yoy") is not None and c["yoy"] > 30 and c["v"] > 1000 and ck:   # R41-8: их өсөлт, их дүн
                v = S[ck]; inc = v[-1][1] - v[-13][1] if len(v) > 12 and v[-13][1] is not None else None   # R41-8: 12 сарын өсөлт, тэрбум ₮
                gone = [(k, v2[-13][1]) for k in sib if k != ck for v2 in [S[k]]
                        if len(v2) > 12 and inc and (v2[-13][1] or 0) >= 0.5 * inc and (v2[-1][1] or 0) < 0.1 * v2[-13][1]]   # R41-8: 12 сарын өмнө их байсан ах дүү ангилал одоо ≈0 → ангилал шилжсэн байж болзошгүй
                if gone:                                                    # R41-8: өгөгдөлд харагдах ангиллын өөрчлөлт
                    c["why"] = "; ".join(f"«{k.rsplit(' › ', 1)[1].replace('*', '').strip()}» ангилал {v[-13][0]}-д {b:,.0f} тэрбум ₮ байсан бол {v[-1][0]}-д ≈0 — ангилал шилжсэн байж болзошгүй ⚠ (Монголбанкны хүснэгтээс)" for k, b in gone)
                else:                                                       # R41-8: шалтгаан өгөгдлөөс гарахгүй → зохиохгүй, UX «албан тайлбар олдоогүй» гэж бичнэ
                    c["why_missing"] = True
            if ck: walk(c, ck)                                              # R41-8: дэд түвшин
    walk(node, "Зээлийн үлдэгдэл")
try:
    if T_all and T_all.get("c") and load_ex("mb_loans_indiv"):              # R41-8: T_all["c"][0] = иргэдийн мод (T_ind)
        _ind_flags(T_all["c"][0], load_ex("mb_loans_indiv"))
    if T_all and len(T_all.get("c") or []) > 1 and load_ex("mb_loans_private"):   # R41-8: «Хувийн байгууллага → Хүн хөлслөн ажиллуулдаг өрх +821.9%» ч мөн адил бага суурьтай
        _ind_flags(T_all["c"][1], load_ex("mb_loans_private"))
except Exception as _e:
    print("loan_tree R41-8 алгасав:", _e)                                    # R41-8: алдаа гарвал тэмдэггүй үргэлжилнэ
FIN["loan_tree"] = {"period":(load_ex("mb_loans_out") or {}).get("times", [None])[-1], "tree": T_all, "mortgage": T_mor}
# 10.4 Ипотек
mo = ser("mb_mortgage_out", "Нийт зээлийн үлдэгдэл")
mb_ = ser("mb_mortgage_out", "Нийт зээлийн үлдэгдэл › Банкны эх үүсвэр")
mp = ser("mb_mortgage_out", "Нийт зээлийн үлдэгдэл › ОСИСТТБ Хөтөлбөрийн эх үүсвэр")
md = ser("mb_mortgage_out", "Нийт хугацаа хэтэрсэн зээл")
mn_ = ser("mb_mortgage_out", "Нийт хэвийн бус зээл")
FIN["mortgage"] = {"period": mo[-1][0] if mo else None, "total_bn": round(last(mo) / 1000) if mo else None, "yoy": pct(last(mo), ago(mo, 12)),
                   "total_prev_bn": round(ago(mo, 12) / 1000) if ago(mo, 12) else None, "prev_period": mo[-13][0] if len(mo) > 12 else None,   # R14-2: 12 сарын өмнөх бодит ипотекийн үлдэгдэл ба сар
                   "bank_bn": round(last(mb_) / 1000) if mb_ else None, "prog_bn": round(last(mp) / 1000) if mp else None,
                   "overdue_pct": round(100 * last(md) / last(mo), 2) if md and mo else None,
                   "npl_pct": round(100 * last(mn_) / last(mo), 2) if mn_ and mo else None,
                   "share_of_loans": None}
_mik = sum(last(x) or 0 for x in (ser("mb_mortgage_out", "Нийт зээлийн үлдэгдэл › ОСИСТТБ Хөтөлбөрийн эх үүсвэр › МИК ТЗК-д шилжсэн зээл"), ser("mb_mortgage_out", "Нийт зээлийн үлдэгдэл › Бусад эх үүсвэр › МИК-д шилжсэн зээл")) if x)
if mo and tot:   # засвар: МИК-д шилжсэн зээл банкны 50.8 их наядад ороогүй тул хасаж харьцуулна
    FIN["mortgage"].update(mik_bn=round(_mik / 1000), onbal_bn=round((last(mo) - _mik) / 1000), share_of_loans=round(100 * (last(mo) - _mik) / last(tot), 1))
# R24-5: Иргэдийн 29.8 их наядыг 3 бүлэгт задлах (хэрэглээ + үл хөдлөх + бизнес) — T_ind модноос (mb_loans_indiv), гараар тоо бичихгүй
if T_ind and T_ind.get("c"):                                           # иргэдийн мод ачаалагдсан үед л бодно
    _ic = T_ind["c"]                                                    # иргэдийн 1-р шатны салбар/төрлүүд
    _cons = next((c for c in _ic if c["n"] in ("Салбар заагаагүй — хэрэглээний зээлүүд", "Бусад")), None)   # «Бусад*» = төрлөөр задарсан хэрэглээний бүлэг
    _re = next((c for c in _ic if c["n"] == "Үл хөдлөх хөрөнгийн үйл ажиллагаа"), None)   # үл хөдлөх хөрөнгийн салбар
    if _cons and _re:                                                   # хоёр бүлэг хоёулаа олдвол
        _tot_b = round(T_ind["v"], 1)                                   # иргэдийн нийт, тэрбум ₮ (1 орон)
        _cons_b = round(_cons["v"], 1)                                  # хэрэглээний бүлэг, тэрбум ₮
        _re_b = round(_re["v"], 1)                                      # үл хөдлөх, тэрбум ₮
        _bus_b = round(_tot_b - _cons_b - _re_b, 1)                     # бизнес = нийт − хэрэглээ − үл хөдлөх (бүхэлтгэлийн дараа хасч нийлбэрийг яг тааруулна)
        _bus = sorted([c for c in _ic if c is not _cons and c is not _re and not c.get("rest")], key=lambda c: -c["v"])   # үлдсэн салбарууд, ихээс бага
        _short = {"Бөөний болон жижиглэн худалдаа, машин, мотоциклийн засвар, үйлчилгээ": "Худалдаа",   # урт нэрийг утсанд тохируулж богиносгох
                  "Үйлчилгээний бусад үйл ажиллагаа": "Үйлчилгээний бусад",                          # богино нэр
                  "Хөдөө аж ахуй, ойн аж ахуй, загас барилт, ан агнуур": "ХАА"}                    # богино нэр
        _mtot = last(mo) / 1000 if mo else None                         # ипотекийн нийт үлдэгдэл (МИК-д шилжсэнийг оруулсан), сая → тэрбум ₮
        FIN["loans"]["indiv_split"] = {
            "period": (load_ex("mb_loans_indiv") or {}).get("times", [None])[-1],   # иргэдийн зээлийн хүснэгтийн сүүлийн сар
            "total_bn": _tot_b, "consumer_bn": _cons_b, "realestate_bn": _re_b, "business_bn": _bus_b,   # 3 бүлэг ба нийт, тэрбум ₮
            "business_top": [[_short.get(c["n"], c["n"]), round(c["v"], 1)] for c in _bus[:3]],   # бизнесийн дээд 3 салбар
            "mortgage_total_bn": round(_mtot, 1) if _mtot else None,    # ипотекийн нийт (mb_mortgage_out), тэрбум ₮
            "mortgage_mik_bn": round(_mik / 1000, 1) if _mtot and _mik else None,   # МИК-д шилжсэн (ОСИСТТБ + бусад эх үүсвэр), тэрбум ₮
            "mortgage_onbank_bn": round(_mtot - _mik / 1000, 1) if _mtot and _mik else None,   # банкны балансад үлдсэн ипотек = нийт − МИК
            "re_vs_mort_gap": round(_re_b - round(_mtot - _mik / 1000, 1), 1) if _mtot and _mik else None,   # R30-3: салбарын «үл хөдлөх» зээл − банкин дахь ипотек (тэрбум ₮); бүрэлдэхүүнийг Монголбанк задлаагүй ⚠
            "re_vs_mort_note": "«Үл хөдлөх хөрөнгийн үйл ажиллагаа» = иргэдийн зээл салбарын ангиллаар (ипотек + бусад үл хөдлөхийн зээл); ипотек = ипотекийн хүснэгтээс (нийт − МИК). Хоёр өөр хүснэгт; зөрүүгийн бүрэлдэхүүнийг Монголбанк задлаагүй ⚠",   # R30-3: UX-д тайлбар
            "src": "Монголбанк · stat.mongolbank.mn",                    # эх сурвалж
            "note": "бизнес = нийт − хэрэглээ − үл хөдлөх (бүлэглэл)"}   # тооцооны тайлбар
        _sp = FIN["loans"]["indiv_split"]                               # шалгалтад богино нэр
        assert abs(_sp["consumer_bn"] + _sp["realestate_bn"] + _sp["business_bn"] - _sp["total_bn"]) < 0.05, "indiv_split нийлбэр таарахгүй"   # хэрэглээ+үл хөдлөх+бизнес = нийт
        assert abs(_bus_b - sum(c["v"] for c in _bus)) < 1, "бизнесийн салбаруудын нийлбэр зөрөв"   # бизнес = үлдсэн салбаруудын нийлбэр (модноос)
        print(f"  indiv_split: {_sp['consumer_bn']} + {_sp['realestate_bn']} + {_sp['business_bn']} = {_sp['total_bn']} ✓")   # нийлбэрийг хэвлэх
# 10.5 Засгийн газрын өр, гадаад өр (улирлаар)
gd = {k: ser("gov_debt", k) for k in ("Total", "General government domestic debt", "General government foreign debt1", "Debt securities", "Loans", "Government guarantee")}
ed = {k: ser("ext_debt", k) for k in ("Total", "General government", "Central Bank", "Deposit-taking corporations, except the Central Bank", "Other sectors", "Direct investment: Intercompany lending")}
rp = {k: ser("gov_debt_repay", k) for k in ("Principal payment", "Interest payment")}
FIN["debt"] = {"period": gd["Total"][-1][0] if gd["Total"] else None,
               "gov": {k: last(v) for k, v in gd.items()}, "gov_yoy": pct(last(gd["Total"]), ago(gd["Total"], 4)),
               "gov_prev": ago(gd["Total"], 4), "gov_prev_period": gd["Total"][-5][0] if len(gd["Total"]) > 4 else None,   # R14-2: 4 улирлын өмнөх бодит Засгийн газрын өр ба улирал
               "ext": {k: last(v) for k, v in ed.items()}, "ext_yoy": pct(last(ed["Total"]), ago(ed["Total"], 4)),
               "ext_prev": ago(ed["Total"], 4), "ext_prev_period": ed["Total"][-5][0] if len(ed["Total"]) > 4 else None,   # R14-2: 4 улирлын өмнөх бодит гадаад өр ба улирал
               "repay": {k: last(v) for k, v in rp.items()}}
def _round_sum(parts, total, nd=2):
    """R30-5: хэсгүүдийг nd оронтой бүхэлтгэж нийлбэрийг бүхэлтгэсэн нийттэй яг тааруулна (хамгийн их үлдэгдлийн арга)."""
    q = 10 ** nd                                                           # бүхэлтгэлийн алхам (0.01)
    fl = {k: int(v * q) for k, v in parts.items()}                         # доош бүхэлтгэсэн (нэгжээр)
    need = int(round(total * q)) - sum(fl.values())                       # нийтэд хүрэхэд дутуу нэгж
    for k in sorted(parts, key=lambda k: -(parts[k] * q - fl[k]))[:max(need, 0)]:   # хамгийн их бутархайтай хэсгүүдэд +1
        fl[k] += 1
    return {k: v / q for k, v in fl.items()}                               # буцааж бутархай болгох
_ex = FIN["debt"]["ext"]                                                   # гадаад өр сектороор, сая $
if _ex.get("Total") and all(_ex.get(k) is not None for k in ed if k != "Total"):   # бүх сектор байгаа үед л
    _parts = {k: _ex[k] / 1000 for k in ed if k != "Total"}               # сая $ → тэрбум $
    _sum_raw = sum(_parts.values())                                        # хэсгүүдийн бодит нийлбэр (нийттэй бараг тэнцүү)
    FIN["debt"]["ext_bn2"] = {"total": round(_ex["Total"] / 1000, 2),      # R30-5: нийт гадаад өр, тэрбум $, 2 орон
                              "parts": _round_sum(_parts, _ex["Total"] / 1000),   # хэсгүүд — нийлбэр нь яг «total»
                              "taxpayer": round((_ex["General government"] + _ex["Central Bank"]) / 1000, 2),   # татвар төлөгчид хамаатай = ЗГ + Монголбанк, тэрбум $
                              "raw_gap_mn": round(_ex["Total"] - _sum_raw * 1000, 1),   # нийт − хэсгүүдийн нийлбэр (сая $, эх хүснэгтийн зөрүү)
                              "note": "2 оронтой бүхэлтгэсэн; нийлбэр таарахаар хамгийн их үлдэгдлийн аргаар тааруулсан (±0.01)"}   # UX-д тайлбар
# 10.5б Гадаад өр сектороор — он бүрийн 4-р улирал (тухайн жилд сүүлийн улирал), сая $
def _ext_hist():
    yrs = sorted({p[:4] for p, _ in ed["Total"]}) if ed["Total"] else []   # байгаа онууд
    out = []                                                             # [{year, q, Total, сектор…}]
    for y in yrs:
        row = {"year": y}                                                 # тухайн жилийн мөр
        for k, v in ed.items():
            pts = [(p, x) for p, x in v if p[:4] == y and x is not None]  # тухайн жилийн улирлууд
            if pts:
                row[k] = round(pts[-1][1], 1); row["q"] = int(pts[-1][0][-1])   # сүүлийн улирлын үлдэгдэл
        if "Total" in row:
            out.append(row)
    return out
FIN["debt"]["ext_hist"] = _ext_hist()
# R41-1: Дэлхийн банкны (IDS) өрийн түүхэнд «үлдэгдэл − (эхний үлдэгдэл + авсан − төлсөн)» зөрүүг үе бүрээр бодно (сая $)
def _wb_adj():
    try:                                                                 # data/debt_history.json (Судлаач бэлтгэсэн)
        DH = json.load(open(os.path.join(D, "debt_history.json"), encoding="utf-8"))
    except Exception:                                                    # файл алга бол алгасна
        return None
    W = {r["year"]: r for r in DH.get("wb_usd", []) if r.get("stock") is not None}   # он → {stock, borrowed, paid}
    if not W:                                                            # мэдээ алга
        return None
    y0, y1 = min(W), max(W)                                              # эхний (1992), сүүлийн (2025) он
    ymid = 2011 if 2011 in W else None                                   # 2 үеийн зааг (хөнгөлөлттэй ↔ арилжааны бонд)
    def per(a, b, incl_a):                                               # a оны эцсийн үлдэгдлээс b оны эцэс хүртэл
        ys = [y for y in W if (a <= y if incl_a else a < y) and y <= b]   # урсгал авах онууд
        bor = sum(W[y]["borrowed"] for y in ys); paid = sum(W[y]["paid"] for y in ys)   # авсан, төлсөн (сая $)
        exp = W[a]["stock"] + bor - paid                                 # урсгалаар бол гарах үлдэгдэл
        return {"from": a, "to": b, "start": W[a]["stock"], "borrowed": round(bor, 1), "paid": round(paid, 1),   # эхний үлдэгдэл, урсгал
                "expected": round(exp, 1), "end": W[b]["stock"], "adj": round(W[b]["stock"] - exp, 1),           # бодит үлдэгдэл ба зөрүү
                "flows_from": a if incl_a else a + 1}                    # урсгалыг аль оноос эхлэн нэмсэн
    out = {"unit": "сая $",                                              # нэгж
           # хуудасны томьёотой ижил арга: 1992 оны үлдэгдэл + 1992 оны урсгалыг давхар нэмсэн (wb_sum-тай нийцнэ)
           "p1": per(y0, ymid, True) if ymid else None,                  # 1992–2011 (1992 оны урсгал орсон)
           "p2": per(ymid, y1, False) if ymid else None,                 # 2012–2025 (2011 оны эцсийн үлдэгдлээс)
           "all": per(y0, y1, True),                                     # бүх хугацаа (хуудасны 0.28 + 20.17 − 8.73)
           # нарийн арга: 1992 оны эцсийн үлдэгдэлд 1992 оны урсгал аль хэдийн орсон тул 1993 оноос нэмнэ
           "p1_strict": per(y0, ymid, False) if ymid else None,          # 1993–2011
           "all_strict": per(y0, y1, False),                             # 1993–2025
           "by_year": [{"year": y, "adj": round(W[y]["stock"] - W[y - 1]["stock"] - W[y]["borrowed"] + W[y]["paid"], 1)}   # он бүрийн зөрүү
                       for y in sorted(W) if y - 1 in W]}
    _bf = {r["year"]: r["adj"] for r in out["by_year"]}                  # он → зөрүү
    out["adj_note"] = ("⚠ Манай өгөгдөлд (debt_history.json — Дэлхийн банкны IDS-ийн DT.DOD/DIS/AMT.DPPG.CD 3 цуваа) "   # тайлбар
                       "«валютын ханшийн тохируулга» (cross-currency valuation), «өр хөнгөлөлт/цуцлалт» (debt forgiveness, stock reduction) "
                       "гэсэн тусдаа мөр байхгүй — зөрүүг ханш, хөнгөлөлт, бусад гэж задлах албан тоо алга; IDS-ээс татах шаардлагатай "
                       "(энэ орчинд api.worldbank.org хаалттай). Үе бүрийн adj = бодит үлдэгдэл − (эхний үлдэгдэл + авсан − төлсөн). "
                       f"Он бүрээр хамгийн их зөрүү: 2003 он {_bf.get(2003, 0):+.1f} сая $ (тэр жил төлсөн {W.get(2003, {}).get('paid', 0)} сая $ — "
                       "Оросын өрийн 250 сая $-ын төлбөр урсгалд орсон ч Оросын өр үлдэгдэлд ороогүй байж болзошгүй ⚠ таамаг, src_wb_note-ыг үз); "
                       f"2006 онд зөрүү {_bf.get(2006, 0):+.1f} сая $ — өр хөнгөлөлт үлдэгдлийг бууруулсан нь энэ өгөгдөлд харагдахгүй ⚠. "
                       "«p1/all» нь хуудасны томьёотой ижил (1992 оны урсгал 1992 оны эцсийн үлдэгдэлд давхар орсон); «*_strict» нь 1993 оноос урсгал нэмсэн зөв арга.")
    out["src"] = DH.get("src_wb")                                        # эх сурвалж
    return out
FIN["debt"]["wb_adj"] = _wb_adj()                                        # R41-1: үе бүрийн зөрүү (сая $)
try:                                                                    # ЗГ-ын гадаад зээл зээлдүүлэгчээр (Сангийн яамны товхимол)
    FIN["debt"]["creditors"] = json.load(open(os.path.join(D, "gov_creditors.json"), encoding="utf-8"))
except Exception:                                                       # файл алга бол алгасна
    pass                                   # графикт: он бүрийн гадаад өр сектороор
# 10.6 Нэгдсэн төсөв (оны эхнээс өссөн дүн)
rv = ser("budget_rev", "Reporting period · Total revenue and grants")
ex_ = ser("budget_exp", "Reporting period · Total expenditure and net lending")
bl = ser("budget_bal", "Balance")
rv_eq = ser("budget_rev", "Reporting period · Total equilibrated revenue and grants")   # P2-2: тэнцвэржүүлсэн орлого (сангуудад хуваарилсны дараах)
_same = bool(rv_eq and ex_ and rv_eq[-1][0] == ex_[-1][0])        # P2-2: орлого, зарлага нэг сарынх эсэх
FIN["budget"] = {"period": rv[-1][0] if rv else None, "rev_bn": round(last(rv) / 1000) if rv else None, "rev_yoy": pct(last(rv), ago(rv, 12)),
                 "rev_eq_bn": round(last(rv_eq) / 1000) if rv_eq else None,   # P2-2: тэнцвэржүүлсэн орлого, тэрбум ₮
                 "exp_bn": round(last(ex_) / 1000) if ex_ else None, "exp_yoy": pct(last(ex_), ago(ex_, 12)),
                 # P2-2: тэнцэл = тэнцвэржүүлсэн орлого − зарлага (ижил сар, ижил тодорхойлолт); боломжгүй бол budget_bal-ийн сүүлийн утга
                 "bal_bn": round((last(rv_eq) - last(ex_)) / 1000) if _same else (round(last(bl) / 1000) if bl else None),
                 "bal_period": ex_[-1][0] if _same else (bl[-1][0] if bl else None),
                 "bal_def": "тэнцвэржүүлсэн орлого − нийт зарлага" if _same else "budget_bal (ҮСХ)",   # P2-2: тэнцлийн тодорхойлолт
                 "interest_bn": round(last(ser("budget_exp", "Reporting period · Interest payments")) / 1000) if ser("budget_exp", "Reporting period · Interest payments") else None,
                 "wages_bn": round(last(ser("budget_exp", "Reporting period · Wages and salaries")) / 1000) if ser("budget_exp", "Reporting period · Wages and salaries") else None,
                 "royalty_bn": round(last(ser("budget_rev", "Reporting period · Royalty")) / 1000) if ser("budget_rev", "Reporting period · Royalty") else None}
OUT["finance"] = FIN

# P2-14: Жижиглэнгийн зөвлөмжийн зээлийн хүүг Монголбанкны шинээр олгосон зээлийн хүүгээр (fin табтай ижил), хугацааг нь бичнэ
if FIN.get("loan_rate", {}).get("mnt_new") is not None:
    for s_ in ADV:
        for x in s_["items"]:
            if x["why"].startswith("Төгрөгийн зээлийн хүү"):                 # Жижиглэн худалдааны 5-р зөвлөмж
                x["why"] = (f"Тухайн сард шинээр олгосон төгрөгийн зээлийн дундаж хүү {FIN['loan_rate']['mnt_new']:.1f}% (Монголбанк, {lr_period}); "
                            f"хүү өсөх магадлал {f0(po['p_up'])}%.")                # хүү + хугацаа + эх үүсвэр  · R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
    # R29-2: зээлийн хүү − бодлогын хүүг ИЖИЛ сарын тоогоор (шинэ зээлийн сар дуусах өдөр хүчинтэй бодлогын хүү, Монголбанк)
    _pr = json.load(open(_mb_p, encoding="utf-8")).get("rows", []) if os.path.exists(_mb_p) else []   # бодлогын хүүгийн шийдвэрүүд
    _pin = [r["rate"] for r in sorted(_pr, key=lambda r: r["effective_from"]) if lr_period and r["effective_from"] <= lr_period + "-31"]   # тэр сарын эцэс хүртэлх шийдвэрүүд
    if _pin:                                                          # тэр сард хүчинтэй хүү олдвол
        FIN["loan_rate"]["policy_at"] = float(_pin[-1])               # шинэ зээлийн сард хүчинтэй бодлогын хүү, %
        FIN["loan_rate"]["spread_same"] = round(FIN["loan_rate"]["mnt_new"] - _pin[-1], 2)   # зөрүү, пп (ижил сар)
        for s_ in ADV:
            for x in s_["items"]:
                if x["do"].startswith("Хувьсах хүүтэй зээлээ"):          # Өрхийн зээлийн зөвлөмж
                    x["why"] = (f"Бодлогын хүү {po['current']:.1f}% → {EXP_TXT}, {po['taylor_txt']}. "   # R33-3: хугацаа, жигнэсэн дундаж
                                f"Шинэ төгрөгийн зээлийн хүү {FIN['loan_rate']['mnt_new']:.1f}% (= бодлогын хүү {_pin[-1]:.1f} + зөрүү "   # R29-2: ижил сарын задаргаа
                                f"{FIN['loan_rate']['spread_same']:.1f} пп, {lr_period}, Монголбанк).")   # хугацаа ба эх сурвалж
# Хадгаламжийн зөвлөмжийг бодит тоогоор шинэчилнэ (Өрх салбарын 4-р зөвлөмж)
if "deposit" in FIN:
    D_ = FIN["deposit"]
    for s in ADV:
        if s["name"] == "Өрх гэр бүл":
            for x in s["items"]:
                if x["do"].startswith("Хадгаламжаа"):
                    better = "төгрөг" if D_["breakeven_fx"] > FC_SPOT else "доллар"   # QA: хоёулаа өнөөдрийн ханшаас
                    x["do"] = f"Хадгаламжаа гол хэсгийг {better}өөр, үлдсэнийг нөгөө валютаар (1 жилийн хугацаатай)"
                    x["why"] = (f"Шинэ 12 сарын хадгаламж: төгрөг {D_['mnt12']:.1f}%, доллар {D_['fx12']:.1f}% (Монголбанк, {D_['period']}); "
                                f"бүх хадгаламжийн үлдэгдлийн жигнэсэн дундаж {D_['mnt']:.2f}% нь өөр хэмжүүр (хугацаагүй ба өмнө нээсэн хадгаламж орсон). "   # R29-2: 2 хүүг ялгана
                                f"Доллар ашигтай байхын тулд ханш өнөөдрийн {SPOT:,.0f}₮-өөс {D_['breakeven_fx']:.1f}%-иас их сулрах ёстой; таамаг +{FC_SPOT:.1f}%, "
                                f"тийм болох магадлал ≈{f0(D_['p_fx_wins'])}%.")   # R43-4: JS-тэй ижил «5 бол дээш» бүхэлтгэл
                    x["level"] = "hiih"
    OUT["advice_top"].append(f"Шинэ 12 сарын хадгаламж: төгрөг {D_['mnt12']:.1f}% эсвэл доллар {D_['fx12']:.1f}% + ханш → ханш {D_['breakeven_fx']:.1f}%-иас бага сулрах бол төгрөг ашигтай.")   # R9-12: «vs» → «эсвэл»

# ---------------------------------------------------------------- 11. Гадаад бондын бүртгэл ба төлөлтийн хуанли
bp = os.path.join(D, "bonds.json")
if os.path.exists(bp):
    BJ = json.load(open(bp, encoding="utf-8"))
    today_s = datetime.now(UB).date().isoformat()
    for b in BJ["bonds"]:                                           # хугацаа нь өнгөрсөн бол автоматаар «төлөгдсөн»
        if isinstance(b.get("use"), str): b["use"] = b["use"].replace("(exchange offer)", "(солилцох санал)")   # англи нэр томьёог монголоор
        # R8-5: мэдээллийн сайтын холбоосыг (дүрэм 3) албан эхээр солих эсвэл «батлагдаагүй» гэж шошголно — өгөгдлийг устгахгүй
        for _sk in ("src_hist", "src_fm"):                                       # түүх, сайдын эх сурвалжийн талбар
            _sv = b.get(_sk) or ""                                               # одоогийн холбоос
            if re.search(r"ikon\.mn|news\.mn|gereg", _sv, re.I):                 # албан бус мэдээллийн сайт бол
                if _sk == "src_hist" and b.get("issued") == "2026-03-09" and b.get("amount") == 500:   # Чингис хаан-5 (Century V) → Сангийн яамны 2026 Q1 өрийн бюллетень
                    b[_sk] = "https://mof.gov.mn/en/files/uploads/article/2026_Q1_ENG_version_.pdf"   # албан эх (огноо, 500 сая $, 6 жил, 5.950%)
                    b["conf_hist"] = "official"                                       # R30-8: холбоос Сангийн яамных болсон тул түвшин нь албан
                else:                                                            # албан орлуулах эх олдоогүй (сайдын нэрийг PDF батлахгүй)
                    b[_sk] = None                                                # холбоосыг хасна
                b[_sk + "_removed"] = re.sub(r"^https?://(www\.)?([^/]+).*$", r"\2", _sv)   # ямар сайт байсныг тэмдэглэнэ
                b.setdefault("src_note", "⚠ албан эх сурвалжаар батлагдаагүй (өмнө нь мэдээллийн сайтын холбоос байсан)")   # тайлбар
        for _sk in ("src_pm", "src_fm"):                                         # R41-10: Ерөнхий сайд, Сангийн сайдын эх сурвалжийн холбоос
            _sv = b.get(_sk) or ""                                               # одоогийн холбоос
            if re.search(r"wikipedia\.org", _sv, re.I):                          # албан бус нэвтэрхий толь бол (дүрэм 3)
                b[_sk] = None                                                    # сайтад холбоос харуулахгүй
                b[_sk + "_removed"] = "албан бус нэвтэрхий толь"                 # хуудасны эх кодод ч тэр сайтын нэрийг гаргахгүй (bonds.json-д эх хэвээр)
                b.setdefault("pm_src_note", "⚠ Ерөнхий сайд, Сангийн сайдын хугацааг албан эх сурвалжаар (parliament.mn тогтоол, gov.mn) бүрэн батлаагүй")   # тайлбар
        if b.get("issued") == "2026-03-09" and b.get("amount") == 500 and b.get("purpose_detail") and "⚠" not in b["purpose_detail"]:
            b["purpose_detail"] += " ⚠ 321.6 сая $, ≈14.5 сая $ хэмнэлтийн тоо албан эх сурвалжаар батлагдаагүй (Сангийн сайдын хэвлэлийн мэдээлэл)."   # хэмнэлт, буцаан авалтын тоо албан баримтад алга
            b["src_note"] = "Хугацаа, дүн, хүү: Сангийн яам, 2026 Q1 өрийн бюллетень (Century V). Буцаан авалт 321.6 сая $, хэмнэлт ≈14.5 сая $ — ⚠ албан эх сурвалжаар батлагдаагүй."   # аль хэсэг нь албан
        if b.get("maturity") and b["maturity"] < today_s and b.get("outstanding"):
            b["outstanding"], b["status"] = 0, "Хугацаа дууссан (автомат)"
        # R30-8: нэг бондыг 2 хүснэгтэд өөр шошготой («мэдээ» ↔ «албан») харуулахгүйн тулд нэг нэгдсэн шошго гаргана
        _CL = {"official": "албан", "market": "мэдээ", "legal": "хуулийн фирм", "issuer": "гаргагч"}   # түвшний код → монгол шошго
        _lv = [("дүн, хүү, хугацаа", b.get("conf"))] if b.get("src") and b.get("conf") else []         # дүнгийн эх сурвалжийн түвшин
        if b.get("src_hist") and b.get("conf_hist"):                                                    # түүхийн эх сурвалж байвал (ижил холбоос ч түвшин нь өөр байж болно)
            _lv.append(("түүх, шийдвэр", b["conf_hist"]))                                                 # түүхийн эх сурвалжийн түвшин
        _cs = {c_ for _, c_ in _lv}                                                                       # ялгаатай түвшнүүд
        if not _lv:                                                                                        # эх сурвалжгүй бол
            b["conf_level"], b["conf_label"] = None, "⚠ эх сурвалжгүй"                                   # тодорхойгүй
        elif _cs == {"official"}:                                                                          # бүх хэсэг албан бол
            b["conf_level"], b["conf_label"] = "official", "албан"                                        # албан
        elif "official" in _cs:                                                                            # зарим хэсэг нь л албан бол
            b["conf_level"], b["conf_label"] = "mixed", "хэсэгчлэн албан"                                 # холимог
        else:                                                                                              # албан хэсэггүй бол — хамгийн сул түвшнийг авна
            _w = next((c_ for c_ in ("market", "issuer", "legal") if c_ in _cs), sorted(_cs)[0])   # хамгийн сул түвшин (мэдээ → гаргагч → хуулийн фирм)
            b["conf_level"], b["conf_label"] = _w, _CL.get(_w, "мэдээ")                                   # тухайн түвшний шошго
        b["conf_label_note"] = " · ".join(f"{k_} — {_CL.get(c_, c_)}" for k_, c_ in _lv) if len(_cs) > 1 else None   # холимог бол аль хэсэг нь ямар түвшинтэй
    live = [b for b in BJ["bonds"] if b.get("outstanding")]          # үлдэгдэлтэй бондууд
    years = {}
    for b in live:
        if b.get("maturity"):
            y = int(b["maturity"][:4])
            years.setdefault(y, {"total": 0, "gov": 0, "state": 0, "bank": 0, "corp": 0})
            years[y]["total"] += b["outstanding"]; years[y][b["type"]] += b["outstanding"]
    rv_ = pd.read_csv(os.path.join(D, "history", "reserves.csv"))   # валютын нөөц (сая $, Монголбанк)
    res_musd = float(str(rv_.sort_values("time")["reserves"].iloc[-1]).replace(",", ""))
    by_type = {}
    for b in live:
        by_type[b["type"]] = round(by_type.get(b["type"], 0) + b["outstanding"], 1)
    peak = max(years.items(), key=lambda kv: kv[1]["total"]) if years else None
    OUT["bonds"] = {"checked": BJ["checked"], "list": BJ["bonds"],
                    "by_year": [{"year": y, **{k: round(v, 1) for k, v in d.items()}} for y, d in sorted(years.items())],
                    "by_type": by_type, "total": round(sum(by_type.values()), 1), "reserves": res_musd,
                    "peak": {"year": peak[0], "total": round(peak[1]["total"], 1)} if peak else None}
    nxt = min((y for y in years if y > datetime.now(UB).year), default=None)   # дараагийн жилийн төлөлт
    OUT["bonds"]["next"] = {"year": nxt, "total": round(years[nxt]["total"], 1),
                            "gov": round(years[nxt]["gov"], 1),                          # R30-9: үүнээс Засгийн газрын бонд, сая $
                            "issuers": sorted({b_["issuer"] for b_ in live if (b_.get("maturity") or "")[:4] == str(nxt) and b_.get("issuer")}),   # R30-9: тухайн онд төлөх гаргагчид (bonds.json-оос)
                            "types": [t_ for t_ in ("gov", "bank", "state", "corp") if years[nxt][t_]]} if nxt else None   # R30-9: төлөх гаргагчийн төрлүүд
    if nxt and res_musd:
        # R25: дүнг гаргагчаар, дуусах сараар нь задална (бүгд bonds.json-оос — зохиохгүй)
        def _blbl(b):                                                    # гаргагчийн богино нэр
            if b["type"] == "gov": return "Засгийн газар"                # ЗГ-ын бонд
            if "Нийслэл" in (b.get("issuer") or ""): return "Нийслэл"   # нийслэлийн бонд
            _m = re.search(r"\(([^)]+)\)", b.get("issuer") or "")       # хаалтан дахь товчлол (МИК г.м.)
            return _m.group(1) if _m else (b.get("issuer") or "—")       # товчлол эсвэл бүтэн нэр
        _nb = sorted([b for b in live if (b.get("maturity") or "")[:4] == str(nxt)], key=lambda b: b["maturity"])   # тухайн оны бондууд, сараар
        _parts = [f"{_blbl(b)} {b['outstanding'] / 1000:.2f} ({int(b['maturity'][5:7])}-р сар)" for b in _nb if b["type"] != "bank"]   # банкнаас бусад нь тус бүр
        _bk = [b for b in _nb if b["type"] == "bank"]                    # арилжааны банкуудыг нэгтгэнэ
        if _bk: _parts.append(f"банк {sum(b['outstanding'] for b in _bk) / 1000:.2f} ({', '.join(str(int(b['maturity'][5:7])) for b in _bk)}-р сар)")   # банкны нийлбэр, сарууд
        OUT["advice_top"].append(f"{nxt} онд гадаад бонд ≈{years[nxt]['total'] / 1000:.1f} тэрбум $: {', '.join(_parts)} · валютын нөөц {res_musd / 1000:.1f} тэрбум $-ын {100 * years[nxt]['total'] / res_musd:.0f}% → дахин санхүүжүүлж чадахгүй бол төгрөгт дарамт.")   # R25: задаргаатай өгүүлбэр

# ---------------------------------------------------------------- 13. Графикт зориулсан түүх (2019 оноос, сараар) + жижиг графикууд
def tolist(s, idx):
    """Цувааг өгсөн сарын индексээр жагсаалт болгоно (байхгүй сар = None)."""
    return [None if (s is None or i not in s.index or pd.isna(s[i])) else round(float(s[i]), 2) for i in idx]
hidx = pd.period_range("2019-01", P.index.max() if hasattr(P.index, "max") else "2026-11", freq="M")
ai_s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": "Gasoline, AI-92"})
dz_s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": "Diesel"})
hist = {"times": [str(i) for i in hidx], "ai92": tolist(ai_s[~ai_s.index.duplicated()] if ai_s is not None else None, hidx),
        "diesel": tolist(dz_s[~dz_s.index.duplicated()] if dz_s is not None else None, hidx),
        "brent": tolist(brent, hidx), "usd": tolist(usd, hidx), "policy": tolist(P["policy_rate"], hidx), "cpi": tolist(P["cpi_yoy"], hidx)}
if FN:                                                                # хамгийн шинэ үнийг графикийн сүүлийн цэг болгон нэмнэ
    FN2 = FN
    nm = max(FN2[k]["since"][:7] for k in ("ai92", "diesel") if k in FN2)
    if nm not in hist["times"]:
        hist["times"].append(nm)
        for k in ("ai92", "diesel", "brent", "usd", "policy", "cpi"):
            hist[k].append(FN2[k]["price"] if k in FN2 else None)
OUT["hist"] = hist
ev_p = os.path.join(D, "events.json")
OUT["events"] = json.load(open(ev_p, encoding="utf-8"))["events"] if os.path.exists(ev_p) else []
for e in OUT["events"]:                                               # R8-5: судлаачийн олсон албан эхийг нөхнө
    if e.get("title") == "Дизель дахин +400–500₮" and not e.get("src"):   # эх сурвалжгүй байсан дизелийн үйл явдал
        e["src"] = "https://www.mimr.gov.mn/2026/04/06/%D1%88%D0%B0%D1%82%D0%B0%D1%85%D1%83%D1%83%D0%BD%D1%8B-%D2%AF%D0%BD%D0%B8%D0%B9%D0%BD-%D1%82%D1%83%D1%85%D0%B0%D0%B9/"   # АҮЭБЯ «Шатахууны үнийн тухай»
        e["src_note"] = "АҮЭБЯ, «Шатахууны үнийн тухай», 2026-04-06 (УБ-т дизель 3,490–3,990₮, АИ-92 хилийн үнэ 705 $/т)"   # албан эх, мэдээний огноо
# P2-15: бодлогын хүү ямар шийдвэрээс хойш үйлчилж байна вэ (events.json-ийн хамгийн сүүлийн «rate» үйл явдал, түвшин нь таарвал)
_pe = [e for e in OUT["events"] if e.get("cat") == "rate" and f"{OUT['policy']['current']:g}%" in e.get("title", "")]   # одоогийн хүүтэй таарах шийдвэрүүд
OUT["policy"]["period"] = str(P["policy_rate"].dropna().index[-1])    # ҮСХ-ийн хүснэгтийн сүүлийн сар (1 сар хоцордог)
OUT["policy"]["since"] = max(e["date"] for e in _pe) if _pe else None  # шийдвэрийн огноо
OUT["policy"]["label"] = (f"{OUT['policy']['current']:g}% · {mn_d(OUT['policy']['since'])} шийдвэрээс (ҮСХ {OUT['policy']['period']} хүртэл баталгаажсан)"
                          if _pe else f"{OUT['policy']['current']:g}% · ҮСХ {OUT['policy']['period']}")   # картын шошго
if OUT["policy"]["source"] == "Монголбанк":                           # Монголбанкнаас шууд авсан бол
    OUT["policy"]["since"] = OUT["policy"]["effective_from"]          # шийдвэрийн огноо = хүчин төгөлдөр болсон өдөр
    OUT["policy"]["label"] = f"{OUT['policy']['current']:g}% · {mn_d(OUT['policy']['since'])} шийдвэрээс (Монголбанк)"   # картын шошго (ижил хэлбэр)
for g in goods:                                                       # бараа бүрт 36 сарын жижиг график
    s = ex_series(pr, Region="Ulaanbaatar city", **{"Goods and services": g["key"]})
    if s is not None:
        s = s[~s.index.duplicated()]
        g["spark"] = [round(float(x)) for x in s.iloc[-36:]]
if hm:                                                                # байр: дүүрэг бүрийн 1м² үнийн түүх
    for h in house:
        for s in hm["series"]:
            k = s["k"]
            if h["district"] in k and (("new" in str(k).lower()) == (h["type"] == "Шинэ")):
                h["spark"] = [x for x in s["v"] if x is not None][-36:]
                break

# ---------------------------------------------------------------- 14. Улсын санхүү: «Монгол Улс ХК»-ийн тайлан (жилээр)
# Орлого-зарлагын тайлан = нэгдсэн төсөв; Баланс = ЗГ-ын өр, нийт гадаад өр (өр төлбөр) ба валютын нөөц (хөрөнгө); Харьцаа = ДНБ-д эзлэх хувь
def yser(ds, k):
    """Жилийн цуваа {он: утга} («2025*» → «2025»)."""
    d_ = load_ex(ds)
    if not d_:
        return {}
    for s_ in d_["series"]:
        if s_["k"] == k:
            return {str(tt).rstrip("*")[:4]: vv for tt, vv in zip(d_["times"], s_["v"]) if vv is not None}
    return {}
REV, EXP, BAL = yser("budget_year", ["Revenue", "Total"]), yser("budget_year", ["Expenditure", "Total"]), yser("budget_year", ["Balance", "Total"])
GDP = yser("gdp_year", ["GDP, at current prices", "Total"])
TAX, INT_ = yser("budget_rev_year", ["Tax revenue"]), yser("budget_exp_year", ["Interest payments"])
WAGE, CAPX, SUBS = yser("budget_exp_year", ["Wages and salaries"]), yser("budget_exp_year", ["Capital expenditure"]), yser("budget_exp_year", ["Subsidies and transfers"])
EXPO, IMPO = yser("trade_year", ["Exports"]), yser("trade_year", ["Imports"])
def q4(ds, k):
    """Улирлын цувааны жилийн эцсийн (4-р улирлын) утга."""
    d_ = load_ex(ds); out = {}
    if d_:
        for s_ in d_["series"]:
            if s_["k"] == k:
                for tt, vv in zip(d_["times"], s_["v"]):
                    if vv is not None and str(tt).endswith("-4"):
                        out[str(tt)[:4]] = vv
                    if vv is not None:
                        out.setdefault("_last", (tt, vv)); out["_last"] = (tt, vv)
    return out
GD, ED = q4("gov_debt", ["Total"]), q4("ext_debt", ["Total"])
rvr = pd.read_csv(os.path.join(D, "history", "reserves.csv"))
rvr["v"] = rvr["reserves"].astype(str).str.replace(",", "").astype(float)
RES = {str(r.time)[:4]: r.v for r in rvr.sort_values("time").itertuples() if str(r.time).endswith("-12")}
yrs = [str(y) for y in range(2012, 2026)]
rows = []
for y in yrs:
    g = GDP.get(y); r = {"year": y, "kind": "actual"}
    r.update(revenue=REV.get(y), expenditure=EXP.get(y), balance=BAL.get(y), gdp=g, tax=TAX.get(y), interest=INT_.get(y),
             wages=WAGE.get(y), capex=CAPX.get(y), subsidies=SUBS.get(y), gov_debt=(GD.get(y) * 1000 if GD.get(y) else None),
             ext_debt_usd=ED.get(y), reserves_usd=RES.get(y), exports_usd=EXPO.get(y), imports_usd=IMPO.get(y))
    rows.append(r)
# 2026 (одоогийн жил): 11 сарын өссөн дүнгээс жилийн хэмжээг тооцно — өмнөх оны 12/11 харьцаагаар
def ytd(ds, name):
    d_ = load_ex(ds)
    for s_ in (d_ or {}).get("series", []):
        if " · ".join(s_["k"]) == name:
            return {tt: vv for tt, vv in zip(d_["times"], s_["v"]) if vv is not None}
    return {}
def _imp12():
    """P2-3: сүүлийн 12 сарын импорт = энэ оны өссөн дүн + (өмнөх оны жилийн дүн − өмнөх оны ижил сарын өссөн дүн), сая $."""
    tc = pd.read_csv(os.path.join(D, "history", "trade_cum.csv"))            # ҮСХ, гадаад худалдааны өссөн дүн
    tc = tc[tc.iloc[:, 2] == "Imports"].drop_duplicates("time").set_index("time")["value"]   # зөвхөн импорт
    t_ = max(tc.index); y_, m_ = t_.split("-")                               # хамгийн сүүлийн сар
    prev_cum = tc.get(f"{int(y_) - 1}-{m_}"); prev_y = IMPO.get(str(int(y_) - 1))   # өмнөх оны ижил сар, өмнөх оны жил
    if prev_cum is None or prev_y is None or m_ == "12":
        return None                                                            # тооцох өгөгдөл дутуу бол хоосон
    return float(tc[t_]) + float(prev_y) - float(prev_cum)                     # 12 сарын нийлбэр
rv_m, ex_m = ytd("budget_rev", "Reporting period · Total equilibrated revenue and grants"), ytd("budget_exp", "Reporting period · Total expenditure and net lending")
cy = str(datetime.now(UB).year)
lastm = max((tt for tt in rv_m if tt.startswith(cy)), default=None)
if lastm:
    mm = lastm[5:7]; py = str(int(cy) - 1)
    k_r = (rv_m.get(f"{py}-12") or 0) / (rv_m.get(f"{py}-{mm}") or 1)
    k_e = (ex_m.get(f"{py}-12") or 0) / (ex_m.get(f"{py}-{mm}") or 1)
    r26, e26 = rv_m[lastm] * k_r, ex_m.get(lastm, 0) * k_e
    g_prev = GDP.get(py); g_prev2 = GDP.get(str(int(py) - 1))
    nom_g = (g_prev / g_prev2) if g_prev and g_prev2 else 1.1
    gd_last = GD.get("_last"); ed_last = ED.get("_last")
    rows.append({"year": cy, "kind": "estimate", "ytd_month": lastm, "revenue": r26, "expenditure": e26, "balance": r26 - e26,
                 "gdp": g_prev * nom_g if g_prev else None, "gov_debt": gd_last[1] * 1000 if gd_last else None, "gov_debt_t": gd_last[0] if gd_last else None,
                 "ext_debt_usd": ed_last[1] if ed_last else None, "reserves_usd": float(rvr.sort_values("time")["v"].iloc[-1]),
                 "interest": (INT_.get(py) or 0) * k_e if False else None,
                 "reserves_t": str(rvr.sort_values("time")["time"].iloc[-1]),   # P2-3: нөөцийн сүүлийн сар
                 "imports_usd": _imp12()})                                       # P2-3: сүүлийн 12 сарын импорт (сая $)
    rows[-1].update(ytd_rev=rv_m[lastm], ytd_exp=ex_m.get(lastm), k_r=round(k_r, 4), k_e=round(k_e, 4), k_year=py)   # R2: оны эхнээс бодит гүйцэтгэл + оны эцэс рүү өсгөсөн коэффициент (өмнөх оны 12 сар ÷ ижил сар)
    _it_m = ytd("budget_exp", "Reporting period · Interest payments").get(lastm)   # R30-10: оны эхнээс төлсөн өрийн хүү (сая ₮)
    rows[-1]["int_rev_ytd"] = round(100 * _it_m / rv_m[lastm], 1) if _it_m and rv_m.get(lastm) else None   # R30-10: хүү ÷ тэнцвэржүүлсэн орлого, өссөн дүнгээр (%)
    rows[-1]["int_rev_ytd_def"] = f"өрийн хүү ÷ тэнцвэржүүлсэн орлого, {lastm} хүртэлх өссөн дүн (жилийн бус, ⚠ оны эцэст өөрчлөгдөж болно)"   # R30-10: тодорхойлолт
    rt_m = ytd("budget_rev", "Reporting period · Total revenue and grants")     # R21-2: нийт орлого (сангууд орно), ҮСХ DT_NSO_0800_002V1, өссөн дүн (сая ₮)
    t_now, t_py12, t_pym = rt_m.get(lastm), rt_m.get(f"{py}-12"), rt_m.get(f"{py}-{mm}")   # R21-2: энэ оны сүүлийн сар, өмнөх оны 12 сар, өмнөх оны ижил сар
    k_t = (t_py12 / t_pym) if t_py12 and t_pym else None                       # R21-2: тэнцвэржүүлсэн орлоготой ЯГ ижил арга (өмнөх оны 12 сар ÷ ижил сар)
    rows[-1]["rev_total"] = t_now * k_t if t_now is not None and k_t else None  # R21-2: нийт орлогын оны эцсийн тооцоо (сая ₮); өгөгдөл дутвал None
    rows[-1]["k_t"] = round(k_t, 4) if k_t else None                          # R21-2: нийт орлогын коэффициент
    rows[-1]["rev_funds"] = rows[-1]["rev_total"] - r26 if rows[-1]["rev_total"] is not None else None   # R21-2: сангуудад (нийт − тэнцвэржүүлсэн), оны эцсийн тооцоо (сая ₮); 0.0 биш
    rows[-1]["ytd"] = {"month": lastm, "total": round(t_now / 1000, 1) if t_now is not None else None,   # R21-2: оны эхнээс бодит гүйцэтгэл (тэрбум ₮) — нийт орлого
                       "balanced": round(rv_m[lastm] / 1000, 1),                                            # R21-2: тэнцвэржүүлсэн орлого (тэрбум ₮)
                       "funds": round((t_now - rv_m[lastm]) / 1000, 1) if t_now is not None else None,      # R21-2: сангуудад хуримтлуулсан = нийт − тэнцвэржүүлсэн (тэрбум ₮)
                       "src": "ҮСХ · 1212.mn (нэгдсэн төсвийн орлого, өссөн дүн)"}                              # R21-2: эх сурвалж
    rows[-1]["rev_total_def"] = f"нийт орлого: {lastm} өссөн дүн × ({py}-12 ÷ {py}-{mm}) — тэнцвэржүүлсэн орлоготой ижил арга"   # R21-2: аргын тайлбар (UI-д харуулах)
    if isinstance(FIN.get("budget"), dict):                                    # R2: Мөнгө табын төсвийн хэсэгт оны эцсийн тооцоог ижил эх сурвалжаас холбоно
        FIN["budget"]["fy_est"] = {"year": cy, "rev_bn": round(r26 / 1000), "exp_bn": round(e26 / 1000), "bal_bn": round((r26 - e26) / 1000),   # R2: оны эцсийн тооцоо, тэрбум ₮
                                   "k_r": round(k_r, 4), "k_e": round(k_e, 4), "k_year": py, "ytd_month": lastm}   # R2: коэффициент ба суурь он
# 2027: УИХ-аар батлагдсан төсөв
bl_p = os.path.join(D, "budget_law.json")
BL = json.load(open(bl_p, encoding="utf-8")) if os.path.exists(bl_p) else {"years": {}, "rules": {}}
# QA: budget_law.json-ийн src нь мэдээллийн сайт (arslan.mn) байсан — тоо нь аль хэдийн УИХ-ын «Эцсийн найруулга»-аар засагдсан тул
#     дэлгэцэнд албан эх сурвалжийн (parliament.mn / gov.mn) холбоосыг өгнө. Албан холбоос олдохгүй бол src-г хоосон үлдээнэ (зохиохгүй).
OFFICIAL_RE = r"(parliament\.mn|gov\.mn|legalinfo\.mn|mof\.gov\.mn|1212\.mn|mongolbank\.mn|audit\.mn)"   # албан домэйнууд
def _official_src(y, src):
    """Он y-ийн батлагдсан төсвийн эх сурвалж: албан бол хэвээр, үгүй бол budget{y}.json-ийн эхний УИХ-ын файл."""
    import re as _re                                                    # regex (дотоод)
    if src and _re.search(OFFICIAL_RE, src): return src                 # албан бол хэвээр
    bp = os.path.join(D, f"budget{y}.json")                             # жнь data/budget2027.json
    if os.path.exists(bp):
        for _t, _u in json.load(open(bp, encoding="utf-8")).get("src", []):
            if _re.search(r"parliament\.mn", _u or ""): return _u      # УИХ-ын албан файл
    return None                                                         # албан холбоос алга → холбоос тавихгүй
for y, v in sorted(BL["years"].items()):
    if y > cy:
        last = rows[-1]
        rows.append({"year": y, "kind": "approved", "revenue": v["revenue"] * 1e6, "expenditure": v["expenditure"] * 1e6, "balance": v["balance"] * 1e6,
                     "gdp": last["gdp"] * nom_g if last.get("gdp") else None, "capex": v.get("investment", 0) * 1e6,
                     "gov_debt": (last["gov_debt"] or 0) - v["balance"] * 1e6 if last.get("gov_debt") else None,     # өр ≈ өмнөх өр + алдагдал
                     "approved": v.get("approved"), "src": _official_src(y, v.get("src")), "bond_limit_gov": v.get("bond_limit_gov"), "bond_limit_local": v.get("bond_limit_local"),
                     "proj_loan_limit": v.get("foreign_project_loan_limit"), "guarantee_limit": v.get("guarantee_limit_gov"),   # 10.2 төслийн зээл, 12-р зүйл баталгаа (их наяд)
                     "debt_principal": v.get("debt_principal"), "stab_add": v.get("stab_fund_add"), "stab_bal": v.get("stab_fund_bal"), "stab_bal_date": v.get("stab_fund_bal_date"),   # 11-р зүйл үндсэн төлбөр, 9-р зүйл тогтворжуулалтын сан
                     "prev_interest": next((r_.get("interest") for r_ in reversed(rows) if r_.get("interest")), None), "prev_interest_y": next((r_["year"] for r_ in reversed(rows) if r_.get("interest")), None)})   # аль оных   # сүүлийн мэдэгдэх өрийн хүү (мян ₮)
for r in rows:                                                       # харьцаанууд
    g = r.get("gdp")
    r["bal_gdp"] = round(100 * r["balance"] / g, 1) if g and r.get("balance") is not None else None
    r["debt_gdp"] = round(100 * r["gov_debt"] / g, 1) if g and r.get("gov_debt") else None
    r["exp_gdp"] = round(100 * r["expenditure"] / g, 1) if g and r.get("expenditure") else None
    r["int_rev"] = round(100 * r["interest"] / r["revenue"], 1) if r.get("interest") and r.get("revenue") else None
    r["res_months"] = round(r["reserves_usd"] / (r["imports_usd"] / 12), 1) if r.get("reserves_usd") and r.get("imports_usd") else None
# ── Жил бүр алдагдлыг яаж нөхсөн бэ? (Galaa) — ҮСХ-ны ЗГ-ын өрийн бүтэц (DT_NSO_0700_028V1) + Монголбанкны ханш ──
def _fin_hist():
    import csv as _c
    gd = load_ex("gov_debt"); rp = load_ex("gov_debt_repay")                # өрийн бүтэц, эргэн төлөлт (тэрбум ₮)
    if not gd: return []
    def ser(d_, name):                                                      # нэг цувааг {улирал: утга} болгоно
        s_ = next((x for x in d_["series"] if x["k"][0] == name), None)
        return dict(zip(d_["times"], s_["v"])) if s_ else {}
    TOT, DOM, FOR, BND, LN = (ser(gd, n) for n in ["Total", "General government domestic debt", "General government foreign debt1", "Debt securities", "Loans"])
    PR = ser(rp, "Principal payment") if rp else {}                          # үндсэн төлбөр
    fx = {}
    for row in _c.reader(open(os.path.join(D, "history", "fx_month.csv"), encoding="utf-8")):
        if len(row) > 2 and row[2] == "USD":
            try: fx[row[0]] = float(row[1])                                  # сарын дундаж ханш
            except ValueError: pass
    def last_q(y):                                                          # тухайн оны сүүлийн байгаа улирал
        for q in (4, 3, 2, 1):
            if TOT.get(f"{y}-{q}") is not None: return q
    out = []
    bal = {r_["year"]: r_.get("balance") for r_ in rows}                    # тэнцэл (сая ₮; оны мөр — 2026 бол оны эцсийн тооцоо)
    _bb = load_ex("budget_bal") or {}                                       # R21-1: ҮСХ DT_NSO_0800_008V1, тэнцвэржүүлсэн тэнцэл, сараар өссөн дүн (сая ₮)
    _bs = next((x for x in _bb.get("series", []) if x["k"] == ["Balance"]), None)   # R21-1: «Balance» цуваа
    BB = {t_: v_ for t_, v_ in zip(_bb.get("times", []), _bs["v"]) if v_ is not None} if _bs else {}   # R21-1: {сар: өссөн дүн}
    for y in range(2016, int(cy) + 1):
        q, q0 = last_q(y), last_q(y - 1)
        if not q or q0 != 4: continue                                       # өмнөх оны эцэс заавал
        a, b = f"{y - 1}-4", f"{y}-{q}"
        m1, m0 = f"{y}-{q * 3:02d}", f"{y - 1}-12"                          # улирлын сүүлийн сар
        d_tot = TOT[b] - TOT[a]                                             # өрийн өөрчлөлт
        reval = FOR[a] * (fx[m1] / fx[m0] - 1) if fx.get(m1) and fx.get(m0) and FOR.get(a) else None   # ханшийн нөлөө (гадаад өрийг ₮-өөр дахин үнэлэх)
        net = d_tot - (reval or 0)                                          # ханшийг хассан цэвэр шинэ зээллэг
        bl = bal.get(str(y)); dfc = -bl / 1000 if bl is not None else None  # алдагдал (тэрбум ₮, эерэг = алдагдал)
        d_src, d_mon = "year", None                                         # R21-1: алдагдлын эх — бүтэн оны мөр
        if q < 4:                                                           # R21-1: өр нь оны дунд (q-р улирал) хүртэл бол алдагдлыг ч мөн тэр сар хүртэл
            d_mon = m1                                                      # R21-1: улирлын сүүлийн сар (жишээ нь 2026-09)
            bv = BB.get(d_mon)                                              # R21-1: тухайн сарын өссөн дүнгийн тэнцэл (сая ₮)
            dfc = -bv / 1000 if bv is not None else None                    # R21-1: байхгүй бол None (оны эцсийн таамагтай хольж тулгахгүй)
            d_src = "ytd"                                                   # R21-1: оны эхнээс тухайн сар хүртэлх бодит гүйцэтгэл
        prn = PR.get(f"{y}-{q}") or None                                    # R15-1: ҮСХ-ны цуваа оны эхнээс хуримтлагдсан тул сүүлийн улирлын утга = тухайн онд төлсөн үндсэн төлбөр (улирлуудыг нэмбэл давхар тоологдоно)
        out.append({"year": str(y), "q": q, "deficit": round(dfc, 1) if dfc is not None else None, "deficit_src": d_src, "deficit_month": d_mon, "d_debt": round(d_tot, 1), "fx_reval": round(reval, 1) if reval is not None else None,
                    "net_borrow": round(net, 1), "d_dom": round(DOM[b] - DOM[a], 1) if DOM.get(a) is not None and DOM.get(b) is not None else None,
                    "d_bond": round(BND[b] - BND[a], 1) if BND.get(a) and BND.get(b) else None, "d_loan": round(LN[b] - LN[a], 1) if LN.get(a) and LN.get(b) else None,
                    "principal": round(prn, 1) if prn else None, "fx0": round(fx.get(m0, 0)), "fx1": round(fx.get(m1, 0)),
                    "gap": round(net - dfc, 1) if dfc is not None else None})   # шинэ зээл − алдагдал: + = алдагдлаас илүү зээлсэн (бэлэн мөнгө, сан), − = бусад эх үүсвэрээр нөхсөн
        _r = out[-1]; _p = [_r["d_bond"], _r["d_loan"], _r["d_dom"]]          # R15-2: бонд, гадаад зээл, дотоод өр — үлдэгдлийн өөрчлөлт, ханшийн нөлөө ОРСОН (net_borrow-д ханш ороогүй)
        _r["d_other"] = round(_r["d_debt"] - sum(_p), 1) if None not in _p else None   # R15-2: бусад/ангилагдаагүй = өрийн өөрчлөлт − (бонд + зээл + дотоод өр) → 4 хэсэг d_debt-тэй яг тэнцэнэ; ханшийг хэрэгслээр задлахгүй (зохиохгүй)
        _r["parts_incl_fx"] = True                                          # R15-2: d_bond/d_loan/d_dom/d_other-д ханшийн нөлөө орсон гэсэн тэмдэг
        # R15-2: ҮСХ DT_NSO_0700_028V1-д Нийт = дотоод өр + гадаад өр (= бонд + зээл) + Засгийн газрын баталгаа + Concession → d_other нь ихэвчлэн баталгаа (+concession)-ны өөрчлөлт, бүхэлтгэлийн ±0.1
    return out
try:
    FIN_HIST = _fin_hist()
except Exception as _e:
    print("⚠ fin_hist:", _e); FIN_HIST = []
def _debt_pc():                                                          # нэг хүнд ногдох ЗГ-ын өр, он бүрээр (ҮСХ өр ÷ ҮСХ жилийн дундаж хүн ам)
    gd = load_ex("gov_debt"); pa = load_ex("pop_aimag")
    if not gd or not pa: return []
    T = next((dict(zip(gd["times"], x["v"])) for x in gd["series"] if x["k"][0] == "Total"), {})   # нийт өр (тэрбум ₮)
    P = next((dict(zip(pa["times"], x["v"])) for x in pa["series"] if x["k"][0] == "Total"), {})   # хүн ам
    out = []
    for y in range(2015, int(cy) + 1):
        q = next((q_ for q_ in (4, 3, 2, 1) if T.get(f"{y}-{q_}") is not None), None)
        if not q: continue
        pop = P.get(str(y)) or P.get(str(y - 1))                              # тухайн оны хүн ам (байхгүй бол өмнөх он)
        if pop: out.append({"year": str(y), "q": q, "debt": T[f"{y}-{q}"], "pop": pop, "pc": round(T[f"{y}-{q}"] * 1e9 / pop), "pop_y": str(y) if P.get(str(y)) else str(y - 1),
                            "pop_def": "жилийн дундаж нийт хүн ам (ҮСХ)",   # ₮ / хүн; R13-5: хүн амын тодорхойлолт
                            "pop_base_label": f"{str(y) if P.get(str(y)) else str(y - 1)} оны жилийн дундаж хүн ам (ҮСХ) — {pop / 1e6:.2f} сая"})   # 3.57 ↔ 3.59: аль оны, ямар хүн амаар хуваасныг текстэд бичих шошго
    return out
try:
    DEBT_PC = _debt_pc()
except Exception as _e:
    print("⚠ debt_pc:", _e); DEBT_PC = []
OUT_STATE = {"rows": rows, "rules": BL.get("rules", {}), "cy": cy, "fin_hist": FIN_HIST, "debt_pc": DEBT_PC}   # + жил бүрийн санхүүжилт
# Сүүлийн бүтэн жилийн орлого, зарлагын бүтэц
fy = max((r["year"] for r in rows if r["kind"] == "actual" and r.get("revenue")), default=None)
dr = load_ex("budget_rev_year"); de = load_ex("budget_exp_year")
def struct(d_, names):
    out = []
    for nm, lab in names:
        for s_ in d_["series"]:
            if s_["k"] == [nm]:
                vals = dict(zip([str(x)[:4] for x in d_["times"]], s_["v"]))
                if vals.get(fy):
                    out.append({"name": lab, "v": vals[fy]})
    return out
OUT_STATE["fy"] = fy
OUT_STATE["rev_struct"] = struct(dr, [("Corporate income tax", "ААН-ийн орлогын албан татвар"), ("Personal income tax", "Хувь хүний орлогын албан татвар"), ("Value added tax", "НӨАТ"),
    ("Social security contributions", "Нийгмийн даатгалын шимтгэл"), ("Other taxes", "Бусад татвар (роялти г.м.)"), ("Taxes on foreign trade", "Гадаад худалдааны татвар"),
    ("Excise taxes", "Онцгой албан татвар"), ("Property taxes", "Өмчийн татвар"), ("Non-tax revenue", "Татварын бус орлого"), ("Future heritage fund", "Ирээдүйн өв сан руу")]) if dr and fy else []
# Засвар: «Goods and services» нь цалинг агуулдаг тул давхар тоологдож байсан; «Other income» = цалингаас бусад бараа, үйлчилгээ
OUT_STATE["exp_struct"] = struct(de, [("Wages and salaries", "Цалин"), ("Other income", "Бараа, үйлчилгээ (цалингаас бусад)"), ("Subsidies and transfers", "Татаас, шилжүүлэг (тэтгэвэр, тэтгэмж)"),
    ("Capital expenditure", "Хөрөнгө оруулалт"), ("Interest payments", "Өрийн хүү"), ("Other lending minus repayments", "Зээл олголт (цэвэр)")]) if de and fy else []
# Төсвийн мод (сүүлийн бүтэн он, тэрбум ₮): шат бүрийн нийлбэр эцэгтэйгээ тэнцэнэ
def _yv(d_, key):
    for s_ in (d_ or {}).get("series", []):
        if s_["k"] == [key]:
            v = dict(zip([str(x)[:4] for x in d_["times"]], s_["v"])).get(fy)
            return round(v / 1000, 4) if v is not None else None
def _nd(n, key, d_, note=None, c=None):
    v = _yv(d_, key)
    return {"n": n, "v": v, "note": note, "c": [x for x in (c or []) if x and x.get("v")]} if v is not None else None
if dr and de and fy:
    OUT_STATE["tree_rev"] = _nd("Төсвийн нийт орлого", "Total revenue and grants", dr, "Төрийн нэг жилд олсон бүх мөнгө (сангуудад хуваарилахаас өмнө).", [
        _nd("Тэнцвэржүүлсэн орлого (зарцуулж болох)", "Total equilibrated revenue and grants", dr, "Төсвийн хуулиар зарлагад ашиглаж болох хэсэг.", [
            _nd("Татварын орлого", "Tax revenue", dr, "Иргэд, компаниас авдаг татвар.", [
                _nd("Орлогын албан татвар", "Income tax", dr, None, [_nd("ААН-ийн орлогын албан татвар", "Corporate income tax", dr, "Компанийн ашгаас."), _nd("Хувь хүний орлогын албан татвар", "Personal income tax", dr, "Цалин, орлогоос 10%.")]),
                _nd("НӨАТ", "Value added tax", dr, "Бараа, үйлчилгээний үнэд шингэсэн 10%."), _nd("Нийгмийн даатгалын шимтгэл", "Social security contributions", dr, "Тэтгэвэр, эрүүл мэндийн даатгалд."),
                _nd("Бусад татвар (роялти г.м.)", "Other taxes", dr, "Ашигт малтмалын нөөц ашигласны төлбөр (роялти) голлоно."), _nd("Гадаад худалдааны татвар", "Taxes on foreign trade", dr, "Импортын гаалийн татвар."),
                _nd("Онцгой албан татвар", "Excise taxes", dr, "Архи, тамхи, шатахуун, машин."), _nd("Өмчийн татвар", "Property taxes", dr, "Үл хөдлөх, газар."), _nd("Тусгай зориулалтын орлого", "Income of special purposes", dr)]),
            _nd("Татварын бус орлого", "Non-tax revenue", dr, "Ногдол ашиг (жишээ нь Эрдэнэс), хүү, төлбөр, хураамж."), _nd("Тусламж", "Grants and transfers", dr, "Гадаадын буцалтгүй тусламж."), _nd("Хөрөнгийн орлого", "CAPITAL REVENUE", dr)]),
        _nd("Ирээдүйн өв сан руу", "Future heritage fund", dr, "Уул уурхайн орлогын нэг хэсгийг ирээдүйд хадгална."),
        _nd("Хуримтлалын сан руу", "Accumulation fund", dr), _nd("Тогтворжуулалтын сан руу", "Stabilization fund", dr, "Үнэ унах үед ашиглах нөөц.")])
    OUT_STATE["tree_exp"] = _nd("Төсвийн нийт зарлага", "Total expenditure and net lending", de, "Төрийн нэг жилд зарцуулсан бүх мөнгө.", [
        _nd("Урсгал зарлага", "Current expenditure", de, "Жил бүр давтагддаг зардал.", [
            _nd("Татаас, шилжүүлэг", "Subsidies and transfers", de, "Тэтгэвэр, тэтгэмж, халамж, хөнгөлөлт."),
            _nd("Бараа, үйлчилгээ", "Goods and services", de, "Төрийн байгууллагуудын үйл ажиллагаа.", [_nd("Цалин", "Wages and salaries", de, "Төрийн албан хаагч, багш, эмчийн цалин."), _nd("Бусад бараа, үйлчилгээ", "Other income", de, "Түрээс, эрчим хүч, бичиг хэрэг г.м.")]),
            _nd("Өрийн хүү", "Interest payments", de, "Засгийн газрын өрөнд төлдөг хүү.")]),
        _nd("Хөрөнгийн зарлага (хөрөнгө оруулалт)", "Capital expenditure", de, "Зам, сургууль, эмнэлэг барих.", [_nd("Дотоодын хөрөнгө оруулалт", "Domestic investment", de), _nd("Их засвар", "Capital repairs", de), _nd("Барааны нөөц", "Commodity stocks", de)]),
        _nd("Зээл олголт (цэвэр)", "Other lending minus repayments", de)])
# Аймаг, нийслэлийн төсөв: орлого, зарлага, төвөөс авсан дэмжлэг, нэг хүнд ногдох
LR, LE, LG = (load_ex(n) for n in ("local_rev", "local_exp", "local_grants"))
loc = []
if LR and LE:
    ly = max(str(x)[:4] for x in LR["times"])
    popm = {r_["region"]: r_.get("pop") for r_ in OUT.get("regions", [])}
    def lv(d_, reg):
        if not d_:
            return None
        for s_ in d_["series"]:
            if s_["k"] == [reg]:
                return dict(zip([str(x)[:4] for x in d_["times"]], s_["v"]))
        return None
    for reg in LR["dimValues"][0]:
        if "region" in reg.lower() and reg != "Ulaanbaatar":
            continue
        rv_, ev_, gv_ = lv(LR, reg) or {}, lv(LE, reg) or {}, lv(LG, reg) or {}
        r_, e_, gr_ = rv_.get(ly), ev_.get(ly), gv_.get(ly)
        gy = ly
        if gr_ is None and gv_.get(str(int(ly) - 1)) is not None:        # тухайн жилийн дэмжлэг нийтлэгдээгүй бол өмнөх оных
            gy = str(int(ly) - 1); gr_ = gv_[gy]
        p_ = popm.get(reg)
        loc.append({"region": reg, "year": ly, "rev": r_, "exp": e_, "grant": gr_, "bal": (r_ - e_) if r_ is not None and e_ is not None else None,
                    "dep": (round(100 * gr_ / ev_.get(gy), 1) if ev_.get(gy) else None) if gr_ is not None else None, "grant_year": gy, "exp_pc": round(e_ * 1e6 / p_) if e_ and p_ else None,
                    "exp_yoy": round((e_ / ev_.get(str(int(ly) - 1)) - 1) * 100, 1) if e_ and ev_.get(str(int(ly) - 1)) else None,
                    "hist": [ev_.get(str(y_)) for y_ in range(int(ly) - 9, int(ly) + 1)]})
OUT_STATE["local"] = loc
# Үнэлгээ (гэрлэн дохио) ба зөвлөмж
last_a = [r for r in rows if r["kind"] == "actual" and r.get("gdp")][-1]
est = next((r for r in rows if r["kind"] == "estimate"), last_a)
apr = next((r for r in rows if r["kind"] == "approved"), None)
RU = BL.get("rules", {})
def light(v, good, warn, higher_bad=True):
    if v is None: return "gray"
    return ("green" if v <= good else "yellow" if v <= warn else "red") if higher_bad else ("green" if v >= good else "yellow" if v >= warn else "red")
# P2-3: шалгуур бүр аль оны өгөгдөл вэ гэдгийг нэр дээр нь бичнэ
def _qlbl(t):
    """«2026-3» → «2026 III улирлын» (улирлын өгөгдлийг сар гэж андуурахгүйн тулд)."""
    try:
        y_, q_ = str(t).split("-"); return f"{y_} {['I', 'II', 'III', 'IV'][int(q_) - 1]} улирлын"   # улирлыг ром тоогоор
    except Exception:
        return str(t)                                                    # таарахгүй бол байгаагаар нь
_rs = est if est.get("res_months") else last_a                        # нөөц: хамгийн сүүлийн сар (байхгүй бол өмнөх оны эцэс)
_rs_lbl = (f"{_rs.get('reserves_t', '')} нөөц ÷ сүүлийн 12 сарын импорт" if _rs is est else f"{last_a['year']} оны эцэс")   # нөөцийн тайлбар
_ab = apr or est                                                      # батлагдсан төсөв (байхгүй бол тооцоо)
checks = [
    {"name": f"Засгийн газрын өр / ДНБ · {_qlbl(est.get('gov_debt_t', est['year']))} өр ÷ {est['year']} оны ДНБ (тооцоо)", "year": est["year"], "v": est.get("debt_gdp"), "unit": "%", "limit": f"хуулийн дээд хязгаар {RU.get('debt_gdp_max', 50)}%", "light": light(est.get("debt_gdp"), 40, RU.get("debt_gdp_max", 50)),
     "why": "Улсын нийт өрийг жилийн нийт бүтээгдэхүүнтэй харьцуулна. Өндөр бол өрийн хүүд их мөнгө явж, хямралд эмзэг болно."},
    {"name": f"Төсвийн тэнцэл / ДНБ · {_ab['year']} ({'батлагдсан төсөв' if apr else 'тооцоо'})", "year": _ab["year"], "v": (apr or est).get("bal_gdp"), "unit": "%", "limit": f"алдагдал ДНБ-ий {RU.get('deficit_gdp_max', 2)}%-иас ихгүй", "light": light(-((apr or est).get("bal_gdp") or 0), 1, RU.get("deficit_gdp_max", 2)),
     "why": "Хасах бол улс орлогоосоо их зарцуулж, зөрүүг өрөөр нөхнө."},
    {"name": f"Өрийн хүү / орлого · {last_a['year']} он (гүйцэтгэл)", "year": last_a["year"], "v": last_a.get("int_rev"), "unit": "%", "limit": "10%-иас дээш бол анхаарах", "light": light(last_a.get("int_rev"), 5, 10),
     "why": "Татвараас орсон 100₮ тутмаас хэдийг нь өрийн хүүнд төлж байна вэ."},
    {"name": f"Валютын нөөц (импортын сараар) · {_rs_lbl}", "year": _rs["year"], "v": _rs.get("res_months"), "unit": "сар", "limit": "3 сараас доош бол эрсдэлтэй", "light": light(_rs.get("res_months"), 5, 3, higher_bad=False),
     "why": "Экспорт зогсвол нөөцөөрөө хэдэн сарын импортыг төлж чадах вэ."},
    {"name": f"Төсвийн зарлага / ДНБ · {_ab['year']} ({'батлагдсан төсөв' if apr else 'тооцоо'})", "year": _ab["year"], "v": (apr or est).get("exp_gdp"), "unit": "%", "limit": "35%-иас дээш бол төрийн оролцоо өндөр", "light": light((apr or est).get("exp_gdp"), 30, 35),
     "why": "Эдийн засаг дахь төрийн хэмжээ. Хэт өндөр бол хувийн хэвшлийн орон зайг шахна."},
]
recs = []
if apr and est.get("revenue") and apr.get("expenditure") and est.get("expenditure"):
    g_e = (apr["expenditure"] / est["expenditure"] - 1) * 100
    recs.append(f"{apr['year']} оны батлагдсан зарлага {cy} оны тооцоолсон гүйцэтгэлээс {g_e:+.0f}% өснө. Нэрлэсэн ДНБ ~{(nom_g - 1) * 100:.0f}% өсөх тул зарлагын өсөлт эдийн засгийн өсөлтөөс хурдан байна → инфляц, ханшид дарамт.")
def _bond_due_txt():
    """R30-9: дараа оны бондын төлөлтийг «бүх гаргагч (үүнээс Засгийн газрын …)» гэж ялгана."""
    nx = OUT.get("bonds", {}).get("next", {})                              # дараа оны нийт (бүх гаргагч), сая $
    gv = nx.get("gov")                                                     # үүнээс Засгийн газрынх, сая $ (байвал)
    _tl = {"gov": "Засгийн газар", "bank": "банк", "state": "төрийн болон нийслэлийн өмчит байгууллага", "corp": "компани"}   # гаргагчийн төрлийн монгол нэр
    t = f"{nx.get('year', 2027)} онд бүх гаргагчийн ({', '.join(_tl[k] for k in nx.get('types') or [])}) {nx.get('total', 0) / 1000:.1f} тэрбум $-ын гадаад бондын төлөлттэй давхцана"   # нийт (бүх гаргагч)
    return t + (f" (үүнээс Засгийн газрын {gv / 1000:.2f})" if gv else " (Засгийн газрын хэсэг ⚠ тодорхойгүй)")   # ЗГ-ын хэсэг
if apr and apr.get("bond_limit_gov"):
    recs.append(f"Засгийн газар {apr['bond_limit_gov']} их наяд, аймаг/нийслэл {apr.get('bond_limit_local')} их наяд ₮ хүртэл бонд гаргах эрхтэй болсон → өр өсөх, {_bond_due_txt()}.")
if last_a.get("int_rev") and last_a["int_rev"] > 4:
    recs.append(f"Өрийн хүүнд орлогын {last_a['int_rev']:.1f}% зарцуулж байна. Хүүгийн зардлыг бууруулахын тулд өндөр хүүтэй өрийг эрт төлөх, дахин санхүүжүүлэх нь зөв.")
rs_ = OUT_STATE["rev_struct"]
if rs_:
    oth = next((x["v"] for x in rs_ if x["name"].startswith("Бусад татвар")), 0); tot_ = sum(x["v"] for x in rs_ if x["v"] > 0)
    recs.append(f"Орлогын ~{100 * oth / tot_:.0f}% нь уул уурхайн роялти зэрэг «бусад татвар»-аас бүрдэж байна → зэс, нүүрсний үнэ унахад төсөв шууд эмзэг. Тогтворжуулалтын санд илүү хуримтлуулах шаардлагатай.")
dep_hi = sorted([l for l in loc if l["region"] not in ("Total", "Ulaanbaatar") and l["dep"]], key=lambda x: -x["dep"])[:3]
if dep_hi:
    recs.append("Хамгийн их төвөөс хамааралтай аймгууд: " + ", ".join(f"{AIM_MN.get(l['region'], l['region'])} ({int(l['dep'] + 0.5)}%)" for l in dep_hi) + " — зарлагынхаа энэ хувийг төвийн төсвийн дэмжлэгээр санхүүжүүлдэг. Орон нутгийн өөрийн орлогын бааз (татвар, бизнес) сул.")
_b27l = BL["years"].get("2027", {})                                    # R25: 2027 оны хуулийн нэмэлт талбарууд
if _b27l.get("bal_gdp_official") is not None and _b27l.get("balance_official_bn") and _b27l.get("gdp_fsc_2027"):   # ЗГ-ын хувь, тэнцэл, ТТБЗ-ийн ДНБ бүгд байвал
    _fsc = [abs(_b27l["balance_official_bn"]) / 10 / g_ for g_ in _b27l["gdp_fsc_2027"]]   # тэрбум ₮ ÷ их наяд ₮ → % (÷1000 ×100 = ÷10)
    recs.append(f"2027 оны алдагдал Засгийн газрын тооцоогоор ДНБ-ий {abs(_b27l['bal_gdp_official']):.1f}% — хуулийн хязгаарт ({RU.get('deficit_gdp_max', 2):.1f}%) тулсан; ДНБ Төсвийн тогтвортой байдлын зөвлөлийн таамгаар ({_b27l['gdp_fsc_2027'][0]}–{_b27l['gdp_fsc_2027'][1]} их наяд ₮) гарвал {min(_fsc):.2f}–{max(_fsc):.2f}% болж хязгаараас хэтэрнэ." + (f" Сайтын ДНБ ({apr['gdp'] / 1e6:.1f} их наяд ₮)-ээр {abs(apr['bal_gdp']):.1f}% — хязгаараас ≈{abs(apr['balance']) / 1e6 - RU.get('deficit_gdp_max', 2) / 100 * apr['gdp'] / 1e6:.2f} их наяд ₮-аар давж болзошгүй ⚠." if apr and apr.get('year') == '2027' and apr.get('gdp') and apr.get('bal_gdp') is not None else ""))   # R25: 1 мөр дүгнэлт; R35-1: сайтын ДНБ-ий хувь, давалт (их наяд ₮ = |тэнцэл| − 2% × ДНБ)
OUT_STATE["checks"], OUT_STATE["recs"] = checks, recs
# P2-4: 2027 оны KPI-ийн тоог нэг эх үүсвэрээс (budget_law.json + сайтын ДНБ-ий тооцоо) гаргана — budget2027.json-ийн текст үүнтэй таарах ёстой
if apr and est.get("expenditure"):
    OUT_STATE["b27"] = {"year": apr["year"], "exp_trn": round(apr["expenditure"] / 1e6, 3), "rev_trn": round(apr["revenue"] / 1e6, 3),   # их наяд ₮
                        "bal_trn": round(apr["balance"] / 1e6, 2), "gdp_trn": round(apr["gdp"] / 1e6, 1) if apr.get("gdp") else None,   # тэнцэл, ДНБ (тооцоо)
                        "rev_gdp": round(100 * apr["revenue"] / apr["gdp"], 1) if apr.get("gdp") else None,            # орлого / ДНБ, %
                        "bal_gdp": apr.get("bal_gdp"), "exp_gdp": apr.get("exp_gdp"),                                  # тэнцэл, зарлага / ДНБ, %
                        "exp_vs_est": round((apr["expenditure"] / est["expenditure"] - 1) * 100, 1),                   # 2026 оны тооцоолсон гүйцэтгэлээс өсөлт, %
                        "base": f"{est['year']} оны тооцоолсон гүйцэтгэл ({est['expenditure'] / 1e6:.1f} их наяд ₮)",   # өсөлтийн суурь
                        "debt_trn": round(apr["gov_debt"] / 1e6, 1) if apr.get("gov_debt") else None,                 # 2027 оны эцсийн өр (тооцоо), их наяд
                        "debt_gdp": apr.get("debt_gdp")}
# Засвар (2026-12): «Other income» нь аль хэдийн цалингаас бусад хэсэг тул цалинг дахин хасдаг байсныг устгав
# (өмнө нь −2.3 их наяд болж картын зарлага 27.4 гэж буруу гарч байсан; зөв нийлбэр = 31.33 их наяд)

# ---------- 14б. «Монгол Улс = нэг өрх»: орлого хаанаас, зарлага юунд (он бүрээр) ----------
def _yr(name):
    """1 хэмжээст жилийн хүснэгтийг {ангилал: {он: утга}} болгоно."""
    d_ = load_ex(name)
    if not d_:
        return {}
    T_ = [str(x)[:4] for x in d_["times"]]
    return {s_["k"][0]: dict(zip(T_, s_["v"])) for s_ in d_["series"]}
_R, _E, _F = _yr("budget_rev_year"), _yr("budget_exp_year"), _yr("budget_func")
REV_CATS = [("Value added tax", "НӨАТ"), ("Corporate income tax", "Аж ахуйн нэгжийн орлогын татвар"), ("Social security contributions", "Нийгмийн даатгалын шимтгэл"),
            ("Other taxes", "Роялти ба бусад татвар"), ("Personal income tax", "Хувь хүний орлогын татвар (ХХОАТ)"), ("Non-tax revenue", "Татварын бус орлого (ногдол ашиг, төлбөр)"),
            ("Taxes on foreign trade", "Гаалийн татвар"), ("Excise taxes", "Онцгой албан татвар (архи, тамхи, шатахуун)"), ("Property taxes", "Өмчийн татвар (газар, үл хөдлөх, машин)"),
            ("Grants and transfers", "Гадаадын тусламж"), ("CAPITAL REVENUE", "Хөрөнгийн орлого")]
ECON_CATS = [("Wages and salaries", "Төрийн албан хаагчдын цалин"), ("Other income", "Бараа, үйлчилгээ (түлш, эм, хоол, засвар)"),
             ("Subsidies and transfers", "Тэтгэвэр, тэтгэмж, татаас"), ("Interest payments", "Өрийн хүү"), ("Capital expenditure", "Хөрөнгө оруулалт (зам, барилга)"),
             ("Other lending minus repayments", "Зээл олголт (цэвэр)")]
FUNC_CATS = [("Social security contributions", "Нийгмийн даатгал (тэтгэвэр, тэтгэмж)"), ("Capital expenditure", "Хөрөнгө оруулалт (зам, сургууль, эмнэлэг барих)"),
             ("Education activities", "Боловсрол"), ("Social welfare contributions", "Нийгмийн халамж (хүүхдийн мөнгө г.м.)"), ("Current expenditure", "Төрийн байгууллагуудын урсгал зардал"),
             ("Domestic and foreign transfers of government", "Засгийн газрын шилжүүлэг"), ("Debt service", "Өрийн үйлчилгээ (хүү)"), ("Subsidy", "Татаас"),
             ("Urban and public service and utility", "Хот, нийтийн аж ахуй"), ("Other transfers", "Бусад шилжүүлэг"), ("Health activities", "Эрүүл мэнд (төсвөөс)"),
             ("Local development fund", "Орон нутгийн хөгжлийн сан"), ("Food, agriculture, industry and trade", "ХАА, үйлдвэр, худалдаа"),
             ("Environmental protection activities", "Байгаль орчин"), ("Defence and compulsory social security", "Батлан хамгаалах"),
             ("Culture activities", "Соёл"), ("Sports activities", "Спорт")]
_P = ex_series(load_ex("pop_aimag"), Region="Total") if load_ex("pop_aimag") else None
_popy = {str(k)[:4]: float(v) for k, v in _P.items()} if _P is not None and len(_P) else {}
_HH = load_ex("households")
_hhy = {}
if _HH:
    for s_ in _HH["series"]:
        if any(str(x).strip() in ("Total", "Бүгд") for x in s_["k"]) and all(str(x).strip() in ("Total", "Бүгд") for x in s_["k"]):
            _hhy = {str(t_)[:4]: v_ for t_, v_ in zip(_HH["times"], s_["v"]) if v_}
def _cats(src, cats, y, total, other_lab):
    """Ангилал бүрийн дүн + «бусад» үлдэгдэл (нийлбэр = нийт)."""
    out_ = [{"k": lab, "v": src.get(nm, {}).get(y)} for nm, lab in cats if src.get(nm, {}).get(y)]
    if total:
        rest = total - sum(x["v"] for x in out_)
        if abs(rest) > total * 0.003:
            out_.append({"k": other_lab, "v": rest})
    return out_
FUND_MN = [("Future heritage fund", "Ирээдүйн өв"), ("Stabilization fund", "Тогтворжуулалтын"), ("Accumulation fund", "Хуримтлалын")]   # R30-9: сангийн монгол нэр
def _rev_other_split(y, rt, eq):
    """R30-9: орлогын «Бусад» үлдэгдлийг сан тус бүр + тусгай зориулалтын орлого + задлаагүй хэсэг болгож задална (сая ₮)."""
    rest = rt - sum(_R.get(nm, {}).get(y) or 0 for nm, _ in REV_CATS)    # ангиллаас үлдсэн «Бусад»
    fd = {lab: _R.get(nm, {}).get(y) for nm, lab in FUND_MN if _R.get(nm, {}).get(y)}   # тухайн онд байгаа сангууд
    sp = _R.get("Income of special purposes", {}).get(y)                  # тусгай зориулалтын орлого (ҮСХ)
    return {"other": round(rest, 1), "funds": {k: round(v, 1) for k, v in fd.items()}, "special": round(sp, 1) if sp else None,
            "unexplained": round(rest - sum(fd.values()) - (sp or 0), 1)}   # задлаагүй үлдэгдэл (татварын буцаан олголт г.м. ⚠)
def _rev_other_lab(y, rt, eq):
    """R30-9: «Бусад»-ын шошго — сан руу хадгалсан мөнгө байвал үүнийг нэрлэнэ."""
    sp_ = _rev_other_split(y, rt, eq)                                      # задаргаа
    if sp_["funds"] and abs(sp_["unexplained"]) < 0.01 * abs(sp_["other"] or 1):   # бараг бүгд сан + тусгай зориулалт бол
        return "Сан руу хадгалсан (" + ", ".join(sp_["funds"]) + " — зарцуулахгүй) ба тусгай зориулалтын орлого"
    if sp_["funds"]:                                                       # сан байгаа ч задлаагүй хэсэг их бол
        return "Бусад: сан руу хадгалсан (зарцуулахгүй), тусгай зориулалтын орлого ба задлаагүй хэсэг"
    return "Бусад (задлаагүй)"                                             # сан байхгүй он
HHY = []
for y in sorted(set(_R.get("Total revenue and grants", {})) | set(_E.get("Total expenditure and net lending", {}))):
    if int(y) < 2008:
        continue
    rt, et = _R.get("Total revenue and grants", {}).get(y), _E.get("Total expenditure and net lending", {}).get(y)
    if not rt or not et:
        continue
    ft = _F.get("TOTAL EXPENDITURE AND NET LENDING", {}).get(y)
    eq = _R.get("Total equilibrated revenue and grants", {}).get(y)
    rec = {"year": y, "rev": rt, "rev_eq": eq, "exp": et,
           "funds": (rt - eq) if eq else None,                    # Ирээдүйн өв, Тогтворжуулалтын, Хуримтлалын сан руу хадгалсан (зарцуулахгүй)
           "rev_c": _cats(_R, REV_CATS, y, rt, _rev_other_lab(y, rt, eq)),   # R30-9: «Бусад»-ын нэрийг тухайн оны бүрэлдэхүүнээр
           "rev_other_split": _rev_other_split(y, rt, eq),        # R30-9: «Бусад»-ын задаргаа (сан тус бүр, тусгай зориулалтын орлого, үлдэгдэл), сая ₮
           "econ_c": _cats(_E, ECON_CATS, y, et, "Бусад"),
           "func_c": _cats(_F, FUNC_CATS, y, ft, "Бусад (гадаад харилцаа, хууль, хөдөлмөр г.м.)") if ft else [],
           "pop": _popy.get(y), "pop_def": "жилийн дундаж нийт хүн ам (ҮСХ)", "hh": _hhy.get(y)}   # R13-5: хүн амын тодорхойлолт
    HHY.append(rec)
OUT_STATE["hh"] = HHY
print("14б. Өрхийн төсөв:", len(HHY), "жил", HHY[-1]["year"] if HHY else "")
OUT["state"] = OUT_STATE
# ---------- 15. Хүн ам зүй: хэдэн иргэн, хаана, хэрхэн өөрчлөгдөж байна ----------
def _tab(name):
    """Хүснэгтийг {(хэмжээсүүд): {хугацаа: утга}} болгоно."""
    d_ = load_ex(name)
    if not d_:
        return {}, []
    return {tuple(s_["k"]): dict(zip([str(x) for x in d_["times"]], s_["v"])) for s_ in d_["series"]}, [str(x) for x in d_["times"]]
def _last(m, key):
    """Тухайн цувааны сүүлийн утга ба хугацаа."""
    v_ = m.get(key) or {}
    ks = [k_ for k_ in v_ if v_[k_] is not None]
    return (v_[ks[-1]], ks[-1]) if ks else (None, None)
PL, _ = _tab("pop_location"); HHd, _ = _tab("households"); BR, _ = _tab("births_aimag"); DT, _ = _tab("deaths_aimag")
MG, _ = _tab("migration"); LEx, _ = _tab("life_exp"); DP, _ = _tab("dependency"); LB, _ = _tab("labour_main"); UA, _ = _tab("unemp_aimag")
AS, _ = _tab("pop_age_sex"); PJ, _ = _tab("pop_projection"); HI, _ = _tab("hh_income"); HX, _ = _tab("hh_expend"); MS, _ = _tab("min_subsist")
DN, _ = _tab("density"); PU, _ = _tab("pop_urban_sex")
DEMO = {}
if PL:
    pop, py = _last(PL, ("Total", "Total"))
    urb, _y = _last(PL, ("Urban", "Total"))
    fem, _y = _last(PU, ("Female",)); mal, _y = _last(PU, ("Male",))
    b_, by = _last(BR, ("Total",)); d_, _y = _last(DT, ("Total",))
    DEMO = {"year": py, "pop": pop, "pop_def": "оны эцсийн хүн ам (ҮСХ)",   # R13-5: DEMO.pop = оны эцсийнх (pop_location)
            "pop_base_label": f"{py} оны эцсийн хүн ам (ҮСХ) — {pop / 1e6:.2f} сая" if pop else None,   # 3.57 ↔ 3.59: нэг хүнд ногдохыг аль оны хүн амаар бодсоныг бичих шошго
            "urban_pct": round(100 * urb / pop, 1) if urb and pop else None,
            "ub": _last(PL, ("Total", "Ulaanbaatar"))[0], "female": fem, "male": mal,
            "households": _last(HHd, ("Total",))[0], "births": b_, "deaths": d_, "births_year": by,
            "life": _last(LEx, ("Total", "Total"))[0], "life_f": _last(LEx, ("Female", "Total"))[0], "life_m": _last(LEx, ("Male", "Total"))[0],
            "dep": _last(DP, ("Total", "Total"))[0], "dep_child": _last(DP, ("Child", "Total"))[0], "dep_old": _last(DP, ("Elders", "Total"))[0],
            "employed": _last(LB, ("Employed", "Total"))[0], "unemployed": _last(LB, ("Unemployed", "Total"))[0],
            "unemp": _last(LB, ("Unemployment rate,%", "Total")), "lfpr": _last(LB, ("Labour force participation rate,%", "Total"))[0],
            "density": _last(DN, ("Total",))[0]}
    # Хүн амын түүх (1990 оноос) ба төсөөлөл (2050 хүртэл)
    DEMO["hist"] = [[y, v] for y, v in (PL.get(("Total", "Total")) or {}).items() if v and int(y) >= 1990]
    DEMO["urban_hist"] = [[y, v] for y, v in (PL.get(("Urban", "Total")) or {}).items() if v and int(y) >= 1990]
    DEMO["proj"] = [[y, v] for y, v in (PJ.get(("Total", "Total")) or {}).items() if v]
    DEMO["births_hist"] = [[y, v] for y, v in (BR.get(("Total",)) or {}).items() if v and int(y) >= 1990]
    # Насны пирамид: сүүлийн жил, 5 насны бүлэг × хүйс
    ay = max((y for v in AS.values() for y in v if v[y]), default=None)
    def _ak(a):
        m_ = re.match(r"(\d+)", a)
        return int(m_.group(1)) if m_ else 999
    ages = sorted({k[1] for k in AS if k[1] != "Total"}, key=_ak)
    DEMO["pyr"] = {"year": ay, "rows": [[a, (AS.get(("Male", a)) or {}).get(ay), (AS.get(("Female", a)) or {}).get(ay)] for a in ages]}
    # R9-4: хараат байдлыг пирамидтай ИЖИЛ он, ижил насны бүтцээс бодно (ҮСХ-ны бэлэн хүснэгт 59.3 ≠ пирамид 57.0 байсан)
    _pg = lambda grp: sum((m or 0) + (f or 0) for a, m, f in DEMO["pyr"]["rows"] if a in grp)   # насны бүлгүүдийн нийлбэр (эр + эм)
    _kid, _old = _pg({"0-4", "5-9", "10-14"}), _pg({"65-69", "70+"})                # 0–14 ба 65+ нас
    _wa = _pg({r[0] for r in DEMO["pyr"]["rows"]}) - _kid - _old                    # 15–64 нас (ажиллах нас)
    DEMO["dep_nso"] = {"dep": DEMO["dep"], "child": DEMO["dep_child"], "old": DEMO["dep_old"],   # ҮСХ-ны бэлэн хүснэгтийн утгыг лавлахад хадгална
                       "year": _last(DP, ("Total", "Total"))[1],                    # тэр хүснэгтийн он
                       "note": "ҮСХ-ны «хараат байдлын харьцаа» хүснэгт (DT_NSO_0300_035V1) — хүн амын суурь нь пирамидаас өөр тул тоо зөрнө; сайтад пирамидаас бодсоныг харуулна."}
    if _wa:                                                                          # ажиллах насны хүн ам байвал
        DEMO["dep_child"] = round(100 * _kid / _wa, 1)                               # хүүхэд ÷ ажиллах нас × 100
        DEMO["dep_old"] = round(100 * _old / _wa, 1)                                 # ахмад ÷ ажиллах нас × 100
        DEMO["dep"] = round(DEMO["dep_child"] + DEMO["dep_old"], 1)                  # нийлбэр = харагдах хоёр хэсгийн нийлбэр (яг таарна)
        DEMO["dep_year"] = ay                                                        # пирамидын он
        DEMO["dep_src"] = {"kids": _kid, "old": _old, "wa": _wa,                     # «хаанаас бодсон» задаргаа
                           "formula": f"(0–14 нас {_kid:,.0f} + 65+ нас {_old:,.0f}) ÷ 15–64 нас {_wa:,.0f} × 100 (ҮСХ, насны бүтэц, {ay} он)"}
    # Өрхийн дундаж орлого, зарлага (ҮСХ, өрхийн нийгэм эдийн засгийн судалгаа)
    hy = max((y for v in HI.values() for y in v if v[y]), default=None)
    DEMO["hh_budget"] = {"year": hy,
        "inc": {k[1]: (HI.get(k) or {}).get(hy) for k in HI if k[0] == "National average"},
        "exp": {k[1]: (HX.get(k) or {}).get(hy) for k in HX if k[0] == "National average"},
        "inc_reg": {k[0]: (HI.get(k) or {}).get(hy) for k in HI if k[1] == "Total income"},
        "exp_reg": {k[0]: (HX.get(k) or {}).get(hy) for k in HX if k[1] == "Total expenditure"}}
    msy = max((y for v in MS.values() for y in v if v[y]), default=None)
    DEMO["min_subsist"] = {"year": msy, "v": {k[0]: (MS.get(k) or {}).get(msy) for k in MS}}
    # Аймаг бүрийн нэмэлт үзүүлэлт → «Хүн ам, цалин» табын хүснэгтэд
    for r_ in OUT.get("regions", []):
        g_ = r_["region"]
        p_ = _last(PL, ("Total", g_))[0]; u_ = _last(PL, ("Urban", g_))[0]
        im, om = _last(MG, ("In-migration", g_))[0], _last(MG, ("Out-migration", g_))[0]
        r_.update({"hh": _last(HHd, (g_,))[0], "urban_pct": round(100 * u_ / p_, 1) if u_ and p_ else None,
                   "births": _last(BR, (g_,))[0], "deaths": _last(DT, (g_,))[0], "net_mig": (im - om) if im is not None and om is not None else None,
                   "life": _last(LEx, ("Total", g_))[0], "unemp": _last(UA, (g_, "Total", "Total"))[0], "dens": _last(DN, (g_,))[0],
                   "dep": _last(DP, ("Total", g_))[0]})
    # Энгийн дүгнэлт
    ins = []
    if DEMO.get("ub") and pop:
        ins.append(f"Улаанбаатарт нийт хүн амын {100 * DEMO['ub'] / pop:.0f}% амьдарч байна — нутаг дэвсгэрийн 0.3% дээр.")
    mig = [(r_["region"], r_["net_mig"]) for r_ in OUT.get("regions", []) if r_.get("net_mig") is not None and r_["region"] in AIM_MN]
    if mig:
        win = sorted(mig, key=lambda x: -x[1])[:2]; lose = sorted(mig, key=lambda x: x[1])[:3]
        ins.append("Хамгийн их хүн татаж байгаа: " + ", ".join(f"{AIM_MN.get(a, a)} (+{v:,.0f})" for a, v in win if v > 0) +
                   ". Хамгийн их хүн алдаж байгаа: " + ", ".join(f"{AIM_MN.get(a, a)} ({v:,.0f})" for a, v in lose if v < 0) + " (шилжилт, сүүлийн жил).")
    bh = DEMO["births_hist"]
    if len(bh) > 8:
        mx = max(bh, key=lambda x: x[1])
        ins.append(f"Төрөлт {mx[0]} онд {mx[1]:,.0f} байсан бол {bh[-1][0]} онд {bh[-1][1]:,.0f} ({100 * (bh[-1][1] / mx[1] - 1):+.0f}%) — ирээдүйд сургууль, цэцэрлэгийн ачаалал, ажиллах хүчинд нөлөөлнө.")
    if DEMO.get("dep"):
        # R9-4: пирамидын он, 1 оронтой тоо → хүүхэд + ахмад = нийт яг таарна
        _dy = f" ({DEMO['dep_year']} он, насны пирамидаас)" if DEMO.get("dep_year") else f" (ҮСХ-ны хүснэгт, {DEMO.get('dep_nso', {}).get('year')} он)"   # аль он, аль эх үүсвэр
        ins.append(f"Хараат байдлын харьцаа {DEMO['dep']:.1f}{_dy}: хөдөлмөрийн насны (15–64) 100 хүнд {DEMO['dep']:.1f} хүүхэд, ахмад ногдож байна (хүүхэд {DEMO['dep_child'] or 0:.1f} + ахмад {DEMO['dep_old'] or 0:.1f}). Ахмадын хэсэг өсөхөд тэтгэврийн зардал өснө.")
    hb = DEMO["hh_budget"]
    if hb["inc"].get("Total income") and hb["exp"].get("Total expenditure"):
        _gap = hb['inc']['Total income'] - hb['exp']['Total expenditure']   # R30-6: сарын зөрүү = орлого − зарлага (₮)
        ins.append(f"Дундаж өрх {hb['year']} онд сард {hb['inc']['Total income']:,.0f}₮ олж, {hb['exp']['Total expenditure']:,.0f}₮ зарцуулсан — "
                   + (f"сард {-_gap:,.0f}₮ дутагдалтай (жилд {-_gap * 12:,.0f}₮). ⚠ Дутууг зээл, хадгаламжаар нөхсөн эсэхийг Өрхийн нийгэм, эдийн засгийн судалгааны (ӨНЭЗС) энэ хүснэгт тайлбарлахгүй." if _gap < 0
                      else f"сард {_gap:,.0f}₮ илүүдэлтэй."))   # R30-6: «бага» гэхийн оронд тодорхой дүн
    DEMO["insights"] = ins
    # ── Ирээдүйн хүн ам зүй: төрөлтийн хувилбар → ажиллах насны хүн ам (тооцоолсон, дүгнэлт биш) ──
    PJA = {k[1]: v for k, v in PJ.items() if k[0] == "Total"}                       # ҮСХ төсөөлөл: нас → {он: хүн}
    def _band(lo, hi, y):                                                            # тухайн насны бүлгийн нийлбэр
        return sum((v.get(str(y)) or 0) for a, v in PJA.items() if re.fullmatch(r"\d+", a) and lo <= int(a) <= hi)
    BH = {int(y): v for y, v in (BR.get(("Total",)) or {}).items() if v}            # бодит төрөлт
    P0 = {int(y): v for y, v in (PJA.get("0") or {}).items() if v}                   # төсөөлсөн 0 настай ≈ төрөлт
    if P0 and BH:
        by0 = max(BH)                                                                # сүүлийн бодит он
        def _sc(kind):                                                               # төрөлтийн хувилбар
            s_ = {c: BH[c] for c in BH if c >= 2021}
            for c in range(by0 + 1, 2051):
                s_[c] = s_[c - 1] if kind == "flat" else (s_[c - 1] * 0.95 if c <= 2030 else s_[c - 1])   # −5%/жил 2030 хүртэл, дараа нь тогтвортой
            return s_
        SC = {"proj": {c: P0[c] for c in P0}, "flat": _sc("flat"), "down": _sc("down")}
        def _wa(kind, y):                                                            # 15–64 нас: ҮСХ − (төсөөлсөн − хувилбарын) төрөлтийн зөрүү (15 жилийн дараа)
            base = _band(15, 64, y)
            if kind == "proj": return base
            return base - sum(P0[c] - SC[kind][c] for c in range(2021, y - 14) if c in P0 and c in SC[kind])
        yrs = list(range(2025, 2051))
        WA = {k: [round(_wa(k, y)) for y in yrs] for k in SC}
        pk = {k: yrs[max(range(len(yrs)), key=lambda i: WA[k][i])] for k in WA}     # оргил он
        DEMO["outlook"] = {
            "years": yrs, "wa": WA, "peak": pk,
            "births_hist": [[c, BH[c]] for c in sorted(BH) if c >= 1990],
            "births": {k: [[c, round(v)] for c, v in sorted(SC[k].items()) if c >= by0] for k in SC},
            "gap": {"year": by0, "actual": BH[by0], "proj": P0.get(by0), "pct": round(100 * (BH[by0] / P0[by0] - 1), 1) if P0.get(by0) else None},
            "kids": {y: round(_band(0, 14, y)) for y in (2025, 2035, 2050)}, "old": {y: round(_band(65, 120, y)) for y in (2025, 2035, 2050)},
            "note": "Хувилбар: «Одоогийн түвшинд тогтворжвол» = төрөлт сүүлийн жилийн түвшинд үлдэнэ; «Бууралт 2030 хүртэл үргэлжилбэл» = 2030 хүртэл жилд −5%, дараа нь тогтвортой. Шилжилт хөдөлгөөн, нас баралтыг ҮСХ-ны төсөөллөөр авав. Тооцоолсон хувилбар — таамаг биш."}
        if P0.get(by0):                                                              # R41-7: 2050 оны графикийн дэргэд харуулах «бодит төрөлт ↔ ҮСХ төсөөлөл» зөрүү
            DEMO["outlook"]["births_vs_proj"] = {                                    # R41-7: UX-д бэлэн нэг объект (gap-тай ижил тоо, тодорхой нэртэй)
                "year": by0,                                                         # R41-7: сүүлийн бодит төрөлтийн он
                "births_actual": round(BH[by0]),                                     # R41-7: ҮСХ-ны бүртгэлийн төрөлт (births_aimag, Total)
                "births_proj": round(P0[by0]),                                       # R41-7: ҮСХ-ны төсөөллийн тухайн оны 0 настай хүүхэд (pop_projection)
                "diff": round(BH[by0] - P0[by0]),                                    # R41-7: бодит − төсөөлөл (− = төсөөллөөс цөөн)
                "births_vs_proj_pct": round(100 * (BH[by0] / P0[by0] - 1), 1),       # R41-7: бодит ÷ төсөөлөл − 1, %
                "formula": f"{round(BH[by0]):,} ÷ {round(P0[by0]):,} − 1 = {100 * (BH[by0] / P0[by0] - 1):+.1f}%",   # R41-7: дэлгэцэнд шууд бичих томьёо
                "note": "Төсөөллийн «0 настай хүүхэд» нь төрөлттэй ойролцоо (нялхсын эндэгдэл, шилжилтийг хасаагүй) ⚠. "   # R41-7: тодорхойлолтын анхааруулга
                        "Нийт хүн амын 2050 оны тоо (ҮСХ-ны албан төсөөлөл) энэ өндөр төрөлтийн таамаглал дээр суурилсан; нийт хүн амын хувилбарыг тооцоогүй.",   # R41-7: зохиомол тоо нэмэхгүй — зөвхөн тайлбар
                "src": "ҮСХ — 1212.mn: төрөлтийн бүртгэл (births_aimag), хүн амын төсөөлөл 2020–2050 (pop_projection)"}   # R41-7: эх сурвалж
# QA: «Ахмад 2025 → 2050» хавтан ҮСХ-ны ТӨСӨӨЛЛИЙН 2025 оныг (≈180 мянга) харуулж, пирамид БОДИТ 2025 оныг (≈205 мянга) харуулдаг тул
#     хоёр өөр тоо гарч байсан. Бодит утгыг хажууд нь өгнө — дэлгэц «төсөөллийн суурь X (бодит Y)» гэж бичих боломжтой.
try:
    _pr = DEMO.get("pyr", {}).get("rows") or []                                    # [насны бүлэг, эр, эм]
    _sum = lambda grp: round(sum((m or 0) + (f or 0) for a, m, f in _pr if a in grp))   # бүлгүүдийн нийлбэр
    if _pr and "outlook" in DEMO:
        DEMO["outlook"]["actual"] = {"year": DEMO["pyr"].get("year"),               # бодит (ҮСХ-ны насны бүтэц) он
                                      "kids": _sum({"0-4", "5-9", "10-14"}),        # 0–14 нас
                                      "old": _sum({"65-69", "70+"}),                # 65+ нас
                                      "wa": _sum({a for a, _, _ in _pr} - {"0-4", "5-9", "10-14", "65-69", "70+"}),   # 15–64 нас
                                      "note": "kids/old/wa[2025] нь ҮСХ-ны хүн амын төсөөллийн суурь он; actual нь ҮСХ-ны бодит насны бүтэц (пирамид). Хоёр өөр эх хүснэгт."}
        _o = DEMO["outlook"]; _a = _o["actual"]                                    # 16е: төсөөллийн суурь ↔ бодит харьцуулалт
        _o["basis"] = "ҮСХ-ны хүн амын төсөөлөл (pop_projection); 2025 он = төсөөллийн суурь, бодит тооллого биш"   # kids/old/wa талбарын эх
        _o["old_label"] = f"Ахмад (65+): ҮСХ-ны төсөөллийн суурь 2025 → 2050 ({_o['old'][2025]:,} → {_o['old'][2050]:,}); бодит {_a['year']} он (насны пирамид) {_a['old']:,}"   # дэлгэцийн шошго: төсөөлөл ба бодит тусдаа
        _o["kids_label"] = f"Хүүхэд (0–14): ҮСХ-ны төсөөллийн суурь 2025 → 2050 ({_o['kids'][2025]:,} → {_o['kids'][2050]:,}); бодит {_a['year']} он (насны пирамид) {_a['kids']:,}"   # хүүхдийн шошго мөн адил
        _o["proj_vs_actual_pct"] = {k: round(100 * (_o[k][2025] / _a[k] - 1), 1) for k in ("kids", "old") if _a.get(k)}   # төсөөллийн суурь бодитоос хэдэн % зөрөх (− = бага)
except Exception as _e:
    print("demo.outlook.actual алгасав:", _e)
OUT["demo"] = DEMO
# ── 16. Нийгмийн халамж, хүүхдийн мөнгө, ажилгүйдэл (ҮСХ) ──
CB, _ = _tab("child_benefit_aimag"); WP, _ = _tab("welfare_pension_aimag"); WN, _ = _tab("welfare_persons"); WA_, _ = _tab("welfare_amount")
UB_, _ = _tab("unemp_benefit_aimag"); UE, _ = _tab("unemployed_aimag"); BM, _ = _tab("births_month"); PN, _ = _tab("pensioners_aimag")
SOC = {}
def _ser(m, k):                                                                     # {он: утга} → [[он, утга]] эрэмбэтэй
    return [[y, v] for y, v in sorted((m.get(k) or {}).items()) if v is not None]
def _aim(m, key_fn, y):                                                             # аймаг бүрийн утга + 1000 хүнд ногдох
    out = []
    for g_ in AIM_MN:
        v_ = (m.get(key_fn(g_)) or {}).get(y)
        p_ = (PL.get(("Total", g_)) or {}).get(y) or _last(PL, ("Total", g_))[0]
        if v_ is not None: out.append([AIM_MN[g_], v_, round(1000 * v_ / p_, 1) if p_ else None])
    return sorted(out, key=lambda r: -(r[2] or 0))
if CB:
    cy = _last(CB, ("Total",))[1]
    amt_c = (WA_.get(("Cash benefits for children aged below 18",)) or {}).get(cy)  # сая ₮
    n_c = _last(CB, ("Total",))[0]
    SOC["child"] = {"year": cy, "n": n_c, "amt_mn": amt_c, "per_month": round(amt_c * 1e6 / n_c / 12) if amt_c and n_c else None,
                    "hist": _ser(CB, ("Total",)), "amt_hist": _ser(WA_, ("Cash benefits for children aged below 18",)),
                    "aimag": _aim(CB, lambda g: (g,), cy)}
    try:   # R30-7: хүүхдийн мөнгө авагчийн тоог 0–17 насны хүн амтай харьцуулах (тодорхойлолт, эх сурвалж)
        _pr = {a: (m or 0) + (f or 0) for a, m, f in (DEMO.get("pyr", {}).get("rows") or [])}   # бодит пирамид: насны бүлэг → хүн
        _pj = lambda a: (PJA.get(a) or {}).get(str(DEMO.get("pyr", {}).get("year")))            # ҮСХ төсөөллийн нэг насны тоо (пирамидын он)
        _sh = (sum(_pj(str(a)) or 0 for a in (15, 16, 17)) / _pj("15-19")) if _pj("15-19") else None   # 15–19 дотор 15–17 насны эзлэх хувь (төсөөллөөс)
        _k17 = round(sum(_pr.get(g, 0) for g in ("0-4", "5-9", "10-14")) + _sh * _pr.get("15-19", 0)) if _sh and _pr else None   # 0–17 ≈ 0–14 + 15–19 × хувь
        SOC["child"]["pop_0_17_est"] = {"year": DEMO.get("pyr", {}).get("year"), "n": _k17,          # ойролцоо 0–17 насны хүн ам
                                        "share_15_17": round(_sh, 3) if _sh else None,                   # 15–19 бүлэг дэх 15–17 насны хувь
                                        "diff": n_c - _k17 if _k17 else None}                            # авагч − 0–17 насны хүн ам
        SOC["child"]["def_note"] = (f"Тодорхойлолт: ҮСХ-ны «Нийгмийн халамжийн сангаас хүүхдийн мөнгө авсан хүүхдийн тоо» (аймаг, нийслэлээр, жилээр); "   # R41-10: ҮСХ-ны хүснэгтийн дотоод кодыг иргэнд харуулахгүй
                                    f"мөнгөн дүн нь ҮСХ-ны «18 хүртэлх насны хүүхдийн мөнгө» ангилал — өөрөөр хэлбэл 0–17 нас. "
                                    + (f"{SOC['child']['pop_0_17_est']['year']} оны 0–17 насны хүн ам ≈{_k17:,} (насны пирамидын 0–14 + 15–19 бүлгийн {_sh:.1%}, хувийг ҮСХ-ны төсөөллийн нэг насны тооноос; ойролцоо) — авагч {n_c:,.0f} нь {abs(n_c - _k17):,.0f}-аар {'их' if n_c > _k17 else 'бага'}. " if _k17 else "")
                                    + "⚠ ҮСХ-ны хүснэгт тоог оны эцсийн үлдэгдэл үү, жилийн турш хамрагдсан (дунд нь төрсөн, 18 хүрсэн хүүхэд орсон) нийлбэр үү гэдгийг заагаагүй — ҮСХ-ны хүснэгтээс тогтоох боломжгүй; ҮСХ-ны аргачлалаар батлах.")   # тайлбар: эх, нас, ⚠ үлдсэн асуулт
    except Exception as _e:
        print("soc.child.def_note алгасав:", _e)                                    # алдаа гарвал тайлбаргүй үргэлжилнэ
if WA_:
    wy = _last(WA_, ("Total",))[1]
    T_ = {"Cash benefits for children aged below 18": "Хүүхдийн мөнгө", "Social welfare pensions": "Халамжийн тэтгэвэр (ахмад, хөгжлийн бэрхшээлтэй, өнчин)",
          "Nursing allowances": "Асаргааны тэтгэмж", "Mother, mother or father-headed households with many children": "Олон хүүхэдтэй эх, өрх толгойлсон эцэг/эх",
          "Emergency and livelihood support cash allowances": "Яаралтай болон амьжиргааны дэмжлэг",
          "Allowance for mothers who have the order of Glorious Mother": "Алдарт эхийн одонтой эхчүүд", "Assistances and allowances for the elders": "Ахмад настанд үзүүлэх тусламж",
          "Old age allowance": "Насны хишиг", "Assistances and allowances for persons with disability": "Хөгжлийн бэрхшээлтэй хүнд үзүүлэх тусламж",
          "Food support services": "Хүнсний эрхийн бичиг"}   # 0–3 нас, жирэмсний тэтгэмж нь «олон хүүхэдтэй эх» дотор багтдаг тул давхар тоолохгүй
    SOC["welfare"] = {"year": wy, "amt_mn": _last(WA_, ("Total",))[0], "hist": _ser(WA_, ("Total",)),
                      "progs": sorted([[mn, (WA_.get((en,)) or {}).get(wy), (WN.get((en,)) or {}).get(wy)] for en, mn in T_.items() if (WA_.get((en,)) or {}).get(wy)], key=lambda r: -r[1]),
                      "pension_n": _last(WP, ("Total",))[0], "pension_aimag": _aim(WP, lambda g: (g,), _last(WP, ("Total",))[1])}
if UE:
    uy = max(y for v in UE.values() for y, x in v.items() if x is not None)
    AG = ["15-19", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"]
    SOC["unemp"] = {"year": uy, "n": (UE.get(("Total", "Total", "Total")) or {}).get(uy),
                    "hist": _ser(UE, ("Total", "Total", "Total")),
                    "age": [[a, (UE.get(("Total", a, "Total")) or {}).get(uy)] for a in AG],
                    "sex": {"m": (UE.get(("Total", "Total", "Male")) or {}).get(uy), "f": (UE.get(("Total", "Total", "Female")) or {}).get(uy)},
                    "aimag": sorted([[AIM_MN[g], (UE.get((g, "Total", "Total")) or {}).get(uy), _last(UA, (g, "Total", "Total"))[0]] for g in AIM_MN
                                     if (UE.get((g, "Total", "Total")) or {}).get(uy) is not None], key=lambda r: -(r[2] or 0)),
                    "rate": DEMO.get("unemp"), "benefit_n": _last(UB_, ("Total",))[0], "benefit_year": _last(UB_, ("Total",))[1]}
if PN:
    SOC["pension"] = {"n": _last(PN, ("Total",))[0], "year": _last(PN, ("Total",))[1], "hist": _ser(PN, ("Total",))}
if BM:
    bmT = BM.get(("Total",)) or {}
    lm = max(k for k, v in bmT.items() if v is not None)                            # сүүлийн сар (YYYY-MM)
    cy_, mm = lm[:4], lm[5:]
    ytd = lambda y: sum(v for k, v in bmT.items() if v and k[:4] == y and k[5:] <= mm)   # оны эхнээс тухайн сар хүртэл
    a_, b_ = ytd(cy_), ytd(str(int(cy_) - 1))
    full = (BR.get(("Total",)) or {}).get(str(int(cy_) - 1))                        # өмнөх оны бүтэн төрөлт
    py_ = str(int(cy_) - 1)                                                         # өмнөх он
    pm_ = [v for k, v in bmT.items() if k[:4] == py_ and v is not None]             # өмнөх оны сарын утгууд
    pms = sum(pm_) if len(pm_) == 12 else None                                      # 12 сар бүрэн бол сарын цувааны жилийн нийлбэр
    if pms and b_:
        est_, basis_ = round(pms * a_ / b_), "сарын цуваа"                          # нэг цуваагаар: ytd × (өмнөх 12 сар ÷ өмнөх ytd)
    else:
        est_, basis_ = (round(full * a_ / b_) if full and b_ else None), "жилийн тоо (сарын цуваа дутуу)"   # хуучин аргачлал руу буцна
    SOC["births_now"] = {"year": cy_, "month": mm, "ytd": a_, "ytd_prev": b_, "pct": round(100 * (a_ / b_ - 1), 1) if b_ else None,
                         "est_full": est_,                                          # оны эцсийн тооцоолол
                         "est_basis": basis_,                                       # тооцооллын суурь
                         "prev_monthly_sum": pms,                                   # өмнөх оны сарын цувааны 12 сарын нийлбэр
                         "prev_annual": full,                                       # ҮСХ-ны өмнөх оны жилийн албан тоо
                         "annual_gap": (full - pms) if full and pms else None,      # жилийн ба сарын цувааны зөрүү
                         "monthly": [[k, v] for k, v in sorted(bmT.items()) if v is not None and k >= str(int(cy_) - 4)]}
    # R41-3: сарын бүртгэлийн тооцоог ҮСХ-ны жилийн албан тооны түвшинд шилжүүлэх (өнгөрсөн онуудын харьцаагаар)
    _BRt = BR.get(("Total",)) or {}                                                 # ҮСХ-ны жилийн төрөлт (он → тоо)
    _rat = {}                                                                       # он → жилийн албан ÷ 12 сарын нийлбэр
    for y_ in sorted({k[:4] for k in bmT}):                                         # сарын цуваатай он бүр
        mv_ = [v for k, v in bmT.items() if k[:4] == y_ and v is not None]          # тухайн оны сарын утгууд
        if len(mv_) == 12 and _BRt.get(y_):                                         # 12 сар бүрэн, жилийн тоо байгаа үед л
            _rat[y_] = round(_BRt[y_] / sum(mv_), 4)                                # харьцаа
    if est_ and basis_ == "сарын цуваа" and _rat.get(py_):                          # сарын цуваагаар бодсон бол л шилжүүлнэ
        _eo = round(est_ * _rat[py_])                                               # өмнөх оны харьцаагаар үржүүлсэн
        SOC["births_now"].update({
            "est_full_official": _eo,                                               # ҮСХ-ны жилийн тооны түвшинд шилжүүлсэн тооцоо
            "est_full_official_pct": round(100 * (_eo / full - 1), 1) if full else None,   # өмнөх оны албан тоотой харьцуулсан өөрчлөлт, %
            "official_ratio_hist": _rat,                                            # он бүрийн «жилийн албан ÷ сарын нийлбэр»
            "est_official_note": (f"Тооцоолол ⚠: est_full (сарын бүртгэлээр {est_:,}) × {py_} оны «ҮСХ-ны жилийн албан тоо ÷ 12 сарын бүртгэлийн нийлбэр» "
                                  f"({full:,.0f} ÷ {pms:,.0f} = {_rat[py_]}) ≈ {_eo:,}. Өнгөрсөн онуудын харьцаа "
                                  f"{min(_rat.values())}–{max(_rat.values())} ({min(_rat)}–{max(_rat)}) — жил бүр өөр тул {cy_} оны жилийн албан тоо гарахаар солигдоно. "
                                  "Эх: ҮСХ — сар бүрийн төрөлт (births_month) ба жилийн төрөлт (1212.mn).")})
OUT["social"] = SOC
# ── 16б. Төсвийн бүрэн мод (ҮСХ сарын өссөн дүн «Reporting period» + жилийн хүснэгт) — шат бүрийн нийлбэр эцэгтэйгээ яг тэнцэнэ ──
def _ftab(name):
    """«Reporting period» цувааг {ангилал: {YYYY-MM: утга}} болгоно (сая ₮)."""
    d_ = load_ex(name)                                                              # ҮСХ-ны сарын хүснэгт
    if not d_:
        return {}                                                                   # байхгүй бол хоосон
    T_ = [str(x)[:7] for x in d_["times"]]                                         # хугацаа YYYY-MM
    return {s_["k"][1]: dict(zip(T_, s_["v"])) for s_ in d_["series"] if s_["k"][0] == "Reporting period"}   # зөвхөн өссөн дүн
_FM = {"exp": _ftab("budget_exp"), "rev": _ftab("budget_rev")}                    # сарын өссөн дүн
_FA = {"exp": _E, "rev": _R}                                                        # жилийн хүснэгт (14б-д уншсан)
def _fval(kind, m, a, per):
    """Нэг ангиллын дүн (тэрбум ₮): 12-р сар бол жилийн хүснэгтийг түрүүлж, үгүй бол сарын өссөн дүн."""
    y_, mm_ = per[:4], per[5:7]                                                     # он, сар
    if mm_ == "12" and a and _FA[kind].get(a, {}).get(y_) is not None:
        return _FA[kind][a][y_] / 1000                                              # жилийн гүйцэтгэл
    v_ = _FM[kind].get(m, {}).get(per) if m else None                               # сарын өссөн дүн
    return v_ / 1000 if v_ is not None else None                                    # сая → тэрбум
_EXK = {}                                                                           # судлаачийн цувааны нэрсийн сан (exp/rev)
def _fnode(kind, sp, per, pper, depth=0):
    """Тодорхойлолтоос (m, a, нэр, тайлбар, хүүхдүүд) зангилаа үүсгэнэ; дутуу хэсгийг «Бусад»-аар нөхнө."""
    m, a, lab, note, kids = (list(sp) + [None, None])[:5]                          # талбаруудыг задлана
    cs = [x for x in (_fnode(kind, k_, per, pper, depth + 1) for k_ in (kids or [])) if x and abs(x["v"]) >= 0.0005]   # утгатай хүүхдүүд
    v = _fval(kind, m, a, per) if (m or a) else None                                # өөрийн дүн
    pv = _fval(kind, m, a, pper) if (m or a) and pper else None                    # өмнөх оны ижил үеийн дүн
    if v is None and cs:
        v = sum(x["v"] for x in cs)                                                 # эх сурвалжид нийт нь байхгүй бол хүүхдүүдийн нийлбэр
        pv = sum(x["pv"] for x in cs if x.get("pv") is not None) if all(x.get("pv") is not None for x in cs) else None   # өмнөх оных ч мөн адил
    if v is None:
        return None                                                                 # дүнгүй бол алгасна
    if cs:
        rest = v - sum(x["v"] for x in cs)                                          # эцэг − хүүхдүүдийн нийлбэр
        if abs(rest) > max(0.05, abs(v) * 0.001):                                   # мэдэгдэхүйц зөрүү бол «Бусад» мөр
            prest = (pv - sum(x["pv"] for x in cs if x.get("pv") is not None)) if pv is not None and all(x.get("pv") is not None for x in cs) else None   # өмнөх оны үлдэгдэл
            cs.append({"n": "Бусад (ҮСХ дэд ангилалд задлаагүй)" if rest > 0 else "Зөрүү (дэд дүнгүүдийн нийлбэр эцгээсээ их)", "v": round(rest, 4),
                       "pv": round(prest, 4) if prest is not None else None, "note": "Үлдэгдэл = эцэг дүн − харуулсан дэд дүнгүүдийн нийлбэр (тооцоолсон).", "res": 1})   # үлдэгдэл зангилаа
    nd = {"n": lab, "v": round(v, 4), "key": m or a}                                # зангилаа
    if kind not in _EXK:
        _EXK[kind] = {s_["k"][0] for s_ in (load_ex(f"budget_{kind}_year") or {}).get("series", [])}   # жилийн цувааны нэрс (нэг удаа уншина)
    if a and a in _EXK[kind]:                                                       # жилийн цуваа байвал
        nd["ex"] = [f"budget_{kind}_year", [a]]                                     # «📈 цуваа» холбоос (жилийн хүснэгт)
    elif m:
        nd["ex"] = [f"budget_{kind}", ["Reporting period", m]]                      # эсвэл сарын өссөн дүнгийн цуваа
    if pv:
        nd["pv"] = round(pv, 4); nd["yoy"] = round((v / pv - 1) * 100, 1) if pv > 0 and v > 0 else None   # жилийн өсөлт %
    if note:
        nd["note"] = note                                                           # тайлбар
    if cs:
        nd["c"] = cs                                                                # хүүхдүүд
    return nd
def _pct_tot(nd, tot):
    """Зангилаа бүрт нийт дүнд эзлэх хувийг (pt) бичнэ."""
    nd["pt"] = round(100 * nd["v"] / tot, 2) if tot else None                       # нийтэд эзлэх %
    for c_ in nd.get("c", []):
        _pct_tot(c_, tot)                                                           # доош рекурсив
_OI = [("Electricity", "Цахилгаан"), ("Heating", "Дулаан"), ("Fuel and transportation", "Шатахуун, тээвэр"), ("Communication and post service", "Холбоо, шуудан"),
       ("Water", "Ус"), ("Training expenditure", "Сургалт"), ("Purchase of stationery, effects", "Бичиг хэрэг, эд хогшил"), ("Purchase of uniforms and special clothes", "Албан хувцас, тусгай хувцас"),
       ("Food", "Хоол хүнс"), ("Medicine", "Эм"), ("Repair", "Урсгал засвар"), ("Rent", "Түрээс"), ("Other", "Бусад бараа, үйлчилгээ (ангилагдаагүй)")]   # бусад бараа, үйлчилгээний задаргаа
EXP_SPEC = ("Total expenditure and net lending", "Total expenditure and net lending", "Нэгдсэн төсвийн нийт зарлага", "Төрийн нэг жилд зарцуулсан бүх мөнгө (ҮСХ, нэгдсэн төсөв, зээл олголтыг оруулаад).", [
    ("CURRENT EXPENDITURE", "Current expenditure", "Урсгал зарлага", "Жил бүр давтагддаг зардал.", [
        ("Subsidies and transfers", "Subsidies and transfers", "Татаас, шилжүүлэг (тэтгэвэр, тэтгэмж)", "Иргэдэд (сангаар дамжуулан тэтгэвэр, тэтгэмж, халамж), орон нутгийн төсөвт, компаниудад олгосон татаас, шилжүүлэг (ҮСХ ангилал: Subsidies and transfers).", [   # R44-3: «сангууд руу» биш — сангаар дамжиж иргэдэд хүрсэн мөнгө
            ("Current transfer", None, "Урсгал шилжүүлэг", "ҮСХ ангилал «Current transfer»: Нийгмийн даатгал, халамжийн сангаар дамжиж иргэдэд очсон тэтгэвэр, тэтгэмж, халамж + орон нутгийн төсөвт очсон шилжүүлэг + бусад (доорх мөрүүд). ⚠ Нэгдсэн төсөвт төрийн дотоод шилжүүлгийг давхар тоолохгүйн тулд хасдаг; «Орон нутгийн төсөв рүү шилжүүлэг» мөрийг ҮСХ яагаад тусад нь үлдээдэг (хасалтын аргачлал)-ийг хүснэгтэд тайлбарлаагүй — ҮСХ/Сангийн яамны аргачлалаар баталгаажаагүй.", [   # R44-3: эцэг мөртэйгээ зөрөхгүй тайлбар; тодорхойгүйг ⚠
                ("Social security fund", None, "Нийгмийн даатгалын сан руу (тэтгэвэр, тэтгэмж)", "Нийгмийн даатгалын сангаар дамжих зарлага (ҮСХ ангилал: Нийгмийн даатгалын сан)."),   # R41-10: ангиллын нэрийг монголоор харуулна
                ("Social assistance fund", None, "Нийгмийн халамжийн сан руу (хүүхдийн мөнгө г.м.)", "Халамжийн сангаар дамжих зарлага (ҮСХ ангилал: Нийгмийн халамжийн сан)."),   # R41-10: ангиллын нэрийг монголоор харуулна
                ("Government", None, "Орон нутгийн төсөв рүү шилжүүлэг", "Засгийн газраас аймаг, нийслэлийн төсөвт (ҮСХ ангилал: Засгийн газар (орон нутгийн төсөв рүү шилжүүлэг))."),   # R41-10: ангиллын нэрийг монголоор харуулна
                ("Other current transfers", None, "Бусад урсгал шилжүүлэг"), ("Repression reimbursement", None, "Хэлмэгдэгсдийн нөхөн олговор"),
                ("Reimbursement", None, "Нөхөн олговор"), ("To international organizations", None, "Олон улсын байгууллагад")]),
            ("Subsidies to public enterprises", None, "Төрийн өмчит компанид олгох татаас", "Үнийг барихын тулд (жишээ нь эрчим хүч, тээвэр) олгодог татаас. Нэр = ҮСХ-ны ангиллын англи нэр «Subsidies to public enterprises»-ийн орчуулга; ⚠ ҮСХ-ны мөрийн албан монгол нэр, хамрах хүрээ (хувийн хэвшлийн татаас орох эсэх) сайтын өгөгдөлд алга.")]),   # R44-3: нэрийн эх, тодорхойгүйг ⚠
        ("Goods and services", "Goods and services", "Бараа, үйлчилгээ", "Төрийн байгууллагуудын үйл ажиллагааны зардал.", [
            ("Wages and salaries", "Wages and salaries", "Цалин", "Төрийн албан хаагч, багш, эмчийн цалин."),
            ("Social security contributions", "Social security contributions", "Ажил олгогчийн НДШ"),
            ("Other income", "Other income", "Цалингаас бусад бараа, үйлчилгээ", "Дулаан, цахилгаан, хоол, эм, засвар, түрээс г.м.", [(k_, None, v_) for k_, v_ in _OI])]),
        ("Interest payments", "Interest payments", "Өрийн хүү", "Засгийн газрын өрөнд төлсөн хүү.", [
            ("External", None, "Гадаад өрийн хүү"), ("Domestic", None, "Дотоод өрийн хүү"), ("Bank restructuring bonds", None, "Банкны бүтцийн өөрчлөлтийн бонд")])]),
    ("Capital expenditure", "Capital expenditure", "Хөрөнгийн зарлага (хөрөнгө оруулалт)", "Зам, сургууль, эмнэлэг барих, их засвар.", [
        ("Domestic investment", "Domestic investment", "Дотоодын хөрөнгө оруулалт"), ("Capital repairs", "Capital repairs", "Их засвар"),
        ("Commodity stocks", "Commodity stocks", "Барааны нөөц"), ("Foreign financed", "Foreign financed", "Гадаадын санхүүжилттэй")]),
    ("NET LENDING", "Other lending minus repayments", "Зээл олголт (цэвэр)", "Олгосон зээл − буцааж төлөгдсөн.", [
        ("On-lent foreign project loans", None, "Гадаадын төслийн зээлийг дамжуулан олгосон"), ("On-lent foreign Cash loans", None, "Гадаадын бэлэн зээлийг дамжуулан олгосон"),
        ("Other lending minus repayments", None, "Бусад зээл − эргэн төлөлт (хасах = буцаж орсон нь их)")])])
REV_SPEC = ("Total revenue and grants", "Total revenue and grants", "Нэгдсэн төсвийн нийт орлого (сангууд орно)", "Төрийн нэг жилд олсон бүх мөнгө — хуулиар сангуудад хадгалах хэсгийг оруулаад.", [
    ("Total equilibrated revenue and grants", "Total equilibrated revenue and grants", "Тэнцвэржүүлсэн орлого (зарцуулж болох)", "Төсвийн хуулиар зарлагад ашиглаж болох хэсэг; тэнцлийг үүгээр тооцно.", [
        ("Tax revenue", "Tax revenue", "Татварын орлого", "Иргэд, компаниас авдаг татвар.", [
            ("Income tax", "Income tax", "Орлогын албан татвар", None, [("Corporations and other enterprises income tax", "Corporate income tax", "ААН-ийн орлогын албан татвар", "Компанийн ашгаас."),
                                                                           ("Individuals income tax", "Personal income tax", "Хувь хүний орлогын албан татвар", "Цалин, орлогоос.")]),
            ("Value added tax", "Value added tax", "НӨАТ", "Бараа, үйлчилгээний үнэд шингэсэн татвар.", [("on domestic goods & services", "on domestic goods & services", "Дотоодын бараа, үйлчилгээнээс"),
                                                                       ("On imported goods", "On imported goods", "Импортын бараанаас"), ("Repayment of VAT", "Repayment of VAT", "НӨАТ-ын буцаан олголт (хасах)")]),
            ("Social security contributions", "Social security contributions", "Нийгмийн даатгалын шимтгэл", "Тэтгэвэр, эрүүл мэндийн даатгалд."),
            (None, "Other taxes", "Бусад татвар, төлбөр (роялти г.м.)", "Ашигт малтмалын нөөц ашигласны төлбөр (роялти) голлоно.", [
                ("Royalty", None, "Роялти (ашигт малтмалын нөөц ашигласны төлбөр)"), ("Land payment", None, "Газрын төлбөр"), ("Stamp fees", None, "Улсын тэмдэгтийн хураамж"),
                ("Payment for air pollution", None, "Агаарын бохирдлын төлбөр"), ("Fee on usage of timber", None, "Мод ашигласны төлбөр"), ("Hunting fee", None, "Ан агнуурын төлбөр"),
                ("Fee for exploration and mining special permit of the mineral resources", None, "Ашигт малтмалын тусгай зөвшөөрлийн төлбөр"), ("Other taxes", None, "Бусад татвар")]),
            (None, "Taxes on foreign trade", "Гадаад худалдааны (гаалийн) татвар", "Импортын гаалийн татвар."),
            ("Excise taxes", "Excise taxes", "Онцгой албан татвар", "Архи, тамхи, шатахуун, машин.", [
                ("on domestic alcoholic drinks", "On domestic alcoholic drinks", "Дотоодын архи"), ("On imported alcoholic drinks and tobacco", "On imported alcoholic, beer and tobacco", "Импортын архи, тамхи"),
                (None, "Tax on vehicles", "Тээврийн хэрэгслийн татвар"), ("On domestic beer", "On domestic beer", "Дотоодын пиво"), ("On imported beer", "On imported beer", "Импортын пиво"),
                ("On domestic tobacco", "On domestic tobacco", "Дотоодын тамхи"), ("On fuel and gasoline", "On fuel and gasoline", "Шатахуун")]),
            ("Taxes on property", "Property taxes", "Өмчийн татвар", "Үл хөдлөх, газар."),
            ("Income of special purposes", "Income of special purposes", "Тусгай зориулалтын орлого (шатахууны татвар)")]),
        ("Non-tax revenue", "Non-tax revenue", "Татварын бус орлого", "Ногдол ашиг, хүү, төлбөр, хураамж."),
        ("Grants and transfers", "Grants and transfers", "Гадаадын тусламж"), ("Capital revenue", "CAPITAL REVENUE", "Хөрөнгийн орлого")]),
    ("Future heritage fund", "Future heritage fund", "Ирээдүйн өв сан руу", "Уул уурхайн орлогын нэг хэсгийг ирээдүйд хадгална."),
    ("Stabilization fund", "Stabilization fund", "Тогтворжуулалтын сан руу", "Үнэ унах үед ашиглах нөөц."),
    ("Accumulation fund", "Accumulation fund", "Хуримтлалын сан руу")])
def _find(nd, key):
    """Модноос ангиллын түлхүүрээр зангилаа хайна."""
    if nd.get("key") == key:
        return nd                                                                   # олдлоо
    for c_ in nd.get("c", []):
        r_ = _find(c_, key)
        if r_:
            return r_                                                               # хүүхдээс олдлоо
    return None
def _welfare_into(tree, y_):
    """Халамжийн сангийн зангилааг ҮСХ-ны халамжийн хөтөлбөрөөр (сая ₮ → тэрбум) задална; зөрүүг «Бусад»-д."""
    W_ = SOC.get("welfare") or {}; nd = _find(tree, "Social assistance fund")      # халамжийн өгөгдөл, зангилаа
    if not nd or W_.get("year") != y_ or not W_.get("progs"):
        return                                                                      # он таарахгүй бол задлахгүй
    _ws = f"ҮСХ (1212.mn) — нийгмийн халамжийн хөтөлбөрийн зарцуулалт, {y_}, сая ₮ → тэрбум ₮"   # хөтөлбөрийн эх сурвалж
    cs = [{"n": p_[0], "v": round(p_[1] / 1000, 4), "src": _ws, "note": f"{p_[2]:,.1f} мянган хүн хүлээн авсан (ҮСХ, {y_})" if p_[2] else None} for p_ in W_["progs"]]   # хөтөлбөр бүр
    ch_ = SOC.get("child") or {}
    if cs and ch_.get("year") == y_ and ch_.get("per_month"):
        cs[0]["note"] = f"{ch_['n']:,.0f} хүүхэд · нэг хүүхдэд сард дунджаар {ch_['per_month']:,.0f} ₮ (= {ch_['amt_mn']:,.1f} сая ₮ ÷ {ch_['n']:,.0f} ÷ 12, ҮСХ {y_})"   # хүүхдийн мөнгө
    rest = nd["v"] - sum(x["v"] for x in cs)                                        # сангийн шилжүүлэг − хөтөлбөрүүдийн нийлбэр
    cs.append({"n": "Бусад хөтөлбөр / зөрүү", "v": round(rest, 4), "res": 1,
               "note": f"Халамжийн сангийн шилжүүлэг (Сангийн яам/ҮСХ төсвийн гүйцэтгэл) − ҮСХ-ны халамжийн хөтөлбөрүүдийн нийлбэр. ҮСХ-ны халамжийн нийт дүн {W_['amt_mn'] / 1000:,.1f} тэрбум ₮."})   # үлдэгдэл
    nd["c"] = cs                                                                    # хүүхдүүдийг онооно
    nd["note"] = (nd.get("note") or "") + f" Доорх задаргаа = ҮСХ-ны нийгмийн халамжийн хөтөлбөрийн зарцуулалт ({y_}); сангийн шилжүүлэгтэй яг тэнцэхгүй байж болох тул зөрүүг «Бусад хөтөлбөр / зөрүү»-д харуулав."
def _pension_note(tree, y_):
    """Нийгмийн даатгалын сангийн зангилаанд тэтгэвэр авагчийн тоог тэмдэглэнэ."""
    nd = _find(tree, "Social security fund"); P_ = SOC.get("pension") or {}
    if nd and P_.get("n") and P_.get("year") == y_:
        nd["note"] = (nd.get("note") or "") + f" Тэтгэвэр авагч {P_['n']:,.0f} хүн ({y_}, ҮСХ)."   # тэмдэглэл
_lm = max((t_ for t_ in _FM["exp"].get("Total expenditure and net lending", {}) if _FM["exp"]["Total expenditure and net lending"][t_] is not None), default=None)   # сүүлийн сар
FTREE = {}
for _per, _lbl in ([(f"{y_}-12", f"{y_} он (бүтэн жил)") for y_ in range(int(fy), 2012, -1)] if fy else []) + ([(_lm, f"{_lm[:4]} он (1–{int(_lm[5:])} сар)")] if _lm and _lm[5:] != "12" and _lm[:4] > (fy or "") else []):
    _pp = f"{int(_per[:4]) - 1}-{_per[5:]}"                                         # өмнөх оны ижил сар
    _e, _r = _fnode("exp", EXP_SPEC, _per, _pp), _fnode("rev", REV_SPEC, _per, _pp)   # зарлага, орлогын мод
    if not _e or not _r:
        continue                                                                    # өгөгдөл дутуу бол алгасна
    _welfare_into(_e, _per[:4]); _pension_note(_e, _per[:4])                        # халамж, тэтгэвэр
    _pct_tot(_e, _e["v"]); _pct_tot(_r, _r["v"])                                   # нийтэд эзлэх %
    FTREE[_per] = {"label": _lbl, "per": _per, "pper": _pp, "full": _per.endswith("-12"), "exp": _e, "rev": _r,
                   "src": "ҮСХ (1212.mn) — Сангийн яамны төсвийн гүйцэтгэлийн тайлан, «Нэгдсэн төсвийн орлого/зарлага», өссөн дүн, сая ₮ → тэрбум ₮"}   # эх сурвалж
OUT_STATE["ftree"] = FTREE
# ── Татаас хэнд очсон бэ? (Galaa: «төрийн өмчит компанийн татаас хаана, ямар байгууллагад») ──
# Эх сурвалж: «Монгол Улсын 2025 оны нэгдсэн төсвийн гүйцэтгэлийн танилцуулга» (Сангийн яам → УИХ), хүснэгт 29 ба 2.2-р хэсэг
SUBS_RCP = {"2025": {                                                            # зөвхөн тайланд нэрлэгдсэн дүнгүүд (тэрбум ₮)
    "src": "Сангийн яам — Монгол Улсын 2025 оны нэгдсэн төсвийн гүйцэтгэлийн танилцуулга (УИХ, lawforum.parliament.mn/files/17571), хүснэгт 29, 2.2-р хэсэг",
    "scope": "Улсын төсвийн татаас (төсвийн ангиллаар). ҮСХ-ны нэгдсэн төсвийн «Төрийн өмчит компанид олгох татаас» (ОУВС-гийн GFS ангилал) нь өөр хамрах хүрээтэй тул дүн нь таарахгүй.",
    "total": 1826.2, "plan": 2027.3,                                            # нийт татаас: гүйцэтгэл, төлөвлөгөө
    "groups": [                                                                 # төрийн өмчит / хувийн хэвшил
        {"n": "Төрийн өмчит байгууллагад", "v": 1531.2, "plan": 1533.0, "c": [  # тайланд нэрлэгдсэн хэсэг
            {"n": "Эрчим хүчний яам — эрчим хүчний компаниудын алдагдал, өвлийн хүлэмж, гэр хорооллын шөнийн тарифын хөнгөлөлт", "v": 126.6, "c": [
                {"n": "Эрчим хүчний компаниудын алдагдлын татаас", "v": 44.2},
                {"n": "Өвлийн хүлэмж, шөнийн тарифын хөнгөлөлт", "v": 82.4}]},
            {"n": "Батлан хамгаалах яам (Цэргийн төв эмнэлэг 10.6, «Зэв» ТӨҮГ 2.1)", "v": 12.7},
            {"n": "Сангийн яам — Монголын үндэсний олон нийтийн радио, телевиз", "v": 9.6},
            {"n": "Хууль зүйн яам — Тусгай албан хаагчдын нэгдсэн эмнэлэг", "v": 5.3},
            {"n": "Цахим хөгжлийн яам — радио шугам, хиймэл дагуул, VPN", "v": 5.2},
            {"n": "Боловсролын яам (Монгол-Японы эмнэлэг 2.1, Монгол-Германы технологийн их сургууль 2.1)", "v": 4.2},
            {"n": "Хот байгуулалтын яам (хүлээн авагчийг нэрлээгүй)", "v": 1.5},
            {"n": "Хөдөлмөрийн яам — Хараагүйчүүдийн үйлдвэр", "v": 0.7},
            {"n": "Тайланд хүлээн авагчаар задлаагүй үлдэгдэл", "v": 1365.4, "res": 1}]},   # 1531.2 − 165.8
        {"n": "Хувийн хэвшилд", "v": 295.0, "plan": 494.4, "c": [
            {"n": "Малчдын зээлийн хүүгийн хөнгөлөлт («Шинэ хоршоо — Чинээлэг малчин»)", "v": 59.4},
            {"n": "ХХААХҮЯ — зээлийн хүүгийн татаас (1,428 зээлдэгч)", "v": 51.9},
            {"n": "Орон сууцны 3%-ийн зээлийн хүүгийн татаас (УБ-аас гадна)", "v": 43.5},
            {"n": "«Цагаан алт» хөтөлбөр", "v": 15.7},
            {"n": "Үнэт цаасны баталгааны гэрээ (Хадгаламжийн даатгал, Зээлийн батлан даалтын сан)", "v": 5.0},
            {"n": "Атар IV аян", "v": 2.8},
            {"n": "Зам, тээврийн яам (дотоодын агаарын тээвэрлэгчдийн зээлийн хүү г.м.)", "v": 2.4},
            {"n": "Цахим хөгжил — Монголсат нетворкс", "v": 1.3},
            {"n": "Соёл, аялал жуулчлал", "v": 1.0},
            {"n": "Тайланд задлаагүй үлдэгдэл", "v": 112.0, "res": 1}]}]},     # 295.0 − 183.0
}
for _y, _sr in SUBS_RCP.items():                                                # нийлбэр шалгана
    for _g in _sr["groups"]:
        assert abs(sum(c_["v"] for c_ in _g["c"]) - _g["v"]) < 0.06, (_y, _g["n"])   # мөрүүдийн нийлбэр = бүлгийн дүн
# Шилэн данс: дулааны станц, цахилгаан түгээх төрийн/орон нутгийн компаниуд руу төсвийн байгууллагуудын төлбөр (татаас биш — дулаан, цахилгааны төлбөр)
import re as _re_h
_HP = _re_h.compile(r"дулааны\s*(\d-р\s*)?станц|ДЦС|цахилгаан станц|ус дулаан түгээх|дулаан хангамжийн газар|цахилгаан түгээх сүлжээ|дулааны сүлжээ", _re_h.I)
_heat = []
try:
    _ci = json.load(open(os.path.join(ROOT, "data", "companies_index.json"), encoding="utf-8"))   # компанийн жагсаалт
    for _r in _ci.get("rows", []):
        if _r.get("r") and _r.get("s") and _HP.search(_r["n"]):
            _sh = os.path.join(ROOT, "data", "co", _r["r"][-2:] + ".json")     # хэсэгчилсэн файл (сүүлийн 2 оронгоор)
            _y = {}
            if os.path.exists(_sh):
                _y = {k_: round(v_[0] / 1e9, 3) for k_, v_ in ((json.load(open(_sh, encoding="utf-8")).get("c", {}).get(_r["r"]) or {}).get("y") or {}).items()}   # жилээр (тэрбум ₮)
            _heat.append({"r": _r["r"], "n": _r["n"].strip(), "v": round(sum(_y.values()), 3) if _y else round(_r["s"][0] / 1e9, 3), "y": _y})   # нийт = жилүүдийн нийлбэр
except Exception as _e:
    print("⚠ heat list:", _e)                                                     # алдаа бол хоосон
_heat.sort(key=lambda x: -x["v"])                                                 # их дүнгээр эрэмбэлнэ
def _flat_sr(sr):
    """Бүлэгтэй бүтцийг судлаачийн хавтгай бүтэц рүү хөрвүүлнэ."""
    it, un = [], {"state": 0.0, "private": 0.0}
    for g_ in sr["groups"]:
        t_ = "state" if "өмчит" in g_["n"] else "private"                       # төр / хувь
        for c_ in g_["c"]:
            if c_.get("res"): un[t_] += c_["v"]; continue                        # задлаагүй үлдэгдэл
            it.append({"n": c_["n"], "type": t_, "v": c_["v"], "sub": c_.get("c")})   # мөр
    st_ = next(g_ for g_ in sr["groups"] if "өмчит" in g_["n"]); pr_ = next(g_ for g_ in sr["groups"] if "өмчит" not in g_["n"])
    return {"total": sr["total"], "plan": sr["plan"], "state": st_["v"], "private": pr_["v"], "src": sr["src"], "scope": sr["scope"], "items": it,
            "unitemized_state": round(un["state"], 1), "unitemized_private": round(un["private"], 1)}
_SRY = {y_: _flat_sr(v_) for y_, v_ in SUBS_RCP.items()}                          # суурь (2025)
_srp = os.path.join(ROOT, "data", "subsidy_recipients.json")                      # судлаачийн бүрэн жагсаалт (байвал)
_SRM = {}
if os.path.exists(_srp):
    _sj = json.load(open(_srp, encoding="utf-8")); _SRM = _sj.get("missing", {})  # он бүрээр
    for y_, v_ in (_sj.get("years") or {}).items():
        for i_ in v_.get("items") or []:
            if i_.get("recipients"): i_["sub"] = [{"n": r_.get("n"), "v": r_.get("v"), "reg": r_.get("reg")} for r_ in i_["recipients"]]   # дэд хүлээн авагчид → задаргаа
            i_.pop("recipients", None)                                           # давхар өгөгдлийг хасна
        if v_.get("items") or v_.get("total") is not None or y_ not in _SRY: _SRY[y_] = v_   # албан жагсаалт / нийт дүнгээр солино
# QA: судлаачийн тэмдэглэлд JSON түлхүүр («unitemized_state») ба ангиллын код (2121) хэрэглэгчид шууд харагдаж байсан → энгийн үгээр солино
def _plain(t):
    """Дэлгэцэнд гарах тайлбараас дотоод нэр томьёог хүний үгээр солино."""
    if not isinstance(t, str): return t                                         # текст биш бол хэвээр
    return (t.replace("«unitemized_state»-д", "«хүлээн авагчаар нэрлээгүй» хэсэгт")
             .replace("«unitemized_private»-д", "«хүлээн авагчаар нэрлээгүй» хэсэгт")
             .replace("unitemized_state", "хүлээн авагчаар нэрлээгүй (төрийн өмчит)")
             .replace("unitemized_private", "хүлээн авагчаар нэрлээгүй (хувийн хэвшил)")
             .replace("энэ нь 2121 дотор", "энэ нь «төрийн өмчит байгууллагад олгосон татаас» (төсвийн ангилал 2121) дотор"))
for _v in _SRY.values():                                                         # он бүрийн тэмдэглэлүүд
    if isinstance(_v, dict):
        for _k in ("note", "src_note", "gap_note"):
            if _k in _v: _v[_k] = _plain(_v[_k])
_SRM = {k_: (_plain(v_) if isinstance(v_, str) else ({kk: _plain(vv) for kk, vv in v_.items()} if isinstance(v_, dict) else v_)) for k_, v_ in _SRM.items()}
# R30-4: төсвийн ангилал (ЭЗА) ба өмчлөлийг тусад нь — «хувийн хэвшил» шошго нь өмчлөл биш, төсвийн кодын нэр
_ECON = {"state": "ЭЗА 2121 — төрийн өмчит байгууллагын татаас", "private": "ЭЗА 2122 — хувийн хэвшлийн татаас",   # төсвийн ангиллын нэр
         "fund": "ЭЗА 2121 — төрийн өмчит байгууллагын татаас (Нийгмийн даатгалын сан)"}                              # сан 2121-д бүртгэгддэг (src_note)
_OWN_RE = [(r"ОНӨААТҮГ|ОНӨҮГ|ОНӨХК|ОНӨТҮГ", "орон нутгийн өмчит"), (r"ТӨААТҮГ|ТӨҮГ|ТӨХК", "төрийн өмчит")]   # нэрэн дэх өмчлөлийн албан товчлол
def _owner(it):
    """R30-4: өмчлөл — зөвхөн нэрэн дэх албан товчлолоор (ОНӨААТҮГ = орон нутгийн өмчит …); олдохгүй бол None (⚠ тодорхойгүй)."""
    if it.get("type") == "fund": return "Нийгмийн даатгалын сан"              # сан
    for rx, lab in _OWN_RE:                                                    # товчлол хайх
        if _re_h.search(rx, it.get("n") or ""): return lab
    return None                                                                # зохиохгүй
for _v in _SRY.values():                                                         # он бүр
    if not isinstance(_v, dict): continue
    for _it in (_v.get("items") or []) + ((_v.get("local") or {}).get("items") or []):   # улсын ба орон нутгийн мөрүүд
        if _it.get("type") in _ECON: _it["econ_class"] = _ECON[_it["type"]]   # төсвийн ангилал
        _it["owner"] = _owner(_it)                                             # өмчлөл (нэрээс) эсвэл None
# R41-9: ҮСХ-ны төрийн/хувийн хуваарь (known_by_type) — нэрээр задраагүй ч төр/хувийн дүн мэдэгдэх онуудад
for _y, _v in _SRY.items():                                                      # он бүр
    if not isinstance(_v, dict): continue                                        # бүтэцгүй бол алгасна
    if "why" in _v: _v["why"] = _plain(_v["why"])                               # ⚠ шалтгааныг энгийн үгээр
    _kb = _v.get("known_by_type")                                                # ҮСХ-ны төр/хувийн дүн
    if isinstance(_kb, dict) and _v.get("total") is not None:                    # дүн байвал нийлбэрийг шалгана
        _d = round(_kb["state"] + _kb["private"] - _v["total"], 1)               # төр + хувь − нийт
        if abs(_d) > 0.15: print(f"⚠ subs known_by_type {_y}: төр + хувь − нийт = {_d}")   # зөрвөл анхааруулна (тоо өөрчлөхгүй)
        _kb["named"] = round(_v["total"] - (_v.get("unitemized_state") or 0) - (_v.get("unitemized_private") or 0), 1)   # нэрээр задарсан хэсэг (тэрбум ₮)
OUT_STATE["subs_rcp"] = {"years": _SRY, "missing": _SRM, "heat": _heat[:40],
    "heat_note": "Шилэн данс (маягт 1116, 5 сая ₮-өөс дээш гүйлгээ): сургууль, эмнэлэг зэрэг төсвийн байгууллагууд эдгээр станц, сүлжээнд төлсөн дулаан, цахилгааны төлбөр. Энэ нь улсын төсвийн татаас биш."}
# Backlog «2027 нэг хүнд 3.57 ↔ 3.59 сая»: хоёулаа 2025 оных — 3.59 = оны эцсийн (demo.pop), 3.57 = жилийн дундаж (state.debt_pc[].pop); 2027 оны төсөөлөл биш
_pcl = DEBT_PC[-1] if DEBT_PC else {}                                            # нэг хүнд ногдох өрийн сүүлийн мөр
OUT_STATE["pop_base"] = {                                                       # нэг хүнд ногдох тооцооны хүн амын суурь
    "end": {"year": DEMO.get("year"), "v": DEMO.get("pop"), "label": DEMO.get("pop_base_label"), "used_in": "алдагдал, өр нэг хүнд (demo.pop)"},   # оны эцсийн
    "avg": {"year": _pcl.get("pop_y"), "v": _pcl.get("pop"), "label": _pcl.get("pop_base_label"), "used_in": "ЗГ-ын өр нэг хүнд (state.debt_pc)"},   # жилийн дундаж
    "note": (f"Нэг хүнд ногдох дүнг {DEMO.get('year')} оны хүн амаар бодсон (2027 оны төсөөлөл биш): оны эцсийн {DEMO['pop'] / 1e6:.2f} сая, "
             f"жилийн дундаж {_pcl['pop'] / 1e6:.2f} сая (ҮСХ). Ялгаа нь тодорхойлолтоос (оны эцэс ↔ жилийн дундаж)." if DEMO.get("pop") and _pcl.get("pop") else None)}   # уншигчид зориулсан тайлбар
# ── 16в. Төсвийн модыг навч бүр хүртэл гүнзгийрүүлэх (Galaa: «бүх газраа нэгж түвшин хүртэл задал») ──
# Дүрэм: хүүхдүүдийн нийлбэр = эцэг (зөрвөл «Бусад / задлаагүй» ⚠ мөр нэмнэ); цааш албан өгөгдөлгүй навчинд «stop» = шалтгаан + хаанаас олж болох
import html as _html
_hx = lambda s: _html.escape(str(s), quote=False) if s else ""                    # тэмдэглэлийг HTML-д аюулгүй болгоно
_RES_STOP = "Энэ хэсгийг эх сурвалж нэрлэж задлаагүй — эцэг дүнгээс харуулсан дэд дүнгүүдийг хассан тооцоолсон үлдэгдэл."   # үлдэгдэл мөрийн шалтгаан
def _close(nd, lab="Бусад / задлаагүй", note=None):
    """Хүүхдүүдийн нийлбэр эцгээс зөрвөл үлдэгдэл мөр нэмнэ (нийлбэр = эцэг)."""
    cs = nd.get("c") or []                                                         # одоогийн хүүхдүүд
    if not cs:
        return nd                                                                  # хүүхэдгүй бол юу ч хийхгүй
    rest = nd["v"] - sum(x["v"] for x in cs)                                       # эцэг − хүүхдүүдийн нийлбэр
    if abs(rest) > max(0.05, abs(nd["v"]) * 0.0005):                               # мэдэгдэхүйц зөрүү бол
        cs.append({"n": lab if rest > 0 else "Зөрүү (дэд дүнгүүдийн нийлбэр эцгээсээ их)", "v": round(rest, 4), "res": 1,   # үлдэгдэл мөр
                   "note": note or "Үлдэгдэл = эцэг дүн − харуулсан дэд дүнгүүдийн нийлбэр (тооцоолсон).", "stop": _RES_STOP})
    return nd
_okreg = lambda r: isinstance(r, str) and len(r) == 7 and r.isdigit() and not r.startswith("9")   # Шилэн дансны задаргаатай регистр уу
# --- (1) Халамжийн сан: бүх онд хөтөлбөрөөр, хөтөлбөр бүрийг ҮСХ-ны дэд төрлөөр ---
_WPROG = [("Cash benefits for children aged below 18", "Хүүхдийн мөнгө"), ("Social welfare pensions", "Халамжийн тэтгэвэр (ахмад, хөгжлийн бэрхшээлтэй, өнчин)"),
          ("Nursing allowances", "Асаргааны тэтгэмж"), ("Mother, mother or father-headed households with many children", "Олон хүүхэдтэй эх, өрх толгойлсон эцэг/эх"),
          ("Emergency and livelihood support cash allowances", "Яаралтай болон амьжиргааны дэмжлэг"), ("Allowance for mothers who have the order of Glorious Mother", "Алдарт эхийн одонтой эхчүүд"),
          ("Assistances and allowances for the elders", "Ахмад настанд үзүүлэх тусламж"), ("Old age allowance", "Насны хишиг"),
          ("Assistances and allowances for persons with disability", "Хөгжлийн бэрхшээлтэй хүнд үзүүлэх тусламж"), ("Food support services", "Хүнсний эрхийн бичиг"),
          ("Reindeer herding families benefits", "Цаа бугын малчин өрхийн тэтгэмж")]   # хөтөлбөрүүд (ҮСХ нэр → монгол)
_WSUB = {"Social welfare pensions": [("Pensions for the elders", "Ахмад настны халамжийн тэтгэвэр"), ("Pensions for the disabled", "Хөгжлийн бэрхшээлтэй хүний халамжийн тэтгэвэр"),
                                     ("Pensions for a dwart", "16-аас дээш насны одой иргэний тэтгэвэр"), ("Children under 18 year old and whose caretaker died", "Тэжээгчээ алдсан 18 хүртэлх насны хүүхэд"),
                                     ("Pensions for mother and father-headed", "Өрх толгойлсон эх, эцгийн тэтгэвэр")],
         "Nursing allowances": [("All citizens who take full orphan", "Өнчин, эрсдэлтэй нөхцөлд буй хүүхэд асарч буй иргэн"), ("Family members who take care", "Хүчирхийлэлд өртсөн хүнийг асарч буй гэр бүлийн гишүүн"),
                                ("A citizen who takes care of a single elderly", "Ганц бие ахмад, хөгжлийн бэрхшээлтэй хүн асарч буй иргэн"),
                                ("A person who cares for the elderly and persons with disabilities who are in the medical", "Эмнэлгийн хяналтад буй ахмад, хөгжлийн бэрхшээлтэй хүн асарч буй иргэн")],
         "A person who cares for the elderly and persons with disabilities who are in the medical": [("A citizen who takes care of a person with the necessary", "Байнгын асаргаатай хөгжлийн бэрхшээлтэй хүн асрагч"),
                                ("Care for caring for disabled children", "Хөгжлийн бэрхшээлтэй хүүхэд асрагч"), ("A citizen who cares for the need for permanent", "Байнгын асаргаатай ахмад настан асрагч")],
         "Mother, mother or father-headed households with many children": [("Child care allowance up to 0-3", "0–3 насны хүүхэд асарсны тэтгэмж"), ("Allowances to pregnant", "Жирэмсэн эхийн тэтгэмж"),
                                ("Allowances to twins", "Ихэр хүүхдийн тэтгэмж"), ("Mother and father-headed households with three", "3+ хүүхэдтэй өрх толгойлсон эх, эцэг")],
         "Assistances and allowances for the elders": [("Benefits for honored elder", "Гавьяат ахмадын тэтгэмж")]}   # дэд төрлүүд (ҮСХ нэрийн эхлэл → монгол)
def _wkey(pfx):
    """ҮСХ-ны халамжийн цувааны бүтэн нэрийг эхлэлээр нь олно."""
    return next((k_[0] for k_ in WA_ if k_[0].startswith(pfx)), None)              # бүтэн түлхүүр (эсвэл None)
def _wnode(en, mn, y_):
    """Нэг хөтөлбөр/дэд төрлийн зангилаа (сая → тэрбум ₮) — дэд төрөлтэй бол рекурсив."""
    v_ = (WA_.get((en,)) or {}).get(y_)                                            # ҮСХ дүн (сая ₮)
    if v_ is None:
        return None                                                                # дүнгүй бол алгасна
    nd = {"n": mn, "v": round(v_ / 1000, 4), "src": _WS_SRC.format(y=y_), "ex": ["welfare_amount", [en]]}   # зангилаа + «📈 цуваа»
    n_ = (WN.get((en,)) or {}).get(y_)                                             # хүлээн авагчийн тоо (мянга)
    if n_:
        nd["note"] = f"{n_:,.1f} мянган хүн хүлээн авсан (ҮСХ, {y_})"               # тэмдэглэл
    kids = [_wnode(_wkey(p_), m_, y_) for p_, m_ in _WSUB.get(next((k_ for k_ in _WSUB if en.startswith(k_)), ""), []) if _wkey(p_)]   # дэд төрлүүд
    kids = [k_ for k_ in kids if k_ and abs(k_["v"]) >= 0.0005]                    # утгатайг нь
    if kids:
        nd["c"] = kids; _close(nd, "Бусад дэд төрөл (ҮСХ задлаагүй)")             # нийлбэр = эцэг
    return nd
_WS_SRC = "ҮСХ (1212.mn) — нийгмийн халамжийн тэтгэвэр, тэтгэмж, үйлчилгээний дүн (DT_NSO_2200_010V4_1), {y} он, сая ₮ → тэрбум ₮"   # эх сурвалж
def _welfare_deep(tree, y_):
    """Халамжийн сангийн зангилааг (аль ч онд) хөтөлбөрөөр, хөтөлбөрийг дэд төрлөөр задална."""
    nd = _find(tree, "Social assistance fund")                                     # зангилаа
    if not nd or not WA_ or (WA_.get(("Total",)) or {}).get(y_) is None:
        if nd and not nd.get("c"):
            nd["stop"] = f"ҮСХ-ны халамжийн хөтөлбөрийн мөнгөн дүн {min((k_ for k_, v_ in (WA_.get(('Total',)) or {}).items() if v_ is not None), default='2021')} оноос л нийтлэгдсэн. Боломжит эх сурвалж: Хөдөлмөр, халамжийн үйлчилгээний ерөнхий газрын жилийн тайлан."   # өмнөх онд өгөгдөлгүй
        return
    old = {c_["n"]: c_ for c_ in nd.get("c") or []}                                # өмнө нь (сүүлийн онд) хийсэн задаргаа
    cs = [_wnode(en, mn, y_) for en, mn in _WPROG]                                 # хөтөлбөр бүр
    cs = sorted([c_ for c_ in cs if c_ and c_["v"] > 0], key=lambda c_: -c_["v"])  # утгатай, их → бага
    ch_ = SOC.get("child") or {}
    for c_ in cs:
        if c_["n"] in old and old[c_["n"]].get("note"):
            c_["note"] = old[c_["n"]]["note"]                                      # хүүхдийн мөнгөний тайлбарыг хадгална
    if not cs:
        return
    if sum(c_["v"] for c_ in cs) > nd["v"] * 1.02:                                 # хөтөлбөрүүдийн нийлбэр сангийн шилжүүлгээс их (ангиллын зөрүү)
        nd.pop("c", None)                                                          # нийлбэрт оруулахгүй
        nd["stop"] = (f"ҮСХ-ны халамжийн хөтөлбөрүүдийн нийлбэр ({sum(c_['v'] for c_ in cs):,.1f} тэрбум ₮) энэ онд төсвийн «халамжийн сан руу» мөрөөс ({nd['v']:,.1f}) их — "
                      "зарим хөтөлбөрийг (жишээ нь хүүхдийн мөнгө) өөр мөрөөр санхүүжүүлсэн тул энэ мөрийг хөтөлбөрөөр яг задлах боломжгүй. Доорх хөтөлбөрүүд нь лавлах (нийлбэрт орохгүй). "
                      "Боломжит эх сурвалж: Сангийн яамны гүйцэтгэлийн тайлан, Хөдөлмөр, халамжийн үйлчилгээний ерөнхий газар.")   # ⚠ шалтгаан
        nd["rel"] = [{"n": c_["n"], "v": c_["v"]} for c_ in cs]                    # лавлах жагсаалт
        return
    nd["c"] = cs                                                                   # хүүхдүүдийг онооно
    _close(nd, "Бусад хөтөлбөр / зөрүү", f"Халамжийн сангийн шилжүүлэг (Сангийн яам/ҮСХ төсвийн гүйцэтгэл) − ҮСХ-ны халамжийн хөтөлбөрүүдийн нийлбэр ({y_}).")   # нийлбэр = эцэг
    if "Доорх задаргаа" not in (nd.get("note") or ""):
        nd["note"] = (nd.get("note") or "") + f" Доорх задаргаа = ҮСХ-ны нийгмийн халамжийн хөтөлбөрийн зарцуулалт ({y_}); зөрүүг тусад нь харуулав."   # тайлбар
# --- (2) Төрийн өмчит компанид олгох татаас: нэгдсэн = улсын + орон нутгийн − нэгтгэлд хасагдсан; улсын → бүлэг → зориулалт → хүлээн авагч (РД) ---
def _rcp_nodes(lst, src):
    """Хүлээн авагчдын жагсаалтыг зангилаа болгоно (РД-тэй бол Шилэн дансны задаргаа руу)."""
    out = []
    for r_ in sorted(lst or [], key=lambda r_: -(r_.get("v") or 0)):
        if r_.get("v") is None:
            continue                                                               # дүнгүй мөр алгасна
        x = {"n": r_.get("n") or "—", "v": round(r_["v"], 4), "src": r_.get("src") or src}   # хүлээн авагч
        if _okreg(r_.get("reg")):
            x["reg"] = r_["reg"]                                                   # дарахад байгууллагын задаргаа
        else:
            x["stop"] = "Шилэн дансанд энэ хүлээн авагчийн регистр/гүйлгээний задаргаа алга. Боломжит эх сурвалж: Сангийн яамны гүйцэтгэлийн тайлангийн татаасын хавсралт."   # шалтгаан
        if r_.get("payer"):
            x["note"] = "Төлөгч: " + _hx(r_["payer"])                              # хэн төлсөн
        out.append(x)
    return out
def _subs_deep(tree, y_, full):
    """ҮСХ-ны «Төрийн өмчит компанид олгох татаас»-ыг Сангийн яамны тайлан + Шилэн дансаар хүлээн авагч хүртэл задална."""
    nd = _find(tree, "Subsidies to public enterprises")                            # зангилаа
    if not nd:
        return
    Y = _SRY.get(y_) if full else None                                             # тухайн оны татаасын өгөгдөл (зөвхөн бүтэн жил)
    if not Y or Y.get("total") is None:
        nd["stop"] = (_SRM.get(y_) if isinstance(_SRM.get(y_), str) else None) or ("Он дуусаагүй — татаасын албан гүйцэтгэл гараагүй. Шилэн дансны гүйлгээг «Татаас хэнд очсон бэ?» хэсгээс үзнэ." if not full else "Энэ онд татаасыг хүлээн авагчаар задалсан албан тайлан олдоогүй.") + " Боломжит эх сурвалж: Сангийн яам — тухайн оны нэгдсэн төсвийн гүйцэтгэл (mof.gov.mn), хавсралт «татаас»."   # ⚠
        return
    src = Y.get("src") or ""                                                       # эх сурвалж
    items = [i_ for i_ in Y.get("items") or [] if i_.get("v") is not None]        # зориулалт бүр
    seen = {}                                                                      # ашигласан хүлээн авагчдын жагсаалтууд (давхар тоолохгүй)
    def it_node(i_):
        x = {"n": i_["n"], "v": round(i_["v"], 4), "src": src}                     # зориулалт
        x["note"] = "; ".join(_hx(t_) for t_ in (i_.get("ministry"), i_.get("note")) if t_)   # захирагч, тайлбар
        fp = tuple(sorted((r_.get("reg") or r_.get("n") or "", round(r_.get("v") or 0, 2)) for r_ in i_.get("sub") or []))   # хүлээн авагчдын жагсаалтын «хурууны хээ»
        rs = sum(r_.get("v") or 0 for r_ in i_.get("sub") or [])                  # хүлээн авагчдын нийлбэр
        if i_.get("sub") and (fp in seen or rs > x["v"] * 1.02 + 0.05):           # давхардсан эсвэл албан дүнгээс их жагсаалт
            x["stop"] = (f"Шилэн дансны хүлээн авагчид «{_hx(seen[fp])}» мөрийнхтэй ижил жагсаалт (яамны түвшинд л ялгагддаг) тул энд давхар тоолоогүй." if fp in seen
                         else f"Шилэн дансны хүлээн авагчдын нийлбэр ({rs:,.1f} тэрбум ₮) энэ мөрийн албан дүнгээс их — яамны бүх татаасыг хамарсан тул энэ мөрөөр ялгах боломжгүй.") + " Доорх байгууллагууд энэ яамнаас татаас авсан (дарж Шилэн дансны задаргааг харна)."   # ⚠ шалтгаан
            x["rel"] = [{"n": r_.get("n"), "v": r_.get("v"), "reg": r_["reg"] if _okreg(r_.get("reg")) else None} for r_ in sorted(i_["sub"], key=lambda r_: -(r_.get("v") or 0))]   # холбогдох байгууллагууд (нийлбэрт орохгүй)
            seen.setdefault(fp, x["n"])                                            # анхны мөрийг тэмдэглэнэ
        elif i_.get("sub"):
            seen[fp] = x["n"]                                                      # энэ жагсаалтыг ашигласан
            x["c"] = _rcp_nodes(i_["sub"], src)                                    # хүлээн авагчид
            _close(x, "Шилэн дансанд нэрлэгдээгүй хэсэг", "Шилэн данс зөвхөн 5 сая ₮-өөс дээш гүйлгээг нийтэлдэг; " + _hx(i_.get("recipients_note") or "үлдсэн хэсгийн хүлээн авагч тодорхойгүй."))   # нийлбэр
        else:
            x["stop"] = "Тайланд энэ татаасыг хүлээн авсан байгууллагыг нэрлээгүй, Шилэн дансанд ч тохирох гүйлгээ олдоогүй. Боломжит эх сурвалж: тухайн яамны Шилэн данс (маягт 1116) эсвэл Сангийн яамны гүйцэтгэлийн хавсралт."   # ⚠
        return x
    grp = []                                                                       # төрийн өмчит / хувийн хэвшил
    if Y.get("state") is not None:
        for t_, lab, v_ in ((("state", "fund"), "Төрийн өмчит байгууллага, сангуудад", Y["state"]), (("private",), "Хувийн хэвшилд", Y.get("private"))):
            if v_ is None:
                continue
            g_ = {"n": lab, "v": round(v_, 4), "src": src, "c": [it_node(i_) for i_ in items if i_.get("type") in t_]}   # бүлэг
            _close(g_, "Тайланд хүлээн авагчаар нэрлээгүй", "Албан тайланд байгууллагын нэр, дүн байхгүй — зохиож нөхөөгүй.")   # задлаагүй үлдэгдэл
            if not g_["c"]:
                g_.pop("c"); g_["stop"] = "Албан тайланд энэ бүлгийг хүлээн авагчаар задлаагүй."   # хүүхэдгүй бол ⚠
            grp.append(g_)
    S_ = {"n": "Улсын төсвөөс олгосон татаас (Сангийн яамны гүйцэтгэл)", "v": round(Y["total"], 4), "src": src,
          "note": _hx(Y.get("scope") or "Улсын төсвийн татаас (төсвийн ангиллаар, ЭЗА 2121/2122)."), "c": grp or [it_node(i_) for i_ in items]}   # улсын төсөв
    _close(S_, "Тайланд хүлээн авагчаар нэрлээгүй", "Албан тайланд байгууллагын нэр, дүн байхгүй — зохиож нөхөөгүй.")   # нийлбэр
    if not S_["c"]:
        S_.pop("c"); S_["stop"] = "Энэ онд улсын төсвийн татаасыг хүлээн авагчаар задалсан албан тайлан олдоогүй."   # ⚠
    kids = [S_]
    L = Y.get("local") or {}                                                       # орон нутгийн төсөв
    if L.get("total") is not None:
        Ln = {"n": "Орон нутгийн төсвөөс олгосон татаас (аймаг, нийслэл)", "v": round(L["total"], 4), "src": L.get("src") or src}   # орон нутаг
        if L.get("items"):
            Ln["c"] = _rcp_nodes(L["items"], L.get("src") or src)                  # Шилэн дансны хүлээн авагчид
            _close(Ln, "Шилэн дансанд нэрлэгдээгүй хэсэг", "Шилэн данс зөвхөн 5 сая ₮-өөс дээш гүйлгээг нийтэлдэг; үлдсэн хэсгийн хүлээн авагч тодорхойгүй.")
        elif L.get("state") is not None and L.get("private") is not None:
            Ln["c"] = [{"n": "Төрийн/орон нутгийн өмчит байгууллагад", "v": round(L["state"], 4), "stop": "Тайланд хүлээн авагчаар задлаагүй."},
                       {"n": "Хувийн хэвшилд (ихэвчлэн нийтийн тээвэр)", "v": round(L["private"], 4), "stop": "Тайланд хүлээн авагчаар задлаагүй."}]   # хоёр бүлэг
            _close(Ln)
        else:
            Ln["stop"] = "Орон нутгийн татаасыг хүлээн авагчаар задалсан албан мэдээлэл олдоогүй. Боломжит эх сурвалж: аймаг, нийслэлийн Шилэн данс."   # ⚠
        kids.append(Ln)
    el = nd["v"] - sum(k_["v"] for k_ in kids)                                     # ҮСХ нэгдсэн − улсын − орон нутгийн
    if abs(el) > 0.05:
        kids.append({"n": "Нэгтгэхэд хасагдсан дотоод татаас (ихэвчлэн Нийгмийн даатгалын санд)" if el < 0 else "Зөрүү (ҮСХ нэгдсэн дүн илүү)", "v": round(el, 4), "res": 1, "est": 1,
                     "note": f"Тооцоо: ҮСХ нэгдсэн {nd['v']:,.1f} − улсын {Y['total']:,.1f}" + (f" − орон нутгийн {L['total']:,.1f}" if L.get("total") is not None else "") + " тэрбум ₮. Нэгдсэн төсөвт төрийн нэг сангаас нөгөөд (жишээ нь улсын төсвөөс Нийгмийн даатгалын санд) өгсөн татаасыг давхар тоолохгүйн тулд хасдаг."
                             + (f" Тайланд НДС-д олгосон татаас {Y['sif_subsidy_text']:,.1f} тэрбум ₮ гэжээ." if Y.get("sif_subsidy_text") else ""),
                     "stop": "Албан тайланд энэ хасалтыг тусад нь нийтлээгүй — тооцоолсон дүн (ҮСХ-ны GFS ба Сангийн яамны төсвийн ангиллын зөрүү)."})   # хасагдсан хэсэг
    nd["c"] = kids                                                                 # хүүхдүүд
    _pv = Y.get("private")                                                         # R44-3: Сангийн яамны тайлангийн хувийн хэвшлийн татаас (тэрбум ₮)
    if _pv:                                                                        # албан задаргаанд хувийн хэвшил байвал
        nd["n"] += " (хувийн хэвшлийнх орсон)"                                     # R44-3: нэр «төрийн өмчит» л биш — дүн өөрчлөгдөхгүй
        nd["note"] = (nd.get("note") or "") + (f" ⚠ Энэ мөрийн доорх задаргаа (улсын {Y['total']:,.1f}) нь Сангийн яамны тайлангийн хувийн хэвшилд олгосон (ЭЗА 2122) {_pv:,.1f} тэрбум ₮-ийг (малчдын зээлийн хүүгийн хөнгөлөлт, орон сууцны 3%-ийн зээлийн хүүгийн татаас г.м.) агуулна"   # R44-3: албан задаргаанаас
                                                  f" — ҮСХ-ны англи нэр «public enterprises» гэсэн ч сайтын томьёогоор {_pv:,.1f} ÷ {nd['v']:,.1f} = {100 * _pv / nd['v']:.1f}% нь хувийн хэвшлийнх болж байна; ҮСХ-ны албан хамрах хүрээгээр баталгаажаагүй.")   # хувь — өгөгдлөөс бодов
    nd["note"] = (nd.get("note") or "") + " ҮСХ-ны нэгдсэн дүн = улсын төсвийн татаас + орон нутгийн татаас − төрийн дотоод шилжүүлэг (давхар тоолохгүй). Улсын хэсгийг Сангийн яамны тайлан, Шилэн дансаар хүлээн авагч хүртэл задлав."   # тайлбар
    if el < -0.05 and L.get("total") is not None:                                  # R37-2: нэгдсэн дүн улсын + орон нутгийнхаас бага (НДС-ийн татаас хасагдсан)
        _n1, _l1, _c1 = round(Y["total"], 1), round(L["total"], 1), round(nd["v"], 1)   # харагдах (1 оронтой) дүнгүүд
        _s1 = round(_n1 + _l1 - _c1, 1)                                            # хасагдсан дүн = харагдах тоонуудаас (уншигч давтан бодоход таарна)
        nd["vs_subs"] = {"nat": _n1, "loc": _l1, "cons": _c1, "net_out": _s1}      # R37-2: 💸 Татаас ↔ нэгдсэн төсвийн харьцуулалт (тэрбум ₮)
        nd["note"] += (f" ≠ 💸 Татаас: энэ мөр нь ҮСХ-ны нэгдсэн төсвийн дүн тул улсын төсвөөс Нийгмийн даатгалын санд (НДС) өгсөн татаасыг "   # R37-2: яагаад 💸 Татаасаас бага вэ
                       f"төрийн дотоод шилжүүлэг гэж хасдаг — 💸 Татаас (Сангийн яам, улсын төсөв) харагдацын дүнгээс бага: "   # эх сурвалжийн ялгаа
                       f"улсын {_n1:,.1f} + орон нутгийн {_l1:,.1f} − нэгдсэн {_c1:,.1f} = {_s1:,.1f} тэрбум ₮ (ихэвчлэн НДС"   # томьёо (өгөгдлөөс)
                       + (f"; тайланд НДС-д {Y['sif_subsidy_text']:,.1f}" if Y.get("sif_subsidy_text") else "") + ").")   # албан тайлангийн тоо байвал
# --- (3) Орон нутгийн төсөв рүү шилжүүлэг: ҮСХ-ны «санхүүгийн дэмжлэг» аймгаар + үлдэгдэл ---
_LG, _ = _tab("local_grants")                                                      # төвөөс аймагт олгосон санхүүгийн дэмжлэг (сая ₮)
def _local_deep(tree, y_, full):
    """«Орон нутгийн төсөв рүү шилжүүлэг»-ийг аймаг бүрийн санхүүгийн дэмжлэгээр задална."""
    nd = _find(tree, "Government")                                                 # зангилаа
    if not nd:
        return
    t_ = (_LG.get(("Total",)) or {}).get(y_) if full else None                    # нийт санхүүгийн дэмжлэг
    if t_ is None or t_ / 1000 > nd["v"]:
        nd["stop"] = "ҮСХ аймаг бүрт очсон шилжүүлгийг энэ хугацаанд нийтлээгүй (жилийн хүснэгт л бий)." if not full else "ҮСХ-ны аймгийн санхүүгийн дэмжлэгийн дүн энэ онд байхгүй эсвэл хамрах хүрээ таарахгүй."   # ⚠
        nd["stop"] += " Боломжит эх сурвалж: Сангийн яам — орон нутагт олгох санхүүгийн дэмжлэг, тусгай зориулалтын шилжүүлэг (төсвийн хуулийн хавсралт, гүйцэтгэл)."
        return
    A = {"n": "Санхүүгийн дэмжлэг (тэнцвэржүүлэх шилжүүлэг) — аймгаар", "v": round(t_ / 1000, 4), "ex": ["local_grants", ["Total"]],
         "src": "ҮСХ (1212.mn) — Төвөөс орон нутагт олгосон санхүүгийн дэмжлэг (DT_NSO_0800_011V1), сая ₮ → тэрбум ₮",
         "note": "Орлогоороо зардлаа нөхөж чадахгүй аймагт улсаас өгдөг мөнгө. Жагсаалтад байхгүй аймаг (Улаанбаатар, Өмнөговь, Орхон г.м.) ҮСХ-д дүнгүй — дэмжлэг аваагүй эсвэл тайлагнаагүй.",
         "c": sorted([{"n": mn_, "v": round(v_ / 1000, 4), "ex": ["local_grants", [en_]],
                       "stop": "Сум бүрт очсон хэсгийг ҮСХ нийтэлдэггүй. Боломжит эх сурвалж: аймгийн Санхүү, төрийн сангийн хэлтэс, аймгийн Шилэн данс."}
                      for en_, mn_ in AIM_MN.items() for v_ in [(_LG.get((en_,)) or {}).get(y_)] if v_], key=lambda c_: -c_["v"])}   # аймаг бүр
    _close(A, "Бусад / задлаагүй (бүсийн дүнгээс)")                                # нийлбэр = эцэг
    nd["c"] = [A]                                                                  # эхний хүүхэд
    _close(nd, "Тусгай зориулалтын шилжүүлэг г.м. (ҮСХ аймгаар задлаагүй)", "Үлдэгдэл = нийт шилжүүлэг − ҮСХ-ны санхүүгийн дэмжлэг. Боловсрол, эрүүл мэндийн тусгай зориулалтын шилжүүлэг, Орон нутгийн хөгжлийн сан (ОНХС) г.м. багтана гэж үзэж байна; ҮСХ-ны хоёр өөр хүснэгт тул хамрах хүрээ бага зэрэг зөрж болно.")   # үлдэгдэл
    for c_ in nd["c"]:
        if c_.get("res"):
            c_["stop"] = "ҮСХ тусгай зориулалтын шилжүүлгийг аймгаар нийтэлдэггүй. Боломжит эх сурвалж: тухайн оны Төсвийн тухай хуулийн хавсралт (аймаг бүрийн тусгай зориулалтын шилжүүлэг), Сангийн яамны гүйцэтгэл."   # ⚠
# --- (4) Гадаад өрийн хүү: Засгийн газрын гадаад бонд бүрийн купоны ТООЦОО + үлдэгдэл ---
_FXY = {}                                                                          # жилийн дундаж $ ханш
try:
    import csv as _csv16
    _fxm = {}
    for _row in _csv16.reader(open(os.path.join(D, "history", "fx_month.csv"), encoding="utf-8")):
        if len(_row) > 2 and _row[2] == "USD":
            try: _fxm.setdefault(_row[0][:4], []).append(float(_row[1]))         # сар бүрийн ханш
            except ValueError: pass
    _FXY = {k_: sum(v_) / len(v_) for k_, v_ in _fxm.items() if len(v_) == 12}    # зөвхөн 12 сар бүрэн он
except Exception as _e:
    print("⚠ fx (16в):", _e)
try:
    _BL = [b_ for b_ in json.load(open(os.path.join(D, "bonds.json"), encoding="utf-8"))["bonds"] if b_.get("type") == "gov" and "Хөгжлийн банк" not in (b_.get("issuer") or "")]   # ЗГ-ын бондууд (ХБ-ныхыг хасна)
except Exception:
    _BL = []                                                                       # байхгүй бол хоосон
def _mon(s_):
    """'2021-07-07' → сарын дугаар (он×12+сар)."""
    return int(s_[:4]) * 12 + (int(s_[5:7]) - 1 if len(s_) >= 7 and s_[5:7].isdigit() else 0)
def _bond_deep(tree, y_, full):
    """Гадаад өрийн хүүнээс ЗГ-ын бонд бүрийн купоныг тооцоолж (анхны дүнгээр) салгана; үлдсэнийг «бусад зээлийн хүү»."""
    nd = _find(tree, "External")                                                   # гадаад өрийн хүү
    if not nd:
        return
    fx_ = _FXY.get(y_)                                                             # тухайн оны дундаж ханш
    stop = "ҮСХ гадаад өрийн хүүг зээлдүүлэгч, бондоор задлаагүй. Боломжит эх сурвалж: Сангийн яам — Засгийн газрын өрийн улирлын тайлан (зээлдүүлэгч бүрээр), Монголбанк — гадаад өрийн статистик."   # ⚠
    if not full or not fx_ or not _BL:
        nd["stop"] = stop; return
    y0, cs = int(y_) * 12, []
    for b_ in _BL:
        if not b_.get("coupon") or not b_.get("amount") or not b_.get("issued") or not b_.get("maturity"):
            continue
        mo = max(0, min(y0 + 12, _mon(b_["maturity"])) - max(y0, _mon(b_["issued"])))   # тухайн онд хүү хуримтлагдсан сар
        if not mo:
            continue
        usd = b_["coupon"] / 100 * b_["amount"] * mo / 12                          # сая $ (купон × анхны дүн × сар/12)
        cs.append({"n": f"{b_['name']} бондын хүү (тооцоо)", "v": round(usd * fx_ / 1000, 4), "est": 1,
                   "note": f"Тооцоо: купон {b_['coupon']}% × анхны дүн {b_['amount']:,.0f} сая $ × {mo}/12 сар × {fx_:,.0f} ₮/$ (оны дундаж ханш) = {usd:,.1f} сая $. Хугацаанаас өмнө буцааж худалдан авсан хэсгийг хасаагүй тул бодитоос их байж болно; албан дүн биш.",
                   "stop": "Бонд бүрийн бодит төлсөн хүүг Сангийн яам тусад нь нийтэлдэггүй. Боломжит эх сурвалж: Засгийн газрын өрийн тайлан, бондын танилцуулга (prospectus)."})   # бонд бүр
    if not cs or sum(c_["v"] for c_ in cs) > nd["v"]:
        nd["stop"] = stop; return                                                  # тооцоо нийтээс хэтэрвэл задлахгүй
    nd["c"] = sorted(cs, key=lambda c_: -c_["v"])                                  # их → бага
    _close(nd, "Бусад гадаад зээлийн хүү (ОУ байгууллага, хоёр талын зээл г.м.)", "Үлдэгдэл = ҮСХ-ны гадаад өрийн хүү − бондуудын тооцоолсон купон. АХБ, Дэлхийн банк, Япон, Хятад зэрэг зээлдүүлэгчийн хүү багтана.")   # үлдэгдэл
    nd["c"][-1]["stop"] = stop if nd["c"][-1].get("res") else nd["c"][-1].get("stop")   # үлдэгдлийн ⚠
    nd["note"] = (nd.get("note") or "") + " ⚠ Доорх бонд бүрийн дүн нь ТООЦОО (купон × анхны дүн × ханш), албан задаргаа биш."   # анхааруулга
# --- (5) Цааш задаргаагүй навч бүрт шалтгаан + хаанаас олж болох ---
_B27 = {}
try:
    _B27 = json.load(open(os.path.join(D, "budget2027.json"), encoding="utf-8"))     # 2027 оны батлагдсан төсөв (харьцуулах лавлагаа)
except Exception:
    pass
_inv27 = next((s_ for s_ in _B27.get("spend") or [] if "хөрөнгө оруулалт" in s_[0]), None)   # улсын төсвийн хөрөнгө оруулалт 2027
_MOF = "Сангийн яамны тухайн оны «нэгдсэн төсвийн гүйцэтгэл» тайлан (mof.gov.mn)"     # нийтлэг эх сурвалж
_TEG = "Татварын ерөнхий газар (mta.mn) — татварын орлогын статистик"
_STOP = {
    "Social security fund": "ҮСХ төсвийн гүйцэтгэлд Нийгмийн даатгалын сан руу очсон мөнгийг тэтгэврийн төрлөөр (өндөр нас, тахир дутуу, тэжээгчээ алдсан) задлаагүй; ҮСХ-д зөвхөн тэтгэвэр авагчийн тоо аймгаар бий. Боломжит эх сурвалж: Нийгмийн даатгалын ерөнхий газрын (ndaatgal.mn) сангийн жилийн гүйцэтгэл.",
    "Other current transfers": f"ҮСХ «бусад урсгал шилжүүлэг»-ийг цааш ангилаагүй. Боломжит эх сурвалж: {_MOF}, ЭЗА 2132.",
    "Wages and salaries": f"ҮСХ цалингийн зардлыг яам, салбар, байгууллагаар задалдаггүй. Боломжит эх сурвалж: {_MOF} — төсвийн ерөнхийлөн захирагч бүрээр; ҮСХ — салбарын дундаж цалин.",
    "Social security contributions": f"Ажил олгогчийн шимтгэлийг байгууллагаар ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF}.",
    "Domestic": "ҮСХ дотоод өрийн хүүг өрийн хэрэгслээр (ЗГ-ын үнэт цаас, банкны зээл, бусад) задлаагүй. Боломжит эх сурвалж: Сангийн яам — Засгийн газрын өрийн тайлан (mof.gov.mn).",
    "Bank restructuring bonds": "Банкны бүтцийн өөрчлөлтийн бондын хүүг цааш задлаагүй. Боломжит эх сурвалж: Сангийн яам — Засгийн газрын өрийн тайлан.",
    "Domestic investment": f"ҮСХ хөрөнгө оруулалтыг яам, төсөл, гүйцэтгэгчээр задалдаггүй. Боломжит эх сурвалж: {_MOF} — хөрөнгө оруулалтын төсөл бүрийн гүйцэтгэлийн хавсралт; Шилэн данс (shilendans.gov.mn) — төсөл бүрийн гүйлгээ; тендер (tender.gov.mn)." + (f" Харьцуулахад: 2027 оны батлагдсан төсөвт улсын төсвийн хөрөнгө оруулалт {_inv27[2]:,.1f} тэрбум ₮ ({_inv27[1]}) — «2027 оны төсөв» хэсэгт яамаар харна." if _inv27 else ""),
    "Capital repairs": f"Их засварыг байгууллага, барилгаар ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF} — хөрөнгө оруулалтын хавсралт; Шилэн данс.",
    "Commodity stocks": f"Улсын нөөцийн бараа (шатахуун, хүнс) худалдан авалтыг ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF}; Онцгой байдлын ерөнхий газрын Улсын нөөцийн газар.",
    "Foreign financed": f"Гадаадын зээл, тусламжаар санхүүжсэн төслүүдийг ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF} — гадаад төслийн хавсралт; Сангийн яамны гадаад зээлийн төслийн жагсаалт.",
    "On-lent foreign project loans": f"Дамжуулан зээлдүүлсэн төсөл бүрийг ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF} — зээлийн эргэн төлөлтийн хавсралт.",
    "On-lent foreign Cash loans": f"Боломжит эх сурвалж: {_MOF}.",
    "Other lending minus repayments": f"Хэнд зээл олгож, хэн буцааж төлснийг ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF}.",
    "Corporations and other enterprises income tax": f"ААН-ийн татварыг салбар, компаниар ҮСХ нийтэлдэггүй (татварын нууц). Боломжит эх сурвалж: {_TEG}; уул уурхайн компаниудын төлсөн татвар — ОҮИТБС (eitimongolia.mn).",
    "Individuals income tax": f"Хувь хүний орлогын татварыг аймаг, салбараар ҮСХ задлаагүй. Боломжит эх сурвалж: {_TEG}.",
    "on domestic goods & services": f"Дотоодын НӨАТ-ыг салбараар ҮСХ задлаагүй. Боломжит эх сурвалж: {_TEG}.",
    "On imported goods": "Импортын НӨАТ-ыг бараагаар ҮСХ задлаагүй. Боломжит эх сурвалж: Гаалийн ерөнхий газар (customs.gov.mn) — импортын татварын статистик.",
    "Repayment of VAT": f"Буцаан олголтыг хүлээн авагчаар нийтэлдэггүй (татварын нууц). Боломжит эх сурвалж: {_TEG}.",
    "Social security contributions@rev": "Шимтгэлийг тэтгэвэр, тэтгэмж, эрүүл мэндийн даатгалаар ҮСХ задлаагүй. Боломжит эх сурвалж: Нийгмийн даатгалын ерөнхий газар (ndaatgal.mn).",
    "Royalty": "ҮСХ роялтиг ашигт малтмалаар (нүүрс, зэс, алт) болон компаниар задлаагүй. Боломжит эх сурвалж: Сангийн яамны гүйцэтгэлийн танилцуулга (уул уурхайн орлого); ОҮИТБС (eitimongolia.mn) — компани бүрийн төлбөр.",
    "Taxes on foreign trade": "Гаалийн татварыг бараагаар ҮСХ задлаагүй. Боломжит эх сурвалж: Гаалийн ерөнхий газар (customs.gov.mn).",
    "Taxes on property": f"Үл хөдлөх хөрөнгө, газрын татварыг аймгаар ҮСХ задлаагүй. Боломжит эх сурвалж: {_TEG}; аймаг, нийслэлийн төсвийн гүйцэтгэл.",
    "Non-tax revenue": f"Ногдол ашиг (төрийн өмчит компаниуд), хүү, торгууль, хураамжийг ҮСХ цааш задлаагүй. Боломжит эх сурвалж: {_MOF} — татварын бус орлогын хавсралт.",
    "Grants and transfers": f"Тусламжийг хандивлагчаар ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF}.",
    "Capital revenue": "Хөрөнгө борлуулсан орлогыг ҮСХ задлаагүй. Боломжит эх сурвалж: Төрийн өмчийн бодлого, зохицуулалтын газар; Сангийн яамны гүйцэтгэл.",
    "Future heritage fund": "Ирээдүйн өв санд орсон мөнгийг эх үүсвэрээр (роялти, ногдол ашиг) ҮСХ задлаагүй. Боломжит эх сурвалж: Ирээдүйн өв сан / Үндэсний баялгийн сангийн тайлан, Монголбанк.",
    "Stabilization fund": f"Тогтворжуулалтын санд орсон уул уурхайн орлогыг ҮСХ задлаагүй. Боломжит эх сурвалж: {_MOF} — Тогтворжуулалтын сангийн тайлан.",
    "Accumulation fund": "Хуримтлалын санд орсон мөнгийг ҮСХ задлаагүй. Боломжит эх сурвалж: Хуримтлалын сан / Үндэсний баялгийн сангийн тайлан.",
}   # ангиллын түлхүүр → шалтгаан + эх сурвалж
def _stops(nd, kind, par=None):
    """Цааш задрахгүй навч бүрт «stop» шалтгааныг бичнэ (рекурсив)."""
    for c_ in nd.get("c") or []:
        _stops(c_, kind, nd)                                                       # эхлээд хүүхдүүд
    if nd.get("c") or nd.get("stop") or nd.get("reg"):
        return                                                                     # задардаг, эсвэл шалтгаан аль хэдийн бичигдсэн
    k_ = nd.get("key")                                                             # ангиллын түлхүүр
    if nd.get("res"):
        nd["stop"] = _RES_STOP                                                     # үлдэгдэл мөр
    elif k_ and (f"{k_}@{kind}" in _STOP or (k_ in _STOP and not (kind == "rev" and k_ == "Social security contributions"))):
        nd["stop"] = _STOP.get(f"{k_}@{kind}") or _STOP[k_]                        # тусгай шалтгаан
    elif par and par.get("key") == "Excise taxes":
        nd["stop"] = "Онцгой албан татварыг брэнд, үйлдвэрлэгчээр ҮСХ задлаагүй. Боломжит эх сурвалж: Гаалийн ерөнхий газар (импорт), Татварын ерөнхий газар (дотоод)."   # онцгой татвар
    elif par and par.get("key") == "Other income":
        nd["stop"] = "ҮСХ энэ зардлыг байгууллагаар задалдаггүй. Байгууллага бүрийн төлбөрийг Шилэн дансны (маягт 1116) гүйлгээнээс харж болно (5 сая ₮-өөс дээш); дулааны станц, цахилгаан түгээх компаниудын жагсаалт «Татаас хэнд очсон бэ?» хэсэгт."   # бараа, үйлчилгээ
    elif par and par.get("key") == "Social assistance fund" or nd.get("ex", [""])[0] == "welfare_amount":
        nd["stop"] = "ҮСХ энэ хөтөлбөрийн мөнгийг аймаг, хүлээн авагчаар нийтэлдэггүй (хүүхдийн мөнгө, халамжийн тэтгэвэр — зөвхөн хүлээн авагчийн тоо аймгаар). Боломжит эх сурвалж: Хөдөлмөр, халамжийн үйлчилгээний ерөнхий газрын тайлан."   # халамж
        if nd["n"] == "Хүүхдийн мөнгө":
            nd["ex"] = ["child_benefit_aimag", ["Total"]]                          # аймгаар хүүхдийн тоо
    else:
        nd["stop"] = f"ҮСХ-ны төсвийн гүйцэтгэлийн хүснэгтэд үүнээс доош ангилал алга. Боломжит эх сурвалж: {_MOF}; Шилэн данс (shilendans.gov.mn)."   # ерөнхий
for _per, _T in FTREE.items():                                                     # он бүрийн модыг гүнзгийрүүлнэ
    _y, _full = _per[:4], _T["full"]                                               # он, бүтэн жил эсэх
    _welfare_deep(_T["exp"], _y)                                                   # (1) халамж
    _subs_deep(_T["exp"], _y, _full)                                               # (2) татаас → хүлээн авагч
    _local_deep(_T["exp"], _y, _full)                                              # (3) орон нутаг → аймаг
    _bond_deep(_T["exp"], _y, _full)                                               # (4) гадаад хүү → бонд
    _stops(_T["exp"], "exp"); _stops(_T["rev"], "rev")                              # (5) навч бүрт шалтгаан
    _pct_tot(_T["exp"], _T["exp"]["v"]); _pct_tot(_T["rev"], _T["rev"]["v"])       # нийтэд эзлэх %-ийг дахин
def _depth(nd):
    """Модны гүн (навч = 1)."""
    return 1 + max((_depth(c_) for c_ in nd.get("c") or []), default=0)
print("16в. Гүнзгийрүүлсэн мод:", {k_: (_depth(v_["exp"]), _depth(v_["rev"])) for k_, v_ in FTREE.items()})
def _card(tree, paths):
    """Картын мөрүүд: модны зангилааны замууд (нийлбэр = нийт)."""
    out = []
    for p_ in paths:
        nd, idx = tree, []
        for k_ in p_:
            j_ = next((i_ for i_, c_ in enumerate(nd.get("c", [])) if c_.get("key") == k_ or c_["n"] == k_), None)   # түлхүүрээр хайна
            if j_ is None:
                nd = None; break
            idx.append(j_); nd = nd["c"][j_]                                       # доошилно
        if nd:
            out.append({"name": nd["n"], "v": nd["v"], "path": idx, "yoy": nd.get("yoy"), "pv": nd.get("pv")})   # мөр
    return out
if fy and f"{fy}-12" in FTREE:
    _T = FTREE[f"{fy}-12"]
    # Картын мөрүүд нийт дүнтэй яг тэнцэнэ (өмнө нь орлого 31.6, зарлага 27.4 гэж буруу нийлбэр гарч байсан)
    OUT_STATE["exp_struct"] = _card(_T["exp"], [["CURRENT EXPENDITURE", "Subsidies and transfers"], ["CURRENT EXPENDITURE", "Goods and services", "Wages and salaries"],
                                                 ["CURRENT EXPENDITURE", "Goods and services", "Other income"], ["CURRENT EXPENDITURE", "Goods and services", "Social security contributions"],
                                                 ["CURRENT EXPENDITURE", "Interest payments"], ["Capital expenditure"], ["NET LENDING"]])   # зарлагын картын мөрүүд
    _tx = ["Total equilibrated revenue and grants", "Tax revenue"]                  # татварын зам
    OUT_STATE["rev_struct"] = _card(_T["rev"], [_tx + ["Income tax", "Corporations and other enterprises income tax"], _tx + ["Income tax", "Individuals income tax"],
                                                 _tx + ["Value added tax"], _tx + ["Social security contributions"], _tx + ["Бусад татвар, төлбөр (роялти г.м.)"], _tx + ["Taxes on foreign trade"],
                                                 _tx + ["Excise taxes"], _tx + ["Taxes on property"], _tx + ["Income of special purposes"], _tx + ["Бусад (ҮСХ дэд ангилалд задлаагүй)"], _tx + ["Income tax", "Бусад (ҮСХ дэд ангилалд задлаагүй)"],
                                                 _tx + ["Income tax", "Зөрүү (дэд дүнгүүдийн нийлбэр эцгээсээ их)"],
                                                 ["Total equilibrated revenue and grants", "Non-tax revenue"], ["Total equilibrated revenue and grants", "Grants and transfers"], ["Total equilibrated revenue and grants", "Capital revenue"],
                                                 ["Future heritage fund"], ["Stabilization fund"], ["Accumulation fund"]])   # орлогын картын мөрүүд
    for _k, _s in (("exp", "exp_struct"), ("rev", "rev_struct")):
        _gap = _T[_k]["v"] - sum(x["v"] for x in OUT_STATE[_s])                     # картын нийлбэр − нийт
        if abs(_gap) > 0.05:
            print(f"  ⚠ {_s}: картын нийлбэр нийтээс {_gap:.2f} тэрбумаар зөрж байна")   # анхааруулга
    OUT_STATE["tree_exp"], OUT_STATE["tree_rev"] = _T["exp"], _T["rev"]             # хуучин хавтангууд ч мөн адил модыг ашиглана (нэг тоо)
    OUT_STATE["struct_tot"] = {"exp": _T["exp"]["v"], "rev": _T["rev"]["v"], "rev_eq": _T["rev"]["c"][0]["v"], "per": _T["per"]}   # картын толгойн нийт дүн
    _ot = _find(_T["rev"], "Other taxes")                                           # роялти г.м. «бусад татвар»
    for _i, _x in enumerate(OUT_STATE["recs"]):
        if _ot and _x.startswith("Орлогын ~"):                                      # зөвлөмжийн хувийг картын нийт дүнтэй ижил суурьтай болгоно
            OUT_STATE["recs"][_i] = f"Нийт орлогын ~{100 * _ot['v'] / _T['rev']['v']:.0f}% нь уул уурхайн роялти зэрэг «бусад татвар, төлбөр»-өөс бүрдэж байна ({fy}) → зэс, нүүрсний үнэ унахад төсөв шууд эмзэг. Тогтворжуулалтын санд илүү хуримтлуулах шаардлагатай."   # шинэчилсэн зөвлөмж
print("16б. Төсвийн мод:", list(FTREE), {k_: (round(v_["exp"]["v"]), round(v_["rev"]["v"])) for k_, v_ in FTREE.items()})
# ── 17. Дизель ба бензин: инфляцад аль нь илүү нөлөөлдөг вэ? (ҮСХ үнэ, ИҮИ бүлэг, импорт) — тооцоолсон хамаарал, шалтгаан биш ──
try:
    import csv as _csv
    _P = json.load(open(os.path.join(D, "explorer", "prices.json"), encoding="utf-8"))
    def _ub(name):                                                                  # УБ-ын сарын үнийн цуваа
        for s_ in _P["series"]:
            k_ = " ".join(s_["k"])
            if name in k_ and "Ulaanbaatar" in k_: return {t: v for t, v in zip(_P["times"], s_["v"]) if v}
        return {}
    def _yy(S):                                                                     # жилийн өөрчлөлт %
        return {t: 100 * (v / S[f"{int(t[:4]) - 1}{t[4:]}"] - 1) for t, v in S.items() if S.get(f"{int(t[:4]) - 1}{t[4:]}")}
    Dy, Ay = _yy(_ub("Diesel fuel")), _yy(_ub("Gasoline, AI-92"))
    _g = list(_csv.DictReader(open(os.path.join(D, "stats", "cpi_groups.csv"), encoding="utf-8-sig")))
    def _grp(n):                                                                    # ИҮИ бүлгийн жилийн инфляц (шинэ суурь давамгайлна)
        o = {}
        for b in ("2015=100", "2020=100", "2023=100"):
            for x in _g:
                if x["Group"] == n and x["Reference year"] == b and x["value"]: o[x["time"]] = float(x["value"])
        return o
    _fx = {}
    for row in _csv.reader(open(os.path.join(D, "history", "fx_month.csv"), encoding="utf-8")):
        try:
            if row[2] == "USD": _fx[row[0]] = float(row[1])                      # зөвхөн ам.доллар
        except (ValueError, IndexError): pass
    FXy = _yy(_fx)
    def _sh(t, L):                                                                  # L сарын өмнөх сар
        y_, m_ = int(t[:4]), int(t[5:]) - L
        while m_ < 1: m_ += 12; y_ -= 1
        return f"{y_}-{m_:02d}"
    GR = {"Нийт инфляц": "Overall index", "Хүнс": "Food and non-alcaholic beverages", "Тээвэр": "Transport"}
    FCI = {"groups": {}}
    for nm, en in GR.items():
        cs = _grp(en); best = None
        for L in range(0, 7):                                                       # 0–6 сарын хоцрогдлоос хамгийн сайныг сонгоно
            ts = [t for t in cs if t >= "2013-01" and all(_sh(t, L) in S_ for S_ in (Dy, Ay, FXy))]
            if len(ts) < 40: continue
            y_ = np.array([cs[t] for t in ts])
            X = np.array([[1, Dy[_sh(t, L)], Ay[_sh(t, L)], FXy[_sh(t, L)]] for t in ts])   # дизель + бензин + ханш хамт
            b_ = np.linalg.lstsq(X, y_, rcond=None)[0]
            r2 = 1 - ((y_ - X @ b_) ** 2).sum() / ((y_ - y_.mean()) ** 2).sum()
            if best is None or r2 > best["r2"]:
                last = _sh(max(cs), L)                                              # одоогийн инфляцад нөлөөлөх сар
                best = {"lag": L, "r2": round(float(r2), 2), "n": len(ts), "b_dz": round(float(b_[1]), 3), "b_ai": round(float(b_[2]), 3), "b_fx": round(float(b_[3]), 3),
                        "now": cs[max(cs)], "period": max(cs),
                        "part_dz": round(float(b_[1] * Dy[last]), 1), "part_ai": round(float(b_[2] * Ay[last]), 1), "part_fx": round(float(b_[3] * FXy[last]), 1)}
        if best: best["part_other"] = round(best["now"] - best["part_dz"] - best["part_ai"] - best["part_fx"], 1)   # R14-4: бусад = одоо − (дизель + бензин + ханш), сөрөг байж болно
        FCI["groups"][nm] = best
    _im = list(_csv.DictReader(open(os.path.join(D, "stats", "imports_main.csv"), encoding="utf-8-sig")))
    def _vol(c):                                                                    # оны эхнээс хуримтлагдсан импорт (мянган тонн)
        v_ = {x["time"]: float(x["value"]) for x in _im if x["Main commodities"] == c and x["Statistical indicator"] == "Volume" and x["value"]}
        t_ = max(v_); return t_, v_[t_]
    tz, vz = _vol("Diesel /thous.t/"); ta, va = _vol("Petrol /thous.t/")
    # QA: «Импортын X% нь дизель» гэсэн шошготой тул бүх шатахууны (дизель+бензин+онгоцны түлш+мазут) импортод хуваана; өмнө нь зөвхөн дизель+бензин байсан
    _oth = 0.0                                                                      # онгоцны түлш + мазут (ижил сар)
    for _c in ("Jet fuel /thous.t/", "Mazut /thous.t/"):
        try:
            _t, _v = _vol(_c); _oth += _v if _t == tz else 0.0                      # зөвхөн ижил сартай бол нэмнэ
        except ValueError:
            pass                                                                    # цуваа байхгүй бол алгасна
    vz, va = round(vz, 1), round(va, 1)                                             # хүснэгттэй ижил 1 оронтой (1,920.5 → хоёр газар 1,921)
    FCI.update({"imp_period": tz, "imp_dz": vz, "imp_ai": va, "imp_other": round(_oth, 1),
               "imp_share": round(100 * vz / (vz + va + _oth), 1),                  # дизель ÷ нийт шатахууны импорт
               "imp_share_dz_pt": round(100 * vz / (vz + va), 1),                   # дизель ÷ (дизель + бензин) — лавлах
               "dz_yoy": round(Dy[max(Dy)], 1), "ai_yoy": round(Ay[max(Ay)], 1), "fx_yoy": round(FXy[max(FXy)], 1), "yoy_period": max(Dy),
               "note": "Олон хүчин зүйлийн шугаман регресс (2013 оноос, сар бүр): ХҮИ_жилийн % = a + b₁·дизель_жилийн % + b₂·АИ-92_жилийн % + b₃·ханш_жилийн % (хоцрогдол L сар). Хэсэг = b × одоогийн өөрчлөлт. Энэ бол статистик хамаарал — шалтгааныг батлахгүй, хувьсагчид хоорондоо хамааралтай тул тоо ойролцоо."})   # R33b: ИҮИ→ХҮИ (Хэрэглээний үнийн индекс)
    # Шатахууны нийт импорт төрлөөр (ҮСХ: бензин = бүх марк 80/92/95/98 нийлсэн, дизель, онгоцны түлш, мазут), жил бүрийн 12-р сарын хуримтлал
    TY = [("dz", "Diesel /thous.t/", "Дизель"), ("pt", "Petrol /thous.t/", "Бензин (А-80, АИ-92/95/98 нийт)"), ("jet", "Jet fuel /thous.t/", "Онгоцны түлш"), ("maz", "Mazut /thous.t/", "Мазут")]
    def _cum(c, ind):                                                               # {сар: хуримтлагдсан утга}
        return {x["time"]: float(x["value"]) for x in _im if x["Main commodities"] == c and (x["Statistical indicator"] == "Volume") == (ind == "v") and x["value"]}
    last_t = max(_cum("Diesel /thous.t/", "v"))                                     # сүүлийн сар (2026-11 г.м.)
    yrs = sorted({t[:4] for t in _cum("Diesel /thous.t/", "v")})
    IMP = {"types": [[k, n] for k, _, n in TY], "years": [], "last": last_t}
    for y_ in yrs:
        t_ = f"{y_}-12" if y_ != last_t[:4] else last_t                             # бүтэн жил эсвэл оны эхнээс
        row = {"y": y_ + ("" if t_.endswith("-12") else f" (1–{int(t_[5:])} сар)")}
        for k, c, _ in TY:
            v_, u_ = _cum(c, "v").get(t_), _cum(c, "u").get(t_)
            row[k] = round(v_, 1) if v_ is not None else None                       # мянган тонн
            row[k + "_usd"] = round(u_ / v_) if v_ and u_ else None                 # $/тонн = мянган $ ÷ мянган тонн
        IMP["years"].append(row)
    # Сар бүрийн дизель ба хүнсний инфляцын жилийн өөрчлөлт (харьцуулах график)
    fd = _grp("Food and non-alcaholic beverages")
    IMP["monthly"] = [[t, round(Dy[t], 1), fd.get(t)] for t in sorted(Dy) if t >= "2019-01"]
    FCI["imp"] = IMP
    OUT["fuel_cpi"] = FCI
    print("17. Дизель/инфляц:", {k: (v["part_dz"], v["part_ai"]) for k, v in FCI["groups"].items() if v}, "импорт дизель", FCI["imp_share"], "%")
except Exception as _e:
    print("17. Дизель/инфляц алгасав:", _e)
# ── 18. Шатахууны үнэ → бараа, ИҮИ бүлэг, салбар руу дамжих нөлөө (хоцрогдолтой) — симулятор «шатахуун X ₮ болбол юу хэзээ хэдэн % өсөх вэ» ──
try:
    import csv as _csv18                                                            # CSV унших
    _P18 = json.load(open(os.path.join(D, "explorer", "prices.json"), encoding="utf-8"))   # ҮСХ сарын дундаж үнэ (бүс × бараа)
    _ri, _gi = _P18["dims"].index("Region"), _P18["dims"].index("Goods and services")    # хэмжигдэхүүний байрлал
    _UBS = {s_["k"][_gi]: {t: v for t, v in zip(_P18["times"], s_["v"]) if v} for s_ in _P18["series"] if s_["k"][_ri] == "Ulaanbaatar city"}   # УБ-ын бараа бүрийн цуваа
    def _yy18(S):                                                                   # жилийн өөрчлөлт % (өмнөх оны мөн сартай)
        return {t: 100 * (v / S[f"{int(t[:4]) - 1}{t[4:]}"] - 1) for t, v in S.items() if S.get(f"{int(t[:4]) - 1}{t[4:]}")}
    def _sh18(t, L):                                                                # L сарын өмнөх сар
        y_, m_ = int(t[:4]), int(t[5:]) - L                                         # он, сар
        while m_ < 1: m_ += 12; y_ -= 1                                             # оны заагийг давна
        return f"{y_}-{m_:02d}"                                                     # «YYYY-MM»
    _kdz = next(k for k in _UBS if k.startswith("Diesel"))                          # дизелийн түлхүүр
    _kai = next(k for k in _UBS if k.startswith("Gasoline, AI-92"))                 # АИ-92-ын түлхүүр
    DZ18, AI18 = _yy18(_UBS[_kdz]), _yy18(_UBS[_kai])                               # шатахууны жилийн өөрчлөлт
    _fx18 = {}                                                                      # ам.долларын сарын ханш
    for row in _csv18.reader(open(os.path.join(D, "history", "fx_month.csv"), encoding="utf-8")):
        try:
            if row[2] == "USD": _fx18[row[0]] = float(row[1])                      # зөвхөн USD
        except (ValueError, IndexError): pass                                       # толгой мөр, хоосон утгыг алгасна
    FX18 = _yy18(_fx18)                                                             # ханшийн жилийн өөрчлөлт

    # R10-5: жинг гараар биш, 17-р хэсгийн ҮСХ-ны импортоос (дизель ÷ (дизель + бензин)) тооцно; «Импортын 69%» нь онгоцны түлш, мазут орсон нийт шатахуунд хуваасан тоо
    _fci = OUT.get("fuel_cpi", {})                                                  # 17-р хэсгийн импортын үр дүн (байхгүй бол хоосон)
    _wsh = _fci.get("imp_share_dz_pt")                                              # дизель ÷ (дизель + бензин), %
    MIXW = round(_wsh / 100, 2) if _wsh else 0.71                                   # шатахууны индекс дэх дизелийн жин (өгөгдөлгүй бол өмнөх 0.71)
    MIXW_SRC = (f"{_fci['imp_period'][:4]} оны 1–{int(_fci['imp_period'][5:])} сарын импортоор дизель ÷ (дизель + бензин) = {_wsh:.0f}%; "   # жингийн эх сурвалж, хугацаа
                f"онгоцны түлш, мазут оруулбал дизель нийт шатахууны импортын {_fci.get('imp_share', 0):.0f}%"
                if _wsh else "өмнө тогтоосон 0.71 (импортын өгөгдөл уншигдаагүй)")   # өгөгдөлгүй үеийн тайлбар
    MIX18 = {t: MIXW * DZ18[t] + (1 - MIXW) * AI18[t] for t in DZ18 if t in AI18}   # нэгдсэн шатахууны индекс (жилийн %)
    def _fitmix18(Y):
        """Y_t = a + b·ШатахуунИндекс_{t−L} + c·Ханш_{t−L}: дизель, бензин хоорондоо хамааралтай тул нэг индексээр тогтвортой тооцно."""
        best = None                                                                 # хамгийн сайн
        for L in range(0, 13):                                                      # 0–12 сарын хоцрогдол
            ts = sorted(t for t in Y if t >= "2013-01" and _sh18(t, L) in MIX18 and _sh18(t, L) in FX18)   # өгөгдөлтэй сарууд
            if len(ts) < 40: continue                                               # хангалтгүй
            y_ = np.array([Y[t] for t in ts]); X = np.array([[1.0, MIX18[_sh18(t, L)], FX18[_sh18(t, L)]] for t in ts])   # загварын матриц
            b_, *_ = np.linalg.lstsq(X, y_, rcond=None); res = y_ - X @ b_           # коэффициент, үлдэгдэл
            sst = ((y_ - y_.mean()) ** 2).sum()                                     # нийт хэлбэлзэл
            if sst <= 0: continue                                                   # хэлбэлзэлгүй
            r2 = 1 - (res ** 2).sum() / sst; n_ = len(ts); ar2 = 1 - (1 - r2) * (n_ - 1) / (n_ - 3)   # R², засварласан R²
            if best is None or ar2 > best[0]:                                       # сайжирвал хадгална
                se = np.sqrt(np.diag((res ** 2).sum() / (n_ - 3) * np.linalg.pinv(X.T @ X)))   # стандарт алдаа
                best = (ar2, {"beta_mix": round(float(b_[1]), 3), "beta_fx_mix": round(float(b_[2]), 3), "lag_mix": L, "r2_mix": round(float(r2), 2),
                              "a_mix": round(float(b_[0]), 3),                  # R28-2: загварын тогтмол (суурь), инфляцын таамагт ашиглана
                              "t_mix": round(float(b_[1] / se[1]) if se[1] > 0 else 0.0, 1),
                              "t_fx_mix": round(float(b_[2] / se[2]) if se[2] > 0 else 0.0, 1)})   # R12-2: ханшийн коэффициентын t-статистик
        if best is None: return None                                                # загваргүй
        m_ = best[1]; m_["weak_mix"] = bool(m_["r2_mix"] < 0.15 or abs(m_["t_mix"]) < 2)   # сул эсэх
        return m_                                                                   # буцаана
    def _fit18(Y):
        """Y_t = a + b_dz·Дизель_{t−L} + b_ai·АИ92_{t−L} + b_fx·Ханш_{t−L}; L=0..12-оос засварласан R² хамгийн өндрийг сонгоно."""
        best = None                                                                 # хамгийн сайн загвар
        for L in range(0, 13):                                                      # 0–12 сарын хоцрогдол
            ts = sorted(t for t in Y if t >= "2013-01" and all(_sh18(t, L) in S_ for S_ in (DZ18, AI18, FX18)))   # бүх хувьсагчтай сарууд
            if len(ts) < 40: continue                                               # 40-өөс цөөн ажиглалттай бол итгэлгүй
            y_ = np.array([Y[t] for t in ts])                                       # хамааран хувьсагч
            X = np.array([[1.0, DZ18[_sh18(t, L)], AI18[_sh18(t, L)], FX18[_sh18(t, L)]] for t in ts])   # тогтмол + дизель + бензин + ханш
            b_, *_ = np.linalg.lstsq(X, y_, rcond=None)                             # хамгийн бага квадратын арга
            res = y_ - X @ b_                                                       # үлдэгдэл
            n_, k_ = len(ts), X.shape[1]                                            # ажиглалт, параметрийн тоо
            sst = ((y_ - y_.mean()) ** 2).sum()                                     # нийт хэлбэлзэл
            if sst <= 0: continue                                                   # хэлбэлзэлгүй цуваа
            r2 = 1 - (res ** 2).sum() / sst                                         # R²
            ar2 = 1 - (1 - r2) * (n_ - 1) / (n_ - k_)                               # засварласан R²
            if best is None or ar2 > best[0]:                                       # сайжирвал хадгална
                s2 = (res ** 2).sum() / (n_ - k_)                                   # үлдэгдлийн дисперс
                se = np.sqrt(np.diag(s2 * np.linalg.pinv(X.T @ X)))                 # коэффициентын стандарт алдаа
                tt = [float(b_[i] / se[i]) if se[i] > 0 else 0.0 for i in range(k_)]   # t-статистик
                best = (ar2, {"beta_dz": round(float(b_[1]), 3), "beta_ai": round(float(b_[2]), 3), "beta_fx": round(float(b_[3]), 3),
                              "lag": L, "r2": round(float(r2), 2), "adj_r2": round(float(ar2), 2), "n": n_,
                              "t_dz": round(tt[1], 1), "t_ai": round(tt[2], 1), "t_fx": round(tt[3], 1)})   # үр дүн
        if best is None: return None                                                # загвар гараагүй
        r = best[1]                                                                 # сонгосон загвар
        m_ = _fitmix18(Y)                                                           # нэгдсэн шатахууны индексийн тогтвортой загвар
        if m_: r.update(m_)                                                         # beta_mix, lag_mix, r2_mix, t_mix, beta_fx_mix
        r["beta_fuel"] = round(r["beta_dz"] + r["beta_ai"], 3)                     # дизель, бензин хоёулаа ижил % өсвөл нийт нөлөө
        r["weak"] = bool(r["r2"] < 0.15 or max(abs(r["t_dz"]), abs(r["t_ai"])) < 2 or max(abs(r["beta_dz"]), abs(r["beta_ai"])) > 3)   # сул/хэт том бол тэмдэглэнэ
        return r                                                                    # буцаана

    # Барааны монгол нэр, бүлэг (OUT["goods"]-ийн нэрийг давуу ашиглана)
    _NM18 = {"Apples": ("Алим, шар, импорт (кг)", "food"), "Beef, with bones": ("Үхрийн мах, ястай (кг)", "food"), "Beef, without bones": ("Үхрийн мах, цул (кг)", "food"),
             "Beer": ("Шар айраг, 0.5 л", "nonfood"), "Bread": ("Талх (ширхэг)", "food"), "Cabbage": ("Байцаа, импорт (кг)", "food"),
             "Canteen food": ("Гуанзны хоол", "service"), "Carrots": ("Лууван, импорт (кг)", "food"), "Cement": ("Цемент (уут)", "material"),
             "Chicken": ("Тахианы гуя, импорт (кг)", "food"), "Cigarettes, domestic": ("Тамхи, дотоод", "nonfood"), "Cigarettes, imported": ("Тамхи, импорт", "nonfood"),
             "Dishwashing": ("Аяга угаагч шингэн, 500 мл", "nonfood"), "Dried grapes": ("Үзэм, импорт (кг)", "food"), "Egg": ("Өндөг (ширхэг)", "food"),
             "Flour, first grade": ("Гурил, 1-р зэрэг (кг)", "food"), "Flour, second grade": ("Гурил, 2-р зэрэг (кг)", "food"), "Fuelwood": ("Түлээ (шуудай)", "material"),
             "Garlic": ("Сармис, импорт (ширхэг)", "food"), "Goat meat": ("Ямааны мах (кг)", "food"), "Horse meat": ("Адууны мах (кг)", "food"),
             "Laundry soap": ("Угаалгын саван", "nonfood"), "Matches": ("Шүдэнз, 10 хайрцаг", "nonfood"), "Mens haircuts": ("Эрэгтэй үсчин", "service"),
             "Milk, cows": ("Үнээний сүү (л)", "food"), "Milk, packed": ("Савласан сүү, 1 л", "food"), "Millet": ("Шар будаа, импорт (кг)", "food"),
             "Mutton": ("Хонины мах, ястай (кг)", "food"), "Onion": ("Сонгино, импорт (кг)", "food"), "Orange": ("Жүрж, импорт (кг)", "food"),
             "Potato": ("Төмс (кг)", "food"), "Rice": ("Будаа, цагаан будаа (кг)", "food"), "Soap": ("Гоо сайхны саван", "nonfood"),
             "Sugar": ("Элсэн чихэр (кг)", "food"), "Sweet pepper": ("Чинжүү, импорт (кг)", "food"), "Tomatoes": ("Улаан лооль, импорт (кг)", "food"),
             "Vegetable oil": ("Ургамлын тос (1 л)", "food"), "Vodka": ("Архи, 0.75 л", "nonfood"), "Washing powder": ("Угаалгын нунтаг, 800 г", "nonfood"),
             "Womens haircuts": ("Эмэгтэй үсчин, энгийн", "service"), "Yogurt": ("Тараг, 1 л", "food")}
    _OG18 = {g["key"]: g["name"] for g in OUT.get("goods", []) if g.get("group") != "fuel"}   # 3-р хэсгийн монгол нэрс
    def _unit18(en):                                                                # англи нэрээс нэгж
        e_ = en.lower()                                                             # жижиг үсэг
        for w_, u_ in (("0.5 litre", "₮/0.5 л"), ("0.75 litre", "₮/0.75 л"), ("kg", "₮/кг"), ("litre", "₮/л"), ("pieces", "₮/ширхэг"), ("bag", "₮/уут"), ("sack", "₮/шуудай"), ("500 ml", "₮/500 мл"), ("800 g", "₮/800 г"), ("bulb", "₮/ширхэг"), ("box", "₮/багц")):
            if w_ in e_: return u_                                                  # таарсан нэгж
        return "₮"                                                                  # тодорхойгүй бол зөвхөн ₮
    FP = {"goods": [], "groups": [], "sectors": []}                                 # гаралт
    for en, S in sorted(_UBS.items()):                                              # УБ-ын бараа бүрээр
        if en in (_kdz, _kai) or len(S) < 30: continue                              # шатахууныг өөрийг нь болон богино цувааг алгасна
        pk = max((p_ for p_ in _NM18 if en.startswith(p_)), key=len, default=None)  # хамгийн урт таарах угтвар
        if pk is None: continue                                                     # нэр мэдэгдэхгүй бол алгасна
        mn = next((v_ for k_, v_ in _OG18.items() if en.startswith(k_)), _NM18[pk][0])   # монгол нэр
        r = _fit18(_yy18(S))                                                        # регресс
        if r is None: continue                                                      # загвар гараагүй
        if r.get("beta_fx_mix") is not None:                                        # R12-2: ханшийн коэффициентын утга, найдвартай эсэх
            _imp = "импорт" in mn.lower()                                           # импортын бараа эсэх (нэрээр)
            _bfx, _tfx = r["beta_fx_mix"], r.get("t_fx_mix", 0.0)                   # ханшийн b, t
            r["fx_wrong_sign"] = bool(_imp and _bfx < 0)                            # төгрөг сулрахад импортын бараа хямдрах = эдийн засгийн утгагүй тэмдэг
            r["fx_weak"] = bool(_bfx < 0 or abs(_tfx) < 2)                          # ханшийн коэффициент сөрөг эсвэл статистикийн хувьд сул
            r["fx_beta_neg"] = bool(_bfx < 0)                                       # R42-3: ханшийн β сөрөг (β-г өөрчлөхгүй, зөвхөн тэмдэг) → UX «⚠ ханш, шатахуун хамт хөдөлсөн»
            if _bfx < 0:                                                            # R42-3: сөрөг бол уншигчид харуулах шалтгаан
                r["fx_beta_neg_why"] = (f"Ханшийн β {_bfx:+.3f} (t {_tfx:+.1f}) сөрөг: шатахуунтай хамт регрессэд орсон тул «шатахуун тогтмол үеийн ханшийн үлдэгдэл»; "   # R42-3: тайлбар
                                        "дизелийн импортын үнэ = доллар × ханш тул ханш, шатахуун хамт хөдөлдөг — «төгрөг суларвал хямдарна» гэсэн шалтгаан биш.")
            if r["fx_wrong_sign"] and not r.get("weak_mix"):                        # симуляторт харагддаг мөр байвал
                r["weak_mix"] = True                                                # «сул» болгож нууна → «Хамгийн их нөлөөтэй бараа»-д орохгүй
                r["weak_why"] = f"⚠ импортын бараа боловч ханшийн коэффициент сөрөг ({_bfx:+.2f}, t {_tfx:+.1f}) — төгрөг сулрахад хямдрахгүй тул загвар найдваргүй"   # шалтгаан
        tl = max(S)                                                                 # сүүлийн сар
        FP["goods"].append({"key": en, "name": mn, "group": _NM18[pk][1], **r, "last": round(S[tl]), "period": tl, "unit": _unit18(en)})   # нэмнэ
        _og = max((g for g in OUT.get("goods", []) if en.startswith(g["key"]) and g.get("group") != "fuel"), key=lambda g: len(g["key"]), default=None)   # N3: «Үнэ» табын ижил бараа
        if _og and _og.get("base") == "week" and _og.get("week") is not None:   # тэнд «Одоо» = долоо хоногийн үнэ бол
            FP["goods"][-1].update(week=_og["week"], week_date=_og["week_date"])   # симулятор ч мөн ижил үнээс эхэлнэ
            if round(_og["week"]) == FP["goods"][-1]["last"]:                 # R43-8: долоо хоногийн үнэ = сарын дундаж (₮-өөр бүхэлтгэсэн)
                FP["goods"][-1].update(week_stale=True,                         # R43-8: UX 2 өөр хэмжилт мэт харуулахгүй
                                       week_stale_note=f"{mn_d(_og['week_date'])} долоо хоногийн үнэ {tl} сарын дундажтай яг ижил ({FP['goods'][-1]['last']:,}₮) — тухайн долоо хоногт шинэ хэмжилт ороогүй байж болзошгүй ⚠")   # R43-8: тайлбар (шалтгааныг баталгаажуулаагүй)
        _g = FP["goods"][-1]                                                    # R31-5: «Одоо» баганын үнэ аль төрлийнх вэ
        if _g.get("week") is not None:                                          # долоо хоногийн үнэ байвал
            _g.update(now_price=_g["week"], now_kind="7 хоногийн", now_date=_g["week_date"],   # үнэ, төрөл, огноо
                      now_label=f"{mn_d(_g['week_date'])} долоо хоногийн үнэ (ҮСХ, УБ); {tl} сарын дундаж {_g['last']:,}₮")   # уншигчид харуулах шошго
        else:                                                                   # зөвхөн сарын дундаж байвал
            _g.update(now_price=_g["last"], now_kind="сарын дундаж", now_date=tl,   # үнэ, төрөл, сар
                      now_label=f"{tl} сарын дундаж үнэ (ҮСХ, УБ)")             # шошго
    _cg18 = list(_csv18.DictReader(open(os.path.join(D, "stats", "cpi_groups.csv"), encoding="utf-8-sig")))   # ИҮИ бүлгүүд
    def _grp18(n):                                                                  # бүлгийн жилийн инфляц (шинэ суурь давамгайлна)
        o = {}                                                                      # {сар: %}
        for b in ("2015=100", "2020=100", "2023=100"):                              # хуучнаас шинэ рүү давхарлана
            for x in _cg18:
                if x["Group"] == n and x["Reference year"] == b and x["value"]: o[x["time"]] = float(x["value"])   # утгатай мөр
        return o                                                                    # буцаана
    GMN18 = {"Overall index": "Нийт инфляц", "Food and non-alcaholic beverages": "Хүнс, ундаа", "Alcoholic beverages and tobacco": "Согтууруулах ундаа, тамхи",
             "Clothing, footwear and cloth": "Хувцас, гутал, бөс", "Housing, water, electricity and fuels": "Орон сууц, ус, цахилгаан, түлш",
             "Furnishings, household equipment and tools": "Тавилга, гэр ахуйн бараа", "Health, medical care and services": "Эрүүл мэнд",
             "Transport": "Тээвэр", "Communication": "Холбоо", "Recreation and culture": "Амралт, соёл", "Education services": "Боловсрол",
             "Restaurants and hotels": "Ресторан, зочид буудал", "Insurance and financial services": "Даатгал, санхүүгийн үйлчилгээ",
             "Miscellaneous goods and services": "Бусад бараа, үйлчилгээ"}               # ИҮИ бүлгийн монгол нэр
    for en, mn in GMN18.items():                                                    # бүлэг бүрээр
        cs = _grp18(en)                                                             # цуваа
        r = _fit18(cs) if cs else None                                              # регресс
        if r is None: continue                                                      # өгөгдөлгүй
        if r.get("beta_fx_mix") is not None:                                        # R12-2: бүлгийн ханшийн коэффициент найдвартай эсэх (нуухгүй, зөвхөн тэмдэг)
            r["fx_weak"] = bool(r["beta_fx_mix"] < 0 or abs(r.get("t_fx_mix", 0.0)) < 2)   # сөрөг эсвэл t < 2
            r["fx_beta_neg"] = bool(r["beta_fx_mix"] < 0)                           # R42-3: бүлгийн ханшийн β сөрөг (жнь Хүнс) — β хэвээр, зөвхөн тэмдэг
        tl = max(cs)                                                                # сүүлийн сар
        FP["groups"].append({"key": en, "name": mn, "group": "cpi", **r, "last": round(cs[tl], 1), "period": tl, "unit": "% (жилийн)"})   # «last» = одоогийн жилийн инфляц
    # ҮҮИ (үйлдвэрлэгчийн үнэ) — файл байвал дэд салбар бүрийг «салбар» болгоно
    ISIC18 = {"Overall index": "нийт",                                              # ҮАНАС (ISIC) дэд салбарын албан монгол нэр (ҮСХ)
              "Electricity, gas, steam and air conditioning supply": "Цахилгаан, хий, уур, агааржуулалтын хангамж",   # D салбар
              "Extraction of crude petroleum and natural gas": "Түүхий газрын тос, байгалийн хий олборлолт",   # B06
              "Manufacture of basic metals": "Үндсэн металл үйлдвэрлэл",            # C24
              "Manufacture of beverages /included alcohol drinks/": "Ундаа үйлдвэрлэл (согтууруулах ундаа орно)",   # C11
              "Manufacture of chemicals and chemical products": "Хими, химийн бүтээгдэхүүн үйлдвэрлэл",   # C20
              "Manufacture of coke and refined petroleum products": "Кокс, газрын тосны боловсруулсан бүтээгдэхүүн үйлдвэрлэл",   # C19
              "Manufacture of food products": "Хүнсний бүтээгдэхүүн үйлдвэрлэл",    # C10
              "Manufacture of furniture": "Тавилга үйлдвэрлэл",                     # C31
              "Manufacture of leather and related products": "Арьс шир, түүгээр хийсэн бүтээгдэхүүн үйлдвэрлэл",   # C15
              "Manufacture of other non-metallic mineral products": "Металл бус бусад эрдэс бүтээгдэхүүн үйлдвэрлэл",   # C23
              "Manufacture of paper and paper products": "Цаас, цаасан бүтээгдэхүүн үйлдвэрлэл",   # C17
              "Manufacture of pharmaceuticals, medicinal chemical and botanical products": "Эм, эмийн бүтээгдэхүүн үйлдвэрлэл",   # C21
              "Manufacture of rubber and plastics products": "Резин, хуванцар бүтээгдэхүүн үйлдвэрлэл",   # C22
              "Manufacture of textiles": "Нэхмэлийн үйлдвэрлэл",                    # C13
              "Manufacture of tobacco products": "Тамхи үйлдвэрлэл",                # C12
              "Manufacture of wearing apparel": "Хувцас үйлдвэрлэл",                # C14
              "Manufacture of wood and of products of wood and cork, except furniture; manufacture of articles of straw and plaiting materials": "Мод, модон бүтээгдэхүүн үйлдвэрлэл (тавилгаас бусад)",   # C16
              "Manufacturing": "Боловсруулах үйлдвэрлэл",                           # C салбар
              "Mining and quarrying": "Уул уурхай, олборлолт",                       # B салбар
              "Mining of coal and lignite": "Нүүрс олборлолт",                       # B05
              "Mining of metal ores": "Металлын хүдэр олборлолт",                    # B07
              "Mining support service activities": "Уул уурхайн туслах үйл ажиллагаа",   # B09
              "Other manufacturing": "Бусад боловсруулах үйлдвэрлэл",               # C32
              "Other mining and quarrying": "Бусад ашигт малтмал олборлолт",        # B08
              "Printing and reproduction of recorded media": "Хэвлэх, бичлэг хувилах",   # C18
              "Remediation activities and other waste management service": "Цэвэрлэх, хог хаягдлын бусад үйлчилгээ",   # E39
              "Water collection, treatment and supply": "Ус цуглуулах, цэвэршүүлэх, түгээх",   # E36
              "Water supply, sewerage, waste management and remediation activities": "Усан хангамж; бохир ус, хог хаягдлын менежмент",   # E салбар
              "Air transport": "Агаарын тээвэр", "Land transport": "Хуурай замын тээвэр",   # H51, H49
              "Postal and courier activities": "Шуудан, шуурхай шуудан", "Rail transport": "Төмөр замын тээвэр",   # H53, H49.1
              "Warehousing and support activities for transportatio": "Агуулах, тээврийн туслах үйл ажиллагаа",   # H52 (ҮСХ-д нэр тасарсан)
              "Water transport": "Усан тээвэр"}                                      # H50
    ISKIP18 = {"Electricity, gas, steam and air conditioning"}                    # «…supply»-тай давхардсан цуваа (ижил салбар) — нэгийг л үлдээнэ
    for fn18, lbl18 in (("ppi_industry", "Аж үйлдвэр"), ("ppi_transport", "Тээвэр")):
        p_ = os.path.join(D, "stats", fn18 + ".csv")                                # файлын зам
        if not os.path.exists(p_): continue                                         # байхгүй бол алгасна
        rows = [x for x in _csv18.DictReader(open(p_, encoding="utf-8-sig")) if x.get("value") not in (None, "")]   # утгатай мөрүүд
        if not rows: continue                                                       # хоосон файл
        for x in rows: x["time"] = x["time"].strip().replace(".", "-")             # R37: ҮСХ «2026.02» гэж цэгтэй бичсэн мөрийг «2026-02» болгоно (max() 2026.02-ыг сүүлийнх гэж сонгохгүй)
        dims = [c for c in rows[0] if c not in ("time", "value")]                   # хэмжигдэхүүний баганууд
        _YOY18 = re.compile(r"same period of (?:the )?previous year|өмнөх оны мөн үе", re.I)   # R37: зөвхөн «өмнөх оны мөн үе» (жилийн %) — «(the) end of (the) previous year» (оны эхнээс) биш; «the» байж болно
        base_d = next((c for c in dims if any(_YOY18.search(x[c]) for x in rows)), None)   # харьцуулах үеийн багана
        if base_d:                                                                  # өмнөх оны мөн үетэй харьцуулсныг сонгоно
            bv = next(v_ for v_ in sorted({x[base_d] for x in rows}) if _YOY18.search(v_))   # R37: тэр утга (яг жилийн харьцуулалт)
            rows = [x for x in rows if x[base_d] == bv]                             # шүүнэ
        mom = base_d is None and any(re.search(r"previous month|өмнөх сар", x[c], re.I) for c in dims for x in rows[:200])   # зөвхөн сарын өөрчлөлт эсэх
        sub_d = max((c for c in dims if c != base_d), key=lambda c: len({x[c] for x in rows}), default=None)   # дэд салбарын багана (олон утгатай)
        if sub_d and len({x[sub_d] for x in rows}) < 2: sub_d = None                # ганц утгатай бол дэд салбаргүй гэж үзнэ
        other = [c for c in dims if c not in (base_d, sub_d)]                       # бусад багана
        for c in other:                                                             # бусад баганыг хамгийн түгээмэл утгаар нь тогтооно
            top = max({x[c] for x in rows}, key=lambda v_: sum(1 for x in rows if x[c] == v_))   # түгээмэл утга
            rows = [x for x in rows if x[c] == top]                                 # шүүнэ
        for sv in sorted({x[sub_d] for x in rows}) if sub_d else [None]:            # дэд салбар бүрээр
            if sv in ISKIP18 and any(x[sub_d] == sv + " supply" for x in rows): continue   # давхардсан цувааг алгасна
            ser = {x["time"][:7]: float(x["value"]) for x in rows if (sub_d is None or x[sub_d] == sv)}   # {сар: утга}
            if len(ser) < 40: continue                                              # богино цуваа
            if np.median(list(ser.values())) > 50: ser = {t: v - 100 for t, v in ser.items()}   # индекс (100 = суурь) бол % өөрчлөлт болгоно
            if mom:                                                                 # сарын өөрчлөлтийг 12 сараар нийлүүлж жилийн % болгоно
                ser = {t: 100 * (np.prod([1 + ser[_sh18(t, i)] / 100 for i in range(12)]) - 1) for t in ser if all(_sh18(t, i) in ser for i in range(12))}
            r = _fit18(ser)                                                         # регресс
            if r is None: continue                                                  # загвар гараагүй
            tl = max(ser)                                                           # сүүлийн сар
            FP["sectors"].append({"key": f"{fn18}:{sv}", "name": f"{lbl18}: {ISIC18.get(sv, sv)}" if sv else lbl18, "group": "ppi", **r,
                                  "last": round(float(ser[tl]), 1), "period": tl, "unit": "% (жилийн)"})   # «last» = одоогийн ҮҮИ өөрчлөлт
    _fn = OUT.get("fuel_now", {})                                                   # одоогийн (долоо хоногийн) шатахууны үнэ
    _ta, _td = max(_UBS[_kai]), max(_UBS[_kdz])                                     # сарын сүүлийн утгын сар
    FP["base"] = {"ai92": _fn.get("ai92", {}).get("price") or round(_UBS[_kai][_ta]),   # АИ-92 одоогийн үнэ
                  "dt": _fn.get("diesel", {}).get("price") or round(_UBS[_kdz][_td]),   # дизель одоогийн үнэ
                  "date": _fn.get("ai92", {}).get("since") or f"{_ta}-15",            # огноо
                  "src": _fn.get("ai92", {}).get("src") or "ҮСХ, сарын дундаж үнэ (УБ)",   # эх сурвалж
                  "ai92_month": round(_UBS[_kai][_ta]), "dt_month": round(_UBS[_kdz][_td]), "month": _ta}   # харьцуулах сарын дундаж
    _ok = [g for g in FP["goods"] if g["r2"] >= 0.15]                               # хангалттай тайлбарлах чадвартай бараа
    FP["top_dz"] = [{"key": g["key"], "name": g["name"], "beta_dz": g["beta_dz"], "beta_mix": g.get("beta_mix"), "lag": g.get("lag_mix", g["lag"]), "r2": g.get("r2_mix", g["r2"])}
                    for g in sorted([g for g in FP["goods"] if not g.get("weak_mix", True)], key=lambda g: -g.get("beta_mix", 0))[:10]]   # нэгдсэн шатахууны индексээр хамгийн мэдрэг 10 бараа
    FP["mix_w"] = MIXW                                                              # индекс дэх дизелийн жин
    # R31-5: «Одоо» баганад хэдэн бараа долоо хоногийн, хэдэн нь сарын дундаж үнэтэй вэ
    _nw = [g for g in FP["goods"] if g.get("now_kind") == "7 хоногийн"]           # долоо хоногийн үнэтэй бараа
    _nwd = max((g["now_date"] for g in _nw), default=None)                          # хамгийн сүүлийн долоо хоног
    _nmp = max((g["now_date"] for g in FP["goods"] if g.get("now_kind") == "сарын дундаж"), default=None)   # сарын дунджийн сар
    FP["now_note"] = (f"«Одоо» = ҮСХ-ны долоо хоногийн үнэ ({_nwd}, {len(_nw)} бараа — ҮСХ долоо хоног бүр цөөн барааг л хэмждэг), "   # хүснэгтийн тайлбар
                      f"бусад {len(FP['goods']) - len(_nw)} барааны хувьд {_nmp} сарын дундаж үнэ (УБ). Таамаг үнэ «Одоо» баганын үнээс бодогдоно.")
    # R31-7: хугацааны графикийн дүрэм — загвар ЖИЛИЙН өөрчлөлтийг жилийн өөрчлөлттэй холбодог (суурь нөлөө)
    FP["tl_rule"] = {"window": 12,                                                  # нөлөө жилийн инфляцад үлдэх сарын тоо
                     "text": ("Шатахуун нэг удаа өсөөд тогтвол үнэ өндөр хэвээр үлдэнэ, харин ЖИЛИЙН инфляцад нэмэгдэх нөлөө зөвхөн L сараас L + 12 сар хүртэл (12 сар) байна: "   # уншигчид
                              "12 сарын дараа «шатахууны жилийн өөрчлөлт» 0 болж, загварын нөлөө ч 0 болно (суурь нөлөө). "
                              "Томьёо: сар k-ийн нөлөө = β × Δ% (L ≤ k < L + 12), бусад үед 0."),
                     "pending_note": "12-р сард болсон шатахууны бууралт (fuel_cpi_pending.total_pp) нь хэрэглэгчийн оруулсан хувилбараас тусдаа — графикт тусдаа шугамаар харуулна."}   # 12-р сарын бууралт
    # R31-6: шатахууны үнийн алхам бүр ҮСХ-ны долоо хоногийн албан үнээр (УБ) — «3,590 − 600 ≠ 2,850»-ийн дунд байсан өөрчлөлтийг харуулна
    _steps = {}                                                                     # {түлш: [алхам, ...]}
    for _fg in OUT.get("goods", []):                                                # 3-р хэсгийн бараа
        if _fg.get("group") != "fuel" or not _fg.get("wk_hist"): continue          # зөвхөн долоо хоногийн цуваатай шатахуун
        _h = _fg["wk_hist"]                                                         # [[огноо, үнэ], ...]
        _steps[_fg["key"]] = {"name": _fg["name"], "first": _h[0],                  # нэр, цувааны эхний долоо хоног
                              "steps": [{"date": _h[i][0], "prev_date": _h[i - 1][0], "from": _h[i - 1][1], "to": _h[i][1],   # өөрчлөгдсөн долоо хоног, өмнөх
                                         "change": round(_h[i][1] - _h[i - 1][1])} for i in range(1, len(_h)) if _h[i][1] != _h[i - 1][1]]}   # өөрчлөлт ₮
    if _steps:
        _ai = next((v for k, v in _steps.items() if "92" in k and "Euro" not in k), None)   # энгийн АИ-92
        _txt = None                                                                 # АИ-92-ын тайлбар
        if _ai and _ai["steps"]:
            _mn31 = lambda v: f"{v:+,}₮".replace("-", "−")                          # жинхэнэ хасах тэмдэгтэй ₮
            _chain = "".join(f" → {s_['to']:,.0f}₮ ({s_['date']}, {_mn31(s_['change'])})" for s_ in _ai["steps"])   # алхам бүр
            _txt = f"ҮСХ-ны долоо хоногийн үнэ (УБ): АИ-92 {_ai['first'][1]:,.0f}₮ ({_ai['first'][0]}){_chain}."   # гинжин тайлбар
            _dn = [s_ for s_ in _ai["steps"] if s_["change"] < 0]                     # бууралтууд
            if len(_dn) >= 2:                                                       # 12-р сарын бууралтаас өмнө өөр бууралт байсан бол
                _tot = sum(s_["change"] for s_ in _dn)                              # нийт бууралт ₮
                _txt += (f" Хоёр бууралт: {', '.join(f'{s_['prev_date']}…{s_['date']} {_mn31(s_['change'])}' for s_ in _dn)} = нийт {_mn31(_tot)}; "   # дунд нь байсан бууралт
                         f"тиймээс «{_dn[0]['from']:,.0f} − {abs(_dn[-1]['change']):,} = {_dn[0]['from'] - abs(_dn[-1]['change']):,.0f}» биш, "
                         f"{_dn[0]['from']:,.0f} − {abs(_tot):,} = {_dn[0]['from'] + _tot:,.0f}₮. "
                         "Яам/мэдээний тоо (10.30-нд 3,590₮, 12.07-нд 2,850₮) ҮСХ-ны хэмжилтээс ≈10₮ зөрж болно ⚠.")   # 3,590 = АҮЭБЯ-ны 2026.10.30-ны импортын мэдээ (template-д холбоостой), 2,850 = fuel_now.json
        OUT["fuel_steps"] = {"fuels": _steps, "ai92_note": _txt, "src": "ҮСХ (1212.mn), шатахууны долоо хоногийн үнэ, Улаанбаатар"}   # гаралт
    # N2: шатахуун → нийт инфляцын НЭГ каноник тоо = нэгдсэн шатахууны индексийн загвар (симуляторынх)
    _ov = next((g for g in FP["groups"] if g["key"] == "Overall index"), None)      # нийт инфляцын мөр
    if _ov and _ov.get("beta_mix") is not None:
        _b, _L = _ov["beta_mix"], _ov["lag_mix"]                                    # индексийн коэффициент, хоцрогдол (сар)
        _bai = OUT.get("fuel", {}).get("beta"); _bdz = OUT.get("diesel", {}).get("reg", {}).get("beta")   # Brent×ханш → АИ-92 / дизель мэдрэмж
        OUT["fuel_cpi_canon"] = {"both10": round(_b * 10, 1),                       # дизель + бензин хоёулаа 10% → пп
                                 "dz10": round(_b * MIXW * 10, 1),                  # зөвхөн дизель 10% → пп
                                 "ai10": round(_b * (1 - MIXW) * 10, 1),            # зөвхөн бензин 10% → пп
                                 "brent10": round(_b * (MIXW * _bdz + (1 - MIXW) * _bai) * 10, 1) if _bai is not None and _bdz is not None else None,   # Brent 10% → шатахуун → инфляц
                                 "lag": _L, "r2": _ov.get("r2_mix"), "mix_w": MIXW, "beta": _b,   # хоцрогдол, R², жин
                                 "old_ai10": OUT.get("fuel", {}).get("cpi_per_10"), "old_dz10": OUT.get("diesel", {}).get("cpi_per_10"),   # хуучин нэг түлшний регресс (харьцуулах)
                                 "infl_fuel10": OUT.get("inflation", {}).get("per_fuel10"), "infl_lag": 3}   # инфляцын таамгийн загварын коэффициент (АИ-92 төлөөлөл, 3 сар)
    # R22-1: 12-р сарын шатахууны бууралт (11-р сарын дундаж → одоогийн үнэ) аль хэдийн болсон ч ХҮИ-д хараахан ороогүй нөлөө
    #   индекс % = жин × дизель % + (1 − жин) × бензин %; бүлгийн пп = b_индекс (симуляторынх) × индекс %
    _bs = FP["base"]                                                                # одоогийн ба 11-р сарын дундаж үнэ (fuel_pass.base)
    _bg = {g["key"]: g.get("beta_mix") for g in FP["groups"]}                       # бүлэг бүрийн b_индекс
    _bf, _bt = _bg.get("Food and non-alcaholic beverages"), _bg.get("Transport")    # хүнс, тээврийн b_индекс
    if _ov and _ov.get("beta_mix") is not None and _bs.get("ai92_month") and _bs.get("dt_month") and _bf is not None and _bt is not None:
        _pa = (_bs["ai92"] / _bs["ai92_month"] - 1) * 100                           # АИ-92-ын өөрчлөлт %, 11-р сарын дунджаас
        _pd = (_bs["dt"] / _bs["dt_month"] - 1) * 100                               # дизелийн өөрчлөлт %
        _pi = MIXW * _pd + (1 - MIXW) * _pa                                         # нэгдсэн шатахууны индексийн өөрчлөлт %
        _mn = lambda v: f"{v:+.1f}".replace("-", "−")                               # «≈»-ийн дараах тоонд жинхэнэ хасах тэмдэг
        OUT["fuel_cpi_pending"] = {"ai92_pct": round(_pa, 1), "diesel_pct": round(_pd, 1), "idx_pct": round(_pi, 1),   # үнийн өөрчлөлт
                                   "total_pp": round(_ov["beta_mix"] * _pi, 1),     # нийт инфляцад, пп
                                   "food_pp": round(_bf * _pi, 1), "transport_pp": round(_bt * _pi, 1),   # хүнс, тээвэрт, пп
                                   "base_month": _bs["month"], "price_date": _bs["date"],   # харьцуулсан сар, одоогийн үнийн огноо
                                   "ai92_base": _bs["ai92_month"], "diesel_base": _bs["dt_month"], "ai92_now": _bs["ai92"], "diesel_now": _bs["dt"],   # орц үнэ ₮/л
                                   "mix_w": MIXW, "b_total": _ov["beta_mix"], "b_food": _bf, "b_transport": _bt,   # хэрэглэсэн коэффициент (симуляторынх)
                                   "lag_total": _ov.get("lag_mix"),                 # нийт инфляцын хоцрогдол, сар
                                   "note": (f"{mn_d(_bs['month'])} дундаж үнээс {_bs['date']} хүртэл шатахуун хямдарсан (дизель {_pd:+.1f}%, АИ-92 {_pa:+.1f}%) нь ХҮИ-д хараахан ороогүй; "   # тайлбар
                                            f"тооцоолуурын коэффициентоор үнэ хэвээр бол инфляцыг нийт ≈{_mn(_ov['beta_mix'] * _pi)} пп, хүнс {_bf * _pi:+.1f}, тээвэр {_bt * _pi:+.1f} пп өөрчилнө (статистик хамаарал, ойролцоо).")}   # R42-9: «симуляторын» → «тооцоолуурын»
    # R28-2: Нүүрний инфляцын таамгийг Үнэ табын НЭГ загвараар (нэгдсэн шатахууны индекс + ханш, fuel_cpi_canon) дахин бодно
    #   загвар = a + b_индекс × шатахууны индексийн 12 сарын % + b_ханш × ханшийн 12 сарын %; таамаг = (одоогийн + загвар) ÷ 2
    _I0 = OUT.get("inflation")                                                      # 8-р хэсгийн хуучин (АИ-92, 3 сар) таамаг
    _fsc = (OUT.get("fuel", {}).get("scenarios") or [{}])[0].get("price")           # АИ-92-ын 12 сарын төв таамаг ₮ (Brent өөрчлөгдөхгүй)
    _dsc = OUT.get("diesel", {}).get("central", {}).get("price")                    # дизелийн 12 сарын төв таамаг ₮ (татвар буцаахгүй)
    if _I0 and _ov and _ov.get("a_mix") is not None and _ov.get("beta_fx_mix") is not None and _fsc and _dsc and _bs.get("ai92_month") and _bs.get("dt_month"):
        _a, _b, _bx = _ov["a_mix"], _ov["beta_mix"], _ov["beta_fx_mix"]            # Үнэ табын загварын тогтмол, шатахуун, ханшийн коэффициент
        _fa = (_fsc / _bs["ai92_month"] - 1) * 100                                  # АИ-92: 11-р сарын дунджаас (ХҮИ-д орсон) 12 сарын таамаг хүртэл, %
        _fd = (_dsc / _bs["dt_month"] - 1) * 100                                    # дизель: мөн адил, %
        _fi = MIXW * _fd + (1 - MIXW) * _fa                                         # нэгдсэн шатахууны индексийн өөрчлөлт, %
        _cx, _cf = _bx * FC, _b * _fi                                               # ханшийн ба шатахууны хэсэг, пп
        _mv = _a + _cx + _cf                                                        # загварын утга, %
        _fc = 0.5 * pi + 0.5 * _mv                                                  # таамаг = одоогийн ба загварын дундаж (инфляц аажим буурдаг)
        _co = 0.5 * (pi - _mv)                                                      # удаашрал (инерц) = одоогийн инфляцын «үлдэх» хагас − загварын хагас
        assert abs(_a + _cx + _cf + _co - _fc) < 1e-9, "инфляцын хэсгүүдийн нийлбэр таамагтай тэнцэхгүй"   # A + B + C + D = нийт (бүхэлтгэхээс өмнө)
        from decimal import Decimal as _Dc, ROUND_HALF_UP as _HU                    # уншигч гараар бодоход таарах «5 бол дээш» бүхэлтгэл
        _r1u = lambda v: float(_Dc(str(round(v, 6))).quantize(_Dc("0.1"), rounding=_HU))   # 1 оронтой, 5 бол дээш
        _ra, _rx, _rf = _r1u(_a), _r1u(_cx), _r1u(_cf)                              # харагдах 3 хэсэг
        _rm = _r1u(_ra + _rx + _rf)                                                 # харагдах загварын утга = харагдах 3 хэсгийн нийлбэр
        _rc = _r1u((pi + _rm) / 2)                                                  # харагдах таамаг = (одоогийн + харагдах загвар) ÷ 2 — уншигч яг ингэж давтан бодно
        _ro = _r1u(_rc - _rm)                                                       # удаашрал = таамаг − загвар (бүхэлтгэлийн зөрүүг шингээнэ)
        assert abs(_r1u(_ra + _rx + _rf + _ro) - _rc) < 1e-9, "харагдах хэсгүүдийн нийлбэр таамагтай тэнцэхгүй"   # суурь + ханш + шатахуун + удаашрал = таамаг
        assert abs(_ro - _co) < 0.2, "бүхэлтгэлийн зөрүү хэт их"                    # удаашрал тооцсон утгаасаа бараг ялгаагүй
        assert abs(_rc - _fc) < 0.15, "харагдах таамаг бүхэлтгээгүй утгаасаа хэт зөрөв"   # бүхэлтгэлээс л ялгаатай
        _old = {k: _I0.get(k) for k in ("fc", "base", "fx_part", "fuel_part", "other_part", "lag", "r2", "per_fx10", "per_fuel10")}   # хуучин загварын тоо (харьцуулах)
        _I0.update({"fc": _rc, "base": _ra, "fx_part": _rx, "fuel_part": _rf, "other_part": _ro,   # шинэ задаргаа (Үнэ табын загвар)
                    "other_exact": round(_co, 2), "model_val": _rm,                 # удаашрал (бүхэлтгээгүй), загварын утга
                    "lag": _ov.get("lag_mix"), "r2": _ov.get("r2_mix"),             # Үнэ табын загварын хоцрогдол, R²
                    "per_fx10": round(_bx * 10, 1), "per_fuel10": round(_b * 10, 1),   # ханш 10%, шатахуун (хоёулаа) 10% → пп
                    "a": _a, "b_fuel": _b, "b_fx": _bx, "mix_w": MIXW,              # дахин бодох коэффициентууд
                    "fx_pct": round(FC, 1), "fuel_idx_pct": round(_fi, 1),          # ханшийн ба шатахууны индексийн 12 сарын өөрчлөлт, %
                    "fuel_ai92_pct": round(_fa, 1), "fuel_dz_pct": round(_fd, 1),   # АИ-92, дизелийн 12 сарын өөрчлөлт, %
                    "model_src": "fuel_cpi_canon",                                  # Үнэ табын 🧩/симуляторын загвартай нэг
                    "model_note": (f"Үнэ табын загвартай нэг (нэгдсэн шатахууны индекс + ханш, {_ov.get('lag_mix')} сарын хоцрогдол, R² {_ov.get('r2_mix')}): "   # загварын тайлбар
                                   f"шатахуун (дизель, бензин хоёулаа) 10% өсөхөд +{_b * 10:.1f} пп, ханш 10% сулрахад +{_bx * 10:.1f} пп."),
                    "fuel_basis": (f"Шатахуун: {mn_d(_bs['month'])} дундаж үнээс (ХҮИ-д орсон) 12 сарын төв таамаг хүртэл — дизель {_bs['dt_month']:,.0f} → {_dsc:,.0f}₮ ({_fd:+.1f}%), "   # шатахууны хэсгийн суурь
                                   f"АИ-92 {_bs['ai92_month']:,.0f} → {_fsc:,.0f}₮ ({_fa:+.1f}%); индекс = {MIXW:.2f} × дизель + {1 - MIXW:.2f} × бензин = {_fi:+.1f}%; "
                                   f"{_b:.3f} × {_fi:+.1f} = {_cf:+.1f} пп. ⚠ Дизелийн төв таамагт 2027-02-01-ээс гаалийн татвар буцахыг оруулаагүй."),
                    "blend_note": (f"Загвар = суурь {_ra:.1f} + ханш {_rx:+.1f} + шатахуун {_rf:+.1f} = {_rm:.1f}%. Инфляц нэг жилд огцом биш, аажим буурдаг тул "   # дундажлалын энгийн тайлбар
                                   f"таамаг = (одоогийн {pi:.1f} + загвар {_rm:.1f}) ÷ 2 = {_rc:.1f}%. «Удаашрал» {_ro:+.1f} = таамаг {_rc:.1f} − загвар {_rm:.1f} — одоогийн өндөр инфляцаас жилийн дотор арилахгүй үлдэх хэсэг."),
                    "formula": "таамаг = суурь + ханш + шатахуун + удаашрал; удаашрал = 0.5 × (одоогийн инфляц − загвар); загвар = суурь + ханш + шатахуун",   # томьёо
                    "old_model": _old})                                             # хуучин АИ-92 загварын тоо (зөвхөн харьцуулах)
        _sp42 = _bx * FC_SPOT                                                       # R42-2: симуляторт «+FC_SPOT» бичвэл ханшийн хэсэг, пп (өнөөдрийн ханшаас)
        _I0["fx_bases"] = {                                                         # R42-2: «ханш» пп-ийн 2 суурь — UX шошгонд (тоо зохиохгүй, энд бодсоныг л)
            "home": {"pp": _rx, "b_fx": _bx, "fx_pct": round(FC, 1),               # R42-2: Нүүр/Зөвлөмж: β × суурь сарын дунджаас таамаг хүртэлх %
                     "from_rate": BASE, "from_label": f"{model.get('as_of')} сарын дундаж", "to_rate": FC_LEVEL,   # R42-2: аль ханшаас аль ханш хүртэл
                     "formula": f"{_bx:.3f} × {FC:+.1f}% = {_bx * FC:+.2f} ≈ {_rx:+.1f} пп"},   # R42-2: давтан бодох томьёо
            "sim": {"pp": _r1u(_sp42), "b_fx": _bx, "fx_pct": round(FC_SPOT, 1),   # R42-2: симулятор: β × өнөөдрийн ханшаас таамаг хүртэлх %
                    "from_rate": SPOT, "from_label": f"{SPOT_DATE} албан ханш" if SPOT_DATE else "өнөөдрийн албан ханш", "to_rate": FC_LEVEL,   # R42-2: суурь ханш
                    "formula": f"{_bx:.3f} × {FC_SPOT:+.1f}% = {_sp42:+.2f} ≈ {_r1u(_sp42):+.1f} пп"},   # R42-2: томьёо
            "diff_pp": round(_rx - _r1u(_sp42), 1),                                 # R42-2: харагдах 2 тооны зөрүү, пп
            "note": (f"Хоёулаа ижил загвар (β {_bx:.3f}), ижил 12 сарын таамаг ≈{FC_LEVEL:,.0f}₮; зөрүү нь зөвхөн суурь: Нүүр {model.get('as_of')} сарын дундаж {BASE:,.0f}₮-өөс ({FC:+.1f}%), "   # R42-2: тайлбар
                     f"тооцоолуур {SPOT:,.0f}₮-өөс ({FC_SPOT:+.1f}%).")}   # R42-9: «симулятор» → «тооцоолуур»
        if OUT.get("fuel_cpi_canon"):                                               # каноник мөрийн «инфляцын таамгийн загвар» талбар одоо ижил загвар
            OUT["fuel_cpi_canon"].update({"infl_fuel10": round(_b * 10, 1), "infl_lag": _ov.get("lag_mix")})   # хуучин 1.9 пп / 3 сарыг солино
        _rep = {f"Инфляц {pi:.1f}% → {_old['fc']:.1f}%": f"Инфляц {pi:.1f}% → {_rc:.1f}%"}   # зөвлөмжийн текстэн дэх хуучин таамаг → шинэ
        for _h in house:                                                            # байрны бодит өсөлт = нэрлэсэн − инфляцын таамаг
            if "real_fc" in _h:
                _nr = round(_h["fc_pct"] - _rc, 1)                                  # шинэ бодит өсөлт
                if _h is h_old or _h is h_new:                                      # зөвлөмжид орсон дундаж (хуучин, шинэ) 2 мөр л
                    _rep[f"бодитоор {sgnf(_h['real_fc'])}%"] = f"бодитоор {sgnf(_nr)}%"   # «бодитоор X%» хэллэг
                    if _h is h_old: _rep[f"(хуучин {sgnf(_h['real_fc'])}%)"] = f"(хуучин {sgnf(_nr)}%)"   # Нүүрний дүгнэлтийн хуучин байрны тоо
                _h["real_fc"] = _nr                                                 # хадгална
        _rx_ = re.compile("|".join(re.escape(_k) for _k in sorted(_rep, key=len, reverse=True)))   # бүх хуучин хэллэгийг нэг дор хайх (давхар солихгүй)
        def _fix(s):                                                                # текстэн дэх хуучин тоог шинээр солих
            return _rx_.sub(lambda m_: _rep[m_.group(0)], s)                        # нэг удаагийн орлуулга
        for _sec in OUT.get("advice", []):                                          # салбарын зөвлөмж
            _sec["summary"] = _fix(_sec.get("summary", ""))                         # салбарын хураангуй
            for _it in _sec.get("items", []): _it["why"] = _fix(_it.get("why", ""))   # «Яагаад» мөр
        _tm = lambda v: f"+ {v:.1f}" if v >= 0 else f"− {abs(v):.1f}"               # нийлбэрийн гишүүн: «+ 0.7» / «− 2.9»
        _tl = lambda v, l: f"+ {l} {v:.1f}" if v >= 0 else f"− {l} {abs(v):.1f}"    # нэртэй гишүүн: «+ ханш 0.7» / «− шатахуун 2.9»
        _IT = (f"Инфляц одоо {pi:.1f}% → {_I0['horizon']} гэхэд ≈{_rc:.1f}% (таамаг). "   # R28-2: Нүүрний дүгнэлт, нийлбэр харагдана
               f"Загвар: суурь {_ra:.1f} {_tl(_rx, 'ханш')} {_tl(_rf, 'шатахуун')} = {_rm:.1f}%; инфляц нэг жилд аажим буурдаг тул таамаг = (одоогийн {pi:.1f} + загвар {_rm:.1f}) ÷ 2 = {_rc:.1f}%. "
               f"Хэсгээр: {_ra:.1f} {_tm(_rx)} {_tm(_rf)} {_tm(_ro)} (удаашрал) = {_rc:.1f}.")
        # R33-2: «шатахуун −2.9»-ийн суурийг ил гаргана: 11-р сарын дундаж → 12 сарын төв таамаг; үүний 12-р сард аль хэдийн болсон хэсэг (fuel_cpi_pending)
        _pd33 = (OUT.get("fuel_cpi_pending") or {}).get("total_pp")                # 12-р сарын бууралтын нөлөө, пп (11-р сарын дундаж → одоогийн үнэ)
        _rd33 = (_dsc / _bs["dt"] - 1) * 100 if _bs.get("dt") else None             # дизель: өнөөдрийн үнээс төв таамаг хүртэл, %
        _ra33 = (_fsc / _bs["ai92"] - 1) * 100 if _bs.get("ai92") else None         # АИ-92: өнөөдрийн үнээс төв таамаг хүртэл, %
        _rest33 = _b * (MIXW * _rd33 + (1 - MIXW) * _ra33) if _rd33 is not None and _ra33 is not None else None   # үлдсэн (ирээдүйн) хэсэг, пп
        _res33 = round(_rf - _pd33, 1) if _pd33 is not None else None             # R33-2: үлдэгдэл = харагдах шатахууны хэсэг − болсон хэсэг (нийлбэр яг таарна)
        _I0.update({"fuel_done_pp": _pd33,                                          # R33-2: аль хэдийн болсон (12-р сарын) хэсэг, пп
                    "fuel_rest_pp": _res33,                                           # R33-2: өнөөдрөөс цааш хүлээгдэх хэсэг, пп (= fuel_part − fuel_done_pp)
                    "fuel_rest_pp_direct": round(_rest33, 2) if _rest33 is not None else None,   # R33-2: шууд бодсон (b × индекс өнөөдрөөс), пп — давхар хувийн улмаас үлдэгдлээс бага зөрнө
                    "fuel_rest_dz_pct": round(_rd33, 1) if _rd33 is not None else None,   # R33-2: дизель өнөөдрөөс → таамаг, %
                    "fuel_rest_ai92_pct": round(_ra33, 1) if _ra33 is not None else None})   # R33-2: АИ-92 өнөөдрөөс → таамаг, %
        _sg33 = lambda v: f"{v:+.1f}".replace("-", "−")                            # R33-2: тоонд жинхэнэ хасах тэмдэг (огноонд хүрэхгүй)
        _I0["fuel_basis_text"] = (f"Шатахуун {_sg33(_rf)} пп: {mn_d(_bs['month'])} дундаж үнээс (ХҮИ-д орсон: АИ-92 {_bs['ai92_month']:,.0f}₮, дизель {_bs['dt_month']:,.0f}₮) "   # R33-2: аль үнээс
                                  f"12 сарын төв таамаг (АИ-92 {_fsc:,.0f}₮, дизель {_dsc:,.0f}₮) хүртэл хямдрахаар тооцов"   # R33-2: аль таамаг хүртэл
                                  + (f"; үүний ≈{_sg33(_pd33)} пп нь {_bs['date']} хүртэл аль хэдийн болсон бууралт (АИ-92 {_bs['ai92']:,.0f}₮, дизель {_bs['dt']:,.0f}₮)" if _pd33 is not None else "")   # R33-2: 12-р сард болсон хэсэг
                                  + (f", үлдсэн ≈{_sg33(_res33)} пп (= {_sg33(_rf)} − ({_sg33(_pd33)})) нь өнөөдрөөс цааш (дизель {_sg33(_rd33)}%, АИ-92 {_sg33(_ra33)}%)" if _res33 is not None and _rd33 is not None and _ra33 is not None else "")   # R33-2: ирээдүйн хэсэг
                                  + ". ⚠ Дизелийн таамагт 2027-02-01-ээс гаалийн татвар буцахыг оруулаагүй.")   # R33-2: анхааруулга
        _IT += " " + _I0["fuel_basis_text"]                                         # R33-2: Нүүрний инфляцын мөрөнд шатахууны суурь
        OUT["advice_top"] = [_IT if str(x).startswith("Инфляц одоо") else _fix(x) for x in OUT.get("advice_top", [])]   # инфляцын мөрийг солиж, бусдыг засна
        print(f"R28-2 инфляц: {_ra} {_rx:+} {_rf:+} + {_ro:+} = {_rc} (хуучин {_old['fc']})")   # хураангуй мөр
    # R36-1: сайтын 12 сарын инфляцын таамгийг Монголбанкны албан таамагтай харьцуулна (зөрүү ба шалтгааныг задаргаанаас)
    #   Монголбанк — Мөнгөний бодлогын тайлан, 2026-09: 2027 онд 7.0% (5.6–8.4) — template-ийн MB_INFL-тэй ижил эх сурвалж
    MB_INFL = {"pt": 7.0, "lo": 5.6, "hi": 8.4, "year": 2027,                       # R36-1: Монголбанкны төв таамаг, доод, дээд хязгаар, он
               "src": "Монголбанк — Мөнгөний бодлогын тайлан (2026-09)"}            # R36-1: эх сурвалж
    _I36 = OUT.get("inflation")                                                     # R36-1: эцсийн инфляцын таамаг (дээрх засвартай)
    if _I36 and _I36.get("fc") is not None:
        _s36, _m36 = _I36["fc"], _I36.get("model_val")                              # R36-1: сайтын таамаг, загварын утга (удаашралгүй)
        _parts36 = [("суурь", _I36.get("base")), ("ханш", _I36.get("fx_part")),     # R36-1: таамгийн 4 хэсэг (нийлбэр = таамаг)
                    ("шатахуун", _I36.get("fuel_part")), ("удаашрал", _I36.get("other_part"))]
        _gap36 = round(_s36 - MB_INFL["hi"], 1) if _s36 > MB_INFL["hi"] else None   # R36-1: дээд хязгаараас давсан пп (давсан үед л)
        _hz36 = f"сайтынх {_I36.get('horizon', '⚠')}, Монголбанкных {MB_INFL['year']} он"   # R36-1: хоёр тооны хугацаа
        _pos36 = lambda v: "доод хязгаараас ч доогуур" if v < MB_INFL["lo"] else "хүрээн дотор" if v <= MB_INFL["hi"] else "дээд хязгаараас дээгүүр"   # R36-1: хүрээтэй харьцуулсан байрлал
        if _gap36 is not None and _m36 is not None and _m36 <= MB_INFL["hi"] and (_I36.get("other_part") or 0) > 0:   # загвар өөрөө хүрээнд/доор, удаашрал түлхэж байгаа
            _why36 = (f"Сайтын {_s36:.1f}% Монголбанкны дээд хязгаар {MB_INFL['hi']:.1f}%-иас {_gap36:.1f} пп дээгүүр гарсан нь «удаашрал» {_I36['other_part']:+.1f} пп-аас: "   # R36-1: гол шалтгаан
                      f"загвар өөрөө (суурь {_I36['base']:.1f} + ханш {_I36['fx_part']:+.1f} + шатахуун {_I36['fuel_part']:+.1f}) {_m36:.1f}% буюу Монголбанкны {_pos36(_m36)}, "   # R36-1: удаашралгүй загвар
                      f"харин одоогийн {_I36['now']:.1f}% инфляцын хагас нь жилийн дотор арилахгүй гэж үзсэн тул таамаг өндөр гарсан ({_hz36}).")   # R36-1: удаашралын таамаглал, хугацаа
        elif _gap36 is not None:                                                    # загвар өөрөө хүрээнээс дээш бол хамгийн их нэмэх хэсгийг нэрлэнэ
            _top36 = max((x for x in _parts36 if x[1] is not None), key=lambda x: x[1], default=None)   # R36-1: хамгийн их эерэг хэсэг
            _why36 = (f"Сайтын {_s36:.1f}% Монголбанкны дээд хязгаар {MB_INFL['hi']:.1f}%-иас {_gap36:.1f} пп дээгүүр; хамгийн их нэмж буй хэсэг нь {_top36[0]} {_top36[1]:+.1f} пп ({_hz36})."
                      if _top36 and _top36[1] > 0 else f"Сайтын {_s36:.1f}% Монголбанкны дээд хязгаараас дээгүүр — ⚠ шалтгаан задаргаанаас тодорхойгүй ({_hz36}).")   # R36-1: тодорхойгүй бол ⚠
        else:                                                                       # хүрээнд эсвэл доор
            _why36 = f"Сайтын {_s36:.1f}% Монголбанкны {MB_INFL['lo']:.1f}–{MB_INFL['hi']:.1f}% таамгийн {_pos36(_s36)} байна ({_hz36})."   # R36-1: давсан зүйлгүй
        _I36["vs_mb"] = {"site": _s36, "site_month": _I36.get("horizon"),           # R36-1: сайтын таамаг ба түүний сар (YYYY-MM)
                         "mb": MB_INFL["pt"], "mb_lo": MB_INFL["lo"], "mb_hi": MB_INFL["hi"],   # R36-1: Монголбанкны төв, доод, дээд
                         "gap_pp": _gap36, "why": _why36,                            # R36-1: дээд хязгаараас давсан пп, 1 өгүүлбэр шалтгаан
                         "mb_year": MB_INFL["year"], "mb_src": MB_INFL["src"]}      # R36-1: Монголбанкны таамгийн он, эх сурвалж
        if _I36.get("blend_note"):                                                  # R36-1: Зөвлөмжийн инфляцын картын тайлбарт нэмнэ
            _I36["blend_note"] += " " + _why36                                      # R36-1: «яагаад Монголбанкнаас өндөр вэ» өгүүлбэр
    # R12-3: 17-р хэсгийн «инфляцын хэдэн пункт нь шатахуунаас» (part_dz/part_ai/part_fx)-ийг симуляторын НЭГДСЭН индексийн загвараар дахин бодно
    _GK = {"Нийт инфляц": "Overall index", "Хүнс": "Food and non-alcaholic beverages", "Тээвэр": "Transport"}   # 17-р хэсгийн нэр → ИҮИ бүлэг
    for _nm, _en in _GK.items():
        _o = OUT.get("fuel_cpi", {}).get("groups", {}).get(_nm)                     # хуучин (дизель, бензин тусдаа) мөр
        _m = next((g for g in FP["groups"] if g["key"] == _en and g.get("beta_mix") is not None), None)   # симуляторын мөр
        if not _o or not _m: continue                                               # аль нэг нь байхгүй бол хуучнаар үлдээнэ
        _Lm = _m["lag_mix"]; _u = _sh18(_o["period"], _Lm)                          # хоцрогдол, нөлөөлөх сар (одоогийн сар − L)
        if _u not in DZ18 or _u not in AI18: continue                               # тэр сарын шатахууны өгөгдөлгүй бол алгасна
        _fxu = FX18.get(_u)                                                         # тэр сарын ханшийн жилийн өөрчлөлт
        _o.update({"part_dz_old": _o["part_dz"], "part_ai_old": _o["part_ai"], "part_fx_old": _o["part_fx"],   # хуучин регрессийн тоо (харьцуулах)
                   "b_dz_sep": _o["b_dz"], "b_ai_sep": _o["b_ai"], "b_fx_sep": _o["b_fx"], "lag_sep": _o["lag"], "r2_sep": _o["r2"]})   # хуучин коэффициент
        _o.update({"b_dz": round(_m["beta_mix"] * MIXW, 3), "b_ai": round(_m["beta_mix"] * (1 - MIXW), 3),   # дизель, бензиний үр ашигт коэффициент = b_индекс × жин
                   "b_fx": _m.get("beta_fx_mix"), "b_mix": _m["beta_mix"], "mix_w": MIXW, "lag": _Lm, "r2": _m.get("r2_mix"),   # симуляторын β, хоцрогдол, R²
                   "used_period": _u, "dz_used": round(DZ18[_u], 1), "ai_used": round(AI18[_u], 1),   # бодоход ашигласан сар, тэр сарын жилийн өөрчлөлт
                   "fx_used": round(_fxu, 1) if _fxu is not None else None,           # ханшийн жилийн өөрчлөлт (⚠ байхгүй бол None)
                   "part_dz": round(_m["beta_mix"] * MIXW * DZ18[_u], 1),            # дизелийн хэсэг = b × жин × дизелийн %
                   "part_ai": round(_m["beta_mix"] * (1 - MIXW) * AI18[_u], 1),      # бензиний хэсэг = b × (1 − жин) × бензиний %
                   "part_fx": round((_m.get("beta_fx_mix") or 0) * _fxu, 1) if _fxu is not None else None,   # ханшийн хэсэг
                   "model": f"нэгдсэн шатахууны индекс: {_m['beta_mix']:.3f} × ({MIXW:.2f} × дизель {DZ18[_u]:+.1f}% + {1 - MIXW:.2f} × бензин {AI18[_u]:+.1f}%), {_u} сарын өөрчлөлт ({"хоцрогдолгүй" if _Lm == 0 else f"{_Lm} сарын хоцрогдол"})"})   # давтан бодох томьёо
        # R31-12: хуудсанд «b_dz × dz_used ≈ part_dz» гэж 3 оронтой коэффициентоор харуулдаг тул хэсгийг ЯГ харагдах тоогоор бодно (уншигч давтан бодоход таарна)
        from decimal import Decimal as _D31, ROUND_HALF_UP as _H31              # «5 бол дээш» бүхэлтгэл
        _q1 = lambda v: float(_D31(str(round(v, 6))).quantize(_D31("0.1"), rounding=_H31))   # 1 оронтой бүхэлтгэл
        _o["part_dz_exact"] = round(_m["beta_mix"] * MIXW * DZ18[_u], 2)        # бүхэлтгээгүй коэффициентоор (лавлах)
        _o["part_ai_exact"] = round(_m["beta_mix"] * (1 - MIXW) * AI18[_u], 2)  # бүхэлтгээгүй коэффициентоор (лавлах)
        _o["part_dz"] = _q1(_o["b_dz"] * _o["dz_used"])                         # харагдах дизелийн хэсэг = 3 оронтой b × 1 оронтой %
        _o["part_ai"] = _q1(_o["b_ai"] * _o["ai_used"])                         # харагдах бензиний хэсэг
        if _o.get("b_fx") is not None and _o.get("fx_used") is not None:
            _o["part_fx"] = _q1(_o["b_fx"] * _o["fx_used"])                     # харагдах ханшийн хэсэг
        _o["part_other"] = round(_o["now"] - _o["part_dz"] - _o["part_ai"] - (_o["part_fx"] or 0), 1)   # R14-4: бусад = одоогийн инфляц − (дизель + бензин + ханш); сөрөг байж болно
        for _k31 in ("part_dz", "part_ai", "part_fx"):
            if _o.get(_k31) == 0: _o[_k31] = 0.0                                # «−0.0»-г «0.0» болгоно
        _nm31 = {"Нийт инфляц": "нийт инфляцыг", "Хүнс": "хүнсний инфляцыг", "Тээвэр": "тээврийн үнийн өсөлтийг"}.get(_nm, "инфляцыг")   # бүлгийн нэр (харьяалахын тийн ялгал)
        _o["part_fuel"] = round(_o["part_dz"] + _o["part_ai"], 1)               # R31-12: шатахууны нийт хэсэг, пп
        _fxs31 = f" − {_o['part_fx']:.1f} (ханш)" if _o.get("part_fx") else ""   # ханшийн хэсэг 0 биш бол томьёонд нэмнэ
        _o["explain"] = (f"{_o['part_fuel']:.1f} пп = загварын ҮНЭЛГЭЭ (регресс): ийм хэмжээний шатахууны жилийн өсөлт түүхэнд {_nm31} дунджаар хэдэн нэгж хувиар дагуулж байсан бэ. "   # R31-12: 9.2 пп-ийн утга
                         f"Хэмжсэн «инфляцын {_o['part_fuel'] / _o['now'] * 100:.0f}% нь шатахуунаас» гэсэн хувь биш, шалтгааныг батлахгүй. "
                         f"«Бусад» {_o['part_other']:.1f} пп = {_o['now']:.1f} − {_o['part_fuel']:.1f}{_fxs31} — тусад нь хэмжээгүй ҮЛДЭГДЭЛ "
                         f"(загварын тогтмол, ургац, цалин, эрэлт, загварын алдаа бүгд орно); шатахуун хямдрахад нийт үнийн өсөлт яг {_o['part_other']:.1f} пп хүртэл буурна гэсэн үг биш.")
        _o["formula"] = (f"дизель {_o['b_dz']:.3f} × {_o['dz_used']:.1f} ≈ {_o['part_dz']:.1f} пп; АИ-92 {_o['b_ai']:.3f} × {_o['ai_used']:.1f} ≈ {_o['part_ai']:.1f} пп; "   # R31-12: давтан бодох томьёо
                         f"шатахуун {_o['part_dz']:.1f} + {_o['part_ai']:.1f} = {_o['part_fuel']:.1f} пп; бусад (үлдэгдэл) = {_o['now']:.1f} − {_o['part_fuel']:.1f} − ханш {(_o['part_fx'] or 0):.1f} = {_o['part_other']:.1f} пп")
    if OUT.get("fuel_cpi"):
        OUT["fuel_cpi"]["note"] = ("Хэсэг = тооцоолуурын нэгдсэн шатахууны индексийн загвар: ХҮИ-ийн жилийн % = a + β(индекс) × (жин × дизель % + (1 − жин) × бензин %) + β(ханш) × ханш % (L сарын өмнөх). "   # шинэ тайлбар (R33b: ИҮИ→ХҮИ)
                                   "Дизелийн хэсэг = β(индекс) × жин × дизелийн жилийн % (L сарын өмнөх сар). Статистик хамаарал — шалтгааныг батлахгүй.")   # R42-9: b_индекс/b_ханш/«симулятор»/«R12-3»/«ХҮИ_жилийн» → уншигчийн хэлбэр
    # R12-2: «Ханш 10% → инфляц» хоёр өөр загвараас гардаг — тайлбар мөр
    _I8 = OUT.get("inflation", {})                                                  # 8-р хэсгийн инфляцын таамгийн загвар
    if _ov and _ov.get("beta_fx_mix") is not None and _I8.get("per_fx10") is not None:
        _s10 = round(_ov["beta_fx_mix"] * 10, 1)                                    # симуляторын ханш 10% → нийт инфляц, пп
        OUT["fx_cpi_note"] = {"prob_fx10": _I8["per_fx10"], "prob_lag": _I8.get("lag"),   # Магадлал таб: инфляцын таамгийн загвар
                              "sim_fx10": _s10, "sim_lag": _ov.get("lag_mix"), "sim_t": _ov.get("t_fx_mix"),   # тооцоолуур: нэгдсэн индекс + ханш
                              "text": (f"Ханш 10% сулрахад инфляц: Магадлал таб +{_I8['per_fx10']:.1f} пп ({_I8.get('lag')} сарын дараа) — инфляцын таамгийн загвар (ханш + АИ-92, ханшийн хоцрогдлыг тусад нь сонгосон); "
                                       f"тооцоолуур +{_s10:.1f} пп ({_ov.get('lag_mix')} сарын дараа) — нэгдсэн шатахууны индекс + ханшийн загвар (хоцрогдол нь шатахууныхтай ижил). "
                                       f"Хоёр өөр загвар тул {abs(_I8['per_fx10'] - _s10):.1f} пп зөрнө; аль аль нь түүхэн хамаарал.")}   # уншигчид харуулах тайлбар
        if _I8.get("model_src") == "fuel_cpi_canon":                                # R28-2: инфляцын таамаг одоо тооцоолууртай нэг загвар
            OUT["fx_cpi_note"]["text"] = (f"Ханш 10% сулрахад инфляц +{_s10:.1f} пп ({_ov.get('lag_mix')} сарын дараа) — Магадлал таб, тооцоолуур, инфляцын таамаг "   # нэг тоо
                                          f"бүгд нэг загвар (нэгдсэн шатахууны индекс + ханш); түүхэн хамаарал.")   # зөрүүгүй болсон тайлбар
    _t0 = [t for t in sorted(DZ18) if t >= "2015-01"]                               # графикийн сарууд
    _cpi, _food = _grp18("Overall index"), _grp18("Food and non-alcaholic beverages")   # нийт ба хүнсний инфляц
    _r1 = lambda v: None if v is None else round(v, 1)                              # 1 оронтой бөөрөнхийлөх
    _top8 = [g["key"] for g in sorted([g for g in _ok if not g["weak"]] or _ok, key=lambda g: -abs(g["beta_fuel"]))[:8]]   # шатахуунд хамгийн мэдрэг 8 бараа
    FP["series"] = {"times": _t0, "dz_yoy": [_r1(DZ18.get(t)) for t in _t0], "ai_yoy": [_r1(AI18.get(t)) for t in _t0],
                    "cpi": [_r1(_cpi.get(t)) for t in _t0], "food": [_r1(_food.get(t)) for t in _t0],
                    "goods": {k: [_r1(_yy18(_UBS[k]).get(t)) for t in _t0] for k in _top8}}   # харьцуулах цуваанууд
    FP["method"] = ("Арга: 2013 оноос хойш сар бүрийн өгөгдлөөр олон хүчин зүйлийн шугаман регресс — "   # R42-9: программын хувьсагчийн нэрийг (b_дизель …) хуудасны β(дизель) хэлбэрт шилжүүлэв
                    "бараа (эсвэл ХҮИ бүлэг)-ны үнийн жилийн өөрчлөлт % = a + β(дизель) × дизелийн жилийн өөрчлөлт % + β(АИ-92) × АИ-92-ын жилийн өөрчлөлт % + β(ханш) × ам.долларын ханшийн жилийн өөрчлөлт %, "   # R33b: ИҮИ→ХҮИ; R42-9: b_дизель/b_бензин/b_ханш → β(…)
                    "шатахуун ба ханшийг L сарын өмнөхөөр (L = 0–12) авч, засварласан R² хамгийн өндөр L-ийг сонгоно (дор хаяж 40 сар). "   # хоцрогдлын сонголт (өөрчлөөгүй)
                    "Унших дүрэм: дизель +10% өсвөл тухайн бараа ≈ β(дизель) × 10 % өөрчлөгдөнө, L сарын дараа (бусад нь өөрчлөгдөхгүй гэж үзвэл). "   # R42-9: b_дизель → β(дизель)
                    "Анхаар: (1) энэ бол түүхэн статистик хамаарал, шалтгааныг батлахгүй; (2) дизель, бензин хамт өөрчлөгддөг тул тус бүрийн β тогтворгүй, заримдаа эсрэг тэмдэгтэй гарна — хоёулаа өсөх үед β(дизель) + β(АИ-92)-ийн нийлбэрийг харах нь найдвартай; "   # R42-9: «beta_fuel» программын нэрийг хасав
                    "(3) R² < 0.15, t-статистик бага, эсвэл |β| > 3 бол «сул хамаарал» гэж тэмдэглэсэн; (4) үнэ ҮСХ-ны УБ-ын сарын дундаж, ХҮИ бүлэг ҮСХ; (5) мах, ногоо улирал, ургац, малын тооноос ихээхэн хамаарна.")   # R33b: ИҮИ→ХҮИ (Хэрэглээний үнийн индекс); R42-9: «(weak)» англи үгийг хасав
    FP["method"] += (" Тооцоолуур: дизель, бензин хоорондоо хүчтэй хамааралтай тул тус бүрийн β тогтворгүй. Иймээс тооцоолуур нэгдсэн шатахууны индексийг ашиглана: "   # R42-9: «Симулятор» → «Тооцоолуур»
                     f"индексийн өөрчлөлт = {MIXW:.2f} × дизелийн % + {1 - MIXW:.2f} × бензиний % (жин: {MIXW_SRC}), бараа ≈ β(индекс) × индексийн өөрчлөлт + β(ханш) × ханшийн %, индексийн хоцрогдол (L) сарын дараа.")   # тооцоолуурын арга; R42-9: b_индекс/L_индекс → β(индекс)/хоцрогдол
    FP["updated"] = max(DZ18)                                                       # сүүлийн өгөгдлийн сар
    OUT["fuel_pass"] = FP                                                           # гаралтад нэмнэ
    _C = OUT.get("fuel_cpi_canon")                                                  # N2: зөвлөмжийн текстийг каноник тоонд шилжүүлнэ
    if _C:
        for _sec in OUT.get("advice", []):                                          # салбар бүрийн зөвлөмж
            for _it in (_sec.get("items", []) if isinstance(_sec, dict) else []):
                if str(_it.get("why", "")).startswith("Бензин 10% өсөхөд инфляц"):  # хуучин нэг түлшний тоотой мөр
                    _it["why"] = (f"Шатахуун (дизель, бензин хоёулаа) 10% өсөхөд инфляц ≈+{_C['both10']:.1f} пп, ~{_C['lag']} сарын дараа "   # каноник
                                  f"(зөвхөн дизель +{_C['dz10']:.1f}, зөвхөн бензин +{_C['ai10']:.1f} пп).")   # задаргаа
    print("18. Шатахууны дамжих нөлөө:", len(FP["goods"]), "бараа,", len(FP["groups"]), "бүлэг,", len(FP["sectors"]), "салбар; дизель top:", [(g["key"][:14], g["beta_dz"], g["lag"]) for g in FP["top_dz"][:3]])   # нэг мөр хураангуй
except Exception as _e:
    print("18. Шатахууны дамжих нөлөө алгасав:", _e)                              # алдаа гарвал бусад хэсгийг зогсоохгүй
print("16. Халамж:", {k: (v.get("year") if isinstance(v, dict) else "") for k, v in SOC.items()})
print("15. Хүн ам зүй:", DEMO.get("pop"), DEMO.get("year"))


# ---------- 19. Тендерийн анхаарах шинж (Шилэн данс, 1831), захиалагчийн түвшинд ----------
try:
    import sys as _sys                                                          # tender_fetch-ийг импортлох зам
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))            # scripts/ хавтас
    from tender_fetch import tender_flags                                       # тооцооны нэг л функц (давхардалгүй)
    _TL = json.load(open(os.path.join(D, "tenders_latest.json"), encoding="utf-8"))   # 1831-ийн сүүлийн татлага
    if isinstance(_TL.get("flags"), dict) and _TL["flags"].get("n_rows"):      # татагч БҮХ тендерээс тооцсон бол түүнийг авна
        TF = _TL["flags"]                                                       # бүрэн өгөгдлийн дүн
    else:                                                                       # үгүй бол хадгалсан түүврээс тооцно
        _rows = [x for v in _TL.get("cats", {}).values() for x in v]            # төрөл бүрийн жагсаалтын мөрүүд
        from tender_fetch import NO_WIN                                         # ялагчгүй утгын («=», «-», «ирээгүй») дүрэм
        for _r in _rows:                                                        # хуучин татлагын мөрийг шинэ дүрмээр цэвэрлэнэ
            if _r.get("winner") and NO_WIN.search(_r["winner"].strip()):        # «=» г.м. ялагч биш утга
                _r["winner"] = None                                             # шалгарсанд тооцохгүй (зөвхөн тооцоонд, файлд биш)
        _full = sum(s.get("lots", 0) for s in _TL.get("stats", {}).values())    # татлагад байсан бүх тендерийн тоо (stats.lots)
        TF = tender_flags(_rows, _TL.get("updated") or datetime.now(UB).date().isoformat(),
                          f" Анхаар: сүүлийн татлагын {_full} тендерээс хадгалсан {len(_rows)} мөрийн түүвэр (төрөл бүрт явагдаж буй ≤12 + шалгарсан ≤8) — "
                          "бүх тендерийг төлөөлөхгүй; бүрэн дүн tender.yml-ийн дараагийн татлагаас (tenders_latest.json → flags) гарна.",
                          basis="sample")                                       # түүврийн хязгаарлалтыг тэмдэглэнэ
        TF["n_full"] = _full                                                    # бүрэн тендерийн тоо (лавлах)
    if _TL.get("awarded_rule") != "no_win_v2":                                  # stats.awarded «=» хасахаас өмнөх кодоор тоологдсон
        TF["awarded_note"] = ("tenders_latest.json-ийн stats.awarded нь «=» утгыг ялагчгүйд тооцохоос өмнөх татлагаар тоологдсон; "
                              "түүхий мөр хадгалагдаагүй тул дахин тоолох боломжгүй — дараагийн татлагаар засагдана.")   # хуучин тоог тэмдэглэнэ
    OUT["tender_flags"] = TF                                                    # гаралтад нэмнэ
    print("19. Тендерийн анхаарах шинж:", TF["n_rows"], "мөр (", TF.get("basis"), "),", TF["totals"], len(TF["orgs"]), "захиалагч")   # нэг мөр хураангуй
except Exception as _e:
    print("19. Тендерийн анхаарах шинж алгасав:", _e)                          # алдаа гарвал бусад хэсгийг зогсоохгүй

# D22: тайлбар өгүүлбэр доторх «-3.1» маягийн дефисийг жинхэнэ хасах тэмдэг «−» болгоно (огноо, URL, тоон мөрийг хөндөхгүй)
_MINUS = re.compile(r"(^|[\s(«/])-(?=\d)")                                      # хоосон зай / хаалт / « -ын дараах дефис + цифр
def _fix_minus(o):                                                                # бүх бүтцийг рекурсээр
    if isinstance(o, dict):                                                       # толь
        return {k: _fix_minus(v) for k, v in o.items()}                           # утга бүрийг
    if isinstance(o, list):                                                       # жагсаалт
        return [_fix_minus(v) for v in o]                                         # элемент бүрийг
    if isinstance(o, str) and " " in o and re.search("[А-Яа-яЁёӨөҮү]", o):        # зөвхөн кирилл үсэгтэй өгүүлбэр (тоон мөр биш)
        return _MINUS.sub(lambda m: m.group(1) + "−", o)                          # дефис → хасах
    return o                                                                      # бусдыг хэвээр
# R34-1: барааны 12 сарын таамгийн нэгтгэл (шатахуунгүй) ↔ инфляцын таамаг — зөрүүг хуудас тайлбарлана
_gf = [g for g in OUT.get("goods", []) if g.get("group") != "fuel" and g.get("fc_pct") is not None]   # шатахуунгүй, таамагтай бараа
if _gf:
    _fp = sorted(g["fc_pct"] for g in _gf)                                        # таамгийн хувиуд (эрэмбэтэй)
    _mean = sum(_fp) / len(_fp)                                                   # энгийн дундаж (ХҮИ-ийн жингүй)
    _med = statistics.median(_fp)                                                 # медиан
    _cfc = OUT.get("inflation", {}).get("fc")                                     # инфляцын 12 сарын таамаг
    _wins = [g["trend_window"] for g in _gf if g.get("trend_window")]             # бараа бүрийн чигийн цонх
    _w = max(set(_wins), key=_wins.count) if _wins else None                      # хамгийн олон бараанд хэрэглэсэн цонх
    OUT["goods_fc_summary"] = {
        "n": len(_fp),                                                            # тоолсон бараа (шатахуунгүй)
        "mean_pct": _rh(_mean, 1), "median_pct": _rh(_med, 1),                    # дундаж ба медиан, %
        "cpi_fc_pct": _rh(_cfc, 1) if _cfc is not None else None,                 # inflation.fc, %
        "gap_pp": _rh(_rh(_mean, 1) - _rh(_cfc, 1), 1) if _cfc is not None else None,   # харагдах 2 тооны зөрүү, пп
        "window_from": _w.split(" – ")[0] if _w else None,                        # чигийн эхлэх сар
        "window_to": _w.split(" – ")[1] if _w else None,                          # чигийн дуусах сар
        "n_other_window": sum(1 for x in _wins if x != _w),                       # өөр цонхтой барааны тоо (0 байх ёстой)
        "method": "Бараа бүрийн таамаг = сүүлийн 5 жилийн (60 сар) жилийн дундаж өсөлт (геометр чиг) + ханшийн нөлөө (зөвхөн R² ≥ 0.1 үед β × (ханшийн таамаг − ердийн сулрал)); сүүлийн 12 сарын өсөлтийг тусад нь оруулдаггүй, инфляцын таамагтай уялдуулдаггүй.",   # аргачлалын тайлбар
        "last12_in_fc": False}                                                    # сүүлийн жилийн өсөлт таамагт тусдаа ороогүй
# R34-5: байрны картын нэгтгэл + цементийн ханшийн хамаарал + ипотекийн хүү (Монголбанк)
_hs = OUT.get("house", [])                                                        # байрны картууд
_cem = next((g for g in OUT.get("goods", []) if g.get("key") == "Cement"), None)  # цементийн мөр
def _ser_ex(name, exact):                                                         # ser()-ийг доор (≈2826) dict-ээр дарсан тул тусдаа уншигч
    ds = load_ex(name)                                                            # Монголбанкны цуваа (data/explorer)
    for s_ in (ds or {}).get("series", []):                                       # цуваа бүрийг
        if " · ".join(s_["k"]) == exact:                                          # нэр яг таарвал
            return [(t, v) for t, v in zip(ds["times"], s_["v"]) if v is not None]   # (сар, утга)
    return []                                                                     # олдоогүй
_mr = _ser_ex("mb_mortgage_rate", "Шинээр олгосон зээлийн жигнэсэн дундаж хүү /сараар/")   # шинэ ипотекийн жигнэсэн дундаж хүү
_mr6 = _ser_ex("mb_mortgage_rate", "Шинээр олгосон зээлийн жигнэсэн дундаж хүү /сараар/ › ОСИСТТБ Хөтөлбөрийн эх үүсвэр › ОСИСТТБ Хөтөлбөр (6%)")   # 6%-ийн хөтөлбөр
_mrb = _ser_ex("mb_mortgage_rate", "Шинээр олгосон зээлийн жигнэсэн дундаж хүү /сараар/ › Банкны эх үүсвэр › Төгрөгийн зээл")   # R40-8: банкны эх үүсвэрийн төгрөгийн ипотек (хөтөлбөргүй)
_mrv = {t: v for t, v in _mr}                                                     # R40-8: нийт хүү сараар
_mr6d, _mrbd = dict(_mr6), dict(_mrb)                                             # R40-8: хөтөлбөр, банкны эх үүсвэр сараар
_mrp = _mr[-1][0] if _mr else None                                                # R40-8: нийт хүүгийн сүүлийн сар
_mr_incl = bool(_mrp and _mrp in _mr6d and _mrp in _mrbd                          # R40-8: тайлан 152-т 6%-ийн хөтөлбөр нийт мөрийн ДЭД мөр (эцэг-хүүхэд, Монголбанкны PARENT_ID)
                and min(_mr6d[_mrp], _mrbd[_mrp]) <= _mrv[_mrp] <= max(_mr6d[_mrp], _mrbd[_mrp]))   # ба нийт хүү 2 эх үүсвэрийн хооронд байгаа нь жигнэсэн дундажид орсныг баталгаажуулна
if _mr_incl:                                                                      # R40-8: эх сурвалжаар батлагдсан бол
    _mr_note = (f"{_mrv[_mrp]:.1f}% нь Монголбанкны шинээр олгосон ипотекийн зээлийн жигнэсэн дундаж хүү ({_mrp}) бөгөөд 6%-ийн хөтөлбөрийн (ОСИСТТБ) зээл "
                f"Монголбанкны тайлан 152-т энэ нийт мөрийн дэд мөр тул орсон — хөтөлбөргүй банкны эх үүсвэрийн төгрөгийн ипотекийн хүү {_mrbd[_mrp]:.1f}%.")   # 1 өгүүлбэр
elif _mrp:                                                                        # R40-8: батлагдаагүй бол
    _mr_note = f"{_mrv[_mrp]:.1f}% нь Монголбанкны шинээр олгосон ипотекийн зээлийн жигнэсэн дундаж хүү ({_mrp}); ⚠ хөтөлбөрийн зээл орсон эсэхийг эх сурвалж заагаагүй."   # тоо зохиохгүй
else:                                                                             # цуваа алга
    _mr_note = None                                                               # тэмдэглэлгүй
OUT["house_summary"] = {
    "n": len(_hs),                                                                # картын тоо
    "n_nominal_neg": sum(1 for h in _hs if h["fc_pct"] < 0),                      # нэрлэсэн таамаг сөрөг
    "n_new_neg": sum(1 for h in _hs if h["fc_pct"] < 0 and h["type"] == "Шинэ"),  # үүнээс шинэ байр
    "cement_fx_used": _cem["fx_used"] if _cem else None,                          # цементэд ханшийн нөлөө тооцсон эсэх
    "cement_r2": _cem["r2"] if _cem else None,                                    # цемент ↔ ханшийн R²
    "mortgage_rate": {"value": _mr[-1][1], "period": _mr[-1][0],                  # сүүлийн сарын хүү, %
                      "src": "Монголбанк — ипотекийн зээлийн статистик (stat.mongolbank.mn, тайлан 152): шинээр олгосон зээлийн жигнэсэн дундаж хүү, сараар",   # эх сурвалж
                      "prog6_value": _mr6[-1][1] if _mr6 else None,              # 6%-ийн хөтөлбөрийн хүү (ижил сар)
                      "prog6_period": _mr6[-1][0] if _mr6 else None,             # 6%-ийн хөтөлбөрийн сар
                      "mortgage_note": _mr_note,                                  # R40-8: 14.8% юу болох, хөтөлбөр орсон эсэх (1 өгүүлбэр)
                      "includes_prog6": True if _mr_incl else None,               # R40-8: эх сурвалжаар батлагдсан бол True, эс бөгөөс тодорхойгүй (null)
                      "bank_mnt_value": _mrbd.get(_mrp) if _mrp else None} if _mr else None,   # R40-8: хөтөлбөргүй банкны эх үүсвэрийн төгрөгийн ипотекийн хүү (ижил сар), %
    "mortgage_note": _mr_note,                                                    # R40-8: UX-ийн уншигч (AN.house_summary.mortgage_note)-д зориулж дээд түвшинд давхар
    "round_rule": "Тэгээс холдуулж бүхэлтгэнэ: үнэ 2 орон (сая ₮/м²), хувь 1 орон; fc_pct_r = (cagr + yoy) ÷ 2 → 1 орон; fc_r = last × (1 + fc_pct_r ÷ 100) → 2 орон."}   # R34-6: нэг дүрэм
# R40-6: нийт экспортын 3 сарын жилийн өсөлтийг гол бараагаар задлах (ҮСХ, гадаад худалдаа — өссөн дүнгээс сарынх)
def _cum_m(fname, col, val):
    """data/history/<fname>.csv-ийн оны эхнээс өссөн дүнг сарын дүн болгоно (1-р сар = өссөн дүн)."""
    d_ = pd.read_csv(os.path.join(D, "history", fname + ".csv"))                  # ҮСХ-ны өссөн дүн
    d_ = d_[d_[col].astype(str).str.strip() == val].drop_duplicates("time")       # нэг үзүүлэлт
    c_ = pd.Series(d_["value"].astype(float).values, index=pd.PeriodIndex(d_["time"].astype(str).str[:7], freq="M")).sort_index()   # сараар эрэмбэлэх
    m_ = c_.diff()                                                                # сарын дүн = өссөн дүнгийн зөрүү
    m_[c_.index.month == 1] = c_[c_.index.month == 1]                             # 1-р сар = өссөн дүн өөрөө
    return m_
try:
    _ex = _cum_m("trade_cum", "Гадаад худалдааны үндсэн үзүүлэлт", "Exports")       # нийт экспорт, сая $
    _co = _cum_m("coal_cum", "Статистик үзүүлэлт", "Value(USD.thous)") / 1000       # нүүрсний экспорт, сая $
    _cot = _cum_m("coal_cum", "Статистик үзүүлэлт", "Volume")                       # нүүрсний экспорт, мянган тонн
    _cu = _cum_m("copper_cum", "Статистик үзүүлэлт", "Value(USD.thous)") / 1000     # зэсийн баяжмалын экспорт, сая $
    _L = min(_ex.index[-1], _co.index[-1], _cu.index[-1])                         # 3 цуваанд байгаа сүүлийн сар
    _s3 = lambda s_, e_: float(s_[e_ - 2:e_].sum())                               # 3 сарын нийлбэр (e_ сар орно)
    _rows = []                                                                    # мөрүүд
    _tn, _tp = _s3(_ex, _L), _s3(_ex, _L - 12)                                    # нийт: энэ жил, өмнөх жил
    for _k, _n, _sr in (("coal", "Нүүрс", _co), ("copper", "Зэсийн баяжмал", _cu)):
        _a, _b = _s3(_sr, _L), _s3(_sr, _L - 12)                                  # 3 сарын дүн, сая $
        _rows.append({"key": _k, "name": _n, "now": round(_a, 1), "prev": round(_b, 1),   # энэ/өмнөх жил, сая $
                      "yoy": round((_a / _b - 1) * 100, 1), "contrib_pp": round((_a - _b) / _tp * 100, 1)})   # жилийн %, нийт өсөлтөд оруулсан пп
    _oa, _ob = _tn - sum(r["now"] for r in _rows), _tp - sum(r["prev"] for r in _rows)   # бусад = нийт − нүүрс − зэс (алт энд орсон)
    _rows.append({"key": "other", "name": "Бусад (алт орно)", "now": round(_oa, 1), "prev": round(_ob, 1),   # үлдэгдэл
                  "yoy": round((_oa / _ob - 1) * 100, 1), "contrib_pp": round((_oa - _ob) / _tp * 100, 1)})   # жилийн %, пп
    _va, _vb = _s3(_cot, _L), _s3(_cot, _L - 12)                                  # нүүрсний тоо хэмжээ, мянган тн
    OUT["fx_exp_mix"] = {"period": f"{_L - 2}–{_L}", "prev_period": f"{_L - 14}–{_L - 12}",   # харьцуулсан 3 сар
                         "total_now": round(_tn, 1), "total_prev": round(_tp, 1), "total_yoy": round((_tn / _tp - 1) * 100, 1),   # нийт экспорт, сая $ ба %
                         "rows": _rows,                                           # бараагаар
                         "coal_volume": {"now_kt": round(_va), "prev_kt": round(_vb), "yoy": round((_va / _vb - 1) * 100, 1),   # нүүрс тонноор (загварын f_coal)
                                         "usd_per_t_now": round(_s3(_co, _L) / _va * 1000, 1), "usd_per_t_prev": round(_s3(_co, _L - 12) / _vb * 1000, 1)},   # 1 тонны дундаж үнэ, $ (= дүн ÷ тоо)
                         "note": "Загварын «Нүүрсний экспорт» нь ТОО ХЭМЖЭЭ (мянган тонн); нийт экспорт ба энэ задаргаа нь ДҮН (сая $). Нүүрс тонноор буурсан ч 1 тонны үнэ өссөн тул доллараар өссөн.",   # тайлбар
                         "warn": "⚠ Алтны экспорт ҮСХ-ны «Экспорт гол бараагаар» хүснэгтэд байгаа ч сайтын өгөгдөлд хараахан татагдаагүй тул «Бусад»-д орсон.",   # алт тусдаа алга
                         "src": "ҮСХ (1212.mn) — Гадаад худалдааны үндсэн үзүүлэлт (DT_NSO_1400), Экспорт гол бараагаар (DT_NSO_1400_006V2), оны эхнээс өссөн дүнгээс сарынх",   # эх сурвалж
                         "in_model": {k_: f_.get("in_model") for k_, f_ in model.get("factors", {}).items()}}   # model.json-ийн 8 хүчин зүйл → загварт орсон эсэх (scripts/model.py CORE)
except Exception as _e40:                                                          # өгөгдөл дутуу бол
    OUT["fx_exp_mix"] = {"warn": f"⚠ Экспортын задаргаа тооцогдсонгүй: {_e40}"}    # хоосон биш, шалтгаантай
OUT = _fix_minus(OUT)                                                             # D22: бичихээс өмнө нэг удаа
json.dump(OUT, open(os.path.join(D, "analysis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("✓ analysis.json:", {k: (len(v) if isinstance(v, list) else "") for k, v in OUT.items()})
# 7.perf: Төсвийн өгөгдлийн мод (ftree) + татаасын хүлээн авагчийг тусдаа, нягт файлд — хуудас хойшлуулан (lazy) ачаална; analysis.json-д мөн хэвээр үлдэнэ
_FT_OUT = {"updated": OUT.get("updated"),                                        # analysis.json-той ижил шинэчилсэн цаг
           "ftree": (OUT.get("state") or {}).get("ftree"),                       # state.ftree — он бүрийн зарлага/орлогын мод
           "subs_rcp_years": ((OUT.get("state") or {}).get("subs_rcp") or {}).get("years")}   # state.subs_rcp.years — татаасын хүлээн авагч он бүрээр
with open(os.path.join(D, "ftree.json"), "w", encoding="utf-8") as _fh:           # data/ftree.json
    json.dump(_FT_OUT, _fh, ensure_ascii=False, separators=(",", ":"))           # нягт (зайгүй) бичлэг, монгол үсгээр
print("✓ ftree.json:", os.path.getsize(os.path.join(D, "ftree.json")), "байт")   # файлын хэмжээ
