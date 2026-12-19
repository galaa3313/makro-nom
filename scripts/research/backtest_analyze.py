# -*- coding: utf-8 -*-
# СУДАЛГААНЫ скрипт: олон аргыг харьцуулсан (ridge, тулгуур, хуучин оноо). Үндсэн загвар нь scripts/model.py.
"""
Түүхэн тест: албан эх сурвалжийн сар бүрийн цуваагаар
«12 сарын дараах USD/MNT ханшийн өөрчлөлт»-ийг ямар арга хамгийн сайн таамагладгийг шалгана.
Оролт: data/history/*.csv   Гаралт: data/history/backtest_*.csv, docs/backtest/*.png, консолд дүн
"""

import json, os, re                                                    # файл, текст
import numpy as np                                                    # тоо бодох
import pandas as pd                                                   # хүснэгт
from sklearn.linear_model import RidgeCV                              # регресс (хэт тааруулахаас хамгаалсан)

H = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "history")  # repo/data/history
rd = lambda n: pd.read_csv(os.path.join(H, n + ".csv"))              # CSV унших


def monthly(df, name, filt=None, col="value"):
    """Хүснэгтээс нэг цуваа гаргаж, сарын индекстэй болгоно."""
    if filt:
        for k, v in filt.items():
            df = df[df[k].astype(str).str.strip() == v]
    s = df.set_index(pd.PeriodIndex(df["time"].astype(str), freq="M"))[col]
    s = pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")
    return s[~s.index.duplicated()].sort_index().rename(name)


def from_cum(s):
    """Оны эхнээс хуримтлагдсан → сарын дангаараа (1-р сар = хуримтлагдсан)."""
    m = s.diff()
    m[s.index.month == 1] = s[s.index.month == 1]
    return m


# ---------- 1. Цуваануудыг унших ----------
fx = monthly(rd("fx_month"), "usd", {"Үзүүлэлт": "USD"})               # сарын дундаж ханш
coal = from_cum(monthly(rd("coal_cum"), "coal", {"Статистик үзүүлэлт": "Volume"}))
coal_val = from_cum(monthly(rd("coal_cum"), "coal_usd", {"Статистик үзүүлэлт": "Value(USD.thous)"}))
cu_val = from_cum(monthly(rd("copper_cum"), "cu_usd", {"Статистик үзүүлэлт": "Value(USD.thous)"}))
tr = rd("trade_cum")
exp_ = from_cum(monthly(tr, "exp", {"Гадаад худалдааны үндсэн үзүүлэлт": "Exports"}))
imp = from_cum(monthly(tr, "imp", {"Гадаад худалдааны үндсэн үзүүлэлт": "Imports"}))
bop = rd("bop_month")
ca = monthly(bop, "ca", {"Үзүүлэлт": "I. CURRENT ACCOUNT"})
res_flow = monthly(rd("bop_reserve"), "res_flow")                     # нөөцийн актив (урсгал)
cpi_df = rd("cpi_yoy")
cpi = None
for base in ("2023=100", "2020=100", "2015=100"):                     # шинэ суурийг давуу эрхтэй нийлүүлнэ
    s = monthly(cpi_df, "cpi", {"Суурь он": base})
    cpi = s if cpi is None else cpi.combine_first(s)
pr = monthly(rd("policy_rate"), "policy", {"Үзүүлэлт": "Policy rate"})
pk = rd("pink")
pk = pk.replace("…", np.nan)
pk.index = pd.PeriodIndex(pk["time"], freq="M")
copper_p = pd.to_numeric(pk["copper"], errors="coerce")
gold_p = pd.to_numeric(pk["gold"], errors="coerce")
coal_p = pd.to_numeric(pk["coal_aus"], errors="coerce")

# Fed: өөрчлөлтийн хүснэгтэд он байхгүй → дарааллаас он тогтооно (шинээс хуучин руу)
fc = rd("fed_changes")
yr, last_m, recs = 2026, 13, []
mn = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                   "August", "September", "October", "November", "December"], 1)}
for _, r in fc.iterrows():
    mo = mn.get(str(r["date"]).split()[0])
    if not mo:
        continue
    if mo >= last_m:                                                  # сар өсвөл өмнөх он руу шилжсэн
        yr -= 1
    last_m = mo
    up = float(re.findall(r"\d+\.\d+", str(r["level"]))[-1])
    recs.append((pd.Period(f"{yr}-{mo:02d}", "M"), up))
fed = pd.Series(dict(recs)).sort_index()
idx = pd.period_range("2008-01", fx.index.max(), freq="M")
fed = fed.reindex(idx).ffill().bfill().rename("fed")

# ---------- 2. Хүснэгт нэгтгэх ----------
D = pd.concat([fx, coal, coal_val, cu_val, exp_, imp, ca, res_flow, cpi, pr], axis=1).reindex(idx)
D["copper_p"], D["gold_p"], D["coal_p"], D["fed"] = copper_p.reindex(idx), gold_p.reindex(idx), coal_p.reindex(idx), fed
D["policy"] = D["policy"].ffill()                                    # бодлогын хүү = шийдвэр хүртэл хэвээр (шат)
for c in ["coal", "coal_usd", "cu_usd", "exp", "imp", "ca", "res_flow", "cpi", "copper_p", "gold_p", "coal_p"]:
    D[c] = D[c].ffill(limit=2)                                        # нийтлэлийн 1–2 сарын хоцролтыг нөхнө
D = D.loc["2010-01":]

# Зорилтот хувьсагч: 12 сарын дараах ханшийн өөрчлөлт (%)
D["y12"] = (D["usd"].shift(-12) / D["usd"] - 1) * 100
D["past12"] = (D["usd"] / D["usd"].shift(12) - 1) * 100                # өнгөрсөн 12 сарын өөрчлөлт

# ---------- 3. Хүчин зүйлс (3 сарын гөлгөршүүлэлттэй) ----------
r3 = lambda s: s.rolling(3).sum()
yoy3 = lambda s: (r3(s) / r3(s).shift(12) - 1) * 100
D["f_coal"] = yoy3(D["coal"])                                         # нүүрсний хэмжээ, жилээр %
D["f_exp"] = yoy3(D["exp"])                                           # нийт экспорт
D["f_imp"] = yoy3(D["imp"])                                           # импорт
D["f_ca12"] = D["ca"].rolling(12).sum()                               # 12 сарын урсгал данс, сая $
D["f_res12"] = D["res_flow"].rolling(12).sum()                        # 12 сарын нөөцийн өөрчлөлт, сая $
D["f_metal"] = ((D["copper_p"] / D["copper_p"].shift(3) - 1) + (D["gold_p"] / D["gold_p"].shift(3) - 1)) * 50
D["f_real"] = D["policy"] - D["cpi"]                                  # бодит хүү
D["f_fed6"] = D["fed"] - D["fed"].shift(6)                            # Fed 6 сарын өөрчлөлт
D["f_cpi"] = D["cpi"]

# ---------- 4. Хуучин арга (анхны онооны дүрмийг давтана) ----------
sgn = lambda x, g, b: np.where(x > g, 1, np.where(x < b, -1, 0))
coal_m_yoy = (D["coal"] / D["coal"].shift(12) - 1) * 100
old = (3 * sgn(coal_m_yoy, 5, -5)
       + 2 * sgn((D["copper_p"].pct_change() + D["gold_p"].pct_change()) * 50, 1, -1)
       + 2 * sgn(D["res_flow"], 0, 0)
       + 1 * sgn(D["ca"], 0, 0)
       + 1 * np.where(D["f_imp"] < 0, 1, np.where(D["f_imp"] > 10, -1, 0))
       + 1 * np.sign(D["policy"].diff().fillna(0))
       + 1 * -np.sign(D["fed"].diff().fillna(0)))
D["old_score"] = old
D["old_fc"] = np.clip(np.where(old >= 0, 4.5 - 0.62 * old, 4.5 + 0.214 * -old), -2, 12)

# ---------- 5. Хувьсагчийг стандартчилах (зөвхөн өнгөрсөн өгөгдлөөр — ирээдүйг харахгүй) ----------
F = ["f_coal", "f_exp", "f_imp", "f_ca12", "f_res12", "f_metal", "f_real", "f_fed6", "f_cpi", "past12"]
Z = pd.DataFrame(index=D.index)
for f in F:
    m = D[f].expanding(36).mean().shift(0)
    s = D[f].expanding(36).std()
    Z[f] = ((D[f] - m) / s).clip(-3, 3)

# 4 тулгуурт арга (санал болгосон): + = төгрөгт сайн
P = pd.DataFrame(index=D.index)
P["A_flow"] = Z[["f_coal", "f_exp", "f_metal", "f_ca12"]].mean(axis=1) - 0.5 * Z["f_imp"]
P["B_buffer"] = Z["f_res12"]
P["C_rate"] = Z["f_real"] - 0.5 * Z["f_fed6"]
D["pillar_idx"] = (3 * P["A_flow"] + 2 * P["B_buffer"] + 2 * P["C_rate"]) / 7

# ---------- 6. Түүхэн тест: өргөжих цонхтой (walk-forward), 2016 оноос ----------
def walk(cols, name, start="2016-01"):
    """Тухайн сар хүртэлх өгөгдлөөр л сургаж, дараагийн сарын 12-сарын таамгийг гаргана."""
    pred = pd.Series(index=D.index, dtype=float)
    for t in D.loc[start:].index:
        train = D.loc[: t - 12]                                       # зорилт нь мэдэгдэж дууссан саруудыг л
        X = Z.loc[train.index, cols]
        ok = X.notna().all(axis=1) & train["y12"].notna()
        if ok.sum() < 36 or Z.loc[t, cols].isna().any():
            continue
        mdl = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(X[ok], train["y12"][ok])
        pred[t] = mdl.predict(Z.loc[[t], cols])[0]
    D[name] = pred


walk(F, "ridge_fc")                                                    # бүх хүчин зүйлтэй регресс
walk(["f_real", "f_cpi", "past12"], "rate_fc")                         # зөвхөн хүү, инфляц, өнгөрсөн чиг


# Тулгуурын индексийг ханш руу хөрвүүлэх коэффициентыг өнгөрсөн өгөгдлөөр л тогтооно
pf = pd.Series(index=D.index, dtype=float)
for t in D.loc["2016-01":].index:
    tr_ = D.loc[: t - 12, ["pillar_idx", "y12"]].dropna()
    if len(tr_) < 36 or pd.isna(D.loc[t, "pillar_idx"]):
        continue
    b, a = np.polyfit(tr_["pillar_idx"], tr_["y12"], 1)
    pf[t] = a + b * D.loc[t, "pillar_idx"]
D["pillar_fc"] = pf

# Энгийн жишиг аргууд
D["naive0"] = 0.0                                                     # «ханш өөрчлөгдөхгүй»
D["drift"] = D["past12"].rolling(60, min_periods=36).mean().shift(12)  # сүүлийн 5 жилийн дундаж
D["ppp"] = D["cpi"] - 2.5                                             # инфляцын зөрүү (АНУ ≈2.5%)


def score(col):
    """Чанарын үзүүлэлт: RMSE, MAE, корреляц, чиглэл зөв таасан хувь (5 жилийн дунджаас дээш/доош)."""
    d = D.loc["2016-01":, list(dict.fromkeys([col, "y12", "drift"]))].dropna()
    e = d[col] - d["y12"]
    hit = (np.sign(d[col] - d["drift"]) == np.sign(d["y12"] - d["drift"])).mean() * 100
    return {"арга": col, "N": len(d), "RMSE": round(np.sqrt((e ** 2).mean()), 2), "MAE": round(e.abs().mean(), 2),
            "корреляц": round(d[col].corr(d["y12"]), 2), "чиглэл_зөв_%": round(hit, 1)}


res = pd.DataFrame([score(c) for c in ["naive0", "drift", "ppp", "old_fc", "pillar_fc", "rate_fc", "ridge_fc"]])
print(res.to_string(index=False))

# Хүчин зүйл бүрийн дангаараа хамаарал (ирээдүйн 12 сарын ханштай)
corr = {f: round(D.loc["2012":, f].corr(D.loc["2012":, "y12"]), 2) for f in F + ["old_score", "pillar_idx"]}
print("\nКорреляц (хүчин зүйл ↔ 12 сарын дараах ханшийн өөрчлөлт):")
print(json.dumps(corr, ensure_ascii=False, indent=1))

# Одоогийн утгууд ба таамаг
last = D.dropna(subset=["usd"]).index.max()
cur = D.loc[last]
print("\nСүүлийн сар:", last, "ханш", cur["usd"])
for c in ["pillar_idx", "pillar_fc", "rate_fc", "ridge_fc", "drift", "ppp", "old_fc"]:
    v = D[c].dropna()
    print(f"  {c}: {v.iloc[-1]:.2f} ({v.index[-1]})" if len(v) else f"  {c}: —")
print("\nОдоогийн хүчин зүйлс (z-оноо):")
print(Z.dropna(how="all").iloc[-1].round(2).to_string())
print("\nОдоогийн тулгуурууд:")
print(P.dropna(how="all").iloc[-1].round(2).to_string())

D.to_csv(os.path.join(H, "research_panel.csv"))
res.to_csv(os.path.join(H, "research_scores.csv"), index=False)


# ---------- 7. Бат бөх хувилбар: онолоор тэмдэг нь тогтсон 4 үндсэн хүчин зүйл, тэнцүү жин ----------
# + = төгрөгт сайн. Жинг өгөгдлөөр тааруулахгүй (хэт тааруулалтаас сэргийлнэ).
D["core_idx"] = Z[["f_coal", "f_ca12", "f_metal", "f_real"]].mean(axis=1)
D["core_idx_n"] = Z[["f_coal", "f_ca12", "f_metal", "f_real"]].notna().sum(axis=1)


def drift_plus(idx_col, name, start="2016-01"):
    """Таамаг = 5 жилийн чиг + β × индекс. β-г зөвхөн өнгөрсөн өгөгдлөөр тогтооно."""
    out, betas = pd.Series(index=D.index, dtype=float), {}
    for t in D.loc[start:].index:
        tr_ = D.loc[: t - 12, [idx_col, "y12", "drift"]].dropna()
        if len(tr_) < 36 or pd.isna(D.loc[t, idx_col]) or pd.isna(D.loc[t, "drift"]):
            continue
        x, y = tr_[idx_col], tr_["y12"] - tr_["drift"]
        beta = (x * y).sum() / (x * x).sum()                          # тогтмолгүй регресс (чиг дээр нэмэгдэх нөлөө)
        out[t] = D.loc[t, "drift"] + beta * D.loc[t, idx_col]
        betas[t] = beta
    D[name] = out
    return pd.Series(betas)


b_core = drift_plus("core_idx", "core_fc")
D["old_idx"] = D["old_score"] / 10
b_old = drift_plus("old_idx", "old2_fc")
res2 = pd.DataFrame([score(c) for c in ["naive0", "drift", "old_fc", "old2_fc", "core_fc"]])
print("\n=== Бат бөх хувилбарууд ===")
print(res2.to_string(index=False))
print("core_idx ↔ y12 корреляц:", round(D.loc["2012":, "core_idx"].corr(D.loc["2012":, "y12"]), 2))
print("Сүүлийн β (core):", round(b_core.iloc[-1], 2), " одоогийн core_idx:", round(D["core_idx"].dropna().iloc[-1], 2),
      " core_fc:", round(D["core_fc"].dropna().iloc[-1], 2))
# Хугацааны хэсгээр (тогтвортой эсэх)
for a, b in [("2016-01", "2019-12"), ("2020-01", "2022-12"), ("2023-01", "2025-11")]:
    d = D.loc[a:b, ["core_fc", "drift", "y12"]].dropna()
    if len(d):
        print(f"  {a}–{b}: core RMSE {np.sqrt(((d.core_fc-d.y12)**2).mean()):.2f} vs drift {np.sqrt(((d.drift-d.y12)**2).mean()):.2f}")
D.to_csv(os.path.join(H, "research_panel.csv"))
pd.concat([res, res2]).drop_duplicates("арга").to_csv(os.path.join(H, "research_scores.csv"), index=False)
