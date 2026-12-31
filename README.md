# ADL GM Dashboard

Player-facing tools for ADL general managers.

## Dashboard navigation

Register new modules in `docs/assets/gm-module-directory.js`. The directory sorts each section by label for the dashboard, module menus and hosted calculator. Use the same deferred `gm-menu.js` script as the dashboard in new module pages and their source templates. The loader requests the current directory on each visit and checks again when a page menu opens after a minute. Adding a module requires no script version changes.

Run `python tests/gm_directory_browser.py` with Playwright and Chromium or Chrome before publishing navigation changes. The **Check ADL dashboard navigation** workflow runs this test for relevant pull requests and pushes. It discovers module pages, compares their links with the dashboard, checks template script versions and simulates a new module appearing while Gameday stays open.

## Compensatory Picks Tracker

On each visit, [the tracker](https://themathninja.github.io/ADL-GM-Dashboard/comp/) reads the same `const draft` JSON in `playoff-picture/index.html` as the War Room. After CFA and bonus awards, remaining fifth-round picks go to the original franchises in conference order. Only `postseason.currentPick` slots marked `final` count toward team totals. Unconfirmed slots stay pending if the forecast is unavailable or belongs to another season.

On the projected board, hover, focus or tap a team, player or winning bid for details. Contracts come from the current conference roster. The roster export builds `views/comp-auctions.json` from the matching MFL transactions cache. For a proxy increase, the competing bidder is the team MFL names as forcing the increase. For a direct win, it is the prior high bidder. Only franchise and player IDs and the snapshot time are exported.

The CFA Summary by Team uses the same history. Lost and Gained show qualifying bids. Net CFAs shows players left after offsets, before pick limits. Bonus Pick and Net Picks use the resolved conference board. Net $ subtracts all qualifying gains from all qualifying losses, including players whose picks offset.

The [2020 ADL bylaws](https://docs.google.com/document/d/1OLn9TNhd7XebOQkYdBVyHeGEWUf9Bgiabil1GEQrWjM/edit) introduced compensatory picks in the 2021 draft. After each completed draft, update `docs/team-tools/comp-history.json` with `python scripts/comp_history.py YEAR draft.json trades.json`. Use that year's ADL MFL JSON exports for `draftResults` and `transactions` filtered to `TRANS_TYPE=TRADE`. The importer follows each conference's traded slots back to the original award and checks all 32 picks. Keep the raw exports outside the published site.

Run `python tests/comp_draft_browser.py` and `python tests/comp_pick_details.py` with Playwright and Chromium to verify both boards, the fallback behavior and the hover, keyboard and tap interactions.

## War Room

Open [Team Management → War Room](https://themathninja.github.io/ADL-GM-Dashboard/war-room/). Switch conferences and draft years to see the current MFL draft and the projected order for next year. Filter picks by round or team. For drafts with player selections, you can also filter by position independently of the Draftable Players panel.

- The current draft uses MFL’s conference-specific results. Each round keeps its actual length, including compensatory picks. The first recorded transfer identifies the original team. The Draftable Players panel sorts by NFL round and pick within the round, with undrafted players last. The results board shows NFC and AFC picks side by side for each rookie. All rookies appear by default. The selected conference alone controls the strikethrough, availability count and **Available only** filter. Subsequent free agency and roster moves do not change this historical view.
- On the Clock and Next Up use the first two unfilled slots in the conference, independent of table filters. The countdown uses MFL pick times, the league time limit and Eastern overnight suspension hours. If conference clock metadata is unavailable, an estimate uses the previous pick time. At zero the board waits for MFL to confirm a selection or skip.
- The live draft board follows the pick on the clock with three picks on either side. At the ends of the draft it shows the first or last seven picks. Scroll or filter to browse the full order. **Next pick** clears the filters and resumes following the draft.
- **Draft Pick Wait Times** measures active time from the conference’s 8 a.m. Eastern start through each pick or skip. It subtracts MFL’s nightly suspension (1–8 a.m. Eastern) even when a pick is submitted overnight. If a commissioner fills an expired slot later, its time is capped at the round limit and the next recorded pick. The bars under averages run from green at zero through yellow at two hours to red at four hours. The report stays on the actual draft while you browse projections.
- **Draft Pick Trades Feed** lists completed MFL trades involving the selected conference and draft, newest first. The feed stays blank until the selected draft year matches the MFL league year. Each side shows what that team received. Chart Value is shown for each team receiving only draft picks. A side that includes a player shows a dash, including in the expanded pick details. The selected draft uses actual or projected slots on the ADL chart, earlier selections retain their face value and later years use the calculator’s discounted round averages. **Picks Became** follows the slot through subsequent trades to its final team and player. The feed omits private comments, including any terms recorded only there.
- Projected picks follow the deployed Playoff Picture order and Compensatory Picks Tracker awards, with ownership from MFL’s future picks export. An asterisk marks a projected team.
- Hover over a team logo on the ADL Draft Board or select it by tap, click or keyboard to see selections and remaining picks. Total Draft Capital ranks the 16 teams in that conference by unspent All ADL points for the selected draft and the next two years. Unknown slots use the rounded average of the 16 discounted values for that year and round. Each team starts with its five original picks for 2029. As soon as MFL publishes ownership, the menu follows its trade updates. Completed drafts show only that year and rank the points used on selections, excluding skips.
- Draftable Players defaults to [Nutshell Sports](https://nutshellsportz.com/nutshell-weighted-big-board.html) overall NFL rank among the first 350 spots. Use Board Rk or Mock Rk in the table header to change the sort column and press again to reverse direction. The Sources disclosure lists the counts and dates. Mock Rk sorts by [PFN Last Month](https://www.profootballnetwork.com/nfl-draft-hq/mock-draft-index?tab=players&year=2027) average pick. Mock ranks require two appearances and break ties by more appearances, then name. Both views include eligible positions from either source, with missing ranks last. Match by player and school using reviewed aliases. Keep PFN positions for matched players. EDGE maps to DE, SAF to S and NB to CB. The same snapshot excludes players marked returning or transferring by [Draftanomics](https://draftanomics.com/declarations). Match by name and school and preserve original ranking gaps. An unconfirmed status or bowl opt-out alone keeps the player listed.
- Use verified ESPN college athlete IDs for lazy-loaded portraits and listed measurements. Cache matches in the board and look up new players by school. The 2027 seed uses ESPN 2026 college rosters and the ESPN Cincinnati profile for Brendan Sorsby. Preserve canonical spellings where the same player appears twice. The same consensus job shows ages to the nearest tenth at refresh time, using elapsed days between birthdays. Keep completed years for source voting. Official college bios take priority, followed by agreement among Dynasty League Football, NFL Draft Buzz and Wikipedia. Use that order for ties except individually reviewed cases. Discount Wikipedia when it cites another included provider. Flag disagreements about ages separately from differences in dates that yield the same age. Store ages and attribution in the snapshot, never full birth dates. Match DLF by name and college and Wikipedia by ESPN ID or reviewed identity. The 2027 profile registry keys school and Buzz links by ESPN ID. Recheck those profiles around birthdays, on disagreement and in rotation within a one-minute budget. Missing profiles show initials. Missing measurements or ages show a dash. During outages use the reviewed age for the week of the next Tuesday update. Each ageWeeks group represents sources that previously agreed on the full date. startTenths records the initial rounded age on December 27, 2026. changeWeeks lists Tuesday refresh weeks since December 22, 2026 when it increases by one tenth. An available member can confirm the change on a daily refresh. Without one, an age can lag by up to six days during daily polling. Actual dates are never stored. The last verified details remain available during an optional profile service outage.
- Draftable Players uses the mock school or the rookie’s MFL college. Review new schools in `docs/war-room/college-logos.js` against ESPN college football team IDs when refreshing either player list. Players without a verified college retain their text label.
- Refresh War Room consensus runs at 5 a.m. Eastern on Tuesdays through February and daily from March while the 2027 projections are active. A single run reads the rankings and declaration tracker, checks them together and publishes only changed data. The mock date is the last changed snapshot date. The board date comes from Nutshell. Run `python scripts/refresh_war_room_mocks.py` locally with curl, Playwright and Chrome or Chromium. Review source counts, schools, positions and matched players. MFL updates independently and the live rookie pool replaces projections.
- The chart, calculator and draft capital totals share the 96 All ADL values in `docs/war-room/values.js`. **With Team** opens by default. Choose two different teams from the same conference in Draft Capital. Drag a calculator header or select its grip to move a panel. The browser saves the layout without changing the offer. The ledgers list only their remaining picks, grouped by year. Future picks start at the discounted round average and can be valued at a specific slot from 1 to 16. Both teams’ capital totals and ranks describe their holdings before the trade. The calculator keeps separate offers for each conference and for Freestyle. A pick that changes hands or gets used is flagged on refresh.
- In **Freestyle**, enter overall pick numbers from 1 to 96 under I give and I get. Press Enter for the next row or use **+ Current pick**. Future picks appear below current picks. Each pick can appear only once across both sides. Both totals show the difference in points and as a percentage of the larger package. The signs are opposite. Both sides use green when you receive more value and red when you give more.
- The interactive chart and the six-column ADL Trade Chart sit side by side on wide screens and stack on narrow screens. The curve always shows all 96 picks on a linear points axis. Hover to preview a value or click to select a pick. The slider, calculator and table share the same selection.
- **+ Future pick** lets the GM choose a year and round, then enter the projected slot (1–16). The calculator stays anchored to the dashboard season when viewing a historical board. The sole valuation source is the ADL Draft Pick Trade Chart project. The annual discount is 32.99% and the cumulative discount after two years is 55.09%. Round starts are 1, 17, 33, 54 and 75 for modern drafts. `docs/war-room/future-values.js` contains the discounted points for each horizon, round and slot. Refresh both files from the approved league-wide chart together. The calculator adds those values directly and takes the slot from the GM.

War Room reads the dated Pages snapshot. Hidden pages suspend refreshes. Checking the published board does not request live MFL data. Follow the live MFL link for picks between roster updates. Failed exports keep the last complete publication and fail the maintenance check.

Run `Rscript scripts/prepare_war_room.R` to replace the bundled fallback after refreshing the season’s Playoff Picture and compensatory data. Run `Rscript tests/test_war_room.R`, `Rscript tests/test_cap_app_environment.R` `node tests/test_war_room.cjs` and `python tests/war_room_browser.py` (Playwright with Chromium). Publish the Pages site.

## Salary Cap Manager

Build a Scenario stacks extensions, drops, trades away, trades for players, signings at an entered final salary, and current-year cash trades. The numbered queue shows each move's spending change after vacancy offsets and the whole scenario's net effect. Projected Expenditures and rollover compare the scenario with current spending using signed, color-coded changes; rollover boxes include the maximum.

Cash balances use official MFL salary adjustments, including cash corrections and entries phrased as "sends $X ... in a trade" without the word cash. Positive net cash means received cap space, so it reduces expenditures. Both teams' net balances must remain within +/-5% of the ADL cap at every queued cash step. Amounts use $0.01m increments and the user confirms qualifying assets on each side. Cash ledger timestamps are shown separately; cash can refresh independently if the injury feed is unavailable.

Open [Salary Cap Manager](https://themathninja.github.io/ADL-GM-Dashboard/cap/). It shares the dashboard masthead and menu, and uses the same EXT context and pricing engine as the extension explorer.

The manager loads a bundled, timestamped snapshot and automatically refreshes on first opening. A prominent Last Updated indicator shows the actual source refresh time in Eastern time. Refresh ADL Rosters immediately rereads MFL and also dispatches the same shared roster/EXT refresh used by the EXT tool. Refresh reads the public Contract Admin workbook's Cap Rollover tab (including corrected weekly Final figures) and live MFL rosters, injuries, and salary adjustments. Injury requests include the current schedule-derived week. If a refresh fails, the saved snapshot remains available with an explicit stale-data warning.

`Rscript scripts/prepare_cap_manager.R` regenerates `data/cap_manager.json`. It is included in the shared daily/manual roster rebuild, both weekly score-refresh paths, and the Pages export. When MFL has a missing or nonpositive salary, all three paths retain the validated same-season cap snapshot with its original timestamp and report the pending correction. The next refresh retries MFL. Other cap rebuild failures still stop publication. The guarantee level is shown from the player's contract data; GMs cannot override it. Unknown guarantee data blocks that player's drop estimate instead of guessing a guarantee.

All amounts are millions. Forward spending means total weekly spending, including adjustments and vacancy charges, before the queued moves. Moves apply only to unrecorded weeks. Rollover is capped at 10% of the ADL cap and may be negative. Effective Cap Space matches the sheet's remaining-week scaling of cap less the rounded current average. The manager never changes official rosters or contracts.

Drop scenarios implement NG/SD/FG penalties, current/next-year splits, annual FG raises, exercised fifth-year options, suspension and retirement relief, waiver claims, pre-July acceleration, July 1 Tenders, and optional accelerators. Guarantee level is detected from contract type and signing salary; the GM can select a different guarantee for special cases. Paid slot accounting follows the commissioner cap engine: IR counts, suspended taxi players do not, and fewer than 45 paid players incur the veteran minimum per vacancy. Replacing a vacancy at veteran minimum has the same spending as leaving it vacant.

Validation: `Rscript tests/test_cap_manager.R` and `Rscript tests/test_cap_manager_session.R`. Set `CAP_TEST_WORKBOOK` to a current workbook export to reconcile all 32 teams against the sheet's cached AVG, EFF SPACE, and FRAN ROLL results.

The first module is a Contract Extension explorer. It imports current roster data from MFL/ffscrapr, derives salary-rank curves from cached league roster scrapes, calculates the extension salary, and shows the per-year smoothing math that drives the result.

Repo: https://github.com/TheMathNinja/ADL-GM-Dashboard

GM Dashboard landing page: https://themathninja.github.io/ADL-GM-Dashboard/

## Dashboard publication

GitHub Pages serves EXT, Cap, Comp and War Room. Roster maintenance exports the filtered draft board and team tools and verifies the published files. Weekly scoring verifies EXT after Pages publication. War Room refresh reads the latest published snapshot. Use the MFL draft report for immediate activity between publications. Prepare a new season baseline with scripts/prepare_war_room.R before changing seasons. The original Shiny application is retained for local comparisons.

## Local Setup

1. Put the current Contract Admin export at `data/source/contract_admin_2026.xlsx` for EXT tab fallback fields.
2. Make sure the local raw league scrape cache is available at `C:/Users/Michael/Documents/R/FFAucAndDraft/RawLeagueData` or set `ADL_RAW_LEAGUE_DATA_DIR`.
3. Build the local data extracts:

```r
Rscript scripts/prepare_ext_data.R
```

4. Run the app:

```r
shiny::runApp()
```

## Intended Architecture

- `scripts/prepare_ext_data.R` imports MFL-facing data into small app-ready CSVs.
- `R/salary_snapshots.R` derives EXT salary curves from `ff_rosters_ADL##_YYYY_raw.rds` caches instead of workbook salary tabs.
- `R/ext_engine.R` owns the rule math and returns both a final price and explainable intermediate steps.
- `app.R` is only the interactive GM experience.

## Current-Season Scores

- `scripts/cache_current_scores.R` scrapes `ffscrapr::ff_playerscores()` and `ffscrapr::ff_starters()` for the current ADL season, writes raw caches to `C:/Users/Michael/Documents/R/FFAucAndDraft/RawLeagueData`, and rebuilds the app data.
- During the NFL season, the shared worker runs when Monday-night/Tuesday readiness checks confirm preliminary scores.
- Thursday checks use the [official correction rules](#thursday-score-corrections) for the same completed scoring week.
- Set `ADL_SCORE_WEEK` to force a specific week while testing.

The same workflow then runs `scripts/refresh_playoff_picture.R`, reusing the starter RDS named in `data/score_metadata.csv`. It reads the extra MFL schedule/franchise metadata once, builds 3,000-simulation playoff forecasts, commits `docs/playoff-picture/`, and requests a GitHub Pages build. `data/playoff_picture_metadata.csv` records the score status, completed week, and refresh timestamps. Existing historical reports are preserved; missing weeks are filled in. Completed 2021–2025 training data lives in `data/playoff_history/` so cloud runs do not repeatedly scrape those seasons.

The weekly worker also builds Game of the Week forecast inputs. Check the proposal email separately to confirm delivery.

The shared weekly worker also synchronizes the Elo and Bonus Games Google Sheets from its validated score source. The daily roster refresh remains a separate workflow; it refreshes rosters without running another weekly score scrape.

## Historical Playoff Model Evaluation

The default historical test trains on **all other completed seasons**, excluding the season being evaluated. The Potential-PPG model is evaluated across **2021–2025**, after Weeks 1–11. Run `Rscript scripts/evaluate_playoff_model.R` or the **Evaluate Historical Playoff Model** GitHub workflow. [Methods and saved results](data/model_evaluation/README.md) include a separately labeled past-only comparison and an explicit list of each fold's training years. This testing convention does not change the live forecast or enable the experimental scoring corrections.

## Commissioner Alerts

Commissioner Alerts have moved to the `ADL-Commissioner-Dashboard` repository, where the public Commissioner Dashboard, alert workflows, report history, salary-cap accounting, and inactivity monitor now live together.

## Salary Snapshots

- End salary curves come from the prior-season `ffscrapr::ff_rosters()` raw cache and exclude future-year contract records.
- ADL25 has a small amendment layer for two mistakenly entered `2026 5YO` records in the 2025 scrape: Breece Hall AFC is corrected to `$11.66m`, and Drake London AFC is corrected to `$9.82m`. The rebuilt amended cache is written to `data/salary_snapshots/ff_rosters_ADL25_2025_amended.rds` and `.csv`.
- Before July 1, iEXT pricing uses the End salary curve plus 10% as an estimate.
- On July 1, run `Rscript scripts/cache_july1_raw_salary_readout.R` to scrape and cache a raw July 1 salary readout. The script writes a review prompt so league-office manual work can be checked before the curve is promoted to final EXT pricing.
- `scripts/validate_adl25_salary_scrape_vs_workbook.R` compares the ADL25 scrape-derived End salary curve against the workbook `End25 Sal` tab and writes `data/salary_curve_validation_adl25_vs_workbook.csv`.

## Weekly rollover

### Preliminary score readiness

All times are Eastern (`America/New_York`). The [readiness checker](scripts/score_readiness.py) accepts scheduled checks from **Monday 11:15 p.m. through Tuesday 11:59 p.m.** for scoring weeks 1–17. Apps Script is the primary five-minute trigger. The [GitHub workflow](.github/workflows/poll_preliminary_scores.yml) also schedules Tuesday backups at 6:30, 7:00, 8:00 and 9:00 a.m. Actual starts can be delayed.

Use the **completed scoring week**. For example, rollover to Week 15 checks Week 14. Each of the 32 franchises must have 31 × 14 = 434 all-play results, with balanced wins, losses and ties across the league. Through Week 12, the checker also validates head-to-head totals with an allowance for Bonus Games. It checks weekly results, player scores, lineups and potential points before dispatch.

A successful poll can mean the feeds are still pending. Inspect the production run’s **Check MFL and dispatch once** step for the decision. When ready, the checker requests the [weekly worker](.github/workflows/refresh_extension_calculator.yml) with `ready_week` and unofficial score status. Active workers and prior successful runs can suppress dispatch. Recent failures on identical inputs can defer retries.

Check [preliminary completion](data/preliminary_refresh_complete.json) for the season and scoring week, then compare the run and process in the [site status file](docs/weekly-refresh-status.json) with the deployed site. A later correction can supersede the preliminary run. Game of the Week proposal delivery and MFL banner publication are separate checks.

Manual test: dispatch the polling workflow with `dry_run=true` and a target `week` to inspect readiness without triggering updates. With `dry_run=false`, a ready week dispatches the worker unless already completed. A failed worker can also be rerun manually after resolving its underlying error. Manual refreshes remain available independently.

### Thursday score corrections

The [correction checker](scripts/score_corrections.py) uses **Thursday 4:00 a.m. through 11:59 p.m.** Eastern. Apps Script targets five-minute intervals. The [GitHub workflow](.github/workflows/poll_score_corrections.yml) schedules backups at 4:00, 4:05, 4:10, 6:30 and 7:00 a.m. and 1:30 and 8:30 p.m. Eastern.

The checker compares player scores, including bench players, with [processed scores](data/processed_player_scores.json). Unchanged scores can still require work if official completion or MFL Bonus Games verification is missing. A missing baseline requires a refresh. Before dispatch, the checker requires readiness and a matching observation at least five minutes later. An active worker or recent failure on the same revision can defer dispatch. Later changes, including reversions, can trigger another official refresh.

Manual test: dispatch `poll_score_corrections.yml` with `dry_run=true` and `week` set to the completed scoring week. It reports changes without publishing.

### Private weekly completion emails

`email_weekly_completion.yml` requests one combined ADL/FAFL report per completed preliminary-score refresh pair or correction pair. Delivery runs in ADL-Commissioner-Dashboard using its current SMTP secrets and the single recipient in `WEEKLY_REPORT_EMAIL_TO`, with no CC/BCC. The Commissioner workflow checks out this repository's reporting script and tests. Checkers pass their exact dispatch time to the worker. Completion receipts retain that time and the process; the reporter obtains actual job start/end times from GitHub and displays Eastern time, duration, and links. Manually dispatched runs are explicitly labeled and do not invent an MFL trigger time.

Email waits for successful worker completion in both leagues, no active worker, matching run markers on both live GitHub Pages sites, and processed player scores matching MFL. ADL worker success includes verification of the published Pages data. If only one league has a Thursday correction, the other's unchanged published scores can satisfy the check. If neither has a correction, there is no new report. Both GM repositories request the Commissioner report after their weekly workflow finishes. Use `dry_run=true` for a manual preview.

### Payouts in the weekly refresh

The GM Dashboard publishes Awards and Money under `docs/payouts/`. The official
refresh builds the site snapshot with `scripts/build_payouts.py --league ADL`,
using the validated completed-week scores and, from Week 12, the current
playoff bracket. Before Week 12, verified mathematical clinches from this
week's Playoff Picture populate and earn Playoff Participant prizes immediately.
Within each conference, participants are ordered by completed regular-season
all-play record, then points and potential points. Dashboard Payouts no longer requires workbook write access or
an Apps Script logo acknowledgement. The original workbook remains the
migration source and historical reference.

The season's team alignment, prize schedule, league pay-in, hosting fee and signed manual
adjustments are in `config/payouts.json`, imported from the 2026 workbook after
reconciling the award grid, all 36 prize rows and all 32 team balances. Update
season rules, approved adjustments and their public notes there. Use the existing official
refresh to publish changes. For a local read-only check, run
`python scripts/build_payouts.py --league ADL --check`.

Each awarded amount is divided evenly across tied recipients. The builder
reconciles the full precision of prize allocations before it writes the
snapshot and the weekly completion receipt in `data/payouts_sync_metadata.json`.
The browser rounds displayed dollar amounts to cents. Earned prizes and
adjustments are displayed separately and pending prizes stay blank.

### Elo chart range

After each successful Google Elo synchronization, the weekly worker checks all 32
latest unrounded ratings against Readout and applies the smallest symmetric
1500 +/- x window, where x is a positive multiple of 50. NFC and AFC share one
range within a league; leagues may use different ranges. The all-1500 edge case
uses +/-50 so the chart has a nonzero height. The weekly worker performs this check during [rollover](#weekly-rollover).

`scripts/elo_chart_range.py` captures rendered styling from an authenticated XLSX
export before changes. The existing five-minute Apps Script bridge uses
`EloChartRange.gs` to preserve imported team colors and text styling while
setting the bounds and 50-point grid spacing. Payouts Reference!Z14:Z15 holds the
request and receipt. A range-check failure fails the existing Elo publication
step; no extra score scrape is introduced. Before/after chart settings are kept
in the workflow artifact. Readout cells and formulas are never written.

The manual **Check Elo chart range** workflow previews by default; choose apply
to update only chart ranges. It shares the weekly worker's concurrency group.


## Bonus Games dashboard

`python scripts/bonus_module.py --league ADL --root . --out docs/bonus-games --simulations 12000` builds the selected production model, all five races, mean midpoint APW win/tie cutoffs, team records and completed-week outlooks. The shared weekly refresh builds this module after its validated source and playoff metadata succeed; its outcome is recorded independently and required for weekly completion. No extra MFL scrape is used.

ADL uses the 2018-onward PPG + Potential PPG regression with independent normal weekly noise and week-specific persistent strength uncertainty. FAFL imports its existing native PPG, weekly SD and strength uncertainty, replacing only independent weekly normal noise with variance-standardized Student-t df 5. It does not change playoff forecasts or official Bonus Games awards. Historical outlooks are reconstructed using scores through the selected week, corrected as of the current source. Unstarted quarters have identical marginal probabilities. Q1 preseason is unavailable.

`data/bonus_history.csv` is ADL’s reconciled 2018–2025 weekly scoring/Potential history. Future completed seasons should be appended during annual rollover. FAFL reuses its native historical data and predecessor mappings. See `docs/bonus-games/snapshots.json` for per-week model parameters, training years and cutoffs.


Salary Cap Manager includes a next-season roster and nominal-dollar cap outlook.
It reuses CHI Team Tools' 2022-2026 linear ADL cap fit and the 2026/2025 rookie
first-year pool growth ratio, stored with source history in
`data/cap_projection_rules.json`. All owned next-year MFL draft picks reserve
four-year rookie contracts at provisional slots from the public projected draft
board. Unawarded compensatory picks are excluded. Expirations, 10% raises,
shared accrued-season/salary ERFA eligibility (assume tagged), exercised fifth-year
options, and Contract Admin's next-year salary-adjustment totals are included.
The scenario queue changes next-season contracts, vacancies, added drop penalties
and projected rollover together. IR and suspension status do not automatically
carry into next season. Missing future inputs show an explicit error and block
a refresh build rather than implying zero penalties or zero draft picks.
Rules require review at annual rollover; projection years outside their base
season are rejected. Fully guaranteed cuts now match Contract Admin: current
salary this year and remaining guaranteed salaries next year (subject to the
existing acceleration, suspension and waiver options).


The Salary Cap Manager Weekly Ledger imports the completed-week Cap Rollover
snapshot columns directly. Each row reconciles Vac$ + RostSal + Adj + Corr to
Final. The bold cumulative footer uses weekly averages (blank corrections are
zero), so its Final matches the sheet's rounded AVG. Roster-count columns are
averages too; the Ill? footer counts flagged weeks. This ledger refreshes with
the same cap snapshot and never substitutes live rosters for historical weeks.

## Model calibration history

See [MODEL_HISTORY.md](MODEL_HISTORY.md) for the live ADL model and the permanent pre-recalibration 35/0/55/10 benchmark. Future model comparisons should retain that named benchmark.


### Post-correction scoring details

The correction refresh re-reads MFL's weekly IDP files for completed weeks and
compares them with league playerScores. The live files can stop updating before
Elias publishes corrections. The dashboard reads the season's MFL Site News
and applies a change only when the player's identity is unique, the original
stat counts match and the recalculated total agrees with the official score.
Special teams tackles and assists roll into the combined scoring categories.
The breakdown retains the original subtotal and the published changes in
`siteNews`. Unconfirmed changes never alter official scores, lineups or payouts.
The correction receipt includes a separate fresh event audit for the target week.

### Independent Thursday reconciliation

[Audit Thursday stat corrections](.github/workflows/audit_thursday_scores.yml) runs
at 8:45 a.m. and 3:45 p.m. Thursday and 8:45 a.m. Friday Eastern for the
completed league week, even if the 4 a.m. correction poll sees no score change.
Dispatch it manually with a week number to recheck an earlier week.

The read-only audit compares MFL Site News with nflverse weekly player
statistics and nflfastR play-by-play for tackle splits. These are secondary
sources. It recalculates every MFL player score from events and league rules,
checks the processed snapshot, dashboard histories and matchup details,
and checks starters, bench scores and all 32 team totals against weeklyResults.
Missing or unsupported evidence, including a missing correction bulletin or
historical snapshot, requires review. A failed scheduled run enters Commissioner
failure monitoring. Inspect the Actions summary and correction-audit.json artifact,
then rerun after the feeds or dashboard catch up. Only the existing correction
refresh publishes score changes. The audit never modifies MFL or historical receipts.
