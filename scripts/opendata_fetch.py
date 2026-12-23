"""opendata.mn (Засгийн газрын нээлттэй өгөгдлийн сан) — сонгосон багцуудыг албан API-аар татна.
API: https://opendata.mn/apiv1/file/<id>?fileType=json&section=<n>  (section = хэсэг, 1-ээс эхэлнэ)
Гаралт: data/opendata/<id>.json  {"id","name","source","license","updated","n","rows":[...]}
Эх сурвалж бүрийн лиценз (CC BY, CC BY-NC-ND гэх мэт)-ийг хадгалж, сайтад дурдана.
"""
import datetime as dt, json, os, sys, time, requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "opendata"); os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)", "Accept": "application/json"}

# (id, нэр, эх байгууллага, лиценз, хамгийн их хэсэг)
SETS = [
    (168, "Тендерт оролцох эрхээ хасуулсан байгууллагууд (хар жагсаалт)", "ТХААГ", "CC BY-NC-ND", 5),
    (193, "Тендер шалгаруулалтын өгөгдөл", "ТХААГ", "CC BY-NC-ND", 60),
    (226, "УИХ-ын нэгдсэн хуралдааны өдрийн ирц", "УИХ-ын Тамгын газар", "CC BY-NC-ND", 20),
    (238, "Макро эдийн засгийн гол үзүүлэлтүүд", "ЭЗБӨЧСТ", "CC BY-SA", 5),
    (246, "Салбарын сарын дундаж цалин", "ҮСХ", "CC0", 5),
    (247, "Салбарын сарын бодит цалин", "ҮСХ", "CC0", 5),
    (245, "ТОП-100 аж ахуйн нэгж, он оноор", "Software Consulting Service", "CC BY", 5),
    (248, "Ашигт малтмал олборлогч байгууллагууд", "EITI Монгол", "CC0", 5),
    (249, "Хайгуул, ашиглалтын тусгай зөвшөөрөл", "EITI Монгол", "CC0", 5),
    (250, "Ашигт малтмалын байгууллагын эцсийн өмчлөгч", "EITI Монгол", "CC0", 5),
    (265, "Татан буугдсан байгууллагууд", "Улсын бүртгэлийн ерөнхий газар", "CC BY", 30),
]

def section(i, n):
    """Нэг хэсэг; алдаа, хоосон бол None/[]."""
    for t in range(3):
        try:
            r = requests.get(f"https://opendata.mn/apiv1/file/{i}", params={"fileType": "json", "section": n}, headers=H, timeout=180)
        except requests.RequestException:
            time.sleep(5 * (t + 1)); continue
        if r.status_code in (403, 429): sys.exit(f"opendata.mn {r.status_code} — зогсов")
        if r.status_code == 404: return []
        if r.ok:
            try: d = r.json()
            except ValueError: return []
            return d if isinstance(d, list) else (d.get("data") or d.get("rows") or [])
        time.sleep(5 * (t + 1))
    return None

today = (dt.datetime.utcnow() + dt.timedelta(hours=8)).date().isoformat()
for i, name, src, lic, mx in SETS:
    rows, first = [], None
    for n in range(1, mx + 1):
        part = section(i, n)
        if not part: break
        key = json.dumps(part[0], ensure_ascii=False, sort_keys=True)
        if key == first: break                 # хэсэг давтагдвал (section-ыг тоохгүй API) зогсоно
        first = first or key
        rows += part; time.sleep(1)
    if not rows:
        print("алгасав", i, name); continue
    # Хувийн мэдээллийн хууль 4.1.12: үндэс, угсаа нь эмзэг мэдээлэл тул нийтэд гаргахгүй хасна
    rows = [{k: v for k, v in r.items() if k != "Үндэс, угсаа"} if isinstance(r, dict) else r for r in rows]
    json.dump({"id": i, "name": name, "source": src, "license": lic, "updated": today, "n": len(rows),
               "url": f"https://opendata.mn/apiv1/file/{i}?fileType=json&section=1", "rows": rows},
              open(os.path.join(OUT, f"{i}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("OK", i, name, len(rows))
