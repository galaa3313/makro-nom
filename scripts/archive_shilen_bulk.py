"""Шилэн данс — БӨӨНӨӨР архивлах (openData1: нэг хүсэлтээр бүх байгууллагын нэг маягт, нэг сар, нэг бүлэг).

Хуучин арга (archive_shilen.py) байгууллага бүрээр 1-1-ээр асуудаг → ~1 сар.
Энэ арга: маягт × он × сар × бүлэг тутамд 1 хүсэлт → ~2,000 хүсэлт → хэдэн цаг.
Шалгалт: 1112-р маягт (5 сая₮+ гүйлгээ), 2025-06 → 3,853 байгууллагын 14,610 мөр 55 секундэд.

Нэгж (unit) = (маягт, он, сар, бүлэг). Төлөв: data/archive/shilen_bulk_{shard}.json
  ok   — татсан (мөрийн тоо)
  fail — алдаа (оролдлогын тоо; 3 удаа бүтэлгүйтвэл алгасна)
Гаралт: archive_out/shilenbulk_<stamp>_w<shard>.zip → shilen/<маягт>/<он>-<сар>_g<бүлэг>.csv (UTF-8 BOM)
403/429 гарвал шууд зогсоно (хүчээр оролдохгүй).
"""
import argparse, csv, hashlib, io, json, os, sys, time, zipfile
from datetime import datetime, timezone
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = "https://back.shilendans.gov.mn/proxy/gap-report-service"
H = {"User-Agent": "makro-nom open-data archive", "Origin": "https://shilendans.gov.mn", "Referer": "https://shilendans.gov.mn/",
     "address": "127.0.0.1", "Accept": "application/json"}             # address толгой заавал
GROUPS = [117, 6]                                                       # 117 = төсвийн байгууллага, 6 = ТЕЗ / бусад
YEARS = list(range(datetime.now(timezone.utc).year, 2021, -1))          # 2026 … 2022 (шинээс хуучин руу)
META = ["registerNo", "name", "refOrgTypeName", "refTypeName", "refDistrictCode", "line"]   # мөр бүрт хадгалах байгууллагын талбар
PAUSE = 2                                                               # хүсэлт хооронд 2 сек (эелдэг)

def forms():
    """Архивлах маягтууд: хуучин архивын төлөвт бүртгэгдсэн 18 маягт (нэр, багана)."""
    for k in range(3):
        p = os.path.join(ROOT, "data", "archive", f"shilen_state_{k}.json")
        if os.path.exists(p):
            return sorted(json.load(open(p, encoding="utf-8")).get("hdr", {}).keys(), key=int)
    return ["1112", "1116", "1314", "1354", "1756"]

def header_ids(fid):
    """Маягтын баганын id-ууд (openData1-д шаардлагатай) + {үсэг: нэр}."""
    r = requests.get(R + "/reportFormHeaders", headers=H, timeout=60,
                     params={"search": f"status:true AND reportFormId:{fid} AND isMergeCol:false", "sort": "col,asc", "size": 1000})
    r.raise_for_status()
    c = r.json().get("content", [])
    return [h["id"] for h in c], {h["col"]: (h.get("data") or h["col"]).strip() for h in c}

def fetch(fid, cols, y, m, g, timeout):
    r = requests.post(R + "/reportFormDatas/openData1", headers={**H, "content-type": "application/json"}, timeout=timeout,
                      json={"reportFormId": int(fid), "columns": cols, "years": [y], "months": [m], "reportGroupIds": [g], "tez": [], "ttz": [], "orgs": []})
    if r.status_code in (403, 429):
        sys.exit(f"Шилэн данс {r.status_code} — зогсов (хүчээр оролдохгүй)")
    r.raise_for_status()
    d = r.json()
    return d if isinstance(d, list) else []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0); ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--max-minutes", type=float, default=40)
    a = ap.parse_args()
    sp = os.path.join(ROOT, "data", "archive", f"shilen_bulk_{a.shard}.json")
    st = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {"units": {}, "batches": []}
    U = st["units"]
    now = datetime.now(timezone.utc)
    F = forms()
    # Бүх нэгж → энэ ажилтанд ногдох хэсэг (hash-аар тэнцүү хуваана)
    todo = []
    for y in YEARS:
        for m in range(1, 13):
            if y == now.year and m > now.month:                       # ирээдүйн сар алгасна
                continue
            for fid in F:
                for g in GROUPS:
                    key = f"{fid}:{y}:{m}:{g}"
                    if int(hashlib.md5(key.encode()).hexdigest(), 16) % a.shards != a.shard:
                        continue
                    u = U.get(key, {})
                    fresh = y < now.year or (u.get("at", "")[:7] == now.strftime("%Y-%m"))   # энэ ба өнгөрсөн сарын өгөгдлийг сар бүр шинэчилнэ
                    if (u.get("ok") and fresh) or u.get("tries", 0) >= 3:
                        continue
                    todo.append((key, fid, y, m, g))
    total = len(todo) + sum(1 for k, v in U.items() if v.get("ok"))
    print(f"Ажилтан {a.shard}/{a.shards} · маягт {len(F)} · үлдсэн {len(todo)} нэгж")
    hdr_cache, t0, n_rows, n_units = {}, time.time(), 0, 0
    stamp = now.strftime("%Y%m%d-%H%M")
    os.makedirs(os.path.join(ROOT, "archive_out"), exist_ok=True)
    zp = os.path.join(ROOT, "archive_out", f"shilenbulk_{stamp}_w{a.shard}.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for key, fid, y, m, g in todo:
            if (time.time() - t0) / 60 > a.max_minutes:
                print("⏱ Хугацаа дууслаа — үлдсэнийг дараагийн ээлжид"); break
            try:
                if fid not in hdr_cache:
                    hdr_cache[fid] = header_ids(fid)
                cols, names = hdr_cache[fid]
                tries = U.get(key, {}).get("tries", 0)
                rows = fetch(fid, cols, y, m, g, timeout=240 + 180 * tries)   # дахин оролдох бүрт хүлээх хугацааг уртасгана
                if rows:
                    buf = io.StringIO(); w = csv.writer(buf)
                    letters = sorted({k for r in rows for k in r if len(k) <= 2 and k.isupper()}, key=lambda c: (len(c), c))
                    w.writerow(META + [names.get(c, c) for c in letters])
                    for r in rows:
                        w.writerow([r.get(k, "") for k in META] + [r.get(c, "") for c in letters])
                    z.writestr(f"shilen/{fid}/{y}-{m:02d}_g{g}.csv", "\ufeff" + buf.getvalue())
                U[key] = {"ok": True, "rows": len(rows), "orgs": len({r.get('registerNo') for r in rows}), "at": now.strftime("%Y-%m-%d")}
                n_rows += len(rows); n_units += 1
                print(f"✓ {key:22s} {len(rows):7d} мөр  {len({r.get('registerNo') for r in rows}):5d} байгууллага  {(time.time() - t0) / 60:5.1f} мин", flush=True)
            except SystemExit:
                raise
            except Exception as e:
                U[key] = {**U.get(key, {}), "ok": False, "tries": U.get(key, {}).get("tries", 0) + 1, "err": str(e)[:150]}
                print(f"✗ {key} — {str(e)[:100]}", flush=True)
            time.sleep(PAUSE)
    ok = [v for v in U.values() if v.get("ok")]
    st["batches"].append({"file": os.path.basename(zp), "units": n_units, "rows": n_rows, "at": stamp})
    st["summary"] = {"forms": len(F), "units_total": total, "units_done": len(ok), "rows": sum(v.get("rows", 0) for v in ok),
                     "gave_up": sum(1 for v in U.values() if not v.get("ok") and v.get("tries", 0) >= 3),
                     "left": sum(1 for _ in todo) - n_units}
    json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("Нийт:", st["summary"], "· энэ удаа:", n_units, "нэгж,", n_rows, "мөр")
    if not n_units:
        os.remove(zp)

if __name__ == "__main__":
    main()
