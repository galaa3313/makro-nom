"""Шилэн данс: төрийн төсвийн данснаас хамгийн их төлбөр авсан 10 байгууллага + зардлын ангилал.
Эх сурвалж: back.shilendans.gov.mn (порталын өөрийнх нь дууддаг нээлттэй хүсэлт; robots.txt бүгдийг зөвшөөрдөг).
Хугацаа: энэ оны эхнээс өнөөг хүртэл; 1–2-р сард өмнөх бүтэн жил (цөөн долоо хоногийн өгөгдөл төөрөгдүүлэхээс сэргийлнэ).
Арга барилыг ИЛ ТОД МЭДЭЭ-ийн нээлттэй кодоос (MIT) суралцав.
"""
import datetime as dt, json, os, sys, requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://back.shilendans.gov.mn/proxy/gap-integration-service/integrationECopyCredits"
H = {"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)", "Accept": "application/json",
     "Origin": "https://shilendans.gov.mn", "Referer": "https://shilendans.gov.mn/", "address": "127.0.0.1"}
today = (dt.datetime.utcnow() + dt.timedelta(hours=8)).date()
y = today.year
fr, to = (f"{y-1}-01-01", f"{y-1}-12-31") if today.strftime("%m-%d") < "03-01" else (f"{y}-01-01", today.isoformat())
q = f"dateStart={fr}&dateEnd={to}&type=1"
def get(p):
    r = requests.get(f"{BASE}/{p}?{q}", headers=H, timeout=120)
    if r.status_code in (403, 429): sys.exit(f"Шилэн данс {r.status_code} — зогсов")
    r.raise_for_status(); return r.json()
top = [{"name": (p.get("name") or "").strip(), "reg": p.get("registerNo"), "amount": float(p.get("totalAmount") or 0)} for p in get("getTopTen")]
cats = sorted([{"code": str(c.get("code")), "name": (c.get("name") or "").strip(), "amount": float(c.get("amount") or 0), "pct": c.get("percent")}
               for c in get("getEZAListByDateBetween") if float(c.get("amount") or 0) > 0], key=lambda c: -c["amount"])
if len(top) < 5: sys.exit(f"Цөөн өгөгдөл ({len(top)}) — хуучныг үлдээв")
json.dump({"updated": today.isoformat(), "from": fr, "to": to, "source": "Шилэн данс (shilendans.gov.mn) — төрийн төсвийн данснаас хийсэн төлбөр", "top": top, "cats": cats[:15]},
          open(os.path.join(ROOT, "data", "shilen_top.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("OK", fr, to, [(t["name"][:30], round(t["amount"]/1e9, 1)) for t in top[:5]], len(cats))
