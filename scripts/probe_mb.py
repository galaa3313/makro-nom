"""Монголбанкны stat.mongolbank.mn API-г судлах туршилт: тайлан, индикаторын жагсаалт, өгөгдлийн хүсэлтийн бүтэц."""
import re, requests, json, os                                     # HTTP, текст хайлт
H = {"User-Agent": "Mozilla/5.0 makro-nom research (github.com/galaa3313/makro-nom)"}
API = "https://stat.mongolbank.mn/api/"
out = {}
js = requests.get("https://stat.mongolbank.mn/static/js/main.4d0e6fc6.js", headers=H, timeout=60).text
i = js.find("indicator/data")                                     # өгөгдөл авах хүсэлтийн биеийн бүтэц
out["ctx_data"] = js[max(0, i - 2500): i + 600]
for k in ("report/main", "report/list", "indicator/list"):
    j = js.find(k); out["ctx_" + k] = js[max(0, j - 700): j + 300]
def post(path, body=None):                                        # API дуудлага (POST)
    try:
        r = requests.post(API + path, headers=H | ({"Content-Type": "application/json"} if body else {}),
                          data=json.dumps(body) if body else None, timeout=60)
        return r.json()
    except Exception as e:
        return {"err": str(e)}
out["main"] = {p: post(f"report/main?lang=mn&parentId={p}") for p in range(0, 12)}
lists = {}
for p, v in out["main"].items():                                  # тайлан бүрийн дэд жагсаалт
    for x in (v.get("result") or []) if isinstance(v, dict) else []:
        rid = x.get("id") or x.get("ID")
        if rid is not None and rid not in lists:
            lists[rid] = post(f"report/list?lang=mn&parentId={rid}")
out["lists"] = lists
ind = {}
def walk(nodes):                                                  # модны бүх зангилааг гүйнэ
    for n in nodes or []:
        yield n
        yield from walk(n.get("children") or n.get("CHILDREN"))
for rid, v in lists.items():
    for n in walk(v.get("result") if isinstance(v, dict) else []):
        nid = n.get("id") or n.get("ID")
        name = str(n.get("name") or n.get("NAME") or "")
        if nid is not None and ("хүү" in name.lower() or "rate" in name.lower()):
            ind[f"{nid}:{name}"] = post(f"indicator/list?lang=mn&reportId={nid}")
out["indicators"] = ind
os.makedirs("data/probe", exist_ok=True)
json.dump(out, open("data/probe/mongolbank.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(lists), len(ind))
