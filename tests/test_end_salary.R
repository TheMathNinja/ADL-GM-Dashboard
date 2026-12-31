source("R/end_salary.R")
source("R/ext_engine.R")
options(adl.pr_starter_floor_season=2026L)
stopifnot(salary_curve_context(1, as.Date("2027-01-04"))$salary_source=="Jul1 Sal",
          salary_curve_context(0)$salary_source=="End25 Sal")
options(adl.pr_starter_floor_season=2027L)
stopifnot(salary_curve_context(0)$salary_source=="End26 Sal",
          salary_curve_context(1, as.Date("2027-05-10"))$salary_source=="End26 Sal")
snapshot <- end_salary_snapshot(2026)
if (!is.null(snapshot)) {
  stopifnot(is.finite(salary_lookup("QB", 1, snapshot$curve, "End26 Sal")))
}
