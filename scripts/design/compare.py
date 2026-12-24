#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# compare.py — Одоогийн сайтыг дахин зурж (/tmp/design_now/) суурьтай харьцуулна.
# Томьёо: зөрүү % > 8 ба /tmp/design_ok.txt-д байхгүй = WARN (санамсаргүй дизайн эвдрэл байж болзошгүй)
# Ажиллуулах: python3 scripts/design/compare.py      (--no-shoot = зөвхөн байгаа зургийг харьцуулна)
# Зориуд өөрчилсөн бол: echo "fin" >> /tmp/design_ok.txt  (эсвэл «fin_390_dark» гэх мэт нэг горим)
import asyncio                                    # async
import os                                         # зам
import sys                                        # аргумент
import time                                       # хугацаа
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # shoot.py-г олох
from playwright.async_api import async_playwright  # хөтөч
import shoot                                      # нийтлэг функцууд


async def main():
    t0 = time.time()                              # эхлэх цаг
    if not os.path.isdir(shoot.BASE_DIR):         # суурь алга бол эхлээд baseline.py
        print("Суурь алга: эхлээд python3 scripts/design/baseline.py"); return 2
    if "--no-shoot" not in sys.argv:              # дахин зурах
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=["--disable-gpu"])
            await shoot.shoot_all(browser, shoot.NOW_DIR)
            await browser.close()
    rows = shoot.compare_dirs()                   # харьцуулна
    bad = 0                                       # хязгаараас их, зөвшөөрөгдөөгүй тоо
    for name, pct, ok in rows:                    # мөр бүр
        lvl = "OK  " if pct <= shoot.LIMIT_PCT else ("ЗӨВ " if ok else "WARN")   # түвшин
        bad += lvl == "WARN"
        if pct > 0.5 or "-v" in sys.argv:         # бараг ижлийг нууна
            print(f"{lvl} {name:28} {pct:6.2f}%")
    print(f"\nДҮН: {len(rows)} зураг, >{shoot.LIMIT_PCT}% зөвшөөрөгдөөгүй {bad} · {time.time()-t0:.1f} с · {shoot.NOW_DIR}/report.json")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
