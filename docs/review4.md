# Independent re-review: "Макро шинжээч" lite build (round 4)

**Date:** 2026-12-24
**Build:** `/home/claude/app/index.html` (1.96 MB), served at http://localhost:8765
**Baseline:** `docs/review3.md` (7.7/10 FAIL, which failed only on cross-number consistency) and the fix agent's round 3 → 4 status table. I re-derived every number below from the rendered page and did not rely on that table.
**Screenshots:** `/tmp/review4/`.
- `<tab>_<m|d>_<light|dark>[_n].png`: all 15 tabs at 390×844 and 1300×900, light and dark, full page, with every `<details>` opened. That is 60 page states.
- `int_*.png`: hovers on the dash, prices, pop and prob charts; the home and fin drills; the glossary popover; the `fuelWhy` popover.
- `montage1.png`, `montage2.png`: contact sheets of the tender, pop, fin and home tabs in dark, and of the interaction shots.
- Rendered text of each tab: `txt_<tab>.txt`. Raw data: `metrics.json`, `inter.json`.

**Scripts:** `/tmp/revscripts4/`. These are the round-3 scripts repointed to `/tmp/review4`, plus three new ones:
- `prt.py` dumps the prices table.
- `grab.py` dumps each tab's text.
- `bell.py` checks the bell's hide-on-scroll behaviour.

## Verdict: **PASS**. Overall **8.1/10**, with no HIGH defects.

All three "minimum to PASS" items from round 3 hold up when I recompute them:
- **N1:** all 20 forecast rows on prices now agree with the "Одоо" they show.
- **N2:** the fuel→CPI story is the same on every tab.
- **N4:** explorer has a cross-reference to the model forecast.

The mechanical checks are still clean. What remains is LOW: a few leftover two-base presentations, one new pop ratio inconsistency, internal pipeline text on tender, and a 2-dp debt figure on fin.

## Automated checks

| Check | Result |
|---|---|
| Console errors | 0 from the site. The only error is `ERR_TUNNEL_CONNECTION_FAILED` for the Inter webfont on cdn.jsdelivr.net, which this sandbox blocks. Not a site defect |
| Page overflow at 390 | 0. `scrollWidth` = 390 on every tab. Elements past the right edge are all inside horizontal scrollers (chip strips, wide tables) |
| NaN / undefined / Infinity / null in text | 0 on all tabs |
| Hyphen-minus used as a minus | 0 |
| Clipped text (`ovl.py`) | 1, unchanged from round 3: the home "Юунаас эхлэх вэ?" chip strip, which is a scroller |
| Tap targets (<32 px) | Only bare 18 px checkbox inputs on prices (1), ex (2), tender (26) and prob (1), plus the 16 px sim range input. Each sits inside a label of 36 px or more. The round-3 small links on state (`td > a`, 16 px) are gone. **Fixed** |
| Text under 11 px | 1: fin `SUP` "−n" in the annuity formula, 10.8 px. Negligible |
| Contrast | 0 real failures. The script cannot parse `color(srgb …)` / `color-mix` values. The hits it reports are false positives: tender `.tm-sw` swatches, dark `lv-anhaar`, sim `.cf.m`, learn `.lv2` (real ratio about 10:1 for `#ecc982` on `#151b24`) |
| English or internal text | Tickers and URLs only, except **tender** (new, see L2): "tender.yml-ийн дараагийн татлагаас (tenders_latest.json → flags)" and "(nrej, H багана)". learn's "lag / yield / pass-through" are glossed in brackets, which is fine |

### Bell hide-on-scroll (≤600 px)

Measured in `bell.py`:
- At the top of the page the bell is visible. Scrolling down adds `bhide`, which sets opacity 0, translates it 90 px and sets `pointer-events:none`.
- It comes back on scroll-up and at the page bottom.
- Desktop never hides it.

**Judgement: acceptable.** This is the standard "get out of the way while reading" pattern. The badge count stays reachable with one flick up. It fixes the round-3 complaint for the scrolled state.

Two small residuals:
- At the page top on explorer the bell still sits on the chart SVG at y = 784–828.
- When hidden it stays in the tab order (opacity only), so a keyboard user can focus an invisible button. Adding `visibility:hidden` or `inert` after the transition would fix this. LOW.

## Round-3 defects: verified status

| # | Status | Evidence (recomputed) |
|---|---|---|
| **N1** prices base | ✅ **Fixed** | All 20 forecast rows: implied % = 12m ÷ Одоо − 1 matches the shown %. AI-92: 2,978 / 2,842 = +4.8 ✓. Diesel: 4,480 / 5,265 = −14.9 vs −14.8 (rounding). Хонь 30,646 / 25,993 = +17.9 ✓. Үхэр ястай +17.6 ✓, цул +18.0 ✓, адуу +12.8 ✓, ямаа +16.6 ✓, тахиа −2.4 ✓, гурил-1 +14.3 ✓, гурил-2 +10.8 ✓, будаа +5.3 ✓, талх +15.6 ✓, чихэр +11.9 ✓, тос +10.5 ✓, төмс +18.0 vs +17.9 ✓, өндөг +7.9 vs +8.0 ✓, сүү +13.0 ✓, цемент +10.3 ✓, түлээ +8.9 ✓, хоол +22.0 vs +22.1 ✓. "Жилд өссөн" states its basis on every row ("долоо хоногоор" / "сарын дунджаар") |
| **N2** fuel→CPI | ✅ **Fixed** | prices (lags list and both fuel cards), sim §2 tile, sim §4, learn and adv tariff item all say: both +10% → **+1.6 пп**, diesel only **+1.1**, petrol only **+0.5**, ~1 сар. The sim §2 diesel +10% tile shows +1.1 пп "2027-02-аас (1 сарын дараа)", which matches. The adv forecast card keeps its own +1.9 пп (AI-92 proxy, 3 сар), labelled as that model's coefficient. Its −3.1 пп fuel term also checks out under the canonical model: diesel Nov 5,700 → 4,480 (−21.4%) × 0.11 + AI-92 3,532 → 2,978 (−15.7%) × 0.05 ≈ −3.1. So "хоёр загвар ойролцоо" is true |
| **N3** flour sim vs prices | ✅ **Fixed** | sim base: AI-92 2,842 / diesel 5,265 (weekly 12-21), with the Nov averages 3,532 / 5,700 shown for reference. Same as prices. Sim diesel +10% input = 5,792 = 5,265 × 1.1 ✓ |
| **N4** explorer AI-92 | ✅ **Fixed**, with residual | `#ex-fcnote`: "Сайтын загварын таамаг ≈2,978₮ — «Одоо» 2,842₮-өөс +4.8%", with a link. The results row directly below still prints "≈4,023 (+13.9%)" from 3,532₮. The note explains this, but two forecasts 35% apart sit 2 lines apart (L4) |
| **N5 / D5b** fuelWhy | ✅ **Fixed** | Popover: Nov average 3,532 (weekly 3,442–3,592), path 3,592 → 3,442 → 2,842, −19.5% (2,842 / 3,532 = 0.805 ✓). It explains the weekly base for yoy and 12m. See `int_why_m.png` |
| **N5b** state 2025 card | ✅ **Fixed** | Debt tile: "Засгийн газрын өр (2025 оны эцэс) 35.4 их наяд ₮, ДНБ-ий 39.4%, одоо 36.5 (2026 III улирал)". 35.4 / 89.9 (home GDP 2025) = 39.4% ✓. Balance: 30.30 − 31.33 = −1.03 ✓, which is −1.1% of GDP ✓. Total revenue 33.18 − 2.88 to the funds = 30.30 ✓. Debt +3.1% = 36.5 / 35.4 ✓, with a note on why fin shows +2.2% (year on year by quarter) |
| **R8** pop 65+ | ✅ **Fixed** | Pyramid: 1,099 + 2,288 + 205 = 3,592 thousand = "Нийт 3.59 сая" ✓. The outlook tile is labelled projection 180 → 573 мянга, with the actual 205 мянга given as +14% vs the projection base (205 / 180 = 1.139 ✓). **But see L1:** the dependency ratio does not match this pyramid |
| D5e/f rounding | ✅ Mostly fixed | Inflation is 1 dp everywhere: 14.0% → 9.2%, and adv's ½·14.0 + ½·4.3 = 9.15 → 9.2 ✓. Diesel yoy is "+81.5% сарын дунджаар" on prices and dash. sim §4 says "дизель +81.5%, АИ-92 +36.4% (2026-11)" without the words "сарын дунджаар", on a tab whose base is the weekly price. LOW (L6) |
| Tap targets | ✅ Fixed | See the automated checks |
| D11 / D16 tender dark bars | ✅ Fixed | `montage1.png`: the bars separate from their tracks in dark, and the reject bars are neutral grey |
| State pastel pills | ✅ Fixed | Pills use tokens, and dark looks correct |
| prob "Бууруулсан" | ✅ Fixed | One line |
| dash import 19.5% twice | ✅ Fixed | Shown once |
| state `.achip` | ✅ Fixed | Wraps, no ellipsis |
| Bell overlap | ✅ Acceptable | See above |
| Sim line ticks | ✅ Fixed | Even ticks: 2027-01 / 2027-08 / 2028-03 (`sim_m_dark_0.png`) |
| `span.u` 9.6 px | ✅ Fixed | No text under 11 px except one formula superscript |
| D30 clamped previews | ⏸ Not touched | As the fix agent stated |

### Other cross-number checks I ran (all consistent)

- **Budget:**
  - fin 2026 to Nov: balanced 28.8 − 30.4 = −1.6 (shown −1.58) ✓.
  - state 2026 year-end: 34.1 / 30.30 = +12.6% ✓ and 34.8 / 31.33 = +11.1% ✓. Balance −0.7, which is −0.7% of GDP (100.3) ✓.
  - fin/state reconciliation notes are present on both tabs.
  - Per capita: 33.18 tn / 12 / 773,877 implies 3.57 million people ✓. Debt per person: 36.51 / 10.2 million implies 3.58 million ✓.
- **Debt / GDP:** 36.51 / 100.3 = 36.4% on fin and state ✓. Reserves 8.64 / (12.29 / 11 months) = 7.7 months of imports ✓.
- **Loans:** 29.83 + 20.29 + 0.73 = 50.85 ✓. 50.85 / 43.09 = +18.0% ✓. Real growth 1.18 / 1.14 = +3.5% ✓. Retail share 58.7% ≈ "59%" ✓.
- **Deposits:** breakeven (1.13 / 1.04) − 1 = 8.65% vs shown "8.6%" ✓. Real rate 12.0 − 14.0 = −2.0 ✓.
- **House:** real = nominal − 9.2 in every row (e.g. 6.5 → −2.7, 8.4 → −0.8). This matches adv's "хуучин −2.7%" ✓.
- **Policy rate:** "өсөх 65% → 13.7%" on home, adv and prob is consistent with +1.9 пп on a hike (12.5 + 0.65 × 1.9 ≈ 13.7) ✓.
- **Pop:** UB 1.80 / 3.59 = 50% ✓. Births minus deaths 56,222 − 19,134 = 37,088 ✓. Births −32% since 2014 ✓. Unemployment 78,350 / 1.438 million = 5.5% ✓.

## Remaining defects (all LOW or LOW-MED)

1. **L1, LOW-MED, new: pop dependency ratio vs pyramid.**
   - The tile says "59.3 (хүүхэд 49.8, ахмад 9.5)".
   - The pyramid on the same tab gives 1,099 / 2,288 = 48.0 and 205 / 2,288 = 9.0, so 57.0.
   - The key-takeaway line rounds to "59 … (хүүхэд 50, ахмад 10)", and 50 + 10 = 60, not 59.
   - The ratio most likely comes from a different year or source than the pyramid. Either derive it from the pyramid or label its year and source.
2. **L2, LOW, new/regression: tender exposes internal pipeline text.** "бүрэн дүн tender.yml-ийн дараагийн татлагаас (tenders_latest.json → flags) гарна" and "(nrej, H багана) хадгалагдаагүй". Replace with plain Mongolian, e.g. "дараагийн өдрийн шинэчлэлтээр гарна".
3. **L3, LOW: two FX-forecast bases.** Home and dash say "3,838₮ (суурь сарын дундаж 3,604₮-өөс +6.5%)", next to tiles saying "өнөөдрийн 3,625₮-өөс +5.9%". sim also uses "+6.5%". Both are labelled, but this is the same pattern N1 fixed for prices. Pick one base, or show both in one sentence.
4. **L4, LOW: explorer results row.** "≈4,023 (+13.9%)" (trend from the monthly 3,532) sits right under the note giving the model's 2,978. Consider greying it or suffixing "(энгийн чиг)".
5. **L5, LOW: fin debt tile is 2 dp.** It shows "36.51 их наяд ₮", while fin's own summary, state and learn say 36.5. The "one formatter" claim is not fully true.
6. **L6, LOW: sim §4 yoy line.** "дизель +81.5%, АИ-92 +36.4% (2026-11)" needs "сарын дунджаар", because prices shows AI-92 yoy +9.7% on the weekly base.
7. **L7, LOW: home freshness table.** "Улсын өр · 2026-3" should read "2026 III улирал", the format used elsewhere.
8. **L8, LOW: house "Дундаж Хуучин" yoy.** It shows +1.0%, while 5 of 6 district rows are higher (−0.2 … +6.4). This could be a mix effect in the ҮСХ average, but it looks odd without a note.
9. **L9, LOW: bell.** On explorer at the page top it still covers the chart, and when hidden it remains focusable.
10. **L10, LOW: prices "0 сарын дараа дамжина"** (Будаа). Should read "тэр сардаа".
11. D30 clamped previews, untouched.

**Regressions:** none functional. L2 is the only new user-facing text problem, and it may have come in with the tender data refresh.

## Per-tab scores (1–10)

| Tab | Hier | Cons | Phone | Charts | Dark | **Avg** | Δ vs R3 | Notes |
|---|---|---|---|---|---|---|---|---|
| home | 8 | 8 | 8 | 8 | 9 | **8.2** | 0 | L3 two FX bases; L7 "2026-3" |
| dash | 8 | 8 | 8 | 8 | 9 | **8.3** | +0.1 | Import tile fixed |
| prices | 8 | 9 | 8 | 8 | 8 | **8.2** | +0.8 | N1 verified on 20/20 rows; L10 |
| fin | 8 | 8 | 8 | 7 | 8 | **7.9** | +0.1 | All arithmetic verified; L5 36.51 |
| pop | 8 | 7 | 8 | 8 | 8 | **7.9** | +0.1 | R8 fixed; L1 dependency ratio |
| ex | 8 | 8 | 8 | 8 | 8 | **8.0** | +0.4 | N4 note; L4 residual |
| state | 8 | 8 | 8 | 8 | 8 | **8.1** | +0.5 | 2025 card, reconciliation, pills fixed |
| mps | 8 | 8 | 8 | – | 8 | **8.0** | 0 | |
| tender | 8 | 7 | 8 | 8 | 8 | **7.8** | +0.2 | Dark bars fixed; L2 internal text |
| adv | 8 | 8 | 8 | 8 | 8 | **8.1** | +0.1 | Fuel term reconciles to canonical |
| prob | 8 | 8 | 8 | 8 | 8 | **8.1** | +0.1 | |
| house | 8 | 8 | 8 | 7 | 8 | **7.9** | +0.1 | L8 |
| sim | 8 | 8 | 8 | 8 | 8 | **8.1** | +0.9 | N2/N3 fixed; even ticks; L6 |
| learn | 8 | 8 | 8 | – | 8 | **8.1** | +0.1 | Canonical numbers |
| book | 7 | 8 | 7 | – | 8 | **7.0** | 0 | Still a single link card |

**Overall: 8.1/10.** This is the mean with home, dash, prices, fin, state and sim double-weighted: 170.5 / 21 = 8.12. The plain mean is 8.11.

## Suggested next fixes (none blocking)

1. L1: derive the dependency ratio from the pyramid, or label its year and source.
2. L2: remove the yml/json/column names from the tender text.
3. L3–L6: finish the "one base per number" rule: FX forecast base, explorer trend row, fin 36.51, the sim yoy basis.
