"""
ҮСХ-ны ДОЛОО ХОНОГ тутмын үнийн хүснэгтийг татна (шатахуун, мах, гурил г.м.) — өдөр бүр шалгана.
  DT_NSO_0600_001V4 — нийслэлийн гол бараа, шатахууны долоо хоногийн үнэ
  DT_NSO_0300_010V5 — аймгуудын долоо хоногийн үнэ
Гаралт: data/explorer/weekly_ub.json, weekly_aimag.json (+CSV), data/weekly.json (сүүлийн 2 долоо хоногийн товч)
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_fetch as DF                                           # ҮСХ-ээс татах ерөнхий функц

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "data", "explorer")
TABLES = [("weekly_ub", "Гол бараа, шатахууны долоо хоногийн үнэ (Улаанбаатар)", "₮", "Economy, environment/Consumer Price Index/DT_NSO_0600_001V4.px"),
          ("weekly_aimag", "Гол бараа, шатахууны долоо хоногийн үнэ (аймгууд)", "₮", "Economy, environment/Consumer Price Index/DT_NSO_0300_010V5.px")]

if __name__ == "__main__":
    os.makedirs(EX, exist_ok=True); os.makedirs(DF.STATS, exist_ok=True)
    ip = os.path.join(EX, "index.json")
    idx = json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else {"datasets": []}
    done = []
    for t in TABLES:
        try:
            done.append(DF.fetch(*t))
        except Exception as e:
            print("✗", t[0], e, file=sys.stderr)
    idx["datasets"] = [d for d in idx["datasets"] if not str(d.get("name", "")).startswith("weekly_")] + done
    json.dump(idx, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # Товч: Улаанбаатарын бараа бүрийн сүүлийн 2 долоо хоногийн үнэ
    p = os.path.join(EX, "weekly_ub.json")
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
        out = {"times_tail": d["times"][-6:], "dims": d["dims"], "items": []}
        for s in d["series"]:
            pts = [(t, v) for t, v in zip(d["times"], s["v"]) if v is not None]
            if pts:
                out["items"].append({"k": s["k"], "date": pts[-1][0], "price": pts[-1][1],
                                     "prev_date": pts[-2][0] if len(pts) > 1 else None, "prev": pts[-2][1] if len(pts) > 1 else None})
        json.dump(out, open(os.path.join(ROOT, "data", "weekly.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("weekly.json:", len(out["items"]), "бараа; сүүлийн:", out["times_tail"])
