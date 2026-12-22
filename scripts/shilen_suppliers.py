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
SIZE, PAUSE = 1000, 1.5                      # сервер нэг хуудсанд 1000-аас их өгдөггүй (2000 гэвэл 1000 болгодог)

today = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)).date()     # Улаанбаатарын өнөөдөр
y = today.year
# 1–2-р сард өмнөх бүтэн жил (цөөн долоо хоногийн өгөгдөл төөрөгдүүлэхээс сэргийлнэ)
fr, to = (f"{y-1}-01-01", f"{y-1}-12-31") if today.strftime("%m-%d") < "03-01" else (f"{y}-01-01", today.isoformat())

LIMIT = 1500                                 # нэг цонхонд үүнээс олон мөр бол хугацааг хуваана → бүгд нэг хуудсанд багтана

def page(n, size, d1, d2):
    """Нэг хуудас татах (d1–d2 хугацаанд); хоосон шүүлтүүрүүдийг заавал явуулна. Алдаа бол None."""
    p = {"page": n, "size": size, "startDate": d1, "endDate": d2, "supplierType": "", "ezaType": "", "registerNo": "", "orgName": ""}
    for t in range(6):                       # сервер түр унадаг тул 6 удаа, хүлээлтийг уртасгаж оролдоно
        try:
            r = requests.get(URL, params=p, headers=H, timeout=180)
        except requests.RequestException:
            time.sleep(20 * (t + 1)); continue
        if r.status_code in (403, 429): sys.exit(f"Шилэн данс {r.status_code} — зогсов")
        if r.ok: return r.json()
        time.sleep(20 * (t + 1))
    return None

MISS = []                                    # бүрэн авч чадаагүй сарууд (лог, json-д бичнэ)
def chunk(d1, d2, off, size):
    """off-оос эхлэх size мөр. Алдаатай бол 10 дахин жижиг хуудсаар (1000→100→10) хувааж, эвдэрсэн хэсгийг л алгасна."""
    got = page(off // size, size, d1, d2); time.sleep(PAUSE)
    if got is not None: return got.get("content") or [], got.get("totalElements") or 0
    if size <= 10:
        MISS.append([d1, off, size]); print(f"  ⚠ {d1}: {off}–{off + size} мөрийг сервер өгөхгүй байна — алгасав"); return [], None
    out = []
    for o in range(off, off + size, size // 10):
        c, _ = chunk(d1, d2, o, size // 10); out += c
        if len(c) < size // 10 and _ is not None: break   # төгсгөлд хүрсэн
    return out, None

def window(d1, d2):
    """Нэг сарын бүх мөр — 1000-аар хуудаслана (огноог сервер сараар л шүүдэг тул сараас жижиглэхгүй)."""
    out, tot, off = [], None, 0
    while True:
        cont, t = chunk(d1, d2, off, SIZE)
        if t: tot = t
        if not cont: break                    # серверийн totalElements бүлэглэхээс өмнөх тоо → хоосон = дууссан
        out += cont; off += SIZE
    return out

# Сар бүрээр татаж, регистрээр нэгтгэнэ (нэг байгууллага олон сард гарна → дүн, тоог нэмнэ)
agg, total, skipped = {}, 0, 0
a, end = dt.date.fromisoformat(fr), dt.date.fromisoformat(to)
while a <= end:
    b = min(end, (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1))   # сарын сүүлч
    part = window(a.isoformat(), b.isoformat()) or []
    print(f"  {a}–{b}: {len(part)} мөр")
    for c in part:
        k = c.get("register") or (c.get("name") or "").strip()
        r = agg.setdefault(k, [(c.get("name") or "").strip(), c.get("register") or "", 0.0, 0])
        r[2] += float(c.get("amount") or 0); r[3] += int(c.get("count") or 0)
    a = b + dt.timedelta(days=1)
rows = list(agg.values())
whole = page(0, 20, fr, to)                   # бүтэн жилийн нийт тоо (шалгалт)
total = (whole or {}).get("totalElements") or len(rows)
print("нэгтгэсэн:", len(rows), "/", total)

if len(rows) < 1000: sys.exit(f"Цөөн мөр ({len(rows)}) — хуучныг үлдээв")
rows.sort(key=lambda r: -r[2])               # их дүнгээс бага руу
meta = {"updated": today.isoformat(), "from": fr, "to": to, "total_server": total, "n": len(rows), "skipped": skipped, "miss": MISS, "sum": round(sum(r[2] for r in rows)),
        "cols": ["нэр", "регистр", "дүн ₮", "гүйлгээний тоо"],
        "source": "Шилэн данс (shilendans.gov.mn/supplier) — төрийн сангаас бэлтгэн нийлүүлэгчид хийсэн төлбөр"}
json.dump({**meta, "rows": rows}, open(os.path.join(ROOT, "data", "shilen_suppliers.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
json.dump({**meta, "rows": rows[:100]}, open(os.path.join(ROOT, "data", "shilen_suppliers_top.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
print("OK", fr, to, len(rows), "/", total, "нийт", round(meta["sum"] / 1e12, 2), "их наяд ₮")
