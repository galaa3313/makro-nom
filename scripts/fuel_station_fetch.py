"""ШТС-ын төрлөөрх шатахууны үнэ (АИ-92, Евро-5-92, АИ-95, АИ-98, дизель, Евро дизель).
Эх: Шунхлай ХХК-ийн албан ёсоор нийтэлдэг үнийн жагсаалт (https://www.shunkhlai.mn/prices) — 109 ШТС.
ҮСХ долоо хоногт зөвхөн АИ-92, Евро-92, дизелийг нийтэлдэг тул АИ-95/98-ыг энэ компанийн албан жагсаалтаас авна.
Нэг удаа, эелдэг (User-Agent тодорхой) татна. Уншиж чадахгүй бол хуучин файлыг хэвээр үлдээнэ.
Гаралт: data/fuel_stations.json
"""
import datetime as dt, html, json, os, re, statistics, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # репоны үндэс
OUT = os.path.join(ROOT, "data", "fuel_stations.json")                   # гаралтын файл
URL = "https://www.shunkhlai.mn/prices"                                  # албан үнийн жагсаалт
COLS = ["a80", "ai92", "euro92", "ai95", "ai98", "dt", "eurodt", "dthurd"]   # хүснэгтийн үнийн баганууд (дарааллаар)
NAMES = {"ai92": "АИ-92", "euro92": "Евро-5-92", "ai95": "АИ-95", "ai98": "АИ-98", "dt": "Дизель", "eurodt": "Евро дизель", "a80": "А-80", "dthurd": "Дизель (хурд)"}

def cells(tr):
    """Хүснэгтийн мөрийн нүднүүдийн текст."""
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]

def num(x):
    """Үнийг тоо болгоно (хоосон бол None)."""
    x = re.sub(r"[^\d]", "", x or "")
    return int(x) if x else None

def region(loc):
    """Байршлаас аймаг/нийслэлийг ялгана."""
    if loc.startswith("УБ"): return "Улаанбаатар"
    m = re.match(r"\s*([А-ЯӨҮЁа-яөүё\-]+(?:-[А-ЯӨҮа-яөү]+)?)\s+аймаг", loc)
    return (m.group(1) + " аймаг") if m else "Бусад"

def summarize(rows):
    """Төрөл бүрийн дундаж, медиан, хамгийн бага/их — УБ ба орон нутаг тусдаа."""
    S = {}
    for k in COLS:
        ub = [r[k] for r in rows if r.get(k) and r["region"] == "Улаанбаатар"]
        ru = [r[k] for r in rows if r.get(k) and r["region"] != "Улаанбаатар"]
        al = ub + ru
        if not al: continue
        S[k] = {"name": NAMES[k], "n": len(al),
                "ub_median": statistics.median(ub) if ub else None, "rural_median": statistics.median(ru) if ru else None,
                "min": min(al), "max": max(al)}
    # Аймаг бүрийн медиан (АИ-92, АИ-95, дизель)
    reg = {}
    for r in rows:
        reg.setdefault(r["region"], []).append(r)
    S["_by_region"] = {g: {k: statistics.median([x[k] for x in v if x.get(k)]) for k in ("ai92", "ai95", "dt") if any(x.get(k) for x in v)} for g, v in reg.items()}
    return S

def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)"})
    try:
        page = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    except Exception as e:
        sys.exit(f"Татаж чадсангүй ({e}) — хуучин файл хэвээр.")
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        c = cells(tr)
        if len(c) < 11 or not c[0].isdigit(): continue                    # гарчиг, хоосон мөрийг алгасна
        r = {"st": c[1], "loc": c[2][:140], "region": region(c[2])}
        r.update({k: num(v) for k, v in zip(COLS, c[3:11])})
        rows.append(r)
    if len(rows) < 20:                                                    # JS-ээр ачаалдаг бол хүснэгт хоосон ирнэ
        os.makedirs(os.path.join(ROOT, "data", "probe"), exist_ok=True)
        open(os.path.join(ROOT, "data", "probe", "shunkhlai.html"), "w", encoding="utf-8").write(page[:200000])   # бүтцийг шинжлэхэд
        sys.exit(f"Хүснэгт олдсонгүй ({len(rows)} мөр) — хуучин файл хэвээр, data/probe/shunkhlai.html-д хадгалав.")
    out = {"updated": dt.date.today().isoformat(), "source": "Шунхлай ХХК — ШТС-уудад мөрдөгдөж буй үнийн жагсаалт",
           "url": URL, "n_stations": len(rows), "summary": summarize(rows), "stations": rows}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("OK", len(rows), "ШТС", {k: v.get("ub_median") for k, v in out["summary"].items() if not k.startswith("_")})

if __name__ == "__main__":
    main()
# 2026-12-23: workflow commit засвар
