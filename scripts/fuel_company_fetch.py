"""
Шатахууны зах зээлийн жишиг үнэ — Шунхлай ХХК-ийн ШТС-уудын үнийн жагсаалтаас (https://www.shunkhlai.mn/prices).
ҮСХ АИ-95, АИ-98, Евро дизелийн үнэ гаргадаггүй тул Шунхлайн УБ-ын ШТС-уудын үнийг «зах зээлийн жишиг» гэж авна (Galaa, 2026-12-23).
Гаралт:
  data/fuel_shunkhlai.csv  — өдөр бүрийн түүх (огноо, бүтээгдэхүүн, УБ-ын түгээмэл үнэ, медиан, доод, дээд, ШТС-ын тоо, хөдөө)
  data/fuel_market.json    — сайтад харуулах товч (сүүлийн үнэ + түүх)
Ажиллуулах: python scripts/fuel_company_fetch.py            # өнөөдрийн үнэ
            python scripts/fuel_company_fetch.py --wayback  # Internet Archive-ын хуучин хуулбараас түүх нөхөх (нэг удаа)
Хуучин мөрийг устгахгүй; ижил огноо, эх сурвалжтай мөрийг л шинэчилнэ.
"""
import csv, datetime as dt, html, json, os, re, statistics, sys, time
from collections import Counter
from html.parser import HTMLParser
import requests                                                    # вэб хуудас татах

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репогийн үндэс
URL = "https://www.shunkhlai.mn/prices"                              # Шунхлайн үнийн хуудас
CSV_P = os.path.join(ROOT, "data", "fuel_shunkhlai.csv")             # түүхийн файл
JSON_P = os.path.join(ROOT, "data", "fuel_market.json")              # сайтын товч
HEAD = {"User-Agent": "makro-nom/1.0 (+https://galaa3313.github.io/makro-nom/)"}   # өөрийгөө нээлттэй танилцуулна
PRODUCTS = {"А-80": "А-80", "АИ-92": "АИ-92", "Евро-5-92": "Евро-5 АИ-92", "АИ-95": "АИ-95",   # баганын нэр → сайтын нэр
            "АИ-98": "АИ-98", "ДТ": "Дизель (ДТ)", "Евро-ДТ": "Евро дизель", "ДТ /хурд/": "Дизель (хурд)"}
FIELDS = ["date", "product", "ub_mode", "ub_median", "ub_min", "ub_max", "ub_n", "rural_median", "rural_n", "src"]   # CSV баганууд


class Tab(HTMLParser):
    """HTML доторх <table>-ийн мөр, нүднүүдийг цуглуулна (нэмэлт сан шаардахгүй)."""
    def __init__(self):
        super().__init__(); self.rows, self.row, self.cell = [], None, None   # мөрүүд, одоогийн мөр, одоогийн нүд
    def handle_starttag(self, tag, a):
        if tag == "tr": self.row = []                                # шинэ мөр
        elif tag in ("td", "th") and self.row is not None: self.cell = []   # шинэ нүд
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None   # нүдийг хаана
        elif tag == "tr" and self.row is not None:
            if any(self.row): self.rows.append(self.row)             # хоосон (тусгаарлагч) мөрийг алгасна
            self.row = None
    def handle_data(self, d):
        if self.cell is not None: self.cell.append(d)                # нүдний текст


def parse(page):
    """Хуудаснаас ШТС бүрийн үнийг уншина → [{name, ub, prices{багана: үнэ}}]."""
    t = Tab(); t.feed(page)                                          # хүснэгт задлах
    hdr = next((r for r in t.rows if "ШТС" in r and "АИ-92" in r), None)   # толгой мөр
    if not hdr:
        raise ValueError("үнийн хүснэгтийн толгой олдсонгүй (хуудасны бүтэц өөрчлөгдсөн байж магадгүй)")
    ix = {h: i for i, h in enumerate(hdr)}                           # баганын байрлал
    out = []
    for r in t.rows:
        if r is hdr or len(r) < len(hdr) or not r[0].strip().isdigit():   # зөвхөн дугаартай өгөгдлийн мөр
            continue
        pr = {}
        for col in PRODUCTS:
            if col in ix:
                v = re.sub(r"[^\d]", "", r[ix[col]])                  # «2,840₮» → 2840
                if v and 500 <= int(v) <= 50000: pr[col] = int(v)     # утгын хүрээг шалгана (буруу нүд орохоос сэргийлэх)
        addr = r[ix["БАЙРШИЛ"]] if "БАЙРШИЛ" in ix else ""           # хаяг
        out.append({"name": r[ix["ШТС"]], "ub": addr.startswith("УБ хот"), "prices": pr})   # УБ эсэхийг хаягийн эхлэлээр
    if len(out) < 10:
        raise ValueError(f"хэт цөөн ШТС ({len(out)}) — бүтэц өөрчлөгдсөн байж магадгүй")
    return out


def summarize(stations, date, src):
    """Бүтээгдэхүүн бүрээр УБ-ын түгээмэл (mode), медиан, доод/дээд, хөдөөгийн медиан."""
    rows = []
    for col in PRODUCTS:
        ub = [s["prices"][col] for s in stations if s["ub"] and col in s["prices"]]       # УБ-ын үнэ
        ru = [s["prices"][col] for s in stations if not s["ub"] and col in s["prices"]]   # хөдөөгийн үнэ
        if not ub:
            continue                                                 # УБ-д зарагддаггүй бол алгасна
        rows.append({"date": date, "product": col, "ub_mode": Counter(ub).most_common(1)[0][0],   # хамгийн олон ШТС-д мөрдөж буй үнэ
                     "ub_median": statistics.median(ub), "ub_min": min(ub), "ub_max": max(ub), "ub_n": len(ub),
                     "rural_median": statistics.median(ru) if ru else "", "rural_n": len(ru), "src": src})
    return rows


def load():
    """Хуучин түүхийг уншина."""
    if not os.path.exists(CSV_P):
        return []
    return list(csv.DictReader(open(CSV_P, encoding="utf-8")))


def save(old, new):
    """Шинэ мөрийг нэмнэ: ижил (огноо, бүтээгдэхүүн) бол шинэчилнэ, бусдыг хэвээр үлдээнэ."""
    keys = {(r["date"], r["product"]) for r in new}                  # шинэ мөрийн түлхүүр
    rows = [r for r in old if (r["date"], r["product"]) not in keys] + new   # хуучныг устгахгүй
    rows.sort(key=lambda r: (r["date"], r["product"]))               # огноогоор эрэмбэлнэ
    with open(CSV_P, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    return rows


def write_json(rows):
    """Сайтад зориулсан товч JSON: сүүлийн өдрийн үнэ + бүтээгдэхүүн бүрийн түүх (өдөр тутмын түгээмэл үнэ)."""
    if not rows:
        return
    last = max(r["date"] for r in rows)                              # сүүлийн огноо
    hist = {}
    for r in rows:
        hist.setdefault(r["product"], []).append([r["date"], float(r["ub_mode"])])   # түүх: [огноо, үнэ]
    num = lambda v, f=float: f(v) if v not in ("", None) else None   # хоосон нүдийг None болгоно (гараар оруулсан мөрөнд байж болно)
    now = {r["product"]: {"name": PRODUCTS.get(r["product"], r["product"]), "mode": float(r["ub_mode"]),
                          "min": num(r["ub_min"]), "max": num(r["ub_max"]), "n": num(r["ub_n"], int),   # хүрээ, ШТС-ын тоо (байвал)
                          "rural": float(r["rural_median"]) if r["rural_median"] not in ("", None) else None}
           for r in rows if r["date"] == last}                       # сүүлийн өдрийн үнэ
    first = min(r["date"] for r in rows)                             # түүхийн эхлэл
    json.dump({"source": "Шунхлай ХХК — ШТС-уудад мөрдөгдөж буй үнийн жагсаалт", "url": URL,
               "note": "ҮСХ АИ-95, АИ-98, Евро дизелийн үнэ гаргадаггүй тул Шунхлайн Улаанбаатарын ШТС-уудын хамгийн түгээмэл үнийг зах зээлийн жишиг болгов. Албан статистик биш.",
               "date": last, "since": first, "now": now, "hist": hist},
              open(JSON_P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("fuel_market.json:", last, ", ".join(f"{v['name']} {v['mode']:.0f}₮" for v in now.values()))


def today():
    """Өнөөдрийн үнийг татна."""
    r = requests.get(URL, headers=HEAD, timeout=40)                  # нэг л хүсэлт
    r.raise_for_status()
    st = parse(r.text)                                               # ШТС-уудын үнэ
    d = (dt.datetime.utcnow() + dt.timedelta(hours=8)).strftime("%Y-%m-%d")   # УБ-ын огноо
    return summarize(st, d, "shunkhlai.mn")


def wayback():
    """Internet Archive-д хадгалагдсан хуучин хуулбаруудаас сард нэг цэг авч түүх нөхнө."""
    cdx = "https://web.archive.org/cdx/search/cdx"                    # хуулбарын жагсаалтын API
    q = {"url": "shunkhlai.mn/prices", "output": "json", "fl": "timestamp,original,statuscode", "filter": "statuscode:200", "collapse": "timestamp:6"}   # сард нэг
    lst = requests.get(cdx, params=q, headers=HEAD, timeout=60).json()[1:]   # эхний мөр нь толгой
    print("Wayback хуулбар:", len(lst))
    out = []
    for ts, orig, _ in lst:
        try:
            p = requests.get(f"https://web.archive.org/web/{ts}id_/{orig}", headers=HEAD, timeout=60)   # анхны HTML (архивын нэмэлтгүй)
            st = parse(p.text)                                       # тухайн үеийн хүснэгт
            out += summarize(st, f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}", "web.archive.org/" + ts)   # огноо = хуулбарын огноо
        except Exception as e:
            print("  ✗", ts, e, file=sys.stderr)                     # бүтэц өөр бол алгасна
        time.sleep(2)                                                # архивыг ачаалахгүйн тулд завсарлана
    return out


if __name__ == "__main__":
    old = load()                                                     # хуучин түүх
    new = []
    if "--wayback" in sys.argv:
        new += wayback()                                             # түүх нөхөх
    try:
        new += today()                                               # өнөөдрийн үнэ
    except Exception as e:
        print("✗ Шунхлай:", e, file=sys.stderr)                      # алдаа гарвал хуучин өгөгдлийг хэвээр үлдээнэ
    rows = save(old, new) if new else old
    write_json(rows)
