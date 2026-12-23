"""Шилэн данс: компани бүрийн хүлээн авсан төлбөрийн задаргаа (хэн, хэзээ, хэдийг, юунд).
Эх: хаалттай архивын zip-үүд (маягт 1116 — 5 сая₮-өөс дээш гүйлгээ, харилцагчийн регистртэй).
Зөвхөн хуулийн этгээд (7 оронтой регистр) — иргэний нэр, регистрийг огт гаргахгүй.
Гаралт: data/co/<регистрийн сүүлийн 2 орон>.json  (сайт хэрэгтэй хэсгээ л дуудна)
Хэрэглээ: python scripts/co_detail.py /зам/zip-тэй/хавтас [...]
"""
import csv, datetime as dt, glob, io, json, os, re, sys, zipfile, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # репоны үндэс
OUT = os.path.join(ROOT, "data", "co")                                 # гаралтын хавтас
REG7 = re.compile(r"^\d{7}$")                                          # хуулийн этгээдийн регистр = 7 орон
DAY = re.compile(r"^20[12]\d-[01]\d-[0-3]\d$")                          # зөв огноо (2010–2029)
PRD = re.compile(r"(?<![А-ЯӨҮЁA-Z])[А-ЯӨҮЁ]{2}\s?\d{8}(?!\d)")          # иргэний РД (2 үсэг + 8 орон) — утгаас нууна; ард нь кирилл үсэг залгасан ч барина
PNM = re.compile(r"(?<![А-ЯӨҮЁа-яөүё])([А-ЯӨҮЁ])\.\s?[А-ЯӨҮЁ][А-ЯӨҮЁа-яөүё]{2,}")   # «Б.Нэр» хэлбэрийн хувь хүний нэр — утгаас нууна
TODAY = dt.date.today().isoformat()                                    # өнөөдөр (ирээдүйн огноог шүүнэ)
KEEP = 300                                                             # компани тутамд хадгалах сүүлийн гүйлгээ

def num(x):
    """Мөнгөн дүнг тоо болгоно (таслал, зай хасна)."""
    try: return float(str(x).replace(",", "").replace(" ", ""))
    except ValueError: return 0.0

def rows(paths):
    """Бүх zip доторх маягт 1116-ийн CSV мөрүүдийг толь хэлбэрээр гаргана."""
    for z in paths:
        try: zf = zipfile.ZipFile(z)
        except zipfile.BadZipFile: continue                              # хоосон/эвдэрсэн zip-ийг алгасна
        for n in zf.namelist():
            if "/1116" not in "/" + n and "1116/" not in n: continue     # зөвхөн гүйлгээний маягт
            with zf.open(n) as f:
                yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))

def main(dirs):
    paths = sorted(p for d in dirs for p in glob.glob(os.path.join(d, "*.zip")))   # бүх архивын zip
    D, seen = collections.defaultdict(list), set()                       # регистр → гүйлгээнүүд; давхардал шүүх
    for r in rows(paths):
        reg = (r.get("Регистрийн дугаар") or "").strip()                 # хүлээн авагчийн регистр
        if not REG7.match(reg): continue                                 # иргэн, хоосон бол алгасна
        amt = num(r.get("Дүн"))                                          # гүйлгээний дүн
        if amt <= 0: continue                                            # буцаалт, тэгийг алгасна
        day = (r.get("Өдөр цаг") or r.get("Огноо") or "").strip()[:10]  # огноо (YYYY-MM-DD)
        if not DAY.match(day) or day > TODAY: continue                   # эвдэрсэн, ирээдүйн огноотой мөрийг алгасна
        payer = (r.get("name") or "").strip()                            # төлсөн төрийн байгууллага
        what = re.sub(r"\s+", " ", (r.get("Гүйлгээний утга") or "")).strip()[:110]            # гүйлгээний утга (богиносгоно)
        what = PNM.sub(r"\1.***", PRD.sub("[РД]", what))                 # иргэний РД, нэрийг гүйлгээний утгаас нууна (хувийн мэдээлэл)
        key = (reg, day, r.get("registerNo"), amt, what)                 # ижил гүйлгээ олон zip-д давтагдана
        if key in seen: continue
        seen.add(key)
        D[reg].append([day, payer, round(amt), what])                    # [огноо, төлөгч, дүн, утга]
    os.makedirs(OUT, exist_ok=True)
    shards = collections.defaultdict(lambda: {"p": [], "c": {}})        # 100 хэсэг (регистрийн сүүлийн 2 орон)
    pidx = collections.defaultdict(dict)                                 # хэсэг тус бүрийн төлөгчийн нэрийн дугаар
    for reg, tx in D.items():
        tx.sort(key=lambda t: t[0], reverse=True)                        # шинэ нь эхэндээ
        sh, pi = shards[reg[-2:]], pidx[reg[-2:]]
        tot = collections.defaultdict(lambda: [0, 0])                    # он бүрийн нийт [дүн, тоо]
        for t in tx: tot[t[0][:4]][0] += t[2]; tot[t[0][:4]][1] += 1
        def ix(name):                                                    # төлөгчийн нэрийг нэг удаа хадгалж дугаараар заана
            if name not in pi: pi[name] = len(sh["p"]); sh["p"].append(name)
            return pi[name]
        sh["c"][reg] = {"y": {k: v for k, v in sorted(tot.items())},      # онуудын нийлбэр (бүх гүйлгээгээр)
                        "t": [[t[0], ix(t[1]), t[2], t[3]] for t in tx[:KEEP]],   # сүүлийн KEEP гүйлгээ
                        "n": len(tx)}                                    # нийт гүйлгээний тоо
    for f in glob.glob(os.path.join(OUT, "*.json")): os.remove(f)       # хуучин хэсгүүдийг цэвэрлэнэ
    for k, v in shards.items():
        json.dump(v, open(os.path.join(OUT, f"{k}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    years = sorted({t[0][:4] for tx in D.values() for t in tx if t[0]})   # хамрах онууд
    meta = {"n_orgs": len(D), "n_tx": sum(map(len, D.values())), "years": years,
            "src": "Шилэн данс (shilendans.gov.mn), маягт 1116 — 5 сая₮-өөс дээш гүйлгээ"}
    json.dump(meta, open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("OK", meta)

if __name__ == "__main__":
    main(sys.argv[1:] or ["archive_in"])
