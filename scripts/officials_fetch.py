"""УИХ-ын гишүүдийн хөрөнгө, орлогын мэдүүлэг → data/officials.json

Эх сурвалж (албан ёсны, нийтэд нээлттэй):
  • parliament.mn API — гишүүдийн жагсаалт, нам, тойрог, ХАСХОМ холбоос (hom_url)
  • xacxom.iaac.mn API — Авлигатай тэмцэх газрын ХАСХОМ систем: сүүлийн 5 жилийн мэдүүлгийн
    хураангуй (Авлигын эсрэг хуулийн 14.3). Дүн МЯНГАН ₮-өөр ирдэг → ₮ болгоно.
Арга барилыг нээлттэй кодын (MIT) аргачлалаас суралцав.

Дүрэм (буруутгахгүй, зөвхөн тоо):
  • Мэдүүлэг бол буруутгал биш; өөрчлөлтийн шалтгааныг (өв, худалдаа, цалин) эх мэдүүлгээс шалгана.
  • Мөр бүрийг (барилга, тээвэр, газар, хадгаламж, авлага, бусад) тухайн гишүүний бусад онуудтай нь харьцуулна:
    нэг мөрийн утга бусад жилийнхээсээ 300 дахин буюу түүнээс их үсэрч, том тал нь ≥1 тэрбум ₮ бол ТОМ талын оныг «⚠» гэж тэмдэглэж,
    харьцуулалтад оруулахгүй (харьцаа 700–1,400 буюу ≈1000× бол «мянган ₮ / ₮» алдаа байж болзошгүй → value_if_thousand;
    бусад үед «бичлэгийн алдаа эсвэл бодит өөрчлөлт»). Нийт дүнгээр (20×) шалгадаггүй.
  • 2025 онд нэг мөр өмнөх оны ≥1 тэрбум ₮-өөс 0 болсон бол zero_rows + «маягтын өөрчлөлт эсвэл бодит бууралт ⚠».
  • Хөрөнгө 30%-иас их буурч, бууралтын 70%+ нь нэг мөрөөс бол drop_reason-д тэр мөрийг бичнэ (баримт, дүгнэлт биш).
  • Хөрөнгө ▲50%+ өссөн бол rise_reason-д хамгийн их өссөн мөрийг бичнэ (өмнө → дараа).
  • `python3 scripts/officials_fetch.py --offline` — сүлжээгүйгээр одоо байгаа data/officials.json-ийг дахин тэмдэглэнэ.
  • 50 сая ₮-өөс бага суурьтай өөрчлөлтийн хувийг харуулахгүй; 500%-иас их бол «500%+».
  • Гишүүдийн зургийг татахгүй, хадгалахгүй.
"""
import datetime as dt
import json
import os
import re
import statistics
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "officials.json")
UA = {"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)", "Accept": "application/json", "Accept-Language": "mn,en;q=0.8"}
ROSTER = "https://parliament.mn/api/parliament/members/"
DETAIL = "https://parliament.mn/api/parliament/members/{}/"
ELECT = "https://parliament.mn/api/election/members/{}/results/"
XAC = "https://xacxom.iaac.mn/api/public/xacxom/{}"
XAC_PAGE = "https://xacxom.iaac.mn/xacxom/{}"
XAC_SEARCH = "https://xacxom.iaac.mn/api/public/xacxom/search"
PAUSE = 2.5                                        # хүсэлт хооронд (эелдэг)
MIN_BASE, PCT_CAP = 50_000_000, 500                              # хэрэглэгдээгүй UNIT_GAP=20 (нийт дүн 20×), MIN_CMP-ийг хасав — бодит шалгуур нь доорх мөрийн 300×
ROW_GAP, ROW_MIN, K_LO, K_HI = 300, 1_000_000_000, 700, 1400   # мөрийн үсрэлт ≥300×, том тал ≥1 тэрбум ₮; 700–1,400× л «≈1000 дахин» (мянган ₮ / ₮) гэж нэрлэнэ
FORM_YEAR, ZERO_MIN = 2025, ROW_MIN                              # маягт өөрчлөгдсөн байж болзошгүй он; түүнд 0 болсон мөрийн өмнөх утга ≥1 тэрбум ₮
RISE_MIN = 50                                                    # хөрөнгө ▲50%+ өссөн картад rise_reason
DROP_MIN, DROP_SHARE = 30, 0.70                                  # ≥30% буурсан, нэг мөр бууралтын ≥70%-ийг тайлбарлавал drop_reason
PARTS = [("buildings", "Барилга, байр"), ("transport", "Тээврийн хэрэгсэл"), ("land", "Газар"),   # мөрийн түлхүүр → картын нэр (template-тэй ижил)
         ("savings", "Хадгаламж"), ("receivables", "Авлага"), ("other", "Хувьцаа, зөвшөөрөл, бусад")]   # 6 мөр
LABEL = dict(PARTS)                                              # түлхүүр → монгол нэр

S = requests.Session(); S.headers.update(UA)
def get(url, **kw):
    time.sleep(PAUSE)
    r = S.get(url, timeout=60, **kw)
    if r.status_code in (403, 429):
        sys.exit(f"{url} → {r.status_code}: зогсов (хүчээр оролдохгүй)")
    r.raise_for_status()
    return r.json()

def n(v):                                          # "1,234.5" → 1234.5 (хоосон бол None)
    if v in (None, ""): return None
    try: return float(str(v).replace(",", ""))
    except ValueError: return None
def mnt(v): return None if v is None else round(v * 1000)   # мянган ₮ → ₮

def clean(v):                                       # хоосон зай, таслалыг цэгцэлнэ (хоосон бол None)
    v = re.sub(r"\s+", " ", str(v or "")).strip(" ,")
    return v or None

FORM_DUP = re.compile(r"(?<!\w)(ТӨХК|ХХК|ХК)(?:[\s.,]+\1)+(?!\w)", re.I)   # R42-9: ижил хуулийн хэлбэр дараалан давтагдсан («ХХК ХХК», «ххк ХХК», «ХК ХК»)

def dedup_form(nm):                                 # R42-9: «Билэг Инвест ХХК ХХК» → «Билэг Инвест ХХК» (зөвхөн ижил хэлбэрийн давхрыг; «ХХК ХК» шиг өөр хэлбэрийг таамаглахгүй, хэвээр үлдээнэ)
    return FORM_DUP.sub(lambda m: m.group(1).upper(), nm) if isinstance(nm, str) else nm   # давхрыг нэг том үсгийн хэлбэрээр орлуулна

def dedup_companies(members):                       # R42-9: хадгалсан өгөгдлийн компанийн нэрийг цэвэрлэнэ (мөр устгахгүй, зөвхөн нэр)
    k = 0                                           # засагдсан нэрийн тоо
    for m in members:                               # гишүүн бүр
        for y in m.get("years") or []:              # он бүрийн мэдүүлэг
            for co in y.get("companies") or []:     # компанийн мөр [нэр, хувьцаа, хувь/дүн]
                if co and isinstance(co[0], str) and dedup_form(co[0]) != co[0]:   # давхар хэлбэртэй нэр
                    co[0] = dedup_form(co[0]); k += 1   # нэрийг цэвэрлэж тоолно
    return k                                        # тайланд хэрэглэнэ

def companies(names, counts, deals):                # «А ХХК, Б ХХК» + «13ш, 0ш» + «70%, 100%» → [[нэр, хувьцаа, хувь/дүн]]
    sp = lambda x: [t.strip() for t in re.split(r",\s+", str(x).strip())] if x else []   # мянгатын таслал (1,000,000) хэвээр үлдэнэ
    N, C, D = sp(names), sp(counts), sp(deals)
    if len(D) != len(N): D = []                     # тоо таарахгүй бол хувийг харуулахгүй
    N = [dedup_form(nm) for nm in N]                # R42-9: эх мэдүүлгийн «ХХК ХХК» давхрыг задлах үед нь цэвэрлэнэ
    return [[nm, (C[i] if i < len(C) else "").replace("Хувьцаа", "").strip(), D[i] if i < len(D) else ""] for i, nm in enumerate(N) if nm] or None

def declarations(xid):
    """ХАСХОМ-ын мөрүүд → он бүрийн нэгтгэл (₮)."""
    rows = (get(XAC.format(xid)) or {}).get("retdata") or []
    by = {}
    for r in rows:
        try: y = int(r.get("year"))
        except (TypeError, ValueError): continue
        sav = [n(r.get(k)) for k in ("savings_mon_total", "savings_other_total", "savings_cash")]
        oth = [n(r.get(k)) for k in ("animal_total_value", "total_treasure_value", "stock_total_value", "license_total_value", "virtual_value")]
        parts = [n(r.get("total_construction_value")), n(r.get("transport_total_value")), n(r.get("land_total_value")), *sav, n(r.get("receivable_total")), *oth]
        filed = any(p is not None for p in parts)
        by[y] = {  # тухайн оны шинэчилсэн мэдүүлэг өмнөхийг орлоно
            "year": y, "position": (r.get("position_name") or "").strip()[:120] or None,
            "income_own": mnt(n(r.get("owner_total"))), "income_family": mnt(n(r.get("family_total"))),
            "buildings": mnt(n(r.get("total_construction_value"))), "transport": mnt(n(r.get("transport_total_value"))),
            "land": mnt(n(r.get("land_total_value"))),
            "savings": mnt(sum(x or 0 for x in sav)) if any(x is not None for x in sav) else None,
            "receivables": mnt(n(r.get("receivable_total"))),
            "other": mnt(sum(x or 0 for x in oth)) if any(x is not None for x in oth) else None,
            "loans": mnt(n(r.get("loan_total_balance")) if r.get("loan_total_balance") not in (None, "") else n(r.get("loan_total_value"))),
            "assets": mnt(sum(p or 0 for p in parts)) if filed else None,   # хоосон мэдүүлэг ≠ 0 ₮
            "gift": mnt(n(r.get("gift_total_value"))),                        # бэлэг (₮)
            # Дэлгэрэнгүй (гишүүний өөрөө бичсэн текст, ХАСХОМ-оос шууд)
            "buildings_n": sum(int(r.get(k) or 0) for k in r if k.startswith("count_") and k.endswith("_building")),   # барилгын тоо
            "vehicles": clean(r.get("transports")),                          # тээврийн хэрэгслийн жагсаалт
            "lands": clean(r.get("lands")),                                  # газрын жагсаалт (эзэмших/өмчлөх, м²)
            "companies": companies(r.get("stock_owner_name"), r.get("stock_count"), r.get("deal")),   # хувьцаа эзэмшдэг компани
            "lenders": clean(r.get("lenders")),                              # зээлдүүлэгч
            "gift_type": clean(r.get("gift_type")),
        }
    return [by[y] for y in sorted(by)]

def suspect_rows(rows):
    """Мөр бүрээр: нэг мөрийн утгууд ≥300×-ийн цоорхойгоор хоёр бүлэгт хуваагдвал ТОМ бүлгийн онуудыг тэмдэглэнэ.
    Буцаах: {он: [{row, label, value, ref, ratio, value_if_thousand?}]} — ref = жижиг (хэвийн) бүлгийн медиан."""
    out = {}                                                     # он → сэжигтэй мөрүүд
    for key, label in PARTS:                                     # мөр бүрийг тусад нь шалгана
        v = sorted((r.get(key), r["year"]) for r in rows if (r.get(key) or 0) > 0)   # 0/хоосныг харьцуулахгүй (суурь алга)
        if len(v) < 2: continue                                  # харьцуулах он алга
        cut = next((i for i in range(1, len(v)) if v[i][0] >= v[i - 1][0] * ROW_GAP), None)   # эхний ≥300× цоорхой
        if cut is None or v[cut][0] < ROW_MIN: continue          # цоорхой алга эсвэл том тал нь жижиг дүн
        ref = statistics.median(a for a, _ in v[:cut])           # хэвийн (жижиг) бүлгийн медиан
        for a, y in v[cut:]:                                     # том бүлгийн он бүр
            ratio = a / ref                                      # хэдэн дахин их
            e = {"row": key, "label": label, "value": a, "ref": round(ref), "ratio": round(ratio)}   # баримт: утга, жишиг, харьцаа
            if K_LO <= ratio <= K_HI: e["value_if_thousand"] = round(a / 1000)   # 700–1,400× (≈1000×) бол «мянган ₮ гэж бичсэн бол» утга
            out.setdefault(y, []).append(e)                      # тухайн онд нэмнэ
    return out                                                   # {он: [мөр]}

def amt(v):                                         # ₮ → «1.23 тэрбум ₮» / «25.0 сая ₮»
    return f"{v / 1e9:,.2f} тэрбум ₮" if abs(v) >= 1e9 else f"{v / 1e6:,.1f} сая ₮"   # 1 тэрбумаас бага бол сая

def flag_texts(bad):
    """Сэжигтэй мөр бүрийн тайлбар — ижил мөрийн онуудыг нэг өгүүлбэрт нэгтгэнэ (буруутгалгүй, баримт)."""
    g = {}                                                       # мөр → [(он, мөрийн мэдээлэл)]
    for y in sorted(bad):                                        # он бүрээр
        for e in bad[y]: g.setdefault(e["row"], []).append((y, e))   # мөрөөр бүлэглэнэ
    out = []                                                     # тайлбарууд
    for key, ys in g.items():                                    # мөр бүрт нэг өгүүлбэр
        e0, yrs = ys[0][1], [y for y, _ in ys]                   # эхний мөр, онуудын жагсаалт
        lo, hi = min(e["ratio"] for _, e in ys), max(e["ratio"] for _, e in ys)   # харьцааны муж
        vlo, vhi = min(e["value"] for _, e in ys), max(e["value"] for _, e in ys)   # утгын муж
        yt = f"{yrs[0]} оны" if len(yrs) == 1 else f"{', '.join(map(str, yrs))} онуудын"   # он(ууд)
        rt = f"{lo:,}" if hi <= lo * 1.01 else f"{lo:,}–{hi:,}"   # харьцаа (1%-иас бага ялгаатай бол нэг тоо)
        vt = amt(vlo) if vhi <= vlo * 1.01 else f"{amt(vlo)}–{amt(vhi)}"   # утга (1%-иас бага ялгаатай бол нэг тоо)
        t = f"{yt} «{e0['label']}» мөр бусад жилийнхээс {rt} дахин их ({vt} ↔ бусад онд ихэвчлэн {amt(e0['ref'])})"   # харьцаа
        if all("value_if_thousand" in e for _, e in ys): t += " — ≈1000 дахин тул «мянган ₮ / ₮» нэгжийн алдаа байж болзошгүй"   # бүх он 700–1,400× үед л «≈1000»
        else: t += " — бичлэгийн алдаа эсвэл бодит өөрчлөлт байж болзошгүй ⚠"   # 700–1,400×-аас гадуур: «≈1000» гэж бичихгүй
        out.append(t + ". Тиймээс " + ("энэ оныг" if len(yrs) == 1 else "эдгээр оныг") + " харьцуулалтад оруулаагүй; ХАСХОМ-ын эх мэдүүлгээс шалгана уу.")   # дүгнэлт хийхгүй
    return out                                                   # картын ⚠ мөрүүд

def zero_rows(rows, bad):
    """2025 (FORM_YEAR) онд өмнөх оны ≥1 тэрбум ₮ мөр 0/хоосон болсон бол баримт: [{year, prev_year, row, label, from, to}]."""
    if len(rows) < 2 or rows[-1]["year"] != FORM_YEAR or rows[-1].get("assets") is None: return []   # 2025 оны мэдүүлэг алга
    prev, cur = rows[-2], rows[-1]                                # 2025 ба өмнөх мэдүүлсэн он
    sus = {e["row"] for e in bad.get(prev["year"], [])}           # өмнөх онд ⚠ (300×) болсон мөрийг давхар тэмдэглэхгүй
    return [{"year": cur["year"], "prev_year": prev["year"], "row": k, "label": LABEL[k], "from": prev.get(k), "to": 0}   # өмнө → 0
            for k, _ in PARTS if (prev.get(k) or 0) >= ZERO_MIN and not cur.get(k) and k not in sus]   # ≥1 тэрбум → 0

def zero_texts(zr):
    """0 болсон мөр бүрийн ⚠ тайлбар (баримт, буруутгалгүй)."""
    return [f"«{z['label']}» мөр {amt(z['from'])} ({z['prev_year']}) → 0 ₮ ({z['year']}): {z['year']} онд 0 болсон — маягтын өөрчлөлт эсвэл бодит бууралт ⚠. ХАСХОМ-ын эх мэдүүлгээс шалгана уу."   # он, дүн, 2 боломж
            for z in zr]

def rise_reason(prev, cur, pct):
    """Хөрөнгө ▲50%+ өссөн бол хамгийн их өссөн мөр (drop_reason-тай тэгш хэм): {year, prev_year, row, label, from, to, share_of_rise}."""
    if pct is None or pct < RISE_MIN or not prev or not cur: return None   # ▲50%-иас бага эсвэл суурь алга
    rise = cur["assets"] - prev["assets"]                         # нийт өссөн дүн (₮)
    if rise <= 0: return None                                     # өсөөгүй
    d = {k: (cur.get(k) or 0) - (prev.get(k) or 0) for k, _ in PARTS}   # мөр бүрийн өссөн дүн
    k = max(d, key=d.get)                                         # хамгийн их өссөн мөр
    return {"year": cur["year"], "prev_year": prev["year"], "row": k, "label": LABEL[k],   # аль оноос аль он, аль мөр
            "from": prev.get(k) or 0, "to": cur.get(k) or 0, "share_of_rise": round(d[k] / rise, 2)}   # >1 бол бусад мөр буурсан

def drop_reason(prev, cur):
    """Хөрөнгө ≥30% буурсан бөгөөд нэг мөр бууралтын ≥70%-ийг тайлбарлавал тэр мөрийн баримт."""
    if not prev or not cur or prev.get("assets") is None or cur.get("assets") is None or prev["assets"] < MIN_BASE: return None   # суурь алга
    drop = prev["assets"] - cur["assets"]                        # нийт буурсан дүн (₮)
    if drop <= 0 or drop / prev["assets"] * 100 < DROP_MIN: return None   # 30%-иас бага бол тайлбар хэрэггүй
    d = {k: (prev.get(k) or 0) - (cur.get(k) or 0) for k, _ in PARTS}   # мөр бүрийн буурсан дүн
    k = max(d, key=d.get)                                        # хамгийн их буурсан мөр
    if d[k] / drop < DROP_SHARE: return None                     # нэг мөр голлохгүй бол бичихгүй
    return {"year": cur["year"], "prev_year": prev["year"], "row": k, "label": LABEL[k],   # аль оноос аль он, аль мөр
            "from": prev.get(k) or 0, "to": cur.get(k) or 0, "share_of_drop": round(d[k] / drop, 2)}   # >1 бол бусад мөр өссөн

def chg_by_part(prev, cur):
    """Сүүлийн хоёр харьцуулах оны мөр бүрийн өөрчлөлт (₮)."""
    if not prev or not cur: return None                          # харьцуулах он алга
    return {k: (cur.get(k) or 0) - (prev.get(k) or 0) for k, _ in PARTS}   # + өссөн, − буурсан

def change(prev, cur):
    """Өөрчлөлтийн хувь: суурь < 50 сая бол None; 500%-иас их бол 500."""
    if prev is None or cur is None or prev < MIN_BASE: return None
    p = (cur - prev) / prev * 100
    return max(-100, min(PCT_CAP, round(p)))

def annotate(rec, rows):
    """Гишүүний он бүрийн мөрүүдээс: unit_suspect, suspect_rows, flags, assets/income_chg, drop_reason."""
    bad = suspect_rows(rows)                                     # {он: [сэжигтэй мөр]}
    for r in rows:
        r["unit_suspect"] = r["year"] in bad                     # тухайн он харьцуулалтаас гадуур
        r.pop("suspect_rows", None); r.pop("value_if_thousand", None)   # хуучин тэмдэглэгээг цэвэрлэнэ (дахин бодох үед)
        if r["unit_suspect"]:
            r["suspect_rows"] = bad[r["year"]]                   # аль мөр, хэдэн дахин
            if all("value_if_thousand" in e for e in bad[r["year"]]):   # бүх сэжигтэй мөр ≈1000× бол
                r["value_if_thousand"] = r["assets"] - sum(e["value"] - e["value_if_thousand"] for e in bad[r["year"]])   # нийт дүн, мөрийг мянга хуваасан бол
    last = rows[-1] if rows else None                            # сүүлийн он
    prev = rows[-2] if len(rows) >= 2 and not rows[-2]["unit_suspect"] else None   # шууд өмнөх он хэвийн бол л харьцуулна (⚠ оныг алгасаж олон жилийн зөрүү үүсгэхгүй)
    ok = last and not last["unit_suspect"]                       # сүүлийн он хэвийн эсэх
    inc = lambda r: None if r is None or (r["income_own"] is None and r["income_family"] is None) else (r["income_own"] or 0) + (r["income_family"] or 0)
    zr = zero_rows(rows, bad)                                    # 2025 онд 0 болсон том мөрүүд
    a_chg = change(prev and prev["assets"], last["assets"]) if ok and prev else None   # хөрөнгийн өөрчлөлт % (rise_reason-д)
    dr = drop_reason(prev, last) if ok and prev else None         # бууралтын гол мөр
    if dr and any(z["row"] == dr["row"] for z in zr):             # гол мөр нь 0 болсон бол энгийн бууралт биш гэж тэмдэглэнэ
        dr["to_zero"] = True                                      # UX: «Бууралтын гол нь» биш ⚠ загвараар
        dr["note"] = f"{dr['year']} онд 0 болсон — маягтын өөрчлөлт эсвэл бодит бууралт ⚠"   # картад харуулах текст
    rec.update(years=rows, last_year=last and last["year"], assets=last and last["assets"], income=inc(last),
               assets_chg=a_chg,                                 # дээр бодсон хувь
               income_chg=change(inc(prev), inc(last)) if ok and prev else None,
               chg_base_year=prev["year"] if ok and prev else None,   # ▲▼ аль онтой харьцуулсан
               chg_by_part=chg_by_part(prev, last) if ok and prev else None,   # мөр бүрийн өөрчлөлт (₮)
               drop_reason=dr,                                   # бууралтын гол мөр (0 болсон бол to_zero, note)
               rise_reason=rise_reason(prev, last, a_chg) if ok and prev else None,   # ▲50%+ өсөлтийн гол мөр
               zero_rows=zr or None,                             # 2025 онд 0 болсон мөрүүд
               last_unit_suspect=bool(last and last["unit_suspect"]),   # картын гол тоо (сүүлийн он) ⚠ эсэх
               flags=flag_texts(bad) + zero_texts(zr))           # картын ⚠ тайлбар (300× мөрүүд + 2025 онд 0 болсон мөрүүд)
    return rec

def drop_pattern(members):
    """Олон гишүүнд нэг онд нэг мөр голлон буурсан эсэх (маягт/бүртгэлийн өөрчлөлт байж болзошгүй — шалгаагүй)."""
    c = {}                                                       # (он, мөр) → гишүүний тоо
    for m in members:
        d = m.get("drop_reason")
        if d: c[(d["year"], d["row"])] = c.get((d["year"], d["row"]), 0) + 1   # тоолно
    return [{"year": y, "row": k, "label": LABEL[k], "n_members": v,   # баримт: хэдэн гишүүн
             "note": f"{y} онд {v} гишүүний хөрөнгө өмнөх оноосоо 30%+ буурч, бууралтын 70%+ нь «{LABEL[k]}» мөрөөс. Олон гишүүнд нэгэн зэрэг давтагдсан тул мэдүүлгийн маягт/бүртгэлийн аргын өөрчлөлттэй холбоотой байж болзошгүй — АТГ-аас шалгаагүй, дүгнэлт биш."}   # шалгуурыг (≥30% буурсан, ≥70% нэг мөрөөс) текстэд бичнэ
            for (y, k), v in sorted(c.items()) if v >= 5]          # 5+ гишүүнд давтагдвал л

# R33b: parliament.mn roster-ийн positions[] дахь эхний unit_type=PARLIAMENT байрлалын start_date нь эдгээр гишүүнд гишүүнчлэл биш, УИХ-ын удирдлагын албан тушаалын огноо (docs/research/r33b_terms_fuel_mps.md §3)
POSITION_NOT_TERM = {1: "УИХ-ын дарга (2026-03-30-нд Н.Учралыг чөлөөлсний дараа нэр дэвшсэн; parliament.mn нэгдсэн хуралдааны тэмдэглэл)",   # С.Бямбацогт — 2024 оноос гишүүн
                     28: "УИХ-ын дэд дарга / даргын үүрэг гүйцэтгэгч (2026-07-01 огноо юуг заах нь ⚠ баталгаажаагүй)"}   # Ж.Бат-Эрдэнэ — 2024 оноос гишүүн

def fix_terms(members):
    """term_start = бүрэн эрхийн (2024) эхлэл; удирдлагын албан тушаалын огноог position_start-д хадгална (устгахгүй)."""
    c = {}                                                       # term_start → гишүүний тоо
    for m in members:
        if m.get("term_start") and m.get("id") not in POSITION_NOT_TERM: c[m["term_start"]] = c.get(m["term_start"], 0) + 1   # бусад гишүүдийн огноог тоолно
    conv = max(c, key=c.get) if c else None                      # ихэнх гишүүний бүрэн эрх эхэлсэн огноо (2024 оны чуулган)
    for m in members:
        if m.get("id") not in POSITION_NOT_TERM or not conv: continue   # зөвхөн жагсаалтад байгаа гишүүн
        ts = m.get("term_start")                                 # parliament.mn-ээс ирсэн огноо
        if ts and ts > conv and not m.get("position_start"):     # бүрэн эрхээс хойшхи огноо бол албан тушаалынх
            m["position_start"] = ts                             # 2026 огноог устгахгүй, тусдаа талбарт шилжүүлнэ
        if m.get("position_start"):
            m["term_start"] = conv                               # гишүүнчлэлийн эхлэл = бусад 2024 оны гишүүдтэй ижил
            m["position_note"] = POSITION_NOT_TERM[m["id"]]      # position_start юуг заахыг (эх сурвалжтай) бичнэ
            m["term_start_src"] = "parliament.mn roster positions[unit_type=PARLIAMENT].start_date нь албан тушаалын огноо байсан тул бусад 2024 оны гишүүдийн бүрэн эрхийн эхлэлийг авав"   # яагаад өөрчилснийг тэмдэглэнэ

def save(obj):
    """officials.json бичнэ (drop_pattern-ыг нэмж)."""
    dedup_companies(obj.get("members") or [])                    # R42-9: компанийн нэрийн давхар хуулийн хэлбэрийг цэвэрлэнэ
    fix_terms(obj.get("members") or [])                          # R33b: term_start / position_start-ыг салгана
    obj["drop_pattern"] = drop_pattern(obj.get("members") or [])   # олон гишүүний давтагдсан хэв маяг
    json.dump(obj, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)   # хадгална

def offline():
    """Сүлжээгүй: одоо байгаа data/officials.json-ийг шинэ дүрмээр дахин тэмдэглэнэ (тоог өөрчлөхгүй)."""
    d = json.load(open(OUT, encoding="utf-8"))                   # одоогийн өгөгдөл
    for m in d.get("members") or []: annotate(m, m.get("years") or [])   # гишүүн бүрийг дахин бодно
    save(d)                                                      # хадгална
    print("OK offline", len(d.get("members") or []), "гишүүн, ⚠ он", sum(y.get("unit_suspect", False) for m in d["members"] for y in m.get("years") or []))   # тайлан

def main():
    roster = get(ROSTER).get("members") or []
    out, miss = [], 0
    for m in roster:
        mid = m["id"]
        seat = next((p for p in (m.get("positions") or []) if p.get("unit_type") == "PARLIAMENT"), None)
        rec = {"id": mid, "name": f'{m["last_name"].strip()} {m["first_name"].strip()}', "short": f'{m["last_name"].strip()[:1]}.{m["first_name"].strip()}',
               "party": (m.get("party") or {}).get("name"), "term_start": (seat or {}).get("start_date"),
               "profile": f"https://parliament.mn/member/{mid}"}
        try:
            d = get(DETAIL.format(mid))
        except SystemExit: raise
        except Exception: d = {}
        er = d.get("election_results")
        if not er:
            try: er = [{"constituency_name": (x.get("constituency") or {}).get("name"), "votes_received": x.get("votes_received"),
                        "election_date": (x.get("election") or {}).get("election_date"), "election_system": x.get("election_system")}
                       for x in (get(ELECT.format(mid)).get("results") or [])]
            except SystemExit: raise
            except Exception: er = []
        if er:
            e = sorted(er, key=lambda x: x.get("election_date") or "", reverse=True)[0]
            rec.update(constituency=e.get("constituency_name"), votes=e.get("votes_received"), system=e.get("election_system"))
        xid = (re.search(r"xacxom\.iaac\.mn/xacxom/(\d+)", d.get("hom_url") or "") or [None, None])[1]
        if not xid:                                   # нэрээр хайх (нэг л таарвал)
            try:
                time.sleep(PAUSE)
                r = S.post(XAC_SEARCH, json={"lastname": m["last_name"].strip(), "firstname": m["first_name"].strip(), "positionName": "Улсын Их Хурлын гишүүн"}, timeout=60)
                hits = [h for h in (r.json().get("retdata") or []) if (h.get("first_name") or "").strip() == m["first_name"].strip() and (h.get("last_name") or "").strip() == m["last_name"].strip()]
                xid = str(hits[0]["aid_user_num"]) if len(hits) == 1 else None
            except Exception: xid = None
        rows = []
        if xid:
            try: rows = declarations(xid)
            except SystemExit: raise
            except Exception as e: print("ХАСХОМ алдаа", mid, str(e)[:80])
        if not rows: miss += 1
        annotate(rec, rows)                           # тэмдэглэгээ, өөрчлөлт, drop_reason
        rec["xacxom"] = XAC_PAGE.format(xid) if xid else None   # ХАСХОМ хуудас
        out.append(rec)
        print(rec["short"], rec.get("party"), rec["last_year"], rec["assets"], "⚠" if rec["flags"] else "")
    if len(out) < 50:
        sys.exit(f"Гишүүд дутуу ({len(out)}) — хуучин файлыг хэвээр үлдээв")
    save({"updated": dt.date.today().isoformat(), "count": len(out), "missing": miss,
               "source": "parliament.mn (гишүүд) · Авлигатай тэмцэх газрын ХАСХОМ (xacxom.iaac.mn) мэдүүлэг",
               "note": "Мэдүүлэг бол буруутгал биш. Тоо бүр гишүүний өөрийн гаргасан албан мэдүүлгээс; өөрчлөлтийн шалтгааныг (өв залгамжлал, худалдаа, цалин г.м.) эх мэдүүлгээс шалгана уу.",
               "members": out})
    print("OK", len(out), "гишүүн, мэдүүлэггүй", miss)

if __name__ == "__main__":
    offline() if "--offline" in sys.argv else main()   # --offline: сүлжээгүй дахин тэмдэглэх
