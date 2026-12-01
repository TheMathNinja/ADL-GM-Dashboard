Postseason draft updates
=======================

The shared score workflow accepts completed weeks 1–17. Qualification, the
Playoff Picture table, and regular-season potential points stop at Week 12.
The postseason draft table uses the shared starter cache; it does not scrape
the same scores again.

Each conference has its own 16-pick board. Picks 1–9 use ascending Weeks 1–12
potential points. Wild Card losers occupy 10–12 using All-Play through Week 14;
Divisional losers occupy 13–14 using All-Play through Week 15. The conference
runner-up and champion occupy 15 and 16. Placement games and Week 17 games
cannot change these conference-specific positions. All-Play ties follow the
seed hierarchy (points, then potential); still-alive teams' current positions
are provisional. Wild Card games sum Weeks 13 and 14, followed by reseeded
single-week games in Weeks 15 and 16. Exact game ties favor the higher seed.

Both postseason views show one whole-number board based on completed rounds.
Non-playoff and eliminated teams are marked Final. Teams still in title
contention are marked Provisional and ordered by reverse current seed.

Run `Rscript tests/test_postseason_draft.R`. Fixtures cover elimination freezes,
fixed consolation order, first-leg deficits, higher-seed game ties, pick-total
conservation, completed boards, and incomplete scores. Existing qualification
and potential-forecast tests remain in the scheduled workflow.
