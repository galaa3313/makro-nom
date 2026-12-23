"""data/opendata/*.json (opendata.mn) → data/opendata_summary.json — сайтад шууд суулгах товч дүн.
Хувь хүний нэр: зөвхөн УИХ-ын гишүүд (албан тушаалтны нийтийн мэдээлэл). Эцсийн өмчлөгчийн нэрсийг гаргахгүй.
"""
import datetime as dt, json, os, collections as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "opendata")
def ld(i):
    p = os.path.join(D, f"{i}.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
today = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)).date().isoformat()
out, src = {"updated": today}, {}

# 1. Хар жагсаалт — эрх хасалт одоо хүчинтэй (дуусах огноо ≥ өнөөдөр)
b = ld(168)
if b:
    act = [r for r in b["rows"] if (r.get("Дуусах огноо") or "") >= today]
    act.sort(key=lambda r: r.get("Дуусах огноо") or "", reverse=True)
    out["black"] = {"total": b["n"], "active": [[r.get("Байгууллагын нэр", "").strip(), (r.get("Шалтгаан") or "").strip(),
                    r.get("Эхлэх огноо"), r.get("Дуусах огноо")] for r in act]}
    src["black"] = b

# 2. Тендер — жилээр тоо, төсөв; хамгийн сүүлийн жилийн төлөв, том 15 тендер
t = ld(193)
if t:
    byy = C.defaultdict(lambda: [0, 0.0])
    for r in t["rows"]:
        y = r.get("Жил"); byy[y][0] += 1; byy[y][1] += float(r.get("Нийт төсөв") or 0)
    years = sorted(y for y in byy if y)
    ly = years[-1]
    rows = [r for r in t["rows"] if r.get("Жил") == ly]
    st = C.Counter((r.get("Төлөв") or "?").strip() for r in rows)
    big = sorted(rows, key=lambda r: -float(r.get("Нийт төсөв") or 0))[:15]
    kinds = C.Counter((r.get("Тендерийн төрлийн нэр") or "?").strip() for r in rows)
    out["tender"] = {"years": [[y, byy[y][0], round(byy[y][1])] for y in years], "last": ly,
                     "status": st.most_common(), "kinds": kinds.most_common(),
                     "big": [[r.get("Тендерийн нэр", "").strip(), float(r.get("Нийт төсөв") or 0), (r.get("Төлөв") or "").strip(), r.get("Тендерийн дугаар")] for r in big]}
    src["tender"] = t

# 3. УИХ-ын ирц — гишүүн бүр: ирсэн, томилолт, эмнэлэг, чөлөө, шалтгаан бүртгэгдээгүй
a = ld(226)
if a:
    sess = sorted({(r.get("Чуулганы огноо") or "")[:10] for r in a["rows"]})
    m = C.defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in a["rows"]:
        k = (r.get("Гишүүдийн нэр") or "").strip(); tx = (r.get("Тайлбар") or "").lower()
        if r.get("Ирсэн цаг"): m[k][0] += 1
        elif "томилолт" in tx: m[k][1] += 1
        elif "эмнэл" in tx or "өвч" in tx: m[k][2] += 1
        elif "чөлөө" in tx: m[k][3] += 1
        else: m[k][4] += 1
    out["attend"] = {"sessions": len(sess), "from": sess[0] if sess else "", "to": sess[-1] if sess else "",
                     "members": sorted([[k, *v] for k, v in m.items()], key=lambda x: (-x[5], x[1]))}
    src["attend"] = a

# 4. ТОП-100 компани — хамгийн сүүлийн он
p = ld(245)
if p:
    ly = max(r.get("Он") or 0 for r in p["rows"])
    rows = sorted([r for r in p["rows"] if r.get("Он") == ly], key=lambda r: r.get("Ерөнхий эрэмбэ") or 999)
    out["top100"] = {"year": ly, "rows": [[r.get("Ерөнхий эрэмбэ"), r.get("Компаний нэр", "").strip(), (r.get("Салбар") or "").strip(),
                     r.get("Борлуулалтын орлогын эрэмбэ"), r.get("Ашгийн хэмжээний эрэмбэ"), r.get("Татварын орлогын эрэмбэ")] for r in rows]}
    src["top100"] = p

# 5. Цалин — сүүлийн улирал, салбараар
w = ld(246)
if w:
    q = max(r.get("Улирал") or "" for r in w["rows"])
    rows = [(r.get("Салбар") or "").strip() for r in w["rows"]]
    cur = {(r.get("Салбар") or "").strip(): r.get("Утга") for r in w["rows"] if r.get("Улирал") == q and r.get("Утга") is not None}
    nat = cur.pop("Улсын дундаж", None)
    out["wage"] = {"q": q, "national": nat, "sectors": sorted(cur.items(), key=lambda x: -x[1]),
                   "series": [[r["Улирал"], r["Утга"]] for r in w["rows"] if (r.get("Салбар") or "").strip() == "Улсын дундаж" and r.get("Утга") is not None]}
    out["wage"]["def"] = "сарын дундаж нэрлэсэн цалин, мянган ₮ (ҮСХ, opendata.mn)"   # тодорхойлолт: аль цалин, ямар нэгж, эх сурвалж
    out["wage"]["note"] = "opendata.mn-ийн хүснэгт хоцорч шинэчлэгддэг; ҮСХ (1212.mn)-ны сүүлийн улирал, засварласан утгаас ялгаатай байж болно"   # яагаад analysis.json-ийн цалингаас зөрөхийг тайлбарлана
    src["wage"] = w

# 5б. Макро үзүүлэлт (ЭЗБӨЧСТ) — үзүүлэлт бүрийн сүүлийн 2 утга
mc = ld(238)
if mc:
    g = C.defaultdict(list)
    for r in mc["rows"]:
        if r.get("Огноо") and r.get("Утга") is not None:
            g[(r.get("Макро эдийн засгийн үзүүлэлт") or "").strip()].append((r["Огноо"], r["Утга"], r.get("Хэмжих нэгж") or ""))
    out["macro"] = {k: sorted(v)[-2:] for k, v in g.items()}
    src["macro"] = mc

# 6. Ашигт малтмал: зөвшөөрөл, олборлогч, татан буугдсан — тоо л
for key, i in (("mining_orgs", 248), ("licenses", 249), ("liquidated", 265)):
    x = ld(i)
    if x: out[key] = {"n": x["n"]}; src[key] = x

out["src"] = {k: {"id": v["id"], "name": v["name"], "org": v["source"], "license": v["license"], "updated": v["updated"],
                  "url": f"https://opendata.mn/database/0/{v['id']}"} for k, v in src.items()}
json.dump(out, open(os.path.join(ROOT, "data", "opendata_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("OK", {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in out.items()})
