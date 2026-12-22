"""Шилэн данс: төрийн сангаас төлбөр авсан БҮХ бэлтгэн нийлүүлэгч (~51 мянга) — нэр, регистр, дүн, гүйлгээний тоо.
Эх сурвалж: shilendans.gov.mn/supplier хуудасны өөрийнх нь дууддаг нээлттэй хүсэлт (getBeltgenNiiluulegch).
Параметрийн нэрийг ИЛ ТОД МЭДЭЭ-ийн нээлттэй кодоос (MIT) суралцав.
Гаралт:
  data/shilen_suppliers.json      — бүгд (сайтын хайлт энэ файлыг дуудаж уншина)
  data/shilen_suppliers_top.json  — эхний 100 (дашбоардад шууд суулгана)
403/429 гарвал зогсоно; 1 хүсэлт тутамд 1.5 сек амарна.
"""
import datetime as dt, json, os, sys, time, requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://back.shilendans.gov.mn/proxy/gap-integration-service/integrationECopyCredits/getBeltgenNiiluulegch"
H = {"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)", "Accept": "application/json",
     "Origin": "https://shilendans.gov.mn", "Referer": "https://shilendans.gov.mn/supplier", "address": "127.0.0.1"}
SIZE, PAUSE = 500, 1.5                       # нэг хуудсанд 500 мөр → ~104 хүсэлт

today = (dt.datetime.utcnow() + dt.timedelta(hours=8)).date()     # Улаанбаатарын өнөөдөр
y = today.year
# 1–2-р сард өмнөх бүтэн жил (цөөн долоо хоногийн өгөгдөл төөрөгдүүлэхээс сэргийлнэ)
fr, to = (f"{y-1}-01-01", f"{y-1}-12-31") if today.strftime("%m-%d") < "03-01" else (f"{y}-01-01", today.isoformat())

def page(n, size):
    """Нэг хуудас татах; хоосон шүүлтүүрүүдийг заавал явуулна (үгүй бол 400). Алдаа бол None."""
    p = {"page": n, "size": size, "startDate": fr, "endDate": to, "supplierType": "", "ezaType": "", "registerNo": "", "orgName": ""}
    for t in range(3):                       # түр алдаанд 3 удаа оролдоно
        try:
            r = requests.get(URL, params=p, headers=H, timeout=180)
        except requests.RequestException:
            time.sleep(10 * (t + 1)); continue
        if r.status_code in (403, 429): sys.exit(f"Шилэн данс {r.status_code} — зогсов")
        if r.ok: return r.json()
        time.sleep(10 * (t + 1))
    return None

# Офсетоор (хэддүгээр мөрөөс) явна: том хуудас алдаа өгвөл тэр хэсгийг жижиг хуудсаар (500→100→20) дахин татна
rows, off, total, skipped = [], 0, None, 0
while total is None or off < total:
    got = None
    for size in (SIZE, 100, 20):
        if off % size: continue              # офсет нь хуудасны хэмжээнд хуваагдах ёстой
        got = page(off // size, size)
        if got is not None: break
    if got is None:                          # 20-оор ч болохгүй бол тэр 20 мөрийг алгасаад цааш
        skipped += 20; off += 20; continue
    total = max(total or 0, got.get("totalElements") or 0) or total   # сервер жижиг хуудсанд буруу нийт тоо өгдөг тул хамгийн ихийг барина
    cont = got.get("content") or []
    for c in cont:
        rows.append([(c.get("name") or "").strip(), c.get("register") or "", float(c.get("amount") or 0), int(c.get("count") or 0)])
    if not cont: break
    off += len(cont); time.sleep(PAUSE)
print("алгассан мөр:", skipped)

if len(rows) < 1000: sys.exit(f"Цөөн мөр ({len(rows)}) — хуучныг үлдээв")
rows.sort(key=lambda r: -r[2])               # их дүнгээс бага руу
meta = {"updated": today.isoformat(), "from": fr, "to": to, "total": total, "n": len(rows), "skipped": skipped, "sum": round(sum(r[2] for r in rows)),
        "cols": ["нэр", "регистр", "дүн ₮", "гүйлгээний тоо"],
        "source": "Шилэн данс (shilendans.gov.mn/supplier) — төрийн сангаас бэлтгэн нийлүүлэгчид хийсэн төлбөр"}
json.dump({**meta, "rows": rows}, open(os.path.join(ROOT, "data", "shilen_suppliers.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
json.dump({**meta, "rows": rows[:100]}, open(os.path.join(ROOT, "data", "shilen_suppliers_top.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
print("OK", fr, to, len(rows), "/", total, "нийт", round(meta["sum"] / 1e12, 2), "их наяд ₮")
