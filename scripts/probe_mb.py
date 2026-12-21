"""Монголбанкны stat.mongolbank.mn сайтын API хаягийг олох туршилт (нэг удаа ажиллана)."""
import re, requests, json, os                                     # HTTP хүсэлт, текст хайлт
H = {"User-Agent": "Mozilla/5.0 makro-nom research (github.com/galaa3313/makro-nom)"}
out = {}
base = "https://stat.mongolbank.mn"
html = requests.get(base + "/finance", headers=H, timeout=60).text   # SPA-ийн үндсэн HTML
out["html_head"] = html[:3000]
srcs = re.findall(r'src="([^"]+\.js)"', html)                    # JS багцуудын хаяг
out["scripts"] = srcs
found = set()
for s in srcs:
    u = s if s.startswith("http") else base + ("" if s.startswith("/") else "/") + s
    try:
        js = requests.get(u, headers=H, timeout=60).text
    except Exception as e:
        out[u] = str(e); continue
    for m in re.findall(r'["\'`](https?://[^"\'`\s]{5,200}|/api[^"\'`\s]{0,200})["\'`]', js):
        found.add(m)                                              # API хаяг шиг мөрүүд
    for m in re.findall(r'.{80}(?:baseURL|axios\.create|fetch\().{160}', js)[:40]:
        found.add("CTX: " + m)
out["urls"] = sorted(found)
os.makedirs("data/probe", exist_ok=True)
json.dump(out, open("data/probe/mongolbank.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(found), "мөр олдлоо")
