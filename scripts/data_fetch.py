# -*- coding: utf-8 -*-
"""
СУДАЛГААНЫ ӨГӨГДӨЛ: ҮСХ-ны (data.1212.mn) албан API-аас БҮРЭН хүснэгтүүдийг татна.

Томьёо:  хүснэгтийн бүтэц (GET) + бүх утга сонгох (POST, "all") = бүрэн хүснэгт
         хэт том бол → эхний хувьсагчаар хувааж хэд хэдэн удаа татна.

Гаралт:  data/stats/<нэр>.csv       — урт хэлбэр (хугацаа, хэмжигдэхүүн..., утга) Excel-д
         data/explorer/<нэр>.json   — дашбоардын «Өгөгдөл судлаач»-д зориулсан нягт хэлбэр
"""
import json                                                           # JSON
import os                                                             # зам
import re                                                             # текст
import sys                                                            # алдааны мэдээ
import time                                                           # хүлээх
import urllib.parse                                                   # URL кодлох

import requests                                                       # HTTP

BASE = "https://data.1212.mn/api/v1/en/NSO/"                          # ҮСХ API
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # repo
STATS = os.path.join(ROOT, "data", "stats")                           # CSV хавтас
EXPL = os.path.join(ROOT, "data", "explorer")                         # JSON хавтас
os.makedirs(STATS, exist_ok=True)
os.makedirs(EXPL, exist_ok=True)
H = {"User-Agent": "makro-nom/1.0 (+github actions)"}                 # хүсэлтийн толгой

# (нэр, монгол гарчиг, нэгж, хүснэгтийн зам)
DATASETS = [
    ("prices", "Гол барааны дундаж үнэ (аймаг, сараар)", "₮", "Economy, environment/Consumer Price Index/DT_NSO_0600_019V1.px"),
    ("livestock_prices", "Мал аж ахуйн бүтээгдэхүүний зах зээлийн үнэ (мах г.м.)", "₮", "Industry, service/Livestock/DT_NSO_1001_040V2.px"),
    ("crop_prices", "Газар тариалангийн бүтээгдэхүүний үнэ", "₮", "Industry, service/Agriculture/DT_NSO_1002_001V4.px"),
    ("loan_rates", "Зээлийн жигнэсэн дундаж хүү (₮ ба валют, салбараар)", "%", "Economy, environment/Money and Finance/DT_NSO_0700_018V1.px"),
    ("house_m2_all", "Орон сууцны 1 м² үнэ (6 дүүрэг)", "сая ₮", "Economy, environment/Housing price index/DT_NSO_0300_00V4.px"),
    ("house_rent_all", "Орон сууцны түрээс (6 дүүрэг)", "сая ₮", "Economy, environment/Housing price index/DT_NSO_0300_00V5.px"),
    ("pop_aimag", "Жилийн дундаж хүн ам (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_002V1.px"),
    ("pop_soum", "Жилийн дундаж хүн ам (сум, дүүрэг)", "хүн", "Regional development/Population and household/DT_NSO_0300_002V4.px"),
    ("wages_aimag", "Сарын дундаж нэрлэсэн цалин (аймаг, улирлаар)", "мянган ₮", "Labour, business/Wages/MONTHLY AVERAGE NOMINAL WAGES, by region, aimags and the Capital, by gender/DT_NSO_0400_021V2.px"),
    ("wages_sector", "Сарын дундаж нэрлэсэн цалин (салбараар, улирлаар)", "мянган ₮", "Labour, business/Wages/MONTHLY AVERAGE NOMINAL WAGES, by division of economic activities/DT_NSO_0400_022V2.px"),
    ("gov_debt", "Засгийн газрын нийт өр (улирлаар)", "тэрбум ₮", "Economy, environment/Government budget/DT_NSO_0700_028V1.px"),
    ("gov_debt_repay", "Засгийн газрын өрийн эргэн төлөлт (улирлаар)", "тэрбум ₮", "Economy, environment/Government budget/DT_NSO_0700_028V2.px"),
    ("ext_debt", "Нийт гадаад өр, салбараар (улирлаар)", "сая $", "Economy, environment/Government budget/DT_NSO_0700_028V3.px"),
    ("loans_class", "Банкны зээлийн үлдэгдэл, ангилал ба салбараар (сараар)", "сая ₮", "Economy, environment/Money and Finance/DT_NSO_0700_002V2.px"),
    ("budget_rev", "Нэгдсэн төсвийн орлого, ангиллаар (сараар, өссөн дүн)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_002V1.px"),
    ("budget_exp", "Нэгдсэн төсвийн зарлага, ангиллаар (сараар, өссөн дүн)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_005V1.px"),
    ("budget_bal", "Нэгдсэн төсвийн тэнцвэржүүлсэн тэнцэл (сараар, өссөн дүн)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_008V1.px"),
    ("budget_func", "Нэгдсэн төсвийн зарлага, чиг үүргээр (жилээр)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_001V3.px"),
    ("imports_main", "Импорт гол бараагаар (тоо хэмжээ, үнийн дүн; сараар өссөн дүн)", "тн / мянган $", "Economy, environment/Foreign Trade/IMPORT BY MAIN COMMODITIES/DT_NSO_1400_010V2_month.px"),
    ("budget_year", "Нэгдсэн төсвийн орлого, зарлага, тэнцэл (жилээр)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_001V1.px"),
    ("budget_rev_year", "Нэгдсэн төсвийн орлого ангиллаар (жилээр)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_003V1.px"),
    ("budget_exp_year", "Нэгдсэн төсвийн зарлага ангиллаар (жилээр)", "сая ₮", "Economy, environment/Government budget/DT_NSO_0800_006V1.px"),
    ("local_rev", "Орон нутгийн төсвийн орлого (аймаг, нийслэл, жилээр)", "сая ₮", "Regional development/Government budget/DT_NSO_0800_031V1.px"),
    ("local_exp", "Орон нутгийн төсвийн зарлага (аймаг, нийслэл, жилээр)", "сая ₮", "Regional development/Government budget/DT_NSO_0800_029V1.px"),
    ("local_grants", "Төвөөс орон нутагт олгосон санхүүгийн дэмжлэг (аймгаар)", "сая ₮", "Regional development/Government budget/DT_NSO_0800_011V1.px"),
    ("gdp_year", "ДНБ (үйлдвэрлэлийн аргаар, жилээр)", "сая ₮", "Economy, environment/National Accounts/GROSS DOMESTIC PRODUCT, by production approach, by year/DT_NSO_0500_001V1.px"),
    ("trade_year", "Гадаад худалдаа (жилээр)", "сая $", "Economy, environment/Foreign Trade/FOREIGN TRADE TOTAL TURNOVER, EXPORT, IMPORT/DT_NSO_1400_001V1_year.px"),
    # ----- Хүн ам зүй, амьжиргаа, ажил эрхлэлт (иргэн бүрт ойлгомжтой) -----
    ("pop_age_sex", "Хүн ам нас, хүйсээр (жилээр)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_003V1.px"),
    ("pop_location", "Хүн ам хот, хөдөөгөөр (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_004V1.px"),
    ("pop_urban_sex", "Хүн ам хүйс, хот/хөдөөгөөр", "хүн", "Population, household/1_Population, household/DT_NSO_0300_027V1.px"),
    ("households", "Өрхийн тоо (аймаг, нийслэл)", "өрх", "Population, household/1_Population, household/DT_NSO_0300_033V1.px"),
    ("density", "Хүн амын нягтрал (аймаг, нийслэл)", "хүн/км²", "Population, household/1_Population, household/DT_NSO_0300_034V1.px"),
    ("dependency", "Хүн амын хараат байдлын харьцаа", "%", "Population, household/1_Population, household/DT_NSO_0300_035V1.px"),
    ("births_aimag", "Төрөлт (аймаг, нийслэл)", "хүн", "Population, household/2_Regular movement of population/DT_NSO_0300_036V1.px"),
    ("deaths_aimag", "Нас баралт (аймаг, нийслэл)", "хүн", "Population, household/2_Regular movement of population/DT_NSO_0300_036V2.px"),
    ("natural_rate", "Төрөлт, нас баралт, өсөлт 1000 хүнд", "‰", "Population, household/2_Regular movement of population/DT_NSO_0300_024V1.px"),
    ("migration", "Хүн амын шилжих хөдөлгөөн (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_040V1.px"),
    ("life_exp", "Дундаж наслалт хүйсээр (аймаг, нийслэл)", "нас", "Population, household/2_Regular movement of population/DT_NSO_0300_030V1.px"),
    ("pop_projection", "Хүн амын төсөөлөл 2020–2050", "хүн", "Population, household/4_Population projection/DT_NSO_0300_076V13.px"),
    ("labour_main", "Ажиллах хүч, ажилгүйдлийн үндсэн үзүүлэлт (улсын)", "мянган хүн / %", "Labour, business/Labour/EMPLOYMENT INDICATORS OF POPULATION AGED 15 AND OVER, by national level/DT_NSO_0400_006V1_1.px"),
    ("unemp_aimag", "Ажилгүйдлийн түвшин (аймаг, нас, хүйсээр)", "%", "Regional development/Labour and business/DT_NSO_0400_020V2_10.px"),
    ("hh_income", "Өрхийн сарын дундаж орлого (бүс, төрлөөр)", "₮", "Regional development/Population livelihood/DT_NSO_1900_001V3.px"),
    ("hh_expend", "Өрхийн сарын дундаж зарлага (бүс, төрлөөр)", "₮", "Regional development/Population livelihood/DT_NSO_1900_002V3.px"),
    ("min_subsist", "Амьжиргааны доод түвшин (нэг хүнд, сард)", "₮", "Society, development/Poverty, inequality and minimum subsistence level/MINIMUM SUBSISTENCE LEVEL OF POPULATION, per capita per month, by region/DT_NSO_1900_010V1.px"),
    ("cpi_groups", "Инфляц барааны бүлгээр (жилээр %)", "%", "Economy, environment/Consumer Price Index/DT_NSO_0600_010V1.px"),
    # Үйлдвэрлэгчийн үнийн индекс (материал, тээврийн үйлчилгээ) — шатахууны нөлөөг салбараар (2026-12-23)
    ("ppi_industry", "Аж үйлдвэрийн үйлдвэрлэгчийн үнийн индексийн өөрчлөлт (дэд салбараар, сараар)", "%", "Economy, environment/Producer price index/CHANGES OF INDUSTRIAL PRODUCER PRICE INDEX/DT_NSO_1100_016V4_1.px"),
    ("ppi_transport", "Тээврийн салбарын үйлдвэрлэгчийн үнийн индексийн өөрчлөлт (сараар)", "%", "Economy, environment/Producer price index/CHANGES OF PRODUCER PRICE INDEX OF TRANSPORTATION SECTOR/DT_NSO_1100_015V7_1.px"),
    # Нийгмийн халамж, хүүхдийн мөнгө, ажилгүйдэл, төрөлт (2026-12-23 нэмэв)
    ("child_benefit_aimag", "Хүүхдийн мөнгө авсан хүүхэд (аймаг, нийслэл)", "хүүхэд", "Society, development/Social Insurance and Welfare/DT_NSO_2026_2.px"),
    ("welfare_pension_aimag", "Нийгмийн халамжийн тэтгэвэр авагч (аймаг, нийслэл)", "хүн", "Society, development/Social Insurance and Welfare/DT_NSO_2026_1.px"),
    ("welfare_persons", "Нийгмийн халамжид хамрагдсан хүн (төрлөөр, жилээр)", "хүн", "Society, development/Social Insurance and Welfare/PERSONS INVOLVED SOCIAL WELFARE ACTIVITIES, by type/DT_NSO_2200_016V1_1.px"),
    ("welfare_amount", "Нийгмийн халамжийн тэтгэвэр, тэтгэмж, үйлчилгээний дүн (төрлөөр)", "сая ₮", "Society, development/Social Insurance and Welfare/TOTAL AMOUNT OF GRANTED PENSIONS AND BENEFITS, SERVICES IN SOCIAL WELFARE ACTIVITES, by type/DT_NSO_2200_010V4_1.px"),
    ("unemp_benefit_aimag", "Ажилгүйдлийн тэтгэмж авагч (аймаг, нийслэл)", "хүн", "Society, development/Social Insurance and Welfare/DT_NSO_2025_18.px"),
    ("unemployed_aimag", "Ажилгүй хүн (нас, хүйс, аймгаар, жилээр)", "мянган хүн", "Regional development/Labour and business/DT_NSO_0400_036V0_10.px"),
    ("births_month", "Амьд төрөлт (аймаг, сараар)", "хүүхэд", "Education, health/Births, deaths/DT_NSO_2100_018V5.px"),
    ("pensioners_aimag", "Нийгмийн даатгалын тэтгэвэр авагч (аймаг, нийслэл)", "хүн", "Society, development/Social Insurance and Welfare/DT_NSO_2025_04.px"),
]
MAX_CELLS = 90000                                                     # нэг хүсэлтийн дээд хэмжээ (аюулгүй)
ERR = []                                                              # алдаанууд


def url(p):
    return BASE + urllib.parse.quote(p)


def is_time(v):
    """Хугацааны хувьсагч мөн эсэх (2026-11, 2026, 2026-Q3 гэх мэт)."""
    t = v["valueTexts"][:3]
    return bool(re.search(r"month|year|quarter|сар|он|улирал|time", v["text"], re.I)) and \
        all(re.match(r"^\s*\d{4}", s) and "=" not in s for s in t)      # «2015=100» бол суурь он, хугацаа биш


def fix_t(s):
    """ҮСХ-ны үсгийн алдааг засна: «22026-08» → «2026-08»."""
    s = s.strip()
    s = s[1:] if re.match(r"^2\d{4}-", s) else s
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)            # долоо хоногийн огноо → YYYY-MM-DD
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else s


def post(path, sel):
    """Сонголтоор утга татна → [(түлхүүрүүд..., утга)]."""
    body = {"query": [{"code": c, "selection": {"filter": "item", "values": vals}} for c, vals in sel],
            "response": {"format": "json"}}
    for a in range(3):                                                # 3 хүртэл дахин оролдоно
        try:
            r = requests.post(url(path), json=body, headers=H, timeout=180)
            if r.status_code == 200:
                return r.json()
            print("  HTTP", r.status_code, r.text[:120], file=sys.stderr)
        except Exception as e:
            print("  алдаа", e, file=sys.stderr)
        time.sleep(3 * (a + 1))
    raise RuntimeError("татаж чадсангүй")


def fetch(name, title, unit, path):
    meta = requests.get(url(path), headers=H, timeout=60).json()
    vars_ = meta["variables"]
    labels = {v["code"]: dict(zip(v["values"], [s.strip() for s in v["valueTexts"]])) for v in vars_}
    names = {v["code"]: v["text"] for v in vars_}
    tcode = next((v["code"] for v in vars_ if is_time(v)), vars_[-1]["code"])
    total = 1
    for v in vars_:
        total *= len(v["values"])
    # Хэт том бол хамгийн олон утгатай хугацааны бус хувьсагчаар хувааж татна
    split = None
    if total > MAX_CELLS:
        cand = [v for v in vars_ if v["code"] != tcode]
        split = max(cand, key=lambda v: len(v["values"])) if cand else None
    chunks = [[x] for x in split["values"]] if split else [None]
    if split:                                                         # нэг хэсэг ч том бол бүлэглэнэ
        per = max(1, MAX_CELLS // (total // len(split["values"])))
        chunks = [split["values"][i:i + per] for i in range(0, len(split["values"]), per)]
    rows = []
    for ch in chunks:
        sel = [(v["code"], ch if split and v["code"] == split["code"] else v["values"]) for v in vars_]
        res = post(path, sel)
        codes = [c["code"] for c in res["columns"] if c.get("type") != "c"]
        for d in res["data"]:
            raw = d["values"][0]
            val = None if raw in ("", "..", ".", "-", "x") else float(str(raw).replace(",", ""))
            rec = {c: labels[c].get(k, k) for c, k in zip(codes, d["key"])}
            rec[tcode] = fix_t(rec.get(tcode, ""))                    # хугацааг засварлана
            rows.append(rec | {"value": val})
        time.sleep(0.5)
    dims = [c for c in names if c != tcode]
    # CSV (Excel-д нээгдэх, кирилл зөв)
    with open(os.path.join(STATS, name + ".csv"), "w", encoding="utf-8-sig") as f:
        f.write(",".join(["time"] + [names[c] for c in dims] + ["value"]) + "\n")
        for r in rows:
            f.write(",".join([r[tcode]] + ['"' + r[c].replace('"', "'") + '"' for c in dims] + ["" if r["value"] is None else str(r["value"])]) + "\n")
    # Судлаачийн JSON: хугацааны тэнхлэг + цуваа бүр (хэмжигдэхүүний хослол)
    times = sorted({r[tcode] for r in rows if re.match(r"^\d{4}", r[tcode])})
    ti = {t: i for i, t in enumerate(times)}
    series = {}
    for r in rows:
        if r[tcode] not in ti:
            continue
        key = tuple(r[c] for c in dims)
        series.setdefault(key, [None] * len(times))[ti[r[tcode]]] = r["value"]
    out = {"name": name, "title": title, "unit": unit, "source": "ҮСХ · data.1212.mn · " + path.split("/")[-1].replace(".px", ""),
           "dims": [names[c] for c in dims], "dimValues": [sorted({k[i] for k in series}) for i in range(len(dims))],
           "times": times, "series": [{"k": list(k), "v": v} for k, v in series.items() if any(x is not None for x in v)]}
    json.dump(out, open(os.path.join(EXPL, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"✓ {name}: {len(rows)} мөр, {len(out['series'])} цуваа, {times[0] if times else '-'}..{times[-1] if times else '-'}")
    return {"name": name, "title": title, "unit": unit, "dims": out["dims"], "times": [times[0], times[-1]] if times else [], "n": len(out["series"])}


if __name__ == "__main__":
    index = []
    for ds in DATASETS:
        try:
            index.append(fetch(*ds))
        except Exception as e:
            ERR.append(f"{ds[0]}: {e}")
            print("✗", ds[0], e, file=sys.stderr)
    json.dump({"datasets": index, "errors": ERR}, open(os.path.join(EXPL, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("алдаа:", ERR)
