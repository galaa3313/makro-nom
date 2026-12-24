# Independent re-review: "Макро шинжээч" lite build (round 3)

**Date:** 2026-12-24
**Build:** `/home/claude/app/index.html` (1.94 MB, mtime 12:59), served at http://localhost:8765
**Baseline:** `docs/review2.md` (7.4/10 FAIL, 1 HIGH) and the fix agent's status table at its end. I checked every claim in that table myself instead of taking it on trust.
**Screenshots:** `/tmp/review3/`.
- `<tab>_<m|d>_<light|dark>_<n>.png`: all 15 tabs at 390×844 and 1300×900, light and dark, full page, with every `<details>` opened.
- `int_*.png`: chart hovers (dash, prices, pop, prob), home and fin drills, glossary popover, `fuelWhy` popover.
- `zoom_sim_fxd_{light,dark}.png`: the sim draw widget.
- Raw data: `metrics.json`, `inter.json`.

**Scripts:** `/tmp/revscripts3/`. These are copies of the round-2 scripts, with `shots.py` changed to open collapsed sections. New: `txt.py` (cross-tab text grep), `zoom.py`, and inline checks for the forecast base and the sim-vs-prices numbers.

Navigation is now two levels: a group row (Нүүр / Эдийн засаг / Төр, ил тод / Тендер / Шийдвэр, таамаг / Сурах) and a sub-tab row. `goTab()` still reaches all 15 panes. No pane has its own internal sub-tabs. The segmented controls (3/6/12 сар, Төсвөөр/Тоогоор, Бүгд/Шатахуун…) were exercised.

## Verdict: **FAIL** (narrow). Overall **7.7/10**, with no HIGH defects left.

The four "minimum to PASS" items from round 2 are all fixed:
- R1 product-card overlap
- the budget label in fin vs state
- the `.fxd-bar` widget
- the pop ticks and legend

The build is clean on every mechanical check: 0 console errors, 0 overflow at 390, 0 NaN, 0 hyphen-minus, and the only contrast hits are known false positives.

It still falls short of 8 because number integrity is the core promise of a macro site, and it breaks in new places:
1. On the main prices table, the "12 сарын дараа" figure is computed from the monthly average, while "Одоо" shows the weekly price (7 rows).
2. The sim tab gives two different answers for "дизель +10% → инфляц".
3. Flour has a different "Одоо" price on prices and on sim.

## Automated checks

| Check | Result |
|---|---|
| Console/page errors | **0** at 390 and 1300, both themes. The only failure is the blocked Inter font from cdn.jsdelivr.net, which is a sandbox issue |
| Page horizontal overflow at 390 | **None**: `scrollWidth` = 390 on all 15 tabs. `ovf.py` finds no element overflowing outside a clipping scroller. The wide tables and chip rows sit inside scroll containers |
| Overflowing text boxes (`ovl.py`) | prices 0 (was 20), state 0 (was 30). home 1: the intentional `.qq` "Юунаас эхлэх вэ?" scroll row |
| NaN / undefined / null / Infinity | 0 |
| Ellipsis truncation | 1 on phone: state `span.achip` "👥 213 мянга гаруй хүн (хоёр бүлэг нийлээд)" is cut |
| Tap targets < 32 px (touch emulation, non-inline) | Summary toggles, MP links and `.fxd-bar` are fixed. `.fxd-bar` buttons compute to 38 px under `pointer:coarse`, as claimed. Remaining: standalone source links inside table cells, 14–16 px tall. Examples: home `span.s > a` "Монголбанк" and "Сангийн яам · ҮСХ"; fin bond table "Албан" and "Гаргагч" (×10); state "Эрдэмтранс" and year cell "2017"…"2022". Also tender checkbox `label` at 19 px and checkbox inputs at 18 px with no padded label (prices, ex, prob) |
| Fonts < 11 px | home `span.u` units at 9.6 px (not done, as admitted); state `.kt-u` at 10.8 px; home `.oldb` "⏳ хуучин" at 10.5 px |
| English/internal text | Clean. "Fed", "NSO", "TradingView", "Screenshot" and "Snip" are all gone. Remaining are acceptable terms: RMSE, PPP, TOP-20, Pink Sheet, Cbonds/Fitch, and domain names |
| Hyphen as minus | 0 on all tabs |
| Contrast (`con.py`) | Only the known false positives: tender `tm-sw` and `color()` parsing on `.lv`/`.cf`, checked by eye. The prob dark event title is now ink with a coloured dot (`prob_m_dark_1.png`), so R7a is fixed |

## Status of the round-2 defects (verified)

| # | Status | Evidence / remaining |
|---|---|---|
| **R1** prices card text under the sparkline | ✅ fixed | `prices_m_light_0.png`: `.sub` wraps (`ws=normal`, `sw=w=160`), with no overlap in either theme |
| R2 / D5a 2026 budget fin vs state | ✅ fixed (labelled) | fin: "Яагаад «Төр» табын 2026 оны тооноос өөр вэ?". state: "Мөнгө табтай тулгах" line. I checked the arithmetic: 28.8×1.184 = 34.1, 30.4×1.144 = 34.8, balance −0.7 |
| D5b AI-92 2,842 / 2,840 / 3,532 | ⚠ partly | The `fuelWhy` popover (`int_why_m.png`) labels the bases. But the card still pairs "Одоо 2,842₮" with "Жилд +36.4%", and that +36.4% is 3,532 against 2,590. Measured on the weekly price the rise is +9.7%. The popover never explains why the price fell about 20% between the Nov average and 12-21. See N1 |
| D5c "$X тэрбум" | ✅ fixed | "40.2 тэрбум $" and "8.64 тэрбум $" on every tab |
| D5d tender format | ✅ fixed | "1.19 их наяд ₮" header, with "479.91 тэрбум ₮" rows |
| D5e/f 14% vs 14.0%, +82% vs +81.5% | ❌ open (admitted) | home/adv "Инфляц 14% → 9%"; sim "дизель +82%, АИ-92 +36%" |
| R3 sim `.fxd-bar` | ✅ fixed | dark `.on` = #0b1220 on #6aa5ff; 38 px on coarse pointers; tag "3,625.4" inside the frame; "өөр график" and "дэлгэцийн зураг" wording (`zoom_sim_fxd_dark.png`) |
| R4 / D17 ticks | ✅ fixed | births 2000/2020/2040; working-age 5-year ticks; legends full, with swatches. The sim bar ticks no longer collide. Minor: the sim line chart "Нөлөө хэзээ ирэх вэ?" ticks 2027-03 / 2027-07 / 2028-03 are unevenly spaced |
| R5 "5 гол дүгнэлт" | ✅ fixed | "Гол дүгнэлт (7)" |
| R6 sim length | ✅ fixed | §3, the draw widget and §4 are closed `details.simfold`; phone height is 9,274 px |
| R7 dark prob label, state `td.n` | ✅ fixed | |
| R8 pop 65+ figures | ❌ open | "0.20 сая" / "180 → 573 мянга" / "2025 бодит 205 мянга" in one section (`pop_m_light_1.png`) |
| D20 home row 2 | ✅ fixed | Same card style; compact list rows on phone; empty sparkline bands removed |
| D22 hyphen | ✅ fixed | 0 hits |
| D24 emoji legends | ✅ fixed | CSS swatches and ✓/⚠/✕ tags |
| D25 adv badge column | ✅ fixed | Titles align (fixed 86 px column on phone) |
| D26 state year grid | ✅ fixed | One scroll row: 2027 ✓, 2026 ~ (selected), 2025… |
| D27 English leftovers | ✅ fixed | |
| D31 drill modal phone | ✅ fixed | Full-screen sheet; title at the left edge; full-width description (`int_drill0_m.png`, `int_drillfin_m.png`) |
| D11 faint largest tender bar (dark) | ❌ open (low) | `tender_m_dark_0.png`: "Боловсрол… 479.91" bar almost merges with its track |
| D16 tender reject bars all red | ❌ open (low, admitted) | |
| D30 clamped previews | ❌ open (low, admitted) | |
| Dark light-background status tags | ❌ open (low) | state "✕ Эрсдэлтэй" and "✓ Хэвийн" pills keep light pastel backgrounds in dark (`state_d_dark_0.png`). Readable, but not tokenised |

## New defects and regressions

No layout regressions were found from the new two-level nav or the fold changes. The new defects are all about **numbers**:

**N1 — MED. Prices table: "Одоо", "Таамаг %" and "12 сарын дараа" use different bases.**
- Where: `#an` table/cards (prices). On rows that have a weekly ҮСХ price, "Одоо" shows the weekly price. The forecast and the % are computed from the November monthly average.
- Example: Үхрийн мах, ястай: Одоо 32,241₮, Таамаг +17.6%, 12 сарын дараа ≈35,231₮. The implied change from the shown price is +9.3%.
- The same mismatch, over 1 pp, appears on 7 rows: Хонины мах (17.9 vs 11.3), Үхрийн мах ястай (17.6 vs 9.3), Үхрийн мах цул (18.0 vs 11.3), Адууны мах (12.8 vs 9.6), Гурил 1-р (14.3 vs 12.9), Гурил 2-р (10.8 vs 9.7), Өндөг (8.0 vs 5.1).
- AI-92 and diesel go the other way: the forecast is based on the weekly price, but "Жилд өссөн" is based on the monthly average.
- A reader multiplying across the row gets a wrong answer.
- Fix: compute "Таамаг %" against the displayed "Одоо", or show the monthly average as "Одоо" with the weekly price as the sub-line.

**N2 — MED. Sim gives two answers for the fuel→inflation pass-through, and the prices/adv tabs give a third.**
- Sim §2, preset "Дизель +10%": total inflation **+1.1 пп**, starting **2027-02 (1 month)**. With "Хоёулаа +10%" it gives +1.6 пп.
- Sim §4, "Инфляцад үзүүлэх нөлөө", in the same tab: "Бензин 10% → +1.9 пп · дизель 10% → **+1.6 пп** (~**3 сарын** дараа)". That implies about +3.5 пп for both fuels.
- prices, adv and learn: "Бензин 10% өсөхөд ≈+1.9 пп, ~3 сар".
- Either reconcile the two models or label §4 as a different (single-factor) model, with its relationship to the §2 result stated.

**N3 — MED-LOW. The same item has a different "Одоо" price on two tabs.**
- Гурил, 1-р гурил: prices 2,565₮ (weekly); sim 2,533₮ (monthly, the sim base). Meat rows are likely the same.
- Part of the same root cause as N1.

**N4 — LOW-MED. AI-92 12-month forecast: prices ≈2,978₮ (+4.8%) vs Өгөгдөл судлаач ≈4,0xx₮.**
- The explorer's default series is AI-92 UB, and its trend extrapolation from 3,532 points the other way from the prices tab (`ex_m_dark_0.png`).
- The explorer does label its method "энгийн чиг таамаг", but it is the default view and sits one tab away. Add a one-line cross-reference.

**N5 — LOW. The state "2025 оны төсөв" card mixes periods.**
- Its 4th tile "Засгийн газрын өр 36.51" is the 2026 Q3 figure, with no date shown.
- The 1st tile "Нийт орлого 33.18" (total) is a different basis from home and learn "30.3 их наяд₮ орлого" (balanced). It is explained inside the tile.
- Debt precision is mixed: 36.51 in the tiles, 36.5 in the narrative and table.

**N6 — LOW. Small layout issues.**
- prob "▼ Бууруулсан" wraps onto 2 lines in the history bar list at 390, so its bar row is out of line (`prob_m_dark_1.png`).
- dash "Импорт" tile repeats the same number twice: "жилд +19.5% … жилээр 19.5%".
- state `.achip` is truncated with an ellipsis.
- The floating bell covers the end of the explorer chart's forecast line, and the MP party chips, at 390.

## Per-tab scores (1–10)

| Tab | Hier | Cons | Phone | Charts | Dark | **Avg** | Δ | Notes |
|---|---|---|---|---|---|---|---|---|
| home | 8 | 8 | 8 | 8 | 9 | **8.2** | +0.4 | D20/D31 fixed. Two forecast bases in one card ("3,604₮-өөс +6.5%" vs "3,625₮-өөс +5.9%"), labelled; 9.6 px units |
| dash | 8 | 8 | 8 | 8 | 9 | **8.2** | +0.2 | Clean. Import tile repeats 19.5% |
| prices | 8 | 6 | 8 | 7 | 8 | **7.4** | +1.0 | R1 fixed, popover added. N1 base mismatch on 7 rows; AI-92 YoY base; event cluster "6–16" still dense |
| fin | 8 | 8 | 8 | 7 | 8 | **7.8** | +0.8 | Budget reconciled and arithmetic verified. 50.8 vs 50.85 precision; small table source links |
| pop | 8 | 7 | 8 | 8 | 8 | **7.8** | +1.0 | Ticks and legends fixed. R8 65+ figures remain |
| ex | 8 | 7 | 7 | 8 | 8 | **7.6** | −0.2 | N4 forecast contradicts prices; squeezed result table at 390; bell over the chart |
| state | 8 | 7 | 8 | 8 | 7 | **7.6** | +1.0 | Year chips and reconciliation good. N5 period mix; pastel tags in dark; truncated chip |
| mps | 8 | 8 | 8 | – | 8 | **8.0** | 0 | |
| tender | 8 | 8 | 8 | 7 | 7 | **7.6** | +0.2 | Faint largest bar in dark; all-red reject bars |
| adv | 8 | 8 | 8 | 8 | 8 | **8.0** | +0.2 | Badge column and count fixed; model arithmetic checks out (6.6+0.8−3.1 = 4.3; ½·14+½·4.3 = 9.2) |
| prob | 8 | 8 | 8 | 8 | 8 | **8.0** | +0.4 | Dark label fixed; "Бууруулсан" wrap |
| house | 8 | 8 | 8 | 7 | 8 | **7.8** | +0.2 | Real = nominal − 9.2 used consistently with adv (−2.7%) |
| sim | 7 | 6 | 8 | 7 | 8 | **7.2** | +1.0 | R3/R4/R6 fixed. N2 internal contradiction; N3 flour price; uneven ticks |
| learn | 8 | 8 | 8 | – | 8 | **8.0** | 0 | |
| book | 7 | 8 | 7 | – | 8 | **7.0** | +0.2 | Single link card |

**Overall: 7.7/10.** This is the mean with home, dash, prices, fin, state and sim double-weighted. The plain mean is 7.75.

## Remaining defects, ranked

1. **MED, N1:** prices "Одоо" (weekly) vs "Таамаг %" and "12 сарын дараа" (monthly base) on 7 rows, plus AI-92 YoY. Look in the `#an` table row builder (goods `last` / `fc_price` vs the weekly override).
2. **MED, N2:** sim fuel→CPI: §2 diesel +10% = +1.1 пп after 1 month, vs §4 "дизель 10% → +1.6 пп (~3 сар)", vs prices/adv/learn "бензин 10% → +1.9 пп, ~3 сар". Look at the sim §4 `details.simfold` "Шатахууны бусад тооцоо" and at the `#sim-pre` result tiles.
3. **MED-LOW, N3:** sim "Одоо" uses the monthly price and prices uses the weekly one (Гурил 1-р 2,533 vs 2,565). Sim item cards vs the `#an` row.
4. **LOW-MED, N4:** explorer AI-92 trend forecast (~4,000) vs prices 2,978; add a cross-reference note.
5. **LOW, D5b remnant:** `fuelWhy` should say why the weekly price is about 20% below the Nov average, or show YoY on the weekly basis (+9.7%).
6. **LOW, R8:** pop 65+ 0.20 сая / 180→573 / 205 мянга.
7. **LOW, N5:** state "2025 оны төсөв" debt tile has no period; mixed total/balanced revenue vs home/learn; 36.51 vs 36.5.
8. **LOW:** tap targets: source links in table cells at 14–16 px (`td > a`, `span.s > a`); tender checkbox labels at 19 px.
9. **LOW:** dark: tender largest bar faint (D11); state pastel status pills; tender reject bars all red (D16).
10. **LOW, N6:** prob "Бууруулсан" wrap; dash import tile repeats 19.5%; state `.achip` ellipsis; bell overlapping the explorer chart; uneven sim line ticks; `span.u` 9.6 px; D5e/f rounding style; D30.

## Minimum to reach PASS

1. **N1:** make "Таамаг %" and "12 сарын дараа" agree with the displayed "Одоо" on every prices row, and with sim's "Одоо" (this also fixes N3).
2. **N2:** make sim §2 and §4 tell the same pass-through story (or label §4 as a different model, with the relationship stated).
3. Add a one-line cross-reference on the explorer's default AI-92 forecast (N4).

These are data-wiring fixes, not layout ones. They would lift prices, sim and ex to about 8 and the overall score to about 8.0.

## Fix status (fix agent, round 3 → 4)

Rebuilt with `analysis.py` → `build_dashboard.py` → `/home/claude/app`. `node --check` passes on the inline scripts and `fxdraw.js`. `site_check.py --no-shots`: **FAIL 0**, WARN 4 (all known). The new check 17 PASSes on 20 rows. Re-ran `/tmp/revscripts3/` tap/ovf/ovl/misc/txt/con/inter: 0 errors, 0 page overflow, contrast hits are only the known false positives. Changed areas were screenshotted at 390/1300 in light and dark (`/tmp/fix3/`).

| # | Status | What changed / evidence |
|---|---|---|
| **N1** prices base | ✅ fixed | One base rule in `analysis.py`: if a weekly ҮСХ price exists, "Одоо" = weekly, "12 сарын дараа" = Одоо × (1 + fc%), and "Жилд өссөн" = weekly price ÷ same week last year (`yoy_w`, ±10 days). Otherwise everything uses the monthly average (`base` = "month"). The monthly-based 12m value is kept as `fc_price_m` and shown in the popover. Example: Үхрийн мах ястай 32,241 → 37,915 (+17.6%), yoy +49.1% weekly (monthly +44.8% in popover). AI-92: Одоо 2,842, yoy **+9.7%** weekly (2,842 ÷ 2,590 on 2025-12-22), 12m 2,978 (+4.8%). Diesel 5,265 → 4,480 (−14.8%; implied −14.9). All 20 rows are within 0.1 pp |
| **N3** flour sim vs prices | ✅ fixed | `fuel_pass.goods` gets `week`/`week_date` from the matching prices row. Sim "Одоо" = 2,565₮ (weekly; monthly 2,533 as sub-line), and the sim forecast price is based on it |
| **N2** fuel→CPI | ✅ fixed | New `fuel_cpi_canon` from the combined-index model (Overall β_mix 0.157, lag 1, w 0.71): both +10% → **+1.6 пп**, diesel only **+1.1**, AI-92 only **+0.5**, Brent 10% → +0.5, ~1 сар. Used in prices (AI-92 + diesel cards), learn (lags list and Q&A), sim §4, and the adv tariff item. The adv inflation-forecast card keeps its own coefficient (+1.9 пп, AI-92 proxy, 3 сар) because the 9.2% forecast depends on it; it is now labelled "энэ таамгийн загварынх" with the canonical number beside it. Sim §4 also labels the old single-fuel regressions (+1.9/+1.6) with a one-line reconciliation |
| **N4** explorer forecast | ✅ fixed | `#ex-fcnote` under the chart: "Тасархай шугам = энгийн чиг таамаг… Сайтын загварын таамаг (Бензин АИ-92): ≈2,978₮ — «Одоо» 2,842₮-өөс +4.8%", with a link to «Үнэ, инфляц». Matched by the series key, so it works for any goods row |
| **N5** fuelWhy | ✅ fixed | The popover now reads the weekly path from data (`wk_hist`): "3,592₮ (10-19-с) → 3,442₮ (11-23-с) → 2,842₮ (12-07-с)", Nov weeks 3,442–3,592, current price −19.5% vs the Nov average. It also explains that yoy and 12m use the same weekly base |
| **N5b** state 2025 card | ✅ fixed | Debt tile = **2025 оны эцэс 35.4 их наяд ₮** (ДНБ-ий 39.4%), plus "одоо 36.5 (2026 оны III улирлын эцэс)". Gov debt uses one formatter (`tn`, 1 dp) on the home map and state too. The revenue tile names its balanced part as the home/learn "30.3 их наяд ₮ орлого"; learn now says "тэнцвэржүүлсэн орлого" |
| **R8** pop 65+ | ✅ fixed | Pyramid tiles are all in "мянга" with the label "2025 он, бодит (ҮСХ насны бүтэц)" (65+ = 205 мянга). The outlook tile is "Ахмад (65+): ҮСХ төсөөлөл 2025 → 2050: 180 → 573 мянга", and the actual (бодит) 205 мянга is shown as +14% vs the projection base |
| **D5e/f** rounding | ✅ fixed | Inflation is 1 dp everywhere (adv/home "14.0% → 9.2%", prob deposit line). Fuel yoy is 1 dp (dash tile "Дизель +81.5%", sim §4 row, adv texts), with the basis stated ("сарын дунджаар" / "долоо хоногоор") |
| D5b remnant | ✅ fixed | Via N1 and N5. The ШТС tiles also use the true same-week yoy now |
| Tap targets | ✅ fixed | Coarse/≤600px: `td > a`, `td > b > a`, `td .sub a`, `span.s > a`, `details.srcd li > a` are inline-block with 8 px padding and negative margin (34–37 px, row height unchanged). `ul.tchk label` and the explorer option labels are ≥36 px. The bare 18 px checkbox inputs remain, but the label around each is the hit area |
| D11 faint tender bar | ✅ fixed | `.tm-rb i` has a 1 px inset outline from `--vz-seq1`, so the 0%-awarded bar separates from its track in dark |
| D16 reject bars | ✅ fixed | Neutral `--vz-base` (a count, not a bad value). The how-to text says "Саарал зураас" |
| State pastel pills | ✅ fixed | `LC` now uses tokens (color-mix of `--good`/`--warn`/`--bad`, plus a new `--warn` token with light and dark values) |
| prob "▼ Бууруулсан" | ✅ fixed | `.pbar` label column is 104 px with `nowrap` (21.7 px row at 390) |
| dash import 19.5% twice | ✅ fixed | The last line is now "2026 оны 11-р сар хүртэл (оны эхнээс)". The yoy shows once |
| state `.achip` ellipsis | ✅ fixed | `.achip` wraps (`white-space:normal`) |
| Bell over explorer/MP | ✅ fixed | On ≤600 px the bell hides while scrolling down and returns on scroll up, at the page top or bottom (checked: `bhide` at y=700, shown after scrolling up) |
| Sim line ticks | ✅ fixed | `lineChart` with `opt.xl` picks a step that divides n−1, so labels are evenly spaced from the start: 2027-01 / 2027-08 / 2028-03 |
| home `span.u` / `.kt-u` / `.oldb` | ✅ fixed | `font-size:max(11px,.6em)`; `.oldb` is 11 px |
| site_check | ✅ added | Check **17.prices-base** reads each `#pr-tab` row (Одоо, 12 сарын дараа, Таамаг %) and FAILs if the implied % differs by more than 1 pp |
| D30 clamped previews | ⏸ not touched | Out of scope for this round |
