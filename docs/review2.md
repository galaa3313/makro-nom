# Independent re-review: "Макро шинжээч" lite build (round 2)

**Date:** 2026-12-24
**Build:** `/home/claude/app/index.html` (1.93 MB, mtime 12:12), served at http://localhost:8765
**Baseline:** `docs/review.md` (6.4/10 FAIL) and its fix-status tables
**Screenshots:** `/tmp/review2/`. Files are named `<tab>_<m|d>_<light|dark>_<slice>.png`. `int_*.png` show hovers, drills and popovers. `zoom_*.png` are close-ups of the new defects. Raw audit data is in `metrics.json` and `inter.json`.
**Scripts:** `/tmp/revscripts2/` (copies of round-1 scripts, plus `tap.py`, `ovl.py`, `ctx.py`, `misc.py`)

Method: I captured all 15 tabs at 390×844 and 1300×900, in light and dark (60 full pages). I hovered charts on dash, prices, pop and prob, and opened the home and fin drills, the glossary popover and the `why()` popover. Automated checks covered:
- page and unclipped element overflow
- console errors
- NaN/undefined
- overflowing text boxes (`scrollWidth > clientWidth` with no clipping)
- non-inline tap targets under 32 px
- fonts under 11 px
- English runs, with their context
- hyphen used as a minus sign
- WCAG contrast in both themes

## Verdict: **FAIL**. Overall **7.4/10**, with 1 high-severity defect, which is a regression.

This round brought a large, real improvement:
- 22 of the 31 round-1 defects are fully fixed, including all four previous HIGH items.
- Sim now uses Mongolian names and opens on a demo.
- The treemap and heatmap work again.
- Dark buttons, units and legends are fixed.
- docs/code are gone from the nav.

It does not pass, for three reasons:
1. A concurrent fix (D13 `td.n{white-space:nowrap}`) broke the first screen of the prices tab on phones. Source text now runs underneath the sparklines on every product card.
2. The numbers still do not agree across tabs in places that matter, such as the 2026 budget and AI-92.
3. A new sim widget, "Ханшийн таамгаа зурах", arrived with its own dark-contrast failure, overflow and small buttons.

## Automated checks

| Check | Result |
|---|---|
| Console/page errors | **0**. The only failure is the blocked Inter font request to cdn.jsdelivr.net (sandbox only) |
| Page horizontal overflow at 390 | **None**. `scrollWidth` = 390 on every tab, and no element overflows outside a scrolling container |
| Overflowing text boxes | **prices: 20** (product-card `.sub` lines under sparklines, see R1). state: 30 (PM-table `td.n` "1/1" spills by 7 px; budget-row headers spill by 15 px). home: 1 (12 px) |
| NaN/undefined/null | 0 |
| Ellipsis truncation | 0 on phone. Desktop treemap labels end in "…", which is acceptable |
| Tap targets < 32 px (non-inline) | Mostly fixed. Remaining: `summary` toggles "ℹ️ Энэ графикийг яаж унших вэ?" at 28 px (all tabs), state "Юу гэсэн үг вэ?" at 19 px (×5), MPs "Он бүрээр, эх сурвалж" at 20 px (×20) and MP name links at 19 px, sim `.fxd-bar` buttons at 28 px (≈14 buttons) |
| Fonts < 11 px | home `span.u` units at 9.6 px; prices/prob SVG event numbers at 10 px. Previously prices had 33 |
| English/internal text | dash "Fed-ийн хүү" (factor name, beside «ФЕД»); prices "DT_NSO_1400_010V2" in the border-price source note; sim "(TradingView шиг)", "Screenshot / Snip". learn "lag / yield / pass-through" is glossary usage and is OK |
| Hyphen as minus | Fixed in `fmt`, still in narrative strings: home/adv "-3.1 пп", adv "-2.7%", "(-15%)", pop "(-2,294)", "(-2,178)", "-25.9%" |
| Contrast failures (real) | **dark sim `.fxd-bar button.on` white on #6aa5ff = 2.49:1** (the D3 bug again, in new code); prices stacked-bar label "6.0" white on grey = 2.56:1 (unchanged); prices "3.6" = 4.42; event labels on fuel/mac charts 2.8–2.9:1 (unchanged); **dark prob event "2025-03-07 · Бодлогын хүүг 12%" purple = 2.28:1**; pop legend year "2022" grey = 2.55 (light) and 2.97 (dark); MPs avatar "НН" white on mustard = 2.60:1. The tender `tm-sw` and adv/sim `.lv` hits were script false positives (oklab/`color()` parsing) and were checked by eye |

## Status of the round-1 defects

| # | Status | Evidence / remaining |
|---|---|---|
| D1 sim English ISIC | ✅ fixed | `sim_m_light_3.png`, all Mongolian |
| D2 orphaned Brent heading | ✅ fixed | `prices_m_light_3.png`, heading sits directly above the range buttons |
| D3 dark `.btn.pri` | ⚠ partly | `.btn.pri` fixed (`ex_m_dark_0.png`); the new `.fxd-bar button.on` (index.html l.987, `color:#fff`) is 2.49:1 in dark |
| D4 docs/code placeholders | ✅ fixed | removed from nav and DOM |
| D5 same number differs | ⚠ partly | Units are much better (тэрбум $, сая тн, `bnT`, labelled fuel bases). Still wrong: (a) **2026 budget: fin «Товч дүгнэлт» = revenue 33.2 (balanced 28.8) / expense 30.4 / balance −1.58 их наяд; state 2026 table = 34.1 / 34.8 / −0.7** (state's is a "year-end estimate" but sits next to the YTD figures with no reconciliation); (b) AI-92 2,842₮ +36.4% (card) vs 2,840₮ "+10%" (station block) vs 3,532₮ (ex). Labelled, but it still implies a 20% fall in one month with no explanation; (c) "$40.18 тэрбум" / "нөөц $8.64 тэрбум" / "$8.6 тэрбум" (fin, home drill) vs "40.2 тэрбум $" / "8.64 тэрбум $" (state, home tiles); (d) tender "~1,194 тэрбум₮" vs "1.19 их наяд ₮" in the same section; (e) "14%" in narratives vs "14.0%" in tiles; (f) diesel "+82%" vs "+81.5%" |
| D6 sim all-zero default | ✅ fixed | Diesel +10% demo with a note |
| D7 calculator inputs | ✅ fixed | `prices_m_light_4.png` |
| D8 tile footnotes | ✅ fixed | `dash_m_light_0.png` |
| D9 legend unit duplication | ✅ fixed | state, prob, prices |
| D10 prob segmented control | ✅ fixed | "3 сар / 6 сар / 12 сар" |
| D11 tender treemap | ✅ fixed | bar list on phone; dark headers fixed. Minor: the colour encodes "% reported", so the biggest buyer's bar is the faintest, and in dark it almost merges with the track |
| D12 adv heatmap | ✅ fixed | contrast and centring OK in both themes |
| D13 wrapping dates | ✅ fixed, **but caused R1** | the l.218 `td.n{white-space:nowrap}` rule hits the stacked product cards |
| D14 squeezed tables | ✅ fixed | stacked cards (sim cards are very tall, see R6) |
| D15 province map | ✅ fixed | hidden on phone; desktop bubbles separated and visible in dark |
| D16 red neutral series | ✅ fixed | sparklines `--c1`, grey MP arrows. Tender rejection-reason bars are still all red |
| D17 chart ticks/legends | ⚠ partly | births x-ticks still 1991/2002/2013/2024/2035/2046 (`pop_m_light_1.png`); working-age legend still ends "· —" and is cut off; monthly births improved; sim ticks are now "2027-03" but **"2027-12" and "2028-03" collide** in `simLagDraw` (`zoom_sim_ticks.png`) |
| D18 tap targets | ⚠ mostly | see table above |
| D19 `--acc-soft` | ✅ fixed | dark "төрийн өмчит" ≈5.5:1 |
| D20 home KPI rows | ❌ open | row 2 still a different style, with empty sparkline bands on desktop (`home_d_dark_0.png`) |
| D21 bell overlap | ✅ fixed | `.pane.on` padding-bottom 72 px |
| D22 hyphen minus | ⚠ partly | narrative strings, see above |
| D23 link labels | ✅ fixed | |
| D24 emoji as UI | ❌ open | bond legend 🟦🟪🟧🟩 (fin), 🟢🔴🟡 status tags (state, tender) |
| D25 adv badge alignment | ❌ open | titles start at different x after "✅ Хийх" vs "⚠ Анхаар" |
| D26 state year grid | ❌ open | still 14 buttons, about 300 px tall on phone |
| D27 leftover English | ⚠ partly | "Fed-ийн хүү" (comes from the MODEL factor name), "DT_NSO_1400_010V2" (l.2617), sim "TradingView / Screenshot / Snip" |
| D28 stacked legend | ✅ mostly | one line at 390; the "6.0" label contrast remains |
| D29 `#pane-mkt` | ✅ fixed | |
| D30 clamped previews | ❌ open (low) | |
| D31 drill modal on phone | ❌ open | title still indented about 57 px; description column about 45% wide (`int_drill0_m.png`) |

## New regressions and new defects

**R1 — HIGH (regression). Prices product cards: text runs under the sparkline.**
- Where: every product card in `#an` on phone, light and dark. The line "12-21 долоо хоног (ҮСХ) · эх сурвалж", "…УБ-ын ихэнх ШТС · Шунхлай ХХК" and "өмнөх 7 хоногоос +1.0%" no longer wraps. It overflows its 160 px cell by up to 59 px and the sparkline is drawn over the words.
- This is the first content a phone user sees on «Үнэ, инфляц».
- Evidence: `prices_m_light_0.png`, `prices_m_light_1.png`, `zoom_prices_sub.png`. Compare with round 1, `/tmp/review/prices_m_light_0.png`, where it wrapped correctly.
- Cause: index.html l.218 `td.n,#fg-tab td:first-child{white-space:nowrap}` (the D13 fix). The rule is inherited by `td.n > div.sub`.
- Fix: `#an td.n .sub{white-space:normal}`, or scope the nowrap rule to `td.n` that hold only a number.

**R2 — MEDIUM. The 2026 budget contradicts itself across tabs (fin vs state).** See D5(a). Both use "2026, through November". Either give both the same basis, or label state's column "оны эцсийн тооцоо (таамаг)" and show the YTD actual next to it.

**R3 — MEDIUM. New sim widget "✏️ Ханшийн таамгаа зурах" (`.fxd-bar`, l.985–1033) was not built to site standards.**
- dark `button.on` 2.49:1
- buttons 28 px tall
- the last-price tag "3,625.4" sticks out past the chart card's right edge (`zoom_sim_tag.png`, both themes)
- third-party brand names in the UI ("TradingView шиг", "Screenshot / Snip")

**R4 — LOW.** `simLagDraw` x-tick labels collide ("2027-12" over "2028-03"). The bars also do not line up with their tick months.

**R5 — LOW.** adv heading says "🎯 5 гол дүгнэлт" (l.652), but the list has 7 items.

**R6 — LOW.** The sim tab has grown to 12,135 px on phone (it was about 9,700). It now has 29 + 21 + 29 stacked cards and 4 sections, and §4 "Шатахууны бусад тооцоо" squeezes long paragraphs into a 2-column grid at 390. Collapse the lower sections by default, or show the top 8 rows.

**R7 — LOW.** dark prob event label "2025-03-07 · Бодлогын хүүг 12%" in purple is 2.28:1. State PM-table `td.n` ("1/1", "4/5") overflows by 7 px because of l.295 `#pane-state td.n{white-space:nowrap}` in a 151 px column.

**R8 — LOW. Same-tab inconsistencies in pop.**
- 65+ population shows as "0.20 сая", "180 → 573 мянга (2025 → 2050)" and "2025 бодит 205 мянга" side by side.
- births per year shows "56,222 (2025)" and "47,618 (2026, 1–11 сар)", which is fine. "−25.9%" uses a hyphen.

## Per-tab scores (1–10)

| Tab | Hier | Cons | Phone | Charts | Dark | **Avg** | Δ | Notes |
|---|---|---|---|---|---|---|---|---|
| home | 8 | 7 | 8 | 8 | 8 | **7.8** | 0 | Strong. D20 tile rows, "нөөц $8.64 тэрбум" in drill vs "8.64 тэрбум $" in tiles, "-3.1 пп" |
| dash | 8 | 8 | 8 | 8 | 8 | **8.0** | +1.0 | Tiles wrap, units unified. "Fed-ийн хүү" |
| prices | 7 | 6 | 5 | 7 | 7 | **6.4** | +0.4 | D2/D7/D15 fixed, but R1 overlap on the first screen; AI-92 numbers still confusing; dense event-line cluster "6–16" |
| fin | 7 | 6 | 7 | 7 | 8 | **7.0** | +0.2 | Budget numbers conflict with state; emoji bond legend; "$40.18 тэрбум" format |
| pop | 7 | 7 | 7 | 6 | 7 | **6.8** | 0 | Ticks and legend truncation (D17) not fixed; 65+ figures |
| ex | 8 | 8 | 7 | 8 | 8 | **7.8** | +0.8 | Clean; dark button fixed; table squeezed but scrolls |
| state | 7 | 6 | 6 | 7 | 7 | **6.6** | +0.6 | D9/D23 fixed; 14-button year grid; budget conflict; mixed decimals (33.18 vs 34.1) |
| mps | 8 | 8 | 8 | – | 8 | **8.0** | +0.5 | Neutral arrows; small summary/name links |
| tender | 8 | 7 | 8 | 7 | 7 | **7.4** | +1.4 | Phone bar list is good; faint biggest bar in dark; "~1,194 тэрбум₮" vs "1.19 их наяд ₮" |
| adv | 8 | 7 | 8 | 8 | 8 | **7.8** | +1.0 | Heatmap fixed; "5 гол дүгнэлт" with 7 items; badge misalignment |
| prob | 8 | 8 | 8 | 7 | 7 | **7.6** | +1.0 | Control fixed; dark event-label contrast |
| house | 8 | 8 | 7 | 7 | 8 | **7.6** | +1.0 | Consistent with adv (−2.7% real); tall cards |
| sim | 6 | 7 | 6 | 6 | 6 | **6.2** | +1.2 | D1/D6 fixed; R3 widget, R4 ticks, R6 length |
| learn | 8 | 8 | 8 | – | 8 | **8.0** | 0 | |
| book | 6 | 7 | 7 | – | 7 | **6.8** | +0.3 | Single link card (acceptable for lite) |

**Overall (weighted toward the main data tabs home/dash/prices/fin/state/sim): 7.4/10**

## Remaining defects, ranked

1. **HIGH, R1:** prices card text under the sparkline. Fix the `td.n` nowrap (l.218) for `#an td.n .sub`.
2. **MED, D5/R2:** 2026 budget fin vs state; AI-92 2,842 vs 3,532 and +36.4% vs +10%; money format "$X тэрбум" vs "X тэрбум $"; tender "1,194 тэрбум₮" vs "1.19 их наяд ₮".
3. **MED, R3:** sim `.fxd-bar`: dark `.on` contrast (l.987 → `color:var(--on-acc)`), 28 px buttons, price tag overflowing the frame, English brand names.
4. **MED, D17:** pop births ticks (5/10-year multiples), working-age legend cut off; sim lag tick collision (`simLagDraw`).
5. **LOW:** D22 hyphen-minus in narrative strings (adv/home/pop generators); D27 "Fed-ийн хүү", "DT_NSO_1400_010V2".
6. **LOW:** contrast: stacked-bar "6.0" label, chart event labels (2.3–2.9:1), pop legend greyed years, MPs mustard avatar.
7. **LOW:** D24 emoji legends/tags, D25 badge column width, D26 year grid → `<select>`/scroll chips, D20 home row-2 tiles, D31 drill modal phone layout.
8. **LOW:** R5 "5 гол дүгнэлт" vs 7 items; R6 sim length; R7 state td.n spill; 28 px `summary` toggles.

## Minimum to reach PASS

1. Fix R1. This is a one-line CSS scope change; re-shoot prices at 390.
2. Reconcile or clearly label the 2026 budget in fin vs state, and unify the "$ … тэрбум" format.
3. Bring the sim `.fxd-bar` widget up to the token standards (`--on-acc`, 36 px coarse, contained tag).
4. Fix the pop tick generator and legend truncation.

Those changes should bring prices, sim and pop to about 7.5 and the overall score to about 8.

## Fix status (round 2 fix agent, 2026-12-24)

Verification: `analysis.py` ✓, `build_dashboard.py` ✓, inline scripts pass `node --check` (2/2), `site_check.py --no-shots` gives **FAIL 0** (WARN 4, the same as before). The reviewer scripts in `/tmp/revscripts2/` were re-run:
- `ovl.py`: prices 0 and state 0 overflowing boxes, down from 20 and 30. The one home hit is the intentional `.qq` scroll row.
- `ovf.py`: no page overflow.
- `con.py`: only the known false positives remain (`tm-sw` and `color-mix` `.lv`/`.cf`).
- `tap.py`: summary toggles, MP links and `.fxd-bar` are now ≥36 px on touch. Hyphen-minus: 0. "Fed", "NSO", "TradingView", "Screenshot" and "Snip": 0.
- Console errors: 0. NaN/undefined: 0, at 390 and 1300 in both themes.

Screenshots are in `/tmp/fix/` (`sheet_a_*.png` = 390 light, 390 dark, 1300 light, 1300 dark).

| # | Defect | Status | Fix |
|---|---|---|---|
| R1 | Prices card text under the sparkline | ✅ | `td.n .sub`, inner divs and `small` now use `white-space:normal`. The long "яагаад өөр?" link wraps (`.pw-wrap`) |
| R7 | State PM table `td.n` spill of 7 px; `.ud` and «танд хамаатай» overflow | ✅ | `table.stk td::before` and `td.n` can wrap; `.ud>*` and `.yi>*` get `min-width:0`; phone `#bh`/`#pane-state` stk numbers can wrap; `#st-year th` wraps |
| R2/D5a | 2026 budget: fin vs state | ✅ labelled | `analysis.py` stores `ytd_rev`, `ytd_exp`, `k_r`, `k_e` and `k_year` on the 2026 estimate row, plus `finance.budget.fy_est`. Fin: "Яагаад «Төр» табын тооноос өөр вэ?" (YTD actual vs year-end estimate, coefficients shown). State: "Мөнгө табтай тулгах" line (YTD 28.8 / 30.4 / −1.58 → estimate ×1.18 / ×1.14, marked «таамаг, бодит дүн биш»). Both lines are excluded from the auto-clamp |
| D5b | AI-92 2,842 / 2,840 / 3,532 | ✅ | The canonical figure is the ҮСХ weekly UB price. 3,532 is now labelled «сарын дундаж · яагаад өөр?», a popover (`fuelWhy`) that explains the weekly, monthly-average and Шунхлай-median bases and the YoY base. Added on the card and on the fuel live tile |
| D5c | "$40.18 тэрбум" format | ✅ | All `$X тэрбум/сая` became `X тэрбум $` / `X сая $` (fin summary, bond sub, home drill, debt `usdF`: ≥10 bn → 1 dp, e.g. 40.2; otherwise 2 dp, e.g. 8.64) |
| D5d | Tender 1,194 тэрбум₮ vs 1.19 их наяд ₮ | ✅ | The category card uses их наяд ₮ (2 dp) at ≥1e12 |
| R3 | Sim `.fxd-bar` widget | ✅ | `.on` and the finish/add buttons use `var(--on-acc)` (dark ≈7.8:1). Buttons are ≥32 px, and 38 px on `pointer:coarse`. The price tag is clamped inside the canvas. Axis tags pick their ink by luminance. "TradingView/Screenshot/Snip" was replaced with «өөр график», «дэлгэцийн зураг» |
| D17 | Births ticks, working-age legend, sim ticks | ✅ | `lineChart` year step is snapped to 1/2/5/10/20/25/50 (now 2000/2020/2040 on phone, 5-year steps on desktop). Outlook legends are `.legend` with ink text and solid/dashed swatches, never clamped, and "оргил —" is used when null. `barSvg`: right padding fits the last label, labels are centred under their bars, and overlapping labels are skipped (no 2027-12/2028-03 collision) |
| D22 | Hyphen as minus in narrative | ✅ | `analysis.py` `_fix_minus()` runs before the dump (Cyrillic sentences only, skipping dates and URLs). Pop "−25.9%" now goes through `sgn()` |
| D27 | "Fed-ийн хүү", DT_NSO_1400_010V2 | ✅ | The MODEL factor name is mapped to «ФЕД» at load (`model.py` is not ours). The table code moved into a `title` tooltip |
| R5 | "5 гол дүгнэлт" with 7 items | ✅ | Heading is now «Гол дүгнэлт (N)», with N computed |
| Contrast | Stacked-bar labels, event labels, pop years, MP avatar | ✅ | `inkOn()` picks white or ink for fuel-CPI segments, event pills (now 11 px) and party avatars. AI-92 segment is #1f63c6. Event-list titles use ink with a coloured dot. Pop year legend uses ink text and swatches |
| D24 | Emoji legends and tags | ✅ | Bond, social and tender legends use CSS swatches (`.legend .sq`). Tender items use `.sdot`. State status tags are ✓/⚠/✕ with text |
| D25 | Adv badge column | ✅ | Fixed 96 px badge column (86 px on phone) |
| D26 | State year grid | ✅ | One scrollable chip row (38 px tall), newest year first so the selected year is visible (same for `#hh-years`) |
| D20 | Home row-2 tiles | ✅ | Same card style as row 1, smaller number. Empty sparkline bands are hidden |
| D31 | Drill modal on phone | ✅ | Full-screen sheet (100dvh) with a sticky header. The back button is removed at the root, so the title starts at the left edge. The hero stacks. Row values move under the description, which now uses the full width |
| D18 | Toggles < 32 px | ✅ | Summary rows on touch/phone are 36 px. `.how summary` and MP name links are padded |
| R6 | Sim tab length | ✅ | Sections 3, «Ханшийн таамгаа зурах» and 4 are `<details class="simfold">`, closed by default on phone. Charts redraw on open. Phone height went from 12,135 px to 9,274 px |
| — | Not done | open | D30 clamped previews (no change); D5e "14%" vs "14.0%" and D5f "+82%" vs "+81.5%" (rounding style only); home `span.u` 9.6 px units; tender reject bars all red (D16 remnant); dark-mode light status-tag backgrounds in state checks (readable, but not tokenised) |
