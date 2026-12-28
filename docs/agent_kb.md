# Сургамж (дахин бүү давт)
1. **Нэг файлыг 2 агент зэрэг засвал эвдэрнэ.** template ганц том файл → хэсгээр нь эзэмшүүл, эсвэл дараалуул; шинэ том функцийг тусдаа .js файлд (fxdraw.js, budget_explorer.js шиг).
2. **Inline style бичвэл дизайн задарна.** font-size/color/padding-ыг заавал класс; 18.design үүнийг барина.
3. **Фонт:** Inter-ийг fonts/-оос өөрөө хадгална (jsdelivr блоклогддог). button/input-д font:inherit. Энгийн өгүүлбэрт tabular-nums бүү (огноо, «1-р» сарнина).
4. **Тоо холилдох:** нэг үзүүлэлтийг өөр суурьтай (долоо хоног vs сарын дундаж, өнөөдрийн ханш vs сарын дундаж, нийт vs тэнцвэржүүлсэн орлого) харуулбал ЗААВАЛ суурийг бичиж, «яагаад өөр?» тайлбар.
5. **Нэмэх/хасахыг давхар бүү харуул:** «алдагдлыг юугаар төлсөн» (0.79+0.24=1.03) ба «өр яаж өөрчлөгдсөн» (33.40+0.79+1.23=35.42)-ийг тусдаа блок болго — хамт жагсаавал хэрэглэгч бүгдийг нэмдэг.
6. **Орлого 33.18 > зарлага 31.33 ч алдагдал:** сангуудад хадгалах 2.88-ыг хасаж харуулна (хүрхрээ график + хууль).
7. **Хасах тэмдэг:** «−» (U+2212); «-0» бүү.
8. **Rebase зөрчил:** index.html/dashboard.html/analysis.json дээр л гарна → analysis+build дахин хийгээд continue.
9. **Артефакт 409:** өөр сесс шинэчилсэн → read_file paths-аар дискэнд татаж diff хий, дараа нь шинэ base_version-оор.
10. **site_check formula:** «= X» дараа нь өөр тоо бүү бич (шалгагч андуурна); томьёо бүрийг тусдаа .formula мөрөнд.
11. **Хэрэглэгч «бүгд задар» гэвэл:** мөр бүр дараагийн шат руу эсвэл «⚠ цааш албан задаргаа алга + хаанаас олж болох» руу орно; хоосон төгсгөл үлдээхгүй.
12. **Хянагч зэрэгцээ засвартай давхардвал regression** → эцсийн засварыг нэг агентаар.
# Төслийн үндсэн мэдээлэл
- **Репо:** github.com/galaa3313/makro-nom (нээлттэй) · Сайт: https://galaa3313.github.io/makro-nom/
- **Хаалттай архив:** galaa3313/makro-archive (Шилэн дансны zip; нээлттэй болгохгүй)
- **Артефакт (Claude):** slug bbd76c11-a464-4b27-8ac0-46f91d719350 — publish_files (index.html lite + data/analysis.json [+ fonts/*.woff2]); base_version-ийг get_artifact-аас
- **24/7 баг:** хуваарьт ажил «Макро шинжээч — баг (24/7)», 4 цаг тутам (UTC 56 */4)

## Гол файлууд
- scripts/analysis.py → data/analysis.json (бүх тооцоо)
- scripts/dashboard_template.html → index.html (сайт; ~5,000 мөр, нэг файл!)
- scripts/build_dashboard.py (build; BOOK_URL=book.html = lite хувилбар артефактад)
- scripts/site_check.py (шалгагч: FAIL 0 байж л push; 18.design = фонт/тодрол/хэтрэлт/зураг)
- scripts/design/baseline.py, compare.py (зургийн харьцуулалт)
- scripts/fxdraw.js, scripts/budget_explorer.js (тусдаа JS — template-тэй мөргөлдөхгүй)
- data/bonds.json, data/subsidy_recipients.json, data/debt_history.json, data/budget_law.json, data/budget2027.json
- docs/backlog.md, docs/reader_findings.md, docs/review*.md, docs/qa_findings.md

## Командууд
```
cd makro-nom
python3 scripts/analysis.py
BOOK_URL=book.html python3 scripts/build_dashboard.py && cp index.html ../app/index.html && cp data/analysis.json ../app/data/ && cp fonts/*.woff2 ../app/fonts/
(cd ../app && python3 -m http.server 8765 &)
python3 scripts/site_check.py --no-shots      # FAIL 0 байх ёстой
python3 scripts/build_dashboard.py            # репо хувилбар
git checkout -- data/makro_panel.csv
git fetch origin +main:refs/remotes/origin/main && git rebase origin/main
#   зөрчил index.html/dashboard.html/analysis.json дээр → analysis+build дахин → git add → GIT_EDITOR=true git rebase --continue
git push origin HEAD:main
```
JS шалгах: index.html-ээс <script> блокуудыг /tmp/x.js руу гаргаад `node --check /tmp/x.js`.

## Үргэлж мөрдөх дүрэм
- Galaa-д монголоор, товч, эхлээд зорилго; томьёо «A + B = C»; айлын жишээ.
- Код мөр бүрт монгол тайлбар.
- Зөвхөн албан эх сурвалж (Монголбанк, ҮСХ/1212.mn, Сангийн яам, Шилэн данс, legalinfo, parliament.mn). iltodmedee-г дурдахгүй.
- Тоо зохиохгүй; байхгүй бол «⚠ албан задаргаа алга» гэж шалтгаантай.
- Хүний зураг, хувь хүний нууц (эцсийн өмчлөгч, РД) гаргахгүй; буруутгахгүй, зөвхөн баримт.
- Нууц түлхүүр чатаар асуухгүй; репо/тохиргоо/эрх өөрчлөхийг зөвхөн Galaa зөвшөөрнө.
- Бот хамгаалалт, CAPTCHA тойрохгүй (tender.gov.mn Cloudflare, lawforum curl блок → WebFetch ашигла).
# Кредит хэмнэх арга
- **Агентыг шаардлагатай үед л:** жижиг засварыг үндсэн чат өөрөө хийнэ; олон файл/судалгаа бол агент.
- **Нэг агентад тодорхой, хязгаартай даалгавар** (эзэмших файл, хийх зүйлийн жагсаалт, шалгах арга) — тодорхой бус промт 2–3 дахин их зарцуулна.
- **Бэлэн промт (03) + мэдлэгийн сан (01, 04)** өгвөл агент төслийг дахин судлахгүй.
- **Зургийг бүтнээр бүү харуул:** element screenshot эсвэл crop; inner_text-ээр шалгах.
- **site_check --no-shots** (≈25 с) — бүрэн зураг дараа нь.
- **24/7 баг:** мөчлөгт ≤3 ажил; шаардлагагүй үед хуваарьт ажлыг түр зогсоо (Scheduled tasks жагсаалтаас).
- **Хянагчийн давталт:** 1–2 удаа хангалттай; оноо 8 хүрмэгц зогс.
- **Holiday 2x / reset:** хязгаарт хүрсэн мөчид reset ашигла (урьдчилж бүү).

## Үг үсгийн дүрэм (үндсэн нөхцөл)
- Сайтад гарах бүх монгол текст үг үсгийн алдаагүй байна. Push-ээс өмнө site_check 15b.spell FAIL 0 байх ёстой.
- Шинэ алдаа олдвол засаад scripts/spell_mn.txt-д «буруу=зөв» мөр нэмнэ (дахин гарахгүй).
- Анхан шатны уншигч (6) ажиллах бүртээ үг үсгийн алдааг хайж reader_findings.md-д бичнэ; агент бүр шинэ текст бичихдээ өөрөө нягтална.
- Жишээ: «хойшх» → «хойших», «газарын» → «газрын», «төсөвийн» → «төсвийн».
14. **Кодын тайлбар дэлгэцэнд гарах:** `${…}` template literal ДОТОР `// тайлбар` бичвэл мөр бүрт текст болж харагдана → тайлбарыг literal-аас гадна (мөрийн төгсгөлд `;`-ийн дараа) бич. site_check 15.text FAIL болгоно.
15. **Засгийн газрын сайтууд гадаадын серверийг хаадаг:** cabinet.gov.mn, mof.gov.mn нь GitHub Actions-аас ConnectionError/Timeout өгнө; Google News RSS монгол хэлээр хоосон. Ажилладаг эх: mnb.mn/rss (зөвхөн төрийн байгууллагын тухай мэдээг шүүж авна). Шинэ эх нэмэхийн өмнө `news.yml`-ийг probe=1-ээр ажиллуулж шалга.
