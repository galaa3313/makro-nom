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
import json                                                           # JSON
import math                                                           # магадлал (erf)
import os                                                             # зам
from datetime import datetime, timezone, timedelta                    # огноо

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
OUT = {"updated": datetime.now(UB).isoformat(timespec="minutes"), "fx_fc_pct": FC}

Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))                # стандарт хэвийн тархалтын CDF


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
    row["p_stronger"] = round(100 * Phi((math.log(BASE) - math.log(mid)) / sig), 1)   # төгрөг чангарах магадлал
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
OUT["policy"] = {
    "current": pol, "cpi": pi, "real": round(pol - pi, 2), "taylor": round(taylor, 1),
    "similar_months": n,
    "p_up": round(100 * (cond["d6"] > 0).mean(), 0) if n else None,
    "p_hold": round(100 * (cond["d6"] == 0).mean(), 0) if n else None,
    "p_down": round(100 * (cond["d6"] < 0).mean(), 0) if n else None,
    "avg_up": round(float(cond.loc[cond["d6"] > 0, "d6"].mean()), 2) if n and (cond["d6"] > 0).any() else None,
}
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

# ---------------------------------------------------------------- 3–4. Барааны үнэ ба ханшийн дамжих нөлөө
pr = load_ex("prices")
usd = P["usd"]
GOODS = [("Gasoline, AI-92", "Бензин АИ-92 (1 л)", "fuel"), ("Diesel", "Дизель түлш (1 л)", "fuel"),
         ("Mutton, with bones", "Хонины мах, ястай (кг)", "meat"), ("Beef, with bones", "Үхрийн мах, ястай (кг)", "meat"),
         ("Beef, without bones", "Үхрийн мах, цул (кг)", "meat"), ("Horse meat", "Адууны мах (кг)", "meat"),
         ("Goat meat", "Ямааны мах (кг)", "meat"), ("Chicken", "Тахианы гуя, импорт (кг)", "meat"),
         ("Flour, first grade", "Гурил, 1-р гурил (кг)", "food"), ("Flour, second grade", "Гурил, 2-р гурил (кг)", "food"),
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
                  "fc_pct": round(fc, 1), "fc_price": round(last * (1 + fc / 100))})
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
        scen.append({"name": nm, "pct": round(pct, 1), "price": round(float(ai.iloc[-1]) * (1 + pct / 100))})
    OUT["fuel"] = {"ai92": round(float(ai.iloc[-1])), "period": str(ai.index[-1]),
                   "brent": round(float(brent.iloc[-1]), 1), "brent_period": str(brent.index[-1]),
                   "brent_yoy": round((float(brent.iloc[-1]) / float(brent.iloc[-13]) - 1) * 100, 1),
                   "beta": round(best["b"], 2), "lag": best["lag"], "r2": round(best["r2"], 2),
                   "cpi_per_10": None if k_cpi is None else round(k_cpi * 10, 2), "scenarios": scen}
    for g in goods:                                                   # АИ-92-ын таамгийг Brent загвараар солино
        if g["key"].startswith("Gasoline"):
            g["fc_pct"], g["fc_price"], g["fuel_model"] = scen[0]["pct"], scen[0]["price"], True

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
        fc = (cagr + last12) / 2                                       # төв таамаг = 2 чигийн дундаж
        k = dict(zip(hm["dims"], s["k"]))
        house.append({"type": "Шинэ" if "new" in str(k).lower() else "Хуучин",
                      "district": next((x for x in s["k"] if "apartment" not in x.lower() and "price" not in x.lower()), s["k"][-1]),
                      "last": round(float(v.iloc[-1]), 2), "period": str(v.index[-1]),
                      "cagr": round(cagr, 1), "yoy": round(last12, 1), "fc_pct": round(fc, 1),
                      "fc": round(float(v.iloc[-1]) * (1 + fc / 100), 2),
                      "real_fc": round(fc - OUT["policy"]["cpi"], 1)})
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
if wa:
    wmap = {}
    for s in wa["series"]:
        if not any(w in x.lower() for x in s["k"] for w in ("total", "both", "national average")):
            continue
        vals = [(t, v) for t, v in zip(wa["times"], s["v"]) if v is not None]
        if vals:
            reg_name = next((x for x in s["k"] if not any(w in x.lower() for w in ("total", "both", "male", "female", "national average"))), "Total")
            wmap[reg_name] = {"wage": vals[-1][1], "wq": vals[-1][0], "wage_yoy": round((vals[-1][1] / vals[-5][1] - 1) * 100, 1) if len(vals) > 4 else None}
    for r in reg:
        r.update(wmap.get(r["region"], {}))
    for k, v in wmap.items():
        if not any(r["region"] == k for r in reg):
            reg.append({"region": k, **v})
OUT["regions"] = reg

json.dump(OUT, open(os.path.join(D, "analysis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("✓ analysis.json:", {k: (len(v) if isinstance(v, list) else "") for k, v in OUT.items()})
