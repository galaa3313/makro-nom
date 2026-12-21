# -*- coding: utf-8 -*-
"""
ҮСХ-ны (data.1212.mn) PxWeb API-ийн БҮХ хүснэгтийн жагсаалтыг татна.
Гаралт: data/catalog.json  [{path, title, updated}]  — шинэ хүснэгт хайхад ашиглана.
"""
import json                                                           # JSON бичих
import os                                                             # зам
import time                                                           # хүсэлтийн хооронд түр хүлээх
import urllib.parse                                                   # URL кодлох

import requests                                                       # HTTP

BASE = "https://data.1212.mn/api/v1/en/NSO/"                          # үндсэн хаяг
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # repo
out = []                                                              # олдсон хүснэгтүүд


def walk(path, depth=0):
    """Хавтас бүрийг дотогшоо (рекурсив) уншина."""
    if depth > 6:
        return
    try:
        items = requests.get(BASE + urllib.parse.quote(path), timeout=60).json()
    except Exception as e:                                            # алдаа гарвал алгасна
        print("алдаа:", path, e)
        return
    time.sleep(0.2)                                                   # серверт ачаалал өгөхгүй
    for it in items:
        p = (path + "/" if path else "") + it["id"]
        if it.get("type") == "t":                                     # хүснэгт
            out.append({"path": p, "title": it.get("text", ""), "updated": it.get("updated", "")})
        elif it.get("type") == "l":                                   # хавтас
            walk(p, depth + 1)


walk("")
json.dump(out, open(os.path.join(ROOT, "data", "catalog.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("хүснэгт:", len(out))
