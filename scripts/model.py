# -*- coding: utf-8 -*-
"""
ХАНШИЙН ЗАГВАР (түүхэн тестээр сонгосон «4 үндсэн хүчин зүйлийн индекс»)

Томьёо:
  z(хүчин зүйл)  = (утга − өнгөрсөн дундаж) ÷ өнгөрсөн стандарт хазайлт   (зөвхөн өнгөрсөн өгөгдлөөр)
  Индекс         = дундаж( z нүүрс, z урсгал данс 12с, z металл 3с, z бодит хүү )   (+ = төгрөгт сайн)
  12 сарын таамаг = 5 жилийн дундаж чиг + β × Индекс                          (β-г түүхээс тооцно, β < 0)
  Хүрээ          = таамаг ± түүхэн RMSE

Оролт : data/history/*.csv  (scripts/backtest_fetch.py татна)
Гаралт: data/model.json             — сүүлийн таамаг (Telegram, дашбоард уншина)
        data/history/panel.csv      — сар бүрийн нэгтгэсэн хүснэгт
        data/history/backtest_scores.csv — аргуудын харьцуулалт
        data/makro_history.xlsx     — Excel (бүх өгөгдөл, тайлбартай)
"""

import json                                                           # JSON бичих
import os                                                             # зам
import re                                                             # текст
from datetime import datetime, timezone, timedelta                    # огноо

import numpy as np                                                    # тооцоо
import pandas as pd                                                   # хүснэгт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # repo
H = os.path.join(ROOT, "data", "history")                             # түүхэн өгөгдөл
START_TEST = "2016-01"                                                # түүхэн тест эхлэх сар
CORE = ["f_coal", "f_ca12", "f_metal", "f_real"]                      # загварын 4 хүчин зүйл
NAMES = {                                                             # монгол нэр, тайлбар
    "f_coal": ("Нүүрсний экспорт", "3 сарын нийлбэр, жилээр %", "ҮСХ"),
    "f_ca12": ("Урсгал данс", "12 сарын нийлбэр, сая $", "ҮСХ (Монголбанкны төлбөрийн тэнцэл)"),
    "f_metal": ("Зэс + алтны үнэ", "3 сарын өөрчлөлтийн дундаж, %", "Дэлхийн банк Pink Sheet"),
    "f_real": ("Бодит хүү", "бодлогын хүү − инфляц, %", "ҮСХ"),
    "f_exp": ("Нийт экспорт", "3 сарын нийлбэр, жилээр %", "ҮСХ"),
    "f_imp": ("Импорт", "3 сарын нийлбэр, жилээр %", "ҮСХ"),
    "f_res12": ("Нөөцийн өөрчлөлт", "12 сарын нийлбэр, сая $", "ҮСХ (төлбөрийн тэнцэл)"),
    "f_fed6": ("Fed-ийн хүү", "6 сарын өөрчлөлт, пп", "federalreserve.gov"),   # R41: нэгж = пп (хувийн пункт), картын бичлэгтэй ижил
}

WHY = {                                                               # R40-6: хүчин зүйл индекст орсон/ороогүй шалтгаан (энгийн үгээр, кодын CORE-оос)
    "in": "Загварын 4 хүчин зүйлийн нэг — индекс нь 4-ийн z-онооны энгийн дундаж тул ¼ жинтэй орж, таамагт нөлөөлнө.",   # CORE-д орсон
    "out": "Зөвхөн мэдээлэл — индекс, таамагт ордоггүй (загварын 4 хүчин зүйлд сонгогдоогүй).",   # CORE-д ороогүй
    "f_imp": "Зөвхөн мэдээлэл — индекс, таамагт ордоггүй. Энд хадгалсан z нь импортын өсөлтийн түүхий оноо (+ = импорт ердийнхөөс их өссөн); хуудас үүнийг «төгрөгт нөлөөлөх чиглэл»-ээр эргүүлж харуулдаг тул импорт их өсөхөд хуудсан дээр «−» (төгрөгт муу) гарна.",   # R41: model.json-ийн z түүхий, хуудас тэмдгийг эргүүлдэг (FX.f_imp.bad)
}


# ---------------------------------------------------------------- 1. Унших
def rd(name):
    """data/history/<name>.csv-г уншина."""
    return pd.read_csv(os.path.join(H, name + ".csv"))


def series(df, filt=None, col="value"):
    """Хүснэгтээс нэг цуваа гаргаж сарын индекстэй болгоно."""
    for k, v in (filt or {}).items():
        df = df[df[k].astype(str).str.strip() == v]
    s = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce")
    s.index = pd.PeriodIndex(df["time"].astype(str).str[:7], freq="M")
    return s[~s.index.duplicated()].sort_index()


def from_cum(s):
    """Оны эхнээс хуримтлагдсан → тухайн сарынх (1-р сар = хуримтлагдсан)."""
    m = s.diff()
    m[s.index.month == 1] = s[s.index.month == 1]
    return m


def fed_series(idx):
    """ХНС-ийн өөрчлөлтийн жагсаалтаас (онгүй, шинээс хуучин руу) сарын цуваа үүсгэнэ."""
    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    yr, last, rec = idx.max().year, 13, {}
    for _, r in rd("fed_changes").iterrows():
        mo = months.index(str(r["date"]).split()[0]) + 1 if str(r["date"]).split()[0] in months else None
        if not mo:
            continue
        if mo >= last:                                                # сар өсвөл өмнөх он
            yr -= 1
        last = mo
        rec[pd.Period(f"{yr}-{mo:02d}", "M")] = float(re.findall(r"\d+\.\d+", str(r["level"]))[-1])
    return pd.Series(rec).sort_index().reindex(idx).ffill().bfill()


def load_panel():
    """Бүх цувааг нэг сарын хүснэгтэд нэгтгэнэ."""
    usd = series(rd("fx_month"), {"Үзүүлэлт": "USD"})
    idx = pd.period_range("2008-01", usd.index.max(), freq="M")
    tr, bop, pk = rd("trade_cum"), rd("bop_month"), rd("pink").replace("…", np.nan)
    cpi = None
    for base in ("2023=100", "2020=100", "2015=100"):                 # шинэ суурь давуу
        s = series(rd("cpi_yoy"), {"Суурь он": base})
        cpi = s if cpi is None else cpi.combine_first(s)
    pk.index = pd.PeriodIndex(pk["time"], freq="M")
    P = pd.DataFrame({
        "usd": usd,                                                    # ханш, сарын дундаж
        "coal_kt": from_cum(series(rd("coal_cum"), {"Статистик үзүүлэлт": "Volume"})),
        "exp_musd": from_cum(series(tr, {"Гадаад худалдааны үндсэн үзүүлэлт": "Exports"})),
        "imp_musd": from_cum(series(tr, {"Гадаад худалдааны үндсэн үзүүлэлт": "Imports"})),
        "ca_musd": series(bop, {"Үзүүлэлт": "I. CURRENT ACCOUNT"}),
        "res_flow_musd": series(rd("bop_reserve")),
        "cpi_yoy": cpi,
        "policy_rate": series(rd("policy_rate"), {"Үзүүлэлт": "Policy rate"}),
        "copper_usd_t": pd.to_numeric(pk["copper"], errors="coerce"),
        "gold_usd_oz": pd.to_numeric(pk["gold"], errors="coerce"),
    }).reindex(idx)
    P["fed_upper"] = fed_series(idx)
    for cur in ("CNY", "EUR", "RUB"):                                 # бусад валютын сарын дундаж (байвал)
        try:
            P[cur.lower()] = series(rd("fx_month"), {"Үзүүлэлт": cur}).reindex(idx)
        except Exception:
            P[cur.lower()] = np.nan
    # Хөрөнгийн бирж (ҮСХ): TOP-20 индекс хаалт, зах зээлийн үнэлгээ, арилжааны дүн — файл байвал л
    for col, fname, label in [("top20", "stock_main", "Close"), ("mcap_bn", "stock_main", "Market capitalization /billion togrogs/"),
                              ("stock_turnover_mn", "stock_sales", "Total turnover of stocks /million togrogs/")]:
        try:
            P[col] = series(rd(fname), {"Үзүүлэлт": label}).reindex(idx)
        except Exception:
            P[col] = np.nan
    P["policy_rate"] = P["policy_rate"].ffill()                       # шийдвэр хүртэл хэвээр
    for c in P.columns.drop(["usd", "fed_upper", "policy_rate"]):
        P[c] = P[c].ffill(limit=2)                                    # нийтлэлийн 1–2 сарын хоцролт
    return P.loc["2010-01":]


# ---------------------------------------------------------------- 2. Хүчин зүйлс
def factors(P):
    """Хүчин зүйлс ба тэдгээрийн z-оноо (зөвхөн өнгөрсөн өгөгдлөөр стандартчилна)."""
    r3 = lambda s: s.rolling(3).sum()
    yoy3 = lambda s: (r3(s) / r3(s).shift(12) - 1) * 100
    F = pd.DataFrame(index=P.index)
    F["f_coal"] = yoy3(P["coal_kt"])
    F["f_exp"] = yoy3(P["exp_musd"])
    F["f_imp"] = yoy3(P["imp_musd"])
    F["f_ca12"] = P["ca_musd"].rolling(12).sum()
    F["f_res12"] = P["res_flow_musd"].rolling(12).sum()
    F["f_metal"] = ((P["copper_usd_t"].pct_change(3) + P["gold_usd_oz"].pct_change(3)) / 2) * 100
    F["f_real"] = P["policy_rate"] - P["cpi_yoy"]
    F["f_fed6"] = P["fed_upper"].diff(6)
    Z = ((F - F.expanding(36).mean()) / F.expanding(36).std()).clip(-3, 3)
    return F, Z


# ---------------------------------------------------------------- 3. Загвар ба түүхэн тест
def run(P, F, Z):
    M = pd.DataFrame(index=P.index)
    M["y12"] = (P["usd"].shift(-12) / P["usd"] - 1) * 100             # зорилт: 12 сарын дараах өөрчлөлт
    M["past12"] = (P["usd"] / P["usd"].shift(12) - 1) * 100
    M["drift"] = M["past12"].rolling(60, min_periods=36).mean().shift(12)  # 5 жилийн чиг (мэдэгдэж буй)
    M["index"] = Z[CORE].mean(axis=1)                                 # 4 хүчин зүйлийн индекс
    M["forecast"], M["beta"] = np.nan, np.nan
    for t in M.loc[START_TEST:].index:                                # walk-forward: өнгөрсөн өгөгдлөөр л
        tr = M.loc[: t - 12, ["index", "y12", "drift"]].dropna()
        if len(tr) < 36 or M.loc[t, ["index", "drift"]].isna().any():
            continue
        x, y = tr["index"], tr["y12"] - tr["drift"]
        b = (x * y).sum() / (x * x).sum()                             # чиг дээрх нэмэлт нөлөө
        M.loc[t, ["forecast", "beta"]] = M.loc[t, "drift"] + b * M.loc[t, "index"], b
    M["naive0"] = 0.0
    return M


def scores(M):
    """Аргуудыг харьцуулна: RMSE (бага нь сайн), корреляц, чиглэл зөв таасан %."""
    out = []
    for c, label in [("naive0", "Ханш өөрчлөгдөхгүй"), ("drift", "5 жилийн дундаж чиг"),
                     ("forecast", "4 хүчин зүйлийн загвар")]:
        d = M.loc[START_TEST:, list(dict.fromkeys([c, "y12", "drift"]))].dropna()
        d = d[M.loc[d.index, "forecast"].notna()]                     # ижил саруудаар харьцуулна
        e = d[c] - d["y12"]
        hit = (np.sign(d[c] - d["drift"]) == np.sign(d["y12"] - d["drift"])).mean() * 100 if c == "forecast" else np.nan
        out.append({"арга": label, "сар": len(d), "RMSE_%": round(float(np.sqrt((e ** 2).mean())), 2),
                    "MAE_%": round(float(e.abs().mean()), 2),
                    "корреляц": round(float(d[c].corr(d["y12"])), 2) if c != "naive0" else None,
                    "чиглэл_зөв_%": round(float(hit), 1) if c == "forecast" else None})
    return pd.DataFrame(out)


PERIODS = [("2016", "2019"), ("2020", "2022"), ("2023", "2025")]      # R42-8: хугацаагаар задлах үе (он)


def backtest_detail(M):
    """R42-8: түүхэн тестийн хугацаа (эхлэх/дуусах сар, тоо) ба үе тус бүрийн RMSE, MAE."""
    d = M.loc[START_TEST:, ["forecast", "drift", "naive0", "y12"]].dropna()   # scores()-той ижил сарууд
    err = lambda x, c: x[c] - x["y12"]                                # таамгийн алдаа = таамаг − бодит
    rm = lambda e: round(float(np.sqrt((e ** 2).mean())), 2)          # RMSE: том алдааг илүү шийтгэнэ
    ma = lambda e: round(float(e.abs().mean()), 2)                    # MAE: энгийн дундаж алдаа
    meta = {"эхлэх": str(d.index.min()), "дуусах": str(d.index.max()), "сар": len(d),   # таамаг гаргасан эхний, сүүлийн сар
            "зорилт_эхлэх": str(d.index.min() + 12), "зорилт_дуусах": str(d.index.max() + 12),   # таамагласан (12 сарын дараах) сар
            "тайлбар": "эхлэх/дуусах = таамаг гаргасан сар; зорилт = 12 сарын дараах шалгасан сар"}   # уншигчид
    periods = []                                                      # үе тус бүр
    for a, b in PERIODS:
        x = d.loc[a:b]                                                # тухайн үеийн сарууд
        if x.empty:                                                   # хоосон үеийг алгасна
            continue
        lab = f"{x.index.min()}–{x.index.max()}"                     # бодит эхлэх–дуусах сар
        periods.append({"үе": lab, "сар": len(x),                     # үеийн нэр ба сарын тоо
                        "загвар_RMSE_%": rm(err(x, "forecast")), "загвар_MAE_%": ma(err(x, "forecast")),   # загвар
                        "чиг_RMSE_%": rm(err(x, "drift")), "чиг_MAE_%": ma(err(x, "drift")),   # 5 жилийн чиг
                        "хэвээр_RMSE_%": rm(err(x, "naive0")), "хэвээр_MAE_%": ma(err(x, "naive0"))})   # ханш өөрчлөгдөхгүй
    return meta, periods


# ---------------------------------------------------------------- 4. Гаралт
def stock_summary(P):
    """Хөрөнгийн биржийн сүүлийн сарын тойм: TOP-20, сараар ба жилээр %, зах зээлийн үнэлгээ."""
    s = P["top20"].dropna()
    if s.empty:
        return None
    t = s.index.max()
    pct = lambda k: None if (t - k) not in s.index else round(float(s[t] / s[t - k] - 1) * 100, 2)
    usd = P.loc[t, "usd"]
    return {"period": str(t), "top20": round(float(s[t]), 2), "mom_pct": pct(1), "yoy_pct": pct(12),
            "yoy_usd_pct": None if (t - 12) not in s.index else
            round(float((s[t] / usd) / (s[t - 12] / P.loc[t - 12, "usd"]) - 1) * 100, 2),   # доллараар тооцсон өгөөж
            "mcap_bn": None if pd.isna(P.loc[t, "mcap_bn"]) else round(float(P.loc[t, "mcap_bn"]), 1),
            "turnover_mn": None if pd.isna(P.loc[t, "stock_turnover_mn"]) else round(float(P.loc[t, "stock_turnover_mn"]), 1),
            "src": "ҮСХ (МХБ-ийн мэдээгээр)"}


def export(P, F, Z, M, S):
    ub = timezone(timedelta(hours=8))
    last = M["forecast"].dropna().index.max()                         # таамаг гарсан сүүлийн сар
    rmse = float(S.loc[S["арга"] == "4 хүчин зүйлийн загвар", "RMSE_%"].iloc[0])
    base = float(P.loc[last, "usd"])
    fc = float(M.loc[last, "forecast"])
    model = {
        "updated": datetime.now(ub).isoformat(timespec="minutes"),
        "as_of": str(last), "usd_base": round(base, 2),
        "index": round(float(M.loc[last, "index"]), 2), "beta": round(float(M.loc[last, "beta"]), 2),
        "drift_pct": round(float(M.loc[last, "drift"]), 2),
        "forecast_pct": round(fc, 2), "forecast_usd": round(base * (1 + fc / 100)),
        "low_usd": round(base * (1 + (fc - rmse) / 100)), "high_usd": round(base * (1 + (fc + rmse) / 100)),
        "horizon": str(last + 12), "rmse_pct": rmse,
        "factors": {f: {"name": NAMES[f][0], "unit": NAMES[f][1], "src": NAMES[f][2],
                        "value": None if pd.isna(F.loc[last, f]) else round(float(F.loc[last, f]), 2),
                        "z": None if pd.isna(Z.loc[last, f]) else round(float(Z.loc[last, f]), 2),
                        "in_model": f in CORE,
                        "why": WHY.get(f) or WHY["in" if f in CORE else "out"],   # R40-6: яагаад орсон/ороогүй (1 өгүүлбэр)
                        **({"prev_value": round(float(F.loc[last - 12, f]), 2), "prev_period": str(last - 12)}   # R40-6: 12 сарын өмнөх 12 сарын нийлбэр (өмнөх жил)
                           if f == "f_ca12" and (last - 12) in F.index and pd.notna(F.loc[last - 12, f]) else {})} for f in NAMES},   # зөвхөн урсгал дансанд, бодогдвол
        "stock": stock_summary(P),
        "backtest": S.astype(object).where(S.notna(), None).to_dict(orient="records"),  # NaN → null
    }
    model["backtest_meta"], model["backtest_periods"] = backtest_detail(M)   # R42-8: хугацаа, үеийн задаргаа (хуучин түлхүүр хэвээр)
    json.dump(model, open(os.path.join(ROOT, "data", "model.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    panel = pd.concat([P, F, Z.add_prefix("z_"), M], axis=1)
    panel.index = panel.index.astype(str)
    panel.to_csv(os.path.join(H, "panel.csv"), index_label="month")
    S.to_csv(os.path.join(H, "backtest_scores.csv"), index=False)

    # Excel: тайлбар, түүхий өгөгдөл, хүчин зүйлс, загвар, харьцуулалт
    readme = pd.DataFrame({"Тайлбар": [
        "Макро шинжээч — албан эх сурвалжийн сар бүрийн түүхэн өгөгдөл",
        f"Шинэчилсэн: {model['updated']}",
        "Эх сурвалж: ҮСХ (data.1212.mn API), Монголбанк, Дэлхийн банк Pink Sheet, federalreserve.gov",
        "Загвар: 12 сарын ханшийн өөрчлөлт = 5 жилийн чиг + β × Индекс",
        "Индекс = дундаж(z нүүрс, z урсгал данс, z металл, z бодит хүү); + = төгрөгт сайн",
        f"Одоогийн таамаг ({model['horizon']}): {model['forecast_usd']}₮ (хүрээ {model['low_usd']}–{model['high_usd']}₮)",
        "Түүхэн тестийн RMSE нь таамгийн дундаж алдаа (%)",
        "Боловсролын зорилготой. Хөрөнгө оруулалтын баталгаат зөвлөгөө биш.",
    ]})
    names = {k: v[0] for k, v in NAMES.items()}
    with pd.ExcelWriter(os.path.join(ROOT, "data", "makro_history.xlsx"), engine="openpyxl") as xw:
        readme.to_excel(xw, sheet_name="Тайлбар", index=False)
        P.rename_axis("Сар").to_excel(xw, sheet_name="Түүхий өгөгдөл")
        F.rename(columns=names).rename_axis("Сар").to_excel(xw, sheet_name="Хүчин зүйлс")
        Z.rename(columns=names).rename_axis("Сар").to_excel(xw, sheet_name="Z-оноо")
        M.rename_axis("Сар").to_excel(xw, sheet_name="Загвар ба таамаг")
        S.to_excel(xw, sheet_name="Түүхэн тест", index=False)
    return model


if __name__ == "__main__":
    P = load_panel()
    F, Z = factors(P)
    M = run(P, F, Z)
    S = scores(M)
    print(S.to_string(index=False))
    m = export(P, F, Z, M, S)
    print(json.dumps({k: m[k] for k in ("as_of", "index", "forecast_pct", "forecast_usd", "low_usd", "high_usd", "horizon")},
                     ensure_ascii=False))
