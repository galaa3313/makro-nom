"""
📰 Шуурхай мэдээ — албан байгууллагын мэдээг автоматаар татаж, нөлөөлөх хүрээгээр ангилж, шинэ мэдээг Telegram руу илгээнэ.

Томьёо: Мэдээ = Албан эх сурвалж (RSS) → Ангилал (түлхүүр үгээр: үнэ, ханш, төсөв…) → data/news.json (сайт) + Telegram (зөвхөн шинэ)
Эх сурвалж: зөвхөн албан байгууллагын сайт (cabinet.gov.mn шууд RSS; бусад нь Google News-ийн RSS-ээс зөвхөн тухайн албан домэйны мэдээ).
Нөлөөллийн ангилал = түлхүүр үгийн автомат шүүлт (дүгнэлт биш) — хэнд хамаатай болохыг л заана.
Ажиллуулах: python scripts/news_fetch.py            (татах + шинэ мэдээг Telegram руу)
            python scripts/news_fetch.py --no-send  (зөвхөн татах, илгээхгүй)
"""
import json, os, re, sys, html, hashlib                           # стандарт сангууд
from datetime import datetime, timedelta, timezone                # огноо
from email.utils import parsedate_to_datetime                     # RSS-ийн огноо задлах
from xml.etree import ElementTree as ET                           # RSS задлах
from urllib.parse import quote, urlparse                          # URL
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репогийн үндэс
NP = os.path.join(ROOT, "data", "news.json")                      # гаралтын файл (сайт уншина)
UB = timezone(timedelta(hours=8))                                 # Улаанбаатарын цаг
NOW = datetime.now(UB)                                            # одоо
SITE = "https://galaa3313.github.io/makro-nom/#news"              # сайтын мэдээний хэсэг
UA = {"User-Agent": "Mozilla/5.0 (makro-nom news bot; +https://galaa3313.github.io/makro-nom/)"}   # хүсэлтийн толгой
KEEP = 300                                                        # хадгалах мэдээний дээд тоо
SEND_MAX = 6                                                      # нэг удаад Telegram руу илгээх дээд тоо (спам болгохгүй)

# Албан эх сурвалжууд: (товч нэр, домэйн, шууд RSS эсвэл None → Google News site:)
SOURCES = [
    ("Засгийн газар", "cabinet.gov.mn", "https://cabinet.gov.mn/feed"),
    ("Монголбанк", "mongolbank.mn", None),
    ("Сангийн яам", "mof.gov.mn", None),
    ("УИХ", "parliament.mn", None),
    ("ҮСХ", "1212.mn", None),
    ("Ерөнхийлөгч", "president.mn", None),
    ("МОНЦАМЭ (төрийн мэдээллийн агентлаг)", "montsame.mn", None),
    ("МҮОНРТ (олон нийтийн радио, телевиз)", "mnb.mn", "https://mnb.mn/rss"),   # хуулиар байгуулсан олон нийтийн өргөн нэвтрүүлэг — зөвхөн төрийн байгууллагын тухай мэдээг авна
]
FILTER = {"mnb.mn"}                                               # эдгээр эхээс зөвхөн төрийн байгууллагын шийдвэр, мэдээллийг үлдээнэ
OFFICIAL = r"засгийн газ|ерөнхий сайд|шадар сайд|сайд\b|яам|монголбанк|төв банк|улсын их хурал|уих|чуулган|ерөнхийлөгч|үндэсний статистик|үсх|тогтоол|хууль|төсөв|төсв|захирамж|онцгой комисс|нийслэлийн засаг|засаг дарга"   # төрийн байгууллага, шийдвэр

# Нөлөөллийн хүрээ: (түлхүүр, шошго, хэнд хамаатай, сайтын таб, түлхүүр үгс)
AREAS = [
    ("price", "💲 Үнэ, инфляц", "бүх өрх", "prices", r"үн[эи](?!л)|инфляц|хэрэглээний бараа|махн|гурил|талх|тариф"),
    ("fx", "💱 Ханш", "импорт, долларын зээлтэй хүн", "dash", r"ханш|доллар|валют|юань"),
    ("budget", "🏛 Төсөв, татвар", "татвар төлөгч бүх иргэн", "state", r"төсөв|төсв|татвар|НӨАТ|хураамж|санхүүжилт|зардал|хэмнэ|бонд|өрийн|өр төлбөр|зээлийн гэрээ"),
    ("rate", "🏦 Зээл, хүү", "зээлтэй өрх, бизнес", "fin", r"бодлогын хүү|зээл|хүү(?!х)|ипотек|банк|хадгаламж|Монголбанк"),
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


def clean(s):
    """HTML тэмдэглэгээ, илүү зай арилгана."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))           # таг хасна
    return re.sub(r"\s+", " ", s).strip()                         # зай шахна


def good_title(t):
    """Мэдээний гарчиг мөн эсэх: ≥4 үг, кирилл үсэг давамгай, каталог/хайлтын хуудас биш."""
    words = t.split()                                             # үгс
    cyr = len(re.findall(r"[А-Яа-яӨөҮүЁё]", t)) / max(len(t), 1)   # кирилл үсгийн хувь
    junk = re.search(r"MARC|View|Search|Нүүр хуудас|Home page|Login|Нэвтрэх", t, re.I)   # мэдээ биш хуудас
    return len(words) >= 4 and cyr > 0.4 and not junk


def parse_rss(xml, src, dom, via_google=False):
    """RSS-ээс мэдээний жагсаалт гаргана; Google News бол зөвхөн тухайн албан домэйны мэдээг үлдээнэ."""
    out = []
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
            if dom not in urlparse(surl).netloc:                  # өөр сайтын мэдээ → алгасна
                continue
            title = re.sub(r"\s+-\s+[^-]+$", "", title)           # «… - montsame.mn» төгсгөлийг хасна
        try:
            d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(UB)   # огноо (УБ цаг)
        except Exception:
            continue
        if not title or not link or d < NOW - timedelta(days=30):  # хоосон эсвэл 30 хоногоос хуучин → алгасна
            continue
        if not good_title(title):                                 # «MARC View» шиг мэдээ биш хуудсыг алгасна
            continue
        if dom in FILTER and not re.search(r"(?<![а-яөүё])(?:" + OFFICIAL + ")", (title + " " + clean(it.findtext("description"))).lower()):   # төрийн байгууллагын тухай биш → алгасна
            continue
        desc = clean(it.findtext("description"))[:400]            # товч тайлбар
        nid = hashlib.sha1((dom + "|" + title.lower()).encode()).hexdigest()[:12]   # давхардлыг илрүүлэх ID (гарчгаар)
        out.append({"id": nid, "title": title, "link": link, "src": src, "dom": dom, "date": d.isoformat(timespec="minutes"),
                    "areas": areas_of(title + " " + desc), "desc": desc if not via_google else ""})
    return out


def fetch_source(src, dom, feed):
    """Нэг эх сурвалжаас мэдээ татна (шууд RSS, эсвэл Google News site:домэйн)."""
    if feed:                                                      # 1) шууд RSS (гадаадын IP-г хаадаг бол алдаа өгнө)
        try:
            r = requests.get(feed, headers=UA, timeout=30)
            L = parse_rss(r.content, src, dom) if r.ok else []
            if L:
                return L
        except Exception as e:
            print("⚠", src, "шууд RSS:", type(e).__name__, "→ Google News-ээр", file=sys.stderr)
    try:                                                          # 2) Google News: зөвхөн тухайн албан домэйны мэдээ
        url = f"https://news.google.com/rss/search?q={quote('site:' + dom)}+when:14d&hl=mn&gl=MN&ceid=MN:mn"   # сүүлийн 14 хоног
        r = requests.get(url, headers=UA, timeout=30)
        return parse_rss(r.content, src, dom, via_google=True) if r.ok else []
    except Exception as e:                                        # нэг эх алдаатай бол бусдыг үргэлжлүүлнэ
        print("⚠", src, type(e).__name__, file=sys.stderr)
        return []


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
    got, stat = [], {}
    for src, dom, feed in SOURCES:
        L = fetch_source(src, dom, feed)                          # эх бүрээс
        stat[src] = len(L)
        got += L
    for n in got:                                                 # шинэ мэдээг нэмнэ (хуучны ангиллыг шинэ дүрмээр шинэчилнэ)
        have[n["id"]] = {**have.get(n["id"], {}), **n}
    items = sorted(have.values(), key=lambda n: n["date"], reverse=True)[:KEEP]   # шинэ нь эхэндээ
    sent = set(old.get("sent", []))                               # илгээсэн ID-ууд
    new = [n for n in items if n["id"] not in sent]               # илгээгээгүй
    if first:                                                     # анхны ажиллагаа: бүгдийг «илгээсэн» гэж тэмдэглээд зогсоно
        sent |= {n["id"] for n in new}; new = []
    fresh = (NOW - timedelta(days=2)).isoformat()                 # 2 хоногоос хуучин мэдээг илгээхгүй (шуурхай биш)
    sent |= {n["id"] for n in new if n["date"] < fresh}           # хуучныг шууд «илгээсэн» гэж тэмдэглэнэ
    for n in sorted([n for n in new if n["date"] >= fresh], key=lambda n: n["date"])[-SEND_MAX:]:   # шинэ хэдийг л илгээнэ
        if send and tg_send(tg_text(n)):
            sent.add(n["id"])
    out = {"updated": NOW.isoformat(timespec="minutes"), "sources": [{"n": s, "dom": d, "count": stat.get(s, 0)} for s, d, _ in SOURCES],
           "areas": [{"k": k, "n": lab, "who": who, "tab": tab} for k, lab, who, tab, _ in AREAS],
           "note": "Нөлөөллийн хүрээ = гарчиг, тайлбар дахь түлхүүр үгийн автомат ангилал (дүгнэлт, үнэлгээ биш).",
           "items": items, "sent": sorted(sent & {n["id"] for n in items})}
    json.dump(out, open(NP, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("Мэдээ:", len(items), "· эх:", stat, "· шинэ:", len(new))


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
    for q in ["Засгийн газар", "Монголбанк", "Сангийн яам", "УИХ чуулган", "Ерөнхий сайд", "site:montsame.mn", "site:gov.mn"]:   # Google News
        try:
            r = requests.get(f"https://news.google.com/rss/search?q={quote(q)}+when:3d&hl=mn&gl=MN&ceid=MN:mn", headers=UA, timeout=20)
            root = ET.fromstring(r.content)
            doms = {}
            for it in root.iter("item"):
                s_ = it.find("source"); d_ = urlparse(s_.get("url", "")).netloc if s_ is not None else "?"
                doms[d_] = doms.get(d_, 0) + 1
            print("GN", r.status_code, q, sorted(doms.items(), key=lambda x: -x[1])[:12])
        except Exception as e:
            print("GN ERR", q, type(e).__name__)


if __name__ == "__main__":
    probe() if "--probe" in sys.argv else main()
