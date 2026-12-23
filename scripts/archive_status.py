# -*- coding: utf-8 -*-
"""
Архивын явцын хуудас: data/archive/status.html
ҮСХ, Монголбанк, Шилэн данс тус бүр хэдэн хувь татагдсан, хэдэн MB, хэзээ шинэчлэгдсэнийг харуулна.
sync.ps1 энэ хуудсыг таны компьютерт «Архивын явц.html» нэрээр хуулна.
"""
import json, os, subprocess                                       # стандарт сангууд
from datetime import datetime, timezone, timedelta                # огноо

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # репоны үндэс
A = os.path.join(ROOT, "data", "archive")                         # архивын тэмдэглэлийн хавтас


def load(n):
    """JSON уншина, байхгүй бол хоосон."""
    p = os.path.join(A, n)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def rel_size(prefix):
    """Нэр нь prefix-ээр эхэлсэн бүх release-ийн нийт хэмжээ (MB) ба файлын тоо."""
    try:
        repo = os.environ.get("AREPO") or "galaa3313/makro-archive"                    # архивын репо (private бол makro-archive)
        out = subprocess.run(["gh", "api", f"repos/{repo}/releases?per_page=100", "--jq",
                              f'[.[]|select(.tag_name|startswith("{prefix}"))|.assets[]|.size]|[add, length]'],
                             capture_output=True, text=True, timeout=60).stdout
        s, n = json.loads(out)
        return round((s or 0) / 1e6, 1), n
    except Exception:
        return None, None


nso, mb = load("nso_state.json"), load("mb_state.json")
# Шилэн данс: ажилтан бүрийн тэмдэглэлийг нэгтгэнэ (shilen_state_0.json, _1, _2); байхгүй бол хуучин нэгдсэн файл
import glob
_sh = [json.load(open(f, encoding="utf-8")) for f in sorted(glob.glob(os.path.join(A, "shilen_state_*.json")))] or [load("shilen_state.json")]
_done = {}
for s_ in _sh:
    _done.update(s_.get("done", {}))
_orgs = max((len(s_.get("orgs", [])) for s_ in _sh), default=0)
_years = next((s_.get("summary", {}).get("years") for s_ in _sh if s_.get("summary")), [2026, 2025, 2024, 2023, 2022])
sh = {"summary": {"parts_done": len(_done), "parts_total": _orgs * len(_years), "rows": sum(v.get("rows", 0) for v in _done.values())}} if _orgs else {}
rows = []                                                         # [нэр, дууссан, нийт, нэгж, MB, файл, тайлбар]
s = nso.get("summary", {})
rows.append(["📊 ҮСХ (data.1212.mn)", s.get("ok", 0), s.get("catalog", 1555), "хүснэгт", *rel_size("nso-archive"),
             f"{s.get('cells', 0):,} тоон утга · 3 цаг тутам ~120 хүснэгт"])
r = mb.get("reports", {})
_mok = sum(1 for v in r.values() if v.get("ok"))                  # татагдсан тайлан
_trails = {t for v in r.values() for t in v.get("trail", [])}
_folder = sum(1 for v in r.values() if not v.get("ok") and v.get("name") in _trails)   # дотроо дэд тайлантай хавтас (өөрөө өгөгдөлгүй — зөв)
_mtot = (len(r) - _folder) or 1                                     # жинхэнэ тайлангийн тоо
rows.append(["🏦 Монголбанк (stat.mongolbank.mn)", _mok, _mtot, "тайлан", *rel_size("mb-archive"),
             f"{_folder} хавтсыг тоолоогүй (дотрох тайлангууд нь архивт бий). Үлдсэн {_mtot - _mok} нь «Хүйсээр ангилсан үзүүлэлтүүд»: Монголбанкны API «тохирох үр дүн олдсонгүй» гэж хариулдаг (6 хувилбараар шалгасан)"])
# Шилэн данс — шинэ бөөнөөр татах арга (shilen_bulk_*.json): маягт × сар × бүлэг
_bk = [json.load(open(f, encoding="utf-8")).get("summary", {}) for f in sorted(glob.glob(os.path.join(A, "shilen_bulk_*.json")))]
if _bk:
    bd, bt = sum(b.get("units_done", 0) for b in _bk), sum(b.get("units_total", 0) for b in _bk)
    brows, bgu = sum(b.get("rows", 0) for b in _bk), sum(b.get("gave_up", 0) for b in _bk)
    left = max(0, bt - bd - bgu)
    eta = f" · дуусах хүртэл ~{left / 235 * 0.75:.0f} цаг" if left else " · ✅ дууссан"   # 1 ээлж (45 мин) ≈ 235 нэгж
    rows.append(["🔍 Шилэн данс (shilendans.gov.mn)", bd, bt or 1, "маягт×сар", *rel_size("shilendans-archive"),
                 f"{brows:,} мөр · 18 маягт, бүх байгууллага (5 сая₮+ гүйлгээ, төсөв, худалдан авалт, хандив) · нэг хүсэлтээр бүх байгууллага{eta}" + (f" · {bgu} том хэсгийг дараа хувааж татна" if bgu else "")])
else:
    ss = sh.get("summary", {})
    tot_sh = ss.get("parts_total")
    rows.append(["🔍 Шилэн данс (shilendans.gov.mn)", ss.get("parts_done", 0), tot_sh or 1, "байгууллага×он", *rel_size("shilendans-archive"),
                 (f"{ss.get('rows', 0):,} мөр" if ss else "Бэлтгэж байна")])

ub = datetime.now(timezone.utc) + timedelta(hours=8)              # Улаанбаатарын цаг
html = ['<!doctype html><html lang="mn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Архивын явц</title><style>body{font-family:system-ui,Segoe UI,sans-serif;max-width:820px;margin:24px auto;padding:0 14px;color:#1b2430;background:#f6f7f9}',
        '.c{background:#fff;border-radius:12px;padding:16px 18px;margin:12px 0;box-shadow:0 1px 3px #0001}h1{font-size:22px}.t{font-size:17px;font-weight:700}',
        '.bar{height:14px;background:#e6e9ee;border-radius:8px;overflow:hidden;margin:8px 0}.bar i{display:block;height:100%;background:#2a78d6}',
        '.done i{background:#2e9e5b}.s{color:#5b6573;font-size:13.5px}.big{font-size:26px;font-weight:800}</style></head><body>',
        '<h1>🗄 Монголын өгөгдлийн архив — явц</h1>',
        f'<p class="s">GitHub дээрх байдал: {ub:%Y-%m-%d %H:%M} (УБ цаг). Энэ хуудас <b>sync.ps1</b>-ийг ажиллуулах бүрт шинэчлэгдэнэ.</p>']
for name, done, total, unit, mbs, nfiles, note in rows:
    pct = min(100, round(100 * done / total)) if total else 0
    html.append(f'<div class="c"><div class="t">{name}</div><div class="big">{pct}%{" ✅" if pct >= 100 else ""}</div>'
                f'<div class="bar{" done" if pct >= 100 else ""}"><i style="width:{pct}%"></i></div>'
                f'<div>{done:,} / {total:,} {unit} · GitHub дээр {mbs if mbs is not None else "—"} MB ({nfiles or 0} zip)</div><div class="s">{note}</div></div>')
html.append('<div class="c"><div class="t">💻 Таны компьютер дээр</div><div><!--LOCAL--></div></div>')
html.append('<div class="c s"><b>Хэрхэн ойлгох вэ?</b><br>100% ✅ = тухайн эх сурвалжийг бүрэн татсан. Үүний дараа зөвхөн шинэчлэгдсэн хэсгийг нэмж татна.<br>'
            'Өгөгдлийг <b>data\\</b> хавтаснаас Excel-ээр (.csv) нээнэ. <b>zip\\</b> хавтас = cloud руу хуулах эх хайрцаг.</div></body></html>')
open(os.path.join(A, "status.html"), "w", encoding="utf-8").write("\n".join(html))
print("status.html бэлэн")
