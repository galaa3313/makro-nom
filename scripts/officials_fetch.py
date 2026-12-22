"""УИХ-ын гишүүдийн хөрөнгө, орлогын мэдүүлэг → data/officials.json

Эх сурвалж (албан ёсны, нийтэд нээлттэй):
  • parliament.mn API — гишүүдийн жагсаалт, нам, тойрог, ХАСХОМ холбоос (hom_url)
  • xacxom.iaac.mn API — Авлигатай тэмцэх газрын ХАСХОМ систем: сүүлийн 5 жилийн мэдүүлгийн
    хураангуй (Авлигын эсрэг хуулийн 14.3). Дүн МЯНГАН ₮-өөр ирдэг → ₮ болгоно.
Арга барилыг ИЛ ТОД МЭДЭЭ-ийн нээлттэй кодоос суралцав (github.com/iltodmedee-mn/unenmedee, MIT).

Дүрэм (буруутгахгүй, зөвхөн тоо):
  • Мэдүүлэг бол буруутгал биш; өөрчлөлтийн шалтгааныг (өв, худалдаа, цалин) эх мэдүүлгээс шалгана.
  • Жилийн нийт дүн бусад жилээсээ 20 дахинаас их зөрвөл нэгжийн (мянган ₮ / ₮) алдаа гэж тэмдэглэж,
    харьцуулалтад оруулахгүй.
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
UNIT_GAP, MIN_CMP, MIN_BASE, PCT_CAP = 20, 10_000_000, 50_000_000, 500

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

def companies(names, counts, deals):                # «А ХХК, Б ХХК» + «13ш, 0ш» + «70%, 100%» → [[нэр, хувьцаа, хувь/дүн]]
    sp = lambda x: [t.strip() for t in re.split(r",\s+", str(x).strip())] if x else []   # мянгатын таслал (1,000,000) хэвээр үлдэнэ
    N, C, D = sp(names), sp(counts), sp(deals)
    if len(D) != len(N): D = []                     # тоо таарахгүй бол хувийг харуулахгүй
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

def suspect_years(rows):
    """Бусад жилээсээ 20×-ээс их зөрсөн нийт дүнтэй он (нэгжийн алдаа байж болзошгүй)."""
    v = [(r["year"], r["assets"]) for r in rows if r["assets"] and r["assets"] >= MIN_CMP]
    if len(v) < 2: return set()
    t = sorted(a for _, a in v)
    if len(v) == 2: return {y for y, _ in v} if t[1] > t[0] * UNIT_GAP else set()
    med = statistics.median(t)
    return {y for y, a in v if a > med * UNIT_GAP or a < med / UNIT_GAP}

def change(prev, cur):
    """Өөрчлөлтийн хувь: суурь < 50 сая бол None; 500%-иас их бол 500."""
    if prev is None or cur is None or prev < MIN_BASE: return None
    p = (cur - prev) / prev * 100
    return max(-100, min(PCT_CAP, round(p)))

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
        bad = suspect_years(rows)
        for r in rows: r["unit_suspect"] = r["year"] in bad
        last = rows[-1] if rows else None
        prev = next((r for r in reversed(rows[:-1]) if not r["unit_suspect"]), None) if rows else None
        ok = last and not last["unit_suspect"]
        inc = lambda r: None if r is None or (r["income_own"] is None and r["income_family"] is None) else (r["income_own"] or 0) + (r["income_family"] or 0)
        rec.update(xacxom=XAC_PAGE.format(xid) if xid else None, years=rows,
                   last_year=last and last["year"], assets=last and last["assets"], income=inc(last),
                   assets_chg=change(prev and prev["assets"], last["assets"]) if ok and prev else None,
                   income_chg=change(inc(prev), inc(last)) if ok and prev else None,
                   flags=[f"{y} оны нийт дүн бусад жилээсээ {UNIT_GAP} дахинаас их зөрүүтэй: эх мэдүүлэгт нэгжийн (мянган ₮ / ₮) алдаа байж болзошгүй тул харьцуулалтад оруулаагүй. ХАСХОМ-оос шалгана уу." for y in sorted(bad)])
        out.append(rec)
        print(rec["short"], rec.get("party"), rec["last_year"], rec["assets"], "⚠" if bad else "")
    if len(out) < 50:
        sys.exit(f"Гишүүд дутуу ({len(out)}) — хуучин файлыг хэвээр үлдээв")
    json.dump({"updated": dt.date.today().isoformat(), "count": len(out), "missing": miss,
               "source": "parliament.mn (гишүүд) · Авлигатай тэмцэх газрын ХАСХОМ (xacxom.iaac.mn) мэдүүлэг",
               "note": "Мэдүүлэг бол буруутгал биш. Тоо бүр гишүүний өөрийн гаргасан албан мэдүүлгээс; өөрчлөлтийн шалтгааныг (өв залгамжлал, худалдаа, цалин г.м.) эх мэдүүлгээс шалгана уу.",
               "members": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OK", len(out), "гишүүн, мэдүүлэггүй", miss)

if __name__ == "__main__":
    main()
