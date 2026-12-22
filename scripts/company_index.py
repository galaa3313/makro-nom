# Компанийн нэгдсэн хайлтын индекс — бүх албан эх сурвалжийг нэг файлд нэгтгэнэ
# Гаралт: data/companies_index.json  (сайт хайлт хийхэд л татна)
import json, re, os, datetime as dt

D = "data"                                                     # өгөгдлийн хавтас

def load(p):                                                   # файл байвал уншина, үгүй бол None
    try:
        return json.load(open(os.path.join(D, p), encoding="utf-8"))
    except Exception:
        return None

SUF = r"\b(ххк|хк|төүг|түг|ххк\.|llc|ltd|ксх|ббсб|ннан|өххк|охк|төхк|нүтбб|ттх|сан|холбоо)\b"
def key(name):                                                 # нэрийг тааруулах түлхүүр: жижиг үсэг, хэлбэрийн үг, тэмдэгтгүй
    s = str(name or "").lower().replace("ё", "е")
    s = re.sub(r"[\"'«»“”„()\.,\-]", " ", s)
    s = re.sub(SUF, " ", s)
    return re.sub(r"\s+", "", s)

IDX = {}                                                       # түлхүүр → бичлэг
def rec(name, reg=None):                                       # бичлэг олох эсвэл шинээр үүсгэх
    k = key(name)
    if not k: return None
    r = IDX.get(k)
    if not r:
        r = IDX[k] = {"n": str(name).strip(), "r": None}
    if reg and not r["r"]: r["r"] = str(reg)
    return r

# 1) Шилэн данс — улсаас төлбөр авсан нийлүүлэгч [нэр, регистр, дүн, тоо]
S = load("shilen_suppliers.json")
if S:
    for nm, reg, amt, cnt in S["rows"]:
        r = rec(nm, reg)
        if r: r["s"] = [amt, cnt]

# 2) ТОП-100 (opendata 245) — он бүрийн ерөнхий эрэмбэ
T = load("opendata/245.json")
if T:
    for x in T["rows"]:
        r = rec(x.get("Компаний нэр"))
        if not r: continue
        t = r.setdefault("t", {})
        t[str(x.get("Он"))] = x.get("Ерөнхий эрэмбэ")
        r["sec"] = x.get("Салбар")

# 3) Тендерийн хар жагсаалт (opendata 168) — хамгийн сүүлийн хориг
today = dt.date.today().isoformat()
B = load("opendata/168.json")
if B:
    for x in B["rows"]:
        r = rec(x.get("Байгууллагын нэр"))
        if not r: continue
        end = str(x.get("Дуусах огноо") or "")[:10]
        if not r.get("b") or end > r["b"][1]:
            r["b"] = [str(x.get("Эхлэх огноо") or "")[:10], end, x.get("Шалтгаан") or "", end >= today]

# 4) Ашигт малтмал олборлогч (opendata 248, EITI) — аймаг/хот
M = load("opendata/248.json")
if M:
    for x in M["rows"]:
        r = rec(x.get("Байгууллагын нэр"), x.get("Байгууллагын регистерийн дугаар"))
        if r: r["m"] = x.get("Аймаг, хот") or ""

# Тэмдэглэл: opendata 265 (татан буугдсан) файлд «нэр» баганад шийдвэрийн үндэслэл орсон тул нэрээр тааруулахгүй

rows = sorted(IDX.values(), key=lambda r: -(r.get("s") or [0])[0])   # их төлбөр авсан нь эхэнд
out = {
    "updated": today, "n": len(rows),
    "src": {"s": "Шилэн данс (shilendans.gov.mn)", "t": "ТОП-100 (opendata.mn 245)", "b": "Хар жагсаалт — ТХААГ (opendata.mn 168)",
            "m": "Ашигт малтмал олборлогч — EITI Монгол (opendata.mn 248)"},
    "rows": rows,
}
json.dump(out, open(os.path.join(D, "companies_index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("компанийн индекс:", len(rows), "байгууллага")
