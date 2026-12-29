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
    ("pop_aimag", "Жилийн дундаж нийт хүн ам (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_002V1.px"),
    ("pop_soum", "Жилийн дундаж оршин суугч хүн ам (сум, дүүрэг)", "хүн", "Regional development/Population and household/DT_NSO_0300_002V4.px"),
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
    ("pop_age_sex", "Оны эцсийн хүн ам, нас хүйсээр (жилээр)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_003V1.px"),
    ("pop_location", "Оны эцсийн хүн ам, хот хөдөөгөөр (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_004V1.px"),
    ("pop_urban_sex", "Оны эцсийн хүн ам, хүйс ба хот/хөдөөгөөр", "хүн", "Population, household/1_Population, household/DT_NSO_0300_027V1.px"),
    ("households", "Өрхийн тоо (аймаг, нийслэл)", "өрх", "Population, household/1_Population, household/DT_NSO_0300_033V1.px"),
    ("density", "Хүн амын нягтрал (аймаг, нийслэл)", "хүн/км²", "Population, household/1_Population, household/DT_NSO_0300_034V1.px"),
    ("dependency", "Хүн амын хараат байдлын харьцаа", "%", "Population, household/1_Population, household/DT_NSO_0300_035V1.px"),
    ("births_aimag", "Төрөлт (аймаг, нийслэл)", "хүн", "Population, household/2_Regular movement of population/DT_NSO_0300_036V1.px"),
    ("deaths_aimag", "Нас баралт (аймаг, нийслэл)", "хүн", "Population, household/2_Regular movement of population/DT_NSO_0300_036V2.px"),
    ("natural_rate", "Төрөлт, нас баралт, өсөлт 1000 хүнд", "‰", "Population, household/2_Regular movement of population/DT_NSO_0300_024V1.px"),
    ("migration", "Хүн амын шилжих хөдөлгөөн (аймаг, нийслэл)", "хүн", "Population, household/1_Population, household/DT_NSO_0300_040V1.px"),
    ("life_exp", "Дундаж наслалт хүйсээр (аймаг, нийслэл)", "нас", "Population, household/2_Regular movement of population/DT_NSO_0300_030V1.px"),
    ("pop_projection", "ҮСХ-ны хүн амын төсөөлөл 2020–2050", "хүн", "Population, household/4_Population projection/DT_NSO_0300_076V13.px"),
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
# R13-5: ижил «хүн ам» гэсэн 3 өөр тоог ялгах тодорхойлолт (ҮСХ-ны хүснэгтийн англи гарчгаас: MID-YEAR TOTAL / MID-YEAR RESIDENT / POPULATION OF MONGOLIA)
DS_NOTES = {
    "pop_aimag": "Жилийн дундаж НИЙТ хүн ам (ҮСХ: MID-YEAR TOTAL POPULATION, DT_NSO_0300_002V1) = (өмнөх оны эцсийн + энэ оны эцсийн хүн ам) ÷ 2.",   # дундаж = 2 оны эцсийн дундаж
    "pop_soum": "Жилийн дундаж ОРШИН СУУГЧ хүн ам (ҮСХ: MID-YEAR RESIDENT POPULATION, DT_NSO_0300_002V4) — «нийт хүн ам»-аас өөр тодорхойлолт тул аймгийн хүснэгтийн «Жилийн дундаж нийт хүн ам»-аас бага гарна.",   # оршин суугч ≠ нийт
    "pop_age_sex": "Оны эцсийн хүн ам (ҮСХ: POPULATION OF MONGOLIA, DT_NSO_0300_003V1) — 12-р сарын 31-ний байдлаар.",   # оны эцэс
    "pop_location": "Оны эцсийн хүн ам (ҮСХ: POPULATION OF MONGOLIA, DT_NSO_0300_004V1) — 12-р сарын 31-ний байдлаар.",   # оны эцэс
    "pop_urban_sex": "Оны эцсийн хүн ам (ҮСХ: POPULATION OF MONGOLIA, DT_NSO_0300_027V1) — 12-р сарын 31-ний байдлаар.",   # оны эцэс
    "pop_projection": "ҮСХ-ны хүн амын ТӨСӨӨЛӨЛ (DT_NSO_0300_076V13) — бодит тоо биш, урьдчилсан тооцоо.",   # төсөөлөл ≠ бодит
}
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
    s = f"{s[:4]}-{s[5:]}" if re.match(r"^\d{4}\.\d{2}$", s) else s    # 80.exfresh: «2026.02» (ҮСХ цэгээр бичсэн сар) → «2026-02»
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)            # долоо хоногийн огноо → YYYY-MM-DD
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else s


def dup_time_labels(rows, tcode):
    """R13-4: өөр өөр хугацааны кодтой атлаа ижил шошготой («2026-03» ×2 г.м.) хугацааг олно."""
    seen = {}                                                         # шошго → кодуудын олонлог
    for r in rows:
        if r.get("_tc") is not None:                                  # код мэдэгдэж байвал л тоолно
            seen.setdefault(r[tcode], set()).add(r["_tc"])
    return {t for t, cs in seen.items() if len(cs) > 1}              # 2+ кодтой шошго = давхардал


def code_to_time(c):
    """R13-4: ҮСХ-ны хугацааны кодыг огноо болгоно («202604»/«2026M04» → «2026-04»); танихгүй бол None."""
    m = re.fullmatch(r"(\d{4})M?(\d{2})", str(c).strip())             # сарын код
    return f"{m.group(1)}-{m.group(2)}" if m and 1 <= int(m.group(2)) <= 12 else None


def relabel_from_code(rows, tcode, dup_t):
    """R13-4: давхардсан шошготой мөрийг кодоос нь гаргасан огноогоор солино (код танигдахгүй бол хэвээр үлдээнэ)."""
    for r in rows:
        if r[tcode] in dup_t:                                         # зөвхөн давхардсан шошготой мөр
            t = code_to_time(r.get("_tc"))                            # кодоос огноо
            if t:                                                     # танигдсан бол солино
                r[tcode] = t


def _csv_rows(name):
    """data/stats/<нэр>.csv-ийг (толгойгүй) мөрүүдээр уншина."""
    import csv                                                        # CSV уншигч
    with open(os.path.join(STATS, name + ".csv"), encoding="utf-8-sig") as f:
        return list(csv.reader(f))[1:]


def repair_budget_bal(tol=1.0):
    """R13-4: ҮСХ DT_NSO_0800_008V1 хүснэгтэд зарим сарын шошго давхардаж ирдэг (2026-12: 2026-04 → «2026-03»,
    2026-10 ба 2026-11 → «2026-09»), тул эдгээр нь судлаачид дутуу/хуучин харагддаг. Давхардсан мөр бүрийг ҮСХ-ны
    өөрийн тэнцэтгэлээр зөв сард нь оноож JSON-г дахин бүтээнэ:
        тэнцэл (өссөн дүн) = тэнцвэржүүлсэн орлого (DT_NSO_0800_002V1) − нийт зарлага (DT_NSO_0800_005V1), сая ₮.
    Тоо зохиохгүй: утга бүр нь ҮСХ-ны budget_bal хүснэгтийнх; зөвхөн сарын шошгыг ±tol сая ₮ таарсан ганц сараар ононо."""
    try:
        bal = _csv_rows("budget_bal")                                 # [хугацаа, "Balance", утга]
        rev, exp_ = _csv_rows("budget_rev"), _csv_rows("budget_exp")  # орлого, зарлага (өссөн дүнгийн мөрүүд)
    except FileNotFoundError as e:                                    # CSV алга бол алгасна
        print("  ⚠ budget_bal засвар алгасав:", e, file=sys.stderr)
        return None
    rv = {r[0]: float(r[3]) for r in rev if r[1] == "Reporting period" and r[2] == "Total equilibrated revenue and grants" and r[3]}   # тэнцвэржүүлсэн орлого
    ex = {r[0]: float(r[3]) for r in exp_ if r[1] == "Reporting period" and r[2] == "Total expenditure and net lending" and r[3]}      # нийт зарлага
    ident = {m: rv[m] - ex[m] for m in rv if m in ex}                 # сар бүрийн тэнцэтгэлийн тэнцэл
    from collections import Counter                                   # шошго тоолох
    cnt = Counter(r[0] for r in bal)                                  # шошго хэдэн удаа гарсан
    val = {r[0]: float(r[2]) for r in bal if cnt[r[0]] == 1 and r[2]}   # давхардаагүй шошго → утга (хэвээр)
    moved, unresolved = [], []                                        # шилжүүлсэн / оноож чадаагүй мөрүүд
    for t, _, v in bal:
        if cnt[t] == 1 or not v:                                      # зөвхөн давхардсан шошготой мөр
            continue
        v = float(v)
        cand = [m for m, x in ident.items() if abs(x - v) <= tol and m not in val]   # тэнцэтгэлтэй таарах, хоосон сар
        if len(cand) == 1:                                            # яг ганц сар таарвал ононо
            val[cand[0]] = v
            moved.append({"label": t, "month": cand[0], "value": v})
        else:                                                         # таараагүй/олон таарвал хаяж, тэмдэглэнэ
            unresolved.append({"label": t, "value": v})
    times = sorted(val)                                               # хугацааны тэнхлэг
    ym = lambda t: int(t[:4]) * 12 + int(t[5:7]) - 1                  # «YYYY-MM» → сарын дугаар
    have = set(times)
    gaps = [f"{k // 12}-{k % 12 + 1:02d}" for k in range(ym(times[0]), ym(times[-1]) + 1) if f"{k // 12}-{k % 12 + 1:02d}" not in have]   # дутуу сарууд
    chk = [abs(val[m] - ident[m]) <= tol for m in times if m in ident]   # сар бүр тэнцэтгэлтэй таарах эсэх (шалгалт; хуучин он засвартай)
    p = os.path.join(EXPL, "budget_bal.json")
    d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"name": "budget_bal", "dims": ["Total"], "dimValues": [["Balance"]]}
    d["times"], d["series"] = times, [{"k": ["Balance"], "v": [val[t] for t in times]}]   # дахин бүтээсэн цуваа
    note = ("ҮСХ-ны хүснэгтэд " + ", ".join(f"{x['month']} сарын утга «{x['label']}» шошготой" for x in sorted(moved, key=lambda x: x["month"]) if x["month"] != x["label"])
            + " ирсэн тул орлого − зарлагын тэнцэтгэлээр (DT_NSO_0800_002V1/005V1) зөв сард нь оноов.") if any(x["month"] != x["label"] for x in moved) else None
    d["repair"] = {"moved": moved, "unresolved": unresolved, "identity_match": f"{sum(chk)}/{len(chk)} сар",
                   "rule": "тэнцэл = тэнцвэржүүлсэн орлого − нийт зарлага (өссөн дүн), ±%g сая ₮" % tol}   # засварын бүртгэл
    for k in ("note", "gaps", "dup_times"):                           # өмнөх тэмдэглэлийг шинэчилнэ
        d.pop(k, None)
    if note:
        d["note"] = note                                              # хуудсанд харуулах тайлбар
    if gaps:
        d["gaps"] = gaps                                              # ⚠ ҮСХ-д байхгүй сарууд
    if unresolved:
        d["dup_times"] = sorted({x["label"] for x in unresolved})     # ⚠ оноож чадаагүй шошго
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"✓ budget_bal засвар: {len(moved)} мөр оноов, {len(unresolved)} үлдсэн, дутуу сар {gaps or 'алга'}, {times[0]}..{times[-1]}")
    return d


def sync_meta():
    """R13-5/R13-4: DATASETS-ийн гарчиг ба DS_NOTES-ыг аль хэдийн татсан JSON ба index.json-д сүлжээгүйгээр хэрэглэнэ."""
    ip = os.path.join(EXPL, "index.json")
    idx = json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else {"datasets": []}
    for name, title, unit, path in DATASETS:
        p = os.path.join(EXPL, name + ".json")
        if not os.path.exists(p):                                     # татагдаагүй бол алгасна
            continue
        d = json.load(open(p, encoding="utf-8"))
        ch = d.get("title") != title or d.get("note") != DS_NOTES.get(name, d.get("note"))   # өөрчлөлт байгаа эсэх
        d["title"] = title                                            # шинэ гарчиг
        if name in DS_NOTES:
            d["note"] = DS_NOTES[name]                                # тодорхойлолт
        if ch:                                                        # өөрчлөгдсөн бол л бичнэ
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        for e in idx.get("datasets", []):                             # жагсаалтын мөрийг шинэчилнэ
            if e.get("name") == name:
                e["title"] = title
                e["times"] = [d["times"][0], d["times"][-1]] if d.get("times") else e.get("times")   # хугацааны хүрээ
    json.dump(idx, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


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


LEAD_ZERO_NULL = {"loan_rates"}                                       # R39-8: эхний 0-ийг null болгох хүүгийн өгөгдөл (бодлогын хүү, зээлийн хүү 0% байдаггүй)


def rate_zero_null(d):
    """80.exfresh: зээлийн хүүгийн цуваанд ҮСХ зээл олгоогүй (өгөгдөлгүй) сарыг 0.0 гэж өгдөг → бүх 0-ийг null болгоно; цуваа, бусад утгыг хасахгүй."""
    n = 0                                                             # null болгосон утгын тоо
    for _s in d.get("series") or []:                                  # цуваа бүр
        for _i, _x in enumerate(_s.get("v") or []):                   # сар бүр
            if _x == 0:                                               # 0% зээлийн хүү байдаггүй → өгөгдөлгүй сар
                _s["v"][_i] = None; n += 1                            # → null (тоо зохиохгүй, зөвхөн «алга» гэж тэмдэглэнэ)
    if n:                                                             # өөрчилсөн бол
        d["zero_null"] = "0.0 = тухайн сард зээл олгоогүй (ҮСХ 0 гэж бичдэг) → хоосон (null) гэж харуулав"   # тайлбар
    return n                                                          # тоог буцаана


def rate_zero_null_offline():
    """80.exfresh: сүлжээгүйгээр аль хэдийн татсан LEAD_ZERO_NULL файлуудад rate_zero_null-ийг хэрэглэнэ."""
    for name in sorted(LEAD_ZERO_NULL):                               # хүүгийн өгөгдөл бүр
        p = os.path.join(EXPL, name + ".json")                        # файлын зам
        if not os.path.exists(p):                                     # татагдаагүй бол
            continue                                                  # алгасна
        d = json.load(open(p, encoding="utf-8"))                      # уншина
        n = rate_zero_null(d)                                         # 0 → null
        if n:                                                         # өөрчлөгдсөн бол л бичнэ
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))   # хадгална
        print(f"✓ {name}: {n} утга 0 → null")                         # тайлан


PPI_ZERO_CHECK = {"ppi_industry", "ppi_transport"}                    # 80.exfresh: 0.0-ийг суурь индексээр шалгах ҮҮИ-ийн өгөгдөл


def ppi_zero_verify(d):
    """80.exfresh: ҮҮИ-ийн өөрчлөлтийн 0.0 нь жинхэнэ эсэхийг ижил хүснэгтийн суурь индексээр (2024=100) шалгана; утгыг өөрчлөхгүй, зөвхөн тэмдэглэнэ."""
    T = [str(t).replace(".", "-") for t in d.get("times") or []]       # хугацаа (цэгийг зураасаар)
    ti = {t: i for i, t in enumerate(T)}                              # хугацаа → индекс
    base = {s["k"][-1]: s["v"] for s in d.get("series") or [] if str(s["k"][0]).startswith("Base")}   # дэд салбар → суурь индексийн цуваа
    ok = bad = unv = 0                                                # таарсан, зөрсөн, шалгах боломжгүй
    for s in d.get("series") or []:                                   # цуваа бүр
        ind = str(s["k"][0])                                          # үзүүлэлт (өмнөх сар/оны эцэс/өмнөх оны мөн үе)
        if ind.startswith("Base"):                                    # суурь индекс өөрөө
            continue                                                  # алгасна
        b = base.get(s["k"][-1])                                      # тухайн дэд салбарын суурь индекс
        for i, x in enumerate(s.get("v") or []):                      # сар бүр
            if x != 0 or not re.match(r"^\d{4}-\d{2}$", T[i]):         # зөвхөн сарын 0.0
                continue
            y, m = int(T[i][:4]), int(T[i][5:])                       # он, сар
            if "previous month" in ind:                               # өмнөх сартай харьцуулсан
                r = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"   # өмнөх сар
            elif "end of" in ind:                                     # өмнөх оны эцэстэй
                r = f"{y - 1}-12"                                     # өмнөх оны 12-р сар
            else:                                                     # өмнөх оны мөн үетэй
                r = f"{y - 1}-{m:02d}"                                # өмнөх оны мөн сар
            if b is None or r not in ti or b[ti[r]] in (None, 0) or b[i] is None:   # харьцуулах суурь алга (ж. 2020 он татагдаагүй)
                unv += 1; continue                                    # шалгах боломжгүй гэж тоолно
            if abs(b[i] - b[ti[r]]) / b[ti[r]] < 0.0015:              # суурь индекс өөрчлөгдөөгүй (1 оронтой бутархайн дугуйруулалт)
                ok += 1                                               # 0.0 жинхэнэ (үнэ өөрчлөгдөөгүй)
            else:
                bad += 1                                              # суурь индекс өөрчлөгдсөн атлаа 0.0 → сэжигтэй
    d["zero_real"] = {"ok": ok, "mismatch": bad, "unverified": unv,   # тоог хадгална (QA 80.exfresh ашиглаж болно)
                      "note": "0.0 = үнэ өөрчлөгдөөгүй (суурь индекс 2024=100 тогтмол) — ҮСХ-ны бодит утга, хоосон биш"}   # тайлбар
    return d["zero_real"]                                             # дүнг буцаана


def repair_dot_times():
    """80.exfresh: аль хэдийн татсан JSON-д «2026.02» хэлбэрийн сарыг «2026-02» болгож, хугацааг эрэмбэлнэ (утга хасахгүй)."""
    for p in sorted(os.listdir(EXPL)):                                # explorer файл бүр
        if not p.endswith(".json") or p == "index.json":              # зөвхөн өгөгдлийн файл
            continue
        fp = os.path.join(EXPL, p)                                    # файлын зам
        d = json.load(open(fp, encoding="utf-8"))                     # уншина
        T = d.get("times") if isinstance(d, dict) else None           # хугацааны тэнхлэг
        if not T or not any(re.match(r"^\d{4}\.\d{2}$", str(t)) for t in T):   # цэгтэй сар алга
            continue                                                  # алгасна
        new = [fix_t(str(t)) for t in T]                              # засварласан шошго
        if len(set(new)) != len(new):                                 # засвараар давхардал үүсвэл
            print(f"  ⚠ {p}: «.» засвар давхардал үүсгэнэ — хэвээр үлдээв", file=sys.stderr); continue   # өгөгдөл устгахгүй
        order = sorted(range(len(new)), key=lambda i: new[i])         # шинэ эрэмбэ
        d["times"] = [new[i] for i in order]                          # эрэмбэлсэн хугацаа
        for s in d.get("series") or []:                               # цуваа бүр
            s["v"] = [s["v"][i] for i in order]                       # утгыг ижил эрэмбээр
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))   # хадгална
        print(f"✓ {p}: цэгтэй сарын шошго засав, {d['times'][0]}..{d['times'][-1]}")   # тайлан


def ppi_zero_verify_offline():
    """80.exfresh: сүлжээгүйгээр ҮҮИ-ийн файлуудад ppi_zero_verify-г хэрэглэнэ."""
    for name in sorted(PPI_ZERO_CHECK):                               # ҮҮИ бүр
        p = os.path.join(EXPL, name + ".json")                        # файлын зам
        if not os.path.exists(p):                                     # татагдаагүй бол
            continue                                                  # алгасна
        d = json.load(open(p, encoding="utf-8"))                      # уншина
        z = ppi_zero_verify(d)                                        # шалгана
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))   # хадгална
        print(f"✓ {name}: 0.0 суурь индекстэй таарсан {z['ok']}, зөрсөн {z['mismatch']}, шалгах боломжгүй {z['unverified']}")   # тайлан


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
            rec["_tc"] = d["key"][codes.index(tcode)] if tcode in codes else None   # R13-4: хугацааны КОД (шошго давхардвал кодоор ялгана)
            rows.append(rec | {"value": val})
        time.sleep(0.5)
    dup_t = dup_time_labels(rows, tcode)                              # R13-4: өөр кодтой атлаа ижил шошготой хугацаа
    if dup_t:                                                         # байвал анхааруулж, кодоос шошго гаргахыг оролдоно
        print(f"  ⚠ {name}: хугацааны шошго давхардсан {sorted(dup_t)}", file=sys.stderr)
        relabel_from_code(rows, tcode, dup_t)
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
    if name in LEAD_ZERO_NULL:                                        # 80.exfresh: хүүгийн цуваанд ҮСХ зээл олгоогүй сарыг 0 гэж өгдөг
        rate_zero_null(out)                                           # дундах 0-ийг ч null болгоно (доорх эхний 0-ийн дүрмийг багтаана)
    if name in LEAD_ZERO_NULL:                                        # R39-8: хүүгийн цуваанд ҮСХ өгөгдөлгүй сарыг 0 гэж өгдөг
        for _s in out["series"]:                                      # цуваа бүр (цуваа хасахгүй)
            _st = False                                               # бодит утга эхэлсэн эсэх
            for _i, _x in enumerate(_s["v"]):                         # сар бүр
                if not _st and _x not in (0, None):                   # анхны бодит утга
                    _st = True
                if not _st and _x == 0:                               # эхлээгүй үеийн 0
                    _s["v"][_i] = None                                # → null (өгөгдөлгүй)
    if name in PPI_ZERO_CHECK:                                        # 80.exfresh: ҮҮИ-ийн 0.0-ийг суурь индексээр шалгаж тэмдэглэнэ
        ppi_zero_verify(out)                                          # утгыг өөрчлөхгүй
    if name in DS_NOTES:                                              # R13-5: тодорхойлолтын тайлбар
        out["note"] = DS_NOTES[name]
    left = dup_time_labels(rows, tcode)                               # R13-4: засаж чадаагүй давхардал үлдсэн эсэх
    if left:                                                          # үлдсэн бол хуудсанд ⚠ гаргахаар бичнэ
        out["dup_times"] = sorted(left)
    json.dump(out, open(os.path.join(EXPL, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"✓ {name}: {len(rows)} мөр, {len(out['series'])} цуваа, {times[0] if times else '-'}..{times[-1] if times else '-'}")
    return {"name": name, "title": title, "unit": unit, "dims": out["dims"], "times": [times[0], times[-1]] if times else [], "n": len(out["series"])}


if __name__ == "__main__":
    if "--offline" in sys.argv:                                       # R13-4/5: сүлжээгүйгээр татсан файлыг засаад гарна
        repair_budget_bal()
        rate_zero_null_offline()                                      # 80.exfresh: хүүгийн 0 → null (сүлжээгүй)
        repair_dot_times()                                            # 80.exfresh: «2026.02» → «2026-02»
        ppi_zero_verify_offline()                                     # 80.exfresh: ҮҮИ-ийн 0.0-ийг суурь индексээр шалгана
        sync_meta()
        sys.exit(0)
    index = []
    for ds in DATASETS:
        try:
            index.append(fetch(*ds))
        except Exception as e:
            ERR.append(f"{ds[0]}: {e}")
            print("✗", ds[0], e, file=sys.stderr)
    json.dump({"datasets": index, "errors": ERR}, open(os.path.join(EXPL, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    repair_budget_bal()                                               # R13-4: тэнцлийн давхардсан сарын шошгыг засна
    sync_meta()                                                       # index.json-ий хугацааны хүрээг засварын дараах байдлаар
    print("алдаа:", ERR)
