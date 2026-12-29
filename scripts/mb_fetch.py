"""
Монголбанкны албан ёсны статистикийн сан (stat.mongolbank.mn/api)-аас
хадгаламж, зээлийн хүү, зээлийн үлдэгдэл (салбараар), ипотек, мөнгөний нийлүүлэлт зэргийг сараар татна.

Гаралт (data_fetch.py-тэй ижил бүтэцтэй):
  data/explorer/<нэр>.json  — Өгөгдөл судлаачид график зурах
  data/stats/<нэр>.csv       — Excel-д нээх
  data/explorer/index.json   — жагсаалтад нэмэгдэнэ
"""
import csv, json, os, re, sys, time                              # стандарт сангууд
from datetime import date                                         # өнөөдрийн огноо
import requests                                                   # HTTP хүсэлт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репо-гийн үндэс
EXPL = os.path.join(ROOT, "data", "explorer")                    # судлаачийн JSON хавтас
STATS = os.path.join(ROOT, "data", "stats")                      # CSV хавтас
API = "https://stat.mongolbank.mn/api/"                           # Монголбанкны статистикийн API
# Сайт өөрийн хуудаснаас ирсэн хүсэлтэд л хариулдаг тул Origin/Referer толгой заавал хэрэгтэй
H = {"User-Agent": "Mozilla/5.0 makro-nom (github.com/galaa3313/makro-nom)",
     "Origin": "https://stat.mongolbank.mn", "Referer": "https://stat.mongolbank.mn/finance",
     "Accept": "application/json"}
START_YEAR = 2012                                                 # хэт урт хүсэлтээс сэргийлж 2012 оноос

# (нэр, гарчиг, нэгж, тайлангийн id, үндсэн картын id[, хамгийн гүн түвшин — том тайланг багасгана])
REPORTS = [
    ("mb_deposit_rates", "Хадгаламжийн жигнэсэн дундаж хүү (хугацаа, ₮/валют)", "%", 142, 140),
    ("mb_current_rates", "Харилцах дансны жигнэсэн дундаж хүү", "%", 143, 140),
    ("mb_loan_rates", "Зээлийн жигнэсэн дундаж хүү (салбар, сектор)", "%", 172, 140, 2),
    ("mb_loans_out", "Нийт зээлийн үлдэгдэл (эдийн засгийн салбараар)", "сая ₮", 98, 93),
    ("mb_loans_new", "Шинээр олгосон зээл (салбараар)", "сая ₮", 99, 93),
    ("mb_loans_indiv", "Иргэдийн зээлийн үлдэгдэл (төрлөөр)", "сая ₮", 103, 93),
    ("mb_loans_private", "Хувийн байгууллагын зээлийн үлдэгдэл", "сая ₮", 108, 93),
    ("mb_loans_region", "Зээлийн үлдэгдэл (аймаг, нийслэлээр)", "сая ₮", 133, 93, 1),
    ("mb_mortgage_out", "Ипотекийн зээлийн үлдэгдэл (эх үүсвэрээр)", "сая ₮", 149, 147),
    ("mb_mortgage_new", "Шинээр олгосон ипотекийн зээл", "сая ₮", 150, 147),
    ("mb_mortgage_rate", "Ипотекийн зээлийн хүү, хугацаа", "%", 152, 147),
    ("mb_mortgage_region", "Ипотекийн зээлийн үлдэгдэл (байршлаар)", "сая ₮", 155, 147),
    ("mb_mortgage_borrow", "Ипотекийн зээл (зээлдэгчдээр)", "сая ₮", 160, 147),
    ("mb_money", "Мөнгөний нийлүүлэлт (M1, M2, хадгаламж)", "сая ₮", 84, 83),
    ("mb_sme_loans", "БЖДҮ эрхлэгчдийн зээлийн үлдэгдэл", "сая ₮", 1309, 1305),
]
LOG = {"ok": [], "err": []}                                       # ажиллагааны тэмдэглэл


def post(path, body=None):
    """API руу POST хүсэлт илгээж JSON буцаана (3 удаа оролдоно)."""
    for k in range(3):
        try:
            r = requests.post(API + path, headers=H | ({"Content-Type": "application/json"} if body else {}),
                              data=json.dumps(body) if body is not None else None, timeout=120)
            return r.json()
        except Exception as e:                                    # сүлжээний алдаа → түр хүлээгээд дахин
            err = e
            time.sleep(3 * (k + 1))
    raise RuntimeError(f"{path}: {err}")


def norm_t(key):
    """Баганын нэрийг 'YYYY-MM' (сар) эсвэл 'YYYY-Q' (улирал) болгоно."""
    k = re.sub(r"#\d+$", "", key.replace("'", "").strip())         # "2026-11#3" → "2026-11"
    m = re.match(r"^(\d{4})\D+(\d{1,2})$", k)                     # 2026-11, 2026/11, 2026 11
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.match(r"^(\d{4})(\d{2})$", k)                          # 202611
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return k if re.match(r"^\d{4}", k) else None                  # огноо биш багана → None


def num(v):
    """Тоо руу хөрвүүлнэ (хоосон, '-' бол None)."""
    try:
        return float(str(v).replace(",", "").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def lead_zero_null(v):
    """R39-8: эхний тэгээс өөр утга хүртэлх 0 (цуваа эхлээгүй сар) → None; дундах 0-д хүрэхгүй."""
    out, started = [], False                                      # started = бодит утга эхэлсэн эсэх
    for x in v:                                                   # сар бүр
        if not started and x not in (0, None):                    # анхны бодит утга
            started = True
        out.append(None if (not started and x == 0) else x)       # эхлээгүй үеийн 0 → None
    return out


LOAN_RATE_DS = {"mb_loan_rates", "mb_mortgage_rate"}             # 80.exfresh: зээлийн хүү, хугацаа — 0% хүү, 0 сарын хугацаатай зээл байдаггүй
LONG_ZERO = 12                                                    # 80.exfresh: хадгаламж, харилцахын хүүд ≥12 сар дараалсан 0.00 = мэдээлээгүй үе


def zero_null(name, v):
    """80.exfresh: Монголбанк гүйлгээгүй (өгөгдөлгүй) сарыг 0.00 гэж өгдөг → null.
    Зээлийн хүү/хугацаа: бүх 0 → null. Хадгаламж, харилцахын хүү: ≥12 сар дараалсан 0 → null (ганц 0.00 нь жижиг хүүг бүхэлтгэсэн байж болох тул хэвээр)."""
    if name in LOAN_RATE_DS:                                      # зээлийн хүүгийн хүснэгт
        return [None if x == 0 else x for x in v]                 # бүх 0 → null
    out, i = list(v), 0                                           # хуулбар, индекс
    while i < len(out):                                           # сар бүрээр
        if out[i] == 0:                                           # 0-ийн дараалал эхэлсэн
            j = i                                                 # дарааллын төгсгөл
            while j < len(out) and out[j] == 0:                   # 0 үргэлжлэх хүртэл
                j += 1                                            # урагшилна
            if j - i >= LONG_ZERO:                                # урт дараалал бол
                out[i:j] = [None] * (j - i)                       # → null
            i = j                                                 # дараагийн хэсэг
        else:                                                     # 0 биш
            i += 1                                                # урагшилна
    return out                                                    # засварласан цуваа


def offline():
    """80.exfresh: сүлжээгүйгээр аль хэдийн татсан mb_ %-ийн JSON-д zero_null-ийг хэрэглэнэ (CSV хэвээр — эх утга)."""
    for name, _t, unit, *_r in REPORTS:                           # тайлан бүр
        p = os.path.join(EXPL, name + ".json")                    # файлын зам
        if unit != "%" or not os.path.exists(p):                  # хүү биш эсвэл файлгүй бол
            continue                                              # алгасна
        d = json.load(open(p, encoding="utf-8"))                  # уншина
        n = 0                                                     # өөрчилсөн утгын тоо
        for s_ in d.get("series") or []:                          # цуваа бүр
            nv = zero_null(name, s_["v"])                         # 0 → null
            n += sum(1 for a, b in zip(s_["v"], nv) if a != b)    # тоолно
            s_["v"] = nv                                          # солино
        if n:                                                     # өөрчлөгдсөн бол л бичнэ
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)   # хадгална
        print(f"✓ {name}: {n} утга 0 → null")                     # тайлан


def fetch(name, title, unit, rid, parent, maxdepth=9):
    """Нэг тайлангийн бүх индикаторыг татаж судлаачийн JSON болгоно."""
    lst = post(f"indicator/list?lang=mn&reportId={rid}")          # индикаторын мод
    nodes = lst.get("result") if isinstance(lst, dict) else None
    if not isinstance(nodes, list) or not nodes:
        raise RuntimeError(f"индикатор олдсонгүй: {lst}")
    ids = [str(n["id"]) for n in nodes]                           # бүх индикаторыг сонгоно
    today = date.today()
    body = {"id": rid, "parentId": parent, "rCheck": 1,           # rCheck=1 → 2 оронгоор
            "cycle_data": {"interval": "3", "year_start": str(START_YEAR), "mq_start": "1", "day_start": "1",
                           "year_end": str(today.year), "mq_end": str(today.month), "day_end": str(today.day)},
            "indicators": ids}
    res = post("indicator/data?lang=mn", body)
    if not (isinstance(res, dict) and res.get("success")):
        raise RuntimeError(f"өгөгдөл ирсэнгүй: {str(res)[:300]}")
    rows = res["result"]["report"]
    # Мөр бүрийн нэрийг эцэг мөрийнхтэй нь нийлүүлж давхардалгүй болгоно
    by_id = {str(r.get("ID_T")): r for r in rows}
    def full(r, depth=0):
        nm = str(r.get("NAME_T") or r.get("NAME_T3") or "").strip()
        nm = re.sub(r"(?<=[^\d\s]),(?=[^\d\s])", ", ", nm)               # «Цахилгаан,хий» → «Цахилгаан, хий» (таслалын дараа зай; тоонд хүрэхгүй)
        p = by_id.get(str(r.get("PARENT_ID_T")))
        return (full(p, depth + 1) + " › " + nm) if p is not None and depth < 3 and p is not r else nm
    tcols = {k: norm_t(k) for k in rows[0] if norm_t(k)}          # огноотой баганууд
    times = sorted(set(tcols.values()))
    series, names = [], []
    raws = []                                                     # 80.exfresh: (нэр, эх утгууд) — CSV-д
    for r in rows:
        nm = full(r)
        if nm.count("›") > maxdepth:                              # хэт нарийн задаргааг алгасна (файлын хэмжээ)
            continue
        if nm in names:                                           # ижил нэртэй бол дугаар залгана
            nm += f" ({r.get('ID_T')})"
        vals = {tcols[k]: num(r[k]) for k in tcols}
        if all(v is None for v in vals.values()):
            continue
        names.append(nm)
        vv = [vals.get(t) for t in times]                         # хугацааны дарааллаар
        raws.append((nm, list(vv)))                               # 80.exfresh: CSV-д эх утгыг (0-ийг ч) хэвээр хадгална
        if unit == "%":                                           # R39-8: хүүгийн цуваанд Монголбанк өгөгдөлгүй сарыг 0.00 гэж өгдөг
            vv = lead_zero_null(vv)                               # эхний утгатай сар хүртэлх 0-ийг null (өгөгдөлгүй) болгоно
            vv = zero_null(name, vv)                              # 80.exfresh: дундах өгөгдөлгүй 0-ийг ч null болгоно
        series.append({"k": [nm], "v": vv})
    out = {"name": name, "title": title, "unit": unit, "source": f"Монголбанк · stat.mongolbank.mn · тайлан {rid}",
           "dims": ["Үзүүлэлт"], "dimValues": [names], "times": times, "series": series}
    json.dump(out, open(os.path.join(EXPL, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    with open(os.path.join(STATS, name + ".csv"), "w", encoding="utf-8-sig", newline="") as f:  # Excel-д зориулсан CSV
        w = csv.writer(f)
        w.writerow(["time", "Үзүүлэлт", "value"])
        for nm_, rv in raws:                                      # 80.exfresh: эх утгаар (JSON-ийн null болгосон 0 CSV-д үлдэнэ)
            for t, v in zip(times, rv):                           # сар бүр
                if v is not None:                                 # хоосныг бичихгүй
                    w.writerow([t, nm_, v])                       # мөр
    print("✓", name, len(series), "цуваа", times[0] if times else "", "→", times[-1] if times else "")
    return {"name": name, "title": title, "unit": unit, "source": out["source"], "series": len(series),
            "first": times[0] if times else None, "last": times[-1] if times else None}


if __name__ == "__main__":
    if "--offline" in sys.argv:                                   # 80.exfresh: сүлжээгүй засвар
        offline(); sys.exit(0)                                    # зөвхөн JSON-ийг засаад гарна
    os.makedirs(EXPL, exist_ok=True); os.makedirs(STATS, exist_ok=True)
    ip = os.path.join(EXPL, "index.json")
    idx = json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else {"datasets": [], "errors": []}
    keep = [d for d in idx.get("datasets", []) if not str(d.get("name", "")).startswith("mb_")]  # хуучин mb_ мөрүүдийг солино
    for rep in REPORTS:
        try:
            keep.append(fetch(*rep)); LOG["ok"].append(rep[0])
        except Exception as e:
            LOG["err"].append(f"{rep[0]}: {e}")
            print("✗", rep[0], e, file=sys.stderr)
    idx["datasets"] = keep
    idx["mb_errors"] = LOG["err"]
    json.dump(idx, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("алдаа:", LOG["err"])
