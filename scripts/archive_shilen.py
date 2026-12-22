# -*- coding: utf-8 -*-
"""
Шилэн дансны (shilendans.gov.mn) байгууллага бүрийн тайланг бага багаар архивлана.

Зам (сайтын «Байгууллага» хуудас өөрөө ашигладаг, хэрэглэгчийн зөвшөөрлөөр):
  1. orgs                       → бүх байгууллага (~7,000)
  2. findGroupFormTypes          → байгууллагын тайлангийн бүлэг, төрөл (он бүрээр)
  3. reportFormOrganizationRecurrings/portal → маягтууд + аль сард мэдээлсэн
  4. publishHistory              → тухайн сарын тайлангийн id
  5. bodyInfo/portal → bodies/portal → нүднүүд (мөр × багана) → хүснэгтийн мөр
Зөвхөн чухал маягтууд (TARGET): 5 сая₮+ гүйлгээ, батлагдсан төсөв, хандив, худалдан авалт, хөрөнгө оруулалт.
Удаан: хүсэлт бүрийн хооронд PAUSE секунд. Шинэ он эхэлж, дараа нь өмнөх онууд руу.
"""
import argparse, csv, io, json, os, sys, time, zipfile           # стандарт сангууд
from datetime import datetime, timezone                           # огноо
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репоны үндэс
P = "https://back.shilendans.gov.mn/proxy"                        # backend
R = P + "/gap-report-service"
H = {"User-Agent": "Mozilla/5.0 (open-data archive; slow)", "Origin": "https://shilendans.gov.mn",
     "Referer": "https://shilendans.gov.mn/", "Accept": "application/json", "address": "127.0.0.1"}  # address толгой заавал
PAUSE = 1.0                                                       # хүсэлт хооронд (секунд)
STATE_P = os.path.join(ROOT, "data", "archive", "shilen_state.json")
OUT = os.path.join(ROOT, "archive_out")
# Архивлах маягтууд (нэрэнд агуулагдах үгээр): гүйлгээ, төсөв, хандив, худалдан авалт, хөрөнгө оруулалт
TARGET = ["таван сая", "батлагдсан төсөв", "хандив", "худалдан авах", "10 сая", "хөрөнгө оруулалтын төсөл", "тусгай сан"]
YEARS = [2026, 2025, 2024, 2023, 2022]                            # шинэ оноос эхэлнэ
N_REQ = 0                                                         # хүсэлтийн тоолуур


def get(path, params=None, hdr=None):
    """GET хүсэлт → JSON (4 удаа хүртэл оролдоно; 429/5xx үед удаан хүлээнэ)."""
    global N_REQ
    for a in range(4):
        try:
            r = requests.get(path, params=params, headers={**H, **(hdr or {})}, timeout=180)
            N_REQ += 1
            time.sleep(PAUSE)
            if r.status_code == 200:
                return r.json() if r.text.strip() else None
            if r.status_code in (429, 503):                        # «хэт олон хүсэлт» → 2 минут амрана
                print("   ⏸ сервер завгүй, хүлээж байна", file=sys.stderr); time.sleep(120)
            elif r.status_code == 403:                             # хаасан → бүгдийг зогсооно (хүчээр тойрохгүй)
                raise SystemExit("⛔ Сервер хандалтыг хаасан (403) — архивыг зогсоолоо")
            else:
                return None
        except requests.RequestException as e:
            print("   алдаа:", e, file=sys.stderr); time.sleep(10 * (a + 1))
    return None


def orgs():
    """Бүх байгууллага (1000-аар хуудаслаж)."""
    out, page = [], 0
    S = "status:true AND isActive:true AND isWish:false AND step:2"
    while True:
        d = get(P + "/gap-organization-service/orgs", {"search": S, "requestedFields": "id,name,refOrgTypeId,registerNo", "size": 1000, "page": page}) or {}
        out += d.get("content", [])
        page += 1
        if page >= (d.get("totalPages") or 0):
            return out


def headers(fid, cache):
    """Маягтын баганын нэрс {col: нэр} (кэштэй)."""
    if fid not in cache:
        d = get(R + "/reportFormHeaders", {"search": f"status:true AND reportFormId:{fid} AND isMergeCol:false", "sort": "col,asc", "size": 1000}) or {}
        cache[fid] = {h["col"]: (h.get("data") or h["col"]).strip() for h in d.get("content", [])}
    return cache[fid]


def report_rows(rec_id, year, month):
    """Нэг тайлангийн бүх мөр: [{col: утга}]."""
    ph = get(R + "/reportFormDatas/publishHistory", {"reportFormOrgRecurringId": rec_id, "year": year, "month": month})
    if not ph:
        return []
    d = max(ph, key=lambda x: x.get("id", 0))                     # хамгийн сүүлийн хувилбар
    info = get(R + "/reportFormDatas/bodyInfo/portal", {"id": d["id"], "size": 1000}) or {}
    lines = {}
    for p in info.get("pages") or []:
        cells = get(R + "/reportFormDatas/bodies/portal", {"reportFormOrgRecurringId": d.get("orgRecurringId", rec_id),
                    "id": d["id"], "beginLine": p["beginLine"], "endLine": p["endLine"]}) or []
        for c in cells:
            if not c.get("isDelete"):
                lines.setdefault(c["line"], {})[c["col"]] = c.get("data")
    return [lines[k] for k in sorted(lines)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutes", type=float, default=50)      # нэг удаад ажиллах хугацаа
    ap.add_argument("--shard", type=int, default=0)               # энэ ажилтны дугаар (0..shards-1)
    ap.add_argument("--shards", type=int, default=1)              # зэрэг ажиллах ажилтны тоо
    a = ap.parse_args()
    t0 = time.time()
    global STATE_P
    legacy = {}
    if a.shards > 1:                                              # ажилтан бүр өөрийн тэмдэглэлтэй (зөрчилдөхгүй)
        if os.path.exists(STATE_P):
            legacy = json.load(open(STATE_P, encoding="utf-8")).get("done", {})   # өмнө нь татсаныг давтахгүй
        STATE_P = STATE_P.replace(".json", f"_{a.shard}.json")
    st = json.load(open(STATE_P, encoding="utf-8")) if os.path.exists(STATE_P) else {}
    st.setdefault("done", {}); st.setdefault("batches", []); st.setdefault("hdr", {})
    if not st.get("orgs") or st.get("orgs_at", "")[:7] != datetime.now(timezone.utc).strftime("%Y-%m"):
        st["orgs"] = [{"id": o["id"], "name": o["name"], "type": o.get("refOrgTypeId"), "reg": o.get("registerNo")} for o in orgs()]
        st["orgs_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    O = [o for i, o in enumerate(st["orgs"]) if i % a.shards == a.shard]   # байгууллагыг ажилтнуудад хуваана
    for k, v in legacy.items():                                   # өмнөх нэгдсэн тэмдэглэлээс энэ ажилтных
        if int(k.split(":")[1]) in {o["id"] for o in O}:
            st["done"].setdefault(k, v)
    print(f"ажилтан {a.shard + 1}/{a.shards} · байгууллага:", len(O))
    hdr_cache = {int(k): v for k, v in st["hdr"].items()}
    out = {}                                                      # (маягт, он) → [мөр]
    meta = {}                                                     # маягтын нэр
    n_org = 0
    stop = False
    for y in YEARS:
        for o in O:
            key = f"{y}:{o['id']}"
            if key in st["done"] and y < datetime.now(timezone.utc).year - 1:   # хуучин он бол дахин татахгүй
                continue
            if key in st["done"] and st["done"][key].get("at", "")[:7] == datetime.now(timezone.utc).strftime("%Y-%m"):
                continue                                          # энэ сард аль хэдийн татсан
            if (time.time() - t0) / 60 > a.max_minutes:
                stop = True; break
            groups = get(R + "/reportFormOrganizationGroups/findGroupFormTypes", {"orgId": o["id"], "year": y}) or []
            seen, nrows, aborted = set(), 0, False
            rows_before = {k: len(v) for k, v in out.items()}
            for g in groups:
                if aborted:
                    break
                gid = (g.get("reportGroup") or {}).get("id")
                for t in g.get("reportFormTypes") or []:
                    rec = get(R + "/reportFormOrganizationRecurrings/portal", {"year": y, "reportGroupId": gid, "reportFormTypeId": t["id"]},
                              {"orgId": str(o["id"])}) or {}
                    if (time.time() - t0) / 60 > a.max_minutes + 25:   # хатуу хязгаар: GitHub-ийн цагийн хязгаарт хүрэхээс өмнө
                        aborted = True; break
                    for grp in rec.get("data") or []:
                        for rf in grp.get("reportFormOrganizationRecurrings") or []:
                            nm = (rf.get("name") or "").lower()
                            if not rf.get("id") or not rf.get("reportFormId"):   # дутуу бичлэг (id байхгүй) → алгасна
                                continue
                            if rf["id"] in seen or not any(k in nm for k in TARGET):
                                continue
                            seen.add(rf["id"])
                            fid = rf["reportFormId"]; meta[fid] = rf.get("name")
                            hd = headers(fid, hdr_cache)
                            for rd in rf.get("reportFormDatas") or []:
                                if not rd.get("date"):            # мэдээлээгүй сар → алгасна
                                    continue
                                for line in report_rows(rf["id"], y, rd.get("month")):
                                    out.setdefault((fid, y), []).append({"org_id": o["id"], "org": o["name"], "register": o.get("reg"),
                                                                         "year": y, "month": rd.get("month"), **{hd.get(c, c): v for c, v in line.items()}})
                                    nrows += 1
            if aborted:                                           # дутуу татсан мөрүүдийг хасаад, дараагийн ээлжид бүтнээр нь
                for k, n in list(out.items()):
                    out[k] = n[:rows_before.get(k, 0)]
                stop = True; break
            st["done"][key] = {"rows": nrows, "at": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
            n_org += 1
            if n_org % 20 == 0:
                print(f"… {y} он: {n_org} байгууллага, {N_REQ} хүсэлт, {(time.time() - t0) / 60:.0f} мин")
        if stop:
            break
    st["hdr"] = {str(k): v for k, v in hdr_cache.items()}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    if out:
        os.makedirs(OUT, exist_ok=True)
        zp = os.path.join(OUT, f"shilendans_{stamp}_w{a.shard}.zip")
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for (fid, y), rows in out.items():
                cols = list(dict.fromkeys(k for r in rows for k in r))   # бүх баганын нэр (дарааллаар)
                buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols); w.writeheader(); w.writerows(rows)
                nm = (meta.get(fid) or str(fid))[:70].replace("/", "-").replace("\\", "-").replace(":", "-")
                z.writestr(f"shilendans/{fid}_{nm}/{y}/{stamp}_w{a.shard}.csv", "\ufeff" + buf.getvalue())
        st["batches"].append({"file": os.path.basename(zp), "orgs": n_org, "rows": sum(len(v) for v in out.values()), "at": stamp})
        print(f"zip: {zp} {os.path.getsize(zp) / 1e6:.1f} MB")
    total = len(O) * len(YEARS)
    st["summary"] = {"orgs": len(O), "years": YEARS, "parts_total": total, "parts_done": len(st["done"]),
                     "rows": sum(v.get("rows", 0) for v in st["done"].values())}
    os.makedirs(os.path.dirname(STATE_P), exist_ok=True)
    json.dump(st, open(STATE_P, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("Нийт:", st["summary"], "· энэ удаа:", n_org, "байгууллага-он,", N_REQ, "хүсэлт")


if __name__ == "__main__":
    main()
