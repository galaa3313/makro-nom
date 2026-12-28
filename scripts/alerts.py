"""
Дохиоллын систем: үзүүлэлт өөрчлөгдөхөд Telegram-аар мэдэгдэж, data/alerts.json-д бичнэ (дашбоардын 🔔).

Ажиллах дараалал:
  1) Одоогийн утгуудыг цуглуулна (macro.json — өдөр бүр, analysis.json + explorer — сар бүр)
  2) Өмнөх утгатай (data/alerts_state.json) харьцуулж, data/alert_rules.json-ийн босгыг давбал дохио
  3) Бондын хугацаа дуусахаас 90/30/7 хоногийн өмнө сануулна
  4) Шинэ бондын мэдээ (Google News RSS) шүүж, шинэ гарчиг гарвал мэдэгдэнэ (баталгаажуулахыг танд үлдээнэ)
Томьёо: өөрчлөлт % = (шинэ ÷ хуучин − 1) × 100; |өөрчлөлт| ≥ босго → дохио.
"""
import json, os, sys, re, html                                    # стандарт сангууд
from datetime import datetime, timedelta, timezone, date
from xml.etree import ElementTree as ET                           # RSS задлах
from urllib.parse import quote
import requests                                                   # HTTP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
UB = timezone(timedelta(hours=8))                                 # Улаанбаатарын цаг
NOW = datetime.now(UB)
RULES = json.load(open(os.path.join(D, "alert_rules.json"), encoding="utf-8"))
SP = os.path.join(D, "alerts_state.json")                         # өмнөх утгууд
AP = os.path.join(D, "alerts.json")                               # дохионы түүх
STATE = json.load(open(SP, encoding="utf-8")) if os.path.exists(SP) else {"values": {}, "sent": [], "news": []}
HIST = json.load(open(AP, encoding="utf-8")) if os.path.exists(AP) else {"alerts": []}
NEW = []                                                          # энэ удаагийн шинэ дохионууд


def load(p):
    """JSON файл уншина (байхгүй бол хоосон)."""
    p = os.path.join(D, p)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def last_of(ds_name, name):
    """Судлаачийн JSON-оос нэрээр цувааны сүүлийн (огноо, утга)."""
    ds = load(os.path.join("explorer", ds_name + ".json"))
    for s in ds.get("series", []):
        if " · ".join(s["k"]) == name:
            pts = [(t, v) for t, v in zip(ds["times"], s["v"]) if v is not None]
            return pts[-1] if pts else (None, None)
    return (None, None)


def collect():
    """Бүх хянах үзүүлэлтийн одоогийн утгыг {түлхүүр: (утга, хугацаа)} болгож буцаана."""
    m, a = load("macro.json"), load("analysis.json")
    v = {}
    fx = m.get("fx", {})
    for k in ("usd", "cny"):
        if fx.get(k):
            v[k] = (fx[k], fx.get("date"))
    if m.get("reserves", {}).get("value"):
        v["reserves"] = (m["reserves"]["value"], m["reserves"].get("period"))
    if m.get("policy_rate", {}).get("value") is not None:
        v["policy_rate"] = (m["policy_rate"]["value"], m["policy_rate"].get("period"))
    if m.get("cpi_yoy", {}).get("value") is not None:
        v["cpi"] = (m["cpi_yoy"]["value"], m["cpi_yoy"].get("period"))
    G = {g["key"]: g for g in a.get("goods", [])}
    for key, gk in (("ai92", "Gasoline, AI-92"), ("diesel", "Diesel"), ("mutton", "Mutton, with bones"),
                    ("beef", "Beef, with bones"), ("flour", "Flour, first grade"), ("rice", "Rice")):
        if gk in G:
            g = G[gk]
            if g.get("now"):
                v[key] = (g["now"], g["now_since"])                       # шатахуун: хамгийн шинэ (ҮСХ долоо хоног / шийдвэр)
            elif g.get("week") and g["week_date"][:7] >= g["period"]:
                v[key] = (g["week"], g["week_date"])                      # бусад бараа: ҮСХ-ны долоо хоногийн үнэ
            else:
                v[key] = (g["last"], g["period"])
    for k in ("diesel", "petrol"):                                    # хилийн үнэ (ҮСХ гааль)
        rows = a.get("border", {}).get(k) or []
        if rows:
            v["border_" + k] = (rows[-1]["usd_t"], rows[-1]["t"])
    F = a.get("finance", {})
    if F.get("deposit"):
        v["dep12"] = (F["deposit"]["mnt12"], F["deposit"]["period"])
    if F.get("loan_rate", {}).get("mnt_new"):
        v["loan_new"] = (F["loan_rate"]["mnt_new"], F.get("loans", {}).get("period"))
    t, x = last_of("mb_money", "М2 мөнгө")
    if x:
        v["m2"] = (round(x / 1e6, 2), t)                           # сая ₮ → их наяд ₮
    t, x = last_of("mb_money", "М2 мөнгө › Бусад харилцах, хадгаламж › Хадгаламж (төгрөг) › Иргэдийн хадгаламж (төгрөг)")
    if x:
        v["deposits"] = (round(x / 1e6, 2), t)
    L = F.get("loans", {})
    if L.get("total_bn"):
        v["loans"] = (round(L["total_bn"] / 1000, 2), L.get("period"))
        v["npl"] = (L.get("npl"), L.get("period"))
    M = F.get("mortgage", {})
    if M.get("total_bn"):
        v["mortgage"] = (round(M["total_bn"] / 1000, 2), M.get("period"))
    X = F.get("debt", {})
    if X.get("gov", {}).get("Total"):
        v["gov_debt"] = (round(X["gov"]["Total"] / 1000, 2), X.get("period"))
    if X.get("ext", {}).get("Total"):
        v["ext_debt"] = (X["ext"]["Total"], X.get("period"))
        v["ext_debt_banks"] = (X["ext"].get("Deposit-taking corporations, except the Central Bank"), X.get("period"))
        v["ext_debt_other"] = (X["ext"].get("Other sectors"), X.get("period"))
    B = a.get("bonds", {})
    if B.get("total"):
        v["bonds_total"] = (B["total"], B.get("checked"))
    return {k: x for k, x in v.items() if x[0] is not None}


def same_key(a):
    """Давхардал шалгах түлхүүр: (key, гарчиг, текст); бондын сануулгад хоног биш бондын нэр + сануулгын шат."""
    if a.get("key") == "bond" and a.get("bond"):                    # бонд: хоног өдөр бүр өөрчлөгддөг тул нэр + шатаар
        return ("bond", a["bond"], a.get("stage"))
    return (a.get("key"), a.get("title"), a.get("text"))            # бусад: гарчиг + текст ижил бол давхар


def add(kind, title, text, key=None, **extra):
    """Шинэ дохио нэмнэ. kind: up (өсөлт) / down (бууралт) / info / bond. extra: бондын maturity, bond, stage гэх мэт."""
    a = {"time": NOW.isoformat(timespec="minutes"), "kind": kind, "title": title, "text": text, "key": key, **extra}  # нэмэлт талбартай дохио
    seen = {same_key(x) for x in HIST.get("alerts", []) + NEW}      # өмнөх түүх + энэ удаагийн дохионы түлхүүрүүд
    if same_key(a) in seen:                                         # ижил дохио аль хэдийн байвал (давхар ажиллагаа) дахин нэмэхгүй
        print("давхар дохио алгаслаа:", title)                      # лог
        return
    NEW.append(a)                                                   # шинэ дохиог нэмнэ


def check_values(cur):
    """Өмнөх утгатай харьцуулж дүрэм бүрээр шалгана."""
    prev = STATE.setdefault("values", {})
    for r in RULES["rules"]:
        k = r["key"]
        if k not in cur:
            continue
        val, per = cur[k]
        old = prev.get(k)
        if old is None:                                           # анх удаа → зөвхөн хадгална
            prev[k] = {"v": val, "p": per}
            continue
        ov = old["v"]
        if ov == val:
            continue
        d_abs, d_pct = val - ov, (val / ov - 1) * 100 if ov else 0
        hit = (r.get("pct") is not None and abs(d_pct) >= r["pct"]) or (r.get("abs") is not None and abs(d_abs) >= r["abs"])
        if r.get("dir") == "up" and d_abs < 0:
            hit = False
        crossed = [lv for lv in r.get("levels", []) if (ov < lv <= val) or (val < lv <= ov)]   # түвшин давсан эсэх
        if hit or crossed:
            arrow = "▲" if d_abs > 0 else "▼"
            fmtv = lambda x: f"{x:,.2f}" if abs(x) < 100 else f"{x:,.0f}"
            txt = f"{fmtv(ov)} → {fmtv(val)} {r['unit']} ({arrow} {abs(d_pct):.1f}%)"  # сум чиглэлийг заадаг тул тоо тэмдэггүй: «▼ 0.1%» + (f" · {per}" if per else "")
            if crossed:
                txt += " · ⚠ " + ", ".join(f"{fmtv(c)} {r['unit']} түвшинг {'давлаа' if d_abs > 0 else 'доош орлоо'}" for c in crossed)
            add("up" if d_abs > 0 else "down", f"{arrow} {r['label']}", txt, k)
            prev[k] = {"v": val, "p": per}                         # дохио өгсний дараа шинэ суурь
        elif per != old.get("p"):
            prev[k] = {"v": val, "p": per}                         # шинэ үеийн өгөгдөл → суурийг шинэчилнэ


def check_bonds():
    """Бондын хугацаа дуусахыг сануулна (90/30/7 хоног)."""
    bj = load("bonds.json")
    sent = set(STATE.setdefault("sent", []))
    for b in bj.get("bonds", []):
        if not b.get("outstanding") or not b.get("maturity"):
            continue
        try:
            md = date.fromisoformat(b["maturity"][:10])
        except ValueError:
            continue
        left = (md - NOW.date()).days
        for dd in RULES.get("bond_reminders_days", [90, 30, 7]):
            tag = f"{b['name']}|{dd}"
            if 0 <= left <= dd and tag not in sent:
                add("bond", bond_title(b["issuer"], md),                  # гарчгийн хоногийг өнөөдрөөс бодно
                    f"{b['name']} · {b.get('coupon') or '—'}% · {b['outstanding']} сая $ · {b['maturity']}. Төлөх эсвэл дахин санхүүжүүлэх үед доллар гарна → ханшид нөлөө.", "bond",
                    bond=b["name"], issuer=b["issuer"], stage=dd, maturity=md.isoformat(), days_left=left)  # дуусах огноог хадгалж, хоногийг дараа нь дахин бодно
                sent.add(tag)
                break                                             # хамгийн ойрын сануулга л
        if left < 0 and f"{b['name']}|done" not in sent:
            add("bond", f"✅ {b['issuer']}: бонд хугацаа дууссан", f"{b['name']} ({b['maturity']}). Бүртгэлд «төлөгдсөн» гэж тэмдэглэнэ үү.", "bond",
                bond=b["name"], issuer=b["issuer"], stage="done", maturity=md.isoformat(), days_left=left)  # дууссан бондын тэмдэглэл
            sent.add(f"{b['name']}|done")
    STATE["sent"] = sorted(sent)


def bond_title(issuer, md):
    """Бондын сануулгын гарчиг: хоногийг үргэлж өнөөдрөөс (УБ цаг) тооцно."""
    left = (md - NOW.date()).days                                   # дуусах огноо − өнөөдөр
    if left > 0:
        return f"📜 {issuer}: бонд {left} хоногийн дараа дуусна"     # ирээдүйд
    if left == 0:
        return f"📜 {issuer}: бонд өнөөдөр дуусна"                    # өнөөдөр
    return f"📜 {issuer}: бонд {md.isoformat()}-нд дууссан"          # өнгөрсөн


def refresh_history(alerts):
    """Түүхийг цэвэрлэнэ: (1) хуучин «▼ -0.1%» → «▼ 0.1%», (2) бондын хоногийг өнөөдрөөр дахин бодох, (3) давхардлыг нэг болгох."""
    rx_bond = re.compile(r"^📜 (.+): бонд (?:\d+ хоногийн дараа дуусна|өнөөдөр дуусна|\S+-нд дууссан)$")  # хуучин бондын гарчиг
    out = []
    for a in alerts:
        a = dict(a)                                                 # хуулбар дээр ажиллана
        a["text"] = re.sub(r"\(([▲▼]) [+\-−](\d)", r"(\1 \2", a.get("text", ""))  # давхар тэмдэг: «(▼ -0.1%)» → «(▼ 0.1%)»
        m = rx_bond.match(a.get("title", ""))
        if a.get("key") == "bond" and m:                            # бондын хугацааны сануулга
            a.setdefault("issuer", m.group(1))                      # гаргагч
            if not a.get("maturity"):                               # хуучин мөрөнд огноо алга → текстээс YYYY-MM-DD авна
                d = re.search(r"(\d{4}-\d{2}-\d{2})\.", a.get("text", ""))
                if d:
                    a["maturity"] = d.group(1)
            if not a.get("bond"):                                   # бондын нэр = текстийн эхний « · »-ээс өмнөх хэсэг
                a["bond"] = a.get("text", "").split(" · ")[0]
            if a.get("maturity"):
                md = date.fromisoformat(a["maturity"])
                a["title"] = bond_title(a["issuer"], md)             # гарчгийг өнөөдрөөр дахин бичнэ
                a["days_left"] = (md - NOW.date()).days              # үлдсэн хоног (өнөөдрөөс)
        out.append(a)
    keep, seen = [], set()
    for a in reversed(out):                                         # хуучнаас шинэ рүү: анх гарсан цагийг үлдээнэ
        k = same_key(a)
        if k in seen:                                               # давхар → алгасна
            continue
        seen.add(k)
        keep.append(a)
    return list(reversed(keep))                                     # дахин шинэ нь эхэндээ


def check_fuel_news():
    """Шатахууны үнийн шийдвэрийн мэдээ (Google News RSS) — шинэ гарчиг гарвал мэдэгдэнэ."""
    seen = set(STATE.setdefault("fuel_news", []))
    rx = re.compile(r"(АИ-?92|дизель|шатахуун|бензин).*(үнэ|төгрөг)|(үнэ|төгрөг).*(АИ-?92|дизель|шатахуун|бензин)", re.I)
    out = []
    for q in RULES.get("fuel_news_queries", []):
        try:
            r = requests.get(f"https://news.google.com/rss/search?q={quote(q)}+when:14d&hl=mn&gl=MN&ceid=MN:mn", timeout=30,
                             headers={"User-Agent": "Mozilla/5.0 makro-nom"})
            items = ET.fromstring(r.content).iter("item")
        except Exception as e:
            print("RSS алдаа:", q, e, file=sys.stderr); continue
        for it in items:
            t = html.unescape(it.findtext("title") or "")
            key = re.sub(r"\W+", "", t.lower())[:80]
            if rx.search(t) and key not in seen:
                seen.add(key); out.append((t, it.findtext("link") or ""))
    if out and STATE.get("fuel_init"):
        for t, l in out[:5]:
            add("info", "⛽ Шатахууны үнийн мэдээ", f"{t} — {l}. Шинэ үнэ батлагдсан бол data/fuel_now.json-д оруулна.", "fuel_news")
    STATE["fuel_init"] = True
    STATE["fuel_news"] = sorted(seen)[-500:]


def check_bond_news():
    """Google News RSS-ээс Монголын бондын шинэ мэдээ хайна (гарчиг давхардуулахгүй)."""
    seen = set(STATE.setdefault("news", []))
    found = []
    kw = re.compile(r"bond|notes|бонд|үнэт цаас", re.I)
    mn = re.compile(r"mongol|монгол|golomt|голомт|khan bank|хаан банк|tdb|ххб|xac|хас банк|state bank|төрийн банк|bogd|богд|mik|мик|dbm|хөгжлийн банк|tsetsens|цэцэнс|erdenes|эрдэнэс|ulaanbaatar|нийслэл", re.I)
    for q in RULES.get("bond_news_queries", []):
        lang = "mn" if re.search(r"[а-яөү]", q, re.I) else "en"
        url = f"https://news.google.com/rss/search?q={quote(q)}+when:30d&hl={lang}&gl=MN&ceid=MN:{lang}"
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"})
            root = ET.fromstring(r.content)
        except Exception as e:
            print("RSS алдаа:", q, e, file=sys.stderr)
            STATE.setdefault("diag", {})[q] = f"алдаа: {str(e)[:80]}"
            continue
        n_all = len(list(root.iter("item")))
        STATE.setdefault("diag", {})[q] = f"HTTP {r.status_code}, нийт {n_all} гарчиг"
        print("RSS:", q, "→", STATE["diag"][q])
        for it in root.iter("item"):
            t = html.unescape(it.findtext("title") or "")
            link = it.findtext("link") or ""
            if not (kw.search(t) and mn.search(t)):
                continue
            key = re.sub(r"\W+", "", t.lower())[:80]
            if key in seen:
                continue
            seen.add(key)
            found.append({"title": t, "link": link, "date": it.findtext("pubDate") or ""})
    if found and STATE.get("news_init"):                          # анхны ажиллагаанд хуучин мэдээг дохио болгохгүй
        for f in found[:8]:
            add("bond", "📰 Бондын шинэ мэдээ", f"{f['title']} — {f['link']}", "bond_news")
    STATE["news_init"] = True
    STATE["news"] = sorted(seen)[-800:]
    bn = load("bond_news.json") or {"items": []}
    bn["items"] = (found + bn["items"])[:60]
    json.dump(bn, open(os.path.join(D, "bond_news.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def tg_chats():
    """Илгээх чатууд: хувийн чат (TELEGRAM_CHAT_ID, таслалаар олныг) + групп (TELEGRAM_GROUP_ID)."""
    ids = (os.getenv("TELEGRAM_CHAT_ID", "") + "," + os.getenv("TELEGRAM_GROUP_ID", "")).split(",")
    return [i.strip() for i in ids if i.strip()]


def tg_send(text):
    """Нэг мессежийг бүх чат, групп руу илгээнэ (токен зөвхөн GitHub Secrets-д)."""
    tok = os.getenv("TELEGRAM_BOT_TOKEN")
    if not tok or not tg_chats():
        print("Telegram тохируулаагүй — алгаслаа")
        return
    for chat in tg_chats():
        try:
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=30)
            print("Telegram", "OK" if r.ok else f"алдаа {r.status_code}")
        except Exception as e:
            print("Telegram алдаа:", type(e).__name__, file=sys.stderr)  # алдааны текстэд URL доторх токен орж болзошгүй тул зөвхөн төрлийг хэвлэнэ


def telegram(lines):
    """Шинэ дохионуудыг нэг мессеж болгон илгээнэ."""
    tg_send("🔔 Макро дохио\n\n" + "\n\n".join(lines) + "\n\nДэлгэрэнгүй: https://galaa3313.github.io/makro-nom/")


def digest():
    """Долоо хоногийн тойм: гол тоонууд + энэ долоо хоногийн нэг ойлголт (группт сургалт болгож)."""
    v = collect()
    A = load("analysis.json") or {}
    G = load("glossary.json") or []
    def g(k, d=0, u=""):
        x = v.get(k)
        if isinstance(x, (tuple, list)):                          # (утга, огноо) хэлбэртэй
            x = x[0]
        return "—" if x is None else f"{x:,.{d}f}{u}"
    P = A.get("policy", {})
    lines = ["📊 Долоо хоногийн тойм — " + NOW.strftime("%Y-%m-%d"), "",
             f"💵 Ханш: {g('usd', 1)}₮ (1 жилийн таамаг {A.get('fx_fc_pct', 0):+.1f}%)",
             f"📈 Инфляц: {P.get('cpi', '—')}% · Бодлогын хүү: {P.get('current', '—')}%",
             f"⛽ АИ-92: {g('ai92')}₮ · Дизель: {g('diesel')}₮",
             f"🛢 Brent: {A.get('fuel', {}).get('brent', '—')}$"]
    tops = A.get("advice_top") or []
    if tops:
        lines += ["", "💡 Гол дүгнэлт:"] + [f"• {str(x.get('text', x) if isinstance(x, dict) else x)[:220]}" for x in tops[:3]]
    if G:                                                         # долоо хоног бүр өөр ойлголт
        w = int(NOW.strftime("%W")) % len(G)
        e = G[w]
        lines += ["", f"🎓 Энэ долоо хоногийн ойлголт: {e['t']}", e["s"], f"Томьёо: {e['f']}"]
    lines += ["", "Дэлгэрэнгүй: https://galaa3313.github.io/makro-nom/"]
    tg_send("\n".join(lines))


if __name__ == "__main__":
    if "--digest" in sys.argv:                                   # зөвхөн долоо хоногийн тойм илгээх
        digest()
        sys.exit(0)
    if "--rebuild" in sys.argv:                                  # сүлжээгүй: зөвхөн түүхийг цэвэрлэж alerts.json-г дахин бичнэ
        HIST["alerts"] = refresh_history(HIST.get("alerts", []))[:150]  # давхардал, тэмдэг, бондын хоног
        json.dump(HIST, open(AP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"🔔 түүх цэвэрлэв: {len(HIST['alerts'])} дохио")
        sys.exit(0)
    check_values(collect())
    check_bonds()
    if "--no-news" not in sys.argv:
        check_bond_news()
        check_fuel_news()
    STATE["checked"] = NOW.isoformat(timespec="minutes")
    json.dump(STATE, open(SP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    HIST["alerts"] = refresh_history(NEW + HIST.get("alerts", []))[:150]  # сүүлийн 150 дохио (давхардалгүй, бондын хоног өнөөдрөөр)
    HIST["checked"] = STATE["checked"]
    json.dump(HIST, open(AP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"🔔 {len(NEW)} шинэ дохио")
    for n in NEW:
        print(" ", n["title"], "—", n["text"])
    if NEW:
        telegram([f"{n['title']}\n{n['text']}" for n in NEW])
