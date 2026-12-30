"""Тендерийн сүүлийн мэдээлэл — Шилэн дансны нээлттэй өгөгдөл, 1831-р маягт («тендерийн ерөнхий мэдээлэл»).

Яагаад энэ эх сурвалж вэ:
  tender.gov.mn нь Cloudflare-ээр хамгаалагдсан тул автоматаар уншихгүй (тойрохгүй).
  Төсвийн байгууллага бүр тендерийн үр дүнгээ Шилэн дансанд 1831-р маягтаар сар бүр тайлагнадаг.
  Порталын өөрийн нүүр хуудас яг энэ хүсэлтийг илгээдэг (openData1). Арга барилыг
  нээлттэй кодын (MIT) аргачлалаас суралцав.

Баганууд: A код · B нэр · C төсөвт өртөг · D гэрээний дүн · E арга · F үнэлгээний үндэслэл ·
          G шалгарсан · H татгалзсан оролцогч · I татгалзсан шалтгаан · J огноо

Нууцлал: хасагдсан компани (H), шалтгаан доторх хүний нэр, улсын дугаарыг ХАДГАЛАХГҮЙ.
Зөвхөн шалтгааны ангилал, тоо, нэргүйжүүлсэн жишээг гаргана.
"""
import collections
import datetime as dt
import json
import os
import re
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "tenders_latest.json")
URL = "https://back.shilendans.gov.mn/proxy/gap-report-service/reportFormDatas/openData1"
H = {"User-Agent": "makro-nom open-data (+https://galaa3313.github.io/makro-nom/)", "Origin": "https://shilendans.gov.mn",
     "Referer": "https://shilendans.gov.mn/", "Accept": "application/json", "Content-Type": "application/json",
     "address": "127.0.0.1"}                                       # address толгой заавал (байхгүй бол 400)
COLS = [5960, 5962, 5964, 5966, 5968, 5970, 5972, 5974, 5976, 5978]  # A…J баганын id
GROUPS = [6, 117]                                                  # 6 = ТЕЗ (яам, аймаг), 117 = төсвийн байгууллага
PAUSE = 8                                                          # хүсэлт хооронд 8 сек (эелдэг)

# --- Ангилал ---------------------------------------------------------------
# Тендерийн код: «ОРАХААГ/2026 02 01 079» = он + сар + төрлийн код (01 ажил, 02 бараа, 03 зөвлөх, 04 бусад үйлчилгээ) + дугаар.
TYPE_CODE = {"01": "works", "02": "goods", "03": "consult", "04": "service"}
KW = [  # кодоор тодорхойлогдохгүй бол нэрээр нь таана
    ("consult", r"зөвлөх|хяналт|зураг төсөл|судалгаа|ТЭЗҮ|аудит|үнэлгээ хийх|магадлал"),
    ("works", r"барилга|засвар|угсралт|зам |замын|шугам|дулаалга|ажил$|ажил\b|шинэчл|сүлжээ|байгууламж"),
    ("service", r"үйлчилгээ|харуул|цэвэрлэгээ|даатгал|тээвэр|түрээс|сургалт|арчлалт"),
    ("goods", r"хоол|хүнс|бэлдмэл|шатахуун|нийлүүл|тоног|төхөөрөмж|бараа|эм |эмнэлгийн хэрэгсэл|тавилга|машин|өвс|тэжээл|шатахуун|хувцас|материал|компьютер"),
]
def kind_of(code, name):
    m = re.search(r"/(20\d{2})(0[1-9]|1[0-2])(0[1-4])\d{2,}", code or "")   # он + сар + төрөл + дугаар
    if m:
        return TYPE_CODE[m.group(3)]
    for k, rx in KW:
        if re.search(rx, name or "", re.I):
            return k
    return "goods"

REASONS = [  # татгалзсан шалтгааны ангилал (дараалал чухал: эхэнд таарсан нь)
    ("_skip", r"^\W*$|^https?://|^(байхгүй|үнэ|-+)\.?$|шууд худалдан авалт хийсэн|өөрчлөх хүсэлт"),       # мэдээлэлгүй — харуулахгүй
    ("Тендер амжилтгүй (оролцогчгүй, хэмнэлт, цуцалсан)", r"оролцогч\w* (байхгүй|бхгүй|ирээгүй|ороогүй)|санал (ирээгүй|ирүүлсэн оролцогч байхгүй|орж ирээгүй)|оролцогчгүй|нэг оролцогч|хэмнэлт|цуцал|амжилтгүй болсон|нийлүүлэхгүй"),
    ("Үнээр хожигдсон (2+ байр, үнэ өндөр)", r"эрэмбэ|эрэмбл|үн[эи]\w* (санал )?өндөр|өртөг өндөр|хамгийн сайн\w* (тендерээр )?шалгараагүй|27\.5|харьцуулах үнэ"),
    ("Санхүү, эргэлт, банк", r"санхүүгийн тайлан|санхүүгийн чадамж|борлуулалт|эргэлт|банкны|зээл|аудит|алдагдал|борлуулалтын орлого|эргэлтийн хөрөнгө"),   # R43-6: «НДШ»-ээс өмнө шалгана; алдагдал, борлуулалтын орлого, эргэлтийн хөрөнгө нэмэв
    ("НДШ / ажилтны туршлага", r"нийгмийн даатгал|НДШ|даатгуулагч|ажилласан байх|жил ажилласан|туршлагатай байх"),
    ("Ажилтны мэргэжил, гэрчилгээ, хүний нөөц", r"мэргэжилтэй|мэргэшсэн|гэрчилгээ|зэрэг|диплом|ажилтнаар санал болгосон|инженерээр санал|хүний нөөц"),
    ("Татвар, НДШ-ийн өр төлбөр", r"өр төлбөр|НӨАТ|татвар\w* өр|хугацаа хэтэрсэн өр"),
    ("Техник, машин механизм", r"экскаватор|машин|улсын үзлэг|оншилгоо|механизм|өмчлөл|түрээсийн гэрээ"),
    ("Ижил төстэй гэрээ, туршлага", r"ижил төстэй|гэрээний дүн|гүйцэтгэсэн гэрээ|захиалагчийн тодорхойлолт|туршлаг"),
    ("Тендерийн баталгаа", r"баталгаа"),
    ("Тусгай зөвшөөрөл", r"тусгай зөвшөөрөл|лиценз"),
    ("Техникийн нийцэл", r"техникийн тодорхойлолт|нийцээгүй|нийцэхгүй|шаардсан|хэмжээ|загвар|үзүүлэлт|чанар"),
    ("Албан мэдэгдэл, маягт дутуу", r"албан мэдэгдэл|маягт|ирүүлээгүй|баталгаажуулж|хавсаргаагүй"),
    ("Гомдол, дахин үнэлгээ", r"гомдол"),
    ("Иж бүрдэл, шаардлага хангаагүй (тодорхойгүй)", r"иж бүрд|шаардлага хангаагүй|шаардлага хангахгүй|28\.1\.3|28,1,3"),
]
def reason_of(text):
    for name, rx in REASONS:
        if re.search(rx, text, re.I):
            return name
    return "Бусад"

REASON_RULE = "v2_fin_first"                                       # R43-6: ангиллын дүрмийн хувилбар («Санхүү» «НДШ»-ээс өмнө, жишээ = түлхүүр үгтэй өгүүлбэр)
REASON_RX = dict(REASONS)                                          # R43-6: ангиллын нэр → түлхүүр үгийн regex
SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+")                         # R43-6: өгүүлбэрийн хил (цэг, анхаар, асуулт, цэгтэй таслал + зай)

def example_of(text, cat):
    """R43-6: тухайн ангиллын түлхүүр үгийг агуулсан өгүүлбэрийг жишээ болгоно (олон шалтгаантай тайлбарын бусад хэсгийг харуулахгүй)."""
    rx = REASON_RX.get(cat)                                        # R43-6: «Бусад»-д түлхүүр үг байхгүй → бүтэн бичвэр
    if rx:                                                         # R43-6: түлхүүр үгтэй ангилал
        for sent in SENT_SPLIT.split(re.sub(r"\s+", " ", text or "").strip()):   # R43-6: өгүүлбэр бүрийг шалгана
            if re.search(rx, sent, re.I):                          # R43-6: ангиллын түлхүүр үг энэ өгүүлбэрт бий
                return anonymize(sent)                             # R43-6: зөвхөн тэр өгүүлбэр (РД/утас/дугааргүй)
    return anonymize(text)                                         # R43-6: олдоогүй бол (жнь «Бусад») бүтэн бичвэр

def cat_ok(text, cat):
    """R43-6: жишээ ангиллынхаа түлхүүр үгийг агуулж буй эсэх (site_check WARN-тэй ижил шалгуур)."""
    rx = REASON_RX.get(cat)                                        # R43-6: ангиллын regex
    return True if not rx else bool(re.search(rx, text or "", re.I))   # R43-6: «Бусад» үргэлж тохирно

def anonymize(t):
    """Galaa 2026-12-29: хасагдсан оролцогчийн (хувь хүн, компани) нэрийг Шилэн дансанд нийтэлсэн тул харуулна; зөвхөн РД, улсын дугаар, утсыг арилгана."""
    t = re.sub(r"\s+", " ", t or "").strip()                                           # илүү зайг цэгцэлнэ
    t = re.sub(r"\b[А-ЯӨҮЁ]{2}\s?\d{8}\b", "[РД]", t)                                   # регистрийн дугаар (УБ12345678) → [РД] (4-р дүрэм)
    t = re.sub(r"\b\d{4}\s?[А-ЯӨҮЁ]{2,3}\b", "[улсын дугаар]", t)                      # 3482УБ → [улсын дугаар]
    t = re.sub(r"(?<!\d)(?:\+?976[\s-]?)?[89]\d{3}[\s-]?\d{4}(?!\d)", "[утас]", t)        # утасны дугаар → [утас] (4-р дүрэм)
    return t[:220] + ("…" if len(t) > 220 else "")                                     # 220 тэмдэгтээр таслана

def num(v):
    try:
        n = round(float(str(v).replace(",", "").replace(" ", "")))
        return n if n > 0 else None
    except Exception:
        return None

EXCEL_EPOCH = dt.date(1899, 12, 30)                               # Excel-ийн серийн огнооны эхлэл (1900-ийн системийн алдааг тооцсон)

def iso_date(v):
    """J баганын огноог ISO (YYYY-MM-DD) болгоно; жинхэнэ огноо гаргах боломжгүй бол None.

    Үндсэн шалтгаан: зарим байгууллага Excel-ийн огнооны нүдэнд зөвхөн онг (жишээ нь 2025) бичдэг.
    Excel үүнийг 2025 дахь өдөр гэж үзээд 1905-07-17 болгодог, портал тэр хэвээр нь буцаана.
    Он л мэдэгдэх тул өдрийг зохиохгүй — None буцаана.
    """
    if v is None or isinstance(v, bool):                           # хоосон утга
        return None
    if isinstance(v, (int, float)) or re.fullmatch(r"\s*\d+(\.\d+)?\s*", str(v)):  # тоон утга (Excel серийн дугаар эсвэл он)
        n = float(v)                                               # тоо болгоно
        if 30000 <= n <= 80000:                                    # 1982–2118 оны бодит серийн дугаар
            return (EXCEL_EPOCH + dt.timedelta(days=int(n))).isoformat()  # серийг огноо болгоно
        return None                                                # он ганцаараа эсвэл утгагүй тоо — огноо биш
    s = str(v).strip()                                             # мөр болгоно
    m = re.match(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", s)       # 2026.05.19, 2026-05-19, 2026/5/19
    if not m:
        return None                                                # танигдахгүй хэлбэр — зохиохгүй
    try:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))  # бодит огноо эсэхийг шалгана
    except ValueError:
        return None                                                # 2026.02.30 гэх мэт буруу огноо
    if d.year < 1990:                                              # 1905-07-17 зэрэг: Excel онг өдөр гэж хөрвүүлсэн
        return None                                                # жинхэнэ өдөр мэдэгдэхгүй тул хоосон үлдээнэ
    return d.isoformat()                                           # ISO хэлбэрээр буцаана

NO_WIN = re.compile(r"ирээгүй|ороогүй|хүчингүй|цуцал|зарлаагүй|зарлагдаагүй|эхлээгүй|байхгүй|шалгараагүй|үнэлээгүй|дахин зарла|^[-–—.=\s\d]*$", re.I)  # «=», «-», тоо л бол ялагчгүй
NO_REJ = re.compile(r"^[-–—.=\s\d]*$|^байхгүй\W*$", re.I)                    # H багана хоосон утгатай (0, -, =, байхгүй) бол татгалзсан оролцогч биш
FUTURE_MAX_D = 31                                                  # үүнээс хол ирээдүйн огноо = эх өгөгдлийн алдаа (site_check 11.dates-тэй ижил)

def date_fields(v):
    """J огноог шалгана: хэт ирээдүйн огноог хадгалахгүй, эх утгыг date_note-д тэмдэглэнэ (огноо зохиохгүй)."""
    d = iso_date(v)                                                # ISO огноо эсвэл None
    lim = (dt.date.today() + dt.timedelta(days=FUTURE_MAX_D)).isoformat()  # өнөөдөр + 31 хоног
    if d and d > lim:                                              # жнь 2029-01-29 — тайлагнасан сараас хол ирээдүй
        return {"date": None, "date_note": f"эх өгөгдөлд {d} (алдаатай)"}  # огноог хоосон, тэмдэглэлтэй
    return {"date": d}                                             # хэвийн огноо

# --- R36-3: «Сүүлийн тендерүүд»-ийн тэмдэглэгээ (огноо, төсөв, удаан хүлээгдэж буй) ---------------
DATE_KIND = "form_1831_J"                                          # R36-3: огноо = 1831-р маягтын J багана («огноо» гэж л нэрлэгдсэн)
DATE_KIND_NOTE = ("📅 огноо = захиалагчийн Шилэн дансны 1831-р маягтын «огноо» (J) багана. Маягт энэ огноо нээлт, гэрээ, "   # R36-3: огноо юуг заахыг тодорхойлоогүй
                  "эсвэл тайлангийнх эсэхийг тодорхойлоогүй; зарим мөрөнд өнөөдрөөс хойших огноо бичигдсэн тул "   # R36-3: ирээдүйн огноо байдаг нь
                  "төлөвлөсөн (гэрээ/нээлтийн) огноо байж болзошгүй. Өнөөдрөөс хойших огноо = future (болоогүй).")   # R36-3: future тугийн утга
STALE_D = 60                                                       # R36-3: ялагч тайлагнагдаагүй + огноо 60 хоногоос хуучин = удаан хүлээгдэж буй
BUDGET_SUSPECT_MAX = 100_000                                       # R36-3: 100 мянган ₮-өөс бага төсөвт өртөг = нэгж (мянга/сая ₮) буруу байж болзошгүй
RECENT_N, STALE_N = 20, 12                                         # R36-3: «сүүлийн» ба «удаан хүлээгдэж буй» мөрийн дээд тоо

def ub_today():                                                    # R36-3: УБ-ын өнөөдөр
    """R36-3: Улаанбаатарын өнөөдрийн огноо (ISO)."""
    try:                                                           # R36-3: zoneinfo байвал УБ цаг
        from zoneinfo import ZoneInfo                              # R36-3: цагийн бүс
        return dt.datetime.now(ZoneInfo("Asia/Ulaanbaatar")).date().isoformat()   # R36-3: УБ-ын өнөөдөр
    except Exception:                                              # R36-3: zoneinfo алга
        return dt.date.today().isoformat()                         # R36-3: системийн өнөөдөр

def annotate_lot(x, today):                                        # R36-3: нэг мөрийг тэмдэглэх
    """R36-3: нэг тендерт budget (0/хоосон → null), future, stale, date_kind, status-ыг тэмдэглэнэ (тоо зохиохгүй)."""
    x = dict(x)                                                    # R36-3: эх dict-ийг өөрчлөхгүй
    b = x.get("budget")                                            # R36-3: төсөвт өртөг (C)
    x["budget"] = b if isinstance(b, (int, float)) and b > 0 else None   # R36-3: 0/хоосон = «тайлагнаагүй» → null (0 биш)
    x["budget_reported"] = x["budget"] is not None                 # R36-3: төсөв тайлагнасан эсэх
    if x["budget"] is not None and x["budget"] < BUDGET_SUSPECT_MAX:   # R36-3: жнь 4,180₮ — мянгаар бичсэн бололтой
        x["budget_unit_suspect"] = True                            # R36-3: дүнг өөрчлөхгүй, зөвхөн ⚠ туг
    else:                                                          # R36-3: хэвийн дүн
        x.pop("budget_unit_suspect", None)                         # R36-3: хэвийн бол туггүй
    d = x.get("date")                                              # R36-3: J огноо (ISO эсвэл None)
    x["future"] = bool(d and d > today)                            # R36-3: өнөөдрөөс хойших = болоогүй (хадгална, туглана)
    if d:                                                          # R36-3: огноотой бол
        x["date_kind"] = DATE_KIND                                 # R36-3: огноо аль баганаас ирснийг мөр бүрт
    lim = (dt.date.fromisoformat(today) - dt.timedelta(days=STALE_D)).isoformat()   # R36-3: өнөөдөр − 60 хоног
    x["stale"] = bool(not x.get("winner") and d and d < lim)       # R36-3: ялагчгүй + 60 хоногоос хуучин = удаан хүлээгдэж буй
    x["status"] = "шалгарсан" if x.get("winner") else "явагдаж буй"   # R36-3: төлөв хуучин 2 утгатай хэвээр (удаан хүлээгдэж буйг stale тугаар ялгана)
    return x                                                       # R36-3: тэмдэглэсэн мөр

def recent_list(items, today):                                     # R36-3: «сүүлийн» жагсаалт
    """R36-3: бодит огноогоор (шинээс хуучин, огноогүй нь сүүлд) эрэмбэлж, удаан хүлээгдэж буйг жагсаалтын төгсгөлд тусад нь тавина."""
    A = [annotate_lot(x, today) for x in items]                    # R36-3: бүгдийг тэмдэглэнэ
    A.sort(key=lambda x: (x.get("date") or "", x.get("budget") or 0), reverse=True)   # R36-3: огноо ↓ (тайлангийн сараар биш), дараа нь төсөв ↓
    A.sort(key=lambda x: 0 if x.get("date") else 1)                # R36-3: огноогүйг хамгийн сүүлд (тогтвортой эрэмбэ)
    fresh = [x for x in A if not x["stale"]][:RECENT_N]            # R36-3: «Сүүлийн тендерүүд» — удаан хүлээгдэж буйгүй
    stale = [x for x in A if x["stale"]][:STALE_N]                 # R36-3: тусдаа хэсэг (stale: true), шинээс хуучин
    return fresh + stale, len([x for x in A if x["stale"]])        # R36-3: хуучин бүтэц (нэг жагсаалт) + нийт удаан хүлээгдэж буйн тоо

def recent_meta(today):                                            # R36-3: дээд түвшний тайлбар
    """R36-3: tenders_latest.json-ийн дээд түвшинд нэмэх тайлбар талбарууд."""
    return {"recent_rule": "date_desc_v1", "recent_asof": today,   # R36-3: эрэмбийн дүрэм ба тэмдэглэсэн өдөр
            "date_kind": DATE_KIND, "date_kind_note": DATE_KIND_NOTE,   # R36-3: огноо юу болох
            "stale_days": STALE_D, "budget_suspect_max": BUDGET_SUSPECT_MAX}   # R36-3: босго утгууд

# --- Тендерийн анхаарах шинж (OCP red flags), захиалагчийн түвшинд ------------------------------
# E (арга) чөлөөт текст → нормчилсон ангилал. Дараалал чухал: эхэнд таарсан нь.
METHOD_RX = [
    ("direct", r"^шха\b|шууд"),                                    # ШХА, «Шууд худалдан авалт»
    ("compare", r"^ха\b|харьцуул"),                                # ХА, «Харьцуулалтын арга»
    ("open", r"^нт|нээлттэй"),                                     # НТШ, НТ, НТША, «Нээлттэй тендер шалгаруулалт…»
    ("unknown", r"^[-–—.=?\s\d]*$"),                              # «0», «?», хоосон — арга тайлагнаагүй
]
def method_norm(m):
    """Худалдан авах аргын чөлөөт бичлэгийг direct/compare/open/unknown/other болгоно."""
    t = re.sub(r"\s+", " ", (m or "")).strip().lower()            # жижиг үсэг, илүү зай хасна
    for k, rx in METHOD_RX:                                        # толь бүрээр
        if re.search(rx, t):                                       # таарвал
            return k                                               # ангиллыг буцаана
    return "other"                                                 # «Ерөнхий гэрээ», «ШГ» г.м. — бусад

def _pct(a, n):
    return round(100.0 * a / n, 1) if n else 0.0                   # хувь, 1 орны нарийвчлал

def _pct_or_null(a, n):
    return round(100.0 * a / n, 1) if n else None                  # R11-3: хуваарь 0 бол «тооцох боломжгүй» (null), 0.0% гэж харагдуулахгүй

def _win_key(w):
    return re.sub(r"[«»\"“”'`]", "", re.sub(r"\s+", " ", w or "")).strip().lower()   # ялагчийн нэрийг харьцуулахад нормчилно (гаралтад орохгүй)

# --- R43-2: 2 байгууллагын хооронд давхар тайлагнасан байж болзошгүй мөр (мөр устгахгүй, зөвхөн туг) ---------
DUP_RULE = "same_code_amount_date"                                 # R43-2: ижил код + ижил дүн (гэрээ, байхгүй бол төсөв) + ижил огноо
DUP_NOTE = ("⚠ Нэг тендерийн код, дүн, огноо яг ижил мөрийг 2 (эсвэл түүнээс олон) байгууллага тайлагнасан — "   # R43-2: тугийн утга
            "захиалагч ба худалдан авах ажиллагааны газар хоёулаа тайлагнасан давхардал байж болзошгүй (батлагдаагүй; мөрийг хасаагүй, тоонд хэвээр).")   # R43-2: дүгнэлт биш

def _dup_key(x):                                                   # R43-2: давхардлын түлхүүр
    """R43-2: (код, дүн, огноо) — код эсвэл дүн байхгүй бол None (тааруулахгүй)."""
    code = re.sub(r"\s+", "", (x.get("code") or "")).upper()       # R43-2: кодын зай хасаж, том үсгээр
    amt = x.get("contract") or x.get("budget")                     # R43-2: гэрээний дүн, байхгүй бол төсөвт өртөг
    if not code or not isinstance(amt, (int, float)) or amt <= 0:  # R43-2: код/дүнгүй мөрийг харьцуулахгүй
        return None                                                # R43-2: түлхүүргүй
    return (code, round(float(amt), 2), x.get("date") or "")       # R43-2: огноогүй бол хоосон (2 талдаа хоосон бол л таарна)

def mark_dups(rows):                                               # R43-2: мөр бүрт dup_of туг
    """R43-2: ижил (код, дүн, огноо)-той мөрийг 2+ өөр байгууллага тайлагнасан бол мөр бүрт dup_of = бусад байгууллагын нэр. Мөр устгахгүй."""
    grp = collections.defaultdict(list)                            # R43-2: түлхүүр → мөрүүд
    for x in rows:                                                 # R43-2: мөр бүр
        x.pop("dup_of", None)                                      # R43-2: хуучин тугийг цэвэрлэнэ (дахин тооцоход)
        k = _dup_key(x)                                            # R43-2: түлхүүр
        if k:                                                      # R43-2: түлхүүртэй бол
            grp[k].append(x)                                       # R43-2: бүлэглэнэ
    pairs = collections.Counter()                                  # R43-2: (байгууллага А, Б) → давхардсан кодын тоо
    for k, xs in grp.items():                                      # R43-2: бүлэг бүр
        orgs = sorted({x.get("org") or "?" for x in xs})           # R43-2: тайлагнасан өөр байгууллагууд
        if len(orgs) < 2:                                          # R43-2: нэг л байгууллага — давхардал биш
            continue                                               # R43-2: алгасна
        for x in xs:                                               # R43-2: бүлгийн мөр бүрт
            x["dup_of"] = [o for o in orgs if o != (x.get("org") or "?")]   # R43-2: бусад байгууллага (тэгш хэмтэй: хоёр талд нь)
            x["dup_rule"] = DUP_RULE                               # R43-2: аль дүрмээр
        for i, a in enumerate(orgs):                               # R43-2: байгууллагын хос бүр
            for b in orgs[i + 1:]:                                 # R43-2: давталтгүй хос
                pairs[(a, b)] += 1                                 # R43-2: давхардсан кодын тоо
    return [{"orgs": [a, b], "n_codes": n} for (a, b), n in pairs.most_common()]   # R43-2: хосын жагсаалт (их нь эхэндээ)

def mark_same_stats(orgs):                                         # R43-2: байгууллагын түвшинд ижил тоо
    """R43-2: ялагчтай/төсөвтэй тоо ба ②③④ бүгд яг ижил 2 байгууллагад same_stats_as туг (давхар тайлагнасан байж болзошгүй — шинж)."""
    sig = collections.defaultdict(list)                            # R43-2: тоон гарын үсэг → байгууллагууд
    for o in orgs:                                                 # R43-2: байгууллага бүр
        o.pop("same_stats_as", None)                               # R43-2: хуучин туг цэвэрлэнэ
        if (o.get("n_known") or 0) >= 10:                          # R43-2: цөөн мөртэйд санамсаргүй таарч болох тул 10+
            sig[(o["n_known"], o["n_priced"], o.get("eq_budget_pct"), o.get("repeat_pct"), o.get("single_min_pct"))].append(o)   # R43-2: 5 тоо
    for v in sig.values():                                         # R43-2: бүлэг бүр
        if len(v) >= 2:                                            # R43-2: 2+ байгууллага яг ижил
            for o in v:                                            # R43-2: тус бүрт
                o["same_stats_as"] = [p["org"] for p in v if p is not o]   # R43-2: ижил тоотой бусад байгууллага
    return orgs                                                    # R43-2: тэмдэглэсэн жагсаалт

def tender_flags(rows, asof, note_extra="", basis="full"):
    """1831-ийн тендер мөрүүдээс захиалагч бүрийн анхаарах шинжийн хувь (дүгнэлт биш).

    rows: dict-үүд — org, method, budget (C), contract (D), winner (G), nrej (H мөрийн тоо; байхгүй бол None).
    Гаралтад ялагч компанийн нэр ОРОХГҮЙ; компанид шошго өгөхгүй.
    """
    dup_pairs = mark_dups(rows)                                    # R43-2: давхар тайлагнасан байж болзошгүй мөрт dup_of (мөр хасахгүй)
    pair = collections.Counter((r.get("org"), _win_key(r.get("winner"))) for r in rows if r.get("winner"))  # (захиалагч, ялагч) хосын давтамж
    has_rej = all(r.get("nrej") is not None for r in rows) and bool(rows)  # H-ийн тоо бүх мөрөнд байгаа эсэх

    def flags(rs):
        n = len(rs)                                                # мөрийн тоо (①-ийн хуваарь)
        nk = sum(1 for r in rs if r.get("winner"))                 # R11-3: ялагчтай мөр (③, ④-ийн хуваарь)
        npr = sum(1 for r in rs if (r.get("budget") or 0) > 0 and (r.get("contract") or 0) > 0)   # R11-3: төсөв ба гэрээний дүнтэй мөр (②-ын хуваарь)
        dr = sum(1 for r in rs if method_norm(r.get("method")) in ("direct", "compare"))   # ① шууд/харьцуулалт
        eq = sum(1 for r in rs if (r.get("budget") or 0) > 0 and (r.get("contract") or 0) > 0 and r["contract"] / r["budget"] >= 0.99)  # ② D/C ≥ 0.99 (хоёулаа мэдэгдэж буй мөрөөс)
        rp = sum(1 for r in rs if r.get("winner") and pair[(r.get("org"), _win_key(r["winner"]))] >= 2)   # ④ хос ≥ 2 удаа
        sm = sum(1 for r in rs if r.get("winner") and r.get("nrej") == 0)   # ③ ялагчтай, татгалзсан оролцогчгүй
        return {"n": n, "n_known": nk, "n_priced": npr,           # R11-3: хуваарь бүрийг ил гаргана (дарж задлахад)
                "n_dup": sum(1 for r in rs if r.get("dup_of")),   # R43-2: өөр байгууллагатай ижил код/дүн/огноотой мөрийн тоо (тоонд хэвээр)
                "direct_pct": _pct(dr, n), "eq_budget_pct": _pct_or_null(eq, npr), "repeat_pct": _pct_or_null(rp, nk),   # R11-3: хуваарь 0 бол null («тооцох боломжгүй»), 0.0% биш
                "single_min_pct": _pct_or_null(sm, nk) if has_rej else None}  # ③ хуваарь = ялагчтай мөр; H байхгүй бол ③-ыг тооцохгүй (null)

    by = collections.defaultdict(list)                             # захиалагчаар бүлэглэнэ
    for r in rows:
        by[r.get("org") or "?"].append(r)                          # нэргүй бол «?»
    orgs = [dict(org=o, **flags(rs)) for o, rs in by.items() if len(rs) >= 3]   # 3+ тендертэй захиалагч л
    orgs.sort(key=lambda x: (-x["n"], x["org"]))                   # тоогоор буурах
    mark_same_stats(orgs)                                          # R43-2: ②③④ ба хуваарь бүгд ижил 2 байгууллагад same_stats_as
    note = ("Захиалагч байгууллагын түвшний хувь. Дүгнэлт биш — анхаарах шинж. "
            "③ = ялагчтай тендерээс татгалзсан оролцогч бүртгэгдээгүй нь — ганц оролцогчтой байсан байж болзошгүй (ойролцоо шинж). "   # R11-3: ③-ын нэг тодорхойлолт
            "Хуваарь: ① бүх тендер, ② төсөвт өртөг ба гэрээний дүн хоёулаа бичигдсэн тендер, ③ ④ ялагчтай тендер; "   # R11-3: хувь бүрийн хуваарь
            "хуваарь 0 бол «—» (тооцох боломжгүй), 0% гэсэн үг биш.")  # R11-3: null-ийн утга
    sm_note = None                                                 # ③ тооцоогүй шалтгаан (тооцсон бол None)
    if not has_rej:                                                # H-ийн тоо байхгүй
        sm_note = "③ ганц оролцогчийг тооцох боломжгүй: мөрүүдэд татгалзсан оролцогчийн тоо (nrej, H багана) хадгалагдаагүй."  # шалтгаан
        note += " " + sm_note                                      # ерөнхий тайлбарт нэмнэ
    return {"asof": asof, "src": "Шилэн данс, маягт 1831", "src_url": "https://shilendans.gov.mn", "n_rows": len(rows),
            "basis": basis, "single_min_note": sm_note,           # full = бүх тендер, sample = хадгалсан түүвэр
            "totals": flags(rows), "orgs": orgs[:15], "note": note + note_extra,   # тогтсон бүтэц (UX үүн дээр барина)
            "dup_rule": DUP_RULE, "dup_note": DUP_NOTE, "dup_pairs": dup_pairs[:15], "dup_basis": basis}   # R43-2: давхардлын дүрэм, тайлбар, байгууллагын хосууд

def months_back(n):
    d = dt.date.today()
    y, m = d.year, d.month
    for _ in range(n):
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12

def fetch(group, y, m):
    body = {"reportFormId": 1831, "columns": COLS, "years": [y], "months": [m], "reportGroupIds": [group], "tez": [], "ttz": [], "orgs": []}
    r = requests.post(URL, headers=H, json=body, timeout=240)
    if r.status_code in (403, 429):
        sys.exit(f"Шилэн данс {r.status_code} буцаалаа — зогсов (хүчээр оролдохгүй)")
    r.raise_for_status()
    d = r.json()
    return d if isinstance(d, list) else []

def reexample(st):
    """R43-6: офлайн — хадгалсан жишээ бүрийг v2 дүрмээр ангилж, тохирох мөрөнд шилжүүлнэ.

    Түүхий шалтгааны бичвэр (2,525 гэх мэт) файлд хадгалагддаггүй тул ангиллын ТООГ офлайнаар дахин тоолж чадахгүй —
    тоо хуучин (v1) дүрмээрээ үлдэнэ, дараагийн онлайн татлагаар шинэчлэгдэнэ. Байршуулж чадаагүй жишээг устгахгүй, reasons_ex_unplaced-д хадгална.
    """
    rows = st.get("reasons") or []                                 # R43-6: [[ангилал, тоо, [жишээ]], ...]
    if not rows or st.get("reasons_rule") == REASON_RULE:          # R43-6: хоосон эсвэл аль хэдийн v2 бол алгасна
        return
    pool = [e for r in rows for e in r[2]] + list(st.get("reasons_ex_unplaced") or [])   # R43-6: бүх хадгалсан жишээ
    new = {r[0]: [] for r in rows}                                 # R43-6: харуулж буй ангилал бүрийн шинэ жишээ
    left = []                                                      # R43-6: байршуулж чадаагүй жишээ
    for e in pool:                                                 # R43-6: жишээ бүр
        c = reason_of(e)                                           # R43-6: v2 дүрмээр ангилна
        a = example_of(e, c)                                       # R43-6: ангиллын түлхүүр үгтэй өгүүлбэр
        if c in new and len(new[c]) < 2 and a not in new[c]:       # R43-6: тухайн мөрөнд зай байвал
            new[c].append(a)                                       # R43-6: шилжүүлнэ
        elif c != "_skip" and a not in left:                       # R43-6: зайгүй / мөр харагдахгүй бол хадгална
            left.append(e)                                         # R43-6: эх (бүтэн) жишээгээр
    for r in rows:                                                 # R43-6: мөр бүрт шинэ жишээ
        r[2] = new[r[0]]                                           # R43-6: тоо (r[1]) өөрчлөгдөхгүй
    st["reasons_ex_unplaced"] = left                               # R43-6: устгаагүй жишээ
    st["reasons_rule"] = REASON_RULE                               # R43-6: жишээ v2 дүрмээр
    st["reasons_counts_rule"] = "v1"                               # R43-6: тоо хуучин дүрмээр (офлайнаар дахин тоолох боломжгүй)
    st["reasons_counts_note"] = ("Ангиллын тоо өмнөх дүрмээр («НДШ» «Санхүү»-гээс өмнө) — шалтгааны эх бичвэр файлд хадгалагддаггүй тул "   # R43-6
                                 "дараагийн татлагаар шинэ дүрмээр дахин тоологдоно; жишээ ишлэл шинэ дүрмээр.")   # R43-6

def offline():                                                     # R36-3: сүлжээгүй горим
    """R36-3: сүлжээгүй/хаалттай үед одоо байгаа tenders_latest.json-ийн cats-ыг шинэ дүрмээр дахин тэмдэглэнэ (тоо, мөр устгахгүй)."""
    d = json.load(open(OUT, encoding="utf-8"))                     # R36-3: одоогийн файл
    for k, items in (d.get("cats") or {}).items():                 # R36-3: салбар бүр
        d["cats"][k], n_stale = recent_list(items, TODAY)          # R36-3: хадгалсан мөрүүдийг дахин эрэмбэлнэ (≤ 20 + 12 тул мөр хасагдахгүй)
        d.setdefault("stats", {}).setdefault(k, {})["stale_sample"] = n_stale   # R36-3: түүвэр доторх stale тоо (бүх мөрийнх биш)
    _smp = [x for v in d["cats"].values() for x in v] + [t for st in (d.get("stats") or {}).values() for g in st.get("by_gov", []) for t in g.get("top", [])]   # R43-2: хадгалсан бүх мөр (жагсаалт + газрын зургийн top)
    _dp = mark_dups(_smp)                                          # R43-2: хадгалсан мөрт dup_of (мөр устгахгүй)
    if isinstance(d.get("flags"), dict):                           # R43-2: бүрэн дүнгийн flags байвал
        mark_same_stats(d["flags"].get("orgs") or [])              # R43-2: ижил тоотой байгууллагын хос
        d["flags"].update({"dup_rule": DUP_RULE, "dup_note": DUP_NOTE,   # R43-2: дүрэм ба тайлбар
                           "dup_pairs": _dp[:15], "dup_basis": "sample",   # R43-2: хосыг зөвхөн хадгалсан түүврээс (бүх 4,558 мөр файлд алга)
                           "dup_sample_rows": len(_smp), "dup_sample_flagged": sum(1 for x in _smp if x.get("dup_of"))})   # R43-2: түүврийн хэмжээ ба тугтай мөр
    for k, st in (d.get("stats") or {}).items():                   # R43-6: хадгалсан жишээг шинэ дүрмээр дахин байрлуулна (тоог өөрчлөхгүй)
        reexample(st)                                              # R43-6
    d.update(recent_meta(TODAY))                                   # R36-3: тайлбар талбарууд
    d["recent_note"] = "offline: хадгалсан түүврийг дахин эрэмбэлэв (сүлжээнээс шинээр татаагүй)"   # R36-3: офлайн боловсруулсныг тэмдэглэнэ
    json.dump(d, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)   # R36-3: хадгална
    for k, v in d["cats"].items():                                 # R36-3: товч тайлан
        print(k, len(v), "мөр, future", sum(x["future"] for x in v), "stale", sum(x["stale"] for x in v), "төсөвгүй", sum(x["budget"] is None for x in v))   # R36-3

def main():
    lots, rej, calls = {}, [], []
    nrej, seen = {}, set()                                         # тендер бүрийн татгалзсан оролцогчийн тоо (H мөр)
    for y, m in reversed(list(months_back(3))):                  # хуучнаас шинэ рүү: шинэ тайлан давамгайлна
        for g in GROUPS:
            try:
                rows = fetch(g, y, m)
                calls.append(f"{g}/{y}-{m:02d}: {len(rows)}")
            except SystemExit:
                raise
            except Exception as e:
                calls.append(f"{g}/{y}-{m:02d}: алдаа {str(e)[:60]}")
                continue
            finally:
                time.sleep(PAUSE)
            rows.sort(key=lambda r: (r.get("registerNo") or r.get("name") or "", r.get("line") or 0))
            cur = None                                            # татгалзсан мөр нь дээрх тендерт хамаарна
            ck = None                                             # одоогийн тендерийн түлхүүр (H тоолоход)
            for r in rows:
                org = r.get("registerNo") or r.get("name") or ""
                if r.get("A") and r.get("B"):
                    code, name = r["A"].strip(), re.sub(r"\s+", " ", r["B"]).strip()
                    key = f"{org}|{code}|{name[:60].lower()}"
                    win = (r.get("G") or "").strip()
                    lot = lots.get(key, {})
                    lot.update({k: v for k, v in {
                        "code": code, "name": name[:200], "org": (r.get("name") or "")[:120], "gov": r.get("refTypeName"),
                        "budget": num(r.get("C")), "contract": num(r.get("D")), "method": (r.get("E") or "")[:60],
                        "winner": win[:120] if win and not NO_WIN.search(win) else None,
                        **date_fields(r.get("J")),                 # огноог ISO болгоно; 1905 ба хэт ирээдүйн алдааг хоосон + date_note
                        "kind": kind_of(code, name), "ym": f"{y}-{m:02d}"}.items() if v not in (None, "")})
                    if "date_note" in lot and lot.get("date"):     # шинэ тайланд зөв огноо ирвэл хуучин тэмдэглэлийг хасна
                        lot.pop("date_note")
                    lots[key] = lot
                    if (key, g, y, m) not in seen:                 # энэ тайланд анх удаа → H тоог шинээр эхлүүлнэ
                        seen.add((key, g, y, m)); nrej[key] = 0
                    ck = key                                       # дараагийн H мөрүүд энэ тендерт хамаарна
                    cur = (org, lot["kind"])
                if ck and cur and cur[0] == org and (r.get("H") or "").strip() and not NO_REJ.search(r["H"].strip()):  # татгалзсан оролцогч (H)
                    nrej[ck] += 1                                  # зөвхөн тоог хадгална, нэрийг биш
                if r.get("I") and cur and cur[0] == org:          # татгалзсан шалтгаан
                    rej.append((cur[1], r["I"]))
    # --- Нэгтгэл -----------------------------------------------------------
    for k, lot in lots.items():
        lot["nrej"] = nrej.get(k, 0)                               # H мөрийн тоо (③ ганц оролцогчийн доод хязгаарт)
    L = list(lots.values())
    mark_dups(L)                                                   # R43-2: cats/top хуулбарт dup_of орохын тулд жагсаалт үүсэхээс өмнө туглана
    cats, stats = {}, {}
    for k in TYPE_CODE.values():
        items = [x for x in L if x["kind"] == k]
        items.sort(key=lambda x: (x.get("ym", ""), x.get("date") or "", x.get("budget") or 0), reverse=True)
        done = [x for x in items if x.get("winner")]               # шалгарсан нь тайлагнагдсан
        cats[k], n_stale = recent_list(items, TODAY)               # R36-3: огноогоор эрэмбэлсэн «сүүлийн» + төгсгөлд stale (хуучин квот 12+8-ийн оронд)
        rk = [t for kk, t in rej if kk == k]
        rc = collections.Counter(c for c in map(reason_of, rk) if c != "_skip")
        ex = {}
        for t in rk:                                              # ангилал бүрт 2 жишээ (нэртэй, РД/утас/дугааргүй — Galaa 2026-12-29)
            c = reason_of(t)
            a = example_of(t, c)                                   # R43-6: ангиллын түлхүүр үгтэй өгүүлбэр
            if len(ex.setdefault(c, [])) < 2 and a not in ex[c]:   # давхардсан жишээ оруулахгүй
                ex[c].append(a)
        top = rc.most_common(12)                                   # R11-1: харуулах дээд 12 ангилал
        stats[k] = {"lots": len(items), "budget": sum(x.get("budget") or 0 for x in items), "awarded": len(done),
                    "stale": n_stale,                              # R36-3: ялагч тайлагнагдаагүй, 60+ хоногийн өмнөх тендерийн тоо (салбарын бүх мөрөөс)
                    "rejections": sum(rc.values()), "reasons": [[c, n, ex.get(c, [])] for c, n in top],
                    "reasons_rest": sum(rc.values()) - sum(n for _, n in top),   # R11-1: харуулаагүй жижиг ангиллын нийлбэр (rejections = 12 мөр + энэ)
                    "reasons_rule": REASON_RULE, "reasons_counts_rule": REASON_RULE,   # R43-6: тоо ба жишээ хоёулаа v2 дүрмээр
                    "methods": collections.Counter((x.get("method") or "?")[:25] for x in items).most_common(5)}
        # Газрын зураг (treemap): захиалагч аймаг/яам бүрийн тендерийн тоо, төсөв, шалгарсан тоо + төсвөөрөө том 5 тендер
        G = collections.defaultdict(list)
        for x in items: G[x.get("gov") or "Бусад"].append(x)
        stats[k]["by_gov"] = sorted([{"g": g, "lots": len(v), "budget": sum(t.get("budget") or 0 for t in v),
                                      "awarded": sum(1 for t in v if t.get("winner")),
                                      "top": [{f: t.get(f) for f in ("code", "name", "org", "budget", "contract", "winner", "method", "date", "date_note", "dup_of", "dup_rule") if f not in ("date_note", "dup_of", "dup_rule") or t.get(f)}  # date_note зөвхөн байвал; R43-2: dup_of ч мөн
                                              for t in sorted(v, key=lambda t: -(t.get("budget") or 0))[:5]]}
                                     for g, v in G.items()], key=lambda r: -r["budget"])
    out = {"updated": dt.date.today().isoformat(), "source": "Шилэн данс · 1831-р маягт (тендерийн ерөнхий мэдээлэл), нээлттэй өгөгдөл",
           "months": sorted({x.get("ym") for x in L if x.get("ym")}), "calls": calls, "cats": cats, "stats": stats,
           "awarded_rule": "no_win_v2",                            # stats.awarded-д «=», «-», «ирээгүй» г.м. ялагчгүй утгыг тооцоогүй (NO_WIN)
           "flags": tender_flags(L, dt.date.today().isoformat()),  # БҮХ тендерээс анхаарах шинж (analysis.py-д tender_flags болно)
           **recent_meta(TODAY)}                                   # R36-3: date_kind, stale_days г.м. тайлбар
    if not L:
        sys.exit("Өгөгдөл ирсэнгүй — хуучин файлыг хэвээр үлдээв. " + "; ".join(calls))
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OK", len(L), "тендер,", len(rej), "татгалзсан шалтгаан |", "; ".join(calls))
    for k, s in stats.items():
        print(k, s["lots"], "тендер", s["rejections"], "татгалзал", s["reasons"][:3] and [r[:2] for r in s["reasons"][:4]])

TODAY = ub_today()                                                 # R36-3: future/stale-ийн суурь өдөр (УБ)

if __name__ == "__main__":
    if "--offline" in sys.argv:                                    # R36-3: python3 scripts/tender_fetch.py --offline
        offline()                                                  # R36-3: сүлжээгүй дахин боловсруулалт
    else:                                                          # R36-3: ердийн (сүлжээгээр татах) горим
        main()
