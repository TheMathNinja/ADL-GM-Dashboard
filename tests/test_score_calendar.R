source("R/score_calendar.R")
dates <- as.Date(c("2026-09-14", "2026-09-15", "2026-09-17", "2026-09-22", "2026-09-24",
                   "2026-11-03", "2026-11-05", "2026-12-01", "2026-12-03"))
stopifnot(identical(vapply(dates, completed_score_week, integer(1), season = 2026L),
                    c(0L, 1L, 1L, 2L, 2L, 8L, 8L, 12L, 12L)))
cat("PASS: completed-week selection across Tuesdays, Thursdays, and DST.\n")

# A gap in the published schedule must not advance either weekly threshold.
local({
  source("R/score_finalization_guard.R", local = TRUE)
  tmp <- tempfile()
  dir.create(tmp)
  dates <- as.Date("2027-09-16") + 7L * c(0:5, 7:17)
  file <- file.path(tmp, "score_thursdays_2027.txt")
  writeLines(as.character(dates), file)
  read_dates <- score_thursdays
  score_thursdays <- function(season) read_dates(season, tmp)
  environment(completed_score_week) <- environment()
  stopifnot(completed_score_week(dates[6] + 7L, 2027L) == 6L,
            completed_score_week(dates[7] - 2L, 2027L) == 7L)
  at <- function(clock) as.POSIXct(paste(dates[7], clock), tz = "America/New_York")
  stopifnot(latest_finalizable_score_week(at("03:59:00"), 2027L) == 6L,
            latest_finalizable_score_week(at("04:00:00"), 2027L) == 7L)
  writeLines(as.character(dates[-7]), file)
  stopifnot(inherits(try(score_thursdays(2027L), silent = TRUE), "try-error"))
  unlink(tmp, recursive = TRUE)
})
