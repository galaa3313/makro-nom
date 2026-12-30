# Аюулгүй байдлын тайлан

Огноо: 2026-12-30 · Шалгасан: Аюулгүй байдлын ажилтан (баг-ийн 5-р үүрэг)

> Шинэ мөчлөгийн тайлан энэ хэсгийн хамгийн дээр бичигдэнэ; өмнөх мөчлөгүүд (2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 28, 30, 32, 36, 40) доор хадгалагдсан.

## Мөчлөг 41 — 2026-12-30

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 40-ийн аудит (`4ff013f`)-аас `9461ee2` хүртэлх **9 commit** (хүний: мөчлөг 40, 40б, 40в, `news.yml` засвар `0c774cd`; бот: мэдээ ×2, түүх+загвар ×3; 32 файл, +2158/−85979 — хасалтын бараг бүгд `data/stats/mb_*.csv`-ийн хүүгийн цувааг дахин үүсгэсэн бот, нууц/хувь хүнтэй холбоогүй). Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/bx.json`, `data/makro_panel.csv`-ийг зөвхөн уншив. `scripts/news_fetch.py --selftest` (сүлжээгүй) ажиллуулав. GitHub тохиргоог REST API-гаар (зөвхөн унших) шалгав. Гадны сайт руу хандаагүй. Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл:мөр, тоо.

### Дүн: шинэ — өндөр **0** · дунд **0** · бага **0** · мэдээлэл **1** · засагдсан **4** (яаралтай зүйл байхгүй)

### 1. Өмнөх олдворын төлөв (мөчлөг 36, 40)
| # | Төлөв | Файл | Юу |
|---|---|---|---|
| 36-2 / 40-санал 1 | ✅ **Засагдсан** | `.github/workflows/news.yml:40-42` (`0c774cd`, Galaa «тэгээ») | `${{ github.event.inputs.probe }}` одоо `env: PROBE`-оор орж, `run:`-д `"$PROBE"` л ашиглана. 12 workflow-д `run:` дотор `${{ github.event.* }}` **0** (4 оролт бүгд `env:`: `archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`, `news.yml:40`). |
| 40-1.3 | ✅ **Засагдсан** | `scripts/news_fetch.py:70-82` (`host_ok`, `allowed_doms`), `:164-165`, `:262-263`, `:289-292`, `:308-309`, `:325-326` | Redirect-ийн эцсийн `r.url`-ийн домэйныг шалгана (RSS, Google News, HTML, robots.txt); шууд RSS-ийн өөр домэйны `link`-ийг хасна; HTML нийтлэлийн холбоосыг ч шүүнэ. `host_ok` нь `mnb.mn.evil.com`, `evilmnb.mn` мэт хуурамч хостыг татгалздаг (selftest ✅). Завсрын redirect hop шалгагдахгүй ч хадгалагдах зүйл эцсийн хариунаас л гарах тул хангалттай. |
| 40-1.4 | ✅ **Ихэнх нь засагдсан** (үлдэгдэл → мэдээлэл М1) | `scripts/news_fetch.py:157-163`, `:185-192` (`gn_mark`), `:458` | Google News мөрийн тайлбарт эх нийтлэлийн холбоос байвал түүнийг хадгална; байхгүй бол `news.google.com` холбоосыг `gn_link: true` + `link_note`-оор тэмдэглэнэ. Одоогийн `data/news.json` 15 мэдээ: `cabinet.gov.mn` 9, `mongolia.gov.mn` 3, `www.mnb.mn` 1, `news.google.com` **2** (хоёул `off: true`, УИХ — албан жагсаалт/тоонд ороогүй). |
| 40-1.5 | ✅ **Засагдсан** | `scripts/news_fetch.py:66`, `:272` | `rp.can_fetch("makro-nom", url)` — `User-agent: makro-nom` тусгай дүрэм одоо таарна (selftest ✅). ElementTree XML (гадны entity татахгүй, хэмжээний хязгааргүй) — эрсдэл бага, өөрчлөлтгүй. |
| 40-1.6 | ✅ Хэвээр цэвэр | `scripts/news.js:12-13` (өөрчлөгдөөгүй); `index.html`/`dashboard.html`-д шингэсэн хувилбар ижил | Бүх текст `E()`-ээр escape, холбоос `U()` — зөвхөн `^https://`, бусад → `#`; `off` мэдээг албан жагсаалтаас салгана (`:123`). `news.json`-д `https://`-ээс бусад холбоос **0**, гарчигт `< > "` **0** → XSS **0**. |

### 2. Шинэ олдвор
| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| М1 | Мэдээлэл | `data/news.json` (2 мөр), `scripts/news.js` | 40-1.4-ийн үлдэгдэл: эх холбоосгүй Google News мөр `gn_link`-ээр тэмдэглэгдсэн ч `news.js` энэ тэмдгийг ашигладаггүй — «албан бус» (`offBox`) хэсэгт `news.google.com` холбоос хэвээр харагдана (escape ✅, `https` ✅ — XSS биш, зөвхөн дүрэм 3-ын «албан эх рүү шууд» шаардлага). | **UX дизайнер/Өгөгдлийн инженерт** (зөвшөөрөл шаардахгүй): `gn_link` мөрөнд холбоосгүй гарчиг эсвэл «Google News-ээр дамжсан» шошго харуулах. |

### 3. Нууц түлхүүр
- ✅ `git grep` (бүх бүртгэлтэй файл, энэ файлаас бусад): `ghp_`, `github_pat_`, `gh[osu]_`, `AKIA…`, `sk-…`, `xox[bpa]-`, `PRIVATE KEY`, Telegram бот токен (`\d{8,10}:AA…`) — **0**.
- ✅ `git log -p -20 --all` + `token|secret|api_key|password|Bearer`: нэмэгдсэн мөрөнд зөвхөн `${{ secrets.TELEGRAM_* }}` лавлагаа (утга биш), `data/bond_news.json`-ийн «invalid token» XML алдааны текст, энэ файлын өмнөх тайлбар. `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**; untracked файл **0**.

### 4. Хувь хүний мэдээлэл (дүрэм 4)
- ✅ `index.html`, `dashboard.html`, `tender.html`, `book.html`, `data/*.json`: РД (`[А-ЯӨҮЁ]{2}\d{8}`, үсгийн хил) **0**; имэйл **0**; «утас/tel/phone + 8 орон», `+976…` **0**; улсын дугаарын хэв маяг (4 орон + 3 том үсэг) **0**.
- ✅ `[89]\d{7}` 4+4+4 таарц (`dashboard.html`, `data/officials*.json`) — бүгд мэдүүлгийн мөнгөн дүн (`-91000000`, `96500000ш` г.м.), утас биш.
- ✅ «тоот/байрны/хороо» 46 (`index.html`, `dashboard.html`; өмнө 45) — тендерийн нэр, «байрны үнэ» текст; гэрийн хаяг биш.
- ✅ `data/opendata/250.json`, `data/co/*`, `data/officials*.json` энэ хүрээнд **0 өөрчлөлт**. Тендерийн оролцогч, ХАСХОМ-ын зээлдүүлэгчийн нэр — дүрэм 4-ийн үл хамаарах (олдвор биш).

### 5. Workflow ба хуудасны аюулгүй байдал
- ✅ `.github/workflows/` (12): дээд түвшний `permissions:` 12/12; SHA-аар бэхлээгүй `uses:` **0**; `pull_request_target`/`pull_request`/`workflow_run` **0**; нууц бүгд `${{ secrets.* }}` → `env:`. Энэ хүрээнд зөвхөн `news.yml` (дээрх засвар) өөрчлөгдсөн.
- ✅ 4 HTML: гадны `<script src>` **0**, `<iframe>` **0**, `eval`/`new Function` **0**, `href="http://"` **0**; `target="_blank"` 71+71+0+76 — `noopener`-гүй **0**. Шинэ `innerHTML` (`dashboard_template.html`: шатахууны хүснэгт, байрны хүснэгт, explorer) — текст `esc()`-ээр, бусад нь өөрийн JSON-ийн тоо; шинэ гадны холбоос зөвхөн `mongolia.gov.mn` (албан) → шинэ XSS **0**.
- ⚠ Хэвээр (бага): `archive.yml:15` workflow түвшний `actions: write`; `persist-credentials: false` 0/12; `.github/dependabot.yml` алга; `git pull --rebase -X theirs` (`archive.yml`, `backtest-data.yml`, `macro-data.yml`); `migrate-archive.yml` **active**; CSP/referrer meta 0.
- ⚠ GitHub (REST, унших): `public`; Secret scanning + Push protection **enabled**; non-provider patterns, validity checks, Dependabot security updates **disabled**; `main` branch protection **байхгүй** (404), ruleset **0** — мөчлөг 36-тай ижил.
- ⚠ Хэвээр (дунд): `data/opendata/250.json` эцсийн өмчлөгчийн хувь хүний нэрс (нээлттэй репод; HTML ачаалдаггүй).

Хязгаарлалт: Pages URL-ыг нээгээгүй; secret scanning/Dependabot alert-ын жагсаалт, Actions-ийн лог шалгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, тохиргоо, нууцад хүрээгүй; commit/push хийгээгүй.

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **UX дизайнер/Өгөгдлийн инженер** — М1 (`gn_link` мөрөнд Google-ийн холбоосыг харуулахгүй/шошголох).

### Galaa-д санал (тийм/үгүй) — мөчлөг 40-ийн санал 1 хаагдсан; бусад хариугүй, шинэ санал нэмээгүй
1. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
2. `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) хадгалах уу? (тийм / үгүй)
3. Settings → Code security-д Dependabot security updates ба Secret scanning non-provider patterns асаах уу? (тийм / үгүй)
4. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (тийм / үгүй)
- Бусад хуучин саналууд (`archive.yml` эрх/`persist-credentials`, `dependabot.yml`, CSP/referrer meta, `data/co` утас, албан бус холбоос) — мөчлөг 36-гийн жагсаалтаар хүчинтэй.
- ~~`news.yml:41` probe оролтыг `env:`-ээр дамжуулах~~ — **хийгдсэн** (`0c774cd`, Galaa зөвшөөрсөн), хаагдсан.

---

## 2026-12-29 — мөчлөг 40

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 36-гийн аудит (`e2c5ab0`)-аас `4ff013f` хүртэлх **33 commit** (хүний: мөчлөг 38, 39–39д; бот: мэдээ, Шилэн данс архив, түүх+загвар г.м.; 39 файл, +5072/−1738). Гол анхаарал: `scripts/news_fetch.py` (Bloomberg TV Mongolia — Google News «media» эх, `mongolia.gov.mn` HTML жагсаалтын татагч), `scripts/news.js`. Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`-ийг зөвхөн уншив. Сүлжээгээр гадны сайт руу хандаагүй (robots.txt-ийг бодитоор татаж шалгаагүй). Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл:мөр, тоо.

### Дүн: шинэ — өндөр **0** · дунд **0** · бага **2** · мэдээлэл **3** (яаралтай зүйл байхгүй)

### 1. Мэдээний татагч ба `news.js`
| # | Тэмдэг | Файл | Юу |
|---|---|---|---|
| 1.1 | ✅ | `scripts/news_fetch.py:58` (`TIMEOUT = (8, 20)`), `:220`, `:245`, `:261`, `:276`; probe `:487`, `:497` (20 с); Telegram `:307` (30 с) | Бүх `requests.get/post` timeout-тэй; давталтгүй, нэг оролдлого. |
| 1.2 | ✅ | `scripts/news_fetch.py:216-232`, `:242-244` | `mongolia.gov.mn` HTML жагсаалт: эхлээд `robots.txt` (стандарт `robotparser`); хориглосон, 401/403, 5xx, холболтын алдаа → **татахгүй** (дүрэм 8 сахисан). Нийтлэлийн холбоос 0 (CAPTCHA/хориг хуудас) бол алдаа гэж бүртгэнэ, тойрохгүй. |
| 1.3 | ⚠ **Бага** | `scripts/news_fetch.py:220, 245, 261, 276` | `requests` анхдагчаар **redirect-ийг дагадаг** (`allow_redirects` тохируулаагүй), эцсийн `r.url`-ийн домэйныг шалгадаггүй. Албан RSS өөр домэйн руу шилжүүлбэл тэр домэйны `link`-ийг (`parse_rss` шууд RSS-д домэйн шүүдэггүй) хадгална; HTML алхамд robots.txt-ийг зөвхөн анхны хостод шалгана. Хор: сайтад албан бус домэйны холбоос/гарчиг орж болзошгүй (XSS биш — 1.6-г үз). Магадлал бага. → **Өгөгдлийн инженерт** (зөвшөөрөл шаардахгүй): хариу авсны дараа `urlparse(r.url).netloc` нь `dom` эсвэл түүний дэд домэйн мөн эсэхийг шалгах, мөн `parse_rss`-ийн шууд RSS-ийн `link`-д ч ижил домэйн шүүлт хийх. |
| 1.4 | ⚠ **Бага** | `scripts/news_fetch.py:41-45` (`MEDIA_SOURCES`), `:275`; `data/news.json` | Bloomberg TV Mongolia нь зөвхөн **Google News RSS**-ээр (шууд RSS 0). Google News алхамд robots.txt шалгадаггүй (RSS нь машинд зориулсан тул ердийн хэрэглээ, гэхдээ HTML алхамтай нийцгүй). Хадгалах `link` нь `news.google.com/rss/articles/…` дамжуулах холбоос болно (мөчлөг 36-гийн олдвор 3 хэвээр): одоо `data/news.json`-д `news.google.com` холбоос **2** (албан бус `off` мэдээ), Bloomberg-ийн мэдээ **0** (Google News хоёр хувилбар 0 буцаасан). Эх `<source url>`-ээр домэйн шүүлт ✅ (`:131-138`), `media` мэдээг Telegram руу **илгээхгүй** ✅, албан тоо/нүүрнээс салгасан ✅ (дүрэм 3-ын үл хамаарахтай нийцнэ). → Өгөгдлийн инженерт: Google-ийн холбоосыг хадгалахгүй (эсвэл `<source url>` + гарчгаар эх холбоосыг сэргээх). |
| 1.5 | ⓘ | `scripts/news_fetch.py:229-231` | `robotparser.can_fetch`-д бүтэн UA мөр өгсөн → задлагч эхний токеныг (`mozilla`) л авна; `User-agent: makro-nom` гэсэн тусгай дүрэм таарахгүй, зөвхөн `*`/`Mozilla` дүрэм хэрэгжинэ. Одоогоор хор хөнөөлгүй (илүү хатуу тал руу биш, сул тал руу хазайж болзошгүй). Санал: `can_fetch("makro-nom", url)`. Мөн XML-ийг стандарт `ElementTree`-ээр задалдаг (гадны entity татахгүй; хариуны хэмжээний дээд хязгааргүй) — эрсдэл бага. |
| 1.6 | ✅ | `scripts/news.js:12-13`, `:62-68` (`item`), `:99-100` (`mi`) | Бүх гарчиг, эх, огноо, шалтгаан, `data-*` аттрибут `E()`-ээр (`& < > " '`) escape; холбоос `U()` — зөвхөн `^https://`, бусад (`javascript:`, `data:`, `http:`) → `#`. `target="_blank" rel="noopener"`. Хэвлэлийн (`medBox`) болон албан бус (`offBox`) хэсэг ч ижил `E()`/`U()` ашиглана. `fetch` зөвхөн өөрийн `data/news.json`. Одоогийн `news.json` 12 мэдээ — бүгд `https://`, гарчигт `< > "` **0**. → XSS **0**. |

### 2. Нууц түлхүүр
- ✅ `git grep` (бүх бүртгэлтэй файл, `docs/security.md`-ээс бусад): `ghp_`, `github_pat_`, `gh[osu]_`, `AKIA…`, `sk-…`, `xox[bpa]-`, `PRIVATE KEY`, Telegram бот токен, `api_key=`, `Bearer …`, `password=` хэлбэрийн **утга 0**. Түлхүүр үгийн таарц 2 нь тайлбар текст: `docs/research/2026-12-24-cycle5.md:45`, `docs/research/2026-12-24-cycle7.md:55` («Bearer токен» гэсэн үг, утгагүй).
- ✅ `git log -p --since="2 days ago"` (50 commit) — `docs/security.md`-ээс бусад файлын нэмэгдсэн мөрөнд таарц **0**. `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**, untracked файл **0**. Telegram токен зөвхөн `${{ secrets.* }}` → `os.getenv`, алдаанд зөвхөн төрөл хэвлэнэ.

### 3. Хувь хүний мэдээлэл (дүрэм 4)
- ✅ `data/*.json` (бүгд) + `index.html`, `dashboard.html`, `tender.html`, `book.html`: РД (2 кирилл том үсэг + 8 орон, үгийн хил) **0**; «утас/tel/phone + 8 орон» ба `+976…` **0**; имэйл **0**.
- ✅ Улсын дугаарын хэв маяг (4 орон + 3 том үсэг) 9+5 таарц — бүгд «2020-2021 МАХ ХӨТӨЛБӨР» гэсэн хөтөлбөрийн нэр (`data/analysis.json`, `data/subsidy_recipients.json`), дугаар биш.
- ✅ «тоот/байрны/хороо» таарц — тендерийн нэр (барилгын засвар), ШТС-ийн байгууллагын хаяг (`data/fuel_stations.json`) — гэрийн хаяг биш.
- ✅ Эцсийн өмчлөгч: `data/opendata/250.json`, `data/co/*` энэ хүрээнд **0 өөрчлөлт**; HTML-ээс ачаалах дуудлага **0**. Тендер, ХАСХОМ-ын нэр — дүрэм 4-ийн үл хамаарах (олдвор биш).

### 4. Workflow
- ✅ `.github/workflows/` — `e2c5ab0`-оос хойш **0 өөрчлөлт** (12 файл). `permissions:` 12/12; SHA-аар бэхлээгүй `uses:` **0**; `pull_request_target`/`pull_request`/`workflow_run` **0**. `archive.yml:100`-ийн `${{ matrix.shard }}` нь тогтмол матриц — аюулгүй.
- ⚠ **Хэвээр (мөчлөг 36 олдвор 2):** `news.yml:41` — `run:` мөрөнд `${{ github.event.inputs.probe }}` шууд орсон (энэ алхамд `TELEGRAM_BOT_TOKEN` орчинд). Зөвхөн бичих эрхтэй хүн ажиллуулдаг тул бага.
- ⚠ Хэвээр: `persist-credentials: false` 0/12; `.github/dependabot.yml` алга; `archive.yml` workflow түвшний `actions: write`; `migrate-archive.yml` хэвээр; `main` branch protection — энэ мөчлөгт API-гаар дахин шалгаагүй (мөчлөг 36: байхгүй).

### Мөчлөг 36-аас хойш юу өөрчлөгдсөн
- **Шинэ:** robots.txt шалгалттай HTML жагсаалт (✅), Bloomberg TV Mongolia албан бус хэсэг (✅ escape, Telegram-д илгээхгүй), олдвор 1.3, 1.4, 1.5.
- **Засагдаагүй:** мөчлөг 36-гийн санал 1 (`news.yml:41`) ба бусад хуучин саналууд — хариугүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, тохиргоо, нууцад хүрээгүй; commit/push хийгээгүй.

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **Өгөгдлийн инженер** — 1.3 (redirect-ийн эцсийн домэйныг шалгах), 1.4 (Google-ийн дамжуулах холбоосыг хадгалахгүй), 1.5 (`can_fetch("makro-nom", …)`).

### Galaa-д санал (тийм/үгүй)
1. `news.yml:41`-ийн `${{ github.event.inputs.probe }}`-г бусад workflow шиг `env: PROBE`-оор дамжуулж засах уу? (1 мөр, эрх өөрчлөхгүй; мөчлөг 36-аас хариугүй) (тийм / үгүй)
2. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
3. `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) хадгалах уу? (тийм / үгүй)
4. Settings → Code security-д Dependabot security updates ба Secret scanning non-provider patterns асаах уу? (тийм / үгүй)
5. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (тийм / үгүй)
- Бусад хуучин саналууд (`archive.yml` эрх/`persist-credentials`, `dependabot.yml`, CSP/referrer meta, `data/co` утас, албан бус холбоос) — мөчлөг 36-гийн жагсаалтаар хүчинтэй.

---

## Мөчлөг 36 — 2026-12-29

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 32-ын аудит (`3fe0739`)-аас `e2c5ab0` хүртэлх **44 commit** (хүний: мөчлөг 32 `1f6f914`, 29.lenders `dd8687e`/`2b86e4b`, 33–33д, 34, 35, 📰 мэдээ `e4d6c45`…`55ac3a3`; бот: мэдээ ×7, түүх+загвар ×8, Шилэн данс архив ×3 г.м.; 66 файл, +5239/−1278). Шинэ файл: `.github/workflows/news.yml`, `scripts/news_fetch.py`, `scripts/news.js`, `data/news.json`, `docs/research/r33*–r35*.md`. Ажлын модны commit хийгдээгүй 8 файл (`index.html`, `dashboard.html`, `scripts/dashboard_template.html`, `data/analysis.json`, `data/bx.json`, `data/makro_panel.csv` г.м.)-ыг зөвхөн уншив. Клон shallow (50 commit) — `3fe0739` түүнд багтсан тул энэ мөчлөгийн хүрээ **бүрэн**; түүнээс өмнөх түүхийг дахин хайгаагүй. GitHub тохиргоог REST API-гаар (зөвхөн унших) шалгав. Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл, тоо.

### Дүн: шинэ олдвор — өндөр **0** · дунд **0** · бага **2** · мэдээлэл **2** (яаралтай зүйл байхгүй)

### Олдвор
| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| 1 | Мэдээлэл | нэмэгдсэн 5421 мөр (`git diff 3fe0739..HEAD` + ажлын мод), бүх мод | `ghp_`, `github_pat_`, `gh[osu]_`, `AKIA…`, `sk-…`, `xox[bpa]-`, `PRIVATE KEY`, Telegram бот токен (`\d{8,10}:AA…`), `Bearer …` — **0** (цорын ганц таарц нь энэ файлын өмнөх тайлбар). `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**; untracked файл **0** (мөчлөг 32-ын М2 — давхар 4 фонт — **арилсан**). Имэйл: зөвхөн `actions@github.com` (ботын git тохиргоо). | Цэвэр |
| 2 | **Бага** | `.github/workflows/news.yml:41` (шинэ) | `run:` мөрөнд `${{ github.event.inputs.probe }}` шууд орсон — бусад 11 workflow-д оролтыг `env:`-ээр дамжуулдаг дүрмээс ухарсан (script injection хэв маяг). `workflow_dispatch`-ийг зөвхөн бичих эрхтэй хүн ажиллуулдаг тул бодит эрсдэл бага, гэхдээ энэ алхамд `TELEGRAM_BOT_TOKEN` орчинд байгаа. Бусад нь зөв: дээд түвшний `permissions: contents: write`, `uses:` 2/2 SHA-аар бэхэлсэн, `concurrency`, `pull_request*` 0, `-X theirs` 0. | **Шинэ** → санал 1 |
| 3 | **Бага** | `scripts/news_fetch.py:fetch_source` → `data/news.json` | Шууд RSS алдаатай бол **Google News RSS** руу шилжинэ: домэйныг `source url`-аар албан сайтаар шүүдэг (зөв), гэхдээ хадгалах `link` нь `news.google.com/rss/articles/…` дамжуулах холбоос болно (дүрэм 3 — албан эх рүү шууд биш, Google-ийн хянах redirect). Одоогийн `data/news.json` 6 мэдээ: `cabinet.gov.mn` 5, `www.mnb.mn` 1 — `news.google.com` холбоос **0**, бүгд `https://`. Мөн МОНЦАМЭ/МҮОНРТ нь дүрэм 3-ын жагсаалтад нэрлэгдээгүй төрийн хэвлэл (хуулбар сайт биш). | **Шинэ** — Өгөгдлийн инженерт (зөвшөөрөл шаардахгүй): Google-ийн холбоосыг хадгалахгүй, эсвэл эх холбоосыг `<source url>` + гарчгаар сэргээх |
| 4 | Мэдээлэл | `scripts/news_fetch.py`, `scripts/news.js`, `.github/workflows/news.yml` | Шинэ сүлжээний дуудлага: `cabinet.gov.mn/feed`, `mnb.mn/rss`, `news.google.com/rss/search`, `api.telegram.org` (POST, токен `os.getenv`-ээс, алдаанд зөвхөн төрлийг хэвлэнэ — токен лог руу гарахгүй ✅), `--probe` дахь 10 албан RSS. Telegram мессеж `parse_mode`-гүй энгийн текст ✅. `news.js`: бүх текст `E()`-ээр escape, холбоос `U()` — зөвхөн `https://` ✅, `target="_blank" rel="noopener"` ✅, `fetch` зөвхөн өөрийн `data/news.json`. `pip install -q requests` хувилбар бэхлээгүй (бусад workflow-той ижил хуучин хэв маяг). | Цэвэр (хяналтад) |
| 5 | Мэдээлэл | `data/officials.json`, `data/officials_public.json`, `scripts/build_dashboard.py` (`SHOW_LENDER_NAMES = True`) | Galaa-гийн 2026-12-28-ны шийдвэр (дүрэм 4-ийн үл хамаарах) хэрэгжсэн: нийтийн файлд зээлдүүлэгчийн мөр 275, байгууллагын тэмдэггүй өвөрмөц нэр **69** — зөвшөөрсөн, **олдвор биш**. Тэр файлд РД **0**, имэйл **0**, утас **0**; гишүүний зураг 0. | Зөвшөөрсөн (дахин асуухгүй) |

### Шалгасан бусад зүйл
- **РД / утас / имэйл** — 4 HTML, `data/*_public.json`, `data/news.json` ба нэмэгдсэн мөрөнд РД (2 кирилл том үсэг + 8 орон, үгийн хил) **0**, «утас/tel/phone + 8 орон» ба `+976…` **0**. `data/opendata/250.json` (EITI эцсийн өмчлөгч) — зөвхөн огноо (1 мөр) өөрчлөгдсөн; `data/co/*` **0 өөрчлөлт**.
- **Гадны скрипт / iframe / http** — 4 HTML-д `<script src>` **0**, `<iframe>` **0**, `eval`/`new Function` **0**, `href="http://"` **0**; `target="_blank"` 71+71+76 (+tender 0) — `noopener`-гүй **0**. `index.html`-ийн гадны домэйн `3fe0739`-тэй харьцуулахад **шинэ 0 / хасагдсан 0**.
- **innerHTML** — `dashboard_template.html`, `budget_explorer.js`-ийн шинэ ~20 `innerHTML`/`insertAdjacentHTML`: текст `esc()`-ээр, холбоос `safeHref()`-ээр (үйл явдлын `e.src`), бусад нь өөрийн `analysis.json`-ийн тоо ба тогтмол текст → шинэ XSS **0**. Үйл явдлын эх: `mrpam.gov.mn`, `mongolbank.mn`, `cabinet.gov.mn`, `mimr.gov.mn` (албан).
- **Скрипт (`scripts/*.py`)** — `news_fetch.py`-ээс бусад өөрчлөлтөд (`analysis.py`, `alerts.py`, `officials_fetch.py`, `subsidy_fetch.py`, `tender_fetch.py`, `build_dashboard.py`) шинэ сүлжээний дуудлага, `subprocess`/`eval`/`os.system` **0** (`analysis.py`-д `mongolbank.mn` холбоосын тогтмол л нэмэгдсэн).
- **Хуулбар сайт (iltodmedee)** — сайт (4 HTML), `data/`, `scripts/`, workflow-д **0**. Репод зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл (шинэ нэмэгдээгүй).
- **Workflow (12 файл, `news.yml` шинэ)** — `permissions:` 12/12, SHA-аар бэхлээгүй `uses:` **0**, `pull_request_target`/`workflow_run` **0**; хуучин 11 файл **0 өөрчлөлт**. API: 12 бүгд **active** (`migrate-archive.yml` орно).
- **GitHub тохиргоо (REST, унших)** — `public`; Secret scanning + Push protection **enabled**; non-provider patterns, validity checks, Dependabot security updates **disabled**; `main` branch protection **байхгүй** (404) — мөчлөг 32-тай ижил.

### Мөчлөг 32-оос хойш юу өөрчлөгдсөн
- **Засагдсан:** М2 (репогийн үндэс дэх давхар 4 фонт) — арилсан. Мөчлөг 32-ын санал 1 (зээлдүүлэгчийн нэр) — Galaa шийдсэн, хаагдсан.
- **Шинэ:** 📰 мэдээний татагч + workflow (олдвор 2, 3). Шинэ нууц, РД, гадны скрипт, `http://`, `noopener`-гүй холбоос **гараагүй**.
- **Хэвээр:** `250.json` эцсийн өмчлөгчийн нэрс (дунд); албан бус холбоос `index.html`-д `en.wikipedia.org` 19, `ikon.mn` 3, `gogo.mn`/`news.mn`/`akipress`/`shunkhlai.mn` тус 2, бусад 1 — өөрчлөгдөөгүй; CSP/referrer meta 0; `archive.yml` эрх, `persist-credentials` 0/12, `dependabot.yml` алга.

Хязгаарлалт: Pages URL-ыг нээгээгүй; secret scanning/Dependabot alert-ын жагсаалт, Actions-ийн ажиллагааны лог шалгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, тохиргоо, нууцад хүрээгүй; commit/push хийгээгүй.

### Galaa-д санал (тийм/үгүй) — хуучин хариугүй саналууд товчилсон + 1 шинэ
1. **(шинэ)** `news.yml:41`-ийн `${{ github.event.inputs.probe }}`-г бусад workflow шиг `env: PROBE`-оор дамжуулж засах уу? (1 мөр, эрх өөрчлөхгүй) (тийм / үгүй)
2. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
3. `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) хадгалах уу? (тийм / үгүй)
4. Settings → Code security-д Dependabot security updates ба Secret scanning non-provider patterns асаах уу? (тийм / үгүй)
5. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (тийм / үгүй)
6. `archive.yml`-ийн эрхийг job түвшинд хувааж, push хийдэггүй job-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
7. `.github/dependabot.yml` (`github-actions`, 7 хоног тутам) нэмэх үү? (тийм / үгүй)
8. **(UX дизайнерт)** HTML-д CSP ба `referrer` meta нэмэх үү? (тийм / үгүй)
9. **(Өгөгдлийн инженерт)** `data/co/*` гүйлгээний утга дахь 8 оронтой утасны дугаарыг `[утас]` болгох уу? (тийм / үгүй)
10. **(Судлаач/Өгөгдлийн инженерт)** Wikipedia/мэдээний сайтын ~33 холбоосыг албан эх сурвалжаар солих уу? (тийм / үгүй)
- ~~Secret scanning + Push protection асаах~~ — **асаалттай** (API-гаар баталсан), хаагдсан.

---

## Мөчлөг 32 — 2026-12-28

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 30-ын аудит (`26f3b21`)-аас `3fe0739` хүртэлх **19 commit** (мөчлөг 30 `d9a80e9`, 30б `71ae17a`, 31 `afa5b5c`, 31б `fef4313`, `officials_public.json` огноо `23a5cf2`, бот: гишүүд `35bab1b`, opendata, архив, Шилэн данс архив ×6, түүх+загвар ×4; 27 файл, +3746/−1185). Өөрчлөгдсөн скрипт: `scripts/site_check.py` (+473), `scripts/dashboard_template.html` (+313), `scripts/analysis.py` (+244), `scripts/subsidy_fetch.py` (2 мөр, зөвхөн тайлбар текст). Ажлын модны commit хийгдээгүй өөрчлөлт (`index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv`) ба untracked 4 фонт файлыг зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог шалгав. Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл, тоо.

### Дүн: шинэ эрсдэл **0** (өндөр 0 · дунд 0 · бага 0) · шинэ мэдээлэл 1 — нээлттэй хуучин: дунд 2 · бага 8 · мэдээлэл 2

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git diff 26f3b21..HEAD` + ажлын модны `git diff`-ийн нэмэгдсэн 3927 мөр, бүх мод (`.git`-ээс бусад): `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-…`, `xox[bp]-`, `PRIVATE KEY`, Telegram бот токен, `Bearer …`, `Authorization`, `api_key/password/secret/token = "…"` — **0** (цорын ганц таарц нь энэ файлын өмнөх тайлбар). `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**. Скриптийн нэмэгдсэн мөрөнд `subprocess`/`eval`/`exec`/`urlopen`/`requests`/`socket`/`os.environ` **0**; шинэ URL зөвхөн `opendata.mn`, `1212.mn` (албан, холбоос л). → **Цэвэр.**
2. **Workflow (11 файл)** — сүүлийн өөрчлөлт `ed41401` (2026-12-27, мөчлөг 30-аас өмнө) → `26f3b21`-ээс хойш **0 өөрчлөлт**. Дахин шалгав: дээд түвшний `permissions:` 11/11; SHA-аар бэхлээгүй `uses:` **0**; `pull_request_target`/`workflow_run`/`write-all` **0**; `run:` дотор `${{ github.event.* }}` **0**. API: 11 workflow + `pages-build-deployment` бүгд **active** (`migrate-archive.yml` орно).
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled**; `non_provider_patterns`, `validity_checks`, `dependabot_security_updates` **disabled**; `main` branch protection **байхгүй** (404), ruleset **0** — мөчлөг 30-тай ижил.
4. **Хувь хүн зээлдүүлэгч (29.lenders WARN)** — `data/officials.json`-г бот (`35bab1b`, «гишүүд») **дахин үүсгэсэн** (397 мөр — талбарын дараалал, `updated` 2026-12-22→28). `site_check.lnd_hits`-ээр дахин тоолоход: түүхий `data/officials.json` **83** таарц (34 өвөрмөц, 275 зээлдүүлэгчийн талбар) — `26f3b21`-ийн хувилбартай **яг ижил**, тоо **өөрчлөгдөөгүй**. `data/officials_public.json`: **0** ✅ (`23a5cf2`-д зөвхөн огноо). 34 нэрийг нийтлэгдсэн файлтай тулгахад `index.html`, `dashboard.html` (HEAD ба ажлын мод), `officials_public.json`-д тус **1** — УИХ-ын гишүүний товч нэртэй давхцал гэдгийг `members[].short`-оор дахин баталсан (алдагдал биш); `tender.html`, `book.html` **0**. HTML зөвхөн `data/officials_public.json`-г `fetch` хийдэг. **Анхаар:** бот файлыг өдөр бүр дахин бичдэг тул түүхий файлыг гараар засах нь дараагийн ажиллалтаар дарагдана — шийдэл зөвхөн `officials_fetch.py` дээр (санал 1).
5. **EITI эцсийн өмчлөгч (`data/opendata/250.json`)**, `data/co/*` — энэ мөчлөгт **0 өөрчлөлт**, HTML-ээс ачаалах дуудлага **0**. → Нээлттэй хэвээр (дунд).
6. **РД / имэйл / утас / хаяг** — 4 HTML ба `data/*_public.json`-д РД (2 кирилл том үсэг + 8 орон, үгийн хил шалгасан) **0**, имэйл **0**, «утас/tel/phone + 8 орон» **0**. Нэмэгдсэн 3927 мөрөнд РД **0**, имэйл **0**; «утас + 8 орон» 8 таарц нь `const AN = {…}` нэг урт мөрөнд санамсаргүй давхцсан (тоон утга, утас биш — `index.html`-д 40 тэмдэгтийн цонхоор шалгахад 0). `data/subsidy_recipients.json` өөрчлөлт — зөвхөн «өгөгдөл олдоогүй» тайлбар текст.
7. **Гадны скрипт / CDN** — 4 HTML-д гадны `<script src>` **0**, `<iframe>` **0**, гадны stylesheet/фонт **0** (цорын ганц `<link rel="preload">` нь өөрийн `fonts/…woff2`); `googletagmanager`/`jsdelivr`/`unpkg`/`cdnjs`/`sendBeacon`/`WebSocket`/аналитик **0**. `fetch()` бүгд өөрийн `data/…` (`book.html`-ийн `RATE_JSON_URL` = `data/rate.json`). `index.html`/`dashboard.html`-ийн гадны домэйн — `26f3b21`-тэй харьцуулахад **шинэ домэйн 0**. `target="_blank"` 67+67+76 — `noopener`-гүй **0**; `href="http://"` **0**; CSP/`referrer` meta **0** (хуучин олдвор). XSS spot-check: шинэ `innerHTML` 6 газар — текст `esc()`-ээр (`dm-out-basis`), бусад нь template-ийн тогтмол текст ба өөрийн JSON-ийн тоо; `srcLine`-ийн `S[k].id` нь өөрийн `analysis.json`-ийн opendata ID → шинэ XSS **0**.
8. **Хуулбар сайт (iltodmedee)** — сайт (4 HTML), `data/`, `scripts/`, workflow-д **0**. Репод зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` (энэ мөчлөгт тэдгээрт нэр нэмэгдээгүй) + энэ файл.

### Олдвор (энэ мөчлөгийн шинэ)
| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| М2 | Мэдээлэл | репогийн үндэс (untracked) | `inter-*-wght-normal.woff2` 4 файл репогийн үндсэнд commit хийгдээгүй байна — md5 нь `fonts/`-ийн файлуудтай **яг ижил** (нийтийн OFL фонт, нууц биш). Эрсдэлгүй; гэхдээ `git add -A` хийвэл давхар файл нийтлэгдэнэ. | Удирдагч устгах эсвэл `.gitignore` (зөвшөөрөл шаардахгүй) |

### Өмнөх нээлттэй олдвор — төлөв
- **Дунд:** `data/officials.json` хувь хүн зээлдүүлэгчийн нэр (83, 34 өвөрмөц) — бот дахин үүсгэсэн ч тоо **хөдлөөгүй**; `data/opendata/250.json` эцсийн өмчлөгчийн нэрс — хөдлөөгүй.
- **Бага:** `archive.yml` workflow түвшний `actions: write`; `persist-credentials` 0/11; `dependabot.yml` алга; `migrate-archive.yml` active; `git pull --rebase -X theirs`; branch protection/ruleset 0; Dependabot security updates + non-provider patterns disabled; CSP/referrer meta 0 — бүгд **хэвээр**.
- **Мэдээлэл:** М1 — `29.lenders` `dashboard.html`/`index.html`-д шингэсэн өгөгдлийг шалгадаггүй, FAIL мессеж нэрийг хэвлэнэ — мөчлөг 30–31-ийн `site_check.py` +473 мөр 29-р шалгалтад хүрээгүй → QA-д хэвээр. `data/co/28.json` байгууллагын утас — өөрчлөгдөөгүй.

Хязгаарлалт: клон shallow — өмнөх түүхийг дахин хайгаагүй; Pages URL-ыг нээгээгүй; secret scanning/Dependabot alert-ын жагсаалтыг шалгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, GitHub тохиргоо, нууц, untracked фонт файлд хүрээгүй; commit/push хийгээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 32 (5 санал бүгд хариугүй → **(хүлээгдэж буй)**; шинэ санал нэмээгүй)
1. **(ШИЙДВЭРЛЭСЭН 2026-12-28 — Galaa: «зээлдүүлэгчийн нэр Шилэн дансаар төрөөс нээсэн мэдээлэл тул асуудалгүй» → нэрийг хэвээр үлдээнэ, 29.lenders = PASS, дахин асуухгүй; мөн Galaa «тийм» гэж сайтад ч харуулахыг зөвшөөрсөн → `build_dashboard.py` `SHOW_LENDER_NAMES = True`, эх: АТГ-ын ХАСХОМ мэдүүлэг)** ~~ `officials_fetch.py`-д хувь хүн зээлдүүлэгчийн нэрийг эх үүсвэр дээр нь «хувь хүн» болгож, нээлттэй репогийн `data/officials.json`-д нэр огт хадгалахгүй болгох уу?~~
2. **(хүлээгдэж буй)** `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) репод хадгалах уу? (тийм / үгүй)
3. **(хүлээгдэж буй)** Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (тийм / үгүй)
4. **(хүлээгдэж буй)** `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
5. **(хүлээгдэж буй)** Settings → Code security-д **Dependabot security updates** ба **Secret scanning non-provider patterns** асаах уу? (тийм / үгүй)

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **Удирдагч** — М2 (үндсэн дэх давхар 4 фонтыг устгах/commit хийхгүй); **QA** — М1 (29.lenders-ийг шингэсэн `MPS.lenders`-д ажиллуулах, FAIL мессежид нэрийг нуух); **UX дизайнер** — CSP/referrer meta.

---

## Мөчлөг 30 — 2026-12-28

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 28-ын аудит (`59644ef`)-аас `26f3b21` хүртэлх **10 commit** (мөчлөг 28 `e3cde97`, мөчлөг 29 `3d57a01` + Шилэн данс архив ×3, архив, дашбоард, opendata, түүх+загвар ×2; 31 файл, +1214/−170). Өөрчлөгдсөн скрипт: `scripts/site_check.py` (+404), `scripts/dashboard_template.html` (+77), `scripts/analysis.py`. Ажлын модны commit хийгдээгүй өөрчлөлт (`index.html`, `dashboard.html`, `data/analysis.json`, `data/bx.json`, `data/makro_panel.csv`)-ийг зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог шалгав. Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл, тоо.

### Дүн: шинэ эрсдэл **0** (өндөр 0 · дунд 0 · бага 0) — нээлттэй хуучин: дунд 2 · бага 8 · мэдээлэл 2

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git diff 59644ef..HEAD` ба ажлын модны `git diff`-ийн нэмэгдсэн мөрөнд `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-…`, `xox[bp]-`, `PRIVATE KEY`, Telegram бот токен, `Bearer …`, `password/secret/token/api_key = "…"` — **0** (цорын ганц таарц нь мөчлөг 28-ын энэ файлын тайлбар). Репод `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**. Скриптийн нэмэгдсэн мөрөнд `subprocess`/`eval`/`exec`/`urlopen`/`requests`/`socket`/`os.environ` **0**. → **Цэвэр.**
2. **Workflow (11 файл)** — `59644ef`-аас хойш **0 өөрчлөлт**. Мөчлөг 28-ын дүн хүчинтэй: дээд түвшний `permissions:` 11/11, бүх `uses:` SHA-аар бэхэлсэн, `pull_request_target`/`workflow_run` **0**, `run:` дотор `${{ github.event.* }}` **0** (оролт бүгд `env:`-ээр), нууц бүгд `${{ secrets.* }}`. API: 11 workflow + `pages-build-deployment` бүгд **active** (`migrate-archive.yml` орно).
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled**; `non_provider_patterns`, `validity_checks`, `dependabot_security_updates` **disabled**; `main` branch protection **байхгүй** (404), ruleset **0** — мөчлөг 28-тай ижил.
4. **Хувь хүн зээлдүүлэгч (29.lenders WARN)** — `data/officials.json`, `data/officials_public.json`, `scripts/officials_fetch.py` энэ мөчлөгт **0 өөрчлөлт**. Түүхий `data/officials.json`: **83** таарц (34 өвөрмөц) — **хэвээр**, Galaa-гийн шийдвэр хүлээж байна. `data/officials_public.json`: **0** ✅. 34 нэрийг нийтлэгдсэн файлтай тулгахад `index.html`, `dashboard.html`, `officials_public.json`-д тус **1** — мөчлөг 28-д баталсан УИХ-ын гишүүний нэртэй давхцал (алдагдал биш); `tender.html`, `book.html` **0**. HTML зөвхөн `data/officials_public.json`-г `fetch` хийдэг (түүхий файлыг ачаалдаггүй).
5. **EITI эцсийн өмчлөгч (`data/opendata/250.json`)** — `53ff5be`-д зөвхөн `updated` талбар өөрчлөгдсөн; `rows`, `n` **ижил**. HTML-ээс ачаалах дуудлага **0**. → Нээлттэй хэвээр (дунд).
6. **РД / имэйл / утас** — 4 HTML ба `data/*_public.json`-д РД (2 кирилл үсэг + 8 орон) **0**, имэйл **0**, «утас/tel + 8 орон» **0**. Энэ мөчлөгийн нэмэгдсэн 1413 мөрөнд РД 0, имэйл 0, утас 0. Шилэн дансны архивын шинэ мөр — зөвхөн файл/нэгж/тоо.
7. **Гадны скрипт / URL / CSP** — 4 HTML-д гадны `<script src>` **0**, `<iframe>` **0**, аналитик/CDN/`sendBeacon`/`WebSocket` **0**; `fetch()` бүгд өөрийн `data/…`. `index.html`/`dashboard.html`-ийн гадны домэйн жагсаалт мөчлөг 28-аас зөвхөн `www.mongolbank.mn` 13→14 (Мөнгөний бодлогын тайлангийн PDF, албан) — шинэ домэйн **0**. `target="_blank"` 66+66+76 — `noopener`-гүй **0**; `href="http://"` **0** (`http://localhost` зөвхөн `docs/reader_findings.md`-ийн локал шалгалтын тэмдэглэл). CSP/`referrer` meta **0** (хуучин олдвор). XSS spot-check: шинэ `innerHTML`-д орж буй `MB_INFL` нь template-д хатуу бичсэн тогтмол текст; `advice_top`, сангийн нэр `esc()`-ээр, ханшийн огноо `esc(FXN.full)`/`textContent`-оор → шинэ XSS **0**.
8. **Хуулбар сайт (iltodmedee)** — сайт (4 HTML), `data/`, `scripts/`, workflow-д **0**. Репод зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл (өөрчлөгдөөгүй).

### Олдвор (энэ мөчлөгийн шинэ)
| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| — | — | — | Шинэ олдвор **алга**. | — |

### Өмнөх нээлттэй олдвор — төлөв
- **Дунд:** `data/officials.json` хувь хүн зээлдүүлэгчийн нэр (83) — хөдлөөгүй, Galaa-д **6 дахь удаагаа** асуув; `data/opendata/250.json` эцсийн өмчлөгчийн нэрс — `rows` хөдлөөгүй.
- **Бага:** `archive.yml` workflow түвшний `actions: write`; `persist-credentials` 0/11; `dependabot.yml` алга; `migrate-archive.yml` active; `git pull --rebase -X theirs`; branch protection/ruleset 0; Dependabot security updates + non-provider patterns disabled; CSP/referrer meta 0 — бүгд **хэвээр**.
- **Мэдээлэл:** М1 (мөчлөг 28) — `29.lenders` `dashboard.html`/`index.html`-д шингэсэн өгөгдлийг шалгадаггүй, FAIL мессеж нэрийг хэвлэнэ (мөчлөг 22 #1) — мөчлөг 29-ийн `site_check.py` +404 мөр 29-р шалгалтад хүрээгүй → QA-д хэвээр. `data/co/28.json` байгууллагын утас — өөрчлөгдөөгүй.

Хязгаарлалт: клон shallow (`380c604`-оос) — түүний өмнөх түүхийг дахин хайгаагүй; Pages URL-ыг нээгээгүй; secret scanning/Dependabot alert-ын жагсаалтыг шалгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй; commit/push хийгээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 30 (мөчлөг 28-ын 5 санал бүгд хариугүй, хүчинтэй; шинэ санал нэмээгүй)
1. **(Хамгийн чухал, 6 дахь удаагаа, 29.lenders WARN)** `officials_fetch.py`-д хувь хүн зээлдүүлэгчийн нэрийг эх үүсвэр дээр нь «хувь хүн» болгож, нээлттэй репогийн `data/officials.json`-д нэр огт хадгалахгүй болгох уу? (тийм / үгүй)
2. `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) репод хадгалах уу? (тийм / үгүй)
3. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (тийм / үгүй)
4. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
5. Settings → Code security-д **Dependabot security updates** ба **Secret scanning non-provider patterns** асаах уу? (тийм / үгүй)

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — М1 (29.lenders-ийг шингэсэн `MPS.lenders`-д ажиллуулах, FAIL мессежид нэрийг нуух); **UX дизайнер** — CSP/referrer meta.

---

## Мөчлөг 28 — 2026-12-28

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 24-ийн аудит (`23ae79f`)-аас `59644ef` хүртэлх **16 commit** (мөчлөг 24 `75b4002`, мөчлөг 25 `dfea944`, мөчлөг 27 `708ea0a` + Шилэн данс архив ×6, архив ×2, түүх+загвар ×3, шатахуун, өдрийн ханш; 24 файл, +1481/−146). Өөрчлөгдсөн скрипт: `scripts/site_check.py` (+395), `scripts/dashboard_template.html` (+110), `scripts/analysis.py` (+83). Ажлын модны commit хийгдээгүй өөрчлөлт (`index.html`, `dashboard.html`, `data/analysis.json`, `data/bx.json`, `data/glossary.json`, `data/makro_panel.csv`, `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`)-ийг зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог шалгав. Хувь хүний нэр, нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 0 · бага 0 (энэ мөчлөгийн шинэ) — нээлттэй хуучин: дунд 2 · бага 8 · мэдээлэл 2

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — бүх мод (`.git`-ээс бусад, commit хийгдээгүй файл орно), `git log -p --since=2026-12-26`-ийн нэмэгдсэн мөр, ажлын модны `git diff`: `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-…`, `xox[bp]-`, `PRIVATE KEY`, Telegram бот токен (`\d{8,10}:[A-Za-z0-9_-]{35}`), `Bearer …`, `api_key/password/secret/token = "…"` — **0**. `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл **0**. `token=` хэлбэрийн таарц нь зөвхөн `migrate-archive.yml`-ийн `GH_TOKEN=$ARC_TOKEN` (орчны хувьсагч, утга биш) ба docs-ийн тайлбар. Шинэ скрипт мөрөнд `subprocess`/`eval`/`exec`/`urlopen`/`requests`/`socket`/`os.environ` **0**; шинэ гадны URL зөвхөн `mongolbank.mn` (албан). → **Цэвэр.**
2. **Workflow (11 файл)** — сүүлийн өөрчлөлт `2758628` (мөчлөг 24-өөс өмнө) → `23ae79f`-аас хойш **0 өөрчлөлт**. Дээд түвшний `permissions:` 11/11 (telegram `contents: read`, `archive.yml` `contents+actions: write`, бусад `contents: write`); SHA-аар бэхлээгүй `uses:` **0** (бүгд 40 тэмдэгт SHA); `pull_request_target`/`pull_request`/`workflow_run`/`write-all` **0**; `run:` дотор `${{ github.event.* }}` **0** (3 оролт бүгд `env:`-ээр: `archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`); нууц бүгд `${{ secrets.* }}` → `env:`, `echo`/`set -x`-ээр хэвлэгдэхгүй (`echo` нь зөвхөн «токен алга» гэсэн алдаа). `persist-credentials: false` 0/11, `.github/dependabot.yml` алга — хэвээр.
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled**; `non_provider_patterns`, `validity_checks`, `dependabot_security_updates` **disabled**; `main` branch protection **байхгүй** (404), ruleset **0**; 11 workflow + `pages-build-deployment` бүгд **active** (`migrate-archive.yml` орно). → Мөчлөг 24-тэй ижил.
4. **Хувь хүн зээлдүүлэгч (29.lenders)** — `data/officials_public.json` (сайт ачаалдаг): 275 зээлдүүлэгчийн талбарт «Б.Нэр» хувь хүний нэр **0** ✅. Түүхий `data/officials.json`: **83** таарц (34 өвөрмөц) — md5 өөрчлөгдөөгүй, сүүлд `8e846a2`. Түүхий файлын 34 нэрийг нийтлэгдсэн файлтай тулгав: `index.html`, `dashboard.html`, `data/officials_public.json`-д тус **1** давхцал — шалгахад энэ нь **УИХ-ын гишүүний товч нэртэй адил нэр** (гишүүний өөрийн мөр, зээлдүүлэгчийн талбар биш) → алдагдал биш. `tender.html`, `book.html`-д **0**. Зээлдүүлэгчийн нэр сайт руу **гоожоогүй**; нээлттэй репогоор (raw URL) л татагдана.
5. **Эцсийн өмчлөгч (EITI, `data/opendata/250.json`, 682 мөр, 456 өвөрмөц нэр)** — энэ мөчлөгт **0 өөрчлөлт** (сүүлд `8e846a2`). HTML-ээс `opendata/250.json` руу ачаалах дуудлага **0**. Нийтлэгдсэн файлтай тулгахад `index.html` 5, `dashboard.html` 6, `data/officials_public.json` 5 давхцал — бүгд **УИХ-ын гишүүдийн нэр** (нийтийн албан тушаалтан) эсвэл тендерийн шалгарсан оролцогчийн нэр (1, `dashboard.html` + `data/tenders_latest.json`; Galaa-гийн 2026-12-24-ний «тендерийн нэрийг нуухгүй» шийдвэрт хамаарна). Эцсийн өмчлөгчийн хувьцааны хувь, харьяалал, хаяг сайтад **0**.
6. **РД / утас / имэйл / гэрийн хаяг** — `index.html`, `dashboard.html`, `tender.html`, `book.html`, `data/*_public.json`: РД (2 кирилл үсэг + 8 орон) **0**, имэйл **0**, «утас/tel + 8 орон» **0**; утас хэлбэрийн 8 оронтой тоо 17 — бүгд тоон утга, UUID/base64-ийн хэсэг (худал таарц). Хаяг: `index.html`, `dashboard.html`-д тус **1** — тендерийн ялагч **компанийн** оффисын хаяг (гэрийн хаяг биш). Репо даяар РД хэв маяг зөвхөн `data/co/24.json`, `69.json`, `82.json` (гэрээний дугаар — мөчлөг 12-т баталсан); `--since=2026-12-26` нэмэгдсэн мөрөнд 3 таарц — бүгд Шилэн дансны гүйлгээний баримтын дугаар, РД биш.
7. **Гадны скрипт / CDN** — 4 HTML-д гадны `<script src>` **0**, `<iframe>` **0**, гадны stylesheet/фонт/зураг **0**, `integrity=` хэрэггүй (CDN байхгүй). Цорын ганц `<link rel="preload">` нь өөрийн `fonts/inter-cyrillic-wght-normal.woff2`. `fetch()` 10 дуудлага бүгд өөрийн `data/…` (same-origin); `WebSocket`/`sendBeacon`/аналитик/`googletagmanager`/`jsdelivr`/`unpkg`/`cdnjs` **0**. `target="_blank"` 65+65 — `noopener`-гүй **0**; `href="http://"` **0**. `Content-Security-Policy` / `referrer` meta **0** (хуучин олдвор). XSS spot-check: шинэ template мөрүүд (өрийн ханшийн нөлөө, ашигтай оны өгүүлбэр, «Ханш татсан» мөр, 2027 яамны хүснэгт) — өөрийн JSON-ийн тоог `tb()/fmt()`-ээр, текстийг `textContent`-оор → шинэ XSS эрсдэл **илрээгүй**.

### Олдвор (энэ мөчлөгийн шинэ)
| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| — | — | — | Шинэ олдвор **алга**. | — |
| М1 | Мэдээлэл | `scripts/site_check.py` 29.lenders | Шалгалт `officials_public.json`-ыг л хардаг; `dashboard.html`/`index.html`-д шингэсэн өгөгдлийг шууд шалгадаггүй (мөчлөг 22 #1). Энэ мөчлөгт гараар тулгахад 0 бодит алдагдал. | Нээлттэй → QA |

### Мөчлөг 24-өөс хойш өөрчлөгдөөгүй
- `data/officials.json` (83), `data/opendata/250.json` — md5 / commit ижил → **дунд** 2 олдвор нээлттэй.
- Workflow 11/11 өөрчлөгдөөгүй; `archive.yml` workflow түвшний `actions: write`, `persist-credentials` 0/11, `dependabot.yml` алга, `migrate-archive.yml` active, `git pull --rebase -X theirs` — **бага**, нээлттэй.
- GitHub: branch protection/ruleset 0, Dependabot security updates + non-provider patterns + validity checks disabled — **бага**, нээлттэй.
- CSP/referrer meta 0 (**бага**), `data/co/28.json` байгууллагын утас (мэдээлэл), `_ORG` regex (бага) — нээлттэй.

Хязгаарлалт: Pages URL-ыг нээгээгүй; Dependabot/secret scanning alert-ын жагсаалт, Actions-ийн анхдагч `GITHUB_TOKEN` эрхийг шалгаагүй. Түүхийн хайлт `--since=2026-12-26` + `23ae79f..HEAD`-ээр хязгаарлагдсан.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй; commit/push хийгээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 28
1. **(5 дахь удаагаа, 29.lenders WARN)** `officials_fetch.py`-д хувь хүн зээлдүүлэгчийн нэрийг эх үүсвэр дээр нь «хувь хүн» болгож, нээлттэй репогийн `data/officials.json`-д нэр огт хадгалахгүй болгох уу? (тийм / үгүй)
2. `data/opendata/250.json`-оос эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (компани, тоо л үлдээж) репод хадгалах уу? (тийм / үгүй)
3. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable хийх үү? (`ARCHIVE_TOKEN` + `delete_public` оролттой, одоо active) (тийм / үгүй)
4. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
5. Settings → Code security-д **Dependabot security updates** ба **Secret scanning non-provider patterns** асаах уу? (тийм / үгүй)

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — 29.lenders-ийг `dashboard.html`-д шингэсэн `MPS.lenders`-д мөн ажиллуулах (М1); **UX дизайнер** — CSP/referrer meta.

---

## Мөчлөг 24 — 2026-12-27

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 22-ын аудит (`23695d1`)-аас `23ae79f` хүртэлх **12 commit** (мөчлөг 22 `cd8bf40`, мөчлөг 23 `ed41401`, Шилэн данс архив ×6, архив, түүх+загвар ×2, opendata; 20 файл, +1185/−266). Өөрчлөгдсөн скрипт: `scripts/site_check.py` (+207), `scripts/analysis.py` (+61), `scripts/dashboard_template.html` (+94). `.github/workflows/` — **0 өөрчлөлт**. Аудит эхлэхэд ажлын модонд commit хийгдээгүй өөрчлөлт **0** байсан (аудитын явцад өөр үүрэг `scripts/analysis.py`-г засаж эхэлсэн — энэ мөчлөгт шалгаагүй, дараагийн мөчлөгт орно). GitHub REST API-гаар (зөвхөн унших) тохиргоог дахин шалгав. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 0 · бага 0 (энэ мөчлөгийн шинэ) — нээлттэй хуучин: дунд 2 · бага 8 · хэсэгчлэн засагдсан 1 · мэдээлэл 1

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git diff 23695d1..HEAD`-ийн нэмэгдсэн 1185 мөрөнд `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-…`, `xox[bp]-`, `PRIVATE KEY`, Telegram бот токен, `Bearer …`, `api_key=/password=/token=/secret=` — **0** (таарц 1 нь зөвхөн мөчлөг 22-ын энэ файлын тайлбар). Скриптийн нэмэгдсэн мөрөнд `subprocess`/`eval()`/`exec()`/`urlopen`/`requests.`/`socket`/`os.environ`/гадны URL **0**. Шинэ судалгаа/docs-ийн домэйн: `1212.mn` (data/downloads/metadata/www/www2), `mof.gov.mn`, `mongolbank.mn`, `legalinfo.mn`, `mongolia.gov.mn` — албан; `localhost:8765/8766` — локал шалгалтын тайлбар. → **Цэвэр.**
2. **Workflow (11 файл)** — `23695d1`-аас хойш **0 өөрчлөлт**. Дээд түвшний `permissions:` 11/11; `write-all` / `pull_request_target` / `workflow_run` **0**; SHA-аар бэхлээгүй `uses:` **0**; `persist-credentials` 0/11; `.github/dependabot.yml` алга. API: 11 workflow + `pages-build-deployment` бүгд **active** (`migrate-archive.yml` мөн). Actions-ийн анхдагч `GITHUB_TOKEN` эрхийн API-г прокси хориглосон (403) — шалгаагүй. → Эрхийн тэлэлт **алга**.
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled**; `non_provider_patterns`, `validity_checks`, `dependabot_security_updates` **disabled** (хэвээр); `main` branch protection **байхгүй** (404), ruleset **0**.
4. **УИХ-ын мэдүүлэг — хувь хүн зээлдүүлэгч** — `data/officials_public.json`: 275 зээлдүүлэгчийн мөрөнд «Б.Нэр» **0** ✅; `dashboard.html`-д шингэсэн `MPS`-ийн 470 `lenders` талбарт **0** ✅. Түүхий `data/officials.json`: **83** таарц (34 өвөрмөц) — файл байт-байтаар **өөрчлөгдөөгүй** (md5 ижил; сүүлд `eaa8226`), `officials_fetch.py`, `officials.yml` хөдлөөгүй.
5. **EITI эцсийн өмчлөгч (`data/opendata/250.json`)** — энэ мөчлөгт **0 өөрчлөлт** (сүүлд `8e846a2`). `23ae79f` (opendata)-д зөвхөн `data/companies_index.json`-ийн `updated` огноо өөрчлөгдсөн (`rows` ижил, `n`=14613).
6. **Иргэний РД / имэйл / утас** — git-д бүртгэлтэй бүх `data/**` + HTML-д РД (2 кирилл том үсэг + 8 орон) **0**, имэйл **0**. Нэмэгдсэн мөрөнд тусдаа 8 оронтой `[789]…` (утас хэлбэрийн) тоо **0** (урт тоо/аравтын бутархайн хэсгээс бусад). `data/archive/shilen_bulk_*.json` — зөвхөн `file/units/rows/at`, хувь хүний талбар **0**. `data/co/` — 0 өөрчлөлт.
7. **Хуудас** — `index.html`, `dashboard.html`, `book.html`, `tender.html`, `scripts/dashboard_template.html`-д гадны `<script src>` **0**, `<iframe>` **0**; `_blank` 270 удаа, бүгд ±300 тэмдэгтэд `noopener`-тэй — `noopener`-гүй **0**; `Content-Security-Policy` **0** (хуучин олдвор). XSS spot-check: шинэ template мөрүүд (шатахууны суурь, бодит цалин, «Дундаж» мөр, ХҮИ-д ороогүй бууралт) — тоо `fmt()/sgn()`, текст талбар `esc()` (`qLbl`, `P.note`, `P.base_month`, `z.basis_note`) → шинэ XSS **0**. Хуулбар сайт (iltodmedee)-ын нэр HTML, `data/`, `scripts/`, workflow-д **0** (зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл).

### Олдвор (энэ мөчлөгийн шинэ)

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Засах эзэн | Төлөв |
|---|---|---|---|---|---|---|
| — | — | — | Шинэ олдвор **алга**. | — | — | — |

### Өмнөх нээлттэй олдвор — төлөв
| Олдвор | Түвшин | Төлөв (2026-12-27, мөчлөг 24) |
|---|---|---|
| Мөчлөг 18 #1 — `data/officials.json` түүхий файлд хувь хүн зээлдүүлэгчийн нэр (83), `officials_fetch.py` нууцлалгүй бичдэг | **Дунд** | **Нээлттэй** — 83 хэвээр (файл md5 ижил). Сайтад гардаггүй ✅, нээлттэй репод татагдана. Galaa — 4 дэх удаагаа асуув (доорх асуулт 1). |
| Мөчлөг 16 #1 — `data/opendata/250.json` (EITI эцсийн өмчлөгчийн нэрс) | **Дунд** | **Нээлттэй** — 0 өөрчлөлт. Galaa — доорх асуулт 2. |
| Мөчлөг 22 #1 — `site_check.py` `29.lenders` FAIL мессежид нэрийг өөрийг нь хэвлэнэ (`scripts/site_check.py:1921-1922`); `dashboard.html` `MPS` шалгадаггүй | Бага | **Нээлттэй** — `site_check.py` +207 мөр (33.fuelbase г.м.) ч 29-р шалгалт хөдлөөгүй. Одоо таарц 0. → QA. |
| Мөчлөг 18 #2 — `_ORG` regex таамаг (`build_dashboard.py`) | Бага | **Хэсэгчлэн засагдсан** — `build_dashboard.py` хөдлөөгүй (сүүлд `231caea`). → Өгөгдлийн инженер. |
| Мөчлөг 20 #1 — Secret scanning non-provider patterns / validity checks disabled | Бага | Нээлттэй (API: disabled) — Galaa. |
| Мөчлөг 16 #2 — `archive.yml` workflow түвшний `contents/actions: write` | Бага | Нээлттэй (workflow өөрчлөгдөөгүй) — Galaa. |
| Мөчлөг 16 #3 — `persist-credentials` 0/11, `dependabot.yml` алга, `migrate-archive.yml` active | Бага | Нээлттэй (API: active) — Galaa. |
| Мөчлөг 16 #4 — `archive.yml` `git pull --rebase -X theirs` | Бага | Нээлттэй — Galaa. |
| Мөчлөг 16 #5 — `main` branch protection/ruleset 0 | Бага | Нээлттэй (API: 404, ruleset 0) — Galaa. |
| Мөчлөг 16 #6 — Dependabot security updates disabled | Бага | Нээлттэй (API: disabled) — Galaa. |
| Мөчлөг 16 #8 — CSP/referrer meta 0 | Бага | Нээлттэй (5 HTML-д 0) — UX дизайнер. |
| Мөчлөг 14 #6 — `data/co/28.json` байгууллагын утас | Мэдээлэл | Өөрчлөгдөөгүй (`data/co/` 0 өөрчлөлт) — Өгөгдлийн инженер. |

Хязгаарлалт: Pages URL-ыг нээгээгүй; Dependabot alerts, secret scanning alert-ын жагсаалт, Actions-ийн `GITHUB_TOKEN` анхдагч эрх (прокси 403)-ийг шалгаагүй. Хайлт зөвхөн `23695d1..HEAD`-д — бүх түүхийг дахин хайгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй; git-д бичих команд ажиллуулаагүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 24
1. **(Хамгийн чухал, 4 дэх удаагаа)** `data/officials.json`-д хувь хүн зээлдүүлэгчийн нэрийг эх үүсвэр дээр нь (`officials_fetch.py`) нууцалж («Б.Нэр» → «хувь хүн»), нээлттэй репод нэр огт хадгалахгүй болгох уу? (тийм / үгүй)
2. `data/opendata/250.json`-оос EITI эцсийн өмчлөгчийн хувь хүний нэрийг хасаж (зөвхөн компани, тоо үлдээж) репод хадгалах уу? (тийм / үгүй)

Бусад тохиргооны асуулт (мөчлөг 20 асуулт 2, мөчлөг 16 асуулт 3–6) хүчинтэй хэвээр — дахин бичээгүй. Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — мөчлөг 22 #1; **Өгөгдлийн инженер** — мөчлөг 18 #2, мөчлөг 14 #6; **UX дизайнер** — мөчлөг 16 #8.

---

## Мөчлөг 22 — 2026-12-27

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 20-ын аудит (`d97e5ab`)-аас `23695d1` хүртэлх **14 commit** (`git log --since=2026-12-26`; мөчлөг 20 `46e2848`, мөчлөг 21 `2b41964` + Шилэн данс архив ×6, архив, opendata, өдрийн ханш, дашбоард, түүх+загвар; 37 файл). Өөрчлөгдсөн скрипт: `scripts/fetch_all.py` (+112), `scripts/site_check.py` (+185), `scripts/analysis.py`, `scripts/dashboard_template.html`. `.github/workflows/` — **0 өөрчлөлт**. Ажлын модны commit хийгдээгүй өөрчлөлт (`index.html`, `dashboard.html`, `data/analysis.json`, `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`)-ийг зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог дахин шалгав. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 0 · бага 1 (энэ мөчлөгийн шинэ) — нээлттэй хуучин: дунд 2 · бага 8 · хэсэгчлэн засагдсан 1

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git diff d97e5ab..HEAD` ба commit хийгдээгүй өөрчлөлтийн нэмэгдсэн мөрөнд `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-…`, `xox[bp]-`, `PRIVATE KEY`, Telegram бот токен, `Bearer …`, `api_key=/password=/token=/secret=` — **0** (таарц 2 нь зөвхөн мөчлөг 20-ын энэ файлын тайлбар). Шинэ скриптийн мөрөнд `subprocess`/`eval()`/`exec()`/`urlopen`/`requests.`/`socket` **0**; `os.environ` 1 — `site_check.py:33-34` (`SITE_HTML` замын хувьсагч, нууц биш). `fetch_all.py`-ийн нэмэлт (ханшийн огноо `resolve_rate_date`, FRED `DFEDTARU`, `data/history/fed_changes.csv`) — шинэ сүлжээний хаяг **0**, зөвхөн локал файл/өмнөх татагчийн үр дүн. → **Цэвэр.**
2. **Workflow (11 файл)** — `d97e5ab`-аас хойш **0 өөрчлөлт**. Дээд түвшний `permissions:` 11/11; `write-all` / `pull_request_target` / `workflow_run` **0**; SHA-аар бэхлээгүй `uses:` **0**. API: `migrate-archive.yml` **active** хэвээр. → Эрхийн тэлэлт **алга**.
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled**; `non_provider_patterns`, `validity_checks`, `dependabot_security_updates` **disabled** (хэвээр); `main` branch protection **байхгүй** (404), ruleset **0**.
4. **УИХ-ын мэдүүлэг — хувь хүн зээлдүүлэгч** — `data/officials_public.json`: «Б.Нэр» **0** ✅. Түүхий `data/officials.json`: **83** таарц (34 өвөрмөц нэр) — **өөрчлөгдөөгүй** (сүүлд `eaa8226`; `officials_fetch.py`, `officials.yml` энэ мөчлөгт хөдлөөгүй). Мөчлөг 20-д QA `29.lenders` шалгалт нэмсэн (`site_check.py:1889-1908`): нийтийн файлд нэр → FAIL, түүхий файлд → WARN «Galaa-гийн шийдвэр хүлээгдэж байна» ✅.
5. **EITI эцсийн өмчлөгч (`data/opendata/250.json`)** — `8e846a2` (opendata автомат commit)-д өөрчлөгдсөн, гэвч агуулгыг харьцуулахад зөвхөн `updated` талбар (`n`=682, `rows` ижил). Шинэ нэр нэмэгдээгүй; хуучин олдвор хэвээр.
6. **Иргэний РД / имэйл / утас / хаяг** — git-д бүртгэлтэй бүх `data/**` + HTML-д РД (2 кирилл том үсэг + 8 орон) **0**, имэйл **0**. Нэмэгдсэн мөрийн 8 оронтой `[789]…` таарцууд — тендерийн төсвийн дүн (`data/opendata/193.json` «Нийт төсөв» г.м.) ба тойм тоо, утас биш. `data/archive/shilen_bulk_*.json` — зөвхөн татсан нэгжийн төлөв (`ok`, `rows`, `orgs`, `err`), хувь хүний талбар **0**. «утас/хаяг/гэрийн» гэсэн нэмэлт мөр — зөвхөн docs-ийн тайлбар.
7. **Хуудас** — `index.html`, `dashboard.html`, `book.html`, `tender.html`, `scripts/dashboard_template.html`-д гадны `<script src>` (CDN) **0**; `target="_blank"` — `noopener`-гүй **0**; `Content-Security-Policy` **0** (хуучин олдвор). Хуулбар сайт (iltodmedee)-ын нэр/холбоос HTML, `data/`, `scripts/`, workflow-д **0** (зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл — өмнөх шигээ).

### Олдвор (энэ мөчлөгийн шинэ)

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Засах эзэн | Төлөв |
|---|---|---|---|---|---|---|
| 1 | Бага | `scripts/site_check.py:1899-1900` (`29.lenders` FAIL мессеж) | Нийтийн файлд хувь хүний нэр орж ирвэл шалгагч FAIL мессежид **нэрийг өөрийг нь** (≤3 жишээ, 40 тэмдэгт) хэвлэнэ. Агентууд QA-ийн гаралтыг `docs/backlog.md`, `docs/reader_findings.md` г.м. нээлттэй файлд хуулдаг тул нэр docs-оор дамжин нийтэд гарах боломжтой. Одоо таарц **0** тул бодит алдагдал алга. Мөн шалгалт `dashboard.html`-д шингэсэн `MPS`-ийг шалгадаггүй (мөчлөг 18 #2-ын зөвлөмжийн хагас). | FAIL мессежид нэрийн оронд зөвхөн `id`, он, тоо хэвлэх (жишээ нь «id12 2024: 1 газар»); `dashboard.html`-ийн `MPS.lenders`-ийг мөн шалгах. | **QA** | **Шинэ** |

### Өмнөх нээлттэй олдвор — төлөв
| Олдвор | Түвшин | Төлөв (2026-12-27, мөчлөг 22) |
|---|---|---|
| Мөчлөг 18 #1 — `data/officials.json` түүхий файлд хувь хүн зээлдүүлэгчийн нэр (83), `officials_fetch.py` нууцлалгүй бичдэг | **Дунд** | **Нээлттэй** — 83 хэвээр, файл/скрипт хөдлөөгүй. Сайтад гардаггүй ✅, нээлттэй репод татагдана. **Galaa-гийн шийдвэр хүлээгдэж байна** (мөчлөг 18 асуулт 1 → мөчлөг 20 асуулт 1, хариугүй). |
| Мөчлөг 16 #1 — `data/opendata/250.json` (EITI эцсийн өмчлөгчийн нэрс) | **Дунд** | **Нээлттэй** — зөвхөн `updated` огноо өөрчлөгдсөн. Galaa — мөчлөг 16 асуулт 1. |
| Мөчлөг 18 #2 — `lenders` нэрийн FAIL шалгалт; `_ORG` regex таамаг | Бага | **Хэсэгчлэн засагдсан** — QA `29.lenders` нэмсэн ✅ (`officials_public.json`); `dashboard.html`-ийн `MPS` шалгалт ба `_ORG` давхар нөхцөл (`build_dashboard.py` хөдлөөгүй) үлдсэн → Өгөгдлийн инженер; QA хэсгийг шинэ #1-д нэгтгэв. |
| Мөчлөг 20 #1 — Secret scanning non-provider patterns / validity checks disabled | Бага | **Нээлттэй** (API: disabled) — Galaa (мөчлөг 20 асуулт 2). |
| Мөчлөг 16 #2 — `archive.yml` workflow түвшний `contents/actions: write` | Бага | Нээлттэй (workflow өөрчлөгдөөгүй) — Galaa. |
| Мөчлөг 16 #3 — `persist-credentials` 0/11, `dependabot.yml` алга, `migrate-archive.yml` active | Бага | Нээлттэй (API: active) — Galaa. |
| Мөчлөг 16 #4 — `archive.yml` `git pull --rebase -X theirs` | Бага | Нээлттэй — Galaa. |
| Мөчлөг 16 #5 — `main` branch protection/ruleset 0 | Бага | Нээлттэй (API: 404, ruleset 0) — Galaa. |
| Мөчлөг 16 #6 — Dependabot security updates disabled | Бага | Нээлттэй (API: disabled) — Galaa. |
| Мөчлөг 16 #8 — CSP/referrer meta 0 | Бага | Нээлттэй (HTML-д 0) — UX дизайнер. |
| Мөчлөг 14 #6 — `data/co/28.json` байгууллагын утас | Мэдээлэл | Өөрчлөгдөөгүй (`data/co/` 0 өөрчлөлт) — Өгөгдлийн инженер. |

Хязгаарлалт: Pages URL-ыг нээгээгүй; Dependabot alerts, secret scanning alert-ын жагсаалт, Actions-ийн анхдагч `GITHUB_TOKEN` эрхийг шалгаагүй. Хайлт зөвхөн `d97e5ab..HEAD` ба ажлын модонд — бүх түүхийг дахин хайгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Код, workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй; git-д бичих команд ажиллуулаагүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 22
1. **(Хамгийн чухал, 3 дахь удаагаа)** `data/officials.json`-д хувь хүн зээлдүүлэгчийн нэрийг эх үүсвэр дээр нь (`officials_fetch.py`) нууцалж, нээлттэй репод нэр огт хадгалахгүй болгох уу? (тийм / үгүй)
2. Мөчлөг 20 асуулт 2 (Secret scanning non-provider patterns + validity checks асаах) ба мөчлөг 16-ийн асуултууд 1, 3, 4, 5, 6 хүчинтэй хэвээр — дахин бичээгүй, тус бүр (тийм / үгүй).

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — шинэ олдвор 1 (FAIL мессежид нэр хэвлэхгүй, `dashboard.html`-ийн `MPS`-ийг шалгах); **Өгөгдлийн инженер** — мөчлөг 18 #2 (`_ORG` давхар нөхцөл), мөчлөг 14 #6; **UX дизайнер** — мөчлөг 16 #8 (CSP/referrer).

---

## Мөчлөг 20 — 2026-12-26

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 18-ын аудит (`2758628`)-аас `d97e5ab` хүртэлх **11 commit** (мөчлөг 18 `eaa8226`, мөчлөг 19 `405f66e`, Шилэн данс архив ×6, архив, түүх+загвар, шатахуун ШТС; 26 файл) + нууц түлхүүрийн хайлтыг сүүлийн **30 commit**-д (`HEAD~30..HEAD`). Өөрчлөгдсөн скрипт: `scripts/officials_fetch.py`, `scripts/subsidy_fetch.py`, `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/fxdraw.js`, `scripts/site_check.py`; `.gitignore` (+2 мөр). `.github/workflows/` — **0 өөрчлөлт**. Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv`-г зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог дахин шалгав. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 0 · бага 1 (энэ мөчлөгийн шинэ) — нээлттэй хуучин: дунд 2 · бага 7 · засагдсан 1

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git log -p HEAD~30..HEAD`-ийн нэмэгдсэн мөр ба commit хийгдээгүй өөрчлөлтөд `ghp_`, `github_pat_`, `gho_/ghs_/ghu_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE KEY`, Telegram бот токен (`123…:AA…`), `Bearer …`, `token=/password=/api_key=` — **0**. Git-д бүртгэлтэй `.env`/`.pem`/`*.key`/`id_rsa`/`credentials`/`.p12`/`secret` нэртэй файл **0**; `.claude/` бүртгэлгүй. 30 commit-д `data/ docs/ scripts/` + 4 HTML + `.gitignore`-оос гадуурх файл нэмэгдээгүй. Шинэ скриптийн мөрөнд нууц, `os.environ`, `subprocess`, `eval()` **0** (`officials_fetch.py`-д зөвхөн `--offline` горим, `subsidy_fetch.py`-д тогтмол тайлбарын толь). → **Цэвэр.**
2. **Workflow (11 файл)** — `2758628`-аас хойш **0 өөрчлөлт**. Бүгд дээд түвшний `permissions:`-тэй (11/11); SHA-аар бэхлээгүй `uses:` **0**; `pull_request_target`/`pull_request`/`workflow_run` **0**; `${{ github.event.* }}` зөвхөн `env:`-д (`archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`), `run:` мөрөнд **0**; `secrets.*` зөвхөн `env:`-д (`ARCHIVE_TOKEN` — `archive.yml`, `migrate-archive.yml:23`; `TELEGRAM_*` — `macro-data.yml`, `backtest-data.yml`, `telegram.yml`). Репод бичдэг (`contents: write`) workflow 10/11 (`telegram.yml`-ээс бусад) — өмнөхтэй адил. `persist-credentials` 0/11 хэвээр.
3. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled** (хэвээр); `secret_scanning_non_provider_patterns` ба `validity_checks` **disabled** (шинэ олдвор 1); `dependabot_security_updates` **disabled**; `main` branch protection **байхгүй** (404), ruleset **0**; `migrate-archive.yml` («Архив шилжүүлэх (private)») **active** хэвээр.
4. **УИХ-ын мэдүүлэг — хувь хүн зээлдүүлэгч** — `data/officials_public.json`: `lenders` 470 талбар, «Б.Нэр» хэлбэрийн хувь хүний нэр **0** ✅. `dashboard.html` (HEAD ба ажлын мод)-д шингэсэн `MPS`-ийн `lenders` 470 — нэр **0** ✅. `index.html` нь `MPS = {}` хөнгөн хувилбартай, `data/officials_public.json`-ийг татна (`index.html:5838`; `:4096` дахь `data/officials.json` нь зөвхөн тайлбар) — түүхий файлыг татдаггүй ✅. Бусад талбар (`companies`, `gift`, `lands`, `vehicles`, `loans`, `position`)-д «Б.Нэр» **0**. **Гэвч** түүхий `data/officials.json`-д **83** нэр хэвээр (мөчлөг 18 олдвор 1) — энэ мөчлөгт `officials_fetch.py`-г их хэмжээгээр өөрчилсөн (`annotate()`, `save()`, `--offline`) ч нууцлалыг эх үүсвэрт шилжүүлээгүй; файл +2079 мөрөөр томорсон (шинэ талбар `suspect_rows`, `drop_reason`, `chg_by_part`, `drop_pattern` — хувийн мэдээлэл биш).
5. **Иргэний РД / имэйл / утас** — git-д бүртгэлтэй бүх `data/**` (.json/.csv/.html) + 4 HTML-д РД (2 том кирилл + 8 орон, хил шүүсэн) **0**, имэйл **0**. 8 оронтой `[89]…` таарцууд нь дүн/код (өмнөх мөчлөгүүдтэй адил ангилал), шинэ утас олдоогүй. `data/subsidy_recipients.json`-ийн шинэ `own_note` (3 мөр) — байгууллагын өмчийн хэлбэрийн тайлбар, хувь хүн биш; одоогоор template-д харагддаггүй. `data/tenders_latest.json`-ийн «Б.Нэр» хэлбэрийн ялагч (хувиараа бизнес эрхлэгч) — Galaa-гийн 2026-12-24-ний шийдвэрээр **нуухгүй** (дахин санал гаргахгүй).
6. **Хуудас** — 4 HTML-д гадны `<script src>` **0** (CDN алга, `fxdraw.js` `build_dashboard.py:65-68`-аар дотор шингэнэ, `</`-ээс хамгаалсан), `<iframe>` **0**, бодит `http://` холбоос **0** (`schemas.openxmlformats.org` нь XML namespace), `target="_blank"` — `noopener`-гүй **0**, `Content-Security-Policy` **0** (хуучин олдвор). Хуулбар сайт (iltodmedee)-ын нэр/холбоос HTML, `data/`, `scripts/`-д **0** (зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл — өмнөх шигээ). Шинэ судалгааны файл `docs/research/2026-12-26-cycle19.md`-ийн домэйн: `legalinfo.mn`, `mongolia.gov.mn`, `mnb.mn`, `tender.gov.mn`, `audit.mn` — албан.
7. **XSS (spot-check)** — `dashboard_template.html`-ийн шинэ ~60 template мөр: УИХ-ын картын `m.flags` (`:3803` → `esc(f)`), `m.drop_reason.label` (`:3799` → `esc()`, бусад нь тоо/`mpAmt`), `MPS.drop_pattern[].note` (`:3768` → `esc()`), он/мөрийн хүснэгт (зөвхөн тоо, тогтмол шошго), шатахууны симуляторын анхааруулга (`r10()` тоо + тогтмол нэр), татаасын «дутуу хэсэг» (`:2563` → `esc(x.t)`), инфляцын задаргаа (зөвхөн `fmt()`). `scripts/fxdraw.js` — шинэ `baseNote` нь `& < > " '`-ийг зугтааж (`BNOTE`) байж `innerHTML`-д орно ✅. → Шинэ XSS **0**.

### Олдвор (энэ мөчлөгийн шинэ)

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Засах эзэн | Төлөв |
|---|---|---|---|---|---|---|
| 1 | Бага | GitHub тохиргоо (Settings → Code security): `secret_scanning_non_provider_patterns`, `secret_scanning_validity_checks` = disabled | Push protection нь GitHub-ийн мэддэг «хангагчийн» токеныг (ghp_, AWS г.м.) барина, харин ерөнхий нууц (нууц үг, хувийн API түлхүүр, Telegram-ийн chat ID-тэй хослол г.м.)-ыг барихгүй; алдагдсан токен одоо ч хүчинтэй эсэхийг шалгадаггүй. Одоо алдагдал **0** тул эрсдэл бага. | «Non-provider patterns» ба «Validity checks»-ийг асаах (нийтийн репод үнэгүй, ботын push-д нөлөөгүй). | **Galaa** (асуулт 2) | **Шинэ** |

### Өмнөх нээлттэй олдвор — төлөв
| Олдвор | Түвшин | Төлөв (2026-12-26, мөчлөг 20) |
|---|---|---|
| Мөчлөг 18 #1 — `data/officials.json` түүхий файлд хувь хүн зээлдүүлэгчийн нэр (83), `scripts/officials_fetch.py` нууцлалгүй бичдэг (`save()` → `scripts/officials_fetch.py:198-201`, `.github/workflows/officials.yml:33` commit) | **Дунд** | **Нээлттэй** — тоо өөрчлөгдөөгүй (83). Сайтад гардаггүй ✅, гэхдээ нээлттэй репод/Pages URL-аар татагдана. Galaa — мөчлөг 18 асуулт 1 хариугүй. |
| Мөчлөг 16 #1 — `data/opendata/250.json` (EITI эцсийн өмчлөгчийн нэрс) | **Дунд** | **Нээлттэй** — файл өөрчлөгдөөгүй (сүүлд `6d674b6`). Galaa — мөчлөг 16 асуулт 1. |
| Мөчлөг 18 #2 — `site_check.py`-д `lenders` нэрийн FAIL шалгалт алга; `_ORG` regex таамаг | Бага | **Нээлттэй** — `site_check.py` +101 мөр өөрчлөгдсөн (21.fxbase г.м.) ч `lenders`/`officials_public` шалгалт **0**. QA + Өгөгдлийн инженер. |
| Мөчлөг 18 #3 — `.gitignore`-д `.claude/` алга | Бага | ✅ **Засагдсан** — `.gitignore:4-5` («агентын түр хавтас — нийтлэхгүй» + `.claude/`); `git ls-files`-д `.claude` **0**. |
| Мөчлөг 16 #2 — `archive.yml:13-15` workflow түвшний `contents/actions: write` | Бага | Нээлттэй (workflow өөрчлөгдөөгүй) — Galaa. |
| Мөчлөг 16 #3 — `persist-credentials` 0/11, `dependabot.yml` алга, `migrate-archive.yml` active | Бага | Нээлттэй (API: active) — Galaa. |
| Мөчлөг 16 #4 — `archive.yml` `git pull --rebase -X theirs` | Бага | Нээлттэй — Galaa. |
| Мөчлөг 16 #5 — `main` branch protection/ruleset 0 | Бага | Нээлттэй (API: 404, ruleset 0) — Galaa. |
| Мөчлөг 16 #6 — Dependabot security updates disabled | Бага | Нээлттэй (API: disabled) — Galaa. |
| Мөчлөг 16 #8 — CSP/referrer meta 0 | Бага | Нээлттэй (4 HTML-д 0) — UX дизайнер. |
| Мөчлөг 14 #6 — `data/co/28.json` байгууллагын утас | Мэдээлэл | Өөрчлөгдөөгүй (`data/co/` 0 өөрчлөлт) — Өгөгдлийн инженер. |

Хязгаарлалт: Pages URL (`galaa3313.github.io`)-ыг энэ сешнээс нээгээгүй; Dependabot alerts, Actions-ийн анхдагч `GITHUB_TOKEN` эрх, secret scanning alert-уудыг шалгаагүй (өмнөх мөчлөгт прокси 403). Клон shallow байж болзошгүй — 30-аас өмнөх түүхийг энэ мөчлөгт дахин хайгаагүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй; commit/push хийгээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 20
1. **(Хамгийн чухал, давтан)** Мөчлөг 18 асуулт 1: `data/officials.json`-д хувь хүн зээлдүүлэгчийн нэрийг **эх үүсвэр дээр нь** (`officials_fetch.py`) нууцалж, нээлттэй репод огт хадгалахгүй болгох уу? (тийм / үгүй) — Өгөгдлийн инженер энэ мөчлөгт уг скриптийг засаж байсан тул нэмэх ажил бага.
2. **(Шинэ)** GitHub Settings → Code security-д **Secret scanning: Non-provider patterns** ба **Validity checks**-ийг асаах уу? (тийм / үгүй)
3. Мөчлөг 16-ийн хариугүй асуултууд **1** (`250.json` → `makro-archive`), **3** (`archive.yml` эрх, `-X theirs`, `persist-credentials`), **4** (`dependabot.yml`, `migrate-archive.yml` Disable), **5** (`main` ruleset), **6** (Dependabot alerts/security updates) хүчинтэй хэвээр — тус бүр (тийм / үгүй).

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — мөчлөг 18 олдвор 2 (`officials_public.json` ба `dashboard.html`-ийн `lenders`-т «Б.Нэр» 0 байх FAIL шалгалт; одоо 0 тул шууд PASS); **Өгөгдлийн инженер** — мөчлөг 18 олдвор 2 (`_ORG` давхар нөхцөл); **UX дизайнер** — мөчлөг 16 олдвор 8 (CSP/referrer).

---

## Мөчлөг 18 — 2026-12-26

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 16-ийн аудит (`398c176`)-аас `2758628` хүртэлх **9 commit** (мөчлөг 16 `e07dc8e`, мөчлөг 17 `231caea` + Шилэн данс архив ×3, архив, түүх+загвар ×2, opendata автомат commit; 23 файл). Өөрчлөгдсөн скрипт: `scripts/build_dashboard.py`, `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`; шинэ файл: `data/officials_public.json`, `docs/research/2026-12-26-cycle17.md`; `.github/workflows/` — **0 өөрчлөлт**; `data/co/` — **0 өөрчлөлт**. Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv`-г зөвхөн уншив. GitHub REST API-гаар (зөвхөн унших) тохиргоог дахин шалгав. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 1 · бага 2 (энэ мөчлөгийн шинэ) — нээлттэй хуучин: дунд 1 · бага 6 (доор лавлагаагаар) · засагдсан 1

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git diff 398c176..HEAD` ба commit хийгдээгүй өөрчлөлтийн нэмэгдсэн мөрөнд `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен, `Bearer …`, `token/secret/password/api_key = "…"` — **0** (цорын ганц таарц нь мөчлөг 16-ийн энэ файлын тайлбар). Git-д бүртгэлтэй `.env`/`.pem`/`*.key`/`id_rsa`/`credentials`/`.p12` **0**. Шинэ скриптийн мөрөнд `requests`/`urlopen`/`subprocess`/`socket`/`eval()`/`exec()`/`os.environ` **0** (`build_dashboard.py`-д зөвхөн `re` нэмэгдсэн). → **Цэвэр.**
2. **`data/officials_public.json` (мөчлөг 17, шинэ)** — `scripts/build_dashboard.py:129-140`-ийн `_lenders_safe()`-ээр үүсдэг. Шалгалт: 126 гишүүн, `lenders` талбар 470 (275 текст, 195 хоосон); «Б.Нэр» хэлбэрийн хувь хүний нэр **0** (түүхий `officials.json`-д **83**); хувь хүнийг «хувь хүн (N)» болгосон нийт **159**. Нуугдаагүй үлдсэн 81 өвөрмөц нэрийг нэг бүрчлэн уншив — бүгд **байгууллага** (банк, ББСБ, ХЗХ, лизинг, татварын газар, гадаадын сан г.м.). `dashboard.html`-д шингэсэн `MPS` (`build_dashboard.py:157`, `_mps_safe`) — `lenders` 275, хувь хүний нэр **0** (HEAD ба ажлын мод); `index.html` нь `fetch("data/officials_public.json")` (`dashboard_template.html:4924`) — түүхий файлыг татдаггүй. → **Сайт дээр цэвэр. Гэхдээ түүхий файл нийтэд хэвээр — олдвор 1.**
3. **Иргэний РД / имэйл** — git-д бүртгэлтэй бүх `data/**` + 4 HTML (+ ажлын модны `index.html`, `dashboard.html`) ба 9 commit-ийн нэмэгдсэн мөрөнд РД (2 кирилл том үсэг + 8 орон, хил шүүсэн, огнооны хэлбэр) **0**, имэйл **0**.
4. **Workflow (11 файл)** — `398c176`-оос хойш **0 өөрчлөлт**. Бүгд дээд түвшний `permissions:`-тэй; SHA-аар бэхлээгүй `uses:` **0**; `pull_request_target`/`pull_request` **0**; `${{ github.event.* }}` зөвхөн `env:`-д (`archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`) — `run:` мөрөнд **0**; `persist-credentials` 0/11; `.github/dependabot.yml` байхгүй. API: `migrate-archive.yml` **active** хэвээр.
5. **GitHub тохиргоо (REST, зөвхөн унших)** — `public`; Secret scanning + Push protection **enabled** (хэвээр); `dependabot_security_updates` **disabled**, Dependabot alerts — `vulnerability-alerts` шалгалтыг прокси хаасан (403); `main` branch protection **байхгүй** (404), ruleset **0**. Pages URL-ыг (`galaa3313.github.io`) энэ сешнээс нээх боломжгүй (прокси 403) — Pages-ээр түүхий файл нээгдэж буйг шууд баталгаажуулаагүй, гэхдээ файл нээлттэй репод байгаа нь хангалттай.
6. **Хуудас** — 4 HTML-д гадны `<script src>` **0** (SRI шаардлагагүй), `<iframe>` **0**, `target="_blank"` 206 (index 65, dashboard 65, book 76, tender 0) — `noopener`-гүй **0**, бодит `http://` холбоос **0**, `Content-Security-Policy` **0**. Хуулбар сайт (iltodmedee)-ын нэр/холбоос HTML, `data/`, `scripts/`-д **0** (зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` + энэ файл — өмнөх шигээ). Шинэ холбоосын домэйн: `parliament.mn` (126), `xacxom.iaac.mn` (125), `mongolia.gov.mn`, `mmhi.gov.mn`, `data.1212.mn`, `mrpam.gov.mn` — албан; `montsame.mn` 1, `news.mnb.mn` 1 зөвхөн судалгааны файлд (сайтад биш). Албан бус эх сурвалжийн тоо `index.html`-д (wikipedia 19, ikon 3, gogo 2, news 2, akipress 2) **өөрчлөгдөөгүй**.
7. **XSS (spot-check, `dashboard_template.html`-ийн шинэ ~60 template мөр)** — тайлбар цонх (`Lp`/`Lc` — `esc(o.pper)`, `esc(o.per)`), өрийн задаргаа (зөвхөн тоо `tb`/`tn`/`fmt`), шатахууны аймгийн мөр (`esc(g)`, `esc(top[0])`), инфляцын задаргаа (`esc(T.used_period)`, `esc(nm)`, `esc(um)`), орон сууцны үнийн тайлбар (`esc(z.t0)`, `esc(x.period)`), УИХ-ын профайл (`li()` → `esc(v)`), `socHow()` (`esc(t[0])`) — **бүгд зугтаагдсан эсвэл зөвхөн тоо/тогтмол шошго**. `why()` popover-ийн `o.note` нь зориуд HTML (дуудагч тал `esc()`-тэй бүтээдэг) — одоогийн дуудагчид аюулгүй. → Шинэ XSS **0**.

### Олдвор (энэ мөчлөгийн шинэ)

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Засах эзэн | Төлөв |
|---|---|---|---|---|---|---|
| 1 | **Дунд** | `data/officials.json` (түүхий, 83 «Б.Нэр» `lenders`-т); үүсгэгч `scripts/officials_fetch.py:27`, commit `.github/workflows/officials.yml:33` | Мөчлөг 17 сайтын харагдах хэсэгт хувь хүн зээлдүүлэгчийн нэрийг нууцалсан (✅), гэвч **түүхий файл нээлттэй репод, Pages URL-аар хэн ч татаж авна** — нууцлалт зөвхөн «бүтээх» алхамд (`build_dashboard.py`) байгаа тул ирээдүйд `officials.json`-ыг шууд уншдаг шинэ код нэрийг дахин гаргана. Мөн `officials.yml` зөвхөн түүхийг commit хийдэг тул `officials_public.json` дараагийн `macro-data` бүтээлт хүртэл хоцорно. Git түүхэд (`1a35a61` г.м.) нэрс үлдэнэ. | Нууцлалыг **эх үүсвэрт** шилжүүлэх: `officials_fetch.py` бичихээсээ өмнө `lenders`-ийг `_lenders_safe()`-ээр цэвэрлэж (функцийг нийтлэг модульд гаргах), `data/officials.json`-д хувь хүний нэр бичихгүй болгох; түүхий хувилбар хэрэгтэй бол зөвхөн хаалттай `makro-archive` руу (энэ нь workflow + `ARCHIVE_TOKEN` → Galaa). Түүх цэвэрлэх нь мөчлөг 2-ын санал 2-той нэг асуудал — тусад нь асуухгүй. | **Galaa** (тийм/үгүй, доор асуулт 1) → **Өгөгдлийн инженер** (`officials_fetch.py`) | **Шинэ** |
| 2 | Бага | `scripts/build_dashboard.py:129` (`_ORG` regex), `scripts/site_check.py` (шалгалт алга) | Хувь хүн/байгууллагыг ялгах нь түлхүүр үгийн таамаг (`сан\b`, `газар\b`, `капитал`, `групп`…): нэр нь эдгээр үгээр төгссөн хувь хүн байгууллага гэж үлдэж ил гарна; одоо **0** тохиолдол, гэхдээ шинэ мэдүүлэг ирэхэд хэн ч анзаарахгүй. | **QA**: `site_check.py`-д «`officials_public.json` ба `dashboard.html`-ийн `lenders`-т `[А-ЯӨҮЁ]\.\s?[А-ЯӨҮЁ][а-яөүё]{2,}` 0 байх» FAIL шалгалт нэмэх. **Өгөгдлийн инженер**: `_ORG`-д таарсан ч «Б.Нэр» хэлбэртэй хэсгийг хувь хүн гэж тоолох (давхар нөхцөл). | **QA** + **Өгөгдлийн инженер** | **Шинэ** |
| 3 | Бага | `.gitignore` (ажлын мод: `.claude/` 510 МБ, untracked) | Агентын `.claude/worktrees/*` хавтас `.gitignore`-д ороогүй — хэн нэгэн `git add -A`/`git add .` хийвэл агентын ажлын хуулбар (магадгүй локал тохиргоо) нээлттэй репод орно. Одоогоор workflow бүгд тодорхой замаар `git add` хийдэг тул ботоос эрсдэл алга. | `.gitignore`-д `.claude/` мөр нэмэх; commit хийхээс өмнө `git status`-аар шалгах. | **Удирдагч** (`.gitignore` эзэнгүй файл) | **Шинэ** |

### Өмнөх нээлттэй олдвор — лавлагаа (давтаж бичээгүй)
- **Дунд:** мөчлөг 16 олдвор 1 — `data/opendata/250.json` (EITI эцсийн өмчлөгчийн нэрс). Файл хэвээр (636 КБ, сүүлд `6d674b6`). Galaa — мөчлөг 16 асуулт 1.
- **Бага:** мөчлөг 16 олдвор 2 (`archive.yml` workflow түвшний эрх), 3 (`persist-credentials`, `dependabot.yml`, `migrate-archive.yml` active), 4 (`-X theirs`), 5 (`main` хамгаалалт/ruleset 0 — API-гаар дахин баталгаажсан), 6 (Dependabot security updates disabled) — бүгд **Galaa**, өөрчлөгдөөгүй; олдвор 8 (CSP/referrer meta 0) — **UX дизайнер**, өөрчлөгдөөгүй.
- Мэдээлэл: мөчлөг 14 олдвор 6 (`data/co/28.json` байгууллагын утас, `co_detail.py` `[утас]`) — `data/co/` өөрчлөгдөөгүй, **Өгөгдлийн инженер**т нээлттэй.

### Мөчлөг 16-аас хойш юу өөрчлөгдсөн
- **Засагдсан 1:** мөчлөг 16 олдвор 7 — Шилэн дансны гүйлгээний огноо одоо `${esc(t[0])}` (`dashboard_template.html:4477` → `index.html:5323`) ✅.
- **Сайжирсан:** УИХ-ын профайлд хувь хүн зээлдүүлэгчийн нэр сайтад **0** (мөчлөг 2 санал 4-ийн сайтын хэсэг хэрэгжсэн) — үлдсэн хэсэг нь түүхий файл (шинэ олдвор 1).
- Шинэ нууц, РД, имэйл, гадны скрипт, `noopener`-гүй холбоос, хуулбар сайт, XSS **гараагүй**; workflow, `data/co/` өөрчлөгдөөгүй.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 18
1. **(Шинэ)** `data/officials.json`-д хувь хүн зээлдүүлэгчийн нэрийг **эх үүсвэр дээр нь** (`officials_fetch.py`) нууцалж, нээлттэй репод нэр огт хадгалахгүй болгох уу? (тийм / үгүй) — тийм бол: түүхий нэрийг хаалттай `makro-archive`-д хадгалах шаардлагатай юу? (тийм / үгүй)
2. Мөчлөг 16-ийн хариугүй асуултууд **1** (`250.json` → `makro-archive`), **3** (`archive.yml` эрх, `-X theirs`, `persist-credentials`), **4** (`dependabot.yml`, `migrate-archive.yml` Disable), **5** (`main` ruleset), **6** (Dependabot alerts/security updates) хүчинтэй хэвээр — дахин бичээгүй, тус бүр (тийм / үгүй).

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **QA** — олдвор 2 (`lenders` нэрийн FAIL шалгалт); **Өгөгдлийн инженер** — олдвор 2 (`_ORG` давхар нөхцөл), мөчлөг 14 олдвор 6; **Удирдагч** — олдвор 3 (`.gitignore`-д `.claude/`); **UX дизайнер** — мөчлөг 16 олдвор 8 (CSP/referrer).

---

## Мөчлөг 16 — 2026-12-26

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 14-ийн аудит (`75b0587`)-аас `398c176` хүртэлх **15 commit** (мөчлөг 14 `3f894f0`, мөчлөг 15 `43a3aff` + Шилэн данс архив, ханш, opendata, дашбоард, түүх+загварын автомат commit; 42 файл). Өөрчлөгдсөн скрипт: `scripts/data_fetch.py`, `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`; `.github/workflows/` — **0 өөрчлөлт**. Ажлын модонд бусад агентын commit хийгдээгүй өөрчлөлт (`scripts/dashboard_template.html`, `scripts/analysis.py`, `scripts/site_check.py`, `index.html`, `dashboard.html`, `data/budget2027.json` г.м.)-ийг зөвхөн уншив. Мөн GitHub REST API-гаар (зөвхөн унших) репогийн тохиргоог шалгав. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 1 · бага 7

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — `git log -p 75b0587..HEAD`-ийн нэмэгдсэн мөр, commit хийгдээгүй өөрчлөлт, git-д бүртгэлтэй бүх файл + 4 HTML-д `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен, `Bearer …`, `token/secret/password/api_key = "…"` — **0** (цорын ганц таарц нь энэ файлын өмнөх тайлбар). `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл 0. Шинэ скриптийн мөрөнд `requests`/`urlopen`/`subprocess`/`eval()`/`exec()`/`os.environ` **0** — `data_fetch.py`-ийн шинэ `repair_budget_bal()`, `sync_meta()` нь зөвхөн локал CSV/JSON уншиж бичнэ (сүлжээгүй). → **Цэвэр.**
2. **Workflow (11 файл)** — `75b0587`-оос хойш **0 өөрчлөлт** (diff 0 мөр). Бүгд дээд түвшний `permissions:`-тэй, `uses:` бүгд 40 тэмдэгт SHA-аар бэхэлсэн (бэхлээгүй 0), `pull_request_target`/`pull_request` 0, `run:` мөрөнд `${{ github.event.* }}` 0, `persist-credentials` 0/11. API: 12 workflow бүгд `active` (`Архив шилжүүлэх (private)` = `migrate-archive.yml` идэвхтэй хэвээр).
3. **GitHub тохиргоо (REST, зөвхөн унших)** — репо `public`, `main`. **Secret scanning = enabled, Push protection = enabled** (мөчлөг 14-ийн санал 2 **хэрэгжсэн** ✅). `main` салбар: branch protection **байхгүй** (`404 Branch not protected`), ruleset **0**. Dependabot alerts **унтраалттай** («Dependabot alerts are disabled»), `dependabot_security_updates = disabled`. Actions-ийн анхдагч эрх, Pages, secret scanning alert-ийн жагсаалт — прокси хориглосон (403), шалгаагүй.
4. **XSS (`scripts/dashboard_template.html`)** — мөчлөг 14–15-ын шинэ `innerHTML`/template мөрүүдийг нэг бүрчлэн уншив: `ex-fcnote` (`esc(fc0.none)`, `esc(mg.name)`), `ex-stats`-ийн `fcTd` (`esc(fx.none)`), үнийн хүснэгтийн «Одоо» багана (`esc(x.week_date…)`, `esc(x.since_first…)`, `safeHref(x.now_src…)`), `fuelCpiTie()` (`esc(T.used_period)`), `dzNote()` (`esc(B.d)`), инфляцын задаргааны `negNote`/`fxLeg` (зөвхөн тоо `fmt`/`sgn`), шатахууны аймгийн мөр (`esc(g)`; commit хийгдээгүй) — **бүгд зугтаагдсан эсвэл зөвхөн тоо**. Шинэ гадны `fetch()` эх 0. → Шинэ XSS **0**; хуучин олдвор 7 (`${t[0]}`) **засагдаагүй**.
5. **Хувийн мэдээлэл (data/)** — 15 commit-ийн `data/`-д нэмэгдсэн 231 мөрөнд иргэний РД **0**, имэйл **0**, `[89]` + 7 оронтой «утас» хэлбэрийн 2 таарц — хоёулаа `analysis.json`-ийн төсвийн дүн (утас биш). Бүх мод + 4 HTML-д РД **0**, имэйл **0**. `data/co/*` энэ хугацаанд өөрчлөгдөөгүй. Шинэ explorer тэмдэглэл (`data/explorer/*.json`-ийн `note`, `repair`) нь ҮСХ-ны хүснэгтийн код, сар — хувь хүн 0. `index.html:1870-1871` `FILES = []`, `DOCS = ""` хоосон хэвээр.
6. **Хуудас** — гадны `<script src>` 0, `<iframe>` 0; `target="_blank"` 206 (index 65, dashboard 65, book 76) — `noopener`-гүй **0**. Хуулбар сайтын нэр сайтад (HTML, data) **0**; шинэ судалгааны файл `docs/research/2026-12-26-cycle15.md`-ийн холбоос бүгд албан (`1212.mn`, `mongolbank.mn`, `mrpam.gov.mn`, `mongolia.gov.mn`). Албан бус эх сурвалжийн тоо (`index.html`: wikipedia 19, ikon 3, gogo 2, news 2, akipress 2) мөчлөг 14-өөс **өөрчлөгдөөгүй**.

### Олдвор

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Засах эзэн | Төлөв |
|---|---|---|---|---|---|---|
| 1 | **Дунд** | `data/opendata/250.json` (бүх `rows`, 682 мөр) | EITI эцсийн өмчлөгчийн жагсаалт — хэдэн зуун хувь хүний нэр, харьяалал, оршин суугаа улс нээлттэй репод, Pages URL-аар хэн ч бөөнөөр татна (дүрэм 4). opendata бот өдөр бүр шинэчилж commit хийсээр (`6d674b6`). | Хаалттай `makro-archive` руу шилжүүлж, нээлттэй репод зөвхөн нэгтгэсэн тоо үлдээх; opendata татагч 250-г нийтийн хавтсанд бичихгүй болгох. | **Galaa** (зөвшөөрөл) → Өгөгдлийн инженер | Нээлттэй (мөчлөг 2-оос) |
| 2 | Бага | `.github/workflows/archive.yml:13-15` | `contents: write` + `actions: write` workflow түвшинд — зөвхөн дараагийн ээлжийг эхлүүлдэг job-д ч бичих эрх. | Эрхийг job түвшинд хуваах. | **Galaa** | Нээлттэй |
| 3 | Бага | бүх workflow (`persist-credentials` 0/11); `.github/dependabot.yml` байхгүй; `migrate-archive.yml` идэвхтэй | Push хийдэггүй job-д токен `.git/config`-д үлдэнэ; SHA-аар бэхэлсэн action-ын шинэчлэлт ирэхгүй; нэг удаагийн шилжүүлэх ажил `ARCHIVE_TOKEN`-той идэвхтэй хэвээр. | `persist-credentials: false`; `dependabot.yml` нэмэх; `migrate-archive.yml`-г Disable/устгах. | **Galaa** | Нээлттэй |
| 4 | Бага | `.github/workflows/archive.yml:52,82,118,134` | `git pull --rebase -X theirs` — зөрчил гарвал ботын commit хүний засварыг чимээгүй дарна. | `-X theirs`-ийг хасаж, зөрчил гарвал job унах. | **Galaa** | Нээлттэй |
| 5 | Бага | `main` салбар (GitHub тохиргоо) | API-гаар баталгаажсан: branch protection байхгүй, ruleset 0 — хэн нэгэн (эсвэл алдаатай скрипт) `main`-ыг force-push хийж түүхийг устгаж болно. | Force-push ба салбар устгахыг хориглох ruleset (ботын энгийн push-д саадгүй). | **Galaa** | Нээлттэй (одоо API-гаар баталгаажсан) |
| 6 | Бага | GitHub тохиргоо: Dependabot alerts | Унтраалттай — Python/Actions хамаарлын мэдэгдэж буй цоорхойн мэдэгдэл ирэхгүй (одоо `requirements` бага тул эрсдэл бага). | Settings → Code security → Dependabot alerts (+ security updates) асаах. | **Galaa** | **Шинэ** (API-гаар анх харагдав) |
| 7 | Бага | `scripts/dashboard_template.html:4409` (HEAD; ажлын модонд `:4420`) → `index.html:5255`, `dashboard.html:5255` | Шилэн дансны гүйлгээний хүснэгтэд огноо `${t[0]}`-г `esc()`-гүйгээр `innerHTML`-д бичдэг (бусад багана зугтаагдсан). Эх өгөгдлийн огнооны талбарт HTML орж ирвэл скрипт ажиллана. | `${t[0]}` → `${esc(t[0])}` (1 үг). | **UX дизайнер** | Нээлттэй (мөчлөг 14-өөс, засагдаагүй) |
| 8 | Бага | `scripts/dashboard_template.html:3-4` (`<head>`) → 4 HTML | `Content-Security-Policy` ба `referrer` meta **0** хэвээр. | `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'">` + `<meta name="referrer" content="strict-origin-when-cross-origin">`; нэмсний дараа QA site_check-ээр бүх таб ажиллаж буйг шалгана. | **UX дизайнер** (+ QA шалгалт) | Нээлттэй (мөчлөг 10-аас) |

Тайлбар: мөчлөг 14-ийн бага олдвор 6 (`data/co/28.json`-ийн байгууллагын утас, `co_detail.py`-д `[утас]`) — файл өөрчлөгдөөгүй, **Өгөгдлийн инженер**т нээлттэй хэвээр; ач холбогдол багаас тоонд оруулаагүй (байгууллагын холбоо барих мэдээлэл).

Хязгаарлалт: клон shallow — эхний түүх шалгагдаагүй. Actions-ийн анхдагч `GITHUB_TOKEN` эрх, Pages тохиргоо, secret scanning alert-уудыг прокси хаасан (403).

### Мөчлөг 14-өөс хойш юу өөрчлөгдсөн
- **Засагдсан 1:** Secret scanning + Push protection асаалттай болсон (API-гаар баталгаажсан) — мөчлөг 14-ийн санал 2 хаагдав.
- **Шинэ 1:** Dependabot alerts унтраалттай (олдвор 6). Branch protection байхгүйг API-гаар баталгаажуулав (олдвор 5, өмнө нь таамаг).
- Шинэ нууц, РД, имэйл, гадны скрипт, `noopener`-гүй холбоос, XSS **гараагүй**; workflow өөрчлөгдөөгүй. `esc(t[0])`, CSP хоёулаа **засагдаагүй**.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Workflow, GitHub тохиргоо, нууц, репогийн нээлттэй байдалд хүрээгүй.

### Galaa-д санал (тийм/үгүй) — мөчлөг 16
1. **(Хамгийн чухал)** `data/opendata/250.json` (эцсийн өмчлөгчийн хувь хүний нэрс)-ийг нээлттэй репогоос хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоо үлдээх үү? (тийм / үгүй)
2. ~~Secret scanning + Push protection асаах уу?~~ — ✅ **Шийдэгдсэн** (асаалттай, 2026-12-26 API-гаар баталгаажсан).
3. `archive.yml`-ийн эрхийг job түвшинд хувааж, `-X theirs`-ийг хасаж, push хийдэггүй job-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
4. `.github/dependabot.yml` нэмж, `migrate-archive.yml`-г Disable/устгах уу? (тийм / үгүй)
5. `main` салбарт force-push ба устгалтыг хориглох ruleset (ботын push-д саадгүй) асаах уу? (тийм / үгүй)
6. **(Шинэ)** GitHub Settings → Code security-д **Dependabot alerts** (болон security updates)-ыг асаах уу? (нэг товч, үнэгүй) (тийм / үгүй)

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): **UX дизайнер** — олдвор 7 (`esc(t[0])`), олдвор 8 (CSP/referrer meta); **QA** — CSP нэмсний дараа бүх таб, `fetch('data/…')` ажиллаж буйг site_check-ээр шалгах; **Өгөгдлийн инженер** — `co_detail.py` `[утас]` (мөчлөг 14 олдвор 6).

---

## Мөчлөг 14 — 2026-12-25

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 12-ын аудит (`8525f3e`)-аас `75b0587` хүртэлх **13 commit** (мөчлөг 13 `4a9309f` + шатахуун, тендерийн газрын зураг, үнийн хүснэгт, архив, түүх+загварын автомат commit; 31 файл). Өөрчлөгдсөн скрипт: `scripts/analysis.py`, `scripts/budget_explorer.js`, `scripts/dashboard_template.html`, `scripts/site_check.py`, `scripts/weekly_fetch.py`, `scripts/fuel_company_fetch.py`; шинэ файл: `docs/research/2026-12-25-cycle13.md`. Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv`-г зөвхөн уншив. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, мөр, тоо.

### Дүн: өндөр 0 · дунд 1 · бага 6

### Шалгасан зүйл ба үр дүн
1. **Нууц түлхүүр** — git-д бүртгэлтэй 424 файл + `index.html`, `dashboard.html` (commit хийгдээгүй хувилбар) болон `git log -p --since=2026-12-20 --all`-ийн нэмэгдсэн мөрөнд `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен (`\d{8,10}:AA…`), `token/secret/password/api_key = "…"` хэв маяг — **0** (таарц нь зөвхөн энэ файлын өмнөх тайлбар). `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл 0. Хувийн URL (`localhost`, `127.0.0.1`, `192.168.*`, хаалттай `makro-archive`-ийн зам) HTML болон `data/*.json`-д **0**. Шинэ скриптийн мөрөнд `os.environ`/`requests`/`subprocess`/`eval()` нэмэгдээгүй (`site_check.py`-ийн `ar_eval`, `ar_tokens` нь тооны илэрхийлэл бодох өөрийн функц — `eval()` биш). → **Цэвэр.**
2. **Workflow (11 файл)** — `8525f3e`-оос хойш **0 өөрчлөлт**. Бүгд дээд түвшний `permissions:`-тэй (`telegram.yml:12-13` = `contents: read`, бусад `contents: write`, `archive.yml:13-15` нэмж `actions: write`). Бүх `uses:` 40 тэмдэгт SHA-аар бэхэлсэн (checkout `11d5960a…`, setup-python `a26af69b…`). `pull_request_target`/`pull_request` 0. `${{ github.event.* }}` `run:` мөрөнд **0** — гараар өгөх 3 оролт бүгд `env:`-ээр (`archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`), бусад нь зөвхөн `if:` нөхцөлд. Нууц зөвхөн `env:`-ээр, `echo`/`set -x` 0. `PUBLIC_SRC` ямар ч workflow-д тохируулагдаагүй.
3. **Хувийн мэдээлэл** — `index.html:1868-1869` ба `dashboard.html:1868-1869`: `const FILES = [];`, `const DOCS = "";` — **хоосон** (эх код, docs сайтад шингээгүй; `scripts/build_dashboard.py:153-155` зөвхөн `PUBLIC_SRC=1` үед оруулна). Иргэний РД (2 кирилл үсэг + 8 орон, огнооны хэлбэр, хил шүүсэн) data/ + 4 HTML-д **0**; имэйл **0**; шинэ commit-уудын нэмэгдсэн мөрөнд гар утасны хэлбэрийн 2 таарц — хоёулаа `analysis.json`-ийн тоон дүн (утас биш). Эцсийн өмчлөгчийн нэр HTML-д **0** (`opendata/250`-г HTML татдаггүй). Шатахууны шинэ өгөгдөлд (`fuel_market.json`, `fuel_stations.json`) зөвхөн түлшний төрөл, ШТС-ийн байгууллагын нэр — хувь хүн 0.
4. **Хуудасны аюулгүй байдал** — гадны `<script src>`, CDN, `<iframe>`, гадны `<link href>` **0**. `target="_blank"` холбоос 204 (index 64, dashboard 64, book 76, tender 0) — `rel="noopener"`-гүй **0**; `window.open(…, "_blank", "noopener")` зөв. Бодит `http://` холбоос 0. Хуулбар сайт (iltodmedee)-ын нэр/холбоос сайтад (4 HTML, data/) **0**. `fetch()` 10 эх (`data/co/*`, `officials.json`, `shilen_suppliers.json`, `companies_index.json`, `explorer/*`, `bx.json`, `macro.json`, `tax_rules.json` г.м.)-ийн гаралтыг `innerHTML`-д бичихдээ текстийг `esc()`/`E()`-ээр зугтаадаг; мөчлөг 13-ын шинэ 2 `innerHTML` (`budget_explorer.js:376` — `E()`-тэй; `dashboard_template.html:3521` — тогтмол өнгөний дээж) аюулгүй. Ганц үл хамаарал — доорх олдвор 7.
5. **Өмнөх дунд олдвор (`data/opendata/250.json`)** — **шийдэгдээгүй.** Файл хэвээр (636 КБ, сүүлд `5d47b49`, 2026-12-24), Pages-ээр URL-аар нээгдэнэ.

### Олдвор

| # | Түвшин | Файл:мөр | Эрсдэл (энгийн үгээр) | Засвар | Galaa-гийн зөвшөөрөл |
|---|---|---|---|---|---|
| 1 | **Дунд** | `data/opendata/250.json` (бүх файл, `rows`) | EITI эцсийн өмчлөгчийн жагсаалт — хэдэн зуун **хувь хүний нэр**, харьяалал, оршин суугаа улс бөөнөөрөө нээлттэй репод, `https://galaa3313.github.io/makro-nom/data/opendata/250.json`-оор хэн ч татаж авна (дүрэм 4). Сайт өөрөө харуулдаггүй ч хэн нэгэн бөөнөөр нь хуулж, профайл үүсгэж болно. | Файлыг хаалттай `makro-archive` руу шилжүүлж, нээлттэй репод зөвхөн нэгтгэсэн тоо (нийт тоо, улс тус бүрийн тоо) үлдээх; `opendata.yml`-ийн татагч 250-г нийтийн хавтсанд бичихгүй болгох. | **Тийм** (workflow + өгөгдлийг нийтээс хасах) |
| 2 | Бага | `.github/workflows/archive.yml:13-15` | `contents: write` + `actions: write` workflow түвшинд тул зөвхөн дараагийн ээлжийг эхлүүлдэг job-д ч бичих эрх байна — тэр job эвдэрвэл илүү их зүйл хийж чадна. | Эрхийг job түвшинд хуваах (`next-*` → `actions: write`, бусад → `contents: write`). | **Тийм** (workflow) |
| 3 | Бага | бүх workflow, жишээ `telegram.yml:18`, `archive.yml:143,156` | `actions/checkout` анхдагчаар токеноо `.git/config`-д үлдээдэг (`persist-credentials` 0/11 файлд `false`); push хийдэггүй job-д шаардлагагүй. Мөн `.github/dependabot.yml` байхгүй — SHA-аар бэхэлсэн action-ын аюулгүй байдлын шинэчлэлт ирэхгүй; `migrate-archive.yml:11-24` нэг удаагийн ажил `contents: write` + `ARCHIVE_TOKEN`-той хэвээр. | Push хийдэггүй job-д `persist-credentials: false`; `dependabot.yml` (`github-actions`, 7 хоног тутам) нэмэх; шилжүүлэлт дууссан бол `migrate-archive.yml`-г Disable/устгах. | **Тийм** (workflow) |
| 4 | Бага | `.github/workflows/archive.yml:52,82,118,134` | `git pull --rebase -X theirs` — зөрчил гарвал ботын commit хүний хийсэн засварыг чимээгүй дарна (зөвхөн `data/archive/*` засдаг тул магадлал бага). | `-X theirs`-ийг хасаж, зөрчил гарвал job-ийг унагаах. | **Тийм** (workflow) |
| 5 | Бага | `index.html`, `dashboard.html`, `tender.html`, `book.html` (`<head>`) | `Content-Security-Policy` ба `referrer` meta байхгүй. Одоо гадны скрипт 0 тул эрсдэл бага, гэхдээ ирээдүйд санамсаргүй нэмэгдсэн гадны скрипт эсвэл XSS-ийг хязгаарлах хамгаалалт алга. | UX дизайнер `scripts/dashboard_template.html`-ийн `<head>`-д `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'">` (нэмэхээс өмнө site_check-ээр бүх таб ажиллаж буйг шалгана) ба `<meta name="referrer" content="strict-origin-when-cross-origin">` нэмэх. | Үгүй (сайтын файл — UX-д даалгавар) |
| 6 | Бага | `data/co/28.json` (`rows[*]` гүйлгээний утга, 1 мөр) + `data/co/*.json` | Гүйлгээний чөлөөт текстэд байгууллагын холбоо барих утас 1 бичигдсэн; бусад `[89]…` 8 оронтой тоо ихэнх нь дүн/гэрээний дугаар. Файл энэ мөчлөгт өөрчлөгдөөгүй. | Өгөгдлийн инженер `scripts/co_detail.py`-д утасны дугаарыг `[утас]` болгох (нэр нуухгүй гэсэн шийдвэрт хамаарахгүй). | Үгүй (скрипт — Өгөгдлийн инженерт) |
| 7 | Бага (шинэ) | `index.html:5195`, `dashboard.html` (ижил мөр), эх нь `scripts/dashboard_template.html:4349` | Шилэн дансны гүйлгээний хүснэгтэд огноо `${t[0]}`-г `esc()`-гүйгээр `innerHTML`-д бичдэг; бусад 3 багана зугтаагдсан. Өгөгдөл өөрсдийн скриптээр (`co_detail.py`) үүсдэг тул бодит эрсдэл бага, гэхдээ эх сурвалжийн огнооны талбарт HTML орж ирвэл хуудсанд скрипт ажиллах (XSS) цоорхой болно. | UX дизайнер `${t[0]}` → `${esc(t[0])}` болгох (1 үг). | Үгүй (сайтын файл — UX-д даалгавар) |

Мэдээлэл (олдвор биш): албан бус эх сурвалжийн дурдагдал `index.html`-д `wikipedia.org` 19, `akipress` 2, `gogo.mn` 2 г.м. — мөчлөг 12-оос **өөрчлөгдөөгүй** (дүрэм 3, мөчлөг 12 санал 9 хариугүй). Хуулбар сайтын нэр зөвхөн репогийн `docs/agent_kb.md:48`, `docs/backlog.md:80`, `docs/research/gap.md:3`-т (сайтад биш).

Хязгаарлалт: клон shallow — эхний түүх шалгагдаагүй. GitHub-ийн тохиргоо (branch protection, secret scanning, Actions-ийн анхдагч эрх) энэ сешнээс харагдахгүй.

### Мөчлөг 12-оос хойш юу өөрчлөгдсөн
- Шинэ нууц, РД, имэйл, гадны скрипт, `http://`, `noopener`-гүй холбоос, хуулбар сайтын холбоос **гараагүй**; workflow өөрчлөгдөөгүй; `FILES`/`DOCS` хоосон хэвээр.
- Шинэ олдвор 1 (олдвор 7 — зугтаагаагүй огноо). Засагдсан олдвор 0 — дунд олдвор (`250.json`) хэвээр.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`).

### Galaa-д санал (тийм/үгүй) — мөчлөг 14
1. **(Хамгийн чухал)** `data/opendata/250.json` (эцсийн өмчлөгчийн хувь хүний нэрс)-ийг нээлттэй репогоос хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоо үлдээх үү? (тийм / үгүй)
2. GitHub Settings → Code security-д **Secret scanning + Push protection** асаах уу? (тийм / үгүй)
3. `archive.yml`-ийн эрхийг job түвшинд хувааж, `-X theirs`-ийг хасаж, push хийдэггүй job-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
4. `.github/dependabot.yml` нэмж, `migrate-archive.yml`-г Disable/устгах уу? (тийм / үгүй)
5. `main` салбарт branch protection (force-push, устгалт хориглох; ботын push-д саадгүй) асаах уу? (тийм / үгүй)

Зөвшөөрөл шаардахгүй даалгавар (Удирдагчаар дамжуулна): UX дизайнер — олдвор 5 (CSP/referrer meta), олдвор 7 (`esc(t[0])`); Өгөгдлийн инженер — олдвор 6 (`[утас]`).

---

## Шалгасан зүйлс

1. **Нууц түлхүүр алдагдсан эсэх** — ажлын мод болон git түүхийг (`git grep`, `git log --all -p -G`) `ghp_`, `github_pat_`, `sk-`, `AKIA`, Telegram бот токен (`\d{8,10}:[A-Za-z0-9_-]{35}`), хувийн түлхүүр, `token/secret/password/api_key = "..."` хэв маягаар хайв: scripts/, data/, .github/, docs/, index.html, dashboard.html, book.html, tender.html.
   - Үр дүн: **илэрсэнгүй**. Бүх токен `${{ secrets.* }}` / `github.token`-оор орчны хувьсагчаар орж ирнэ. `data/telegram.json`-д зөвхөн хоосон `invite` бий.
   - Хязгаарлалт: клон нь shallow (сүүлийн 50 commit) тул түүнээс өмнөх түүхийг шалгаж чадаагүй.
2. **Workflow (11 файл)** — `permissions`, action-уудыг SHA-аар бэхэлсэн эсэх, `${{ github.event... }}`-ийг `run:`-д шууд оруулсан эсэх, `pull_request_target`, нууцыг хэвлэсэн эсэх.
   - Бүх 11 файлд дээд түвшний `permissions:` бий (telegram.yml = `contents: read`, бусад `contents: write`; archive.yml нэмж `actions: write`).
   - Бүх `uses:` 40 тэмдэгт SHA-аар бэхлэгдсэн (checkout `11d5960a…`, setup-python `a26af69b…`). SHA нь албан тагтай таарч буйг энэ сешнээс GitHub API-гаар шалгаж чадаагүй (репод хандах эрхгүй).
   - `pull_request_target` байхгүй. Гараар өгөх оролт (`max_tables`, `force_report`, `delete_public`) бүгд `env:`-ээр дамждаг; `run:`-д шууд орж буй нь зөвхөн тогтмол `matrix.shard` (аюулгүй).
   - Нууцыг `echo` хийсэн мөр алга.
   → Өмнөх мөчлөгийн «SHA бэхлэлт, хамгийн бага эрх» гэсэн мэдэгдэл **үнэн** (доорх Бага олдвороос бусад).
3. **Хувь хүний мэдээлэл (data/)** — git-д бүртгэлтэй 329 файлд иргэний РД (2 үсэг + 8 орон, огнооны хэлбэрээр шүүв), «Б.Нэр» хэлбэрийн нэр, имэйл, утас, «ястан/үндэс угсаа» баганыг хайв.
   - Имэйл: 0. Утасны дугаар: 0. Ястны багана: 0 (opendata 250-аас өмнө хассан хэвээр).
4. **robots.txt / ai.txt** — байхгүй байсан (backlog).

## Олдвор

| # | Түвшин | Файл | Юу |
|---|---|---|---|
| 1 | **Өндөр** | `data/co/*.json` (46 файл) | Шилэн дансны гүйлгээний «утга» талбарт **иргэдийн РД 96 удаа**, «Б.Нэр» хэлбэрийн хувь хүний нэр ~2 070 удаа (зарим нь албан тушаалтан байж болно) орсон байна (жишээ нь дэнчин буцаалт, хувь хүнд шилжүүлсэн төлбөр). `scripts/co_detail.py`-ийн тайлбар «иргэний нэр, регистрийг огт гаргахгүй» гэдэг ч зөвхөн хүлээн авагчийн регистрийг шүүж, чөлөөт текстийг шүүгээгүй. Сайт эдгээрийг `fetch('data/co/..')`-ээр олон нийтэд үзүүлдэг. Түүхэнд: commit `439690f`-ээс хойш. |
| 2 | Дунд | `data/opendata/250.json` | EITI-ийн эцсийн өмчлөгчийн жагсаалт: 682 мөр, 461 өвөрмөц хувь хүний нэр + иргэний харьяалал, оршин суугаа улс, «улс төрд нөлөө бүхий» тэмдэг. Албан CC0 эх сурвалж, гэрийн хаяг/утас/РД байхгүй, сайтын HTML-д шууд гараагүй — гэхдээ нээлттэй репод бөөнөөр хадгалагдаж буй. |
| 3 | Бага | `data/officials.json` | УИХ-ын гишүүдийн ХАСХОМ мэдүүлэг — төрийн албаны нийтийн мэдээлэл, хаяг/утас/гэр бүлийн гишүүдийн нэр алга (`income_family` нь нийлбэр дүн). Гэхдээ `lenders` талбарт ~83 удаа «Б.Нэр» хэлбэрийн **хувь хүн зээлдүүлэгчийн нэр** (гуравдагч этгээд) бий. |
| 4 | Бага | `data/opendata/226.json` | УИХ-ын ирц: 9 324 мөр гишүүдийн нэр — төрийн албан тушаалтан, алдагдал биш. CC BY-NC-ND. |
| 5 | Бага | `scripts/alerts.py`, `scripts/fetch_all.py` | Telegram алдааг `print(e)`-ээр хэвлэдэг байсан; `requests`-ийн холболтын алдааны текстэд `.../bot<ТОКЕН>/sendMessage` URL орж болзошгүй. GitHub лог дээр нууцыг `***`-ээр далдалдаг ч найдах ёсгүй. → **Засав.** |
| 6 | Бага | `.github/workflows/archive.yml` | `actions: write`, `contents: write` нь workflow түвшинд тул `next-nso`/`next-shilen` (зөвхөн `gh workflow run` хийдэг) болон бусад бүх job-д хамаарна. Job түвшинд хуваах боломжтой. |
| 7 | Бага | бүх workflow | `actions/checkout` нь `persist-credentials` анхдагчаар `true` — гаднаас татсан өгөгдөл боловсруулах үед `.git/config`-д токен үлдэнэ. Push хийдэггүй job-д (`telegram.yml`, `next-*`, `status` бус) `persist-credentials: false` болгож болно. |
| 8 | Бага | `robots.txt` | GitHub Pages-ийн *төслийн* сайт (`/makro-nom/`) дээр роботууд `robots.txt`-г зөвхөн домэйны үндсээс уншина; энэ файл одоохондоо зөвхөн тэмдэглэл чанартай. |

Бусад агентын засаж буй файлууд (`scripts/analysis.py`, `scripts/policy_rate_fetch.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`) — нууц, хувийн мэдээлэлтэй холбоотой асуудал илэрсэнгүй; хөндөөгүй.

## Засварласан

- `scripts/co_detail.py` — гүйлгээний утгаас иргэний РД-г `[РД]`, «Б.Нэр»-ийг `Б.***` болгож нууна (дараагийн үүсгэлтээс). Одоо байгаа `data/co/*.json` **хэвээр** (өгөгдөл устгаагүй; хаалттай архиваас дахин үүсгэх шаардлагатай — санал 1).
- `scripts/alerts.py`, `scripts/fetch_all.py` — Telegram алдаанд зөвхөн алдааны төрлийг хэвлэнэ (токен лог руу орохгүй).
- `robots.txt` (шинэ) — бүх роботод бүх хуудсыг зөвшөөрнө.
- `ai.txt` (шинэ) — агуулга ашиглах нөхцөл: албан эх сурвалж, эх сурвалж заах шаардлага, opendata 168/193/226 = CC BY-NC-ND, код/дизайн LICENSE-ийн дагуу, хувь хүний мэдээлэл цуглуулахыг хориглоно.

## Galaa-д санал

1. `data/co/*.json`-г засварласан `co_detail.py`-аар хаалттай архиваас **дахин үүсгэж**, иргэдийн РД/нэрийг сайтаас хасах уу? (тийм / үгүй)
2. Үүнтэй хамт иргэдийн РД орсон хуучин хувилбарыг git түүхээс (`439690f`-ээс хойш) `git filter-repo`-гоор цэвэрлэж force-push хийх үү? Түүх дахин бичигдэнэ, клонуудад нөлөөлнө. (тийм / үгүй)
3. `data/opendata/250.json` (эцсийн өмчлөгчийн 461 хувь хүний нэр)-ийг нээлттэй репогоос хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоог үлдээх үү? (тийм / үгүй)
4. `data/officials.json`-ийн `lenders` талбар дахь хувь хүн зээлдүүлэгчийн нэрийг «хувь хүн» гэж нууж, байгууллагын нэрийг л үлдээх үү? (тийм / үгүй)
5. `archive.yml`-д `permissions`-ийг job түвшинд хувааж (`next-*` → зөвхөн `actions: write`, бусад → зөвхөн `contents: write`) болгох уу? (тийм / үгүй)
6. Push хийдэггүй job-уудад (`telegram.yml`, `archive.yml`-ийн `next-*`) `actions/checkout`-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
7. Dependabot-ийн `github-actions` шинэчлэлтийг (`.github/dependabot.yml`) асааж, SHA-аар бэхэлсэн action-уудыг автоматаар шинэчлэх PR авах уу? (тийм / үгүй)
8. GitHub → Settings → Code security: **Secret scanning + Push protection**-ийг асаах уу? (нээлттэй репод үнэгүй) (тийм / үгүй)
9. `robots.txt`/`ai.txt` бодитоор хүчинтэй болохын тулд `galaa3313.github.io` (хэрэглэгчийн Pages репо) эсвэл өөрийн домэйны үндэст `robots.txt` байрлуулах уу? (тийм / үгүй)
10. «Ашиглалтын нөхцөл» HTML хуудсыг (ai.txt-ийн агуулгаар) UX дизайнер нэмж, хөл хэсгээс холбох уу? (тийм / үгүй)
11. `ai.txt`-д «AI загвар сургахад бөөнөөр ашиглахыг хориглоно» гэсэн заалтыг хэвээр үлдээх үү? (LICENSE-тэй нийцүүлж бичсэн) (тийм / үгүй)

---

## 2026-12-24 (мөчлөг 4)

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: ажлын мод (393 файл, бусад агентын засаж буй `data/events.json`, `data/tax_rules.json`, `scripts/analysis.py`, `scripts/dashboard_template.html`-ийг зөвхөн уншив) + `1c0bc91`-ээс хойших git түүх. Хувь хүний утгыг энд хуулаагүй — зөвхөн тоо, файлын зам.

### 1. Нууц түлхүүр
- `ghp_`, `github_pat_`, `AKIA`, `sk-`, `xox[bp]-`, хувийн түлхүүр (`BEGIN … PRIVATE`), Telegram бот токен хэв маяг, `token/secret/password/api_key = "…"` — ажлын мод ба 2026-12-23-аас хойших `git log -p`-д **илэрсэнгүй**. `.env` файл байхгүй.
- Орчны нууцыг `print` хийсэн мөр алга; `alerts.py`/`fetch_all.py`-ийн Telegram алдаа зөвхөн төрлөө хэвлэсэн хэвээр (мөчлөг 2-ын засвар хадгалагдсан).
- Шинэ/өөрчлөгдсөн скриптүүд (`subsidy_fetch.py`, `fuel_company_fetch.py`, `policy_rate_fetch.py`, `site_check.py`) — нууц уншдаггүй, хэвлэдэггүй.

### 2. Workflow
- `.github/workflows/*` **`1c0bc91`-ээс хойш өөрчлөгдөөгүй.** 11 файл бүгд дээд түвшний `permissions:`-тэй, бүх `uses:` 40 тэмдэгт SHA-аар бэхэлсэн, `pull_request_target` байхгүй, гараар өгөх оролт `env:`-ээр дамждаг, нууцыг `echo` хийхгүй.
- `ARCHIVE_TOKEN` зөвхөн `archive.yml` ба `migrate-archive.yml`-д `GH_TOKEN`-оор орж, `galaa3313/makro-archive` (хаалттай) руу л ашиглагдана.
- `telegram.yml` «find» горим чатын нэр/ID-г нууцалж (эхний 2 тэмдэгт, сүүлийн 4 орон) хэвлэдэг — зүгээр.
- Хуваарь (cron): archive 3 цаг тутам + цаг тутам (Шилэн данс) + сар бүр; бусад өдөр/7 хоног тутам. Хэт олон биш.

### 3. Хувь хүний мэдээлэл (data/, index.html, dashboard.html, tender.html, book.html)

| # | Түвшин | Файл | Юу | Өмнөхтэй харьцуулахад |
|---|---|---|---|---|
| 1 | **Дунд** | `data/co/34.json` | Шилэн дансны гүйлгээний утгад **иргэний РД 1 удаа + хувь хүний бүтэн нэр (овог нэр)** нууцлагдалгүй үлдсэн. Шалтгаан: `scripts/co_detail.py`-ийн `PRD` regex төгсгөлдөө `\b` ашигладаг; РД-ийн дараа зайгүй кирилл үсэг залгаж бичигдсэн бол (`…12345678ШУТИС…` маягаар) Python-д цифр–үсгийн хооронд `\b` үүсэхгүй тул таарахгүй. Мөн «Овог Нэр» (цэггүй) хэлбэрийг `PNM` барьдаггүй. | Сайжирсан: РД 96 → **1**, «Б.Нэр» ~2 070 → 29 (мөчлөг 2-ын санал 1 хэрэгжсэн). |
| 2 | Бага (шалгах) | `data/co/*.json` | Гүйлгээний утга нь зөвхөн 10–16 оронтой тоо байх мөр **51** (жишээ нь `co/61, 63, 66, 74, 88`). Нэхэмжлэх/гэрээний дугаар байж болох ч **дансны дугаар** байх магадлалтай — хувь хүний данс бол нууцлах хэрэгтэй. | Шинэ ажиглалт. |
| 3 | Дунд | `data/opendata/250.json` | EITI эцсийн өмчлөгч — 461 хувь хүний нэр, харьяалал, «улс төрд нөлөө бүхий» тэмдэг. HTML-ээс шууд татагддаггүй, гэхдээ Pages-ээр URL-аар нээгдэнэ. | **Өөрчлөгдөөгүй** (санал 3 хариугүй). |
| 4 | Бага | `data/officials.json` | `lenders` талбарт «Б.Нэр» хэлбэрийн хувь хүн зээлдүүлэгч **58** мөр (`short` талбарын 126 нь гишүүдийн өөрсдийн нэр — нийтийн). `index.html`/`dashboard.html` `lenders`-ийг харуулдаг. | **Өөрчлөгдөөгүй** (санал 4 хариугүй). |
| 5 | Мэдээлэл | `data/subsidy_recipients.json` (шинэ, `1f41ceb`) | Хүлээн авагч 7 оронтой хуулийн этгээдийн регистртэй л нэрээр гарна; бусдыг «Бусад/багц гүйлгээ (регистргүй)» болгоно. Иргэний РД 0, «Б.Нэр» 0. Дансны дугаар зөвхөн давхардал шүүх түлхүүрт хэрэглэгдэж, гаралтад орохгүй. | Шинэ файл — **зөв хийгдсэн**. |
| 6 | Мэдээлэл | `data/tenders_latest.json`, `index.html`, `dashboard.html` | «2 үсэг + 8 орон»-той төстэй 15 мөр олдсон ч бүгд **тендерийн код**ын хэсэг (урт кодын дунд) — иргэний РД биш. Хатуу хил (`(?<!үсэг)…(?!\d)`)-ээр шүүхэд 0. | Худал дохио. |
| 7 | Мэдээлэл | бүх HTML, data/ | Хувь хүний имэйл 0, гэрийн хаяг 0. Утасны дугаарын regex-ийн таарц нь дүн/кодын тоо (найдвартай илрүүлэлт биш, гараар түүвэрлэхэд утас олдоогүй). | Өөрчлөгдөөгүй. |
| 8 | Бага | `.github/workflows/archive.yml` | Workflow түвшний `actions: write` + `contents: write` бүх job-д. | **Өөрчлөгдөөгүй** (санал 5). |
| 9 | Бага | бүх workflow | `actions/checkout` `persist-credentials` анхдагч `true`. | **Өөрчлөгдөөгүй** (санал 6). |
| 10 | Бага | `.github/workflows/migrate-archive.yml` | Нэг удаагийн шилжүүлэх ажил `contents: write` + `ARCHIVE_TOKEN`-той, `delete_public=yes` үед нээлттэй репогийн release устгана. Шилжүүлэлт дууссан бол файл хэрэггүй болсон. | Шинэ ажиглалт. |
| 11 | Бага | `.github/dependabot.yml` | Байхгүй хэвээр. | **Өөрчлөгдөөгүй** (санал 7). |

Хажуугийн ажиглалт (аюулгүй байдал биш): `data/tenders_latest.json`-д `"date": "1905-07-17"` гэсэн огноо бий — Excel серийн огноо буруу хөрвүүлэгдсэн бололтой (Өгөгдлийн инженерт).

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Олдвор 1-ийн засвар `scripts/co_detail.py` (Өгөгдлийн инженерийн файл) дээр хийгдэх ёстой — доорх санал 1.

### Galaa-д санал (мөчлөг 4)
Өмнөх 2–11 саналд хариу ирээгүй тул хүчинтэй хэвээр (1 нь хэрэгжсэн).

1. **(Файлын засвар, Өгөгдлийн инженерт)** `scripts/co_detail.py`-ийн `PRD`-ийн төгсгөлийн `\b`-г `(?!\d)` болгож, `data/co/*.json`-г дахин үүсгэх үү? (үлдсэн 1 РД-г хасна) (тийм / үгүй)
2. **(Файлын засвар, Өгөгдлийн инженерт)** `co_detail.py`-д гүйлгээний утга зөвхөн 10–16 оронтой тоо байвал `[дугаар]` болгож нуух уу? (51 мөр, дансны дугаар байж болзошгүй) (тийм / үгүй)
3. `data/co/*.json`-ийн гүйлгээний утгыг (чөлөөт текст) сайтад огт гаргахгүй, зөвхөн ангилал/дүнг үлдээх үү? (иргэний бүтэн нэрийг regex-ээр бүрэн барих боломжгүй тул хамгийн найдвартай) (тийм / үгүй)
4. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г устгах (эсвэл GitHub-д Disable workflow) уу? (тийм / үгүй)
5. Мөчлөг 2-ын санал 2 (РД орсон түүхийг `git filter-repo`-гоор цэвэрлэх) — одоо РД 96→1 болсон ч түүхэнд 96 хэвээр. Цэвэрлэх үү? (тийм / үгүй)
6. Мөчлөг 2-ын санал 3, 4, 5, 6, 7, 8 (250.json шилжүүлэх; `lenders` нуух; archive.yml job түвшний эрх; `persist-credentials: false`; Dependabot; Secret scanning + Push protection) — тус бүр (тийм / үгүй).

---

## 2026-12-24 — мөчлөг 6

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: `be01ba7` (мөчлөг 4-ийн аудит)-аас `8a62b56` хүртэлх 7 commit (мөчлөг 5 `fc35b72` + 3 «Шилэн данс архив» + архив/дашбоард/opendata автомат commit) ба ажлын мод (commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `scripts/site_check.py`, `scripts/dashboard_template.html`-ийг зөвхөн уншив). Хувь хүний утгыг энд хуулаагүй — зөвхөн тоо, файлын зам.

### 1. Нууц түлхүүр — илэрсэнгүй
- `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `Bearer …`, `BEGIN … PRIVATE`, Telegram бот токен (`\d{8,10}:AA…`), `token/secret/password/api_key = "…"` — ажлын мод (commit хийгдээгүй өөрчлөлт орно) болон `git log -p -50 --all`-д **0** (цорын ганц таарц нь энэ файлын өөрийн тайлбар).
- Шинэ/өөрчлөгдсөн скрипт (`tender_fetch.py` — `iso_date()` нэмэгдсэн, `build_dashboard.py` — `TAXRULES` шингээлт, `officials_fetch.py`, `shilen_*.py` — зөвхөн тайлбар) нууц уншдаггүй, хэвлэдэггүй. `build_dashboard.py` шинэ JSON-ыг `</` → `<\/` болгож шингээдэг (script-ийн дотор HTML хаалт гаргахгүй) — зөв.

### 2. Workflow — өөрчлөгдөөгүй
- `.github/workflows/*` `be01ba7`-оос хойш **0 commit**. 11 файл бүгд дээд түвшний `permissions:`-тэй, бүх `uses:` 40 тэмдэгт SHA-аар бэхэлсэн, `pull_request_target` байхгүй, `github.event.inputs.*` 3 газар бүгд `env:`-ээр дамждаг (`archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`), нууцыг `echo`/`set -x` хийхгүй.
- Мөчлөг 4-ийн Бага олдвор 8–11 (archive.yml workflow түвшний эрх, `persist-credentials`, `migrate-archive.yml`, Dependabot) **хэвээр** — хариу ирээгүй.

### 3. Хувь хүний мэдээлэл (data/, index.html, dashboard.html, tender.html, book.html)
Шалгах арга: git-д бүртгэлтэй `data/**` + 4 HTML; иргэний РД = 2 кирилл үсэг + 8 орон, өмнө/хойно үсэг-цифр залгаагүй, огнооны хэлбэрт таарсан; имэйл; `[89]\d{7}` утас; «Б.Нэр»; «Овог Нэр /[РД]/».

| # | Түвшин | Файл | Юу | Өмнөхтэй харьцуулахад |
|---|---|---|---|---|
| 1 | **Дунд** | `data/co/29.json` | Нэг гүйлгээний утгад **хувь хүний бүтэн нэр (овог нэр) + гар утасны дугаар (8 орон)** нууцлагдалгүй, РД нь `[РД]` болсон. `co_detail.py` цэггүй «Овог Нэр»-ийг болон утасны дугаарыг барьдаггүй. | Шинэ ажиглалт (файл мөчлөг 2-оос хойш өөрчлөгдөөгүй, өмнө нь алдсан). |
| 2 | Бага | `data/co/34.json`, `data/co/87.json` | `[РД]`-ийн өмнө хувь хүний бүтэн нэр (цэггүй) — нийт 3 мөр (29/34/87). Иргэний РД өөрөө **0** (мөчлөг 4-ийн 1 РД бүрэн нуугдсан). | 34 — хэвээр; 87 — шинэ ажиглалт. |
| 3 | Бага | `data/co/01.json` | Нэг 8 оронтой `8…` тоо гүйлгээний утгад 16 удаа давтагдана — утас эсвэл гэрээний/дансны дугаар байж болно (тодорхойгүй). | Шинэ ажиглалт. |
| 4 | Бага (шалгах) | `data/co/*.json` | Утга нь зөвхөн 10–16 оронтой тоо — **51** мөр (дансны дугаар байж болзошгүй). | **Өөрчлөгдөөгүй** (мөчлөг 4 санал 2). |
| 5 | Бага | `data/tenders_latest.json` → `index.html`, `dashboard.html` | 389 шалгарсан оролцогчийн **5** нь «Б.Нэр» хэлбэрийн хувь хүн (хувиараа бизнес эрхлэгч байж болно); `/*TLATEST*/`-ээр HTML-д шингэж харагдана. Шилэн дансны нийтийн мэдээлэл, РД/хаяг/утас байхгүй. | Тоо өөрчлөгдөөгүй (5/389), өмнө тайлагнаагүй. |
| 6 | Мэдээлэл | `data/co/*`, `data/archive/shilen_state*.json`, `data/companies_index.json`, `data/shilen_suppliers.json` | «Б.Нэр»-ийн бусад бүх таарц нь **байгууллагын нэр** («…-ийн нэрэмжит сургууль/номын сан», «… сан») — хувь хүн биш. | Худал дохио. |
| 7 | Мэдээлэл | `data/archive/shilen_bulk_{0,1,2}.json`, `status.html` (шинэ архивын commit 3+1) | Зөвхөн zip файлын нэр, мөрийн тоо (0), огноо нэмэгдсэн — хувийн мэдээлэл, токен, хаалттай репогийн URL-ын нууц хэсэг алга. | Цэвэр. |
| 8 | Мэдээлэл | бүх data/ + HTML | Иргэний РД **0**, имэйл **0**. `dashboard.html`/`officials.json`/`opendata/249.json`-ийн утасны таарц нь дүн («96500000ш»), лицензийн дугаар — утас биш. | Сайжирсан (РД 1 → 0). |
| 9 | Дунд | `data/opendata/250.json` | EITI эцсийн өмчлөгч — хувь хүний нэр бөөнөөр. | **Өөрчлөгдөөгүй** (мөчлөг 2 санал 3). |
| 10 | Бага | `data/officials.json` | `lenders` дахь хувь хүн зээлдүүлэгч. | **Өөрчлөгдөөгүй** (мөчлөг 2 санал 4). |

### 4. iltodmedee (хуулбар сайт) дурдагдах
- Мөчлөг 5-д `scripts/officials_fetch.py`, `shilen_suppliers.py`, `shilen_top.py`, `tender_fetch.py`-ийн тайлбараас `iltodmedee`/«ИЛ ТОД МЭДЭЭ» хасагдсан — **зөв**.
- Бүтээгдсэн `index.html`, `dashboard.html`, `tender.html`, `book.html` болон `data/`-д холбоос/нэр **0** (`data/co/73.json`, `89.json`-ийн «ил тод мэдээлэл» гэсэн ердийн үг — худал дохио).
- Бага: `docs/research/gap.md:3` (локал замаар репогийн нэр) ба `docs/backlog.md:73` (шалгагчийн «iltodmedee=FAIL» гэсэн тэмдэглэл) нээлттэй репод нэрийг дурдсан хэвээр. Сайтад гарахгүй ч репогоор харагдана. Git түүхэд (`fc35b72`-оос өмнөх скриптүүд) мөн үлдсэн — хор хөнөөлгүй, цэвэрлэх шаардлагагүй.

### 5. Хажуугийн ажиглалт
- `scripts/dashboard_template.html` (UX-ийн commit хийгдээгүй өөрчлөлт): `href="${esc(F.src_url || …)}"` — `esc()` HTML-ийг зугтаадаг ч `javascript:` схемийг хориглодоггүй. Өгөгдөл өөрийн скриптээс ирдэг тул эрсдэл бага; `https://`-ээр эхэлсэн эсэхийг шалгах нь илүү найдвартай (UX дизайнерт).
- Мөчлөг 4-ийн «1905-07-17» огнооны ажиглалтыг `tender_fetch.py`-ийн `iso_date()` шийдсэн.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). Скриптэд хатуу бичсэн/хэвлэсэн нууц олдоогүй.

### Galaa-д санал (мөчлөг 6)
Мөчлөг 2, 4-ийн хариугүй саналууд хүчинтэй хэвээр.

1. **(Өгөгдлийн инженерт)** `co_detail.py`-д 8 оронтой `[89]…` утасны дугаарыг `[утас]`, `[РД]`-ийн өмнөх «Овог Нэр»-ийг `***` болгож нууж, `data/co/*.json`-г дахин үүсгэх үү? (29/34/87 — 3 мөр) (тийм / үгүй)
2. Мөчлөг 4-ийн санал 3 — `data/co/*.json`-ийн чөлөөт текст «утга»-г сайтад огт гаргахгүй, зөвхөн ангилал/дүн үлдээх үү? (дээрх 1–4-р олдворыг бүгдийг нь найдвартай шийднэ) (тийм / үгүй)
3. **(Өгөгдлийн инженерт)** Тендерийн шалгарсан оролцогч хувь хүн («Б.Нэр» хэлбэр, 5 мөр) бол сайтад «Хувь хүн» гэж харуулах уу? (тийм / үгүй)
4. **(Судлаачид)** `docs/research/gap.md`, `docs/backlog.md`-аас хуулбар сайтын нэрийг «хуулбар сайт» гэж ерөнхийлж солих уу? (тийм / үгүй)

## Galaa-гийн шийдвэр (2026-12-24)
- data/co ба тендерийн «Овог Нэр»-ийг **нуухгүй**. Энэ саналыг дахин гаргахгүй. Иргэний РД-ийг нуух хэвээр.
- macro-data.yml-д policy_rate_fetch.py алхмыг нэмэхийг зөвшөөрөв (эрх өөрчлөөгүй).

---

## Аудит — мөчлөг 8 (2026-12-24)

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: `8c3fde6` (мөчлөг 6)-аас `29a4a84` хүртэлх **49 commit** (64 файл; шинэ: `data/gov_creditors.json`, `data/debt_history.json`, `data/policy_rate.json`, `data/bx.json`, `scripts/budget_explorer.js`, `scripts/bx_build.py`, `fonts/`, `docs/review*.md`, `docs/agent_kb.md`) + ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv` (зөвхөн уншив). Хувь хүний утгыг энд хуулаагүй.

### Дүн: өндөр 0 · дунд 1 · бага 6

| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| 1 | Мэдээлэл | бүх мод + `git log -p -50 --all` | `ghp_`, `github_pat_`, `AKIA`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен, `token=`, `apikey`, `api_key/password = "…"` — **0** (таарц нь зөвхөн энэ файлын тайлбар). `.env`/`.pem`/`*.key` файл 0. | Цэвэр |
| 2 | Мэдээлэл | `data/gov_creditors.json`, `data/debt_history.json`, `data/bonds.json` (ЗГ-ын гадаад өр бонд/зээлдүүлэгчээр) | Зээлдүүлэгч 19 — бүгд **байгууллага/улс** (АХБ, ДБ, AIIB, EBRD, Хятад, Япон…). Бондын эзэмшигч/хөрөнгө оруулагчийн нэр 0. «Б.Нэр» 13 нь Ерөнхий сайд, Сангийн сайд — албан тушаалтан. Эх сурвалж `mof.gov.mn`. | Цэвэр |
| 3 | Мэдээлэл | бүх `data/**`, `index.html`, `dashboard.html`, `tender.html`, `book.html` | Иргэний РД (2 үсэг + 8 орон, огнооны хэлбэр) **0**, имэйл **0**, «утас/холбоо барих»-ын хажуудах утасны дугаар **0**. «байр/тоот» үгс нь тендерийн нэр, ШТС/байгууллагын хаяг — гэрийн хаяг биш. | Хэвээр цэвэр |
| 4 | **Дунд** | `data/opendata/250.json` | EITI эцсийн өмчлөгч — хувь хүний нэр бөөнөөр (≈461), Pages-ээр URL-аар нээгдэнэ. | **Нээлттэй** (мөчлөг 2 санал 3) |
| 5 | Бага | `data/bonds.json` → `index.html`, `dashboard.html` | Албан бус эх сурвалжийн холбоос нэмэгдэв (дүрэм 3): `en.wikipedia.org` 0→18, `ikon.mn`, `news.mn`, `akipress` тус 0→2, `gogo.mn`, `brecorder` 0→1; өмнөөс `cbonds.ru`, `tradingview`, `tipranks`, хуулийн фирмийн сайт. Хуулбар (mirror) сайт биш, аюулгүй байдлын эрсдэл бага — гэхдээ албан эх сурвалж байх ёстой газар. | Шинэ (Судлаач/Өгөгдлийн инженерт) |
| 6 | Бага | `index.html`, `dashboard.html` | `http://` 22 таарц — бүгд XML namespace (`w3.org/2000/svg`, `schemas.openxmlformats.org`, Excel экспорт) — холбоос биш. Бодит `http://` холбоос **0**. | Худал дохио |
| 7 | Бага | `docs/agent_kb.md:48` (шинэ), `docs/research/gap.md:3`, `docs/backlog.md:80` | Хуулбар сайтын нэр репод дурдагдсан (agent_kb нь «дурдахгүй» гэсэн дүрмийн дотор). Сайтад (HTML, data) **0** — `co/73`, `co/89`-ийн «ил тод мэдээлэл» ердийн үг. | Хэвээр + 1 шинэ |
| 8 | Бага | `.github/workflows/macro-data.yml` | Цорын ганц өөрчлөлт: `policy_rate_fetch.py` алхам (Galaa зөвшөөрсөн). Эрх, нууц, `uses:` өөрчлөгдөөгүй. 11 файл бүгд `permissions:`-тэй, `uses:` бүгд SHA-аар бэхэлсэн, `pull_request_target` 0, `github.event.inputs.*` зөвхөн `env:`/`if:`-д. | Зөв |
| 9 | Бага | workflow | `archive.yml` workflow түвшний `actions+contents: write`; `persist-credentials: false` 0/11; `dependabot.yml` байхгүй; `migrate-archive.yml` хэвээр. | **Нээлттэй** (мөчлөг 2 санал 5–7, мөчлөг 4 санал 4) |
| 10 | Бага | `data/co/*.json` | 10–16 оронтой тоон утга 51 мөр (дансны дугаар байж болзошгүй); файл өөрчлөгдөөгүй. Түүхэнд хуучин РД (`439690f`-ээс) хэвээр. | **Нээлттэй** (мөчлөг 4 санал 2, 5) |

### Өмнөх олдворын төлөв
- **Засагдсан:** мөчлөг 6-ийн хажуугийн ажиглалт — `dashboard_template.html`-д `safeUrl()`/`safeHref()` нэмэгдэж зөвхөн `https://` зөвшөөрнө (`javascript:` хаагдсан). РД 0 хэвээр.
- **Galaa-гийн шийдвэрээр хаагдсан:** `data/co`, тендерийн «Овог Нэр» (5/389 оролцогч) — нуухгүй; дахин санал болгохгүй.
- **Нээлттэй:** 250.json; `officials.json` `lenders`; archive.yml эрх; `persist-credentials`; Dependabot; Secret scanning + Push protection; `migrate-archive.yml`; түүх цэвэрлэх; 51 тоон утга.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`).

### Galaa-д санал (тийм/үгүй)
1. GitHub → Settings → Code security-д **Secret scanning + Push protection**-ийг асаах уу? (нээлттэй репод үнэгүй, нэг товч) (тийм / үгүй)
2. `data/opendata/250.json` (эцсийн өмчлөгчийн хувь хүний нэр)-ийг хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоо үлдээх үү? (тийм / үгүй)
3. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г устгах уу? (тийм / үгүй)
4. **(Судлаач/Өгөгдлийн инженерт, файлын засвар)** `data/bonds.json`-ийн Wikipedia/мэдээний сайтын холбоосыг боломжтой бол албан эх сурвалжаар (mof.gov.mn, parliament.mn, mongolbank.mn) солих уу? (тийм / үгүй)

---

## Аудит — мөчлөг 10 (2026-12-25)

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 8-ын аудит (`f4f1ea9`)-аас `57edf0a` хүртэлх **13 commit** (мөчлөг 9 `3845675` + архив/ханш/opendata/дашбоард автомат commit; өөрчлөгдсөн скрипт: `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/spell_mn.txt`) + ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/bx.json`, `data/makro_panel.csv` (зөвхөн уншив). Хувь хүний утга, нууцын утгыг энд хуулаагүй — зөвхөн файл, тоо.

### Дүн: өндөр 0 · дунд 1 · бага 6

| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| 1 | Мэдээлэл | бүх мод (git-д бүртгэлтэй + commit хийгдээгүй HTML/JSON) + `git log -p -20 --all` | `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен, `token/secret/password/api_key = "…"` — **0** (түлхүүр үгийн таарц нь зөвхөн энэ файлын өмнөх тайлбар). `.env`/`.pem`/`*.key`/`id_rsa` файл 0. Бүх нууц `${{ secrets.* }}`-ээр. | Цэвэр |
| 2 | Мэдээлэл | бүх `data/**/*.json,csv`, `index.html`, `dashboard.html`, `tender.html`, `book.html` | Иргэний РД (2 кирилл үсэг + 8 орон, огнооны хэлбэр, хил шүүсэн) **0**, имэйл **0**. | Хэвээр цэвэр |
| 3 | **Дунд** | `data/opendata/250.json` | EITI эцсийн өмчлөгч — 682 мөр, хувь хүний нэр бөөнөөр + харьяалал, оршин суугаа улс. Энэ мөчлөгт зөвхөн шинэчилсэн огноо өөрчлөгдсөн; HTML-ээс татагддаггүй (`index.html`/`dashboard.html`-д 0), гэхдээ Pages-ээр URL-аар нээгдэнэ. | **Нээлттэй** (мөчлөг 2 санал 3, мөчлөг 8 санал 2) |
| 4 | Бага | `data/co/28.json` (гүйлгээний утга, 1 мөр) | Гүйлгээний чөлөөт текстэд «Хаяг … Утас …» гэж хаяг + 2 утасны дугаар бичигдсэн. Хаяг нь үйлдвэрийн бүсийн — **байгууллагын** холбоо барих мэдээлэл бололтой (гэрийн хаяг биш). Файл мөчлөг 8-аас хойш өөрчлөгдөөгүй; өмнө тайлагнаагүй. | Шинэ ажиглалт |
| 5 | Бага (шалгах) | `data/co/*.json` (26 файл, ~45 таарц) | Гүйлгээний утгын текст дотор `[89]` + 7 оронтой тоо — ихэнх нь гэрээ/нэхэмжлэхийн дугаар байж болох ч утас байх магадлалтай (мөчлөг 6-ийн `co/29`, `co/01` орно). 10–16 оронтой тоон утга (51 мөр) мөн хэвээр. `data/co/` энэ мөчлөгт өөрчлөгдөөгүй. | **Нээлттэй** (мөчлөг 4 санал 2) |
| 6 | Бага | `.github/workflows/*` | `f4f1ea9`-оос хойш **0 өөрчлөлт**. 11 файл бүгд дээд түвшний `permissions:` (telegram = `contents: read`, бусад `contents: write`, `archive.yml:15` нэмж `actions: write`), бүх `uses:` 40 тэмдэгт SHA-аар бэхэлсэн, `pull_request_target`/`pull_request` 0, `github.event.inputs.*` зөвхөн `env:`-ээр (`archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`), нууцыг `echo`/`set -x` 0. Хуваарьт 9 workflow `main` руу шууд push хийдэг (бот, `GITHUB_TOKEN`). Хуучин нээлттэй зүйлс: `archive.yml` workflow түвшний эрх; `persist-credentials: false` 0/11; `.github/dependabot.yml` байхгүй; `migrate-archive.yml` хэвээр. | **Нээлттэй** (хариугүй) |
| 7 | Бага | `.github/workflows/archive.yml:52,82,118,134` | `git pull --rebase -X theirs` — зөрчил гарвал ботын commit `main` дээрх хүний засварыг (ижил файлд) чимээгүй дарна. Аюулгүй байдлаас илүү бүрэн бүтэн байдлын эрсдэл; `data/archive/*` л засдаг тул бодит магадлал бага. | Шинэ ажиглалт |
| 8 | Бага | `index.html`, `dashboard.html` | Албан бус эх сурвалжийн холбоос **өссөн**: `en.wikipedia.org` 18→20, `ikon.mn` 2→3, `gogo.mn` 1→2; `news.mn` 2, `akipress` 2, `brecorder`, `cbonds`, `tradingview`, `tipranks` тус 1 (дүрэм 3). | Муудсан (мөчлөг 8 санал 4 хариугүй) |
| 9 | Бага | `index.html`, `dashboard.html`, `tender.html`, `book.html` | `Content-Security-Policy` / `referrer` meta алга. Гадны `<script src>` / CDN / iframe / аналитик **0** — бүх JS дотор шингэсэн тул эрсдэл бага; CSP нь ирээдүйд нэмэгдэх гадны скриптээс хамгаална. | Шинэ ажиглалт |
| 10 | Мэдээлэл | 4 HTML | `target="_blank"` холбоос 204 (64+64+76) — **бүгд** `rel="noopener"`-тэй; `window.open(…, "_blank", "noopener")` 2 — зөв. Бодит `http://` холбоос **0** (XML namespace-ээс бусад). Хуулбар сайтын нэр/холбоос сайтад (HTML, data) **0**. `dashboard_template.html`-ийн шинэ холбоос (`mimr.gov.mn` г.м.) `https://`. | Цэвэр |
| 11 | Мэдээлэл | `docs/agent_kb.md:48`, `docs/research/gap.md:3`, `docs/backlog.md:80` | Хуулбар сайтын нэр репод (сайтад биш) дурдагдсан хэвээр. | Өөрчлөгдөөгүй (мөчлөг 6 санал 4) |

Хязгаарлалт: клон shallow (50 commit) — түүний өмнөх түүх шалгагдаагүй. GitHub-ийн тохиргоо (branch protection, secret scanning, Actions-ийн анхдагч эрх) энэ сешнээс харагдахгүй.

### Мөчлөг 8-аас хойш засагдсан
- Шинэ нууц, РД, имэйл гараагүй; `_blank`/`noopener`, `https://`-ийн байдал хадгалагдсан.
- Засагдсан шинэ олдвор байхгүй — мөчлөг 8-ын 4 санал бүгд хариугүй хэвээр.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`).

### Galaa-д санал (тийм/үгүй)
1. GitHub → Settings → Code security-д **Secret scanning + Push protection**-ийг асаах уу? (нээлттэй репод үнэгүй) (тийм / үгүй)
2. `data/opendata/250.json` (эцсийн өмчлөгчийн хувь хүний нэр)-ийг хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоо үлдээх үү? (тийм / үгүй)
3. Архивын шилжүүлэлт дууссан бол `migrate-archive.yml`-г устгах (эсвэл Disable) уу? (тийм / үгүй)
4. `archive.yml`-д эрхийг job түвшинд хувааж (`next-*` → зөвхөн `actions: write`, бусад → `contents: write`), push хийдэггүй job-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
5. `.github/dependabot.yml` (`github-actions` 7 хоног тутам) нэмж, SHA-аар бэхэлсэн action-ын шинэчлэлтийг PR-ээр авах уу? (тийм / үгүй)
6. `main` салбарт branch protection (force-push, устгалт хориглох) асаах уу? (ботын push-д нөлөөлөхгүй тохиргоогоор) (тийм / үгүй)
7. **(Өгөгдлийн инженерт, файлын засвар)** `co_detail.py`-д гүйлгээний утга дахь 8 оронтой `[89]…` утасны дугаарыг `[утас]` болгож нуух уу? (нэрийг нуухгүй гэсэн шийдвэрт хамаарахгүй; ~45 таарц, `co/28` орно) (тийм / үгүй)
8. **(UX дизайнерт, файлын засвар)** HTML-д `<meta http-equiv="Content-Security-Policy">` (зөвхөн өөрийн скрипт, `https:` холбоос) ба `<meta name="referrer" content="strict-origin-when-cross-origin">` нэмэх үү? (тийм / үгүй)
9. **(Судлаач/Өгөгдлийн инженерт)** Wikipedia/мэдээний сайтын холбоосыг (одоо 30+) албан эх сурвалжаар солих уу? (мөчлөг 8 санал 4) (тийм / үгүй)

---

## Мөчлөг 12 — 2026-12-25

Шалгасан: Аюулгүй байдлын ажилтан · Хамрах хүрээ: мөчлөг 10-ын аудит (`91798fc`)-аас `71afb81` хүртэлх **8 commit** (мөчлөг 11 `41d84ea` + 7 автомат: архив, Шилэн данс, opendata, түүх+загвар). Өөрчлөгдсөн скрипт: `scripts/analysis.py`, `scripts/dashboard_template.html`, `scripts/site_check.py`; шинэ файл: `docs/research/property_tax_deficit_2027.md`. Ажлын модны commit хийгдээгүй `index.html`, `dashboard.html`, `data/analysis.json`, `data/makro_panel.csv`-г мөн уншив. Хувь хүний болон нууцын утгыг энд хуулаагүй — зөвхөн файл, тоо, нууцалсан жишээ.

### Дүн: өндөр 0 · дунд 1 · бага 5

| # | Түвшин | Файл | Юу | Төлөв |
|---|---|---|---|---|
| 1 | Мэдээлэл | бүх мод + `git log -p 91798fc..HEAD` | `ghp_`, `github_pat_`, `AKIA…`, `sk-`, `xox[bp]-`, `BEGIN … PRIVATE`, Telegram бот токен (`\d{8,10}:AA…`), `token/secret/password/api_key = "…"` — **0** (таарц нь зөвхөн энэ файлын тайлбар). `.env`/`.pem`/`*.key`/`id_rsa`/`credentials` файл 0. | Цэвэр |
| 2 | Мэдээлэл | бүх `data/**`, 4 HTML | Иргэний РД **0**: «2 кирилл үсэг + 8 орон» хэв маяг 3 таарц (`data/co/24.json`, `69.json`, `82.json` → `rows[*]` гүйлгээний утга) — бүгд **гэрээний дугаар** (жишээ: `НМТГ/Н########-02 тоот гэрээ`, `Г######## тоот гэрээ`), РД биш. Имэйл **0**. 8 commit-ийн нэмэгдсэн мөрөнд РД/имэйл 0. `data/co/` энэ мөчлөгт өөрчлөгдөөгүй. | Цэвэр |
| 3 | **Дунд** | `data/opendata/250.json` (636 КБ) | EITI эцсийн өмчлөгч — хувь хүний нэр бөөнөөр (дүрэм 4). HTML-ээс татагддаггүй, гэхдээ Pages-ээр URL-аар нээгдэнэ. Сүүлийн өөрчлөлт `5d47b49` (opendata автомат). | **Нээлттэй** (мөчлөг 2-оос хойш хариугүй) |
| 4 | Бага | `data/co/28.json` → `rows[*]` утга (1 мөр) + `data/co/*.json` `[89]…` 8 оронтой тоо | «Утас …» гэсэн байгууллагын холбоо барих дугаар 1; бусад `[89]…` тоо ихэнх нь дүн/гэрээний дугаар. Файл өөрчлөгдөөгүй. | **Нээлттэй** (санал 7) |
| 5 | Бага | `.github/workflows/*` (11 файл) | `91798fc`-оос хойш **0 өөрчлөлт**. Бүгд `permissions:`-тэй, бүх `uses:` 40 тэмдэгт SHA-аар бэхэлсэн, `pull_request_target`/`pull_request` 0, `run:` мөрөнд `${{ github.event.* }}` **0** (3 оролт бүгд `env:`-ээр: `archive.yml:32`, `macro-data.yml:46`, `migrate-archive.yml:24`). Нээлттэй хэвээр: `archive.yml:13-15` workflow түвшний `contents+actions: write`; `persist-credentials: false` 0/11; `.github/dependabot.yml` байхгүй; `migrate-archive.yml` хэвээр; `archive.yml`-ийн `git pull --rebase -X theirs`. | **Нээлттэй** (санал 3–6) |
| 6 | Бага | `index.html`, `dashboard.html` | Албан бус эх сурвалжийн холбоос (дүрэм 3), файл тус бүрд: `en.wikipedia.org` 19, `ikon.mn` 3, `gogo.mn` 2, `news.mn` 2, `akipress` 2, `brecorder`/`cbonds`/`tradingview`/`tipranks` 1 — мөчлөг 10-аас **өөрчлөгдөөгүй** (нэмэгдээгүй). Мөчлөг 11-ийн шинэ холбоос албан (`parliament.mn`, `legalinfo.mn`, `mongolia.gov.mn`). | **Нээлттэй** (санал 9) |
| 7 | Бага | 4 HTML | `Content-Security-Policy` / `referrer` meta **0**. Гадны `<script src>` **0**, `<iframe>` **0** — эрсдэл бага. | **Нээлттэй** (санал 8) |
| 8 | Мэдээлэл | 4 HTML | `target="_blank"` 206 (index 65, dashboard 65, book 76, tender 0) — `rel="noopener"`-гүй **0**; `window.open(…,"noopener")` 2 — зөв. Бодит `http://` холбоос **0** (XML namespace-ээс бусад). Хуулбар сайтын нэр сайтад (HTML, data) **0**; репод зөвхөн `docs/agent_kb.md`, `docs/backlog.md`, `docs/research/gap.md` (тус 1) + энэ файл. | Цэвэр |
| 9 | Мэдээлэл | `scripts/site_check.py`, `scripts/analysis.py`, `scripts/dashboard_template.html` | Шинэ сүлжээний дуудлага, `eval`, `subprocess`, шинэ `innerHTML` эх 0; `site_check.py`-д зөвхөн URL-г нуух regex (`URL_MASK_RE`) нэмэгдэв. Судлаач legalinfo.mn-ийн 403-ыг тойроогүй (дүрэм 8 сахисан). | Цэвэр |

Хязгаарлалт: клон shallow — эхний түүх шалгагдаагүй. GitHub-ийн тохиргоо (branch protection, secret scanning, Actions-ийн анхдагч эрх) энэ сешнээс харагдахгүй.

### Мөчлөг 10-аас хойш юу өөрчлөгдсөн
- Шинэ нууц, РД, имэйл, гадны скрипт, `http://`, `noopener`-гүй холбоос **гараагүй**; workflow өөрчлөгдөөгүй.
- Шинэ олдвор байхгүй; засагдсан олдвор ч байхгүй — мөчлөг 10-ын **9 санал бүгд хариугүй**.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`).

### Galaa-д санал (тийм/үгүй) — хуучин 9 хариугүй санал, товчилсон; шинэ санал нэмээгүй
1. GitHub Settings → Code security-д **Secret scanning + Push protection** асаах уу? (тийм / үгүй)
2. `data/opendata/250.json` (эцсийн өмчлөгчийн нэрс)-ийг хаалттай `makro-archive` руу шилжүүлж, сайтад зөвхөн нэгтгэсэн тоо үлдээх үү? (тийм / үгүй)
3. Архив шилжиж дууссан бол `migrate-archive.yml`-г устгах (эсвэл Disable) уу? (тийм / үгүй)
4. `archive.yml`-ийн эрхийг job түвшинд хувааж, push хийдэггүй job-д `persist-credentials: false` нэмэх үү? (тийм / үгүй)
5. `.github/dependabot.yml` (`github-actions`, 7 хоног тутам) нэмэх үү? (тийм / үгүй)
6. `main` салбарт branch protection (force-push, устгалт хориглох; ботын push-д саадгүй) асаах уу? (тийм / үгүй)
7. **(Өгөгдлийн инженерт)** `co_detail.py`-д гүйлгээний утга дахь 8 оронтой `[89]…` утасны дугаарыг `[утас]` болгох уу? (нэр нуухгүй шийдвэрт хамаарахгүй) (тийм / үгүй)
8. **(UX дизайнерт)** HTML-д CSP ба `referrer` meta нэмэх үү? (тийм / үгүй)
9. **(Судлаач/Өгөгдлийн инженерт)** Wikipedia/мэдээний сайтын ~32 холбоосыг (файл тус бүрд) албан эх сурвалжаар солих уу? (тийм / үгүй)
- 2026-12-29 (мөчлөг 40, Galaa «тэгээ»): news.yml:41-ийн `${{ github.event.inputs.probe }}` → `env: PROBE` болгож засав ✅ (эрх, тохиргоо өөрчлөөгүй).

---

## 2026-12-30 — R42-8 Арга зүй таб

Шалгасан: Аюулгүй байдлын ажилтан · Хүсэлт: docs/reader_findings.md R42-8 (Арга зүй таб нийтэд алга, 5 дахь мөчлөг). `scripts/build_dashboard.py` 40–41 нь `docs/BACKTEST.md` + `docs/API-GUIDE.md`-г markdown → HTML болгож, 174-т зөвхөн `PUBLIC_SRC=1` үед `/*DOCS*/`-д суулгадаг; `scripts/dashboard_template.html` 5123 нь `insertAdjacentHTML`-ээр харуулдаг. Репо нээлттэй тул энэ 2 файл GitHub дээр аль хэдийн хэн ч уншиж болно — сайтад харуулах нь шинэ мэдээлэл задруулахгүй.

### Шалгасан зүйлс (2 файл, 41 + 182 мөр)
- Нууц түлхүүр/токен: `ghp_`, `github_pat_`, `AKIA`, `sk-`, Telegram бот токен (`\d{8,10}:AA…`), нууц үг — **0**. `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GITHUB_TOKEN` зөвхөн **нэрээр** (API-GUIDE 19, 25–29, 35, 42, 171–172) — утга нь `os.getenv`/`secrets.*`-аас уншигдана, файлд байхгүй.
- Дотоод хост, хувийн endpoint (`localhost`, `10.*`, `192.168.*`, `.local`, `.internal`) — **0**. Бүх URL `https://`, нийтэд нээлттэй албан API.
- Хувь хүний мэдээлэл (нэр, РД, утас, имэйл, chat id-ийн утга) — **0**.
- Хамгаалалт тойрох заавар (дүрэм 8) — **0**. API-GUIDE 149–163 Playwright нь Монголбанкны JS-ээр ачаалагддаг хуудсыг энгийн хөтөч шиг уншина (CAPTCHA, бот хориг тойрохгүй). BACKTEST 37 «mse.mn … роботын хандалтыг хаадаг. Иймээс ҮСХ-ны албан хүснэгтүүдийг ашиглана» — хоригийг тойрохгүй гэдгийг өөрөө баталж байна ✓.
- Хуулбар сайт (дүрэм 3) — **0**. Гадны холбоос: data.1212.mn, mongolbank.mn, fred.stlouisfed.org, worldbank.org / api.worldbank.org, imf.org, stats.gov.cn, api.telegram.org — бүгд анхдагч албан байгууллага/үйлчилгээ, хуулбар биш.
- XSS (insertAdjacentHTML): 2 файлд түүхий HTML таг **0**; `<` зөвхөн BACKTEST 8 «β < 0» (markdown `&lt;` болгоно) ба API-GUIDE 144 (fenced code дотор, escape хийгдэнэ). `json.dumps(...).replace("</", "<\\/")` — `</script>` хаалт эвдэхгүй ✓.

### Дүгнэлт (файл тус бүр)
| Файл | Дүн | Тайлбар |
|---|---|---|
| `docs/BACKTEST.md` | ✅ **Сайтад харуулж болно** | Зөвхөн загвар, түүхэн тестийн тоо, скриптийн нэр. Нууц, хост, хувь хүн 0. |
| `docs/API-GUIDE.md` | ✅ **Сайтад харуулж болно** (аюулгүй байдлын саадгүй) | Нууцын зөвхөн нэр, хаана хадгалахыг заасан — утга 0. GitHub Settings-ийн зам (21–29) нь GitHub-ийн нийтэд мэдэгдэх баримт бичигтэй ижил, эрх олгохгүй. |

Саад болох зүйл (❌) байхгүй. Заавал биш, уншигчид зориулсан санал (аюулгүй байдлын шаардлага биш):
- API-GUIDE 6 «өдөр бүр 10:07» ↔ `.github/workflows/macro-data.yml` 6 `cron: "7 2 * * 1-5"` = **Даваа–Баасан** → «ажлын өдөр бүр 10:07» (үнэн зөв байдал).
- API-GUIDE 21–43, 165–175 (Secrets, Telegram бот) нь сайт ажиллуулагчийн заавар — иргэнд хэрэггүй; R42-8-ын «185 мөрийн ≈146 нь программистын заавар» гэсэн тэмдэглэлтэй нийцүүлэн Удирдагч BACKTEST-ийг үргэлж, API-GUIDE-г тусдаа «Хөгжүүлэгчид» хэсэгт харуулах эсэхийг шийдэж болно.
- Ирээдүйд: docs/*.md-д түүхий HTML (`<script>`, `<iframe>`, `on…=`) нэмэхгүй байх — `insertAdjacentHTML`-ээр шууд орно. Шалгагчид: site_check-д DOCS дотор `<script`/`on\w+=` 0 байх шалгалт нэмэх санал.

### Энэ мөчлөгт засварласан
- Юу ч засаагүй (зөвхөн `docs/security.md`). `PUBLIC_SRC`/`DOCS`-ийг нийтэд нээх шийдвэр — Удирдагч (`scripts/build_dashboard.py` 174, эсвэл DOCS-ийг FILES-ээс салгах), UX дизайнер (`SRC_IN` 1789).
