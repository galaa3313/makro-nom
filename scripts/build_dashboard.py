# -*- coding: utf-8 -*-
"""
ДАШБОАРД БҮТЭЭХ: data/model.json + data/history/panel.csv + data/makro_history.xlsx
→ dashboard.html (нэг файл, өгөгдөл дотроо, интернэтгүй ч нээгдэнэ, татах товчтой)
"""
import base64                                                         # Excel-ийг файл дотор суулгах
import json                                                           # JSON
import os                                                             # зам

import pandas as pd                                                   # хүснэгт

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # repo
RAW = "https://raw.githubusercontent.com/galaa3313/makro-nom/main/"   # GitHub дээрх шинэ хувилбар

model = json.load(open(os.path.join(ROOT, "data", "model.json"), encoding="utf-8"))
P = pd.read_csv(os.path.join(ROOT, "data", "history", "panel.csv"))
cols = ["month", "usd", "past12", "y12", "drift", "index", "forecast", "coal_kt", "exp_musd", "imp_musd",
        "ca_musd", "res_flow_musd", "cpi_yoy", "policy_rate", "copper_usd_t", "gold_usd_oz", "fed_upper",
        "top20", "mcap_bn", "stock_turnover_mn",
        "f_coal", "f_ca12", "f_metal", "f_real", "f_imp", "f_res12", "f_fed6"]
rows = P[cols].round(3).astype(object).where(P[cols].notna(), None).values.tolist()   # NaN → null
xlsx = base64.b64encode(open(os.path.join(ROOT, "data", "makro_history.xlsx"), "rb").read()).decode()
csv_txt = P[cols].to_csv(index=False)

html = open(os.path.join(ROOT, "scripts", "dashboard_template.html"), encoding="utf-8").read()
html = (html.replace("/*MODEL*/null", json.dumps(model, ensure_ascii=False))
            .replace("/*COLS*/[]", json.dumps(cols))
            .replace("/*ROWS*/[]", json.dumps(rows, ensure_ascii=False))
            .replace("/*XLSX*/\"\"", json.dumps(xlsx))
            .replace("/*CSV*/\"\"", json.dumps(csv_txt, ensure_ascii=False))
            .replace("/*RAW*/\"\"", json.dumps(RAW)))
open(os.path.join(ROOT, "dashboard.html"), "w", encoding="utf-8").write(html)
print("dashboard.html:", round(len(html) / 1024), "KB")
