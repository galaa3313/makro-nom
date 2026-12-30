"""
📰 Шуурхай мэдээ — албан байгууллагын мэдээг автоматаар татаж, нөлөөлөх хүрээгээр ангилж, шинэ мэдээг Telegram руу илгээнэ.

Томьёо: Мэдээ = Албан эх сурвалж (RSS) → Ангилал (түлхүүр үгээр: үнэ, ханш, төсөв…) → data/news.json (сайт) + Telegram (зөвхөн шинэ)
Эх сурвалж: зөвхөн албан байгууллагын сайт (cabinet.gov.mn шууд RSS; бусад нь Google News-ийн RSS-ээс зөвхөн тухайн албан домэйны мэдээ).
Нөлөөллийн ангилал = түлхүүр үгийн автомат шүүлт (дүгнэлт биш) — хэнд хамаатай болохыг л заана.
Ажиллуулах: python scripts/news_fetch.py            (татах + шинэ мэдээг Telegram руу)
            python scripts/news_fetch.py --no-send  (зөвхөн татах, илгээхгүй)
            python scripts/news_fetch.py --selftest (R40-1: сүлжээгүй — HTML жагсаалтын задлагчийн тест)
            python scripts/news_fetch.py --recheck  (сүлжээгүй: хадгалсан мэдээг шинэ шүүлтүүрээр дахин шалгаж, эхийн төлвийг шинэ бүтцэд оруулна)
"""
import json, os, re, sys, html, hashlib                           # стандарт сангууд
from datetime import datetime, timedelta, timezone                # огноо
from email.utils import parsedate_to_datetime                     # RSS-ийн огноо задлах
from xml.etree import ElementTree as ET                           # RSS задлах
from urllib.parse import quote, urlparse, urljoin                 # URL (R40-1: urljoin — харьцангуй холбоос)
from urllib import robotparser                                    # R40-1: robots.txt шалгах (стандарт сан)
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репогийн үндэс
NP = os.path.join(ROOT, "data", "news.json")                      # гаралтын файл (сайт уншина)
UB = timezone(timedelta(hours=8))                                 # Улаанбаатарын цаг
NOW = datetime.now(UB)                                            # одоо
SITE = "https://galaa3313.github.io/makro-nom/#news"              # сайтын мэдээний хэсэг
UA = {"User-Agent": "Mozilla/5.0 (makro-nom news bot; +https://galaa3313.github.io/makro-nom/)"}   # хүсэлтийн толгой
KEEP = 300                                                        # хадгалах мэдээний дээд тоо
SEND_MAX = 6                                                      # нэг удаад Telegram руу илгээх дээд тоо (спам болгохгүй)

# Албан эх сурвалжууд: (товч нэр, домэйн, шууд RSS-ийн жагсаалт — дарааллаар оролдоно; бүгд бүтэхгүй бол Google News site:)
# R37-1: өмнө нь 6 эх None (зөвхөн Google News) байсан → албан сайтын өөрийн RSS-ийг эхэлж оролдоно (URL-ууд нь --probe-ийн жагсаалтаас; GitHub-аас уншигдах эсэхийг news.yml probe=1-ээр шалгана)
SOURCES = [
    ("Засгийн газар", "cabinet.gov.mn", ["https://cabinet.gov.mn/feed", "https://www.cabinet.gov.mn/feed"]),   # Засгийн газрын хэрэгжүүлэгч агентлаг (WordPress RSS)
    ("Монголбанк", "mongolbank.mn", []),                          # R43-1: /mn/rss нь RSS биш HTML буцаадаг (r41_news_sources §1) → хассан; Google News, дараа нь HTML_LISTS-ийн нүүр хуудас
    ("Сангийн яам", "mof.gov.mn", ["https://mof.gov.mn/feed"]),       # Сангийн яамны RSS
    ("УИХ", "parliament.mn", ["https://www.parliament.mn/rss"]),     # УИХ-ын RSS
    ("ҮСХ", "1212.mn", ["https://www.1212.mn/mn/rss"]),               # ҮСХ-ны RSS
    ("Ерөнхийлөгч", "president.mn", ["https://president.mn/feed"]),   # Ерөнхийлөгчийн Тамгын газрын RSS
    ("МОНЦАМЭ (төрийн мэдээллийн агентлаг)", "montsame.mn", ["https://montsame.mn/mn/rss"]),   # МОНЦАМЭ-гийн RSS
    ("МҮОНРТ (олон нийтийн радио, телевиз)", "mnb.mn", ["https://mnb.mn/rss"]),   # хуулиар байгуулсан олон нийтийн өргөн нэвтрүүлэг — зөвхөн төрийн байгууллагын тухай мэдээг авна
]
# R41-1: албан бус хэвлэл (team.md дүрэм 3-ын үл хамаарах, Galaa 2026-12-29) — мэдээ табын тусдаа хэсэгт л; албан тоо, сайтын тоонд оруулахгүй
# R41-1: bloombergtv.mn-д RSS/feed, sitemap олдоогүй (2026-12-29 шалгасан), нүүр нь JS-ээр ачаалдаг тул HTML жагсаалт тохируулаагүй → Google News site: (домэйн шүүлттэй)
MEDIA_SOURCES = [
    ("Bloomberg TV Mongolia", "bloombergtv.mn", []),              # R41-1: (нэр, домэйн, шууд RSS — баталгаажаагүй тул хоосон)
]
MEDIA_KIND = "албан бус хэвлэл"                                   # R41-1: мэдээний төрөл (сайт тусдаа хэсэгт харуулна)
MEDIA_MAX = 10                                                    # R41-1: хадгалах албан бус мэдээний дээд тоо (албан мэдээний KEEP-ээс тусдаа)
# R39-1: зөвхөн сайт/байгууллагын нэр бүхий «гарчиг» (Google News-ийн хоосон гарчиг) — жижиг үсгээр
SITE_NAMES = {n.lower() for n, d, _ in SOURCES} | {d for _, d, _ in SOURCES} | {re.sub(r"\s*\(.*\)$", "", n).lower() for n, _, _ in SOURCES} | {   # R39-1: SOURCES-ийн нэр, домэйн, хаалтгүй нэр
    "монгол улсын их хурал", "улсын их хурал", "парламентын номын сан", "монгол улсын засгийн газар", "монголбанк", "монгол банк",   # R39-1: УИХ, ЗГ, Монголбанкны нэрс
    "үндэсний статистикийн хороо", "сангийн яам", "ерөнхийлөгчийн тамгын газар", "монцамэ", "мүонрт", "google news"}   # R39-1: бусад албан байгууллага, агрегаторын нэр
SITE_NAMES |= {n.lower() for n, _, _ in MEDIA_SOURCES} | {d for _, d, _ in MEDIA_SOURCES} | {"bloomberg tv", "блумберг тв монголиа"}   # R41-1: албан бус хэвлэлийн нэрийг ч «гарчиг биш» гэж тооцно
FILTER = {"mnb.mn"}                                             # эдгээр эхээс зөвхөн төрийн байгууллагын шийдвэр, мэдээллийг үлдээнэ
OFFICIAL = r"засгийн газ|ерөнхий сайд|шадар сайд|сайд\b|яам|монголбанк|төв банк|улсын их хурал|уих|чуулган|ерөнхийлөгч|үндэсний статистик|үсх|тогтоол|хууль|төсөв|төсв|захирамж|онцгой комисс|нийслэлийн засаг|засаг дарга"   # төрийн байгууллага, шийдвэр
# R37-4: гадаад улсын элчин сайдын яам, элчин сайд нь Монголын төрийн байгууллага биш → OFFICIAL-ийн «яам», «сайд»-д тооцохгүй
FOREIGN = r"элчин\s+сайд[а-яөүё]*(?:\s+яам[а-яөүё]*)?|консулын\s+газ[а-яөүё]*|консул[а-яөүё]*\s+яам[а-яөүё]*"   # элчин сайдын яам, элчин сайд, консулын газар
GN_EDITIONS = [("mn", "MN", "MN:mn"), ("en-US", "US", "US:en")]   # R37-1: Google News-ийн хувилбарууд — монгол хувилбар хоосон буцаадаг тул дараа нь олон улсын хувилбараар (домэйн шүүлт хэвээр)
TIMEOUT = (8, 20)                                                 # холболт 8 с, унших 20 с (хаалттай сайт workflow-ийн 10 минутыг идэхгүй)
# R40-1: RSS, Google News бүтэхгүй үед албан сайтын HTML мэдээний жагсаалт (3-р алхам). Шинэ эх нэмэхдээ энд нэг мөр нэмнэ.
# link = нийтлэлийн холбоосын regex (бүлэг 1 = ID), date = огнооны regex (бүлэг 1-3 = он, сар, өдөр; 4-5 = цаг, минут — заавал биш)
HTML_LISTS = {
    "Засгийн газар": {"url": "https://mongolia.gov.mn/news/news",   # R40-1: Засгийн газрын албан мэдээний жагсаалт (судлаачийн олсон, r39_brief)
                      "link": r"(?:https?://(?:www\.)?mongolia\.gov\.mn)?/news/view/(\d+)",   # R40-1: нийтлэл /news/view/{id}
                      "date": r"(20\d\d)[-./](\d\d)[-./](\d\d)(?:[ T]+(\d\d):(\d\d))?"},   # R40-1: «2026-12-29 12:33:00» эсвэл «2026.12.29»
    "Монголбанк": {"url": "https://www.mongolbank.mn/mn/",          # R43-1: нүүр хуудасны «Мэдээ, мэдээлэл» (серверээс бэлэн HTML; ангиллын хуудас JS-ээр ачаалдаг — r41_news_sources §1)
                   "link": r"(?:(?:https?:)?//(?:www\.)?mongolbank\.mn)?/?mn/r/(\d+)",   # R43-1: нийтлэл /mn/r/{id}; R44-1: «//www…», «https://…», «mn/r/…» (налуу зураасгүй) ч таарна
                   "date": [r"(20\d\d)\s*(?:он[ыи]?\s*)?[/.\-]?\s*([IVXХІivxхі]{1,4}|\d{1,2})\s*[СсCc][аa][рpР][а-яөүё]*\s*[/.\-]?\s*(\d{1,2})(?!\d)",   # R43-1: «2026 / XII сар / 21»; R44-1: кирилл «ХII», «сарын», «2026 оны 12 сарын 21», налуу зураасгүй ч
                            r"(20\d\d)[-./](\d{1,2})[-./](\d{1,2})(?!\d)(?:[ T]+(\d\d):(\d\d))?"],   # R43-1: «Онцлох мэдээ»-ний «2026-11-20 17:40»; R44-1: нэг оронтой сар/өдөр ч
                   "date_kind": ["Ром/сар", "ISO"]},              # R44-1: оношлогоонд хэлбэр тус бүрийн нэр
}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}   # R43-1: Ром тоот сар → 1–12
ROBOTS_AGENT = "makro-nom"                                        # S40-1.5: robots.txt-ийн «User-agent:» дүрэмд таарах богино токен (бүтэн UA биш)
GN_HOST = "news.google.com"                                       # S40-1.4: Google News-ийн дамжуулах холбоосын домэйн


def host_ok(url, doms):
    """S40-1.3: URL-ийн домэйн нь зөвшөөрсөн домэйн (эсвэл түүний дэд домэйн) мөн эсэх."""
    h = (urlparse(url or "").hostname or "").lower().rstrip(".")  # S40-1.3: хост (порт, жижиг/том үсэггүй)
    return bool(h) and any(h == d or h.endswith("." + d) for d in doms)   # S40-1.3: яг тэр домэйн эсвэл дэд домэйн


def allowed_doms(src, dom):
    """S40-1.3: Тухайн эхийн зөвшөөрсөн домэйнүүд = албан домэйн + HTML жагсаалтын домэйн (www.-гүй)."""
    out = {dom}                                                   # S40-1.3: үндсэн албан домэйн
    cfg = HTML_LISTS.get(src)                                     # S40-1.3: HTML жагсаалт тохируулсан бол
    if cfg:                                                       # S40-1.3: түүний домэйныг нэмнэ (жишээ нь mongolia.gov.mn)
        out.add(re.sub(r"^www\.", "", urlparse(cfg["url"]).hostname or ""))
    return out


def is_official(text):
    """R37-4: Текст Монголын төрийн байгууллага, шийдвэрийн тухай эсэх (гадаадын элчин сайдын яамыг хасаад шалгана)."""
    t = re.sub(FOREIGN, " ", (text or "").lower())                # элчин сайдын яам, консулын газрыг арилгана
    return bool(re.search(r"(?<![а-яөүё])(?:" + OFFICIAL + ")", t))   # үлдсэн текстэд төрийн байгууллага байгаа эсэх

# Нөлөөллийн хүрээ: (түлхүүр, шошго, хэнд хамаатай, сайтын таб, түлхүүр үгс)
AREAS = [
    ("price", "💲 Үнэ, инфляц", "бүх өрх", "prices", r"үн[эи](?!л)|инфляц|хэрэглээний бараа|махн|гурил|талх|тариф"),
    ("fx", "💱 Ханш", "импорт, долларын зээлтэй хүн", "dash", r"ханш|доллар|валют|юань"),
    ("budget", "🏛 Төсөв, татвар", "татвар төлөгч бүх иргэн", "state", r"төсөв|төсв|татвар|НӨАТ|хураамж|санхүүжилт|зардал|хэмнэ|бонд|өрийн|өр төлбөр|зээлийн гэрээ"),
    ("rate", "🏦 Зээл, хүү", "зээлтэй өрх, бизнес", "fin", r"бодлогын хүү|мөнгөний бодлог|бодлогын хороо|зээл|хүү(?!х)|ипотек|банк|хадгаламж|Монголбанк"),   # R44-2: «Мөнгөний бодлогын хорооны мэдэгдэл» → 🏦 Зээл, хүү
    ("fuel", "⛽ Шатахуун, эрчим хүч", "жолооч, тээвэр, бүх бараа", "sim", r"шатахуун|бензин|дизель|түлш|цахилгаан|эрчим хүч|дулаан|нүүрс|бензин|дизел"),
    ("job", "👷 Ажил, цалин", "ажилчид, төрийн албан хаагч", "pop", r"цалин|ажлын байр|ажилгүй|ажил эрхлэлт|хөдөлмөр|урамшуулал|албан хаагч|тэтгэмж"),
    ("social", "👪 Нийгмийн халамж", "өндөр настан, хүүхэдтэй өрх", "pop", r"тэтгэв|халамж|хүүхдийн мөнгө|тэтгэмж|нийгмийн даатгал|хөгжлийн бэрхшээл"),
    ("house", "🏠 Орон сууц, газар", "байр авах гэж буй өрх", "house", r"орон сууц|газар олго|ипотек|дахин төлөвлөлт|гэр хороолол"),
    ("mining", "⛏ Уул уурхай, экспорт", "экспорт, улсын орлого", "dash", r"уул уурхай|нүүрс|зэс|алт|Оюу толгой|Таван толгой|экспорт|ЭТТ|Эрдэнэс"),
    ("herder", "🐑 Мал аж ахуй, хөдөө", "малчид, хөдөөгийн өрх", "pop", r"мал|малчин|өвөлжилт|зуд|хадлан|тэжээл|хөдөө аж ахуй|газар тариалан"),
    ("edu", "🎓 Боловсрол", "сурагч, оюутан, эцэг эх", "state", r"сургууль|цэцэрлэг|боловсрол|багш|оюутан|сурагч|их сургууль"),
    ("health", "🏥 Эрүүл мэнд", "өвчтөн, эмнэлэг", "state", r"эмнэлэг|эрүүл мэнд|эмийн|вакцин|даатгал|өвчин"),
    ("law", "⚖ Хууль, засаглал", "төрийн байгууллага, иргэд", "mps", r"хууль|тогтоол|журам|УИХ|чуулган|авлига|шинэчлэл|хүнд суртал|татан буулга"),
    ("tender", "📋 Тендер, худалдан авалт", "аж ахуйн нэгж", "tender", r"тендер|худалдан авах|гүйцэтгэгч|гэрээ байгуул"),
]


def areas_of(text):
    """Гарчиг/тайлбараас нөлөөлөх хүрээг түлхүүр үгээр олно (дүгнэлт биш — хаана хамаатайг л заана)."""
    t = text.lower()                                              # жижиг үсгээр харьцуулна
    out = []                                                      # олдсон хүрээ
    for k, lab, who, tab, rx in AREAS:
        if re.search(r"(?<![а-яөүёa-z])(?:" + rx.lower() + ")", t):   # үгийн ЭХЭНД таарвал л (жишээ нь «өөр» доторх «өр»-ийг тоохгүй)
            out.append(k)
    return out[:4]                                                # хамгийн ихдээ 4 хүрээ


MB_SEQ = r"мөнгөний\s+бодлогын\s+хорооны\s+мэдэгдэл\s*[-–—]\s*(20\d\d)\s*[-–—/.]\s*(\d{1,2})\s*$"   # R44-2: «… мэдэгдэл - 2026-08» (08 = хурлын дугаар, сар биш)


def _ord(k):
    """R44-2: тоон дэх/дахь дагавар (эгшиг зохицоо: 1, 4, 9, 40 → дэх; бусад → дахь)."""
    return "дэх" if (k % 10 in (1, 4, 9) or k % 100 == 40) else "дахь"   # R44-2: нэг, дөрөв, ес, дөч — эм эгшигтэй


def mb_note(n):
    """R44-2: Монголбанкны «Мөнгөний бодлогын хорооны мэдэгдэл - YYYY-NN» гарчигт тайлбар (`title_note`) нэмнэ — албан гарчгийг өөрчлөхгүй."""
    m = re.search(MB_SEQ, (n.get("title") or "").lower()) if (n.get("src") == "Монголбанк" or n.get("dom") == "mongolbank.mn") else None   # R44-2: зөвхөн Монголбанкны мэдээ
    if m:
        k = int(m.group(2))                                       # R44-2: хурлын дараалын дугаар
        n["title_note"] = f"{m.group(1)} оны {k} {_ord(k)} хурал"   # R44-2: жишээ нь «2026 оны 8 дахь хурал»
    else:
        n.pop("title_note", None)                                 # R44-2: хэв маяг таарахгүй бол тайлбаргүй
    return n


def clean(s):
    """HTML тэмдэглэгээ, илүү зай арилгана."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))           # таг хасна
    return re.sub(r"\s+", " ", s).strip()                         # зай шахна


def good_title(t):
    """Мэдээний гарчиг мөн эсэх: ≥4 үг, кирилл үсэг давамгай, каталог/хайлтын хуудас биш."""
    t = (t or "").strip()                                         # R39-1: хоосон утгыг тэсвэрлэнэ
    m = re.search(r"\s+[-–—|]\s+([^-–—|]{1,60})$", t)             # R39-1: төгсгөлийн « - Эх сайт» хэсэг (Google News)
    if m and (m.group(1).lower().strip(" .") in SITE_NAMES or re.fullmatch(r"[\w.-]+\.[a-z]{2,}", m.group(1).strip(), re.I)):   # R39-1: сайтын нэр/домэйн бол л хасна (жинхэнэ гарчгийн « - »-г хадгална)
        t = t[:m.start()].strip()                                 # R39-1: эх сайтын хэсгийг таслана
    t = re.sub(r"^[\s\-–—|:·•]+", "", t).strip()                 # R39-1: эхэнд үлдсэн «-», «–» тэмдгийг хасна
    words = [w for w in t.split() if re.search(r"\w", w)]       # R39-1: зөвхөн тэмдэгтээс бүрдсэн «-» зэргийг үгэнд тооцохгүй
    cyr = len(re.findall(r"[А-Яа-яӨөҮүЁё]", t)) / max(len(t), 1)   # кирилл үсгийн хувь
    junk = re.search(r"MARC|View|Search|Нүүр хуудас|Home page|Login|Нэвтрэх", t, re.I)   # мэдээ биш хуудас
    site = t.lower().strip(" .") in SITE_NAMES                    # R39-1: гарчиг нь зөвхөн байгууллага/сайтын нэр бол мэдээ биш
    return len(words) >= 4 and cyr > 0.4 and not junk and not site


def parse_rss(xml, src, dom, via_google=False, why=None):
    """RSS-ээс мэдээний жагсаалт гаргана; Google News бол зөвхөн тухайн албан домэйны мэдээг үлдээнэ. why = {шалтгаан: тоо} — R42-2: хасагдсан мөрийн шалтгааныг тоолно."""
    out = []
    why = {} if why is None else why                              # R42-2: шалтгааны тоолуур (өгөөгүй бол дотоод)
    skip = lambda k: why.__setitem__(k, why.get(k, 0) + 1)        # R42-2: нэг мөрийг тухайн шалтгаанаар тоолно
    doms = allowed_doms(src, dom)                                 # S40-1.3: энэ эхийн зөвшөөрсөн домэйнүүд
    try:
        root = ET.fromstring(xml)                                 # XML задлана
    except ET.ParseError:
        return out
    for it in root.iter("item"):
        title = clean(it.findtext("title"))                       # гарчиг
        link = (it.findtext("link") or "").strip()                # холбоос
        if via_google:                                            # Google News: эх сайт нь албан домэйн мөн эсэхийг шалгана
            s = it.find("source")
            surl = s.get("url", "") if s is not None else ""
            host = urlparse(surl).netloc.lower()                  # эх сайтын домэйн
            if not (host == dom or host.endswith("." + dom)):     # R37-1: яг тухайн албан домэйн (эсвэл түүний дэд домэйн) биш бол алгасна
                skip("өөр домэйн"); continue                     # R42-2: шалтгааныг тоолно
            title = re.sub(r"\s+-\s+[^-]+$", "", title)           # «… - montsame.mn» төгсгөлийг хасна
            if not host_ok(link, doms):                           # S40-1.4: холбоос нь Google-ийн дамжуулах холбоос бол
                orig = [u for u in re.findall(r"""href\s*=\s*["']([^"']+)["']""", html.unescape(it.findtext("description") or ""), re.I)
                        if host_ok(u, doms)]                      # S40-1.4: тайлбарт эх нийтлэлийн холбоос байвал
                if orig:                                          # S40-1.4: эх нийтлэлийн бүтэн холбоос олдвол
                    link = orig[0]                                # S40-1.4: Google-ийн холбоосын оронд эхийнхийг хадгална
                elif not host_ok(link, {GN_HOST}):                # S40-1.4: Google ч биш, эх ч биш домэйн → алгасна
                    skip("холбоос өөр домэйн"); continue          # R42-2: шалтгааныг тоолно
        elif link and not host_ok(link, doms):                    # S40-1.3: шууд RSS-ийн холбоос өөр домэйн руу заавал → алгасна
            skip("холбоос өөр домэйн"); continue                  # R42-2: шалтгааныг тоолно
        try:
            d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(UB)   # огноо (УБ цаг)
        except Exception:
            skip("огноо задрахгүй"); continue                     # R42-2: pubDate алга/буруу хэлбэр
        if not title or not link:                                 # хоосон гарчиг/холбоос → алгасна
            skip("гарчиг/холбоос хоосон"); continue               # R42-2: шалтгааныг тоолно
        if d < NOW - timedelta(days=30):                          # 30 хоногоос хуучин → алгасна
            skip("30 хоногоос хуучин"); continue                  # R42-2: шалтгааныг тоолно
        if not good_title(title):                                 # «MARC View» шиг мэдээ биш хуудсыг алгасна
            skip("гарчиг биш (сайтын нэр/богино)"); continue      # R42-2: шалтгааныг тоолно
        if dom in FILTER and not is_official(title + " " + clean(it.findtext("description"))):   # төрийн байгууллагын тухай биш (элчин сайдын яамыг тооцохгүй) → алгасна
            skip("төрийн байгууллагын тухай биш"); continue        # R42-2: шалтгааныг тоолно
        desc = clean(it.findtext("description"))[:400]            # товч тайлбар
        nid = hashlib.sha1((dom + "|" + title.lower()).encode()).hexdigest()[:12]   # давхардлыг илрүүлэх ID (гарчгаар)
        row = {"id": nid, "title": title, "link": link, "src": src, "dom": dom, "date": d.isoformat(timespec="minutes"),
               "areas": areas_of(title + " " + desc), "desc": desc if not via_google else ""}   # мэдээний мөр
        gn_mark(row)                                              # S40-1.4: Google-ийн холбоос үлдсэн бол тэмдэглэнэ
        out.append(row)                                           # хадгална
    return out


def skip_note(n_raw, why):
    """R42-2: «хариунд N мөр; хасагдсан: шалтгаан × тоо» — эх 0 мэдээ өгсөн шалтгааныг news.json-д үлдээнэ (зохиохгүй, тоолсон л)."""
    if n_raw is None:                                             # R42-2: XML биш хариу
        return "RSS биш хариу"
    s = f"хариунд {n_raw} мөр"                                    # R42-2: шүүлтээс өмнөх мөрийн тоо
    if why:                                                       # R42-2: хасагдсан мөр байвал
        s += "; хасагдсан: " + ", ".join(f"{k} {v}" for k, v in sorted(why.items(), key=lambda x: -x[1]))   # R42-2: олноос нь
    return s


def gn_mark(n):
    """S40-1.4: Холбоос нь news.google.com-ийн дамжуулах холбоос бол `gn_link: true` + `link_note` тэмдэглэнэ (эх холбоос feed-д алга)."""
    if host_ok(n.get("link"), {GN_HOST}):                         # S40-1.4: Google-ийн дамжуулах холбоос
        n["gn_link"] = True                                       # S40-1.4: сайт/QA-ийн гэрээ: item.gn_link === true
        n["link_note"] = "Google News-ийн дамжуулах холбоос — эх нийтлэлийн холбоос RSS-д байгаагүй"   # S40-1.4: тайлбар
    else:                                                         # S40-1.4: эх сайтын холбоос
        n.pop("gn_link", None); n.pop("link_note", None)          # S40-1.4: хуучин тэмдгийг арилгана
    return n


def rss_items(content):
    """RSS/Atom хариунд хэдэн <item>/<entry> байгааг тоолно (задлагдахгүй бол None) — «уншигдсан» эсэхийг шүүлтээс өмнө мэдэхэд."""
    try:
        root = ET.fromstring(content)                             # XML задлана
    except ET.ParseError:
        return None                                               # RSS биш (HTML алдааны хуудас, бот хориг г.м.)
    return sum(1 for _ in root.iter("item"))                      # мэдээний мөрийн тоо


HREF = r"""href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+))"""     # R44-1: href — давхар, дан хашилттай эсвэл хашилтгүй
ROMAN_FIX = str.maketrans({"Х": "X", "І": "I", "Ӏ": "I"})       # R44-1: кирилл «Х», «І»-г латин Ром тоо болгоно (харагдах байдал ижил)


def _month(v):
    """R44-1: сар → 1–12: тоо бол хэвээр, Ром тоо (кирилл «ХII» ч) бол хөрвүүлнэ; танихгүй бол 0 (→ ValueError)."""
    if not v:                                                     # R44-1: сар алга
        return 0
    if v.isdigit():                                               # R44-1: «12» гэх мэт тоон сар
        return int(v)
    return ROMAN.get(v.upper().translate(ROMAN_FIX), 0)           # R44-1: «XII», «ХII», «xii» → 12


def _ink(flat, a, b):
    """R44-1: хоёр байрлалын хоорондох зайгүй тэмдэгтийн тоо (тагийг аль хэдийн зайгаар сольсон) — «хэр ойр» гэдгийн хэмжүүр."""
    return len(re.sub(r"\s+", "", flat[max(a, 0):max(b, 0)]))     # R44-1: тэмдэглэгээний урт нөлөөлөхгүй


VOID = {"img", "br", "hr", "input", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "track", "param"}   # R44-1: хаагддаггүй таг (гүнд тооцохгүй)


def _tree(text, p, q):
    """R44-1: HTML-ийн модонд p ба q байрлалын хоорондох «алхам» (p-ээс нийтлэг эцэг хүртэл дээш + тэндээс q хүртэл доош).
    Нэг картын огноо ба холбоос ойр (1–2), өөр картынх хол — огноог аль нийтлэлд оноохыг тэмдэгтийн зайнаас илүү найдвартай шийднэ."""
    dep, low = 0, 0                                               # R44-1: p-ээс хойших харьцангуй гүн, хамгийн бага гүн
    for m in re.finditer(r"<(/?)([a-zA-Z][\w-]*)[^>]*?(/?)>", text[p:q]):   # R44-1: p–q хоорондох таг
        if m.group(2).lower() in VOID or m.group(3):              # R44-1: <img>, <br/> г.м. — гүн өөрчлөгдөхгүй
            continue
        dep += -1 if m.group(1) else 1                            # R44-1: хаах таг → дээш, нээх → доош
        low = min(low, dep)                                       # R44-1: хамгийн дээш гарсан түвшин (нийтлэг эцэг)
    return -low + (dep - low)                                     # R44-1: дээш алхам + доош алхам


def html_link_ok(link, src, dom):
    """R45-1: HTML жагсаалтын мэдээний холбоос бүтэн (https://…), албан домэйнд, нийтлэлийн замтай эсэх — үгүй бол мэдээг хаяна."""
    p = urlparse(link or "")                                      # R45-1: холбоосыг задлана (None → хоосон)
    return p.scheme == "https" and host_ok(link, allowed_doms(src, dom)) and p.path not in ("", "/")   # R45-1: https + албан домэйн + нүүр хуудас биш


def parse_html_list(text, src, dom, cfg, diag=None):
    """R40-1: HTML мэдээний жагсаалтаас (гарчиг, холбоос, огноо) гаргана → (мэдээ, түүхий холбоосын тоо). Ангигүй, тэсвэртэй: холбоосын regex + ойролцоох огноо.
    R44-1: diag = {} өгвөл оношлогооны тоо (хэмжээ, холбоос, огнооны тоо, эхний 2 холбоос/огноо, хасагдсан шалтгаан) бөглөнө — хуудасны өөр текст хадгалахгүй."""
    diag = {} if diag is None else diag                           # R44-1: оношлогоо (өгөөгүй бол дотоод)
    A = list(re.finditer(r"<a\b([^>]*)>(.*?)</a\s*>", text, re.S | re.I))   # R40-1: бүх <a …>…</a>
    hits = []                                                     # R40-1: (ID, бүтэн холбоос, гарчиг, эхлэл, төгсгөл)
    for a in A:                                                   # R40-1: холбоос бүрээр
        h = re.search(HREF, a.group(1), re.I)                     # R44-1: href утга (хашилтгүйг ч)
        hv = html.unescape(next(g for g in h.groups() if g is not None)).strip() if h else ""   # R44-1: «&amp;» г.м.-ийг тайлна
        m = re.fullmatch(cfg["link"] + r"/?(?:[?#].*)?", hv) if hv else None   # R40-1: нийтлэлийн холбоос мөн эсэх
        if not m:                                                 # R40-1: цэс, хуудаслалт г.м. → алгасна
            continue
        ta = re.search(r"""title\s*=\s*["']([^"']+)["']""", a.group(1), re.I)   # R40-1: title аттрибут (бүтэн гарчиг байдаг)
        t = clean(a.group(2)) or (clean(ta.group(1)) if ta else "")   # R40-1: эхлээд холбоосын текст, хоосон бол title
        if ta and len(clean(ta.group(1))) > len(t):              # R40-1: title нь урт (таслагдаагүй) бол түүнийг авна
            t = clean(ta.group(1))
        full = hv if re.match(r"(?:https?:)?//", hv, re.I) else "/" + hv.lstrip("/")   # R44-1: «mn/r/1» (налуугүй) → «/mn/r/1» (сайтын язгуураас; /mn/mn/ болгохгүй)
        hits.append((m.group(1), urljoin(cfg["url"], full), t, a.start(), a.end()))   # R44-1: «//www…»-г https болгож, харьцангуйг бүтэн болгоно
    raw = len({x[0] for x in hits})                               # R40-1: шүүлтээс өмнөх нийтлэлийн тоо («уншигдсан» эсэх)
    by = {}                                                       # R40-1: ID → {link, title, start, end}
    for nid, link, t, s, e in hits:                               # R40-1: нэг нийтлэлд зураг + гарчиг гэх мэт хэд хэдэн холбоос байдаг
        b = by.setdefault(nid, {"link": link, "title": "", "start": s, "end": e})   # R44-1: анхны холбоосын эхлэлийг ч хадгална
        if len(t) > len(b["title"]):                              # R40-1: хамгийн урт текстийг гарчиг гэж үзнэ
            b["title"] = t
        b["end"] = e                                              # R40-1: энэ нийтлэлийн сүүлчийн холбоосын төгсгөл
    flat = re.sub(r"<[^>]*>|&(?:nbsp|#160|#xa0|ensp|emsp|thinsp);", lambda m: " " * len(m.group()), text, flags=re.I)   # R44-1: таг, зайны entity-г ижил урттай зайгаар солино (байрлал таарна)
    pats = cfg["date"] if isinstance(cfg["date"], list) else [cfg["date"]]   # R43-1: нэг эсвэл хэд хэдэн огнооны хэлбэр
    kinds = cfg.get("date_kind") or ["огноо"] * len(pats)        # R44-1: хэлбэр бүрийн нэр (оношлогоонд)
    D, seen = [], set()                                           # R44-1: хуудасны бүх огноо; давхар таарсан байрлал
    for p, kd in zip(pats, kinds):                                # R44-1: хэлбэр бүрээр
        for m in re.finditer(p, flat):                            # R43-1: тухайн хэлбэрийн бүх огноо
            if m.start() in seen:                                 # R44-1: өөр хэлбэрт аль хэдийн таарсан
                continue
            seen.add(m.start())
            D.append((m.start(), m.end(), m.groups(), kd))        # R44-1: байрлал, бүлгүүд, хэлбэрийн нэр
            diag[kd] = diag.get(kd, 0) + 1                        # R44-1: хэлбэр тус бүрийн тоо
    D.sort(key=lambda x: x[0])                                    # R43-1: байрлалаар
    order = sorted(by, key=lambda k: by[k]["start"])              # R40-1: хуудсан дээрх дараалал
    # R44-1: нийтлэл бүрийн «өөрийн хэсэг» = өмнөх өөр нийтлэлийн холбоосын төгсгөлөөс дараагийн өөр нийтлэлийн холбоосын эхлэл хүртэл.
    # Огноог хамгийн ойр (зайгүй тэмдэгтээр) нийтлэлд нь нэг нэгээр ононо → огноо гарчгийн өмнө ч, дараа ч, холбоос дотор ч байсан ажиллана.
    pairs = []                                                    # R44-1: (зай, нийтлэл, огнооны индекс)
    for nid in order:                                             # R44-1: нийтлэл бүрээр
        b = by[nid]
        lo = max([0, b["start"] - 1500] + [e for (x, _, _, _, e) in hits if x != nid and e <= b["start"]])   # R44-1: өмнөх өөр нийтлэлийн холбоосоос хойш
        hi = min([len(text), b["end"] + 3000] + [s for (x, _, _, s, _) in hits if x != nid and s >= b["end"]])   # R44-1: дараагийн өөр нийтлэлийн холбоос хүртэл
        b["lo"], b["hi"] = lo, hi                                 # R44-1: гарчиг хайхад ч ашиглана
        for j, (ds, de, _, _) in enumerate(D):                    # R44-1: энэ хэсэгт орсон огноо
            if ds < lo or de > hi:
                continue
            if b["start"] <= ds and de <= b["end"]:               # R44-1: огноо нийтлэлийн холбоос дотор
                dist = (0, 0)
            elif ds >= b["end"]:                                  # R44-1: огноо холбоосын дараа — модны алхам, дараа нь тэмдэгтийн зай
                dist = (_tree(text, b["end"], ds), _ink(flat, b["end"], ds))
            else:                                                 # R44-1: огноо холбоосын өмнө
                dist = (_tree(text, de, b["start"]), _ink(flat, de, b["start"]))
            pairs.append((dist, b["start"], nid, j))
    got, used = {}, set()                                         # R44-1: нийтлэл → огноо; оногдсон огноо (нэг огноог хоёр нийтлэл авахгүй)
    for dist, _, nid, j in sorted(pairs):                         # R44-1: хамгийн ойроос нь
        if nid in got or j in used:
            continue
        got[nid] = D[j]; used.add(j)
    H = [(m.start(), m.end(), clean(m.group(1))) for m in re.finditer(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]\s*>", text, re.S | re.I)]   # R44-1: гарчгийн таг (холбоосын текст «Дэлгэрэнгүй» байвал)
    diag.update({"html_bytes": len(text.encode("utf-8", "ignore")),   # R44-1: хуудасны хэмжээ
                 "link_in_text": len(re.findall(cfg["link"], text)),   # R44-1: текстэд (JS/JSON дотор ч) холбоосын хэв таарсан тоо
                 "link_a": len(hits), "link_ids": raw,            # R44-1: <a href>-д таарсан ба ялгаатай ID
                 "dated": len(got),                               # R44-1: огноо оногдсон нийтлэл
                 "first_links": [urlparse(by[k]["link"]).path for k in order[:2]],   # R44-1: эхний 2 холбоосын зам
                 "first_dates": [re.sub(r"\s+", " ", flat[d[0]:d[1]]).strip()[:40] for d in D[:2]],   # R44-1: эхний 2 огнооны мөр
                 "year_hits": len(re.findall(r"(?<!\d)20[2-3]\d(?!\d)", flat)),   # R44-1: «20xx» он хэдэн удаа (огноо хэлбэр таараагүй эсэхийг мэдэх)
                 "sar_hits": len(re.findall(r"[СсCc][аa][рp](?![а-яөүёa-z])|[СсCc][аa][рp]ын", flat))})   # R44-1: «сар/сарын» хэдэн удаа
    why = diag.setdefault("drop", {})                             # R44-1: хасагдсан шалтгаан → тоо
    drop = lambda k: why.__setitem__(k, why.get(k, 0) + 1)        # R44-1: нэгээр нэмнэ
    out = []                                                      # R40-1: үр дүн
    for nid in order:                                             # R40-1: нийтлэл бүрээр
        b, dm = by[nid], got.get(nid)                             # R40-1: нийтлэлийн мэдээлэл, оногдсон огноо
        if not dm:                                                # R40-1: огноогүй бол шинэ эсэхийг мэдэхгүй → зохиохгүй, алгасна (цэсний холбоос энд хасагдана)
            drop("огноогүй"); continue
        try:
            g = list(dm[2][:5]) + [None] * (5 - len(dm[2][:5]))   # R43-1: он, сар, өдөр, цаг, минут (байхгүйг None)
            y, d, hh, mi = (int(v) if v else 0 for v in [g[0], g[2], g[3], g[4]])   # R40-1: он, өдөр, цаг, минут
            dt = datetime(y, _month(g[1]), d, hh, mi, tzinfo=UB)  # R44-1: сар — тоо эсвэл Ром (кирилл ч); сайтын цагийг УБ цаг гэж үзнэ
        except (ValueError, TypeError):                           # R40-1: буруу огноо (танихгүй Ром тоо → 0 сар → ValueError)
            drop("буруу огноо"); continue
        t = b["title"]                                            # R40-1: гарчиг
        if not good_title(t):                                     # R44-1: холбоосын текст гарчиг биш («Дэлгэрэнгүй» г.м.) → өөрийн хэсгийн хамгийн ойр <h*>
            cand = [(abs(hs - b["start"]), ht) for hs, he, ht in H if hs >= b["lo"] and he <= b["hi"] and good_title(ht)]   # R44-1: зөвхөн энэ нийтлэлийн хэсэгт
            t = min(cand)[1] if cand else t                       # R44-1: олдвол түүнийг
        if dt < NOW - timedelta(days=30):                         # R40-1: хуучин
            drop("30 хоногоос хуучин"); continue
        if dt > NOW + timedelta(days=2):                          # R40-1: ирээдүйн огноо (буруу таарсан)
            drop("ирээдүйн огноо"); continue
        if not good_title(t):                                     # R40-1: мэдээ биш гарчиг
            drop("гарчиг биш"); continue
        if dom in FILTER and not is_official(t):                  # R40-1: шүүлттэй эх бол төрийн байгууллагын тухай эсэх
            drop("төрийн байгууллагын тухай биш"); continue
        if not html_link_ok(b.get("link"), src, dom):             # R45-1: бүтэн https албан холбоосгүй мэдээг эх сурвалжгүй харуулахгүй → хаяна
            drop("холбоосгүй"); continue
        hid = hashlib.sha1((dom + "|" + t.lower()).encode()).hexdigest()[:12]   # R40-1: RSS-тэй ижил ID (гарчгаар давхардлыг илрүүлнэ)
        out.append({"id": hid, "title": t, "link": b["link"], "src": src, "dom": dom, "date": dt.isoformat(timespec="minutes"),
                    "areas": areas_of(t), "desc": ""})            # R40-1: RSS-ийн мөртэй ижил бүтэц
        if g[3] is None:                                          # R44-2: хуудсанд цаг бичээгүй (00:00 нь орлуулга)
            out[-1]["time_unknown"] = True                        # R44-2: хуудас цагийг харуулахгүй
        mb_note(out[-1])                                          # R44-2: Монголбанкны хурлын дугаарын тайлбар
    return out, raw


def html_note(dg):
    """R44-1: HTML жагсаалт 0 мэдээ өгөхөд news.json-ийн `skip`-д үлдээх товч оношлогоо (тоо + эхний 2 холбоос/огноо; хуудасны өөр текстгүй)."""
    kinds = ", ".join(f"{k} {v}" for k, v in dg.items() if isinstance(v, int) and k not in
                      ("html_bytes", "link_in_text", "link_a", "link_ids", "dated", "year_hits", "sar_hits")) or "0"   # R44-1: хэлбэр тус бүрийн огноо
    s = (f"HTML {dg.get('html_bytes', 0)} байт; холбоос: текстэд {dg.get('link_in_text', 0)}, <a>-д {dg.get('link_a', 0)} "
         f"(ялгаатай {dg.get('link_ids', 0)}); огноо: {kinds}; огноотой холбоос {dg.get('dated', 0)}; "
         f"«20xx» {dg.get('year_hits', 0)}, «сар» {dg.get('sar_hits', 0)}")   # R44-1: үндсэн тоо
    if dg.get("drop"):                                            # R44-1: хасагдсан шалтгаан
        s += "; хасагдсан: " + ", ".join(f"{k} {v}" for k, v in sorted(dg["drop"].items(), key=lambda x: -x[1]))
    s += f"; эхний холбоос: {', '.join(dg.get('first_links') or []) or '—'}; эхний огноо: {', '.join('«' + x + '»' for x in dg.get('first_dates') or []) or '—'}"   # R44-1: эхний 2
    return s[:480]                                                # R44-1: news.json-д хэт урт биш


def robots_ok(url):
    """R40-1: robots.txt тухайн хуудсыг манай ботод зөвшөөрч буй эсэх → (зөвшөөрсөн эсэх, тайлбар). Уншиж чадахгүй бол болгоомжлон алгасна."""
    p = urlparse(url)                                             # R40-1: URL задлана
    try:
        r = requests.get(f"{p.scheme}://{p.netloc}/robots.txt", headers=UA, timeout=TIMEOUT)   # R40-1: нэг л оролдлого
    except Exception as e:                                        # R40-1: холболтын алдаа
        return False, f"robots.txt {type(e).__name__}"           # R40-1: шалгаж чадаагүй → татахгүй
    if not host_ok(r.url, {re.sub(r"^www\.", "", p.hostname or "")}):   # S40-1.3: robots.txt өөр домэйн руу шилжүүлсэн → шалгаж чадаагүй гэж үзнэ
        return False, f"robots.txt өөр домэйн руу шилжүүлсэн ({urlparse(r.url).hostname})"
    if r.status_code in (401, 403):                               # R40-1: robots.txt-ийг хүртэл хаасан → бүгдийг хориглосон гэж үзнэ
        return False, f"robots.txt HTTP {r.status_code}"
    if r.status_code >= 500:                                      # R40-1: серверийн алдаа → түр хориг гэж үзнэ
        return False, f"robots.txt HTTP {r.status_code}"
    if not r.ok:                                                  # R40-1: 404 г.м. — robots.txt байхгүй = хязгаарлалтгүй (стандарт)
        return True, None
    rp = robotparser.RobotFileParser()                            # R40-1: стандарт сангийн задлагч
    rp.parse(r.text.splitlines())                                 # R40-1: дүрмийг уншина
    ok = rp.can_fetch(ROBOTS_AGENT, url)                          # S40-1.5: «makro-nom» токеноор (бүтэн UA өгвөл задлагч «mozilla»-г л авдаг)
    return ok, None if ok else "robots.txt хориглосон"            # R40-1: үр дүн


def fetch_html_list(src, dom):
    """R40-1: HTML жагсаалтаас татна → (мэдээ, төлөв) эсвэл (None, алдаа). Хуудас өөрчлөгдсөн ч уналгүй алдааг буцаана."""
    cfg = HTML_LISTS.get(src)                                     # R40-1: энэ эхэд HTML жагсаалт тохируулсан эсэх
    if not cfg:                                                   # R40-1: тохируулаагүй
        return None, None
    host = urlparse(cfg["url"]).netloc                            # R40-1: логт харуулах домэйн
    try:
        ok, why = robots_ok(cfg["url"])                           # R40-1: эхлээд robots.txt
        if not ok:                                                # R40-1: хориглосон/шалгаж чадаагүй → тойрохгүй
            return None, f"{host} HTML: {why}"
        r = requests.get(cfg["url"], headers=UA, timeout=TIMEOUT)  # R40-1: нэг л оролдлого (давталтгүй)
        if not r.ok:                                              # R40-1: HTTP алдаа (403 бот хориг г.м.)
            return None, f"{host} HTML HTTP {r.status_code}"
        if not host_ok(r.url, allowed_doms(src, dom)):            # S40-1.3: redirect-ийн эцсийн домэйн албан биш → хаяна
            return None, f"{host} HTML: өөр домэйн руу шилжүүлсэн ({urlparse(r.url).hostname})"
        dg = {}                                                   # R44-1: оношлогоо
        L, raw = parse_html_list(r.text, src, dom, cfg, diag=dg)  # R40-1: задлана
        n0 = len(L)                                               # R44-1: домэйн шүүлтээс өмнөх тоо
        L = [n for n in L if host_ok(n["link"], allowed_doms(src, dom))]   # S40-1.3: нийтлэлийн холбоос албан домэйнд байгааг л үлдээнэ
        if n0 > len(L):                                           # R44-1: өөр домэйны холбоос хасагдсан бол оношлогоонд
            dg.setdefault("drop", {})["холбоос өөр домэйн"] = n0 - len(L)
        if not raw:                                               # R40-1: нийтлэлийн холбоос 0 → загвар өөрчлөгдсөн эсвэл хориг/CAPTCHA хуудас
            return None, f"{host} HTML: нийтлэлийн холбоос олдсонгүй ({html_note(dg)})"   # R44-1: хэмжээ, огнооны тоо ч
        return L, {"via": "html", "ok": True, "err": None, "url": cfg["url"],
                   "skip": None if L else html_note(dg)}          # R44-1: уншигдсан ч 0 мэдээ → шалтгааныг news.json-ийн skip-д
    except Exception as e:                                        # R40-1: ямар ч алдаа ажиллагааг зогсоохгүй
        return None, f"{host} HTML {type(e).__name__}"


def fetch_source(src, dom, feeds):
    """Нэг эх сурвалжаас мэдээ татна → (мэдээ, төлөв). Төлөв: via (rss|google|html|None), ok (эх уншигдсан эсэх), err (алдааны товч)."""
    errs = []                                                     # оролдлого бүрийн алдаа
    for feed in feeds or []:                                      # 1) албан сайтын өөрийн RSS-ууд (гадаадын IP-г хаадаг бол алдаа өгнө — тойрохгүй)
        try:
            r = requests.get(feed, headers=UA, timeout=TIMEOUT)   # хүсэлт
            if not r.ok:                                          # HTTP алдаа (403, 404 …)
                errs.append(f"{urlparse(feed).netloc} HTTP {r.status_code}"); continue
            if not host_ok(r.url, allowed_doms(src, dom)):        # S40-1.3: redirect-ийн эцсийн домэйн албан биш → хаяна
                errs.append(f"{urlparse(feed).netloc} өөр домэйн руу шилжүүлсэн ({urlparse(r.url).hostname})"); continue
            n_raw = rss_items(r.content)                          # шүүлтээс өмнөх мөрийн тоо
            if n_raw is None:                                     # RSS биш хариу
                errs.append(f"{urlparse(feed).netloc} RSS биш хариу"); continue
            why = {}                                              # R42-2: хасагдсан шалтгаан
            L = parse_rss(r.content, src, dom, why=why)           # 30 хоног, гарчиг, төрийн байгууллагын шүүлттэй мэдээ
            if L or n_raw:                                        # RSS уншигдсан (шүүлтээр 0 үлдсэн ч эх ажиллаж байна)
                return L, {"via": "rss", "ok": True, "err": None, "url": feed, "skip": skip_note(n_raw, why)}   # R42-2: 0 ирсэн шалтгаан
            errs.append(f"{urlparse(feed).netloc} хоосон RSS")    # мөргүй RSS → дараагийн хувилбар
        except Exception as e:
            errs.append(f"{urlparse(feed).netloc} {type(e).__name__}")   # холболтын алдаа (токен, нууц хэвлэгдэхгүй)
    for hl, gl, ceid in GN_EDITIONS:                              # 2) Google News: зөвхөн тухайн албан домэйны мэдээ (хувилбар бүрээр)
        try:
            url = f"https://news.google.com/rss/search?q={quote('site:' + dom)}+when:14d&hl={hl}&gl={gl}&ceid={quote(ceid)}"   # сүүлийн 14 хоног
            r = requests.get(url, headers=UA, timeout=TIMEOUT)    # хүсэлт
            if not r.ok:                                          # HTTP алдаа
                errs.append(f"Google News {ceid} HTTP {r.status_code}"); continue
            if not host_ok(r.url, {GN_HOST}):                     # S40-1.3: Google News-ээс өөр домэйн руу шилжүүлсэн (зөвшөөрлийн хуудас г.м.) → хаяна
                errs.append(f"Google News {ceid} өөр домэйн руу шилжүүлсэн ({urlparse(r.url).hostname})"); continue
            why = {}                                              # R42-2: хасагдсан шалтгаан
            L = parse_rss(r.content, src, dom, via_google=True, why=why)   # домэйн шүүлттэй
            if L:                                                 # тухайн домэйны мэдээ олдвол
                return L, {"via": "google", "ok": True, "err": None, "url": None}
            errs.append(f"Google News {ceid}: {dom}-ийн мэдээ 0 ({skip_note(rss_items(r.content), why)})")   # R42-2: хариу хоосон уу, шүүлтээр хасагдсан уу
        except Exception as e:                                    # нэг эх алдаатай бол бусдыг үргэлжлүүлнэ
            errs.append(f"Google News {ceid} {type(e).__name__}")
    L, inf = fetch_html_list(src, dom)                            # R40-1: 3) албан сайтын HTML мэдээний жагсаалт (тохируулсан эхэд)
    if L is not None:                                             # R40-1: жагсаалт уншигдсан
        if errs:                                                  # R40-1: өмнөх алхмуудын алдааг логт үлдээнэ
            print("ℹ", src, "HTML жагсаалтаар:", "; ".join(errs), file=sys.stderr)
        return L, inf                                             # R40-1: via = "html"
    if inf:                                                       # R40-1: HTML алхам алдаатай бол алдааны жагсаалтад нэмнэ
        errs.append(inf)
    print("⚠", src, "; ".join(errs), file=sys.stderr)             # лог (Actions-д)
    return [], {"via": None, "ok": False, "err": "; ".join(errs)[:500], "url": None}   # R42-2: шалтгаан нэмэгдсэн тул 500 тэмдэгт


def tg_send(text):
    """Telegram руу илгээнэ (токен зөвхөн GitHub Secrets-д; alerts.py-тэй ижил чатууд)."""
    tok = os.getenv("TELEGRAM_BOT_TOKEN")                         # ботын токен
    chats = [c.strip() for c in (os.getenv("TELEGRAM_CHAT_ID", "") + "," + os.getenv("TELEGRAM_GROUP_ID", "")).split(",") if c.strip()]
    if not tok or not chats:
        print("Telegram тохируулаагүй — алгаслаа")
        return False
    ok = False
    for chat in chats:
        try:
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": False}, timeout=30)
            ok = ok or r.ok
            print("Telegram", "OK" if r.ok else f"алдаа {r.status_code}")
        except Exception as e:
            print("Telegram алдаа:", type(e).__name__, file=sys.stderr)   # токен хэвлэгдэхгүйн тулд зөвхөн төрөл
    return ok


def tg_text(n):
    """Нэг мэдээний Telegram мессеж: гарчиг, эх, огноо, шууд холбоос, нөлөөлөх хүрээ."""
    A = {a[0]: a for a in AREAS}                                  # түлхүүр → хүрээ
    imp = "\n".join(f"  {A[k][1]} — {A[k][2]}" for k in n["areas"]) or "  (ангилал олдсонгүй)"   # нөлөөлөх хүрээ
    return (f"📰 {n['title']}\n🏛 {n['src']} · {n['date'][:16].replace('T', ' ')}\n🔗 {n['link']}\n\n"
            f"📊 Нөлөөлж болох хүрээ (түлхүүр үгийн автомат ангилал):\n{imp}\n\nБүх мэдээ: {SITE}")


def main():
    send = "--no-send" not in sys.argv                            # илгээх эсэх
    old = json.load(open(NP, encoding="utf-8")) if os.path.exists(NP) else {"items": [], "sent": []}
    first = not old.get("items")                                  # анх удаа бол хуучин мэдээг илгээхгүй (спамгүй)
    have = {n["id"]: n for n in old.get("items", [])}             # өмнө хадгалсан
    got, stat, info = [], {}, {}
    for src, dom, feeds in SOURCES:
        L, inf = fetch_source(src, dom, feeds)                    # эх бүрээс (мэдээ, төлөв)
        stat[src], info[src] = len(L), inf
        inf["ids"] = [n["id"] for n in L]                         # R39: энэ удаа ирсэн мэдээний ID (n_ok тоолоход)
        got += L
    minfo = {}                                                    # R41-1: албан бус хэвлэлийн төлөв (албан эхийн stat/info-д оруулахгүй)
    for src, dom, feeds in MEDIA_SOURCES:                         # R41-1: албан бус хэвлэл бүрээр
        L, inf = fetch_source(src, dom, feeds)                    # R41-1: ижил татагч (RSS → Google News site: → HTML)
        L = [media_mark(n) for n in L if n.get("areas")]          # R41-1: эдийн засгийн хүрээ (AREAS) олдсоныг л авч, media гэж тэмдэглэнэ
        inf["ids"], inf["count"] = [n["id"] for n in L], len(L)   # R41-1: энэ удаа ирсэн ID, тоо
        minfo[src] = inf                                          # R41-1: хадгална
        got += L                                                  # R41-1: нийт жагсаалтад (media: true тэмдэгтэй)
    for n in got:                                                 # шинэ мэдээг нэмнэ (хуучны ангиллыг шинэ дүрмээр шинэчилнэ)
        have[n["id"]] = {**have.get(n["id"], {}), **n}
    items = cap_items(have.values())                              # R41-1: албан ≤ KEEP, албан бус хэвлэл ≤ MEDIA_MAX (тусдаа хязгаар)
    items = recheck(items)                                        # шинэ нь эхэндээ; хуучин мэдээг шинэ шүүлтүүрээр тэмдэглэнэ (устгахгүй)
    sent = set(old.get("sent", []))                               # илгээсэн ID-ууд
    new = [n for n in items if n["id"] not in sent and not n.get("off") and not n.get("media")]   # илгээгээгүй (албан бус тэмдэгтэй, албан бус хэвлэлийг Telegram-д илгээхгүй)
    if first:                                                     # анхны ажиллагаа: бүгдийг «илгээсэн» гэж тэмдэглээд зогсоно
        sent |= {n["id"] for n in new}; new = []
    fresh = (NOW - timedelta(days=2)).isoformat()                 # 2 хоногоос хуучин мэдээг илгээхгүй (шуурхай биш)
    sent |= {n["id"] for n in new if n["date"] < fresh}           # хуучныг шууд «илгээсэн» гэж тэмдэглэнэ
    for n in sorted([n for n in new if n["date"] >= fresh], key=lambda n: n["date"])[-SEND_MAX:]:   # шинэ хэдийг л илгээнэ
        if send and tg_send(tg_text(n)):
            sent.add(n["id"])
    out = {"updated": NOW.isoformat(timespec="minutes"), "sources": source_rows(old, items, stat, info),
           "areas": [{"k": k, "n": lab, "who": who, "tab": tab} for k, lab, who, tab, _ in AREAS],
           "note": "Нөлөөллийн хүрээ = гарчиг, тайлбар дахь түлхүүр үгийн автомат ангилал (дүгнэлт, үнэлгээ биш).",
           "items": items, "sent": sorted(sent & {n["id"] for n in items})}
    out.update(source_summary(out["sources"]))                    # R37-1: хэдэн эх уншигдсан (толгойд бодит төлөв)
    out["media_sources"] = media_rows(old, items, minfo)          # R41-1: албан бус хэвлэлийн төлөв — sources_ok/delivered/empty-д оролцохгүй
    out["media_note"] = MEDIA_NOTE                                # R41-1: сайтад харуулах тайлбар
    json.dump(out, open(NP, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("Мэдээ:", len(items), "· эх:", stat, "· шинэ:", len(new))


MEDIA_NOTE = "Албан бус хэвлэл (Bloomberg TV Mongolia) — албан эх сурвалж биш; албан мэдээний тоо, сайтын тоо, тооцоонд оруулаагүй."   # R41-1: тайлбар


def media_mark(n):
    """R41-1: Мэдээг албан бус хэвлэл гэж тэмдэглэнэ (off биш — off нь алдаатай/албан бус болсон албан мэдээнд)."""
    n["media"] = True                                             # R41-1: сайт, QA-ийн гэрээ: item.media === true
    n["kind"] = MEDIA_KIND                                        # R41-1: «албан бус хэвлэл»
    return n                                                      # R41-1: ижил объект


def cap_items(vals):
    """R41-1: Албан мэдээг KEEP, албан бус хэвлэлийг MEDIA_MAX хүртэл (шинэ нь эхэндээ) — хоёр хязгаар бие биеэ шахахгүй."""
    S = sorted(vals, key=lambda n: n["date"], reverse=True)       # R41-1: шинэ нь эхэнд
    med = {d for _, d, _ in MEDIA_SOURCES}                        # R41-1: албан бус хэвлэлийн домэйнүүд
    off_ = [n for n in S if not (n.get("media") or n.get("dom") in med)][:KEEP]   # R41-1: албан мэдээ
    m_ = [n for n in S if n.get("media") or n.get("dom") in med][:MEDIA_MAX]   # R41-1: албан бус хэвлэл (≤10)
    return sorted(off_ + m_, key=lambda n: n["date"], reverse=True)   # R41-1: нэг жагсаалт, огноогоор


def media_rows(old, items, minfo):
    """R41-1: Албан бус хэвлэлийн төлөв: name, dom, ok, delivered, n_ok, count, via, err, url, last_ok, last_item, kind — албан эхийн тоонд ордоггүй."""
    prev = {s.get("name"): s for s in old.get("media_sources", [])}   # R41-1: өмнөх төлөв
    keep = {n["id"] for n in items if n.get("media") and not n.get("off")}   # R41-1: хадгалсан, off биш албан бус мэдээ
    rows = []                                                     # R41-1: үр дүн
    for src, dom, _ in MEDIA_SOURCES:                             # R41-1: эх бүрээр
        p, inf = prev.get(src, {}), minfo.get(src)                # R41-1: өмнөх ба одоогийн төлөв
        if inf is None:                                           # R41-1: --recheck (сүлжээгүй) — өмнөхийг хадгална
            inf = {"ok": p.get("ok", False), "via": p.get("via"), "err": p.get("err"), "url": p.get("url"),
                   "ids": p.get("run_ids", []), "count": p.get("count", 0)}   # R41-1: өмнөх утга (байхгүй бол хоосон)
            last_ok = p.get("last_ok")                            # R41-1: өмнөх амжилтын цаг
        else:                                                     # R41-1: энэ удаагийн татлага
            last_ok = NOW.isoformat(timespec="minutes") if inf["ok"] else p.get("last_ok")   # R41-1: амжилтгүй бол өмнөхийг үлдээнэ
        n_ok = sum(1 for i in inf.get("ids") or [] if i in keep)  # R41-1: сүүлийн татлагын off биш мэдээ
        mine = [n["date"] for n in items if n.get("dom") == dom and n.get("media") and not n.get("off")]   # R41-1: хадгалсан мэдээний огноо
        rows.append({"name": src, "dom": dom, "kind": MEDIA_KIND, "ok": bool(inf.get("ok")), "delivered": bool(n_ok), "n_ok": n_ok,
                     "count": inf.get("count", 0), "via": inf.get("via"), "err": inf.get("err"), "url": inf.get("url"),
                     "last_ok": last_ok, "last_item": max(mine) if mine else None, "kept": len(mine),   # R41-1: албан эхийн мөртэй төстэй талбарууд
                     "run_ids": list(inf.get("ids") or [])})      # R41-1: дараагийн recheck-д
    return rows


def recheck(items):
    """R37-4: Хадгалсан мэдээг шинэ шүүлтүүрээр дахин шалгана — албан бус болсныг УСТГАХГҮЙ, `off: true` + `off_why` гэж тэмдэглэнэ (сайт нууж болно)."""
    for n in items:                                               # мэдээ бүрээр
        n["areas"] = areas_of(n.get("title", "") + " " + n.get("desc", ""))   # нөлөөллийн хүрээг шинэ дүрмээр
        gn_mark(n)                                                # S40-1.4: хадгалсан Google-ийн холбоосыг тэмдэглэнэ (устгахгүй)
        mb_note(n)                                                # R44-2: Монголбанкны «мэдэгдэл - YYYY-NN» тайлбар
        if n.get("src") in HTML_LISTS and not n.get("media") and re.search(r"T00:00(?::00)?(?:[+-]\d\d:\d\d|Z)?$", n.get("date") or ""):   # R44-2: хадгалсан HTML мэдээ 00:00 = цаг тодорхойгүй (задлагч цаггүй огноонд 0:00 тавьдаг)
            n["time_unknown"] = True                              # R44-2: тэмдэглэнэ (огноог өөрчлөхгүй)
        is_media = n.get("media") or n.get("dom") in {d for _, d, _ in MEDIA_SOURCES}   # R41-1: албан бус хэвлэлийн мэдээ эсэх
        if is_media:                                              # R41-1: албан бус хэвлэл — is_official/FILTER шүүлт хамаарахгүй
            media_mark(n)                                         # R41-1: media, kind тэмдгийг баталгаажуулна
        if not good_title(n.get("title", "")):                    # R39-1: хадгалсан мэдээний гарчиг нь зөвхөн сайтын нэр / «- …» бол
            n["off"] = True                                       # R39-1: устгахгүй, мэдээ биш гэж тэмдэглэнэ
            n["off_why"] = "Гарчиггүй — зөвхөн сайтын нэр (Google News-ийн хоосон мөр)"   # R39-1: шалтгаан
        elif is_media and not n["areas"]:                         # R41-1: албан бус хэвлэл, эдийн засгийн хүрээ олдоогүй
            n["off"] = True                                       # R41-1: устгахгүй, тэмдэглэнэ
            n["off_why"] = "Эдийн засгийн хүрээ олдсонгүй (албан бус хэвлэл)"   # R41-1: шалтгаан
        elif n.get("dom") in FILTER and not is_official(n.get("title", "") + " " + n.get("desc", "")):   # шүүлттэй эх, төрийн байгууллагын тухай биш
            n["off"] = True                                       # албан бус гэж тэмдэглэнэ
            n["off_why"] = ("Гадаад улсын элчин сайдын яамны мэдээ — Монголын төрийн байгууллага биш" if re.search(FOREIGN, (n.get("title", "") + " " + n.get("desc", "")).lower())
                            else "Төрийн байгууллагын шийдвэр, мэдээлэл биш")   # шалтгаан
        else:                                                     # албан хэвээр
            n.pop("off", None); n.pop("off_why", None)            # өмнөх тэмдгийг арилгана
    return items


def source_rows(old, items, stat, info):
    """R37-1: Эх бүрийн бодит төлөв: n (нэр), dom, count (энэ удаа), ok, via, err, last_ok (сүүлд амжилттай уншсан цаг — хуучнаас үлдээнэ), last_item (хамгийн сүүлийн мэдээний огноо)."""
    prev = {s.get("n"): s for s in old.get("sources", [])}        # өмнөх ажиллагааны төлөв
    rows = []
    off = {n["id"] for n in items if n.get("off")}                # R39: албан бус/хоосон гэж тэмдэглэсэн мэдээний ID
    have = {n["id"] for n in items}                               # R39: хадгалагдсан мэдээний ID
    for src, dom, feeds in SOURCES:                               # тохируулсан эх бүрээр
        p, inf = prev.get(src, {}), info.get(src)                 # өмнөх ба одоогийн төлөв
        ids = inf.get("ids") if inf is not None else p.get("run_ids")   # R39: сүүлийн татлагаар ирсэн ID (recheck-д өмнөхөөс)
        if inf is None:                                           # --recheck: сүлжээгүй — өмнөх төлөвийг хадгална
            ok = p.get("ok", p.get("count", 0) > 0)               # хуучин бүтэцд ok алга бол count > 0-оор
            inf = {"ok": ok, "via": p.get("via"), "err": p.get("err"), "url": p.get("url"), "skip": p.get("skip")}   # R42-2: skip-ийг хадгална
            cnt = p.get("count", 0)                               # өмнөх тоо
            last_ok = p.get("last_ok", old.get("updated") if ok else None)   # ok байсан бол тэр ажиллагааны цаг
        else:                                                     # энэ удаагийн татлага
            cnt = stat.get(src, 0)                                # энэ удаа авсан мэдээ
            last_ok = NOW.isoformat(timespec="minutes") if inf["ok"] else p.get("last_ok")   # амжилтгүй бол өмнөх амжилтын цагийг үлдээнэ
        mine = [n["date"] for n in items if n.get("dom") == dom and not n.get("off")]   # энэ эхийн (албан) мэдээний огноо
        if ids is not None:                                       # R39: ID-ийн жагсаалт байвал
            n_ok = sum(1 for i in ids if i in have and i not in off)   # R39: off биш (жинхэнэ албан) мэдээний тоо
        else:                                                     # R39: хуучин бүтэц — ID хадгалаагүй
            n_ok = 0 if cnt == 0 else None                        # R39: 0 ирсэн бол 0, эс бол тодорхойгүй (зохиохгүй)
        rows.append({"n": src, "dom": dom, "count": cnt, "ok": bool(inf["ok"]), "via": inf.get("via"), "err": inf.get("err"),
                     "url": inf.get("url"), "last_ok": last_ok, "last_item": max(mine) if mine else None,
                     "skip": inf.get("skip"),                     # R42-2: RSS уншигдсан ч 0 ирсэн шалтгаан (мөрийн тоо, шүүлт)
                     "kept": len(mine),                           # kept = хадгалагдсан (30+ хоногийн) албан мэдээний тоо
                     "n_ok": n_ok,                                # R39: сүүлийн татлагын off биш мэдээний тоо (None = тодорхойгүй)
                     "delivered": bool(n_ok),                     # R39: «ирүүлсэн» = ≥1 off биш мэдээ (ok = зөвхөн уншигдсан)
                     "run_ids": list(ids or [])})                 # R39: сүүлийн татлагын ID (дараагийн recheck-д)
    return rows


def source_summary(rows):
    """R37-1: Толгойн мөрөнд: хэдэн эх уншигдсан, аль нь уншигдаагүй."""
    return {"sources_ok": sum(1 for s in rows if s["ok"]), "sources_total": len(rows),   # уншигдсан / нийт эх
            "sources_failed": [s["n"] for s in rows if not s["ok"]],   # уншигдаагүй эхийн нэрс
            "sources_delivered": sum(1 for s in rows if s.get("delivered")),   # R39: ≥1 албан мэдээ ирүүлсэн эхийн тоо
            "sources_empty": [s["n"] for s in rows if s["ok"] and not s.get("delivered")],   # R39: уншигдсан ч албан мэдээ 0 эхүүд
            "sources_note": "ok = эх сайт/RSS энэ удаа уншигдсан эсэх; n_ok = энэ удаа ирсэн, off биш (албан) мэдээ; delivered = n_ok ≥ 1 («ирүүлсэн»); count = энэ удаа авсан мэдээ (off-той); last_ok = сүүлд амжилттай уншсан цаг; last_item = хадгалсан хамгийн сүүлийн мэдээний огноо."}


def recheck_only():
    """--recheck: сүлжээнд гарахгүй — хадгалсан мэдээг шинэ шүүлтүүрээр тэмдэглэж, эхийн төлвийг шинэ бүтцэд хөрвүүлнэ (updated хэвээр)."""
    old = json.load(open(NP, encoding="utf-8"))                   # одоогийн файл
    old["items"] = recheck(old.get("items", []))                  # мэдээг устгахгүй, зөвхөн тэмдэглэнэ
    old["sources"] = source_rows(old, old["items"], {}, {})       # төлвийг шинэ бүтцээр (хуучин утгаас)
    old.update(source_summary(old["sources"]))                    # нийлбэр төлөв
    old["media_sources"] = media_rows(old, old["items"], {})      # R41-1: албан бус хэвлэлийн төлөв (сүлжээгүй — өмнөхөөс эсвэл хоосон)
    old["media_note"] = MEDIA_NOTE                                # R41-1: тайлбар
    json.dump(old, open(NP, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("recheck:", sum(1 for n in old["items"] if n.get("off")), "албан бус тэмдэглэв ·", old["sources_ok"], "/", old["sources_total"], "эх ok ·", old["sources_delivered"], "эх ирүүлсэн")   # R39: ирүүлсэн эхийн тоо


def probe():
    """--probe: GitHub-ийн серверээс аль эх уншигдахыг шалгана (тоо, домэйн хэвлэнэ) — шинэ эх нэмэхийн өмнө."""
    urls = ["https://cabinet.gov.mn/feed", "https://www.cabinet.gov.mn/feed", "https://mof.gov.mn/feed", "https://www.mongolbank.mn/mn/rss",
            "https://montsame.mn/mn/rss", "https://www.parliament.mn/rss", "https://president.mn/feed", "https://www.1212.mn/mn/rss",
            "https://legalinfo.mn/mn/rss", "https://mnb.mn/rss"]
    for u in urls:                                                # шууд RSS-үүд
        try:
            r = requests.get(u, headers=UA, timeout=20)
            n = len(re.findall(rb"<item[ >]", r.content))
            print("URL", r.status_code, n, u)
            if n:                                                 # жишээ мөрүүд (огнооны хэлбэр, гарчиг)
                for it in list(ET.fromstring(r.content).iter("item"))[:4]:
                    print("   ·", (it.findtext("pubDate") or "")[:40], "|", clean(it.findtext("title"))[:90], "|", (it.findtext("link") or "")[:80])
        except Exception as e:
            print("URL ERR", type(e).__name__, u)
    for q, (hl, gl, ceid) in [(q, e) for q in ["Засгийн газар", "Монголбанк"] + ["site:" + d for _, d, _ in SOURCES] for e in GN_EDITIONS]:   # R37-1: Google News — эх бүрийн site: хайлт, хувилбар бүрээр
        try:
            r = requests.get(f"https://news.google.com/rss/search?q={quote(q)}+when:14d&hl={hl}&gl={gl}&ceid={quote(ceid)}", headers=UA, timeout=20)
            root = ET.fromstring(r.content)
            doms = {}
            for it in root.iter("item"):
                s_ = it.find("source"); d_ = urlparse(s_.get("url", "")).netloc if s_ is not None else "?"
                doms[d_] = doms.get(d_, 0) + 1
            print("GN", r.status_code, ceid, q, sorted(doms.items(), key=lambda x: -x[1])[:12])
        except Exception as e:
            print("GN ERR", q, type(e).__name__)


def selftest():
    """R40-1: --selftest: сүлжээгүй — HTML жагсаалтын задлагчийг жижиг жишээ HTML-ээр шалгана (mongolia.gov.mn-ий бүтэцтэй төстэй)."""
    d1 = (NOW - timedelta(days=1)).strftime("%Y-%m-%d 12:33:00")  # R40-1: өчигдрийн огноо (шинэ)
    d2 = (NOW - timedelta(days=3)).strftime("%Y.%m.%d")          # R40-1: цэгтэй хэлбэр
    d3 = (NOW - timedelta(days=90)).strftime("%Y-%m-%d 10:00:00")  # R40-1: хуучин (алгасагдах ёстой)
    sample = f"""<ul><li><a href="/news/news?page=2">Дараах</a></li>
<div class="item"><a href="https://mongolia.gov.mn/news/view/27965" title="Ерөнхий сайд экспортыг нэмэгдүүлэх чиглэл өглөө"><img src="x.jpg"></a>
<h2><a href="https://mongolia.gov.mn/news/view/27965">Ерөнхий сайд экспортыг нэмэгдүүлэх чиглэл өглөө</a></h2><span>{d1}</span><p>Товч</p></div>
<div class="item"><span class="date">{d2}</span><h2><a href='/news/view/27964'>Засгийн газрын хуралдаанаар төсвийн тодотголыг хэлэлцэв</a></h2></div>
<div class="item"><h2><a href="/news/view/27900">Хуучин мэдээ энэ бол гучин хоногоос өмнөх</a></h2>{d3}</div>
<div class="item"><h2><a href="/news/view/27899">Нүүр хуудас</a></h2>{d1}</div>
<a href="/about">Бидний тухай</a></ul>"""                          # R40-1: зураг+гарчиг давхар холбоос, огноо гарчгийн өмнө/дараа, хуучин, мэдээ биш
    L, raw = parse_html_list(sample, "Засгийн газар", "cabinet.gov.mn", HTML_LISTS["Засгийн газар"])   # R40-1: задлана
    got = {n["link"]: n for n in L}                               # R40-1: холбоосоор
    checks = [("түүхий нийтлэл = 4", raw == 4),                   # R40-1: цэс, хуудаслалтыг тоолохгүй
              ("үлдсэн = 2", len(L) == 2),                        # R40-1: хуучин, «Нүүр хуудас» хасагдана
              ("бүтэн холбоос", "https://mongolia.gov.mn/news/view/27964" in got),   # R40-1: харьцангуй → бүтэн
              ("огноо 12:33", got.get("https://mongolia.gov.mn/news/view/27965", {}).get("date", "").endswith("12:33+08:00")),   # R40-1: цагтай огноо
              ("цэгтэй огноо", got.get("https://mongolia.gov.mn/news/view/27964", {}).get("date", "")[:10] == d2.replace(".", "-")),   # R40-1: 2026.12.26 хэлбэр
              ("ангилал", "budget" in got.get("https://mongolia.gov.mn/news/view/27964", {}).get("areas", [])),   # R40-1: «төсөв» → budget
              ("хоосон HTML", parse_html_list("<html>CAPTCHA</html>", "Засгийн газар", "cabinet.gov.mn", HTML_LISTS["Засгийн газар"]) == ([], 0))]   # R40-1: хориг хуудас → 0
    dm = (NOW - timedelta(days=1)).strftime("%a, %d %b %Y 10:40:00 +0800")   # R41-1: өчигдрийн RSS огноо
    gn = f"""<rss><channel>
<item><title>Монголбанк бодлогын хүүг 12 хувьд хэвээр үлдээлээ - Bloomberg TV Mongolia</title><link>https://news.google.com/x1</link><pubDate>{dm}</pubDate><source url="https://bloombergtv.mn">Bloomberg TV Mongolia</source></item>
<item><title>Bloomberg TV Mongolia</title><link>https://news.google.com/x2</link><pubDate>{dm}</pubDate><source url="https://bloombergtv.mn">Bloomberg TV Mongolia</source></item>
<item><title>Өөр сайтын мэдээ ханш доллар өслөө - ikon.mn</title><link>https://news.google.com/x3</link><pubDate>{dm}</pubDate><source url="https://ikon.mn">ikon</source></item>
</channel></rss>""".encode()                                       # R41-1: Google News-ийн жишээ (жинхэнэ, зөвхөн нэр, өөр домэйн)
    M = [media_mark(n) for n in parse_rss(gn, "Bloomberg TV Mongolia", "bloombergtv.mn", via_google=True) if n.get("areas")]   # R41-1: main()-тэй ижил алхам
    R = recheck([dict(n) for n in M])                             # R41-1: recheck-ийн дараа ч media хэвээр, off биш
    rows = source_rows({}, R, {}, {})                             # R41-1: албан эхийн мөр (media орох ёсгүй)
    mrow = media_rows({}, R, {"Bloomberg TV Mongolia": {"ok": True, "via": "google", "err": None, "url": None, "ids": [n["id"] for n in M], "count": len(M)}})   # R41-1: албан бус төлөв
    checks += [("media: 1 мэдээ (нэр/өөр домэйн хасагдана)", len(M) == 1),   # R41-1: good_title + домэйн шүүлт
               ("media: тэмдэг", bool(R) and R[0].get("media") is True and R[0].get("kind") == MEDIA_KIND and not R[0].get("off")),   # R41-1: media, off биш
               ("media: гарчиг цэвэр", bool(M) and M[0]["title"] == "Монголбанк бодлогын хүүг 12 хувьд хэвээр үлдээлээ"),   # R41-1: « - Bloomberg…» хасагдана
               ("media: ангилал", bool(M) and "rate" in M[0]["areas"]),   # R41-1: AREAS ангилал
               ("media: албан тоонд ороогүй", source_summary(rows)["sources_delivered"] == 0 and all(r["kept"] == 0 for r in rows)),   # R41-1: албан эхийн тоо өөрчлөгдөхгүй
               ("media_sources мөр", mrow[0]["delivered"] and mrow[0]["n_ok"] == 1 and mrow[0]["name"] == "Bloomberg TV Mongolia"),   # R41-1: тусдаа төлөв
               ("media: хязгаар ≤10", sum(1 for n in cap_items([{**M[0], "id": str(i), "date": f"2026-12-{i % 28 + 1:02d}"} for i in range(15)] if M else []) if n.get("media")) == MEDIA_MAX)]   # R41-1: тусдаа дээд тоо
    rs = f"""<rss><channel>
<item><title>Засгийн газрын хуралдаанаар төсвийн тодотголыг хэлэлцэв</title><link>https://www.cabinet.gov.mn/a1</link><pubDate>{dm}</pubDate></item>
<item><title>Засгийн газрын хуралдаанаар хууль батлах санал гаргав</title><link>https://evil.example.com/cabinet.gov.mn</link><pubDate>{dm}</pubDate></item>
</channel></rss>""".encode()                                       # S40-1.3: шууд RSS — албан ба өөр домэйны холбоос
    D = parse_rss(rs, "Засгийн газар", "cabinet.gov.mn")         # S40-1.3: шууд RSS задлана
    g2 = f"""<rss><channel>
<item><title>Монголбанк бодлогын хүүг 12 хувьд хэвээр үлдээлээ</title><link>https://news.google.com/rss/articles/y1</link><description>&lt;a href="https://bloombergtv.mn/news/123"&gt;x&lt;/a&gt;</description><pubDate>{dm}</pubDate><source url="https://bloombergtv.mn">Bloomberg TV Mongolia</source></item>
</channel></rss>""".encode()                                       # S40-1.4: тайлбарт эх холбоос байгаа Google мөр
    G2 = parse_rss(g2, "Bloomberg TV Mongolia", "bloombergtv.mn", via_google=True)   # S40-1.4: задлана
    rp_ = robotparser.RobotFileParser()                           # S40-1.5: тусгай токены дүрмийн жишээ
    rp_.parse(["User-agent: makro-nom", "Disallow: /", "", "User-agent: *", "Allow: /"])   # S40-1.5: манай ботыг л хориглосон robots.txt
    checks += [("S1.3: өөр домэйны RSS холбоос хасагдана", [n["link"] for n in D] == ["https://www.cabinet.gov.mn/a1"]),   # S40-1.3: зөвхөн албан домэйн
               ("S1.3: host_ok дэд домэйн/хуурамч", host_ok("https://www.mnb.mn/x", {"mnb.mn"}) and not host_ok("https://mnb.mn.evil.com/", {"mnb.mn"}) and not host_ok("https://evilmnb.mn/", {"mnb.mn"})),   # S40-1.3: домэйны төгсгөлийн шалгалт
               ("S1.3: HTML домэйн зөвшөөрөгдсөн", host_ok("https://mongolia.gov.mn/news/view/1", allowed_doms("Засгийн газар", "cabinet.gov.mn"))),   # S40-1.3: mongolia.gov.mn
               ("S1.4: эх холбоос сэргээнэ", bool(G2) and G2[0]["link"] == "https://bloombergtv.mn/news/123" and not G2[0].get("gn_link")),   # S40-1.4: Google-ийн оронд эх
               ("S1.4: Google холбоос тэмдэглэнэ", bool(M) and M[0].get("gn_link") is True and M[0].get("link_note")),   # S40-1.4: эх холбоос алга → тэмдэг
               ("S1.5: makro-nom токен", not rp_.can_fetch(ROBOTS_AGENT, "https://x.mn/a") and rp_.can_fetch(UA["User-Agent"], "https://x.mn/a"))]   # S40-1.5: тусгай дүрэм таарна (бүтэн UA таардаггүй)
    W = {}                                                        # R42-2: хасагдсан шалтгааны тоолуур
    old_rs = f"""<rss><channel><item><title>Засгийн газрын хуралдаанаар төсвийг хэлэлцэв</title><link>https://www.cabinet.gov.mn/a2</link><pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate></item></channel></rss>""".encode()   # R42-2: хуучин мэдээ
    parse_rss(old_rs, "Засгийн газар", "cabinet.gov.mn", why=W)   # R42-2: задлана (30 хоногоос хуучин → тоологдоно)
    checks += [("R42-2: шалтгаан тоологдоно", W == {"30 хоногоос хуучин": 1} and skip_note(1, W) == "хариунд 1 мөр; хасагдсан: 30 хоногоос хуучин 1"),   # R42-2: skip тайлбар
               ("R42-2: RSS биш хариу", skip_note(None, {}) == "RSS биш хариу")]   # R42-2: XML биш
    r1, r2, r3 = (NOW - timedelta(days=1)), (NOW - timedelta(days=4)), (NOW - timedelta(days=200))   # R43-1: шинэ, шинэ, хуучин огноо
    RM = {v: k for k, v in ROMAN.items()}                         # R43-1: 12 → «XII»
    rom = lambda x: f"{x.year} / {RM[x.month]} сар / {x.day}"    # R43-1: Монголбанкны жагсаалтын хэлбэр
    fx = (NOW - timedelta(days=2)).strftime("%Y-%m-%d 17:40")     # R43-1: «Онцлох мэдээ»-ний хэлбэр
    mb = f"""<header><nav><ul><li><a href="/mn/r/2940">Мөнгөний бодлогын баримт бичиг үндсэн чиглэл</a></li>
<li><a href="https://www.mongolbank.mn/mn/r/2946">Санхүүгийн тогтвортой байдлын тайлан жил бүр</a></li></ul></nav></header>
<div class="featured"><a href="/mn/r/13600"><img src="f.jpg"></a><h3><a href="/mn/r/13600">Монголбанк алтны худалдан авалтын мэдээ гаргалаа</a></h3><span>{fx}</span></div>
<div class="news"><a href="https://www.mongolbank.mn/mn/r/13622">Монголбанкны Хяналтын зөвлөл хуралдлаа</a>
<div class="date"><span>{r1.year}</span> / <span>{RM[r1.month]} сар</span> / <span>{r1.day}</span></div></div>
<div class="news"><a href="/mn/r/13603">Мөнгөний бодлогын хорооны мэдэгдэл гарлаа</a><div class="date">{rom(r2)}</div></div>
<div class="news"><a href="/mn/r/13001">Хуучин мэдээ энэ бол хагас жилийн өмнөх</a><div class="date">{rom(r3)}</div></div>
<div class="news"><a href="/mn/r/13002">Буруу сартай мэдээний гарчиг энд байна</a><div class="date">{r1.year} / XIII сар / 5</div></div>
<footer><a href="/mn/r/2950">Монголбанкны тухай танилцуулга дэлгэрэнгүй</a></footer>"""   # R43-1: цэс (дээд, доод), онцлох, Ром тоот огноо (тагаар хуваагдсан ч), хуучин, буруу сар
    B, braw = parse_html_list(mb, "Монголбанк", "mongolbank.mn", HTML_LISTS["Монголбанк"])   # R43-1: задлана
    bg = {n["link"]: n for n in B}                                # R43-1: холбоосоор
    checks += [("R43-1: МБ түүхий холбоос = 8", braw == 8),       # R43-1: цэс 3 + мэдээ 5 (давхар холбоос нэг)
               ("R43-1: МБ үлдсэн = 3 (цэс, хуучин, буруу сар хасагдана)", sorted(bg) == ["https://www.mongolbank.mn/mn/r/13600", "https://www.mongolbank.mn/mn/r/13603", "https://www.mongolbank.mn/mn/r/13622"]),   # R43-1: огноогүй цэс алгасагдана
               ("R43-1: Ром сар XII→12 (тагаар хуваагдсан)", bg.get("https://www.mongolbank.mn/mn/r/13622", {}).get("date", "")[:10] == r1.strftime("%Y-%m-%d")),   # R43-1: «2026 / XII сар / 29»
               ("R43-1: Ром сар (нэг мөр)", bg.get("https://www.mongolbank.mn/mn/r/13603", {}).get("date", "")[:10] == r2.strftime("%Y-%m-%d")),   # R43-1: «2026 / XII сар / 26»
               ("R43-1: онцлох 17:40", bg.get("https://www.mongolbank.mn/mn/r/13600", {}).get("date", "") == fx.replace(" ", "T") + "+08:00"),   # R43-1: «YYYY-MM-DD 17:40»
               ("R43-1: цэсний холбоос огноо хулгайлахгүй", not any("/mn/r/29" in n["link"] for n in B)),   # R43-1: доод цэс өмнөх мэдээний огноог авахгүй
               ("R43-1: ROMAN I–XII", [ROMAN[RM[i]] for i in range(1, 13)] == list(range(1, 13)) and "XIII" not in ROMAN),   # R43-1: хөрвүүлэлт
               ("R43-1: МБ домэйн зөвшөөрөгдсөн", all(host_ok(n["link"], allowed_doms("Монголбанк", "mongolbank.mn")) for n in B) and bool(B)),   # S40-1.3: www.mongolbank.mn
               ("R43-1: МБ RSS хассан", dict((s, f) for s, _, f in SOURCES)["Монголбанк"] == [])]   # R43-1: эвдэрхий /mn/rss оролдохгүй
    t2 = mb_note({"src": "Монголбанк", "title": "Мөнгөний бодлогын хорооны мэдэгдэл - 2026-08"})   # R44-2: хурлын дугаартай гарчиг
    checks += [("R44-2: «мөнгөний бодлог» → rate", "rate" in areas_of("Мөнгөний бодлогын хорооны мэдэгдэл - 2026-08")),   # R44-2: шошго
               ("R44-2: title_note «2026 оны 8 дахь хурал», гарчиг хэвээр", t2.get("title_note") == "2026 оны 8 дахь хурал" and t2["title"] == "Мөнгөний бодлогын хорооны мэдэгдэл - 2026-08"),   # R44-2: албан гарчиг өөрчлөгдөхгүй
               ("R44-2: дэх/дахь", _ord(1) == "дэх" and _ord(4) == "дэх" and _ord(9) == "дэх" and _ord(2) == "дахь" and _ord(10) == "дахь"),   # R44-2: эгшиг зохицоо
               ("R44-2: өөр гарчиг/эхэд title_note алга", "title_note" not in mb_note({"src": "Монголбанк", "title": "Мөнгөний бодлогын хорооны мэдэгдэл гарлаа"})
                   and "title_note" not in mb_note({"src": "Засгийн газар", "title": "Мөнгөний бодлогын хорооны мэдэгдэл - 2026-08"})),   # R44-2: зөвхөн хэв маяг таарвал
               ("R44-2: цаггүй огноо → time_unknown, цагтай нь үгүй", bg.get("https://www.mongolbank.mn/mn/r/13622", {}).get("time_unknown") is True
                   and "time_unknown" not in bg.get("https://www.mongolbank.mn/mn/r/13600", {})),   # R44-2: «2026 / XII сар / 21» ↔ «17:40»
               ("R44-2: recheck 00:00 HTML мэдээг тэмдэглэнэ", recheck([{"src": "Монголбанк", "dom": "mongolbank.mn", "title": "Монголбанкны Хяналтын зөвлөл хуралдлаа", "date": "2026-12-21T00:00+08:00"}])[0].get("time_unknown") is True)]   # R44-2: хадгалсан өгөгдөлд
    q1, q2 = (NOW - timedelta(days=2)), (NOW - timedelta(days=5))   # R44-1: тэсвэрийн жишээний огноо
    kx = lambda x: f"{x.year}&nbsp;/&nbsp;{RM[x.month].replace('X', 'Х')}\u00a0сарын / {x.day}"   # R44-1: кирилл «Х», &nbsp;, U+00A0, «сарын»
    mb2 = f"""<nav><a href=/mn/r/2940>Мөнгөний бодлогын баримт бичиг үндсэн чиглэл</a></nav>
<div class="card"><div class="date">{kx(q1)}</div><h3>Монголбанк гадаад валютын дуудлага худалдаа зохион байгууллаа</h3><a href="//www.mongolbank.mn/mn/r/13630">Дэлгэрэнгүй</a></div>
<div class="card"><div class="date">{q2.year} оны {q2.month} сарын {q2.day}</div><a href='mn/r/13629?lang=mn'>Монголбанкны Ерөнхийлөгч мэдэгдэл хийлээ</a></div>
<div class="card"><a href="/mn/r/13628"><b>Банкны салбарын санхүүгийн үзүүлэлт нийтлэгдлээ</b><i>{q2.year}-{q2.month}-{q2.day}</i></a></div>"""   # R44-1: огноо гарчгийн өмнө, «Дэлгэрэнгүй» холбоос + <h3>, хашилтгүй/«//»/налуугүй холбоос, огноо холбоос дотор
    G = {}                                                        # R44-1: оношлогоо
    B2, b2raw = parse_html_list(mb2, "Монголбанк", "mongolbank.mn", HTML_LISTS["Монголбанк"], diag=G)   # R44-1: задлана
    g2_ = {n["link"]: n for n in B2}                              # R44-1: холбоосоор
    Z = {}                                                        # R44-1: 0 мэдээтэй хуудасны оношлогоо
    parse_html_list('<a href="/mn/r/2940">Мөнгөний бодлогын баримт бичиг үндсэн чиглэл</a><p>2026 оны жил</p>', "Монголбанк", "mongolbank.mn", HTML_LISTS["Монголбанк"], diag=Z)   # R44-1: цэс л, огноогүй
    zn = html_note(Z)                                             # R44-1: skip-ийн мөр
    checks += [("R44-1: МБ тэсвэр — 3 мэдээ", sorted(g2_) == ["https://www.mongolbank.mn/mn/r/13628", "https://www.mongolbank.mn/mn/r/13629?lang=mn", "https://www.mongolbank.mn/mn/r/13630"]),   # R44-1: бүгд таарна
               ("R44-1: кирилл «ХII», &nbsp;, «сарын»", g2_.get("https://www.mongolbank.mn/mn/r/13630", {}).get("date", "")[:10] == q1.strftime("%Y-%m-%d")),   # R44-1: огноо гарчгийн өмнө
               ("R44-1: «Дэлгэрэнгүй» → <h3> гарчиг", g2_.get("https://www.mongolbank.mn/mn/r/13630", {}).get("title") == "Монголбанк гадаад валютын дуудлага худалдаа зохион байгууллаа"),   # R44-1: гарчгийн таг
               ("R44-1: «2026 оны 12 сарын 21»", g2_.get("https://www.mongolbank.mn/mn/r/13629?lang=mn", {}).get("date", "")[:10] == q2.strftime("%Y-%m-%d")),   # R44-1: тоон сар
               ("R44-1: огноо холбоос дотор", g2_.get("https://www.mongolbank.mn/mn/r/13628", {}).get("date", "")[:10] == q2.strftime("%Y-%m-%d")),   # R44-1: <a> дотор
               ("R44-1: оношлогооны тоо", G.get("link_ids") == 4 and G.get("dated") == 3 and G.get("Ром/сар") == 2 and G.get("ISO") == 1 and G.get("first_links") == ["/mn/r/2940", "/mn/r/13630"]),   # R44-1: diag
               ("R44-1: 0 мэдээ → skip тайлбар", zn.startswith("HTML ") and "<a>-д 1 (ялгаатай 1)" in zn and "огноотой холбоос 0" in zn and "огноогүй 1" in zn and "эхний холбоос: /mn/r/2940" in zn and "эхний огноо: —" in zn),   # R44-1: оношлогоо
               ("R44-1: _month", _month("ХII") == 12 and _month("xi") == 11 and _month("7") == 7 and _month("XIII") == 0)]   # R44-1: сар хөрвүүлэлт
    allh = L + B + B2                                             # R45-1: HTML жагсаалтын тестээс гарсан бүх мэдээ
    W = {**HTML_LISTS["Монголбанк"], "url": "http://www.mongolbank.mn/mn/"}   # R45-1: суурь хаяг https биш болсон тохиолдол (харьцангуй холбоос https болж чадахгүй)
    WL, _ = parse_html_list(mb, "Монголбанк", "mongolbank.mn", W, diag=(WD := {}))   # R45-1: задлана
    sj = json.load(open(NP, encoding="utf-8")) if os.path.exists(NP) else {"items": []}   # R45-1: хадгалсан news.json (байхгүй бол хоосон)
    hs = [n for n in sj.get("items", []) if n.get("src") in HTML_LISTS and not n.get("off")]   # R45-1: HTML жагсаалттай эхийн харагдах мэдээ
    checks += [("R45-1: HTML мэдээ бүр бүтэн https албан холбоостой", bool(allh) and all(html_link_ok(n.get("link"), n["src"], n["dom"]) for n in allh)),   # R45-1: холбоосгүй мэдээ гарахгүй
               ("R45-1: html_link_ok хоосон/харьцангуй/http/өөр домэйн/нүүрийг хаяна", not any(html_link_ok(u, "Монголбанк", "mongolbank.mn") for u in
                   [None, "", "/mn/r/13622", "mn/r/13622", "http://www.mongolbank.mn/mn/r/1", "https://evil.mn/mn/r/1", "https://www.mongolbank.mn/"])
                   and html_link_ok("https://www.mongolbank.mn/mn/r/13622", "Монголбанк", "mongolbank.mn")),   # R45-1: зөв нь л өнгөрнө
               ("R45-1: https биш холбоостой МБ мэдээ хасагдана", not any(n["link"].startswith("http://") for n in WL) and WD.get("drop", {}).get("холбоосгүй", 0) >= 1),   # R45-1: «холбоосгүй» шалтгаанаар
               ("R45-1: news.json-ийн HTML эхийн харагдах мэдээ бүр холбоостой", all(html_link_ok(n.get("link"), n["src"], n.get("dom", "")) for n in hs))]   # R45-1: хадгалсан өгөгдөл ч
    bad = [n for n, ok in checks if not ok]                       # R40-1: унасан шалгалтууд
    for n, ok in checks:                                          # R40-1: үр дүн хэвлэнэ
        print("✅" if ok else "❌", n)
    sys.exit(1 if bad else 0)                                     # R40-1: алдаатай бол 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:                                  # R40-1: сүлжээгүй өөрийн тест
        selftest()
    probe() if "--probe" in sys.argv else recheck_only() if "--recheck" in sys.argv else main()   # горим сонгох
