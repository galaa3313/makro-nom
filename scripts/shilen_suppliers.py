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
SIZE, PAUSE = 2000, 2.0                      # нэг хуудсанд 2000 мөр (сар бүрийн цонхонд гүн хуудаслалт үүсэхгүй)

today = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)).date()     # Улаанбаатарын өнөөдөр
y = today.year
# 1–2-р сард өмнөх бүтэн жил (цөөн долоо хоногийн өгөгдөл төөрөгдүүлэхээс сэргийлнэ)
fr, to = (f"{y-1}-01-01", f"{y-1}-12-31") if today.strftime("%m-%d") < "03-01" else (f"{y}-01-01", today.isoformat())

LIMIT = 12000                                # сервер ~12,400-аас цааших мөрийг өгдөггүй → хугацааг хуваана

def page(n, size, d1, d2):
    """Нэг хуудас татах (d1–d2 хугацаанд); хоосон шүүлтүүрүүдийг заавал явуулна. Алдаа бол None."""
    p = {"page": n, "size": size, "startDate": d1, "endDate": d2, "supplierType": "", "ezaType": "", "registerNo": "", "orgName": ""}
    for t in range(3):
        try:
            r = requests.get(URL, params=p, headers=H, timeout=180)
        except requests.RequestException:
            time.sleep(10 * (t + 1)); continue
        if r.status_code in (403, 429): sys.exit(f"Шилэн данс {r.status_code} — зогсов")
        if r.ok: return r.json()
        time.sleep(10 * (t + 1))
    return None

def window(d1, d2):
    """Нэг хугацааны бүх мөр. Хэтэрхий олон бол хоёр хуваана (рекурс)."""
    first = page(0, 20, d1, d2)
    if first is None: return None
    tot = first.get("totalElements") or 0
    a, b = dt.date.fromisoformat(d1), dt.date.fromisoformat(d2)
    if tot > LIMIT and a < b:                # хязгаараас их → хугацааг хагаслана
        m = a + (b - a) // 2
        L, R = window(d1, m.isoformat()), window((m + dt.timedelta(days=1)).isoformat(), d2)
        return None if L is None or R is None else L + R
    out, off = [], 0
    while off < tot:
        got = None
        for size in (SIZE, 500, 100):
            if off % size: continue
            got = page(off // size, size, d1, d2)
            if got is not None: break
        if got is None:
            print(f"  ⚠ {d1}–{d2}: {len(out)}/{tot} дээр зогсов"); return out
        cont = got.get("content") or []
        if not cont: break
        out += cont; off += len(cont); time.sleep(PAUSE)
    print(f"  {d1}–{d2}: {len(out)}/{tot}")
    return out

# Сар бүрээр татаж, регистрээр нэгтгэнэ (нэг байгууллага олон сард гарна → дүн, тоог нэмнэ)
agg, total, skipped = {}, 0, 0
a, end = dt.date.fromisoformat(fr), dt.date.fromisoformat(to)
while a <= end:
    b = min(end, (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1))   # сарын сүүлч
    part = window(a.isoformat(), b.isoformat()) or []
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
meta = {"updated": today.isoformat(), "from": fr, "to": to, "total": total, "n": len(rows), "skipped": skipped, "sum": round(sum(r[2] for r in rows)),
        "cols": ["нэр", "регистр", "дүн ₮", "гүйлгээний тоо"],
        "source": "Шилэн данс (shilendans.gov.mn/supplier) — төрийн сангаас бэлтгэн нийлүүлэгчид хийсэн төлбөр"}
json.dump({**meta, "rows": rows}, open(os.path.join(ROOT, "data", "shilen_suppliers.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
json.dump({**meta, "rows": rows[:100]}, open(os.path.join(ROOT, "data", "shilen_suppliers_top.json"), "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
print("OK", fr, to, len(rows), "/", total, "нийт", round(meta["sum"] / 1e12, 2), "их наяд ₮")
