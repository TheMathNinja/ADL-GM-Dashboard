Sys.unsetenv("CURRENT_SEASON")
for (file in c("cache_nfl_schedule", "backfill_pr_player_identity", "prepare_cap_manager")) {
  code <- parse(file = paste0("scripts/", file, ".R"))
  stopifnot(!any(grepl("Sys.Date", deparse(code), fixed = TRUE)))
}
source("R/football_season.R")
at <- function(x) football_season(as.POSIXct(x, tz = "UTC"))
stopifnot(at("2027-01-01 05:00:00") == 2026L, at("2027-02-01 04:59:59") == 2026L,
          at("2027-02-01 05:00:00") == 2027L)
Sys.setenv(CURRENT_SEASON = "2025")
stopifnot(at("2027-01-02 12:00:00") == 2025L)
