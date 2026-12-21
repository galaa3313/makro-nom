# -*- coding: utf-8 -*-
"""
Монголбанкны статистикийн сангийн (stat.mongolbank.mn) БҮХ тайланг архивлана.

Ажиллах зарчим:
  1. report/main → үндсэн ангиллууд (картууд)
  2. report/list?parentId=… → тайлангууд (доторх дэд жагсаалтыг рекурсив уншина)
  3. Тайлан бүрийн бүх индикаторыг 2000 оноос өнөөдрийг хүртэл татна
  4. Тайлан бүр → <ангилал>/<тайлан>.csv (урт хэлбэр) + .meta.json
  5. Бүгдийг нэг zip болгоно → GitHub Release «mb-archive»
"""
import csv, io, json, os, re, sys, time, zipfile                  # стандарт сангууд
from datetime import date, datetime, timezone                     # огноо
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репоны үндэс
API = "https://stat.mongolbank.mn/api/"                           # Монголбанкны API
H = {"User-Agent": "Mozilla/5.0 makro-nom-archive (github.com/galaa3313/makro-nom)",  # Origin/Referer заавал
     "Origin": "https://stat.mongolbank.mn", "Referer": "https://stat.mongolbank.mn/finance", "Accept": "application/json"}
PAUSE = 1.5                                                       # хүсэлт хооронд хүлээх секунд
START = 2000                                                      # эхлэх он
STATE_P = os.path.join(ROOT, "data", "archive", "mb_state.json")  # явцын тэмдэглэл
OUT = os.path.join(ROOT, "archive_out")                           # түр гаралт


def post(path, body=None):
    """POST хүсэлт → JSON (3 удаа оролдоно)."""
    for k in range(3):
        try:
            r = requests.post(API + path, headers=H | ({"Content-Type": "application/json"} if body else {}),
                              data=json.dumps(body) if body is not None else None, timeout=180)
            time.sleep(PAUSE)
            return r.json()
        except Exception as e:
            err = e
            time.sleep(4 * (k + 1))
    raise RuntimeError(f"{path}: {err}")


def items(res):
    """API хариунаас жагсаалтыг гаргана (result эсвэл шууд list)."""
    if isinstance(res, list):
        return res
    if isinstance(res, dict):
        for k in ("result", "data", "list"):
            if isinstance(res.get(k), list):
                return res[k]
    return []


def nm(x):
    """Нэрийг олно (талбарын нэр янз бүр байж болно)."""
    for k in ("name", "NAME", "name_mn", "title", "NAME_T", "text"):
        if x.get(k):
            return str(x[k]).strip()
    return str(x.get("id"))


def safe(s):
    """Файлын нэрэнд тохиромжгүй тэмдэгтийг хасна."""
    return re.sub(r'[\\/:*?"<>|]+', "-", s)[:90].strip() or "untitled"


def walk_reports():
    """Бүх тайлангийн жагсаалт: [(card_id, ангиллын зам, report_id, нэр)]."""
    out, seen = [], set()
    cards = items(post("report/main?lang=mn&parentId=10"))
    print("үндсэн ангилал:", len(cards), [nm(c) for c in cards][:20])

    def rec(card_id, parent_id, trail, depth):
        if depth > 5:
            return
        for r in items(post(f"report/list?lang=mn&parentId={parent_id}")):
            rid = r.get("id")
            if rid is None or rid in seen:
                continue
            seen.add(rid)
            name = nm(r)
            sub = items(post(f"report/list?lang=mn&parentId={rid}"))  # доор нь дэд тайлан байна уу
            if sub:
                rec(card_id, rid, trail + [name], depth + 1)
            out.append((card_id, trail, rid, name))                 # өөрөө ч өгөгдөлтэй байж болно

    for c in cards:
        cid = c.get("id")
        rec(cid, cid, [nm(c)], 0)
        # Дэд ангиллууд (report/main-ийн доорх түвшин)
        for c2 in items(post(f"report/main?lang=mn&parentId={cid}")):
            if c2.get("id") not in seen:
                seen.add(c2.get("id"))
                rec(c2.get("id"), c2.get("id"), [nm(c), nm(c2)], 1)
    return out


def norm_t(key):
    """Баганын нэрийг огноо болгоно ("2026-11#3" → "2026-11")."""
    k = re.sub(r"#\d+$", "", str(key).replace("'", "").strip())
    return k if re.match(r"^\d{4}", k) else None


def fetch_report(card_id, rid):
    """Нэг тайлангийн бүх индикатор, бүх хугацааг татна → (rows, интервал)."""
    nodes = items(post(f"indicator/list?lang=mn&reportId={rid}"))
    if not nodes:
        return None, None
    ids = [str(n["id"]) for n in nodes if "id" in n]
    t = date.today()
    for iv in ("3", "4", "5", "2", "1"):                          # сар → улирал → жил → долоо хоног → өдөр (аль нь ажиллахыг туршина)
        body = {"id": rid, "parentId": card_id, "rCheck": 1,
                "cycle_data": {"interval": iv, "year_start": str(START), "mq_start": "1", "day_start": "1",
                               "year_end": str(t.year), "mq_end": str(t.month), "day_end": str(t.day)},
                "indicators": ids}
        res = post("indicator/data?lang=mn", body)
        rows = (res.get("result") or {}).get("report") if isinstance(res, dict) and res.get("success") else None
        if rows and any(norm_t(k) for k in rows[0]):
            return rows, iv
    return None, None


def main():
    st = {"reports": {}, "runs": []}
    reps = walk_reports()
    print("олдсон тайлан:", len(reps))
    os.makedirs(OUT, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    zp = os.path.join(OUT, f"mongolbank_{stamp}.zip")
    ok = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for card_id, trail, rid, name in reps:
            try:
                rows, iv = fetch_report(card_id, rid)
                if not rows:
                    st["reports"][str(rid)] = {"name": name, "trail": trail, "ok": False, "err": "өгөгдөлгүй"}
                    continue
                tcols = [k for k in rows[0] if norm_t(k)]
                buf = io.StringIO(); w = csv.writer(buf)
                w.writerow(["id", "parent_id", "indicator", "time", "value"])
                n = 0
                for r in rows:
                    lab = str(r.get("NAME_T") or r.get("NAME_T3") or "").strip()
                    for k in tcols:
                        v = r.get(k)
                        if v not in (None, "", "-"):
                            w.writerow([r.get("ID_T"), r.get("PARENT_ID_T"), lab, norm_t(k), v]); n += 1
                base = "mongolbank/" + "/".join(safe(x) for x in trail) + f"/{rid}_{safe(name)}"
                z.writestr(base + ".csv", "\ufeff" + buf.getvalue())
                z.writestr(base + ".meta.json", json.dumps({"report_id": rid, "card_id": card_id, "name": name, "trail": trail,
                    "interval": iv, "cells": n, "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "source": "Монголбанк · stat.mongolbank.mn"}, ensure_ascii=False, indent=1))
                st["reports"][str(rid)] = {"name": name, "trail": trail, "ok": True, "cells": n, "interval": iv}
                ok += 1
                print(f"✓ {ok:4d} {n:8d} нүд  [{iv}] {' › '.join(trail)} › {name}"[:160])
            except Exception as e:
                st["reports"][str(rid)] = {"name": name, "trail": trail, "ok": False, "err": str(e)[:200]}
                print("✗", rid, name, e, file=sys.stderr)
    st["runs"].append({"file": os.path.basename(zp), "ok": ok, "total": len(reps), "at": stamp})
    os.makedirs(os.path.dirname(STATE_P), exist_ok=True)
    json.dump(st, open(STATE_P, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"Нийт {ok}/{len(reps)} тайлан → {zp} {os.path.getsize(zp) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
