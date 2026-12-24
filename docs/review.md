# Independent review: "Макро шинжээч" lite build

**Date:** 2026-12-24
**Build:** `/home/claude/app/index.html` (1.9 MB), served at http://localhost:8765
**Template referenced (read-only):** `/home/claude/makro-nom/scripts/dashboard_template.html`
**Screenshots:** `/tmp/review/` (`<tab>_<m|d>_<light|dark>_<slice>.png`; `int_*.png` show hovers, drills and popovers; `metrics.json`, `inter.json` hold the raw audit output)

Method: I captured all 17 tabs at 390×844 and 1300×900, in light and dark, as full-page slices (68 pages, about 180 slices). I hovered charts on dash, prices, pop and prob. I opened `data-dt` drills on home and fin, the `abbr.g` glossary popover and the `why()` % popover. I also ran automated checks for page overflow, console errors, tap targets under 32 px, fonts under 11 px, ellipsis truncation, English text runs, NaN/undefined values and WCAG contrast.

## Verdict: **FAIL** (overall 6.4/10, with 4 high-severity defects)

The site is clearly better than the original in `/tmp/pro_before/`. Tiles are calmer, cards are consistent, the header and two-level nav are clean, and the tooltips and drill modals look professional. The home page, learn, MPs and the drill modals are now close to product quality. Several tabs still do not pass as a professional product:

- untranslated English data labels
- an orphaned chart heading
- a simulator whose default state is an empty all-zero chart
- placeholder tabs listed in the main navigation
- a sitewide dark-mode button contrast failure
- the same quantity shown with different numbers or units on different tabs

The last point hurts most for a data site, because it undermines trust.

## Fix status (Fix agent A, 2026-12-24)

| Defect | Status | What changed |
|---|---|---|
| D1 sim English ISIC names | ✅ fixed | `analysis.py` §18: `ISIC18` maps all ҮСХ PPI sub-divisions to official Mongolian names; duplicate «Electricity…air conditioning» skipped (the «…supply» section kept) |
| D2 orphaned Brent heading | ✅ fixed | `<h3>` moved directly above `#fuel-rng` |
| D3 dark `.btn.pri` contrast | ✅ fixed | `--on-acc` (#0b1220 in dark, ≈7.6:1 on #6aa5ff); `--acc-soft` defined for light and dark |
| D4 docs/code placeholder tabs | ✅ fixed | removed from nav (and their panes) when no source is embedded; «Код, аргачлал: GitHub ↗» link in Сурах; docs pane has h1; «Repo:» → «Репо:» |
| D5 same number differs | ✅ fixed | dash reserves/imports shown in тэрбум $; coal «сая тн»; home decimals fixed (12.50%, 14.0%); no space before ₮; real minus «−» in `fmt`; budget amounts ≥1,000 тэрбум → их наяд (`bnT`, drill formulas use one scale via `bnScale`); fuel figures state their basis (Шунхлай ШТС медиан / ҮСХ долоо хоног / ҮСХ сарын дундаж) |
| D6 sim all-zero default | ✅ fixed | preloads «Дизель +10%» demo with a note; chip highlighted; note disappears on edit |
| D7 calculator inputs clipped | ✅ fixed | labelled full-width `.simg` grid |
| D8 truncated tile footnotes | ✅ fixed | `.live .s1` wraps, no ellipsis |
| D10 prob segmented control | ✅ fixed | labels «3 сар / 6 сар / 12 сар», selected = `.on` |
| D13 wrapping dates / repeated units | ✅ fixed | `td.n`, `#fg-tab` first col nowrap; «мян.т», «$/т» moved to headers; forecast path «+N сар» on second line |
| D14 squeezed tables | ✅ fixed | sim tables and dash factor table use `.stk` stacked cards on phone |
| D16 (MP part) red/green deltas | ✅ fixed | neutral grey arrows |
| D18 tap targets | ✅ fixed | coarse/≤600px: `.btn` 36px, `.clampb`, «бүтцийг харах», MP chips ≥32px, checkboxes 18px |
| D19 `--acc-soft` | ✅ fixed | see D3 |
| D21 bell overlap | ✅ fixed | `.pane.on{padding-bottom:72px}` on phone |
| D23 link labels | ✅ fixed | always «задлах ›» |
| D27 leftover English | ✅ fixed | DT_NSO id moved to tooltip; «exchange offer»→«солилцох санал»; «fuel surcharge», «DCA» translated; «Fed»→«ФЕД»; sim month = Mongolian `<select>` |
| D29 `#pane-mkt` | ✅ fixed | removed with its menu entry |
| D9, D11, D12, D15, D16 sparklines, D17, D28 | ➡ Fix agent B | chart-drawing functions |
| D20, D22 (non-fmt paths), D24, D25, D26, D30, D31 | ⏳ open | low severity, not in this pass |

## Automated checks

| Check | Result |
|---|---|
| Console / page errors | **0** (apart from the Inter font request to `cdn.jsdelivr.net`, which this sandbox blocks; it should load in production) |
| Page horizontal overflow at 390 | **None** (`scrollWidth` = 390 on every tab). Wide tables and chip rows scroll inside their own containers |
| NaN / undefined / null in text | 0 |
| Empty cards | 0 by the DOM check, but the docs and code tabs are effectively empty placeholders (see D4) |
| Tap targets under 32 px (mobile) | Many. `.btn` is 30 px tall everywhere; `.clampb` "Дэлгэрэнгүй ▾" is 20 px; breadcrumb "бүтцийг харах" is 19 px; MP `.pl` chips are 25 px; checkboxes are 13×13 |
| Fonts under 11 px | prices: 33 elements, tender: 10, state: 6, home: 4, prob: 4 |
| Ellipsis-truncated text | dash: 6 (tile footnotes), tender: 8 (treemap labels) |
| English text | sim (12 ISIC industry names), fin ("exchange offer"), adv ("fuel surcharge", "DCA"), ex ("DT_NSO_0600_019V1"), code ("Repo:"), sim date input ("January 2027") |
| Contrast failures | dark `.btn.pri` 2.49:1 (sitewide); MP ▲/▼ % 3.3–3.4:1; inflation stacked-bar label "6.0" 2.56:1; adv seasonal heatmap cells 2.5–2.8:1; event labels on fuel/mac charts 2.8–2.9:1; dark "төрийн өмчит" tag 2.2:1 |

## Per-tab scores (1–10)

Columns: Hier = visual hierarchy, Cons = consistency, Phone = readability on phone, Charts = chart quality, Dark = dark mode.

| Tab | Hier | Cons | Phone | Charts | Dark | **Avg** | Notes |
|---|---|---|---|---|---|---|---|
| home | 8 | 7 | 8 | 8 | 8 | **7.8** | Strong. Second KPI row is styled differently and its tiles have big gaps where no sparkline is drawn |
| dash (Ханш) | 7 | 6 | 7 | 8 | 7 | **7.0** | Good charts. Tile footnotes are truncated. Units differ from home (8,636 сая $ here vs 8.64 тэрбум $ on home) |
| prices | 6 | 5 | 6 | 6 | 7 | **6.0** | Orphaned Brent heading. Contradictory prices and growth rates. Calculator inputs clipped. Province map overlaps |
| fin | 6 | 7 | 6 | 7 | 8 | **6.8** | Correct but text-dense. Bold is overused. Bond legend uses emoji squares |
| pop | 7 | 7 | 7 | 6 | 7 | **6.8** | Odd x-axis ticks (1991, 2002, 2013…). Legends wrap and are cut off. Monthly-births lines are hard to tell apart |
| ex | 7 | 8 | 7 | 7 | 6 | **7.0** | Clean. Internal series ID shown. Dark primary button fails contrast |
| state | 6 | 5 | 6 | 6 | 7 | **6.0** | Uses тэрбум and их наяд for the same figure. Legend unit is duplicated. 14-button year grid. Link labels switch between "задлах ›" and "дэлгэрэнгүй ›" |
| mps | 8 | 8 | 7 | – | 7 | **7.5** | Good list. Small chips. Red/green arrows contradict the "not a judgement" note |
| tender | 7 | 7 | 6 | 5 | 5 | **6.0** | Treemap is cramped at 390, with truncated or empty cells. Dark mode shows white group bars and reversed lightness |
| adv | 7 | 7 | 7 | 6 | 7 | **6.8** | Badge widths push titles out of line. Heatmap numbers sit at the top of cells and fail contrast |
| prob | 7 | 6 | 6 | 7 | 7 | **6.6** | Segmented control cut off at 390. Legend unit duplicated ("% — %") |
| house | 6 | 7 | 7 | 6 | 7 | **6.6** | Table squeezed into repetitive cards. Current price not emphasised. All sparklines red |
| sim | 5 | 4 | 5 | 4 | 7 | **5.0** | English ISIC names. Default all-zero empty chart. Squeezed 5-column table. YY-MM ticks |
| learn | 8 | 8 | 8 | – | 8 | **8.0** | Clean, consistent and readable |
| book | 6 | 7 | 7 | – | 7 | **6.5** | A single link card in a mostly empty pane (acceptable for lite) |
| docs | 3 | 4 | 6 | – | 6 | **3.5** | Placeholder: "энэ хуудсанд суулгагдаагүй". No h1, unlike other tabs |
| code | 3 | 5 | 6 | – | 6 | **3.5** | Placeholder. "Repo:" in English |

**Overall (weighted toward the main data tabs): 6.4/10**

## Defects, ranked by severity

### HIGH

**D1. Untranslated English industry names (sim).**
- Where: "Салбар (үйлдвэрлэгчийн үнэ, тээвэр)" table, e.g. "Аж үйлдвэр: Electricity, gas, steam and air conditioning", "Manufacture of paper and paper products"… (12 rows). There is also a duplicate pair: "…air conditioning" and "…air conditioning supply".
- Screenshot: `/tmp/review/sim_m_light_2.png`
- Fix: map the ISIC/NACE names to Mongolian in the data step (ҮСХ publishes Mongolian names), or use a lookup table in the sim renderer. Merge or deduplicate the two "Electricity…" series.

**D2. Orphaned chart heading (prices).**
- Where: "📈 Шатахууны үнэ ба Brent: он цагийн дарааллаар…" is followed by about 3,400 px of unrelated content (station prices, province map, diesel/CPI section) before the chart appears.
- Screenshots: `/tmp/review/prices_m_light_1.png`, `prices_m_light_3.png`
- Cause: template lines 2206–2209 put `<h3>` before `#fuel-st` and `#fuel-cpi`, which are filled later.
- Fix: move that `<h3>` so it sits directly before `<div class="btns" id="fuel-rng">`, and give `#fuel-st` and `#fuel-cpi` their own headings (they already have them).

**D3. Dark-mode primary buttons fail contrast sitewide.**
- Where: white text on `--acc:#6aa5ff` = **2.49:1**. Affects "⬇ Excel", "2019 оноос", "+ Графикт нэмэх", the year buttons in state, and the USD chip in sim.
- Screenshot: `/tmp/review/ex_d_dark_0.png`
- Fix: line 147 `.btn.pri`. In dark mode use `color:#0e131a` on `--acc`, or darken the button fill to around `#2f6fd6`. Example: `:root[data-theme=dark] .btn.pri{color:#0b1220}`. Mirror it in the `prefers-color-scheme` block.

**D4. Placeholder tabs listed in the main navigation (docs, code).**
- Where: both tabs only say that the content is not included in the lite build, with a GitHub link. The docs tab also has no h1.
- Screenshots: `/tmp/review/docs_m_light_0.png`, `code_m_light_0.png`
- Fix: in the lite build, remove these from `.tab[data-p]` and the "Сурах" group, or turn them into a single external link item ("Арга зүй, код — GitHub ↗"). Do not leave empty panes in the nav.

### MEDIUM

**D5. The same quantity shows different numbers on different tabs (trust problem).**
- AI-92 in UB: 2,842₮ (prices list), 2,840₮ (station block), **3,532₮** (Өгөгдөл судлаач). The 3,532 is ҮСХ's monthly figure, but ex shows it with no caveat.
- AI-92 annual growth: +36.4% (prices card) vs "+10%" (station block). Diesel: +81.5% vs +68%.
- Reserves: "8.64 тэрбум $" (home) vs "8,636 сая $" (dash). Imports: "12.29 тэрбум $" vs "12,288 сая $".
- Coal exports: "6.68 сая тн" vs "6.68 сая т".
- Policy rate: "12.5%" vs "12.50%". Inflation: "14%" vs "14.0%".
- State budget: "33,179.2 тэрбум ₮" and "33.18 их наяд ₮" in the same section.
- Screenshots: `home_m_light_0.png`, `dash_m_light_0.png`, `prices_m_light_1.png`, `ex_m_light_0.png`, `state_m_light_0.png`
- Fix: add a single `fmtMoney(value, unit)` rule. Amounts ≥1,000 тэрбум go to их наяд, ≥1,000 сая go to тэрбум. Use one decimal convention per metric. Use one spacing rule for ₮ (currently "3,625.47 ₮" and "3,625.47₮" both appear). When two sources differ, label the source next to the number ("ҮСХ сарын дундаж" vs "ШТС өнөөдөр").

**D6. Simulator's default state looks broken (sim).**
- Where: with no input, every KPI shows "0.0 пп", the "Нөлөө хэзээ ирэх вэ?" chart is a flat line on a −1…1 axis, and the goods table shows forecast = current with 0.0% everywhere.
- Screenshots: `/tmp/review/sim_m_light_0.png`, `sim_m_light_1.png`
- Fix: preload a demo scenario (for example "Дизель +10%") or show an empty-state message ("Дээрх товчоор хувилбар сонгоно уу") in place of a zero chart.

**D7. Fuel cost calculator inputs clipped at 390 (prices).**
- Where: "Ханш" shows "362" (value 3625 cut off) and "Татвар ₮/л" shows "2(".
- Screenshot: `/tmp/review/prices_m_light_4.png`
- Fix: template lines ~1702–1705. Replace `style="width:55px"` / `width:80px` with `min-width:7ch;width:auto`, or use a 2-column grid of full-width labelled inputs on mobile.

**D8. Tile footnotes truncated with "…" (dash "Өнөөдрийн өгөгдөл").**
- Where: "2026-12-23 (өдрий…", "2026 оны 11-р сар ·…", "2026-08-12-ны шийд…", on both mobile and desktop.
- Screenshots: `/tmp/review/dash_m_light_0.png`, `dash_d_light_0.png`
- Fix: line 202 `.live .s1`. Allow two lines (`-webkit-line-clamp:2`) or shorten the text at the source.

**D9. Duplicated units in chart legends (state, prob, prices).**
- Where: "Орлого, их наяд ₮ — их наяд ₮", "Бодлогын хүү % — %", "АИ-92 ₮/л — ₮".
- Screenshots: `/tmp/review/state_m_light_1.png`, `prob_m_light_0.png`, `int_hover_prices_d.png`
- Fix: line 1803 appends `unitL`/`unitR` even when the series name already contains the unit. Either strip the units from the series names (line 1916 etc.) or skip the append when `x.name` already includes the unit.

**D10. Segmented control cut off at 390 (prob).**
- Where: "3 сарын дараа | 6 сарын дараа | 12 сарын да…", with no scroll cue.
- Screenshot: `/tmp/review/prob_m_light_0.png`
- Fix: use shorter labels ("3 сар", "6 сар", "12 сар"), or `flex-wrap:wrap`.

**D11. Tender treemap cramped on phone and wrong in dark mode.**
- Where: labels are truncated ("Барилга, хот б…", "Эрүүл мэндийн …", "Зөвло…"); dozens of unlabeled slivers; the "Зөвлөх" group is squeezed to a sliver. In dark mode the `.tm-hd` group bars are bright white strips, and the largest cell is darkest while smaller cells are bright.
- Screenshots: `/tmp/review/tender_m_light_0.png`, `tender_m_dark_0.png`
- Fix: on screens ≤480 px render a ranked bar list in place of the treemap, or stack the three groups vertically at full width. In dark mode set `#td-map .tm-hd{background:var(--soft);color:var(--ink)}` (line 54) and check the colour ramp direction (`--vz-seq0/1`).

**D12. Seasonal heatmap fails contrast and numbers are top-aligned (adv).**
- Where: values such as "+14" and "-9" in 11 px dark text on 55%-alpha red/green fills (2.5–2.8:1). Numbers sit at the top of tall cells. 12 months need horizontal scrolling on phone.
- Screenshot: `/tmp/review/adv_m_light_3.png`
- Fix: line 268 `.seas td.c{vertical-align:middle;font-weight:600}`. Lower the fill alpha to about 0.35, or use white text when |v| is large. Wrap the first column in `white-space:nowrap`, or abbreviate names on mobile.

**D13. Dates wrap inside table cells.**
- Where: the monthly border-price table splits "2026-" and "11" onto two lines. Import table cells wrap "1,833 / мян.т". The forecast-path table wraps "2027 оны 2-р сар (+3 / сар)".
- Screenshots: `/tmp/review/prices_m_light_4.png`, `prices_m_light_2.png`, `dash_m_light_2.png`
- Fix: `#fg-tab td:first-child, .n{white-space:nowrap}`. Put the unit in the column header ("мян.т") rather than in every cell.

**D14. Narrow, squeezed table columns on phone (sim goods table, dash factor table).**
- Where: product names wrap into 4–5 lines in a column about 80 px wide; the "Хэзээ" column is cut off. In the factor table the explanation column is about 150 px wide and very tall.
- Screenshots: `/tmp/review/sim_m_light_1.png`, `dash_m_light_2.png`, `dash_m_light_3.png`
- Fix: on ≤480 px switch these tables to the stacked-card layout already used in prices/house, or hide the low-value columns.

**D15. Province fuel "map" is just floating dots (prices).**
- Where: there is no country outline. Bubbles overlap labels (Орхон/Булган, Хөвсгөл). In dark mode, low-value bubbles are dark brown and nearly invisible.
- Screenshots: `/tmp/review/prices_d_light_1.png`, `prices_m_dark_2.png`
- Fix: `#fs-map` renderer (line ~2092). Add a simplified Mongolia outline path, apply label collision offsets, and give bubbles a minimum lightness in dark mode. Alternatively drop the map and keep the bar list, which already carries the information.

**D16. Red used as the neutral series colour.**
- Where: every price sparkline (prices cards, house cards) is red even when the price is flat, and red elsewhere on the site means bad. MP asset changes use red ▼ / green ▲ even though the card says "not a judgement".
- Screenshots: `/tmp/review/house_m_light_0.png`, `prices_m_light_0.png`, `mps_m_light_0.png`
- Fix: use `var(--c1)` (or ink) for neutral sparklines. Make MP deltas neutral grey with arrows only.

**D17. Charts: odd ticks and legends that wrap or get cut off (pop, sim).**
- Where: births chart x-ticks are 1991/2002/2013/2024/2035/2046. The working-age legend ends with "— …". The monthly-births chart uses 4 grey/blue lines that can't be told apart. Sim x-axis uses "27-03 … 28-03" (YY-MM), unlike the "2027-02" format used elsewhere.
- Screenshots: `/tmp/review/pop_m_light_1.png`, `pop_m_light_2.png`, `sim_m_light_0.png`
- Fix: generate ticks on 5- or 10-year multiples. Let the legend wrap but never ellipsise. Highlight only the current and previous year and grey the rest. Use a "YYYY-MM" or "2027 3-р сар" tick format.

**D18. Tap targets under 32 px.**
- Where: `.btn` (30 px) is used for nearly every control; `.clampb` "Дэлгэрэнгүй ▾" is 20 px; "бүтцийг харах" is 19 px; MP chips `.pl` are 25 px; checkboxes are 13 px.
- See `inter.json` → `audit`.
- Fix: line 141 `.clampb{padding:6px 0}`; `.btn{min-height:36px}` on `@media (pointer:coarse)`; `input[type=checkbox]{width:18px;height:18px}`.

### LOW

- **D19. Missing dark-mode tag colour.** "төрийн өмчит" uses `var(--acc-soft,#e8f0ff)`, but `--acc-soft` is never defined, so dark mode shows a light-blue pill with grey text (2.2:1). Fix at line 1989: define `--acc-soft` in both themes.
- **D20. Home KPI rows inconsistent** (`home_d_light_0.png`). Row 2 tiles are borderless on grey while row 1 tiles are bordered cards. Tiles without a sparkline leave an empty band. Long labels (ФЕД, PMI) push the value down so baselines don't line up. Fix: one tile style; put a fixed-height empty slot where no sparkline exists; clamp labels to one line.
- **D21. Bell button overlaps content** (`#bell`, line 317). The fixed button covers the right-column values of tiles at the bottom of the viewport on mobile. Add `padding-bottom:72px` to `.pane`, or move it into the header.
- **D22. Hyphen used as minus.** "-234", "-0.49", "-10", "-1,027.9". Use U+2212 "−" in the number formatter.
- **D23. Inconsistent link labels** (state). "задлах ›" and "дэлгэрэнгүй ›" alternate on rows that do the same thing. Pick one.
- **D24. Emoji used as UI elements.** Tender status 🟡🟢, bond legend 🟦🟪🟧🟩, and emoji in every heading. These read as informal. Use CSS swatches/dots like the other legends.
- **D25. Adv list alignment.** The "✅ Хийх" and "⚠ Анхаар" badges differ in width, so item titles start at x≈108 vs x≈120. Give the badge column a fixed width.
- **D26. State year picker.** 14 big buttons ("2026 (1–11 сар)", "2025 (бүтэн жил)"…) take a full screen on phone. Use a `<select>` or a horizontally scrolling chip row.
- **D27. Leftover English/internal text.** "DT_NSO_0600_019V1" (ex), "exchange offer" (fin), "fuel surcharge", "DCA" (adv), "Fed" vs "ФЕД", "Repo:" (code). The month input renders "January 2027" in the browser locale; set `lang="mn"` on the input or use a custom month select.
- **D28. Stacked-bar legend wraps one item per line** (prices import chart at 390). The value labels sit far from the bars on desktop.
- **D29. Unreachable pane.** `#pane-mkt` exists in the DOM with no tab. Remove it from the lite build.
- **D30. Paragraph previews cut mid-sentence.** "Дэлгэрэнгүй ▾" previews end in "…" mid-word, even on source lines ("2026-12-23-нд…"). Acceptable as a pattern, but too frequent; don't clamp source/caption lines.
- **D31. Drill modal on mobile.** The header title is indented about 57 px with no icon. Row descriptions get about 45% of the width because the value column is wide (`int_drill0_m.png`). Stack the value under the title on narrow screens.

## What is now good

- Clear two-level navigation, a sticky header and consistent card radius, shadows and spacing.
- Home: a strong KPI grid, the forecast block and the "Эдийн засгийн бүтэц" drill-down entry.
- Tooltips: dark, compact, with a date header (`int_hover_dash_m.png`, `int_hover_prices_d.png`).
- The `why()` % popover explains the calculation clearly (`int_why_m.png`). The glossary popover works well (`int_abbr_m.png`).
- Drill modals with a donut chart and proportional bars (`int_drillfin_d.png`) are product quality.
- Dark mode is mostly well themed: charts, cards and tables.
- No console errors and no page-level horizontal overflow at 390.

## Minimum to reach PASS

1. Fix D1–D4.
2. Unify number and unit formatting (D5).
3. Fix the sim empty state (D6).
4. Fix the clipped inputs and truncated tiles (D7, D8).
5. Fix the legend unit bug (D9).
6. Fix the treemap on mobile and in dark mode (D11).
7. Fix the heatmap contrast (D12).

Then re-shoot prices, sim, state and tender.

## Fix status — charts (fix agent B, 2026-12-24)

- **D9 — FIXED.** `eventChart` legend skips the unit when the series name already contains it. Verified: state, prob and prices legends no longer repeat the unit.
- **D11 — FIXED.** Under 600 px the treemap becomes a ranked horizontal bar list per group: top 6 buyers, then "+N захиалагч" that filters the list below. All groups share one scale, all names are shown in full, and tap opens the same drill. In dark mode `.tm-hd` now uses `--soft`/`--ink` (no white strips). The ramp floor was raised (18%) so 0% cells stand out from the card. The dark ramp keeps the low = near surface, high = bright anchor (dataviz rule: sequential flips in dark).
- **D12 — FIXED.** New blue (cheap) ↔ grey ↔ red (expensive) diverging steps per mode, each with its own text colour, all ≥5.6:1. Numbers are vertically centred and use tabular figures, the name column is sticky, and the caption was updated (green → blue for CVD safety).
- **D15 — FIXED.** Phone (<500 px): the map is hidden and the ranked ₮-vs-UB bar list is the main view (the value column no longer clips). Desktop: overlapping bubbles are pushed apart, the colour floor is 45% so bubbles show in dark mode, text colour switches per theme, and a 2 px surface ring was added.
- **D16 (sparklines) — FIXED.** Price and house sparklines use neutral `--c1` with an end dot. MP arrows are not chart code and stay with agent A.
- **Deferred items — DONE.**
  - Moved to `--c` tokens: DRC (8 tokens plus grey), hh-hist (top 7 categories plus a grey "Бусад" fold, 2 px gaps), simTimeline/simLag, soc-births (current year c1, previous year c2, older years grey), demoOutlook, the pyramid and hh-bars.
  - New `VZ.tip()` shared tooltip, used on hh-hist, fsGeo circles, fs-bars and pyramid rows.
- **Sim — FIXED.** When every effect is 0, the timeline shows an empty-state card in place of a flat zero chart. Ticks now read "2027-03", not YY-MM. The lineChart `xl` ticks skip labels that would collide with the edge-anchored last label.
