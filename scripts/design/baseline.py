#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# baseline.py — Дизайны СУУРЬ зураг авна: таб бүр × 390/1300 × light/dark → /tmp/design_base/
# Ажиллуулах: (сервер 8765 дээр асаалттай)  python3 scripts/design/baseline.py
# Хэзээ: дизайн «зөв» гэж батлагдсаны дараа (Galaa/Удирдагч зөвшөөрсөн) л шинэчилнэ.
import asyncio                                    # async ажиллуулах
import os                                         # зам
import sys                                        # импортын зам
import time                                       # хугацаа хэмжих
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # shoot.py-г олох
from playwright.async_api import async_playwright  # хөтөч
import shoot                                      # нийтлэг функцууд


async def main():
    t0 = time.time()                              # эхлэх цаг
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--disable-gpu"])   # хөтөч
        n = await shoot.shoot_all(browser, shoot.BASE_DIR)           # 4 горимоор бүх таб
        await browser.close()
    if os.path.exists(shoot.OK_FILE):             # шинэ суурь → өмнөх «зөвшөөрсөн» жагсаалт хүчингүй
        os.remove(shoot.OK_FILE)
    print(f"СУУРЬ: {n} зураг → {shoot.BASE_DIR}  ({time.time()-t0:.1f} с)")

if __name__ == "__main__":
    asyncio.run(main())                           # эхлүүлнэ
