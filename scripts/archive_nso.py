# -*- coding: utf-8 -*-
"""
ҮСХ-ны (data.1212.mn) БҮХ хүснэгтийг бага багаар татаж архивлана.

Зорилго: ҮСХ API-гаа хаасан ч бүх түүхэн өгөгдөл бидэнд үлдэх.
Ажиллах зарчим:
  1. data/catalog.json — бүх хүснэгтийн жагсаалт (зам, нэр, сүүлд шинэчилсэн огноо)
  2. data/archive/nso_state.json — аль хүснэгтийг хэзээ татсан тэмдэглэл
  3. Нэг удаад N хүснэгт (эсвэл M минут) татна → zip болгоно → GitHub Release-д байршуулна
  4. Дараагийн удаа зөвхөн татаагүй эсвэл ҮСХ шинэчилсэн хүснэгтийг татна

Хүснэгт бүрт хадгалах:
  <зам>.csv        — урт хэлбэр: хэмжээс бүр (англи), хугацаа, утга (Excel-д кирилл зөв нээгдэнэ)
  <зам>.meta.json  — англи, монгол нэр, хувьсагчийн бүх утга (2 хэлээр), шинэчилсэн огноо
"""
import argparse                                                       # командын мөрийн тохиргоо
import csv                                                            # CSV бичих
import io                                                             # санах ойд файл бичих
import json                                                           # JSON
import os                                                             # зам
import sys                                                            # алдааны гаралт
import time                                                           # хүлээх, хугацаа хэмжих
import urllib.parse                                                   # URL кодлох
import zipfile                                                        # zip үүсгэх
from datetime import datetime, timezone                               # огноо

import requests                                                       # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # репоны үндэс
BASE = "https://data.1212.mn/api/v1/{lang}/NSO/"                      # ҮСХ API (en / mn)
H = {"User-Agent": "makro-nom-archive/1.0 (+github actions; slow polite crawl)"}
MAX_CELLS = 90000                                                     # нэг хүсэлтэд авах нүдний дээд тоо
PAUSE = 2.0                                                           # хүсэлт хооронд хүлээх секунд (серверт ачаалал өгөхгүй)
STATE_P = os.path.join(ROOT, "data", "archive", "nso_state.json")     # явцын тэмдэглэл
OUT = os.path.join(ROOT, "archive_out")                               # түр гаралтын хавтас


def url(lang, path):
    """API хаяг үүсгэнэ."""
    return BASE.format(lang=lang) + urllib.parse.quote(path)


def get_json(u, body=None):
    """GET/POST хүсэлт, 4 удаа хүртэл дахин оролдоно."""
    for a in range(4):
        try:
            r = requests.post(u, json=body, headers=H, timeout=240) if body else requests.get(u, headers=H, timeout=120)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:                                  # хэт олон хүсэлт → удаан хүлээнэ
                time.sleep(60)
            print("   HTTP", r.status_code, r.text[:100], file=sys.stderr)
        except Exception as e:
            print("   алдаа:", e, file=sys.stderr)
        time.sleep(5 * (a + 1))
    raise RuntimeError("татаж чадсангүй: " + u[-80:])


def fetch_table(path):
    """Нэг хүснэгтийг бүтнээр нь татна → (csv_bytes, meta, cells)."""
    meta_en = get_json(url("en", path)); time.sleep(PAUSE)
    try:                                                              # монгол нэр, утгууд (байхгүй бол алгасна)
        meta_mn = get_json(url("mn", path)); time.sleep(PAUSE)
    except Exception:
        meta_mn = None
    vars_ = meta_en["variables"]
    total = 1
    for v in vars_:
        total *= max(1, len(v["values"]))
    # Хэт том бол хамгийн олон утгатай хувьсагчаар хэсэгчилж татна
    split = max(vars_, key=lambda v: len(v["values"])) if total > MAX_CELLS else None
    chunks = [None]
    if split:
        per = max(1, MAX_CELLS // max(1, total // len(split["values"])))
        chunks = [split["values"][i:i + per] for i in range(0, len(split["values"]), per)]
    labels = {v["code"]: dict(zip(v["values"], [s.strip() for s in v["valueTexts"]])) for v in vars_}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([v["text"] for v in vars_] + ["value"])                # толгой мөр: хувьсагчдын нэр
    cells = 0
    for ch in chunks:
        q = [{"code": v["code"], "selection": {"filter": "item", "values": ch if split and v["code"] == split["code"] else v["values"]}} for v in vars_]
        res = get_json(url("en", path), {"query": q, "response": {"format": "json"}})
        codes = [c["code"] for c in res["columns"] if c.get("type") != "c"]
        for d in res["data"]:
            w.writerow([labels[c].get(k, k) for c, k in zip(codes, d["key"])] + [d["values"][0]])
            cells += 1
        time.sleep(PAUSE)
    meta = {"path": path, "title_en": meta_en.get("title"), "title_mn": (meta_mn or {}).get("title"),
            "variables_en": vars_, "variables_mn": (meta_mn or {}).get("variables"),
            "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cells": cells,
            "source": "Үндэсний статистикийн хороо · data.1212.mn"}
    return ("\ufeff" + buf.getvalue()).encode("utf-8"), meta, cells  # BOM → Excel кирилл зөв


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-tables", type=int, default=120)            # нэг удаад хамгийн ихдээ хэдэн хүснэгт
    ap.add_argument("--max-minutes", type=float, default=45)          # нэг удаад хамгийн ихдээ хэдэн минут
    a = ap.parse_args()
    cat = json.load(open(os.path.join(ROOT, "data", "catalog.json"), encoding="utf-8"))
    st = json.load(open(STATE_P, encoding="utf-8")) if os.path.exists(STATE_P) else {"tables": {}, "batches": []}
    T = st["tables"]
    # Татах дараалал: огт татаагүй → ҮСХ шинэчилсэн → өмнө алдаа гарсан
    todo = [c for c in cat if c["path"] not in T or (T[c["path"]].get("updated") != c.get("updated") and T[c["path"]].get("ok"))]
    # Алдаатайг дахин оролдоно — гэхдээ 3 удаа бүтэлгүйтсэн бол ҮСХ шинэчлэх хүртэл алгасна (гинж давталтад орохоос сэргийлнэ)
    todo += [c for c in cat if c["path"] in T and not T[c["path"]].get("ok") and T[c["path"]].get("tries", 1) < 3 and c not in todo]
    print(f"Каталог {len(cat)} · татсан {sum(1 for v in T.values() if v.get('ok'))} · үлдсэн/шинэчлэгдсэн {len(todo)}")
    if not todo:
        print("Бүгд шинэчлэгдсэн байна ✓")
        return
    t0 = time.time()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    os.makedirs(OUT, exist_ok=True)
    zp = os.path.join(OUT, f"nso_{stamp}.zip")
    done = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for c in todo[:a.max_tables]:
            if (time.time() - t0) / 60 > a.max_minutes:
                print("⏱ Хугацаа дууслаа — үлдсэнийг дараагийн удаа")
                break
            p = c["path"]
            name = p.replace(".px", "")
            try:
                data, meta, cells = fetch_table(p)
                meta["updated"] = c.get("updated")
                z.writestr(f"nso/{name}.csv", data)
                z.writestr(f"nso/{name}.meta.json", json.dumps(meta, ensure_ascii=False, indent=1))
                T[p] = {"updated": c.get("updated"), "ok": True, "cells": cells, "batch": os.path.basename(zp),
                        "at": meta["fetched"], "title": c.get("title", "")[:120]}
                done += 1
                print(f"✓ {done:4d} {cells:8d} нүд  {p[-70:]}")
            except Exception as e:
                T[p] = {**T.get(p, {}), "ok": False, "err": str(e)[:200], "title": c.get("title", "")[:120],
                        "tries": T.get(p, {}).get("tries", 1) + 1, "updated": c.get("updated")}   # оролдлогын тоо
                print(f"✗ {p[-70:]} — {e}", file=sys.stderr)
    st["batches"].append({"file": os.path.basename(zp), "tables": done, "at": stamp})
    st["summary"] = {"catalog": len(cat), "ok": sum(1 for v in T.values() if v.get("ok")),
                     "failed": sum(1 for v in T.values() if not v.get("ok")),
                     "gave_up": sum(1 for v in T.values() if not v.get("ok") and v.get("tries", 1) >= 3), "cells": sum(v.get("cells", 0) for v in T.values() if v.get("ok"))}
    os.makedirs(os.path.dirname(STATE_P), exist_ok=True)
    json.dump(st, open(STATE_P, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("Нийт:", st["summary"], "· энэ удаа:", done, "хүснэгт →", zp, f"{os.path.getsize(zp) / 1e6:.1f} MB")
    if not done:
        os.remove(zp)


if __name__ == "__main__":
    main()
