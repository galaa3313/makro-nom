#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
# shoot.py — Дизайны харьцуулалтын НИЙТЛЭГ хэсэг (baseline.py, compare.py, site_check.py ашиглана)
#
# Томьёо:  Зураг = таб × өргөн (390 / 1300) × сэдэв (light / dark)
#          Зөрүү % = (өнгө нь > 24-өөр өөрчлөгдсөн пиксел + өндрийн зөрүүний мөр) ÷ нийт пиксел × 100
# =====================================================================

import asyncio                                    # олон горимыг зэрэг зурах
import json                                       # тайлан хадгалах
import os                                         # хавтас, файл
import numpy as np                                # пиксел тооцоо (хурдан)
from PIL import Image                             # PNG унших

URL = os.environ.get("SITE_URL", "http://localhost:8765/index.html")   # шалгах хуудас
BASE_DIR = "/tmp/design_base"                     # суурь (baseline) зургийн хавтас
NOW_DIR = "/tmp/design_now"                       # одоогийн зургийн хавтас
OK_FILE = "/tmp/design_ok.txt"                    # зориуд өөрчилсөн табууд (мөр бүрт «таб» эсвэл «таб_390_dark»)
MODES = [(390, "light"), (390, "dark"), (1300, "light"), (1300, "dark")]   # 4 горим
MAX_H = 3000                                      # нэг зургийн дээд өндөр (px) — хурдны төлөө
PIX_TOL = 24                                      # нэг сувгийн зөрүү үүнээс их бол «өөрчлөгдсөн пиксел»
LIMIT_PCT = 8.0                                   # үүнээс их зөрүүтэй таб = WARN

# Таб нээх JS: бүлгийн товч → табын товч → дээш гүйлгэнэ (site_check.goto_tab-тай ижил)
GO_JS = """([p,g])=>{const s=document.querySelector('.sec[data-g="'+g+'"]'); if(s) s.click();
  const t=document.querySelector('.tab[data-p="'+p+'"][data-g="'+g+'"]')||document.querySelector('.tab[data-p="'+p+'"]');
  if(t) t.click(); window.scrollTo(0,0);
  const e=document.getElementById('pane-'+p); return e?Math.ceil(document.documentElement.scrollHeight):0}"""
# Хөдөлгөөн, курсор анивчилтыг унтраах CSS (зураг тогтвортой гарна)
STILL_CSS = "*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}"


async def shoot_mode(browser, width, theme, outdir, tabs=None):
    """Нэг горимоор (өргөн+сэдэв) бүх табын зургийг outdir-д хадгална. Буцаах: зургийн тоо."""
    ctx = await browser.new_context(viewport={"width": width, "height": 900},     # дэлгэцийн хэмжээ
                                    color_scheme=theme, reduced_motion="reduce",  # системийн сэдэв, хөдөлгөөнгүй
                                    is_mobile=width < 500, has_touch=width < 500)  # утас бол mobile
    await ctx.add_init_script(f"try{{localStorage.setItem('theme','{theme}')}}catch(e){{}}")  # сайтын сэдэв
    await ctx.route("**/cdn.jsdelivr.net/**", lambda r: r.abort())                # гадаад CDN хаана
    page = await ctx.new_page()                                                   # шинэ таб
    page.set_default_timeout(15000)                                               # алхмын хугацааны хязгаар
    n = 0                                                                         # авсан зургийн тоо
    try:
        await page.goto(URL, wait_until="load")                                   # хуудас ачаална
        await page.add_style_tag(content=STILL_CSS)                               # хөдөлгөөн унтраана
        await page.evaluate("document.fonts.ready.then(()=>1)")                   # фонт ачаалагдахыг хүлээнэ
        if tabs is None:                                                          # табын жагсаалт өгөөгүй бол уншина
            tabs = await page.evaluate("()=>[...document.querySelectorAll('.tab[data-p]')].map(t=>[t.dataset.p,t.dataset.g])")
        for p, g in tabs:                                                         # таб бүрээр
            h = await page.evaluate(GO_JS, [p, g])                                # табыг нээнэ
            await page.wait_for_timeout(200)                                      # график зурагдахыг хүлээнэ
            h = min(max(h, 900), MAX_H)                                           # зургийн өндөр (дээд хязгаартай)
            await page.screenshot(path=f"{outdir}/{p}_{width}_{theme}.png",       # файл: таб_өргөн_сэдэв.png
                                  full_page=True, clip={"x": 0, "y": 0, "width": width, "height": h})
            n += 1                                                                # тоолно
    finally:
        await ctx.close()                                                         # context хаана
    return n                                                                      # зургийн тоо


QUICK_MODES = [(390, "light"), (1300, "dark")]   # site_check-ийн хурдан горим: 2 өргөн × 2 сэдвийг хамарна


async def shoot_all(browser, outdir, tabs=None, modes=None):
    """Горимуудыг зэрэг зурна (нэг хөтөч, горим бүрт нэг context). modes=None → бүх 4."""
    modes = modes or MODES                                                        # анхдагч: 4 горим
    os.makedirs(outdir, exist_ok=True)                                            # хавтас үүсгэнэ
    for f in os.listdir(outdir):                                                  # хуучин зургийг цэвэрлэнэ
        if f.endswith(".png"):
            os.remove(os.path.join(outdir, f))
    rs = await asyncio.gather(*[shoot_mode(browser, w, t, outdir, tabs) for w, t in modes])  # зэрэг
    return sum(rs)                                                                # нийт зураг


def diff_pct(a_path, b_path):
    """Хоёр PNG-ийн зөрүүний хувь (өндөр өөр бол илүү мөрийг бүхэлд нь зөрүү гэж тооцно)."""
    a = np.asarray(Image.open(a_path).convert("RGB"), dtype=np.int16)            # суурь зураг
    b = np.asarray(Image.open(b_path).convert("RGB"), dtype=np.int16)            # одоогийн зураг
    w = min(a.shape[1], b.shape[1])                                               # нийтлэг өргөн
    h = min(a.shape[0], b.shape[0])                                               # нийтлэг өндөр
    hmax = max(a.shape[0], b.shape[0])                                            # их өндөр
    d = np.abs(a[:h, :w] - b[:h, :w]).max(axis=2) > PIX_TOL                       # өөрчлөгдсөн пикселийн маск
    changed = int(d.sum()) + (hmax - h) * w                                       # + илүү мөрүүд
    return 100.0 * changed / (hmax * w)                                           # хувь


def ok_list():
    """/tmp/design_ok.txt-аас зориуд өөрчилсөн табуудын жагсаалт уншина."""
    if not os.path.exists(OK_FILE):                                               # файл алга
        return set()
    with open(OK_FILE) as f:
        return {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}  # хоосон, #тайлбар мөрийг алгасна


def compare_dirs(base=BASE_DIR, now=NOW_DIR, modes=None):
    """Суурь ба одоогийн зургийг харьцуулж [(нэр, хувь, зөвшөөрсөн эсэх)] буцаана (их зөрүү эхэнд). modes = зөвхөн эдгээр горим."""
    want = {f"_{w}_{t}.png" for w, t in (modes or MODES)}                          # харьцуулах горимын төгсгөл
    ok = ok_list()                                                                # зөвшөөрсөн жагсаалт
    out = []                                                                      # үр дүн
    for f in sorted(os.listdir(base)):                                            # суурь зураг бүрээр
        if not f.endswith(".png") or not any(f.endswith(x) for x in want):   # өөр горим → алгасна
            continue
        name = f[:-4]                                                             # «таб_390_dark»
        tab = name.split("_")[0]                                                  # «таб»
        nf = os.path.join(now, f)                                                 # одоогийн файл
        pct = diff_pct(os.path.join(base, f), nf) if os.path.exists(nf) else 100.0  # алга бол 100%
        out.append((name, round(pct, 2), tab in ok or name in ok))               # нэмнэ
    for f in sorted(os.listdir(now)):                                             # шинэ таб (суурьт байхгүй)
        if f.endswith(".png") and any(f.endswith(x) for x in want) and not os.path.exists(os.path.join(base, f)):
            out.append((f[:-4] + " (шинэ)", 100.0, f.split("_")[0] in ok))
    out.sort(key=lambda r: -r[1])                                                 # их зөрүү эхэнд
    with open(os.path.join(now, "report.json"), "w") as fh:                       # JSON тайлан
        json.dump(out, fh, ensure_ascii=False, indent=1)
    return out
