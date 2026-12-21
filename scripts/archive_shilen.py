# -*- coding: utf-8 -*-
"""
Шилэн дансны (shilendans.gov.mn) «Нээлттэй өгөгдлийн сан»-гийн БҮХ маягтыг архивлана.

Эх: сайтын нээлттэй өгөгдлийн хуудас өөрөө ашигладаг back.shilendans.gov.mn/proxy/gap-report-service
    (баримтжуулаагүй; сайт нээлттэй өгөгдлийг «бүртгэлгүй авч, чөлөөтэй ашиглаж, дахин түгээж болно» гэж зарласан)
Зарчим:
  1. reportForms (isOpenData) → нээлттэй маягтуудын жагсаалт (27 орчим)
  2. Маягт бүрийн баганууд (reportFormHeaders) ба онууд (distinctByYear)
  3. Он × сар бүрээр openData1 руу хүсэлт → бүх байгууллагын мөрүүд
  4. Маягт/он бүр → CSV (байгууллагын мэдээлэл + баганын монгол нэр) → zip → GitHub Release
  5. Удаан: хүсэлт хооронд PAUSE секунд. Тухайн ба өмнөх оныг сар бүр дахин татна (шинэ мэдээ нэмэгддэг)
"""
import argparse, csv, io, json, os, sys, time, zipfile           # стандарт сангууд
from datetime import datetime, timezone                           # огноо
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репоны үндэс
B = "https://back.shilendans.gov.mn/proxy/gap-report-service"     # backend
H = {"User-Agent": "Mozilla/5.0 (open-data archive; slow)", "Origin": "https://shilendans.gov.mn",
     "Referer": "https://shilendans.gov.mn/openData", "Accept": "application/json"}
PAUSE = 1.2                                                       # хүсэлт хооронд (секунд) — серверт ачаалал өгөхгүй
STATE_P = os.path.join(ROOT, "data", "archive", "shilen_state.json")
OUT = os.path.join(ROOT, "archive_out")
ORG_FIELDS = ["name", "year", "month", "registerNo", "taxNo", "refOrgTypeName", "refTypeName",   # байгууллагын талбарууд
              "refCentralBudgetGovernorName", "refCityName", "refDistrictName", "refKhorooName", "refIsicClassCode", "refIsicGroupName"]


def req(method, path, **kw):
    """Хүсэлт (4 удаа хүртэл оролдоно), JSON буцаана."""
    for a in range(4):
        try:
            r = requests.request(method, B + path, headers=H, timeout=300, **kw)
            time.sleep(PAUSE)
            if r.status_code == 200:
                return r.json() if r.text.strip() else None
            print("   HTTP", r.status_code, r.text[:120], file=sys.stderr)
        except Exception as e:
            print("   алдаа:", e, file=sys.stderr)
        time.sleep(10 * (a + 1))
    raise RuntimeError(f"{method} {path} амжилтгүй")


def forms():
    """Нээлттэй маягтуудын жагсаалт."""
    d = req("GET", "/reportForms", params={"search": "status:true AND isActive:true AND isOpenData:true", "size": 500, "sort": "name,asc"})
    out = []
    for x in (d or {}).get("content", []):
        t = x.get("reportFormType")
        out.append({"id": x["id"], "name": x["name"], "type": t.get("name") if isinstance(t, dict) else None,
                    "law": x.get("law"), "description": x.get("description")})
    return out


def headers(fid):
    """Маягтын нээлттэй баганууд: [{id, col, title, format}]."""
    d = req("GET", "/reportFormHeaders", params={"search": f"status:true AND reportFormId:{fid} AND isMergeCol:false AND isOpenData:true",
                                                  "sort": "col,asc", "size": 1000})
    return [{"id": h["id"], "col": h["col"], "title": (h.get("data") or h.get("description") or h["col"]).strip(),
             "format": h.get("format")} for h in (d or {}).get("content", [])]


def fetch(fid, hdr, year, months):
    """Нэг маягт, нэг он, өгсөн саруудын бүх мөр."""
    body = {"reportFormId": fid, "columns": [h["id"] for h in hdr], "years": [year], "months": months,
            "reportGroupIds": [], "tez": [], "ttz": [], "orgs": []}
    d = req("POST", "/reportFormDatas/openData1", json=body)
    return d if isinstance(d, list) else (d or {}).get("content", []) if isinstance(d, dict) else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutes", type=float, default=50)      # нэг удаад ажиллах хугацаа
    ap.add_argument("--test", action="store_true")                # туршилт: нэг маягтын нэг сар
    a = ap.parse_args()
    st = json.load(open(STATE_P, encoding="utf-8")) if os.path.exists(STATE_P) else {"done": {}, "forms": [], "batches": []}
    F = forms()
    st["forms"] = F
    print("нээлттэй маягт:", len(F))
    if a.test:
        f = next(x for x in F if x["id"] == 1894)
        h = headers(f["id"]); print("баганууд:", [(x["col"], x["title"]) for x in h])
        rows = fetch(f["id"], h, 2025, [1]); print("2025-01 мөр:", len(rows)); print(json.dumps(rows[:2], ensure_ascii=False)[:1500])
        rows = fetch(f["id"], h, 2025, []); print("2025 (сар заагаагүй) мөр:", len(rows))
        return
    now = datetime.now(timezone.utc)
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    zp = os.path.join(OUT, f"shilendans_{now:%Y%m%d-%H%M}.zip")
    n_done = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in F:
            fid = f["id"]
            try:
                hdr = headers(fid)
                years = req("GET", "/reportFormDatas/distinctByYear", params={"reportFormId": fid}) or []
            except Exception as e:
                print("✗ маягт", fid, e, file=sys.stderr); continue
            for y in sorted(years):
                key = f"{fid}:{y}"
                stale = y >= now.year - 1 and st["done"].get(key, {}).get("at", "")[:7] != f"{now:%Y-%m}"  # тухайн ба өмнөх оныг сар бүр шинэчилнэ
                if key in st["done"] and not stale:
                    continue
                if (time.time() - t0) / 60 > a.max_minutes:
                    break
                rows, by_month = [], True
                for m in range(1, 13):                            # сар бүрээр (том хариунаас сэргийлнэ)
                    rows += fetch(fid, hdr, y, [m])
                if not rows:                                      # жилийн маягт байж магадгүй
                    rows, by_month = fetch(fid, hdr, y, []), False
                buf = io.StringIO(); w = csv.writer(buf)
                w.writerow(ORG_FIELDS + [f'{h["col"]}: {h["title"]}' for h in hdr])
                for r in rows:
                    w.writerow([r.get(k) for k in ORG_FIELDS] + [r.get(h["col"]) for h in hdr])
                safe = f["name"][:80].replace("/", "-").replace("\\", "-").replace(":", "-")
                z.writestr(f"shilendans/{fid}_{safe}/{y}.csv", "\ufeff" + buf.getvalue())
                z.writestr(f"shilendans/{fid}_{safe}/_meta.json", json.dumps({**f, "headers": hdr, "years": years,
                           "source": "Шилэн данс · shilendans.gov.mn/openData"}, ensure_ascii=False, indent=1))
                st["done"][key] = {"rows": len(rows), "by_month": by_month, "at": f"{now:%Y-%m-%d}"}
                n_done += 1
                print(f"✓ {fid} {y}: {len(rows):7d} мөр  {f['name'][:70]}")
            if (time.time() - t0) / 60 > a.max_minutes:
                print("⏱ хугацаа дууслаа — үлдсэнийг дараагийн удаа"); break
    st["batches"].append({"file": os.path.basename(zp), "parts": n_done, "at": f"{now:%Y%m%d-%H%M}"})
    st["summary"] = {"forms": len(F), "parts_done": len(st["done"]), "rows": sum(v["rows"] for v in st["done"].values())}
    os.makedirs(os.path.dirname(STATE_P), exist_ok=True)
    json.dump(st, open(STATE_P, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("Нийт:", st["summary"], "· энэ удаа:", n_done, f"{os.path.getsize(zp) / 1e6:.1f} MB")
    if not n_done:
        os.remove(zp)


if __name__ == "__main__":
    main()
